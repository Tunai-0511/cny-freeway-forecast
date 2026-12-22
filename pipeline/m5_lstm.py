"""第 5 階：LSTM（長短期記憶網路；雙向，GPU 訓練）。

做法
  每（路線, 日期）排成一條 24 步的序列（0～23 時出發）。雙向 LSTM 從 0 時讀到 23 時、也從 23 時讀回 0 時，
  每一步再接一個線性層，輸出那個小時的 y＝ln(行車時間 ÷ 自由車流時間)。
  所以預測 17 時出發的時候，模型同時參考了這一天其他小時的「輸入」，學得到「一天裡塞車高峰長什麼形狀」這種跨小時的結構。
  序列裡流動的只有事前就知道的輸入，沒有任何小時的實際行車時間：
  這不是「拿前幾小時的實際值預測下一小時」的滑動視窗（那會洩漏，約 4 個月前也拿不到）。

每一步的輸入（46 個）
  features.DAY_COLS 的 33 個日特徵（整天相同）、路線 one-hot 8 個、時段 h_sin/h_cos/h_sin2/h_cos2 4 個（和 features.HOUR_COLS 同公式）、
  該小時的 y_ref（同路線、同星期類別、同小時，目標日前 240～120 天普通日的水準）。
  DAY_COLS 與 y_ref 用「這個 fold 的訓練資料」的平均與標準差標準化。
  訓練資料只有 usable 的列；缺的小時在損失裡遮掉（權重 0），輸入的 y_ref 用訓練期同路線、同星期類別、同小時的中位數補。
  feats＝cal（修正實驗用）：日特徵拿掉 features.INSTANCE_COLS（7 個「認得出是哪一次連假」的特徵），輸入剩 39 個。

目標（調參比較兩種）
  direct  直接學 y
  resid   學查表基準 B1_lookup_norm 的殘差，預測＝base＋模型輸出（輸出層權重初始化為 0，訓練從「查表值＋訓練殘差的平均」出發）。
          訓練列的 base＝m0_baselines.Lookup(normalize=True).oof(train)（留一連假）；
          測試列的 base＝Lookup(normalize=True) 在 train 上 fit 後 predict(test)。
  目標值先減平均、除以標準差（只用訓練資料算）。

訓練範圍（調參比較兩種）
  win  只用連假窗口裡的日子（每個 fold 約 1,100～1,400 條序列）
  all  全部日子（約 5,600～7,600 條），連假窗口的序列在損失裡乘上權重 win_w（連假窗口加權）

訓練
  AdamW（decoupled weight decay）、L1 損失（另比 Huber）、batch 128、梯度裁剪 1.0。
  早停：內層驗證＝訓練資料裡時間最後的 2 個連假窗口（依窗口開始日），看分鐘 MAE，耐心 20 個 epoch、最多 300 個。
  （這是 inner＝last2；修正實驗另比 inner＝complete2／complete4：最後 2／4 個「完整」窗口，窗口最後一天 ≤ 訓練截止日，和 M4 同規則）
  找到最佳 epoch 數 E 之後，用同一個種子、同樣 E 個 epoch 在「全部」訓練資料（含那 2 個連假）重訓，用重訓的模型
  （調參也比較了直接用早停、不重訓的模型，成績見 json 的 grid）。
  5 個種子（0～4）；正式預測＝5 個種子預測（y 的尺度）的平均（種子集成），另外記錄單一種子的成績。

選定的設定（valid 全部時段 MAE 最小）、調參表、成績、秒數：results/params/M5_lstm.json（best、grid、valid、test）。

用法：python -I pipeline/m5_lstm.py tune [階段…]   座標式搜尋（每組設定一個子行程，數個同時跑，只用 valid）
      python -I pipeline/m5_lstm.py finalize        選定、正式 valid 預測、列順序檢查、CPU／GPU 計時、寫 json、刪中間檔
      python -I pipeline/m5_lstm.py test            只跑一次（json 裡已有 test 就拒跑）
      python -I pipeline/m5_lstm.py forecast        2027 春節
      python -I pipeline/m5_lstm.py fixcheck        修正實驗（只用 valid）：選定設定改 feats／inner 等幾組，和正式版比，
                                                    依事先定好的採用條件判斷，寫 results/params/M5_lstm_fixcheck.json、刪中間檔
"""
import copy
import json
import os
import subprocess
import sys
import time
from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor, wait
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import backtest as bt  # noqa: E402  （同時設定 OMP_NUM_THREADS=8）
import features as ft  # noqa: E402
from common import DATA, RESULTS  # noqa: E402
from m0_baselines import Lookup  # noqa: E402

import torch  # noqa: E402
from torch import nn  # noqa: E402

torch.set_num_threads(8)
NAME = "M5_lstm"
PARAMS = RESULTS / "params"
WORK = PARAMS / "_M5_lstm_tune"          # 調參時每組設定的結果（收進 M5_lstm.json 後刪掉）
SEEDS = (0, 1, 2, 3, 4)
DEV = "cuda" if torch.cuda.is_available() else "cpu"
N_WORKERS = 7                           # 調參時同時跑幾個行程（模型很小，GPU 大多在等 CPU 發指令，平行跑幾乎線性加速）
_HR = np.arange(24) / 24 * 2 * np.pi
HOUR_FEATS = np.stack([np.sin(_HR), np.cos(_HR), np.sin(2 * _HR), np.cos(2 * _HR)], 1)  # 和 features.HOUR_COLS 同公式

BASE = dict(target="resid", scope="win", win_w=1.0, hidden=32, layers=1, dropout=0.1, lr=3e-3, wd=1e-4,
            loss="l1", delta=1.0, batch=128, max_epochs=300, patience=20, min_epochs=5, refit=True,
            base_in=False, wt="none", es="seed",
            feats="all",        # 日特徵：all＝DAY_COLS 全部；cal＝拿掉 features.INSTANCE_COLS 的 7 個（修正實驗用）
            inner="last2")      # 早停的內層驗證：last2＝最後 2 個窗口（依開始日）；complete2／complete4＝最後 2／4 個完整窗口
INNER = {"last2": None, "complete2": 2, "complete4": 4}     # inner 的值 → 取最後幾個完整窗口（None＝last2）


