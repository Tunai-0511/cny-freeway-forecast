"""報告「逐步說明」用的細節 → results/detail.json。數字全部從資料重算，報告（w1_detail.py）只讀這個檔。

  1. 彙整：旅次 → 路段通行 → 15 分鐘格 → 每小時一筆，每一步剩幾筆；缺值的原因各有多少
  2. 敘述統計、特徵的範圍、連假清單、天候日清單
  3. 一個貫穿全報告的例子（EX）：同一筆樣本從原始通行紀錄一路算到最後的預測與誤差。
     每個模型都用正式的設定重新訓練那個連假的那一折，算出來的值要和存下來的正式預測一樣，否則直接停下
  4. MAE、MSE、RMSE、MAPE、偏差：全部模型 × 驗證期／測試期 × 全部時段／壅塞時段

用法：python -I pipeline/r2_detail.py [links]    加 links 才重算 s5 的「合併／中斷」比例（要讀全部路段檔，約 1 分鐘）
"""
import datetime as dt
import json
import re
import sys
import time
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import backtest as bt  # noqa: E402  （先設好執行緒數）
import e1_evaluate as e1  # noqa: E402
import features as ft  # noqa: E402
import m0_baselines as m0  # noqa: E402
import m1_ridge as m1  # noqa: E402
import m2_knn as m2  # noqa: E402
import m3_kmeans as m3  # noqa: E402
import m4_lgbm as m4  # noqa: E402
import s6_dataset as s6  # noqa: E402
from common import CORRIDORS, DATA, RESULTS, ROOT, TARGET_SPAN  # noqa: E402

OUT = RESULTS / "detail.json"
EX = dict(corridor="N1_TXG_TPE", date=dt.date(2026, 2, 20), hour=17, holiday="2026春節")
EX_HOURS = (6, 11, 14, 17, 18)          # 誤差指標的手算例子：同一天的 5 個出發時刻
PARAMS = RESULTS / "params"
CODES = [c for c, *_ in CORRIDORS]


def params(name):
    return json.loads((PARAMS / f"{name}.json").read_text())


def is_ex(hour=None):
    return ((pl.col("corridor").cast(pl.Utf8) == EX["corridor"]) & (pl.col("date") == EX["date"])
            & (pl.col("hour") == (EX["hour"] if hour is None else hour)))


# ---------------------------------------------------------------- 1. 彙整
def etl():
    seg = pl.scan_parquet(sorted((DATA / "segment").glob("*.parquet")))
    vol = pl.scan_parquet(sorted((DATA / "volume").glob("*.parquet")))
    cor = pl.scan_parquet(sorted((DATA / "corridor").glob("*.parquet")))
    n64 = pl.col("n").cast(pl.Int64)
    s = seg.select(pl.len().alias("rows"), n64.sum().alias("passages")).collect().to_dicts()[0]
    pairs = seg.group_by("g", "g2").agg(n64.sum(), pl.len().alias("rows")).collect()
    v = vol.select(pl.len().alias("rows"), n64.sum().alias("passages"), n64.filter(pl.col("vt") == 31).sum().alias("cars")).collect().to_dicts()[0]
    by_vt = {str(a): b for a, b in vol.group_by("vt").agg(n64.sum()).collect().sort("vt").iter_rows()}
    c = cor.select(pl.len().alias("rows"), (pl.col("vt") == 31).sum().alias("cars")).collect().to_dicts()[0]
    km = lambda g: int(g[3:7])
    span = [(a[:3], a[-1], *sorted((km(a), km(b)))) for a, b in TARGET_SPAN.values()]
    used = [(n, k) for g, g2, n, k in pairs.iter_rows()
            if any(g[:3] == w == g2[:3] and g[-1] == d == g2[-1] and lo <= km(g) <= hi and lo <= km(g2) <= hi for w, d, lo, hi in span)]
    trips = {}
    for f in sorted((ROOT / "logs").glob("etl*.log")):
        for m in re.finditer(r"^(\d{8}) ([\d,]+) 筆旅次", f.read_text(errors="ignore"), re.M):
            trips[m[1]] = int(m[2].replace(",", ""))
    years = {}
    for d, k in trips.items():
        y = years.setdefault(d[:4], [0, 0])
        y[0], y[1] = y[0] + 1, y[1] + k
    size = {t: {"bytes": sum(f.stat().st_size for f in (DATA / t).glob("*.parquet"))} for t in ("segment", "volume", "corridor")}
    return {"segment": s | {"pairs": pairs.height} | size["segment"], "volume": v | {"by_vt": by_vt} | size["volume"], "corridor": c | size["corridor"],
            "used": {"pairs": len(used), "passages": sum(n for n, _ in used), "rows": sum(k for _, k in used)},
            "trips_by_year": {y: {"days": a, "trips": b} for y, (a, b) in sorted(years.items())}, "trips": sum(trips.values())}


