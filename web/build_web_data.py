"""把 2027 春節的預測與回測成績匯出成網頁用的 web/data.js。

來源（都不手改）：
- results/forecast/cny2027_hourly.csv：8 條路線 × 13 天 × 24 小時的預測、80% 區間、2024 同位置日實際
- results/forecast/cny2027_reco.csv：每條路線每天的建議（最快、最塞、會塞時段）
- results/numbers.json：路線資料（不塞時的行車時間、長度）、混合系統的測試期成績

重跑：.venv/bin/python web/build_web_data.py（在 r1_forecast、r0_numbers 之後）
"""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FC = ROOT / "results" / "forecast"
OUT = Path(__file__).resolve().parent / "data.js"


def num(s, nd=2):
    return None if s in ("", None) else round(float(s), nd)


def main():
    N = json.loads((ROOT / "results" / "numbers.json").read_text(encoding="utf-8"))
    hourly = list(csv.DictReader(open(FC / "cny2027_hourly.csv", encoding="utf-8")))
    reco = list(csv.DictReader(open(FC / "cny2027_reco.csv", encoding="utf-8")))

    dates = sorted({r["date"] for r in hourly})
    day_info = {}
    for r in reco:
        day_info.setdefault(r["date"], {"date": r["date"], "weekday": r["weekday"], "label": r["day_label"],
                                        "holiday": r["in_holiday"] == "true", "offset": int(r["festival_offset"])})
    days = [day_info[d] for d in dates]

    order = [c["code"] for c in N["target"]["corridors"]]
    corridors = []
    for c in N["target"]["corridors"]:
        code = c["code"]
        rows = [r for r in hourly if r["corridor"] == code]
        assert len(rows) == len(dates) * 24, code
        grid = {k: [[None] * 24 for _ in dates] for k in ("tt", "lo", "hi", "t24", "pc", "edge")}
        d24 = [None] * len(dates)
        for r in rows:
            i, h = dates.index(r["date"]), int(r["hour"])
            grid["tt"][i][h] = num(r["tt_hat"])
            grid["lo"][i][h] = num(r["lo"])
            grid["hi"][i][h] = num(r["hi"])
            grid["t24"][i][h] = num(r["tt_2024"])
            grid["pc"][i][h] = 1 if r["pc"] == "true" else 0
            grid["edge"][i][h] = 1 if r["edge"] == "true" else 0
            d24[i] = r["date_2024"] or None
        rc = {x["date"]: x for x in reco if x["corridor"] == code}
        rdays = []
        for d in dates:
            x = rc[d]
            rdays.append({"best": int(x["best_hour"]), "best_tt": num(x["best_tt"]), "near_best": x["near_best"],
                          "worst": int(x["worst_hour"]), "worst_tt": num(x["worst_tt"]),
                          "worst_lo": num(x["worst_lo"]), "worst_hi": num(x["worst_hi"]),
                          "save": num(x["save_min"]), "congested": x["congested"], "edge": x["edge"], "calm": x["calm"],
                          "night_best": int(x["night_best_hour"]), "night_best_tt": num(x["night_best_tt"]),
                          "peak24": None if x["peak_2024"] == "" else int(x["peak_2024"]),
                          "peak_tt24": num(x["peak_tt_2024"])})
        corridors.append({"code": code, "name": c["name"], "ff": round(c["ff"], 2), "km": c.get("length_km"),
                          "date24": d24, "reco": rdays, **grid})

    E = N["eval"]
    pick = lambda xs, m: next(x for x in xs if x["model"] == m)
    fin = E["selection"]["final"]
    ref = E["ref"] if isinstance(E.get("ref"), str) else N["design"]["ref_model"]
    s_fin, s_ref = pick(E["scores_test"], fin), pick(E["scores_test"], ref)
    d_fin = pick(E["decision_test"], fin)
    acc = {"mae": s_fin["mae"], "mae_day": s_fin["mae_day"], "ref_mae": s_ref["mae"],
           "regret": d_fin["regret"], "regret_random": d_fin["regret_random"],
           "worst_in_top3": d_fin["worst_in_top3"], "coverage": E["intervals"][fin]["coverage"],
           "peak_bias": d_fin["peak_bias"], "within10": s_fin["within10"], "mape": s_fin["mape"],
           "test_holidays": len({x["hol_ref"] for x in E["by_holiday_test"] if x["model"] == fin})}
    fj = json.loads((FC / "forecast.json").read_text(encoding="utf-8"))
    acc["edge_rate"] = fj["edge_check"]["valid"]["edge_rate"]   # 預測不塞但緊鄰會塞的整點，驗證期實際已經塞的比例
    acc["calm_rate"] = fj["edge_check"]["valid"]["calm_rate"]
    design = N["design"]
    data = {"days": days, "order": order, "corridors": corridors, "accuracy": acc,
            "levels": design["levels"], "congest_ratio": design["congest_ratio"], "day_hours": design["day_hours"],
            "data_last_day": design["last_day"], "gap_days": design["gap_days"],
            "etl": {k: N["etl"][k] for k in ("trips_total", "first_day", "last_day", "days_files", "gantries")}}
    OUT.write_text("// 由 web/build_web_data.py 產生，不要手改\nwindow.FC = "
                   + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
    print(f"寫出 {OUT}（{OUT.stat().st_size:,} bytes）：{len(corridors)} 條路線 × {len(days)} 天 × 24 小時")


if __name__ == "__main__":
    main()
