"""報告的「逐步說明」：每一步的算式、門檻、筆數，和一個貫穿全報告的例子。w1_report.py 在各章呼叫這裡的函式。

數字讀 results/detail.json（r2_detail.py）、results/numbers.json（r0_numbers.py）、results/eval/rolling_weights.json，不手打。
W＝呼叫端的 w1_report 模組（格式化函式、圖表編號都用同一份），由 use() 帶進來。
"""
import csv
import datetime as dt
import json
import math

import numpy as np

import s4_quality as S4
import s5_relay as S5
import s6_dataset as S6
from common import DATA, FEATURE_LABEL, RESULTS, TARGET_NAME, VEHICLE
from r1_forecast import offset_label

W = None
D = json.loads((RESULTS / "detail.json").read_text())
RW = json.loads((RESULTS / "eval" / "rolling_weights.json").read_text())
EX, M, RL = D["ex"], D["models"], D["relay"]
CODES = list(D["routes"])
FF, TT = RL["ff"], RL["tt"]
WD = "一二三四五六日"


def use(mod):
    global W
    W = mod


def tt(y):
    """y（對數）→ 分鐘"""
    return FF * math.exp(y)


def pos(o, key=""):
    return offset_label(o) if o is not None else key


def ex_name():
    d = dt.date.fromisoformat(EX["date"])
    return f"{d.year} 年 {d.month} 月 {d.day} 日（春節初四）{EX['hour']} 時從台中出發往五股"


def pct(x, nd=1):
    return f"{x * 100:.{nd}f}%"


# ---------------------------------------------------------------- 前言
def glossary(r):
    r.h("符號與名詞說明", 1, new_page=False)
    r.p("以下的符號與名詞全報告共用，後面不再重複定義。", indent=False)
    cor = len(CODES)
    r.table(["符號／名詞", "意思"], [
        ["路線", f"{cor} 條返鄉與收假路線（1.2 節），南北向分開算，例如國1 五股→台中、國1 台中→五股是兩條"],
        ["門架、路段", "門架＝國道上的 ETC 感應設備；路段＝相鄰兩座門架之間"],
        ["T", "行車時間（分鐘）：小客車從起點門架不停車開到終點門架要幾分鐘"],
        ["不塞時間", f"同一條路線到 {W.D['ff_until'][:4]} 年底為止行車時間的第 5 百分位，大約是深夜沒車時的水準；每條路線一個固定值"],
        ["y", "模型學習的目標：y＝ln(T ÷ 不塞時間)。y＝0 是完全不塞，y＝0.69 是兩倍久"],
        ["T̂、ŷ", "預測值（上面加一個小帽子的都是預測）"],
        ["壅塞時段", f"T ÷ 不塞時間 ≥ {W.D['congest_ratio']} 的時段"],
        ["連假窗口", f"一個連假加上前後各 {W.D['window_pad_days']} 天；預測與評分的對象"],
        ["普通日", "不在任何連假窗口、不是颱風停班停課日等特殊日子的上班日或週末（3.4 節）"],
        ["位置鍵", "一天在連假裡的位置，例如春節「初四」、三天連假的「第 2 天」、「收假最後一天」"],
        ["平常水準", f"目標日前 {S6.REF_FROM}～{S6.REF_TO} 天普通日的行車時間；ref_mid 是白天整體水準，y_ref 是同星期類別、同小時的水準"],
        ["訓練截止日", f"連假窗口第一天的 {W.D['gap_days']} 天前。模型只能用這天以前的資料"],
        ["一折（fold）", "一個連假配一次訓練與預測"],
        ["訓練／驗證／測試", f"訓練資料用來估參數；驗證期（{len(W.T['folds']['valid'])} 個連假）用來選設定；測試期（{len(W.T['folds']['test'])} 個連假）只用來評分"],
        ["超參數", "訓練前就要先決定的設定，例如 KNN 的 K、樹的棵數；在驗證期選"],
        ["過度擬合", "模型把訓練資料的雜訊也學進去，訓練誤差很低，換成沒看過的資料卻變差"],
        ["MAE", "平均絕對誤差：預測和實際差幾分鐘，取平均（分鐘）"],
        ["MSE、RMSE", "MSE＝誤差平方的平均（分鐘²）；RMSE＝MSE 開根號（分鐘）。差得越多罰得越重"],
        ["MAPE", "平均絕對百分比誤差：誤差佔實際行車時間的百分比，取平均"],
        ["偏差", "預測減實際的平均；負的代表整體估得太短"],
    ], "符號與名詞", widths=[3.4, 12.8], size=9.5, key="glossary")


def abstract(r):
    """摘要：目的、資料、方法、結果、應用各一段。"""
    E_, fin, ref, rp = W.ETL, W.final_model(), W.REF, W.rule_pick()
    s, a, jam = W.ST, D["errors"]["test"][fin]["all"], D["errors"]["test"][fin]["jam"]
    r.h("摘要", 1)
    r.p(f"**研究目的**　連假返鄉與收假最常被問的問題是「幾點出門比較不塞」。本報告在{W.AHEAD}，"
        f"預測連假每一天、每個出發小時走國道要開多久，再從預測曲線挑出建議的出發時刻。對象是國 1、國 3、國 5 南北向共 {len(CODES)} 條路線。")
    r.p(f"**資料與前處理**　資料來自交通部高速公路局 TDCS 的 M06A 逐車旅次紀錄，{E_['first_day'][:4]} 年 {int(E_['first_day'][4:6])} 月至 "
        f"{E_['last_day'][:4]} 年 {int(E_['last_day'][4:6])} 月共 {E_['days_files']:,} 天、約 {E_['trips_total'] / 1e8:.0f} 億趟（車輛從上國道到下國道算一趟），"
        f"以及行政院人事行政總處的辦公日曆。旅次先拆成相鄰門架之間的通行紀錄，每 15 分鐘取車速中位數，再用路段接力法算出全程行車時間，"
        f"彙整成「路線 × 日期 × 出發小時」共 {sum(v['cells'] for v in D['routes'].values()):,} 筆；扣掉缺值與颱風等特殊日子，"
        f"可用的樣本是 {W.T['usable_rows']:,} 筆。")
    nm = len(W.P["HYB"]["members"])
    r.p("**方法**　由簡到難比較查表法、複迴歸、KNN、k-means、LightGBM、LSTM 與混合專家（MoE）。"
        f"驗證方式是滾動原點回測：每個連假只用 {W.D['gap_days']} 天以前的資料訓練，以 {len(W.T['folds']['valid'])} 個連假選設定，"
        f"再用沒看過的 {len(W.T['folds']['test'])} 個連假（2025～2026 年）評分。{W.best_count_text()}，"
        f"所以最終採用**混合系統**：先依預測的塞車程度分成三種情況，再把 {nm} 個模型的預測加權平均，權重只用驗證期決定（{W.hyb_disclosure()}）。")
    best_t = min(s, key=lambda m: s[m]["mae"])
    r.p(f"**結果**　測試期 {a['n']:,} 筆，混合系統的 MAE 是 {s[fin]['mae']:.2f} 分鐘、RMSE {a['rmse']:.1f} 分鐘、MAPE {pct(a['mape'])}；"
        f"壅塞時段（{jam['n']:,} 筆）誤差大得多，MAE {jam['mae']:.1f} 分鐘、RMSE {jam['rmse']:.1f} 分鐘、MAPE {pct(jam['mape'])}，而且多半估得太短（6.1 節）。"
        f"對照之下，單一模型裡驗證期最好的{W.Q(rp)}是 {s[rp]['mae']:.2f} 分鐘，比較基準（{W.REF_TERM}）{s[ref]['mae']:.2f} 分鐘"
        + W.abstract_paired_text()
        + (f"；測試期最準的是{W.Q(best_t)}（{s[best_t]['mae']:.2f} 分鐘）" if best_t != fin else "") + "。"
        + (f"拿來決定幾點出門，連假當天照預測出發，平均只比最快的時刻多花 {W.fx(W.DEP['day']['loss']['holiday'][fin])} 分鐘，"
           f"固定早上 {W.DEP['day']['hours'][0]} 點出發則多 {W.fx(W.DEP['day']['loss']['holiday']['first'])} 分鐘；"
           "但要估連假白天會開多久，查表仍比較準（6.1、6.4 節）。" if W.DEP else ""))
    r.p("**應用**　" + W.key_reco())


# ---------------------------------------------------------------- 第一章
def flow(r):
    n = D["routes"].values()
    cells, miss, special = (sum(v[k] for v in n) for k in ("cells", "missing", "special"))
    r.h("1.5 整體流程與資料量", 2)
    r.p(f"{W.fref('det_flow')} 是資料從原始紀錄變成訓練樣本的過程。原始資料有 {D['etl']['trips']:,} 趟旅次，但模型不是直接讀旅次："
        "一趟旅次只說明一輛車從哪裡開到哪裡，並不等於「某條路線、某個鐘點出發要開多久」的答案。"
        f"所以先把旅次彙整成每條路線、每一天、每個出發小時一個行車時間，得到 {len(CODES)} × {W.ETL['days_files']:,} × 24＝{cells:,} 筆，"
        f"再扣掉算不出來的 {miss:,} 筆與特殊日子的 {special:,} 筆，剩下 {W.T['usable_rows']:,} 筆。"
        f"也就是說，每一趟旅次都讀過、拆過，其中小客車在這 {len(CODES)} 條路線上的 {D['etl']['used']['passages'] / 1e8:.0f} 億筆路段通行紀錄用來算行車時間；"
        "36 萬筆是彙整之後的樣本數，不是只抽了 36 萬輛車。")
    r.fig("det_flow", "從原始旅次到模型樣本：每一步的筆數", width=13.5)
    r.table(["步驟", "做什麼", "得到什麼", "章節"], [
        ["1 下載", f"逐日下載 M06A 壓縮檔（{W.ETL['days_files']:,} 個）", f"{D['etl']['trips']:,} 趟旅次（{W.ETL['days_with_trip_count']:,} 天有留下筆數）", "2.1"],
        ["2 拆成路段", "把每趟旅次經過的門架兩兩配對，算出每一段的車速，只留小客車", f"{D['etl']['used']['passages']:,} 筆通行紀錄（{len(CODES)} 條路線範圍內）", "3.1"],
        ["3 每 15 分鐘彙整", "同一路段、同一個 15 分鐘的車速取中位數", f"{D['etl']['used']['rows']:,} 格", "3.1"],
        ["4 路段接力", "從起點一段一段接到終點，算出全程行車時間；同一小時 4 個出發時刻取平均", f"{cells:,} 筆（路線 × 日期 × 小時）", "3.3"],
        ["5 清理", "去掉缺值、颱風與豪雨停班停課、全線車流異常低的日子", f"{W.T['usable_rows']:,} 筆", "3.2"],
        ["6 加上特徵", "日曆、連假位置、平常水準等事前就知道的資訊", "每筆樣本一列特徵", "3.4"],
        ["7 訓練與選設定", "每個連假只用訓練截止日以前的資料訓練；用驗證期選設定", f"驗證 {D['errors']['valid']['HYB']['all']['n']:,} 筆", "五"],
        ["8 評分", "用沒看過的連假評分一次", f"測試 {D['errors']['test']['HYB']['all']['n']:,} 筆", "六"],
        ["9 預測", "用到最後一天的資料重新訓練，預測 2027 春節", f"{W.T['forecast_rows']:,} 筆預測", "七"],
    ], "分析流程一覽", widths=[2.6, 6.8, 5.4, 1.4], size=9, key="steps")


