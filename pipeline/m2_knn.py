"""第 2 階：KNN（K 個最近鄰居）。

做法：把每一天（每條路線分開）用日曆特徵加上四個月前的平常塞車水準（ref_mid_log）描述成一個點，
      找訓練期裡最像的 K 天，把那 K 天的 24 小時行車時間曲線（y）取加權平均，當作這一天的預測。
      例如 2027 春節的除夕（週五、連假第 2 天），每條路線最近的鄰居都是 2024 年的除夕（同樣是週五、連假第 2 天），
      其他鄰居是往年春節的小年夜、除夕、初一；2025 年的除夕是週二，反而不在其中（報告 5.3 節由程式算出這個例子）。
鄰居的定義只看日曆和四個月前的平常水準（都是事前知道的），不看當天車況，所以可以拿來預測四個月後的連假。

特徵縮放：日曆特徵的單位差很多（「離下一個連假幾天」是 0～60，「是不是放假」是 0／1），
          不縮放的話距離幾乎只由「離下一個連假幾天」決定。這裡比較三種：不縮放、標準化（z 分數）、最小最大縮放，
          結果寫進 results/params/M2_knn.json，報告用來說明特徵縮放的作用。

用法：python -I pipeline/m2_knn.py tune | test | forecast
"""
import json
import sys
from pathlib import Path

import numpy as np
import polars as pl
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import MinMaxScaler, StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parent))
import backtest as bt  # noqa: E402
import features as ft  # noqa: E402
from common import RESULTS  # noqa: E402

PARAMS = RESULTS / "params"
KNN_COLS = ["is_off", "wd_sin", "wd_cos", "in_win", "in_hol", "is_pre", "is_post", "is_last", "is_first",
            "rel_start_c", "rel_end_c", "hol_len_c", "hol_day_frac", "cny", "cny_core", "fest_off_c", "qingming",
            "to_next_c", "from_prev_c", "makeup", "worker_off", "single_hol", "near_single", "doy_sin", "doy_cos",
            "ref_mid_log"]


def day_curves(df: pl.DataFrame):
    """每（路線, 日期）一列：日特徵＋24 小時的 y（缺的小時 NaN）。"""
    d = ft.day_frame(df)
    days = d.group_by("corridor", "date").agg([pl.col(c).first() for c in KNN_COLS]).sort("corridor", "date")
    wide = (d.select("corridor", "date", "hour", "y")
            .pivot(on="hour", index=["corridor", "date"], values="y", sort_columns=True))
    for h in range(24):
        if str(h) not in wide.columns:
            wide = wide.with_columns(pl.lit(None, dtype=pl.Float64).alias(str(h)))
    days = days.join(wide.select("corridor", "date", *[str(h) for h in range(24)]), on=["corridor", "date"], how="left")
    Y = days.select([str(h) for h in range(24)]).to_numpy().astype(np.float64)
    return days, Y


class KNN:
    def __init__(self, k=8, scaling="standard", weights="distance", scope="win"):
        self.k, self.scaling, self.weights, self.scope = k, scaling, weights, scope

    def fit(self, train):
        tr = train if self.scope == "all" else train.filter(pl.col("hol_ref").is_not_null())
        self.days, self.Y = day_curves(tr)
        X = self.days.select(KNN_COLS).to_numpy().astype(np.float64)
        self.sc = {"standard": StandardScaler(), "minmax": MinMaxScaler(), "none": None}[self.scaling]
        if self.sc is not None:
            self.sc.fit(X)
        self.X = self._scale(X)
        self.corr = self.days["corridor"].cast(pl.Utf8).to_numpy()
        # 補缺值用：訓練期同路線、同小時的中位數
        self.fill = {c: np.nanmedian(self.Y[self.corr == c], axis=0) for c in np.unique(self.corr)}

    def _scale(self, X):
        if self.sc is None:
            return X
        Xs = self.sc.transform(X)
        return np.nan_to_num(Xs, nan=0.0, posinf=0.0, neginf=0.0)

    def neighbors(self, test):
        """回傳每個測試日的鄰居（訓練日的索引與距離），給報告舉例用。"""
        days, _ = day_curves(test)
        Xq = self._scale(days.select(KNN_COLS).to_numpy().astype(np.float64))
        cq = days["corridor"].cast(pl.Utf8).to_numpy()
        res = []
        for c in np.unique(cq):
            idx = np.where(self.corr == c)[0]
            nn = NearestNeighbors(n_neighbors=min(self.k, len(idx))).fit(self.X[idx])
            q = np.where(cq == c)[0]
            dist, nb = nn.kneighbors(Xq[q])
            for qi, di, ni in zip(q, dist, nb):
                res.append((qi, idx[ni], di))
        return days, sorted(res, key=lambda r: r[0])

    def predict(self, test):
        days, nbrs = self.neighbors(test)
        P = np.full((days.height, 24), np.nan)
        for qi, ni, di in nbrs:
            Yn = self.Y[ni]
            c = days["corridor"][int(qi)]
            Yn = np.where(np.isnan(Yn), self.fill[str(c)], Yn)
            w = 1.0 / (di + 1e-6) if self.weights == "distance" else np.ones(len(ni))
            P[qi] = (w[:, None] * Yn).sum(0) / w.sum()
        key = days.select("corridor", "date").with_row_index("_d")
        t = test.select("corridor", "date", "hour").with_row_index("_i").join(key, on=["corridor", "date"], how="left").sort("_i")
        return P[t["_d"].to_numpy(), t["hour"].to_numpy()]


def tune():
    res = []
    for scaling in ["none", "minmax", "standard"]:
        for scope in ["win", "all"]:
            for k in [3, 5, 8, 12, 20, 30]:
                for w in ["uniform", "distance"]:
                    name = f"M2_knn_{scaling}_{scope}_k{k}_{w}"
                    p = bt.run(name, lambda f, a=k, b=scaling, c=w, d=scope: KNN(a, b, c, d), "valid", verbose=False)
                    s = bt.score(p)
                    res.append({"scaling": scaling, "scope": scope, "k": k, "weights": w, "mae": s["mae"], "mae_day": s["mae_day"]})
                    print(f"  {name:<36s} MAE {s['mae']:.3f}（白天 {s['mae_day']:.3f}）", flush=True)
    best = min(res, key=lambda r: r["mae"])
    by_scaling = {sc: min((r for r in res if r["scaling"] == sc), key=lambda r: r["mae"]) for sc in ["none", "minmax", "standard"]}
    PARAMS.mkdir(parents=True, exist_ok=True)
    (PARAMS / "M2_knn.json").write_text(json.dumps({"best": best, "best_by_scaling": by_scaling, "grid": res},
                                                   ensure_ascii=False, indent=1))
    print("選定：", best)
    print("各縮放方式的最佳：", {k: round(v["mae"], 3) for k, v in by_scaling.items()})
    for f in PARAMS.parent.glob("dummy"):
        pass
    bt.run("M2_knn", lambda f: KNN(best["k"], best["scaling"], best["weights"], best["scope"]), "valid")
    # 清掉調參時存的中間預測，只留正式名稱
    for p in bt.PRED_DIR.glob("M2_knn_*.valid.parquet"):
        p.unlink()


def final(split):
    best = json.loads((PARAMS / "M2_knn.json").read_text())["best"]
    bt.run("M2_knn", lambda f: KNN(best["k"], best["scaling"], best["weights"], best["scope"]), split)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "tune"
    tune() if mode == "tune" else final(mode)
