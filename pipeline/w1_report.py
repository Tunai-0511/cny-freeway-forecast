"""Word 期末報告。數字大多從 results/numbers.json 讀（r0_numbers 產生），圖從 figures/ 讀；
numbers.json 沒有的少數數字直接讀檔，例如成本的原始秒數、預計塞車格子的誤差（data/preds）、1.1 與 5.3 節的例子、
第七章 2024 年的實際值（data/ 的資料表）、圖 17 那段的逐時值（results/forecast/cny2027_hourly.csv）、
6.7 節的分裂次數與 SHAP（results/params/ 的 CSV）。

封面的姓名、學號讀 deck/author.js；空著的話顯示黃底「（請填寫）」。
用法：python -I pipeline/w1_report.py   → report/走國道幾點出門最不塞_期末報告.docx
"""
import datetime as dt
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

import polars as pl
from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

sys.path.insert(0, str(Path(__file__).resolve().parent))
import backtest as bt  # noqa: E402
from common import CORRIDORS, DATA, FIGURES, KEYDAY_CODES, MODEL_LABEL, RESULTS, ROOT, TARGET_NAME as TN  # noqa: E402
from e1_evaluate import CONGEST as CONGEST_RATIO, LEVELS  # noqa: E402
import features as ft  # noqa: E402
import s6_dataset as S6  # noqa: E402
from s2_calendar import REF_PAD  # noqa: E402
from r1_forecast import offset_label, ranges  # noqa: E402
import w1_detail as X  # noqa: E402  逐步說明的章節（算式、門檻、筆數、同一個例子）
from omml import omml  # noqa: E402

OUT = ROOT / "report"
BODY, HEAD, LATIN = "標楷體", "微軟正黑體", "Times New Roman"
INK = "191919"

N = json.loads((RESULTS / "numbers.json").read_text())
D, T, C, ETL = N["design"], N["target"], N["calendar"], N["etl"]
E, FC, EDA, P = N.get("eval") or {}, N.get("forecast") or {}, N.get("eda") or {}, N["params"]
SV = {r["model"]: r for r in E.get("scores_valid", [])}
ST = {r["model"]: r for r in E.get("scores_test", [])}
PT = {r["model"]: r for r in E.get("paired_test", [])}
DT = {r["model"]: r for r in E.get("decision_test", [])}
SCOPE = {(r["scope"], r["model"]): r for r in E.get("scopes_test", [])}      # 測試期分範圍的誤差：all／day／holiday_day／cny_day
DEP = E.get("departures_test") or {}                                        # 「幾點出門」的幾種選法，比最快多花幾分
COST = {r["model"]: r for r in (N.get("figures") or {}).get("cost", [])}
REF = D["ref_model"]
REF_TERM = "查表＋水準校正；簡報裡叫「查表＋今年路況」"    # 報告第一次提到比較基準時（摘要）用，對照簡報的叫法
CORR = {c["code"]: c for c in T["corridors"]}
EXT = N.get("n5_extension") or {}
CN = {code: name for code, name, *_ in CORRIDORS}   # 檢查門架之間的路段名稱：表 4 跟直達車比的是這組起訖點（國 5 北上是延伸前的頭城→南港）
FIGNUM: dict[str, int] = {}          # 圖名 → 編號（第一次產生時記下順序）
TABNUM: dict[str, int] = {}          # 表的代號 → 編號（同上；沒解析到會印出「表 ?」，交件檢查會擋）
PROBLEM = ("N1_TXG_TPE", "2024-02-13")   # 1.1 節的例子：和 deck/build_data.py 的 problem（簡報第 3 頁）同一組
PTT = N.get("paired_t") or {}        # 逐連假差的 t 區間（r0_numbers）：驗證期只有 6 個連假，e1 的百分位 bootstrap 偏窄
PVT = {x["model"]: x for x in PTT.get("valid", [])}   # 驗證期一律用這組 t 區間；測試期維持 e1 的 bootstrap
HVA = PTT.get("hyb_vs_anchor") or {}                  # 混合系統對它的主幹（巢狀驗證期／測試期）的 t 區間


def adopt_rule():
    """M5、M6 修正實驗開跑前定的採用門檻（params/M5_lstm_fixcheck 的 rule 原文），改寫成一句短的。"""
    rule = (P.get("M5_lstm_fixcheck") or {}).get("rule") or (P.get("M6_moe_fixcheck") or {}).get("rule") or ""
    a, b = re.search(r"至少 ([\d.]+) 分", rule), re.search(r"(\d+) 個驗證連假裡至少 (\d+) 個", rule)
    if not (a and b):
        return "（待補）"
    return f"合併 MAE 至少少 {a.group(1)} 分，而且 {b.group(1)} 個驗證連假裡至少 {b.group(2)} 個比較好"


ADOPT_RULE = adopt_rule()


def fref(name):
    return f"圖 {FIGNUM.get(name, '?')}"


def tref(key):
    return f"表 {TABNUM.get(key, '?')}"


def ri(x):
    """分鐘數取整一律四捨五入（.5 進位），和簡報的 Math.round 一致；不用 :.0f（Python 是銀行家捨入，164.5→164）。
    兩個時刻差幾分，一律用兩個取整後的整數相減（ri(a) - ri(b)），和表上看到的數字對得起來。"""
    return int(math.floor(x + 0.5))


def rd(x, nd=2):
    """四捨五入到 nd 位小數（.5 進位，和 ri 一樣不用 Python round／:.nf）。numbers.json 要存比顯示多的位數（EDA 一律 4 位），才不會捨入兩次。"""
    return math.floor(x * 10 ** nd + 0.5) / 10 ** nd


def fx(x, nd=2):
    """顯示用：rd 之後補足位數。"""
    return f"{rd(x, nd):.{nd}f}"


def sfx(x, nd=1):
    """顯示用：帶正負號的 fx（+1.2、-0.5；捨入後是 0 就寫 0.0）。"""
    v = rd(x, nd)
    return ("+" if v > 0 else "") + fx(x, nd)


def dd(a, b, nd=2):
    """「差幾」：a、b 先各自四捨五入到 nd 位（和文中、表上看到的一樣）再相減，讀者拿顯示的兩個數相減會得到同一個數。"""
    return (math.floor(a * 10 ** nd + 0.5) - math.floor(b * 10 ** nd + 0.5)) / 10 ** nd


def sig3(x):
    """秒數這類不到 1 的數取三位有效數字（0.2233 → 0.223），1 以上取一位小數；倍數一律拿這個顯示值相除。"""
    return rd(x, 2 - math.floor(math.log10(x))) if 0 < x < 1 else rd(x, 1)


def fsec(x):
    nd = 2 - math.floor(math.log10(x)) if 0 < x < 1 else 1
    return f"{rd(x, nd):.{nd}f}"


ZH = dict(enumerate("〇一兩三四五六七八九十", 0))


def zh(n):
    """小的整數寫成中文（2 → 兩）；超過 10 用數字。"""
    return ZH.get(n, str(n))


GAP_MON = ri(D["gap_days"] / 30)     # 119 天 ≈ 4 個月（簡報同樣用 gap_days / 30 取整）
AHEAD = f"約 {GAP_MON} 個月（{D['gap_days']} 天）前"


def hrs(hs):
    """[2, 8] → 「2、8 時」；[0, 1, 2, 9] → 「0～2、9 時」（含頭含尾）。"""
    out, i = [], 0
    while i < len(hs):
        j = i
        while j + 1 < len(hs) and hs[j + 1] == hs[j] + 1:
            j += 1
        out.append(f"{hs[i]}～{hs[j]}" if j > i else f"{hs[i]}")
        i = j + 1
    return "、".join(out) + " 時"


@lru_cache(maxsize=None)
def run_sec(m, split="test"):
    """單獨跑一次 m（split 的全部連假）的訓練＋預測秒數，沒有捨入（data/preds 的 fit_sec＋pred_sec）。"""
    p = bt.load_pred(m, split)
    return float(p["fit_sec"][0]) + float(p["pred_sec"][0])


@lru_cache(maxsize=None)
def regime_cell_mae(split):
    """混合系統的「預計塞車」格子（比較基準預測 ≥ 塞車門檻）：{模型: (MAE 分, 格數)}，模型＝混合系統的成員與混合系統本身。"""
    H = P.get("HYB") or {}
    rm, cut = H.get("regime_model", REF), (H.get("cuts") or [CONGEST_RATIO])[-1]
    ref = bt.load_pred(rm, split).select("corridor", "t", (pl.col("tt_hat") / pl.col("ff")).alias("_r"))
    out = {}
    for m in list(H.get("members", [])) + ["HYB"]:
        p = (bt.load_pred(m, split).join(ref, on=["corridor", "t"], how="left")
             .filter(pl.col("usable") & pl.col("tt").is_not_null() & (pl.col("_r") >= cut)))
        out[m] = (float((p["tt_hat"] - p["tt"]).abs().mean()), p.height)
    return out


@lru_cache(maxsize=None)
def actual_cong_share(split):
    """實際 ≥ 塞車門檻（1.3 倍不塞時間）的格子占多少（有目標值、可用的格子）。"""
    p = bt.load_pred(REF, split).filter(pl.col("usable") & pl.col("tt").is_not_null())
    return float((p["tt"] >= CONGEST_RATIO * p["ff"]).mean())


RELAY_MIN_OBS, RELAY_MIN_OBS_LOW, RELAY_MIN_HOURS = 30, 15, 200   # 和 f1_figures.fig_relay_example 的驗證規則相同


@lru_cache(maxsize=None)
def relay_thresholds():
    """3.3 節：每條路線驗證用的直達車門檻 {路線: (門檻, 門檻 30 台時的小時數)}。照 f1_figures 的規則重算
    （每小時至少 30 台直達車；不到 200 個小時就放寬到 15 台），小時數要和 numbers.json 的 relay_validation 對得上才回傳，
    對不上就回空的（報告不寫門檻）。"""
    rv = EDA.get("relay_validation") or {}
    t = pl.read_parquet(DATA / "target_60m.parquet")
    core = "tt_core" if "tt_core" in t.columns else "tt"
    out = {}
    for code, v in rv.items():
        ok = t.filter((pl.col("corridor").cast(pl.Utf8) == code) & pl.col(core).is_not_null())
        n_hi = ok.filter(pl.col("n_obs") >= RELAY_MIN_OBS).height
        thr = RELAY_MIN_OBS if n_hi >= RELAY_MIN_HOURS else RELAY_MIN_OBS_LOW
        if ok.filter(pl.col("n_obs") >= thr).height != v["hours"]:
            return {}
        out[code] = (thr, n_hi)
    return out


def relay_gap_text(rv, thr):
    """3.3 節：連第 25 百分位都比接力法高 5 分以上的路線（長程直達車多半含休息），和它們可比的小時數、門檻。"""
    far = {k: v for k, v in rv.items() if v["p25_minus_relay"] >= 5}
    if not far:
        return ""
    gaps = [ri(v["p25_minus_relay"]) for v in far.values()]
    lab = ("國 1 高雄線" if len(far) == 2 and all(k.startswith("N1_") and "KHH" in k for k in far)
           else "、".join(TN[k] for k in far))
    out = (f"不過{lab}的接力法比直達車第 25 百分位低約 "
           + (f"{min(gaps)}～{max(gaps)}" if min(gaps) != max(gaps) else f"{gaps[0]}") + " 分"
           "（長程直達車多數會進服務區，連第 25 百分位也含休息）")
    if thr:
        parts = []
        for k in far:
            th, n_hi = thr[k]
            if th == RELAY_MIN_OBS:
                parts.append(f"{TN[k]}每小時至少 {RELAY_MIN_OBS} 台直達車的小時只有 {rv[k]['hours']:,} 個")
            else:
                parts.append(f"{TN[k]}在同一門檻下只有 {n_hi:,} 個，門檻放寬到每小時 {th} 台後是 {rv[k]['hours']:,} 個")
        out += "；能比的小時也少：" + "；".join(parts)
    return out + "。"


N5_KEYS = ("其他連假收假日", "春節中間")       # 3.3 節國 5 北上起點延伸的依據：這兩種日子白天比上班日塞


def n5_pre_test():
    """3.3 節國 5 北上起點的依據，只用測試期以前的資料（n5_extension.north.by_day_pre_test）再判斷一次：
    N5_KEYS 兩種日子的白天平均都至少是上班日的 CONGEST_RATIO 倍（本報告「塞車」的門檻），而且全期資料（by_day）也是同一個判斷，
    才回傳 (截止日, by_day_pre_test)；否則 None（報告就不寫「結論相同」）。"""
    n = EXT.get("north") or {}
    full, pre, until = n.get("by_day") or {}, n.get("by_day_pre_test") or {}, n.get("pre_test_until")
    if not (full and pre and until) or any(k not in d for d in (full, pre) for k in ("上班日",) + N5_KEYS):
        return None
    jam = lambda d: all(d[k]["day_mean"] >= CONGEST_RATIO * d["上班日"]["day_mean"] for k in N5_KEYS)   # noqa: E731
    return (until, pre) if jam(full) and jam(pre) else None


@lru_cache(maxsize=None)
def knn_gap_cap():
    """KNN 特徵裡「離下一個／上一個連假幾天」的上限（features.day_frame 截過）：直接從特徵表讀最大值。"""
    d = ft.day_frame(bt.table())
    return ri(max(float(d["to_next_c"].max()), float(d["from_prev_c"].max())))


def knn_scope_text():
    """2.5 節：三種縮放各自挑到的「用哪些日子」不同；同一個範圍下標準化的最佳驗證 MAE（M2_knn 的調參格點）。"""
    k = P.get("M2_knn") or {}
    bs, grid = k.get("best_by_scaling") or {}, k.get("grid") or []
    if not bs or not grid:
        return ""
    scn = {"none": "不縮放", "minmax": "最小最大縮放", "standard": "標準化"}
    sco = {"win": "只用連假窗口的日子", "all": "全部日子"}
    others = {bs[s]["scope"] for s in ("none", "minmax") if s in bs}
    st = bs.get("standard")
    if not st or len(others) != 1 or st["scope"] in others:
        return ""
    o = next(iter(others))
    same = [g["mae"] for g in grid if g["scaling"] == "standard" and g["scope"] == o]
    if not same:
        return ""
    return (f"另外三種縮放各自挑到的日子範圍不同（{scn['none']}、{scn['minmax']}挑到{sco[o]}，{scn['standard']}挑到{sco[st['scope']]}；"
            f"同樣{sco[o].replace('的日子', '')}時，標準化是 {fx(min(same), 2)} 分）。")


def train_years(split):
    """每個 fold 的訓練資料有幾年：資料第一天到 data/folds.csv 的 train_end。"""
    first = dt.date(int(ETL["first_day"][:4]), int(ETL["first_day"][4:6]), int(ETL["first_day"][6:]))
    return [(f["train_end"] - first).days / 365.25 for f in bt.folds(split)]


@lru_cache(maxsize=None)
def problem_day():
    """1.1 節的例子：PROBLEM 那一天白天（6～21 時出發）最快與最慢的時刻（資料表的實際值，和簡報第 3 頁同一組）。"""
    code, day = PROBLEM
    d = (bt.table().filter((pl.col("corridor").cast(pl.Utf8) == code) & (pl.col("date") == dt.date.fromisoformat(day)))
         .sort("hour"))
    tt = d["tt"].to_list()
    hs = range(bt.DAY_HOURS[0], bt.DAY_HOURS[1] + 1)
    b, w = min(hs, key=lambda h: tt[h]), max(hs, key=lambda h: tt[h])
    return {"code": code, "date": day, "day_label": offset_label(int(d["festival_offset"][0])),
            "best_hour": b, "best_tt": tt[b], "worst_hour": w, "worst_tt": tt[w]}


def fm(x, nd=1, pct=False):
    if x is None:
        return "（待補）"
    return f"{x * 100:.{nd}f}%" if pct else f"{x:,.{nd}f}"


def L(m):
    return MODEL_LABEL.get(m, m)


def diff_text(m, split="test"):
    """「比查表＋水準校正好／差 x 分」：兩個 MAE 先各自取到小數 2 位（和同一句、表上的數字一樣）再相減。"""
    s = (ST if split == "test" else SV)
    if m not in s or REF not in s:
        return "（待補）"
    d = dd(s[m]["mae"], s[REF]["mae"])
    return f"比查表＋水準校正{'差' if d > 0 else '好'} {abs(d):.2f} 分" if d else "和查表＋水準校正一樣"


def best_count_text(split="valid"):
    """「驗證期 6 個連假裡，沒有一個模型每次都最準（「M4 LightGBM」最準 3 次，「M5 LSTM」、…各 1 次）」：
    每個連假 MAE 最小的單一模型（不含前三名平均、混合系統）各拿到幾次。"""
    bh = best_by_holiday(split)
    cnt = {}
    for _, (m, _v) in bh.items():                      # 依連假先後，第一次當冠軍的排前面
        cnt[m] = cnt.get(m, 0) + 1
    lab = "驗證期" if split == "valid" else "測試期"
    if len(cnt) == 1:
        return f"{lab} {len(bh)} 個連假都是{Q(next(iter(cnt)))}最準"
    groups = {}
    for m, c in cnt.items():
        groups.setdefault(c, []).append(m)
    parts = [names(groups[c]) + ("最準" if i == 0 else "") + ("各 " if len(groups[c]) > 1 else " ") + f"{c} 次"
             for i, c in enumerate(sorted(groups, reverse=True))]
    return f"{lab} {len(bh)} 個連假裡，沒有一個模型每次都最準（" + "，".join(parts) + "）"


def ff_late_text():
    """1.2 節：不塞時用到 FF_UNTIL，比前幾個測試連假的訓練截止日還晚；混合系統又用它分情況，照實說並附上重算的差距（numbers.json 的 ff_check）。"""
    c = N.get("ff_check") or {}
    if not c or not c["late_holidays"]:
        return ""
    late = c["late_holidays"]
    a, b = fx(c["mae"], 3), fx(c["mae_alt"], 3)
    if abs(c["mae_alt"] - c["mae"]) > 0.02:
        raise SystemExit("不塞時改用較早的資料，成績差超過 0.02 分，1.2 節不能說影響可以忽略")
    return (f"要照實說明的是，前 {len(late)} 個測試連假（{'、'.join(hn(h) for h in late)}）的訓練截止日早於 {D['ff_until'][:4]} 年底，"
            "所以它們的「不塞時」用到了截止日之後的資料，混合系統又用不塞時判斷塞車程度（5.9 節）。"
            f"我們改用 {c['ff_end_alt']} 以前的資料重新判斷，其他都不動，混合系統的測試期 MAE 從 {a} 變成 {b} 分，影響可以忽略。")


def scope_text():
    """6.1 節：總平均包含連假前後的日子和夜間；把範圍縮到連假當天白天、春節白天，混合系統和查表的高下會反過來。"""
    fin = final_model()
    ms = [m for m in (fin, "B1_lookup", REF, "M4_lgbm") if ("holiday_day", m) in SCOPE]
    if fin != "HYB" or len(ms) < 4:
        return ""
    v = lambda k, m: SCOPE[k, m]["mae"]                                     # noqa: E731
    look = ("B1_lookup", REF)
    if not all(v(k, m) < v(k, fin) for k in ("holiday_day", "cny_day") for m in look):
        raise SystemExit("連假白天查表不再比混合系統準，6.1 節的說法要改")
    share = 1 - SCOPE["holiday_day", fin]["n"] / SCOPE["day", fin]["n"]
    b = SCOPE["cny_day", fin]["bias"]
    return (f"**連假當天的誤差比總平均大。**測試期的窗口包含每個連假前後各 {D['window_pad_days']} 天，白天的格子有 {share * 100:.0f}% 是這些前後的日子。"
            f"只看連假當天的白天，{Q(fin)}的 MAE 是 {fx(v('holiday_day', fin))} 分，春節當天的白天是 {fx(v('cny_day', fin))} 分"
            + (f"（平均低估 {fx(-b, 1)} 分）" if b < 0 else "") + f"。在這兩個範圍裡，兩種查表都比混合系統準（{tref('scopes')}）："
            f"春節白天{Q('B1_lookup')}是 {fx(v('cny_day', 'B1_lookup'))} 分。"
            "所以要估「連假白天會開多久」，本系統沒有比照農曆查表更好；拿來決定幾點出門就可靠得多（6.4 節）。"
            "這張表是看過測試期成績之後才加算的，只用來說明，沒有因此更換模型。")


def scope_table(r):
    fin = final_model()
    ms = [m for m in (fin, "M4_lgbm", "B1_lookup", REF) if ("holiday_day", m) in SCOPE]
    if not ms:
        return
    ks = [("all", "全部時段"), ("day", "白天"), ("holiday_day", "連假當天的白天"), ("cny_day", "春節當天的白天")]
    r.table(["範圍", "格數"] + [L(m) for m in ms],
            [[name, f"{SCOPE[k, fin]['n']:,}"] + [fx(SCOPE[k, m]["mae"]) for m in ms] for k, name in ks],
            "測試期的 MAE（分鐘），範圍逐步縮小到連假當天（白天＝6～21 時出發）",
            widths=[3.4, 1.8] + [2.75] * len(ms), align_right=tuple(range(1, 2 + len(ms))), key="scopes")


def departure_rows():
    """6.4 節的表：各種選法 × 三個範圍，比當天最快的時刻平均多花幾分。"""
    d, fin = DEP.get("day"), final_model()
    if not d:
        return []
    lo, hi = d["hours"]
    rules = [(fin, f"照{Q(fin)}的預測"), ("B1_lookup", f"照{Q('B1_lookup')}的預測"), (REF, f"照{Q(REF)}的預測"), ("M4_lgbm", f"照{Q('M4_lgbm')}的預測"),
             ("first", f"固定 {lo} 時出發"), ("last", f"固定 {hi} 時出發"), ("any", f"任選一個整點（{hi - lo + 1} 個整點的平均）")]
    return [[name] + [fx(d["loss"][g][k]) for g in ("all", "holiday", "holiday_jam")] for k, name in rules if k in d["loss"]["all"]]


def departure_text():
    """6.4 節：預測比固定時刻好多少、和查表差多少、系統多半建議哪些時刻、不能清早或深夜出門時怎樣。"""
    d, m, fin = DEP["day"], DEP["mid"], final_model()
    h, (lo, hi), (a, b) = d["loss"]["holiday"], d["hours"], m["hours"]
    if not (h[fin] < min(h["B1_lookup"], h[REF]) and min(h["B1_lookup"], h[REF]) - h[fin] < 0.5 and min(h["first"], h["last"]) > 10 * h[fin]):
        raise SystemExit("幾點出門的比較結果變了，6.4 節的說法要改")
    return (f"**和不看預測的選法比。**{tref('departures')} 把照預測和固定時刻放在一起。{Q(fin)}的建議有 {d['edge_share'][fin] * 100:.0f}% 是 {lo} 時或 {hi} 時，"
            f"但固定同一個時刻並不夠：連假當天永遠 {lo} 時出發，平均比最快多花 {fx(h['first'])} 分，永遠 {hi} 時是 {fx(h['last'])} 分，"
            f"照預測是 {fx(h[fin])} 分，因為哪一天該早走、哪一天該晚走，要看方向和是連假第幾天。"
            f"查表也做得到（{fx(h['B1_lookup'])} 分），和混合系統只差幾秒，實際上分不出高下。"
            f"如果只能在 {a}～{b} 時之間出發，連假當天照預測平均多花 {fx(m['loss']['holiday'][fin])} 分，任選是 {fx(m['loss']['holiday']['any'])} 分。"
            "這張表也是看過測試期成績之後才加算的，沒有拿來挑模型或改設定。")


def hyb_disclosure():
    """摘要用的揭露：改用混合系統的時間點、事先規則原本選誰、單一模型測試期重跑過一次。"""
    return (f"改用混合系統是看過單一模型的測試成績之後才決定的，事先定的規則原本選{Q(rule_pick())}；"
            "單一模型的測試期因國 5 北上起點改到羅東重跑過一次，見 1.4 節")


def abstract_paired_text():
    """摘要：混合系統和比較基準、和它的主幹的逐連假比較（eval.paired_test 的 HYB 列、eval.hybrid_vs_anchor.test，
    都是 6.2 節的連假 bootstrap）。區間整個小於 0／跨過 0 由數字決定。"""
    pr = PT.get("HYB")
    ha = E.get("hybrid_vs_anchor") or {}
    t, anc = ha.get("test") or {}, ha.get("anchor")
    if not pr:
        return ""
    side = lambda lo, hi: "區間整個小於 0" if hi < 0 else "區間整個大於 0" if lo > 0 else "分不出高下"   # noqa: E731
    out = (f"（逐連假比較：{pr['n_hol']} 個連假裡混合系統贏 {pr['wins']} 個、輸 {pr['losses']} 個，"
           f"平均差的 95% 信賴區間 {ci(pr['ci_lo'], pr['ci_hi'])}，{side(pr['ci_lo'], pr['ci_hi'])}")
    if t and anc:
        out += (f"；和{Q(anc)}比則贏 {t['wins']} 個、輸 {t['losses']} 個，"
                + ("區間跨過 0" if side(t["ci_lo"], t["ci_hi"]) == "分不出高下" else side(t["ci_lo"], t["ci_hi"])))
    return out + "）"


# ---------------------------------------------------------------- 文件骨架
class Report:
    def __init__(self):
        self.doc = Document()
        self.nfig = self.ntab = 0
        self.order, self.tab_order, self.heads = [], [], []
        sec = self.doc.sections[0]
        sec.page_width, sec.page_height = Cm(21), Cm(29.7)
        sec.left_margin = sec.right_margin = Cm(2.3)
        sec.top_margin = sec.bottom_margin = Cm(2.3)
        st = self.doc.styles
        self._font(st["Normal"], BODY, 12)
        pf = st["Normal"].paragraph_format
        # 行高用固定值：標楷體、微軟正黑體在每台電腦上的預設行高不同，用倍數的話分頁會跟著變，目錄的頁碼就不準
        pf.line_spacing, pf.space_after, pf.space_before = Pt(20), Pt(4), Pt(0)
        for lvl, size in ((1, 17), (2, 14), (3, 12.5)):
            s = st[f"Heading {lvl}"]
            self._font(s, HEAD, size, bold=True)
            s.paragraph_format.space_before = Pt(14 if lvl == 1 else 10)
            s.paragraph_format.space_after = Pt(6)
            s.paragraph_format.keep_with_next = True
            s.paragraph_format.line_spacing = Pt(round(size * 1.6))
            s.paragraph_format.page_break_before = lvl == 1
            t = st.add_style(f"TOC {lvl}", WD_STYLE_TYPE.PARAGRAPH)
            t.base_style = st["Normal"]
            t.paragraph_format.line_spacing, t.paragraph_format.space_after = Pt(15), Pt(0)
            t.paragraph_format.space_before = Pt(5 if lvl == 1 else 0)
            t.paragraph_format.left_indent = Pt(16 * (lvl - 1))
            t.paragraph_format.tab_stops.add_tab_stop(Cm(16.4), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
            t.font.size, t.font.bold = Pt(11 if lvl == 1 else 10), lvl == 1
        self._font(st["Caption"], HEAD, 10, color="555555")
        st["Caption"].paragraph_format.line_spacing = Pt(15)
        self._footer_page_number(sec)

    @staticmethod
    def _font(style, east, size, bold=False, color=INK):
        style.font.name, style.font.size, style.font.bold = LATIN, Pt(size), bold
        style.font.italic = False
        style.font.color.rgb = RGBColor.from_string(color)
        rpr = style.element.get_or_add_rPr()
        rf = rpr.find(qn("w:rFonts"))
        if rf is None:
            rf = OxmlElement("w:rFonts")
            rpr.append(rf)
        for a in list(rf.attrib):
            if "Theme" in a or "theme" in a:
                del rf.attrib[a]
        for a in ("w:ascii", "w:hAnsi", "w:cs"):
            rf.set(qn(a), LATIN)
        rf.set(qn("w:eastAsia"), east)

    def _footer_page_number(self, sec):
        p = sec.footer.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run()
        for tag, text in (("begin", None), (None, "PAGE"), ("end", None)):
            if tag:
                el = OxmlElement("w:fldChar")
                el.set(qn("w:fldCharType"), tag)
            else:
                el = OxmlElement("w:instrText")
                el.set(qn("xml:space"), "preserve")
                el.text = text
            r._r.append(el)

    def runs(self, p, text, size=None, bold=False):
        """**粗體**、[[黃底：留給本人填]]、^^上標^^"""
        for part in re.split(r"(\*\*.+?\*\*|\[\[.+?\]\]|\^\^.+?\^\^)", text):
            if not part:
                continue
            if part.startswith("**"):
                r = p.add_run(part[2:-2])
                r.bold = True
            elif part.startswith("[["):
                r = p.add_run(part[2:-2])
                r.font.highlight_color = WD_COLOR_INDEX.YELLOW
            elif part.startswith("^^"):
                r = p.add_run(part[2:-2])
                r.font.superscript = True
            else:
                r = p.add_run(part)
                r.bold = bold or None
            if size:
                r.font.size = Pt(size)
        return p

    def h(self, text, level=1, new_page=True):
        """標題，順便加書籤給目錄連過去。章（level 1）預設從新的一頁開始。"""
        p = self.doc.add_heading(text, level)
        if level == 1 and not new_page:
            p.paragraph_format.page_break_before, p.paragraph_format.space_before = False, Pt(26)
        self.heads.append((level, text))
        i = len(self.heads)
        a, b = OxmlElement("w:bookmarkStart"), OxmlElement("w:bookmarkEnd")
        a.set(qn("w:id"), str(i)), a.set(qn("w:name"), f"_Toc{i:08d}"), b.set(qn("w:id"), str(i))
        p._p.insert(1 if p._p.pPr is not None else 0, a), p._p.append(b)
        return p

    @staticmethod
    def _field(p, kind, instr=None):
        r = p.add_run()
        if instr:
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = instr
        else:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), kind)
        r._r.append(el)

    def toc(self, heads, pages):
        """目錄：Word 的目錄欄位（在 Word 裡按右鍵可以更新），內容先照 PDF 量到的頁碼填好。"""
        t = self.doc.add_paragraph()
        t.paragraph_format.space_after, t.paragraph_format.line_spacing = Pt(8), Pt(27)
        t.paragraph_format.page_break_before = True
        r = t.add_run("目錄")
        r.bold, r.font.size, r.font.name = True, Pt(17), LATIN
        r._r.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), HEAD)
        for i, ((lvl, text), page) in enumerate(zip(heads, pages or [""] * len(heads)), 1):
            p = self.doc.add_paragraph(style=f"TOC {lvl}")
            if i == 1:
                self._field(p, "begin"), self._field(p, None, 'TOC \\o "1-3" \\h \\z \\u'), self._field(p, "separate")
            link = OxmlElement("w:hyperlink")
            link.set(qn("w:anchor"), f"_Toc{i:08d}")
            link.append(p.add_run(f"{text}\t{page}")._r)
            p._p.append(link)
            if i == len(heads):
                self._field(p, "end")

    def eq(self, tex):
        """置中的方程式（Word 內建的方程式物件，可以點進去改）。用 \\quad 隔開的幾個式子各佔一行。"""
        parts = [x.strip() for x in re.split(r"(?:\\quad\s*)+", tex) if x.strip()]
        for i, x in enumerate(parts):
            p = self.doc.add_paragraph()
            p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(3), Pt(8 if i == len(parts) - 1 else 2)
            p.paragraph_format.keep_with_next = i < len(parts) - 1
            p._p.append(omml(x))

    def mono(self, text):
        """原始資料的樣子：等寬字、淺灰底。"""
        p = self.doc.add_paragraph()
        p.paragraph_format.line_spacing, p.paragraph_format.space_after = Pt(14), Pt(8)
        r = p.add_run(text)
        r.font.name, r.font.size = "Consolas", Pt(9)
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear"), shd.set(qn("w:color"), "auto"), shd.set(qn("w:fill"), "F2F2F2")
        p._p.get_or_add_pPr().append(shd)

    def p(self, text, indent=True, align=None, size=None, bold=False, after=None):
        p = self.doc.add_paragraph()
        if indent:
            p.paragraph_format.first_line_indent = Pt(24)
        if align == "center":
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if after is not None:
            p.paragraph_format.space_after = Pt(after)
        if size and size > 13:
            p.paragraph_format.line_spacing = Pt(round(size * 1.6))
        return self.runs(p, text, size=size, bold=bold)

    def bullets(self, items):
        for it in items:
            p = self.doc.add_paragraph(style="List Bullet")
            p.paragraph_format.space_after = Pt(2)
            self.runs(p, it)

    def numbered(self, items):
        for i, it in enumerate(items, 1):
            p = self.doc.add_paragraph()
            p.paragraph_format.left_indent = Pt(24)
            p.paragraph_format.first_line_indent = Pt(-18)
            p.paragraph_format.space_after = Pt(2)
            self.runs(p, f"{i}. {it}")

    def fig(self, name, caption, width=16.2):
        path = FIGURES / f"{name}.png"
        if not path.exists():
            self.p(f"（圖 {name} 尚未產生）", indent=False)
            return
        self.nfig += 1
        self.order.append(name)
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.keep_with_next = True
        p.paragraph_format.line_spacing = 1.0                # 圖不能用固定行高，會被切掉
        p.add_run().add_picture(str(path), width=Cm(width))
        c = self.doc.add_paragraph(style="Caption")
        c.alignment = WD_ALIGN_PARAGRAPH.CENTER
        self.runs(c, f"圖 {self.nfig}　{caption}")
        return self.nfig

    def fig_wide(self, name, caption):
        """很寬的多格圖（8 條路線的熱力圖）：單獨放一頁橫向頁面，字才不會縮得太小。"""
        def section(landscape):
            sec = self.doc.add_section(WD_SECTION.NEW_PAGE)
            sec.orientation = WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT
            sec.page_width, sec.page_height = (Cm(29.7), Cm(21)) if landscape else (Cm(21), Cm(29.7))
            sec.left_margin = sec.right_margin = sec.top_margin = sec.bottom_margin = Cm(2.3)
        section(True)
        n = self.fig(name, caption, width=24.5)
        section(False)
        return n

    def table(self, header, rows, caption, widths=None, size=9.5, align_right=(), key=None, pad=None):
        """pad：儲存格左右留白（公分）；欄位很多的表才需要縮小，預設用 Word 的 0.19。"""
        self.ntab += 1
        self.tab_order.append(key or f"_t{self.ntab}")
        c = self.doc.add_paragraph(style="Caption")
        c.alignment = WD_ALIGN_PARAGRAPH.CENTER
        c.paragraph_format.keep_with_next = True
        self.runs(c, f"表 {self.ntab}　{caption}")
        t = self.doc.add_table(rows=1 + len(rows), cols=len(header))
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        lay = OxmlElement("w:tblLayout")
        lay.set(qn("w:type"), "fixed")
        t._tbl.tblPr.append(lay)
        grid = [list(row.cells) for row in t.rows]           # t.cell() 每次都重掃整張表，大表會很慢
        for i, row in enumerate([header] + rows):
            for j, val in enumerate(row):
                cell = grid[i][j]
                p = cell.paragraphs[0]
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = Pt(round(size * 1.42 * 2) / 2)
                if j in align_right and i > 0:
                    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                elif i == 0:
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                self.runs(p, str(val), size=size, bold=(i == 0))
                if i == 0:
                    shd = OxmlElement("w:shd")
                    shd.set(qn("w:val"), "clear")
                    shd.set(qn("w:color"), "auto")
                    shd.set(qn("w:fill"), "EFEFEF")
                    cell._tc.get_or_add_tcPr().append(shd)
        if widths:
            for j, w in enumerate(widths):
                t.columns[j].width = Cm(w)                   # 表格格線的欄寬；只設儲存格的話，LibreOffice 會把每欄畫成一樣寬
                for row in grid:
                    row[j].width = Cm(w)
        if pad is not None:
            mar = OxmlElement("w:tblCellMar")
            for side in ("left", "right"):
                el = OxmlElement(f"w:{side}")
                el.set(qn("w:w"), str(round(pad * 567))), el.set(qn("w:type"), "dxa")
                mar.append(el)
            t._tbl.tblPr.append(mar)
        hdr = OxmlElement("w:tblHeader")                     # 跨頁時重複標題列
        hdr.set(qn("w:val"), "true")
        t.rows[0]._tr.get_or_add_trPr().append(hdr)
        for i, row in enumerate(t.rows):
            ns = OxmlElement("w:cantSplit")                   # 一列不要被拆到兩頁
            ns.set(qn("w:val"), "true")
            row._tr.get_or_add_trPr().append(ns)
            if len(rows) <= 15 and i < len(t.rows) - 1:     # 短表整張放同一頁
                for cell in row.cells:
                    for par in cell.paragraphs:
                        par.paragraph_format.keep_with_next = True
        gap = self.doc.add_paragraph().paragraph_format
        gap.line_spacing, gap.space_after = Pt(8), Pt(0)
        return self.ntab