# ---------------------------------------------------------------- 第二章
def raw_rows(r):
    r.h("2.1.1 一筆旅次怎麼讀", 3)
    a, b, c = RL["rows"][0], RL["rows"][1], RL["rows"][1]["g2"]
    t0 = dt.datetime.fromisoformat(EX["date"] + " 17:00:12")
    t1, t2 = t0 + dt.timedelta(seconds=410), t0 + dt.timedelta(seconds=410 + 582)
    f = lambda t: f"{t:%Y-%m-%d %H:%M:%S}"
    r.p("M06A 是沒有標題列的 CSV，一行一趟旅次、8 個欄位。下面這一行是照格式寫出來的示意，不是真實車輛的紀錄：")
    r.mono(f"31,{f(t0)},{a['g']},{f(t2)},{c},{a['km'] + b['km']:.1f},Y,{f(t0)}+{a['g']}; {f(t1)}+{b['g']}; {f(t2)}+{c}")
    v1, v2 = a["km"] / 410 * 3600, b["km"] / 582 * 3600
    r.p(f"意思是：一輛小客車（31）在 {t0:%H:%M:%S} 通過 {a['g']}（國 1 北向 177.4 公里，台中），{t1:%H:%M:%S} 通過 {b['g']}，"
        f"{t2:%H:%M:%S} 通過 {c} 後離開國道。最後一欄 TripInformation 記著沿途每一座門架的通過時間，本報告主要就是用這一欄。拆開之後是兩段：")
    r.table(["路段", "距離（公里）", "經過時間（秒）", "平均車速（公里／小時）"], [
        [f"{a['g']} → {b['g']}", f"{a['km']}", "410", f"{a['km']} ÷ 410 × 3600＝{v1:.1f}"],
        [f"{b['g']} → {c}", f"{b['km']}", "582", f"{b['km']} ÷ 582 × 3600＝{v2:.1f}"]],
        "示意旅次拆成路段後的樣子", widths=[5.2, 2.6, 3.0, 5.2], align_right=(1, 2), key="onetrip")
    r.h("2.1.2 資料量與車種", 3)
    dl = W.N["download"]
    r.p(f"{dl['days']:,} 個壓縮檔合計 {dl['bytes_total'] / 1e9:.1f} GB，每天的中位數是 {dl['bytes_median'] / 1e6:.0f} MB（最小 {dl['bytes_min'] / 1e6:.0f}、最大 {dl['bytes_max'] / 1e6:.0f} MB）。"
        "原始檔處理完就刪除，隨時可以從官網重新下載；留下的是彙整後的三張表（3.1 節）。")
    r.p(f"{W.tref('years')} 是每一年的旅次數，以及彙整之後得到幾筆樣本。")
    yrs = D["etl"]["trips_by_year"]
    rows = [[f"{y['yr']}", f"{y['days']}", f"{yrs[str(y['yr'])]['trips'] / 1e8:.2f} 億", f"{y['cells']:,}", f"{y['usable']:,}", f"{y['window']:,}"] for y in D["years"]]
    rows.append(["合計", f"{sum(y['days'] for y in D['years']):,}", f"{D['etl']['trips'] / 1e8:.2f} 億", f"{sum(y['cells'] for y in D['years']):,}", f"{W.T['usable_rows']:,}", f"{W.T['window_usable_rows']:,}"])
    r.table(["年", "天數", "旅次", "路線×日×時", "可用樣本", "其中連假窗口內"], rows,
            f"各年的資料量（2021 年從 6 月 22 日開始，2026 年到 10 月 5 日；2021、2026 年各有 1 天沒有留下旅次筆數）", widths=[1.8, 1.8, 2.6, 2.8, 2.8, 3.2], align_right=(1, 2, 3, 4, 5), key="years")
    bv = D["etl"]["volume"]["by_vt"]
    tot = sum(bv.values())
    rows = [[f"{v}　{VEHICLE[int(v)]}", f"{n:,}", pct(n / tot, 2)] for v, n in sorted(bv.items(), key=lambda x: -x[1]) if int(v) in VEHICLE]
    r.table(["車種", "門架通過次數", "佔比"], rows, "各車種的門架通過次數（全國道、全部日期；一輛車每過一座門架算一次）", widths=[4.6, 5.0, 2.6], align_right=(1, 2), key="vt")
    r.p((f"另外有 {bv['0']:,} 次車種代碼不明，沒有使用。" if bv.get("0") else "") + "本報告只用小客車：返鄉的人多半開小客車，貨車與大客車的速限和行駛方式不同，混在一起會讓車速中位數變低。")


def describe(r):
    r.h("2.3.1 各路線的敘述統計", 3)
    q = D["describe"]
    r.p(f"{W.tref('desc')} 是 {W.T['usable_rows']:,} 筆可用樣本的行車時間。平均數都比中位數大，最大值是中位數的 "
        f"{min(v['max'] / v['med'] for v in q.values()):.1f}～{max(v['max'] / v['med'] for v in q.values()):.1f} 倍：分布往右拖一條長尾巴，少數時段特別塞。")
    r.table(["路線", "筆數", "平均", "標準差", "最小", "Q1", "中位數", "Q3", "95%", "最大", "偏態", "壅塞比例"],
            [[TARGET_NAME[c], f"{v['n']:,}", *[f"{v[k]:.1f}" for k in ("mean", "std", "min", "q1", "med", "q3", "p95", "max")], f"{v['skew']:.2f}", pct(v["cong"])] for c, v in q.items()],
            f"各路線行車時間的敘述統計（分鐘；Q1、Q3＝第 25、75 百分位；壅塞比例＝行車時間 ≥ 不塞時 {W.D['congest_ratio']} 倍的比例）",
            widths=[3.0, 1.4, 1.15, 1.2, 1.15, 1.15, 1.2, 1.15, 1.15, 1.15, 1.1, 1.5], size=8, pad=0.1, align_right=tuple(range(1, 12)), key="desc")
    r.p("標準差與偏態係數的算式如下，x̄ 是平均數、s 是標準差、n 是筆數。偏態係數 0 代表左右對稱，正的越大，右邊的尾巴拖得越長。")
    r.eq(r"s=\sqrt{\frac{1}{n-1}\sum_{i=1}^{n}(x_{i}-\bar{x})^{2}}")
    r.eq(r"\text{偏態係數}=\frac{\frac{1}{n}\sum_{i=1}^{n}(x_{i}-\bar{x})^{3}}{s^{3}}")


def corr(r):
    F, p = W.N["follow"], D["explore"]["pair"]
    P_ = F["persist"]
    r.h("2.4.1 相關係數怎麼算", 3)
    r.p("Pearson 相關係數 r 量兩個數值「一起變大變小」的程度，介於 −1～1：")
    r.eq(r"r=\frac{\sum_{i=1}^{n}(x_{i}-\bar{x})(y_{i}-\bar{y})}{\sqrt{\sum_{i=1}^{n}(x_{i}-\bar{x})^{2}}\sqrt{\sum_{i=1}^{n}(y_{i}-\bar{y})^{2}}}")
    r.p("Spearman 等級相關係數是先把 x、y 各自換成名次，再代進同一個式子；它不要求直線關係，也不容易被極端值影響，所以前面比較特徵時用它。"
        "相關比 η² 用在分組的特徵（例如「連假第幾天」）：看各組平均之間的差異，佔全部變異的比例。")
    r.eq(r"\eta^{2}=\frac{\sum_{g}n_{g}(\bar{y}_{g}-\bar{y})^{2}}{\sum_{i=1}^{n}(y_{i}-\bar{y})^{2}}")
    r.p("式子裡 g 是組別、n 的下標 g 是那一組的筆數、ȳ 的下標 g 是那一組的平均。")
    r.h("2.4.2 前一年塞的時段，今年是不是也塞", 3)
    r.p(f"查表法和大部分模型都假設「歷史會重演」，所以先檢查這個假設。把同一個連假、同一個位置、同一條路線、同一個鐘點的前一年和今年配成一對"
        f"（{F['years'][0]}～{F['years'][-1]} 年，共 {p['n']:,} 對），兩年的 y 的相關係數是 **{p['r']:.2f}**（{W.fref('det_pair')}），是中高度的正相關；"
        f"r²＝{p['r'] ** 2:.2f}，表示用前一年的值做一條直線，可以解釋今年約 {p['r'] ** 2 * 100:.0f}% 的變異。換成比例來看：")
    r.bullets([
        f"前一年壅塞的 {P_['after_cong']['n']:,} 個時段，今年有 {P_['after_cong']['pct']:.0f}% 也壅塞。",
        f"前一年不壅塞的 {P_['after_free']['n']:,} 個時段，今年只有 {P_['after_free']['pct']:.0f}% 變成壅塞。",
        f"只看春節，前一年壅塞的 {P_['cny_after_cong']['n']} 個時段，今年有 {P_['cny_after_cong']['pct']:.0f}% 也壅塞。",
    ])
    r.p("會這樣的原因是放假的結構每年差不多：第一天很多人同時離開都會區，收假前一兩天很多人同時回來，車流就集中在同樣的方向和鐘點。"
        "剩下沒重演的部分，來自連假長度不同、天氣、事故和新的管制措施。相關只說明兩年會一起塞，不代表前一年的塞車「造成」今年的塞車。")
    r.fig("det_pair", f"前一年與今年同一個時段的塞車程度（{F['until'][:4]} 年底以前；圖上隨機畫 {len(p['dots']):,} 點，相關係數用全部 {p['n']:,} 對算）", width=9.5)
    r.h("2.4.3 連假位置與方向", 3)
    r.p(f"{W.tref('direction')} 把白天出發的時段依「連假第一天、收假最後一天、普通日」和方向分開，算壅塞的比例。")
    row = lambda name, k: [name, *[f"{F[d][k]['pct']:.1f}%（{F[d][k]['cong']:,}／{F[d][k]['n']:,}）" for d in ("S", "N")]]
    r.table(["白天 6～21 時出發", "南下壅塞的比例", "北上壅塞的比例"], [row("連假第一天", "first"), row("收假最後一天", "last"), row("普通日", "normal")],
            f"連假位置、方向與壅塞比例（{F['until'][:4]} 年底以前；括號＝壅塞的筆數／全部筆數）", widths=[4.2, 5.6, 5.6], align_right=(1, 2), key="direction")
    r.p(f"同樣是連假第一天，南下有 {F['S']['first']['pct']:.0f}% 的時段壅塞，北上只有 {F['N']['first']['pct']:.0f}%；收假最後一天反過來，南下 {F['S']['last']['pct']:.0f}%、北上 {F['N']['last']['pct']:.0f}%。"
        "位置和方向要一起看才有意義，這就是統計上的**交互作用**，也是單純把特徵相加的複迴歸會估錯的原因（5.2 節）。")
    q = D["explore"]["routes"]
    pc = lambda a, b: f"{q['both'][a][b] * 100:.0f}%"
    nm = lambda c: TARGET_NAME[c]
    S1, S3, S5, N1, N5 = "N1_TPE_TXG", "N3_TPE_TXG", "N5_TPE_ILA", "N1_TXG_TPE", "N5_ILA_TPE"
    r.h("2.4.4 路線之間的相關怎麼解讀", 3)
    r.p(f"{W.fref('eda_05_correlation')} (b) 的每一格是兩條路線的 Spearman 等級相關：把 {q['until'][:4]} 年底以前 8 條路線都有資料的 {q['days']:,} 天，各自依當天白天的平均塞車程度排名，再看兩條路線的名次有多一致。"
        f"對角線是自己和自己，一定是 1。{W.tref('routepair')} 換成比例：一條路線最塞的 {q['top_q'] * 100:.0f}% 日子（{q['top_n']} 天）裡，另一條也在自己最塞的 {q['top_q'] * 100:.0f}% 的有多少；兩條路線互不相關的話，大約只有 {q['top_q'] * 100:.0f}%。")
    r.table(["比較", "路線", "相關係數", "同樣最塞的比例"], [[k, f"{nm(a)} 和 {nm(b)}", f"{q['corr'][a][b]:.2f}", pc(a, b)] for k, a, b in
             (("同方向，不同國道", S1, S3), ("同方向，國 5", S1, S5), ("同一段路，反方向", S1, N1), ("反方向，國 5", S1, N5))],
            f"以{nm(S1)}最塞的 {q['top_n']} 天為準，其他路線是不是也最塞", widths=[3.8, 6.6, 2.2, 3.0], align_right=(2, 3), key="routepair")
    day = lambda c: "一二三四五六日"[max(range(7), key=lambda i: q["weekday"][c][i])]
    r.bullets([
        f"**同方向會一起塞**：國 1 和國 3 是平行的兩條路，同一天往同一個方向的車變多時，兩條都會塞。{nm(S1)}最塞的日子，{nm(S3)}有 {pc(S1, S3)} 也最塞。",
        f"**國 5 的時間不太一樣**：平均起來{nm(S1)}是週{day(S1)}最塞、{nm(S5)}是週{day(S5)}最塞；北上則都是週{day(N1)}最塞。" if day(N1) == day(N5) else f"**國 5 的時間不太一樣**：{nm(S1)}是週{day(S1)}最塞、{nm(S5)}是週{day(S5)}最塞。",
        f"**反方向比較少在同一天最塞**：連假第一天南下有 {F['S']['first']['pct']:.0f}% 的時段壅塞、北上只有 {F['N']['first']['pct']:.0f}%，最後一天反過來（{W.tref('direction')}）。",
    ])
    r.p("這就是模型的設計依據：LightGBM 把 8 條路線合在一起訓練，塞車的規律可以互相借用；但路線（含方向）本身要當成一個特徵，不能只看日期。")


