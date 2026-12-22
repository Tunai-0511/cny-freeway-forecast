"""第 6 階：混合專家（Mixture of Experts, MoE），在 GPU 上訓練。

白話：連假的每一天，八條路線各有一條「24 小時行車時間曲線」。這些曲線大致分成幾種型態
（平常型、南下早上塞、收假北上下午塞……）。MoE 請 K 位「專家」各自負責一種情況，
再請一位「分派員」（門控網路）看日曆決定「這一天該聽哪幾位專家、各聽幾成」，
最後的預測＝各專家預測曲線的加權平均（權重＝門控網路輸出的 softmax 機率）。
1991 年 Jacobs、Jordan、Nowlan、Hinton 提出，現在 Mixtral、DeepSeek 等大型語言模型也用同樣的想法。

單位：一個樣本＝（路線, 日期）的一整天，輸出 24 個出發小時的值（一次預測整條曲線）。
輸入：features.DAY_COLS（日曆、連假位置、春節對齊、參考水準 ref_mid 的對數…共 33 個）＋路線 one-hot（8 個），
      全部是約 4 個月（119 天）前就知道的；不用任何當天或前幾天的實際車況，也不用測試日的 k-means 型態。
      輸入先用「該 fold 訓練日」的平均與標準差做標準化（z 分數）。feats=noref 時拿掉 ref_mid 的對數（調參用）；
      feats=cal 時拿掉 features.INSTANCE_COLS（7 個「認得出是哪一次連假」的特徵，修正實驗用）。
專家 k：小型多層感知器（41 → H 個 ReLU 神經元 → 24），H＝0 時是線性層。輸出在「依路線標準化」的尺度，
      再換回原尺度：目標 ＝ μ[路線, 小時] ＋ σ[路線] × 專家輸出（μ、σ 用該 fold 訓練日計算）。
門控：41 → 32 個 ReLU → K，softmax 得到 K 個權重。
學法（valid 上比較）：
  direct       直接學 y ＝ ln(行車時間 ÷ 自由車流時間)
  resid        學查表基準 B1_lookup_norm 的殘差：訓練列的基準＝Lookup(normalize=True).oof(train)（留一連假），
               測試列＝Lookup(normalize=True) 在 train 上 fit 後 predict(test)；預測＝基準＋MoE 預測的殘差。
    rinit=mean 專家從「各 k-means 群的平均殘差」出發（μ＝各路線各小時的平均殘差）
    rinit=zero 專家從 0 出發、μ＝0：起點就是查表本身

訓練（每個 fold 各自做，只用該 fold 的訓練資料）：
  1. k-means：把每個訓練日的 24 小時 y 曲線依路線標準化（減掉該路線各小時平均、除以該路線標準差），
     分成 K 群；群的編號依「群中心白天 6～21 時的平均」由低（不塞）到高（塞）排序。
     專家 k 的初始輸出＝第 k 群成員「目標值」的平均曲線（direct 時就是群中心；resid＋rinit=mean 時是該群的平均殘差；
     rinit=zero 時是 0），做法是把專家最後一層的權重設 0、偏差設成這條曲線。km_init=False 是對照組：隨機初始化、門控不預訓練。
  2. 門控預訓練：用交叉熵把門控訓練成「看日曆猜 k-means 群」的分類器（k-means 標籤只用訓練日）。
  3. 整體微調：L1 損失（loss=min：分鐘的絕對誤差；loss=log：ln 比值的絕對誤差），
     可加「平均門控權重的熵」正則（bal），避免所有日子都擠到同一位專家；AdamW（權重衰減 wd，只衰減權重矩陣）。
  4. 早停：內層驗證＝訓練資料裡時間最後的 2 個連假窗口（不碰 valid／test 的連假），用分鐘 MAE；
     （這是 inner=last2；修正實驗另比 inner=complete2／complete4：最後 2／4 個「完整」窗口，窗口最後一天 ≤ 訓練截止日，和 M4 同規則）
     第 0 個 epoch（只有初始化＋門控預訓練）也是候選。每個種子各自記最佳 epoch，
     再用全部訓練資料、同一個種子重訓到各自的最佳 epoch（refit）。
  5. 5 個種子（0～4）一起在 GPU 上訓練（參數多一個「種子」維度，彼此獨立）；正式預測＝5 個種子的 y 預測平均。

額外輸出（給報告畫「MoE 門控權重」圖）：
  data/preds/M6_moe_gates.{valid,test,forecast}.parquet  每（路線, 日期）的 gate_0…gate_{K-1}（5 種子平均）
  results/params/M6_moe_experts.json                     forecast fold 每位專家的平均輸出曲線與成員組成
  專家編號對齊：每個種子各自用匈牙利法，依「訓練日門控權重和各 k-means 群成員的相關係數」把專家配到群，
  對齊後才做 5 種子平均（零起點的專家一開始輸出都一樣，編號只靠門控預訓練綁定，微調後可能漂移，所以要明確對齊）。

用法：python -I pipeline/m6_moe.py tune       # 在 valid 上調參（中斷可續跑），寫 results/params/M6_moe.json
      python -I pipeline/m6_moe.py valid      # 用選定參數重跑 valid（正式預測檔＋門控檔）
      python -I pipeline/m6_moe.py test       # 用選定參數跑測試集（只跑一次）
      python -I pipeline/m6_moe.py forecast   # 2027 春節＋各專家的平均輸出與成員組成（M6_moe_experts.json）
      python -I pipeline/m6_moe.py fixcheck   # 修正實驗（只用 valid）：選定參數改 feats／inner／K 幾組，和正式版比，
                                              # 依事先定好的採用條件判斷，寫 results/params/M6_moe_fixcheck.json、刪中間檔
"""
import json
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
import polars as pl
import torch
from scipy.optimize import linear_sum_assignment
from sklearn.cluster import KMeans

sys.path.insert(0, str(Path(__file__).resolve().parent))
import backtest as bt  # noqa: E402  （backtest 會先設好 OMP_NUM_THREADS=8）
import features as ft  # noqa: E402
from common import DATA, RESULTS  # noqa: E402
from m0_baselines import Lookup  # noqa: E402

