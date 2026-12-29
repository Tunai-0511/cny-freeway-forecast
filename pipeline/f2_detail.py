"""報告「逐步說明」的圖（det_*）。樣式和配色沿用 f1_figures.py；數字讀 results/detail.json，圖和文字用同一份。
用法：python -I pipeline/f2_detail.py [圖名的一部分…]"""
import datetime as dt
import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import polars as pl
from matplotlib.patches import FancyBboxPatch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA, RESULTS, TARGET_NAME  # noqa: E402
from f1_figures import AXIS, GRID, INK, INK2, MUTED, SEQ, SERIES, save  # noqa: E402

D = json.loads((RESULTS / "detail.json").read_text())
N = json.loads((RESULTS / "numbers.json").read_text())
EX = D["ex"]
BLUE, ORANGE, TEAL = SERIES[0], SERIES[1], SERIES[2]


def flow():
    """原始資料到訓練、驗證、測試：每一步剩下幾筆。"""
    c, y = D["etl"], N["target"]
    box = [("ETC 旅次", f"{D['etl']['trips']:,} 趟", "一輛車從上國道到下國道算一趟；小客車、客運、貨車都有"),
           ("小客車的路段通行紀錄", f"{c['used']['passages']:,} 筆", "拆成相鄰兩座門架一筆，只留小客車和 8 條路線經過的路段"),
           ("15 分鐘一格的車速", f"{c['used']['rows']:,} 格", f"同一路段、同一刻鐘的車速取中位數（8 條路線共 {c['used']['pairs']} 種門架配對）"),
           ("路線 × 日期 × 出發小時", f"{sum(v['cells'] for v in D['routes'].values()):,} 筆", "8 條路線 × 1,932 天 × 24 小時，路段接力算出全程幾分鐘"),
           ("可用的樣本", f"{y['usable_rows']:,} 筆", f"扣掉缺值 {sum(v['missing'] for v in D['routes'].values()):,} 筆、颱風與車流異常低的日子 {sum(v['special'] for v in D['routes'].values()):,} 筆"),
           ("連假與前後 3 天的樣本", f"{y['window_usable_rows']:,} 筆", "預測的對象；其他日子只拿來訓練和計算平常水準")]
    fig, ax = plt.subplots(figsize=(8, 7.4))
    ax.axis("off"), ax.set_xlim(0, 100), ax.set_ylim(-1, 100)
    h, gap = 12.2, 4.5
    for i, (a, b, d) in enumerate(box):
        y0 = 98 - (i + 1) * h - i * gap
        ax.add_patch(FancyBboxPatch((1, y0), 98, h, boxstyle="round,pad=0,rounding_size=1.2", fc="#f4f9ff" if i < 5 else "#fff4ec", ec=BLUE if i < 5 else ORANGE, lw=1.1))
        ax.text(4, y0 + h * .64, a, fontsize=12, fontweight="bold", va="center")
        ax.text(96, y0 + h * .64, b, fontsize=13, fontweight="bold", va="center", ha="right", color=INK)
        ax.text(4, y0 + h * .25, d, fontsize=9, color=INK2, va="center")
        if i < len(box) - 1:
            ax.annotate("", xy=(50, y0 - gap + .3), xytext=(50, y0 - .3), arrowprops=dict(arrowstyle="-|>", color=INK2, lw=1.2))
    save(fig, "det_flow")