# ---------------------------------------------------------------- 內容
def author():
    """姓名、學號：和簡報封面共用 deck/author.js；空著的話封面顯示黃底「（請填寫）」。"""
    return dict(re.findall(r"(\w+): '([^']*)'", (ROOT / "deck" / "author.js").read_text(encoding="utf-8")))


def cover(r):
    for _ in range(5):
        r.doc.add_paragraph()
    r.p("資料科學期末報告", indent=False, align="center", size=14)
    r.p("**走國道，幾點出門最不塞？**", indent=False, align="center", size=26, after=6)
    r.p("以連假返鄉為例，用 ETC 門架資料預測 2027 年春節各時段的行車時間", indent=False, align="center", size=14, after=60)
    for _ in range(4):
        r.doc.add_paragraph()
    r.p("課程：資料科學", indent=False, align="center", size=13)
    a = author()
    for k, key in (("姓名", "name"), ("學號", "id")):
        r.p(f"{k}：{a.get(key) or '[[（請填寫）]]'}", indent=False, align="center", size=13)
    r.p("日期：2026 年 12 月", indent=False, align="center", size=13)


def final_model():
    return (E.get("selection") or {}).get("final")


def fin_word(m=None):
    """最終採用的叫法：混合系統叫「最終系統」，單一模型叫「最終模型」。"""
    return "最終系統" if (m or final_model()) == "HYB" else "最終模型"


def rule_pick():
    """原本事先定的規則（單一模型裡驗證期 MAE 最小）會選到的模型。"""
    return (E.get("selection") or {}).get("single_rule_pick")


def key_reco():
    """摘要用的一句話：2027 春節南下、北上最塞與建議的出發時刻（國 1）。"""
    rec = FC.get("reco") or []
    if not rec:
        return ""
    def pick(code, label):
        rows = [x for x in rec if x["corridor"] == code and x["in_holiday"]]
        worst = max(rows, key=lambda x: x["worst_tt"])
        o = hist_peak_row(code)
        return (f"{label}最塞的是 {md(worst['date'])}（{worst['day_label']}）{worst['worst_hour']} 時出發，"
                f"預測約 {ri(worst['worst_tt'])} 分鐘；同一天 {worst['best_hour']} 時出發約 {ri(worst['best_tt'])} 分鐘"
                + (f"；{o['day_label']} {o['worst_hour']} 時約 {ri(o['worst_tt'])} 分，和{worst['day_label']}差不多"
                   if near_worst(o, worst) else ""))
    return ("2027 春節的預測：國 1 南下" + pick("N1_TPE_TXG", "（五股→台中）") + "；國 1 北上" +
            pick("N1_TXG_TPE", "（台中→五股）") + "。")


def hist_peak_row(code):
    """2027 預測（forecast.reco）裡，第四章歷年平均最塞的那一天（eda.cny_peak_cell 的 day）那一列。
    第七章（cny_peak_shift_text）、摘要（key_reco）、結論（t_conclusion）都用這一列，三處的分鐘數才會一樣。"""
    h = ((EDA.get("cny_peak_cell") or {}).get(code) or {}).get("day")
    return next((x for x in FC.get("reco") or [] if x["corridor"] == code and x["day_label"] == h), None) if h else None


def near_worst(o, w):
    """o 那天白天最慢的預測和最塞的那天 w 差不多：相差不到 max(near_min 分, near_pct × w)，
    和表 8、表 9「差不多快」同一把尺（r1_forecast 的 near_hours）。同一天或沒有 o → False。"""
    return (o is not None and o["day_label"] != w["day_label"]
            and o["worst_tt"] >= w["worst_tt"] - max(D["near_min"], D["near_pct"] * w["worst_tt"]))


def sec_topic(r):
    r.h("一、主題定義", 1)
    r.h("1.1 問題", 2)
    pk, ex = EDA.get("cny_peak_cell") or {}, problem_day()
    cny = (f"春節不一樣：以國 1 為例，歷年春節平均起來是南下{pk['N1_TPE_TXG']['day']}、"
           f"北上{pk['N1_TXG_TPE']['day']}最塞（第四章）。" if pk else "春節則依農曆排，最塞的日子要另外看（第四章）。")
    r.p("每逢連假，高速公路的塞車集中在少數幾個時段：一般的短連假，南下返鄉集中在連假第一天，北上收假集中在最後一兩天的下午；"
        + cny
        + f"同樣一段路，錯開幾個小時出門，行車時間可以差到 {ex['worst_tt'] / ex['best_tt']:.1f} 倍："
        f"{ex['date'][:4]} 春節{ex['day_label']}走{TN[ex['code']]}，{ex['best_hour']} 時出發約 {ri(ex['best_tt'])} 分鐘，"
        f"{ex['worst_hour']} 時出發要 {ri(ex['worst_tt'])} 分鐘（實際值）。本報告要回答的問題是：")
    r.p("**給定一條返鄉路線、連假的某一天，從幾點出門開最快？如果一定要在某個時刻出門，大概要開多久？**", indent=False,
        align="center")
    r.p("這是一個**迴歸問題**：對每條路線、每一天、每個出發小時（0～23 時）預測一個連續值——小客車不停車、照當時車流從起點開到終點的分鐘數（3.3 節）；"
        f"再從預測曲線挑出最快的時刻。預測要在{AHEAD}就做得出來，所以只能用事前知道的資訊（日曆、連假第幾天、農曆位置、"
        "過去的路況水準），不能用當天的即時車況。")
    r.h("1.2 預測對象：8 條返鄉路線", 2)
    rows = [[c["name"], f"{c['span'][0]} → {c['span'][1]}", fm(c["length_km"]), fm(c["ff"]), fm(c["hol_mean"]),
             fm(c["hol_p95"]), f"{ri(c['hol_max']):,}"] for c in T["corridors"]]
    r.table(["路線", "起訖門架", "長度（公里）", "不塞時（分）", "連假平均（分）", "連假 95 百分位", "連假最長"], rows,
            "8 條返鄉路線。南下（往台中、高雄、宜蘭）＝返鄉，北上＝收假。「連假」＝連假與前後各 3 天，2021～2026 年",
            widths=[3.0, 3.7, 1.7, 1.8, 2.0, 2.2, 1.8], size=9, align_right=(2, 3, 4, 5, 6))
    r.p("門架代碼的讀法：01F1774S＝國道 1 號、里程 177.4 公里、南向。國 5 北上的起點選在羅東（05F0438N）而不是頭城，"
        "原因是收假回堵的隊尾常越過頭城往宜蘭延伸（3.3 節）。"
        f"「不塞時」是該路線 2021 年到 {D['ff_until'][:4]} 年底行車時間的第 5 百分位，"
        f"大約是深夜沒車時的水準；連假的 95 百分位是不塞時的 {min(c['hol_p95'] / c['ff'] for c in T['corridors']):.1f}～"
        f"{max(c['hol_p95'] / c['ff'] for c in T['corridors']):.1f} 倍。")
    fp = [(c["ff_prevalid"] / c["ff"] - 1) * 100 for c in T["corridors"]]
    c0 = T["corridors"][0]
    r.p(f"這段期間包含驗證期的 {len(T['folds']['valid'])} 個連假，但不含測試期（測試期從 {hn(T['folds']['test'][0])}開始）。"
        f"改成只用 {T['ff_prevalid_end']} 以前（第一個驗證連假的訓練截止日）的資料來算，不塞時只差 "
        f"{min(fp, key=abs):+.1f}%～{max(fp, key=abs):+.1f}%（例如{c0['name']} {c0['ff']:.1f} 分變成 {c0['ff_prevalid']:.1f} 分）；"
        "它是每條路線一個固定的值，所有模型都用同一個。" + ff_late_text())
    r.h("1.3 怎樣算「預測得好」", 2)
    lv = {}
    for x in E.get("by_level_test", []):
        lv.setdefault(x["model"], {})[x["level"]] = x["bias"]
    top, low = D["levels"][-1][-1], D["levels"][0][-1]
    under = sum(v.get(top, 0) < 0 for v in lv.values())          # 實際很塞的格子猜低的模型數
    over = sum(v.get(low, 0) > 0 for v in lv.values())           # 實際順暢的格子猜高的模型數
    r.bullets([
        "**平均絕對誤差（MAE，分鐘）**：主要指標。預測和實際差幾分鐘，取平均；另外報白天（6～21 時出發）的 MAE，因為那是大多數人真正會選的時段。",
        "**平均絕對百分比誤差（MAPE）與偏差（bias）**：偏差＝預測減實際的平均，是正負相抵的結果"
        + ("：實際很塞的時刻幾乎每個模型都猜低，其他時刻多半略為猜高" if lv and under >= 0.8 * len(lv) and over >= 0.5 * len(lv) else "")
        + "；偏差的正負只說明哪一邊比較大，不代表每一格都偏低或偏高（尖峰猜低多少見 6.4 節）。",
        "**決策指標**：預測的「最塞時刻」和實際差幾小時、實際最塞時刻有沒有落在預測最塞的前三名、"
        "照預測挑最快時刻出門比真正最快多花幾分鐘（後悔值，regret）。這些才是使用者真正在意的。",
        "**預測區間**：給 80% 區間，再檢查實際值落在區間內的比例是不是接近 80%。",
    ])
    r.h("1.4 驗證設計：滾動原點回測", 2)
    fv, ft_, ftr = T["folds"]["valid"], T["folds"]["test"], T["folds"]["train"]
    # 要預測的第一天＝2027 春節窗口的第一天（春節第一天往前 window_pad_days 天，也就是 data/folds.csv 2027春節的 win_start）
    w0 = dt.date.fromisoformat(C["cny_2027"]["start"]) - dt.timedelta(days=D["window_pad_days"])
    # 兩個連假靠太近時窗口重疊，重疊的日子只算給比較近的連假（s2_calendar：一樣近算後面那個），被分走日子的窗口比「連假＋前後各 n 天」短
    short = [x for x in (f["length"] + 2 * D["window_pad_days"] - ((f["win_end"] - f["win_start"]).days + 1)
                         for f in bt.folds("valid") + bt.folds("test")) if x > 0]
    r.p(f"最終要預測的是 2027 年春節（{md(C['cny_2027']['start'])}～{md(C['cny_2027']['end'])}）"
        f"連同前後各 {D['window_pad_days']} 天，手上的資料只到 {D['last_day']}，"
        f"離要預測的第一天（{w0.month}/{w0.day}）還有 {(w0 - dt.date.fromisoformat(D['last_day'])).days} 天。"
        "為了讓回測跟實際使用的情境一樣，"
        f"每個連假窗口（連假加前後各 {D['window_pad_days']} 天）都只用「窗口開始前 {D['gap_days']} 天以前」的資料訓練模型，"
        "連假一個一個往前滾（rolling-origin；每個連假各自訓練、預測一次，稱為一折，fold）。"
        + (f"兩個連假靠得太近、窗口重疊時，重疊的日子只算給比較近的連假（一樣近算後面那個），"
           f"所以驗證期、測試期有 {len(short)} 個連假的窗口少 "
           + (f"{min(short)}～{max(short)}" if min(short) < max(short) else f"{min(short)}") + " 天。" if short else "")
        + f"所有連假分成四組（{fref('eda_01_backtest_timeline')}）：")
    r.bullets([
        f"**只拿來訓練**（{len(ftr)} 個連假：{hn(ftr[0])}～{hn(ftr[-1])}）：比驗證期早，只當訓練資料，不拿來挑設定，也不算成績。",
        f"**驗證期**（{len(fv)} 個連假：{hn(fv[0])}～{hn(fv[-1])}）：只用來選超參數與模型。",
        f"**測試期**（{len(ft_)} 個連假：{hn(ft_[0])}～{hn(ft_[-1])}）：設定都定案後才評分，報告裡的成績以這組為準"
        "（單一模型因為 3.3 節的目標修正評過兩輪，見下文；混合系統只評過這一次）。",
        "**預測**：2027 春節，用到 2026-10-05 為止的全部資料訓練。",
    ])
    if final_model() == "HYB" and rule_pick():
        r.p(f"最終系統的選擇規則原本事先定好：單一模型裡驗證期 MAE 最小的那一個（會選到{Q(rule_pick())}）。"
            "各單一模型的測試期成績算出來之後，我們把最終系統改成「混合系統」（5.9 節），"
            f"把多個模型依情況加權合成，因為{best_count_text()}。混合系統的權重和設定只用驗證期決定，"
            "測試期只拿來評它一次；但這個改變是在看過單一模型的測試期成績之後才做的，這一點照實交代。")
    r.p(("測試期的成績只拿來報告，不回頭改參數。另一個要交代的例外是：" if final_model() == "HYB" else
         "最終模型的選擇規則事先定好：驗證期 MAE 最小的那一個。測試期的成績只拿來報告，不回頭改參數。過程中有一次例外要交代：")
        + "國 5 北上的起點延伸到羅東（3.3 節），是在第一輪測試跑過之後才決定的，"
        "理由來自資料檢查（收假回堵越過頭城），不是測試成績"
        + ("（這項資料檢查只用測試期以前的資料，結論也一樣，見 3.3 節）" if n5_pre_test() else "")
        + "。改了目標以後，全部模型用新目標重新調參、重跑一次測試，"
        "報告裡的數字都是這一輪的；模型設計、比較基準和當時選最終模型的規則都沒有因為第一輪的測試成績而改變。"
        f"同一輪也修正了審查發現的一個小問題：「四個月前的平常水準」原本取目標日前 {S6.REF_FROM}～{S6.REF_TO} 天，"
        "連假窗口後段的日子會用到訓練截止日之後幾天的普通日，比實際預測 2027 春節時（資料只到 2026-10-05）多看到一點；"
        "現在一律截在各連假的訓練截止日，模型的輸入和實際預測時一樣，只用得到截止日以前的資料"
        "（唯一的例外是 1.2 節的「不塞時」，影響可以忽略）。這個修正對所有模型都一樣，"
        "審查時在第一輪重算，查表的測試期誤差只差約 0.01 分。")
    r.fig("eda_01_backtest_timeline", "回測設計：每個連假窗口在時間軸上的位置與用途")
    X.flow(r)


def sec_data(r):
    r.h("二、資料集介紹", 1)
    r.h("2.1 高速公路局 TDCS 的 M06A 逐車旅次資料", 2)
    r.p(f"國道上每隔幾公里有一座 ETC 門架，車子通過時會留下紀錄。高公局把同一台車連續通過的門架串成一筆「旅次」，"
        f"每天公開一個壓縮檔（M06A，各旅次路徑原始資料）。本報告用 {ETL['first_day'][:4]}-{ETL['first_day'][4:6]}-{ETL['first_day'][6:]}"
        f"（資料庫最早一天）到 {ETL['last_day'][:4]}-{ETL['last_day'][4:6]}-{ETL['last_day'][6:]} 共 {ETL['days_files']:,} 天，"
        f"涵蓋 {ETL['gantries']} 個門架。"
        # 旅次筆數是 s1_etl.py 下載時逐日印在 logs/etl*.log 的；有幾天在留下紀錄之前就處理好了，筆數沒記到，合計只加有紀錄的日子
        + (f"旅次筆數是下載時逐日記下的（有 {ETL['days_files'] - ETL['days_with_trip_count']:,} 天沒記到）："
           if ETL['days_with_trip_count'] < ETL['days_files'] else "")
        + f"每天約 {ETL['trips_per_day_median'] / 1e4:.0f} 萬筆旅次（最少 {ETL['trips_per_day_min'] / 1e4:.0f} 萬、最多 "
        f"{ETL['trips_per_day_max'] / 1e4:.0f} 萬），"
        + (f"這 {ETL['days_with_trip_count']:,} 天" if ETL['days_with_trip_count'] < ETL['days_files'] else "")
        + f"合計約 {ETL['trips_total'] / 1e8:.1f} 億筆。")
    r.table(["欄位", "內容", "本報告怎麼用"], [
        ["VehicleType", "車種：31 小客車、32 小貨車、41 大客車、42 大貨車、5 聯結車", "只用小客車（31）"],
        ["DetectionTime_O／GantryID_O", "旅次第一個門架的時間與代碼", "—"],
        ["DetectionTime_D／GantryID_D", "旅次最後一個門架的時間與代碼", "—"],
        ["TripLength", "旅次長度（公里）", "—"],
        ["TripEnd", "旅次是否正常結束（Y／N）", "—"],
        ["TripInformation", "沿途每個門架的「通過時間＋門架代碼」，以分號分隔",
         f"拆成相鄰門架的路段時間與門架通過量；驗證用的直達旅次（{tref('relay')}）也從這裡取通過路線起訖門架的時間"],
    ], "M06A 的欄位", widths=[4.2, 7.0, 5.0])
    X.raw_rows(r)
    r.h("2.2 辦公日曆與特殊天候日", 2)
    r.p(f"連假的日期來自政府資料開放平臺上行政院人事行政總處的「中華民國政府行政機關辦公日曆表」（2021～2027 年）。"
        f"資料期間共有 {C['long_holidays_in_data']} 個 3 天以上的連假（{C['long_holiday_days']} 天）、"
        f"{C['makeup_workdays']} 個補班日；2027 春節是 {C['cny_2027']['start']} 到 {C['cny_2027']['end']}，"
        f"共 {C['cny_2027']['days']} 天。另外整理了 {C['special_days']} 個颱風或豪雨停班停課的日子"
        "（整理自各颱風的維基百科條目與新聞報導"
        + (f"；其中 {dates_short(aft)} {zh(len(aft))}天在資料截止之後" if (aft := C.get("special_after_data") or []) else "")
        + f"）。資料期間內的 {C.get('special_days_in_data', C['special_days'])} 天再用全路網車流量核對，"
        "這些日子的車流不代表一般情況，不拿來訓練也不拿來評分。")
    dist = EDA.get("distribution") or {}
    if dist:
        r.h("2.3 行車時間的分布", 2)
        dc = {c["code"]: c for c in dist["corridors"]}
        lo_c, hi_c = min(dc, key=lambda c: dc[c]["other"]["p50"]), max(dc, key=lambda c: dc[c]["other"]["p50"])
        dmed = max(abs(c["holiday"]["p50"] - c["other"]["p50"]) for c in dc.values())
        d95 = [c["holiday"]["p95"] - c["other"]["p95"] for c in dc.values()]
        g0, g1, g2 = dist["groups"]
        cs, sh, sk = dist["cong_share"], dist["share"], dist["skew"]
        r.p(f"資料表每一筆是（路線, 日期, 出發小時），資料截止日以前可以用的有 {dist['rows']:,} 筆。"
            f"{fref('eda_07_distribution')} (a) 是 8 條路線每小時行車時間的分布（盒子是中間 50%，鬚是 5～95 百分位，縱軸是對數刻度），"
            f"「{g2}」是連假本身的日子，「{g0}」是不在連假、也不在連假前後 3 天內的日子（(b) 另外列出「{g1}」）：")
        r.bullets([
            f"**路線長度差很多**：中位數從{TN[lo_c]}的 {ri(dc[lo_c]['other']['p50'])} 分到{TN[hi_c]}的 {ri(dc[hi_c]['other']['p50'])} 分，"
            "所以不同路線不能直接拿分鐘比較（2.5 節的特徵縮放）。",
            "**每條路線都往上拖一條長尾巴**：大部分時間接近不塞，少數時刻會塞到好幾倍。",
            f"**連假的中位數和其他日子差不多**（各路線最多差 {dmed:.1f} 分），**但 95 百分位高出 {min(d95):.1f}～{max(d95):.1f} 分**："
            "連假只在特定日子、特定時段塞得特別兇，這正是要預測的東西。",
        ])
        r.p(f"(b) 把行車時間除以該路線的不塞時間（1.2 節）之後，8 條路線可以放在同一個尺度一起看。"
            f"行車時間至少是不塞時 {dist['congest']:g} 倍（本報告「塞車」的定義）的小時，{g0}佔 {cs[0] * 100:.1f}%、"
            f"{g1}佔 {cs[1] * 100:.1f}%、{g2}佔 {cs[2] * 100:.1f}%；至少 2 倍的從 {sh[0][-1] * 100:.1f}%、{sh[1][-1] * 100:.1f}% 增加到 "
            f"{sh[2][-1] * 100:.1f}%。" + skew_text(dist, g0, g2)
            + "所以模型的目標值用 y＝ln(行車時間÷不塞時間)，評分再換回分鐘（1.3 節）。")
        r.fig("eda_07_distribution", "(a) 8 條路線每小時行車時間的分布；(b) 行車時間 ÷ 不塞時落在各區間的比例（全部 24 個出發時刻）")
        X.describe(r)
    r.h("2.4 關聯性分析", 2)
    sp = EDA.get("spearman", {})
    s, n = sp.get("S", {}), sp.get("N", {})
    acf = EDA.get("acf_N1_TPE_TXG", {})
    wd = EDA.get("spearman_within_ref") or {}
    wr = [v for d in wd.values() for v in d.values()]
    nc = len(next(iter(wd.values()), {})) or len(CORR) // 2          # 每個方向幾條路線
    until = EDA.get("corr_until") or D["ff_until"]
    fk = next((k for k in s if k.startswith("距初一幾天")), None)     # 只在春節窗口裡算的那一項
    cr = EDA.get("cny_rows") or {}
    cny_note = ""
    if fk and "只看春節" in fk and cr:
        rows = (f"南下、北上各 {cr['S']:,} 筆" if cr.get("S") == cr.get("N") else f"南下 {cr['S']:,}、北上 {cr['N']:,} 筆")
        cny_note = (f"其中「{fk}」只用春節窗口的資料算（{rows}；南下 {fx(s[fk], 2)}、北上 {fx(n[fk], 2)}）："
                    "不是春節的日子這個特徵一律是 0，全部窗口一起算等於在比「是不是春節」。")
    r.p(f"先看哪些事前知道的特徵跟塞車程度有關。{fref('eda_05_correlation')} (a) 是各特徵和塞車程度 y＝ln(行車時間÷不塞時間) 的 "
        "Spearman 等級相關係數：每一筆是連假前後窗口內、白天 6～21 時出發的一個整點，南下與北上分開算（兩個方向在連假裡的塞法相反）。"
        + cny_note
        + f"這張圖的三個小圖都只用 {until[:4]} 年底以前（測試期之前）的資料，因為「8 條路線共用一個模型、方向要當成特徵」"
        "這些設計是根據它決定的。幾個重點：")
    eta = EDA.get("eta2") or {}
    ek = sorted({k for d in eta.values() for k in d}, key=lambda k: not k.startswith("連假第幾天"))
    ev = [v for d in eta.values() for v in d.values()]
    erho = [abs(sp[dr][k]) for dr in eta for k in eta[dr] if k in sp.get(dr, {})]
    amax = max(abs(v) for d in (s, n) for v in d.values())
    if ev and erho:
        weak = (f"**相關係數的絕對值都不大**（最大 {fx(amax, 2)}），但 Spearman 只量「一路變大或變小」的關係；"
                "連假位置這類特徵是先升後降，Spearman 會低估。改看分組平均（相關比 η²，分組平均能解釋的變異比例），"
                + "".join(f"「{k.split('（')[0]}」" for k in ek)
                + f"單獨能解釋 {ri(min(ev) * 100)}%～{ri(max(ev) * 100)}% 的變異（開根號回到相關係數的尺度是 "
                f"{fx(math.sqrt(min(ev)), 2)}～{fx(math.sqrt(max(ev)), 2)}，Spearman 相關的絕對值只有 "
                f"{fx(min(erho), 2)}～{fx(max(erho), 2)}）" + ("，但都不到兩成" if max(ev) < 0.2 else "")
                + "：塞不塞仍是「哪一個連假 × 第幾天 × 哪個方向 × 幾點」共同決定的。")
    else:
        weak = (f"所有相關係數的絕對值都不大（最大 {fx(amax, 2)}）："
                "塞不塞是「哪一個連假 × 第幾天 × 哪個方向 × 幾點」共同決定的。")
    r.bullets([
        f"**四個月前的平常塞車水準**的相關最高（南下 {fm(s.get('四個月前的平常塞車水準'), 2)}、北上 {fm(n.get('四個月前的平常塞車水準'), 2)}），"
        f"但這是同方向 {nc} 條路線合在一起算的，大半來自路線之間的差別：平常比較塞的路線，連假也比較塞。"
        + (f"同一條路線裡各自算，只有 {round(min(wr), 2) + 0.0:.2f}～{round(max(wr), 2) + 0.0:.2f}。" if wr else "")
        + "所以這一列主要是在分「哪條路線」；同一條路的平常水準高一點或低一點，和連假塞不塞的關係很弱。",
        f"**連假首日**對南下是正相關（{fm(s.get('連假首日'), 2)}），對北上是負相關（{fm(n.get('連假首日'), 2)}）；"
        f"**收假日**正好相反（南下 {fm(s.get('收假日'), 2)}、北上 {fm(n.get('收假日'), 2)}）。同一個特徵在兩個方向的作用相反，"
        "代表特徵之間有**交互作用**，單純把各特徵相加的線性模型會抓不到。",
        weak,
    ])
    cc = EDA.get("corridor_corr", {})
    if cc:
        g = corr_groups()
        r.p(f"{fref('eda_05_correlation')} (b) 是路線之間每天白天平均塞車程度的相關：國 1、國 3 同方向的路線高度相關"
            f"（{g['same13'][0]:.2f}～{g['same13'][1]:.2f}，例如國 1 與國 3 南下到台中 {fm(cc['N1_TPE_TXG']['N3_TPE_TXG'], 2)}；"
            f"國 1 台中段是高雄段的前段，兩者的 {fm(cc['N1_TPE_TXG']['N1_TPE_KHH'], 2)} 有一部分來自同一段路）；"
            f"國 5 和同方向的國 1、國 3 只有中度相關（{g['n5same'][0]:.2f}～{g['n5same'][1]:.2f}）；"
            f"反方向的路線之間是 {g['opp'][0]:.2f}～{g['opp'][1]:.2f}"
            + ("，都比國 1、國 3 同方向之間低" if g["opp"][1] < g["same13"][0] else "")
            + f"（國 1 南下與國 5 北上 {fm(cc['N1_TPE_TXG']['N5_ILA_TPE'], 2)}）。所以 8 條路線可以共用一個模型、"
            "互相借資料，但方向一定要當成特徵。")
    r.p(f"{fref('eda_05_correlation')} (c) 是{TN['N1_TPE_TXG']}塞車程度（行車時間÷不塞時間，取對數）的逐時自我相關（ACF）："
        f"前一小時 {fm(acf.get('1'), 2)}、前一天同一時刻 {fm(acf.get('24'), 2)}、前一週同一時刻 {fm(acf.get('168'), 2)}"
        f"（用到 {until[:4]} 年底為止的每一個整點算，不只連假窗口）。短期自我相關很高，但本題要在{AHEAD}預測，"
        "「前一小時的實際值」拿不到，所以模型不能用這類落後值（lag）特徵——這是本題和一般「預測下一小時車況」最大的不同。")
    r.fig("eda_05_correlation", "(a) 特徵與塞車程度的 Spearman 相關；(b) 路線之間的相關；(c) 自我相關")
    X.corr(r)
    r.h("2.5 特徵縮放", 2)
    sc = EDA.get("scaling", {})
    km = sc.get("kmeans_k8", {})
    knn = sc.get("knn_mae", {})
    r.p("特徵的單位差很多：「離下一個連假幾天」以天計、可以到幾十，「是不是放假日」只有 0 或 1，「時段」用 sin／cos 介於 −1～1。"
        f"對於用距離運作的方法（KNN、k-means），沒有縮放的話距離幾乎只由單位大的特徵決定。我們用兩個實驗說明（{fref('eda_06_scaling')}）：")
    r.bullets([
        f"**KNN**（第 5.3 節）：三種縮放各自調到最好的設定（K、權重、用哪些日子），不縮放的驗證期 MAE {fm(knn.get('不縮放'), 2)} 分，最小最大縮放 {fm(knn.get('最小最大縮放'), 2)} 分，"
        f"標準化（z 分數）{fm(knn.get('標準化（z 分數）'), 2)} 分。標準化最好；最小最大縮放反而沒有比較好，原因沒有另外驗證。"
        "兩種縮放只差在每一欄除以全距還是標準差：少見的 0／1 標記（補班日、單日假）在標準化下份量相對大很多；"
        f"連假間隔已截在 {knn_gap_cap()} 天，兩種縮放下份量差不多。" + knn_scope_text(),
        f"**k-means**（第 5.4 節）：拿每條路線每天的 24 小時行車時間曲線分 8 群。這個實驗是決定目標值尺度的依據之一，"
        f"所以只用 {until[:4]} 年底以前（測試期之前）的資料。直接用分鐘的話，分群主要在分「哪條路線」："
        f"和路線的調整蘭德指數（ARI，1＝完全一致、0＝和亂分一樣）是 {fm(km.get('原始分鐘', {}).get('ari_corridor'), 2)}，"
        f"每一群平均有 {km.get('原始分鐘', {}).get('corridor_purity', 0) * 100:.0f}% 的天來自同一條路線，"
        f"和「日子類型×方向」的 ARI 卻只有 {fm(km.get('原始分鐘', {}).get('ari_daytype_direction'), 2)}。"
        f"最長的{TN[max(CORR, key=lambda c: CORR[c]['ff'])]}不塞時就要 {ri(max(c['ff'] for c in CORR.values()))} 分、"
        f"最短的{TN[min(CORR, key=lambda c: CORR[c]['ff'])]}只要 {ri(min(c['ff'] for c in CORR.values()))} 分，"
        "長度差異蓋過了塞車型態。改用 ln(行車時間÷不塞時間) 或各路線各自標準化之後，和路線的 ARI 降到 "
        f"{fm(km.get('ln(行車時間÷ff)', {}).get('ari_corridor'), 2)}、{fm(km.get('各路線標準化', {}).get('ari_corridor'), 2)}，"
        "群不再被路線長短主導；不過和「日子類型×方向」的 ARI 仍然"
        + (lambda a, b: f"都只有 {a}" if a == b else f"只有 {a}、{b}")(        # 兩個顯示出來一樣就不要寫兩次
            fm(km.get('ln(行車時間÷ff)', {}).get('ari_daytype_direction'), 2), fm(km.get('各路線標準化', {}).get('ari_daytype_direction'), 2))
        + "——分出來的群是「塞的程度和時段」相近的日子，和日曆上的日子類型對不太起來。",
    ])
    r.p("因此全部模型的目標值都用 y＝ln(行車時間÷不塞時間)（無單位、不同長度的路線可以放在同一個尺度）；"
        "k-means 直接拿這個 y 的 24 小時曲線分群（24 個小時是同一個單位，不再另外縮放）；"
        "KNN 的特徵、分時段 Ridge 迴歸的特徵（不然懲罰會偏向單位大的特徵，5.2 節）、k-means 後面分類器的特徵與類神經網路的輸入，"
        "先用訓練期的平均與標準差標準化。")
    r.fig("eda_06_scaling", "特徵縮放的影響：(a) KNN 的驗證期誤差；(b) k-means 分群和路線的重疊程度")
    X.scaling(r)


def dropped_days_text():
    """3.4 節筆數漏斗裡「有行車時間、但不用」的那些列落在哪些日子。usable 排除的是特殊日（2.2 節）和全線車流異常低的日子（表 3）；
    先確認後者全在前者裡、天數和 numbers.json 一致，才寫成「那 27 個…日（14 天都在這 27 天裡）」，否則不寫天數。"""
    mt = bt.table()
    lt = set(mt.filter(pl.col("low_traffic"))["date"].unique().to_list())
    sp = set(mt.filter(pl.col("special_kind").is_not_null())["date"].unique().to_list())
    n_sp = C.get("special_days_in_data")
    if lt <= sp and len(sp) == n_sp and len(lt) == T["low_traffic_days"]:
        return (f"落在 2.2 節那 {n_sp} 個颱風、豪雨停班停課日"
                f"（{tref('quality')} 全線車流異常低的 {len(lt)} 天都在這 {n_sp} 天裡）")
    return f"落在 2.2 節的颱風、豪雨停班停課日或{tref('quality')} 全線車流異常低的日子"