def complete_windows(train_end, n: int) -> list[str]:
    """和 m4_lgbm.inner_valid_holidays 同規則：folds.csv 裡窗口最後一天 ≤ 訓練截止日的連假，依開始日排序取最後 n 個。"""
    f = pl.read_csv(DATA / "folds.csv", try_parse_dates=True)
    return f.filter(pl.col("win_end") <= train_end).sort("win_start").tail(n)["holiday"].to_list()


# ---------------------------------------------------------------- 資料：列 → （序列, 小時）格子
def seq_frame(df: pl.DataFrame, base: np.ndarray | None = None, day_cols: list | None = None) -> dict:
    """df 的每一列（任意順序）放進 (序列＝路線×日期, 小時) 的格子。
    s、h 和 df 的列一一對應（用列號 _r 排回來，不依賴 join 的順序）。day_cols＝要放的日特徵（預設 DAY_COLS 全部）。"""
    day_cols = ft.DAY_COLS if day_cols is None else day_cols
    d = ft.day_frame(df).with_row_index("_r")
    keys = d.select("corridor", "date").unique().sort("corridor", "date").with_row_index("_s")
    s = (d.select("_r", "corridor", "date").join(keys, on=["corridor", "date"], how="left")
         .sort("_r")["_s"].to_numpy().astype(np.int64))
    h = d["hour"].to_numpy().astype(np.int64)
    n = keys.height

    def grid(v):
        g = np.full((n, 24), np.nan)
        g[s, h] = v
        return g

    day = np.zeros((n, len(day_cols)))
    day[s] = ft.matrix(d, day_cols)             # 日特徵整天相同（已檢查），同一序列的列寫進同一格
    corr = np.zeros((n, len(ft.CORR_COLS)))
    corr[s] = ft.matrix(d, ft.CORR_COLS)
    ok = (d["usable"] & d["y"].is_not_null()).to_numpy()
    yv = d["y"].fill_null(np.nan).to_numpy().astype(np.float64)
    out = {
        "s": s, "h": h, "n": n, "day": day, "corr": corr,
        "y_ref": grid(d["y_ref"].to_numpy().astype(np.float64)),
        "y": grid(np.where(ok, yv, np.nan)),
        "ff": np.zeros(n), "wk": np.zeros(n, np.int64), "cidx": np.zeros(n, np.int64),
        "hol": np.full(n, None, dtype=object), "date": keys["date"].to_numpy(),
    }
    out["ff"][s] = d["ff"].to_numpy()
    out["wk"][s] = d["wk"].to_numpy()
    out["cidx"][s] = d["corridor"].to_physical().to_numpy()
    out["hol"][s] = np.array(d["hol_ref"].to_list(), dtype=object)
    if base is not None:
        out["base"] = grid(np.asarray(base, dtype=np.float64))
    return out


# ---------------------------------------------------------------- 網路
class Net(nn.Module):
    """雙向 LSTM → dropout → 線性層，每個小時輸出一個值。"""

    def __init__(self, n_in, hidden, layers, dropout):
        super().__init__()
        self.lstm = nn.LSTM(n_in, hidden, num_layers=layers, batch_first=True, bidirectional=True,
                            dropout=dropout if layers > 1 else 0.0)
        self.drop = nn.Dropout(dropout)
        self.head = nn.Linear(2 * hidden, 1)
        nn.init.zeros_(self.head.weight)       # 一開始輸出 0：學殘差時＝從查表基準出發
        nn.init.zeros_(self.head.bias)

    def forward(self, x):
        z, _ = self.lstm(x)
        return self.head(self.drop(z)).squeeze(-1)


def n_params(net):
    return sum(p.numel() for p in net.parameters())


