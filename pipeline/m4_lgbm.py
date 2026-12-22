"""第 4 階：LightGBM（梯度提升決策樹，Gradient Boosting Decision Tree，GBDT）。

做法
  每一列＝（路線, 日期, 出發小時），一個模型同時涵蓋 8 條路線、24 個出發小時。
  梯度提升：一棵接一棵地種小決策樹，每棵新樹去擬合「前面所有樹加總後還差多少」（損失函數的負梯度），
  乘上學習率（learning_rate）後加進來；最後的預測＝所有樹的輸出相加。
  決策樹會自己找交互作用（例如「連假前一天 × 南下 × 下午」），不必像複迴歸那樣事先指定。

  兩種玩法（調參時都比過）：
  (a) direct 直接學 y＝ln(行車時間 ÷ 自由車流時間)。
  (b) resid  學查表基準的殘差：y −（B1_lookup_norm 的查表值）。查表已經抓住「連假第幾天、幾點」的大形狀，
      樹只負責修正查表做不到的部分（樣本少的位置太吵、星期幾、整體路況水準…）。
      訓練列的查表值用「留一連假」（m0_baselines.Lookup(normalize=True).oof(train)），不然只出現過一次的位置
      會查到自己的答案、殘差全是 0；測試列用整個訓練期的查表（fit 後 predict）。預測＝查表值＋樹的修正。

特徵（全部是約 4 個月（119 天）前就知道的）
  featset＝all：features.DAY_COLS（日曆＋ref_mid_log）＋ HOUR_COLS（時段 sin/cos）＋ 小時整數 ＋ 路線（類別）＋ y_ref（平常同星期類別同小時的水準）
  featset＝cal：拿掉 7 個「認得出是哪一次連假」的特徵（INSTANCE_COLS：一年中第幾天 doy_sin/cos、當時路況水準 ref_mid_log、
                離前後連假幾天與其長度 to_next_c/from_prev_c/next_len_c/prev_len_c）。每次連假這些值的組合幾乎都不同，
                樹會用它們把「某一次連假特有的偏差」背起來，換到新的連假就不成立（殘差版在驗證集上很明顯）。
  feats＝ext 另外加：位置鍵 pos_key（類別；和查表同一套，春節前後另成一組）、方向（南下＝1）、路線長度（公里）
  base_feat：殘差版另外把查表值本身當特徵（base、base − y_ref），讓樹判斷查表什麼時候偏高／偏低
  不用：當天或前幾小時／前幾天的實際行車時間、當天的資料品質欄位（nmin、n_obs…）、颱風停班、k-means 型態

訓練範圍與樣本權重
  win：只用連假窗口（連假加前後 3 天）的列；all：全部日子，連假窗口的列乘上 w_win。
  weight＝len：再乘上路線長度。評分是「分鐘」，同樣 1% 的誤差在國1 高雄線（約 180 分）比國5（約 20 分）大 9 倍，
  加權讓訓練目標接近評分方式。權重最後縮放成平均 1。

超參數（只用 split='valid' 的 6 個連假選，流程見 tune()；選的標準＝全部時段 MAE，和 M1、M2 一樣）
  階段 1  主要方向：direct／resid × 特徵組 all／cal × win／all(w_win=1)／all(w_win=5)
          （目標函數 l1；num_leaves 15、min_data_in_leaf 50、learning_rate 0.1、feature_fraction 0.8、lambda_l2 1）
  階段 1b 目標函數：兩種玩法各自拿階段 1 最好的，再比 huber、l2
  階段 2  樹的形狀（兩種玩法各自做一輪座標下降，一次調一個）：num_leaves、min_data_in_leaf、feature_fraction、
          lambda_l2、learning_rate（huber 另調 delta）。直接版要種幾千棵、比較貴，只調 num_leaves、min_data_in_leaf、learning_rate
  階段 3  特徵與權重：feats＝ext、base_feat、weight＝len、w_win
  階段 4a 棵數邊界延伸：如果最好的設定選到的棵數剛好是掃描上限，把上限乘 1.25～3 倍（最多 6000 棵）再比一次
  階段 4  樹的數目：固定棵數 vs 內層驗證早停；最後記錄 5 個種子的差異（只記錄，不拿來選）
  樹的數目（固定棵數）：每組設定種到上限（learning_rate 0.1 時 600 棵、直接版 900 棵，學習率調小時等比例增加，最多 3000 棵），
  在驗證集上比較「只用前 n 棵」的成績（deterministic，前 n 棵＝只種 n 棵，已驗證逐位相同）。
  早停：訓練資料裡時間最後的 2 個「完整」連假窗口當內層驗證（窗口最後一天 ≤ 訓練截止日；被截止日切掉一半的窗口不算），
        內層訓練＝這兩個窗口開始以前的列；以「分鐘 MAE」早停，再用全部訓練資料重種同樣棵數。
  固定：num_threads=8、deterministic=True、force_row_wise=True、seed=42、verbose=-1。

用法：python -I pipeline/m4_lgbm.py tune       # 驗證集調參 → results/params/M4_lgbm.json、正式的 valid 預測
      python -I pipeline/m4_lgbm.py test       # 選定的設定跑測試集（只跑一次）
      python -I pipeline/m4_lgbm.py forecast   # 2027 春節；另存特徵重要度（gain）與 SHAP 平均貢獻
      python -I pipeline/m4_lgbm.py gpu        # 選定設定在 forecast fold 上比較 CPU／GPU（OpenCL）訓練時間
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import backtest as bt  # noqa: E402  （import 時設好 OMP_NUM_THREADS=8）
import features as ft  # noqa: E402
import m0_baselines as m0  # noqa: E402
from common import DATA, RESULTS  # noqa: E402

import lightgbm as lgb  # noqa: E402

NAME = "M4_lgbm"
PARAMS = RESULTS / "params"
JSON = PARAMS / f"{NAME}.json"
SEED = 42
FIXED = dict(num_threads=8, deterministic=True, force_row_wise=True, seed=SEED, verbose=-1)

NUM_COLS = ft.DAY_COLS + ft.HOUR_COLS + ["hour", "y_ref"]
ALL_COLS = NUM_COLS + ["corridor", "pos_key", "is_south", "length_km", "base", "base_lift"]
CAT_COLS = ["corridor", "pos_key"]
CODE_ID = {c: float(i) for i, c in enumerate(ft.CODES)}
# 「認得出是哪一次連假」的特徵：一年中的第幾天、當時的路況水準、離前後連假幾天／多長（清單在 features.py，M5、M6 共用）。
# 每次連假的組合幾乎都不一樣，樹可以靠它們把某一次連假特有的偏差背下來（殘差版尤其明顯）。featset＝cal 時拿掉。
INSTANCE_COLS = ft.INSTANCE_COLS

DEFAULT = dict(variant="resid", featset="all", scope="win", w_win=1.0, weight="none", objective="l1",
               huber_delta=0.1, num_leaves=15, min_data_in_leaf=50, learning_rate=0.1, feature_fraction=0.8,
               lambda_l2=1.0, feats="base", base_feat=False, early_stop=False, n_estimators=300, seed=SEED)
TUNE_KEYS = [k for k in DEFAULT if k != "n_estimators"]
BASE_NS = [3, 8, 15, 30, 45, 60, 90, 120, 150, 210, 300, 450, 600]   # learning_rate＝0.1（LightGBM 預設）時比較的棵數
DIRECT_EXTRA_NS = [900]                                              # 直接版從零學，需要更多棵
MAX_TREES = 3000                                                     # 學習率調小時棵數的上限（控制計算量）
EXTEND_X = [1.25, 1.5, 2.0, 2.5, 3.0]   # 階段 4a：最佳棵數落在掃描上限時，往外延伸的倍數
HARD_MAX = 6000                         # 延伸的絕對上限


def n_grid(lr: float, variant: str = "resid") -> list[int]:
    """學習率不同，要比較的棵數等比例縮放（lr × 棵數 ≈ 同樣的學習量），最多 MAX_TREES 棵。"""
    ns = [n * 0.1 / lr for n in BASE_NS + (DIRECT_EXTRA_NS if variant == "direct" else [])]
    out = {max(1, int(round(n))) for n in ns if n <= MAX_TREES}
    if max(ns) > MAX_TREES:
        out.add(MAX_TREES)
    return sorted(out)


# ---------------------------------------------------------------- 特徵
_VOCAB = None


def pos_vocab() -> dict:
    """位置鍵的編號表。只用日曆推出來的標籤（含 2027 的列），不含任何目標值。"""
    global _VOCAB
    if _VOCAB is None:
        tb = bt.table()
        ks = tb.select(m0.key_full(tb).alias("k")).drop_nulls()["k"].unique().sort().to_list()
        _VOCAB = {k: float(i) for i, k in enumerate(ks)}
    return _VOCAB


def design(df: pl.DataFrame, base: np.ndarray | None = None) -> np.ndarray:
    """所有候選特徵（ALL_COLS 的順序）的矩陣，列順序和 df 一樣；各設定再挑欄位。
    base＝查表值（殘差版才有；直接版這兩欄是 NaN、也不會被選進模型）。"""
    d = ft.day_frame(df.with_columns(m0.key_full(df).alias("_pos")))
    d = d.with_columns(
        pl.col("corridor").cast(pl.Utf8).replace_strict(CODE_ID, return_dtype=pl.Float64).alias("_corr"),
        pl.col("_pos").replace_strict(pos_vocab(), default=None, return_dtype=pl.Float64).alias("_posid"),
        (pl.col("direction") == "S").cast(pl.Float64).alias("_south"),
        pl.col("length_km").cast(pl.Float64).alias("_len"),
    )
    X = np.full((d.height, len(ALL_COLS)), np.nan)
    j = len(NUM_COLS)
    X[:, :j] = ft.matrix(d, NUM_COLS)
    for k, col in enumerate(["_corr", "_posid", "_south", "_len"]):
        X[:, j + k] = d[col].to_numpy().astype(np.float64)
    if base is not None:
        X[:, j + 4] = base
        X[:, j + 5] = base - X[:, NUM_COLS.index("y_ref")]
    return X


def feature_names(c: dict) -> list[str]:
    cols = [k for k in NUM_COLS if not (c["featset"] == "cal" and k in INSTANCE_COLS)] + ["corridor"]
    if c["feats"] == "ext":
        cols = cols + ["pos_key", "is_south", "length_km"]
    if c["variant"] == "resid" and c["base_feat"]:
        cols = cols + ["base", "base_lift"]
    return cols


def lgb_params(c: dict, device: str = "cpu") -> dict:
    p = dict(FIXED, objective=c["objective"], learning_rate=c["learning_rate"], num_leaves=c["num_leaves"],
             min_data_in_leaf=c["min_data_in_leaf"], feature_fraction=c["feature_fraction"],
             lambda_l2=c["lambda_l2"], seed=c["seed"])
    if c["objective"] == "huber":
        p["alpha"] = c["huber_delta"]          # LightGBM 的 huber 用 alpha 當 delta（單位＝y，對數比值）
    if device == "gpu":
        p.update(device_type="gpu", gpu_use_dp=True)
    return p


def inner_valid_holidays(train_end) -> tuple[list[str], object]:
    """早停用的內層驗證：訓練資料裡時間最後的 2 個完整連假窗口（窗口最後一天 ≤ 訓練截止日）。"""
    f = pl.read_csv(DATA / "folds.csv", try_parse_dates=True)
    last2 = f.filter(pl.col("win_end") <= train_end).sort("win_start").tail(2)
    return last2["holiday"].to_list(), last2["win_start"].min()


def minute_mae(base, y, ff):
    """早停的評估指標：換回分鐘的 MAE（和 bt.score 一樣的單位）。"""
    def f(preds, _ds):
        return "mae_min", float(np.mean(ff * np.abs(np.exp(base + preds) - np.exp(y)))), False
    return f


# ---------------------------------------------------------------- 模型
class LGBM:
    """bt.run 的介面：fit(train)、predict(test)。

    prep：調參時事先算好的同一個 fold 的特徵矩陣與查表值（每組設定共用，省時間）；正式執行時是 None，每次重算。"""

    def __init__(self, cfg: dict | None = None, train_end=None, prep: dict | None = None, device: str = "cpu"):
        self.cfg = {**DEFAULT, **(cfg or {})}
        self.train_end, self.prep, self.device = train_end, prep, device
        self.es_iter = None

    @property
    def resid(self):
        return self.cfg["variant"] == "resid"

    def fit(self, train: pl.DataFrame):
        c = self.cfg
        p = self.prep
        if p is None:
            p = {}
            if self.resid:
                p["lk"] = m0.Lookup(normalize=True)
                p["lk"].fit(train)
                p["oof"] = m0.Lookup(normalize=True).oof(train)
            p["X_tr"] = design(train, p.get("oof"))
        self.lk = p.get("lk") if self.resid else None
        X, oof = p["X_tr"], p.get("oof")

        win = train["hol_ref"].is_not_null().to_numpy()
        rows = win.copy() if c["scope"] == "win" else np.ones(train.height, bool)
        y = train["y"].to_numpy().astype(np.float64)
        target = y - oof if self.resid else y
        w = np.ones(train.height)
        if c["scope"] == "all":
            w[win] = c["w_win"]
        if c["weight"] == "len":
            w = w * train["length_km"].to_numpy()
        w = w / w[rows].mean()

        self.names = feature_names(c)
        self.col_idx = [ALL_COLS.index(k) for k in self.names]
        cats = [k for k in self.names if k in CAT_COLS]
        params = lgb_params(c, self.device)
        n = c["n_estimators"]
        if c["early_stop"]:
            lr = c["learning_rate"]
            hols, start = inner_valid_holidays(self.train_end)
            itr = rows & (train["date"] < start).to_numpy()
            iva = rows & train["hol_ref"].is_in(hols).fill_null(False).to_numpy()
            dtr = lgb.Dataset(X[itr][:, self.col_idx], target[itr], weight=w[itr], feature_name=self.names,
                              categorical_feature=cats, free_raw_data=True)
            dva = lgb.Dataset(X[iva][:, self.col_idx], target[iva], weight=w[iva], reference=dtr)
            b0 = oof[iva] if self.resid else np.zeros(iva.sum())
            b = lgb.train({**params, "metric": "None"}, dtr, num_boost_round=min(MAX_TREES, int(round(900 * 0.1 / lr))),
                          valid_sets=[dva], feval=minute_mae(b0, y[iva], train["ff"].to_numpy()[iva]),
                          callbacks=[lgb.early_stopping(int(round(30 * 0.1 / lr)), verbose=False)])
            n = self.es_iter = max(1, b.best_iteration)
            self.inner = {"holidays": hols, "n_inner_train": int(itr.sum()), "n_inner_valid": int(iva.sum())}
        ds = lgb.Dataset(X[rows][:, self.col_idx], target[rows], weight=w[rows], feature_name=self.names,
                         categorical_feature=cats, free_raw_data=True)
        t0 = time.perf_counter()
        self.booster = lgb.train(params, ds, num_boost_round=n)
        self.lgb_sec = time.perf_counter() - t0          # 只有 LightGBM 種樹的時間（不含查表與特徵）
        self.n_train = int(rows.sum())
        return self

    def predict_X(self, X: np.ndarray, base: np.ndarray | None, num_iteration=None) -> np.ndarray:
        out = self.booster.predict(X[:, self.col_idx], num_iteration=num_iteration)
        return out + base if self.resid else out

    def base_of(self, test: pl.DataFrame):
        return self.lk.predict(test) if self.resid else None

    def predict(self, test: pl.DataFrame, num_iteration=None) -> np.ndarray:
        base = self.base_of(test)
        return self.predict_X(design(test, base), base, num_iteration)


def make_model(cfg: dict, keep: list | None = None):
    def make(f):
        m = LGBM(cfg, train_end=f["train_end"])
        if keep is not None:
            keep.append((f, m))
        return m
    return make


def model_size(b) -> dict:
    """參數量：每個葉節點一個輸出值、每個分裂點一個門檻（另記用哪個特徵）。"""
    info = b.dump_model()["tree_info"]
    leaves = int(sum(t["num_leaves"] for t in info))
    return {"n_trees": len(info), "leaves": leaves, "splits": leaves - len(info), "params": 2 * leaves - len(info)}


# ---------------------------------------------------------------- 調參
def frame(test: pl.DataFrame, yhat: np.ndarray) -> pl.DataFrame:
    """和 bt.run 存的表同樣的欄位與算法（tt_hat＝ff × exp(y_hat)）。"""
    return (test.select("corridor", "t", "date", "hour", "hol_ref", "pos_key", "y", "tt", "ff", "usable")
            .with_columns(pl.Series("y_hat", yhat))
            .with_columns((pl.col("ff") * pl.col("y_hat").exp()).alias("tt_hat")))


def prepare(split: str = "valid") -> dict:
    preps = {}
    for f in bt.folds(split):
        train, test = bt.fold_data(f)
        lk = m0.Lookup(normalize=True)
        lk.fit(train)
        oof = m0.Lookup(normalize=True).oof(train)
        base_te = lk.predict(test)
        preps[f["holiday"]] = dict(f=f, train=train, test=test, lk=lk, oof=oof, base_te=base_te,
                                   X_tr=design(train, oof), X_te=design(test, base_te))
    return preps


def cfg_of(row: dict) -> dict:
    return {k: row[k] for k in TUNE_KEYS}


def evaluate(cfg: dict, preps: dict, stage: str, ns: list[int] | None = None) -> dict:
    c = {**DEFAULT, **cfg}
    if c["early_stop"]:
        ns = [None]
    elif ns is None:
        ns = n_grid(c["learning_rate"], c["variant"])
    if not c["early_stop"]:
        c["n_estimators"] = max(ns)
    parts = {n: [] for n in ns}
    t_fit, es_iters = 0.0, []
    for p in preps.values():
        m = LGBM(c, train_end=p["f"]["train_end"], prep=p)
        t0 = time.perf_counter()
        m.fit(p["train"])
        t_fit += time.perf_counter() - t0
        if c["early_stop"]:
            es_iters.append(m.es_iter)
        for n in ns:
            parts[n].append(frame(p["test"], m.predict_X(p["X_te"], p["base_te"] if m.resid else None, n)))
    by_n = []
    for n in ns:
        s = bt.score(pl.concat(parts[n]))
        by_n.append({"n": n, "mae": s["mae"], "mae_day": s["mae_day"]})
    best = min(by_n, key=lambda r: r["mae"])
    row = {"stage": stage, **cfg_of(c), "n_estimators": best["n"], "mae": best["mae"], "mae_day": best["mae_day"],
           "fit_sec": round(t_fit, 2), "by_n": by_n}
    if c["early_stop"]:
        row["es_iters"] = es_iters
    return row


# 正式調參以前，在驗證集上做過的探索（learning_rate 0.03、num_leaves 15、min_data_in_leaf 50、feature_fraction 0.8、
# lambda_l2 1、l1、win，除非另外註明）。數字照當時的輸出抄。完整揭露：這些也是「看驗證集」做的決定。
PRELIMINARY = {
    "note": ("調參前的探索都只用驗證集。用途：(1) 發現「認得出是哪一次連假」的 7 個特徵讓殘差版樹越多越差，因此把特徵組 all／cal 放進階段 1；"
             "(2) 估計算量。第一次正式調參（預設 learning_rate 0.03）在階段 1 第 3 組（direct／all(w_win=5)）中止："
             "L1 目標函數在非均勻權重下每棵樹要算加權中位數（單執行緒），一組設定要 5 分鐘以上，整個調參會超過一小時；"
             "改用 LightGBM 的預設 learning_rate 0.1（棵數約 1/3）重跑，learning_rate 0.03／0.01 留到階段 2 比。"),
    "runs": [
        {"cfg": "resid／all／win", "n": 10, "mae": 6.089, "mae_day": 7.672, "remark": "n=1500 時 6.458，樹越多越差"},
        {"cfg": "resid／all／win，min_data_in_leaf 500、num_leaves 7", "n": 10, "mae": 6.081, "mae_day": 7.662},
        {"cfg": "resid／all 去掉 doy_sin、doy_cos／win", "n": 10, "mae": 6.087, "mae_day": 7.671},
        {"cfg": "resid／all 去掉 doy、ref_mid_log／win", "n": 10, "mae": 6.109, "mae_day": 7.661},
        {"cfg": "resid／cal（去掉 7 個 INSTANCE_COLS）／win", "n": 1000, "mae": 5.974, "mae_day": 7.432, "remark": "樹越多越好"},
        {"cfg": "resid／cal／win，min_data_in_leaf 500、num_leaves 7", "n": 300, "mae": 6.077, "mae_day": 7.605},
        {"cfg": "resid／cal 再去掉 fest_day_c／win", "n": 100, "mae": 6.069, "mae_day": 7.589},
        {"cfg": "resid／all／win，內層驗證早停", "n": "各折 [191, 191, 60, 47, 302, 261]", "mae": 6.298, "mae_day": 7.942},
        {"cfg": "direct／all／win", "n": 1500, "mae": 7.374, "mae_day": 9.539, "remark": "1500 棵還在變好"},
        {"cfg": "direct／all／win（中止的第一次調參）", "n": 3000, "mae": 7.193, "mae_day": 9.290},
        {"cfg": "direct／all／all(w_win=1)（中止的第一次調參）", "n": 3000, "mae": 7.559, "mae_day": 9.852},
        {"cfg": "resid／cal／all(w_win=1)", "n": 25, "mae": 6.083, "mae_day": 7.631},
    ],
}

# 階段 2 的搜尋範圍。直接版從零學、要種幾千棵，比較貴，只調最主要的三個（加 huber 的 delta）。
SEARCH2 = {
    "resid": [("num_leaves", [4, 7, 15, 31, 63]), ("min_data_in_leaf", [10, 50, 200, 800]),
              ("feature_fraction", [0.5, 0.8, 1.0]), ("lambda_l2", [0.0, 1.0, 10.0, 100.0]),
              ("learning_rate", [0.01, 0.03, 0.1]), ("huber_delta", [0.03, 0.1, 0.3])],
    "direct": [("num_leaves", [7, 15, 31, 63]), ("min_data_in_leaf", [10, 50, 200]),
               ("learning_rate", [0.03, 0.1]), ("huber_delta", [0.03, 0.1, 0.3])],
}


def search3(variant: str, scope: str):
    out = [("feats", ["base", "ext"])]
    if variant == "resid":
        out.append(("base_feat", [False, True]))
    out.append(("weight", ["none", "len"]))
    if scope == "all" and variant == "resid":
        out.append(("w_win", [1.0, 3.0, 5.0, 10.0, 20.0]))
    return out


def show(row):
    keys = ["variant", "featset", "scope", "w_win", "weight", "objective", "num_leaves", "min_data_in_leaf",
            "learning_rate", "feature_fraction", "lambda_l2", "feats", "base_feat", "early_stop", "seed"]
    desc = " ".join(f"{k}={row[k]}" for k in keys)
    if row["objective"] == "huber":
        desc += f" delta={row['huber_delta']}"
    print(f"  [{row['stage']}] {desc} → n={row['n_estimators']} MAE {row['mae']:.3f}（白天 {row['mae_day']:.3f}）"
          f" {row['fit_sec']:.0f}s", flush=True)


def order_check(cfg: dict) -> dict:
    """規則 5：把測試列打亂後 predict，結果應該跟著換順序（用驗證集的 2024 春節 fold）。"""
    f = next(x for x in bt.folds("valid") if x["holiday"] == "2024春節")
    train, test = bt.fold_data(f)
    m = LGBM(cfg, train_end=f["train_end"]).fit(train)
    p1 = m.predict(test)
    perm = np.random.default_rng(0).permutation(test.height)
    p2 = m.predict(test[perm])
    diff = float(np.max(np.abs(p2 - p1[perm])))
    ok = diff < 1e-9
    print(f"  列順序檢查（打亂 {test.height} 列）：最大差 {diff:.2e} → {'通過' if ok else '失敗'}")
    if not ok:
        raise RuntimeError("predict 的輸出沒有跟著測試列的順序")
    return {"fold": f["holiday"], "rows": test.height, "max_abs_diff": diff, "passed": ok}


def load_json() -> dict:
    return json.loads(JSON.read_text()) if JSON.exists() else {}


def save_json(d: dict):
    PARAMS.mkdir(parents=True, exist_ok=True)
    JSON.write_text(json.dumps(d, ensure_ascii=False, indent=1, default=str))


def final_cfg(best: dict) -> dict:
    c = cfg_of(best)
    if not c["early_stop"]:
        c["n_estimators"] = int(best["n_estimators"])
    return c


def timing_of(pred: pl.DataFrame) -> dict:
    return {"fit_sec": round(float(pred["fit_sec"][0]), 2), "pred_sec": round(float(pred["pred_sec"][0]), 3)}


def tune():
    t_all = time.perf_counter()
    preps = prepare("valid")
    print(f"準備 {len(preps)} 個驗證 fold：{time.perf_counter() - t_all:.1f}s", flush=True)
    grid = []

    def ev(cfg, stage):
        row = evaluate(cfg, preps, stage)
        grid.append(row)
        show(row)
        return row

    def best_of(rows):
        return min(rows, key=lambda r: r["mae"])

    print("== 階段 1：主要方向（直接 vs 殘差 × 特徵組 × 訓練範圍），目標函數 l1、其他用預設值", flush=True)
    s1 = []
    for variant in ["direct", "resid"]:
        for featset in ["all", "cal"]:
            for scope, w_win in [("win", 1.0), ("all", 1.0), ("all", 5.0)]:
                s1.append(ev(dict(variant=variant, featset=featset, scope=scope, w_win=w_win), "1_direction"))

    finals = {}
    for variant in ["direct", "resid"]:
        cur = best_of([r for r in s1 if r["variant"] == variant])
        print(f"== 階段 1b（{variant}）：目標函數 l1／huber／l2", flush=True)
        cur = best_of([cur] + [ev({**cfg_of(cur), "objective": o}, f"1b_{variant}_objective") for o in ["huber", "l2"]])
        print(f"== 階段 2（{variant}）：樹的形狀，一次調一個（座標下降），起點 MAE {cur['mae']:.3f}", flush=True)
        for key, values in SEARCH2[variant]:
            if key == "huber_delta" and cur["objective"] != "huber":
                continue
            cand = [cur] + [ev({**cfg_of(cur), key: v}, f"2_{variant}_{key}") for v in values if v != cur[key]]
            cur = best_of(cand)
        print(f"== 階段 3（{variant}）：特徵與權重，起點 MAE {cur['mae']:.3f}", flush=True)
        for key, values in search3(variant, cur["scope"]):
            cand = [cur] + [ev({**cfg_of(cur), key: v}, f"3_{variant}_{key}") for v in values if v != cur[key]]
            cur = best_of(cand)
        finals[variant] = cur
    d = {"tune_sec_stage1to3": round(time.perf_counter() - t_all, 1)}
    finish_tune(preps, grid, finals, d)


def finish_tune(preps: dict, grid: list, finals: dict, d: dict):
    """階段 4 以後：棵數邊界延伸 → 早停比較 → 種子 → 存 json → 正式名稱重跑驗證集 → 列順序檢查。"""
    t0 = time.perf_counter()

    def ev(cfg, stage, ns=None):
        row = evaluate(cfg, preps, stage, ns)
        grid.append(row)
        show(row)
        return row

    best = min(finals.values(), key=lambda r: r["mae"])
    ns = [b["n"] for b in best["by_n"]]
    if best["n_estimators"] == max(ns):
        ext = sorted(set(ns) | {int(round(max(ns) * x)) for x in EXTEND_X if max(ns) * x <= HARD_MAX})
        print(f"== 階段 4a：最佳棵數 {best['n_estimators']} 是掃描上限，往外延伸到 {max(ext)} 棵再比", flush=True)
        row = ev(cfg_of(best), "4a_extend_n", ext)
        if row["mae"] <= best["mae"]:    # 同一個模型多種幾棵；並列時用這一列（它帶著完整的棵數曲線，後面的種子也比同樣的棵數）
            best = row
    ns = [b["n"] for b in best["by_n"]]
    print(f"== 階段 4：固定棵數（n={best['n_estimators']}）vs 內層驗證早停", flush=True)
    es = ev({**cfg_of(best), "early_stop": True}, "4_early_stop")
    if es["mae"] < best["mae"]:
        best = es
    print("== 種子敏感度（只記錄，不拿來選；正式預測用固定種子 42）", flush=True)
    seed_rows = [best] + [ev({**cfg_of(best), "seed": s}, "5_seed", None if best["early_stop"] else ns) for s in [43, 44, 45, 46]]
    maes = [r["mae"] for r in seed_rows]
    seeds = {"seeds": [r["seed"] for r in seed_rows], "mae": maes, "mae_day": [r["mae_day"] for r in seed_rows],
             "n_estimators": [r["n_estimators"] for r in seed_rows],
             "mae_mean": float(np.mean(maes)), "mae_min": float(np.min(maes)), "mae_max": float(np.max(maes)),
             "note": "每個種子各自在同一組棵數裡挑最好的 n；正式預測只用種子 42"}

    cfg = final_cfg(best)
    print("選定：", cfg, f"valid MAE {best['mae']:.3f}（白天 {best['mae_day']:.3f}）", flush=True)
    d.update({"name": NAME, "selection": "split='valid' 的全部時段 MAE 最小（和 M1、M2 一樣）",
              "best": {k: best[k] for k in best if k != "by_n"}, "best_by_n": best.get("by_n"), "final_cfg": cfg,
              "best_by_variant": {v: {k: r[k] for k in r if k != "by_n"} for v, r in finals.items()},
              "fixed_params": FIXED, "features": feature_names(cfg),
              "categorical": [k for k in feature_names(cfg) if k in CAT_COLS],
              "search_space": {"stage1": {"variant": ["direct", "resid"], "featset": ["all", "cal"],
                                          "scope_w_win": [["win", 1.0], ["all", 1.0], ["all", 5.0]], "objective": "l1"},
                               "stage1b_objective": ["l1", "huber", "l2"], "stage2": SEARCH2,
                               "stage3": {v: search3(v, "all") for v in ["direct", "resid"]},
                               "n_estimators_lr0.1": {"resid": BASE_NS, "direct": BASE_NS + DIRECT_EXTRA_NS},
                               "max_trees": MAX_TREES, "extend_x": EXTEND_X, "hard_max": HARD_MAX,
                               "instance_cols_dropped_by_cal": INSTANCE_COLS},
              "preliminary_runs": PRELIMINARY, "seeds": seeds, "grid": grid})
    d["tune_sec_stage4on"] = round(time.perf_counter() - t0, 1)
    d["tune_sec"] = round(d["tune_sec_stage1to3"] + d["tune_sec_stage4on"], 1)
    save_json(d)

    # 正式名稱重跑驗證集（不用調參的快取，從頭算）；結果要和調參表那一列一模一樣
    keep = []
    pred = bt.run(NAME, make_model(cfg, keep), "valid")
    s = bt.score(pred)
    same = abs(s["mae"] - best["mae"]) < 1e-9 and abs(s["mae_day"] - best["mae_day"]) < 1e-9
    print(f"  正式重跑 vs 調參表：{s['mae']:.6f} vs {best['mae']:.6f} → {'一致' if same else '不一致！'}")
    d["valid_rerun_matches_grid"] = same
    d["timing"] = {"valid": timing_of(pred)}
    d["timing"]["valid"]["lgb_only_sec"] = round(sum(m.lgb_sec for _, m in keep), 2)
    d["timing"]["valid"]["n_train_rows"] = [m.n_train for _, m in keep]
    d["size_valid"] = [model_size(m.booster) for _, m in keep]
    if cfg["early_stop"]:
        d["es_iters_valid"] = [m.es_iter for _, m in keep]
    d["order_check"] = order_check(cfg)
    save_json(d)
    for p in bt.PRED_DIR.glob(f"{NAME}_*.parquet"):        # 中間預測（如果有）一律清掉
        p.unlink()
    print(f"調參總時間 {d['tune_sec']:.0f}s")


def final(split: str):
    d = load_json()
    cfg = d["final_cfg"]
    keep = []
    pred = bt.run(NAME, make_model(cfg, keep), split)
    d.setdefault("timing", {})[split] = timing_of(pred)
    d["timing"][split]["lgb_only_sec"] = round(sum(m.lgb_sec for _, m in keep), 2)
    d["timing"][split]["n_train_rows"] = [m.n_train for _, m in keep]
    if cfg["early_stop"]:
        d[f"es_iters_{split}"] = [m.es_iter for _, m in keep]
    if split == "test":
        d["size_test"] = [model_size(m.booster) for _, m in keep]
    if split == "forecast":
        f, m = keep[0]
        d["size_forecast"] = model_size(m.booster)
        if m.resid:
            d["size_forecast"]["lookup_cells"] = int(m.lk.t1.height + m.lk.t2.height)
        imp = pl.DataFrame({"feature": m.names,
                            "gain": m.booster.feature_importance("gain"),
                            "split": m.booster.feature_importance("split")})
        imp = (imp.with_columns((pl.col("gain") / pl.col("gain").sum()).alias("gain_share"))
               .sort("gain", descending=True))
        imp.write_csv(PARAMS / f"{NAME}_importance.csv")
        # SHAP（TreeSHAP，pred_contrib=True）：2027 春節窗口每一列每個特徵的貢獻，單位＝y（對數比值）
        _, test = bt.fold_data(f)
        base = m.base_of(test)
        X = design(test, base)[:, m.col_idx]
        con = m.booster.predict(X, pred_contrib=True)
        south = (test["direction"] == "S").to_numpy()
        day = test["hour"].is_between(*bt.DAY_HOURS).to_numpy()
        names = m.names + ["(bias)"]
        shap = pl.DataFrame({"feature": names,
                             "mean_shap": con.mean(0), "mean_abs_shap": np.abs(con).mean(0),
                             "mean_shap_south": con[south].mean(0), "mean_shap_north": con[~south].mean(0),
                             "mean_abs_shap_day": np.abs(con[day]).mean(0)})
        shap = shap.sort("mean_abs_shap", descending=True)
        if m.resid:   # 查表值不是樹的一部分，另外列一行讓讀表的人知道總預測＝查表＋樹
            shap = pl.concat([shap, pl.DataFrame({"feature": ["(lookup_base，不是樹)"], "mean_shap": [float(base.mean())],
                                                  "mean_abs_shap": [float(np.abs(base).mean())],
                                                  "mean_shap_south": [float(base[south].mean())],
                                                  "mean_shap_north": [float(base[~south].mean())],
                                                  "mean_abs_shap_day": [float(np.abs(base[day]).mean())]})])
        shap.write_csv(PARAMS / f"{NAME}_shap_2027.csv")
        chk = float(np.max(np.abs(con.sum(1) + (base if m.resid else 0) - pred["y_hat"].to_numpy())))
        d["shap_2027_check_max_abs_diff"] = chk
        print(f"  SHAP 加總＋查表＝預測 的最大差 {chk:.2e}；重要度與 SHAP 已存")
        print(imp.head(12))
    if split != "forecast":
        s = bt.score(pred)
        d.setdefault("scores", {})[split] = {k: float(v) for k, v in s.items()}
    save_json(d)


def gpu():
    """選定設定在 forecast fold（訓練資料最多的一折）上比較 CPU 與 GPU（OpenCL）的種樹時間，各 3 次取中位數。"""
    d = load_json()
    cfg = d["final_cfg"]
    f = bt.folds("forecast")[0]
    train, test = bt.fold_data(f)
    out = {"fold": f["holiday"], "repeats": 3}
    preds = {}
    for dev in ["cpu", "gpu"]:
        secs = []
        try:
            for _ in range(3):
                m = LGBM(cfg, train_end=f["train_end"], device=dev).fit(train)
                secs.append(m.lgb_sec)
            preds[dev] = m.predict(test)
            out[dev] = {"lgb_sec": [round(s, 3) for s in secs], "median_sec": round(float(np.median(secs)), 3),
                        "n_rows": m.n_train, "n_trees": m.booster.num_trees()}
            print(f"  {dev}: 種樹 {np.median(secs):.2f}s（{m.n_train:,} 列、{m.booster.num_trees()} 棵）", flush=True)
        except Exception as e:  # GPU 版跑不起來就記錄錯誤訊息
            out[dev] = {"error": repr(e)}
            print(f"  {dev}: 失敗 {e!r}", flush=True)
    if "cpu" in preds and "gpu" in preds:
        ff = test["ff"].to_numpy()
        diff_min = ff * np.abs(np.exp(preds["gpu"]) - np.exp(preds["cpu"]))
        out["pred_diff_minutes_max"] = float(diff_min.max())
        out["pred_diff_minutes_mean"] = float(diff_min.mean())
        out["gpu_over_cpu"] = round(out["gpu"]["median_sec"] / out["cpu"]["median_sec"], 2)
        print(f"  GPU／CPU 時間比 {out['gpu_over_cpu']}；2027 預測差最大 {out['pred_diff_minutes_max']:.4f} 分")
    out["note"] = "lgb_sec 只算 lgb.train（不含查表 oof 與特徵矩陣）；GPU＝device_type='gpu'（OpenCL, NVIDIA GB10）、gpu_use_dp=True"
    d["gpu"] = out
    save_json(d)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "tune"
    if mode == "tune":
        tune()
    elif mode in ("test", "forecast"):
        final(mode)
    elif mode == "gpu":
        gpu()
    else:
        raise SystemExit(f"不認得的模式 {mode}")