def sec_clean(r):
    r.h("三、資料整理", 1)
    r.h("3.1 下載與彙整", 2)
    r.p(f"每天的 M06A 壓縮檔解開後約有 {ETL['trips_per_day_median'] / 1e4:.0f} 萬行（一行一筆旅次）。程式逐日下載、解析，彙整成三張表後刪掉原始檔："
        f"(1) 相鄰門架之間的路段行車時間（每 15 分鐘的車數與中位數）、(2) 每個門架每 15 分鐘的通過量、"
        f"(3) 檢查用的直達旅次（從路線起點門架開到終點門架的車）。{ETL['days_files']:,} 天彙整後共 "
        f"{ETL['bytes_parquet'] / 1e9:.1f} GB（parquet 格式）。")
    X.agg_steps(r)
    r.h("3.2 資料品質問題與處理", 2)
    r.table(["問題", "怎麼發現", "怎麼處理"], [
        ["門架代碼改編（例：五股北向 2021 年是 01F0339N，之後改成 01F0340N）",
         "每條路線每天的小客車數，找突然變 0 或掉一半的日期", "同一個位置的新舊代碼設成別名"],
        ["跨日檔重複：每天的檔案延伸到隔天 06:00，凌晨的資料在相鄰兩天的檔案都有",
         "同一個 15 分鐘格出現兩次", "用車數加權合併，日期一律看實際通過時間，不看檔名"],
        ["來源端缺資料（例：2024-01-16 13～14 時）", "全網每小時通過量接近 0",
         f"接力法遇到車數不到平常 {D['collapse_ratio'] * 100:.0f}% 的路段時判為「車流中斷」，給缺值"],
        ["門架遷移、新增的過渡期，旅次被切成兩段（例：2022-01-22～24）", "路段配對消失", "接力法判為「斷鏈」，給缺值"],
        [f"全線車流異常低的日子（{T['low_traffic_days']} 天；用來核對 2.2 節的颱風、豪雨停班停課名單）", f"全門架日車流低於平常同星期的 {D['low_ratio'] * 100:.0f}%",
         "不當訓練資料、不評分，也不拿來算「平常水準」"],
        [f"疫情三級警戒（2021-06-22～07-26，{T['covid_l3_days']} 天）", "車流明顯比往年同期少", "不拿來算「平常水準」"],
    ], "資料品質問題與處理方式", widths=[5.6, 5.2, 5.4], size=9, key="quality")
    X.quality(r)
    r.h("3.3 預測目標：為什麼用「路段接力法」", 2)
    r.p("最直覺的目標是「從起點門架開到終點門架的車，行車時間的中位數」。實際算過之後發現三個問題：")
    r.numbered([
        f"**樣本太少**：五股→高雄白天每小時真的走完全程的小客車，中位數只有 {CORR['N1_TPE_KHH']['direct_n_day_median']:.0f} 台，"
        "中位數的抽樣誤差有十幾分鐘。",
        "**混進休息時間**：走完全程的車有一部分會進服務區休息，中位數反映的是「開車＋休息」，不是塞不塞。",
        "**倖存者偏誤**：門架遷移或資料中斷時旅次會被切斷，開得快、趕在中斷前到終點的車留下來，中位數偏低。",
    ])
    r.p("改用交通工程上的**路段接力法（trajectory method）**：相鄰兩個門架之間的車多得多——沿途車最少的那一段，"
        f"白天每 15 分鐘的中位數也有 {min(c['nmin_day_median'] for c in T['corridors']):.0f}～{max(c['nmin_day_median'] for c in T['corridors']):.0f} 台，"
        "它們的行車時間中位數非常穩定。一台在 t 時刻通過起點的虛擬車，第一段用 t 那一格的時間；到下一個門架已經是 t＋Δ，"
        "第二段就用 t＋Δ 那一格的時間，一段一段接到終點。這樣得到的是「不停車、照當時車流走」的行車時間，"
        "每 15 分鐘一個值，再把同一小時的 4 個值平均成該小時出發的目標值。")
    rv = EDA.get("relay_validation", {})
    if rv:
        rs = [v["r_p25"] for v in rv.values()]
        n5 = [v for k, v in rv.items() if k.startswith("N5_")]
        closer = all(abs(v["p25_minus_relay"]) < abs(v["p50_minus_relay"]) for k, v in rv.items() if not k.startswith("N5_"))
        gap5 = max(abs(v["p50_minus_relay"] - v["p25_minus_relay"]) for v in n5) if n5 else None
        thr = relay_thresholds()
        r.p(f"驗證：跟實際走完全程的車相比（{tref('relay')}；{fref('eda_02_relay_vs_direct')} 是 2024 春節初一{TN['N1_TPE_TXG']}逐小時的例子），"
            f"接力法的值和它們的第 25 百分位逐小時相關係數介於 {fx(min(rs), 2)}～{fx(max(rs), 2)}"
            + ("；國 1、國 3 的接力法數值比較接近第 25 百分位，中位數會因為進服務區休息的車而偏高" if closer else "")
            + ("；國 5 路程短，第 25 百分位和中位數" + (f"最多只差 {gap5:.1f} 分鐘" if gap5 >= 0.05 else "幾乎沒有差別")
               if gap5 is not None and gap5 < 1 else "")
            + "。" + relay_gap_text(rv, thr)
            + "接力法遇到資料不能用的情況一律給缺值並記錄原因：斷鏈、車流中斷（車數不到平常兩成，例如夜間施工封閉）、樣本不足。")
        r.table(["路線", "可比的小時", "直達車門檻（台／小時）", "相關係數（第 25 百分位）", "第 25 百分位 − 接力法（分）", "中位數 − 接力法（分）"],
                [[CN[k], f"{v['hours']:,}", f"≥ {thr[k][0]}" if thr else "—", fx(v['r_p25'], 2),
                  sfx(v['p25_minus_relay'], 1), sfx(v['p50_minus_relay'], 1)] for k, v in rv.items()],
                "接力法與實際走完全程的直達車（全期裡直達車達到門檻的整點；差值是各小時「直達車 − 接力法」的中位數）",
                widths=[3.6, 2.2, 2.4, 2.6, 2.8, 2.6], size=9, align_right=(1, 2, 3, 4, 5), key="relay")
    r.fig("eda_02_relay_vs_direct", f"路段接力法與直達旅次的比較（2024 春節初一，{TN['N1_TPE_TXG']}）")
    if EXT:
        nb, sb = EXT["north"]["by_day"], EXT["south"]["by_day"]
        pt = n5_pre_test()
        r.p(f"**國 5 北上的起點延伸到羅東**：連假北上的回堵常越過頭城往宜蘭、羅東延伸。羅東到頭城這 {EXT['north']['km']} 公里，"
            f"深夜只要 {ri(EXT['north']['night_median'])} 分鐘、上班日白天平均 {nb['上班日']['day_mean']:.1f} 分鐘，"
            f"但其他連假（不含春節）的收假日白天平均 {nb['其他連假收假日']['day_mean']:.1f} 分鐘（最長 {ri(nb['其他連假收假日']['max_15m'])} 分鐘）、"
            f"春節中間幾天平均 {nb['春節中間']['day_mean']:.1f} 分鐘（春節收假日只有 {nb['春節收假日']['day_mean']:.1f} 分鐘，回程多半在中間幾天）。"
            + (f"以上用到 {D['last_day']} 的全期資料；只用 {until_text(pt[0])}以前、測試期之前的資料，"
               f"上班日 {fx(pt[1]['上班日']['day_mean'], 1)}、其他連假收假日 {fx(pt[1]['其他連假收假日']['day_mean'], 1)}、"
               f"春節中間 {fx(pt[1]['春節中間']['day_mean'], 1)} 分，結論相同。" if pt else "")
            + "起點設在頭城的話，量到的只是隊伍的後半段。"
            "接力法不需要真的有車走完全程，所以把國 5 北上的起點往南移到羅東—宜蘭（南）之間的 05F0438N。"
            + (f"{tref('relay')} 的國 5 北上那一列比的是延伸前的頭城→南港（直達車從頭城的門架起算），"
               f"延伸的這 {EXT['north']['km']} 公里沒有和直達車比過。" if rv else "")
            + f"南下同一段不管哪種日子，白天平均都在 {min(v['day_mean'] for v in sb.values()):.1f}～{max(v['day_mean'] for v in sb.values()):.1f} 分鐘，"
            "不會塞，所以終點維持頭城。")
    X.relay(r)
    r.h("3.4 模型資料表與特徵", 2)
    n_blank = T["model_table_rows"] - T["forecast_rows"] - T["rows_with_target"]   # 接力法給缺值的列
    r.p(f"整理後的模型資料表每列是一個「路線 × 日期 × 出發小時」，共 {T['model_table_rows']:,} 列："
        f"扣掉 2027 春節要預測的 {T['forecast_rows']:,} 列（{T['forecast_rows'] // (8 * 24)} 天 × 8 條路線 × 24 小時）"
        f"和接力法給缺值（斷鏈、車流中斷、樣本不足）的 {n_blank:,} 列，有行車時間的是 {T['rows_with_target']:,} 列；"
        f"再扣掉{dropped_days_text()}的 {T['rows_with_target'] - T['usable_rows']:,} 列，"
        f"可用來訓練與評分的有 {T['usable_rows']:,} 列（連假窗口內 {T['window_usable_rows']:,} 列）。"
        f"所有特徵都是「{AHEAD}就知道」的：")
    r.table(["類別", "特徵", "說明"], [
        ["日曆", "星期幾（sin／cos 與週一、週五、週六、週日旗標）、是否放假、補班、勞工放假日、平日的單日國定假日與它的前後一天、"
         "一年中的第幾天（sin／cos）", "平常的週期"],
        ["連假位置", "在不在連假、連假前幾天、收假後幾天、第一天、最後一天、連假長度、在連假中的相對位置、是不是清明連假", "連假的結構"],
        ["春節對齊", "是否春節、距初一幾天（小年夜、除夕、初一…）、初一是連假第幾天", "春節依農曆排，星期幾每年不同"],
        ["位置鍵 pos_key", "春節用距初一幾天，其他連假用「長度×第幾天」（例：L4d2）；最後一天另成「收假最後一天」一組"
         f"（一般連假不分長度，春節另一組、不分初幾）；連假前 1～{REF_PAD} 天、收假後 1～{REF_PAD} 天按離連假幾天各成一組"
         "（一般連假不分長度，春節另外分）", "查表法與部分模型使用"],
        ["鄰近連假", "離下一個／上一個連假幾天、它們多長", "連假之間會互相影響"],
        ["時段", "出發小時（sin／cos，兩種週期）", "一天內的變化"],
        ["路況水準", "四個月前「普通日白天」的塞車水準 ref_mid、平常同星期類別同時段的水準 y_ref", "車流成長、施工"],
        ["路線", "8 條路線的 one-hot（LightGBM 用路線類別；每條路線本身就分南下北上）", "共用一個模型"],
    ], "模型的輸入特徵（全部是事前知道的）", widths=[2.6, 9.0, 4.6], size=9, key="feats")
    r.p(f"表中的「普通日」是上班日或一般週末（不含補班日），不在任何連假與前後 {REF_PAD} 天內，也不是颱風、豪雨停班停課日、"
        "勞動節（勞工放假日）、平日的單日國定假日與它的前後一天、疫情三級警戒期間或全線車流異常低的日子。"
        f"ref_mid＝目標日前 {S6.REF_FROM}～{S6.REF_TO} 天（連假窗口裡的日子再截在訓練截止日）普通日 6～21 時行車時間的中位數÷不塞時間，"
        "模型用它的對數；y_ref＝同一段期間、同星期類別（週一、週二～四、週五、週六、週日 5 類）、同小時的普通日行車時間中位數"
        "÷不塞時間，取對數；5.1 節的 B0 直接拿這個中位數當預測。")
    r.p(f"刻意**不用**的資訊：當天或前幾小時的實際車況（{GAP_MON} 個月前拿不到）、天氣與颱風（無法提前 {GAP_MON} 個月預測）、"
        "事故、當天的 k-means 型態（需要看到當天的實際曲線才知道）。這些如果放進去，回測的成績會很好看，但實際上無法使用，"
        "屬於資料洩漏（data leakage）。")
    X.features(r)


def sec_eda(r):
    r.h("四、探索性分析", 1)
    r.h("4.1 春節每一天、每個出發時刻的塞車程度", 2)
    pk = EDA.get("cny_peak_cell", {})
    r.p(f"{fref('eda_03_cny_heatmap')} 是 2022～2026 年五個春節的平均：橫軸是出發時刻，縱軸是「距初一幾天」，"
        "顏色是行車時間÷不塞時間（1＝完全不塞，2＝要開兩倍久）。")
    if pk:
        s1, n1, n5 = pk["N1_TPE_TXG"], pk["N1_TXG_TPE"], pk["N5_ILA_TPE"]
        dm = s1["day_max"]
        pre = max(v for k, v in dm.items() if k.startswith("除夕前") or k == "小年夜")
        after = ("初一", "初二", "初三", "初四", "初五", "初六", "初七", "初八")
        worst = max(pk, key=lambda c: pk[c]["ratio"])
        n5_min = min(n5["day_max"][d] for d in after if d in n5["day_max"])

        def near_top(x, frac=0.9):          # 白天最塞的值在全春節最大值九成以內的日子
            top = max(x["day_max"].values())
            return [d for d, v in x["day_max"].items() if v >= frac * top]
        r.bullets([
            f"**南下**：除夕前幾天就有車潮（{TN['N1_TPE_TXG']}白天最塞 {pre:.1f} 倍），除夕當天"
            + ("反而只有" if dm["除夕"] < pre else "是") + f" {dm['除夕']:.1f} 倍；"
            f"最塞的是初一下午（{s1['hour']} 時出發 {s1['ratio']:.1f} 倍），初二、初三白天也接近（{dm['初二']:.1f}、{dm['初三']:.1f} 倍）。"
            "春節的南下車流不只是返鄉，可能還有初一出遊、初二回娘家的車。",
            f"**北上**：{TN['N1_TXG_TPE']}最塞的是{'、'.join(near_top(n1))}，尖峰在{n1['day']} {n1['hour']} 時出發（{n1['ratio']:.1f} 倍）。"
            + (f"8 條路線裡國 5 北上最嚴重：{n5['day']} {n5['hour']} 時 {n5['ratio']:.1f} 倍" if worst == "N5_ILA_TPE"
               else f"8 條路線裡最嚴重的是{TN.get(worst, worst)}（{pk[worst]['day']} {pk[worst]['hour']} 時 {pk[worst]['ratio']:.1f} 倍）；"
                    f"國 5 北上尖峰是 {n5['day']} {n5['hour']} 時 {n5['ratio']:.1f} 倍")
            + (f"，而且初一到初八每天白天最塞時都至少 {int(n5_min * 10) / 10:.1f} 倍。" if n5_min >= CONGEST_RATIO else "。"),
            f"**半夜也會塞**：{TN['N1_TXG_TPE']}在{n1['night_max']['day']} {n1['night_max']['hour']} 時出發平均也有 "
            f"{n1['night_max']['ratio']:.1f} 倍"
            + (f"（{TN['N5_ILA_TPE']}{n5['night_max']['day']} {n5['night_max']['hour']} 時 {n5['night_max']['ratio']:.1f} 倍）"
               if n5.get("night_max") else "")
            + "。可能是前一晚的車潮排到凌晨，也可能是刻意半夜出發的人變多；這裡沒有分開看。",
        ])
    X.cny_peaks(r)
    r.fig_wide("eda_03_cny_heatmap", "春節每天每個出發時刻的平均塞車程度（2022～2026 年平均，圈起來的是最塞的格子）")
    gm = EDA.get("gantry_map", {})
    r.h("4.2 塞車怎麼沿著路段移動", 2)
    if gm:
        r.p(f"{fref('eda_04_gantry_map')} 是 {gm['date']}（2024 春節初四）國 1 北上沿線 {gm['links']} 個路段的平均車速，"
            "橫軸是時刻、縱軸是里程（車往上開）。塞車不是整條路一起慢：上午先在台中、新竹附近變慢，接著苗栗、新竹到湖口一帶"
            f"連成好幾段長距離的低速區，一直持續到午夜；最嚴重時（{gm['slow_peak_time']}）有 {gm['slow_share_max'] * 100:.0f}% 的路段"
            f"平均時速低於 {gm.get('slow_kmh', 40)} 公里。這也說明為什麼行車時間要用「接力」的方式算："
            "一台車開到下一段時，那一段的塞車狀況已經變了。")
    r.fig("eda_04_gantry_map", "門架塞車地圖：2024 春節初四國 1 北上各路段的平均車速")


# ---------------------------------------------------------------- 模型
def score_line(m):
    if m not in SV:
        return "（成績待補）"
    v, t = SV[m], ST.get(m)
    s = f"驗證期 MAE {v['mae']:.2f} 分（白天 {v['mae_day']:.2f}）"
    if t:
        s += f"，測試期 {t['mae']:.2f} 分（白天 {t['mae_day']:.2f}，偏差 {t['bias']:+.2f}）"
    if m != REF and t and REF in ST:
        s += f"，{diff_text(m)}"
    return s + "。"


def worse_both(m, ref):
    """m 在驗證期與測試期都比 ref 差（沒有測試期時只看驗證期）。"""
    if m not in SV or ref not in SV:
        return False
    return SV[m]["mae"] > SV[ref]["mae"] and (m not in ST or ref not in ST or ST[m]["mae"] > ST[ref]["mae"])


def learned_rank_from_bottom(m):
    """m 在學習型模型（M1a～M6）裡，依測試期（沒有就驗證期）MAE 由差到好排第幾。"""
    S = ST if m in ST else SV
    ms = [x for x in S if x.startswith("M")]
    return sorted(ms, key=lambda x: -S[x]["mae"]).index(m) + 1 if m in ms else 99


WD_ZH = "一二三四五六日"


def knn_cal_counts():
    """5.3、5.4 節：KNN 與 k-means 的分類器用幾個日曆特徵（m2_knn.KNN_COLS 扣掉 ref_mid_log），全部日曆特徵又有幾個。
    拿掉哪幾個是文字寫的，所以先核對：KNN_COLS 改了，這裡就停下來，免得文字和程式對不上。"""
    import m2_knn
    kc = m2_knn.KNN_COLS
    assert "ref_mid_log" in kc and set(kc) <= set(ft.DAY_COLS)
    assert {c for c in ft.DAY_COLS if c not in kc} == {"is_mon", "is_fri", "is_sat", "is_sun", "fest_day_c", "next_len_c", "prev_len_c"}, \
        "KNN 的特徵改了：5.3 節「拿掉週一、週五…」那句要跟著改"
    return len(kc) - 1, sum(c != "ref_mid_log" for c in ft.DAY_COLS)


@lru_cache(maxsize=None)
def knn_example():
    """5.3 節的例子：選定的 KNN（params/M2_knn.json 的 best）在 2027 那一折替除夕找到的鄰居。
    照 m2_knn.py forecast 的做法在記憶體裡重建（同一份訓練資料、同一組設定），不寫任何檔。這一折的訓練資料到 train_end
    （資料最後一天），包含測試期的連假（預測 2027 本來就可以用），所以鄰居裡會有測試期的日子（目前是 2025、2026 春節）；
    不算任何測試期成績。"""
    import m2_knn
    b = (P.get("M2_knn") or {}).get("best") or {}
    fo = [f for f in bt.folds("forecast") if f["holiday"].endswith("春節")]
    if not b or not fo:
        return None
    train, test = bt.fold_data(fo[0])
    m = m2_knn.KNN(b["k"], b["scaling"], b["weights"], b["scope"])
    m.fit(train)
    days, nb = m.neighbors(test.filter(pl.col("festival_offset") == -1))
    if not nb:
        return None
    cal = bt.table().select("date", "weekday", "holiday_day", "hol_ref", "festival_offset").unique("date")
    info = {x["date"]: x for x in cal.iter_rows(named=True)}
    lists = [[m.days["date"][int(j)] for j in ni] for _, ni, _ in nb]      # 每條路線的鄰居，由近到遠
    alln = {d for lst in lists for d in lst}
    eves = sorted(set(train.filter((pl.col("festival_offset") == -1) & pl.col("hol_ref").str.ends_with("春節"))["date"].to_list()))
    return {"fold": fo[0]["holiday"], "q": info[days["date"][0]], "k": len(lists[0]), "n": len(lists),
            "first": sorted({lst[0] for lst in lists}), "nbrs": [info[d] for d in sorted(alln)],
            "missing_eves": [info[d] for d in eves if d not in alln]}


def knn_example_text():
    """例子的句子：各路線最近的鄰居都是同一天、而且全部鄰居都在往年春節同一段時，才說得這麼具體。"""
    gen = "例如 2027 春節的除夕，會在訓練期的日子裡找這些特徵最接近的幾天。"
    try:
        e = knn_example()
    except Exception as ex:          # 例子只是附帶說明，算不出來就用一般的說法
        print(f"5.3 節 KNN 的例子算不出來（{ex}），改用一般說法")
        return gen
    if not e or len(e["first"]) != 1 or not all((x["hol_ref"] or "").endswith("春節") and x["festival_offset"] is not None
                                                for x in e["nbrs"]):
        return gen

    q, f0 = e["q"], e["first"][0]
    fi = next(x for x in e["nbrs"] if x["date"] == f0)
    if any(x["holiday_day"] is None for x in (q, fi, *e["missing_eves"])):   # 不在連假裡的日子沒有「連假第幾天」
        return gen

    def day(x):
        return f"週{WD_ZH[x['weekday'] - 1]}、連假第 {x['holiday_day']} 天"
    ys = sorted({x["date"].year for x in e["nbrs"]})
    names = [offset_label(o) for o in sorted({x["festival_offset"] for x in e["nbrs"]})]
    s = (f"例如 {hn(e['fold'])}的除夕（{day(q)}），{e['n']} 條路線最近的鄰居都是 {f0.year} 年的{offset_label(fi['festival_offset'])}"
         + (f"（同樣是{day(fi)}）" if day(fi) == day(q) else f"（{day(fi)}）")
         + f"；每條路線的 {e['k']} 個鄰居全是 {ys[0]}～{ys[-1]} 年春節的"
         + ("、".join(names[:-1]) + "或" + names[-1] if len(names) > 1 else names[0]))
    mi = e["missing_eves"]
    if len(mi) == 1:
        s += f"，{mi[0]['date'].year} 年的除夕（{day(mi[0])}）反而不在其中"
    elif mi:
        s += f"，{'、'.join(str(x['date'].year) for x in mi)} 年的除夕反而不在其中"
    return s + "。"


def sec_models(r):
    r.h("五、模型", 1)
    r.p("所有模型用同一套回測框架、同一個目標 y＝ln(行車時間÷不塞時間)、同一套評分（換回分鐘）。"
        "每個模型都只需要兩個動作：用訓練資料 fit、對要預測的連假 predict。由簡到難分成四階：")
    r.bullets([
        "**基準**（不用學）：照平常星期幾、查歷史表。後面每個模型都要先贏過它們才算有用。",
        "**課本方法**：複迴歸、KNN、k-means。",
        "**樹模型與深度學習**：LightGBM、LSTM。",
        "**混合專家（Mixture of Experts, MoE）**：1991 年 Jacobs、Jordan、Nowlan、Hinton 提出，"
        "近年 Mixtral、DeepSeek 等大型語言模型也採用同樣的架構。",
    ])
    # B0、B1
    r.h("5.1 基準：照平常星期幾、查歷史表", 2)
    r.p(f"**B0 照平常星期幾**：完全不管連假，用目標日前 {S6.REF_FROM}～{S6.REF_TO} 天（連假窗口裡的日子再截在訓練截止日）、同路線、同星期類別、同小時的普通日中位數。"
        f"代表「不知道要放假」的人會怎麼估。{score_line('B0_weekday')}")
    r.p("**B1 查歷史表**：訓練期所有連假裡，同路線、同「位置」、同出發小時的 y 取中位數。關鍵在「位置」怎麼定，比較三個版本：")
    r.bullets([
        f"**連假第幾天**：最直覺的定義。春節也只看第幾天。{score_line('B1_lookup_naive')}",
        f"**農曆對齊**：春節改用「距初一幾天」（小年夜、除夕、初一…），因為春節的長度每年不同（7～10 天），"
        f"「第 2 天」有時是除夕、有時是初一；其他連假用「長度×第幾天」；每個連假的最後一天另外對齊成「收假最後一天」"
        f"（一般連假不分長度共用一組，春節自成一組、不分初幾）。查不到同位置的退回較粗的鍵，最後退回 B0。{score_line('B1_lookup')}",
        f"**＋水準校正**：先把每個歷史連假的 y 扣掉當時的「平常塞車水準」（ref_mid），查表後再加回目標連假的水準，"
        f"消除逐年車流成長與施工的影響。{score_line('B1_lookup_norm')}",
    ])
    if all(m in SV for m in ("B1_lookup_naive", "B1_lookup", "B1_lookup_norm")):
        r.p(f"農曆對齊讓驗證期誤差從 {SV['B1_lookup_naive']['mae']:.2f} 降到 {SV['B1_lookup']['mae']:.2f} 分，"
            f"水準校正再降到 {SV['B1_lookup_norm']['mae']:.2f} 分。**查表＋水準校正**是後面所有模型的比較基準："
            "它沒有任何參數要學，卻已經抓住了「哪個位置、幾點塞」的大形狀。"
            f"後面幾節逐連假和它比較時（同一個連假的 MAE 相減），平均差的 95% 信賴區間在測試期（{len(T['folds']['test'])} 個連假）"
            f"用以連假為單位重抽樣（bootstrap）估計；驗證期只有 {len(T['folds']['valid'])} 個連假，改用 t 區間（理由見 6.2 節）。")
    X.lookup(r)
    # M1
    r.h("5.2 複迴歸（M1）", 2)
    b = (P.get("M1b_ridge") or {}).get("best", {})
    r.p(f"**M1a 主效應複迴歸**（課本的第一個做法）：一條方程式 y＝路線＋時段＋各日曆特徵＋四個月前的平常塞車水準 ref_mid（取對數），全部相加，用最小平方法估係數。"
        f"{score_line('M1a_ols_main')}"
        + ("它比只看星期幾的 B0 還差，" if worse_both("M1a_ols_main", "B0_weekday") else "它的誤差明顯比查表大，")
        + "原因是它假設「連假首日」對每條路線、每個時段的影響都一樣——"
        "但首日是南下塞、北上幾乎不塞，而且只有白天塞、晚上不塞。主效應模型只能給一個平均的係數，兩邊都估錯。")
    r.p(f"**M1b 分時段 Ridge 迴歸**：每條路線 × 每個出發小時各自一條迴歸（8×24＝192 條），特徵是日曆特徵＋四個月前的平常塞車水準 ref_mid（取對數）＋位置鍵的虛擬變數＋"
        f"平常同時段的水準 y_ref，等於讓「連假首日」「初一」…對每條路線、每個時段都有自己的係數（把交互作用拆開）。"
        f"每條迴歸只有幾百筆資料，係數很容易過度配適，所以用 Ridge（L2 正則化）把係數往 0 收縮；特徵先標準化，"
        f"不然懲罰會偏向單位大的特徵。在驗證期選出懲罰強度 alpha＝{b.get('alpha', '—')}、"
        f"訓練範圍＝{'只用連假窗口' if b.get('scope') == 'win' else '全部日子'}。{score_line('M1b_ridge')}")
    X.ols(r)
    # M2
    r.h("5.3 KNN（M2）", 2)
    b = (P.get("M2_knn") or {}).get("best", {})
    n_knn, n_cal = knn_cal_counts()
    r.p(f"**做法**：把每一天（每條路線分開）用 {n_knn} 個日曆特徵加上四個月前「普通日白天」的塞車水準（ref_mid，取對數）描述成一個點，"
        "在訓練期找最像的 K 天，把它們的 24 小時曲線取加權平均（越近權重越大）當作預測。"
        f"這 {n_knn} 個是{tref('feats')} 的日曆、連假位置、春節對齊、鄰近連假四類共 {n_cal} 個特徵拿掉週一、週五、週六、週日 4 個旗標"
        "（星期幾仍用 sin／cos 表示）、初一是連假第幾天，以及前後兩段假期的長度。" + knn_example_text()
        + "這是「類比預報」（analog forecasting）的想法：歷史上最像的情況會怎樣，這次大概也會怎樣。")
    r.p(f"**超參數**（驗證期選）：特徵縮放＝{ {'standard': '標準化', 'minmax': '最小最大縮放', 'none': '不縮放'}.get(b.get('scaling'), '—') }、"
        f"K＝{b.get('k', '—')}、權重＝{'距離倒數' if b.get('weights') == 'distance' else '平均'}、"
        f"候選日＝{'全部日子' if b.get('scope') == 'all' else '只有連假窗口'}。{score_line('M2_knn')}"
        + ("它比查表差的原因：查表直接拿「同一個位置」的歷史值，KNN 的距離是這些特徵一起算，"
           "最近的鄰居有時是位置不同、但其他特徵很像的日子；K 個鄰居的平均也會把尖峰抹平。"
           if worse_both("M2_knn", REF) else
           "它和查表的差距不大：KNN 找到的最近鄰居多半就是同一個位置的歷史日子，等於另一種形式的查表。"))
    X.knn(r)
    # M3
    r.h("5.4 k-means 分群＋分類（M3）", 2)
    b = (P.get("M3_kmeans") or {}).get("best", {})
    r.p("**想法**：每條路線每一天的 24 小時曲線，其實只有幾種型態——幾乎不塞、早上塞、下午到晚上塞、整天塞……")
    r.numbered([
        "**k-means 分群**（非監督式學習）：把訓練期每（路線, 日期）的 24 小時 y 曲線分成 K 群，每群的平均曲線就是一種「塞車型態」。",
        f"**分類**：用和 KNN 同一組特徵（這 {n_knn} 個日曆特徵加上四個月前的平常塞車水準 ref_mid）與路線訓練多元邏輯斯迴歸，算出「這一天屬於各型態的機率」。南下和北上的塞法相反，可以各訓練一個分類器。",
        "**預測**：Σ 機率 × 該路線那一群的平均曲線（軟分派），或只取機率最高的一群（硬分派）。",
    ])
    cs = sorted({g["C"] for g in (P.get("M3_kmeans") or {}).get("grid", [])})
    cb = b.get("C")
    ctext = (f"分類器的 C＝{cb:g}（C 是正則化強度的倒數；程式裡懲罰 alpha＝1/C＝{1 / cb:g}"
             + (f"，是試過的 C＝{'、'.join(f'{c:g}' for c in cs)} 裡懲罰" + ("最弱的" if cb == cs[-1] else "最強的" if cb == cs[0] else "居中的")
                if len(cs) > 1 and cb in cs else "") + "）") if cb else "分類器的 C＝（待補）"
    r.p(f"**超參數**：K＝{b.get('k', '—')}、分群資料＝{'全部日子' if b.get('scope') == 'all' else '只有連假窗口'}、"
        f"分類器＝{'南下北上各一個' if b.get('by') == 'direction' else '共用一個'}、{ctext}、"
        f"{'軟分派' if b.get('soft') else '硬分派'}。{score_line('M3_kmeans')}"
        + (f"它在學習型方法裡排倒數第 {learned_rank_from_bottom('M3_kmeans')}，" if learned_rank_from_bottom("M3_kmeans") <= 2 else "")
        + "它的限制是型態只有 K 種：每一群的平均曲線是很多天平均出來的，尖峰被抹平；"
        "分類器只看日曆與平常水準，對「這一天是哪一型」常常不確定，"
        + ("軟分派又再把幾種型態平均一次。" if b.get("soft") else "硬分派一猜錯型態，那一整天都錯。")
        + "但它的價值在**解釋**：分出來的型態可以直接看懂（例如「收假北上下午塞」型），"
        "也是後面混合專家的簡化版——群中心＝固定的專家，分類器＝門控。")
    X.kmeans(r)
    for key, title in (("M4_lgbm", "5.5 LightGBM（M4）"), ("M5_lstm", "5.6 LSTM（M5）"), ("M6_moe", "5.7 混合專家 MoE（M6）")):
        r.h(title, 2)
        for para in MODEL_TEXT.get(key, ["（說明待補）"]):
            r.p(para() if callable(para) else para)
        r.p(score_line(key), indent=False)
        if RESULT_TEXT.get("why_" + key):
            r.p(RESULT_TEXT["why_" + key])
        {"M4_lgbm": X.lgbm, "M5_lstm": X.lstm, "M6_moe": X.moe}[key](r)
    if "ENS" in SV:
        r.h("5.8 前三名平均（ENS）", 2)
        mem = "、".join(L(m) for m in E.get("ens_members", []))
        r.p(f"把驗證期 MAE 最好的三個模型（{mem}）的預測在 y（對數）尺度上取平均。成員只用驗證期決定，不調權重。"
            f"不同方法犯的錯不完全一樣，平均起來可以互相抵銷一部分。{score_line('ENS')}")
        X.ens(r)
    sec_hybrid(r)
    X.hybrid(r)


def best_by_holiday(split="valid", skip=("ENS", "HYB")):
    """{連假: (該連假 MAE 最小的單一模型, MAE)}"""
    out = {}
    for x in E.get(f"by_holiday_{split}", []):
        if x["model"] in skip:
            continue
        h = x["hol_ref"]
        if h not in out or x["mae"] < out[h][1]:
            out[h] = (x["model"], x["mae"])
    return dict(sorted(out.items()))


def hol_mae(m, split):
    return {x["hol_ref"]: x["mae"] for x in E.get(f"by_holiday_{split}", []) if x["model"] == m}


