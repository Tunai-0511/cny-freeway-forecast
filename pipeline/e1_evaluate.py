"""回測評估：所有模型用同一份測試格子、同一套指標比較。

讀 data/preds/<模型>.{valid,test}.parquet（backtest.run 的輸出），算：
  1. 整體：MAE（分鐘，全部時段／白天 6–21 時）、MAPE、偏差（預測−實際，正＝高估）
  2. 逐連假、逐路線、依「實際塞車程度」分層的 MAE
  3. 成對比較：每個連假各模型 vs 查表法（B1_lookup_norm）的 MAE 差，贏幾個、Wilcoxon 檢定、
     以連假為單位重抽樣的 95% 信賴區間（同一個連假的格子高度相關，不能當成獨立樣本）；
     混合系統另外和它收縮的對象（單一最佳成員）比一次
  4. 決策指標（白天 6–21 時、每條路線每一天）：
       最塞時刻差幾小時、尖峰行車時間誤差、實際最塞的小時有沒有落在預測最塞的前 3 名、
       「照模型挑最快的時刻出門」比真正最快的時刻多花幾分（遺憾值）、
       塞車（≥ 1.3 倍自由車流時間）的開始／結束時刻誤差
  5. 分範圍的誤差（連假當天、春節）和「幾點出門」的幾種選法（照預測、固定時刻、任選）
  6. 預測區間：用驗證期殘差（ln 尺度）的 10%／90% 分位數，依預測的塞車程度分層，看測試期的覆蓋率
選模型只看驗證期；測試期每個模型只評一次。

輸出 results/eval/*.csv、results/eval/eval.json
用法：python -I pipeline/e1_evaluate.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import polars as pl
from scipy.stats import wilcoxon

sys.path.insert(0, str(Path(__file__).resolve().parent))
import backtest as bt  # noqa: E402
from common import RESULTS  # noqa: E402

OUT = RESULTS / "eval"
REF = "B1_lookup_norm"                 # 比較基準：查表法（不用學的方法裡最好的）
ORDER = ["B0_weekday", "B1_lookup_naive", "B1_lookup", "B1_lookup_norm", "M1a_ols_main", "M1b_ridge",
         "M2_knn", "M3_kmeans", "M4_lgbm", "M5_lstm", "M6_moe", "ENS", "HYB"]
CONGEST = 1.3                          # 行車時間 ≥ 1.3 倍自由車流時間 → 算塞車
LEVELS = [(0, 1.1, "順暢 <1.1"), (1.1, 1.3, "稍慢 1.1–1.3"), (1.3, 1.6, "塞 1.3–1.6"), (1.6, 99, "很塞 ≥1.6")]
PI_BINS = [-9, 0.1, 0.25, 0.45, 9]     # 依預測的 y＝ln(tt/ff) 分層估殘差分位數
N_BOOT = 10000
CI_Q = (0.025, 0.975)                  # bootstrap 取這兩個分位數＝95% 信賴區間（r0_numbers 收成 design.ci_level）


def available(split: str) -> list[str]:
    names = {p.name.split(".")[0] for p in bt.PRED_DIR.glob(f"*.{split}.parquet")}
    return [m for m in ORDER if m in names]          # 調參時的中間檔（其他名字）不納入


def load(split: str, models: list[str]) -> pl.DataFrame:
    parts = []
    key = None
    for m in models:
        p = bt.load_pred(m, split).select("corridor", "t", "date", "hour", "hol_ref", "pos_key", "y", "tt", "ff",
                                         "usable", "y_hat", "tt_hat").with_columns(pl.lit(m).alias("model"))
        k = p.select("corridor", "t").sort("corridor", "t")
        if key is None:
            key = k
        elif not k.equals(key):
            raise ValueError(f"{m}.{split} 的格子跟 {models[0]} 不一樣，不能直接比")
        if p.filter(pl.col("usable") & pl.col("tt").is_not_null())["tt_hat"].is_nan().any():
            raise ValueError(f"{m}.{split} 有 NaN 預測")
        parts.append(p)
    return pl.concat(parts).filter(pl.col("usable") & pl.col("tt").is_not_null())


def scores(d: pl.DataFrame, by: list[str]) -> pl.DataFrame:
    day = pl.col("hour").is_between(*bt.DAY_HOURS)
    e = pl.col("tt_hat") - pl.col("tt")
    return (d.group_by(by).agg(e.abs().mean().alias("mae"), e.abs().filter(day).mean().alias("mae_day"),
                               (e.abs() / pl.col("tt")).mean().alias("mape"), e.mean().alias("bias"),
                               # 「準確率」的直觀說法：誤差占實際行車時間不到 10% 的格子比例、誤差不到 5 分鐘的比例
                               ((e.abs() / pl.col("tt")) <= 0.10).mean().alias("within10"), (e.abs() <= 5).mean().alias("within5min"),
                               e.abs().median().alias("median_ae"),
                               (e.abs() / pl.col("tt")).filter(day).mean().alias("mape_day"),
                               (e.abs() / pl.col("tt")).filter(pl.col("tt") >= CONGEST * pl.col("ff")).mean().alias("mape_cong"),
                               pl.len().alias("n"))
            .sort(by))


def paired(d: pl.DataFrame, models: list[str], ref: str = REF) -> pl.DataFrame:
    """每個連假的 MAE 差（模型 − ref，預設查表法），以連假為單位比較。"""
    per = scores(d, ["model", "hol_ref"]).select("model", "hol_ref", "mae")
    base = per.filter(pl.col("model") == ref).select("hol_ref", pl.col("mae").alias("ref"))
    per = per.join(base, on="hol_ref").with_columns((pl.col("mae") - pl.col("ref")).alias("diff"))
    rng = np.random.default_rng(0)
    rows = []
    for m in models:
        x = per.filter(pl.col("model") == m).sort("hol_ref")["diff"].to_numpy()
        if m == ref or len(x) == 0:
            continue
        boot = x[rng.integers(0, len(x), size=(N_BOOT, len(x)))].mean(axis=1)
        p = wilcoxon(x).pvalue if np.any(x != 0) else 1.0
        rows.append({"model": m, "n_hol": len(x), "mean_diff": float(x.mean()), "ci_lo": float(np.quantile(boot, CI_Q[0])),
                     "ci_hi": float(np.quantile(boot, CI_Q[1])), "wins": int((x < 0).sum()), "losses": int((x > 0).sum()),
                     "wilcoxon_p": float(p)})
    return pl.DataFrame(rows)


def decisions(d: pl.DataFrame) -> pl.DataFrame:
    """白天 6–21 時、每（模型, 路線, 日期）一組 16 小時，算出門決策相關的誤差。"""
    lo, hi = bt.DAY_HOURS
    w = d.filter(pl.col("hour").is_between(lo, hi)).sort("model", "corridor", "date", "hour")
    full = w.group_by("model", "corridor", "date").agg(pl.len().alias("k")).filter(pl.col("k") == hi - lo + 1)
    w = w.join(full.drop("k"), on=["model", "corridor", "date"])
    rows = []
    for (m, c, dte), g in w.group_by(["model", "corridor", "date"], maintain_order=True):
        a, p, ff = g["tt"].to_numpy(), g["tt_hat"].to_numpy(), g["ff"][0]
        hours = g["hour"].to_numpy()
        ca, cp = a >= CONGEST * ff, p >= CONGEST * ff
        r = {"model": m, "corridor": c, "date": dte, "hol_ref": g["hol_ref"][0], "congested": bool(ca.any()),
             "pred_congested": bool(cp.any()),
             "regret": float(a[np.argmin(p)] - a.min()),          # 照預測挑最快的時刻，比真正最快多花幾分
             "regret_base": float(np.median(a) - a.min())}         # 對照：隨便挑（中位數）多花幾分
        if ca.any():
            top3 = hours[np.argsort(-p)[:3]]
            r |= {"peak_h_err": float(abs(hours[np.argmax(p)] - hours[np.argmax(a)])),
                  "peak_err": float(p.max() - a.max()),
                  "worst_in_top3": bool(hours[np.argmax(a)] in top3)}
            if cp.any():
                r |= {"onset_err": float(abs(hours[cp][0] - hours[ca][0])),
                      "offset_err": float(abs(hours[cp][-1] - hours[ca][-1]))}
        rows.append(r)
    t = pl.DataFrame(rows, infer_schema_length=None)
    cg = pl.col("congested")
    return (t.group_by("model").agg(
        pl.len().alias("days"), cg.sum().alias("congested_days"),
        (cg & pl.col("pred_congested")).sum().alias("hit"),
        (~cg & pl.col("pred_congested")).sum().alias("false_alarm"),
        pl.col("peak_h_err").drop_nulls().mean().alias("peak_hour_err"),
        (pl.col("peak_h_err").drop_nulls() <= 1).mean().alias("peak_within_1h"),
        pl.col("peak_err").drop_nulls().abs().mean().alias("peak_mae"),
        pl.col("peak_err").drop_nulls().mean().alias("peak_bias"),
        pl.col("worst_in_top3").drop_nulls().mean().alias("worst_in_top3"),
        pl.col("onset_err").drop_nulls().mean().alias("onset_err"),
        pl.col("offset_err").drop_nulls().mean().alias("offset_err"),
        pl.col("regret").mean().alias("regret"), pl.col("regret_base").mean().alias("regret_random"))
        .with_columns((pl.col("hit") / pl.col("congested_days")).alias("hit_rate")))


IN_HOLIDAY = ~pl.col("pos_key").cast(pl.Utf8).str.contains("^(pre|post)")     # 連假當天；其餘是前後各 3 天


def scopes(d: pl.DataFrame) -> list[dict]:
    """同一批預測，範圍逐步縮小到使用者最在意的時段。測試期窗口有一半以上是連假前後的日子，只看總平均會低估連假當天的誤差。"""
    day = pl.col("hour").is_between(*bt.DAY_HOURS)
    out = []
    for key, f in (("all", pl.lit(True)), ("day", day), ("holiday_day", day & IN_HOLIDAY),
                   ("cny_day", day & IN_HOLIDAY & pl.col("hol_ref").str.contains("春節"))):
        out += [{"scope": key, **r} for r in scores(d.filter(f), ["model"]).select("model", "n", "mae", "mape", "bias").to_dicts()]
    return out


def departures(d: pl.DataFrame, models: list[str]) -> dict:
    """「幾點出門」的幾種選法，平均比當天真正最快的時刻多花幾分鐘：照各模型的預測、永遠最早（6 時）、永遠最晚（21 時）、
    任選（各整點的平均，也就是隨便挑一個的期望值）。窗口另外算 9–17 時：不能清早或深夜出門的人。
    看過測試期成績之後才加的分析（2026-12-28），只用來說明，沒有拿來挑模型或改設定。"""
    def table(lo, hi):
        w = d.filter(pl.col("hour").is_between(lo, hi)).sort("model", "corridor", "date", "hour")
        rows = []
        for (m, c, dte), g in w.group_by(["model", "corridor", "date"], maintain_order=True):
            if g.height != hi - lo + 1:
                continue
            a, p = g["tt"].to_numpy(), g["tt_hat"].to_numpy()
            r = {"corridor": str(c), "date": dte, "holiday": bool(g.select(IN_HOLIDAY).to_series()[0]), "jam": bool((a >= CONGEST * g["ff"][0]).any())}
            rows.append(r | {"rule": m, "loss": float(a[np.argmin(p)] - a.min()), "pick": lo + int(np.argmin(p))})
            if m == models[0]:       # 不看預測的選法和模型無關，算一次
                rows += [r | {"rule": k, "loss": float(v - a.min()), "pick": h} for k, v, h in
                         (("first", a[0], lo), ("last", a[-1], hi), ("any", a.mean(), None))]
        t = pl.DataFrame(rows, infer_schema_length=None)
        res = {"hours": [lo, hi], "loss": {}, "days": {}}
        for key, f in (("all", pl.lit(True)), ("holiday", pl.col("holiday")), ("holiday_jam", pl.col("holiday") & pl.col("jam"))):
            q = t.filter(f)
            res["days"][key] = q.filter(pl.col("rule") == "any").height
            res["loss"][key] = dict(q.group_by("rule", maintain_order=True).agg(pl.col("loss").mean()).iter_rows())
        res["edge_share"] = dict(t.filter(pl.col("rule").is_in(models)).group_by("rule", maintain_order=True)
                                 .agg(pl.col("pick").is_in([lo, hi]).mean()).iter_rows())     # 挑到最早或最晚那個整點的比例
        return res
    return {"day": table(*bt.DAY_HOURS), "mid": table(9, 17)}


def intervals(valid: pl.DataFrame, test: pl.DataFrame, model: str) -> dict:
    """80% 預測區間：驗證期 ln 尺度殘差的 10%／90% 分位數，依預測值分層；看測試期覆蓋率。"""
    def binned(d):
        return d.with_columns(pl.Series("b", np.digitize(d["y_hat"].to_numpy(), PI_BINS[1:-1])),
                              (pl.col("y") - pl.col("y_hat")).alias("r"))
    v, t = binned(valid.filter(pl.col("model") == model)), binned(test.filter(pl.col("model") == model))
    q = v.group_by("b").agg(pl.col("r").quantile(0.10).alias("q10"), pl.col("r").quantile(0.90).alias("q90"), pl.len().alias("n"))
    t = t.join(q, on="b", how="left").with_columns(
        (pl.col("ff") * (pl.col("y_hat") + pl.col("q10")).exp()).alias("lo"),
        (pl.col("ff") * (pl.col("y_hat") + pl.col("q90")).exp()).alias("hi"))
    t = t.with_columns(pl.col("tt").is_between(pl.col("lo"), pl.col("hi")).alias("inside"),
                       (pl.col("hi") - pl.col("lo")).alias("width"))
    lv = t.with_columns((pl.col("tt") / pl.col("ff")).alias("ratio"), (pl.col("tt_hat") / pl.col("ff")).alias("ratio_hat"))

    def by(col):
        """依塞車程度分層的覆蓋率：col＝ratio 依實際程度、ratio_hat 依預測程度（使用者看得到的是預測）。"""
        out = []
        for a, b, name in LEVELS:
            s = lv.filter(pl.col(col).is_between(a, b, closed="left"))
            if s.height:
                out.append({"level": name, "n": s.height, "coverage": float(s["inside"].mean()), "width": float(s["width"].mean())})
        return out
    return {"model": model, "quantiles": q.sort("b").to_dicts(), "coverage": float(t["inside"].mean()),
            "mean_width": float(t["width"].mean()), "by_level": by("ratio"), "by_pred_level": by("ratio_hat"),
            "by_corridor": t.group_by("corridor").agg(pl.col("inside").mean().alias("coverage"),
                                                       pl.col("width").mean().alias("width"))
                           .with_columns(pl.col("corridor").cast(pl.Utf8)).sort("corridor").to_dicts()}


def make_ensemble(models: list[str], k: int = 3) -> list[str]:
    """ENS：驗證期 MAE 前 k 名的模型，ln 尺度的預測取平均（只用驗證期決定成員，不調權重）。"""
    cand = [m for m in models if m not in ("ENS", "HYB")]   # 只平均單一模型；HYB 本身就是混合
    sc = {m: bt.score(bt.load_pred(m, "valid"))["mae"] for m in cand}
    members = sorted(cand, key=sc.get)[:k]
    for split in ("valid", "test", "forecast"):
        paths = [bt.PRED_DIR / f"{m}.{split}.parquet" for m in members]
        if not all(p.exists() for p in paths):
            continue
        ps = [pl.read_parquet(p).sort("corridor", "t") for p in paths]
        for q in ps[1:]:
            if not q.select("corridor", "t").equals(ps[0].select("corridor", "t")):
                raise ValueError("ENS 成員的格子對不起來")
        yh = np.mean([q["y_hat"].to_numpy() for q in ps], axis=0)
        out = (ps[0].drop("y_hat", "tt_hat", "model", "fit_sec", "pred_sec")
               .with_columns(pl.Series("y_hat", yh), pl.lit("ENS").alias("model"))
               .with_columns((pl.col("ff") * pl.col("y_hat").exp()).alias("tt_hat"),
                             pl.lit(sum(float(q["fit_sec"][0]) for q in ps)).alias("fit_sec"),
                             pl.lit(sum(float(q["pred_sec"][0]) for q in ps)).alias("pred_sec")))
        out.write_parquet(bt.PRED_DIR / f"ENS.{split}.parquet")
    return members


def main():
    global OUT
    dry = "dry" in sys.argv                     # 程式測試用：拿驗證期當測試期，不偷看測試結果
    if dry:
        OUT = OUT / "_dry"
    OUT.mkdir(parents=True, exist_ok=True)
    models = available("valid") if dry else [m for m in available("valid") if m in set(available("test"))]
    members = []
    if not dry:
        members = make_ensemble(models)
        models = [m for m in ORDER if m in set(models) | {"ENS"}]
    print("模型：", models, "；ENS 成員：", members)
    valid = load("valid", models)
    test = valid if dry else load("test", models)
    res = {"models": models, "ref": REF, "ens_members": members}
    for name, d in (("valid", valid), ("test", test)):
        s = scores(d, ["model"]).with_columns(pl.col("model").cast(pl.Enum(models))).sort("model")
        s.write_csv(OUT / f"scores_{name}.csv")
        res[f"scores_{name}"] = s.with_columns(pl.col("model").cast(pl.Utf8)).to_dicts()
        print(f"== {name}"); print(s)
    for split, d in (("valid", valid), ("test", test)):
        for by, tag in ((["model", "hol_ref"], "by_holiday"), (["model", "corridor"], "by_corridor")):
            s = scores(d, by)
            if "corridor" in by:
                s = s.with_columns(pl.col("corridor").cast(pl.Utf8))
            s.write_csv(OUT / f"{tag}_{split}.csv")
            res[f"{tag}_{split}"] = s.to_dicts()
    lv = test.with_columns((pl.col("tt") / pl.col("ff")).alias("ratio"))
    rows = []
    for a, b, name in LEVELS:
        s = scores(lv.filter(pl.col("ratio").is_between(a, b, closed="left")), ["model"])
        rows += [{**r, "level": name} for r in s.to_dicts()]
    pl.DataFrame(rows).write_csv(OUT / "by_level_test.csv")
    res["by_level_test"] = rows
    for name, d in (("valid", valid), ("test", test)):
        pr = paired(d, models)
        pr.write_csv(OUT / f"paired_{name}.csv")
        res[f"paired_{name}"] = pr.to_dicts()
        print(f"== 成對比較（{name}，對 {REF}）"); print(pr)
    if "HYB" in models:      # 混合系統 vs 它收縮的對象（單一最佳成員，M4），同樣以連假為單位
        anc = json.loads((RESULTS / "params" / "HYB.json").read_text())["final"]["anchor"]
        res["hybrid_vs_anchor"] = {"anchor": anc, **{name: paired(d, ["HYB"], ref=anc).to_dicts()[0]
                                                     for name, d in (("valid", valid), ("test", test))}}
        print("== 混合系統 vs", anc, res["hybrid_vs_anchor"])
    dec = decisions(test).with_columns(pl.col("model").cast(pl.Enum(models))).sort("model")
    dec.write_csv(OUT / "decision_test.csv")
    res["decision_test"] = dec.with_columns(pl.col("model").cast(pl.Utf8)).to_dicts()
    print("== 決策指標（測試期）"); print(dec)
    res["scopes_test"] = scopes(test)
    res["departures_test"] = departures(test, models)
    print("== 幾點出門的選法（測試期，比最快多花幾分）", res["departures_test"]["day"]["loss"])
    res["intervals"] = {m: intervals(valid, test, m) for m in models}
    # 最終系統＝混合系統 HYB（使用者 12/10：要用多個模型一起預測、讓預測更準）。它的權重只用驗證期決定，
    # 驗證分數是巢狀留一連假的。原本事先定的規則（單一模型裡驗證期 MAE 最小）會選到誰也記下來，報告照實寫。
    sv = {r["model"]: r["mae"] for r in res["scores_valid"]}
    stt = {r["model"]: r["mae"] for r in res["scores_test"]}
    single = {m: v for m, v in sv.items() if m not in ("ENS", "HYB")}
    rule_pick = min(single, key=single.get)
    final = "HYB" if "HYB" in sv else rule_pick
    res["selection"] = {"rule": "混合系統：多個模型依驗證期決定的權重合成" if final == "HYB" else "驗證期 MAE 最小",
                        "final": final, "valid_mae": sv[final], "test_mae": stt[final],
                        "single_rule_pick": rule_pick, "single_rule_valid_mae": sv[rule_pick],
                        "single_rule_test_mae": stt[rule_pick]}
    print("最終系統：", res["selection"])
    (OUT / "eval.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    print("區間覆蓋率：", {m: round(v["coverage"], 3) for m, v in res["intervals"].items()})


if __name__ == "__main__":
    pl.Config.set_tbl_rows(40); pl.Config.set_tbl_cols(20); pl.Config.set_tbl_width_chars(220)
    main()