def scaling(r):
    c = D["features"]["cols"]
    f = [("to_next_c", "天"), ("hol_len_c", "天"), ("ref_mid_log", "")]
    r.h("2.5.1 縮放的算式與例子", 3)
    r.p("標準化（z 分數）把每個特徵減掉平均、除以標準差，變成「離平均幾個標準差」；最小最大縮放把每個特徵壓到 0～1：")
    r.eq(r"z=\frac{x-\bar{x}}{s}\quad \quad x'=\frac{x-\min\text{}(x)}{\max\text{}(x)-\min\text{}(x)}".replace(r"\min\text{}", r"\text{min}").replace(r"\max\text{}", r"\text{max}"))
    r.table(["特徵", "原始值 x", "平均", "標準差", "標準化 z"],
            [[FEATURE_LABEL[k], f"{c[k]['ex']:.3g}", f"{c[k]['mean']:.3f}", f"{c[k]['std']:.3f}", f"({c[k]['ex']:.3g} − {c[k]['mean']:.3f}) ÷ {c[k]['std']:.3f}＝{(c[k]['ex'] - c[k]['mean']) / c[k]['std']:+.2f}"] for k, _ in f],
            f"標準化的例子：{ex_name()}那一筆（平均與標準差這裡用連假窗口全部 {D['features']['n']:,} 筆算；正式訓練時只用該折訓練資料的平均與標準差）",
            widths=[4.2, 2.0, 2.0, 2.0, 6.0], size=9, align_right=(1, 2, 3), key="zscore")
    r.p("縮放之後三個特徵的單位都是「標準差」，算距離時才不會只看數字最大的那一個。")


# ---------------------------------------------------------------- 第三章
def agg_steps(r):
    e = D["etl"]
    r.h("3.1.1 從旅次到路段車速：五個步驟", 3)
    r.numbered([
        "**拆開**：TripInformation 用分號分隔，每一項是「通過時間＋門架代碼」。一趟旅次經過幾座門架，就拆成幾列。",
        "**配對**：同一趟旅次依時間排序，相鄰兩座門架配成一段。兩座門架要在同一條國道、同一個方向才算；匝道上的門架沒有里程，不用。",
        "**算車速**：距離由門架代碼的里程相減得到（01F1774N 是 177.4 公里），時間由兩次通過時間相減。",
        "**去掉不合理的值**：距離或時間不是正數、車速低於 1 或高於 200 公里／小時的紀錄刪除。這些多半是門架時鐘或配對出錯，或在服務區停很久。",
        f"**每 {S5.BIN} 分鐘取中位數**：依照通過前一座門架的時間，把紀錄放進 {S5.BIN} 分鐘一格，記下這一格的車速中位數與車數。",
    ])
    r.eq(r"v=\frac{d}{t_{2}-t_{1}}\times 3600")
    r.p("式子裡 v 是車速（公里／小時），d 是兩座門架的距離（公里），t 是通過時間（秒）。用中位數而不用平均數，是因為少數進服務區休息的車會讓時間變得很長，"
        f"平均數會被拉偏，中位數不會。{S5.BIN} 分鐘一格的理由是：夠短，看得出尖峰怎麼變化；也夠長，大部分格子都有幾十到幾百台車。")
    r.h("3.1.2 彙整後的三張表", 3)
    sz = {k: v["bytes"] / 1e6 for k, v in e.items() if isinstance(v, dict) and "bytes" in v}
    r.table(["表", "一列是什麼", "列數", "涵蓋的紀錄", "檔案大小"], [
        ["路段車速", "路段 × 15 分鐘：小客車車速中位數、車數、距離", f"{e['segment']['rows']:,}", f"{e['segment']['passages']:,} 筆小客車通行（全國道 {e['segment']['pairs']} 種門架配對）", f"{sz['segment']:,.0f} MB"],
        ["門架通過量", "門架 × 車種 × 15 分鐘：通過幾台", f"{e['volume']['rows']:,}", f"{e['volume']['passages']:,} 次通過（全部車種）", f"{sz['volume']:,.0f} MB"],
        ["直達旅次", "真的從路線起點開到終點的每一台車：出發時間、行車時間", f"{e['corridor']['rows']:,}", f"其中小客車 {e['corridor']['cars']:,} 台", f"{sz['corridor']:,.0f} MB"],
    ], "彙整後的三張表", widths=[2.3, 5.2, 2.6, 4.4, 1.9], size=9, align_right=(2, 4), key="threetables")
    r.p(f"路段車速是預測目標的來源（3.3 節），其中 {len(CODES)} 條路線用得到的部分是 {e['used']['passages']:,} 筆通行、{e['used']['rows']:,} 格；"
        "門架通過量用來判斷哪些日子車流異常（3.2 節）；直達旅次只用來驗證接力法，不當預測目標。")


def quality(r):
    Q = D["routes"]
    r.h("3.2.1 每條規則的門檻", 3)
    r.table(["規則", "門檻", "為什麼這樣定"], [
        ["車速合理範圍", "1～200 公里／小時", "超出範圍的多半是時鐘、配對錯誤或長時間停留"],
        ["一格最少車數", f"{S5.MIN_N} 台", "太少時中位數不可靠"],
        ["合併鄰近格子", f"不到 {S5.POOL_N} 台時，和前後各 {S5.POOL_K} 格（共 {S5.BIN * (2 * S5.POOL_K + 1)} 分鐘）合併，取以車數加權的中位數", "深夜車少，借用前後半小時的資料"],
        ["路段當天是否存在", f"一天至少 {S5.LINK_MIN_DAILY} 台", "門架換代碼或還沒啟用時，配對會只剩零星幾台"],
        ["車流中斷", f"車數低於同一鐘點平常的 {S5.COLLAPSE * 100:.0f}%（平常至少 {S5.TYP_MIN} 台才判斷）", "夜間封閉施工、來源資料中斷時，剩下的少數車不代表一般情況"],
        ["小時的目標值", "4 個出發時刻至少 3 個有值", "避免只用一兩個時刻代表整個小時"],
        ["全線車流異常低", f"全國道小客車日車流低於平常的 {S4.LOW_RATIO * 100:.0f}%", "颱風、豪雨等，沒有代表性"],
    ], "資料品質的門檻", widths=[3.0, 6.6, 6.6], size=9, key="thresholds")
    r.p(f"「全線車流異常低」的平常值，是前後 {S4.WINDOW} 天內同一個星期幾的日車流中位數（不含自己，也不含連假）。第一輪把異常的日子找出來，"
        "第二輪把它們排除後重算一次，避免連續幾天颱風互相拉低標準：")
    r.eq(r"\text{比例}_{d}=\frac{V_{d}}{\text{median}\left\{V_{d'}:\left|d'-d\right|\le " + str(S4.WINDOW) + r",\,\text{同星期幾}\right\}}<" + f"{S4.LOW_RATIO}")
    r.p("V 是全國道小客車的日車流。被標記的日子列在附錄三。")
    r.h("3.2.2 缺值有多少、為什麼缺", 3)
    s = lambda k: sum(v[k] for v in Q.values())
    rows = [[TARGET_NAME[c], f"{v['dep15']:,}", f"{v['why1']:,}", f"{v['why2']:,}", f"{v['why3']:,}", f"{v['cells']:,}", f"{v['missing']:,}", f"{v['special']:,}", f"{v['usable']:,}"] for c, v in Q.items()]
    rows.append(["合計", *[f"{s(k):,}" for k in ("dep15", "why1", "why2", "why3", "cells", "missing", "special", "usable")]])
    r.table(["路線", "15 分鐘出發時刻", "斷鏈", "車流中斷", "樣本不足", "小時數", "缺值", "特殊日子", "可用"], rows,
            "各路線的缺值與原因（前四欄以 15 分鐘的出發時刻計，後四欄以小時計）", widths=[2.8, 2.0, 1.3, 1.7, 1.7, 1.6, 1.4, 1.7, 1.7], size=8.5, align_right=tuple(range(1, 9)), key="missing")
    r.p(f"缺值總共 {s('missing'):,} 筆，佔 {s('missing') / s('cells') * 100:.1f}%，主因是車流中斷（{s('why2'):,} 個出發時刻）。"
        "路線越長，經過的路段越多，只要一段中斷就接不下去，所以國 1 五股與高雄之間缺得最多。"
        "缺值直接不用，不用平均或內插補：補出來的值不是真的觀測，拿來訓練會讓模型學到自己編的資料，拿來評分也沒有意義。")


def relay(r):
    ds, rows = RL["deps"], RL["rows"]
    r.h("3.3.1 接力法的算式", 3)
    r.p("把路線從起點到終點分成 K 段。t 的下標 1 是出發時刻；第 k 段的距離是 d，車速 v 取「開到這一段時」那個 15 分鐘格的中位數。")
    r.eq(r"t_{k+1}=t_{k}+\frac{d_{k}}{v_{k}(t_{k})}\times 60\quad \quad T=t_{K+1}-t_{1}=\sum_{k=1}^{K}\frac{d_{k}}{v_{k}(t_{k})}\times 60")
    r.p("每一小時算 4 個出發時刻（0、15、30、45 分），4 個 T 的平均就是這個小時的行車時間。每一座門架的「下一座」取當天配對數最多的那一座，"
        "所以門架新增、換代碼時會自動接上新的門架。")
    r.h(f"3.3.2 例子：2026 春節初四 17 時，台中→五股", 3)
    r.p(f"全報告用同一筆樣本當例子：{ex_name()}。{W.fref('det_relay')} 的底色是每一段每個 {S5.BIN} 分鐘的車速（越深越慢），橘線是 17:00 出發那輛虛擬車的位置；"
        f"線越平代表越塞。{W.tref('relayrows')} 是它一段一段接起來的過程。")
    r.fig("det_relay", "接力法的例子：每一段都用開到那裡時的車速")
    km = sum(x["km"] for x in rows)
    r.table(["段", "從", "到", "距離（公里）", "開到這裡的時刻", "用哪一格", "這格的車數", "車速中位數", "這段幾分鐘", "累計（分）"],
            [[i, x["g"], x["g2"], x["km"], x["at"], x["bin"], f"{x['n']:,}", f"{x['kmh']:.1f}", f"{x['tt']:.2f}", f"{x['cum']:.2f}"] for i, x in enumerate(rows, 1)],
            f"17:00 從台中出發的接力過程（{len(rows)} 段、共 {km:.1f} 公里）", widths=[0.9, 2.1, 2.1, 1.6, 2.0, 1.5, 1.6, 1.7, 1.6, 1.5], size=8, align_right=(0, 3, 4, 5, 6, 7, 8, 9), key="relayrows")
    x = rows[0]
    r.p(f"以第 1 段為例：{x['km']} 公里 ÷ {x['kmh']:.1f} 公里／小時 × 60＝{x['tt']:.2f} 分鐘，所以 {rows[1]['at'][:5]} 左右開到第 2 段，第 2 段就用 {rows[1]['bin']} 那一格的車速。"
        "四個出發時刻各接一次：")
    r.table(["出發", "到達", "行車時間（分）", "沿途用到的小客車通行紀錄"], [[d["dep"], d["arr"], f"{d['tt']:.1f}", f"{d['cars']:,} 筆"] for d in ds] + [["平均", "—", f"{RL['tt']:.1f}", f"4 次合計 {sum(d['cars'] for d in ds):,} 筆"]],
            "17 時的 4 個出發時刻", widths=[2.4, 2.4, 3.6, 5.6], align_right=(2, 3), key="fourdeps")
    r.p(f"（{' ＋ '.join(f'{d['tt']:.1f}' for d in ds)}）÷ 4＝**{RL['tt']:.1f} 分鐘**，這就是這一筆樣本的行車時間 T。"
        f"這條路線的不塞時間是 {FF:.1f} 分鐘，所以是不塞時的 {RL['tt'] / FF:.2f} 倍。"
        f"光是 17:00 出發的這一次就用到 {ds[0]['cars']:,} 筆真實車輛的通行紀錄，{W.T['usable_rows']:,} 筆樣本就是這樣一筆一筆算出來的。")
    k = D["links"]
    r.h("3.3.3 車少的時候怎麼辦", 3)
    r.p(f"{k['links']} 種門架配對、每天 96 格，路段存在的日子共有 {k['alive']:,} 格。其中 {pct(k['direct'] / k['alive'])} 的格子至少有 {S5.POOL_N} 台車，直接用自己的中位數；"
        f"{pct(k['pooled'] / k['alive'])} 不到 {S5.POOL_N} 台（多半是深夜），和前後各 {S5.BIN * S5.POOL_K} 分鐘合併；{pct(k['collapsed'] / k['alive'], 2)} 判定為車流中斷，給缺值。"
        "加權中位數的意思是：把五格的車速由小到大排，一路累加車數，累加到一半時的那個車速。")