def sec_hybrid(r):
    """5.9 混合系統（m7_hybrid.py）。設計過程、四類方法的比較與揭露用的數字在 experiments/hybrid_design/。"""
    H = P.get("HYB") or {}
    if not H or "HYB" not in SV:
        return
    fin, hv, sens = H["final"], H["valid"], H.get("sensitivity", {})
    anc, mem = fin["anchor"], H["members"]
    W = fin["weights"]                                   # 情況 × 成員
    pct = lambda k, m: W[k][mem.index(m)] * 100          # noqa: E731
    others = lambda k: 100 - pct(k, anc)                 # noqa: E731
    bh = best_by_holiday("valid")
    KINDS = {"查表": ("B1_lookup_naive", "B1_lookup", "B1_lookup_norm"), "KNN": ("M2_knn",), "混合專家": ("M6_moe",),
             "Ridge": ("M1b_ridge",), "複迴歸": ("M1a_ols_main",), "k-means": ("M3_kmeans",), "LSTM": ("M5_lstm",)}

    def main_others():
        """預計不塞和車多時，主幹以外分到最多權重的幾類（兩種情況合計 ≥ 5%）。"""
        tot = {k: sum(pct(i, m) for i in (0, 1) for m in ms if m in mem) for k, ms in KINDS.items()}
        top = [k for k in sorted(tot, key=tot.get, reverse=True) if tot[k] >= 5][:3]
        if len(top) < 2:
            return top[0] if top else "查表"
        return "、".join(top[:-1]) + ("和 " if top[-1][0].isascii() else "和") + top[-1]
    r.h("5.9 混合系統（M7，最終採用）", 2)
    r.p(f"前面每個模型都是自己單獨預測。驗證期 {len(bh)} 個連假裡，每個連假最準的單一模型並不一樣："
        + "；".join(f"{hn(h)}是{Q(m)}（{v:.2f} 分）" for h, (m, v) in bh.items())
        + "。沒有一個模型在每個連假都最好，所以最終系統把多個模型的預測**依情況加權合成**，讓它們互補。做法分四步：")
    r.numbered([
        f"**先分情況**：用{Q(H['regime_model'])}預測的「行車時間 ÷ 不塞時」r，把每一筆（路線, 日期, 出發小時）分成三種情況："
        + "、".join(H["regimes"]) + "。查表只用歷史資料，預測當下就算得出來，不會用到答案；"
        f"1.3 倍也是本報告「塞車」的定義。",
        "**每種情況各配一組權重**：把成員的預測（分鐘）加權平均，權重都 ≥ 0、加起來等於 1，"
        "找讓絕對誤差總和最小的那一組（評分就是 MAE，所以直接讓它最小）。這是線性規劃問題，有確定的最佳解，不需要調學習率。",
        f"**往最好的單一模型收縮**：只有 {len(hv['by_holiday'])} 個連假可以學權重，權重很容易被某一個連假帶偏，"
        f"所以再把權重往成員裡誤差最小的模型（{Q(anc)}）拉回一個比例 s：最終權重＝(1−s)×第 2 步的權重＋s×（全部給{Q(anc)}）。"
        f"s 從 0、0.05、…、1 裡用留一連假挑：每次拿掉一個連假、用其餘連假算權重、預測拿掉的那個，平均誤差最小的 s。"
        f"用全部 {len(hv['by_holiday'])} 個驗證連假挑出 s＝{fin['s']:.2f}。",
        "**巢狀驗證**：前三步都只用驗證期。為了讓混合這一層不用被評分的那個連假來定，"
        "驗證分數用**巢狀留一連假**：外層輪流拿掉一個驗證連假，第 1～3 步（包括挑 s）全部只用另外 "
        f"{len(hv['by_holiday']) - 1} 個連假做，再預測拿掉的那個。"
        f"成員各自的設定（例如 LightGBM 的葉子數與棵數、Ridge 的 alpha）仍是用全部 {len(hv['by_holiday'])} 個驗證連假挑的，"
        "所以這個分數和單一模型的驗證分數一樣，帶著調參的樂觀"
        + ("（見下文）" if (N.get("hybrid_design") or {}).get("families") else "") + "。"
        f"測試期和 2027 的預測用全部 {len(hv['by_holiday'])} 個驗證連假決定的權重，"
        "和測試期評分的是同一個系統；測試期只評一次。",
    ])
    xc = H.get("excluded_cost_valid") or {}
    mc = H.get("member_cost") or {}
    sec = lambda c: c["fit_sec"] + c["pred_sec"]        # noqa: E731
    m5h = hol_mae("M5_lstm", "valid"); m4h = hol_mae(anc, "valid")
    out_ms = [m for m in ("B0_weekday", "M5_lstm", "M6_moe") if m not in mem]
    alt = lambda m: next((v for v in sens.values() if m in v["members"]), None)   # noqa: E731  「加回 m」的巢狀結果
    parts = []
    if "B0_weekday" in out_ms:
        parts.append(f"{Q('B0_weekday')}（放進來權重一律是 0，結果完全一樣）")
    if "M5_lstm" in out_ms:
        t5 = Q("M5_lstm")
        if m5h:
            good = min(m5h, key=lambda h: m5h[h] - m4h[h]); bad = max(m5h, key=lambda h: m5h[h] - m4h[h])
            s5, s4 = run_sec("M5_lstm"), run_sec(anc)
            npar = re.search(r"最多 (\d+) 個行程", ((P.get("M5_lstm") or {}).get("valid") or {}).get("note", ""))
            t5 += (f"：它太慢，單獨跑一次測試期 {len(T['folds']['test'])} 個連假的訓練＋預測要 {ri(s5):,} 秒，"
                   f"是{Q(anc)}（{rd(s4, 1):.1f} 秒）的 {ri(ri(s5) / rd(s4, 1))} 倍"
                   + (f"（驗證期記下的 {ri(sec(xc['M5_lstm'])):,} 秒是調參時"
                      + (f"最多 {npar.group(1)} 個行程同時用 {dev_name('M5_lstm')} " if npar else f"和其他行程共用 {dev_name('M5_lstm')} ")
                      + "量的，偏高，不拿來比）" if "M5_lstm" in xc else "")
                   + f"；而且忽好忽壞（{hn(good)} {m5h[good]:.2f} 分、比{Q(anc)}少 {dd(m4h[good], m5h[good]):.2f} 分；"
                   f"{hn(bad)}卻是 {m5h[bad]:.2f} 分、多 {dd(m5h[bad], m4h[bad]):.2f} 分）")
        parts.append(t5)
    if "M6_moe" in out_ms and "M6_moe" in xc:
        use = sum(sec(mc[m]) for m in H.get("used", mem) if m in mc)
        t6 = (f"{Q('M6_moe')}：{'要用 GPU，' if on_gpu('M6_moe') else ''}{len(hv['by_holiday'])} 個驗證連假的訓練＋預測要 {rd(sec(xc['M6_moe']), 1):.1f} 秒，"
              f"是其他 {len(mem)} 個成員加總（{rd(use, 1):.1f} 秒）的 {rd(rd(sec(xc['M6_moe']), 1) / rd(use, 1), 1):.1f} 倍")
        a6 = alt("M6_moe")
        if a6:
            w6 = sum(a6["by_holiday"][h] < hv["by_holiday"][h] for h in hv["by_holiday"])
            t6 += (f"；加回來巢狀 MAE 是 {a6['mae']:.3f} 分，只少 {dd(hv['mae'], a6['mae'], 3):.3f} 分（{len(hv['by_holiday'])} 個連假裡 {w6} 個略好），"
                   f"沒過 M5、M6 修正實驗（5.10 節）開跑前就定好的採用門檻（{ADOPT_RULE}），這裡沿用同一個門檻，"
                   "所以用比較簡單、便宜的版本。"
                   "這是只看驗證期決定的：拿掉它只會讓驗證分數變差，不會讓驗證分數偏樂觀"
                   + (f"；而且{Q('M6_moe')}單獨的測試期成績（{ST['M6_moe']['mae']:.2f} 分）比{Q(anc)}（{ST[anc]['mae']:.2f} 分）好，"
                      "所以這個決定也不是往測試期好看的方向挑" if "M6_moe" in ST and anc in ST and ST["M6_moe"]["mae"] < ST[anc]["mae"] else ""))
        parts.append(t6)
    r.p(f"成員是{names(mem)}，共 {len(mem)} 個。" + (f"做過但沒有放進來的有 {len(parts)} 個：" + "；".join(parts) + "。" if parts else ""))
    rv, rt = regime_cell_mae("valid"), regime_cell_mae("test")
    alts = sorted((m for m in mem if m != anc), key=lambda m: rv[m][0])[:3]          # 驗證期次好的 3 個成員
    beat_t = sorted((m for m in mem if m != anc and rt[m][0] < rt[anc][0]), key=lambda m: rt[m][0])
    r.p(f"{fref('res_08_hybrid')} 左邊是最後用的權重。三種情況裡{Q(anc)}都是主幹："
        + "、".join(f"{lab.split('（')[0]} {pct(k, anc):.0f}%" for k, lab in enumerate(H["regimes"]))
        + f"。預計不塞和車多的時候，其他模型合計分到 {others(0):.0f}%、{others(1):.0f}%，主要是{main_others()}；"
        f"預計塞車時幾乎全交給{Q(anc)}。意思是：不塞的時段，查表、KNN 這類「看歷史上同樣日子」的方法很穩，"
        f"它們的誤差和{Q(anc)}不完全一樣，平均起來可以互相抵銷一部分。")
    r.p(f"預計塞車的格子（{Q(H['regime_model'])}預測 ≥ {H['cuts'][-1]} 倍），驗證期是{Q(anc)}最準"
        f"（{rv[anc][1]:,} 格，平均誤差 {rv[anc][0]:.2f} 分；成員裡其次是" + "、".join(f"{Q(m)}{rv[m][0]:.2f}" for m in alts)
        + " 分），所以這種情況的權重幾乎全給它。"
        + (f"但測試期反過來：同樣是預計塞車的格子（{rt[anc][1]:,} 格），{Q(anc)}是 {rt[anc][0]:.2f} 分，"
           + "、".join(f"{Q(m)}{rt[m][0]:.2f}" for m in beat_t) + " 分都比它準，"
           f"混合系統跟著主幹，也是 {rt['HYB'][0]:.2f} 分。所以「塞車時交給 {L(anc)}」只在驗證期站得住"
           "（看過測試期才做的事後檢查，權重不因此更改）；"
           f"6.4 節會看到，它在測試期把塞車日的尖峰估得偏低。"
           if beat_t else f"測試期也是{Q(anc)}最準（{rt[anc][1]:,} 格，{rt[anc][0]:.2f} 分）。"))
    r.fig("res_08_hybrid", "混合系統：各情況的權重（左），與驗證期逐連假和單一最佳模型比較（右，巢狀留一連假）")
    t = (E.get("hybrid_vs_anchor") or {})
    tv = HVA.get("valid") if HVA.get("anchor") == anc else None      # 驗證期只有 6 個連假：用 t 區間
    r.p(f"驗證期（巢狀）：混合系統 MAE {SV['HYB']['mae']:.2f} 分，{Q(anc)}單獨 {SV[anc]['mae']:.2f} 分，"
        + (f"{tv['n_hol']} 個連假裡贏 {tv['wins']} 個、輸 {tv['losses']} 個"
           f"（每個連假平均差 {tv['mean_diff']:+.3f} 分，95% t 區間 {ci(tv['t_lo'], tv['t_hi'])}"
           + ("，包含 0" if tv["t_lo"] < 0 < tv["t_hi"] and not near0(tv["t_lo"], tv["t_hi"]) else "") + "）"
           if tv else f"{hv['n_holidays']} 個連假裡贏 {hv['wins']} 個")
        + "。" + hyb_ref_valid_text())
    tt = t.get("test") or {}
    if "HYB" in ST and anc in ST and tt:
        d = dd(ST["HYB"]["mae"], ST[anc]["mae"])
        r.p(f"測試期（{tt['n_hol']} 個連假；混合系統只評這一次）：混合系統 {ST['HYB']['mae']:.2f} 分（白天 {ST['HYB']['mae_day']:.2f}），"
            f"{Q(anc)}單獨 {ST[anc]['mae']:.2f} 分，查表＋水準校正 {ST[REF]['mae']:.2f} 分。和{Q(anc)}比，"
            f"{'少' if d < 0 else '多'} {abs(d):.2f} 分；{tt['n_hol']} 個連假裡贏 {tt['wins']} 個、輸 {tt['losses']} 個"
            f"（每個連假平均差 {tt['mean_diff']:+.3f} 分，95% 信賴區間 {ci(tt['ci_lo'], tt['ci_hi'])}，Wilcoxon 符號等級檢定 p＝{tt['wilcoxon_p']:.3f}）。"
            + ((f"信賴區間整個小於 0，Wilcoxon 檢定也顯著：在沒看過的連假上，混合系統確實比{Q(anc)}單獨用準" if tt["wilcoxon_p"] < 0.05 else
                "bootstrap 信賴區間整個小於 0，但 Wilcoxon 檢定不顯著：方向和驗證期一樣，只是連假太少，證據還不算強")
               + (f"；差距約 {abs(d) / rd(ST[anc]['mae']) * 100:.1f}%，不大。" if abs(d) < 0.05 * ST[anc]["mae"] else "。")
               if tt["ci_hi"] < 0 else
               f"信賴區間跨過 0：方向和驗證期一樣，但只憑 {tt['n_hol']} 個連假，還不能說一定比較準。" if d < 0 else
               "驗證期的進步沒有出現在測試期，和下面說的「挑選造成的樂觀」一致；"
               "最終系統仍是事先依驗證期決定的混合系統，不能看了測試期再換。"))
        pr = next((x for x in E.get("paired_test", []) if x["model"] == "HYB"), None)
        beat = [m for m in ST if m not in ("HYB", "ENS") and ST[m]["mae"] < ST["HYB"]["mae"]]
        if pr:
            cross = pr["ci_lo"] <= 0 <= pr["ci_hi"]
            r.p(f"和比較基準查表＋水準校正比，{pr['n_hol']} 個連假裡贏 {pr['wins']} 個、輸 {pr['losses']} 個"
                f"（每個連假平均差 {pr['mean_diff']:+.3f} 分，95% 信賴區間 {ci(pr['ci_lo'], pr['ci_hi'])}）"
                + ("：區間跨過 0，分不出誰比較好。" if cross else "。")
                + (f"測試期也有 {len(beat)} 個單一模型 MAE 比混合系統低（{names(sorted(beat, key=lambda m: ST[m]['mae']))}，第六章）"
                   + (f"；比較簡單的{Q('ENS')}（{ST['ENS']['mae']:.2f} 分）也比它低" if (ens_low := "ENS" in ST and ST["ENS"]["mae"] < ST["HYB"]["mae"]) else "")
                   + f"，混合系統在 {len(ST)} 個模型裡排第 {sorted(ST, key=lambda m: ST[m]['mae']).index('HYB') + 1}（{tref('scores')}）："
                   "混合系統贏過它的主幹，但不是每個單一模型都贏"
                   + vs_hyb_text(sorted(beat, key=lambda m: ST[m]["mae"]) + (["ENS"] if ens_low else [])) + "。" if beat else ""))
    hd = N.get("hybrid_design") or {}
    fam = {f["key"]: f for f in hd.get("families", [])}
    items = []
    if fam:
        order = [k for k in ("static", "gated", "stacking", "regime") if k in fam]
        items.append(f"**這個做法是比較了 {len(order)} 類混合方法之後選的**：" + "、".join(fam[k]["name"] for k in order)
                     + f"。每一類都只用驗證期、都用巢狀留一連假評分，各類最好的巢狀 MAE 是"
                     + "、".join(f"{fam[k]['name']} {fam[k]['best_mae']:.2f}" for k in order)
                     + f" 分（{Q(hd['anchor']['model'])}單獨 {hd['anchor']['mae']:.2f}）。"
                     "幾類的結論一致：LightGBM 是主幹，查表、KNN 在預計不塞時分到權重。程式與紀錄在 experiments/hybrid_design/。")
        ad = hd.get("adopted") or {}
        if ad and "regime" in fam and abs(fam["regime"]["best_mae"] - ad["nested_mae"]) > 1e-6:
            items.append(f"**最後用的是 {len(ad['members'])} 個成員的版本。**分情況加權這一類最好的設定（{ad['with_M6_mae']:.3f} 分）"
                         f"還含混合專家；定案前再做一次獨立複核（experiments/hybrid_design/judge/），重算並比較含與不含混合專家的兩個版本，"
                         f"結論是採用 {len(ad['members'])} 成員版（{ad['nested_mae']:.3f} 分）：差距 {dd(ad['nested_mae'], ad['with_M6_mae'], 3):.3f} 分在雜訊內"
                         + (f"（LightGBM 只換亂數種子，驗證期就會差到 {fx(dd(max(sv), min(sv), 3), 2)} 分）" if (sv := [x["valid"] for x in
                            ((N.get("fitcheck") or {}).get("M4_lgbm") or {}).get("seeds") or []]) else "")
                         + "、"
                         "沒過採用門檻（沿用 M5、M6 修正實驗開跑前就定好的同一個門檻），"
                         f"而混合專家一個模型的計算時間（驗證期 {len(hv['by_holiday'])} 個連假 {rd(ad['M6_cost_sec'], 1):.1f} 秒）"
                         f"是其他成員加總（{rd(ad['cost_sec'], 1):.1f} 秒）的 {fx(rd(ad['M6_cost_sec'], 1) / rd(ad['cost_sec'], 1), 1)} 倍，"
                         f"放進來整個系統要算的時間從 {ri(ad['cost_sec'])} 秒變 {ri(ad['cost_sec'] + ad['M6_cost_sec'])} 秒"
                         f"（這幾個都是驗證期的秒數，和 6.6 節測試期 {len(T['folds']['test'])} 個連假的秒數不能直接比）。"
                         "這個決定只用驗證期的數字，在混合系統的測試期評分之前做成。")
        rg = fam.get("regime", {})
        items.append("**從很多種設定裡挑最好的，驗證分數一定偏樂觀。**把「挑哪一種設定」也放進巢狀留一連假裡做（每次只用 5 個連假挑），分數是"
                     + "、".join(f"{fam[k]['name']} {fam[k]['honest_mae']:.2f}" for k in order) + " 分"
                     + ("，都沒有贏過單一模型" if all(fam[k]["honest_mae"] >= hd["anchor"]["mae"] for k in order) else "")
                     + (f"。分情況加權如果事先就排除 LSTM，連挑設定都放進巢狀裡是 {rg['honest_noM5_mae']:.2f} 分"
                        + ("，仍然比單一模型好" if rg["honest_noM5_mae"] < hd["anchor"]["mae"] else "") if "honest_noM5_mae" in rg else "")
                     + f"。所以驗證期 {dd(SV[anc]['mae'], SV['HYB']['mae']):.2f} 分的進步不能當作已經證實，測試期才是真正的檢驗。"
                     "其他單一模型的驗證分數是調參時直接用來挑設定的，同樣偏樂觀。")
    if "加回 M5（LSTM）" in sens:
        a5, a6 = sens["加回 M5（LSTM）"], sens.get("加回 M6（混合專家）")
        items.append(f"**拿掉 LSTM 是看過巢狀結果之後才決定的。**同樣的做法把 LSTM 加回去，巢狀 MAE 是 {a5['mae']:.2f} 分"
                     + ("，比單一模型還差" if a5["mae"] > SV[anc]["mae"] else "")
                     + (f"；把混合專家加回去是 {a6['mae']:.3f} 分（比採用版少 {SV['HYB']['mae'] - a6['mae']:.3f} 分）" if a6 else "")
                     + "。這些數字由 m7_hybrid.py 用同樣的巢狀驗證重算，記在 results/params/HYB.json（混合系統的參數檔）。")
    fw = hd.get("forward") or {}
    if fw:
        x, y = fw["as_designed"], fw["anchor_fixed"]
        if not (x["diff"] > 0 and y["diff"] > 0):
            raise SystemExit("往前推的檢查結果變了，5.9 節的說法要改")
        items.append(f"**只用更早的連假決定權重時，混合系統沒有比較準。**留一連假會用到比較晚的連假來決定權重；定案前另外做過一次往前推的檢查，"
                     f"權重只用更早的驗證連假決定，評後面的 {x['n_hol']} 個連假：混合系統的 MAE 比單獨的{Q('M4_lgbm')}多 {fx(x['diff'])} 分，"
                     f"{x['n_hol']} 個裡只有 {x['wins']} 個比較準。主要原因是一開始只有兩三個連假，會把最佳單一模型選成 KNN；固定以 LightGBM 為主時，差距縮小到 {fx(y['diff'])} 分。"
                     "所以巢狀驗證的進步要保守看待（紀錄在 experiments/hybrid_design/judge/j2_forward.log）。")
    sel = E.get("selection") or {}
    if sel.get("single_rule_pick"):
        items.append("**測試期的使用紀錄**：加入混合系統之前，各單一模型的測試期分數已經算過、看過（第六章的表）；"
                     "混合系統的設計沒有用到測試期的任何資料，測試期只拿來評這個系統一次。"
                     f"原本事先定的規則（單一模型裡驗證期 MAE 最小）選的是{Q(sel['single_rule_pick'])}。")
    if items:
        r.p("有幾件事要照實說明：")
        r.bullets(items)


def vs_hyb_text(ms):
    """5.9 節：測試期 MAE 比混合系統低的那幾個模型，逐連假和混合系統比（numbers.json 的 vs_hyb.test：模型 − 混合系統，
    和 6.2 節同一套以連假為單位的 bootstrap）；依 verdict 分成區間整個小於 0／跨過 0／整個大於 0。"""
    vh = N.get("vs_hyb") or {}
    V = {x["model"]: x for x in vh.get("test", [])}
    if not ms or not all(m in V for m in ms):
        return ""
    g = {k: [m for m in ms if V[m]["verdict"] == k] for k in ("better", "unclear", "worse")}
    how = "（和 6.2 節同樣的 bootstrap）" if (vh.get("method") or {}).get("test") == "bootstrap" else ""
    parts = []
    if g["better"]:
        parts.append(("只有" if len(g["better"]) < len(ms) else "") + f"{names(g['better'])}的區間整個小於 0")
    if g["unclear"]:
        parts.append((f"其他 {len(g['unclear'])} 個" if g["better"] else f"這 {len(g['unclear'])} 個")
                     + ("都跨過 0" if len(g["unclear"]) > 1 else "跨過 0") + "，分不出高下")
    if g["worse"]:
        parts.append(f"{names(g['worse'])}的區間反而整個大於 0")
    return f"；不過逐連假比較{how}，" + "，".join(parts)


def sec_fitcheck(r):
    """模型設定檢查：有沒有欠擬合或過擬合（e2_fitcheck.py，只用驗證期）。"""
    fc = N.get("fitcheck") or {}
    if not fc:
        return
    r.h("5.10 模型設定檢查：有沒有欠擬合或過擬合", 2)
    r.p("**欠擬合**是模型太簡單：連訓練資料都猜不準，沒看過的連假當然也不準。**過擬合**是模型太複雜：把訓練資料裡的雜訊也背下來，"
        "訓練誤差很低，換成沒看過的連假反而變差。檢查方法是把模型的「複雜度旋鈕」從小轉到大，同時看兩種誤差："
        "**訓練誤差**（每個 fold 訓練資料裡的連假窗口）和**驗證誤差**（沒看過的驗證連假）。選定的設定應該落在驗證誤差的谷底。"
        f"這一節只用驗證期 {len(T['folds']['valid'])} 個連假，不碰測試期（{fref('res_07_fitcheck')}）。")
    r.fig("res_07_fitcheck", "欠擬合／過擬合檢查：訓練誤差與驗證誤差隨模型複雜度的變化（空心圈＝選定的設定）")
    rg = fc["M1b_ridge"]["rows"]
    rs = next(x for x in rg if x["selected"])
    g4 = fc["M4_lgbm"]
    lv, tr = g4["leaves"], g4["trees"]
    ls, ts = next(x for x in lv if x["selected"]), next(x for x in tr if x["selected"])
    kn = fc["M2_knn"]["rows"]
    ks = next(x for x in kn if x["selected"])
    best_k = min(kn, key=lambda x: x["valid"])
    fxd = fc.get("fixed") or {}
    items = [
        f"**M1b Ridge 的懲罰強度 alpha**：alpha＝{rg[0]['x']:g}（懲罰最弱）時訓練誤差 {rg[0]['train']:.2f} 分、驗證誤差 {rg[0]['valid']:.2f} 分，"
        f"差距最大，是過擬合；alpha＝{rg[-1]['x']:g} 時訓練誤差升到 {rg[-1]['train']:.2f}、驗證 {rg[-1]['valid']:.2f}，兩個都高，是欠擬合。"
        f"選定的 alpha＝{rs['x']:g} 在驗證誤差的谷底（{rs['valid']:.2f} 分）。",
        f"**LightGBM 每棵樹的葉子數**（固定 {g4['n_selected']} 棵）：{lv[0]['x']} 片葉子時訓練 {lv[0]['train']:.2f}、驗證 {lv[0]['valid']:.2f}（太簡單）；"
        f"{lv[-1]['x']} 片葉子時訓練誤差降到 {lv[-1]['train']:.2f}，驗證誤差卻升到 {lv[-1]['valid']:.2f}（過擬合）。"
        f"選定的 {ls['x']} 片葉子驗證誤差最低（{ls['valid']:.2f}）。",
        f"**LightGBM 樹的棵數**：棵數從 {tr[0]['x']} 加到 {tr[-1]['x']}，訓練誤差一路從 {tr[0]['train']:.2f} 降到 {tr[-1]['train']:.2f}；"
        f"驗證誤差先降後升，{ts['x']} 棵最低（{ts['valid']:.2f}），{tr[-1]['x']} 棵升到 {tr[-1]['valid']:.2f}。",
        f"**KNN 的鄰居數 K**：K＝1 等於照抄最像的那一天，驗證誤差 {kn[0]['valid']:.2f}；K＝{kn[-1]['x']} 平均太多天、尖峰被抹平，"
        f"驗證誤差 {kn[-1]['valid']:.2f}。選定的 K＝{ks['x']}（{ks['valid']:.2f}）"
        + ("是試過的 K 裡最低的。" if best_k["x"] == ks["x"] else f"，試過的 K 裡最低的是 K＝{best_k['x']}（{best_k['valid']:.2f}），差距在雜訊範圍內。")
        + (f"距離加權時每一天都是自己最近的鄰居，直接算訓練誤差會是 0，所以 KNN 的訓練誤差是把自己那一天從鄰居裡拿掉再算："
           f"K＝{ks['x']} 時訓練 {ks['train']:.2f}、驗證 {ks['valid']:.2f} 分。"
           if "train" in ks else "")
        + f"KNN 沒有畫在{fref('res_07_fitcheck')}，數字只寫在這裡。",
    ]
    H = P.get("HYB") or {}
    hf = H.get("final") or {}
    if hf.get("train_curve"):
        sg, tc, lc = H["s_grid"], hf["train_curve"], hf["loho_curve"]
        i = min(range(len(sg)), key=lambda j: abs(sg[j] - hf["s"]))
        items.append(f"**M7 混合系統的收縮 s**（5.9 節；訓練誤差＝用來定權重的 {len(T['folds']['valid'])} 個驗證連假，驗證誤差＝留一連假）："
                     f"s＝0 時每種情況的權重完全自由，訓練誤差最低（{tc[0]:.2f} 分），驗證誤差卻是 {lc[0]:.2f} 分，"
                     f"差 {dd(lc[0], tc[0]):.2f} 分，權重被訓練用的連假帶偏（過擬合）；s＝1 等於只用{Q(hf['anchor'])}，"
                     f"訓練 {tc[-1]:.2f}、驗證 {lc[-1]:.2f} 分，沒有用到其他模型的互補（太簡單）。"
                     f"選定的 s＝{hf['s']:.2f} 在驗證誤差的谷底（{lc[i]:.2f} 分）。")
    r.bullets(items)
    if fxd:
        b0, m1a, lk = fxd.get("B0_weekday"), fxd.get("M1a_ols_main"), fxd.get(REF)
        bk = (P.get("M3_kmeans") or {}).get("best_by_k") or {}
        out = []
        if b0 and m1a and lk:
            t = (f"B0、M1a 沒有複雜度旋鈕，直接看訓練誤差：{b0['train']:.2f}、{m1a['train']:.2f} 分，"
                 f"已經比查表＋水準校正的驗證誤差（{lk['valid']:.2f} 分）高，是**欠擬合**（方法本身太簡單），調參數也補不回來；"
                 "B0 和 M1a 本來就是刻意的基準。")
            if bk:
                kk, kv = sorted(int(k) for k in bk), [v["mae"] for v in bk.values()]
                t += (f"k-means 的旋鈕是群數 K：K 從 {kk[0]} 調到 {kk[-1]}，驗證誤差都在 {fx(min(kv), 1)}～{fx(max(kv), 1)} 分"
                      + ("，比查表＋水準校正差，限制在「每天只有幾種型態」這個假設本身。" if min(kv) > lk["valid"] else "。"))
            out.append(t)
            out.append(f"查表＋水準校正的訓練誤差只有 {lk['train']:.2f} 分，是因為每一格的中位數裡包含自己；改成留一連假（算某個連假時把它自己拿掉）"
                       f"是 {lk['train_loho']:.2f} 分，和驗證誤差 {lk['valid']:.2f} 分很接近，沒有過擬合。")
        for t in out:
            r.p(t)
    sd = g4.get("seeds") or []
    if sd:
        v = [x["valid"] for x in sd]
        sel = next((x for x in sd if x["seed"] == g4["cfg"].get("seed")), None)
        fc4 = (P.get("M4_lgbm") or {}).get("final_cfg") or {}
        same_cfg = all(k in g4["cfg"] and g4["cfg"][k] == fc4.get(k) for k in ("feature_fraction", "lambda_l2"))   # 和 5.5 節同一組設定才引用
        sn = m4_seed_note(short=True) if same_cfg else ""
        r.p(f"**亂數種子**：LightGBM 其他設定不變、只換亂數種子（{len(sd)} 個" + (f"；{sn}，見 5.5 節" if sn else "")
            + f"），驗證期 MAE 在 {fx(min(v), 3)}～{fx(max(v), 3)} 分之間"
            f"（平均 {fx(sum(v) / len(v), 3)}）"
            + (f"；選定設定用的種子 {sel['seed']} 是 {len(sd)} 個裡最好的，這不全是巧合：設定和棵數都是看種子 {sel['seed']} 的驗證分數挑的，"
               "會連帶挑到對它有利的雜訊，選定設定的驗證分數因此比換種子的平均偏樂觀一點" if sel and sel["valid"] == min(v) else "")
            + "。所以兩個模型在驗證期只差零點零幾分時，和換一個種子的差距同等級，不能說哪個真的比較好。")
    se = fc.get("selection") or {}
    if se.get("rows"):
        pc = se["pick_counts"]
        top = max(pc, key=pc.get)
        r.p(f"**選模的穩定度**：輪流拿掉 1 個驗證連假，用其餘 {len(se['rows']) - 1} 個照同一條規則（驗證期 MAE 最小）選單一模型，"
            f"{len(se['rows'])} 次裡有 {pc[top]} 次選到{Q(top)}"
            + ("，規則選出來的模型很穩定。" if pc[top] == len(se["rows"]) else "。"))
    fixes = [(m, P.get(m + "_fixcheck")) for m in ("M5_lstm", "M6_moe")]
    fixes = [(m, x) for m, x in fixes if x]
    if fixes:
        for t in fixcheck_text(fixes):
            r.p(t)


def fixcheck_text(fixes):
    """M5、M6 的修正實驗（m5_lstm.py／m6_moe.py 的 fixcheck 模式，只用驗證期）。"""
    out = ["**M5 LSTM、M6 混合專家**的旋鈕（隱藏層、層數、專家數、訓練回合數）由早停和驗證期挑選，"
           "調參紀錄只存驗證誤差，沒有畫訓練誤差；另外用下面兩個實驗檢查審查時找到的兩個可能問題："
           "(1) 拿掉 7 個「認得出是哪一次連假」的特徵（一年中的第幾天、當時的路況水準、離前後連假幾天與多長），"
           "LightGBM 就是拿掉它們之後才不再背下個別連假的偏差；(2) 早停改用最後 2 個**完整**的連假窗口"
           "（原本的內層驗證有時會用到被訓練截止日切掉一半的窗口）。採用條件在跑之前就定好："
           "驗證期合併 MAE 至少少 0.05 分，**而且** 6 個驗證連假裡至少 4 個比原版好，避免只靠一兩個連假的運氣。"]
    for m, x in fixes:
        pub, cs = x["published"], x["configs"]
        best = min(cs, key=lambda c: c["mae"])
        d = {h: best["by_holiday"][h] - pub["by_holiday"][h] for h in pub["by_holiday"] if h in best["by_holiday"]}
        up, dn = min(d, key=d.get), max(d, key=d.get)
        worse = [c for c in cs if c["mae"] > pub["mae"]]
        t = (f"{Q(m)}：原版驗證期 {pub['mae']:.2f} 分。最好的修正版是「{best['label']}」，{best['mae']:.2f} 分"
             f"（{'少' if best['mae'] < pub['mae'] else '多'} {abs(dd(best['mae'], pub['mae'])):.2f} 分），"
             + (f"但只在 {best['wins']} 個連假比原版好，改善最多的是 {hn(up)}（少 {-d[up]:.2f} 分），"
                f"變差最多的是 {hn(dn)}（多 {d[dn]:.2f} 分）" if d[up] < 0 < d[dn] else
                f"但只在 {best['wins']} 個連假比原版好：{hn(up)} {d[up]:+.2f} 分、{hn(dn)} {d[dn]:+.2f} 分"))
        if len(worse) == len(cs):
            t += "；所有修正版的合併 MAE 都比原版差"
        elif worse:
            t += f"；{len(cs)} 個修正版裡有 {len(worse)} 個比原版差"
        t += (f"。用留一連假的方式在這些版本裡挑，誤差是 {x['loho_mae']:.2f} 分"
              + ("，比原版還差。" if x["loho_mae"] > pub["mae"] else "。")
              + ("沒有達到採用條件，維持原版。" if x["decision"] == "keep" else f"達到採用條件，改用「{best['label']}」。"))
        out.append(t)
    return out


MODEL_TEXT = {}     # M4～M6 的說明，在 sec_models 之前由 model_texts() 填入


def sec_results(r):
    r.h("六、結果", 1)
    fin = final_model()
    r.h("6.1 各模型的誤差", 2)
    rows = []
    for m in E.get("models", []):
        if m not in ST:
            continue
        v, t = SV[m], ST[m]
        rows.append([L(m) + ("（最終）" if m == fin else ""), fm(v["mae"], 2), fm(t["mae"], 2), fm(t["mae_day"], 2),
                     fm(t["mape"], 1, pct=True), fm(t.get("within10"), 1, pct=True), f"{t['bias']:+.2f}",
                     fsec(secs(m)) if secs(m) else "—"])
    if rows:
        r.table(["模型", "驗證 MAE", "測試 MAE", "測試白天 MAE", "測試 MAPE", "測試誤差 ≤10%", "測試偏差", "訓練＋預測秒數"], rows,
                f"各模型的成績（分鐘；「誤差 ≤10%」＝誤差在實際行車時間 10% 以內的格子比例；秒數＝{len(T['folds']['test'])} 個測試連假合計）",
                widths=[3.9, 1.6, 1.6, 1.9, 1.7, 1.9, 1.7, 2.0], align_right=(1, 2, 3, 4, 5, 6, 7), key="scores")
        r.p(RESULT_TEXT.get("overall", "（結果說明待補）"))      # 文字放在圖前面：大圖換頁時，空白由文字補上
        if scope_text():
            r.p(scope_text())
            scope_table(r)
        r.fig("res_01_models", "各模型驗證期與測試期的 MAE"
              + (f"（「{L(final_model())}」是看過單一模型的測試期成績後才加入的，見 1.4 節；它的驗證期分數是巢狀留一連假）"
                 if final_model() == "HYB" and final_model() != rule_pick() else ""))
    X.metrics(r)
    r.h("6.2 和查表＋水準校正逐連假比較", 2)
    r.p(f"同一個連假，模型的 MAE 減查表＋水準校正的 MAE，負的代表模型比較準。因為測試期只有 {len(T['folds']['test'])} 個連假，"
        f"我們用「以連假為單位重抽樣」（bootstrap，{D['n_boot']:,} 次）估計平均差的 95% 信賴區間，並記錄贏、輸幾個連假（{fref('res_02_paired')}）。"
        "95% 信賴區間可以讀成「真正的平均差距大概在這個範圍裡」；區間跨過 0 的，代表在這麼少的連假裡分不出誰比較好。"
        + boot_vs_t_text())
    r.p(RESULT_TEXT.get("paired", ""))
    r.fig("res_02_paired", "各模型與查表＋水準校正的逐連假 MAE 差")
    r.h("6.3 預測與實際", 2)
    r.fig("res_03_pred_vs_actual", "2026 春節（測試期）國 1 南北向的預測與實際")
    r.p(RESULT_TEXT.get("pred_actual", ""))
    r.h("6.4 拿來決定幾點出門，可不可靠", 2)
    if fin in DT and REF in DT:
        d, b = DT[fin], DT[REF]
        r.p(f"在測試期的 {d['days']:,} 個（路線, 日）裡，實際有塞車（白天某時刻 ≥ 不塞時的 {D['congest_ratio']} 倍）的有 "
            f"{d['congested_days']} 個。{L(fin)}（{fin_word(fin)}）的表現：")
        r.bullets([
            f"有塞的日子裡，預測也說會塞的比例 {d['hit_rate'] * 100:.0f}%（查表＋水準校正 {b['hit_rate'] * 100:.0f}%）；"
            f"預測會塞但其實沒塞的 {d['false_alarm']} 個（查表＋水準校正 {b['false_alarm']}）。",
            f"同樣只看這 {d['congested_days']} 個有塞的日子：預測的最塞時刻和實際平均差 {d['peak_hour_err']:.1f} 小時，"
            f"{d['peak_within_1h'] * 100:.0f}% 在 1 小時以內"
            f"（查表＋水準校正 {b['peak_hour_err']:.1f} 小時、{b['peak_within_1h'] * 100:.0f}%）；"
            f"實際最塞的時刻有 {d['worst_in_top3'] * 100:.0f}% 落在預測最塞的前三名裡。",
            f"尖峰高度：只看實際有塞的那 {d['congested_days']} 個（路線, 日），拿預測的當天白天最高值和實際的當天白天最高值比，"
            f"平均低估 {fx(-d['peak_bias'], 1)} 分鐘（查表＋水準校正低估 {fx(-b['peak_bias'], 1)} 分鐘）。模型只看日曆與平常水準，"
            f"預測的是同一個位置歷年的典型值；某一次特別塞（事故、天氣、車特別多）{AHEAD}無法預知，所以尖峰會被平均掉一部分——"
            + peak_floor_text(b)
            + (f"但{Q(fin)}比查表＋水準校正多低估 {own_peak_gap(fin):.1f} 分：同樣只用 {D['gap_days']} 天前的資訊，"
               f"查表＋水準校正抓得到的高度它沒有抓到，"
               f"這部分是模型自己造成的{shrink_ref(fin)}，不是事前無從得知。" if own_peak_gap(fin) is not None else ""),
            f"照預測挑白天（6～21 時出發）最快的時刻出門，平均只比「事後看真正最快的時刻」多花 {d['regret']:.1f} 分鐘；"
            f"挑一個排在中間（中位數）的白天時刻，平均要多花 {d['regret_random']:.1f} 分鐘。" + regret_ref_text(fin),
        ])
        if DEP:
            r.p(departure_text())
            r.table(["出發時刻怎麼選", f"全部（{DEP['day']['days']['all']:,} 個）", f"連假當天（{DEP['day']['days']['holiday']:,} 個）",
                     f"連假當天且有塞車（{DEP['day']['days']['holiday_jam']:,} 個）"], departure_rows(),
                    "照不同方法選白天的出發時刻，比當天最快的時刻平均多花幾分鐘（測試期；個數＝路線 × 日，16 個整點都有實際值才算）",
                    widths=[6.6, 2.9, 3.2, 3.5], align_right=(1, 2, 3), key="departures")
    r.h("6.5 預測區間", 2)
    iv = (E.get("intervals") or {}).get(fin) if fin else None
    if iv:
        pv, av = iv.get("by_pred_level", []), iv["by_level"]
        lo_a = min(av, key=lambda x: x["coverage"])
        r.p(pi_method_text(fin, iv)
            + f"在測試期檢查：實際值落在區間內的比例是 {iv['coverage'] * 100:.0f}%（目標 80%）{pi_corridor_text(iv)}，"
            f"區間平均寬 {iv['mean_width']:.1f} 分鐘。" + levels_note())
        def cells(z):
            return [f"{z['n']:,}", f"{z['coverage'] * 100:.0f}%", f"{z['width']:.1f}"] if z else ["—"] * 3
        rows = []
        for *_, name in D["levels"]:
            rows.append([name] + cells(next((y for y in pv if y["level"] == name), None))
                        + cells(next((y for y in av if y["level"] == name), None)))
        r.table(["塞車程度（倍）", "依預測分：格數", "覆蓋率", "平均寬（分）", "依實際分：格數", "覆蓋率", "平均寬（分）"],
                rows, caption="測試期 80% 預測區間的覆蓋率，依塞車程度分層", widths=[2.6, 2.1, 1.5, 1.9, 2.1, 1.5, 1.9], key="pi_levels")
        r.p("「依預測分」是使用者實際會遇到的情況：看到預測說會很塞時，區間可信嗎？這一欄各層都接近 80% 才算區間可用。"
            f"「依實際分」則是事後看：實際{lo_a['level'].split()[0]}的那些時刻覆蓋率最低（{lo_a['coverage'] * 100:.0f}%）。"
            f"比典型情況塞很多的那幾次（事故、天候、車特別多）{AHEAD}無從得知，本來就會落在區間外；"
            "依實際值分層一定會看到這種現象，不代表區間在「預測很塞」時不準。")
        nq = sum(x["n"] for x in FC.get("interval_quantiles") or [])
        r.p("第七章 2027 年的 80% 區間改用驗證＋測試期全部殘差估分位數"
            + (f"（{nq:,} 格，樣本較多）" if nq else "（樣本較多）")
            + f"；上面 {iv['coverage'] * 100:.0f}% 的覆蓋率是「只用驗證期估、在測試期檢查」那一版的結果，"
            "新版用掉了全部有答案的連假，沒有另外留資料可以檢查。")
    r.h("6.6 運算成本", 2)
    r.p(f"{fref('res_04_cost')} 把準確度和運算時間放在一起。" + RESULT_TEXT.get("cost", ""))
    r.fig("res_04_cost", f"準確度與運算成本（{len(T['folds']['test'])} 個測試連假的訓練＋預測總秒數）")
    r.h("6.7 模型在看什麼", 2)
    H = P.get("HYB") or {}
    if final_model() == "HYB" and (H.get("final") or {}).get("anchor") == "M4_lgbm":
        ws = [w[H["members"].index("M4_lgbm")] * 100 for w in H["final"]["weights"]]
        r.p(f"混合系統本身只是把成員的預測加權平均，要看「在看什麼」，要看它的主幹：{Q('M4_lgbm')}在三種情況分到 "
            f"{min(ws):.0f}%～{max(ws):.0f}% 的權重（5.9 節）。下面是它的特徵重要度。")
    r.fig("res_06_importance", "LightGBM 的特徵重要度（2027 春節那一折的訓練資料）", width=13)
    r.p(RESULT_TEXT.get("importance", ""))
    F = N.get("figures") or {}
    if F.get("moe_fig"):
        r.fig("res_05_moe_gates", "混合專家（最終那一次訓練）：2027 春節每天分給各專家的權重，與各專家負責哪一類日子")
    elif F.get("moe_k"):
        r.fig("res_05_moe_k", f"混合專家：驗證期只換專家數、其他設定相同時的誤差{moe_k_h()}")
    r.p(RESULT_TEXT.get("moe", ""))


