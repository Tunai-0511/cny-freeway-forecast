"""2027 春節（2/1～2/13）的預測與「幾點出門」建議。

模型：results/eval/eval.json 的最終系統（selection.final，M7 混合系統：權重只用驗證期決定，見 m7_hybrid.py）。
預測區間（80%）：最終系統在驗證＋測試全部連假的殘差（ln 尺度）10%／90% 分位數，
                  依預測的塞車程度分層（越塞的時段區間越寬）；e1 已用「驗證期估、測試期檢查」確認過覆蓋率。
建議（每條路線、每一天）：
  白天（6–21 時出發）預測最快與最慢的時刻、兩者差幾分；
  和最快差不到 5 分鐘（或 5%）的時刻都列為「差不多快」——預測誤差比這個大，硬分先後沒有意義；
  預測會塞（≥ 1.3 倍不塞時間）的時段；緊鄰「會塞」的前後一個整點列為「邊緣」（可能已經塞了），其餘才是「比較順」——
  這條規則只用驗證期定：驗證期裡，預測不塞但緊鄰預測會塞的整點，實際有三成多已經塞了，其他整點約 5%（edge_check）；
  深夜／清晨（0–5 時）通常最快，另外列出來給能夜間開車的人參考。
建議表（cny2027_reco.csv）和 forecast.json 裡的分鐘數、比例存到小數 6 位（ND）；逐時表 cny2027_hourly.csv 和
區間分位數（ln 尺度）不另外捨入。報告、簡報顯示時才捨入一次（不先捨到 1 位再取整，免得各自取整後差 1）。
對照：2024 春節（跟 2027 同樣是週四小年夜、7 天連假）同一個「距初一幾天」的實際值；連假內（vs_2024）和連假前後幾天（vs_2024_pre）分開列。

輸出：results/forecast/cny2027_hourly.csv、cny2027_reco.csv、forecast.json
用法：python -I pipeline/r1_forecast.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import backtest as bt  # noqa: E402
import m0_baselines as m0  # noqa: E402
from common import RESULTS, TARGET_NAME  # noqa: E402
from e1_evaluate import CONGEST, PI_BINS  # noqa: E402

OUT = RESULTS / "forecast"
DAY = range(6, 22)
NEAR_MIN, NEAR_PCT = 5.0, 0.05
ND = 6                      # 存到小數 6 位：報告、簡報顯示時才取整數或一位小數，只捨入一次（存 3 位時 199.4999 會先變 199.5 再進位成 200）


def rn(x):
    return None if x is None else round(float(x), ND)


def edge_flags(df: pl.DataFrame) -> pl.DataFrame:
    """逐時表（要有 corridor、t、tt_hat、ff）加上 pc＝預測會塞、edge＝預測不塞但前後一小時預測會塞（跨日也算）。"""
    d = df.sort("corridor", "t").with_columns((pl.col("tt_hat") >= CONGEST * pl.col("ff")).alias("pc"))
    d = d.with_columns(pl.col("pc").shift(1).over("corridor").alias("_pp"), pl.col("pc").shift(-1).over("corridor").alias("_pn"),
                       pl.col("t").shift(1).over("corridor").alias("_tp"), pl.col("t").shift(-1).over("corridor").alias("_tn"))
    adj = ((((pl.col("t") - pl.col("_tp")).dt.total_hours() == 1) & pl.col("_pp")).fill_null(False)
           | (((pl.col("_tn") - pl.col("t")).dt.total_hours() == 1) & pl.col("_pn")).fill_null(False))
    return d.with_columns((~pl.col("pc") & adj).alias("edge")).drop("_pp", "_pn", "_tp", "_tn")


def edge_check(final: str) -> dict:
    """「邊緣」整點有多常其實已經塞了：驗證期用來定規則；測試期只是事後檢查（看過測試期之後才算，不拿來改規則）。"""
    out = {}
    for s in ("valid", "test"):
        d = edge_flags(bt.load_pred(final, s).with_columns(pl.col("corridor").cast(pl.Utf8)))
        d = d.filter(pl.col("usable") & pl.col("tt").is_not_null()).with_columns((pl.col("tt") >= CONGEST * pl.col("ff")).alias("ac"))
        e, i, c = d.filter(pl.col("edge")), d.filter(~pl.col("pc") & ~pl.col("edge")), d.filter(pl.col("pc"))
        out[s] = {"edge_n": e.height, "edge_rate": round(float(e["ac"].mean()), ND), "calm_n": i.height,
                  "calm_rate": round(float(i["ac"].mean()), ND), "pred_cong_n": c.height, "pred_cong_rate": round(float(c["ac"].mean()), ND)}
    return out
CN_NUM = "一二三四五六七八九十"
WD = "一二三四五六日"


def offset_label(o: int) -> str:
    if o <= -3:
        return f"除夕前{-o - 1}天"
    return {-2: "小年夜", -1: "除夕"}.get(o, "初" + CN_NUM[o] if 0 <= o < 10 else str(o))


def ranges(hours: list[int]) -> str:
    if not hours:
        return "—"
    out, s, p = [], hours[0], hours[0]
    for h in hours[1:] + [None]:
        if h is not None and h == p + 1:
            p = h
            continue
        out.append(f"{s}–{p}時" if p > s else f"{s}時")     # 含頭含尾的出發時刻：6–8時＝6、7、8 時出發
        if h is not None:
            s = p = h
    return "、".join(out)


class LookupLastSplit(m0.Lookup):
    """事後分析用（看過測試期之後才做，不拿來換模型）：春節最後一天再按「初幾」分開查表。
    查不到同初幾前例的，退回原本不分初幾的「春節最後一天」。"""

    def _keys(self, df):
        last = pl.col("cny") & (pl.col("pos_key") == "last")
        return (df.with_columns(pl.when(last).then(pl.format("clast{}", pl.col("festival_offset"))).otherwise(m0.key_full(df)).alias("_k1"))
                .with_columns(pl.when(last).then(pl.lit("clast")).otherwise(m0.key_coarse(df)).alias("_k2")))


def _last_day_compare(f, actual=True):
    """一個春節的最後一天：每條路線用「不分初幾」與「分初幾」查表的逐時預測（分鐘）；有實際值就一起算誤差。"""
    train, test = bt.fold_data(f)
    sel = test.filter(pl.col("cny") & (pl.col("pos_key") == "last"))
    if actual:
        sel = sel.filter(pl.col("usable") & pl.col("tt").is_not_null())
    d = sel.select(pl.col("corridor").cast(pl.Utf8), "date", "festival_offset", "hour", "ff", *(["tt"] if actual else []))
    for name, cls in (("pooled", m0.Lookup), ("split", LookupLastSplit)):
        m = cls()
        m.fit(train)
        d = d.with_columns(pl.Series(name, sel["ff"].to_numpy() * np.exp(m.predict(sel))))
    return d.sort("corridor", "hour")


def last_day_alt(fc_hourly: pl.DataFrame) -> dict:
    """春節最後一天的位置鍵要不要分初幾：2027 的兩種估計，加上把同樣的改法放回測試期春節的事後檢查。"""
    fk = bt.folds("forecast")[0]
    d27 = _last_day_compare(fk, actual=False)
    off = int(d27["festival_offset"][0])
    rows = []
    for (c,), g in d27.group_by("corridor", maintain_order=True):
        day = g.filter(pl.col("hour").is_between(DAY.start, DAY.stop - 1))
        off_ = fc_hourly.filter((pl.col("corridor") == c) & (pl.col("date") == day["date"][0]) & pl.col("hour").is_between(DAY.start, DAY.stop - 1))
        rows.append({"corridor": c, "name": TARGET_NAME[c], "official": rn(off_["tt_hat"].max()),
                     "pooled": rn(day["pooled"].max()), "split": rn(day["split"].max()),
                     "split_hour": int(day.sort("split")["hour"][-1]), "split_hourly": [rn(v) for v in g["split"]]})
    checks = []
    for f in bt.folds("test"):
        if "春節" not in f["holiday"]:
            continue
        d = _last_day_compare(f)
        o = int(d["festival_offset"][0])
        per = []
        for (c,), g in d.group_by("corridor", maintain_order=True):
            day = g.filter(pl.col("hour").is_between(DAY.start, DAY.stop - 1))
            per.append({"corridor": c, "name": TARGET_NAME[c], "actual": rn(day["tt"].max()),
                        "pooled": rn(day["pooled"].max()), "split": rn(day["split"].max()),
                        "mae_pooled": round(float((g["pooled"] - g["tt"]).abs().mean()), ND),
                        "mae_split": round(float((g["split"] - g["tt"]).abs().mean()), ND)})
        checks.append({"holiday": f["holiday"], "date": str(d["date"][0]), "festival_offset": o, "day_label": offset_label(o),
                       "cells": d.height, "mae_pooled": round(float((d["pooled"] - d["tt"]).abs().mean()), ND),
                       "mae_split": round(float((d["split"] - d["tt"]).abs().mean()), ND), "by_corridor": per})
    return {"date": str(d27["date"][0]), "festival_offset": off, "day_label": offset_label(off), "y2027": rows, "test_check": checks}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    ev = json.loads((RESULTS / "eval" / "eval.json").read_text())
    final = ev["selection"]["final"]
    # 殘差分位數（驗證＋測試）
    res = pl.concat([bt.load_pred(final, s) for s in ("valid", "test")]).filter(pl.col("usable") & pl.col("tt").is_not_null())
    res = res.with_columns(pl.Series("b", np.digitize(res["y_hat"].to_numpy(), PI_BINS[1:-1])),
                           (pl.col("y") - pl.col("y_hat")).alias("r"))
    q = res.group_by("b").agg(pl.col("r").quantile(0.10).alias("q10"), pl.col("r").quantile(0.90).alias("q90"),
                              pl.len().alias("n")).sort("b")
    cny_res = res.filter(pl.col("hol_ref").str.contains("春節"))
    fc = bt.load_pred(final, "forecast")
    fc = fc.with_columns(pl.Series("b", np.digitize(fc["y_hat"].to_numpy(), PI_BINS[1:-1]))).join(q.drop("n"), on="b", how="left")
    fc = fc.with_columns((pl.col("ff") * (pl.col("y_hat") + pl.col("q10")).exp()).alias("lo"),
                         (pl.col("ff") * (pl.col("y_hat") + pl.col("q90")).exp()).alias("hi"))
    tb = bt.table()
    cal = tb.select("date", "festival_offset", "weekday", "holiday").unique("date")
    fc = fc.join(cal, on="date", how="left")
    # 2024 春節同位置的實際值
    a24 = (tb.filter(pl.col("hol_ref") == "2024春節").select("corridor", "festival_offset", "hour",
                                                           pl.col("tt").alias("tt_2024"), pl.col("date").alias("date_2024")))
    fc = fc.join(a24, on=["corridor", "festival_offset", "hour"], how="left")
    hourly = (edge_flags(fc.with_columns(pl.col("corridor").cast(pl.Utf8)))
              .select("corridor", "date", "weekday", "festival_offset", "holiday", "hour", "ff", "tt_hat", "lo", "hi",
                      "tt_2024", "date_2024", "pc", "edge")
              .with_columns((pl.col("tt_hat") / pl.col("ff")).alias("ratio"))
              .sort("corridor", "date", "hour"))
    hourly.write_csv(OUT / "cny2027_hourly.csv")

    rows = []
    for (c, d), g in hourly.group_by(["corridor", "date"], maintain_order=True):
        g = g.sort("hour")
        t, lo, hi, ff = g["tt_hat"].to_numpy(), g["lo"].to_numpy(), g["hi"].to_numpy(), g["ff"][0]
        day = np.array(list(DAY))
        td = t[day]
        b, w = int(day[np.argmin(td)]), int(day[np.argmax(td)])
        near = [int(h) for h in day if t[h] <= t[b] + max(NEAR_MIN, NEAR_PCT * t[b])]
        cong = [int(h) for h in range(24) if t[h] >= CONGEST * ff]
        eg = g["edge"].to_numpy()
        edge = [int(h) for h in range(24) if eg[h]]
        calm = [int(h) for h in range(24) if h not in cong and not eg[h]]
        o = int(g["festival_offset"][0])
        a = g["tt_2024"].to_numpy()
        rows.append({
            "corridor": c, "name": TARGET_NAME[c], "date": str(d), "weekday": WD[int(g["weekday"][0]) - 1],
            "day_label": offset_label(o), "festival_offset": o, "in_holiday": g["holiday"][0] is not None,
            "best_hour": b, "best_tt": rn(t[b]), "best_lo": rn(lo[b]), "best_hi": rn(hi[b]),
            "near_best": ranges(near), "near_hours": near, "worst_hour": w, "worst_tt": rn(t[w]),
            "worst_lo": rn(lo[w]), "worst_hi": rn(hi[w]),
            "save_min": rn(t[w] - t[b]), "congested": ranges(cong), "cong_hours": cong,
            "edge": ranges(edge), "edge_hours": edge, "calm": ranges(calm), "calm_hours": calm,
            "night_best_hour": int(np.argmin(t[:6])), "night_best_tt": rn(t[:6].min()),
            "ff": rn(ff), "max_width": rn((hi - lo)[day].max()),
            "peak_2024": int(np.nanargmax(np.where(np.isnan(a[day]), -np.inf, a[day])) + 6) if np.isfinite(a[day]).any() else None,
            "peak_tt_2024": rn(np.nanmax(a[day])) if np.isfinite(a[day]).any() else None,
            "date_2024": str(g["date_2024"].drop_nulls()[0]) if g["date_2024"].drop_nulls().len() else None,
        })
    reco = pl.DataFrame(rows)
    reco.drop("near_hours", "cong_hours", "edge_hours", "calm_hours").write_csv(OUT / "cny2027_reco.csv")
    # 最不確定的（路線, 日）：區間最寬
    unc = reco.sort("max_width", descending=True).head(5).select("name", "date", "day_label", "max_width").to_dicts()
    # 和 2024 同一天（同樣週四小年夜、7 天連假）比白天最塞的值；差最多的那一格，另外列出歷年「收假前同一天」的實際值
    inh = (reco.filter(pl.col("in_holiday") & pl.col("peak_tt_2024").is_not_null())
           .with_columns((pl.col("worst_tt") - pl.col("peak_tt_2024")).alias("d")))
    top = inh.sort(pl.col("d").abs(), descending=True).row(0, named=True)
    dte = int(tb.filter(pl.col("date") == pl.lit(top["date"]).str.to_date())["days_to_end"][0])
    hist = (tb.filter((pl.col("corridor").cast(pl.Utf8) == top["corridor"]) & pl.col("cny") & (pl.col("hol_ref") != "2027春節")
                      & (pl.col("days_to_end") == dte) & pl.col("hour").is_between(DAY.start, DAY.stop - 1))
            .group_by("hol_ref").agg(pl.col("tt").max().cast(pl.Float64).round(ND).alias("peak_tt"), pl.col("festival_offset").first(),
                                     pl.col("date").first().cast(pl.Utf8))
            .with_columns(pl.col("festival_offset").map_elements(offset_label, return_dtype=pl.Utf8).alias("day_label"))
            .sort("hol_ref"))
    # 那一格各模型的預測（看是不是建在查表上的模型都一起偏），以及它在查表裡用的位置鍵
    by_model = {}
    for f in sorted(bt.PRED_DIR.glob("*.forecast.parquet")):
        m = f.name.split(".")[0]
        pm = pl.read_parquet(f)
        if not {"y_hat", "ff"} <= set(pm.columns):
            continue
        pm = pm.filter((pl.col("corridor").cast(pl.Utf8) == top["corridor"]) & (pl.col("date") == pl.lit(top["date"]).str.to_date())
                       & pl.col("hour").is_between(DAY.start, DAY.stop - 1))
        if pm.height:
            by_model[m] = rn((pm["ff"] * pm["y_hat"].exp()).max())
    pos = tb.filter((pl.col("date") == pl.lit(top["date"]).str.to_date()) & (pl.col("corridor").cast(pl.Utf8) == top["corridor"]))["pos_key"][0]
    vs24 = {"n": inh.height, "median_abs_diff": round(float(inh["d"].abs().median()), ND),
            "median_abs_rel": round(float((inh["d"] / inh["peak_tt_2024"]).abs().median()), ND),
            "mean_diff": round(float(inh["d"].mean()), ND), "lower_than_2024": int((inh["d"] < 0).sum()),
            "mean_lower": round(float(inh.filter(pl.col("d") < 0)["d"].mean()), ND),
            "top": {k: top[k] for k in ("corridor", "name", "date", "day_label", "festival_offset", "worst_tt", "worst_lo",
                                        "worst_hi", "peak_tt_2024", "d")} | {"days_to_end": dte, "history": hist.to_dicts(), "pos_key": pos, "by_model": by_model}}
    # 連假前後幾天（不在連假內）也和 2024 同一天比；2024 春節在驗證期，所以也列出混合系統當時（巢狀留一）對那一天的預測
    va = bt.load_pred(final, "valid").with_columns(pl.col("corridor").cast(pl.Utf8))
    pre = []
    for x in reco.filter(~pl.col("in_holiday") & pl.col("peak_tt_2024").is_not_null()).iter_rows(named=True):
        v = va.filter((pl.col("corridor") == x["corridor"]) & (pl.col("date") == pl.lit(x["date_2024"]).str.to_date())
                      & pl.col("hour").is_between(DAY.start, DAY.stop - 1))
        pre.append({k: x[k] for k in ("corridor", "name", "date", "weekday", "day_label", "worst_hour", "worst_tt", "worst_lo", "worst_hi",
                                      "peak_2024", "peak_tt_2024", "date_2024")}
                   | {"d": rn(x["worst_tt"] - x["peak_tt_2024"]), "valid_pred_2024": rn(v["tt_hat"].max()) if v.height else None})
    pre.sort(key=lambda z: z["d"])
    out = {"final_model": final, "interval_quantiles": q.to_dicts(), "vs_2024": vs24, "vs_2024_pre": pre,
           "edge_check": edge_check(final),
           "cny_residual_q10_q90": [float(cny_res["r"].quantile(0.10)), float(cny_res["r"].quantile(0.90))],
           "all_residual_q10_q90": [float(res["r"].quantile(0.10)), float(res["r"].quantile(0.90))],
           "reco": reco.to_dicts(), "most_uncertain": unc, "last_day_alt": last_day_alt(hourly)}
    (OUT / "forecast.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    pl.Config.set_tbl_rows(120); pl.Config.set_tbl_cols(20); pl.Config.set_tbl_width_chars(250)
    print("最終系統：", final)
    print(reco.filter(pl.col("in_holiday") | (pl.col("festival_offset").is_between(-5, 7)))
          .select("name", "date", "weekday", "day_label", "best_hour", "best_tt", "near_best", "worst_hour", "worst_tt",
                  "save_min", "congested", "peak_2024"))
    print("最不確定：", unc)
    print("和 2024 同一天比：", json.dumps(vs24, ensure_ascii=False))


if __name__ == "__main__":
    main()