def links():
    """s5 的規則各用在多少格子上（照 s5_relay.main 的前半段重算；只數格子，不重算目標）。"""
    import s5_relay as s5
    lk, tt, n, n_days = s5.load_links()
    nl, nb = tt.shape
    cal = pl.read_parquet(DATA / "calendar.parquet")
    off = dict(zip(cal["date"].to_list(), cal["is_off"].to_list()))
    day_off = np.array([off[(s5.EPOCH + dt.timedelta(days=i)).date()] for i in range(nb // s5.PER_DAY)])
    n3 = n.reshape(nl, nb // s5.PER_DAY, s5.PER_DAY)
    exists = n3.sum(axis=2) >= s5.LINK_MIN_DAILY
    typ = np.zeros((nl, 2, s5.PER_DAY), dtype=np.float32)
    for cls in (0, 1):
        sel = day_off == bool(cls)
        for i in range(nl):
            m = exists[i] & sel
            if m.sum() >= 5:
                typ[i, cls] = np.median(n3[i, m], axis=0)
    ex = np.repeat(exists, s5.PER_DAY, axis=1)
    typ_full = typ[:, day_off.astype(int), :].reshape(nl, nb)
    col = (typ_full >= s5.TYP_MIN) & (n < s5.COLLAPSE * typ_full) & ex
    need = (n < s5.POOL_N) & ~col & ex
    alive = int(ex.sum())
    return {"links": nl, "days": n_days, "cells": nl * nb, "alive": alive, "pooled": int(need.sum()), "collapsed": int(col.sum()),
            "direct": alive - int(need.sum()) - int(col.sum())}


def reasons(t):
    r15 = pl.read_parquet(DATA / "relay_15m.parquet").filter(pl.col("t").dt.date() <= s6.LAST_DAY)
    out = {}
    q = t.filter(pl.col("date") <= s6.LAST_DAY).with_columns(pl.col("corridor").cast(pl.Utf8))
    for c in CODES:
        a = r15.filter(pl.col("corridor").cast(pl.Utf8) == c)
        h = q.filter(pl.col("corridor") == c)
        miss = h.filter(pl.col("tt").is_null())
        out[c] = {"dep15": a.height, "ok15": int(a["tt"].is_not_nan().sum()), **{f"why{k}": int((a["reason"] == k).sum()) for k in (1, 2, 3)},
                  "cells": h.height, "missing": miss.height, "special": h.filter(pl.col("tt").is_not_null() & ~pl.col("usable")).height,
                  "usable": h.filter("usable").height, "window": h.filter(pl.col("usable") & pl.col("hol_ref").is_not_null()).height}
        assert out[c]["cells"] - out[c]["missing"] - out[c]["special"] == out[c]["usable"]
    yr = (q.with_columns(pl.col("date").dt.year().alias("yr")).group_by("yr")
          .agg(pl.col("date").n_unique().alias("days"), pl.len().alias("cells"), pl.col("usable").sum(),
               (pl.col("usable") & pl.col("hol_ref").is_not_null()).sum().alias("window")).sort("yr").to_dicts())
    return out, yr


# ---------------------------------------------------------------- 2. 敘述統計、特徵、清單
def describe(t):
    skew = lambda x: float(((x - x.mean()) ** 3).mean() / x.std() ** 3)
    out = {}
    for c in CODES:
        q = t.filter(pl.col("usable") & (pl.col("corridor").cast(pl.Utf8) == c))
        x, y = q["tt"].to_numpy().astype(float), q["y"].to_numpy().astype(float)
        out[c] = {"n": len(x), "mean": x.mean(), "std": x.std(ddof=1), "min": x.min(), "q1": np.quantile(x, .25), "med": np.median(x),
                  "q3": np.quantile(x, .75), "p95": np.quantile(x, .95), "max": x.max(), "skew": skew(x), "skew_y": skew(y),
                  "ff": float(q["ff"][0]), "km": float(q["length_km"][0]), "cong": float((x >= e1.CONGEST * q["ff"].to_numpy()).mean())}
        out[c] = {k: (v if isinstance(v, int) else round(float(v), 4)) for k, v in out[c].items()}
    return out


def feature_stats(t):
    d = ft.day_frame(t.filter(pl.col("usable") & pl.col("hol_ref").is_not_null()))
    e = ft.day_frame(t.filter(is_ex()))
    out = {}
    for c in ft.DAY_COLS + ft.HOUR_COLS + ["y_ref"]:
        x = d[c].drop_nulls().to_numpy().astype(float)
        out[c] = {"min": x.min(), "max": x.max(), "mean": x.mean(), "std": x.std(), "ex": float(e[c][0])}
        out[c] = {k: round(float(v), 4) for k, v in out[c].items()}
    return {"n": d.height, "cols": out}


def explore(t):
    """第四章補充：三種尺度的分布、前一年與今年同一個時段的相關（配對方式和 r0_numbers.follow() 一樣）。只用測試期以前的資料。"""
    a = t.filter(pl.col("usable") & (pl.col("date") <= s6.FF_UNTIL))
    q = a.filter(pl.col("holiday").is_not_null() & pl.col("hour").is_between(*bt.DAY_HOURS))
    x = q["tt"].to_numpy().astype(float)
    v = {"T": x, "ratio": x / q["ff"].to_numpy(), "log": np.log(x / q["ff"].to_numpy())}
    dist = {k: {"skew": round(float(((z - z.mean()) ** 3).mean() / z.std() ** 3), 3), "mean": round(float(z.mean()), 4), "std": round(float(z.std()), 4), "max": round(float(z.max()), 4)} for k, z in v.items()}
    bins = {"T": np.arange(0, 401, 10), "ratio": np.arange(0.9, 3.51, 0.05), "log": np.arange(-0.1, 1.31, 0.025)}
    for k, b in bins.items():
        dist[k]["edges"], dist[k]["pct"] = [round(float(e), 4) for e in b], [round(float(c) / len(x) * 100, 4) for c in np.histogram(np.clip(v[k], b[0], b[-1] - 1e-9), b)[0]]
    w0 = a.filter(pl.col("pos_key").is_not_null()).with_columns(pl.col("date").dt.year().alias("yr")).select("ref_name", "pos_key", "corridor", "hour", "yr", "y")
    k = ["ref_name", "pos_key", "corridor", "hour", "yr"]
    pr = w0.join(w0.with_columns(pl.col("yr") + 1).rename({"y": "prev"}), on=k).sort(k)
    u, w = pr["prev"].to_numpy().astype(float), pr["y"].to_numpy().astype(float)
    i = np.sort(np.random.default_rng(0).choice(len(u), 3000, replace=False))
    ex = t.filter((pl.col("corridor").cast(pl.Utf8) == EX["corridor"]) & (pl.col("pos_key") == "cny3") & (pl.col("hour") == EX["hour"]) & pl.col("usable")).sort("date")
    return {"dist": {"n": len(x), **dist}, "pair": {"n": len(u), "r": round(float(np.corrcoef(u, w)[0, 1]), 4), "mean_prev": round(float(u.mean()), 5), "mean_now": round(float(w.mean()), 5),
            "dots": [[round(float(np.exp(u[j])), 3), round(float(np.exp(w[j])), 3)] for j in i]},
            "same_slot": [{"date": str(a_), "tt": round(float(b), 1), "ratio": round(float(b / c), 2)} for a_, b, c in ex.select("date", "tt", "ff").iter_rows()]}


def route_corr(t):
    """路線之間每天塞車程度的相關（圖 eda_05 (b) 同一個算法，和存檔對得上才寫），以及換成比例的說法：
    一條路線最塞的 10% 日子裡，另一條也在自己最塞的 10% 的有幾成（互不相關的話大約 10%）。"""
    a = t.filter(pl.col("usable") & (pl.col("date") <= s6.FF_UNTIL) & pl.col("hour").is_between(*bt.DAY_HOURS)).with_columns(pl.col("corridor").cast(pl.Utf8))
    m = a.group_by("corridor", "date").agg(pl.col("y").mean()).pivot(on="corridor", index="date", values="y").drop_nulls().sort("date")
    v = {c: m[c].to_numpy() for c in ft.CODES}
    old = json.loads((RESULTS / "eda" / "eda.json").read_text())["corridor_corr"]
    c = {x: {y: round(float(np.corrcoef(m[x].rank().to_numpy(), m[y].rank().to_numpy())[0, 1]), 4) for y in ft.CODES} for x in ft.CODES}
    assert max(abs(c[x][y] - old[x][y]) for x in c for y in c) < 1e-3
    q = 0.10
    top = {x: v[x] >= np.quantile(v[x], 1 - q) for x in ft.CODES}
    both = {x: {y: round(float((top[x] & top[y]).sum() / top[x].sum()), 4) for y in ft.CODES} for x in ft.CODES}
    wd = np.array([d.isoweekday() for d in m["date"]])
    week = {x: [round(float(np.exp(v[x][wd == k].mean())), 3) for k in range(1, 8)] for x in ft.CODES}
    return {"days": m.height, "until": str(s6.FF_UNTIL), "codes": list(ft.CODES), "corr": c, "top_q": q, "top_n": int(top[ft.CODES[0]].sum()), "both": both, "weekday": week}


def lists(t):
    cal = pl.read_parquet(DATA / "calendar.parquet")
    f = pl.read_csv(DATA / "folds.csv", try_parse_dates=True).sort("win_start")
    hol = []
    for x in f.to_dicts():
        q = t.filter(pl.col("hol_ref") == x["holiday"])
        c = cal.filter(pl.col("holiday") == x["holiday"])
        hol.append({"holiday": x["holiday"], "name": x["name"], "split": x["split"], "start": str(c["date"].min()), "end": str(c["date"].max()), "days": c.height,
                    "win_days": q["date"].n_unique(), "train_end": str(x["train_end"]), "usable": int(q["usable"].sum())})
    qd = pl.read_parquet(DATA / "quality_day.parquet").select("date", "all_vol", "all_ratio", "low_traffic")
    sp = cal.filter(pl.col("special_kind").is_not_null()).select("date", "special_kind", "special_name").join(qd, on="date", how="left").sort("date")
    return hol, [{**x, "date": str(x["date"])} for x in sp.to_dicts()]


# ---------------------------------------------------------------- 3. 貫穿全報告的例子
def ex_relay(t):
    """17:00、17:15、17:30、17:45 四個出發時刻，一段一段接到終點；四個的平均就是這一筆樣本的行車時間。"""
    a, b = TARGET_SPAN[EX["corridor"]]
    ends = b.split("|")
    s = pl.read_parquet(DATA / "segment" / f"{EX['date']:%Y%m%d}.parquet")
    day = s.group_by("g", "g2").agg(pl.col("n").sum()).sort("n")
    nxt = {g: g2 for g, g2, _ in day.iter_rows()}                 # 當天配對數最多的下一個門架
    cell = {(g, g2, x): (kmh, n, km) for g, g2, x, kmh, n, km in s.select("g", "g2", "bin", "kmh", "n", "km").iter_rows()}
    deps, rows = [], []
    for m in (0, 15, 30, 45):
        at = dep = dt.datetime.combine(EX["date"], dt.time(EX["hour"], m))
        g, cars, k = a, 0, 0
        while g not in ends:
            x = at.replace(minute=at.minute // 15 * 15, second=0, microsecond=0)
            kmh, n, km = cell[(g, nxt[g], x)]
            tt = km / kmh * 60
            if m == 0:
                rows.append({"g": g, "g2": nxt[g], "km": round(km, 1), "at": f"{at:%H:%M:%S}", "bin": f"{x:%H:%M}", "n": n, "kmh": round(kmh, 1),
                             "tt": round(tt, 3), "cum": round((at - dep).total_seconds() / 60 + tt, 3)})
            at, g, cars, k = at + dt.timedelta(minutes=tt), nxt[g], cars + n, k + 1
        deps.append({"dep": f"{dep:%H:%M}", "arr": f"{at:%H:%M}", "tt": round((at - dep).total_seconds() / 60, 3), "cars": cars, "segs": k})
    x = t.filter(is_ex()).to_dicts()[0]
    mean = float(np.mean([d["tt"] for d in deps]))
    assert abs(mean - x["tt"]) < 0.05, (mean, x["tt"])
    return {"deps": deps, "rows": rows, "tt": round(float(x["tt"]), 3), "ff": round(float(x["ff"]), 3), "y": round(float(x["y"]), 5),
            "ref_mid": round(float(x["ref_mid"]), 5), "y_ref": round(float(x["y_ref"]), 5), "ref_wk": round(float(x["ref_wk"]), 3),
            "pos_key": x["pos_key"], "nmin": x["nmin"], "holiday_day": x["holiday_day"], "holiday_len": x["holiday_len"], "weekday": x["weekday"], "wk": x["wk"]}


def ex_ref(t):
    """平常水準 y_ref、ref_mid 是用哪些天算的。"""
    f = next(f for f in bt.folds("test") if f["holiday"] == EX["holiday"])
    lo, hi = EX["date"] - dt.timedelta(days=s6.REF_FROM), min(EX["date"] - dt.timedelta(days=s6.REF_TO), f["train_end"])
    q = t.filter((pl.col("corridor").cast(pl.Utf8) == EX["corridor"]) & pl.col("date").is_between(lo, hi) & pl.col("normal"))
    wk = t.filter(is_ex())["wk"][0]
    s = q.filter((pl.col("wk") == wk) & (pl.col("hour") == EX["hour"])).sort("date")
    return {"lo": str(lo), "hi": str(hi), "cap": str(f["train_end"]), "days": q["date"].n_unique(), "same": s.height, "median": round(float(s["tt"].median()), 3)}


def ex_models(t):
    f = next(f for f in bt.folds("test") if f["holiday"] == EX["holiday"])
    train, test = bt.fold_data(f)
    i = test.with_row_index("_i").filter(is_ex())["_i"][0]
    x = test.filter(is_ex())
    ff = float(x["ff"][0])
    saved = {m: float(bt.load_pred(m, "test").filter(is_ex())["y_hat"][0]) for m in e1.ORDER}
    ok = lambda name, v, tol=1e-6: (_ for _ in ()).throw(SystemExit(f"{name}：重算 {v}，正式預測 {saved[name]}")) if abs(v - saved[name]) > tol else v
    out = {"train_end": str(f["train_end"]), "train_rows": train.height, "win_rows": train.filter(pl.col("hol_ref").is_not_null()).height,
           "pred": {m: {"y": round(v, 5), "tt": round(ff * float(np.exp(v)), 3)} for m, v in saved.items()}}
    win = train.filter((pl.col("hol_ref").is_not_null()) & (pl.col("corridor").cast(pl.Utf8) == EX["corridor"]) & (pl.col("hour") == EX["hour"]))
    # 查表：三個版本各查到哪幾天
    look = {}
    for name, kw in (("B1_lookup_naive", dict(naive=True)), ("B1_lookup", {}), ("B1_lookup_norm", dict(normalize=True))):
        lk = m0.Lookup(**kw)
        lk.fit(train)
        ok(name, float(lk.predict(test)[i]))
        key = lk._keys(x)["_k1"][0]
        h = lk._keys(win).filter(pl.col("_k1") == key).sort("date")
        v = (h["y"] - h["ref_mid"].log()) if kw.get("normalize") else h["y"]
        look[name] = {"key": key, "days": [{"date": str(a), "tt": round(float(b), 1), "y": round(float(c), 4), "ref": round(float(e), 4), "v": round(float(w), 4)}
                                          for a, b, c, e, w in zip(h["date"], h["tt"], h["y"], h["ref_mid"], v)], "median": round(float(v.median()), 5)}
    out["lookup"] = look
    # 主效應複迴歸：和訓練資料平均相比，各組特徵貢獻多少
    M = m1.MainEffects()
    M.fit(train)
    tr = ft.day_frame(train.filter(pl.col("hol_ref").is_not_null()))
    mk = lambda d: np.hstack([ft.matrix(d, M.cols), np.eye(24)[d["hour"].to_numpy()]])
    con = M.m.coef_ * (mk(ft.day_frame(x))[0] - mk(tr).mean(0))
    base = float(tr["y"].mean())
    ok("M1a_ols_main", base + float(con.sum()), 1e-5)
    nd, nc = len(ft.DAY_COLS), len(ft.CORR_COLS)
    rm = ft.DAY_COLS.index("ref_mid_log")
    out["ols"] = {"n": tr.height, "p": len(con), "mean": round(base, 5), "day": round(float(con[:nd].sum() - con[rm]), 5), "ref": round(float(con[rm]), 5),
                  "corridor": round(float(con[nd:nd + nc].sum()), 5), "hour": round(float(con[nd + nc:].sum()), 5)}
    # Ridge：這條路線、這個小時自己的一條方程式
    b = params("M1b_ridge")["best"]
    R = m1.HourlyRidge(b["alpha"], b["scope"], b["keys"])
    R.fit(train)
    ok("M1b_ridge", float(R.predict(test)[i]))
    g = R.models[(EX["corridor"], EX["hour"])]
    tw = ft.day_frame(train.filter(pl.col("hol_ref").is_not_null() & pl.col("y_ref").is_not_null()))
    z = R.sc.transform(R._X(tw))
    z[:, R.sc.scale_ == 0] = 0
    m = ((tw["corridor"].cast(pl.Utf8) == EX["corridor"]) & (tw["hour"] == EX["hour"])).to_numpy()
    zx = R.sc.transform(R._X(ft.day_frame(x)))[0]
    zx[R.sc.scale_ == 0] = 0
    con = g.coef_ * (zx - z[m].mean(0))
    names = ft.DAY_COLS + ["y_ref"] + [f"key:{k}" for k in R.keys]
    base = float(tw["y"].to_numpy()[m].mean())
    ok("M1b_ridge", base + float(con.sum()), 1e-5)
    top = np.argsort(-np.abs(con))[:8]
    out["ridge"] = {"n": int(m.sum()), "p": len(con), "mean": round(base, 5), "top": [{"f": names[j], "z": round(float(zx[j]), 3), "coef": round(float(g.coef_[j]), 5), "c": round(float(con[j]), 5)} for j in top],
                    "rest": round(float(con.sum() - con[top].sum()), 5), "alpha": b["alpha"]}
    # KNN：最像的 K 天
    b = params("M2_knn")["best"]
    K = m2.KNN(b["k"], b["scaling"], b["weights"], b["scope"])
    K.fit(train)
    ok("M2_knn", float(K.predict(test)[i]))
    days, nb = K.neighbors(test)
    q = days.with_row_index("_d").filter((pl.col("corridor").cast(pl.Utf8) == EX["corridor"]) & (pl.col("date") == EX["date"]))["_d"][0]
    _, ni, di = next(r for r in nb if r[0] == q)
    w = 1 / (di + 1e-6)
    info = {r["date"]: r for r in t.filter((pl.col("corridor").cast(pl.Utf8) == EX["corridor"]) & (pl.col("hour") == EX["hour"])).select("date", "hol_ref", "pos_key", "festival_offset", "weekday", "holiday_day", "tt").iter_rows(named=True)}
    out["knn"] = {"k": b["k"], "cols": len(m2.KNN_COLS), "pool": int((K.corr == EX["corridor"]).sum()),
                  "days": [{"date": str(K.days["date"][int(j)]), "d": round(float(d), 4), "w": round(float(v / w.sum()), 5), "y": round(float(K.Y[j, EX["hour"]]), 5),
                            **{k: info[K.days["date"][int(j)]][k] for k in ("hol_ref", "pos_key", "festival_offset", "weekday", "holiday_day")},
                            "tt": round(float(info[K.days["date"][int(j)]]["tt"]), 1)} for j, d, v in zip(ni, di, w)]}
    grid = lambda v: [None if not np.isfinite(z) else round(float(np.exp(z)) * ff, 2) for z in v]
    out["knn"]["curves"] = [grid(K.Y[int(j)]) for j in ni]
    # k-means：每一型在這條路線這個小時的平均值 × 屬於那一型的機率
    b = params("M3_kmeans")["best"]
    C = m3.KMeansRegime(b["k"], b["scope"], b["C"], b["by"], b["soft"])
    C.fit(train)
    ok("M3_kmeans", float(C.predict(test)[i]))
    ds, Pm = C.proba(test)
    q = ds.with_row_index("_d").filter((pl.col("corridor").cast(pl.Utf8) == EX["corridor"]) & (pl.col("date") == EX["date"]))["_d"][0]
    cen = C.reg.cent[EX["corridor"]]
    sizes, own = np.bincount(C.reg.labels, minlength=b["k"]), np.bincount(C.reg.labels[C.reg.corr == EX["corridor"]], minlength=b["k"])
    pc = np.exp(C.reg.pooled)
    out["kmeans"] = {"k": b["k"], "n": len(C.reg.labels), "types": [{"id": j + 1, "n": int(sizes[j]), "own": int(own[j]), "p": round(float(Pm[q, j]), 5), "c": round(float(cen[j, EX["hour"]]), 5),
                     "day_mean": round(float(pc[j, 6:22].mean()), 3), "peak_h": int(pc[j].argmax()), "peak": round(float(pc[j].max()), 3), "curve": [round(float(z), 3) for z in pc[j]]} for j in range(b["k"])]}
    day = lambda m: [round(float(z), 2) for z in bt.load_pred(m, "test").filter((pl.col("corridor").cast(pl.Utf8) == EX["corridor"]) & (pl.col("date") == EX["date"])).sort("hour")["tt_hat"]]
    one = t.filter((pl.col("corridor").cast(pl.Utf8) == EX["corridor"]) & (pl.col("date") == EX["date"])).sort("hour")
    out["day"] = {"hours": one["hour"].to_list(), "actual": [None if z is None else round(float(z), 2) for z in one["tt"]], **{m: day(m) for m in e1.ORDER}}
    # LightGBM：查表值＋300 棵樹的修正
    cfg = params("M4_lgbm")["final_cfg"]
    L = m4.LGBM(cfg, train_end=f["train_end"]).fit(train)
    B = L.base_of(test)
    X = m4.design(test, B)
    ok("M4_lgbm", float(L.predict_X(X[i:i + 1], B[i:i + 1])[0]), 1e-9)
    n = cfg["n_estimators"]
    part = [{"n": k, "add": round(float(L.booster.predict(X[i:i + 1][:, L.col_idx], num_iteration=k)[0]), 5)} for k in (1, 5, 10, 30, 60, 100, 200, n)]
    node, path = L.booster.dump_model(num_iteration=1)["tree_info"][0]["tree_structure"], []
    row = X[i][L.col_idx]
    while "split_feature" in node:
        k, v = node["split_feature"], row[node["split_feature"]]
        cat = node["decision_type"] == "=="
        left = (str(int(v)) in str(node["threshold"]).split("||")) if cat else v <= node["threshold"]
        path.append({"f": L.names[k], "v": round(float(v), 4), "op": node["decision_type"], "thr": node["threshold"], "yes": bool(left)})
        node = node["left_child"] if left else node["right_child"]
    con = L.booster.predict(X[i:i + 1][:, L.col_idx], pred_contrib=True)[0]
    top = np.argsort(-np.abs(con[:-1]))[:8]
    out["lgbm"] = {"n_train": L.n_train, "features": len(L.names), "base": round(float(B[i]), 5), "steps": part, "every": [round(float(L.booster.predict(X[i:i + 1][:, L.col_idx], num_iteration=k_)[0]), 5) for k_ in range(1, n + 1)], "tree1": {"path": path, "leaf": round(float(node["leaf_value"]), 6), "leaf_n": node["leaf_count"]},
                   "bias": round(float(con[-1]), 5), "top": [{"f": L.names[j], "v": round(float(row[j]), 4), "c": round(float(con[j]), 5)} for j in top], "rest": round(float(con[:-1].sum() - con[top].sum()), 5)}
    # 前三名平均、混合系統
    ens = json.loads((RESULTS / "eval" / "eval.json").read_text())["ens_members"]
    ok("ENS", float(np.mean([saved[m] for m in ens])))
    H = params("HYB")
    ratio = float(np.exp(saved[H["regime_model"]]))
    k = int(np.searchsorted(H["cuts"], ratio, side="right"))
    W = H["final"]["weights"][k]
    parts = [{"m": m, "w": round(W[j], 6), "raw": round(H["final"]["regime_weights"][k][j], 6), "tt": round(ff * float(np.exp(saved[m])), 3)} for j, m in enumerate(H["members"])]
    tot = sum(W[j] * ff * float(np.exp(saved[m])) for j, m in enumerate(H["members"]))
    ok("HYB", float(np.log(tot / ff)), 1e-6)
    out["hyb"] = {"ratio": round(ratio, 4), "regime": k, "parts": parts, "tt": round(tot, 3), "s": H["final"]["s"], "ens": ens}
    return out


def ex_errors():
    p = bt.load_pred("HYB", "test").filter((pl.col("corridor").cast(pl.Utf8) == EX["corridor"]) & (pl.col("date") == EX["date"]) & pl.col("hour").is_in(EX_HOURS)).sort("hour")
    return [{"h": int(h), "tt": round(float(a), 1), "hat": round(float(b), 1)} for h, a, b in p.select("hour", "tt", "tt_hat").iter_rows()]


# ---------------------------------------------------------------- 4. 誤差指標
def metrics(a, p):
    e = p - a
    return {"n": len(a), "mae": round(float(np.abs(e).mean()), 4), "mse": round(float((e ** 2).mean()), 4), "rmse": round(float(np.sqrt((e ** 2).mean())), 4),
            "mape": round(float((np.abs(e) / a).mean()), 6), "bias": round(float(e.mean()), 4), "med": round(float(np.median(np.abs(e))), 4), "p90": round(float(np.quantile(np.abs(e), .9)), 4)}


def errors(t):
    out = {}
    for split in ("valid", "test"):
        d = e1.load(split, e1.available(split))
        for m in e1.ORDER:
            q = d.filter(pl.col("model") == m)
            a, p, ff, h = (q[c].to_numpy().astype(float) for c in ("tt", "tt_hat", "ff", "hour"))
            day = (h >= bt.DAY_HOURS[0]) & (h <= bt.DAY_HOURS[1])
            jam = a >= e1.CONGEST * ff
            out.setdefault(split, {})[m] = {"all": metrics(a, p), "day": metrics(a[day], p[day]), "jam": metrics(a[jam], p[jam]), "free": metrics(a[~jam], p[~jam])}
            if split == "test" and m in ("HYB", "B1_lookup_norm", "B1_lookup", "M4_lgbm"):
                out.setdefault("by_hour", {})[m] = [round(float(np.abs(p[h == k] - a[h == k]).mean()), 3) for k in range(24)]
            if split == "test" and m == "HYB":
                e = np.abs(p - a)
                out["hist"] = [{"lo": lo, "hi": hi, "n": int(((e >= lo) & (e < hi)).sum())} for lo, hi in ((0, 1), (1, 2), (2, 5), (5, 10), (10, 20), (20, 30), (30, 60), (60, 1e9))]
    d = e1.load("test", ["HYB"]).with_columns(((pl.col("tt_hat") - pl.col("tt")) ** 2).alias("se"), (pl.col("tt_hat") - pl.col("tt")).alias("e"), pl.col("corridor").cast(pl.Utf8))
    jam = d.filter(pl.col("tt") >= e1.CONGEST * pl.col("ff"))
    cut = lambda q, by: (q.group_by(by).agg(pl.len().alias("n"), pl.col("tt").mean(), pl.col("e").abs().mean().alias("mae"), pl.col("se").mean().alias("mse"), pl.col("se").mean().sqrt().alias("rmse"), (pl.col("e").abs() / pl.col("tt")).mean().alias("mape"),
                                            pl.col("e").mean().alias("bias"), (pl.col("se").sum() / q["se"].sum()).alias("share")).sort("share", descending=True).to_dicts())
    r4 = lambda rows: [{k: (round(v, 4) if isinstance(v, float) else v) for k, v in x.items()} for x in rows]
    se = np.sort(jam["se"].to_numpy().astype(float))[::-1]
    out["jam"] = {"n": jam.height, "share_rows": round(jam.height / d.height, 4), "share_se": round(float(jam["se"].sum() / d["se"].sum()), 4), "by_route": r4(cut(jam, "corridor")), "by_holiday": r4(cut(jam, "hol_ref")),
                  "top": {str(q): round(float(se[:len(se) * q // 100].sum() / se.sum()), 4) for q in (1, 5, 10)}, "bias2": round(float(jam["e"].mean() ** 2), 1), "var": round(float(jam["e"].var(ddof=0)), 1),
                  "worst": r4(jam.sort("se", descending=True).head(5).select("corridor", "date", "hour", "hol_ref", "tt", "tt_hat", "e", "se").to_dicts())}
    # 誤差最集中的那一天：佔全部壅塞誤差多少、佔它那個連假多少，以及同一個初幾歷年白天的最長行車時間（那天是不是比以前塞）
    fest = {y: d for y, d in t.filter((pl.col("ref_name") == "春節") & (pl.col("festival_offset") == 0)).select(pl.col("date").dt.year().alias("y"), "date").unique().iter_rows()}   # 每年初一
    x = cut(jam, "date")[0]
    top_hol = jam.filter(pl.col("date") == x["date"])["hol_ref"][0]
    in_hol = jam.filter(pl.col("hol_ref") == top_hol)["se"].sum()
    off = (x["date"] - fest[x["date"].year]).days
    assert top_hol.endswith("春節") and 0 <= off <= 8, (top_hol, off)
    hist = {}
    for y, d0 in sorted(fest.items()):
        q = t.filter((pl.col("date") == d0 + dt.timedelta(off)) & pl.col("usable") & pl.col("hour").is_between(*bt.DAY_HOURS)).group_by(pl.col("corridor").cast(pl.Utf8)).agg(pl.col("tt").max())
        if q.height:
            hist[str(y)] = {c: round(float(v), 1) for c, v in q.iter_rows()}
    win = t.filter((pl.col("ref_name") == "春節") & pl.col("usable") & pl.col("hour").is_between(*bt.DAY_HOURS))
    ratio = win.group_by(pl.col("date").dt.year().alias("y")).agg((pl.col("tt") / pl.col("ff")).mean()).sort("y")
    out["jam"]["day"] = {"date": str(x["date"]), "hol_ref": top_hol, "n": x["n"], "share": round(x["share"], 4), "share_in_holiday": round(float(x["share"] * jam["se"].sum() / in_hol), 4),
                         "tt": round(x["tt"], 1), "bias": round(x["bias"], 1), "offset": off, "max_by_year": hist, "cny_mean_ratio": {str(y): round(float(v), 3) for y, v in ratio.iter_rows()}}
    out["by_route"], out["by_holiday"] = r4(cut(d, "corridor")), r4(cut(d, "hol_ref"))
    old = {(s, r["model"]): r["mae"] for s in ("valid", "test") for r in json.loads((RESULTS / "eval" / "eval.json").read_text())[f"scores_{s}"]}
    for (s, m), v in old.items():
        assert abs(out[s][m]["all"]["mae"] - v) < 1e-3, (s, m)
    return out


def main():
    t0 = time.time()
    old = json.loads(OUT.read_text()) if OUT.exists() else {}
    t = bt.table()
    out = {"ex": {**EX, "date": str(EX["date"])}, "etl": etl()}
    out["links"] = links() if "links" in sys.argv or "links" not in old else old["links"]
    print(f"彙整 {time.time() - t0:.0f}s", flush=True)
    out["routes"], out["years"] = reasons(t)
    out["describe"], out["features"] = describe(t), feature_stats(t)
    out["explore"] = {**explore(t), "routes": route_corr(t)}
    out["holidays"], out["special"] = lists(t)
    out["relay"], out["ref"] = ex_relay(t), ex_ref(t)
    out["models"], out["ex_errors"] = ex_models(t), ex_errors()
    out["errors"] = errors(t)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    print(f"寫入 {OUT}（{time.time() - t0:.0f}s）")


if __name__ == "__main__":
    main()