RESULT_TEXT = {}


def corr_groups():
    """路線相關的三組範圍：國 1／國 3 同方向、國 5 和同方向的國 1／國 3、反方向。"""
    cc = EDA.get("corridor_corr") or {}
    S, Nn = ("N1_TPE_TXG", "N3_TPE_TXG", "N1_TPE_KHH"), ("N1_TXG_TPE", "N3_TXG_TPE", "N1_KHH_TPE")
    same13 = [cc[a][b] for g in (S, Nn) for i, a in enumerate(g) for b in g[i + 1:]]
    n5same = [cc["N5_TPE_ILA"][b] for b in S] + [cc["N5_ILA_TPE"][b] for b in Nn]
    opp = [cc[a][b] for a in S + ("N5_TPE_ILA",) for b in Nn + ("N5_ILA_TPE",)]
    return {k: (min(v), max(v)) for k, v in (("same13", same13), ("n5same", n5same), ("opp", opp))}


def sec_forecast(r):
    r.h("七、2027 春節：幾點出門", 1)
    rec = FC.get("reco") or []
    if not rec:
        r.p("（預測待補）")
        return
    fin = FC.get("final_model")
    who = (f"用 {L(fin)}（最終系統：{len((P.get('HYB') or {}).get('members', []))} 個成員模型都以到 {D['last_day']} 為止的全部資料訓練，"
           "再用 5.9 節只靠驗證期決定的權重合成），" if fin == "HYB" else f"用最終模型 {L(fin)}、以到 {D['last_day']} 為止的全部資料訓練，")
    nq = sum(x["n"] for x in FC.get("interval_quantiles") or [])
    iv = (E.get("intervals") or {}).get(fin) or {}
    r.p(f"{who}預測 2027 春節窗口（2/1～2/13）每條路線、每天、每個出發時刻的行車時間（不含進服務區休息）。"
        "區間是 80% 預測區間，用驗證＋測試期全部的殘差估分位數"
        + (f"（{nq:,} 格，樣本較多）" if nq else "（樣本較多）")
        + (f"；6.5 節 {iv['coverage'] * 100:.0f}% 的覆蓋率是「只用驗證期估、在測試期檢查」那一版的結果" if iv.get("coverage") else "")
        + "。每個出發時刻（0～23 時都看）分成三種：")
    ec = FC.get("edge_check") or {}
    ev, et = ec.get("valid"), ec.get("test")
    r.bullets([
        f"**會塞**：預測 ≥ 不塞時 {D['congest_ratio']} 倍。0～23 時都列出，所以可能包含前一晚塞到凌晨的時段。",
        "**邊緣，可能已經塞了**：預測還不到這個倍數，但前一小時或後一小時預測會塞（跨日也算）。"
        + (f"這條規則只用驗證期定：驗證期裡這種整點實際已經塞了的有 {ev['edge_rate'] * 100:.1f}%（{ev['edge_n']:,} 個），"
           f"其他預測不塞的整點只有 {ev['calm_rate'] * 100:.1f}%（{ev['calm_n']:,} 個；預測會塞的整點實際有塞的是 {ev['pred_cong_rate'] * 100:.1f}%）。"
           if ev else "")
        + (f"事後檢查（看過測試期才算，不拿來改規則）：測試期是 {et['edge_rate'] * 100:.1f}% 對 {et['calm_rate'] * 100:.1f}%，結論一樣。"
           if et else ""),
        "**比較順**：其餘的時刻。建議出門的時段從這裡挑。",
    ])
    r.p(f"表中「差不多快」是白天車程比最快時刻多不到 {D['near_min']:.0f} 分鐘、或不到最快車程 {D['near_pct'] * 100:.0f}%（兩者取較大的）的時段；"
        "差這麼少，對出門的人影響不大，所以不硬分先後；其中屬於邊緣的時刻另外標出來。「差幾分」是表上兩個整數直接相減。")
    for direction, codes, tkey in (("南下（返鄉）", ("N1_TPE_TXG", "N3_TPE_TXG", "N1_TPE_KHH", "N5_TPE_ILA"), "fc_south"),
                                   ("北上（收假）", ("N1_TXG_TPE", "N3_TXG_TPE", "N1_KHH_TPE", "N5_ILA_TPE"), "fc_north")):
        rows = []
        for x in rec:
            if x["corridor"] not in codes or not (-3 <= x["festival_offset"] <= 5):
                continue
            ne = [h for h in x["near_hours"] if h in x["edge_hours"]]
            rows.append([x["name"], f"{x['date'][5:].replace('-', '/')} {x['day_label']}",
                         f"{x['best_hour']} 時：{ri(x['best_tt'])}（{ri(x['best_lo'])}～{ri(x['best_hi'])}）",
                         x["near_best"] + (f"（邊緣：{rng(ne)}）" if ne else ""),
                         f"{x['worst_hour']} 時：{ri(x['worst_tt'])}（{ri(x['worst_lo'])}～{ri(x['worst_hi'])}）",
                         f"{ri(x['worst_tt']) - ri(x['best_tt'])}",
                         (x["congested"] if x["cong_hours"] else "—") + (f"（邊緣：{rng(x['edge_hours'])}）" if x["edge_hours"] else "")])
        days = sorted({x["date"] for x in rec if x["corridor"] in codes and -3 <= x["festival_offset"] <= 5})
        r.table(["路線", "日期", "白天最快（分）", "差不多快", "白天最慢（分）", "差幾分", "會塞的時段"], rows,
                f"2027 春節{direction}：每天白天（6～21 時出發）最快與最慢的時刻"
                f"（{days[0][5:].replace('-', '/')}～{days[-1][5:].replace('-', '/')}；窗口其他日子見{fref('fc_01_heatmap')}；"
                "時段含頭含尾，例如 6–8時＝6、7、8 時出發；「邊緣」＝緊鄰會塞時段的前後一小時，可能已經塞了）", size=8,
                widths=[2.6, 2.0, 2.8, 2.8, 2.8, 1.1, 3.1], align_right=(5,), key=tkey)
    r.fig_wide("fc_01_heatmap", f"2027 春節預測：每天每個出發時刻的塞車程度（黑線圍起來的＝預測會塞，≥ 不塞時的 {D['congest_ratio']} 倍）")
    r.fig("fc_02_keydays", "2027 春節重點日：預測曲線、80% 區間與 2024 年同一天的實際值")
    if kt := keyday_text(fin):
        r.p(kt)
    for para in RESULT_TEXT.get("forecast", []):
        r.p(para)


def sec_limits(r):
    r.h("八、限制", 1)
    r.bullets([
        "**事前無法預知的事件**：事故、天氣、施工臨時封閉會讓某一次連假特別塞。模型預測的是「一般情況」，"
        "對最嚴重的塞車系統性低估；預測區間在這種時候也常常不夠寬。" + own_peak_limit_text(),
        "**交通管制本身會改變行車時間**：連假期間高公局會實施高乘載管制與匝道封閉（依媒體報導，2026 春節國 5 北上初二到初五 "
        "13～18 時高乘載；初一到初三 5～12 時封閉國 5 南下石碇、坪林等入口匝道）。模型學到的是「有這些管制時」的歷史，"
        "2027 年管制方式若改變，預測會有偏差；被擋在匝道外、改走其他路線的車，等待時間也不在本報告的行車時間裡。",
        "**國 1 只算平面主線**：汐止—楊梅的五楊高架是另一組門架，接力法沿平面主線走。高架和平面在連假時的速度可能不同。",
        f"**資料到 {D['last_day']}**：高公局歷史資料庫上架有延遲，之後的資料（包括 2026 國慶連假）還拿不到，"
        "所以測試期最後一個連假是 2026 中秋。",
        "**每年的政策與車流在變**：例如 2025 年起新增教師節、光復節連假，2026 年勞動節改為全國放假；"
        "新型態的連假歷史資料少，查表與模型都只能從相似的連假借資料。",
    ] + ([relay_limit_text()] if relay_limit_text() else []) + [
        "**直達旅次的組成會變**：接力法的驗證用「實際走完全程的車」，這些車的比例（例如進服務區的比例）每年不同，"
        "所以接力法與直達車的差距不是固定值，只能當作合理性檢查。",
    ] + ([f"**春節最後一天的位置鍵不分初幾**：查表把春節的最後一天一律對齊「收假最後一天」，但歷史資料顯示落在{sp[0]['day_label']}收假時"
          f"明顯比較塞；2027 年正是{sp[0]['day_label']}收假，{sp[0]['name']} {md(sp[0]['date'])} 因此很可能低估（第七章）。"
          "事後把最後一天按初幾分開，放回測試期反而比較不準（同初幾的前例只有一、兩年）；"
          "要等更多同樣初幾收假的年份，才能判斷該不該分。"]
         if (sp := vs2024_suspect()) and key_split(sp[0]) else []))


def sec_conclusion(r):
    r.h("九、結論", 1)
    for para in RESULT_TEXT.get("conclusion", ["（結論待補）"]):
        r.p(para)
    r.h("資料來源", 1, new_page=False)
    r.bullets([
        "交通部高速公路局「交通資料庫」：TDCS 各類車種旅次路徑原始資料（M06A），https://tisvcloud.freeway.gov.tw/",
        "行政院人事行政總處：中華民國政府行政機關辦公日曆表，政府資料開放平臺 https://data.gov.tw/dataset/14718",
        special_src(),
        "Jacobs, R. A., Jordan, M. I., Nowlan, S. J., & Hinton, G. E. (1991). Adaptive mixtures of local experts. Neural Computation, 3(1), 79–87.",
        "Ke, G. et al. (2017). LightGBM: A highly efficient gradient boosting decision tree. NeurIPS 30.",
        "Hochreiter, S., & Schmidhuber, J. (1997). Long short-term memory. Neural Computation, 9(8), 1735–1780.",
    ])
    r.h("附錄一：程式與重現方式", 1)
    r.p("pipeline/ 依 run_all.sh 的順序執行；5.9 節的設計比較在 experiments/hybrid_design/（Python 3.12，套件版本見 requirements.txt）：",
        indent=False)
    r.table(["程式", "做什麼"], [
        ["s1_etl.py", "逐日下載 M06A、彙整成路段時間、門架通過量、直達旅次三張表"],
        ["check_gates.py", "門架改編檢查（3.2 節）：算每條路線每天的小客車數，列出車數突然變 0 或掉一半的日期和附近的新代碼候選"],
        ["s2_calendar.py", "下載辦公日曆，標出連假、連假第幾天、距初一幾天"],
        ["s3_aggregate.py", "直達旅次（真的從起點開到終點的車）的逐小時統計，用來驗證接力法"],
        ["s4_quality.py", "日層級品質旗標（颱風等車流異常低、疫情三級警戒）"],
        ["s5_relay.py", "路段接力法算每條路線每 15 分鐘出發的行車時間（預測目標）"],
        ["s6_dataset.py", "模型資料表、不塞時間、參考水準、回測切分"],
        ["features.py、backtest.py", "共用特徵與滾動原點回測框架"],
        ["common.py", "共用設定：資料路徑、8 條路線的起訖門架（含新舊代碼）、國 5 北上延伸到羅東的目標起點、圖表用的中文名稱"],
        ["m0～m6_*.py", "各模型（tune 在驗證期調參、test 在測試期評分、forecast 預測 2027 春節）"],
        ["m7_hybrid.py", "混合系統（最終系統）：依事前預測的塞車程度分三種情況，各配一組成員權重；權重只用驗證期決定，驗證分數用巢狀留一連假"],
        ["experiments/hybrid_design/", "5.9 節四類混合方法的設計比較（只用驗證期）；make_summary.py 把存好的結果整理成 summary.json"
         "（run_all.sh 只跑這一支，四類方法本身不重跑）"],
        ["e1_evaluate.py", "全部模型的評分、逐連假配對比較、決策指標、預測區間、前三名平均"],
        ["e2_fitcheck.py", "有沒有欠擬合／過擬合（5.10 節，只用驗證期）：複雜度旋鈕 × 訓練／驗證誤差、亂數種子、選模穩定度"],
        ["r1_forecast.py", "2027 春節的出發時刻建議"],
        ["experiments/hybrid_design/rolling_weights.py", "6.1.3 節的事後檢查：換一批連假決定混合系統的權重，測試期的誤差怎麼變"],
        ["f1_figures.py、r0_numbers.py", "產生全部圖表；把報告用到的數字收進 results/numbers.json"],
        ["r2_detail.py、f2_detail.py", "逐步說明用的數字與圖：各步驟的筆數，以及同一筆樣本在每個模型裡的計算過程（重新訓練，並核對和正式預測相同）"],
        ["w1_detail.py、omml.py", "報告裡各節的算式與計算例子；把算式轉成 Word 的方程式"],
        ["w1_report.py、w2_slides.py、w3_package.py", "由 numbers.json 與圖產生這份報告、簡報 pptx 與原始程式碼壓縮檔"],
        ["deck/", "簡報本體（網頁簡報：p5.brush 手繪裝飾、SVG 照數值畫的圖表；build_data.py 把 numbers.json 等轉成 data.js）"],
        ["run_all.sh", "依序執行上面的步驟（s1 下載、check_gates.py 要另外跑）"],
    ], "程式檔案說明", widths=[4.6, 11.6], size=9)
    X.appendices(r)


def special_src():
    """資料來源裡颱風、豪雨停班停課日期那一條：照 raw/special_days.csv 開頭的註解寫（2.2 節、s2_calendar.py）。"""
    f = ROOT / "raw" / "special_days.csv"
    head = "".join(x for x in f.read_text().splitlines(True)[:5] if x.startswith("#")) if f.exists() else ""
    m = re.search(r"（(\d{4}-\d{2}-\d{2}) 查詢）", head)
    return ("颱風、豪雨停班停課日期：整理自維基百科各颱風條目與新聞報導" + (f"（{m.group(1)} 查詢）" if m else "")
            + "，資料期間內的日子再用本專案的全路網車流量核對（raw/special_days.csv）")


def Q(m):
    """敘述裡的模型名稱加引號，和中文分開。"""
    return f"「{L(m)}」"


def rank_corr(a, b):
    """Spearman 等級相關（模型數少、沒有同分，直接用名次算）。"""
    import numpy as np
    ra, rb = np.argsort(np.argsort(a)), np.argsort(np.argsort(b))
    return float(np.corrcoef(ra, rb)[0, 1])


def names(ms):
    return "、".join(Q(m) for m in ms) if ms else "沒有"


RANK_SUB_MAE = 7       # 6.1 節名次相關的子集：驗證 MAE 這個分數以下的模型（「差距很小的好模型」）


def rank_corr_note(ms, rho):
    """6.1 節：名次相關主要來自明顯較差的模型（兩期都比查表＋水準校正差 1 分以上），拿掉之後、或只看驗證 MAE 7 分以下的模型，
    名次相關剩多少（scipy.stats.spearmanr）。"""
    from scipy.stats import spearmanr
    sp = lambda xs: float(spearmanr([SV[m]["mae"] for m in xs], [ST[m]["mae"] for m in xs])[0])   # noqa: E731
    if abs(sp(ms) - rho) > 1e-9:          # 和上面用名次算的要一樣（沒有同分）
        return ""
    bad = [m for m in ms if m != REF and SV[m]["mae"] - SV[REF]["mae"] >= 1 and ST[m]["mae"] - ST[REF]["mae"] >= 1]
    rest = [m for m in ms if m not in bad]
    sub = [m for m in ms if SV[m]["mae"] < RANK_SUB_MAE]
    if not bad or len(rest) < 4 or len(sub) < 4:
        return ""
    return (f"：{fx(rho, 2)} 主要來自明顯較差的模型，拿掉兩期都比查表＋水準校正差 1 分以上的 {len(bad)} 個"
            f"（{'、'.join(SHORT.get(m) or L(m).split()[0] for m in bad)}），其餘 {len(rest)} 個之間只剩 {fx(sp(rest), 2)}；"
            f"只看驗證 MAE {RANK_SUB_MAE} 分以下的 {len(sub)} 個，名次相關是 {fx(sp(sub), 2)}")


def t_overall():
    fin = final_model()
    if not fin or fin not in ST or REF not in ST:
        return ""
    d = dd(ST[fin]["mae"], ST[REF]["mae"])
    if fin == "HYB" and rule_pick() in ST:
        rp = rule_pick(); d2 = dd(ST[fin]["mae"], ST[rp]["mae"])
        out = [f"最終系統是{Q(fin)}（5.9 節）：驗證期（巢狀留一連假）{SV[fin]['mae']:.2f} 分、測試期 {ST[fin]['mae']:.2f} 分"
               f"（這是 24 小時的平均，被好預測的深夜時段拉低；只看白天 6～21 時出發是 {ST[fin]['mae_day']:.2f} 分），"
               f"測試期比查表＋水準校正（{ST[REF]['mae']:.2f} 分）{'少' if d < 0 else '多'} {abs(d):.2f} 分"
               f"（{abs(d) / rd(ST[REF]['mae']) * 100:.0f}%），比單一模型裡驗證期最好的{Q(rp)}（{ST[rp]['mae']:.2f} 分）"
               f"{'少' if d2 < 0 else '多'} {abs(d2):.2f} 分。"]
    else:
        out = [f"依事先定好的規則（驗證期 MAE 最小），最終模型是{Q(fin)}：驗證期 {SV[fin]['mae']:.2f} 分、測試期 {ST[fin]['mae']:.2f} 分，"
               f"測試期比查表＋水準校正（{ST[REF]['mae']:.2f} 分）{'少' if d < 0 else '多'} {abs(d):.2f} 分"
               f"（{abs(d) / rd(ST[REF]['mae']) * 100:.0f}%）。"]
    x = ST[fin]
    if "within10" in x:
        out.append(f"換成「準確率」的說法：測試期平均誤差率（MAPE）{x['mape'] * 100:.1f}%，意思是平均每次預測，誤差約是那趟車程的 "
                   f"{x['mape'] * 100:.1f}%（白天 {x['mape_day'] * 100:.1f}%、實際會塞的格子 {x['mape_cong'] * 100:.1f}%）；"
                   f"{x['within10'] * 100:.1f}% 的格子誤差在實際行車時間的 10% 以內、"
                   f"{x['within5min'] * 100:.1f}% 在 5 分鐘以內，"
                   + (f"誤差的中位數 {x['median_ae']:.2f} 分{acc_split_text(fin, x)}；" if acc_split_text(fin, x)
                      else f"誤差的中位數只有 {x['median_ae']:.2f} 分；")
                   + "平均誤差比中位數大很多，是少數很塞的時段誤差大，把平均拉高。")
    best_t = min(ST, key=lambda m: ST[m]["mae"])
    if best_t != fin:
        out.append(f"測試期最準的是{Q(best_t)}（{ST[best_t]['mae']:.2f} 分；它在驗證期是 {SV[best_t]['mae']:.2f} 分），"
                   + ("但不能因為它測試期最準就改用它：那等於拿測試期挑模型，它的測試期分數就不再是沒看過的成績。"
                      "改用混合系統本身已經是看過單一模型測試成績之後才做的（1.4 節），差別在混合系統的權重與設定只用驗證期決定、測試期只評一次。"
                      if fin == "HYB" else
                      f"但{fin_word(fin)}只能依驗證期決定，不能看了測試期再換。"))
    ms = [m for m in ST if m in SV]
    rho = rank_corr([SV[m]["mae"] for m in ms], [ST[m]["mae"] for m in ms])
    top_v = sorted(ms, key=lambda m: SV[m]["mae"])[:3]
    top_t = sorted(ms, key=lambda m: ST[m]["mae"])[:3]
    out.append(f"各模型在驗證期與測試期的名次相關係數（Spearman）是 {rho:.2f}，"
               + ("整體排名相當一致：差的模型兩期都差、好的兩期都好；" if rho >= 0.8 else
                  "整體排名大致一致，但不完全；" if rho >= 0.5 else "兩期的排名不太一致；")
               + f"不過前三名並不相同（驗證期：{names(top_v)}；測試期：{names(top_t)}），"
               f"只有 {len(T['folds']['valid'])} 個驗證連假，用來分辨差距很小的好模型並不可靠" + rank_corr_note(ms, rho) + "。"
               if set(top_v) != set(top_t) else
               f"各模型在驗證期與測試期的名次相關係數（Spearman）是 {rho:.2f}，兩期的前三名也相同（{names(top_v)}）。")
    if all(ST[m]["mae"] < SV[m]["mae"] for m in ms):
        b0, lk = "B0_weekday", [m for m in ("B1_lookup", "B1_lookup_naive") if m in ST and m in SV]
        drop = lambda m: 1 - ST[m]["mae"] / SV[m]["mae"]                       # noqa: E731
        yv, yt = train_years("valid"), train_years("test")
        out.append(f"所有模型的測試期誤差都比驗證期低（連查表＋水準校正也從 {SV[REF]['mae']:.2f} 降到 {ST[REF]['mae']:.2f} 分），"
                   "有兩種可能的解釋："
                   f"(a) 測試期的連假比較不塞：實際 ≥ 不塞時 {CONGEST_RATIO} 倍的格子，驗證期占 {actual_cong_share('valid') * 100:.1f}%、"
                   f"測試期 {actual_cong_share('test') * 100:.1f}%"
                   + (f"；完全不用過去連假的{Q(b0)}也從 {SV[b0]['mae']:.2f} 降到 {ST[b0]['mae']:.2f} 分（少 {drop(b0) * 100:.0f}%）"
                      if b0 in ST and b0 in SV else "")
                   + f"。(b) 滾動回測越後面的 fold，訓練資料越長：驗證期每個 fold 的訓練資料約 {min(yv):.1f}～{max(yv):.1f} 年，"
                   f"測試期約 {min(yt):.1f}～{max(yt):.1f} 年（data/folds.csv 的訓練截止日減掉資料第一天）"
                   + (("；靠過去連假的查表降得比 B0 多（" + "；".join(f"{Q(m)}{SV[m]['mae']:.2f}→{ST[m]['mae']:.2f}，少 {drop(m) * 100:.0f}%" for m in lk) + "）")
                      if lk and b0 in ST and all(drop(m) > drop(b0) for m in lk) else "")
                   + "。這兩個原因分不開，所以不能拿兩期的分數互比，也不能說是模型變好了；比較模型要看同一期裡的相對差距。")
    if norm_pushes_up():
        a, b = ST["B1_lookup"], ST[REF]
        out.append(f"值得一提的是，水準校正在驗證期有幫助，在測試期反而變差（不校正 {a['mae']:.2f} 分、校正後 {b['mae']:.2f} 分）："
                   f"測試期之前的平常日比較塞，校正把連假的預測整體往上推，偏差從 {a['bias']:+.2f} 變成 {b['bias']:+.2f} 分，"
                   "但連假實際上沒有同比例變塞。可能的原因是連假的車流本來就頂到道路容量，平常日變塞不代表連假也一樣變塞。"
                   "查表＋水準校正仍是比較基準（事先依驗證期決定，不因測試期結果更換）。")
    worst = [m for m in ST if ST[m]["mae"] > ST.get("B0_weekday", {}).get("mae", 1e9)]
    if worst:
        out.append(f"比「照平常星期幾」還差的有{names(worst)}" + ("，原因見 5.2 節。" if worst == ["M1a_ols_main"] else "。"))
    return "".join(out)


def pi_method_text(fin, iv):
    """6.5 節預測區間的做法（e1_evaluate.intervals）：驗證期殘差 y − ŷ（ln 尺度）依預測的 ŷ＝ln(行車時間÷不塞時間) 用 design.pi_bins 分層，
    各層取 10%／90% 分位數。切點去掉兩端的 ±9（只是上下界），倍數＝exp(切點)。分層數和 intervals 的 quantiles 對不上就用原本的簡短說法。"""
    pb = (D.get("pi_bins") or [])
    cut = pb[1:-1]
    if len(pb) < 3 or len(iv.get("quantiles") or []) != len(pb) - 1:
        return "把驗證期的殘差（ln 尺度）依預測的塞車程度分層，取 10% 與 90% 分位數，當作 80% 預測區間。"
    who = f"{Q(fin)}驗證期" + ("（巢狀留一連假）" if fin == "HYB" else "")
    return (f"把{who}的殘差（ln 尺度）依預測的 ln(行車時間÷不塞時間) 分 {len(pb) - 1} 層"
            f"（切點 {'、'.join(f'{c:g}' for c in cut)}，約 {'、'.join(fx(math.exp(c), 2) for c in cut)} 倍），"
            "各層取 10% 與 90% 分位數，當作 80% 預測區間。")


def levels_note():
    """6.5 節：覆蓋率分層表（key pi_levels）用 design.levels（順暢／稍慢／塞／很塞）分級，和估區間的 pi_bins 切點不同，要講清楚，免得讀者以為是同一組。"""
    lv = D.get("levels") or []
    if len(lv) < 2 or len(D.get("pi_bins") or []) < 3:
        return ""
    return (f"{tref('pi_levels')} 改用 {'、'.join(f'{x[0]:g}' for x in lv[1:])} 倍分成" + "、".join(x[2].split()[0] for x in lv)
            + f" {len(lv)} 級來檢查，和估區間的切點不同。")


def pi_corridor_text(iv):
    """6.5 節：各路線的覆蓋率範圍（eval.intervals.<模型>.by_corridor）。"""
    bc = iv.get("by_corridor") or []
    if len(bc) < 2:
        return ""
    lo, hi = min(bc, key=lambda x: x["coverage"]), max(bc, key=lambda x: x["coverage"])
    return (f"，各路線從 {ri(lo['coverage'] * 100)}%（{TN[lo['corridor']]}）"
            f"到 {ri(hi['coverage'] * 100)}%（{TN[hi['corridor']]}）")


def acc_split_text(fin, x):
    """6.1 節：10% 以內、5 分鐘以內、誤差中位數這三個準確率是 24 小時一起算的；補上只看白天、只看實際會塞的格子
    （numbers.json 的 accuracy_split，r0_numbers 從 data/preds 算）。accuracy_split 的全天數字要和 eval.scores_test 對得上才寫。"""
    a = N.get("accuracy_split") or {}
    ks = ("within10", "within5min", "median_ae")
    if (a.get("model") != fin or a.get("split") != "test" or not all(k in a.get(g, {}) for g in ("all", "day", "cong") for k in ks)
            or any(abs(a["all"][k] - x[k]) > 1e-9 for k in ks)):
        return ""
    f3 = lambda g: f"{fx(g['within10'] * 100, 1)}%、{fx(g['within5min'] * 100, 1)}%、{fx(g['median_ae'], 2)} 分"   # noqa: E731
    return f"（這三個都是 24 小時一起算；只看白天是 {f3(a['day'])}，實際會塞的格子是 {f3(a['cong'])}）"


def secs(m):
    """測試期各連假訓練＋預測的總秒數（data/preds，沒有捨入；讀不到就用 numbers.json 只到小數 2 位的）。"""
    try:
        return run_sec(m)
    except (OSError, KeyError, pl.exceptions.PolarsError):
        return (COST.get(m) or {}).get("seconds")


def boot_vs_t_text():
    """6.2 節方法說明：測試期用 bootstrap、驗證期改用 t 區間的理由；測試期改用 t 區間時每個模型的分類
    （整段 < 0／跨過 0／整段 > 0）都和 bootstrap 一樣，才寫最後半句。"""
    r = PTT.get("valid_boot_over_t")
    if not r or not PVT:
        return ""
    cls = lambda lo, hi: -1 if hi < 0 else 1 if lo > 0 else 0          # noqa: E731
    tt = {x["model"]: x for x in PTT.get("test", [])}
    same = bool(PT) and all(m in tt and cls(PT[m]["ci_lo"], PT[m]["ci_hi"]) == cls(tt[m]["t_lo"], tt[m]["t_hi"]) for m in PT)
    nv = next(iter(PVT.values()))["n_hol"]
    return (f"測試期 {len(T['folds']['test'])} 個連假用這種百分位 bootstrap；驗證期只有 {nv} 個連假，bootstrap 區間會偏窄"
            f"（約只有 t 區間的{zh(ri(r * 10))}成寬；t 區間是用 t 分配算的平均差 95% 信賴區間），"
            "所以驗證期改用 t 區間（第五章與結論裡驗證期的逐連假區間都是 t 區間）"
            + ("；測試期若也改用 t 區間，每個模型的結論都一樣" if same else "") + "。")


def regret_ref_text(fin):
    """6.4 節：同樣的挑法，比較基準與 B0 的後悔值（decision_test 的 regret）；比較基準已經拿到大部分好處時才下這個結論。"""
    if REF not in DT or fin not in DT:
        return ""
    d, b, b0 = DT[fin], DT[REF], DT.get("B0_weekday")
    t = (f"同樣的挑法，查表＋水準校正是 {fx(b['regret'], 1)} 分"
         + (f"，完全不看連假的{Q('B0_weekday')}是 {fx(b0['regret'], 1)} 分" if b0 else "") + "。")
    gap = dd(b["regret"], d["regret"], 1)
    if gap > 0 and b["regret"] < 0.2 * d["regret_random"]:
        t += (f"挑出門時間這件事，照日曆查表就拿到大部分好處（{fx(b['regret'], 1)} 分），"
              f"{'混合系統' if fin == 'HYB' else fin_word(fin)}再少約 {fx(gap, 1)} 分。")
    return t


def norm_pushes_up():
    """6.1 節「水準校正在測試期把連假的預測整體往上推」那段的條件（和 t_overall 同一個判斷）：成立時別處才能引用 6.1 節。"""
    return ("B1_lookup" in ST and ST["B1_lookup"]["mae"] < ST[REF]["mae"] and SV[REF]["mae"] < SV["B1_lookup"]["mae"]
            and ST[REF]["bias"] > ST["B1_lookup"]["bias"])


def peak_floor_text(b):
    """6.4 節：查表＋水準校正的尖峰低估 b 不能當成「事前無從得知」的大小（decision_test 的 peak_bias）：
    同一種查表不做水準校正（B1_lookup）低估得更多；同樣只用 gap_days 天前資訊的模型裡，也有低估得比它少的（取低估最少的那個）。"""
    t = f"查表＋水準校正也低估 {fx(-b['peak_bias'], 1)} 分"
    raw = DT.get("B1_lookup")
    if raw and raw["peak_bias"] < b["peak_bias"]:
        t += (f"，但這個數字受水準校正影響：同一種查表不做水準校正（{Q('B1_lookup')}）是低估 {fx(-raw['peak_bias'], 1)} 分"
              + ("（水準校正把測試期的預測整體往上推，6.1 節）" if norm_pushes_up() else ""))
    less = [m for m in DT if m not in (REF, "B1_lookup") and b["peak_bias"] < DT[m]["peak_bias"] < 0]
    if less:
        m = max(less, key=lambda m: DT[m]["peak_bias"])
        t += f"；同樣只用 {D['gap_days']} 天前資訊的{Q(m)}低估 {fx(-DT[m]['peak_bias'], 1)} 分"
    return t + "。事前無從得知的部分有多大，從這些數字分不出來。"


def own_peak_gap(fin):
    """6.4 節：最終系統的尖峰比查表＋水準校正多低估超過 1 分（模型自己造成的）時，回傳顯示的差（dd，1 位小數）；否則 None。
    6.4 節和第八章共用同一個判斷。"""
    if fin not in DT or REF not in DT:
        return None
    d, b = DT[fin], DT[REF]
    return dd(-d["peak_bias"], -b["peak_bias"], 1) if d["peak_bias"] < b["peak_bias"] - 1 else None


def own_peak_limit_text():
    """第八章第一項的補充：除了事前無法預知的事件，最終系統的尖峰還有模型自己造成的低估（6.4 節的數字、6.7 節的收縮）。"""
    fin = final_model()
    g = own_peak_gap(fin)
    if g is None or not shrink_ref(fin):
        return ""
    who = "主幹 LightGBM" if fin == "HYB" else "LightGBM"
    return (f"此外，最終系統的尖峰還有模型自己造成的低估：{who} 會把查表說特別塞的格子往下修，"
            f"測試期有塞車的日子，尖峰比查表＋水準校正多低估 {g:.1f} 分（6.4、6.7 節）。")


