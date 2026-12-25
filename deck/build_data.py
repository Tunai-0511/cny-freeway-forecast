"""把簡報要用的數字寫成 src/data.js（window.N）：簡報裡的數字一律從這裡讀，不手抄。
來源：results/numbers.json（全部）＋ results/forecast/cny2027_hourly.csv（2027 春節逐時預測）
　　＋ 幾張圖要的原始序列（春節熱力圖、門架塞車地圖、接力法例子、2026 春節預測與實際）
講稿不在這裡：寫在 src/slides/*.js 各頁的 notes，數字一樣從 data.js 讀；報告的文字改了，講稿要另外改。
改了分析之後：r1 → f1 → r0 → 這支 → node tools/shot.mjs → node tools/notes.mjs（和 run_all.sh 同順序）。
用法：.venv/bin/python -I deck/build_data.py
"""
import csv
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
    n["deck"] = {"folds": folds(), "problem": day_series("N1_TXG_TPE", "2024-02-13"), "relay": relay_example(),
                 "cny_heat": cny_heat(), "gantry": gantry(), "pred_actual": pred_actual(), "texts": texts(),
                 "last_alt": last_alt_actual(n), "train_example": train_example(), "train_rows": train_rows(), "vote": vote_example(n), "mix": mix_rule(n)}
    OUT.write_text("// 由 deck/build_data.py 產生，不要手改\nwindow.N = " + json.dumps(n, ensure_ascii=False, separators=(",", ":"), default=str) + ";\n")
    print(f"寫入 {OUT.relative_to(ROOT)}（{OUT.stat().st_size / 1024:.0f} KB）")


if __name__ == "__main__":
    main()