torch.set_num_threads(8)
DEV = torch.device("cuda" if torch.cuda.is_available() else "cpu")
NAME = "M6_moe"
PARAMS = RESULTS / "params"
SEEDS = (0, 1, 2, 3, 4)
FEAT = ft.DAY_COLS + ft.CORR_COLS
CODES = ft.CODES
NC = len(CODES)
DAYH = slice(6, 22)          # 白天 6～21 時
MIN_HOURS = 18               # 一天至少 18 個小時有目標值才拿去做 k-means

BASE = dict(mode="resid", rinit="mean", scope="win", feats="all", K=6, H=32, Hg=32, lr=3e-3, wd=0.1, bal=0.01,
            drop=0.0, loss="min", nb=5, pre_ep=60, max_ep=300, patience=30, refit=True, km_init=True,
            inner="last2")      # 早停的內層驗證：last2＝最後 2 個窗口（依開始日）；complete2／complete4＝最後 2／4 個完整窗口
FEATS = {"all": FEAT, "noref": [c for c in FEAT if c != "ref_mid_log"],   # noref：不給 ref_mid 的對數
         "cal": [c for c in FEAT if c not in ft.INSTANCE_COLS]}           # cal：拿掉 7 個認得出是哪一次連假的特徵
assert len(FEATS["cal"]) == len(FEAT) - len(ft.INSTANCE_COLS)
INNER = {"last2": None, "complete2": 2, "complete4": 4}     # inner 的值 → 取最後幾個完整窗口（None＝last2）


def complete_windows(train_end, n: int) -> list[str]:
    """和 m4_lgbm.inner_valid_holidays 同規則：folds.csv 裡窗口最後一天 ≤ 訓練截止日的連假，依開始日排序取最後 n 個。"""
    f = pl.read_csv(DATA / "folds.csv", try_parse_dates=True)
    return f.filter(pl.col("win_end") <= train_end).sort("win_start").tail(n)["holiday"].to_list()

_OOF: dict = {}              # 查表的留一連假值只跟訓練資料有關，同一個 fold 的不同設定共用


def lookup_oof(train: pl.DataFrame, key) -> np.ndarray:
    if key not in _OOF:
        _OOF[key] = Lookup(normalize=True).oof(train)
    return _OOF[key]


def day_table(df: pl.DataFrame, values: list[str]):
    """每（路線, 日期）一列：日特徵 FEAT 與說明用欄位；values 裡的每個逐時欄位攤成 (天數, 24)，缺的小時 NaN。"""
    d = ft.day_frame(df)
    info = ["ff", "hol_ref", "day_type", "pos_key", "direction"]     # cny 已在 FEAT（0／1）
    days = (d.group_by("corridor", "date").agg([pl.col(c).first() for c in FEAT + info])
            .sort("corridor", "date"))
    key = days.select("corridor", "date").with_row_index("_d")
    r = d.select("corridor", "date", "hour", *values).join(key, on=["corridor", "date"], how="left")
    di, hi = r["_d"].to_numpy(), r["hour"].to_numpy().astype(int)
    arr = {}
    for v in values:
        a = np.full((days.height, 24), np.nan)
        a[di, hi] = r[v].cast(pl.Float64).fill_null(np.nan).to_numpy()
        arr[v] = a
    return days, arr


def corr_stats(T: np.ndarray, ci: np.ndarray):
    """依路線標準化用的統計量：μ[路線, 小時]、σ[路線]。"""
    mu, sg = np.zeros((NC, 24)), np.ones(NC)
    for c in range(NC):
        m = ci == c
        if not m.any():
            continue
        with np.errstate(all="ignore"):
            mu[c] = np.nan_to_num(np.nanmean(T[m], axis=0))
            s = np.nanstd(T[m] - mu[c])
        sg[c] = s if np.isfinite(s) and s > 1e-6 else 1.0
    return mu, sg


# ---------------------------------------------------------------- 網路（5 個種子疊成一個批次，參數多一個種子維度 S）
def init_params(K, D, H, Hg, init_z, km_init, seeds):
    P = {}
    for s in seeds:
        g = torch.Generator().manual_seed(10_007 + s)
        p = {}
        if H > 0:
            p["W1"] = torch.randn(K, D, H, generator=g) * (2.0 / D) ** 0.5
            p["b1"] = torch.zeros(K, H)
            p["W2"] = torch.zeros(K, H, 24) if km_init else torch.randn(K, H, 24, generator=g) * (1.0 / H) ** 0.5 * 0.1
        else:
            p["W"] = torch.zeros(K, D, 24) if km_init else torch.randn(K, D, 24, generator=g) * (1.0 / D) ** 0.5 * 0.1
        p["b2"] = torch.tensor(init_z, dtype=torch.float32) if km_init else torch.zeros(K, 24)
        if Hg > 0:
            p["G1"] = torch.randn(D, Hg, generator=g) * (2.0 / D) ** 0.5
            p["gb1"] = torch.zeros(Hg)
            p["G2"] = torch.randn(Hg, K, generator=g) * (1.0 / Hg) ** 0.5 * 0.1
        else:
            p["G2"] = torch.randn(D, K, generator=g) * (1.0 / D) ** 0.5 * 0.1
        p["gb2"] = torch.zeros(K)
        for k, v in p.items():
            P.setdefault(k, []).append(v)
    return {k: torch.stack(v).to(DEV).requires_grad_(True) for k, v in P.items()}


def forward(P, X, drop=0.0, train=False):
    """X：(S, B, D)。回傳 z（S, B, 24，標準化尺度的混合輸出）、門控權重 g（S, B, K）、門控 logit、各專家輸出 o（S, K, B, 24）。"""
    if "W1" in P:
        h = torch.relu(torch.einsum("sbd,skdh->skbh", X, P["W1"]) + P["b1"][:, :, None, :])
        if train and drop > 0:
            h = torch.nn.functional.dropout(h, drop, True)
        o = torch.einsum("skbh,skho->skbo", h, P["W2"]) + P["b2"][:, :, None, :]
    else:
        o = torch.einsum("sbd,skdo->skbo", X, P["W"]) + P["b2"][:, :, None, :]
    if "G1" in P:
        gh = torch.relu(torch.einsum("sbd,sdh->sbh", X, P["G1"]) + P["gb1"][:, None, :])
        logit = torch.einsum("sbh,shk->sbk", gh, P["G2"]) + P["gb2"][:, None, :]
    else:
        logit = torch.einsum("sbd,sdk->sbk", X, P["G2"]) + P["gb2"][:, None, :]
    g = torch.softmax(logit, -1)
    z = torch.einsum("sbk,skbo->sbo", g, o)
    return z, g, logit, o