# ---------------------------------------------------------------- 模型（bt.run 的介面）
class LSTMModel:
    def __init__(self, target="resid", scope="win", win_w=1.0, hidden=32, layers=1, dropout=0.1,
                 lr=3e-3, wd=1e-4, loss="l1", delta=1.0, batch=128, max_epochs=300, patience=20,
                 min_epochs=5, refit=True, base_in=False, wt="none", es="seed", feats="all", inner="last2",
                 seeds=SEEDS, device=DEV, train_end=None):
        self.cfg = dict(target=target, scope=scope, win_w=win_w, hidden=hidden, layers=layers, dropout=dropout,
                        lr=lr, wd=wd, loss=loss, delta=delta, batch=batch, max_epochs=max_epochs,
                        patience=patience, min_epochs=min_epochs, refit=refit, base_in=base_in, wt=wt, es=es,
                        feats=feats, inner=inner)
        self.__dict__.update(self.cfg)
        self.seeds, self.device = tuple(seeds), device
        assert feats in ("all", "cal") and inner in INNER, (feats, inner)
        # feats＝cal：日特徵拿掉 7 個認得出是哪一次連假的特徵（features.INSTANCE_COLS）
        self.day_cols = [c for c in ft.DAY_COLS if not (feats == "cal" and c in ft.INSTANCE_COLS)]
        self.train_end = train_end            # 這個 fold 的訓練截止日（inner＝complete2／4 選完整窗口時要用）

    # ---- 輸入張量
    def _step(self, S):
        cols = [S["y_ref"]]
        if self.base_in:
            cols.append(S["base"])
        return np.stack(cols, -1)                                   # (n, 24, k)

    def _X(self, S):
        day = (S["day"] - self.mu_day) / self.sd_day
        step = (self._step(S) - self.mu_step) / self.sd_step
        n = S["n"]
        X = np.concatenate([np.repeat(day[:, None, :], 24, 1), np.repeat(S["corr"][:, None, :], 24, 1),
                            np.repeat(HOUR_FEATS[None], n, 0), step], -1)
        assert np.isfinite(X).all(), "輸入有 NaN"
        return torch.tensor(X, dtype=torch.float32, device=self.device)

    @staticmethod
    def _fill_train(S):
        """訓練資料只有 usable 的列，缺的小時（夜間封閉、資料缺漏）在格子裡是 NaN。
        那些小時的損失會遮掉，但 LSTM 仍要讀過它們的輸入：y_ref 用訓練期同路線、同星期類別、同小時的中位數補。"""
        yr = S["y_ref"]
        miss = np.isnan(yr)
        if miss.any():
            tab = np.full((8, 6, 24), np.nan)
            for c in range(8):
                for k in range(1, 6):
                    sel = (S["cidx"] == c) & (S["wk"] == k)
                    if sel.any() and (~np.isnan(yr[sel])).any():
                        tab[c, k] = np.nanmedian(yr[sel], axis=0)
            fallback = np.nanmedian(yr, axis=0)
            r, hh = np.where(miss)
            v = tab[S["cidx"][r], S["wk"][r], hh]
            yr[r, hh] = np.where(np.isnan(v), fallback[hh], v)
        if "base" in S:
            b = S["base"]
            bm = np.isnan(b)
            b[bm] = yr[bm]
        return S

    # ---- 訓練
    def fit(self, train: pl.DataFrame):
        t0 = time.perf_counter()
        resid = self.target == "resid"
        base = Lookup(normalize=True).oof(train) if resid else None   # 規則 2：訓練列用留一連假的查表值
        if resid:
            self.lk = Lookup(normalize=True)
            self.lk.fit(train)
        keep = train["hol_ref"].is_not_null().to_numpy() if self.scope == "win" else np.ones(train.height, bool)
        tr = train.filter(pl.Series(keep))
        S = self._fill_train(seq_frame(tr, base[keep] if resid else None, self.day_cols))
        # 標準化：只用這個 fold 的訓練資料
        self.mu_day, self.sd_day = S["day"].mean(0), S["day"].std(0)
        self.sd_day[self.sd_day < 1e-8] = 1.0
        st = self._step(S).reshape(-1, 2 if self.base_in else 1)
        self.mu_step, self.sd_step = st.mean(0), st.std(0)
        self.sd_step[self.sd_step < 1e-8] = 1.0
        X = self._X(S)
        obs = ~np.isnan(S["y"])
        tgt = S["y"] - (S["base"] if resid else 0.0)
        self.t_mu, self.t_sd = float(np.nanmean(tgt)), float(np.nanstd(tgt))
        T = np.where(obs, (tgt - self.t_mu) / self.t_sd, 0.0)
        in_win = np.array([x is not None for x in S["hol"]])
        W = obs * np.where(in_win, self.win_w, 1.0)[:, None]          # 缺值的小時權重 0（遮掉）
        if self.wt == "tt":                       # 損失乘上行車時間（分鐘），貼近「分鐘 MAE」的評分
            tt = S["ff"][:, None] * np.exp(np.where(obs, S["y"], 0.0))
            W = W * tt / tt[obs].mean()
        # 早停的內層驗證（不看 valid/test 的連假）；self.inner 從設定值改存選到的窗口名稱
        #   inner＝last2：訓練資料裡時間最後的 2 個連假窗口（依窗口開始日；可能是被訓練截止日切掉一半的窗口）
        #   inner＝complete2／complete4：最後 2／4 個完整窗口（和 M4 同規則）；
        #   被切掉一半、又沒選進內層驗證的窗口照樣留在早停的訓練資料（idx_in）和重訓資料（idx_all）裡
        hol_start = {}
        for hname, dd in zip(S["hol"], S["date"]):
            if hname is not None:
                hol_start[hname] = min(hol_start.get(hname, dd), dd)
        k = INNER[self.cfg["inner"]]
        if k is None:
            self.inner = sorted(hol_start, key=hol_start.get)[-2:]
        else:
            assert self.train_end is not None, "inner＝complete2／4 要給 train_end（fold 的訓練截止日）"
            self.inner = complete_windows(self.train_end, k)
            assert len(self.inner) == k and all(h in hol_start for h in self.inner), (self.inner, sorted(hol_start))
        va = np.array([x in self.inner for x in S["hol"]])
        dev = self.device
        T_t = torch.tensor(T, dtype=torch.float32, device=dev)
        W_t = torch.tensor(W, dtype=torch.float32, device=dev)
        ivx = np.where(va)[0]
        vb = S["base"][ivx] if resid else np.zeros((len(ivx), 24))
        self._va = dict(idx=torch.tensor(ivx, device=dev),
                        base=torch.tensor(np.nan_to_num(vb), dtype=torch.float32, device=dev),
                        ff=torch.tensor(S["ff"][ivx], dtype=torch.float32, device=dev)[:, None],
                        tt=torch.tensor(np.nan_to_num(S["ff"][ivx, None] * np.exp(S["y"][ivx])),
                                        dtype=torch.float32, device=dev),
                        m=torch.tensor(obs[ivx], dtype=torch.float32, device=dev))
        idx_in = torch.tensor(np.where(~va)[0], device=dev)
        idx_all = torch.arange(S["n"], device=dev)
        self.nets, self.log = [], []
        if self.es == "ens":
            # 5 個種子同步訓練，早停看「5 個種子平均預測」在內層驗證的分鐘 MAE（就是實際上線的那個集成），所有種子共用 epoch 數
            ts = time.perf_counter()
            nets, ep, curve = self._train_lockstep(X, T_t, W_t, idx_in)
            t_es = time.perf_counter() - ts
            for k, seed in enumerate(self.seeds):
                ts = time.perf_counter()
                net = self._train(X, T_t, W_t, idx_all, seed, ep, early=False)[0] if self.refit else nets[k]
                self.nets.append(net.eval())
                self.log.append({"seed": seed, "best_epoch": ep, "inner_mae": float(min(curve)), "epochs_run": len(curve),
                                 "sec": t_es / len(self.seeds) + time.perf_counter() - ts})
        else:
            for seed in self.seeds:
                ts = time.perf_counter()
                net, ep, curve = self._train(X, T_t, W_t, idx_in, seed, self.max_epochs, early=True)
                rec = {"seed": seed, "best_epoch": ep, "inner_mae": float(min(curve)), "epochs_run": len(curve)}
                if self.refit:                        # 用同樣的 epoch 數在全部訓練資料（含內層驗證那 2 個連假）重訓
                    net, _, _ = self._train(X, T_t, W_t, idx_all, seed, ep, early=False)
                rec["sec"] = time.perf_counter() - ts
                self.nets.append(net.eval())
                self.log.append(rec)
        self.n_params = n_params(self.nets[0])
        self.n_seq, self.n_inner_val = int(S["n"]), int(va.sum())
        self.fit_sec = time.perf_counter() - t0
        del self._va

    def _loss(self, out, t, w):
        if self.loss == "l1":
            e = (out - t).abs()
        else:
            e = nn.functional.huber_loss(out, t, reduction="none", delta=self.delta)
        return (e * w).sum() / w.sum().clamp_min(1e-6)

    def _train(self, X, T, W, idx, seed, epochs, early):
        torch.manual_seed(seed)
        g = torch.Generator(device="cpu").manual_seed(seed)
        net = Net(X.shape[-1], self.hidden, self.layers, self.dropout).to(self.device)
        fused = {"fused": True} if self.device == "cuda" else {}
        opt = torch.optim.AdamW(net.parameters(), lr=self.lr, weight_decay=self.wd, **fused)
        n = len(idx)
        best, best_ep, best_state, curve = np.inf, 0, None, []
        for ep in range(1, epochs + 1):
            net.train()
            perm = idx[torch.randperm(n, generator=g).to(self.device)]
            for i in range(0, n, self.batch):
                b = perm[i:i + self.batch]
                loss = self._loss(net(X[b]), T[b], W[b])
                opt.zero_grad(set_to_none=True)
                loss.backward()
                nn.utils.clip_grad_norm_(net.parameters(), 1.0)
                opt.step()
            if early:
                mae = self._inner_mae(net, X)
                curve.append(mae)
                if mae < best - 1e-9:
                    best, best_ep, best_state = mae, ep, copy.deepcopy(net.state_dict())
                elif ep - best_ep >= self.patience and ep >= self.min_epochs:
                    break
        if early and best_state is not None:
            net.load_state_dict(best_state)
        return net, (max(best_ep, 1) if early else epochs), curve

    def _train_lockstep(self, X, T, W, idx):
        """es="ens"：每個種子各自的網路、優化器、洗牌順序，逐 epoch 輪流訓練；每個 epoch 後算集成的內層驗證 MAE。"""
        fused = {"fused": True} if self.device == "cuda" else {}
        nets, opts, gens = [], [], []
        for seed in self.seeds:
            torch.manual_seed(seed)
            nets.append(Net(X.shape[-1], self.hidden, self.layers, self.dropout).to(self.device))
            opts.append(torch.optim.AdamW(nets[-1].parameters(), lr=self.lr, weight_decay=self.wd, **fused))
            gens.append(torch.Generator(device="cpu").manual_seed(seed))
        n = len(idx)
        best, best_ep, best_states, curve = np.inf, 0, None, []
        for ep in range(1, self.max_epochs + 1):
            for net, opt, g in zip(nets, opts, gens):
                net.train()
                perm = idx[torch.randperm(n, generator=g).to(self.device)]
                for i in range(0, n, self.batch):
                    b = perm[i:i + self.batch]
                    loss = self._loss(net(X[b]), T[b], W[b])
                    opt.zero_grad(set_to_none=True)
                    loss.backward()
                    nn.utils.clip_grad_norm_(net.parameters(), 1.0)
                    opt.step()
            mae = self._inner_mae(nets, X)
            curve.append(mae)
            if mae < best - 1e-9:
                best, best_ep, best_states = mae, ep, [copy.deepcopy(net.state_dict()) for net in nets]
            elif ep - best_ep >= self.patience and ep >= self.min_epochs:
                break
        for net, st in zip(nets, best_states):
            net.load_state_dict(st)
        return nets, max(best_ep, 1), curve

    @torch.no_grad()
    def _inner_mae(self, net, X):
        """內層驗證的分鐘 MAE：tt_hat = ff·exp(base + mu + sd·輸出)。net 給一個 list 時，用各網路輸出的平均（集成）。"""
        v = self._va
        nets = net if isinstance(net, list) else [net]
        for m in nets:
            m.eval()
        out = torch.stack([m(X[v["idx"]]) for m in nets]).mean(0)
        yhat = v["base"] + self.t_mu + self.t_sd * out
        err = (v["ff"] * torch.exp(yhat) - v["tt"]).abs() * v["m"]
        return float(err.sum() / v["m"].sum())

    # ---- 預測
    @torch.no_grad()
    def predict(self, test: pl.DataFrame) -> np.ndarray:
        resid = self.target == "resid"
        base = self.lk.predict(test) if resid else None              # 規則 2：測試列用在 train 上 fit 的查表
        S = seq_frame(test, base, self.day_cols)
        X = self._X(S)
        outs = np.stack([net(X).float().cpu().numpy() for net in self.nets])     # (種子, 序列, 24)
        P = self.t_mu + self.t_sd * outs.astype(np.float64)
        if resid:
            P = P + S["base"][None]
        self.seed_pred = P[:, S["s"], S["h"]]                                   # (種子, 列)，和 test 的列順序一致
        return self.seed_pred.mean(0)                                            # 種子集成：5 個種子的平均