FEATS = {
    "is_off": ("辦公日曆標示放假＝1，否則 0", ""), "wd_sin": ("sin(2π(w−1)/7)，w＝星期幾（1～7）", ""), "wd_cos": ("cos(2π(w−1)/7)", ""),
    "is_mon": ("星期一＝1", ""), "is_fri": ("星期五＝1", ""), "is_sat": ("星期六＝1", ""), "is_sun": ("星期日＝1", ""),
    "in_win": ("在連假或前後 3 天＝1", ""), "in_hol": ("連假當天＝1", ""), "is_pre": ("連假前 3 天內＝1", ""), "is_post": ("收假後 3 天內＝1", ""),
    "is_last": ("連假最後一天＝1", ""), "is_first": ("連假第一天＝1", ""), "rel_start_c": ("日期 − 連假第一天；截在 −4～10，窗口外＝−4", ""),
    "rel_end_c": ("日期 − 連假最後一天；截在 −10～4，窗口外＝4", ""), "hol_len_c": ("連假共幾天，窗口外＝0", ""),
    "hol_day_frac": ("(第幾天 − 0.5) ÷ 連假天數；連假前＝0、收假後＝1、窗口外＝−1", ""), "cny": ("春節窗口＝1", ""), "cny_core": ("春節期間、最後一天以前＝1", ""),
    "fest_off_c": ("春節：日期 − 初一，截在 −7～9；其他＝0", ""), "fest_day_c": ("春節：初一是連假第幾天；其他＝0", ""), "qingming": ("清明窗口＝1", ""),
    "to_next_c": ("離下一個連假幾天，最多算 60；連假中＝0", ""), "from_prev_c": ("離上一個連假幾天，最多算 60；連假中＝0", ""),
    "next_len_c": ("下一個連假共幾天", ""), "prev_len_c": ("上一個連假共幾天", ""), "makeup": ("補班的星期六＝1", ""), "worker_off": ("勞工放假、公務機關不放＝1", ""),
    "single_hol": ("平日的單日國定假日＝1", ""), "near_single": ("單日假當天與前後一天＝1", ""), "ref_mid_log": ("ln(ref_mid)", ""),
    "doy_sin": ("sin(2π × 一年中第幾天 ÷ 365.25)", ""), "doy_cos": ("cos(2π × 一年中第幾天 ÷ 365.25)", ""),
    "h_sin": ("sin(2πh/24)，h＝出發小時", ""), "h_cos": ("cos(2πh/24)", ""), "h_sin2": ("sin(4πh/24)", ""), "h_cos2": ("cos(4πh/24)", ""),
    "y_ref": ("ln(平常同星期類別、同小時的中位數 ÷ 不塞時間)", ""),
}


def features(r):
    q, c, R = D["explore"]["dist"], D["features"]["cols"], D["ref"]
    assert set(FEATS) == set(c), set(FEATS) ^ set(c)
    r.h("3.4.1 目標值取對數", 3)
    r.eq(r"y=\ln\left(\frac{T}{T_{\text{不塞}}}\right)\quad \quad T=T_{\text{不塞}}\times e^{y}")
    r.p("先除以不塞時間，讓長短不同的路線可以放在一起；再取自然對數，把右邊的長尾巴收回來。"
        f"以連假白天的 {q['n']:,} 筆來看（2024 年底以前），T ÷ 不塞時間的偏態係數是 {q['ratio']['skew']:.2f}，取對數後降到 {q['log']['skew']:.2f}（{W.fref('det_dist')}）。"
        f"只看 T 的話會看到三座山（偏態 {q['T']['skew']:.2f}），那是國 5、到台中、到高雄三種路線長度，不是塞車程度。")
    r.fig("det_dist", "行車時間、除以不塞時間、再取對數之後的分布（連假白天 6～21 時出發）")
    r.p(f"例子那一筆：y＝ln({TT:.1f} ÷ {FF:.1f})＝ln({TT / FF:.3f})＝**{RL['y']:.3f}**。模型預測的是 y，評分前再換回分鐘。"
        "取對數還有一個好處：y 差 0.1 大約就是行車時間差 10%，長路線和短路線的誤差可以用同一把尺。")
    r.h("3.4.2 每個特徵的算式、範圍與例子", 3)
    r.p(f"{W.tref('featdef')} 列出全部 {len(c)} 個數值特徵。最右欄是例子那一筆的值，可以對照：2 月 20 日是星期五、九天連假的第 {RL['holiday_day']} 天、初四。"
        f"另外還有 {len(CODES)} 個路線欄位（one-hot：是這條路線就是 1，其他都是 0）和位置鍵（文字，例子是「{offset_label(3)}」）。")
    r.table(["特徵", "算式", "最小", "最大", "例子"], [[FEATURE_LABEL[k], v[0], f"{c[k]['min']:.3g}", f"{c[k]['max']:.3g}", f"{c[k]['ex']:.3g}"] for k, v in FEATS.items()],
            f"全部數值特徵的定義（範圍取自連假窗口的 {D['features']['n']:,} 筆）", widths=[4.4, 7.6, 1.4, 1.4, 1.5], size=8.5, align_right=(2, 3, 4), key="featdef")
    r.p("星期幾和鐘點用 sin、cos 兩個值表示，是因為它們會循環：23 時的下一個小時是 0 時，直接用數字 23 和 0 會被當成差很遠；換成圓上的座標，相鄰的鐘點距離就是近的。")
    r.h("3.4.3 平常水準怎麼算", 3)
    r.p(f"例子的目標日是 {EX['date']}。往前 {S6.REF_FROM}～{S6.REF_TO} 天本來是 {R['lo']} 到 {dt.date.fromisoformat(EX['date']) - dt.timedelta(days=S6.REF_TO)}，"
        f"但這個連假的訓練截止日是 {R['cap']}，所以只取到 {R['hi']}，裡面的普通日有 {R['days']} 天。")
    r.bullets([
        f"**ref_mid**：這 {R['days']} 天 6～21 時全部行車時間的中位數 ÷ 不塞時間＝{RL['ref_mid']:.3f}，表示這段期間白天平均比不塞時慢 {(RL['ref_mid'] - 1) * 100:.0f}%。",
        f"**y_ref**：同樣是星期五的 {R['same']} 天、17 時的中位數是 {R['median']:.1f} 分鐘，ln({R['median']:.1f} ÷ {FF:.1f})＝{RL['y_ref']:.3f}。",
    ])
    r.h("3.4.4 這一筆樣本要預測時，能用哪些資料", 3)
    r.p(f"2026 春節窗口的第一天往前 {W.D['gap_days']} 天是 {M['train_end']}。預測例子這一筆的模型，只用這天以前的 {M['train_rows']:,} 筆可用樣本訓練，"
        f"其中連假窗口內的有 {M['win_rows']:,} 筆。2025 年 10 月 15 日以後發生的事，包括 2025 光復節連假和 2026 元旦前後的路況，模型都沒有看到。")


# ---------------------------------------------------------------- 第四章
def cny_peaks(r):
    pk = W.EDA["cny_peak_cell"]
    r.p(f"{W.tref('cnypeak')} 列出 {len(pk)} 條路線在五個春節平均起來最塞的一格，以及半夜（0～5 時）最塞的一格。")
    r.table(["路線", "最塞的日子與時刻", "倍數", "約幾分鐘", "半夜最塞的時刻", "倍數", "除夕白天最塞", "初一", "初三"],
            [[TARGET_NAME[c], f"{v['day']} {v['hour']} 時", f"{v['ratio']:.2f}", f"{v['ratio'] * next(x['ff'] for x in W.T['corridors'] if x['code'] == c):.0f}",
              f"{v['night_max']['day']} {v['night_max']['hour']} 時" if v.get("night_max") else "", f"{v['night_max']['ratio']:.2f}" if v.get("night_max") else "", *[f"{v['day_max'][d]:.2f}" for d in ("除夕", "初一", "初三")]]
             for c in CODES for v in [pk[c]]],
            "春節各路線最塞的時刻（2022～2026 年平均；倍數＝行車時間 ÷ 不塞時間；右邊三欄是那一天白天的最大倍數）",
            widths=[2.9, 2.6, 1.2, 1.7, 2.6, 1.2, 1.9, 1.2, 1.2], size=8.5, align_right=(2, 3, 5, 6, 7, 8), key="cnypeak", pad=0.12)


# ---------------------------------------------------------------- 第五章：同一個例子走過每個模型
def lookup(r):
    L = M["lookup"]
    n, a, b = (L[k] for k in ("B1_lookup_naive", "B1_lookup", "B1_lookup_norm"))
    r.h("5.1.1 例子：查表怎麼算出一個數字", 3)
    r.p(f"預測{ex_name()}。訓練資料裡有 {len(a['days'])} 個春節，三個版本各自查到的日子不同：")
    row = lambda d: [d["date"], f"{d['tt']:.1f}", f"{d['y']:.3f}"]
    r.table(["版本", "查到的日子（行車時間，分）", "取中位數", "預測（分）"], [
        ["連假第幾天", "、".join(f"{d['date']}（{d['tt']:.0f}）" for d in n["days"]), f"y＝{n['median']:.3f}", f"{tt(n['median']):.1f}"],
        ["農曆對齊（初四）", "、".join(f"{d['date']}（{d['tt']:.0f}）" for d in a["days"]), f"y＝{a['median']:.3f}", f"{tt(a['median']):.1f}"],
        ["＋水準校正", "同上，先各自扣掉當年的平常水準", f"{b['median']:.3f}＋{math.log(RL['ref_mid']):.3f}＝{M['pred']['B1_lookup_norm']['y']:.3f}", f"{M['pred']['B1_lookup_norm']['tt']:.1f}"],
    ], "三種查表的結果", widths=[3.0, 7.6, 3.6, 2.0], size=9, align_right=(3,), key="ex_lookup")
    r.p(f"「連假第幾天」把 2024 年的初五（124 分）也算進來，因為那年初四是第 6 天、初五才是第 7 天；改用「距初一幾天」對齊之後，四年都是初四，數值集中在 "
        f"{min(d['tt'] for d in a['days']):.0f}～{max(d['tt'] for d in a['days']):.0f} 分。水準校正的算式是：")
    r.eq(r"\hat{y}=\text{median}_{j}\left\{y_{j}-\ln(\text{ref}_{j})\right\}+\ln(\text{ref}_{\text{今年}})")
    r.table(["歷史上的初四", "y", "當年的 ref_mid", "y − ln(ref_mid)"], [[d["date"], f"{d['y']:.4f}", f"{d['ref']:.4f}", f"{d['v']:.4f}"] for d in b["days"]] + [["中位數", "", "", f"{b['median']:.4f}"]],
            "水準校正的計算", widths=[4.0, 3.0, 3.6, 3.8], align_right=(1, 2, 3), key="ex_norm")
    r.p(f"中位數 {b['median']:.4f} 加回今年的 ln({RL['ref_mid']:.3f})＝{math.log(RL['ref_mid']):.4f}，得到 ŷ＝{M['pred']['B1_lookup_norm']['y']:.4f}；"
        f"{FF:.1f} × e^^{M['pred']['B1_lookup_norm']['y']:.4f}^^＝**{M['pred']['B1_lookup_norm']['tt']:.1f} 分鐘**。實際是 {TT:.1f} 分鐘。")