class MoE:
    """回測框架用的模型：fit(train) → predict(test)。"""

    def __init__(self, fold=None, keep=False, **cfg):
        self.cfg = {**BASE, **cfg}
        self.fold = fold
        self.keep = keep            # 留下訓練日的門控與專家輸出（給 experts.json 用）

    # ---------- 資料
    def _prep_train(self, train: pl.DataFrame):
        c = self.cfg
        if c["mode"] == "resid":
            key = self.fold["train_end"] if self.fold else (str(train["date"].max()), train.height)
            train = train.with_columns(pl.Series("_b", lookup_oof(train, key)))
            self.lk = Lookup(normalize=True)
            self.lk.fit(train)
        else:
            train = train.with_columns(pl.lit(0.0).alias("_b"))
        tr = train if c["scope"] == "all" else train.filter(pl.col("hol_ref").is_not_null())
        days, A = day_table(tr, ["y", "_b"])
        self.feat = FEATS[c["feats"]]
        X = days.select(self.feat).to_numpy().astype(np.float64)
        self.x_mu, sd = X.mean(0), X.std(0)
        self.x_sd = np.where(sd > 1e-9, sd, np.inf)        # 訓練期沒有變化的欄位 → 標準化後一律 0
        Y, B = A["y"], np.nan_to_num(A["_b"])
        T = Y - B
        M = ~np.isnan(T)
        ci = days["corridor"].to_physical().to_numpy().astype(int)
        self.mu, self.sg = corr_stats(T, ci)
        zero = c["mode"] == "resid" and c["rinit"] == "zero"
        if zero:                                          # 起點＝查表本身：不加位移，專家從 0 修正出發
            self.mu = np.zeros_like(self.mu)
        # k-means：每個訓練日的 y 曲線，依路線標準化（缺的小時補 0＝該路線該小時的平均）
        muy, sgy = corr_stats(Y, ci)
        Zy = np.nan_to_num((Y - muy[ci]) / sgy[ci][:, None])
        full = M.sum(1) >= MIN_HOURS
        K = c["K"]
        km = KMeans(K, n_init=10, random_state=0).fit(Zy[full])
        order = np.argsort(km.cluster_centers_[:, DAYH].mean(1))     # 群編號：白天平均由低到高
        relabel = np.empty(K, int)
        relabel[order] = np.arange(K)
        lab = np.full(days.height, -1)
        lab[full] = relabel[km.labels_]
        Z = (T - self.mu[ci]) / self.sg[ci][:, None]
        init = np.zeros((K, 24))
        for k in range(K if not zero else 0):
            with np.errstate(all="ignore"):
                init[k] = np.nan_to_num(np.nanmean(Z[lab == k], axis=0))
        self.km_centers = km.cluster_centers_[order]
        self.km_muy, self.km_sgy = muy, sgy
        # 內層驗證：inner=last2 ＝訓練資料裡時間最後的 2 個連假窗口（依開始日；可能是被訓練截止日切掉一半的窗口）；
        # inner=complete2／complete4 ＝最後 2／4 個完整窗口（和 M4 同規則）
        n_complete = INNER[c["inner"]]
        if n_complete is None:
            ws = (tr.filter(pl.col("hol_ref").is_not_null()).group_by("hol_ref").agg(pl.col("date").min().alias("d0"))
                  .sort("d0"))
            self.inner_val = ws["hol_ref"].to_list()[-2:]
        else:
            train_end = self.fold["train_end"] if self.fold else train["date"].max()
            self.inner_val = complete_windows(train_end, n_complete)
            present = set(tr["hol_ref"].drop_nulls().unique().to_list())
            assert len(self.inner_val) == n_complete and all(h in present for h in self.inner_val), \
                (self.inner_val, "內層驗證的窗口不在訓練資料裡")
        val = days["hol_ref"].is_in(self.inner_val).fill_null(False).to_numpy()
        self.days, self.lab = days, lab
        t = lambda a, dt=torch.float32: torch.tensor(a, dtype=dt, device=DEV)  # noqa: E731
        self.D = dict(X=t((X - self.x_mu) / self.x_sd), Y=t(np.nan_to_num(Y)), B=t(B), M=t(M),
                      ci=t(ci, torch.long), ff=t(days["ff"].to_numpy()), lab=t(lab, torch.long),
                      mu=t(self.mu), sg=t(self.sg))
        return init, val

    # ---------- 訓練
    def _loss(self, P, idx, train=True):
        """idx：(S, B) 每個種子自己的一批天。回傳每個種子的損失 (S,)。"""
        c, D = self.cfg, self.D
        z, g, _, _ = forward(P, D["X"][idx], c["drop"], train)
        ci = D["ci"][idx]
        pred = D["B"][idx] + D["mu"][ci] + D["sg"][ci][..., None] * z
        M, Y = D["M"][idx], D["Y"][idx]
        if c["loss"] == "min":
            ff = D["ff"][idx][..., None]
            err = ff * (pred.exp() - Y.exp()).abs() / self.ff_mean
        else:
            err = (pred - Y).abs()
        l1 = (err * M).sum((1, 2)) / M.sum((1, 2)).clamp(min=1)
        gm = g.mean(1)
        ent = -(gm * (gm + 1e-9).log()).sum(-1)
        return l1 - c["bal"] * ent

    @torch.no_grad()
    def _mae_min(self, P, rows):
        """rows：一組天的索引（所有種子共用）。回傳每個種子的分鐘 MAE (S,)。"""
        D = self.D
        X = D["X"][rows].expand(len(SEEDS), -1, -1)
        z, *_ = forward(P, X)
        ci = D["ci"][rows]
        pred = D["B"][rows] + D["mu"][ci] + D["sg"][ci][:, None] * z
        err = D["ff"][rows][:, None] * (pred.exp() - D["Y"][rows].exp()).abs() * D["M"][rows]
        return err.sum((1, 2)) / D["M"][rows].sum()

    def _batches(self, rows, gen):
        S, n = len(SEEDS), len(rows)
        bs = -(-n // self.cfg["nb"])                     # 每個 epoch 固定 nb 批
        perm = torch.argsort(torch.rand(S, n, device=DEV, generator=gen), dim=1)
        perm = rows[perm]
        for i in range(0, n, bs):
            yield perm[:, i:i + bs]

    def _pretrain_gate(self, P, rows, gen):
        c, D = self.cfg, self.D
        rows = rows[D["lab"][rows] >= 0]
        gp = [P[k] for k in ("G1", "gb1", "G2", "gb2") if k in P]
        opt = torch.optim.Adam(gp, lr=c["lr"])
        for _ in range(c["pre_ep"]):
            for idx in self._batches(rows, gen):
                _, _, logit, _ = forward(P, D["X"][idx])
                loss = torch.nn.functional.cross_entropy(logit.reshape(-1, logit.shape[-1]), D["lab"][idx].reshape(-1),
                                                         reduction="sum") / idx.shape[1]
                opt.zero_grad(set_to_none=True)
                loss.backward()
                opt.step()

    @torch.no_grad()
    def _gate_acc(self, P, rows):
        rows = rows[self.D["lab"][rows] >= 0]
        if len(rows) == 0:
            return float("nan")
        _, g, _, _ = forward(P, self.D["X"][rows].expand(len(SEEDS), -1, -1))
        return (g.argmax(-1) == self.D["lab"][rows]).float().mean().item()

    def _train(self, init, rows, val_rows=None, n_ep=None):
        """val_rows 給了 → 早停，回傳 (每個種子的最佳參數, 最佳 epoch)；n_ep 給了 → 每個種子訓練到各自的 epoch 數。"""
        c = self.cfg
        P = init_params(c["K"], self.D["X"].shape[1], c["H"], c["Hg"], init, c["km_init"], SEEDS)
        gen = torch.Generator(device=DEV).manual_seed(1234)
        if c["km_init"]:
            self._pretrain_gate(P, rows, gen)
        acc = self._gate_acc(P, val_rows if val_rows is not None else rows) if c["km_init"] else float("nan")
        decay = [P[k] for k in ("W1", "W2", "W", "G1", "G2") if k in P]
        other = [P[k] for k in ("b1", "b2", "gb1", "gb2") if k in P]
        opt = torch.optim.AdamW([{"params": decay, "weight_decay": c["wd"]}, {"params": other, "weight_decay": 0.0}],
                                lr=c["lr"])
        S = len(SEEDS)
        snap = {k: v.detach().clone() for k, v in P.items()}    # epoch 0（只有初始化＋門控預訓練）也是候選
        best = self._mae_min(P, val_rows) if n_ep is None else torch.full((S,), float("inf"), device=DEV)
        best_ep = torch.zeros(S, dtype=torch.long, device=DEV)
        bad = torch.zeros(S, dtype=torch.long, device=DEV)
        last = c["max_ep"] if n_ep is None else int(n_ep.max())
        for ep in range(1, last + 1):
            for idx in self._batches(rows, gen):
                loss = self._loss(P, idx).sum()
                opt.zero_grad(set_to_none=True)
                loss.backward()
                opt.step()
            with torch.no_grad():
                if n_ep is None:
                    v = self._mae_min(P, val_rows)
                    imp = v < best - 1e-6
                    best = torch.where(imp, v, best)
                    best_ep = torch.where(imp, torch.full_like(best_ep, ep), best_ep)
                    bad = torch.where(imp, torch.zeros_like(bad), bad + 1)
                else:
                    imp = n_ep == ep
                for k in P:
                    snap[k][imp] = P[k][imp]
            if n_ep is None and bool((bad >= c["patience"]).all()):
                break
        return snap, best_ep, best, acc

    def fit(self, train):
        c = self.cfg
        init, val = self._prep_train(train)
        n = self.D["X"].shape[0]
        self.ff_mean = float(self.D["ff"].mean())
        all_rows = torch.arange(n, device=DEV)
        val_rows = torch.tensor(np.where(val)[0], device=DEV)
        tr_rows = torch.tensor(np.where(~val)[0], device=DEV)
        P, best_ep, best, acc = self._train(init, tr_rows, val_rows)
        self.info = {"best_ep": best_ep.tolist(), "inner_mae": [round(x, 4) for x in best.tolist()],
                     "gate_acc_inner": acc, "inner_val": self.inner_val, "n_days": n}
        if c["refit"]:
            P, *_ = self._train(init, all_rows, n_ep=best_ep)
        self.P = P
        self.align = self._alignment()
        if self.keep:
            self._keep_train_info()

    @torch.no_grad()
    def _gates_experts(self, X):
        z, g, _, o = forward(self.P, torch.tensor(X, dtype=torch.float32, device=DEV).expand(len(SEEDS), -1, -1))
        return z.cpu().numpy(), g.cpu().numpy(), o.cpu().numpy()

    @torch.no_grad()
    def _alignment(self):
        """種子之間的專家編號是否一致（用訓練日的門控權重檢查），並決定門控檔要怎麼對齊。
        對齊基準＝和種子無關的 k-means 標籤：每個種子各自算「門控權重 × 各群成員（0／1）」的相關係數矩陣，
        用匈牙利法把專家配到群（kmeans_perm），門控權重檔與 M6_moe_experts.json 照這個對應把編號對齊後才做 5 種子平均。
        另外記錄種子之間直接比較的結果（以種子 0 為準）：
          identity／agree   「權重最大的專家」交叉表的匈牙利法最佳對應是否為恆等排列、一致比例
          corr_identity     門控權重相關係數矩陣的匈牙利法最佳對應是否為恆等排列；corr_diag 為配對後的相關係數"""
        _, g, _, _ = forward(self.P, self.D["X"].expand(len(SEEDS), -1, -1))
        g = g.cpu().numpy()
        a = g.argmax(-1)
        K = self.cfg["K"]
        out = {"identity": [], "agree": [], "corr_identity": [], "corr_diag": [],
               "kmeans_perm": [], "kmeans_identity": [], "kmeans_corr": []}
        for s in range(1, len(SEEDS)):
            conf = np.zeros((K, K))
            np.add.at(conf, (a[0], a[s]), 1)
            r, cidx = linear_sum_assignment(-conf)
            out["identity"].append(bool((cidx[np.argsort(r)] == np.arange(K)).all()))
            out["agree"].append(float((a[0] == a[s]).mean()))
            if K > 1:
                with np.errstate(all="ignore"):
                    C = np.nan_to_num(np.corrcoef(g[0].T, g[s].T)[:K, K:])
                r, cidx = linear_sum_assignment(-C)
                pm = cidx[np.argsort(r)]
            else:
                C, pm = np.ones((1, 1)), np.arange(1)
            out["corr_identity"].append(bool((pm == np.arange(K)).all()))
            out["corr_diag"].append(np.round(C[np.arange(K), pm], 3).tolist())
        lab = self.lab
        sel = lab >= 0
        L = np.eye(K)[lab[sel]]
        perm = []
        for s in range(len(SEEDS)):
            if K > 1:
                with np.errstate(all="ignore"):
                    C = np.nan_to_num(np.corrcoef(L.T, g[s][sel].T)[:K, K:])     # 列＝群 j，欄＝專家 i
                r, cidx = linear_sum_assignment(-C)
                pm = cidx[np.argsort(r)]                                        # 群 j → 這個種子的專家 pm[j]
            else:
                C, pm = np.ones((1, 1)), np.arange(1)
            perm.append(pm)
            out["kmeans_perm"].append(pm.tolist())
            out["kmeans_identity"].append(bool((pm == np.arange(K)).all()))
            out["kmeans_corr"].append(np.round(C[np.arange(K), pm], 3).tolist())
        self.perm = np.stack(perm)          # (S, K)：對齊後的第 j 位專家＝種子 s 的第 perm[s, j] 位
        return out

    def _aligned(self, g):
        """g：(S, 天, K) 的門控權重 → 依 self.perm 對齊專家編號。"""
        return np.stack([g[s][:, self.perm[s]] for s in range(g.shape[0])])

    def _keep_train_info(self):
        Xs = self.D["X"].cpu().numpy()
        z, g, o = self._gates_experts(Xs)
        self.train_gate = self._aligned(g).mean(0)             # (天, K)，對齊專家編號後的 5 種子平均
        self.train_expert = np.stack([o[s][self.perm[s]] for s in range(o.shape[0])]).mean(0)   # (K, 天, 24)，標準化尺度
        self.train_Y = self.D["Y"].cpu().numpy()
        self.train_M = self.D["M"].cpu().numpy()
        self.train_B = self.D["B"].cpu().numpy()

    def n_params(self):
        return int(sum(v[0].numel() for v in self.P.values()))

    # ---------- 預測
    def predict(self, test):
        c = self.cfg
        days, _ = day_table(test, [])
        X = (days.select(self.feat).to_numpy().astype(np.float64) - self.x_mu) / self.x_sd
        z, g, _ = self._gates_experts(X)                       # z：(S, 天, 24)
        ci = days["corridor"].to_physical().to_numpy().astype(int)
        T = self.mu[ci][None] + self.sg[ci][None, :, None] * z  # 每個種子的目標值預測（y 或殘差）
        key = days.select("corridor", "date").with_row_index("_d")
        t = (test.select("corridor", "date", "hour").with_row_index("_i")
             .join(key, on=["corridor", "date"], how="left").sort("_i"))
        di, hi = t["_d"].to_numpy(), t["hour"].to_numpy().astype(int)
        base = self.lk.predict(test) if c["mode"] == "resid" else np.zeros(test.height)
        self.base = base
        self.seed_preds = T[:, di, hi] + base[None, :]         # (S, 列)
        gm = self._aligned(g).mean(0)
        self.gates = days.select("corridor", "date", "hol_ref").with_columns(
            [pl.Series(f"gate_{k}", gm[:, k]) for k in range(c["K"])])
        return self.seed_preds.mean(0)


# ---------------------------------------------------------------- 回測、評分
def run_split(cfg, split, name, keep=False):
    models = []

    def make(f):
        m = MoE(fold=f, keep=keep, **cfg)
        models.append(m)
        return m

    p = bt.run(name, make, split, verbose=False)
    return p, models


def seed_scores(p, models):
    sp = np.concatenate([m.seed_preds for m in models], axis=1)
    out = []
    for s in range(sp.shape[0]):
        q = p.with_columns(pl.Series("y_hat", sp[s])).with_columns((pl.col("ff") * pl.col("y_hat").exp()).alias("tt_hat"))
        sc = bt.score(q)
        out.append({"seed": SEEDS[s], "mae": sc["mae"], "mae_day": sc["mae_day"]})
    return out


def summarize(p, models):
    s = bt.score(p)
    cny = bt.score(p.filter(pl.col("hol_ref").str.contains("春節")))
    ss = seed_scores(p, models)
    maes = [x["mae"] for x in ss]
    return {"mae": s["mae"], "mae_day": s["mae_day"], "mape": s["mape"], "bias": s["bias"],
            "cny_mae": cny["mae"], "cny_mae_day": cny["mae_day"],
            "seed_mae_mean": float(np.mean(maes)), "seed_mae_min": float(np.min(maes)), "seed_mae_max": float(np.max(maes)),
            "seed_mae_day_mean": float(np.mean([x["mae_day"] for x in ss])),
            "fit_sec": float(p["fit_sec"][0]), "pred_sec": float(p["pred_sec"][0]),
            "n_params_per_seed": models[0].n_params(),
            "best_ep": [m.info["best_ep"] for m in models],
            "gate_acc_inner": [round(m.info["gate_acc_inner"], 3) for m in models],
            "align_identity": all(all(m.align["identity"]) for m in models),
            "align_agree_min": float(min(min(m.align["agree"]) for m in models)),
            "align_corr_identity_rate": float(np.mean([x for m in models for x in m.align.get("corr_identity", [True])])),
            "align_kmeans_identity_rate": float(np.mean([x for m in models for x in m.align.get("kmeans_identity", [True])])),
            "align_corr_diag_mean": (np.mean([np.mean(m.align["corr_diag"], axis=0) for m in models], axis=0).round(3).tolist()
                                     if "corr_diag" in models[0].align else None)}


def write_gates(models, split):
    g = pl.concat([m.gates for m in models], how="vertical")
    g.write_parquet(bt.PRED_DIR / f"{NAME}_gates.{split}.parquet")
    return g


def load_params():
    return json.loads((PARAMS / f"{NAME}.json").read_text())


def save_params(d):
    PARAMS.mkdir(parents=True, exist_ok=True)
    (PARAMS / f"{NAME}.json").write_text(json.dumps(d, ensure_ascii=False, indent=1, default=str))


# ---------------------------------------------------------------- 列順序檢查（規則 5）
def check_order():
    """把測試列打亂順序後 predict，結果應該跟著換順序。"""
    f = bt.folds("valid")[3]
    train, test = bt.fold_data(f)
    m = MoE(fold=f, **{**BASE, "max_ep": 5, "pre_ep": 2})
    m.fit(train)
    p1 = m.predict(test)
    perm = np.random.default_rng(0).permutation(test.height)
    p2 = m.predict(test[perm])
    diff = float(np.abs(p2 - p1[perm]).max())
    print(f"列順序檢查（{f['holiday']}，打亂 {test.height} 列）：最大差 {diff:.2e}", flush=True)
    assert diff < 1e-6, "打亂順序後預測沒有跟著換"
    return diff


# ---------------------------------------------------------------- 調參
def tune():
    """在 valid 上調參（座標下降：一次改一個方向，保留目前最好的設定）。
    中斷後重跑會續跑：已經跑過的設定直接從 M6_moe.json 的 grid 讀回，不重算。"""
    diff = check_order()
    f = PARAMS / f"{NAME}.json"
    prev = json.loads(f.read_text()) if f.exists() else {}
    grid = prev.get("grid", []) if prev.get("status") == "tuning" else []
    done = {json.dumps({k: r.get(k, BASE[k]) for k in BASE}, sort_keys=True): r for r in grid}
    state = {"best": None}

    def trial(tag, **over):
        cfg = {**(state["best"] or BASE), **over}
        key = json.dumps(cfg, sort_keys=True)
        if key in done:
            return done[key]
        name = f"{NAME}_t{len(grid):02d}"
        t0 = time.time()
        p, models = run_split(cfg, "valid", name)
        r = {"trial": name, "stage": tag, **{k: cfg[k] for k in BASE}, **summarize(p, models),
             "per_holiday": {h["hol_ref"]: round(h["mae"], 3) for h in bt.score(p, by=["hol_ref"]).iter_rows(named=True)},
             "wall_sec": time.time() - t0}
        grid.append(r)
        done[key] = r
        rv = cfg["mode"] if cfg["mode"] == "direct" else f"resid-{cfg['rinit']}"
        print(f"  {name} [{tag:<8s}] {rv:<11s} {cfg['scope']:<3s} {cfg['feats']:<5s} K={cfg['K']:<2d} H={cfg['H']:<2d} "
              f"lr={cfg['lr']:<6g} wd={cfg['wd']:<4g} bal={cfg['bal']:<4g} drop={cfg['drop']:<3g} {cfg['loss']} "
              f"km={int(cfg['km_init'])} refit={int(cfg['refit'])} │ MAE {r['mae']:.3f}（白天 {r['mae_day']:.3f}，春節 {r['cny_mae']:.3f}）"
              f" 單種子 {r['seed_mae_mean']:.3f}［{r['seed_mae_min']:.3f}～{r['seed_mae_max']:.3f}］ {r['wall_sec']:.0f}s", flush=True)
        save_params({"status": "tuning", "grid": grid, "order_check_max_diff": diff})
        return r

    def pick(rows):
        return min(rows, key=lambda r: r["mae"])

    def cfg_of(r):
        return {k: r.get(k, BASE[k]) for k in BASE}   # 舊版 grid 沒有 inner 欄（當時固定 last2＝BASE 預設）

    def family(r):
        return "direct" if r["mode"] == "direct" else "resid"

    # 1. 學法（直接學 y／學查表殘差：專家從各群平均殘差出發 or 從 0 出發）× 訓練範圍（只用連假窗口／全部日子）
    trial("mode", mode="direct", scope="win")
    trial("mode", mode="direct", scope="all")
    trial("mode", mode="resid", rinit="mean", scope="win")
    trial("mode", mode="resid", rinit="zero", scope="win")
    state["best"] = cfg_of(pick([r for r in grid if family(r) == "resid"]))
    trial("mode", scope="all")
    best_by = {fam: pick([r for r in grid if family(r) == fam]) for fam in ("direct", "resid")}
    # 2. 損失：分鐘 L1（和評分一致） vs ln 比值的 L1（只在殘差學法上比）
    state["best"] = cfg_of(best_by["resid"])
    trial("loss", loss="log")
    best_by["resid"] = pick([r for r in grid if family(r) == "resid"])
    # 3. 專家數 K（K=1＝沒有混合、只有一個網路的對照；兩種學法都做）
    for fam, Ks in (("direct", (1, 10)), ("resid", (1, 3, 10))):
        state["best"] = cfg_of(best_by[fam])
        for K in Ks:
            trial("K", K=K)
        best_by[fam] = pick([r for r in grid if family(r) == fam])
    # 4. 之後只在比較好的學法上細調：專家大小（0＝線性專家）、特徵集、學習率、權重衰減、門控熵正則
    for key, vals in (("H", (0, 64)), ("feats", ("noref",)), ("lr", (1e-3, 1e-2)), ("wd", (1.0, 3.0)),
                      ("bal", (0.0, 0.1))):
        state["best"] = cfg_of(pick(grid))
        for v in vals:
            trial(key, **{key: v})
    # 5. 對照：不用 k-means 初始化（專家隨機初始化、門控不預訓練）
    state["best"] = cfg_of(pick(grid))
    trial("ablation", km_init=False)
    best = pick(grid)
    best_cfg = cfg_of(best)
    print("選定：", best_cfg, f"MAE {best['mae']:.3f}（白天 {best['mae_day']:.3f}）", flush=True)
    # 用選定參數重跑一次，存成正式名稱（含門控權重檔）
    p, models = run_split(best_cfg, "valid", NAME)
    final_s = summarize(p, models)
    write_gates(models, "valid")
    print(f"  {NAME} valid：MAE {final_s['mae']:.3f}（白天 {final_s['mae_day']:.3f}，春節 {final_s['cny_mae']:.3f}）"
          f" 單種子 {final_s['seed_mae_mean']:.3f}［{final_s['seed_mae_min']:.3f}～{final_s['seed_mae_max']:.3f}］", flush=True)
    best_by = {fam: pick([r for r in grid if family(r) == fam]) for fam in ("direct", "resid")}
    save_params({"status": "tuned", "best": best_cfg, "best_trial": best["trial"], "valid": final_s,
                 "valid_seeds": seed_scores(p, models), "best_by_mode": best_by, "grid": grid,
                 "order_check_max_diff": diff, "seeds": list(SEEDS), "device": str(DEV)})
    for f in bt.PRED_DIR.glob(f"{NAME}_t[0-9][0-9].valid.parquet"):     # 調參時的中間預測
        f.unlink()


def final(split):
    d = load_params()
    cfg = d["best"]
    keep = split == "forecast"
    p, models = run_split(cfg, split, NAME, keep=keep)
    write_gates(models, split)
    if split == "valid":                 # 同一組參數重跑 valid（門控檔用對齊後的專家編號重寫）
        s = summarize(p, models)
        d["valid"] = s
        d["valid_seeds"] = seed_scores(p, models)
        print(f"  {NAME} valid：MAE {s['mae']:.3f}（白天 {s['mae_day']:.3f}，春節 {s['cny_mae']:.3f}）"
              f" 單種子 {s['seed_mae_mean']:.3f}［{s['seed_mae_min']:.3f}～{s['seed_mae_max']:.3f}］"
              f" 專家編號（相關係數對應）恆等的比例 {s['align_corr_identity_rate']:.2f}", flush=True)
    elif split == "test":
        s = summarize(p, models)
        d["test"] = s
        d["test_seeds"] = seed_scores(p, models)
        print(f"  {NAME} test：MAE {s['mae']:.3f}（白天 {s['mae_day']:.3f}，春節 {s['cny_mae']:.3f}）"
              f" 單種子 {s['seed_mae_mean']:.3f}［{s['seed_mae_min']:.3f}～{s['seed_mae_max']:.3f}］"
              f" 訓練 {s['fit_sec']:.1f}s 預測 {s['pred_sec']:.2f}s"
              f" 專家編號（相關係數對應）恆等的比例 {s['align_corr_identity_rate']:.2f}", flush=True)
    else:
        m = models[0]
        d["forecast"] = {"fit_sec": float(p["fit_sec"][0]), "pred_sec": float(p["pred_sec"][0]),
                         "best_ep": m.info["best_ep"], "inner_val": m.info["inner_val"],
                         "align": m.align, "n_params_per_seed": m.n_params()}
        experts_json(m, cfg)
        print(f"  {NAME} forecast：{p.height} 列，訓練 {d['forecast']['fit_sec']:.1f}s", flush=True)
    save_params(d)


def comp(df: pl.DataFrame, col: str) -> dict:
    if col == "cny":
        vals = ["春節" if v else "非春節" for v in (df["cny"] > 0).to_list()]
    else:
        vals = df[col].cast(pl.Utf8).fill_null("（窗口外）").to_list()
    return {str(k): int(v) for k, v in sorted(Counter(vals).items(), key=lambda kv: -kv[1])}


def experts_json(m: MoE, cfg):
    """forecast fold：每位專家的平均輸出曲線（各路線）與成員組成。"""
    days = m.days.with_columns(pl.Series("km", m.lab), pl.Series("top", m.train_gate.argmax(1)))
    ci = days["corridor"].to_physical().to_numpy().astype(int)
    ff = days["ff"].to_numpy()
    K = cfg["K"]
    out = {"fold": m.fold["holiday"], "train_end": str(m.fold["train_end"]), "mode": cfg["mode"], "K": K,
           "config": cfg, "inner_val": m.info["inner_val"], "best_ep": m.info["best_ep"],
           "seed_alignment": m.align,
           "note": ("群／專家編號：k-means 群中心白天 6～21 時（依路線標準化後）的平均由低到高排序，0＝最不塞。"
                    "5 個種子的門控都預訓練成「猜 k-means 群」的分類器，所以專家 k 原本對應第 k 群；但微調後門控會漂移，"
                    "因此每個種子再用匈牙利法把專家配到 k-means 群（訓練日門控權重和各群成員的相關係數，seed_alignment.kmeans_perm），"
                    "照這個對應對齊後才做 5 種子平均。seed_alignment.kmeans_corr＝配對後的相關係數（越大代表專家越像那一群），"
                    "kmeans_identity＝配對是否就是原編號；corr_identity／corr_diag＝種子之間直接比較（以種子 0 為準）。"
                    "mean_output：專家在該路線所有訓練日的平均輸出（5 種子平均）；"
                    + ("resid 模式下專家輸出的是「查表基準的修正量」，resid_pct＝ln 比值×100（約等於百分比），"
                       "minutes＝基準＋該專家修正量換回分鐘後的平均。" if cfg["mode"] == "resid"
                       else "y＝ln(行車時間÷自由車流時間)，minutes＝換回分鐘。")
                    + "gate_weighted_actual_minutes：以該專家門控權重加權的實際行車時間（看這位專家負責哪種日子）。"),
           "experts": []}
    for k in range(K):
        e = m.mu[ci] + m.sg[ci][:, None] * m.train_expert[k]          # 目標尺度（y 或殘差）
        w = m.train_gate[:, k]
        prof, wact = {}, {}
        for c in range(NC):
            sel = ci == c
            if not sel.any():
                continue
            code = CODES[c]
            if cfg["mode"] == "resid":
                full = ff[sel][:, None] * np.exp(m.train_B[sel] + e[sel])
                prof[code] = {"resid_pct": np.round(e[sel].mean(0) * 100, 2).tolist(),
                              "minutes": np.round(full.mean(0), 1).tolist()}
            else:
                prof[code] = {"y": np.round(e[sel].mean(0), 4).tolist(),
                              "minutes": np.round(ff[sel][0] * np.exp(e[sel].mean(0)), 1).tolist()}
            act = ff[sel][:, None] * np.exp(m.train_Y[sel])
            mm = m.train_M[sel]
            ww = w[sel][:, None] * mm
            wact[code] = np.round((ww * act).sum(0) / np.maximum(ww.sum(0), 1e-9), 1).tolist()
        kmd = days.filter(pl.col("km") == k)
        tpd = days.filter(pl.col("top") == k)
        out["experts"].append({
            "k": k, "kmeans_n_days": kmd.height, "kmeans_center_z": np.round(m.km_centers[k], 3).tolist(),
            "mean_gate": float(w.mean()), "top_gate_n_days": tpd.height,
            "mean_output": prof, "gate_weighted_actual_minutes": wact,
            "kmeans_composition": {"day_type": comp(kmd, "day_type"), "cny": comp(kmd, "cny"),
                                   "direction": comp(kmd, "direction"), "pos_key": comp(kmd, "pos_key"),
                                   "corridor": comp(kmd, "corridor")},
            "gate_composition": {"day_type": comp(tpd, "day_type"), "cny": comp(tpd, "cny"),
                                 "direction": comp(tpd, "direction"), "pos_key": comp(tpd, "pos_key"),
                                 "corridor": comp(tpd, "corridor")},
        })
    (PARAMS / f"{NAME}_experts.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))


# ---------------------------------------------------------------- 修正實驗（fixcheck，只用 valid）
# 每組：名稱、簡短說明、相對選定參數（M6_moe.json 的 best）改了哪些鍵
FIX_CFGS = [
    ("cal", "拿掉 7 個認得連假的特徵", dict(feats="cal")),
    ("complete2", "早停改看最後 2 個完整連假", dict(inner="complete2")),
    ("cal_complete2", "拿掉 7 個特徵＋早停看最後 2 個完整連假", dict(feats="cal", inner="complete2")),
    ("cal_complete2_K3", "拿掉 7 個特徵＋早停看完整連假＋3 位專家", dict(feats="cal", inner="complete2", K=3)),
    ("cal_complete2_K6", "拿掉 7 個特徵＋早停看完整連假＋6 位專家", dict(feats="cal", inner="complete2", K=6)),
]
FIX_MARGIN, FIX_MIN_WINS = 0.05, 4         # 採用條件（跑之前就定好）
FIX_RULE = (f"採用條件（跑之前就定好）：驗證期合併 MAE 比原版少至少 {FIX_MARGIN} 分，而且 6 個驗證連假裡"
            f"至少 {FIX_MIN_WINS} 個的 MAE 比原版低；有好幾組符合時取合併 MAE 最小的，都不符合就維持原版")
FIX_NOTE = ("published＝正式的 valid 預測（data/preds/M6_moe.valid.parquet，不重跑），seed_mae、epochs_mean 取自 M6_moe.json 的 valid。"
            "configs 每組＝base_cfg 改 cfg_diff 的鍵，同樣 5 個種子、6 個驗證連假；評分同 backtest.score"
            "（usable 且有實際值的格子，分鐘；mae_day＝6～21 時出發；n＝評分的格子數）。wins＝MAE 比原版低的驗證連假數；"
            "seed_mae＝單一種子的合併 MAE；epochs_mean＝早停選到的 epoch 數（各 fold、各種子平均；0＝只有初始化＋門控預訓練）；"
            "inner_windows＝各 fold 早停用的內層驗證窗口（只改 feats 的那組沒改 inner，就是原版用的窗口）；"
            "gate_mean（K＞1 的組）＝驗證期每（路線, 日期）的門控權重（專家編號照 k-means 群對齊後的 5 種子平均）在所有驗證日的平均，"
            "專家 0 對應白天最不塞的 k-means 群。"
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
    """修正實驗（只用 valid）。審查時找到兩個可能的問題：(1) 日特徵裡有 7 個認得出是哪一次連假的特徵（feats=cal 拿掉）；
    (2) 早停的內層驗證可能用到被訓練截止日切掉一半的窗口（inner=complete2／4 改用完整窗口）；另外比 K=3、6 位專家。
    每組設定＝選定參數（M6_moe.json 的 best）改一兩個鍵，和調參一樣在這個行程裡依序跑（查表的留一連假值各組共用）；
    原版＝正式的 valid 預測（不重跑）。寫 results/params/M6_moe_fixcheck.json，再刪掉中間的預測檔（data/preds/M6_moe_fix_*）。"""
    d = load_params()
    base = d["best"]
    pub = bt.load_pred(NAME, "valid")
    assert abs(bt.score(pub)["mae"] - d["valid"]["mae"]) < 1e-9, "正式的 valid 預測檔和 M6_moe.json 的 valid 對不上"
    print(f"== 修正實驗：{len(FIX_CFGS)} 組（以選定參數 {d['best_trial']} 為底）", flush=True)
    cands = []
    for n, label, diff in FIX_CFGS:
        cfg = {**base, **diff}
        t0 = time.time()
        p, models = run_split(cfg, "valid", f"{NAME}_fix_{n}")
        extra = {"seed_mae": [x["mae"] for x in seed_scores(p, models)],
                 "epochs_mean": float(np.mean([m.info["best_ep"] for m in models])),
                 "inner_windows": {m.fold["holiday"]: m.info["inner_val"] for m in models}}
        if cfg["K"] > 1:                           # 各專家的平均門控權重（驗證日、對齊後的 5 種子平均）
            g = pl.concat([m.gates for m in models], how="vertical")
            extra["gate_mean"] = [round(float(g[f"gate_{k}"].mean()), 4) for k in range(cfg["K"])]
        cands.append((n, label, diff, p, extra))
        print(f"  {n:<22s} 跑完（{time.time() - t0:.0f}s）", flush=True)
    out = fix_summary(pub, cands)
    out["published"].update(seed_mae=[x["mae"] for x in d["valid_seeds"]],     # 只讀 json 的 valid
                            epochs_mean=float(np.mean(d["valid"]["best_ep"])))
    out = {"model": NAME, "base_cfg": base, **out, "note": FIX_NOTE}
    (PARAMS / f"{NAME}_fixcheck.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    for n, _, _ in FIX_CFGS:
        (bt.PRED_DIR / f"{NAME}_fix_{n}.valid.parquet").unlink()
    print(f"已寫 {PARAMS / (NAME + '_fixcheck.json')}；中間預測檔已刪除", flush=True)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "tune"
    if mode == "tune":
        tune()
    elif mode in ("valid", "test", "forecast"):
        final(mode)
    elif mode == "fixcheck":
        fixcheck()
    else:
        raise SystemExit(f"不認得的模式：{mode}")