# ---------------------------------------------------------------- 跑一組設定、整理成績
def run_cfg(name, cfg, split, verbose=False, seeds=SEEDS):
    models = []

    def make(f):
        m = LSTMModel(**cfg, seeds=seeds, train_end=f["train_end"])
        m.fold = f["holiday"]
        models.append(m)
        return m

    pred = bt.run(name, make, split, verbose=verbose)
    return pred, models


def seed_scores(pred, models):
    """單一種子的成績：把每個 fold 的第 k 個種子預測接起來評分（bt.run 依 fold 順序串接，所以直接接得上）。"""
    out = []
    for k in range(len(models[0].seeds)):
        yk = np.concatenate([m.seed_pred[k] for m in models])
        p = pred.with_columns(pl.Series("y_hat", yk)).with_columns((pl.col("ff") * pl.col("y_hat").exp()).alias("tt_hat"))
        s = bt.score(p)
        out.append({"seed": int(models[0].seeds[k]), "mae": s["mae"], "mae_day": s["mae_day"]})
    return out


def summarize(pred, models, split):
    s = bt.score(pred) if split != "forecast" else {}
    rec = {k: s[k] for k in ("mae", "mae_day", "mape", "bias", "n")} if s else {}
    if split != "forecast":
        ss = seed_scores(pred, models)
        maes = [x["mae"] for x in ss]
        rec.update(seeds=ss, seed_mae_mean=float(np.mean(maes)), seed_mae_min=float(np.min(maes)),
                   seed_mae_max=float(np.max(maes)),
                   seed_mae_day_mean=float(np.mean([x["mae_day"] for x in ss])))
        cny = pred.filter(pl.col("hol_ref").str.contains("春節"))
        if cny.height:
            c = bt.score(cny)
            rec.update(mae_cny=c["mae"], mae_day_cny=c["mae_day"])
    rec["fit_sec_total"] = float(pred["fit_sec"][0])
    rec["pred_sec_total"] = float(pred["pred_sec"][0])
    rec["n_params"] = models[0].n_params
    rec["folds"] = [{"holiday": m.fold, "fit_sec": round(m.fit_sec, 2), "n_seq": m.n_seq, "n_inner_val_seq": m.n_inner_val,
                     "inner_windows": m.inner, "best_epochs": [r["best_epoch"] for r in m.log],
                     "sec_per_seed": [round(r["sec"], 2) for r in m.log]} for m in models]
    return rec


