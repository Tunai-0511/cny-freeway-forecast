"""混合系統的設計實驗（2026-12-10，只用驗證期 6 個連假）：把四類方法的結果整理成 summary.json，給報告 5.9 節用。

四類方法各自在子資料夾（static、gated、stacking、regime），程式與執行紀錄照原樣保存；
當時是在暫存資料夾跑的，所以程式裡寫的路徑是當時的路徑。每一類都：
  * 只讀各模型的 *.valid.parquet（沒有讀 test、forecast），
  * 用巢狀留一連假評分（外層拿掉一個連假，權重與設定只用其餘 5 個連假決定），
  * 由另一個代理人獨立重算、確認沒有資料外洩（各子資料夾的 verify/）。
這裡每個數字都從子資料夾的結果檔讀出來，不手打。

best_mae   ＝這一類裡巢狀 MAE 最低的設定（是看過各設定的巢狀結果後挑的，所以偏樂觀）
honest_mae ＝連「挑哪一種設定」也放進巢狀留一連假裡做的分數（每個外層 fold 只用 5 個連假挑）
adopted    ＝最後採用的版本（從 results/params/HYB.json 讀）：分情況加權的 8 成員版。
             評審（judge/）比較了同一設計含 M6 的 9 成員版（regime 的 best，5.738）和 8 成員版（5.748），
             差 0.010 分在雜訊內、沒過專案的 0.05 門檻，8 成員版成本約 1/7、不用 GPU，所以採用 8 成員版。
用法：python -I experiments/hybrid_design/make_summary.py
"""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(rel):
    return json.loads((HERE / rel).read_text())


def by_name(rows):
    return {r["name"]: r for r in rows}


def forward():
    """往前推的檢查（judge/j2_forward.py）：權重和收縮比例只用更早的驗證連假決定，評後面的連假。取 8 個成員、分三種情況、
    比例用留一連假挑的那兩行；diff＝混合系統 − 單獨的 LightGBM（分鐘），正的代表比較差。"""
    log = (HERE / "judge" / "j2_forward.log").read_text()
    out = {"anchor_mae": float(re.search(r"M4 on the 4 later holidays: ([\d.]+)", log)[1])}
    for key, anchor in (("as_designed", "best member"), ("anchor_fixed", "M4 fixed")):
        m = re.search(rf"noM5M6 \(B\)\s+anchor={anchor}\s+cong3\s+s=LOHO: pooled ([+-][\d.]+) wins (\d+)/(\d+)", log)
        out[key] = {"diff": float(m[1]), "wins": int(m[2]), "n_hol": int(m[3])}
    return out


def main():
    st = load("static/results.json")
    sr = st["results"]
    tk = load("stacking/summary.json")
    trow, tauto = by_name(tk["rows"]), by_name(tk["autos"])
    rg = by_name(load("regime/robust_results.json")["rows"])
    rn = load("regime/nested_results.json")
    gs = by_name(load("gated/variants_shrink_outer.json"))
    gv = by_name(load("gated/variants.json"))
    m4 = st["m4"]["mae"]
    assert abs(m4 - rn["reference"]["M4_lgbm"]["mae"]) < 1e-12           # 四類用的是同一份驗證期預測
    fam = [
        {"key": "static", "name": "固定權重", "desc": "每個模型一個固定權重，所有情況都一樣",
         "best": "h_minimax_L1_min", "best_mae": sr["h_minimax_L1_min"]["mae"],
         "honest": "sel_all", "honest_mae": sr["sel_all"]["mae"],
         "n_scored": sum(1 for v in sr.values() if not v["kind"].startswith(("single", "meta", "diagnostic")))},
        {"key": "gated", "name": "門控", "desc": "用一個小模型依情況連續調整各模型的權重（混合專家的門控）",
         "best": "shrinkO_auto_cheap", "best_mae": gs["shrinkO_auto_cheap"]["nested_mae"],
         "honest": "auto", "honest_mae": gv["auto"]["nested_mae"],
         "honest_note": gv["auto"]["description"]},
        {"key": "stacking", "name": "堆疊", "desc": "再訓練一個第二層模型，學怎麼合併各模型的預測",
         "best": "S4_l2_convex_shrunk_to_M4_cheap", "best_mae": trow["S4_l2_convex_shrunk_to_M4_cheap"]["nested_mae"],
         "honest": "AUTO_all", "honest_mae": tauto["AUTO_all"]["nested_mae"], "n_scored": len(tk["rows"])},
        {"key": "regime", "name": "分情況加權", "desc": "依事前預測的塞車程度分情況，每種情況一組權重",
         "best": "noM5/best|cong3:soft", "best_mae": rg["noM5/best|cong3:soft"]["mae"],
         "honest": "AUTO[all candidates]", "honest_mae": rg["AUTO[all candidates]"]["mae"],
         "honest_noM5": "AUTO[noM5 pools]", "honest_noM5_mae": rg["AUTO[noM5 pools]"]["mae"],
         "with_M5": "all11/best|cong3:soft", "with_M5_mae": rg["all11/best|cong3:soft"]["mae"],
         "auto_picks_all": load("regime/robust_results.json")["auto_picks"]["AUTO[all candidates]"]},
    ]
    hyb = json.loads((HERE.parents[1] / "results" / "params" / "HYB.json").read_text())
    alt6 = hyb["sensitivity"]["加回 M6（混合專家）"]
    # 加回 M6 就是 regime 的 best。換一台電腦重跑時成員（尤其是 GPU 上的 M6）會重訓、有細微差異，所以只提醒、不中斷：
    # 四類方法的分數是當時存下的結果，這裡不重跑
    d6 = alt6["mae"] - rg["noM5/best|cong3:soft"]["mae"]
    if abs(d6) >= 1e-9:
        print(f"注意：這次 m7 算的「加回 M6」巢狀 MAE（{alt6['mae']:.4f}）和設計實驗當時的結果差 {d6:+.1e} 分"
              "（成員重訓後的細微差異）；四類方法的分數仍是當時存的結果。")
    adopted = {"family": "regime", "members": hyb["members"], "nested_mae": hyb["valid"]["mae"],
               "wins": hyb["valid"]["wins"], "s": hyb["final"]["s"], "with_M6_mae": alt6["mae"],
               "cost_sec": sum(hyb["member_cost"][m]["fit_sec"] + hyb["member_cost"][m]["pred_sec"] for m in hyb["used"]),
               "M6_cost_sec": sum(hyb["excluded_cost_valid"]["M6_moe"].values())}
    out = {"anchor": {"model": "M4_lgbm", "mae": m4, "per_holiday": dict(zip(st["holidays"], st["m4"]["per_holiday"]))},
           "families": fam, "chosen": "regime", "adopted": adopted, "forward": forward(),
           "note": "best_mae 是看過各設定的巢狀結果後挑的（偏樂觀）；honest_mae 連挑設定也放進巢狀留一連假。"
                   "regime 的 honest_noM5_mae 是事先排除 M5（LSTM）時的分數。只用驗證期，沒有讀測試期。"}
    (HERE / "summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    for f in fam:
        print(f"{f['name']:<6s} 最好 {f['best_mae']:.4f}（{f['best']}）  連挑設定也巢狀 {f['honest_mae']:.4f}")
    print(f"M4_lgbm {m4:.4f}；採用：{len(adopted['members'])} 成員版 {adopted['nested_mae']:.4f}（加回 M6 {adopted['with_M6_mae']:.4f}）")


if __name__ == "__main__":
    main()
