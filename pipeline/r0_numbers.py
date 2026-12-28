"""把報告與簡報要用的數字收進 results/numbers.json（報告、簡報的數字大多從這裡讀，不手抄；
少數直接讀檔的見 w1_report.py、deck/build_data.py 開頭）。

來源：ETL 紀錄、日曆、品質旗標、接力法目標、模型資料表、各模型選定的參數、回測評估（e1）、過擬合檢查（e2）、
      混合系統設計比較（experiments/hybrid_design/summary.json）、2027 預測（r1）、EDA 統計（f1）。
      改了分析之後照 pipeline/run_all.sh 的順序重跑：s2→s3→s4→s5→s6→各模型（m0～m6）→m7→
      experiments/hybrid_design/make_summary.py→e1→e2→r1→f1→r0→報告。
用法：python -I pipeline/r0_numbers.py
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CORRIDORS, DATA, RESULTS, ROOT, TARGET_NAME, TARGET_SPAN  # noqa: E402


def rjson(p: Path):
    return json.loads(p.read_text()) if p.exists() else None


def etl_stats():
    days = {}
    for log in ("etl.log", "etl_reverse.log"):
        p = ROOT / "logs" / log
        if not p.exists():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^(\d{8}) ([\d,]+) 筆旅次", line)
            if m:
                days[m.group(1)] = int(m.group(2).replace(",", ""))
    files = sorted((DATA / "volume").glob("*.parquet"))
    v = np.array(list(days.values()))
    return {"days_files": len(files), "first_day": files[0].stem, "last_day": files[-1].stem,
            "days_with_trip_count": len(days), "trips_total": int(v.sum()), "trips_per_day_median": int(np.median(v)),
            "trips_per_day_min": int(v.min()), "trips_per_day_max": int(v.max()),
            "gantries": pl.scan_parquet(files).select("g").unique().collect().height,
            "bytes_parquet": sum(f.stat().st_size for t in ("corridor", "segment", "volume")
                                 for f in (DATA / t).glob("*.parquet"))}


def calendar_stats():
    cal = pl.read_parquet(DATA / "calendar.parquet")
    d0, d1 = pl.date(2021, 6, 22), pl.date(2026, 10, 5)
    d = cal.filter(pl.col("date").is_between(d0, d1))
    hol = d.filter(pl.col("holiday").is_not_null()).group_by("holiday").agg(pl.len().alias("n"))
    sp = pl.read_csv(ROOT / "raw" / "special_days.csv", comment_prefix="#", try_parse_dates=True)
    in_data = sp.filter(pl.col("date").is_between(d0, d1))   # 名單裡有幾天在資料期間之後，排除不到任何資料
    kinds = (hol.with_columns(pl.col("holiday").str.slice(4).alias("name")).group_by("name").agg(pl.len().alias("times"))
             .sort(["times", "name"], descending=[True, False]))   # 次數一樣的照名稱排，重跑順序才不會變
    return {"days": d.height, "off_days": int(d["is_off"].sum()), "long_holidays_in_data": hol.height,
            "long_holiday_days": int(hol["n"].sum()), "makeup_workdays": int(d["makeup_workday"].sum()),
            "single_holidays": int(d["single_holiday"].sum()), "worker_off_days": int(d["worker_off"].sum()),
            "holiday_times": dict(zip(kinds["name"], kinds["times"])),
            "special_days": sp.height, "special_days_in_data": in_data.height,
            "special_after_data": [str(x) for x in sp.filter(pl.col("date") > d1)["date"]], "special_kinds": sp.group_by("kind").len().sort(["len", "kind"], descending=[True, False]).to_dicts(),   # 排序固定，重跑才不會變
            "cny_2027": cal.filter(pl.col("holiday") == "2027春節").select(
                pl.col("date").min().alias("start"), pl.col("date").max().alias("end"), pl.len().alias("days")).to_dicts()[0]}


def target_stats():
    r = pl.read_parquet(DATA / "relay_15m.parquet")
    by = (r.group_by("corridor").agg(pl.col("tt").is_not_nan().mean().alias("valid_share"),
                                    (pl.col("reason") == 1).mean().alias("broken"), (pl.col("reason") == 2).mean().alias("collapse"),
                                    (pl.col("reason") == 3).mean().alias("sparse"), pl.col("tt").drop_nans().median().alias("median"))
          .with_columns(pl.col("corridor").cast(pl.Utf8)).sort("corridor"))
    day = pl.col("t").dt.hour().is_between(6, 21)
    nmin = (pl.read_parquet(DATA / "relay_15m.parquet", columns=["corridor", "t", "nmin"]).filter(day & (pl.col("nmin") > 0))
            .group_by("corridor").agg(pl.col("nmin").median().alias("nmin_day_median")).with_columns(pl.col("corridor").cast(pl.Utf8)))
    nobs = (pl.read_parquet(DATA / "target_60m.parquet", columns=["corridor", "t", "n_obs"]).filter(day)
            .group_by("corridor").agg(pl.col("n_obs").median().alias("direct_n_day_median")).with_columns(pl.col("corridor").cast(pl.Utf8)))
    q = pl.read_parquet(DATA / "quality_day.parquet")
    mt = pl.read_parquet(DATA / "model_table.parquet")
    ff = mt.group_by("corridor").agg(pl.col("ff").first(), pl.col("length_km").first()).with_columns(pl.col("corridor").cast(pl.Utf8))
    # 不塞時用到 FF_UNTIL（含驗證期）；改用第一個驗證連假的訓練截止日以前的資料算，看差多少（報告揭露用）
    folds = pl.read_csv(DATA / "folds.csv", try_parse_dates=True)
    pre_end = folds.filter(pl.col("split") == "valid")["train_end"].min()
    ff_pre = (mt.filter(pl.col("date") <= pre_end).group_by("corridor").agg(pl.col("tt").quantile(0.05).alias("ff_prevalid"))
              .with_columns(pl.col("corridor").cast(pl.Utf8)))
    ff = ff.join(ff_pre, on="corridor")
    win = mt.filter(pl.col("hol_ref").is_not_null() & pl.col("tt").is_not_null())
    hstats = (win.filter(pl.col("date") <= pl.date(2026, 10, 5)).group_by("corridor")
              .agg(pl.col("tt").mean().alias("hol_mean"), pl.col("tt").quantile(0.95).alias("hol_p95"), pl.col("tt").max().alias("hol_max"))
              .with_columns(pl.col("corridor").cast(pl.Utf8)))
    corr = [{"code": c, "name": TARGET_NAME[c], "span": list(TARGET_SPAN[c]),
             **ff.filter(pl.col("corridor") == c).drop("corridor").to_dicts()[0],
             **by.filter(pl.col("corridor") == c).drop("corridor").to_dicts()[0],
             **hstats.filter(pl.col("corridor") == c).drop("corridor").to_dicts()[0],
             **nmin.filter(pl.col("corridor") == c).drop("corridor").to_dicts()[0],
             **nobs.filter(pl.col("corridor") == c).drop("corridor").to_dicts()[0]} for c, *_ in CORRIDORS]
    return {"corridors": corr, "ff_prevalid_end": str(pre_end), "low_traffic_days": int(q["low_traffic"].sum()), "covid_l3_days": int(q["covid_l3"].sum()),
            "model_table_rows": mt.height, "rows_with_target": int(mt["y"].is_not_null().sum()), "usable_rows": int(mt["usable"].sum()),
            "window_usable_rows": int(mt.filter(pl.col("hol_ref").is_not_null())["usable"].sum()),
            "forecast_rows": int(mt.filter(pl.col("hol_ref") == "2027春節").height),
            "folds": {s: folds.filter(pl.col("split") == s)["holiday"].to_list() for s in ("train", "valid", "test", "forecast")},
            "gap_days": int((folds.filter(pl.col("split") == "forecast")["win_start"][0] - folds.filter(pl.col("split") == "forecast")["train_end"][0]).days)}


def ff_check():
    """不塞時（ff）用到 FF_UNTIL 為止的資料，比前幾個測試連假的訓練截止日還晚。混合系統用 ff 判斷塞車程度屬於哪一種情況，
    所以改用第一個驗證連假截止日以前的資料重算 ff，成員預測與權重不動，看測試期 MAE 差多少。"""
    import backtest as bt
    import s6_dataset as s6
    H = rjson(RESULTS / "params" / "HYB.json")
    folds = pl.read_csv(DATA / "folds.csv", try_parse_dates=True)
    pre_end = folds.filter(pl.col("split") == "valid")["train_end"].min()
    late = folds.filter((pl.col("split") == "test") & (pl.col("train_end") < s6.FF_UNTIL))["holiday"].to_list()
    pre = dict(pl.read_parquet(DATA / "model_table.parquet", columns=["corridor", "date", "tt"]).filter(pl.col("date") <= pre_end)
               .group_by(pl.col("corridor").cast(pl.Utf8)).agg(pl.col("tt").quantile(0.05)).iter_rows())
    X = [bt.load_pred(m, "test").sort("corridor", "t") for m in H["members"]]
    y, ok = X[0]["tt"].to_numpy(), (X[0]["usable"] & X[0]["tt"].is_not_null()).to_numpy()
    P, W = np.stack([x["tt_hat"].to_numpy() for x in X], 1), np.array(H["final"]["weights"])
    look = P[:, H["members"].index("B1_lookup_norm")]

    def mae(ff):
        g = np.digitize(look / ff, [1.1, 1.3])
        return float(np.abs((P * W[g]).sum(1) - y)[ok].mean()), g
    (now, g0), (alt, g1) = mae(X[0]["ff"].to_numpy()), mae(np.array([pre[c] for c in X[0]["corridor"].cast(pl.Utf8)]))
    sc = next(r for r in rjson(RESULTS / "eval" / "eval.json")["scores_test"] if r["model"] == "HYB")
    if abs(now - sc["mae"]) > 1e-3:
        raise SystemExit(f"ff_check：重算的混合系統 MAE {now:.4f} 和 e1 的 {sc['mae']:.4f} 對不上")
    return {"late_holidays": late, "ff_end_alt": str(pre_end), "mae": now, "mae_alt": alt, "regime_changed": float((g0 != g1)[ok].mean())}


def paired_t():
    """逐連假差（模型 − 比較基準）的 t 區間。e1 用百分位 bootstrap，連假很少時區間會偏窄（驗證期只有 6 個）；
    這裡只拿 e1 已經算好的逐連假 MAE 重算區間，不重新評分、也不碰預測。"""
    from scipy import stats as st
    import e1_evaluate as e1
    E = rjson(RESULTS / "eval" / "eval.json")
    lvl = e1.CI_Q[1] - e1.CI_Q[0]

    def one(d, boot):
        n = len(d); mu = float(np.mean(d)); se = float(np.std(d, ddof=1) / np.sqrt(n)); q = float(st.t.ppf(1 - (1 - lvl) / 2, n - 1))
        return {"n_hol": n, "mean_diff": mu, "t_lo": mu - q * se, "t_hi": mu + q * se, "wins": int((d < 0).sum()), "losses": int((d > 0).sum()),
                "boot_lo": boot.get("ci_lo"), "boot_hi": boot.get("ci_hi"), "wilcoxon_p": boot.get("wilcoxon_p")}

    out = {"level": lvl}
    for split in ("valid", "test"):
        bh = pl.DataFrame(E[f"by_holiday_{split}"]).select("model", "hol_ref", "mae")
        ref = bh.filter(pl.col("model") == e1.REF).select("hol_ref", pl.col("mae").alias("ref"))
        boot = {r["model"]: r for r in E[f"paired_{split}"]}
        out[split] = [{"model": m} | one(bh.filter(pl.col("model") == m).join(ref, on="hol_ref").sort("hol_ref")
                                         .select(pl.col("mae") - pl.col("ref")).to_series().to_numpy(), boot.get(m, {}))
                      for m in bh["model"].unique(maintain_order=True) if m != e1.REF]
    # 混合系統對它的主幹 M4：驗證期是巢狀留一連假的分數（m7），測試期是 e1 的逐連假 MAE
    H = rjson(RESULTS / "params" / "HYB.json")["valid"]
    hv = np.array([H["by_holiday"][h] - H["anchor_by_holiday"][h] for h in sorted(H["by_holiday"])])
    A = E["hybrid_vs_anchor"]
    bt_ = pl.DataFrame(E["by_holiday_test"]).select("model", "hol_ref", "mae")
    ht = (bt_.filter(pl.col("model") == "HYB").join(bt_.filter(pl.col("model") == A["anchor"]).select("hol_ref", pl.col("mae").alias("a")), on="hol_ref")
          .select(pl.col("mae") - pl.col("a")).to_series().to_numpy())
    out["hyb_vs_anchor"] = {"anchor": A["anchor"], "valid": one(hv, A["valid"]), "test": one(ht, A["test"])}
    w = [(r["t_hi"] - r["t_lo"], r["boot_hi"] - r["boot_lo"]) for r in out["valid"] if r["boot_lo"] is not None]
    out["valid_boot_over_t"] = float(np.median([b / t for t, b in w]))   # 驗證期 bootstrap 區間大約是 t 區間的幾倍寬
    return out


def vs_hyb():
    """逐連假差（模型 − 混合系統）：結論說「哪個模型比混合系統準」時用，和 6.2 節同一把尺——
    測試期用以連假為單位的百分位 bootstrap（亂數、次數、分位數都和 e1.paired 一樣），驗證期只有 6 個連假，用 t 區間。
    只拿 e1 已經算好的逐連假 MAE，不重新評分、也不碰預測。"""
    from scipy import stats as st
    import e1_evaluate as e1
    E = rjson(RESULTS / "eval" / "eval.json")
    lvl = e1.CI_Q[1] - e1.CI_Q[0]
    out = {"level": lvl, "method": {"test": "bootstrap", "valid": "t"}}
    for split in ("valid", "test"):
        bh = pl.DataFrame(E[f"by_holiday_{split}"]).select("model", "hol_ref", "mae")
        hyb = bh.filter(pl.col("model") == "HYB").select("hol_ref", pl.col("mae").alias("h"))
        rng = np.random.default_rng(0)
        rows = []
        for m in [m for m in e1.ORDER if m != "HYB" and m in set(bh["model"])]:
            x = bh.filter(pl.col("model") == m).join(hyb, on="hol_ref").sort("hol_ref").select(pl.col("mae") - pl.col("h")).to_series().to_numpy()
            n = len(x); mu = float(x.mean())
            if split == "test":
                boot = x[rng.integers(0, n, size=(e1.N_BOOT, n))].mean(axis=1)
                lo, hi = float(np.quantile(boot, e1.CI_Q[0])), float(np.quantile(boot, e1.CI_Q[1]))
            else:
                se = float(np.std(x, ddof=1) / np.sqrt(n)); q = float(st.t.ppf(1 - (1 - lvl) / 2, n - 1))
                lo, hi = mu - q * se, mu + q * se
            rows.append({"model": m, "n_hol": n, "mean_diff": mu, "lo": lo, "hi": hi,
                         "better": int((x < 0).sum()), "worse": int((x > 0).sum()),   # 這個模型比混合系統準／差的連假數
                         "verdict": "better" if hi < 0 else ("worse" if lo > 0 else "unclear")})
        out[split] = rows
    return out


def accuracy_split():
    """混合系統測試期的「誤差在實際的 10% 以內／5 分鐘以內／誤差中位數」依時段拆開（e1 的這三個是 24 小時一起算）。
    只讀已存的預測，不重新評分、不碰模型；格子的篩選和 e1.load 一樣（usable 且有實際值）。"""
    import backtest as bt
    import e1_evaluate as e1
    d = bt.load_pred("HYB", "test").filter(pl.col("usable") & pl.col("tt").is_not_null())
    e = (pl.col("tt_hat") - pl.col("tt")).abs()
    day = pl.col("hour").is_between(*bt.DAY_HOURS)
    bands = {"all": pl.lit(True), "day": day, "night": ~day, "cong": pl.col("tt") >= e1.CONGEST * pl.col("ff")}
    out = {"model": "HYB", "split": "test", "day_hours": list(bt.DAY_HOURS), "congest_ratio": e1.CONGEST}
    for k, m in bands.items():
        out[k] = d.filter(m).select((e / pl.col("tt") <= 0.10).mean().alias("within10"), (e <= 5).mean().alias("within5min"),
                                    e.median().alias("median_ae"), pl.len().alias("n")).to_dicts()[0]
    sc = next(r for r in rjson(RESULTS / "eval" / "eval.json")["scores_test"] if r["model"] == "HYB")
    for k in ("within10", "within5min", "median_ae"):       # 「全部」要和 e1 的分數一模一樣，篩選才是同一套
        assert abs(out["all"][k] - sc[k]) < 1e-9, (k, out["all"][k], sc[k])
    assert out["all"]["n"] == sc["n"]
    return out


def follow():
    """把「一起變的程度」換成「幾成」給沒學過統計的人看（簡報第 2 段）：塞車＝行車時間 ≥ e1.CONGEST 倍不塞時。
    和 f1 的關聯性分析一樣只用 s6.FF_UNTIL（2024 年底）以前、usable 的格子，不看測試期。
    persist：同一個連假（ref_name）、同一個位置（pos_key：春節用距初一、其他用長度×第幾天、最後一天＝last）、
             同一條路線、同一個整點，跟前一年比；兩年都 usable 才算一對。
    first／last：連假第一天（rel_start＝0 的連假日）、收假日（pos_key＝last）白天出發，依方向；normal：平常日白天，依方向。"""
    import math
    import backtest as bt
    import e1_evaluate as e1
    import s6_dataset as s6
    t = pl.read_parquet(DATA / "model_table.parquet").filter(pl.col("usable") & (pl.col("date") <= s6.FF_UNTIL))
    t = t.with_columns((pl.col("y") >= math.log(e1.CONGEST)).alias("cong"), pl.col("date").dt.year().alias("yr"))
    day = pl.col("hour").is_between(*bt.DAY_HOURS)

    def share(df):
        return {"cong": int(df["cong"].sum()), "n": df.height, "pct": round(float(df["cong"].mean()) * 100, 3)}

    w = t.filter(pl.col("pos_key").is_not_null()).select("ref_name", "pos_key", "corridor", "hour", "yr", "cong")
    pair = w.join(w.with_columns(pl.col("yr") + 1).rename({"cong": "prev"}), on=["ref_name", "pos_key", "corridor", "hour", "yr"])
    out = {"until": str(s6.FF_UNTIL), "congest_ratio": e1.CONGEST, "day_hours": list(bt.DAY_HOURS),
           "years": sorted(pair["yr"].unique().to_list()),
           "persist": {"after_cong": share(pair.filter(pl.col("prev"))), "after_free": share(pair.filter(~pl.col("prev"))),
                       "cny_after_cong": share(pair.filter(pl.col("prev") & (pl.col("ref_name") == "春節")))}}
    first = pl.col("holiday").is_not_null() & (pl.col("rel_start") == 0)
    for d in ("S", "N"):
        dd = day & (pl.col("direction") == d)
        out[d] = {"first": share(t.filter(dd & first)), "last": share(t.filter(dd & (pl.col("pos_key") == "last"))),
                  "normal": share(t.filter(dd & pl.col("normal")))}
    return out


def design():
    """報告裡會提到的設計常數，直接從定義它們的程式拿，避免報告跟程式不一致。"""
    import backtest as bt
    import e1_evaluate as e1
    import r1_forecast as r1
    import s2_calendar as s2
    import s4_quality as s4
    import s5_relay as s5
    import s6_dataset as s6
    return {"low_ratio": s4.LOW_RATIO, "collapse_ratio": s5.COLLAPSE, "min_n": s5.MIN_N, "window_pad_days": s2.REF_PAD, "gap_days": s6.GAP, "last_day": str(s6.LAST_DAY), "ff_until": str(s6.FF_UNTIL),
            "day_hours": list(bt.DAY_HOURS), "congest_ratio": e1.CONGEST, "levels": [list(x) for x in e1.LEVELS],
            "pi_bins": e1.PI_BINS, "n_boot": e1.N_BOOT, "ci_level": round(e1.CI_Q[1] - e1.CI_Q[0], 6), "near_min": r1.NEAR_MIN, "near_pct": r1.NEAR_PCT, "ref_model": e1.REF}


def main():
    P = RESULTS / "params"
    out = {
        "design": design(), "etl": etl_stats(), "calendar": calendar_stats(), "target": target_stats(),
        "params": {p.stem: rjson(p) for p in sorted(P.glob("*.json"))},
        "eval": rjson(RESULTS / "eval" / "eval.json"), "forecast": rjson(RESULTS / "forecast" / "forecast.json"),
        "eda": rjson(RESULTS / "eda" / "eda.json"), "n5_extension": rjson(RESULTS / "eda" / "n5_extension.json"),
        "figures": rjson(RESULTS / "eval" / "figures.json"), "fitcheck": rjson(RESULTS / "eval" / "fitcheck.json"),
        "hybrid_design": rjson(ROOT / "experiments" / "hybrid_design" / "summary.json"),   # 混合系統的設計比較（報告 5.9 節）
        "paired_t": paired_t(),   # 逐連假差的 t 區間（驗證期只有 6 個連假，bootstrap 區間偏窄）
        "vs_hyb": vs_hyb(),       # 逐連假差（模型 − 混合系統）：測試期 bootstrap、驗證期 t 區間
        "accuracy_split": accuracy_split(),   # 混合系統測試期的 10%／5 分鐘／中位數，依白天、夜間、會塞拆開
        "ff_check": ff_check(),   # 不塞時改用較早的資料，混合系統測試期 MAE 差多少（報告 1.2 節）
        "follow": follow(),       # 一起變的程度換成「幾成」：往年塞今年也塞、連假第一天／收假日依方向（只用 2024 年底以前）
        "download": rjson(RESULTS / "download_size.json"),   # 原始 M06A 壓縮檔多大（pipeline/s1_size.py 問伺服器量的）
    }
    (RESULTS / "numbers.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    print("寫入 results/numbers.json：", {k: (len(v) if isinstance(v, (dict, list)) else v) for k, v in out.items()})


if __name__ == "__main__":
    main()