# ---------------------------------------------------------------- 調參
def tag_of(cfg):
    d = {k: v for k, v in cfg.items() if BASE.get(k) != v}
    return "_".join(f"{k}{v}" for k, v in sorted(d.items())) or "base"


def stage_cfgs(stage, best):
    """座標式搜尋：每一階以前面所有階段的最佳設定為中心，改一個方向。"""
    if stage == 1:     # 結構：直接學 y vs 學殘差 × 只用連假窗口 vs 全部日子（連假窗口加權 3 倍）
        return [dict(BASE, target=t, scope=s, win_w=(3.0 if s == "all" else 1.0))
                for t in ("direct", "resid") for s in ("win", "all")]
    if stage == 2:     # 容量：hidden、層數、dropout
        return [dict(best, hidden=16), dict(best, hidden=64), dict(best, layers=2),
                dict(best, dropout=0.0), dict(best, dropout=0.3), dict(best, dropout=0.5)]
    if stage == 3:     # 最佳化與正則化：weight decay（AdamW 的解耦式衰減，1e-2 以下幾乎沒作用，所以試 0.1、1）、學習率、損失函數
        return [dict(best, wd=0.1), dict(best, wd=1.0), dict(best, lr=1e-3), dict(best, lr=1e-2),
                dict(best, loss="huber")]
    if stage == 4:     # 其他：損失按分鐘加權、不重訓（直接用早停的模型）、早停看集成、查表值也當輸入、訓練範圍再比一次
        out = [dict(best, wt="tt"), dict(best, refit=False), dict(best, es="ens"), dict(best, wd=1.0)]
        if best["target"] == "resid":
            out.append(dict(best, base_in=True))
        if best["scope"] == "all":
            out += [dict(best, win_w=1.0), dict(best, win_w=10.0)]
        else:
            out.append(dict(best, scope="all", win_w=3.0))
        return out
    raise ValueError(stage)


def load_grid():
    return [json.loads(p.read_text()) for p in sorted(WORK.glob("*.json"))] if WORK.exists() else []


def best_of(grid):
    return min(grid, key=lambda r: r["mae"])