def t_paired():
    if not PT:
        return ""
    fin = final_model()
    better = [m for m in PT if PT[m]["ci_hi"] < 0]
    worse = [m for m in PT if PT[m]["ci_lo"] > 0]
    n = next(iter(PT.values()))["n_hol"]
    out = [f"這裡的平均差是「每個連假同樣權重」，和 6.1 節按格子平均的 MAE 差不完全一樣。"
           f"{n} 個測試連假裡，平均差的 95% 信賴區間整個小於 0（比查表＋水準校正準）的有：{names(better)}；"
           f"整個大於 0（比查表＋水準校正差）的有：{names(worse)}；其餘的區間跨過 0，在這麼少的連假裡分不出高下。"]
    if fin in PT:
        x = PT[fin]
        cross = x["ci_lo"] <= 0 <= x["ci_hi"]
        out.append(f"{fin_word(fin)}{Q(fin)}平均差 {x['mean_diff']:+.2f} 分（95% 信賴區間 {ci(x['ci_lo'], x['ci_hi'])}）"
                   + ("，區間跨過 0" if cross and not near0(x['ci_lo'], x['ci_hi']) else "")
                   + (f"（6.1 節把所有格子合在一起算，是 {ST[fin]['mae']:.2f} 對 {ST[REF]['mae']:.2f} 分、差 {dd(ST[fin]['mae'], ST[REF]['mae']):+.2f}；"
                      "這裡每個連假各算一票，算法不同，所以數字不一樣）" if fin in ST and REF in ST else "")
                   + f"；{x['n_hol']} 個連假裡贏 {x['wins']} 個、輸 {x['losses']} 個"
                   + (f"、{x['n_hol'] - x['wins'] - x['losses']} 個和查表＋水準校正完全一樣" if x['n_hol'] > x['wins'] + x['losses'] else "")
                   + f"（Wilcoxon 符號等級檢定 p＝{x['wilcoxon_p']:.3f}）。"
                   if x["mean_diff"] < 0 else
                   f"{fin_word(fin)}{Q(fin)}平均差 {x['mean_diff']:+.2f} 分（95% 信賴區間 {ci(x['ci_lo'], x['ci_hi'])}），"
                   f"贏 {x['wins']} 個、輸 {x['losses']} 個連假"
                   + (f"、{x['n_hol'] - x['wins'] - x['losses']} 個和查表＋水準校正完全一樣" if x['n_hol'] > x['wins'] + x['losses'] else "")
                   + f"（Wilcoxon 符號等級檢定 p＝{x['wilcoxon_p']:.3f}）。")
    out.append(f"同時比了 {len(PT)} 個模型，個別的 p 值沒有做多重比較校正，剛好在邊緣的結果要保守看待。")
    return "".join(out)


def on_gpu(m):
    """M5、M6 實際有沒有用 GPU（沒有 GPU 的電腦會自動改用 CPU：M5 記在 env.device、M6 記在 device）。"""
    d = P.get(m) or {}
    dev = (d.get("env") or {}).get("device") if m == "M5_lstm" else d.get("device")
    return bool(dev) and str(dev).lower() != "cpu"


def dev_name(m):
    return "GPU" if on_gpu(m) else "CPU"


def cost_devices():
    """運算成本段「秒數怎麼量的」：哪些模型用 GPU。"""
    g = [n for m, n in (("M5_lstm", "LSTM"), ("M6_moe", "混合專家")) if on_gpu(m)]
    # 英文名稱和中文之間空一格（「LSTM 與混合專家用 GPU」）
    return re.sub(r"([A-Za-z0-9])([\u4e00-\u9fff])", r"\1 \2", f"{'與'.join(g)}用 GPU，其他用 CPU 8 執行緒") if g else "全部用 CPU 8 執行緒"


def gpu_timed(lg):
    """LightGBM 的 CPU／GPU 計時兩邊都跑成了（沒有 OpenCL 的電腦，GPU 那邊只記錯誤訊息）。"""
    return all("median_sec" in (lg.get(k) or {}) for k in ("cpu", "gpu"))


def t_cost():
    if not COST:
        return ""
    fin = final_model()
    c = sorted(COST.values(), key=lambda x: x["seconds"])
    lk = COST.get(REF, {})
    out = [f"秒數是 {len(T['folds']['test'])} 個測試連假「訓練＋預測」的總和（每個連假重新訓練一次），"
           f"是一次只跑一個模型時量的（{cost_devices()}）；調參時好幾個模型同時跑，調參花的時間不拿來比。"
           f"查表＋水準校正只要 {fsec(secs(REF))} 秒；最慢的是{Q(c[-1]['model'])}，{ri(c[-1]['seconds']):,} 秒。"]
    if fin in COST and lk:
        ratio = sig3(secs(fin)) / sig3(secs(REF))     # 倍數用表上顯示的秒數相除（查表取三位有效數字，0.223 秒）
        d = dd(ST[fin]["mae"], ST[REF]["mae"])
        tie = fin in PT and PT[fin]["ci_lo"] < 0 < PT[fin]["ci_hi"]
        out.append(f"{fin_word(fin)}{Q(fin)}花的時間是查表＋水準校正的 {ri(ratio):,} 倍，測試期 MAE {'少' if d < 0 else '多'} {abs(d):.2f} 分"
                   + ("（分不出高下）" if tie else "") + "。")
        mem = [m for m in (P.get("HYB") or {}).get("members", []) if m in COST]
        anc = ((P.get("HYB") or {}).get("final") or {}).get("anchor")
        if fin == "HYB" and mem and anc in COST and anc in ST:
            top = max(mem, key=lambda m: secs(m))
            own = run_sec(fin) - sum(run_sec(m) for m in mem)
            d4 = dd(ST[anc]["mae"], ST[fin]["mae"])
            sf, sa = fsec(secs(fin)), fsec(secs(anc))          # 和表 6 一樣的顯示值；「多花」＝兩個顯示值相減
            nd = max(len(x.split(".")[1]) if "." in x else 0 for x in (sf, sa))
            out.append(f"混合系統的秒數是 {len(mem)} 個成員各自訓練＋預測的總和，合成權重本身"
                       + ("不到 0.1 秒" if own < 0.05 else f"約 {own:.1f} 秒") + "；"
                       f"成員裡最花時間的是{Q(top)}（{fsec(secs(top))} 秒）；和只用"
                       + ("它" if top == anc else f"{Q(anc)}（{sa} 秒）")
                       + f"比，多花 {float(sf) - float(sa):.{nd}f} 秒，測試期 MAE {'少' if d4 > 0 else '多'} {abs(d4):.2f} 分。")
    gp = (P.get("M5_lstm") or {}).get("cpu_vs_gpu")
    if gp and "cuda" in gp:
        r = sig3(gp["cpu"]["sec_per_epoch"]) / sig3(gp["cuda"]["sec_per_epoch"])      # 用顯示的秒數相除
        r = rd(r, 1) if r >= 1 else 1 / rd(1 / r, 1)
        small = (f"模型很小（{P['M5_lstm']['valid']['n_params']:,} 個參數），每一步的計算量太少，GPU 的平行運算發揮不出來。")
        out.append(f"LSTM 在 GPU 上每個 epoch {fsec(gp['cuda']['sec_per_epoch'])} 秒、CPU（{gp['torch_threads']} 執行緒）{fsec(gp['cpu']['sec_per_epoch'])} 秒，"
                   + (f"GPU 快 {r:.1f} 倍。" if r >= 3 else f"GPU 只快 {r:.1f} 倍：{small}" if r >= 1 else f"GPU 反而慢 {1 / r:.1f} 倍：{small}"))
    lg = (P.get("M4_lgbm") or {}).get("gpu")
    if lg and gpu_timed(lg):
        g2, c2 = rd(lg["gpu"]["median_sec"]), rd(lg["cpu"]["median_sec"])               # 顯示到小數 2 位，倍數用顯示值相除
        r = g2 / c2
        r = rd(r, 1) if r >= 1 else 1 / rd(1 / r, 1)
        out.append(f"LightGBM 也試了 GPU 版（OpenCL）：在 2027 春節這一折（{lg['cpu']['n_rows']:,} 列、{lg['cpu']['n_trees']:,} 棵樹）種樹，"
                   f"GPU 要 {g2:.2f} 秒、CPU 8 執行緒 {c2:.2f} 秒（各跑 {lg['repeats']} 次取中位數），"
                   + (f"GPU 反而慢 {r:.1f} 倍，所以正式用 CPU 版。資料只有 {lg['cpu']['n_rows'] / 1e4:.0f} 萬列，"
                      "GPU 版（OpenCL、雙精度）搬資料與啟動的固定成本，很可能比建直方圖省下的時間還多。"
                      if r > 1 else f"GPU 快 {1 / r:.1f} 倍。"))
    return "".join(out)


def t_cost_short():
    if not COST:
        return []
    fin = final_model()
    lk = COST.get(REF, {})
    out = [f"查表：{lk.get('seconds', 0):.1f} 秒，MAE {ST[REF]['mae']:.2f}"]
    for m in ("M4_lgbm", "M5_lstm", "M6_moe"):
        if m in COST and m in ST:
            out.append(f"{Q(m)}：{ri(COST[m]['seconds']):,} 秒，MAE {ST[m]['mae']:.2f}")
    if fin in COST and fin not in ("M4_lgbm", "M5_lstm", "M6_moe", REF):
        out.append(f"{Q(fin)}（最終）：{ri(COST[fin]['seconds']):,} 秒，MAE {ST[fin]['mae']:.2f}")
    lg = (P.get("M4_lgbm") or {}).get("gpu")
    if lg and gpu_timed(lg) and lg["gpu"]["median_sec"] > lg["cpu"]["median_sec"]:
        out.append(f"LightGBM 的 GPU 版反而比 CPU 慢 {lg['gpu']['median_sec'] / lg['cpu']['median_sec']:.1f} 倍 → 用 CPU")
    return out


def md(d):
    return f"{int(d[5:7])}/{int(d[8:10])}"


def dates_short(ds):
    """['2026-10-23', '2026-10-24'] → 「2026-10-23、24」（同年同月只寫第一個的年月）。"""
    if not ds:
        return ""
    same = all(d[:7] == ds[0][:7] for d in ds)
    return "、".join([ds[0]] + [d[8:] if same else d for d in ds[1:]])


def until_text(d):
    """'2024-12-31' → 「2024 年底」，其他日期原樣。"""
    return f"{d[:4]} 年底" if d.endswith("-12-31") else d


def skew_text(dist, g0, g2):
    """2.3 節的偏態：取對數是設計決定，依據用測試期以前的資料（和 2.4、2.5 同一條規則）；全期的數字放括號對照。"""
    sk, sp = dist["skew"], dist.get("skew_pre_test")
    if not sp:
        return (f"這個比值的分布嚴重右偏（偏態係數：{g0} {fx(sk[0]['ratio'], 1)}、{g2} {fx(sk[2]['ratio'], 1)}），"
                f"取對數之後降到 {fx(sk[0]['log'], 1)}、{fx(sk[2]['log'], 1)}。")
    until = dist.get("pre_test_until") or EDA.get("corr_until") or D["ff_until"]
    return (f"這個比值的分布嚴重右偏（只用 {until_text(until)}以前、測試期之前的資料：偏態係數{g0} {fx(sp[0]['ratio'], 1)}、"
            f"{g2} {fx(sp[2]['ratio'], 1)}），取對數之後降到 {fx(sp[0]['log'], 1)}、{fx(sp[2]['log'], 1)}"
            f"（用到 {D['last_day']} 的全期資料是 {fx(sk[0]['ratio'], 1)}、{fx(sk[2]['ratio'], 1)} → "
            f"{fx(sk[0]['log'], 1)}、{fx(sk[2]['log'], 1)}，結論相同）。")


def rng(hs):
    """表格用的精簡寫法（r1_forecast.ranges 的樣式，只留最後一個「時」）：[2, 8] → 「2、8時」；[9, 10, 11] → 「9–11時」。"""
    return ranges(hs).replace("時", "") + "時" if hs else "—"


def day_cong(x):
    """白天（6～21 時出發，和表格、最快最慢時刻的範圍一致）至少有一個時刻會塞。"""
    return any(bt.DAY_HOURS[0] <= h <= bt.DAY_HOURS[1] for h in x["cong_hours"])


def tip(x):
    """「0～1、9～23 時出發會塞，2、8 時是邊緣（可能已經塞了），3～7 時出門比較順」；那天沒有會塞的時刻 → 空字串。
    三段直接用 r1_forecast 存的整點清單（cong_hours／edge_hours／calm_hours，0～23 時，含頭含尾）。"""
    if not x["cong_hours"]:
        return ""
    t = f"{hrs(x['cong_hours'])}出發會塞"
    if x["edge_hours"]:
        t += f"，{hrs(x['edge_hours'])}是邊緣（可能已經塞了）"
    return t + (f"，{hrs(x['calm_hours'])}出門比較順" if x["calm_hours"] else "，沒有比較順的時段")


def reco_of(code, date):
    return next((x for x in FC.get("reco") or [] if x["corridor"] == code and x["date"] == date), None)


@lru_cache(maxsize=None)
def actual_cong_hours(code, date):
    """某條路線某一天實際 ≥ 塞車門檻的出發整點（資料表的實際值）。"""
    d = bt.table().filter((pl.col("corridor").cast(pl.Utf8) == code) & (pl.col("date") == dt.date.fromisoformat(date)))
    return tuple(sorted(int(h) for h, t, f in zip(d["hour"], d["tt"], d["ff"]) if t is not None and t >= CONGEST_RATIO * f))


@lru_cache(maxsize=None)
def last_workday(date):
    """date 是不是「連假前最後一個上班日」：當天不放假、是週一到週五，隔天是連假（資料表的辦公日曆欄位）。"""
    d0 = dt.date.fromisoformat(date)
    cal = bt.table().filter(pl.col("date").is_in([d0, d0 + dt.timedelta(days=1)])).select("date", "holiday", "is_off").unique("date")
    g = {r["date"]: r for r in cal.iter_rows(named=True)}
    a, b = g.get(d0), g.get(d0 + dt.timedelta(days=1))
    return bool(a and b and a["holiday"] is None and not a["is_off"] and d0.weekday() < 5 and b["holiday"] is not None)


KEY_CORR = (("N1_TPE_TXG", "國 1 南下（五股→台中）"), ("N1_TXG_TPE", "國 1 北上（台中→五股）"),
            ("N5_TPE_ILA", "國 5 南下（南港→頭城）"), ("N5_ILA_TPE", "國 5 北上（羅東→南港）"))


def vs2024_suspect():
    """和 2024 同一天差最多的那一格，如果歷年「收假前同一天」的實際值顯示它跟農曆位置有關，回傳 (格, 同位置年份, 其他年份)。"""
    v = FC.get("vs_2024") or {}
    x = v.get("top")
    if not x or not x.get("history"):
        return None
    same = [h for h in x["history"] if h["festival_offset"] == x["festival_offset"]]
    other = [h for h in x["history"] if h["festival_offset"] != x["festival_offset"]]
    if same and other and min(h["peak_tt"] for h in same) > x["worst_hi"] and max(h["peak_tt"] for h in other) < x["worst_tt"] + 5:
        return x, same, other
    return None


SHORT = {"B1_lookup": "查表（農曆對齊）", "B1_lookup_norm": "查表＋水準校正", "B1_lookup_naive": "B1 查表（連假第幾天）",
         "M1b_ridge": "M1b", "M2_knn": "KNN", "M3_kmeans": "k-means", "M4_lgbm": "M4", "M5_lstm": "M5", "M6_moe": "M6",
         "ENS": "前三名平均"}


def keyed_models():
    """用查表位置鍵的模型：查表本身、M1b（位置鍵虛擬變數），以及選定設定是「修正查表值」的 M4、M5、M6（前三名平均不算在內）。"""
    out = ["B1_lookup", "B1_lookup_norm"]
    if ((P.get("M1b_ridge") or {}).get("best") or {}).get("keys"):
        out.append("M1b_ridge")
    if ((P.get("M4_lgbm") or {}).get("final_cfg") or {}).get("variant") == "resid":
        out.append("M4_lgbm")
    if (((P.get("M5_lstm") or {}).get("best") or {}).get("cfg") or {}).get("target") == "resid":
        out.append("M5_lstm")
    if ((P.get("M6_moe") or {}).get("best") or {}).get("mode") == "resid":
        out.append("M6_moe")
    return out


def key_split(x):
    """(用查表位置鍵的模型, 不用的模型)；只有前者全部低於後者、而且那一天的鍵是「最後一天」時才回傳，否則 None。"""
    bm = x.get("by_model") or {}
    keyed = [m for m in keyed_models() if m in bm]
    unkeyed = [m for m in ("B1_lookup_naive", "M3_kmeans", "M2_knn") if m in bm]
    if x.get("pos_key") != "last" or not keyed or not unkeyed or max(bm[m] for m in keyed) >= min(bm[m] for m in unkeyed):
        return None
    return keyed, unkeyed


def key_cause(x):
    """那一格偏低是不是位置鍵造成的：用這套鍵的模型都偏低、不用的都比較高時，說明原因與為什麼不改。"""
    bm = x.get("by_model") or {}
    ks = key_split(x)
    if not ks:
        return f"2027 年和前者一樣，但這種年份只有 {sum(1 for h in x['history'] if h['festival_offset'] == x['festival_offset'])} 個；"
    keyed, unkeyed = ks
    f = lambda ms: "、".join(f"{SHORT.get(m, m)} {ri(bm[m])}" for m in ms)
    tst = [h for h in x["history"] if h["festival_offset"] == x["festival_offset"] and h["hol_ref"] in T["folds"]["test"]]
    extra = [m for m in ("M1a_ols_main",) if m in bm and bm[m] < min(bm[u] for u in unkeyed)]
    return ("原因在對齊方式：查表把春節的最後一天不管落在初幾，一律對齊成「收假最後一天」，查出來的白天最高只有 "
            f"{ri(bm['B1_lookup'])} 分；建在查表上的模型（{f([m for m in keyed if not m.startswith('B1')])} 分）都跟著偏低"
            + (f"，用「最後一天」當特徵的主效應迴歸 M1a（{ri(bm['M1a_ols_main'])} 分）也一樣" if extra else "")
            + f"。照連假第幾天對齊的{Q('B1_lookup_naive')}是 {ri(bm['B1_lookup_naive'])} 分，找日曆上相似日子的 KNN、k-means 是 "
            f"{ri(min(bm['M2_knn'], bm['M3_kmeans']))}～{ri(max(bm['M2_knn'], bm['M3_kmeans']))} 分"
            + (f"（完全不看連假的 B0 是 {ri(bm['B0_weekday'])} 分）" if "B0_weekday" in bm else "")
            + "。這個對齊方式的想法是最後一天的車潮由「收假」決定，"
            "但上面的歷年資料顯示春節還要看落在初幾。要修正得改位置鍵、重跑全部模型；測試期已經看過"
            + (f"（{'、'.join(hn(h['hol_ref']) for h in tst)}正好也是{x['day_label']}收假）" if tst else "")
            + "，現在改等於看了答案再改設計，所以模型與測試成績都維持原設計；下面另外做事後檢查。")


def end_label(dte):
    return "收假最後一天" if dte == 0 else f"收假前 {dte} 天"


def t_vs2024():
    v = FC.get("vs_2024") or {}
    if not v:
        return []
    x = v["top"]
    out = [f"行車時間的大小也和 2024 年同一天比：連假期間 {v['n']} 個（路線, 日），預測的白天最塞值和 2024 年實際的差距中位數 "
           f"{v['median_abs_diff']:.1f} 分（{v['median_abs_rel'] * 100:.0f}%）；其中 {v['lower_than_2024']} 個比 2024 年低"
           f"（這 {v['lower_than_2024']} 個平均低 {-v['mean_lower']:.1f} 分；全部 {v['n']} 個平均 {v['mean_diff']:+.1f} 分），和回測裡尖峰偏低的方向一致。"
           f"差最多的是{x['name']} {md(x['date'])}（{x['day_label']}，{end_label(x['days_to_end'])}）：預測約 {ri(x['worst_tt'])} 分"
           f"（80% 區間 {ri(x['worst_lo'])}～{ri(x['worst_hi'])} 分），2024 年同一天實際 {ri(x['peak_tt_2024'])} 分。"]
    sp = vs2024_suspect()
    if sp:
        x, same, other = sp
        yrs = lambda hs: "、".join(h["hol_ref"][:4] for h in hs)
        vals = "、".join(f"{ri(h['peak_tt'])}" for h in same)
        later = "、".join(dict.fromkeys(h["day_label"] for h in sorted(other, key=lambda h: h["festival_offset"])))
        out[-1] += (f"歷年{end_label(x['days_to_end'])}的白天最塞值：落在{x['day_label']}的 {yrs(same)} 年是 {vals} 分，"
                    f"落在{'更晚' if all(h['festival_offset'] > x['festival_offset'] for h in other) else '其他日子'}（{later}）的 {yrs(other)} 年只有 "
                    f"{ri(min(h['peak_tt'] for h in other))}～{ri(max(h['peak_tt'] for h in other))} 分。"
                    + key_cause(x) + f"連 80% 區間都沒有涵蓋 {yrs(same)} 年的值，這一天很可能低估。")
        out += t_last_alt(x, same)
        xr = reco_of(x["corridor"], x["date"])
        y27 = next((a for a in last_alt()[0] or [] if a["corridor"] == x["corridor"]), None)
        good = [h for h in (xr or {}).get("near_hours", []) if h in xr["calm_hours"]]
        if xr and good:
            sh = (y27 or {}).get("split_hourly")
            out.append(f"**要走 {md(x['date'])} {x['name']}的人**：這天模型猜 {ri(x['worst_tt'])} 分，"
                       f"但同樣{x['day_label']}收假的 {yrs(same)} 年要 {vals} 分；要走這天，請照往年抓時間，"
                       f"或早上 {hrs(good)}出門（約 {ri(xr['best_tt'])} 分"
                       + (f"；分初幾的查表在這{'兩' if len(good) == 2 else '幾'}個時刻也只有 {'、'.join(str(ri(sh[h])) for h in good)} 分" if sh else "")
                       + "）。")
    return out


def t_vs2024_pre():
    """連假前後（不在連假內）的日子也和 2024 年同一天比（r1_forecast 的 vs_2024_pre），連假前最後一個上班日另外給建議。"""
    pre, rec = FC.get("vs_2024_pre") or [], FC.get("reco") or []
    if not pre or not rec:
        return []
    hol = sorted(x["date"] for x in rec if x["in_holiday"])
    days = sorted({p["date"] for p in pre})
    nb, na = sum(d < hol[0] for d in days), sum(d > hol[-1] for d in days)
    top = pre[:5]                                   # r1 已依「預測－2024 實際」由小到大排好：低估最多的在前面
    gap = lambda p: ri(p["worst_tt"]) - ri(p["peak_tt_2024"])                     # noqa: E731
    out = [f"**連假前後的日子也和 2024 年比**：上面只比連假期間；窗口裡不在連假內的日子（連假前 {nb} 天、收假後 {na} 天）共 {len(pre)} 個（路線, 日），"
           "同樣拿預測的白天最塞值和 2024 年同一個「距初一幾天」的實際白天最塞值比。2024 春節在驗證期，所以也列出混合系統當時"
           "（巢狀留一連假，權重沒用到 2024 春節）對 2024 年那一天的預測。"
           f"{len(pre)} 個裡有 {sum(p['d'] < 0 for p in pre)} 個比 2024 年低，差距中位數 "
           f"{_median([abs(p['d']) for p in pre]):.1f} 分；差最多的 {len(top)} 個是"
           + "；".join(f"{p['name']} {md(p['date'])}（週{p['weekday']}，{p['day_label']}）預測 {ri(p['worst_tt'])} 分、2024 年 {ri(p['peak_tt_2024'])} 分（{gap(p):+d}）"
                       for p in top) + "。"]
    focus = lastwork_focus()
    if focus:
        f0 = focus[0]
        both = "兩" if len(focus) == 2 else str(len(focus))
        t = (f"差最多的{both}個都在 {md(f0['date'])}（週{f0['weekday']}），也就是**連假前最後一個上班日**："
             + "、".join(f"{p['name']} {p['worst_hour']} 時出發預測約 {ri(p['worst_tt'])} 分" for p in focus)
             + f"；2024 年同一天（{md(f0['date_2024'])}，同樣是連假前最後一個上班日）實際是 "
             + "、".join(f"{ri(p['peak_tt_2024'])}" for p in focus) + " 分。"
             "這不是 2027 年才有的偏差：混合系統當時對 2024 年這一天的預測也只有 "
             + "、".join(f"{ri(p['valid_pred_2024'])}" for p in focus) + " 分，同樣低了 "
             + "、".join(f"{ri(p['peak_tt_2024']) - ri(p['valid_pred_2024'])}" for p in focus) + " 分。"
             + ("2027 年的日曆排法和 2024 年一樣，這天下午的預測可能偏低。" if cny_layout() else "這天下午的預測可能偏低。"))
        tips = []
        for p in focus:
            xr = reco_of(p["corridor"], p["date"])
            if not xr or not xr["calm_hours"]:
                continue
            a24 = actual_cong_hours(p["corridor"], p["date_2024"])
            over = [h for h in xr["calm_hours"] if h in a24]
            safe = [h for h in xr["calm_hours"] if h not in a24]
            tips.append(f"{p['name']}照模型是 {hrs(xr['calm_hours'])}出門比較順"
                        + (f"（{hrs(xr['edge_hours'])}是邊緣）" if xr["edge_hours"] else "")
                        + (f"，但 2024 年同一天 {hrs(over)}實際已經塞了，保守一點抓 {hrs(safe)}" if over and safe else
                           "，2024 年同一天這些時段實際也沒有塞" if not over else ""))
        if tips:
            t += "這天出門的話，建議挑比較順的時段：" + "；".join(tips) + "。"
        out.append(t)
    return out


def lastwork_focus():
    """vs_2024_pre 裡低估最多的前 5 個，如果最多的那個落在「連假前最後一個上班日」（2024 年對照的那天也是），
    回傳前 5 個裡同一天、有 2024 年驗證期預測的那幾個；否則 []。"""
    top = (FC.get("vs_2024_pre") or [])[:5]
    if not top or not (last_workday(top[0]["date"]) and last_workday(top[0]["date_2024"])):
        return []
    return [p for p in top if p["date"] == top[0]["date"] and p.get("valid_pred_2024") is not None]


