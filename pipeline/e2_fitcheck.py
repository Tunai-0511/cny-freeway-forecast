"""模型設定檢查：有沒有欠擬合或過擬合（只用驗證期 6 個連假，不碰測試期）。

做法：把模型的「複雜度旋鈕」從小轉到大，同時看兩種誤差
  - 訓練誤差：模型在自己的訓練資料上（每個 fold 訓練期裡的連假窗口列）的 MAE
  - 驗證誤差：同一個 fold 預測沒看過的驗證連假的 MAE
欠擬合＝兩種誤差都高；過擬合＝訓練誤差一直降、驗證誤差反而升。選定的設定應該落在驗證誤差的谷底。

  M1b 分時段 Ridge：正則化強度 alpha（越大越簡單）
  M2 KNN：鄰居數 K（越小越複雜；K＝1 就是照抄最像的那一天）
  M3 k-means：分群數 K（越大越複雜；其餘設定固定在選定的那一組）
  M4 LightGBM：樹的棵數、每棵樹的葉子數
另外：
  - LightGBM 換亂數種子的差距（驗證期差零點零幾分是不是雜訊）
  - 選模的穩定度：拿掉一個驗證連假、用其餘 5 個照同一條規則選，會不會選到別的模型
M5 LSTM、M6 混合專家的修正實驗（拿掉 7 個「認得是哪一次連假」的特徵、早停改用完整的連假窗口；M6 另比 3、6 位專家）
在各自程式的 fixcheck 模式（python -I pipeline/m5_lstm.py fixcheck、python -I pipeline/m6_moe.py fixcheck），
結果在 results/params/M5_lstm_fixcheck.json、M6_moe_fixcheck.json。

輸出 results/eval/fitcheck.json。用法：python -I pipeline/e2_fitcheck.py（全部）｜ python -I pipeline/e2_fitcheck.py kmeans（只重算 k-means 那一段，其餘沿用）
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import polars as pl
from sklearn.neighbors import NearestNeighbors

sys.path.insert(0, str(Path(__file__).resolve().parent))
import backtest as bt  # noqa: E402
import m0_baselines as m0  # noqa: E402
import m1_ridge as m1  # noqa: E402
import m2_knn as m2  # noqa: E402
import m3_kmeans as m3  # noqa: E402
import m4_lgbm as m4  # noqa: E402
from common import RESULTS  # noqa: E402

OUT = RESULTS / "eval" / "fitcheck.json"
PARAMS = RESULTS / "params"
COLS = ["corridor", "t", "date", "hour", "hol_ref", "y", "tt", "ff", "usable"]
RIDGE_A = [1, 3, 10, 30, 100, 300, 1000]
KNN_K = [1, 2, 3, 5, 8, 12, 20, 30]
KM_K = [2, 3, 4, 5, 6, 8, 10, 12]          # 和 m3_kmeans.tune 試過的群數一樣
M4_NS = [15, 30, 60, 90, 150, 210, 300, 450, 600, 900, 1200, 1800]
M4_LEAVES = [4, 7, 15, 31, 63, 127]
M4_SEEDS = [42, 43, 44, 45, 46]
SELECT_FROM = ["B0_weekday", "B1_lookup_naive", "B1_lookup", "B1_lookup_norm", "M1a_ols_main", "M1b_ridge",
               "M2_knn", "M3_kmeans", "M4_lgbm", "M5_lstm", "M6_moe"]     # 單一模型（不含平均、混合系統）


def frame(df: pl.DataFrame, yhat, fold: str) -> pl.DataFrame:
    yhat = np.asarray(yhat, dtype=np.float64)
    assert yhat.shape == (df.height,)
    return (df.select(COLS).with_columns(pl.Series("y_hat", yhat), pl.lit(fold).alias("fold"))
            .with_columns((pl.col("ff") * pl.col("y_hat").exp()).alias("tt_hat")))


def train_window(train: pl.DataFrame) -> pl.DataFrame:
    """訓練誤差的範圍：這個 fold 訓練資料裡的連假窗口列（有目標值的）。"""
    return train.filter(pl.col("hol_ref").is_not_null() & pl.col("y").is_not_null())


def mae(parts) -> float:
    return round(float(bt.score(pl.concat(parts))["mae"]), 4)


def by_hol(parts) -> dict:
    s = bt.score(pl.concat(parts), by=["fold"])
    return {r["fold"]: round(float(r["mae"]), 4) for r in s.iter_rows(named=True)}


def knn_self_out(model: m2.KNN, trw: pl.DataFrame) -> np.ndarray:
    """KNN 對訓練日的預測，但把「自己那一天」從鄰居裡拿掉（距離加權時自己的距離是 0，不拿掉訓練誤差永遠是 0）。"""
    days, _ = m2.day_curves(trw)
    Xq = model._scale(days.select(m2.KNN_COLS).to_numpy().astype(np.float64))
    cq = days["corridor"].cast(pl.Utf8).to_numpy()
    dq = days["date"].to_numpy()
    tr_dates = model.days["date"].to_numpy()
    P = np.full((days.height, 24), np.nan)
    for c in np.unique(cq):
        idx = np.where(model.corr == c)[0]
        nn = NearestNeighbors(n_neighbors=min(model.k + 1, len(idx))).fit(model.X[idx])
        q = np.where(cq == c)[0]
        dist, nb = nn.kneighbors(Xq[q])
        for qi, di, ni in zip(q, dist, nb):
            gi = idx[ni]
            keep = tr_dates[gi] != dq[qi]
            gi, di = gi[keep][:model.k], di[keep][:model.k]
            Yn = np.where(np.isnan(model.Y[gi]), model.fill[c], model.Y[gi])
            w = 1.0 / (di + 1e-6) if model.weights == "distance" else np.ones(len(gi))
            P[qi] = (w[:, None] * Yn).sum(0) / w.sum()
    key = days.select("corridor", "date").with_row_index("_d")
    t = trw.select("corridor", "date", "hour").with_row_index("_i").join(key, on=["corridor", "date"], how="left").sort("_i")
    return P[t["_d"].to_numpy(), t["hour"].to_numpy()]


def curve(acc: dict, xs, sel) -> list[dict]:
    return [{"x": x, "valid": mae(acc[x]["valid"]), "train": mae(acc[x]["train"]),
             "valid_by_hol": by_hol(acc[x]["valid"]), "selected": x == sel} for x in xs]


def simple_models(folds):
    """M1b 的 alpha、M2 的 K：每個 fold 訓練一次、預測驗證連假和自己的訓練窗口。"""
    rb = json.loads((PARAMS / "M1b_ridge.json").read_text())["best"]
    kb = json.loads((PARAMS / "M2_knn.json").read_text())["best"]
    ridge = {a: {"valid": [], "train": []} for a in RIDGE_A}
    knn = {k: {"valid": [], "train": []} for k in KNN_K}
    for f in folds:
        t0 = time.time()
        train, test = bt.fold_data(f)
        trw = train_window(train)
        for a in RIDGE_A:
            m = m1.HourlyRidge(a, rb["scope"], rb["keys"])
            m.fit(train)
            ridge[a]["valid"].append(frame(test, m.predict(test), f["holiday"]))
            ridge[a]["train"].append(frame(trw, m.predict(trw), f["holiday"]))
        for k in KNN_K:
            m = m2.KNN(k, kb["scaling"], kb["weights"], kb["scope"])
            m.fit(train)
            knn[k]["valid"].append(frame(test, m.predict(test), f["holiday"]))
            knn[k]["train"].append(frame(trw, knn_self_out(m, trw), f["holiday"]))
        print(f"  {f['holiday']}：Ridge、KNN 完成（{time.time() - t0:.0f}s）", flush=True)
    return ({"param": "alpha", "cfg": {k: rb[k] for k in ("scope", "keys")}, "rows": curve(ridge, RIDGE_A, rb["alpha"])},
            {"param": "k", "cfg": {k: kb[k] for k in ("scaling", "weights", "scope")}, "rows": curve(knn, KNN_K, kb["k"]),
             "train_note": "訓練誤差把自己那一天從鄰居裡拿掉"})


def kmeans_curve(folds):
    """M3 的分群數 K：分群範圍、分類器設定固定在選定的那一組，只轉 K。"""
    kb = json.loads((PARAMS / "M3_kmeans.json").read_text())["best"]
    acc = {k: {"valid": [], "train": []} for k in KM_K}
    for f in folds:
        t0 = time.time()
        train, test = bt.fold_data(f)
        trw = train_window(train)
        for k in KM_K:
            m = m3.KMeansRegime(k=k, scope=kb["scope"], C=kb["C"], by=kb["by"], soft=kb["soft"])
            m.fit(train)
            acc[k]["valid"].append(frame(test, m.predict(test), f["holiday"]))
            acc[k]["train"].append(frame(trw, m.predict(trw), f["holiday"]))
        print(f"  {f['holiday']}：k-means 完成（{time.time() - t0:.0f}s）", flush=True)
    rows = curve(acc, KM_K, kb["k"])
    pub = float(bt.score(bt.load_pred("M3_kmeans", "valid"))["mae"])
    assert abs(pub - next(r["valid"] for r in rows if r["selected"])) < 0.01     # 和正式的驗證期預測一致
    return {"param": "k", "cfg": {x: kb[x] for x in ("scope", "C", "by", "soft")}, "rows": rows}


def fixed_models(folds):
    """沒有複雜度旋鈕（或旋鈕已固定）的模型：選定設定下的訓練誤差和驗證誤差。
    訓練誤差比別人的驗證誤差還高＝模型本身太簡單（欠擬合）。查表另外算「留一連假」的訓練誤差：
    查表的訓練誤差包含自己（中位數裡有自己），會太樂觀。"""
    kb = json.loads((PARAMS / "M3_kmeans.json").read_text())["best"]
    make = {"B0_weekday": m0.B0, "B1_lookup_norm": lambda: m0.Lookup(normalize=True), "M1a_ols_main": m1.MainEffects,
            "M3_kmeans": lambda: m3.KMeansRegime(k=kb["k"], scope=kb["scope"], C=kb["C"], by=kb["by"], soft=kb["soft"])}
    acc = {m: {"valid": [], "train": [], "oof": []} for m in make}
    for f in folds:
        train, test = bt.fold_data(f)
        trw = train_window(train)
        for m, mk in make.items():
            mod = mk()
            mod.fit(train)
            acc[m]["valid"].append(frame(test, mod.predict(test), f["holiday"]))
            acc[m]["train"].append(frame(trw, mod.predict(trw), f["holiday"]))
            if m == "B1_lookup_norm":
                win = (train["hol_ref"].is_not_null() & train["y"].is_not_null()).to_numpy()
                acc[m]["oof"].append(frame(trw, np.asarray(mod.oof(train), dtype=float)[win], f["holiday"]))
    out = {}
    for m, a in acc.items():
        out[m] = {"valid": mae(a["valid"]), "train": mae(a["train"]), "valid_by_hol": by_hol(a["valid"])}
        if a["oof"]:
            out[m]["train_loho"] = mae(a["oof"])
        pub = float(bt.score(bt.load_pred(m, "valid"))["mae"])
        assert abs(pub - out[m]["valid"]) < 0.01, (m, pub, out[m]["valid"])     # 和正式的驗證期預測一致
    return out


def lgbm(preps, cfg, ns, insample=True):
    """同一組設定在 6 個驗證 fold 訓練一次（棵數取最大），再用前 n 棵樹預測。"""
    c = {**m4.DEFAULT, **cfg, "n_estimators": max(ns)}
    acc = {n: {"valid": [], "train": []} for n in ns}
    for hol, p in preps.items():
        m = m4.LGBM(c, train_end=p["f"]["train_end"], prep=p).fit(p["train"])
        win = p["train"]["hol_ref"].is_not_null().to_numpy()
        trw = p["train"].filter(pl.Series(win))
        for n in ns:
            acc[n]["valid"].append(frame(p["test"], m.predict_X(p["X_te"], p["base_te"] if m.resid else None, n), hol))
            if insample:
                yt = m.booster.predict(p["X_tr"][win][:, m.col_idx], num_iteration=n)
                if m.resid:
                    yt = yt + p["oof"][win]          # 殘差版：訓練列的基準是留一連假的查表值（和訓練時一樣）
                acc[n]["train"].append(frame(trw, yt, hol))
    return acc


def lgbm_checks():
    sel = json.loads((PARAMS / "M4_lgbm.json").read_text())
    fin = {k: sel["final_cfg"][k] for k in m4.TUNE_KEYS}
    n_sel = int(sel["final_cfg"]["n_estimators"])
    preps = m4.prepare("valid")
    assert len(preps) == 6 and all(p["f"]["split"] == "valid" for p in preps.values())
    t0 = time.time()
    trees = curve(lgbm(preps, fin, M4_NS), M4_NS, n_sel)
    print(f"  LightGBM 棵數曲線完成（{time.time() - t0:.0f}s）", flush=True)
    leaves = []
    for nl in M4_LEAVES:
        acc = lgbm(preps, {**fin, "num_leaves": nl}, [n_sel])
        leaves.append({"x": nl, "valid": mae(acc[n_sel]["valid"]), "train": mae(acc[n_sel]["train"]),
                       "selected": nl == fin["num_leaves"]})
    print(f"  LightGBM 葉子數完成（{time.time() - t0:.0f}s）", flush=True)
    seeds = []
    for s in M4_SEEDS:
        acc = lgbm(preps, {**fin, "seed": s}, [n_sel], insample=False)
        seeds.append({"seed": s, "valid": mae(acc[n_sel]["valid"]), "valid_by_hol": by_hol(acc[n_sel]["valid"])})
    print(f"  LightGBM 種子完成（{time.time() - t0:.0f}s）", flush=True)
    return {"cfg": fin, "n_selected": n_sel, "trees": trees, "leaves_at_n": n_sel, "leaves": leaves, "seeds": seeds}


def selection_stability():
    """拿掉一個驗證連假，用其餘 5 個連假的合併 MAE 選單一模型（同一條規則），看選到誰、被拿掉那個連假的成績。"""
    parts = []
    for m in SELECT_FROM:
        try:
            parts.append(bt.load_pred(m, "valid").select("corridor", "t", "hol_ref", "hour", "tt", "ff", "usable",
                                                         "y_hat", "tt_hat").with_columns(pl.lit(m).alias("model")))
        except FileNotFoundError:
            pass
    d = pl.concat(parts)
    hols = sorted(d["hol_ref"].unique().to_list())
    pooled = {r["model"]: float(r["mae"]) for r in bt.score(d, by=["model"]).iter_rows(named=True)}
    rows = []
    for h in hols:
        rest = {r["model"]: float(r["mae"]) for r in bt.score(d.filter(pl.col("hol_ref") != h), by=["model"]).iter_rows(named=True)}
        order = sorted(rest, key=rest.get)
        held = float(bt.score(d.filter((pl.col("hol_ref") == h) & (pl.col("model") == order[0])))["mae"])
        rows.append({"held_out": h, "pick": order[0], "pick_mae_rest": round(rest[order[0]], 4),
                     "runner_up": order[1], "runner_up_mae_rest": round(rest[order[1]], 4), "pick_mae_held": round(held, 4)})
    return {"pooled": {m: round(v, 4) for m, v in sorted(pooled.items(), key=lambda x: x[1])}, "rows": rows,
            "pick_counts": {m: sum(r["pick"] == m for r in rows) for m in {r["pick"] for r in rows}}}


def main():
    t0 = time.time()
    folds = bt.folds("valid")
    assert len(folds) == 6 and all(f["split"] == "valid" for f in folds)
    if sys.argv[1:] == ["kmeans"]:
        res = json.loads(OUT.read_text())
        res["M3_kmeans"] = kmeans_curve(folds)
        OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
        print("M3_kmeans", [(r["x"], r["train"], r["valid"]) for r in res["M3_kmeans"]["rows"]])
        return
    ridge, knn = simple_models(folds)
    res = {"note": "只用驗證期 6 個連假；訓練誤差＝每個 fold 訓練資料裡的連假窗口列", "M1b_ridge": ridge, "M2_knn": knn, "M3_kmeans": kmeans_curve(folds),
           "fixed": fixed_models(folds), "M4_lgbm": lgbm_checks(), "selection": selection_stability()}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    for k in ("M1b_ridge", "M2_knn", "M3_kmeans"):
        print(k, [(r["x"], r["train"], r["valid"]) for r in res[k]["rows"]])
    print("固定設定", {m: (v["train"], v.get("train_loho"), v["valid"]) for m, v in res["fixed"].items()})
    print("M4 棵數", [(r["x"], r["train"], r["valid"]) for r in res["M4_lgbm"]["trees"]])
    print("M4 葉子", [(r["x"], r["train"], r["valid"]) for r in res["M4_lgbm"]["leaves"]])
    print("M4 種子", [(r["seed"], r["valid"]) for r in res["M4_lgbm"]["seeds"]])
    print("選模穩定度", res["selection"]["pick_counts"])
    print(f"寫入 {OUT.relative_to(RESULTS.parent)}（{time.time() - t0:.0f}s）")


if __name__ == "__main__":
    main()