def ols(r):
    o, g, cnt = M["ols"], M["ridge"], M["win_rows"]
    r.h("5.2.1 最小平方法與 Ridge 的算式", 3)
    r.p("複迴歸把預測寫成截距加上每個特徵乘以係數。最小平方法找一組係數，讓誤差的平方和最小；Ridge 多加一項「係數平方和 × α」當懲罰，α 越大，係數被壓得越小：")
    r.eq(r"\hat{y}_{i}=\beta_{0}+\sum_{j=1}^{p}\beta_{j}x_{ij}")
    r.eq(r"\min_{\beta}\left\{\sum_{i=1}^{n}(y_{i}-\hat{y}_{i})^{2}+\alpha\sum_{j=1}^{p}\beta_{j}^{2}\right\}")
    r.p("α＝0 就是一般的最小平方法。主效應複迴歸用 α＝0；分時段 Ridge 的 α 在驗證期選出 " + f"{g['alpha']}。")
    r.h("5.2.2 例子：兩種複迴歸的差別", 3)
    r.p(f"**主效應複迴歸**用 {o['n']:,} 筆、{o['p']} 個特徵估一條方程式。例子這一筆和訓練資料的平均相比：")
    r.table(["項目", "對 ŷ 的貢獻"], [["訓練資料的平均 y", f"{o['mean']:+.3f}"], ["日曆與連假特徵", f"{o['day']:+.3f}"], ["平常水準 ref_mid", f"{o['ref']:+.3f}"], ["路線", f"{o['corridor']:+.3f}"], ["出發小時（17 時）", f"{o['hour']:+.3f}"],
                                    ["合計 ŷ", f"{M['pred']['M1a_ols_main']['y']:+.3f} → {M['pred']['M1a_ols_main']['tt']:.1f} 分"]],
            "主效應複迴歸的計算", widths=[6.0, 6.0], align_right=(1,), key="ex_ols")
    r.p(f"初四對北上的影響很大，對南下、對清晨幾乎沒有影響；這條方程式只能給「初四」一個平均的係數，所以日曆特徵只加了 {o['day']:.3f}，預測 {M['pred']['M1a_ols_main']['tt']:.0f} 分，和實際差了 {TT - M['pred']['M1a_ols_main']['tt']:.0f} 分鐘。")
    key = {"key:" + k: v for k, v in {"cny3": "位置鍵＝初四"}.items()}
    lab = lambda f: key.get(f) or ("位置鍵＝" + f[4:] if f.startswith("key:") else FEATURE_LABEL[f])
    r.p(f"**分時段 Ridge** 是「國1 台中→五股、17 時出發」自己的方程式，只用這條路線這個鐘點的 {g['n']} 筆，特徵 {g['p']} 個（含位置鍵）。影響最大的 8 項：")
    r.table(["特徵", "標準化後的值 z", "係數 β", "貢獻（和訓練平均相比）"], [[lab(x["f"]), f"{x['z']:+.2f}", f"{x['coef']:+.4f}", f"{x['c']:+.3f}"] for x in g["top"]]
            + [["其餘特徵合計", "", "", f"{g['rest']:+.3f}"], ["訓練資料的平均 y", "", "", f"{g['mean']:+.3f}"], ["合計 ŷ", "", "", f"{M['pred']['M1b_ridge']['y']:+.3f} → {M['pred']['M1b_ridge']['tt']:.1f} 分"]],
            "分時段 Ridge 的計算", widths=[5.6, 3.2, 2.8, 4.6], align_right=(1, 2, 3), key="ex_ridge")
    r.p(f"「初四」這個位置鍵一項就貢獻了 {g['top'][0]['c']:.2f}：這條方程式只管北上的 17 時，初四的係數可以很大，不會被南下或清晨沖淡。預測 {M['pred']['M1b_ridge']['tt']:.1f} 分，離實際 {TT:.1f} 分只差 {abs(M['pred']['M1b_ridge']['tt'] - TT):.0f} 分。")


def knn(r):
    k = M["knn"]
    r.h("5.3.1 距離與權重的算式", 3)
    r.p(f"每一天用 {k['cols']} 個標準化後的特徵描述。a、b 兩天的距離是歐氏距離，權重是距離的倒數，全部權重加起來等於 1：")
    r.eq(r"d(a,b)=\sqrt{\sum_{j=1}^{" + str(k["cols"]) + r"}(z_{aj}-z_{bj})^{2}}\quad \quad w_{i}=\frac{1/d_{i}}{\sum_{l=1}^{" + str(k["k"]) + r"}1/d_{l}}\quad \quad \hat{y}=\sum_{i=1}^{" + str(k["k"]) + r"}w_{i}y_{i}")
    r.h("5.3.2 例子：最相似的 8 天", 3)
    r.p(f"從這條路線訓練期的 {k['pool']:,} 天裡，找出離 2026 年初四最近的 {k['k']} 天：")
    r.table(["日期", "連假裡的位置", "星期", "距離 d", "權重 w", "17 時行車時間（分）", "y", "w × y"],
            [[d["date"], f"春節{pos(d['festival_offset'])}（第 {d['holiday_day']} 天）", WD[d["weekday"] - 1], f"{d['d']:.2f}", f"{d['w']:.3f}", f"{d['tt']:.1f}", f"{d['y']:.3f}", f"{d['w'] * d['y']:.4f}"] for d in k["days"]]
            + [["合計", "", "", "", f"{sum(d['w'] for d in k['days']):.3f}", "", "", f"{sum(d['w'] * d['y'] for d in k['days']):.4f}"]],
            "KNN 找到的 8 天與加權平均", widths=[2.4, 3.6, 1.2, 1.5, 1.6, 2.6, 1.6, 1.7], size=9, align_right=(3, 4, 5, 6, 7), key="ex_knn")
    s = sum(d["w"] * d["y"] for d in k["days"])
    assert abs(s - M["pred"]["M2_knn"]["y"]) < 1e-3
    r.p(f"{FF:.1f} × e^^{s:.4f}^^＝**{M['pred']['M2_knn']['tt']:.1f} 分鐘**。最近的一天不是初四而是 2025 年初三，因為那天也是星期五、也是連假第 7 天；"
        f"KNN 看的是所有特徵加起來像不像，不是只看位置。{W.fref('det_knn')} 把 8 天的整條曲線畫出來：灰線之間差很多，平均之後尖峰會被拉平一些。")
    r.fig("det_knn", "KNN：8 個最相似的日子、加權平均後的預測，與實際")


def kmeans(r):
    k = M["kmeans"]
    T = sorted(k["types"], key=lambda x: -x["n"])
    r.h("5.4.1 分群與分類的算式", 3)
    r.p(f"k-means 把 {k['n']:,} 條「一天 24 小時」的曲線分成 K 群。先隨機放 K 個中心，每條曲線歸到最近的中心，再把中心移到該群的平均，重複到不再變動；目標是讓每條曲線到自己群中心的距離平方和最小：")
    r.eq(r"\min_{c_{1},\ldots,c_{K}}\sum_{k=1}^{K}\sum_{i\in \text{第}k\text{群}}\left|Y_{i}-c_{k}\right|^{2}")
    r.p("Y 是一條曲線（24 個 y 值），c 是群中心。分類器用多元邏輯斯迴歸，由日曆特徵 x 算出那一天屬於每一群的機率，再用機率把各群的平均曲線加權平均：")
    r.eq(r"p_{k}(x)=\frac{e^{a_{k}+b_{k}\cdot x}}{\sum_{l=1}^{K}e^{a_{l}+b_{l}\cdot x}}\quad \quad \hat{y}_{h}=\sum_{k=1}^{K}p_{k}(x)\,c_{kh}")
    r.h(f"5.4.2 分出來的 {k['k']} 群", 3)
    r.fig("det_kmeans", f"k-means 分出的 {k['k']} 種塞車型態（2026 春節那一折的訓練資料；橘線＝不塞時的 {W.D['congest_ratio']} 倍）")
    r.p(f"天數最多的兩群（{T[0]['n']:,} 天、{T[1]['n']:,} 天）幾乎不塞；後面幾群天數少，但下午到晚上塞得很厲害，主要是連假。")
    r.table(["群", "天數", "這條路線的天數", "最塞的鐘點與倍數", "這一天屬於它的機率 p", "這條路線 17 時的 c", "p × c"],
            [[x["id"], f"{x['n']:,}", x["own"], f"{x['peak_h']} 時，{x['peak']:.2f} 倍", f"{x['p']:.3f}", f"{x['c']:.3f}", f"{x['p'] * x['c']:.4f}"] for x in T] + [["合計", f"{k['n']:,}", f"{sum(x['own'] for x in T):,}", "", f"{sum(x['p'] for x in T):.3f}", "", f"{sum(x['p'] * x['c'] for x in T):.4f}"]],
            "例子那一天屬於各群的機率與加權平均（某路線在某群不到 3 天時，c 改用全部路線的平均）", widths=[1.2, 1.8, 2.4, 3.4, 3.2, 2.8, 1.8], size=9, align_right=(1, 2, 4, 5, 6), key="ex_km")
    s, top = sum(x["p"] * x["c"] for x in T), max(T, key=lambda x: x["p"])
    assert abs(s - M["pred"]["M3_kmeans"]["y"]) < 1e-3
    r.p(f"{FF:.1f} × e^^{s:.4f}^^＝**{M['pred']['M3_kmeans']['tt']:.1f} 分鐘**，比實際少 {TT - M['pred']['M3_kmeans']['tt']:.0f} 分。分類器給第 {top['id']} 群 {top['p'] * 100:.0f}% 的機率，方向是對的；"
        "但剩下四成分給比較不塞的群，加權平均後就偏低。")


def lgbm(r):
    g = M["lgbm"]
    r.h("5.5.1 梯度提升的算式", 3)
    r.p("第 m 棵樹學的是前面 m−1 棵加起來還差多少。η 是學習率，每棵樹只採用一小部分，避免一次修過頭：")
    r.eq(r"\hat{y}^{(m)}(x)=\hat{y}^{(m-1)}(x)+\eta f_{m}(x)\quad \quad \hat{y}^{(0)}(x)=\text{查表值}")
    r.p("損失函數用 Huber：誤差 e 在 δ 以內算平方，超過 δ 改算一次方，極端值的影響就不會無限放大。樹的每一片葉子輸出的值，是落在這片葉子的訓練樣本「還差多少」的平均，分母多加 λ 讓它縮小一點：")
    r.eq(r"L(e)=\frac{1}{2}e^{2}\text{　（}\left|e\right|\le \delta \text{）}\quad L(e)=\delta \left(\left|e\right|-\frac{\delta }{2}\right)\text{　（}\left|e\right|>\delta \text{）}")
    r.eq(r"f_{m}\text{ 的葉值}=\frac{\sum_{i\in \text{葉}}r_{i}}{n_{\text{葉}}+\lambda}")
    c = W.P["M4_lgbm"]["final_cfg"]
    r.p(f"r 是截在 ±δ 之內的殘差，n 是葉子裡的筆數。本報告用 η＝{c['learning_rate']}、δ＝{c['huber_delta']}、λ＝{c['lambda_l2']:g}，每棵樹 {c['num_leaves']} 片葉子、共 {c['n_estimators']} 棵，"
        f"用 {g['n_train']:,} 筆連假窗口的樣本訓練。")
    r.h("5.5.2 例子：300 棵樹怎麼修正查表值", 3)
    p, t1 = g["tree1"]["path"], g["tree1"]
    nm = lambda f: FEATURE_LABEL.get(f, f)
    q = [f"「{nm(x['f'])}」" + (f"是 {x['v']:.0f}，{'小於等於' if x['yes'] else '大於'} {float(x['thr']):.1f}" if x["op"] == "<=" else f"屬於國1 台中→五股、國3 霧峰→土城等 {len(str(x['thr']).split('||'))} 條路線那一邊" if x["yes"] else "屬於其他路線那一邊") for x in p]
    r.p(f"起點是查表＋水準校正的 ŷ＝{g['base']:.4f}（{tt(g['base']):.1f} 分）。第 1 棵樹問了 {len(p)} 個問題：{'；'.join(q)}，走到一片有 {t1['leaf_n']:,} 筆的葉子，輸出 {t1['leaf']:+.4f}。300 棵一路加下去：")
    r.table(["加到第幾棵", *[str(x["n"]) for x in g["steps"]]], [["修正量合計", *[f"{x['add']:+.4f}" for x in g["steps"]]], ["預測（分）", *[f"{tt(g['base'] + x['add']):.1f}" for x in g["steps"]]]],
            "樹越加越多時，預測值的變化", widths=[2.6] + [1.7] * len(g["steps"]), size=9, align_right=tuple(range(1, 9)), key="ex_trees")
    r.fig("det_trees", "例子那一筆：預測值隨樹的棵數變化", width=13)
    s = g["steps"][-1]["add"]
    assert abs(sum(x["c"] for x in g["top"]) + g["rest"] + g["bias"] - s) < 2e-4      # SHAP 值的合計＝總修正量
    r.p(f"最後修正 {s:+.4f}，ŷ＝{g['base']:.4f} − {abs(s):.4f}＝{M['pred']['M4_lgbm']['y']:.4f}，也就是 **{M['pred']['M4_lgbm']['tt']:.1f} 分鐘**。"
        "哪些特徵造成這個修正，可以用 SHAP 值拆開（每個特徵分到一個貢獻，全部加起來剛好等於總修正量）：")
    r.table(["特徵", "這一筆的值", "SHAP 貢獻"], [[nm(x["f"]), TARGET_NAME[EX["corridor"]] if x["f"] == "corridor" else f"{x['v']:.3g}", f"{x['c']:+.4f}"] for x in g["top"]]
            + [["其餘特徵合計", "", f"{g['rest']:+.4f}"], ["平均修正量", "", f"{g['bias']:+.4f}"], ["合計（＝300 棵樹的修正量）", "", f"{s:+.4f}"]],
            "LightGBM 修正量的組成", widths=[5.6, 4.6, 3.6], align_right=(1, 2), key="ex_shap")
    b = next(x for x in g["top"] if x["f"] == "base")
    r.p(f"其中「查表值」本身貢獻 {b['c']:+.3f}：查表值已經很高時，樹傾向再往下修。這在這一筆影響不大，但在最塞的時段會讓預測偏低（6.1.3 節）。")


