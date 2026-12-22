"""第 1 階：複迴歸。

M1a 主效應複迴歸（課本的第一個做法）：一條方程式，y ＝ 路線 ＋ 時段 ＋ 各個日曆特徵 ＋ 四個月前的平常塞車水準 ref_mid（取對數），全部相加。
    它假設「連假前一天」對每個時段、每條路線的影響都一樣，但實際上前一天是下午塞、收假日是北上塞，
    所以預期會很差；放在這裡是為了說明「交互作用」為什麼重要。
M1b 分時段複迴歸（Ridge）：每條路線 × 每個出發小時各自一條複迴歸（8×24＝192 條），
    特徵＝日層級特徵（features.DAY_COLS：日曆特徵＋ref_mid 的對數）＋位置鍵的虛擬變數＋平常同時段的水準 y_ref。
    等於讓「連假前一天」「初一」…對每條路線、每個時段有各自的係數。
    特徵先標準化（不然 Ridge 的懲罰會偏向單位大的特徵），懲罰強度 alpha 用驗證集選。

用法：python -I pipeline/m1_ridge.py tune      # 在驗證集上選 alpha 與訓練範圍
      python -I pipeline/m1_ridge.py test      # 用選好的參數跑測試集
      python -I pipeline/m1_ridge.py forecast  # 2027 春節
"""
import json
import sys
from pathlib import Path

import numpy as np
import polars as pl
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parent))
import backtest as bt  # noqa: E402
import features as ft  # noqa: E402
from common import RESULTS  # noqa: E402

PARAMS = RESULTS / "params"


def pos_key(df: pl.DataFrame) -> pl.Series:
    k = (pl.when((pl.col("cny").cast(pl.Float64) > 0) & ~pl.col("pos_key").str.starts_with("cny")).then(pl.lit("c") + pl.col("pos_key"))
         .otherwise(pl.col("pos_key"))).fill_null("none")
    return df.select(k).to_series()


class MainEffects:
    """一條方程式：路線、時段、日曆特徵與 ref_mid（取對數）全部相加（沒有交互作用）。"""

    def fit(self, train):
        tr = ft.day_frame(train.filter(pl.col("hol_ref").is_not_null()))
        self.cols = ft.DAY_COLS + ft.CORR_COLS
        X = np.hstack([ft.matrix(tr, self.cols), np.eye(24)[tr["hour"].to_numpy()]])
        self.m = LinearRegression().fit(X, tr["y"].to_numpy())

    def predict(self, test):
        te = ft.day_frame(test)
        X = np.hstack([ft.matrix(te, self.cols), np.eye(24)[te["hour"].to_numpy()]])
        return self.m.predict(X)


class HourlyRidge:
    """每條路線 × 每個出發小時各一條 Ridge。"""

    def __init__(self, alpha=10.0, scope="win", use_keys=True):
        self.alpha, self.scope, self.use_keys = alpha, scope, use_keys

    def _X(self, df, fit=False):
        num = ft.matrix(df, ft.DAY_COLS + ["y_ref"])
        if self.use_keys:
            k = pos_key(df).to_numpy()
            if fit:
                self.keys = sorted(set(k) - {"none"})
            D = (k[:, None] == np.array(self.keys)[None, :]).astype(np.float64)
            num = np.hstack([num, D])
        return num

    def fit(self, train):
        tr = train if self.scope == "all" else train.filter(pl.col("hol_ref").is_not_null())
        tr = ft.day_frame(tr.filter(pl.col("y_ref").is_not_null()))
        X = self._X(tr, fit=True)
        self.sc = StandardScaler().fit(X)
        Xs = self.sc.transform(X)
        Xs[:, self.sc.scale_ == 0] = 0
        self.models = {}
        c = tr["corridor"].cast(pl.Utf8).to_numpy()
        h = tr["hour"].to_numpy()
        yv = tr["y"].to_numpy()
        for cc in np.unique(c):
            for hh in range(24):
                m = (c == cc) & (h == hh)
                if m.sum() >= 10:
                    self.models[(cc, hh)] = Ridge(alpha=self.alpha).fit(Xs[m], yv[m])

    def predict(self, test):
        te = ft.day_frame(test)
        Xs = self.sc.transform(np.nan_to_num(self._X(te), nan=0.0))
        Xs[:, self.sc.scale_ == 0] = 0
        out = te["y_ref"].fill_null(0).to_numpy().astype(float).copy()
        c = te["corridor"].cast(pl.Utf8).to_numpy()
        h = te["hour"].to_numpy()
        for (cc, hh), mdl in self.models.items():
            m = (c == cc) & (h == hh)
            if m.any():
                out[m] = mdl.predict(Xs[m])
        return out


def tune():
    res = []
    bt.run("M1a_ols_main", lambda f: MainEffects(), "valid")
    for scope in ["win", "all"]:
        for keys in [True, False]:
            for alpha in [1, 3, 10, 30, 100, 300]:
                name = f"M1b_ridge_{scope}_{'k' if keys else 'nok'}_a{alpha}"
                p = bt.run(name, lambda f, a=alpha, s=scope, k=keys: HourlyRidge(a, s, k), "valid", verbose=False)
                s = bt.score(p)
                res.append({"scope": scope, "keys": keys, "alpha": alpha, "mae": s["mae"], "mae_day": s["mae_day"]})
                print(f"  {name:<30s} MAE {s['mae']:.3f}（白天 {s['mae_day']:.3f}）")
    best = min(res, key=lambda r: r["mae"])
    PARAMS.mkdir(parents=True, exist_ok=True)
    (PARAMS / "M1b_ridge.json").write_text(json.dumps({"best": best, "grid": res}, ensure_ascii=False, indent=1))
    print("選定：", best)
    # 用選定的參數重跑一次，存成正式名稱；清掉調參時存的中間預測
    bt.run("M1b_ridge", lambda f: HourlyRidge(best["alpha"], best["scope"], best["keys"]), "valid")
    for p in bt.PRED_DIR.glob("M1b_ridge_*.valid.parquet"):
        p.unlink()


def final(split):
    best = json.loads((PARAMS / "M1b_ridge.json").read_text())["best"]
    bt.run("M1a_ols_main", lambda f: MainEffects(), split)
    bt.run("M1b_ridge", lambda f: HourlyRidge(best["alpha"], best["scope"], best["keys"]), split)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "tune"
    tune() if mode == "tune" else final(mode)
