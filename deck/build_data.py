"""把簡報要用的數字寫成 src/data.js（window.N）：簡報裡的數字一律從這裡讀，不手抄。
來源：results/numbers.json（全部）＋ results/forecast/cny2027_hourly.csv（2027 春節逐時預測）
　　＋ 幾張圖要的原始序列（春節熱力圖、門架塞車地圖、接力法例子、2026 春節預測與實際）
講稿不在這裡：寫在 src/slides/*.js 各頁的 notes，數字一樣從 data.js 讀；報告的文字改了，講稿要另外改。
改了分析之後：r1 → f1 → r0 → 這支 → node tools/shot.mjs → node tools/notes.mjs（和 run_all.sh 同順序）。
用法：.venv/bin/python -I deck/build_data.py
"""
import csv
import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np
import polars as pl

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
import backtest as bt  # noqa: E402
import f1_figures as f1  # noqa: E402
import w1_report as w  # noqa: E402
from common import DATA  # noqa: E402

PROBLEM = ("N1_TXG_TPE", "2024-02-13")   # 簡報第 2 頁的例子，第 4、5 頁也用
OUT = Path(__file__).resolve().parent / "src" / "data.js"


def r(x, nd=1):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), nd)


def fl(x, nd=0):
    """無條件捨去到 nd 位，只給簡報上「照門檻分顏色」的格子用。門檻（車速 20／40／60／80、倍數 1.1／1.3／1.6／2）都是整數或兩位小數，
    捨去後一定和原值落在同一級；四捨五入會把 39.66 存成 40、畫成「40～60」那一級。以後門檻多了小數位，nd 要跟著加。"""
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else float(np.floor(float(x) * 10 ** nd + 1e-9)) / 10 ** nd


def hourly2027():
    out = {}
    with open(ROOT / "results" / "forecast" / "cny2027_hourly.csv", newline="") as f:
        for row in csv.DictReader(f):
            d = out.setdefault(row["corridor"], {}).setdefault(row["date"], {"ff": float(row["ff"]), "tt": [], "lo": [], "hi": [], "tt2024": []})
            d["tt"].append(r(row["tt_hat"], 3))         # 小數 3 位：簡報取整時才不會先捨到 1 位再進位（214.49→214.5→215）
            d["lo"].append(r(row["lo"], 3))
            d["hi"].append(r(row["hi"], 3))
            d["tt2024"].append(r(row["tt_2024"], 3) if row["tt_2024"] else None)
            d.setdefault("edge", []).append(row["edge"] == "true")   # 緊鄰預測會塞的整點（r1_forecast.edge_flags）
    for c in out.values():
        for d in c.values():
            assert len(d["tt"]) == 24, "每天要有 24 個小時"
    return out


def folds():
    f = pl.read_csv(DATA / "folds.csv", try_parse_dates=True).sort("win_start")
    f = f.filter(pl.col("win_start") >= bt.table()["date"].min())
    return [{k: str(v) for k, v in x.items()} for x in f.to_dicts()]


def day_series(code, day):
    """某條路線某一天的逐時實際行車時間（分）與不塞時間。"""
    d = bt.table().filter((pl.col("corridor").cast(pl.Utf8) == code) & (pl.col("date") == pl.lit(day).str.to_date())).sort("hour")
    lab = f1.offset_label(int(d["festival_offset"][0])) if d["festival_offset"][0] is not None else None
    return {"code": code, "date": day, "day_label": lab, "ff": r(d["ff"][0]), "tt": [r(v) for v in d["tt"]]}


def relay_example():
    t = pl.read_parquet(DATA / "target_60m.parquet")
    d = t.filter((pl.col("corridor") == "N1_TPE_TXG") & (pl.col("t").dt.date() == pl.date(2024, 2, 10))).sort("t")
    return {"code": "N1_TPE_TXG", "date": "2024-02-10", "day_label": "初一",
            "hour": d["t"].dt.hour().to_list(), "relay": [r(v) for v in d["tt"]],
            "p25": [r(v) for v in d["p25_obs"]], "p50": [r(v) for v in d["p50_obs"]]}


def cny_heat():
    tb = bt.table()
    out = {}
    for code in f1.CODES:
        offs, M = f1.cny_matrix(tb, code, [2022, 2023, 2024, 2025, 2026])
        out[code] = {"offs": offs, "labels": [f1.offset_label(o) for o in offs], "M": [[fl(v, 2) for v in row] for row in M]}
    return out


def gantry():
    links, edges, V = f1.gantry_matrix("20240213")
    return {"date": "2024-02-13", "day_label": "初四", "edges": [r(e) for e in edges], "V": [[fl(v, 0) for v in row] for row in V],
            "towns": [{"km": km, "name": n} for km, n in f1.GANTRY_TOWNS]}


