"""第 3 階：k-means 分群＋分類（先找出幾種「塞車型態」，再預測那一天會是哪一型）。

想法：每條路線每一天的 24 小時行車時間曲線，其實只有幾種型態：
      幾乎不塞（平常日）、早上塞（南下首日）、下午到晚上塞（收假北上）、整天塞（春節北上）…
步驟：
  1. k-means：訓練期每（路線, 日期）的 24 小時曲線（y＝ln(行車時間÷ff)）分成 K 群，每群的平均曲線＝一種型態。
     同一群在不同路線的平均曲線不太一樣，所以每條路線各算一份群中心（該路線在那一群不到 3 天就用全體的群中心）。
  2. 分類：用事前就知道的日曆特徵＋四個月前的平常塞車水準 ref_mid（取對數）＋路線，訓練多元邏輯斯迴歸，算出「這一天屬於各型態」的機率。
     南下和北上的塞法不同（首日南下塞、收假日北上塞），可以選擇兩個方向各訓練一個分類器。
  3. 預測：Σ 機率 × 該路線那一群的平均曲線（軟分派）；或只取機率最高的那一群（硬分派）。
k-means 只用在訓練期（看得到實際曲線的日子）；要預測的日子只用日曆特徵和四個月前的平常水準，不會用到當天的實際曲線。
這個模型可以看成後面「混合專家」的簡化版：群中心＝固定的專家，分類器＝門控。

demo 模式（特徵縮放的示範）：同一份 k-means 分別吃「原始分鐘」「ln(行車時間÷ff)」「各路線各自標準化」三種輸入，
  用調整蘭德指數（ARI）看分出來的群比較像「按路線分」還是「按日子類型分」，
  結果寫進 results/params/M3_kmeans_scaling.json（報告用）。

用法：python -I pipeline/m3_kmeans.py tune | test | forecast | demo
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import polars as pl
from sklearn.cluster import KMeans
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parent))
import backtest as bt  # noqa: E402
import features as ft  # noqa: E402
from common import RESULTS  # noqa: E402
from m2_knn import KNN_COLS, day_curves  # noqa: E402

PARAMS = RESULTS / "params"
MAX_MISSING = 6          # 一天缺超過 6 個小時的曲線不拿來分群（補值會主導形狀）
MIN_MEMBERS = 3          # 某路線在某群不到 3 天 → 用全體的群中心
SEED = 0


def fill_curves(Y: np.ndarray, corr: np.ndarray, fill: dict) -> np.ndarray:
    out = Y.copy()
    for c in np.unique(corr):
        m = corr == c
        out[m] = np.where(np.isnan(Y[m]), fill[c], Y[m])
    return out


def class_features(days: pl.DataFrame) -> np.ndarray:
    X = days.select(KNN_COLS).to_numpy().astype(np.float64)
    corr = days["corridor"].cast(pl.Utf8).to_numpy()
    D = (corr[:, None] == np.array(ft.CODES)[None, :]).astype(np.float64)
    return np.nan_to_num(np.hstack([X, D]), nan=0.0)


def direction(corr: np.ndarray) -> np.ndarray:
    """南下＝返鄉（代號是 TPE_xxx），北上＝收假。"""
    return np.array(["S" if c.split("_")[1] == "TPE" else "N" for c in corr])


class Regimes:
    """分群那一段（k-means＋各路線的群中心）；分類器另外接，tune 時可以共用同一次分群。"""

    def __init__(self, k: int, scope: str):
        self.k, self.scope = k, scope

    def fit(self, train: pl.DataFrame):
        tr = train if self.scope == "all" else train.filter(pl.col("hol_ref").is_not_null())
        days, Y = day_curves(tr)
        corr = days["corridor"].cast(pl.Utf8).to_numpy()
        self.fill = {c: np.nanmedian(Y[corr == c], axis=0) for c in np.unique(corr)}
        ok = np.isnan(Y).sum(axis=1) <= MAX_MISSING
        Yf = fill_curves(Y, corr, self.fill)[ok]
        km = KMeans(n_clusters=self.k, n_init=10, random_state=SEED).fit(Yf)
        self.labels = km.labels_
        self.pooled = km.cluster_centers_
        self.cent = {}
        for c in np.unique(corr):
            mc = corr[ok] == c
            C = self.pooled.copy()
            for j in range(self.k):
                sel = mc & (self.labels == j)
                if sel.sum() >= MIN_MEMBERS:
                    C[j] = Yf[sel].mean(axis=0)
            self.cent[c] = C
        self.days = days.filter(pl.Series(ok))
        self.X = class_features(self.days)
        self.corr = corr[ok]
        return self


class Gate:
    """分類器：日曆特徵＋ref_mid（取對數）＋路線 → 各型態的機率。by＝pooled（全部一起）或 direction（南下、北上各一個）。"""

    def __init__(self, C: float, by: str):
        self.C, self.by = C, by

    def fit(self, reg: Regimes):
        self.k = reg.k
        groups = direction(reg.corr) if self.by == "direction" else np.array(["all"] * len(reg.corr))
        self.models = {}
        for g in np.unique(groups):
            m = groups == g
            sc = StandardScaler().fit(reg.X[m])
            Xs = sc.transform(reg.X[m])
            Xs[:, sc.scale_ == 0] = 0
            lab = reg.labels[m]
            if len(np.unique(lab)) == 1:          # 這個方向全部同一群：機率直接給 1
                self.models[g] = (sc, None, np.unique(lab))
                continue
            clf = LogisticRegression(alpha=1.0 / self.C, max_iter=3000).fit(Xs, lab)
            self.models[g] = (sc, clf, clf.classes_)
        return self

    def proba(self, days: pl.DataFrame) -> np.ndarray:
        X = class_features(days)
        corr = days["corridor"].cast(pl.Utf8).to_numpy()
        groups = direction(corr) if self.by == "direction" else np.array(["all"] * len(corr))
        P = np.zeros((days.height, self.k))
        for g in np.unique(groups):
            m = groups == g
            sc, clf, classes = self.models[g]
            if clf is None:
                P[np.ix_(m, classes)] = 1.0
                continue
            Xs = sc.transform(X[m])
            Xs[:, sc.scale_ == 0] = 0
            P[np.ix_(m, classes)] = clf.predict_proba(Xs)
        return P


def curves_to_rows(test: pl.DataFrame, days: pl.DataFrame, Pc: np.ndarray) -> np.ndarray:
    key = days.select("corridor", "date").with_row_index("_d")
    t = (test.select("corridor", "date", "hour").with_row_index("_i")
         .join(key, on=["corridor", "date"], how="left").sort("_i"))
    return Pc[t["_d"].to_numpy(), t["hour"].to_numpy()]


def predict_curves(reg: Regimes, gate: Gate, days: pl.DataFrame, soft: bool) -> np.ndarray:
    P = gate.proba(days)
    corr = days["corridor"].cast(pl.Utf8).to_numpy()
    out = np.zeros((days.height, 24))
    for i, c in enumerate(corr):
        C = reg.cent.get(c, reg.pooled)
        out[i] = P[i] @ C if soft else C[P[i].argmax()]
    return out


class KMeansRegime:
    """給 backtest.run 用的完整模型。"""

    def __init__(self, k=6, scope="win", C=1.0, by="direction", soft=True):
        self.k, self.scope, self.C, self.by, self.soft = k, scope, C, by, soft

    def fit(self, train):
        self.reg = Regimes(self.k, self.scope).fit(train)
        self.gate = Gate(self.C, self.by).fit(self.reg)

    def predict(self, test):
        days, _ = day_curves(test)
        return curves_to_rows(test, days, predict_curves(self.reg, self.gate, days, self.soft))

    def proba(self, test):
        days, _ = day_curves(test)
        return days, self.gate.proba(days)


def tune():
    """同一次分群共用給多個分類器設定，省時間；評分方式跟 backtest.score 一樣（分鐘 MAE）。"""
    grid_k, scopes, Cs, bys = [2, 3, 4, 5, 6, 8, 10, 12], ["win", "all"], [0.1, 1.0, 10.0], ["pooled", "direction"]
    preds = {}
    t0 = time.time()
    for f in bt.folds("valid"):
        train, test = bt.fold_data(f)
        days, _ = day_curves(test)
        base = test.select("corridor", "t", "date", "hour", "hol_ref", "pos_key", "y", "tt", "ff", "usable")
        for scope in scopes:
            for k in grid_k:
                reg = Regimes(k, scope).fit(train)
                for by in bys:
                    for C in Cs:
                        gate = Gate(C, by).fit(reg)
                        for soft in (True, False):
                            yh = curves_to_rows(test, days, predict_curves(reg, gate, days, soft))
                            preds.setdefault((scope, k, by, C, soft), []).append(base.with_columns(pl.Series("y_hat", yh)))
        print(f"  {f['holiday']} 完成（{time.time() - t0:.0f}s）", flush=True)
    res = []
    for (scope, k, by, C, soft), parts in preds.items():
        p = pl.concat(parts).with_columns((pl.col("ff") * pl.col("y_hat").exp()).alias("tt_hat"))
        s = bt.score(p)
        res.append({"scope": scope, "k": k, "by": by, "C": C, "soft": soft, "mae": s["mae"], "mae_day": s["mae_day"]})
    res.sort(key=lambda r: r["mae"])
    for r in res[:10]:
        print(f"  {r}")
    best = res[0]
    best_hard = min((r for r in res if not r["soft"]), key=lambda r: r["mae"])
    best_by_k = {k: min((r for r in res if r["k"] == k), key=lambda r: r["mae"]) for k in grid_k}
    PARAMS.mkdir(parents=True, exist_ok=True)
    (PARAMS / "M3_kmeans.json").write_text(json.dumps(
        {"best": best, "best_hard": best_hard, "best_by_k": best_by_k, "grid": res}, ensure_ascii=False, indent=1))
    print("選定：", best)
    print("硬分派最佳：", best_hard)
    bt.run("M3_kmeans", lambda f: KMeansRegime(best["k"], best["scope"], best["C"], best["by"], best["soft"]), "valid")


def final(split):
    b = json.loads((PARAMS / "M3_kmeans.json").read_text())["best"]
    bt.run("M3_kmeans", lambda f: KMeansRegime(b["k"], b["scope"], b["C"], b["by"], b["soft"]), split)


def day_category(days: pl.DataFrame) -> np.ndarray:
    """日子類型（報告用的標籤，不是模型特徵）。"""
    cat = (pl.when(pl.col("rel_start") < 0).then(pl.lit("連假前"))
           .when(pl.col("rel_start") == 0).then(pl.lit("連假首日"))
           .when((pl.col("rel_end") == 0) & pl.col("holiday").is_not_null()).then(pl.lit("收假日"))
           .when(pl.col("rel_end") > 0).then(pl.lit("收假後"))
           .when(pl.col("holiday").is_not_null()).then(pl.lit("連假中間"))
           .when(pl.col("weekday") >= 6).then(pl.lit("一般週末"))
           .otherwise(pl.lit("一般平日")))
    return days.select(cat).to_series().to_numpy()


def demo():
    """特徵縮放對 k-means 的影響：輸入用原始分鐘 vs ln(tt/ff) vs 各路線標準化。
    這個實驗是「目標值用哪一種尺度」的依據之一，所以只用測試期以前的資料（和不塞時間同一個截止日 FF_UNTIL）。"""
    from s6_dataset import FF_UNTIL
    tb = bt.table().filter(pl.col("usable") & (pl.col("date") <= FF_UNTIL))
    info = (tb.group_by("corridor", "date")
            .agg(pl.col("rel_start").first(), pl.col("rel_end").first(), pl.col("holiday").first(),
                 pl.col("weekday").first(), pl.col("normal").first(), pl.col("hol_ref").first()))
    wide = {}
    for v in ("tt", "y"):
        w = tb.select("corridor", "date", "hour", v).pivot(on="hour", index=["corridor", "date"], values=v, sort_columns=True)
        wide[v] = w
    days = (info.join(wide["tt"], on=["corridor", "date"]).sort("corridor", "date"))
    hours = [str(h) for h in range(24)]
    T = days.select(hours).to_numpy().astype(np.float64)
    keep = ~np.isnan(T).any(axis=1) & (days["normal"].to_numpy() | days["hol_ref"].is_not_null().to_numpy())
    days, T = days.filter(pl.Series(keep)), T[keep]
    yw = days.select("corridor", "date").join(wide["y"], on=["corridor", "date"], how="left")
    Yl = yw.select(hours).to_numpy().astype(np.float64)
    corr = days["corridor"].cast(pl.Utf8).to_numpy()
    Z = T.copy()
    for c in np.unique(corr):                       # 各路線自己標準化（每小時一欄，減平均除標準差）
        m = corr == c
        Z[m] = (T[m] - T[m].mean(axis=0)) / T[m].std(axis=0)
    cat = day_category(days)
    lab_cd = np.array([f"{d}·{c}" for d, c in zip(direction(corr), cat)])
    out = {"n_days": int(len(days)), "inputs": {}}
    for name, X in (("原始分鐘", T), ("ln(行車時間÷ff)", Yl), ("各路線標準化", Z)):
        res = {}
        for k in (4, 8):
            km = KMeans(n_clusters=k, n_init=10, random_state=SEED).fit(X)
            sizes = np.bincount(km.labels_, minlength=k).tolist()
            # 每群最多的路線占幾成：越接近 1 代表「一群＝一條路線」
            purity = float(np.mean([max(np.mean(corr[km.labels_ == j] == c) for c in np.unique(corr))
                                    for j in range(k) if (km.labels_ == j).any()]))
            # 存 6 位小數，報告和圖顯示 2 位時才不會捨入兩次（存 3 位時 0.0549 會先變 0.055 再進位成 0.06）
            res[f"k{k}"] = {
                "ari_corridor": round(float(adjusted_rand_score(corr, km.labels_)), 6),
                "ari_daytype_direction": round(float(adjusted_rand_score(lab_cd, km.labels_)), 6),
                "corridor_purity": round(purity, 6),
                "silhouette": round(float(silhouette_score(X, km.labels_, sample_size=5000, random_state=SEED)), 6),
                "sizes": sizes,
            }
        out["inputs"][name] = res
        print(name, json.dumps(res, ensure_ascii=False))
    PARAMS.mkdir(parents=True, exist_ok=True)
    (PARAMS / "M3_kmeans_scaling.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "tune"
    {"tune": tune, "demo": demo}.get(mode, lambda: final(mode))()