def _median(v):
    s = sorted(v)
    n = len(s)
    return (s[n // 2] + s[(n - 1) // 2]) / 2


def last_alt():
    """r1 的事後檢查：(2027 各路線, 測試期春節檢查)；沒有就 (None, None)。"""
    a = FC.get("last_day_alt") or {}
    return (a.get("y2027"), a.get("test_check")) if a.get("y2027") else (None, None)


def t_last_alt(x, same):
    """春節最後一天分不分初幾的事後檢查：2027 的兩種估計、放回測試期的結果、實際值落在哪裡。"""
    y27, chk = last_alt()
    if not y27 or not chk:
        return []
    # 用顯示的整數分鐘相減：分初幾之後比模型高 5 分以上（up）、低 5 分以上（down）
    moved = [r for r in y27 if ri(r["split"]) - ri(r["official"]) >= 5]
    down = [r for r in y27 if ri(r["split"]) - ri(r["official"]) <= -5]
    same_chk = [c for c in chk if c["festival_offset"] == x["festival_offset"]]
    worse = all(c["mae_split"] > c["mae_pooled"] for c in chk)
    two = lambda rs: "、".join(f"{r['name']} {ri(r['split'])} 分（模型 {ri(r['official'])}）" for r in rs)   # noqa: E731
    txt = ("**事後檢查（看過測試期才做，不拿來換模型）**：把春節最後一天再按初幾分開查表，"
           f"2027 年 {md(x['date'])} 的白天最塞值會變成" + two(moved)
           + (f"；反而比模型低 5 分以上的是{two(down)}" if down else "")
           + "；其他路線差不到 5 分。")
    txt += ("但同樣的改法放回測試期（只看最後一天，比的是分與不分初幾的兩種查表，不是混合系統），" + "、".join(
        f"{hn(c['holiday'])}（{c['day_label']}收假）最後一天的平均誤差從 {c['mae_pooled']:.2f} 分變成 {c['mae_split']:.2f} 分" for c in chk)
        + ("，反而都變差：同初幾的前例只有一、兩年，查出來的值很吵，所以不能說分初幾就比較準。" if worse else "。"))
    if same_chk:
        c = same_chk[0]
        ids = {r["corridor"] for r in moved}
        per = [r for r in c["by_corridor"] if r["corridor"] in ids]
        between = [r for r in per if min(r["pooled"], r["split"]) <= r["actual"] <= max(r["pooled"], r["split"])]
        top = next((r for r in per if r["corridor"] == x["corridor"]), None)
        if per and len(between) == len(per) and top:
            two = f"（不分初幾 {ri(top['pooled'])} 分、分初幾 {ri(top['split'])} 分）"
            txt += (f"{hn(c['holiday'])}最後一天，{top['name']}的實際尖峰（{ri(top['actual'])} 分）落在兩種估計{two}之間；目前只有這一個例子。"
                    if len(per) == 1 else
                    f"{hn(c['holiday'])}最後一天，這 {len(per)} 條路線的實際尖峰都落在兩種估計之間"
                    f"（例如{top['name']}：實際 {ri(top['actual'])} 分，兩種估計{two}）；同初幾收假的例子目前只有這一年。")
    return [txt]


@lru_cache(maxsize=None)
def cny_layout():
    """2027 春節的放假排法和 2024 春節一樣嗎：比「第一天星期幾、第一天是距初一幾天、放幾天」。
    2027 讀 calendar.cny_2027 與 forecast.reco，2024 讀資料表（hol_ref＝2024春節、holiday_day 不是空的）。
    一樣就回傳 (星期幾, 第一天的叫法, 天數)，例如 ("四", "小年夜", 7)；不一樣回 None。"""
    c27 = C.get("cny_2027") or {}
    rec = {x["date"]: x for x in FC.get("reco") or []}
    s27 = c27.get("start")
    if not s27 or s27 not in rec:
        return None
    d = (bt.table().filter((pl.col("hol_ref") == "2024春節") & pl.col("holiday_day").is_not_null())
         .select("date", "festival_offset", "holiday_len").unique().sort("date"))
    if d.is_empty():
        return None
    a = (dt.date.fromisoformat(s27).weekday(), rec[s27]["festival_offset"], c27["days"])
    b = (d["date"][0].weekday(), int(d["festival_offset"][0]), int(d["holiday_len"][0]))
    return (rec[s27]["weekday"], rec[s27]["day_label"], c27["days"]) if a == b else None


def relay_limit_text():
    """第八章：預測的是接力法的不停車行車時間，不含進服務區休息。直達車中位數比接力法多幾分（eda.relay_validation 的
    p50_minus_relay，同一條線兩個方向取範圍、ri 取整；取整後不到 1 分的線不列）。"""
    rv = EDA.get("relay_validation") or {}
    lines = {}
    for code, x in rv.items():
        a, b = code.split("_")[1:]
        far = b if a == "TPE" else a
        south = f"{code.split('_')[0]}_TPE_{far}"
        lines.setdefault((code.split("_")[0], south), []).append(ri(x["p50_minus_relay"]))
    roads = {}
    for road, _ in lines:
        roads[road] = roads.get(road, 0) + 1
    items = []
    for (road, south), v in lines.items():
        if min(v) < 1:
            continue
        nm = f"國 {road[1:]}" + (f" {TN[south].split('→')[1]}線" if roads[road] > 1 else "")
        lo, hi = min(v), max(v)
        items.append((lo, f"{lo}～{hi}" if lo != hi else f"{lo}", nm))
    if not items:
        return ""
    items.sort()
    return ("**預測的是不停車的行車時間**：目標用路段接力法（3.3 節），不含進服務區休息。實際走完全程的車，中位數比接力法多約 "
            + "、".join(f"{v} 分（{nm}）" for _, v, nm in items)
            + f"（{tref('relay')}）；中途要休息的人，實際車程會比第七章的數字長。")


def cny2024_in_train():
    """第七章對照 2024 春節時的提醒：2024 春節在 2027 模型的訓練資料裡（日期早於資料最後一天），所以是樣本內的對照。"""
    ds = [x["date_2024"] for x in FC.get("reco") or [] if x.get("date_2024")]
    return "2024 春節也是訓練資料，這是樣本內的對照" if ds and max(ds) <= D["last_day"] else ""


def keyday_text(fin):
    """圖 17（fc_02_keydays）的說明。f1_figures.keyday_picks：KEYDAY_CODES 每條路線畫第四章歷年平均最塞的那一天（eda.cny_peak_cell）。
    灰線是 2024 同一天的實際值，2024 春節在 2027 模型的訓練資料裡（樣本內）。白天（bt.DAY_HOURS）有 2024 實際高於 80% 區間上緣的路線，
    寫出那一段：從高出區間的時刻往前後延伸，2024 實際比預測多出的分鐘（ri）大於「差不多」的門檻 max(near_min, near_pct × 預測) 的連續時刻。
    白天以外，2024 實際高出區間上緣超過同一個門檻（以上緣計）的時刻也列出來；預測沒到塞車門檻、2024 卻有，就直說。
    數字讀 results/forecast/cny2027_hourly.csv（tt_hat、hi、tt_2024）。"""
    pk = EDA.get("cny_peak_cell") or {}
    rec = FC.get("reco") or []
    if not rec or not all((pk.get(c) or {}).get("day") for c in KEYDAY_CODES):
        return ""
    roads = {}
    for c in KEYDAY_CODES:
        roads.setdefault(c.split("_")[0], []).append(("北上" if c.endswith("_TPE") else "南下") + pk[c]["day"])
    out = (f"{fref('fc_02_keydays')} 每條路線畫的是第四章歷年平均最塞的那一天（"
           + "；".join(f"國 {r[1:]} " + "、".join(v) for r, v in roads.items()) + "）")
    worst = {c: max((x for x in rec if x["corridor"] == c and x["in_holiday"]), key=lambda x: x["worst_tt"])["day_label"]
             for c in KEYDAY_CODES}
    if any(worst[c] != pk[c]["day"] for c in KEYDAY_CODES):
        out += f"，不一定是 2027 預測最塞的那天（見{tref('fc_south')}、{tref('fc_north')}）"
    out += "。"
    ins = cny2024_in_train()
    if ins:
        out += "灰線是 2024 年同一天的實際值；2024 春節也在 2027 模型的訓練資料裡，兩條線接近只表示模型沿用了相似年的形狀，不代表預測準。"
    try:
        h = pl.read_csv(RESULTS / "forecast" / "cny2027_hourly.csv", try_parse_dates=True)
    except OSError:
        return out
    off = {x["day_label"]: x["festival_offset"] for x in rec}
    d0, d1 = bt.DAY_HOURS
    night, said = [], False
    for c in KEYDAY_CODES:
        z = {r["hour"]: r for r in h.filter((pl.col("corridor") == c) & (pl.col("festival_offset") == off[pk[c]["day"]]))
             .iter_rows(named=True) if r["tt_2024"] is not None}
        nk = [k for k in sorted(z) if not d0 <= k <= d1
              and z[k]["tt_2024"] - z[k]["hi"] > max(D["near_min"], D["near_pct"] * z[k]["hi"])]
        if nk:
            night.append((c, z, nk))
        big = lambda k: (k in z and d0 <= k <= d1                                                   # noqa: E731
                         and ri(z[k]["tt_2024"] - z[k]["tt_hat"]) > max(D["near_min"], D["near_pct"] * z[k]["tt_hat"]))
        above = [k for k in range(d0, d1 + 1) if k in z and z[k]["tt_2024"] > z[k]["hi"] and big(k)]
        if not above:
            continue
        lo, hi = min(above), max(above)
        while big(lo - 1):
            lo -= 1
        while big(hi + 1):
            hi += 1
        if any(not big(k) for k in range(lo, hi + 1)):
            continue
        gap = [ri(z[k]["tt_2024"] - z[k]["tt_hat"]) for k in range(lo, hi + 1)]
        ab = "、".join(f"{k} 時" for k in above)
        slight = all(z[k]["tt_2024"] - z[k]["hi"] < 0.05 * z[k]["hi"] for k in above)
        out += (f"{TN[c]}{pk[c]['day']} {hrs(list(range(lo, hi + 1)))}，2024 年實際比預測多 "
                + (f"{min(gap)}～{max(gap)}" if min(gap) != max(gap) else f"{gap[0]}") + " 分，"
                + f"{ab}{'略' if slight else ''}高於 80% 區間上緣（"
                + "、".join(f"{fx(z[k]['tt_2024'], 1)} 對 {fx(z[k]['hi'], 1)} 分" for k in above) + "）"
                + ("，和 6.4 節尖峰偏低的方向一致" if fin in DT and DT[fin]["peak_bias"] < 0 else "") + "。")
        said = True
    for i, (c, z, nk) in enumerate(night):
        calm = all(z[k]["tt_hat"] < CONGEST_RATIO * z[k]["ff"] <= z[k]["tt_2024"] for k in nk)
        eg = [k for k in nk if z[k]["edge"]]                  # 預測不到 1.3 倍、但被邊緣規則標出來的整點（和表 9「邊緣」同一欄）
        cm = [k for k in nk if not z[k]["edge"]]
        calm_txt = ("；預測這時已經不塞，2024 年還在塞" if not eg else
                    f"；預測 {hrs(eg)}是邊緣（可能已經塞了）" + (f"、{hrs(cm)}不塞" if cm else "")
                    + "，2024 年" + (f"{zh(len(nk))}個時刻都" if len(nk) > 1 else "") + "還在塞")
        out += (("夜間還有" if i else "夜間另有" if said else "夜間有") + f"{TN[c]}{pk[c]['day']}"
                + ("凌晨" if all(k < d0 for k in nk) else "") + f" {hrs(nk)}：2024 年實際 "
                + "、".join(fx(z[k]["tt_2024"], 1) for k in nk) + " 分，80% 區間上緣只有 "
                + "、".join(fx(z[k]["hi"], 1) for k in nk) + " 分"
                + (calm_txt if calm else "") + "。")
    return out


def worst_2024(code):
    """2024 春節（連假期間）這條路線哪一天最塞：forecast.reco 的 peak_tt_2024（2024 同一天的實際尖峰）最大的那天。"""
    hol = [x for x in FC.get("reco") or [] if x["corridor"] == code and x["in_holiday"] and x.get("peak_tt_2024") is not None]
    return max(hol, key=lambda x: x["peak_tt_2024"])["day_label"] if hol else None


def y24_note(code, lab, w, w24):
    """第七章：2024 年最塞的日子（w24）和 2027 預測最塞的日子（w）不一樣時，列出 2024 年這兩天的尖峰是不塞時的幾倍
    （forecast.reco 的 peak_tt_2024 ÷ ff），以及同方向幾條路線 2024 年也是 w24 最塞。"""
    rows = {x["day_label"]: x for x in FC.get("reco") or [] if x["corridor"] == code}
    a, b = rows.get(w24), rows.get(w["day_label"])
    if not (a and b and a.get("peak_tt_2024") and b.get("peak_tt_2024")):
        return ""
    north = code.endswith("_TPE")
    same = sorted({x["corridor"] for x in FC.get("reco") or [] if x["corridor"].endswith("_TPE") == north})
    k = sum(worst_2024(c) == w24 for c in same)
    return (f"（{TN[code]} 2024 年{w24} {fx(a['peak_tt_2024'] / a['ff'], 2)} 倍、{w['day_label']} {fx(b['peak_tt_2024'] / b['ff'], 2)} 倍；"
            f"{lab} {len(same)} 條有 {k} 條是{w24}）")


def cny_peak_shift_text():
    """第七章國 1 段：第四章的歷年平均（eda.cny_peak_cell）南下、北上最塞的日子，和 2027 預測最塞的日子不一樣時，
    說明 2027 這兩天各自預測多少（差幾分用顯示的整數相減），以及 2024 年（同樣排法）連假裡最塞的是哪天。"""
    pc, rec = EDA.get("cny_peak_cell") or {}, FC.get("reco") or []
    lay = cny_layout()
    pairs = []
    for code, lab in (("N1_TPE_TXG", "南下"), ("N1_TXG_TPE", "北上")):
        rows = [x for x in rec if x["corridor"] == code]
        h = (pc.get(code) or {}).get("day")
        if not rows or not h:
            return ""
        w = max(rows, key=lambda x: x["worst_tt"])
        o = hist_peak_row(code)
        if not o:
            return ""
        w24 = worst_2024(code)
        pairs.append((code, lab, h, o, w, w24))
    if all(w["day_label"] == h for _, _, h, _, w, _ in pairs):
        return ""
    t = "第四章的歷年平均是" + "、".join(f"{lab}{h}" for _, lab, h, *_ in pairs) + "最塞"
    same24 = [(lab, w) for _, lab, h, o, w, w24 in pairs if w["day_label"] != h and w24 == w["day_label"]]
    diff24 = [(code, lab, w, w24) for code, lab, h, o, w, w24 in pairs if w["day_label"] != h and w24 and w24 != w["day_label"]]
    if lay and (same24 or diff24):
        t += (f"；2027 年和 2024 年一樣週{lay[0]}{lay[1]}開始放、放 {lay[2]} 天，2024 年連假裡"
              + "、".join(f"{lab}也是{w['day_label']}最塞" for lab, w in same24)
              + ("，" if same24 and diff24 else "")
              + "，".join(f"{lab}{'卻是' if same24 else '是'}{w24}" + ("" if same24 else "最塞") + y24_note(code, lab, w, w24)
                         for code, lab, w, w24 in diff24))
    t += "。"
    parts = []
    for _, lab, h, o, w, _ in pairs:
        if w["day_label"] == h:
            continue
        gap = ri(w["worst_tt"]) - ri(o["worst_tt"])
        pm = "下午" if 12 <= o["worst_hour"] <= 18 else ""
        if o["worst_hour"] == w["worst_hour"]:
            s_ = f"{lab}{h} {ri(o['worst_tt'])} 分、{w['day_label']} {ri(w['worst_tt'])} 分"
        else:
            s_ = (f"{lab}{h} {o['worst_hour']} 時預測 {ri(o['worst_tt'])} 分、{w['day_label']} {w['worst_hour']} 時 {ri(w['worst_tt'])} 分，"
                  f"只差 {gap} 分")
        s_ += (f"，{h}{pm}一樣很塞" if o["worst_hour"] != w["worst_hour"] and gap <= 0.1 * ri(w["worst_tt"]) else
               "，本來就差不多" if near_worst(o, w) else "")
        parts.append(s_)
    return t + ("2027 " + "；".join(parts) + "。" if parts else "")


def t_forecast():
    rec = FC.get("reco") or []
    if not rec:
        return ""
    out = []
    for code, lab in KEY_CORR:
        rows = [x for x in rec if x["corridor"] == code]
        cong = [x for x in rows if day_cong(x)]
        w = max(rows, key=lambda x: x["worst_tt"])
        tp = f"這一天 {tip(w)}；" if tip(w) else ""
        out.append(f"**{lab}**：預測白天會塞的有 {len(cong)} 天（{'、'.join(x['day_label'] for x in cong) or '無'}）。"
                   f"最塞的是 {md(w['date'])}（{w['day_label']}）{w['worst_hour']} 時出發，約 {ri(w['worst_tt'])} 分"
                   f"（80% 區間 {ri(w['worst_lo'])}～{ri(w['worst_hi'])} 分；不塞時約 {ri(w['ff'])} 分）。{tp}"
                   f"白天最快的是 {w['best_hour']} 時"
                   + ("（邊緣，可能已經塞了）" if w["best_hour"] in w["edge_hours"] else "")
                   + f"，約 {ri(w['best_tt'])} 分，比最塞的時刻少 {ri(w['worst_tt']) - ri(w['best_tt'])} 分。")
        if code == "N1_TXG_TPE" and (sh := cny_peak_shift_text()):
            out.append(sh)
    both = [x for x in rec if x["in_holiday"] and day_cong(x) and x.get("peak_2024") is not None]
    near = sum(abs(x["worst_hour"] - x["peak_2024"]) <= 1 for x in both)
    if both:
        lay = cny_layout()
        ins = cny2024_in_train()
        out.append("對照 2024 春節"
                   + (f"（同樣是週{lay[0]}{lay[1]}、{lay[2]} 天連假{'；' + ins if ins else ''}）" if lay else f"（{ins}）" if ins else "")
                   + f"：連假期間預測會塞的 {len(both)} 個（路線, 日）裡，"
                   f"預測最塞的時刻和 2024 年同一天實際最塞的時刻相差 1 小時以內的有 {near} 個（{near / len(both) * 100:.0f}%）。")
    out += t_vs2024()
    out += t_vs2024_pre()
    mu = (FC.get("most_uncertain") or [])[:1]
    if mu:
        x = mu[0]
        out.append(f"不確定性最大的是{x['name']} {md(x['date'])}（{x['day_label']}），某些時刻 80% 區間寬達 {ri(x['max_width'])} 分："
                   "越塞的時刻，歷史上的誤差也越大，區間跟著變寬。")
    return out


LEARNED = ("M1b_ridge", "M2_knn", "M3_kmeans", "M4_lgbm", "M5_lstm", "M6_moe")


def anchor_gain_text(fin):
    """結論的運算成本：混合系統和單用它的主幹比（eval 的 hybrid_vs_anchor.test，測試期 bootstrap）。"""
    t = (E.get("hybrid_vs_anchor") or {}).get("test") or {}
    anc = (E.get("hybrid_vs_anchor") or {}).get("anchor")
    if fin != "HYB" or not t or anc not in ST:
        return ""
    d = dd(ST[anc]["mae"], ST[fin]["mae"])
    return (f"；和單用{Q(anc)}比則{'少' if d > 0 else '多'} {abs(d):.2f} 分、"
            f"{t['n_hol']} 個連假贏 {t['wins']} 個")


def worst_of(code):
    rows = [x for x in (FC.get("reco") or []) if x["corridor"] == code]
    return max(rows, key=lambda x: x["worst_tt"]) if rows else None


def careful_days():
    """結論「回答題目」要提醒的日子：第七章說預測可能偏低的連假前最後一個上班日，以及很可能低估的收假最後一天。"""
    out = []
    if (lw := lastwork_focus()):
        out.append(f"連假前最後一個上班日（{md(lw[0]['date'])}）{'、'.join(p['name'] for p in lw)}的預測可能偏低，"
                   "要走那天請看第七章的建議時段")
    if (sp := vs2024_suspect()) and sp[0]["days_to_end"] == 0:
        x, same = sp[0], sp[1]
        out.append(f"{end_label(x['days_to_end'])}（{md(x['date'])}）{x['name']}模型猜約 {ri(x['worst_tt'])} 分，"
                   f"但同樣{x['day_label']}收假的 {'、'.join(h['hol_ref'][:4] for h in same)} 年要 "
                   f"{'、'.join(str(ri(h['peak_tt'])) for h in same)} 分，很可能低估，要走這天也請看第七章")
    return out


def t_conclusion():
    fin = final_model()
    if not fin or fin not in ST:
        return ["（結論待補）"]
    PV = {r["model"]: r for r in E.get("paired_valid", [])}
    out = []
    a, b = worst_of("N1_TPE_TXG"), worst_of("N1_TXG_TPE")
    if a and b:
        save_txt = lambda x: (f"，那天 {tip(x)}；白天挑最快的 {x['best_hour']} 時出發（約 {ri(x['best_tt'])} 分），"   # noqa: E731
                          f"可以省下 {ri(x['worst_tt']) - ri(x['best_tt'])} 分左右" if tip(x) else "")
        near_txt = lambda x: (f"；{o['day_label']} {o['worst_hour']} 時約 {ri(o['worst_tt'])} 分，差不多"     # noqa: E731
                              if near_worst(o := hist_peak_row(x["corridor"]), x) else "")
        out.append("**回答題目**：2027 春節返鄉走國 1 南下，最塞的是 "
                   f"{md(a['date'])}（{a['day_label']}）{a['worst_hour']} 時出發（約 {ri(a['worst_tt'])} 分{near_txt(a)}）" + save_txt(a)
                   + f"。收假走國 1 北上，最塞的是 {md(b['date'])}（{b['day_label']}）{b['worst_hour']} 時出發（約 {ri(b['worst_tt'])} 分{near_txt(b)}）"
                   + save_txt(b) + "。各路線每一天的建議見第七章的表" + "".join("；" + w for w in careful_days()) + "。")
    lv = [m for m in LEARNED if m in SV and SV[m]["mae"] < SV[REF]["mae"]]
    lt = [m for m in LEARNED if m in ST and ST[m]["mae"] < ST[REF]["mae"]]
    sig = [m for m in LEARNED if m in PT and PT[m]["ci_hi"] < 0]
    best_t = min(ST, key=lambda m: ST[m]["mae"])
    sig_txt = ("" if not lt else f"，其中逐連假比較的信賴區間整個小於 0 的有 {len(sig)} 個（{names(sig)}）" if sig
               else f"，但這 {len(lt)} 個在測試期逐連假比較的信賴區間都跨過 0")
    # 驗證期只有 6 個連假：逐連假比較一律用 t 區間（paired_t）
    sig_v = [m for m in lv if m in PVT and PVT[m]["t_hi"] < 0 and m not in lt]
    if sig_v:
        sig_txt += f"；驗證期逐連假比較的 t 區間整個小於 0 的{names(sig_v)}，到了測試期反而沒有贏過查表＋水準校正"
    lose_t = [m for m in lv if m not in lt and m not in sig_v and m in PVT and PVT[m]["wins"] * 2 > PVT[m]["n_hol"]]
    for m in lose_t:
        x = PVT[m]
        sig_txt += (f"；{Q(m)}在驗證期 {x['n_hol']} 個連假贏 {x['wins']} 個（每個連假平均{'少' if x['mean_diff'] < 0 else '多'} "
                    f"{fx(abs(x['mean_diff']), 2)} 分，但 t 區間 {ci(x['t_lo'], x['t_hi'])}，分不出高下），到了測試期也沒有贏過查表＋水準校正")
    weak_v = [m for m in lv if m in PVT and PVT[m]["t_lo"] < 0 < PVT[m]["t_hi"] and PVT[m]["wins"] * 2 <= PVT[m]["n_hol"]]
    weak_txt = "".join(f"；但{Q(m)}只少 {fx(-dd(SV[m]['mae'], SV[REF]['mae']), 2)} 分、逐連假 {PVT[m]['wins']} 勝 {PVT[m]['losses']} 敗、t 區間跨過 0"
                       for m in weak_v)
    out.append(f"**模型比較**：在驗證期比查表＋水準校正準的學習型模型有 {len(lv)} 個（{names(lv)}{weak_txt}），"
               f"在從沒看過的測試期則有 {len(lt)} 個（{names(lt)}）{sig_txt}。"
               + (f"最終系統{Q(fin)}把 {len((P.get('HYB') or {}).get('members', []))} 個模型依情況加權合成"
                  "（看過單一模型測試成績後才採用，見 1.4 節），"
                  f"測試期 MAE {ST[fin]['mae']:.2f} 分，"
                  f"單一模型裡驗證期最好的{Q(rule_pick())}{ST[rule_pick()]['mae']:.2f} 分，查表＋水準校正 {ST[REF]['mae']:.2f} 分"
                  if fin == "HYB" and rule_pick() in ST else
                  f"依事先定好的規則選出的最終模型{Q(fin)}，測試期 MAE {ST[fin]['mae']:.2f} 分，查表＋水準校正 {ST[REF]['mae']:.2f} 分")
               + (f"；測試期最準的是{Q(best_t)}（{ST[best_t]['mae']:.2f} 分）" if best_t != fin else "") + "。")
    if fin in PV:
        v = PV[fin]
        ht = C.get("holiday_times") or {}
        why = [f"(1) 連假太少：資料裡每種連假只出現 {min(ht.values())}～{max(ht.values())} 次（春節 {ht.get('春節', '—')} 次），"
               if ht else "(1) 連假太少：每種連假只出現幾次，",
               "模型要學的「這一次和歷史哪裡不一樣」幾乎沒有樣本；"
               f"{fin_word(fin)}在驗證期 {v['n_hol']} 個連假裡贏查表＋水準校正 {v['wins']} 個、輸 {v['losses']} 個"
               + (f"（t 區間 {ci(PVT[fin]['t_lo'], PVT[fin]['t_hi'])}，跨過 0；{'5.9 節' if fin == 'HYB' else '第五章'}）"
                  if fin in PVT and PVT[fin]["t_lo"] < 0 < PVT[fin]["t_hi"] else "")
               + "，用這麼少的連假挑模型，挑中的優勢有一部分是運氣。"]
        if "B0_weekday" in ST and "B1_lookup" in ST:
            best_l = min((m for m in LEARNED if m in ST), key=lambda m: ST[m]["mae"], default=None)
            why.append(f"(2) 最大的訊號——連假的哪一天、幾點出發——查表就抓到了：只看星期幾的 B0 測試期 MAE {ST['B0_weekday']['mae']:.2f} 分，"
                       f"查表（農曆對齊）降到 {ST['B1_lookup']['mae']:.2f} 分"
                       + (f"，學習型模型最好的{Q(best_l)}是 {ST[best_l]['mae']:.2f} 分" if best_l else "")
                       + f"；剩下的變化包括事故、天候、當年車流這些{AHEAD}不知道的事。")
        if "B1_lookup" in ST and ST["B1_lookup"]["mae"] < ST[REF]["mae"]:
            why.append("(3) 平常日的路況水準在測試期之前變了，連假卻沒有同比例變化（6.1 節的水準校正），"
                       "從歷史學到的修正方向到了測試期不一定對。")
        bl = min((ST[m]["mae"] for m in LEARNED if m in ST), default=None)
        gain = (ST[REF]["mae"] - bl) / ST[REF]["mae"] if bl is not None else 0
        beat_b1 = "B1_lookup" not in ST or any(ST[m]["mae"] < ST["B1_lookup"]["mae"] for m in LEARNED if m in ST)
        vb = sorted((m for m in LEARNED if m in SV and "B1_lookup" in SV and SV[m]["mae"] < SV["B1_lookup"]["mae"]),
                    key=lambda m: SV[m]["mae"])
        vb_txt = ((f"（驗證期相反：" + "、".join(f"{Q(m)}{SV[m]['mae']:.2f}" for m in vb)
                   + f" 都比它的 {SV['B1_lookup']['mae']:.2f} 分準；只有 {len(T['folds']['valid'])} 個驗證連假，還不能下定論）") if vb else "")
        out.append(("**為什麼在測試期，複雜的模型沒有贏過查表（農曆對齊）**" + vb_txt + "：" if not beat_b1
                    else "**為什麼複雜的模型贏得不多**：" if gain < 0.10
                    else "**複雜的模型還有哪些限制**：") + "".join(why))
    if DT:
        d = DT[fin]
        rg = [DT[m]["regret"] for m in DT]
        out.append(f"**對用路人的價值**：照預測挑白天（6～21 時出發）最快的時刻出門，{fin_word(fin)}平均只比事後才知道的最佳時刻多 {d['regret']:.1f} 分鐘"
                   "（" + (f"查表＋水準校正 {fx(DT[REF]['regret'], 1)} 分；" if REF in DT and fin != REF else "")
                   + f"所有模型介於 {min(rg):.1f}～{max(rg):.1f} 分），挑排在中間（中位數）的白天時刻則要多 {d['regret_random']:.1f} 分鐘；"
                   f"實際有塞的日子裡，最塞的時刻有 {d['worst_in_top3'] * 100:.0f}% 落在預測最塞的前三名。"
                   + (f"只看連假當天，照預測平均多 {fx(DEP['day']['loss']['holiday'][fin])} 分，固定早上 {DEP['day']['hours'][0]} 點出發則多 {fx(DEP['day']['loss']['holiday']['first'])} 分。" if DEP else "")
                   + ("就「幾點出門」這個決定而言，預測已經夠用，但連假白天的分鐘數誤差仍大（6.1 節），尖峰要多留時間；要再進步，可能要靠出發當天的即時資訊（事故、車流），這一點本報告沒有測試。"
                      if d["regret"] < 0.2 * d["regret_random"] else ""))
    if fin in COST and REF in COST:
        out.append(f"**運算成本**：{fin_word(fin)}{Q(fin)}回測 {len(T['folds']['test'])} 個連假（每個都重新訓練）共 {ri(COST[fin]['seconds']):,} 秒"
                   + (f"（{len((P.get('HYB') or {}).get('members', []))} 個成員加總）" if fin == "HYB" else "") + "，"
                   f"查表＋水準校正 {fsec(secs(REF))} 秒；"
                   + ("換來測試期 MAE 少" if ST[fin]["mae"] < ST[REF]["mae"] else "測試期 MAE 反而多")
                   + f" {abs(dd(ST[fin]['mae'], ST[REF]['mae'])):.2f} 分"
                   + ("，和查表＋水準校正分不出高下（6.2 節）" if fin in PT and PT[fin]["ci_lo"] < 0 < PT[fin]["ci_hi"] else "")
                   + anchor_gain_text(fin) + "。")
    return out


def t_conclusion_short():
    fin = final_model()
    if not fin or fin not in ST:
        return ["（結論待補）"]
    a, b = worst_of("N1_TPE_TXG"), worst_of("N1_TXG_TPE")
    out = []
    if a and b:
        out.append(f"2027 國 1 南下最塞：{md(a['date'])}（{a['day_label']}）{a['worst_hour']} 時；北上最塞：{md(b['date'])}（{b['day_label']}）{b['worst_hour']} 時")
    if fin == "HYB" and rule_pick() in ST:
        rp = rule_pick()
        out.append(f"最終系統把 {len((P.get('HYB') or {}).get('members', []))} 個模型依情況加權：測試期 {ST[fin]['mae']:.2f} 分"
                   f"（{L(rp).split(' ', 1)[-1]} 單獨 {ST[rp]['mae']:.2f}、基準 {ST[REF]['mae']:.2f}）")
    else:
        out.append(f"{fin_word(fin)}{Q(fin)}：測試期 MAE {ST[fin]['mae']:.2f} 分（查表＋水準校正 {ST[REF]['mae']:.2f}）")
    best_t = min(ST, key=lambda m: ST[m]["mae"])
    if best_t != fin:
        out.append(f"測試期最準的是{Q(best_t)}（{ST[best_t]['mae']:.2f}）：連假太少，複雜模型的優勢不穩定")
    if fin in DT:
        out.append(f"照預測挑出發時刻，平均只比最佳多 {DT[fin]['regret']:.1f} 分（挑中位數的時刻 {DT[fin]['regret_random']:.1f} 分）")
    if "B1_lookup_naive" in ST and "B1_lookup" in ST:
        out.append(f"農曆對齊比換模型有用：測試期查表照連假第幾天 {ST['B1_lookup_naive']['mae']:.2f} 分，改成農曆對齊 {ST['B1_lookup']['mae']:.2f} 分")
    return out


def hol_score(m, h, split="test"):
    for x in E.get(f"by_holiday_{split}", []):
        if x["model"] == m and x["hol_ref"] == h:
            return x
    return None


POS_FEATS = ("hol_day_frac", "rel_start_c", "fest_day_c", "hol_len_c", "rel_end_c", "fest_off_c", "is_last", "is_first",
             "in_hol", "is_pre", "is_post", "cny_core", "in_win")
WK_FEATS = ("wd_sin", "wd_cos", "is_sun", "is_fri", "is_sat", "is_mon")


def pos_share(imp):
    """連假位置類特徵：(個數, 合計占比, 最大的那個, 它在全部特徵的名次)。"""
    rank = {x["feature"]: i + 1 for i, x in enumerate(sorted(imp, key=lambda x: -x["share"]))}
    pos = sorted((x for x in imp if x["feature"] in POS_FEATS), key=lambda x: -x["share"])
    return len(pos), sum(x["share"] for x in pos), (pos[0] if pos else None), (rank[pos[0]["feature"]] if pos else None), pos


def pos_text(imp, resid):
    n, tot, top, rk, pos = pos_share(imp)
    if not top:
        return ""
    wk = sum(x["share"] for x in imp if x["feature"] in WK_FEATS)
    return (f"日曆特徵裡分量最大的是和連假位置有關的 {n} 個（{'、'.join(x['label'] for x in pos[:3])}等），合計 {tot * 100:.0f}%，"
            f"其中「{top['label']}」一個就 {top['share'] * 100:.1f}%、在全部特徵排第 {rk} 名；和星期幾有關的合計 {wk * 100:.0f}%。"
            + ("查表值雖然已經按連假位置對齊，要修正多少仍然很依賴「在連假的哪個位置」。" if resid else ""))


def shrink_ref(m):
    """最終模型（或混合系統的主幹）是會把查表高值往下修的 LightGBM 時，回傳指向 6.7 節的說明。"""
    t = ((N.get("figures") or {}).get("m4_shrink") or {}).get("test")
    if not t or t["slope"] >= 0:
        return ""
    if m == "M4_lgbm":
        return "（6.7 節的收縮）"
    anc = ((P.get("HYB") or {}).get("final") or {}).get("anchor")
    return "（來自主幹 LightGBM 的收縮，6.7 節）" if m == "HYB" and anc == "M4_lgbm" else ""


def imp_alt_text(imp, k=4):
    """6.7 節：改用分裂次數（M4_lgbm_importance.csv 的 split）或 SHAP（M4_lgbm_shap_2027.csv，2027 的預測）排名，
    前 k 名是不是同一組特徵；是同一組才寫。"""
    f1, f2 = RESULTS / "params" / "M4_lgbm_importance.csv", RESULTS / "params" / "M4_lgbm_shap_2027.csv"
    if not (f1.exists() and f2.exists()):
        return ""
    a, b = pl.read_csv(f1), pl.read_csv(f2).filter(~pl.col("feature").str.starts_with("("))   # 去掉 (bias)、查表本身那兩列
    top = lambda df, c: df.sort(c, descending=True)["feature"].head(k).to_list()           # noqa: E731
    g, sp, sh = top(a, "gain"), top(a, "split"), top(b, "mean_abs_shap")
    lab = {x["feature"]: x["label"] for x in imp}
    if g != [x["feature"] for x in imp[:k]] or not (set(g) == set(sp) == set(sh)) or not all(f in lab for f in g):
        return ""
    return (f"改用分裂次數或 SHAP（2027 的預測）排名，前 {k} 名仍是" + "、".join(lab[f] for f in sp)
            + ("，只是順序不同。" if not (g == sp == sh) else "，順序也一樣。"))


def t_importance():
    F = N.get("figures") or {}
    imp = F.get("importance_top") or []
    if not imp:
        return ""
    sh = {x["feature"]: x["share"] for x in imp}
    hour = sum(sh.get(f, 0) for f in ("h_sin", "h_cos", "h_sin2", "h_cos2", "hour"))
    calf = [f for f in sh if f not in ("base", "base_lift", "y_ref", "corridor", "hour", "h_sin", "h_cos",
                                        "h_sin2", "h_cos2", "pos_key", "is_south", "length_km")]
    cal, ncal = sum(sh[f] for f in calf), len(calf)
    resid = ((P.get("M4_lgbm") or {}).get("final_cfg") or {}).get("variant") == "resid"
    gain = "以分裂增益（gain，用 2027 春節那一折的訓練資料算）來看，"
    out = [("LightGBM 學的是「查表值要修正多少」。" + gain + "修正量用得最多的是" if resid else gain + "LightGBM 用得最多的特徵是")
           + "、".join(f"{x['label']}（{x['share'] * 100:.0f}%）" for x in imp[:3])
           + (f"；平常同時段的水準 y_ref 占 {ri(sh['y_ref'] * 100)}%，" if "y_ref" in sh and "y_ref" not in [x["feature"] for x in imp[:3]] else "；")
           + f"出發時刻的幾個欄位合計 {hour * 100:.0f}%，其餘 {ncal} 個日曆特徵合計 {cal * 100:.0f}%。"
           + pos_text(imp, resid) + imp_alt_text(imp)]
    m4 = F.get("m4_shrink")
    if m4 and not (m4["valid"]["slope"] < 0 and m4["test"]["slope"] < 0):
        out.append(f"把「它的預測－查表值」對「查表值比平常同時段高多少」做回歸，斜率驗證期 {m4['valid']['slope']:.2f}、"
                   f"測試期 {m4['test']['slope']:.2f}，兩期方向不一致，看不出固定的收縮。")
    elif m4:
        v, t, tr = m4["valid"], m4["test"], m4.get("train")
        out.append(f"把修正量對「查表值比平常同時段高多少」做回歸，驗證期斜率是 {v['slope']:.2f}："
                   "查表說會比平常塞很多的格子，它會往下修，往平常水準拉回一點（收縮）。")
        if tr and tr["need_slope"] < 0:
            out.append(f"這個方向是從訓練資料學來的：2027 春節那一折的訓練資料裡的連假（含驗證期與測試期；查表用留一連假），"
                       f"「實際－查表」對同一個量回歸，斜率是 {tr['need_slope']:.2f}，查表值越高，實際比查表低得越多。")

        def top10(x, lab):
            return (f"{lab}查表值比平常同時段高最多的 10% 格子{'，它' if lab else ''}往下修 {-x['corr_top10_pct']:.1f}%（中位數），實際"
                    + (f"只需要往下 {-x['need_top10_pct']:.1f}%" if x["corr_top10_pct"] < x["need_top10_pct"] < 0
                       else f"需要往下 {-x['need_top10_pct']:.1f}%" if x["need_top10_pct"] < 0
                       else f"反而需要往上 {x['need_top10_pct']:.1f}%"))
        if v["corr_top10_pct"] < 0:
            out.append(("問題在幅度：" if v["corr_top10_pct"] < min(v["need_top10_pct"], 0) else "幅度上，") + top10(v, "驗證期") + "。")
        # 以下用到測試期：都是看過測試期才做的分析
        out.append("事後檢查（看過測試期才做，不拿來換模型）："
                   + (f"測試期它修得更多（斜率 {t['slope']:.2f}）" if t["slope"] < v["slope"] else f"測試期斜率是 {t['slope']:.2f}")
                   + ("" if t["corr_top10_pct"] >= 0 else "，" + top10(t, "")) + "。")
        cny = [(h, hol_score("M4_lgbm", h), hol_score(REF, h)) for h in T["folds"]["test"] if "春節" in h]
        cny = [(h, a, b) for h, a, b in cny if a and b]
        if cny and all(a["bias"] < b["bias"] for _, a, b in cny):
            out.append("測試期的春節，LightGBM 整段連假的平均偏差也比查表＋水準校正更偏低："
                       + "；".join(f"{hn(h)} LightGBM 偏差 {sfx(a['bias'], 1)} 分、查表＋水準校正 {sfx(b['bias'], 1)} 分" for h, a, b in cny)
                       + ("。這是它在測試期沒有贏過查表＋水準校正的原因之一。" if ST.get("M4_lgbm", {}).get("mae", 0) > ST.get(REF, {}).get("mae", 0)
                          else "。"))
    return "".join(out)


def t_importance_short():
    F = N.get("figures") or {}
    imp = F.get("importance_top") or []
    if not imp:
        return []
    top = sorted(imp, key=lambda x: -x["share"])[:3]
    sh = {x["feature"]: x["share"] for x in imp}
    hour = sum(sh.get(f, 0) for f in ("h_sin", "h_cos", "h_sin2", "h_cos2", "hour"))
    calf = [f for f in sh if f not in ("base", "base_lift", "y_ref", "corridor", "hour", "h_sin", "h_cos",
                                        "h_sin2", "h_cos2", "pos_key", "is_south", "length_km")]
    resid = ((P.get("M4_lgbm") or {}).get("final_cfg") or {}).get("variant") == "resid"
    out = [("修正量最依賴：" if resid else "最依賴：") + "、".join(f"{x['label']} {x['share'] * 100:.0f}%" for x in top),
           f"出發時刻合計 {hour * 100:.0f}%；其餘 {len(calf)} 個日曆特徵合計 {sum(sh[f] for f in calf) * 100:.0f}%"]
    n_, tot_, top_, rk_, _ = pos_share(imp)
    if top_:
        out.append(f"其中連假位置的 {n_} 個特徵合計 {tot_ * 100:.0f}%（最大：{top_['label']} {top_['share'] * 100:.1f}%）")
    t = (F.get("m4_shrink") or {}).get("test")
    if t and t["slope"] < 0 and t["corr_top10_pct"] < 0:
        out.append(f"查表值比平常高最多的 10% 格子，它往下修（中位數）{-t['corr_top10_pct']:.1f}%（測試期）：收縮")
    return out


def moe_k_h(long=False):
    """專家數比較用的隱藏層和最終模型不同時，標出來（不然同一個一位專家模型會出現兩個 MAE）。"""
    kc = (N.get("figures") or {}).get("moe_k") or {}
    h = (kc.get("same_cfg") or {}).get("H")
    hf = ((P.get("M6_moe") or {}).get("best") or {}).get("H")
    if not h or not hf or h == hf:
        return ""
    if long and "M6_moe" in SV:
        return f"（這組比較的隱藏層是 {h}；最終選定的 M6 隱藏層是 {hf}，驗證期 {SV['M6_moe']['mae']:.2f} 分）"
    return f"（隱藏層 {h}）"


def moe_one():
    """M6 選到 1 位專家時：(設定, 只換 K 的比較)；否則 None。"""
    c = (P.get("M6_moe") or {}).get("best") or {}
    kc = (N.get("figures") or {}).get("moe_k")
    return (c, kc) if c.get("K") == 1 and kc else None


def t_moe_k1(c, kc):
    rows = kc["rows"]
    r1 = next((r for r in rows if r["K"] == 1), None)
    multi = [r for r in rows if r["K"] > 1]
    ref = SV.get(REF, {}).get("mae")
    resid = c.get("mode") == "resid"
    t = (f"混合專家原本的想法是讓不同的專家負責不同類型的日子，但驗證期是 1 位專家最好（{fref('res_05_moe_k')}）："
         "其他設定都相同、只換專家數時，驗證期 MAE " + "、".join(f"{r['K']} 位 {r['mae']:.2f}" for r in rows) + f" 分{moe_k_h(True)}")
    if multi and r1:
        bm = min(multi, key=lambda r: r["mae"])
        t += f"，多位專家裡最好的 {bm['K']} 位也比 1 位多 {bm['mae'] - r1['mae']:.2f} 分"
    t += "。"
    if ref is not None and all(r["mae"] > ref for r in rows):
        t += f"不論幾位專家，驗證期都沒有贏過查表＋水準校正（{ref:.2f} 分）。"
    mono = all(a["mae"] <= b["mae"] for a, b in zip(rows, rows[1:]))
    t += ("可能的原因是：" + ("專家學的是查表值的殘差，「哪一類日子」的差異大多已經在查表值裡；" if resid else "")
          + "專家一多，每位專家只從分給它的日子學，訓練資料裡的連假又不多，估計比較不穩"
          + ("（專家數和誤差也不是單調關係，表示這個比較本身的雜訊不小）" if not mono else "") + "。"
          + "所以最終的 M6 只有一位專家，門控權重永遠是 1，沒有「分工」可以解讀；它實際上是一個看日曆" + ("與平常水準" if c.get("feats") != "noref" else "") + "、一次輸出一整天 24 小時"
          + ("修正量" if resid else "預測值") + "的多層感知器。")
    return t


def t_moe_short():
    one = moe_one()
    if one:
        c, kc = one
        return [f"只換專家數（驗證期 MAE{('，' + moe_k_h()[1:-1]) if moe_k_h() else ''}）：" + "、".join(f"{r['K']} 位 {r['mae']:.2f}" for r in kc["rows"]),
                "1 位專家最好 → 門控權重永遠是 1，沒有分工可看",
                "M6 實際上是一個" + ("修正查表值" if c.get("mode") == "resid" else "直接預測") + "的神經網路"]
    mf = (N.get("figures") or {}).get("moe_fig")
    if not mf:
        return []
    ex = mf["experts"]
    wk = max(ex, key=lambda e: e["workday"])
    ho = max(ex, key=lambda e: e["holiday"])
    so = max(ex, key=lambda e: e["south"])
    out = [f"門控看日曆分工：專家 {wk['expert']} 管平日（{wk['workday'] * 100:.0f}%）、專家 {ho['expert']} 管連假"
           f"（{ho['holiday'] * 100:.0f}%）、專家 {so['expert']} 管南下（{so['south'] * 100:.0f}%）"]
    kc = mf.get("kmeans_corr")
    if kc and kc[2] < 0.5:
        out.append(f"專家沒有固定、可命名的角色（和 k-means 型態的相關係數最多 {kc[2]:.2f}）：看分工，不看編號")
    return out


def t_moe():
    one = moe_one()
    if one:
        return t_moe_k1(*one)
    mf = (N.get("figures") or {}).get("moe_fig")
    if not mf:
        return ""
    ex = mf["experts"]
    wk = max(ex, key=lambda e: e["workday"])
    ho = max(ex, key=lambda e: e["holiday"])
    so = max(ex, key=lambda e: e["south"])
    gs = mf["gates"]
    K = mf["K"]

    def avg(rows, k):
        return sum(r[f"e{k}"] for r in rows) / max(len(rows), 1)
    hol = [r for r in gs if r["holiday"]]
    nor = [r for r in gs if not r["holiday"]]
    hk = f"e{ho['expert']}"
    out = [f"門控網路看日曆，把日子分給 {K} 位專家（{fref('res_05_moe_gates')}b）：專家 {wk['expert']} 負責的日子 {wk['workday'] * 100:.0f}% 是平日；"
           f"專家 {ho['expert']} 負責的日子有 {ho['holiday'] * 100:.0f}% 是連假（{ho['cny'] * 100:.0f}% 在春節窗口）；"
           f"專家 {so['expert']} 負責的日子 {so['south'] * 100:.0f}% 是南下。"]
    if hol and nor:
        top = max(hol, key=lambda r: r[hk])
        out.append(f"套到 {mf['holiday'][:4]} 春節（預測）的{TN.get(mf['corridor'], mf['corridor'])}（{fref('res_05_moe_gates')}a），"
                   f"專家 {ho['expert']} 在連假期間的平均權重是 {avg(hol, ho['expert']) * 100:.0f}%"
                   f"（最高 {top[hk] * 100:.0f}%，{md(top['date'])}），連假前後的平常日平均 {avg(nor, ho['expert']) * 100:.0f}%。")
    kc = mf.get("kmeans_corr")
    c6 = (P.get("M6_moe") or {}).get("best") or {}
    notes = []
    if c6.get("mode") == "resid":
        notes.append("這裡的專家學的是「查表值要修正多少」，不是塞車曲線本身，所以沒有一條可以直接畫出來的「型態曲線」")
    weak = bool(kc) and kc[2] < 0.5
    notes.append("專家的編號是照 k-means 的群對齊的（每個種子的專家配給門控權重和它最相關的那一群）"
                 + (f"，但訓練完以後，門控權重和對應的群只有弱相關（相關係數 {kc[0]:.2f}～{kc[2]:.2f}，中位數 {kc[1]:.2f}），"
                    "MoE 的專家沒有像 k-means 那樣固定、可以命名的角色" if weak
                    else f"，訓練完以後門控權重和對應的群的相關係數是 {kc[0]:.2f}～{kc[2]:.2f}（中位數 {kc[1]:.2f}）" if kc else ""))
    out.append(f"解讀時要注意{'兩件事' if len(notes) == 2 else '一件事'}："
               + "；".join(f"({i}) {x}" if len(notes) > 1 else x for i, x in enumerate(notes, 1))
               + f"。圖上是 {c6.get('nb', 5)} 個種子平均後的分工，看的是「哪一類日子被分到一起」。")
    return "".join(out)


def t_pred_actual():
    pa = (N.get("figures") or {}).get("pred_actual") or {}
    if not pa:
        return ""
    fin = pa["model"]
    out, close = [], True
    for code, lab in (("N1_TPE_TXG", "南下（五股→台中）"), ("N1_TXG_TPE", "北上（台中→五股）")):
        x = pa.get(code)
        if not x:
            continue
        ta, tp = x["actual_max_t"], x["pred_max_t"]
        dh = abs(int(ta[11:13]) - int(tp[11:13])) + (24 if ta[:10] != tp[:10] else 0)
        when = (f"同一天、差 {dh} 小時" if 0 < dh < 24 else "同一個時刻" if dh == 0 else f"在 {md(tp)} {int(tp[11:13])} 時")
        close = close and dh <= 1 and abs(x["pred_max"] - x["actual_max"]) <= 0.1 * x["actual_max"]
        out.append(f"{lab}實際最塞的是 {md(ta)} {int(ta[11:13])} 時出發（{ri(x['actual_max'])} 分），"
                   f"{Q(fin)}預測的最高點{when}（{ri(x['pred_max'])} 分）；在實際最塞的那個時刻，預測 {ri(x['pred_at_actual_max'])} 分、"
                   f"查表＋水準校正 {ri(x['lookup_at_actual_max'])} 分。這個春節整段的 MAE：{Q(fin)}{x['mae']:.1f} 分、查表＋水準校正 {x['mae_lookup']:.1f} 分。")
    if close:
        out.append("兩個方向最塞的時刻都只差 1 小時以內、最高點差不到一成：哪幾天塞、幾點最塞，預測都抓到了；"
                   f"剩下的誤差主要在個別時刻的高低——某一次特別塞或特別順，{AHEAD}無從得知。")
    else:
        lk = [pa[c] for c in ("N1_TPE_TXG", "N1_TXG_TPE") if pa.get(c)]
        if lk and all(abs(x["lookup_at_actual_max"] - x["actual_max"]) < abs(x["pred_at_actual_max"] - x["actual_max"]) for x in lk):
            out.append("曲線的大形狀和實際接近，但在實際最塞的那個時刻，預測明顯偏低、查表＋水準校正反而接近實際："
                       f"同樣只用 {D['gap_days']} 天前的資訊，查表＋水準校正抓得到這個高度，所以這段落差主要不是「事前無從得知」，"
                       f"而是{Q(fin)}把查表＋水準校正說特別塞的格子往下修{shrink_ref(fin)}。")
        else:
            out.append(f"曲線的大形狀和實際接近，但最塞的時刻或高度有明顯落差；當次的事故、天候或車流，{AHEAD}無從得知。")
    return "".join(out)


def m4_text():
    J = P.get("M4_lgbm") or {}
    c = J.get("final_cfg") or {}
    if not c:
        return ["（說明待補）"]
    # 種子範圍：優先用 5.10 節那個實驗（選定設定、棵數也固定，只換種子；N.fitcheck.M4_lgbm.seeds），
    # 和 5.9 節「只換種子就會差到 0.06 分」同一組數字；params.M4_lgbm.seeds 是每個種子各自挑棵數，只在前者沒有時備用
    g4 = (N.get("fitcheck") or {}).get("M4_lgbm") or {}
    fs = [x["valid"] for x in g4.get("seeds") or []]
    if fs and g4.get("n_selected") == c.get("n_estimators") and all(g4["cfg"].get(k) == c.get(k) for k in g4.get("cfg", {})):
        sd = {"n": len(fs), "lo": min(fs), "hi": max(fs), "ref": "（5.10 節）"}
    elif J.get("seeds"):
        sd = {"n": len(J["seeds"].get("seeds", [])), "lo": J["seeds"]["mae_min"], "hi": J["seeds"]["mae_max"], "ref": ""}
    else:
        sd = {}
    obj = {"huber": f"Huber 損失（δ＝{c.get('huber_delta')}：小誤差用平方、大誤差用絕對值，不被少數極端值拉走）",
           "l1": "L1 損失（絕對誤差）", "l2": "L2 損失（平方誤差）"}.get(c.get("objective"), c.get("objective"))
    return [
        "**做法**：LightGBM 是梯度提升決策樹（gradient boosting decision tree）：一棵接一棵地種小樹，"
        "每一棵樹專門修正前面所有樹加起來還沒做好的地方，最後把所有樹的輸出相加。"
        + ("我們讓它學「查表＋水準校正」的殘差：預測＝查表值＋樹的修正量，所以它是在查表之上做修正，"
           "查表值本身也當成一個特徵。訓練資料的查表值用「留一連假」計算（查某個連假時把它自己拿掉），"
           "否則只出現過一次的位置會查到自己的答案，殘差全是 0。" if c.get("variant") == "resid" else "直接學 y。"),
        f"**輸入**：日曆特徵、出發時刻、平常同時段的水準 y_ref、路線（類別特徵）"
        + ("、連假位置鍵、方向、路線長度" if c.get("feats") == "ext" else "")
        + ("，加上查表值和「查表值－平常水準」" if c.get("base_feat") else "")
        + f"，共 {len(J.get('features', []))} 個。"
        + ("拿掉了 7 個「認得出是哪一次連假」的特徵（一年中的第幾天、當時的路況水準、離前後連假幾天與多長）："
           "每次連假的這些值組合幾乎都不一樣，樹可以靠它們把某一次連假特有的偏差背下來。" + m4_featset_evidence(J)
           if c.get("featset") == "cal" else "")
        + ("訓練用全部日子" + ("（普通日的殘差多半很小，等於教模型「大部分時候不用改」）" if c.get("variant") == "resid" else "")
           + (f"，連假窗口的列權重 {c.get('w_win'):g} 倍" if c.get("w_win", 1) != 1 else "") + "。"
           if c.get("scope") == "all" else "訓練只用連假窗口。")
        + ("每一列再依路線長度加權。" if c.get("weight") == "len" else ""),
        f"**超參數**（驗證期選，共比了 {len(m4_sel(J))} 組）：先比「學 y 還是學殘差」、特徵組、訓練範圍，"
        "再比損失函數，再調樹的大小與正則化，再比特徵與權重（加不加位置鍵、方向與路線長度，查表值要不要當特徵，"
        "要不要依路線長度加權" + m4_stage3_note(J) + "），最後比棵數與早停。"
        f"選出 {obj}、每棵樹 {c.get('num_leaves')} 片葉子、每片葉子至少 {c.get('min_data_in_leaf')} 筆、"
        + (f"每棵樹隨機用 {ri(c['feature_fraction'] * 100)}% 的特徵（feature_fraction {c['feature_fraction']:g}）、"
           if c.get("feature_fraction", 1) < 1 else "")
        + (f"L2 正則化 {c['lambda_l2']:.1f}（lambda_l2）、" if c.get("lambda_l2", 0) > 0 else "")
        + f"學習率 {c.get('learning_rate')}、{c.get('n_estimators')} 棵樹"
        + ("、不用早停" if not c.get("early_stop") else "、早停")
        + (f"。其他設定不變、只換 {sd['n']} 個隨機種子" + (f"（{m4_seed_note()}）" if m4_seed_note() else "")
           + f"，驗證期 MAE 介於 {fx(sd['lo'], 3)}～{fx(sd['hi'], 3)}{sd['ref']}"
           + ("，種子的影響很小。" if sd["hi"] - sd["lo"] < 0.1 else "；種子造成的差距不算小，比較相近的設定要保守看待。")
           if sd else "。"),
    ]


def m4_sel(J):
    """LightGBM 拿來選設定的那幾組：第 5 階只換亂數種子，只記錄、不拿來選。"""
    return [g for g in J.get("grid", []) if not g["stage"].startswith("5")]


def m4_stage3_note(J):
    """最後選上的是第 3 階的「查表值當特徵」時，寫出這一步讓驗證期 MAE 從多少降到多少。"""
    b = J.get("best") or {}
    if not b.get("base_feat") or b.get("stage") != f"3_{b.get('variant')}_base_feat":
        return ""
    pre = [g["mae"] for g in m4_sel(J) if g["stage"][0] in "12" and g.get("variant") == b.get("variant")]
    return f"；查表值當特徵是這一步選上的，驗證期 MAE 從 {fx(min(pre), 2)} 降到 {fx(b['mae'], 2)}" if pre else ""


def m4_seed_note(short=False):
    """M4 只換亂數種子時，種子影響的是什麼（5.5、5.10 節同一個說法）：feature_fraction < 1 時種子決定每棵樹抽哪些特徵；
    程式固定 deterministic、沒有 bagging／extra_trees，沒有其他隨機來源（params.M4_lgbm 的 final_cfg、fixed_params）。條件不成立回空字串。"""
    J = P.get("M4_lgbm") or {}
    c, fp = J.get("final_cfg") or {}, J.get("fixed_params") or {}
    other = any(d.get("bagging_fraction", 1) < 1 or d.get("bagging_freq", 0) > 0 or d.get("extra_trees") for d in (c, fp))
    if not (c.get("feature_fraction", 1) < 1 and fp.get("deterministic")) or other:
        return ""
    return "種子決定每棵樹抽哪些特徵" + ("" if short else "；程式設定 deterministic，沒有其他隨機來源")


def m4_featset_evidence(J):
    rows = [g for g in J.get("grid", []) if str(g.get("stage", "")).startswith("1_") and g.get("variant") == "resid"]
    al = [g for g in rows if g.get("featset") == "all"]
    ca = [g for g in rows if g.get("featset") == "cal"]
    if not al or not ca:
        return ""
    ba, bc = min(al, key=lambda g: g["mae"]), min(ca, key=lambda g: g["mae"])
    return (f"第 1 階的比較裡，殘差版用全部特徵時，最好的是 {ba['n_estimators']} 棵樹（MAE {ba['mae']:.3f}）"
            + ("——再多種，驗證期就變差" if ba["n_estimators"] <= 8 else "")
            + f"；拿掉後最好的是 {bc['n_estimators']} 棵（MAE {bc['mae']:.3f}）。")


def m5_text():
    J = P.get("M5_lstm") or {}
    c = (J.get("best") or {}).get("cfg") or {}
    if not c:
        return ["（說明待補）"]
    v = J.get("valid") or {}
    return [
        "**做法**：把某條路線某一天 0～23 時出發的 24 個時刻排成一條序列，雙向 LSTM（長短期記憶網路）一次讀完整條，"
        + ("對每個時刻輸出「比查表值多塞或少塞多少」。" if c.get("target") == "resid" else "對每個時刻直接輸出 y＝ln(行車時間÷不塞時間)。")
        + "LSTM 靠輸入閘、遺忘閘、輸出閘決定要記住什麼，"
        "雙向是指從 0 時讀到 23 時、也從 23 時讀回 0 時，所以預測下午時也參考了傍晚的輸入——學得到「一天的塞車形狀」。"
        "序列裡只有事前就知道的日曆與平常水準，**沒有任何實際行車時間**：這不是「用前幾小時預測下一小時」，"
        f"那種寫法要用到當天的實際車況，{AHEAD}根本拿不到。",
        f"**輸入與訓練**：每一步 {len(ft.DAY_COLS) + 8 + len(ft.HOUR_COLS) + (2 if c.get('base_in') else 1)} 個輸入："
        f"{sum(x != 'ref_mid_log' for x in ft.DAY_COLS)} 個日曆特徵、四個月前的平常塞車水準 ref_mid（取對數；這 {len(ft.DAY_COLS)} 個和後面的 y_ref"
        + ("、查表值" if c.get("base_in") else "") + " 都用該 fold 訓練資料的平均、標準差標準化）、8 條路線的 one-hot、"
        f"{len(ft.HOUR_COLS)} 個出發時刻的週期編碼、平常同時段水準 y_ref" + ("，以及查表值" if c.get("base_in") else "") + "。"
        + ("目標是查表＋水準校正的殘差（先減掉訓練資料殘差的平均、除以標準差），輸出層初始化為 0，"
           "所以訓練一開始的預測是「查表值＋訓練資料的平均殘差」，和查表只差一個很小的常數。"
           if c.get("target") == "resid" else "目標直接是 y（先減掉訓練資料的平均、除以標準差）。")
        + (f"用全部日子訓練，連假窗口的序列在損失裡加權 {c.get('win_w'):g} 倍。" if c.get("scope") == "all" else "只用連假窗口訓練。")
        + f"AdamW 最佳化、{'Huber' if c.get('loss') == 'huber' else 'L1'} 損失"
        + ("（損失再乘上行車時間，貼近以分鐘計的 MAE）" if c.get("wt") == "tt" else "")
        + "；早停用訓練資料裡最後 2 個連假" + ("（看 5 個種子平均後的成績）" if c.get("es") == "ens" else "")
        + ("，找到最佳的 epoch 數後，用全部訓練資料重訓到同樣的 epoch 數" if c.get("refit") else "，直接用早停時的模型（不重訓）")
        + f"；{len((J.get('valid') or {}).get('seeds') or [0] * 5)} 個隨機種子的預測取平均。",
        f"**超參數**（驗證期選，座標式搜尋 {len(J.get('grid', []))} 組，每組 6 個 fold × 5 個種子）：隱藏單元 {c.get('hidden')}、"
        f"{c.get('layers')} 層、dropout {c.get('dropout')}、學習率 {c.get('lr')}、weight decay {c.get('wd')}，參數量 {v.get('n_params', 0):,}。"
        + ("選出來的是試過的最小隱藏層、最強的 weight decay，也就是限制最多的那一組：查表已經抓住大部分規律，LSTM 能補的修正不大。"
           if smallest_strongest(J, c) else ""),
    ]


def smallest_strongest(J, c):
    hs = {g["cfg"].get("hidden") for g in J.get("grid", [])}
    ws = {g["cfg"].get("wd") for g in J.get("grid", [])}
    return c.get("hidden") == min(hs) and c.get("wd") == max(ws)


def m6_text():
    J = P.get("M6_moe") or {}
    c = J.get("best") or {}
    if not c:
        return ["（說明待補）"]
    n_in = len(ft.DAY_COLS) - (1 if c.get("feats") == "noref" else 0) + 8
    K, resid = c.get("K"), c.get("mode") == "resid"
    kc = (N.get("figures") or {}).get("moe_k")
    if K == 1:
        train = ("**訓練**：只有一位專家，門控的權重永遠是 1；"
                 + ("專家從隨機初始值出發" if not c.get("km_init")
                    else "專家的輸出一開始是 0，也就是先完全照查表" if resid and c.get("rinit") == "zero"
                    else f"專家從訓練資料的平均{'殘差' if resid else ''}曲線出發") + "，再用訓練資料調整。")
    else:
        train = ("**訓練**："
                 + ("(1) 專家從隨機初始值出發；" if not c.get("km_init")
                    else "(1) 專家的輸出一開始都是 0，也就是先完全照查表；" if resid and c.get("rinit") == "zero"
                    else "(1) 每位專家從 k-means 一群的平均曲線出發；")
                 + ("(2) 用 k-means 把訓練日的 24 小時曲線分成 K 群，門控先預訓練成「看日曆猜是哪一群」的分類器；(3) 再整體一起微調。"
                    if c.get("km_init") else "(2) 門控從隨機初始值開始，和專家一起訓練。"))
    return [
        "**做法**：前面的 k-means 把每條路線每一天的 24 小時曲線分成幾種型態。"
        "混合專家請幾位「專家」（各是一個小型神經網路），再請一位「分派員」（門控網路）看日曆決定"
        "「這一天該聽哪幾位專家、各聽幾成」，預測＝各專家輸出的加權平均（權重是門控的 softmax 機率，加起來＝1）。"
        "它和 M3 k-means＋分類是同一個想法，差別在 M3 的「型態」分好就固定，MoE 的專家和門控會一起學、一起調整。"
        + (f"驗證期只換專家數、其他設定相同時{moe_k_h()}，" + "、".join(f"{r['K']} 位 {r['mae']:.2f}" for r in kc["rows"])
           + " 分，1 位最好（6.7 節），所以最終的 M6 只有一位專家、門控沒有作用，實際上是一個"
           + ("修正查表值" if resid else "直接預測") + "的多層感知器。" if K == 1 and kc else ""),
        train
        + f"專家{'學的是查表＋水準校正的殘差' if resid else '直接學 y'}，"
        + (f"{'' if K == 1 else '每位專家'}是 {n_in} → {c.get('H')} → 24 的多層感知器" if c.get("H")
           else f"{'' if K == 1 else '每位專家'}是 {n_in} → 24 的線性層")
        + f"，一次輸出一整天 24 個小時；輸入是 {n_in - 8 - (c.get('feats') != 'noref')} 個日曆特徵"
        + ("、四個月前的平常塞車水準 ref_mid" if c.get("feats") != "noref" else "") + " 加 8 條路線（全部標準化）。"
        + "早停用訓練資料裡最後 2 個連假"
        + ("，找到最佳的 epoch 數後用全部訓練資料重訓" if c.get("refit") else "，直接用早停時的模型")
        + f"；{c.get('nb', 5)} 個種子一起在 {dev_name('M6_moe')} 上訓練，預測取平均。",
        f"**超參數**（驗證期選，座標下降共 {len(J.get('grid', []))} 組）：專家 {K} 位、隱藏層 {c.get('H')}、"
        f"學習率 {c.get('lr')}、weight decay {c.get('wd')}"
        + ("" if K == 1 else "、不加「平均分配」的正則" if not c.get("bal") else f"、平均分配正則 {c.get('bal')}")
        + (f"；損失是{M6_LOSS[c['loss']]}，{M6_SCOPE[c['scope']]}" if c.get("loss") in M6_LOSS and c.get("scope") in M6_SCOPE else "")
        + "。",
    ]


# m6_moe.py 的 loss、scope 設定 → 報告的說法（loss=min：分鐘的絕對誤差；loss=log：ln 比值的絕對誤差；scope=win：只用連假窗口的日子）
M6_LOSS = {"log": " ln(行車時間÷不塞時間) 的絕對誤差", "min": "分鐘的絕對誤差"}
M6_SCOPE = {"win": "只用連假窗口訓練", "all": "用全部日子訓練"}


def hn(h):
    """連假代號 → 文中寫法：2025清明 → 2025 清明。"""
    return f"{h[:4]} {h[4:]}" if len(h) > 4 and h[:4].isdigit() else h


def paired_row(m, split):
    for x in E.get(f"paired_{split}", []):
        if x["model"] == m:
            return x
    return None


def hol_diffs(m, split):
    """[(連假, m 的 MAE − 查表＋水準校正的 MAE)]，由 m 最好到最差。"""
    rows = E.get(f"by_holiday_{split}", [])
    a = {x["hol_ref"]: x["mae"] for x in rows if x["model"] == m}
    b = {x["hol_ref"]: x["mae"] for x in rows if x["model"] == REF}
    return sorted(((h, a[h] - b[h]) for h in a if h in b), key=lambda t: t[1])


def level_row(m, level_prefix, split="test"):
    for x in E.get(f"by_level_{split}", []):
        if x["model"] == m and x["level"].startswith(level_prefix):
            return x
    return None


def near0(lo, hi):
    """信賴區間哪一端離 0 不到 0.005（顯示到小數 2 位會變成 ±0.00）；都不是 → 空字串。"""
    return "上界" if abs(hi) < 0.005 else "下界" if abs(lo) < 0.005 else ""


def ci(lo, hi):
    """95% 信賴區間「a～b」（小數 2 位、帶正負號）；有一端約等於 0 時直接說「和 0 分不開」，不寫成 +0.001 這種看起來有差的數。"""
    e = near0(lo, hi)
    return f"{lo:+.2f}～{hi:+.2f}" + (f"，{e}約 0.00，和 0 分不開" if e else "")


def hyb_ref_valid_text():
    """5.9 節：混合系統在驗證期（巢狀）和查表＋水準校正逐連假比（paired_t 的 t 區間），結論引用的勝負數出自這裡。"""
    x = PVT.get("HYB")
    if not x or "HYB" not in SV or REF not in SV:
        return ""
    return (f"和查表＋水準校正（{SV[REF]['mae']:.2f} 分）比，{x['n_hol']} 個連假裡贏 {x['wins']} 個、輸 {x['losses']} 個"
            f"（每個連假平均差 {x['mean_diff']:+.3f} 分，95% t 區間 {ci(x['t_lo'], x['t_hi'])}"
            + ("，包含 0" if x["t_lo"] < 0 < x["t_hi"] and not near0(x["t_lo"], x["t_hi"]) else "") + "）。")


def vs_ref(m):
    """和查表＋水準校正比：兩期各差多少、逐連假贏幾個、95% 信賴區間、測試期差最多的連假（全部來自 eval.json）。"""
    if m not in SV or REF not in SV or m not in ST or REF not in ST:
        return ""
    out = []
    for split, S, lab in (("valid", SV, "驗證期"), ("test", ST, "測試期")):
        s = f"{lab} {S[m]['mae']:.2f} 對 {S[REF]['mae']:.2f} 分（{dd(S[m]['mae'], S[REF]['mae']):+.2f}）"
        pr = paired_row(m, split)
        if pr:
            ties = pr["n_hol"] - pr["wins"] - pr["losses"]
            s += (f"，{pr['n_hol']} 個連假贏 {pr['wins']} 個、輸 {pr['losses']} 個"
                  + (f"、{ties} 個和查表＋水準校正完全一樣" if ties else ""))
            # 驗證期只有 6 個連假：區間一律用 t 區間（paired_t）；測試期維持 e1 的百分位 bootstrap
            lo, hi, kind = ((PVT[m]["t_lo"], PVT[m]["t_hi"], "95% t 區間") if split == "valid" and m in PVT else
                            (pr["ci_lo"], pr["ci_hi"], "95% 信賴區間"))
            if lo < 0 < hi:
                s += f"（逐連假差的 {kind} {ci(lo, hi)}" + ("" if near0(lo, hi) else "，包含 0") + "）"
        out.append(s)
    txt = "**和查表＋水準校正比**：" + "；".join(out) + "。"
    hd = hol_diffs(m, "test")
    gains = [f"{hn(h)}（{d:+.2f}）" for h, d in hd[:2] if d <= -0.2]
    losses = [f"{hn(h)}（{d:+.2f}）" for h, d in hd[::-1][:2] if d >= 0.2]
    if gains:
        txt += "測試期贏最多的是 " + "、".join(gains)
    if losses:
        txt += ("，" if gains else "測試期") + "輸最多的是 " + "、".join(losses)
    if gains or losses:
        txt += "。"
    return txt


def why_m4():
    m = "M4_lgbm"
    t = vs_ref(m)
    if not t:
        return ""
    hv = level_row(m, "很塞"), level_row(REF, "很塞")
    sh = ((N.get("figures") or {}).get("m4_shrink") or {}).get("test")
    if all(hv) and hv[0]["mae"] > hv[1]["mae"] and hv[0]["bias"] < hv[1]["bias"] and sh and sh["corr_top10_pct"] < 0:
        t += (f"差別主要出在最塞的時候：實際「很塞」（≥ 不塞時的 {LEVELS[-1][0]:g} 倍）的格子，它 {hv[0]['mae']:.2f} 對查表＋水準校正 {hv[1]['mae']:.2f} 分，"
              f"偏差 {hv[0]['bias']:+.2f} 對 {hv[1]['bias']:+.2f}。它會把查表值特別高的格子往下修（6.7 節）"
              + ("，測試期修的幅度超過實際需要。" if sh["corr_top10_pct"] < min(sh["need_top10_pct"], 0) else "。"))
    return t


def why_m5():
    m = "M5_lstm"
    t = vs_ref(m)
    if not t:
        return ""
    pv, hd = paired_row(m, "valid"), hol_diffs(m, "valid")
    tv = PVT.get(m)
    lo, hi = (tv["t_lo"], tv["t_hi"]) if tv else (pv["ci_lo"], pv["ci_hi"]) if pv else (0, 0)
    if pv and hd and SV[m]["mae"] > SV[REF]["mae"] and pv["wins"] * 2 >= pv["n_hol"]:
        h, d = hd[-1]
        rest = [x for _, x in hd[:-1]]
        t += (f"驗證期按格子平均輸 {dd(SV[m]['mae'], SV[REF]['mae']):.2f} 分，卻贏了 {pv['wins']} 個連假：{hn(h)}一個連假就差 {d:+.2f} 分，"
              f"其餘 {len(rest)} 個平均 {sum(rest) / len(rest):+.2f}；每個連假同樣權重的話，平均差是 {pv['mean_diff']:+.2f} 分"
              + ("，反而是贏" if pv["mean_diff"] < 0 else "") + "。"
              + (f"兩種平均的結論相反、差距都很小（{'95% t 區間' if tv else '95% 信賴區間'} {ci(lo, hi)}），"
                 f"驗證期 {pv['n_hol']} 個連假分不出它和查表＋水準校正的高下，"
                 "也說明用驗證期挑模型的不確定性很大。" if lo < 0 < hi else ""))
    return t


def why_m6():
    m = "M6_moe"
    t = vs_ref(m)
    if not t:
        return ""
    be = ((P.get(m) or {}).get("test") or {}).get("best_ep") or []
    if be:
        early = sum(1 for f in be if max(f) <= 3)
        c = (P.get(m) or {}).get("best") or {}
        if early and c.get("mode") == "resid" and c.get("rinit") == "zero":
            mx = max((abs(d) for _, d in hol_diffs(m, "test")), default=None)
            t += (f"測試期 {len(be)} 個 fold 裡，有 {early} 個的早停在所有種子都停在前 3 個 epoch，預測幾乎就是查表本身："
                  "專家從 0（＝照查表）出發，訓練資料裡最後 2 個連假（內層驗證）沒有變好，就幾乎不改。"
                  + (f"所以逐連假和查表的差距都在 ±{mx:.2f} 分以內。" if mx is not None and mx < 1 else ""))
    return t


def model_texts():
    """結果段落的文字。數字全部從 numbers.json 帶入；「誰比較好、有沒有顯著」這類判斷也由程式依數字決定。"""
    MODEL_TEXT.update(M4_lgbm=m4_text(), M5_lstm=m5_text(), M6_moe=m6_text())
    RESULT_TEXT.update(why_M4_lgbm=why_m4(), why_M5_lstm=why_m5(), why_M6_moe=why_m6())
    RESULT_TEXT.update(overall=t_overall(), paired=t_paired(), pred_actual=t_pred_actual(), cost=t_cost(), importance=t_importance(), moe=t_moe(), importance_short=t_importance_short(), moe_short=t_moe_short(),
                       cost_short=t_cost_short(), forecast=t_forecast(), conclusion=t_conclusion(),
                       conclusion_short=t_conclusion_short())


def build(heads=(), pages=()):
    """heads、pages：目錄的標題與頁碼（要先做一次才知道，見 main）。"""
    X.use(sys.modules[__name__])
    r = Report()
    cover(r)
    X.abstract(r)
    if heads:
        r.toc(heads, pages)
    for f in (X.glossary, sec_topic, sec_data, sec_clean, sec_eda, sec_models, sec_fitcheck, X.example_all, sec_results, sec_forecast,
              sec_limits, sec_conclusion):
        f(r)
    TABNUM.update({k: i + 1 for i, k in enumerate(r.tab_order)})     # 表號：第一次 build 之後文字裡的「表 n」就解析得到
    return r


def head_pages(path, heads):
    """把 docx 轉成 PDF，找出每個標題在第幾頁。沒有 LibreOffice 時回傳空的（目錄先不填頁碼，在 Word 裡更新）。"""
    if not (shutil.which("soffice") and shutil.which("pdftotext")):
        return []
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["soffice", f"-env:UserInstallation=file://{tmp}/lo", "--headless", "--convert-to", "pdf", "--outdir", tmp, str(path)],
                       check=True, capture_output=True, timeout=300)
        txt = subprocess.run(["pdftotext", "-layout", str(Path(tmp) / (path.stem + ".pdf")), "-"], check=True, capture_output=True, text=True).stdout
    flat = [["".join(x.split()) for x in p.splitlines()] for p in txt.split("\f")]
    out, at = [], 0
    for _, text in heads:
        key = "".join(text.split())
        # 標題自己佔一行；目錄那幾頁的同一行後面還有點線和頁碼，不會相等。太長折行的標題比對開頭
        at = next((i for i in range(at, len(flat)) if any(x == key or (len(x) >= 12 and key.startswith(x)) for x in flat[i])), None)
        if at is None:
            raise SystemExit(f"目錄：在 PDF 裡找不到標題「{text}」")
        out.append(at + 1)
    return out


def main():
    OUT.mkdir(exist_ok=True)
    FIGNUM.update({n: i + 1 for i, n in enumerate(build().order)})   # 第一次：只為了記下圖的順序
    model_texts()                                                     # 文字裡的「圖 n」要用到圖號
    heads = build().heads
    r = build(heads)
    bad = leftovers(r.doc)
    if bad:
        raise SystemExit("報告裡還有沒填好的地方：\n" + "\n".join(bad))
    bad = leftovers(r.doc, BANNED)
    if bad:
        raise SystemExit("報告裡出現審查改掉的寫法：\n" + "\n".join(bad))
    bad = format_issues(r.doc)
    if bad:
        raise SystemExit("報告裡的寫法前後不一：\n" + "\n".join(bad))
    path = OUT / "走國道幾點出門最不塞_期末報告.docx"
    r.doc.save(path)
    pages = head_pages(path, heads)                                   # 先量每個標題在第幾頁，再填回目錄
    if pages:
        r = build(heads, pages)
        r.doc.save(path)
    print("寫入", path, f"（{r.nfig} 張圖、{r.ntab} 個表、{sum(len(p.text) for p in r.doc.paragraphs):,} 字內文）")


# 交件前的自動檢查：說明或成績還沒產生（待補）、圖號沒解析（圖 ?）、數字格式化失敗（nan、None）。
LEFTOVER = ("待補", "圖 ?", "表 ?", "nan 分", "None", "（—）")
# 審查（12/11）改掉、不能再出現的寫法：資料截止到 2027 春節隔了 119 天（約 4 個月），不是「兩個月」；
# B1-naive 改叫「B1 查表（連假第幾天）」；不到 0.05 秒寫「不到 0.1 秒」；6.2 節的信賴區間曾把正負號寫反；
# 後悔值的對照是中位數時刻，不是「隨便挑」（隨便挑的期望值是另一個數）。
BANNED = ("兩個月", "B1-naive", "約 0.0 秒", "-0.17～0.33", "隨便挑")


# 寫法前後要一致的地方（規則式）：連假代號年份後空一格（2025 春節）、路線名「國1 五股→台中」（國和數字之間不空格）、
# 全形右引號後面不接半形空格（「M4 LightGBM」5.82）。
FORMAT = ((r"20\d\d(?:春節|清明|端午|中秋|國慶|元旦|二二八|兒童|勞動|教師|光復|雙十)", "連假代號年份後要空一格（2025 春節）"),
          (r"國 \d [\u4e00-\u9fff]{2,3}→", "路線名寫成「國1 五股→台中」（國和數字之間不空格）"),
          (r"」 ", "全形右引號後面不接半形空格"))


def format_issues(doc):
    texts = [p.text for p in doc.paragraphs] + [c.text for t in doc.tables for row in t.rows for c in row.cells]
    return [f"  {why}：{x[max(0, m.start() - 20):m.end() + 10]}" for x in texts for rx, why in FORMAT
            for m in re.finditer(rx, x)]


def leftovers(doc, keys=LEFTOVER):
    texts = [p.text for p in doc.paragraphs]
    texts += [c.text for t in doc.tables for row in t.rows for c in row.cells]
    return [f"  「{k}」：{x[:60]}" for x in texts for k in keys if k in x]


if __name__ == "__main__":
    main()