def pred_actual(holiday="2026春節"):
    fin = w.final_model()
    fp = bt.load_pred(fin, "test").filter(pl.col("hol_ref") == holiday)
    lk = bt.load_pred(w.REF, "test").filter(pl.col("hol_ref") == holiday)
    hol = bt.table().filter((pl.col("hol_ref") == holiday) & pl.col("holiday").is_not_null())["date"]
    out = {"holiday": holiday, "model": fin, "hol_start": str(hol.min()), "hol_end": str(hol.max()), "series": {}}
    for code in ("N1_TPE_TXG", "N1_TXG_TPE"):
        a = fp.filter(pl.col("corridor") == code).sort("t")
        b = lk.filter(pl.col("corridor") == code).sort("t")
        ok = (a["usable"] & a["tt"].is_not_null()).to_list()
        out["series"][code] = {"t": [str(x)[:13] for x in a["t"]], "actual": [r(v) if o else None for v, o in zip(a["tt"], ok)],
                               "model": [r(v) for v in a["tt_hat"]], "ref": [r(v) for v in b["tt_hat"]]}
    return out


def last_alt_actual(n):
    """2/10 事後檢查頁：差最多的那條路線，在測試期同初幾收假那天的實際逐時值。"""
    la = n["forecast"]["last_day_alt"]
    x = max(la["y2027"], key=lambda r: (r["split"] - r["official"]) / r["official"])
    return {"corridor": x["corridor"], "days": [day_series(x["corridor"], tc["date"]) for tc in la["test_check"]]}