def relay():
    """接力法：底色是每個路段每刻鐘的車速，線是 17:00 從台中出發那輛虛擬車的位置。"""
    rows = D["relay"]["rows"]
    s = pl.read_parquet(DATA / "segment" / f"{EX['date'].replace('-', '')}.parquet")
    t0, nb = dt.datetime.fromisoformat(EX["date"] + " 12:00:00"), 44
    G = np.full((len(rows), nb), np.nan)
    ix = {(r["g"], r["g2"]): i for i, r in enumerate(rows)}
    for g, g2, b, kmh in s.select("g", "g2", "bin", "kmh").iter_rows():
        j = int((b - t0).total_seconds() // 900)
        if (g, g2) in ix and 0 <= j < nb:
            G[ix[g, g2], j] = kmh
    edge = np.r_[0, np.cumsum([r["km"] for r in rows])]
    fig, ax = plt.subplots(figsize=(9, 4.6))
    m = ax.pcolormesh(12 + np.arange(nb + 1) / 4, edge, G, cmap=SEQ.reversed(), vmin=10, vmax=110)
    pos = [(17 + (dt.datetime.fromisoformat(EX["date"] + " " + r["at"]) - dt.datetime.fromisoformat(EX["date"] + " 17:00:00")).total_seconds() / 3600, e) for r, e in zip(rows, edge)]
    pos.append((17 + rows[-1]["cum"] / 60, edge[-1]))
    ax.plot(*zip(*pos), color=ORANGE, lw=2.6, marker="o", ms=3.4, mec="white", mew=.5)
    ax.annotate("17:00 從台中出發", pos[0], xytext=(12.4, 14), fontsize=10, color=INK, arrowprops=dict(arrowstyle="-", color=INK, lw=.8), bbox=dict(fc="white", ec="none", pad=2))
    ax.annotate(f"{D['relay']['deps'][0]['arr']} 到五股", pos[-1], xytext=(20.9, edge[-1] - 16), fontsize=10, color=INK, arrowprops=dict(arrowstyle="-", color=INK, lw=.8), bbox=dict(fc="white", ec="none", pad=2))
    ax.set_xlabel("時刻（時）"), ax.set_ylabel("離台中起點（公里）"), ax.grid(False)
    ax.set_xticks(range(12, 24))
    cb = fig.colorbar(m, ax=ax, pad=.02)
    cb.set_label("路段車速中位數（公里／小時）", color=INK2), cb.outline.set_visible(False)
    ax.set_title("2026 春節初四 國1 台中→五股：每一段都用「開到那裡的時刻」的車速")
    save(fig, "det_relay")


def dist():
    q = D["explore"]["dist"]
    fig, axs = plt.subplots(1, 3, figsize=(11, 3.2), sharey=False)
    for ax, k, name, unit in zip(axs, ("T", "ratio", "log"), ("行車時間 T", "T ÷ 不塞時間", "y＝ln(T ÷ 不塞時間)"), ("分鐘", "倍", "")):
        e = np.array(q[k]["edges"])
        ax.bar(e[:-1], q[k]["pct"], width=np.diff(e) * .92, align="edge", color=BLUE)
        ax.set_title(f"{name}：偏態 {q[k]['skew']:.2f}", fontsize=11), ax.set_xlabel(unit or "對數值（無單位）")
        ax.grid(axis="x", visible=False)
    axs[0].set_ylabel("佔樣本（%）")
    fig.tight_layout()
    save(fig, "det_dist")


def pair():
    p = D["explore"]["pair"]
    x, y = np.array(p["dots"]).T
    fig, ax = plt.subplots(figsize=(5.6, 5))
    ax.scatter(x, y, s=7, color=BLUE, alpha=.35, lw=0)
    ax.plot([.9, 3.6], [.9, 3.6], color=INK2, lw=1, ls="--")
    ax.axvline(1.3, color=ORANGE, lw=1), ax.axhline(1.3, color=ORANGE, lw=1)
    ax.text(3.55, 1.33, "1.3 倍（壅塞）", color=INK2, fontsize=9, ha="right", va="bottom")
    ax.text(3.3, 3.42, "兩年一樣塞", color=INK2, fontsize=9, ha="right")
    ax.set_xlim(.9, 3.6), ax.set_ylim(.9, 3.6), ax.set_aspect("equal")
    ax.set_xlabel("前一年同一個時段（÷ 不塞時間，倍）"), ax.set_ylabel("今年（÷ 不塞時間，倍）")
    ax.set_title(f"同一個連假、同一個位置、同一個鐘點：r＝{p['r']:.2f}")
    save(fig, "det_pair")


def day_ax(ax):
    ax.set_xlim(0, 23), ax.set_xticks(range(0, 24, 3)), ax.set_xlabel("出發時刻（時）"), ax.set_ylabel("行車時間（分）")


def knn():
    M = D["models"]
    fig, ax = plt.subplots(figsize=(8, 3.9))
    for c in M["knn"]["curves"]:
        ax.plot(range(24), [np.nan if v is None else v for v in c], color=MUTED, lw=1.2)
    ax.plot([], [], color=MUTED, lw=1.2, label="最相似的 8 天")
    ax.plot(range(24), M["day"]["M2_knn"], color=ORANGE, label="KNN 預測（8 天加權平均）")
    ax.plot(M["day"]["hours"], M["day"]["actual"], color=BLUE, label="實際")
    day_ax(ax), ax.legend(loc="upper left")
    ax.set_title("KNN：2026 春節初四 國1 台中→五股")
    save(fig, "det_knn")


def kmeans():
    T = sorted(D["models"]["kmeans"]["types"], key=lambda x: -x["n"])
    fig, axs = plt.subplots(2, 5, figsize=(11, 4.6), sharex=True, sharey=True)
    for i, (ax, k) in enumerate(zip(axs.flat, T)):
        ax.plot(range(24), k["curve"], color=BLUE)
        ax.axhline(1.3, color=ORANGE, lw=.8)
        ax.set_title(f"第 {k['id']} 群　{k['n']:,} 天", fontsize=10)
        ax.set_xticks([0, 6, 12, 18]), ax.set_xlim(0, 23)
        if i % 5 == 0:
            ax.set_ylabel("÷ 不塞時間（倍）")
        if i >= 5:
            ax.set_xlabel("出發時刻（時）")
    fig.tight_layout()
    save(fig, "det_kmeans")


def trees():
    L, ff = D["models"]["lgbm"], D["relay"]["ff"]
    y = [ff * np.exp(L["base"] + v) for v in [0, *L["every"]]]
    fig, ax = plt.subplots(figsize=(7.4, 3.4))
    ax.plot(range(len(y)), y, color=BLUE)
    ax.axhline(D["relay"]["tt"], color=ORANGE, lw=1.2)
    ax.text(299, D["relay"]["tt"] + .25, f"實際 {D['relay']['tt']:.1f} 分", ha="right", va="bottom", fontsize=9, color=INK2)
    ax.annotate(f"查表值 {y[0]:.1f} 分", (0, y[0]), xytext=(18, y[0] + .9), fontsize=9, color=INK2, arrowprops=dict(arrowstyle="-", color=AXIS))
    ax.annotate(f"300 棵：{y[-1]:.1f} 分", (300, y[-1]), xytext=(296, y[-1] - 4.6), ha="right", fontsize=9, color=INK2, arrowprops=dict(arrowstyle="-", color=AXIS))
    ax.set_xlim(0, 303), ax.set_xlabel("已經相加的樹（棵）"), ax.set_ylabel("預測的行車時間（分）")
    ax.set_title("LightGBM：每多一棵樹，預測值就再修正一點")
    save(fig, "det_trees")


def shrink():
    H = N["params"]["HYB"]
    s, c, tr = H["s_grid"], H["final"]["loho_curve"], H["final"]["train_curve"]
    b = H["final"]["s"]
    fig, ax = plt.subplots(figsize=(7.4, 3.4))
    ax.plot(s, c, color=BLUE, marker="o", ms=4, label="留一連假的誤差（沒看過的連假）")
    ax.plot(s, tr, color=MUTED, marker="o", ms=4, label="決定權重用的 6 個連假自己的誤差")
    ax.plot([b], [c[s.index(b)]], "o", ms=10, mfc="none", mec=ORANGE, mew=2)
    ax.annotate(f"s＝{b}：{c[s.index(b)]:.2f} 分", (b, c[s.index(b)]), xytext=(b, c[s.index(b)] + .035), ha="center", fontsize=10)
    ax.set_xlabel("s：固定分給 LightGBM 的比例"), ax.set_ylabel("平均絕對誤差（分）"), ax.legend(loc="lower right")
    ax.set_title("收縮比例 s 怎麼選")
    save(fig, "det_shrink")


def exday():
    d = D["models"]["day"]
    fig, ax = plt.subplots(figsize=(8, 4))
    for m, c, lab in (("B0_weekday", MUTED, "平常星期幾"), ("B1_lookup_norm", TEAL, "查表＋水準校正"), ("M4_lgbm", SERIES[3], "LightGBM"), ("HYB", ORANGE, "混合系統"), ("actual", BLUE, "實際")):
        ax.plot(d["hours"], d[m], color=c, label=lab, lw=2.4 if m in ("HYB", "actual") else 1.5)
    ax.axvline(17, color=INK2, lw=.8, ls=":")
    day_ax(ax), ax.legend(loc="upper left")
    ax.set_title("2026 春節初四 國1 台中→五股：各方法的預測與實際")
    save(fig, "det_day")


def errs():
    E = D["errors"]
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 3.6))
    n = sum(x["n"] for x in E["hist"])
    lab = [f"{x['lo']}–{x['hi']}" if x["hi"] < 1e6 else f"≥ {x['lo']}" for x in E["hist"]]
    v = [x["n"] / n * 100 for x in E["hist"]]
    a.bar(lab, v, color=BLUE, width=.7)
    for i, z in enumerate(v):
        a.text(i, z + .6, f"{z:.1f}%", ha="center", fontsize=9, color=INK2)
    a.set_ylim(0, 42), a.grid(axis="x", visible=False), a.set_xlabel("預測和實際差幾分鐘"), a.set_ylabel("佔測試樣本（%）"), a.set_title("(a) 誤差大小的分布")
    b.plot(range(24), E["by_hour"]["B1_lookup_norm"], color=MUTED, label="查表＋水準校正")
    b.plot(range(24), E["by_hour"]["HYB"], color=ORANGE, label="混合系統")
    b.set_xlim(0, 23), b.set_xticks(range(0, 24, 3)), b.set_ylim(0), b.set_xlabel("出發時刻（時）"), b.set_ylabel("MAE（分）"), b.legend(loc="upper left"), b.set_title("(b) 每個出發時刻的 MAE")
    fig.tight_layout()
    save(fig, "det_errors")