def lstm(r):
    c = W.P["M5_lstm"]["best"]["cfg"]
    h, n_in = c["hidden"], 46
    cell = lambda i: 4 * ((i + h) * h + 2 * h) * 2
    a, b, o = cell(n_in), cell(2 * h), 2 * h + 1
    assert a + b + o == W.P["M5_lstm"]["valid"]["n_params"]
    r.h("5.6.1 LSTM 的算式與參數量", 3)
    r.p("每讀進一個鐘點 t，LSTM 用三個閘門更新記憶。σ 把數值壓到 0～1，像水龍頭開多大；⊙ 是逐項相乘：")
    r.eq(r"f_{t}=\sigma(W_{f}x_{t}+U_{f}h_{t-1}+b_{f})\quad i_{t}=\sigma(W_{i}x_{t}+U_{i}h_{t-1}+b_{i})\quad o_{t}=\sigma(W_{o}x_{t}+U_{o}h_{t-1}+b_{o})")
    r.eq(r"c_{t}=f_{t}\odot c_{t-1}+i_{t}\odot \tanh(W_{c}x_{t}+U_{c}h_{t-1}+b_{c})\quad \quad h_{t}=o_{t}\odot \tanh(c_{t})")
    r.table(["符號", "名稱", "作用"], [["f", "遺忘閘", "上一個鐘點的記憶要留多少"], ["i", "輸入閘", "這個鐘點的新資訊要寫進多少"], ["o", "輸出閘", "記憶要拿多少出來用"], ["c", "記憶", "從第一個鐘點一路傳下去的狀態"], ["h", "輸出", "交給下一個鐘點與下一層"]],
            "LSTM 的閘門", widths=[2.0, 3.0, 9.0], key="gates")
    r.p(f"每個方向各有 {h} 個單元、共兩層。參數量：第一層 {a:,}（輸入 {n_in} 個、4 組權重、兩個方向），第二層 {b:,}，輸出層 {o}，合計 {a + b + o:,} 個。"
        f"例子那一筆，5 個種子平均後預測 {M['pred']['M5_lstm']['tt']:.1f} 分鐘，實際 {TT:.1f} 分鐘。")


def moe(r):
    b, n = W.P["M6_moe"]["best"], W.P["M6_moe"]["valid"]["n_params_per_seed"]
    D_, H, Hg = 41, b["H"], b["Hg"]
    e, g = D_ * H + H + H * 24 + 24, D_ * Hg + Hg + Hg * b["K"] + b["K"]
    assert e * b["K"] + g == n
    r.h("5.7.1 混合專家的算式與參數量", 3)
    r.p("E 是專家網路，g 是門控網路給每位專家的權重（softmax，全部加起來等於 1）。預測是查表值加上各專家修正量的加權平均：")
    r.eq(r"\hat{y}=y_{\text{查表}}+\sum_{k=1}^{K}g_{k}(x)E_{k}(x)\quad \quad g_{k}(x)=\frac{e^{s_{k}(x)}}{\sum_{l=1}^{K}e^{s_{l}(x)}}\quad \quad E_{k}(x)=W_{2}\text{ReLU}(W_{1}x+b_{1})+b_{2}")
    r.p(f"ReLU 把負數變成 0。驗證期選出 K＝{b['K']}，權重 g 就永遠是 1，實際上等於一個兩層的神經網路。每個種子的參數量：專家 {D_}×{H}＋{H}＋{H}×24＋24＝{e:,}，"
        f"門控 {D_}×{Hg}＋{Hg}＋{Hg}×{b['K']}＋{b['K']}＝{g:,}，合計 {n:,} 個。例子那一筆預測 {M['pred']['M6_moe']['tt']:.1f} 分鐘。")


def ens(r):
    mem = M["hyb"]["ens"]
    y = [M["pred"][m]["y"] for m in mem]
    assert abs(np.mean(y) - M["pred"]["ENS"]["y"]) < 1e-4
    r.p(f"例子那一筆：ŷ＝（{' ＋ '.join(f'{v:.4f}' for v in y)}）÷ {len(y)}＝{np.mean(y):.4f}，也就是 {M['pred']['ENS']['tt']:.1f} 分鐘。")


def hybrid(r):
    H, h = W.P["HYB"], M["hyb"]
    F = H["final"]
    s, names = F["s"], [W.L(m) for m in H["members"]]
    r.h("5.9.1 權重的算式", 3)
    r.p("第 2 步在每一種情況 g 裡，解下面這個最小化問題。T 是實際行車時間，T̂ 的下標 im 是第 m 個模型對第 i 筆的預測（分鐘），w 是要找的權重：")
    r.eq(r"\min_{w}\sum_{i\in g}\left|T_{i}-\sum_{m=1}^{" + str(len(names)) + r"}w_{m}\hat{T}_{im}\right|")
    r.eq(r"\text{限制：}w_{m}\ge 0\text{，且}\sum_{m}w_{m}=1")
    r.p("絕對值可以拆成兩個不為負的變數相加，整個問題就變成線性規劃，電腦可以直接解出最佳解，不必像類神經網路那樣反覆嘗試。第 3 步的收縮是：")
    r.eq(r"w_{m}^{\text{最終}}=(1-s)\,w_{m}+s\cdot \text{（}m\text{ 是 LightGBM 時為 1，否則為 0）}")
    rows = [[n, *[f"{F['regime_weights'][g][i] * 100:.1f}% → {F['weights'][g][i] * 100:.1f}%" for g in range(3)]] for i, n in enumerate(names)]
    r.table(["模型", f"預計不塞（{F['n_rows'][0]:,} 筆）", f"預計車多（{F['n_rows'][1]:,} 筆）", f"預計塞車（{F['n_rows'][2]:,} 筆）"], rows,
            f"三種情況的權重：第 2 步解出的權重 → 收縮後的最終權重（s＝{s}；筆數＝驗證期落在這種情況的樣本）", widths=[4.6, 3.9, 3.9, 3.9], size=9, align_right=(1, 2, 3), key="weights")
    a = H["members"].index("M4_lgbm")
    w0 = F["regime_weights"][2][a]
    r.p(f"以預計塞車時的 LightGBM 為例：(1 − {s}) × {w0:.4f}＋{s}＝{(1 - s) * w0 + s:.4f}，也就是 {F['weights'][2][a] * 100:.1f}%。")
    r.h("5.9.2 收縮比例 s 怎麼選", 3)
    c, tr = F["loho_curve"], F["train_curve"]
    i = H["s_grid"].index(s)
    r.p(f"s 從 0 到 1 每隔 0.05 試一次，共 {len(c)} 個值。每個值都輪流拿掉一個驗證連假，用其餘 5 個決定權重，再預測拿掉的那個，算平均誤差（{W.fref('det_shrink')}）。"
        f"s＝0（完全照第 2 步的權重）是 {c[0]:.3f} 分，s＝1（只用 LightGBM）是 {c[-1]:.3f} 分，最低點在 s＝{s} 的 {c[i]:.3f} 分。"
        f"灰線是決定權重的那 6 個連假自己的誤差，s 越小越低，但那是因為權重就是照它們挑的；只看灰線會選到 s＝0，也就是過度擬合。")
    r.fig("det_shrink", "收縮比例 s 與誤差", width=13)
    fo = H["folds"]
    r.table(["拿掉的連假", "選出的 s", *["LightGBM：" + x for x in ("不塞", "車多", "塞車")]], [[W.hn(k), v["s"], *[pct(v["weights"][v["groups"][g]][a]) for g in range(3)]] for k, v in fo.items()] + [["6 個全用（正式）", s, *[pct(F["weights"][g][a]) for g in range(3)]]],
            "巢狀驗證：每次只用另外 5 個連假決定的 s 與 LightGBM 的最終權重", widths=[4.2, 2.2, 3.2, 3.2, 3.2], align_right=(1, 2, 3, 4), key="nested")
    lo, hi = min(v["s"] for v in fo.values()), max(v["s"] for v in fo.values())
    r.p(f"拿掉不同的連假，s 落在 {lo}～{hi}。" + ("每次的結論都一樣：LightGBM 是主幹，其他模型在不塞與車多時補充。" if lo >= 0.4 else "s 會隨著拿掉的連假改變，表示 6 個連假還不足以把它定得很準。"))
    r.h("5.9.3 例子：最後的預測", 3)
    k = h["regime"]
    parts = [x for x in h["parts"] if x["w"] > 0]
    r.p(f"查表＋水準校正預測的倍數是 {h['ratio']:.2f}，大於 {H['cuts'][1]}，屬於「預計塞車」，用第三組權重：")
    r.p("＋".join(f"{x['w'] * 100:.2f}% × {x['tt']:.1f}（{W.L(x['m'])}）" for x in parts) + f"＝**{h['tt']:.1f} 分鐘**", indent=False, align="center")
    r.p(f"實際是 {TT:.1f} 分鐘，差 {TT - h['tt']:.1f} 分。")


def example_all(r):
    P_, d = M["pred"], M["day"]
    r.h("5.11 同一筆樣本，各方法的預測", 2)
    r.p(f"{W.tref('ex_all')} 把前面每個方法對{ex_name()}的預測放在一起。這一筆大部分方法都很準，但一筆的結果不代表整體，整體成績要看第六章；"
        f"{W.fref('det_day')} 是同一天 24 個鐘點，可以看到同樣是混合系統，17 時只差 {abs(d['HYB'][17] - d['actual'][17]):.0f} 分，18 時卻差了 {abs(d['HYB'][18] - d['actual'][18]):.0f} 分。")
    rows = [[W.L(m), f"{v['y']:.3f}", f"{v['tt']:.1f}", f"{v['tt'] - TT:+.1f}", pct(abs(v["tt"] - TT) / TT)] for m, v in P_.items()]
    r.table(["方法", "ŷ", "預測（分）", "預測 − 實際（分）", "誤差佔實際"], rows + [["實際", f"{RL['y']:.3f}", f"{TT:.1f}", "", ""]], "同一筆樣本的 13 種預測", widths=[5.4, 2.2, 2.6, 3.4, 2.6], align_right=(1, 2, 3, 4), key="ex_all")
    r.fig("det_day", "2026 春節初四 國1 台中→五股：各方法的預測與實際（虛線＝例子的 17 時）", width=11.5)