def train_example(code="N1_TPE_TXG", holiday="2024春節"):
    """「電腦怎麼學」頁的一題：模擬考裡、這條路線這個春節白天會塞的時段（實際 ≥ 塞車門檻倍不塞時），
    取混合系統猜錯分鐘數排正中間的那一格（不挑猜得特別準或特別差的）。題目欄位＝模型看得到的日曆資訊與參考值。"""
    import e1_evaluate as e1
    key = ["corridor", "date", "hour"]
    fin = w.final_model()
    h = bt.load_pred(fin, "valid").filter((pl.col("corridor").cast(pl.Utf8) == code) & (pl.col("hol_ref") == holiday) & pl.col("usable")
                                          & pl.col("hour").is_between(*bt.DAY_HOURS) & (pl.col("tt") >= e1.CONGEST * pl.col("ff")))
    h = h.with_columns((pl.col("tt_hat") - pl.col("tt")).abs().alias("ae")).sort("ae")
    m = h[h.height // 2]
    x = bt.table().join(m.select(key), on=key).to_dicts()[0]
    lk = bt.load_pred(w.REF, "valid").join(m.select(key), on=key)["tt_hat"][0]
    return {"code": code, "holiday": holiday, "model": fin, "ref_model": w.REF, "n_cells": h.height, "date": str(x["date"]), "hour": x["hour"],
            "weekday": x["weekday"], "day_label": f1.offset_label(int(x["festival_offset"])), "hol_len": x["holiday_len"], "hol_day": x["holiday_day"],
            "usual": r(x["ref_wk"], 3), "lookup": r(lk, 3), "ff": r(x["ff"], 3), "tt": r(x["tt"], 3), "guess": r(m["tt_hat"][0], 3)}


def train_rows():
    """預測 2027 用的練習題有多少：資料截止日以前、usable 的格子；決策樹只練連假前後（hol_ref 不是空的）那些。"""
    f = bt.folds("forecast")[0]
    t = bt.table().filter((pl.col("date") <= f["train_end"]) & pl.col("usable"))
    win = t.filter(pl.col("hol_ref").is_not_null())
    cfg = json.loads((ROOT / "results" / "params" / "M4_lgbm.json").read_text())
    return {"train_end": str(f["train_end"]), "rows": t.height, "win_rows": win.height, "win_holidays": win["hol_ref"].n_unique(),
            "tree_scope": (cfg.get("final_cfg") or cfg.get("best") or {}).get("scope")}


def vote_example(n, code="N1_TPE_TXG"):
    """「2027 怎麼預測」頁的一格：這條路線 2027 春節白天最塞的那一格，8 個模型各猜幾分、混合系統照那種情況的比重平均。
    混合系統的值要和存下來的預測一樣（m7_hybrid：先用 regime_model 猜的倍數判斷情況，再照該情況的權重加權平均分鐘數）。"""
    H = n["params"]["HYB"]
    rec = max((x for x in n["forecast"]["reco"] if x["corridor"] == code), key=lambda x: x["worst_tt"])
    key = ["corridor", "date", "hour"]
    hy = bt.load_pred("HYB", "forecast")
    cell = pl.DataFrame({"corridor": [code], "date": [rec["date"]], "hour": [rec["worst_hour"]]}).with_columns(
        pl.col("corridor").cast(hy.schema["corridor"]), pl.col("date").str.to_date(), pl.col("hour").cast(pl.Int8))
    g = {m: bt.load_pred(m, "forecast").join(cell, on=key).select("tt_hat", "y_hat").row(0) for m in H["members"]}
    ratio = float(np.exp(g[H["regime_model"]][1]))
    k = int(np.searchsorted(H["cuts"], ratio, side="right"))
    W = H["final"]["weights"][k]
    tot = sum(W[i] * g[m][0] for i, m in enumerate(H["members"]))
    hv = float(hy.join(cell, on=key)["tt_hat"][0])
    assert abs(tot - hv) < 0.01, (tot, hv)
    return {"code": code, "date": rec["date"], "day_label": rec["day_label"], "hour": rec["worst_hour"], "ff": r(rec["ff"], 3),
            "regime": k, "regime_ratio": r(ratio, 3), "members": [{"model": m, "tt": r(g[m][0], 3), "w": W[i]} for i, m in enumerate(H["members"])],
            "hyb": r(hv, 3), "lo": r(rec["worst_lo"], 3), "hi": r(rec["worst_hi"], 3)}


def mix_rule(n):
    """「比重怎麼來」頁：模擬考（驗證期）裡三種情況各有幾題、每個成員平均猜錯幾分鐘，和照不同比重合起來的誤差。
    比重本身讀 HYB.json；這裡用原始預測重算誤差，並確認 (1−s)·考出來的比重＋s·單一最佳成員 等於最後用的比重。"""
    H = n["params"]["HYB"]
    F, M = H["final"], H["members"]
    p = {m: bt.load_pred(m, "valid").sort("corridor", "t") for m in M}
    b = p[M[0]]
    tt = b["tt"].cast(pl.Float64).fill_null(np.nan).to_numpy()
    ok = b["usable"].to_numpy().astype(bool) & ~np.isnan(tt)
    P = np.column_stack([p[m]["tt_hat"].to_numpy() for m in M])
    g = np.searchsorted(H["cuts"], np.exp(p[H["regime_model"]]["y_hat"].to_numpy()), side="right")
    a, L, W = M.index(F["anchor"]), np.array(F["regime_weights"]), np.array(F["weights"])
    assert np.abs((1 - F["s"]) * L + F["s"] * np.eye(len(M))[a] - W).max() < 1e-5
    out = {"s": F["s"], "anchor": F["anchor"], "cuts": H["cuts"], "holidays": list(H["folds"]), "regimes": []}
    for k in range(len(W)):
        m = ok & (g == k)
        assert int(m.sum()) == F["n_rows"][k]
        err = lambda q: r(np.abs(q - tt[m]).mean(), 3)
        E = P[m] - tt[m, None]
        out["regimes"].append({"n": int(m.sum()), "mae": {x: err(P[m][:, i]) for i, x in enumerate(M)}, "learned": err(P[m] @ L[k]), "final": err(P[m] @ W[k]),
                               "alike": {x: r(np.corrcoef(E[:, a], E[:, i])[0, 1], 3) for i, x in enumerate(M)}})   # alike：和最佳成員的誤差一起變的程度
    return out


def sample_example(t, code="N1_TXG_TPE", day="2024-02-13", hour=6):
    """說明「一筆樣本」用的例子：某條路線某一天的 24 筆，以及其中一筆由幾個路段、幾筆小客車通行紀錄算出來。
    照 s5_relay 的接力規則重算一次（那個小時的 4 個出發時刻，每段取抵達時那 15 分鐘的中位數），要和 model_table 的值對得上。"""
    d0 = dt.date.fromisoformat(day)
    q = t.filter((pl.col("corridor").cast(pl.Utf8) == code) & (pl.col("date") == d0)).sort("hour")
    assert q.height == 24 and q["usable"].all()
    trip = json.loads((Path(__file__).resolve().parent / "src" / "trip.js").read_text(encoding="utf-8").split("window.TRIP = ")[1].rstrip().rstrip(";"))
    assert trip["code"] == code and trip["date"] == day
    seg = {(a, b, c): (km / kmh * 60, k) for a, b, c, kmh, k, km in pl.read_parquet(DATA / "segment" / f"{day.replace('-', '')}.parquet").select("g", "g2", "bin", "kmh", "n", "km").iter_rows()}
    tot, cars, mins = [], 0, np.zeros(len(trip["segs"]))
    for m in (0, 15, 30, 45):
        dep = at = dt.datetime.combine(d0, dt.time(hour, m))
        for i, s in enumerate(trip["segs"]):
            tt, k = seg[(s["g"], s["g2"], at.replace(minute=at.minute // 15 * 15, second=0, microsecond=0))]
            at, cars = at + dt.timedelta(minutes=tt), cars + k
            mins[i] += tt / 4          # 4 個出發時刻的平均，加起來就是這一筆的行車時間
        tot.append((at - dep).total_seconds() / 60)
    assert abs(float(np.mean(tot)) - float(q["tt"][hour])) < 0.3, (np.mean(tot), q["tt"][hour])
    return {"code": code, "date": day, "hour": hour, "tt": [r(v, 1) for v in q["tt"]], "ff": r(q["ff"][0], 3), "segs": len(trip["segs"]), "cars": cars, "mins": [r(v, 2) for v in mins]}


def passages():
    """8 條路線範圍內，小客車的路段通行紀錄有幾筆（一輛車每經過一個路段算一筆；路線重疊的路段只算一次）"""
    from common import TARGET_SPAN
    km = lambda g: int(g[3:7])   # 門架編號的里程
    q = pl.scan_parquet(sorted((DATA / "segment").glob("*.parquet"))).group_by("g", "g2").agg(pl.col("n").cast(pl.Int64).sum()).collect()
    span = [(a[:3], a[-1], *sorted((km(a), km(b)))) for a, b in TARGET_SPAN.values()]
    return sum(n for g, g2, n in q.iter_rows() if any(g[:3] == w == g2[:3] and g[-1] == d == g2[-1] and lo <= km(g) <= hi and lo <= km(g2) <= hi for w, d, lo, hi in span))


def prep_figs(n, route="N1_TPE_TXG", n_dots=1600):
    """5 分鐘版前處理各頁的圖：清理的筆數、取對數前後的分布、去年和今年的相關、k-means 的分群。
    分布和相關只用測試資料以前（s6.FF_UNTIL）的樣本，和報告的探索分析同一條規則；分群是預測 2027 真正用的那一次。"""
    import e1_evaluate as e1
    import m3_kmeans as m3
    import s6_dataset as s6
    from m2_knn import day_curves
    t = bt.table()
    # 清理：路線 × 天 × 小時 → 去掉缺值 → 去掉颱風、停班停課
    a = t.filter(pl.col("date") <= s6.LAST_DAY)
    miss, off = a.filter(pl.col("tt").is_null()), a.filter(pl.col("tt").is_not_null() & ~pl.col("usable"))
    clean = {"cells": a.height, "routes": a["corridor"].n_unique(), "days": a["date"].n_unique(), "missing": miss.height,
             "off_rows": off.height, "off_days": off["date"].n_unique(), "usable": a.filter("usable").height, "passages": passages()}
    assert clean["cells"] == clean["routes"] * clean["days"] * 24 and clean["cells"] - miss.height - off.height == clean["usable"] == n["target"]["usable_rows"]
    # 分布：連假日間，三種尺度
    q = a.filter(pl.col("usable") & (pl.col("date") <= s6.FF_UNTIL) & pl.col("holiday").is_not_null() & pl.col("hour").is_between(*bt.DAY_HOURS))
    T, r0 = q["tt"].to_numpy().astype(float), (q["tt"] / q["ff"]).to_numpy().astype(float)
    skew = lambda x: r(((x - x.mean()) ** 3).mean() / x.std() ** 3, 3)
    hist = lambda x, lo, hi, w: {"lo": lo, "w": w, "pct": [r(v / len(x) * 100, 4) for v in np.histogram(np.clip(x, lo, hi - 1e-9), np.linspace(lo, hi, round((hi - lo) / w) + 1))[0]]}
    dist = {"n": len(T), "until": str(s6.FF_UNTIL), "T": hist(T, 0, 400, 10) | {"skew": skew(T), "max": r(T.max(), 1)},
            "ratio": hist(r0, 0.9, 3.5, 0.05) | {"skew": skew(r0), "max": r(r0.max(), 3)}, "log": hist(np.log(r0), -0.1, 1.3, 0.025) | {"skew": skew(np.log(r0)), "max": r(np.log(r0).max(), 3)}}
    # 去年和今年同一個時段：配對方式和 r0_numbers.follow() 一樣
    w0 = a.filter(pl.col("usable") & (pl.col("date") <= s6.FF_UNTIL) & pl.col("pos_key").is_not_null()).with_columns(pl.col("date").dt.year().alias("yr")).select("ref_name", "pos_key", "corridor", "hour", "yr", "y")
    k = ["ref_name", "pos_key", "corridor", "hour", "yr"]
    pr = w0.join(w0.with_columns(pl.col("yr") + 1).rename({"y": "prev"}), on=k).sort(k)
    x, y, g = pr["prev"].to_numpy().astype(float), pr["y"].to_numpy().astype(float), np.log(e1.CONGEST)
    ps = n["follow"]["persist"]
    assert (int((x >= g).sum()), int((x < g).sum())) == (ps["after_cong"]["n"], ps["after_free"]["n"])
    i = np.sort(np.random.default_rng(0).choice(len(x), n_dots, replace=False))
    # 範例：第 2 頁那一天最久的那個時段，和前一年的同一個時段；第 4、5 頁用它說明「幾倍」怎麼算
    pb = t.filter((pl.col("corridor").cast(pl.Utf8) == PROBLEM[0]) & (pl.col("date") == dt.date.fromisoformat(PROBLEM[1])) & pl.col("usable")).sort("tt").tail(1).row(0, named=True)
    two = [t.filter((pl.col("corridor") == pb["corridor"]) & (pl.col("ref_name") == pb["ref_name"]) & (pl.col("pos_key") == pb["pos_key"]) & (pl.col("hour") == pb["hour"])
                    & (pl.col("date").dt.year() == yr) & pl.col("usable")).row(0, named=True) for yr in (pb["date"].year - 1, pb["date"].year)]
    assert pr.filter((pl.col("corridor") == pb["corridor"]) & (pl.col("ref_name") == pb["ref_name"]) & (pl.col("pos_key") == pb["pos_key"]) & (pl.col("hour") == pb["hour"]) & (pl.col("yr") == pb["date"].year)).height == 1
    ex = {"code": PROBLEM[0], "pos_key": pb["pos_key"], "hour": pb["hour"], "ff": r(pb["ff"], 3),
          "years": [{"date": str(q_["date"]), "tt": r(q_["tt"], 2), "ratio": r(q_["tt"] / q_["ff"], 4), "y": r(q_["y"], 4)} for q_ in two]}
    dist["ff"] = {str(c): r(v, 2) for c, v in sorted(t.group_by(pl.col("corridor").cast(pl.Utf8)).agg(pl.col("ff").first()).iter_rows())}
    # 標準化的例子：不統一單位時，KNN 的距離有多少來自「距上／下一個假日幾天」這兩欄（各欄變異數的占比）
    from m2_knn import KNN_COLS
    fc = json.loads((ROOT / "results" / "detail.json").read_text())["features"]["cols"]
    far = ("to_next_c", "from_prev_c")
    dist["scale"] = {"max": fc[far[0]]["max"], "min": fc[far[0]]["min"], "share": r(sum(fc[c]["std"] ** 2 for c in far) / sum(fc[c]["std"] ** 2 for c in KNN_COLS), 4)}
    pair = {"ex": ex, "n": len(x), "r": r(np.corrcoef(x, y)[0, 1], 4), "dots": [[r(np.exp(x[j]), 3), r(np.exp(y[j]), 3)] for j in i]}
    # k-means：和 m3_kmeans.final("forecast") 同一組設定、同一份訓練資料
    b, f = n["params"]["M3_kmeans"]["best"], bt.folds("forecast")[0]
    tr = t.filter((pl.col("date") <= f["train_end"]) & pl.col("usable"))
    R = m3.Regimes(b["k"], b["scope"]).fit(tr)
    days, Y = day_curves(tr)
    corr = days["corridor"].cast(pl.Utf8).to_numpy()
    ok = np.isnan(Y).sum(axis=1) <= m3.MAX_MISSING
    m = R.corr == route
    Q, L = m3.fill_curves(Y, corr, R.fill)[ok][m], R.labels[m]
    am, pm = Q[:, 6:12].mean(axis=1), Q[:, 12:18].mean(axis=1)
    info = R.days.filter(pl.Series(m)).select("date").join(t.filter(pl.col("corridor").cast(pl.Utf8) == route).group_by("date").agg(pl.col("holiday").first(), pl.col("weekday").first()), on="date", how="left", maintain_order="left")
    hol, wd = info["holiday"].is_not_null().to_numpy(), info["weekday"].to_numpy()
    groups = [{"k": int(j), "n": int((L == j).sum()), "hol": int(hol[L == j].sum()), "wd": [int((wd[L == j] == d).sum()) for d in range(1, 8)],
               "am": r(np.exp(am[L == j].mean()), 3), "pm": r(np.exp(pm[L == j].mean()), 3), "curve": [r(np.exp(v), 3) for v in R.cent[route][j]]} for j in np.unique(L)]
    km = {"route": route, "k": b["k"], "n_all": len(R.labels), "n": int(m.sum()), "r": r(np.corrcoef(am, pm)[0, 1], 4), "groups": groups, "min_members": m3.MIN_MEMBERS,
          "dots": [[r(np.exp(p), 3), r(np.exp(q_), 3), int(j)] for p, q_, j in zip(am, pm, L)]}
    km["mae_by_k"] = {int(j): r(v["mae"], 3) for j, v in sorted(n["params"]["M3_kmeans"]["best_by_k"].items(), key=lambda q: int(q[0]))}
    clean["example"] = sample_example(t)
    # 路線之間的相關：r2_detail.py 算好（和報告的圖核對過），報告和簡報用同一份
    routes = json.loads((ROOT / "results" / "detail.json").read_text())["explore"]["routes"]
    assert routes["codes"] == [c["code"] for c in n["target"]["corridors"]] or set(routes["codes"]) == {c["code"] for c in n["target"]["corridors"]}
    return {"clean": clean, "dist": dist, "pair": pair, "kmeans": km, "routes": routes}


def model_steps(n, code="N1_TPE_TXG"):
    """5 分鐘版第 9～13 頁：每個模型怎麼算出同一個範例（和加權平均頁的 vote_example 同一格）。
    照公式自己算一次，和 data/preds 存的預測差超過 0.01 分鐘就停下來。"""
    import backtest as bt
    import features as ft
    import m0_baselines as m0
    import m1_ridge as m1
    import m2_knn as m2
    import m3_kmeans as m3
    import m4_lgbm as m4
    from common import FEATURE_LABEL

    P, V = n["params"], vote_example(n, code)
    cname = {v: next(c["name"] for c in n["target"]["corridors"] if c["code"] == k) for k, v in m4.CODE_ID.items()}
    day, hour = str(V["date"]), V["hour"]
    f = bt.folds("forecast")[0]
    tr, te = bt.fold_data(f)
    is_c = pl.col("corridor").cast(pl.Utf8) == code
    one = te.filter(is_c & (pl.col("date").cast(pl.Utf8) == day)).sort("hour")
    q = one.filter(pl.col("hour") == hour)
    ff = q["ff"][0]
    mins = lambda y, d=2: r(ff * float(np.exp(y)), d)
    row = int(np.where((te["corridor"].cast(pl.Utf8).to_numpy() == code) & (te["date"].cast(pl.Utf8).to_numpy() == day) & (te["hour"].to_numpy() == hour))[0][0])
    saved = {m["model"]: m["tt"] for m in V["members"]}

    def check(name, y):
        if abs(ff * float(np.exp(y)) - saved[name]) > 0.01:
            raise SystemExit(f"model_steps：{name} 照公式算是 {ff * np.exp(y):.3f}，存檔是 {saved[name]}")
        return r(float(y), 4)

    def curve(name):
        x = bt.load_pred(name, "forecast").filter(is_c & (pl.col("date").cast(pl.Utf8) == day)).sort("hour")
        assert x.height == 24
        return [r(v, 2) for v in x["tt_hat"]]

    info = tr.filter(is_c).group_by("date").agg(pl.col("fest_off").first() if "fest_off" in tr.columns else pl.col("pos_key").first().alias("fest_off"),
                                                pl.col("pos_key").first(), pl.col("weekday").first())
    info = {str(x["date"]): x for x in info.to_dicts()}
    out = {"code": code, "date": day, "day_label": V["day_label"], "hour": hour, "ff": r(ff, 3), "weekday": int(q["weekday"][0])}

    # 查表法：同路線、同假期位置的每一年
    win = tr.filter(pl.col("hol_ref").is_not_null() & is_c)
    k = q.select(m0.key_full(q)).item()
    same = win.filter(m0.key_full(win) == k).sort("date", "hour")
    ys = same.filter(pl.col("hour") == hour)
    out["lookup"] = {"y": check("B1_lookup", np.median(ys["y"].to_numpy())), "key": k, "curve": curve("B1_lookup"),
                     "years": [{"date": str(d[0]), "tt": [mins(v) for v in g.sort("hour")["y"]], "hours": g.sort("hour")["hour"].to_list()} for d, g in same.group_by("date", maintain_order=True)]}

    # 複迴歸：β0 ＋ Σ βz
    b = P["M1b_ridge"]["best"]
    R = m1.HourlyRidge(b["alpha"], b["scope"], b["keys"])
    R.fit(tr)
    cols = ft.DAY_COLS + ["y_ref"] + [f"key:{x}" for x in R.keys]
    M = R.models[(code, hour)]
    z = R.sc.transform(np.nan_to_num(R._X(ft.day_frame(q))))[0]
    z[R.sc.scale_ == 0] = 0
    con = M.coef_ * z
    top = np.argsort(-np.abs(con))[:4]
    sub_ = win.filter(pl.col("y_ref").is_not_null() & (pl.col("hour") == hour))
    out["ridge"] = {"y": check("M1b_ridge", M.intercept_ + con.sum()), "b0": r(M.intercept_, 4), "n_feat": len(cols), "n_rows": sub_.height,
                    "items": [{"key": cols[i], "label": FEATURE_LABEL.get(cols[i], cols[i]), "v": r(con[i], 4)} for i in top], "rest": r(con.sum() - con[top].sum(), 4),
                    "alpha": [[x["alpha"], r(x["mae"], 5)] for x in P["M1b_ridge"]["grid"] if x["scope"] == b["scope"] and x["keys"] == b["keys"]]}

    # KNN：Σ wy ÷ Σ w，w＝1/d
    b = P["M2_knn"]["best"]
    K_ = m2.KNN(b["k"], b["scaling"], b["weights"], b["scope"])
    K_.fit(tr)
    days, nb = K_.neighbors(te)
    i = [j for j in range(days.height) if str(days["corridor"][j]) == code and str(days["date"][j]) == day][0]
    _, ni, di = [x for x in nb if x[0] == i][0]
    w = 1 / di
    w = w / w.sum()
    out["knn"] = {"n_feat": len(m2.KNN_COLS), "y": check("M2_knn", (w * K_.Y[ni][:, hour]).sum()), "curve": curve("M2_knn"),
                  "days": [{"date": str(K_.days["date"][int(a)]), "pos": info[str(K_.days["date"][int(a)])]["pos_key"], "weekday": int(info[str(K_.days["date"][int(a)])]["weekday"]),
                            "d": r(d, 3), "w": r(x, 4), "tt": [mins(v) if np.isfinite(v) else None for v in K_.Y[int(a)]]} for a, d, x in zip(ni, di, w)],
                  "k": [[x["k"], r(x["mae"], 5)] for x in P["M2_knn"]["grid"] if all(x[c] == b[c] for c in ("scope", "scaling", "weights"))]}

    # k-means：Σ pμ，p 由邏輯斯迴歸（softmax）
    b = P["M3_kmeans"]["best"]
    Q = m3.KMeansRegime(b["k"], b["scope"], b["C"], b["by"], b["soft"])
    Q.fit(tr)
    p, mu = Q.gate.proba(days)[i], Q.reg.cent[code]
    sc, clf, classes = Q.gate.models[m3.direction(np.array([code]))[0]]
    xs = sc.transform(m3.class_features(days)[i:i + 1])
    xs[:, sc.scale_ == 0] = 0
    s = clf.decision_function(xs)[0]
    if np.abs(np.exp(s - s.max()) / np.exp(s - s.max()).sum() - p[classes]).max() > 1e-6:
        raise SystemExit("model_steps：k-means 的機率不是 softmax，公式要改")
    out["kmeans"] = {"y": check("M3_kmeans", (p * mu[:, hour]).sum()), "curve": curve("M3_kmeans"),
                     "groups": [{"k": int(j), "p": r(p[j], 4), "tt": [mins(v) for v in mu[j]]} for j in np.argsort(-p)]}

    # LightGBM：F0 ＋ 每棵樹；第 1 棵樹走過的條件
    L = m4.LGBM(P["M4_lgbm"]["final_cfg"], train_end=f["train_end"])
    L.fit(tr)
    base = np.asarray(L.base_of(te))
    X = m4.design(te, base)[row:row + 1][:, L.col_idx]
    leaf = L.booster.predict(X, pred_leaf=True)[0]
    dump = L.booster.dump_model()
    names = dump["feature_names"]
    steps = np.cumsum([L.booster.get_leaf_output(t, int(j)) for t, j in enumerate(leaf)])
    node, path = dump["tree_info"][0]["tree_structure"], []
    WD = {float(np.sin(2 * np.pi * d / 7)): "一二三四五六日"[d] for d in range(7)}
    while "leaf_value" not in node:
        c, v, th = names[node["split_feature"]], X[0][node["split_feature"]], node["threshold"]
        if node["decision_type"] == "==":
            S = [int(x) for x in str(th).split("||")]
            left, text = int(v) in S, "路線為" + "、".join(cname[x] for x in S)
        else:
            left = v <= float(th)
            if c == "wd_sin":
                text = "週" + "、".join(d for x, d in WD.items() if x <= float(th))
            elif abs(float(th)) < 1e-9:          # 0／1 欄位：條件寫成「是不是」，左邊（≤0）是否
                text = FEATURE_LABEL[c]
            else:
                text = f"{FEATURE_LABEL[c]} ≤ {int(np.floor(float(th)))}" if float(v).is_integer() else f"{FEATURE_LABEL[c]} ≤ {float(th):.2f}"
        yes = (not left) if node["decision_type"] != "==" and abs(float(th)) < 1e-9 and c != "wd_sin" else left
        path.append({"feat": c, "text": text, "yes": bool(yes)})
        node = node["left_child"] if left else node["right_child"]
    if abs(node["leaf_value"] - steps[0]) > 1e-9:
        raise SystemExit("model_steps：第 1 棵樹的路徑走錯了")
    out["lgbm"] = {"y": check("M4_lgbm", base[row] + steps[-1]), "f0": mins(base[row]), "path": path, "leaf": r(steps[0], 4), "n": len(steps),
                   "tt": [mins(base[row])] + [mins(base[row] + v) for v in steps]}
    return out


def errors(n):
    """測試資料的誤差指標：MAE、MSE、RMSE、MAPE，全部時段和壅塞時段。MAE 和 e1 存的成績要一樣。"""
    import e1_evaluate as e1
    fin = w.final_model()
    p = bt.load_pred(fin, "test").filter(pl.col("usable") & pl.col("tt").is_not_null())
    a, e = p["tt"].to_numpy().astype(float), (p["tt_hat"] - p["tt"]).to_numpy().astype(float)
    jam = (p["tt"] >= e1.CONGEST * p["ff"]).to_numpy()
    f = lambda m: {"n": int(m.sum()), "mae": r(np.abs(e[m]).mean(), 4), "mse": r((e[m] ** 2).mean(), 4), "rmse": r(np.sqrt((e[m] ** 2).mean()), 4), "mape": r((np.abs(e[m]) / a[m]).mean(), 6)}
    out = {"model": fin, "all": f(np.ones(len(e), bool)), "jam": f(jam), "jam_sq_share": r((e[jam] ** 2).sum() / (e ** 2).sum(), 4), "jam_share": r(jam.mean(), 4)}
    i = np.sort(np.random.default_rng(0).choice(len(a), 2000, replace=False))   # 散布圖只畫一部分，指標用全部
    out["dots"], out["max"] = [[r(a[j], 1), r(a[j] + e[j], 1), int(jam[j])] for j in i], [r(a.max(), 1), r((a + e).max(), 1)]
    s = next(x for x in n["eval"]["scores_test"] if x["model"] == fin)
    assert abs(s["mae"] - out["all"]["mae"]) < 1e-3 and abs(s["mape_cong"] - out["jam"]["mape"]) < 1e-4
    return out


def texts():
    """報告函式算出的幾個值。簡報只用到 final_model；labels 會被 src/labels.js 換成白話名稱；
    其餘（*_short 幾段句子、corr_groups、suspect、moe_one、short）目前沒有頁面用到。"""
    RT = w.RESULT_TEXT
    sp = w.vs2024_suspect()
    return {"importance_short": RT.get("importance_short", []), "moe_short": RT.get("moe_short", []),
            "cost_short": RT.get("cost_short", []), "conclusion_short": RT.get("conclusion_short", []),
            "corr_groups": w.corr_groups(), "moe_one": bool(w.moe_one()), "final_model": w.final_model(),
            "labels": dict(w.MODEL_LABEL), "short": dict(w.SHORT),
            "suspect": ({"x": sp[0], "same": sp[1], "other": sp[2], "keyed": bool(w.key_split(sp[0]))} if sp else None)}


def main():
    w.FIGNUM.update({n: i + 1 for i, n in enumerate(w.build().order)})
    w.model_texts()
    n = json.loads((ROOT / "results" / "numbers.json").read_text())
    n["hourly2027"] = hourly2027()
    n["deck"] = {"folds": folds(), "problem": day_series(*PROBLEM), "relay": relay_example(),
                 "cny_heat": cny_heat(), "gantry": gantry(), "pred_actual": pred_actual(), "texts": texts(),
                 "last_alt": last_alt_actual(n), "train_example": train_example(), "train_rows": train_rows(), "vote": vote_example(n), "mix": mix_rule(n),
                 "prep": prep_figs(n), "errors": errors(n), "steps": model_steps(n)}
    OUT.write_text("// 由 deck/build_data.py 產生，不要手改\nwindow.N = " + json.dumps(n, ensure_ascii=False, separators=(",", ":"), default=str) + ";\n")
    print(f"寫入 {OUT.relative_to(ROOT)}（{OUT.stat().st_size / 1024:.0f} KB）")


if __name__ == "__main__":
    main()