def jam():
    J = D["errors"]["jam"]
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.4))
    for ax, rows, key, t in ((a, J["by_route"], "corridor", "(a) 各路線"), (b, J["by_holiday"], "hol_ref", "(b) 各連假")):
        rows = rows[::-1]
        name = [TARGET_NAME[x[key]] if key == "corridor" else f"{x[key][:4]} {x[key][4:]}" for x in rows]
        ax.barh(name, [x["mse"] for x in rows], color=BLUE, height=.66)
        for i, x in enumerate(rows):
            ax.text(x["mse"] + 20, i, f"{x['mse']:,.0f}（佔 {x['share'] * 100:.0f}%）", va="center", fontsize=8.5, color=INK2)
        ax.set_xlim(0, max(x["mse"] for x in rows) * 1.28), ax.grid(axis="y", visible=False), ax.set_xlabel("壅塞時段的 MSE（分鐘²）"), ax.set_title(t)
    fig.tight_layout()
    save(fig, "det_jam")


ALL = dict(flow=flow, relay=relay, dist=dist, pair=pair, knn=knn, kmeans=kmeans, trees=trees, shrink=shrink, exday=exday, errs=errs, jam=jam)
if __name__ == "__main__":
    for k, f in ALL.items():
        if not sys.argv[1:] or any(a in k for a in sys.argv[1:]):
            f()