# ---------------------------------------------------------------- 第六章
def metrics(r):
    e, E = D["ex_errors"], D["errors"]
    n = len(e)
    d = [x["hat"] - x["tt"] for x in e]
    mae, mse, mape = np.mean(np.abs(d)), np.mean(np.square(d)), np.mean([abs(a) / x["tt"] for a, x in zip(d, e)])
    fin = W.final_model()
    r.h("6.1.1 誤差指標的算式與手算例子", 3)
    r.eq(r"\text{MAE}=\frac{1}{n}\sum_{i=1}^{n}\left|\hat{T}_{i}-T_{i}\right|\quad \quad \text{MSE}=\frac{1}{n}\sum_{i=1}^{n}(\hat{T}_{i}-T_{i})^{2}\quad \quad \text{RMSE}=\sqrt{\text{MSE}}")
    r.eq(r"\text{MAPE}=\frac{1}{n}\sum_{i=1}^{n}\frac{\left|\hat{T}_{i}-T_{i}\right|}{T_{i}}\quad \quad \text{偏差}=\frac{1}{n}\sum_{i=1}^{n}(\hat{T}_{i}-T_{i})")
    r.p(f"拿 2026 春節初四這條路線的 {n} 個出發時刻手算一次（{W.L(fin)}的預測）：")
    r.table(["出發", "實際 T", "預測 T̂", "T̂ − T", "|T̂ − T|", "(T̂ − T)²", "|T̂ − T| ÷ T"], [[f"{x['h']} 時", f"{x['tt']:.1f}", f"{x['hat']:.1f}", f"{a:+.1f}", f"{abs(a):.1f}", f"{a * a:.1f}", pct(abs(a) / x["tt"])] for a, x in zip(d, e)]
            + [["平均", "", "", f"{np.mean(d):+.1f}", f"{mae:.1f}", f"{mse:.1f}", pct(mape)]], "誤差指標的手算例子", widths=[2.0, 2.2, 2.2, 2.2, 2.2, 2.6, 2.8], align_right=(1, 2, 3, 4, 5, 6), key="handcalc")
    big = max(range(n), key=lambda i: abs(d[i]))
    r.p(f"MAE＝{mae:.1f} 分、MSE＝{mse:.1f} 分²、RMSE＝√{mse:.1f}＝{math.sqrt(mse):.1f} 分、MAPE＝{pct(mape)}、偏差＝{np.mean(d):+.1f} 分。"
        f"{e[big]['h']} 時差了 {abs(d[big]):.1f} 分，平方後是 {d[big] ** 2:.0f}，一個時刻就佔了平方和的 {d[big] ** 2 / sum(a * a for a in d) * 100:.0f}%。"
        "這說明了 MSE 的特性：它的單位是「分鐘的平方」，不能直接讀成幾分鐘，而且主要由少數差很多的時刻決定。要和行車時間比，看 RMSE 或 MAE。")
    r.h("6.1.2 全部模型的 MAE、MSE、RMSE、MAPE", 3)
    order = list(E["test"])
    for sp, name, key in (("test", "測試期", "err_test"), ("valid", "驗證期", "err_valid")):
        q = E[sp]
        a0, j0 = q[fin]["all"]["n"], q[fin]["jam"]["n"]
        rows = [[W.L(m), *[f"{q[m]['all'][k]:.2f}" for k in ("mae",)], f"{q[m]['all']['mse']:.0f}", f"{q[m]['all']['rmse']:.1f}", pct(q[m]["all"]["mape"]), f"{q[m]['jam']['mae']:.1f}", f"{q[m]['jam']['mse']:,.0f}", f"{q[m]['jam']['rmse']:.1f}", pct(q[m]["jam"]["mape"]), f"{q[m]['jam']['bias']:+.1f}"] for m in order]
        r.table(["模型", "MAE", "MSE", "RMSE", "MAPE", "壅塞 MAE", "壅塞 MSE", "壅塞 RMSE", "壅塞 MAPE", "壅塞偏差"], rows,
                f"{name}的誤差：全部 {a0:,} 筆，與其中壅塞的 {j0:,} 筆（MAE、RMSE、偏差＝分鐘，MSE＝分鐘²）", widths=[4.0, 1.1, 1.1, 1.2, 1.2, 1.5, 1.6, 1.6, 1.6, 1.5], size=8.5, pad=0.1, align_right=tuple(range(1, 10)), key=key)
    t = E["test"]
    best = min(order, key=lambda m: t[m]["all"]["rmse"])
    r.p(f"測試期全部時段，{W.Q(fin)}的 MAE 是 {t[fin]['all']['mae']:.2f} 分、RMSE 是 {t[fin]['all']['rmse']:.1f} 分；RMSE 比 MAE 大一倍以上，代表多數時刻差得很少、少數時刻差得很多。"
        f"用 RMSE 排名，最好的是{W.Q(best)}（{t[best]['all']['rmse']:.1f} 分），{W.Q(W.REF)}（{t[W.REF]['all']['rmse']:.1f} 分）也比{W.Q(fin)}低："
        f"{W.Q(fin)}的優勢在不塞與稍慢的時段，最塞的時段反而輸給查表。")
    jam(r)
    r.h("6.1.4 分路線、分連假的誤差", 3)
    cut = lambda rows, k, f: [[f(x[k]), f"{x['n']:,}", f"{x['tt']:.1f}", f"{x['mae']:.2f}", f"{x['mse']:.0f}", f"{x['rmse']:.1f}", pct(x["mape"]), f"{x['bias']:+.2f}"] for x in rows]
    hd, w_, al = ["筆數", "實際平均（分）", "MAE", "MSE", "RMSE", "MAPE", "偏差"], [3.6, 1.7, 2.6, 1.6, 1.6, 1.6, 1.6, 1.6], tuple(range(1, 8))
    r.table(["路線", *hd], cut(sorted(E["by_route"], key=lambda x: CODES.index(x["corridor"])), "corridor", TARGET_NAME.get), f"{W.L(fin)}：測試期各路線的誤差（全部時段）", widths=w_, size=9, align_right=al, key="err_route")
    hs = [h["holiday"] for h in D["holidays"]]
    r.table(["連假", *hd], cut(sorted(E["by_holiday"], key=lambda x: hs.index(x["hol_ref"])), "hol_ref", W.hn), f"{W.L(fin)}：測試期各連假的誤差（全部時段）", widths=w_, size=9, align_right=al, key="err_hol")
    lo, hi = min(E["by_route"], key=lambda x: x["mape"]), max(E["by_route"], key=lambda x: x["mape"])
    r.p(f"長路線的分鐘誤差一定比較大，跨路線比較要看 MAPE：最低的是{TARGET_NAME[lo['corridor']]}（{pct(lo['mape'])}），最高的是{TARGET_NAME[hi['corridor']]}（{pct(hi['mape'])}）。")
    r.h("6.1.5 誤差的分布", 3)
    H, tot = E["hist"], sum(x["n"] for x in E["hist"])
    r.p(f"{W.fref('det_errors')} (a)：{sum(x['n'] for x in H if x['hi'] <= 5) / tot * 100:.0f}% 的時刻差不到 5 分鐘，{sum(x['n'] for x in H if x['hi'] <= 10) / tot * 100:.0f}% 差不到 10 分鐘；"
        f"差 30 分鐘以上的有 {sum(x['n'] for x in H if x['lo'] >= 30):,} 個，佔 {sum(x['n'] for x in H if x['lo'] >= 30) / tot * 100:.1f}%。(b)：0～5 時出發的誤差是 {min(E['by_hour'][fin][:6]):.1f}～{max(E['by_hour'][fin][:6]):.1f} 分，中午到傍晚最大，約 {max(E['by_hour'][fin]):.0f} 分，那是塞車集中的時段。")
    r.fig("det_errors", "測試期的誤差：(a) 大小的分布；(b) 每個出發時刻的 MAE")


def jam(r):
    """壅塞時段的 MSE 為什麼這麼大：單位、少數極端時段、長路線、模型估得太低，和可以怎麼改。"""
    E, J = D["errors"], D["errors"]["jam"]
    fin, ref = W.final_model(), W.REF
    t = E["test"]
    a, j, jr = t[fin]["all"], t[fin]["jam"], t[ref]["jam"]
    r.h("6.1.3 壅塞時段的 MSE 為什麼這麼大", 3)
    r.p(f"{W.L(fin)}在壅塞時段的 MSE 是 {j['mse']:.0f}，是全部時段（{a['mse']:.0f}）的 {j['mse'] / a['mse']:.1f} 倍，看起來很誇張。這個數字沒有算錯，可以拆成四個原因：")
    top2 = J["by_route"][:2]
    h1 = J["by_holiday"][0]
    w, jd = J["worst"][0], J["day"]
    # 那一天比以前的同一天塞多少：照資料算，不成立就不寫
    assert jd["hol_ref"] == h1["hol_ref"] and jd["share_in_holiday"] > 0.5
    fest_day = "初" + "一二三四五六七八九"[jd["offset"]]
    yr, north = jd["date"][:4], ("N1_KHH_TPE", "N1_TXG_TPE", "N3_TXG_TPE")
    past = {c: max(v[c] for y, v in jd["max_by_year"].items() if y < yr) for c in north}
    assert all(jd["max_by_year"][yr][c] > past[c] for c in north)
    rt = jd["cny_mean_ratio"]
    more = (f"那天國 1、國 3 北上的三條路線都比之前各年的{fest_day}更塞，例如{TARGET_NAME[north[0]]}最久要 {jd['max_by_year'][yr][north[0]]:.0f} 分，之前的{fest_day}最久是 {past[north[0]]:.0f} 分；"
            f"整個春節平均起來並沒有比較塞（白天平均是不塞時的 {rt[yr]:.2f} 倍，2024 年是 {rt['2024']:.2f} 倍）。")
    r.numbered([
        f"**單位是分鐘的平方**。開根號之後 RMSE 是 {j['rmse']:.1f} 分鐘，MAE 是 {j['mae']:.1f} 分鐘，中位數只差 {j['med']:.1f} 分鐘。壅塞時段平均要開 "
        f"{sum(x['tt'] * x['n'] for x in J['by_route']) / J['n']:.0f} 分鐘，MAPE 是 {pct(j['mape'])}。",
        f"**少數時段佔了大部分**。平方會放大極端值：誤差最大的 5% 時段就佔壅塞 MSE 的 {J['top']['5'] * 100:.0f}%，最大的 10% 佔 {J['top']['10'] * 100:.0f}%。最大的一筆是 {w['date']} {w['hour']} 時{TARGET_NAME[w['corridor']]}，"
        f"實際 {w['tt']:.0f} 分、預測 {w['tt_hat']:.0f} 分，差 {abs(w['e']):.0f} 分，平方是 {w['se']:,.0f}。",
        f"**長路線與特別塞的一天**（{W.fref('det_jam')}）。國 1 五股與高雄之間的兩條路線，壅塞時平均要開 {min(x['tt'] for x in top2):.0f}～{max(x['tt'] for x in top2):.0f} 分鐘，MAPE 只有 {pct(min(x['mape'] for x in top2), 0)}，換成分鐘卻差很多，兩條就佔 {sum(x['share'] for x in top2) * 100:.0f}%。"
        f"分連假看，{W.hn(h1['hol_ref'])}一個連假佔 {h1['share'] * 100:.0f}%，其中一半以上來自{fest_day}（{jd['date']}）這一天。{more}",
        f"**模型在最塞的時候估得太低**。壅塞時段的平均偏差是 {j['bias']:+.1f} 分，這是系統性的誤差；{W.Q(ref)}同樣的時段 MSE 是 {jr['mse']:.0f}（RMSE {jr['rmse']:.1f}），比{W.Q(fin)}低。"
        f"原因是預計塞車時 {W.P['HYB']['final']['weights'][2][W.P['HYB']['members'].index('M4_lgbm')] * 100:.0f}% 的權重給了 LightGBM：驗證期它在這種情況最準，測試期卻把尖峰往下修過頭。",
    ])
    r.fig("det_jam", "壅塞時段的 MSE 來自哪裡：(a) 各路線；(b) 各連假（括號＝佔壅塞時段誤差平方和的比例，由上到下依佔比排序）")
    r.p("前三項是資料和指標的特性，任何模型都會遇到：表裡所有模型的壅塞 MSE 都在 "
        f"{min(t[m]['jam']['mse'] for m in t):.0f} 以上。第四項是模型的問題，有改善空間。我們做了一個事後檢查：成員、分情況的方法、s 都不變，只改決定權重的連假。")
    q = lambda k, n: [n, *[f"{RW[k]['all'][m]:.{d}f}" for m, d in (("mae", 2), ("mse", 0), ("rmse", 1))], *[f"{RW[k]['jam'][m]:.{d}f}" for m, d in (("mae", 1), ("mse", 0), ("rmse", 1))], f"{RW[k]['jam']['bias']:+.1f}"]
    r.table(["決定權重的方式", "MAE", "MSE", "RMSE", "壅塞 MAE", "壅塞 MSE", "壅塞 RMSE", "壅塞偏差"], [
        q("now", "正式系統：固定用 6 個驗證連假"), q("rolling", "往前滾動：每個連假用它之前所有已結束的連假"), q("loho", "留一連假：用其餘 19 個連假"), q("ref", "對照：查表＋水準校正")],
        "換一種方式決定權重，測試期的誤差（事後檢查，不是正式成績）", widths=[5.6, 1.3, 1.3, 1.4, 1.7, 1.7, 1.8, 1.7], size=9, align_right=tuple(range(1, 8)), key="reweight")
    W20, a4, a1 = RW["weights_all20"], RW["members"].index("M4_lgbm"), RW["members"].index("B1_lookup")
    r.p(f"往前滾動沒有偷看任何未來的資料，壅塞 MSE 從 {RW['now']['jam']['mse']:.0f} 降到 {RW['rolling']['jam']['mse']:.0f}，全部時段的 MAE 從 {RW['now']['all']['mae']:.2f} 降到 {RW['rolling']['all']['mae']:.2f} 分。"
        f"改善有限的原因是最前面 4 個測試連假（包括誤差最大的{W.hn(h1['hol_ref'])}）當時還沒有新的連假可以加入。留一連假會用到比較晚的連假，只能當作「權重改用全部 20 個連假決定」的估計："
        f"壅塞 MSE 約 {RW['loho']['jam']['mse']:.0f}。用 20 個連假重新決定權重的話，預計塞車時 LightGBM 只剩 {W20[2][a4] * 100:.0f}%，「農曆對齊」的查表變成 {W20[2][a1] * 100:.0f}%。")
    r.p("這個改法是看過測試期之後才想到的，所以不能拿來更新本報告的正式成績，正式系統與第七章的預測也沒有因此更改；它適合用在下一次預測，再用新的連假檢驗。")