def worker(arg):
    job = json.loads(arg)
    t0 = time.perf_counter()
    pred, models = run_cfg(f"{NAME}_{job['tag']}", job["cfg"], "valid")
    rec = {"tag": job["tag"], "stage": job["stage"], "cfg": job["cfg"], **summarize(pred, models, "valid"),
           "wall_sec": time.perf_counter() - t0}
    (Path(job.get("work", WORK)) / f"{job['tag']}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1))


def run_jobs(jobs, work, n_workers):
    """每組設定一個子行程（worker 模式，結果寫到 work/<tag>.json），最多 n_workers 個同時跑。
    每個執行緒各自阻塞等自己的子行程結束（不輪詢）；有一組失敗就丟出例外、還沒開始的不再開。"""
    env = dict(os.environ, POLARS_MAX_THREADS="4")
    t0 = time.time()

    def one(j):
        p = subprocess.run([sys.executable, "-I", __file__, "worker", json.dumps(dict(j, work=str(work)))], env=env)
        if p.returncode != 0:
            raise RuntimeError(f"{j['tag']} 失敗（{p.returncode}）")
        r = json.loads((work / f"{j['tag']}.json").read_text())
        print(f"  {j['tag']:<44s} MAE {r['mae']:.3f}（白天 {r['mae_day']:.3f}，春節 {r['mae_cny']:.3f}）"
              f" 單種子 {r['seed_mae_mean']:.3f}［{r['seed_mae_min']:.3f}～{r['seed_mae_max']:.3f}］"
              f" 訓練 {r['fit_sec_total']:.0f}s  [{time.time() - t0:.0f}s]", flush=True)

    with ThreadPoolExecutor(n_workers) as ex:
        fs = [ex.submit(one, j) for j in jobs]
        done, _ = wait(fs, return_when=FIRST_EXCEPTION)     # 全部跑完，或有一組失敗就先回來
        for f in fs:
            f.cancel()                                       # 還沒開始的不再開（已經在跑的會跑完）
        for f in done:
            f.result()                                       # 有失敗就在這裡丟出它的例外


def run_stage(stage):
    WORK.mkdir(parents=True, exist_ok=True)
    grid = load_grid()
    done = {r["tag"] for r in grid}
    best = best_of(grid)["cfg"] if grid else BASE
    jobs = []
    for cfg in stage_cfgs(stage, best):
        tag = tag_of(cfg)
        if tag not in done and tag not in {j["tag"] for j in jobs}:
            jobs.append({"tag": tag, "stage": stage, "cfg": cfg})
    print(f"== 第 {stage} 階：{len(jobs)} 組（中心：{tag_of(best)}）", flush=True)
    run_jobs(jobs, WORK, N_WORKERS)
    grid = load_grid()
    b = best_of(grid)
    print(f"  目前最佳：{b['tag']} MAE {b['mae']:.3f}（白天 {b['mae_day']:.3f}）", flush=True)


def tune(stages):
    for st in stages:
        run_stage(st)


# ---------------------------------------------------------------- 檢查與計時
def row_order_check(cfg):
    """把 test 打亂順序後 predict，結果應該跟著換順序（規則 5）。用 2024 春節這個 fold、1 個種子、5 個 epoch。"""
    f = [x for x in bt.folds("valid") if x["holiday"] == "2024春節"][0]
    train, test = bt.fold_data(f)
    m = LSTMModel(**dict(cfg, max_epochs=5, min_epochs=1, patience=5), seeds=(0,), train_end=f["train_end"])
    m.fit(train)
    p1 = m.predict(test)
    sh = test.with_row_index("_o").sample(fraction=1.0, shuffle=True, seed=0)
    perm = sh["_o"].to_numpy()
    p2 = m.predict(sh.drop("_o"))
    diff = float(np.abs(p2 - p1[perm]).max())
    moved = float(np.mean(perm != np.arange(len(perm))))
    ok = test["y"].is_not_null().to_numpy()
    corr = float(np.corrcoef(p1[ok], test["y"].to_numpy()[ok])[0, 1])
    res = {"fold": f["holiday"], "rows": test.height, "rows_moved": moved, "max_abs_diff": diff,
           "corr_pred_vs_y": corr, "passed": bool(diff < 1e-6 and moved > 0.9)}
    print("列順序檢查：", res, flush=True)
    if not res["passed"]:
        raise AssertionError("打亂順序後的預測沒有跟著換順序")
    return res


def cpu_vs_gpu(cfg):
    """同一組設定、同一個 fold（2024 春節）、1 個種子，GPU 和 CPU 各訓練一次計時（沒有 GPU 的電腦只計 CPU）。"""
    f = [x for x in bt.folds("valid") if x["holiday"] == "2024春節"][0]
    train, test = bt.fold_data(f)
    out = {"fold": f["holiday"], "seed": 0, "torch_threads": torch.get_num_threads()}
    for dev in (["cuda"] if torch.cuda.is_available() else []) + ["cpu"]:
        m = LSTMModel(**cfg, seeds=(0,), device=dev, train_end=f["train_end"])
        t0 = time.perf_counter()
        m.fit(train)
        t1 = time.perf_counter()
        yhat = m.predict(test)
        t2 = time.perf_counter()
        r = m.log[0]
        epochs = r["epochs_run"] + (r["best_epoch"] if cfg["refit"] else 0)
        p = (test.select("usable", "tt", "ff", "hour").with_columns(pl.Series("y_hat", yhat))
             .with_columns((pl.col("ff") * pl.col("y_hat").exp()).alias("tt_hat")))
        out[dev] = {"fit_sec": round(t1 - t0, 2), "train_sec_seed": round(r["sec"], 2), "pred_sec": round(t2 - t1, 3),
                    "epochs_total": epochs, "sec_per_epoch": round(r["sec"] / epochs, 4),
                    "best_epoch": r["best_epoch"], "fold_mae": bt.score(p)["mae"]}
        print(dev, out[dev], flush=True)
    if "cuda" in out:
        out["cpu_over_gpu"] = round(out["cpu"]["sec_per_epoch"] / out["cuda"]["sec_per_epoch"], 2)
    return out


def env_info():
    return {"torch": torch.__version__, "device": torch.cuda.get_device_name(0) if DEV == "cuda" else "cpu",
            "cuda": torch.version.cuda, "torch_threads": torch.get_num_threads(),
            "omp_threads": os.environ.get("OMP_NUM_THREADS")}


def baseline_nosave(split):
    """B1_lookup_norm 在 split 上的預測（只在記憶體裡算來比較，不寫檔，不動別人的預測檔）。"""
    out = []
    for f in bt.folds(split):
        train, test = bt.fold_data(f)
        m = Lookup(normalize=True)
        m.fit(train)
        out.append(test.select("corridor", "t", "date", "hour", "hol_ref", "pos_key", "y", "tt", "ff", "usable")
                   .with_columns(pl.Series("y_hat", m.predict(test))))
    return pl.concat(out).with_columns((pl.col("ff") * pl.col("y_hat").exp()).alias("tt_hat"))


def breakdown(pred):
    by_c = bt.score(pred, by=["corridor"]).with_columns(pl.col("corridor").cast(pl.Utf8))
    by_h = bt.score(pred, by=["hol_ref"])
    return by_c.to_dicts(), by_h.to_dicts()


def write_json(J):
    PARAMS.mkdir(parents=True, exist_ok=True)
    (PARAMS / f"{NAME}.json").write_text(json.dumps(J, ensure_ascii=False, indent=1, default=str))


def finalize():
    """調參結束：選 valid MAE 最小的設定，用正式名稱重跑 valid，做列順序檢查與 CPU／GPU 計時，寫 json，清掉中間檔。"""
    grid = load_grid()
    best = best_of(grid)
    print(f"選定：{best['tag']}（valid MAE {best['mae']:.3f}）", flush=True)
    # 正式的 valid 預測＝調參時這組設定的預測（同一份程式、同一組種子，GPU 上重跑結果相同），改成正式名稱，不再重訓
    pred = (pl.read_parquet(bt.PRED_DIR / f"{NAME}_{best['tag']}.valid.parquet")
            .with_columns(pl.lit(NAME).alias("model")))
    pred.write_parquet(bt.PRED_DIR / f"{NAME}.valid.parquet")
    assert abs(bt.score(pred)["mae"] - best["mae"]) < 1e-9
    val = {k: v for k, v in best.items() if k not in ("tag", "stage", "cfg")}
    val["note"] = (f"取自調參時 {best['tag']} 的預測（改名 {NAME}）；訓練秒數是調參時最多 {N_WORKERS} 個行程同時用 GPU 量的"
                   "（另外可能還有其他模型在調參），比單獨跑慢，單獨跑的秒數看 test 與 cpu_vs_gpu")
    val["by_corridor"], val["by_holiday"] = breakdown(pred)
    b1 = bt.load_pred("B1_lookup_norm", "valid")
    b1v = {k: bt.score(b1)[k] for k in ("mae", "mae_day", "mape", "bias")}
    b1c = bt.score(b1.filter(pl.col("hol_ref").str.contains("春節")))
    b1v.update(mae_cny=b1c["mae"], mae_day_cny=b1c["mae_day"])
    b1v["by_corridor"], b1v["by_holiday"] = breakdown(b1)
    J = {"model": NAME, "selection": "valid 全部時段 MAE（5 個種子預測平均後）最小者",
         "best": {"tag": best["tag"], "cfg": best["cfg"], "valid_mae": best["mae"], "valid_mae_day": best["mae_day"]},
         "grid": sorted(grid, key=lambda r: (r["stage"], r["mae"])),
         "valid": val, "baseline_B1_lookup_norm": {"valid": b1v},
         "row_order_check": row_order_check(best["cfg"]), "cpu_vs_gpu": cpu_vs_gpu(best["cfg"]), "env": env_info()}
    write_json(J)
    for p in bt.PRED_DIR.glob(f"{NAME}_*.valid.parquet"):
        p.unlink()
    for p in WORK.glob("*.json"):
        p.unlink()
    WORK.rmdir()
    print(f"已寫 {PARAMS / (NAME + '.json')}；中間預測檔與調參暫存已刪除", flush=True)


def final(split):
    J = json.loads((PARAMS / f"{NAME}.json").read_text())
    if split in J:
        raise SystemExit(f"{split} 已經跑過（規則 4：只跑一次）；要重跑請先手動移除 json 裡的 {split}")
    cfg = J["best"]["cfg"]
    pred, models = run_cfg(NAME, cfg, split, verbose=True)
    rec = summarize(pred, models, split)
    if split == "test":
        rec["by_corridor"], rec["by_holiday"] = breakdown(pred)
        b1 = baseline_nosave("test")
        s = bt.score(b1)
        b1t = {k: s[k] for k in ("mae", "mae_day", "mape", "bias")}
        c = bt.score(b1.filter(pl.col("hol_ref").str.contains("春節")))
        b1t.update(mae_cny=c["mae"], mae_day_cny=c["mae_day"], note="本腳本在記憶體裡重算（m0 的 Lookup(normalize=True)），沒有寫預測檔")
        b1t["by_corridor"], b1t["by_holiday"] = breakdown(b1)
        J["baseline_B1_lookup_norm"]["test"] = b1t
        print(f"  B1_lookup_norm test（記憶體重算）：MAE {b1t['mae']:.2f}（白天 {b1t['mae_day']:.2f}）", flush=True)
    if split == "forecast":
        rec["summary"] = (pred.group_by("corridor", "date").agg(pl.col("tt_hat").min().alias("min_tt"),
                                                              pl.col("tt_hat").max().alias("max_tt"))
                          .sort("corridor", "date").with_columns(pl.col("corridor").cast(pl.Utf8)).to_dicts())
        rec["rows"] = pred.height
    J[split] = rec
    write_json(J)


# ---------------------------------------------------------------- 修正實驗（fixcheck，只用 valid）
FIX_WORK = PARAMS / "_M5_lstm_fixcheck"   # 修正實驗每組設定的結果（寫進 M5_lstm_fixcheck.json 後刪掉）
FIX_WORKERS = 4                            # 同時跑幾個行程（機器有別人在用，比調參少開）
# 每組：名稱、簡短說明、相對選定設定（M5_lstm.json 的 best.cfg）改了哪些鍵
FIX_CFGS = [
    ("cal", "拿掉 7 個認得連假的特徵", dict(feats="cal")),
    ("complete2", "早停改看最後 2 個完整連假", dict(inner="complete2")),
    ("cal_complete2", "拿掉 7 個特徵＋早停看最後 2 個完整連假", dict(feats="cal", inner="complete2")),
    ("cal_complete4", "拿掉 7 個特徵＋早停看最後 4 個完整連假", dict(feats="cal", inner="complete4")),
    ("cal_complete2_do0.3", "拿掉 7 個特徵＋早停看完整連假＋dropout 0.3", dict(feats="cal", inner="complete2", dropout=0.3)),
    ("cal_complete2_wd0.1", "拿掉 7 個特徵＋早停看完整連假＋權重衰減 0.1", dict(feats="cal", inner="complete2", wd=0.1)),
]
FIX_MARGIN, FIX_MIN_WINS = 0.05, 4         # 採用條件（跑之前就定好）
FIX_RULE = (f"採用條件（跑之前就定好）：驗證期合併 MAE 比原版少至少 {FIX_MARGIN} 分，而且 6 個驗證連假裡"
            f"至少 {FIX_MIN_WINS} 個的 MAE 比原版低；有好幾組符合時取合併 MAE 最小的，都不符合就維持原版")
FIX_NOTE = ("published＝正式的 valid 預測（data/preds/M5_lstm.valid.parquet，不重跑），seed_mae、epochs_mean 取自 M5_lstm.json 的 valid。"
            "configs 每組＝base_cfg 改 cfg_diff 的鍵，同樣 5 個種子、6 個驗證連假；評分同 backtest.score"
            "（usable 且有實際值的格子，分鐘；mae_day＝6～21 時出發；n＝評分的格子數）。wins＝MAE 比原版低的驗證連假數；"
            "seed_mae＝單一種子的合併 MAE；epochs_mean＝早停選到的 epoch 數（各 fold、各種子平均，重訓就訓練這麼多個）；"
            "inner_windows＝各 fold 早停用的內層驗證窗口（只改 feats 的那組沒改 inner，就是原版用的窗口）。"
            "loho_mae＝留一連假選擇：每次拿掉一個驗證連假，在原版＋各修正版裡挑其餘 5 個連假合併 MAE 最小的，"
            "用它在拿掉的那個連假上的預測，6 次接起來的合併 MAE；loho_picks＝每次挑到哪一組。")


def fix_summary(pub: pl.DataFrame, cands: list) -> dict:
    """修正實驗的成績與判斷（評分＝bt.score）。pub＝正式的 valid 預測；cands＝[(名稱, 說明, 改了哪些鍵, valid 預測, 其他欄位)]。"""
    cols = ["hol_ref", "hour", "usable", "tt", "tt_hat"]

    def scores(p):
        s, by = bt.score(p), bt.score(p, by=["hol_ref"])
        return {"mae": s["mae"], "mae_day": s["mae_day"], "bias": s["bias"],
                "by_holiday": dict(zip(by["hol_ref"].to_list(), by["mae"].to_list())), "n": s["n"]}

    P = scores(pub)
    configs = []
    for name, label, diff, p, extra in cands:
        s = scores(p)
        assert s["n"] == P["n"] and s["by_holiday"].keys() == P["by_holiday"].keys(), (name, s["n"], P["n"])
        configs.append({"name": name, "label": label, "cfg_diff": diff, **s,
                        "wins": sum(s["by_holiday"][h] < v for h, v in P["by_holiday"].items()), **extra})
    preds = {"published": pub.select(cols), **{c[0]: c[3].select(cols) for c in cands}}
    picks, parts = {}, []
    for h in P["by_holiday"]:                     # 留一連假選擇
        other = {n: bt.score(p.filter(pl.col("hol_ref") != h))["mae"] for n, p in preds.items()}
        picks[h] = min(other, key=other.get)      # 平手時取前面的（原版排第一）
        parts.append(preds[picks[h]].filter(pl.col("hol_ref") == h))
    loho = bt.score(pl.concat(parts))["mae"]
    adoptable = [c["name"] for c in configs if P["mae"] - c["mae"] >= FIX_MARGIN and c["wins"] >= FIX_MIN_WINS]
    best = min((c for c in configs if c["name"] in adoptable), key=lambda c: c["mae"], default=None)
    decision = f"adopt:{best['name']}" if best else "keep"
    print(f"  {'原版':<22s} MAE {P['mae']:.4f}（白天 {P['mae_day']:.4f}，偏差 {P['bias']:+.3f}）", flush=True)
    for c in configs:
        print(f"  {c['name']:<22s} MAE {c['mae']:.4f}（白天 {c['mae_day']:.4f}，偏差 {c['bias']:+.3f}）"
              f" 比原版 {c['mae'] - P['mae']:+.4f}，{c['wins']}/{len(P['by_holiday'])} 個連假比原版好", flush=True)
    print(f"  留一連假選擇的 MAE {loho:.4f}；符合採用條件：{'、'.join(adoptable) or '沒有'} → {decision}", flush=True)
    return {"rule": FIX_RULE, "published": P, "configs": configs, "loho_mae": loho, "loho_picks": picks,
            "adoptable": adoptable, "decision": decision}


def fixcheck():
    """修正實驗（只用 valid）。審查時找到兩個可能的問題：(1) 日特徵裡有 7 個認得出是哪一次連假的特徵（feats＝cal 拿掉）；
    (2) 早停的內層驗證可能用到被訓練截止日切掉一半的窗口（inner＝complete2／4 改用完整窗口）。
    每組設定＝選定設定（M5_lstm.json 的 best.cfg）改一兩個鍵，每組一個子行程（和調參同一個 worker），最多 FIX_WORKERS 個同時跑；
    原版＝正式的 valid 預測（不重跑）。中斷後重跑會跳過已經跑完的設定。
    寫 results/params/M5_lstm_fixcheck.json，再刪掉中間的預測檔（data/preds/M5_lstm_fix_*）和暫存資料夾。"""
    J = json.loads((PARAMS / f"{NAME}.json").read_text())
    base = J["best"]["cfg"]
    pub = bt.load_pred(NAME, "valid")
    assert abs(bt.score(pub)["mae"] - J["best"]["valid_mae"]) < 1e-9, "正式的 valid 預測檔和 M5_lstm.json 的 best 對不上"
    FIX_WORK.mkdir(parents=True, exist_ok=True)
    jobs = []
    for n, _, diff in FIX_CFGS:
        j = {"tag": f"fix_{n}", "stage": "fixcheck", "cfg": dict(base, **diff)}
        wf = FIX_WORK / f"{j['tag']}.json"
        if not (wf.exists() and json.loads(wf.read_text())["cfg"] == j["cfg"]):     # 中斷後重跑：跑完的不重跑
            jobs.append(j)
    print(f"== 修正實驗：{len(jobs)} 組要跑（共 {len(FIX_CFGS)} 組，以選定設定 {J['best']['tag']} 為底）", flush=True)
    run_jobs(jobs, FIX_WORK, FIX_WORKERS)
    cands = []
    for n, label, diff in FIX_CFGS:
        r = json.loads((FIX_WORK / f"fix_{n}.json").read_text())
        cands.append((n, label, diff, bt.load_pred(f"{NAME}_fix_{n}", "valid"),
                      {"seed_mae": [x["mae"] for x in r["seeds"]],
                       "epochs_mean": float(np.mean([f["best_epochs"] for f in r["folds"]])),
                       "inner_windows": {f["holiday"]: f["inner_windows"] for f in r["folds"]}}))
    out = fix_summary(pub, cands)
    v = J["valid"]                                 # 原版的單一種子成績與早停 epoch 數（只讀 json 的 valid）
    out["published"].update(seed_mae=[x["mae"] for x in v["seeds"]],
                            epochs_mean=float(np.mean([f["best_epochs"] for f in v["folds"]])))
    out = {"model": NAME, "base_cfg": base, **out, "note": FIX_NOTE}
    (PARAMS / f"{NAME}_fixcheck.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    for n, _, _ in FIX_CFGS:
        (bt.PRED_DIR / f"{NAME}_fix_{n}.valid.parquet").unlink()
    for wf in FIX_WORK.glob("*.json"):
        wf.unlink()
    FIX_WORK.rmdir()
    print(f"已寫 {PARAMS / (NAME + '_fixcheck.json')}；中間預測檔與暫存已刪除", flush=True)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "tune"
    if mode == "worker":
        worker(sys.argv[2])
    elif mode == "tune":
        tune([int(x) for x in sys.argv[2:]] or [1, 2, 3, 4])
    elif mode == "finalize":
        finalize()
    elif mode in ("test", "forecast"):
        final(mode)
    elif mode == "fixcheck":
        fixcheck()
    else:
        raise SystemExit(f"未知模式 {mode}")