# ---------------------------------------------------------------- 附錄
def appendices(r):
    split = {"train": "訓練", "valid": "驗證", "test": "測試", "forecast": "預測"}
    r.h("附錄二：連假與訓練截止日", 1)
    r.p(f"資料期間的 {sum(h['split'] != 'forecast' for h in D['holidays'])} 個連假，加上要預測的 2027 春節。窗口天數少於「連假天數＋{2 * W.D['window_pad_days']}」的，是和隔壁連假的窗口重疊，重疊的日子分給比較近的那個。"
        "只拿來訓練的連假不需要預測，所以沒有訓練截止日。", indent=False)
    r.table(["連假", "第一天", "最後一天", "天數", "窗口天數", "訓練截止日", "用途", "可用樣本"],
            [[W.hn(h["holiday"]), h["start"], h["end"], h["days"], h["win_days"], h["train_end"] if h["split"] != "train" else "—", split[h["split"]], f"{h['usable']:,}"] for h in D["holidays"]],
            "全部連假", widths=[2.6, 2.4, 2.4, 1.4, 1.9, 2.5, 1.5, 2.0], size=9, align_right=(3, 4, 7), key="allhol")
    r.h("附錄三：不使用的天候日", 1)
    r.p(f"颱風與豪雨停班停課的日子，以及當天全國道小客車車流和平常的比例（3.2.1 節）。比例空白的是資料截止之後的日子，或離資料開頭太近、算不出平常值。", indent=False)
    kind = {"typhoon": "颱風", "heavy_rain": "豪雨"}
    r.table(["日期", "類別", "名稱", "車流 ÷ 平常", "低於 75%"], [[x["date"], kind.get(x["special_kind"], x["special_kind"]), x["special_name"], pct(x["all_ratio"], 0) if x["all_ratio"] is not None and x["all_ratio"] == x["all_ratio"] else "", "是" if x["low_traffic"] else ""] for x in D["special"]],
            "颱風與豪雨停班停課日", widths=[2.8, 1.8, 6.6, 2.6, 2.4], size=9, align_right=(3,), key="weather")
    grids(r)
    hourly(r)
    env(r)


def grids(r):
    P_ = W.P
    r.h("附錄四：超參數搜尋的完整結果", 1)
    r.p("每一組設定的分數都是驗證期 6 個連假全部時段的 MAE（分鐘），粗體是選定的設定。測試期沒有參與這些選擇。", indent=False)
    mark = lambda v, best, nd=2: f"**{v:.{nd}f}**" if abs(v - best) < 1e-9 else f"{v:.{nd}f}"
    # Ridge
    g, b = P_["M1b_ridge"]["grid"], P_["M1b_ridge"]["best"]["mae"]
    al = sorted({x["alpha"] for x in g})
    f = lambda s, k: [mark(next(x["mae"] for x in g if (x["scope"], x["keys"], x["alpha"]) == (s, k, a)), b) for a in al]
    r.table(["訓練範圍", "位置鍵", *[f"α＝{a}" for a in al]], [[{"win": "連假窗口", "all": "全部日子"}[s], "有" if k else "沒有", *f(s, k)] for s in ("win", "all") for k in (True, False)],
            f"M1b 分時段 Ridge（{len(g)} 組）", widths=[2.8, 2.0] + [1.8] * len(al), size=9, align_right=tuple(range(2, 2 + len(al))), key="g_ridge")
    # KNN
    g, b = P_["M2_knn"]["grid"], P_["M2_knn"]["best"]["mae"]
    ks = sorted({x["k"] for x in g})
    sc = {"none": "不縮放", "minmax": "最小最大", "standard": "標準化"}
    r.table(["縮放", "候選日", "權重", *[f"K＝{k}" for k in ks]], [[sc[s], {"win": "連假窗口", "all": "全部日子"}[p], {"uniform": "平均", "distance": "距離倒數"}[w], *[mark(next(x["mae"] for x in g if (x["scaling"], x["scope"], x["weights"], x["k"]) == (s, p, w, k)), b) for k in ks]]
            for s in sc for p in ("win", "all") for w in ("uniform", "distance")], f"M2 KNN（{len(g)} 組）", widths=[2.2, 2.4, 2.4] + [1.5] * len(ks), size=9, align_right=tuple(range(3, 3 + len(ks))), key="g_knn")
    # k-means：每個 K 取其他設定裡最好的
    g, b = P_["M3_kmeans"]["grid"], P_["M3_kmeans"]["best"]["mae"]
    ks = sorted({x["k"] for x in g})
    lab = [(s, y, q) for s in ("win", "all") for y in ("direction", "pooled") for q in (True, False)]
    r.table(["分群資料", "分類器", "分派", *[f"K＝{k}" for k in ks]], [[{"win": "連假窗口", "all": "全部日子"}[s], {"direction": "南北各一", "pooled": "共用"}[y], "軟" if q else "硬",
            *[mark(min(x["mae"] for x in g if (x["scope"], x["by"], x["soft"], x["k"]) == (s, y, q, k)), b) for k in ks]] for s, y, q in lab],
            f"M3 k-means＋分類（{len(g)} 組；C＝0.1、1、10 三個值只列最好的）", widths=[2.2, 2.0, 1.4] + [1.35] * len(ks), size=9, align_right=tuple(range(3, 3 + len(ks))), key="g_km")
    # LightGBM
    st = {"1_direction": "1 學 y 或殘差", "1b_direct_objective": "1b 損失（直接學 y）", "1b_resid_objective": "1b 損失（學殘差）", "4_early_stop": "4 早停", "5_seed": "5 換種子"}
    g, b = P_["M4_lgbm"]["grid"], P_["M4_lgbm"]["best"]["mae"]
    ob = {"l1": "L1", "l2": "L2", "huber": "Huber"}
    knob = {"num_leaves": "葉數", "min_data_in_leaf": "葉最少筆數", "feature_fraction": "特徵比例", "lambda_l2": "正則化 λ", "learning_rate": "學習率 η",
            "huber_delta": "Huber 的 δ", "feats": "加入更多特徵", "base_feat": "查表值當特徵", "weight": "依路線長度加權", "w_win": "連假加權"}
    r.table(["階段", "學什麼", "特徵組", "範圍", "損失", "葉數", "葉最少筆數", "特徵比例", "λ", "η", "棵數", "MAE"],
            [[st.get(x["stage"]) or x["stage"][0] + " " + knob[x["stage"].split("_", 2)[2]], {"direct": "y", "resid": "殘差"}[x["variant"]], {"all": "全部", "cal": "拿掉 7 個"}[x["featset"]], {"win": "窗口", "all": "全部"}[x["scope"]] + (f"×{x['w_win']:g}" if x["scope"] == "all" else ""),
              ob[x["objective"]] + (f" {x['huber_delta']}" if x["objective"] == "huber" else ""), x["num_leaves"], x["min_data_in_leaf"], x["feature_fraction"], f"{x['lambda_l2']:g}", x["learning_rate"], x["n_estimators"] or "自動", mark(x["mae"], b, 3)] for x in g],
            f"M4 LightGBM（{len(g)} 列，含最後換種子的檢查；每一組的棵數取驗證期最好的，早停那一組由程式自動決定；範圍的「×」是連假窗口的加權倍數，Huber 後面是 δ）",
            widths=[3.2, 1.0, 1.6, 1.4, 1.6, 0.9, 1.6, 1.3, 0.8, 0.9, 1.0, 1.1], size=7.5, pad=0.1, align_right=(5, 6, 7, 8, 9, 10, 11), key="g_lgbm")
    # LSTM
    g, b = P_["M5_lstm"]["grid"], P_["M5_lstm"]["best"]["valid_mae"]
    r.table(["階段", "學什麼", "範圍", "單元", "層數", "dropout", "學習率", "weight decay", "損失", "其他", "MAE"],
            [[x["stage"], {"direct": "y", "resid": "殘差"}[c["target"]], {"win": "窗口", "all": f"全部×{c['win_w']:g}"}[c["scope"]], c["hidden"], c["layers"], c["dropout"], c["lr"], f"{c['wd']:g}", ob[c["loss"]],
              "、".join([*(["不重訓"] if not c["refit"] else []), *(["查表值當輸入"] if c["base_in"] else []), *(["種子一起早停"] if c["es"] != "seed" else []), *(["依行車時間加權"] if c["wt"] != "none" else [])]), mark(x["mae"], b, 3)] for x in g for c in [x["cfg"]]],
            f"M5 LSTM（{len(g)} 組，每組 5 個種子平均）", widths=[1.1, 1.2, 1.7, 1.1, 1.1, 1.5, 1.4, 1.6, 1.3, 2.9, 1.4], size=8, align_right=(3, 4, 5, 6, 7, 10), key="g_lstm")
    # MoE
    g, b = P_["M6_moe"]["grid"], P_["M6_moe"]["valid"]["mae"]
    name = {"mode": "學 y 或殘差", "loss": "損失", "K": "專家數", "H": "隱藏層", "feats": "特徵", "lr": "學習率", "wd": "weight decay", "bal": "平衡項", "ablation": "起始方式"}
    first = min(i for i, x in enumerate(g) if abs(x["mae"] - b) < 1e-9)
    r.table(["比較什麼", "學什麼", "專家數 K", "隱藏層", "學習率", "weight decay", "平衡項", "損失", "MAE"],
            [[name[x["stage"]], {"direct": "y", "resid": "殘差"}[x["mode"]], x["K"], x["H"] or "線性", x["lr"], x["wd"], x["bal"], {"min": "分鐘", "log": "對數"}[x["loss"]], f"**{x['mae']:.3f}**" if i == first else f"{x['mae']:.3f}"] for i, x in enumerate(g)],
            f"M6 混合專家（{len(g)} 組，每組 5 個種子平均；K＝1 時平衡項沒有作用，分數相同）", widths=[2.6, 1.6, 1.8, 1.6, 1.6, 2.2, 1.6, 1.5, 1.6], size=8.5, align_right=(2, 3, 4, 5, 6, 8), key="g_moe")


def hourly(r):
    r.h("附錄五：2027 春節逐時預測", 1)
    r.p(f"每條路線、每一天、每個出發時刻的預測行車時間（分鐘，四捨五入到整數）。粗體是預測會塞的時段（不塞時的 {W.D['congest_ratio']} 倍以上）。"
        "這些是一般情況的預測，不含進服務區休息；80% 預測區間與使用方式見第七章。", indent=False)
    rows = list(csv.DictReader((RESULTS / "forecast" / "cny2027_hourly.csv").open(encoding="utf-8-sig")))
    dates = sorted({x["date"] for x in rows})
    cny1 = dt.date(2027, 2, 6)
    lab = {x["date"]: x["day_label"] for x in W.FC["reco"]}
    assert offset_label((dt.date(2027, 2, 9) - cny1).days) == lab["2027-02-09"]
    v = {(x["corridor"], x["date"], int(x["hour"])): float(x["tt_hat"]) for x in rows}
    assert len(v) == W.T["forecast_rows"]
    for c in CODES:
        ff = next(x["ff"] for x in W.T["corridors"] if x["code"] == c)
        cell = lambda t: f"**{W.ri(t)}**" if t >= W.D["congest_ratio"] * ff else str(W.ri(t))
        r.table(["日期", *[str(h) for h in range(24)]], [[f"{int(d[5:7])}/{int(d[8:])} {lab[d]}", *[cell(v[c, d, h]) for h in range(24)]] for d in dates],
                f"{TARGET_NAME[c]}（不塞時約 {ff:.0f} 分；橫排是出發時刻）", widths=[2.24] + [0.59] * 24, size=6.5, align_right=tuple(range(1, 25)), key=f"h_{c}", pad=0.05)


def env(r):
    r.h("附錄六：執行環境", 1, new_page=False)
    req = [x.strip() for x in (W.ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines() if "==" in x]
    e = W.P["M5_lstm"]["env"]
    use_ = {"polars": "讀取與彙整大量資料", "numpy": "數值計算", "scipy": "線性規劃、統計檢定", "scikit-learn": "複迴歸、KNN、k-means、邏輯斯迴歸", "lightgbm": "梯度提升樹", "torch": "LSTM 與混合專家",
            "matplotlib": "圖表", "python-docx": "產生這份報告", "python-pptx": "產生簡報檔", "pillow": "影像處理", "lxml": "文件內部格式"}
    r.p(f"硬體是 DGX Spark（{e['device']}，20 核 CPU）；LSTM 與混合專家用 GPU，其他模型用 CPU。程式語言是 Python 3.12，每個隨機步驟都固定種子，重跑會得到同樣的結果。", indent=False)
    r.table(["套件", "版本", "用途"], [[*x.split("=="), use_.get(x.split("==")[0], "")] for x in req], "Python 套件", widths=[4.0, 3.0, 8.0], key="env")
