"""報告用的圖（EDA 與結果）。數字另外寫進 results/eda/eda.json，報告引用時從 numbers.json 拿。

配色規則（全部圖一致）：
  類別色固定順序：藍、橘、青、黃、洋紅、綠、紫、紅（不循環、跟著實體走：要預測的那段「實際」是藍、最終系統的預測是橘；
  往年參考值（例如圖 17 的 2024 同一天實際）和只拿來訓練的資料用灰 MUTED）；
  數值大小用單一藍色漸層（淺＝小、深＝大）；正負用藍↔灰↔紅；格線與座標軸用淺灰細線；文字不用資料色。

用法：python -I pipeline/f1_figures.py eda | results | forecast | all
"""
import json
import sys
import warnings
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import polars as pl  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import backtest as bt  # noqa: E402
from common import DATA, FEATURE_LABEL, FIGURES, KEYDAY_CODES, MODEL_LABEL, RESULTS, TARGET_NAME  # noqa: E402
from e1_evaluate import CONGEST  # noqa: E402

warnings.filterwarnings("error", message=".*Glyph.*missing.*")   # 中文缺字就直接失敗，不要默默變方框

INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
MUTED = "#b5b5b5"
SEQ = LinearSegmentedColormap.from_list("seq", ["#f4f9ff", "#cce3fd", "#9dc8f7", "#6aabf1", "#338ced",
                                                "#2370cd", "#1757ac", "#0e3d7e"])
DIV = LinearSegmentedColormap.from_list("div", ["#1757ac", "#84b9f3", "#efefef", "#f39a9a", "#c0392b"])
CODES = ["N1_TPE_TXG", "N3_TPE_TXG", "N1_TPE_KHH", "N5_TPE_ILA", "N1_TXG_TPE", "N3_TXG_TPE", "N1_KHH_TPE", "N5_ILA_TPE"]
EDA = RESULTS / "eda"
CN_NUM = "一二三四五六七八九十"

plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Noto Sans CJK TC", "DejaVu Sans"],
    "axes.unicode_minus": False, "text.color": INK, "axes.titlecolor": INK, "axes.titlesize": 12,
    "axes.titleweight": "bold", "axes.titlelocation": "left", "axes.labelcolor": INK2, "axes.labelsize": 10,
    "xtick.color": INK2, "ytick.color": INK2, "xtick.labelsize": 9, "ytick.labelsize": 9,
    "axes.edgecolor": AXIS, "axes.linewidth": 0.8, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "grid.linestyle": "-", "axes.axisbelow": True,
    "lines.linewidth": 2, "lines.solid_capstyle": "round", "lines.solid_joinstyle": "round",
    "legend.frameon": False, "legend.fontsize": 9, "figure.dpi": 100, "savefig.dpi": 200,
    "savefig.bbox": "tight", "savefig.facecolor": "white",
})


def save(fig, name):
    FIGURES.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURES / f"{name}.png")
    plt.close(fig)
    print("  圖：", name)


def name(code):
    return TARGET_NAME[code]


def keyday_picks(peaks: dict) -> list:
    """圖 17 的重點日：KEYDAY_CODES 每條路線取第四章「歷年平均最塞」的那一天（eda.cny_peak_cell 的 day），回傳（路線, 距初一天數）。"""
    off = {offset_label(o): o for o in range(-10, 10)}
    return [(c, off[peaks[c]["day"]]) for c in KEYDAY_CODES]


def offset_label(o: int) -> str:
    if o <= -3:
        return f"除夕前{-o - 1}天"
    if o == -2:
        return "小年夜"
    if o == -1:
        return "除夕"
    return "初" + (CN_NUM[o] if o < 10 else "十")


# ---------------------------------------------------------------- EDA
def fig_timeline(stats):
    """回測設計：每個連假窗口在時間軸上的位置，顏色＝用途。"""
    f = pl.read_csv(DATA / "folds.csv", try_parse_dates=True).sort("win_start")
    color = {"train": MUTED, "valid": SERIES[0], "test": SERIES[1], "forecast": SERIES[2]}
    label = {"train": "只拿來訓練", "valid": "驗證（選參數）", "test": "測試（設定定案後才評）", "forecast": "預測（2027 春節）"}
    f = f.filter(pl.col("win_start") >= bt.table()["date"].min())      # 資料開始前的連假不畫
    fig, ax = plt.subplots(figsize=(10, 3.0))
    ax.grid(False)
    for r in f.iter_rows(named=True):
        w = (r["win_end"] - r["win_start"]).days + 1
        ax.barh(0, w, left=r["win_start"], height=0.5, color=color[r["split"]], edgecolor="white", linewidth=1)
        if "春節" in r["holiday"]:
            ax.text(r["win_start"], 0.38, r["holiday"][:4] + "春節", fontsize=8, color=INK2, ha="left", va="bottom")
    fc = f.filter(pl.col("split") == "forecast").row(0, named=True)
    ax.annotate("", xy=(fc["train_end"], -0.42), xytext=(fc["win_start"], -0.42),
                arrowprops=dict(arrowstyle="<->", color=INK2, lw=1))
    ax.text(fc["train_end"], -0.62, f"資料只到 {fc['train_end']}（預測時離窗口開始 {(fc['win_start'] - fc['train_end']).days} 天）",
            fontsize=8, color=INK2, ha="right", va="top")
    handles = [plt.Rectangle((0, 0), 1, 1, color=color[k]) for k in label]
    ax.legend(handles, [f"{label[k]}（{f.filter(pl.col('split') == k).height}）" for k in label],
              ncol=4, loc="lower left", bbox_to_anchor=(0, -0.42))
    ax.set_yticks([]); ax.set_ylim(-0.9, 0.9)
    ax.spines["left"].set_visible(False)
    ax.set_title("回測設計：每個連假都只用「窗口開始前 119 天」以前的資料來預測", pad=10)
    save(fig, "eda_01_backtest_timeline")
    stats["folds"] = {k: f.filter(pl.col("split") == k).height for k in label}


def fig_relay_example(stats):
    """接力法 vs 實際走完全程的車：同一天、同一條路線。"""
    t = pl.read_parquet(DATA / "target_60m.parquet")
    day = pl.date(2024, 2, 10)
    d = t.filter((pl.col("corridor") == "N1_TPE_TXG") & (pl.col("t").dt.date() == day)).sort("t")
    h = d["t"].dt.hour().to_numpy()
    fig, ax = plt.subplots(figsize=(8, 3.6))
    for col, lab, c in (("tt", "路段接力法（本研究的目標）", SERIES[0]), ("p25_obs", "走完全程的車：第 25 百分位", SERIES[1]),
                        ("p50_obs", "走完全程的車：中位數（含休息）", SERIES[2])):
        ax.plot(h, d[col].to_numpy(), color=c, label=lab, marker="o", markersize=4)
    ax.set_xticks(range(0, 24, 3)); ax.set_xlabel("出發時刻（時）"); ax.set_ylabel("行車時間（分）")
    ax.legend(loc="upper left")            # 右上角會壓到 13～16 時的尖峰
    ax.set_title("2024 春節初一 國1 五股→台中：接力法貼近「不休息的車」")
    save(fig, "eda_02_relay_vs_direct")
    # 全期驗證數字
    rows = {}
    core = "tt_core" if "tt_core" in t.columns else "tt"     # 跟直達車比要用同一組起訖點
    for code in CODES:
        v = t.filter((pl.col("corridor") == code) & pl.col(core).is_not_null() & (pl.col("n_obs") >= 30))
        if v.height < 200:
            v = t.filter((pl.col("corridor") == code) & pl.col(core).is_not_null() & (pl.col("n_obs") >= 15))
        x, p25, p50 = v[core].to_numpy(), v["p25_obs"].to_numpy(), v["p50_obs"].to_numpy()
        rows[code] = {"hours": v.height, "r_p25": round(float(np.corrcoef(x, p25)[0, 1]), 4),
                      "r_p50": round(float(np.corrcoef(x, p50)[0, 1]), 4),
                      "p25_minus_relay": round(float(np.median(p25 - x)), 4), "p50_minus_relay": round(float(np.median(p50 - x)), 4)}
    stats["relay_validation"] = rows


def cny_matrix(tb, code, years):
    d = (tb.filter((pl.col("corridor") == code) & (pl.col("ref_name") == "春節") & pl.col("usable")
                   & pl.col("hol_ref").is_in([f"{y}春節" for y in years]))
         .with_columns((pl.col("tt") / pl.col("ff")).alias("r")))
    g = d.group_by("festival_offset", "hour").agg(pl.col("r").mean())
    offs = list(range(-5, 8))
    M = np.full((len(offs), 24), np.nan)
    for o, hh, r in g.iter_rows():
        if o in offs:
            M[offs.index(o), hh] = r
    return offs, M


def fig_cny_heatmap(stats):
    """春節「第幾天 × 幾點出門」的平均塞車倍數（行車時間 ÷ 不塞時的時間），2022–2026 五個春節平均。"""
    tb = bt.table()
    years = [2022, 2023, 2024, 2025, 2026]
    fig, axes = plt.subplots(2, 4, figsize=(15, 7.2), sharex=True, sharey=True)
    vmax = 2.6
    peaks = {}
    for ax, code in zip(axes.ravel(), CODES):
        offs, M = cny_matrix(tb, code, years)
        im = ax.imshow(M, aspect="auto", cmap=SEQ, vmin=1.0, vmax=vmax, interpolation="nearest")
        ax.grid(False)
        ax.set_title(name(code), fontsize=10)
        ax.set_xticks(range(0, 24, 3)); ax.set_yticks(range(len(offs)))
        ax.set_yticklabels([offset_label(o) for o in offs], fontsize=8)
        i, j = np.unravel_index(np.nanargmax(M), M.shape)
        ax.scatter([j], [i], s=60, facecolor="none", edgecolor=SERIES[3], linewidth=1.5)
        peaks[code] = {"day": offset_label(offs[i]), "hour": int(j), "ratio": round(float(M[i, j]), 4),
                       # 每一天白天（6–21 時）最塞的倍數、凌晨（0–4 時）最塞的那一格
                       "day_max": {offset_label(o): round(float(np.nanmax(M[k, 6:22])), 4) for k, o in enumerate(offs)},   # 多留位數：報告再取一位小數時才不會捨入兩次
                       "night_max": (lambda k, h: {"day": offset_label(offs[k]), "hour": int(h), "ratio": round(float(M[k, h]), 4)})(
                           *np.unravel_index(np.nanargmax(M[:, :5]), M[:, :5].shape))}
        for s in ax.spines.values():
            s.set_visible(False)
    for ax in axes[-1]:
        ax.set_xlabel("出發時刻（時）")
    cb = fig.colorbar(im, ax=axes, shrink=0.8, pad=0.01, extend="max")
    cb.set_label("行車時間 ÷ 不塞時的時間（倍）", color=INK2)
    cb.outline.set_visible(False)
    fig.suptitle("春節每一天、每個出發時刻平均塞多久（2022–2026 年平均；圈起來的是最塞的格子）",
                 x=0.06, ha="left", fontsize=13, fontweight="bold")
    fig.text(0.06, 0.93, "上排：南下返鄉　下排：北上收假", color=INK2, fontsize=10)
    save(fig, "eda_03_cny_heatmap")
    stats["cny_peak_cell"] = peaks


def gantry_matrix(day="20240213"):
    """門架塞車地圖的資料：國1 北向台中→五股，每一段（列）每 15 分鐘（欄）的平均車速；edges＝各段的里程邊界。"""
    seg = pl.concat([pl.read_parquet(DATA / "segment" / f"{d}.parquet") for d in ("20240212", day)])
    s = (seg.filter(pl.col("g").str.starts_with("01F") & pl.col("g").str.ends_with("N")
                    & pl.col("g2").str.starts_with("01F") & (pl.col("bin").dt.strftime("%Y%m%d") == day))
         .with_columns((pl.col("g").str.slice(3, 4).cast(pl.Int32) / 10).alias("k1"),
                       (pl.col("g2").str.slice(3, 4).cast(pl.Int32) / 10).alias("k2"))
         .filter((pl.col("k2") >= 33.9) & (pl.col("k1") <= 177.5))
         .group_by("g", "g2", "k1", "k2", "bin").agg(((pl.col("kmh") * pl.col("n")).sum() / pl.col("n").sum()).alias("v")))
    links = s.select("g", "g2", "k1", "k2").unique().sort("k1")
    # 同一天有重疊的連結（極少數跳號）只留最短的
    links = links.with_columns((pl.col("k1") - pl.col("k2")).alias("len")).sort("k2", "len").unique("k2", keep="first").sort("k1")
    V = np.full((links.height, 96), np.nan)
    idx = {(g, g2): i for i, (g, g2) in enumerate(zip(links["g"], links["g2"]))}
    for g, g2, _, _, b, v in s.iter_rows():
        if (g, g2) in idx:
            V[idx[(g, g2)], b.hour * 4 + b.minute // 15] = v
    edges = np.concatenate([[links["k2"][0]], links["k1"].to_numpy()])
    return links, edges, V


# 右側地名：新竹、湖口、楊梅、桃園標在交流道里程（維基百科「中山高速公路交流道列表」）；台中、五股是這條路線的起訖門架；
# 苗栗標在苗栗縣境內頭屋—苗栗交流道之間，對著圖上那段長的低速區（112～129 公里）。
GANTRY_TOWNS = ((177.4, "台中"), (128.0, "苗栗"), (95.6, "新竹"), (83.7, "湖口"), (69.3, "楊梅"), (49.3, "桃園"), (34.0, "五股"))


def fig_gantry_map(stats):
    """門架塞車地圖：2024 春節初四，國1 北向台中→五股，每一段每 15 分鐘的平均車速。"""
    links, edges, V = gantry_matrix("20240213")
    fig, ax = plt.subplots(figsize=(10, 5.2))
    im = ax.pcolormesh(np.arange(97) / 4, edges, V, cmap=SEQ.reversed(), vmin=20, vmax=100, shading="flat")
    ax.grid(False)
    ax.invert_yaxis()
    ax.set_xticks(range(0, 25, 3)); ax.set_xlabel("時刻（時）"); ax.set_ylabel("國1 里程（公里）")
    for km, lab in GANTRY_TOWNS:
        ax.axhline(km, color="white", linewidth=0.6)
        ax.text(24.15, km, lab, fontsize=8, color=INK2, va="center", ha="left", clip_on=False)
    cb = fig.colorbar(im, ax=ax, pad=0.08, extend="both")
    cb.set_label("平均車速（公里／時，顏色越深越慢）", color=INK2); cb.outline.set_visible(False)
    ax.set_title("門架塞車地圖：2024 春節初四 國1 北向（台中→五股）")
    ax.text(0, -0.15, "車往上開（里程變小）；深色帶斜著往下延伸＝回堵往上游擴散", transform=ax.transAxes, fontsize=8, color=INK2)
    save(fig, "eda_04_gantry_map")
    slow = np.nanmean(V < 40, axis=0)
    stats["gantry_map"] = {"date": "2024-02-13", "links": int(links.height),
                           "slow_kmh": 40, "slow_share_max": round(float(np.nanmax(slow)), 4),
                           "slow_peak_time": f"{int(np.nanargmax(slow)) // 4:02d}:{int(np.nanargmax(slow)) % 4 * 15:02d}"}


def fig_correlation(stats):
    """關聯性：(a) 事前知道的特徵（日曆＋平常塞車水準）與 y 的 Spearman 相關（連假窗口內，分南北向）；(b) 路線之間的相關；(c) 自我相關。
    這張圖是「8 條路線共用一個模型、方向要當特徵」這些設計決定的依據，所以只用測試期以前的資料（截止日同 FF_UNTIL）。"""
    import features as ft
    from s6_dataset import FF_UNTIL
    tb = bt.table().filter(pl.col("usable") & (pl.col("date") <= FF_UNTIL))
    win = ft.day_frame(tb.filter(pl.col("hol_ref").is_not_null() & pl.col("hour").is_between(*bt.DAY_HOURS)))
    feats = {"is_off": "放假日", "is_pre": "連假前幾天", "is_first": "連假首日", "is_last": "收假日", "is_post": "收假後幾天",
             "rel_start_c": "連假第幾天（連假前為負）", "rel_end_c": "收假後第幾天（收假前為負）", "hol_len_c": "連假長度", "cny": "春節",
             "fest_off_c": "距初一幾天（只看春節期間）", "is_fri": "星期五", "is_sun": "星期日", "ref_mid_log": "四個月前的平常塞車水準",
             "doy_cos": "季節（cos）"}
    res = {}
    for dirn in ("S", "N"):
        d = win.filter(pl.col("direction") == dirn)
        yr = d["y"].rank().to_numpy()
        res[dirn] = {k: float(np.corrcoef(d[k].rank().to_numpy(), yr)[0, 1]) for k in feats}
        # 不是春節的日子，距初一幾天一律是 0；全部窗口一起算等於在比「春節或不是」，所以這一項只在春節窗口裡算
        c = d.filter(pl.col("cny") == 1)
        res[dirn]["fest_off_c"] = float(np.corrcoef(c["fest_off_c"].rank().to_numpy(), c["y"].rank().to_numpy())[0, 1])
    # Spearman 只量「一路變大或變小」；連假第幾天這類特徵是先升後降，另外用相關比 η²（分組平均能解釋 y 變異的比例）
    def eta2(df, k):
        y = df["y"].to_numpy(); m = y.mean()
        g = df.group_by(k).agg(pl.col("y").mean().alias("mu"), pl.len().alias("n"))
        return float((g["n"].to_numpy() * (g["mu"].to_numpy() - m) ** 2).sum() / ((y - m) ** 2).sum())
    eta = {dirn: {feats[k]: round(eta2(win.filter(pl.col("direction") == dirn), k), 4) for k in ("rel_start_c", "rel_end_c")}
           for dirn in ("S", "N")}
    # 「四個月前的平常塞車水準」：合併 4 條路線算的相關，大半是路線之間的差別；同一條路線裡各自算才是「同一條路隨時間變化」的部分
    within = {dirn: {str(c): float(np.corrcoef(g["ref_mid_log"].rank().to_numpy(), g["y"].rank().to_numpy())[0, 1])
                     for (c,), g in win.filter(pl.col("direction") == dirn).group_by("corridor")} for dirn in ("S", "N")}
    order = sorted(feats, key=lambda k: -abs(res["S"][k]) - abs(res["N"][k]))
    fig = plt.figure(figsize=(11, 10.5))                     # 上：(a) 整排；下：(b)、(c)。直式報告與簡報都看得清楚
    gs = fig.add_gridspec(2, 2, height_ratios=[1, 1.1], hspace=0.42, wspace=0.42)
    axes = [fig.add_subplot(gs[0, :]), fig.add_subplot(gs[1, 0]), fig.add_subplot(gs[1, 1])]
    ax = axes[0]
    yy = np.arange(len(order))
    ax.barh(yy - 0.2, [res["S"][k] for k in order], height=0.38, color=SERIES[0], label="南下返鄉")
    ax.barh(yy + 0.2, [res["N"][k] for k in order], height=0.38, color=SERIES[1], label="北上收假")
    ax.set_yticks(yy); ax.set_yticklabels([feats[k] for k in order]); ax.invert_yaxis()
    ax.axvline(0, color=AXIS, linewidth=0.8); ax.set_xlabel(f"Spearman 相關係數（白天 6–21 時，連假前後窗口，{FF_UNTIL:%Y-%m-%d} 以前）")
    ax.legend(loc="lower right"); ax.set_title("(a) 事前知道的特徵和塞車程度的相關")   # 第一列是平常塞車水準，不只日曆
    # (b) 路線之間：每天白天平均 y 的 Spearman 相關
    dm = (tb.filter(pl.col("hour").is_between(*bt.DAY_HOURS)).group_by("corridor", "date").agg(pl.col("y").mean())
          .with_columns(pl.col("corridor").cast(pl.Utf8))
          .pivot(on="corridor", index="date", values="y").drop_nulls())
    C = np.array([[np.corrcoef(dm[a].rank().to_numpy(), dm[b].rank().to_numpy())[0, 1] for b in CODES] for a in CODES])
    ax = axes[1]
    im = ax.imshow(C, cmap=DIV, vmin=-1, vmax=1); ax.grid(False)
    short = [name(c) for c in CODES]
    ax.set_xticks(range(8)); ax.set_xticklabels(short, fontsize=7, rotation=40, ha="right")
    ax.set_yticks(range(8)); ax.set_yticklabels(short, fontsize=7)
    for i in range(8):
        for j in range(8):
            ax.text(j, i, f"{C[i, j]:.2f}", ha="center", va="center", fontsize=7, color="white" if abs(C[i, j]) > 0.6 else INK)
    ax.set_title("(b) 路線之間每日塞車程度的相關")
    for s in ax.spines.values():
        s.set_visible(False)
    # (c) 逐時自我相關（國1 五股→台中，FF_UNTIL 以前的每個整點：不只連假窗口，不含測試期）
    y = (bt.table().filter((pl.col("corridor") == "N1_TPE_TXG") & (pl.col("date") <= FF_UNTIL)).sort("t")["y"].to_numpy().astype(float))
    lags = np.arange(1, 169)
    ok = ~np.isnan(y)
    def acf(k):
        a, b = y[:-k], y[k:]
        m = ~np.isnan(a) & ~np.isnan(b)
        return np.corrcoef(a[m], b[m])[0, 1]
    ac = np.array([acf(k) for k in lags])
    ax = axes[2]
    ax.plot(lags, ac, color=SERIES[0])
    for k in (1, 24, 168):
        ax.scatter([k], [ac[k - 1]], s=36, color=SERIES[0], edgecolor="white", linewidth=1.5, zorder=3)
        ax.annotate(f"{k} 小時：{ac[k - 1]:.2f}", (k, ac[k - 1]), textcoords="offset points", xytext=(6, 6), fontsize=8, color=INK2)
    ax.set_xlabel("時間差（小時）"); ax.set_ylabel("自我相關"); ax.set_xticks([1, 24, 48, 72, 96, 120, 144, 168])
    ax.set_title("(c) 國1 五股→台中 塞車程度的逐時自我相關")
    save(fig, "eda_05_correlation")
    stats["spearman"] = {d: {feats[k]: round(v, 4) for k, v in r.items()} for d, r in res.items()}
    stats["spearman_within_ref"] = {d: {c: round(v, 4) for c, v in sorted(w.items())} for d, w in within.items()}
    stats["eta2"] = eta
    stats["cny_rows"] = {dirn: int(win.filter((pl.col("direction") == dirn) & (pl.col("cny") == 1)).height) for dirn in ("S", "N")}
    stats["corr_until"] = str(FF_UNTIL)
    stats["corridor_corr"] = {a: {b: round(float(C[i, j]), 4) for j, b in enumerate(CODES)} for i, a in enumerate(CODES)}
    stats["acf_N1_TPE_TXG"] = {str(k): round(float(ac[k - 1]), 4) for k in (1, 2, 3, 24, 168)}
    stats["acf_valid_share"] = round(float(ok.mean()), 4)


def fig_scaling(stats):
    """特徵縮放：KNN 的驗證誤差、k-means 分群像「路線」還是像「日子類型」。"""
    p = RESULTS / "params"
    knn = json.loads((p / "M2_knn.json").read_text())["best_by_scaling"]
    km = json.loads((p / "M3_kmeans_scaling.json").read_text())["inputs"]
    fig, axes = plt.subplots(1, 2, figsize=(12, 4))
    ax = axes[0]
    lab = {"none": "不縮放", "minmax": "最小最大縮放", "standard": "標準化（z 分數）"}
    ks = ["none", "minmax", "standard"]
    vals = [knn[k]["mae"] for k in ks]
    ax.bar(range(3), vals, width=0.5, color=SERIES[0])
    for i, v in enumerate(vals):
        ax.text(i, v + 0.05, f"{v:.2f}", ha="center", va="bottom", fontsize=9)
    ax.set_xticks(range(3)); ax.set_xticklabels([lab[k] for k in ks]); ax.set_ylim(0, max(vals) * 1.2)
    ax.set_ylabel("驗證期 MAE（分）"); ax.set_title("(a) KNN：特徵有沒有縮放")
    ax = axes[1]
    ins = list(km)
    x = np.arange(len(ins))
    a1 = [km[i]["k8"]["ari_corridor"] for i in ins]
    a2 = [km[i]["k8"]["ari_daytype_direction"] for i in ins]
    ax.bar(x - 0.18, a1, width=0.34, color=SERIES[0], label="跟「路線」一致的程度")
    ax.bar(x + 0.18, a2, width=0.34, color=SERIES[1], label="跟「日子類型×方向」一致的程度")
    for i in range(len(ins)):
        ax.text(x[i] - 0.18, a1[i] + 0.01, f"{a1[i]:.2f}", ha="center", fontsize=8)
        ax.text(x[i] + 0.18, a2[i] + 0.01, f"{a2[i]:.2f}", ha="center", fontsize=8)
    ax.set_xticks(x); ax.set_xticklabels([{"ln(行車時間÷ff)": "ln(行車時間÷不塞時間)"}.get(i, i) for i in ins])
    ax.set_ylabel("調整蘭德指數 ARI（K＝8）")
    ax.legend(loc="upper right"); ax.set_title("(b) k-means：輸入用哪一種尺度")
    save(fig, "eda_06_scaling")
    stats["scaling"] = {"knn_mae": {lab[k]: round(knn[k]["mae"], 4) for k in ks},
                        "kmeans_k8": {i: km[i]["k8"] for i in ins}}


DIST_BANDS = (1.1, 1.3, 1.6, 2.0)          # 行車時間 ÷ 不塞時的分段（1.3＝本報告「塞車」的定義，e1_evaluate.CONGEST）
DIST_GROUPS = ("其他日子", "連假前後 3 天", "連假期間")


def fig_distribution(stats):
    """資料集的分布：(a) 8 條路線每小時行車時間（分鐘，盒鬚圖）；(b) 行車時間 ÷ 不塞時落在各區間的比例。
    全部 24 個出發時刻（和主要評分一致）；只用 usable、有目標值、資料截止日以前的列。"""
    assert CONGEST in DIST_BANDS
    tb = bt.table().filter(pl.col("usable") & pl.col("tt").is_not_null() & pl.col("ff").is_not_null()
                           & (pl.col("date") <= bt.folds("forecast")[0]["train_end"]))
    grp = (pl.when(pl.col("hol_ref").is_null()).then(0).when(pl.col("holiday").is_null()).then(1).otherwise(2))
    d = tb.select("corridor", "tt", (pl.col("tt") / pl.col("ff")).alias("r"), grp.alias("g"))
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(13.2, 4.6), gridspec_kw={"width_ratios": [1.35, 1], "wspace": 0.22})
    cols = [MUTED, "#9dc8f7", SERIES[0]]
    corr, pos = [], []
    for i, code in enumerate(CODES):
        row = {"code": code, "name": name(code)}
        for k, g, dx in ((0, 0, -0.2), (1, 2, 0.2)):
            x = d.filter((pl.col("corridor") == code) & (pl.col("g") == g))["tt"].to_numpy()
            q = np.percentile(x, [5, 25, 50, 75, 95])
            ax.bxp([{"med": q[2], "q1": q[1], "q3": q[3], "whislo": q[0], "whishi": q[4], "fliers": []}], positions=[i + dx],
                   widths=0.34, patch_artist=True, showfliers=False,
                   boxprops={"facecolor": cols[g], "edgecolor": "white", "linewidth": 0.8},
                   medianprops={"color": INK, "linewidth": 1.6}, whiskerprops={"color": cols[g] if g else INK2, "linewidth": 1.4},
                   capprops={"color": cols[g] if g else INK2, "linewidth": 1.4})
            row[("other", "holiday")[k]] = {f"p{p_}": round(float(v), 4) for p_, v in zip((5, 25, 50, 75, 95), q)} | {"n": int(len(x))}
        corr.append(row)
    ax.set_yscale("log")
    ticks = [15, 20, 30, 50, 100, 200, 300, 500]
    ax.set_yticks(ticks); ax.set_yticklabels([str(t) for t in ticks]); ax.minorticks_off()
    ax.set_xticks(range(len(CODES))); ax.set_xticklabels([name(c).replace(" ", "\n", 1) for c in CODES], fontsize=8.5)
    ax.set_xlim(-0.6, len(CODES) - 0.4); ax.grid(axis="x", visible=False)
    ax.set_ylabel("每小時的行車時間（分，對數刻度）")
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=cols[0], label=DIST_GROUPS[0]), Patch(color=cols[2], label=DIST_GROUPS[2])],
              loc="upper left", ncol=2, fontsize=9)
    ax.set_title("(a) 8 條路線的行車時間（盒子＝中間 50%，鬚＝5～95 百分位）", fontsize=11)
    edges = (0.0,) + DIST_BANDS + (np.inf,)
    labs = [f"< {DIST_BANDS[0]:g} 倍"] + [f"{a:g}～{b:g}" for a, b in zip(DIST_BANDS, DIST_BANDS[1:])] + [f"≥ {DIST_BANDS[-1]:g} 倍"]
    share, ns, qs, skew = [], [], [], []
    for g in range(3):
        r = d.filter(pl.col("g") == g)["r"].to_numpy()
        ns.append(int(len(r)))
        share.append([float(((r >= a) & (r < b)).mean()) for a, b in zip(edges, edges[1:])])
        qs.append({f"p{p_}": round(float(v), 4) for p_, v in zip((50, 90, 95, 99), np.percentile(r, [50, 90, 95, 99]))})
        y = np.log(r)
        # 存 4 位小數，顯示時再取一位（只存 2 位會捨入兩次：2.545 → 2.55 → 2.6）
        skew.append({"ratio": round(float(((r - r.mean()) ** 3).mean() / r.std() ** 3), 4),
                     "log": round(float(((y - y.mean()) ** 3).mean() / y.std() ** 3), 4)})
    # 「目標值取對數」是設計決定，依據只能用測試期以前的資料（和圖 3、k-means 實驗同一條規則）
    from s6_dataset import FF_UNTIL
    dp = tb.filter(pl.col("date") <= FF_UNTIL).select((pl.col("tt") / pl.col("ff")).alias("r"), grp.alias("g"))
    skew_pre = []
    for g in range(3):
        r = dp.filter(pl.col("g") == g)["r"].to_numpy(); y = np.log(r)
        skew_pre.append({"ratio": round(float(((r - r.mean()) ** 3).mean() / r.std() ** 3), 4),
                         "log": round(float(((y - y.mean()) ** 3).mean() / y.std() ** 3), 4), "n": int(len(r))})
    x = np.arange(len(labs))
    for g in range(3):
        v = np.array(share[g]) * 100
        bx.bar(x + (g - 1) * 0.27, v, width=0.25, color=cols[g], label=f"{DIST_GROUPS[g]}（{ns[g]:,} 個小時）")
        for i in range(len(v)):
            bx.text(x[i] + (g - 1) * 0.27, v[i] + 0.8, f"{v[i]:.0f}" if v[i] >= 10 else f"{v[i]:.1f}", ha="center",
                    va="bottom", fontsize=7.5, color=INK)
    ic = DIST_BANDS.index(CONGEST) + 1
    bx.axvline(ic - 0.5, color=INK2, linewidth=1, linestyle=(0, (4, 3)))
    bx.text(ic - 0.42, max(share[0][0], share[2][0]) * 100 * 0.62, f"右邊＝塞車\n（≥ {CONGEST:g} 倍）", fontsize=9, color=INK2, va="top")
    bx.set_xticks(x); bx.set_xticklabels(labs); bx.grid(axis="x", visible=False)
    bx.set_ylim(0, max(max(v) for v in share) * 100 * 1.12)
    bx.set_xlabel("行車時間 ÷ 該路線不塞時的時間"); bx.set_ylabel("佔該組小時數的 %")
    bx.legend(loc="upper right", fontsize=8.5)
    bx.set_title("(b) 除以不塞時之後，8 條路線放在一起看", fontsize=11)
    fig.suptitle(f"資料集的分布：每（路線, 日期, 出發小時）一筆，{d.height:,} 筆", x=0.01, y=1.03, ha="left",
                 fontsize=12, fontweight="bold")
    save(fig, "eda_07_distribution")
    stats["distribution"] = {"rows": d.height, "groups": list(DIST_GROUPS), "n": ns, "bands": list(DIST_BANDS),
                             "band_labels": labs, "share": share, "congest": CONGEST,
                             "cong_share": [float(sum(sh[ic:])) for sh in share], "ratio_quantiles": qs, "skew": skew,
                             "skew_pre_test": skew_pre, "pre_test_until": str(FF_UNTIL),
                             "corridors": corr}


# EDA 的統計量一律存 4 位小數，顯示時（報告 rd／fx、簡報 toFixed）再取到要的位數，不會捨入兩次
def eda():
    EDA.mkdir(parents=True, exist_ok=True)
    stats = {}
    for f in (fig_timeline, fig_relay_example, fig_cny_heatmap, fig_gantry_map, fig_correlation, fig_scaling,
              fig_distribution):
        f(stats)
    (EDA / "eda.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1, default=str))


# ---------------------------------------------------------------- 結果
LABEL = MODEL_LABEL


def fig_models(ev):
    """每個模型的驗證期、測試期 MAE。"""
    sv = {r["model"]: r for r in ev["scores_valid"]}
    st = {r["model"]: r for r in ev["scores_test"]}
    ms = [m for m in ev["models"] if m in st]
    final = ev["selection"]["final"]
    fig, ax = plt.subplots(figsize=(9, 0.5 * len(ms) + 1.4))
    y = np.arange(len(ms))
    nv, nt = len(bt.folds("valid")), len(bt.folds("test"))
    ax.barh(y - 0.19, [sv[m]["mae"] for m in ms], height=0.36, color=SERIES[0], label=f"驗證期（{nv} 個連假）")
    ax.barh(y + 0.19, [st[m]["mae"] for m in ms], height=0.36, color=SERIES[1], label=f"測試期（{nt} 個連假）")
    for i, m in enumerate(ms):
        ax.text(st[m]["mae"] + 0.1, i + 0.19, f"{st[m]['mae']:.2f}", va="center", fontsize=8, color=INK)
    ax.set_yticks(y); ax.set_yticklabels([LABEL.get(m, m) + ("　← 最終" if m == final else "") for m in ms])
    ax.invert_yaxis(); ax.set_xlabel("平均絕對誤差 MAE（分鐘，全部 24 個出發時刻）")
    ax.legend(loc="lower right")
    ax.set_title("各模型的預測誤差（越短越好）")
    save(fig, "res_01_models")


def fig_paired(ev):
    pr = [r for r in ev["paired_test"]]
    order = [m for m in ev["models"] if any(r["model"] == m for r in pr)]
    pr = sorted(pr, key=lambda r: order.index(r["model"]))
    fig, ax = plt.subplots(figsize=(9, 0.45 * len(pr) + 1.4))
    y = np.arange(len(pr))
    md = np.array([r["mean_diff"] for r in pr])
    lo = md - np.array([r["ci_lo"] for r in pr]); hi = np.array([r["ci_hi"] for r in pr]) - md
    ax.errorbar(md, y, xerr=[lo, hi], fmt="o", color=SERIES[0], ecolor=SERIES[0], elinewidth=2, capsize=0, markersize=7,
                markeredgecolor="white", markeredgewidth=1.5)
    ax.axvline(0, color=INK2, linewidth=1)
    for i, r in enumerate(pr):
        ax.text(max(r["ci_hi"], 0) + 0.15, i, f"贏 {r['wins']}／輸 {r['losses']}", va="center", fontsize=8, color=INK2)
    ax.set_yticks(y); ax.set_yticklabels([LABEL.get(r["model"], r["model"]) for r in pr]); ax.invert_yaxis()
    ax.set_xlabel(f"測試期每個連假的 MAE 差（模型 − 查表＋水準校正，分鐘；負的＝比查表＋水準校正準）")
    ax.set_title("和查表＋水準校正比：平均差多少（橫線＝以連假為單位重抽樣的 95% 信賴區間）")
    save(fig, "res_02_paired")


def fig_pred_actual(ev, holiday="2026春節"):
    final = ev["selection"]["final"]
    fp = bt.load_pred(final, "test").filter(pl.col("hol_ref") == holiday)
    lk = bt.load_pred("B1_lookup_norm", "test").filter(pl.col("hol_ref") == holiday)
    tb = bt.table().filter(pl.col("hol_ref") == holiday).select("corridor", "t", "holiday").unique()
    fig, axes = plt.subplots(2, 1, figsize=(11, 6.4), sharex=True)
    stats = {}
    for ax, code in zip(axes, ("N1_TPE_TXG", "N1_TXG_TPE")):
        a = fp.filter(pl.col("corridor") == code).sort("t")
        b = lk.filter(pl.col("corridor") == code).sort("t")
        ok = a.filter(pl.col("tt").is_not_null() & pl.col("usable"))
        ia, ip = ok["tt"].arg_max(), ok["tt_hat"].arg_max()
        okb = b.filter(pl.col("tt").is_not_null() & pl.col("usable"))
        stats[code] = {"actual_max": round(float(ok["tt"][ia]), 1), "actual_max_t": str(ok["t"][ia])[:16],
                       "pred_max": round(float(ok["tt_hat"][ip]), 1), "pred_max_t": str(ok["t"][ip])[:16],
                       "pred_at_actual_max": round(float(ok["tt_hat"][ia]), 1),
                       "lookup_at_actual_max": round(float(okb.filter(pl.col("t") == ok["t"][ia])["tt_hat"][0]), 1),
                       "mae": round(float((ok["tt_hat"] - ok["tt"]).abs().mean()), 2),
                       "mae_lookup": round(float((okb["tt_hat"] - okb["tt"]).abs().mean()), 2)}
        h = tb.filter((pl.col("corridor") == code) & pl.col("holiday").is_not_null())
        if h.height:
            ax.axvspan(h["t"].min(), h["t"].max() + np.timedelta64(1, "h"), color="#f2f2f2", zorder=0)
        ax.plot(a["t"], a["tt"], color=SERIES[0], label="實際", linewidth=2)
        ax.plot(a["t"], a["tt_hat"], color=SERIES[1], label=f"{LABEL.get(final, final)}（預測）", linewidth=1.6)
        ax.plot(b["t"], b["tt_hat"], color=SERIES[2], label="查表＋水準校正（預測）", linewidth=1.2)
        ax.set_ylabel("行車時間（分）"); ax.set_title(name(code), fontsize=10)
    fig.suptitle(f"{holiday[:4]} 春節（測試期，模型沒看過）：預測 vs 實際　灰底＝連假期間", x=0.06, ha="left",
                 fontsize=13, fontweight="bold")
    fig.legend(*axes[0].get_legend_handles_labels(), loc="upper left", bbox_to_anchor=(0.055, 0.955), ncol=3)
    fig.subplots_adjust(top=0.86)
    save(fig, "res_03_pred_vs_actual")
    return {"holiday": holiday, "model": final, **stats}


def fig_cost(ev):
    st = {r["model"]: r for r in ev["scores_test"]}
    rows = []
    for m in ev["models"]:
        p = bt.PRED_DIR / f"{m}.test.parquet"
        if p.exists():
            q = pl.read_parquet(p, columns=["fit_sec", "pred_sec"]).row(0)
            rows.append((m, q[0] + q[1], st[m]["mae"]))
    fig, ax = plt.subplots(figsize=(9, 4.6))
    # 標籤預設放在點的右上；這幾個點靠得很近（秒數差不到 2 倍、MAE 差不到 0.2 分），改放別的方向才不會疊字或壓到別的點
    place = {"HYB": ((0, -15), "center", "baseline"), "ENS": ((6, -12), "left", "baseline"),
             "B1_lookup_norm": ((8, 0), "left", "center")}
    for m, sec, mae in rows:
        ax.scatter(sec, mae, s=64, color=SERIES[0], edgecolor="white", linewidth=1.5, zorder=3)
        off, ha, va = place.get(m, ((6, 4), "left", "baseline"))
        ax.annotate(LABEL.get(m, m), (sec, mae), textcoords="offset points", xytext=off, ha=ha, va=va, fontsize=8, color=INK2)
    ax.set_xscale("log"); ax.set_xlabel(f"{len(bt.folds('test'))} 個測試連假的訓練＋預測總秒數（對數刻度）"); ax.set_ylabel("測試期 MAE（分）")
    from matplotlib.ticker import FuncFormatter
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
    ax.set_title("準確度 vs 運算成本")
    save(fig, "res_04_cost")
    return [{"model": m, "seconds": round(s, 2), "mae": round(e, 3)} for m, s, e in rows]


def fig_moe_gates(holiday="2027春節", code="N1_TXG_TPE"):
    """(a) 2027 春節（預測）某條路線每天的門控權重；(b) 同一次訓練（forecast fold：2026-10-05 以前的全部資料）裡，
    每位專家「權重最大」的訓練日是哪一類日子。兩張圖是同一個模型，專家編號一致：
    5 個種子的專家先照 k-means 群對齊、再平均（m6_moe._alignment）。不同 fold 是不同的模型，編號不能混用。"""
    gp = bt.PRED_DIR / "M6_moe_gates.forecast.parquet"
    ep = RESULTS / "params" / "M6_moe_experts.json"
    if not gp.exists() or not ep.exists():
        return None
    info = json.loads(ep.read_text())
    g = pl.read_parquet(gp)
    days = bt.table().filter(pl.col("hol_ref") == holiday).select("date").unique().sort("date")["date"]
    g = g.filter((pl.col("corridor").cast(pl.Utf8) == code) & pl.col("date").is_in(days.implode())).sort("date")
    cols = sorted([c for c in g.columns if c.startswith("gate_")], key=lambda c: int(c.split("_")[1]))
    W = g.select(cols).to_numpy()
    K = len(cols)
    lab = [f"專家 {k + 1}" for k in range(K)]
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.0), gridspec_kw={"width_ratios": [1.3, 1], "wspace": 0.42})
    ax = axes[0]
    x = np.arange(len(g))
    bottom = np.zeros(len(g))
    for k in range(K):
        ax.bar(x, W[:, k], bottom=bottom, width=0.72, color=SERIES[k], label=lab[k], edgecolor="white", linewidth=1.5)
        bottom += W[:, k]
    tb = bt.table().filter(pl.col("hol_ref") == holiday).select("date", "holiday").unique()
    hol = set(tb.filter(pl.col("holiday").is_not_null())["date"].to_list())
    ax.set_xticks(x)
    ax.set_xticklabels([f"{d.month}/{d.day}" + ("*" if d in hol else "") for d in g["date"]], fontsize=8)
    ax.set_ylim(0, 1)
    ax.set_ylabel("門控權重（加起來＝1）")
    ax.set_title(f"(a) {holiday[:4]} 春節（預測）{name(code)}：每天聽哪幾位專家（*＝連假期間）", loc="left", fontsize=11)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.09), ncol=K, fontsize=8.5, frameon=False,
              handlelength=1.2, columnspacing=1.0)
    ax = axes[1]
    # (b) 門控的分工：每位專家「權重最大」的訓練日裡，各類日子占幾成（forecast 那一次訓練，5 個種子平均的門控）
    cats = [("平日", ("workday", "makeup_workday")), ("週末", ("weekend",)), ("連假", ("long_holiday", "single_holiday"))]
    M, stats = [], []
    for k, e in enumerate(info["experts"]):
        dt = e["gate_composition"]["day_type"]
        n = max(e["top_gate_n_days"], 1)
        row = [sum(dt.get(c, 0) for c in cs) / n for _, cs in cats]
        row.append(e["gate_composition"]["cny"].get("春節", 0) / n)
        row.append(e["gate_composition"]["direction"].get("S", 0) / n)
        M.append(row)
        stats.append({"expert": k + 1, "top_gate_n_days": e["top_gate_n_days"], "mean_gate": e["mean_gate"],
                      **{c: round(v, 3) for c, v in zip(["workday", "weekend", "holiday", "cny", "south"], row)}})
    M = np.array(M)
    cl = [c for c, _ in cats] + ["春節窗口", "南下"]
    ax.imshow(M, cmap="Blues", vmin=0, vmax=1, aspect="auto")
    for r in range(M.shape[0]):
        for c in range(M.shape[1]):
            ax.text(c, r, f"{M[r, c]:.0%}", ha="center", va="center", fontsize=8.5,
                    color="white" if M[r, c] > 0.6 else INK)
    ax.set_xticks(range(len(cl)))
    ax.set_xticklabels(cl, fontsize=9)
    ax.set_yticks(range(M.shape[0]))
    ax.set_yticklabels([f"{lab[k]}（{info['experts'][k]['top_gate_n_days']:,} 天）" for k in range(M.shape[0])], fontsize=8.5)
    ax.tick_params(length=0)
    ax.grid(False)
    ax.axvline(2.5, color="white", lw=5)          # 前三欄加起來＝100%；後兩欄是另外算的占比
    for sp_ in ax.spines.values():
        sp_.set_visible(False)
    ax.set_title("(b) 門控的分工：各專家（權重最大者）負責的日子\n　　 前三欄合計 100%；春節窗口、南下另計", loc="left", fontsize=11)
    save(fig, "res_05_moe_gates")
    al = info.get("seed_alignment") or {}
    kc = [v for row in al.get("kmeans_corr", []) for v in row]
    return {"holiday": holiday, "corridor": code, "K": K, "experts": stats,
            "kmeans_corr": [min(kc), float(np.median(kc)), max(kc)] if kc else None,
            "gates": [{"date": str(d), "holiday": d in hol, **{f"e{k + 1}": round(float(W[i, k]), 3) for k in range(K)}}
                      for i, d in enumerate(g["date"])]}


# MoE 調參裡「同一組設定」的鍵（K 以外）：用來找出只換專家數 K、其他設定都相同的那幾次試驗
MOE_SIG = ["mode", "rinit", "scope", "feats", "H", "Hg", "lr", "wd", "bal", "drop", "loss", "km_init", "refit",
           "nb", "pre_ep", "max_ep", "patience"]


def moe_k_compare():
    """MoE 調參的「K 那一階」：選定的 mode、rinit 下只換專家數 K 的試驗，加上設定完全相同、只有 K 不同的其他試驗
    （例如那一階的中心設定）。全部是驗證期 MAE。"""
    p = RESULTS / "params" / "M6_moe.json"
    if not p.exists():
        return None
    J = json.loads(p.read_text())
    b = J["best"]
    ks = [r for r in J["grid"] if r.get("stage") == "K" and r["mode"] == b["mode"] and r["rinit"] == b["rinit"]]
    if not ks:
        return None
    sig = tuple(ks[0].get(k) for k in MOE_SIG)
    rows = {}
    for r in J["grid"]:
        if tuple(r.get(k) for k in MOE_SIG) == sig:
            rows.setdefault(r["K"], r)
    return {"selected_K": b["K"], "same_cfg": dict(zip(MOE_SIG, sig)),
            "rows": [{"K": k, "mae": r["mae"], "mae_day": r["mae_day"], "trial": r["trial"]} for k, r in sorted(rows.items())]}


def fig_moe_k(kc, ref_mae):
    """MoE 驗證期 MAE 對專家數 K（其他設定相同）。選到 K＝1 時門控沒有作用，報告用這張圖代替門控分工圖。
    點圖（不是長條圖），所以縱軸不必從 0 開始。"""
    rows = kc["rows"]
    x = np.arange(len(rows))
    v = np.array([r["mae"] for r in rows])
    fig, ax = plt.subplots(figsize=(7.6, 4.2))
    for i, r in enumerate(rows):
        sel = r["K"] == kc["selected_K"]
        ax.plot(i, v[i], "o", ms=11 if sel else 9, color=SERIES[0] if sel else MUTED, zorder=3)
        ax.text(i + 0.12, v[i], f"{v[i]:.2f}" + ("（選定）" if sel else ""), va="center", fontsize=10,
                color=INK, fontweight="bold" if sel else "normal")
    lo, hi = min(v.min(), ref_mae or v.min()), max(v.max(), ref_mae or v.max())
    if ref_mae:
        ax.axhline(ref_mae, color=INK2, lw=1.2, ls="--", zorder=1)
        ax.text(len(rows) - 0.6, ref_mae, f"查表＋水準校正 {ref_mae:.2f}", ha="right", va="bottom", fontsize=9, color=INK2)
    ax.set_xticks(x)
    ax.set_xticklabels([f"{r['K']} 位專家" for r in rows])
    ax.set_xlim(-0.5, len(rows) - 0.1)
    ax.set_ylim(lo - 0.25 * (hi - lo) - 0.05, hi + 0.25 * (hi - lo) + 0.05)
    ax.set_ylabel("驗證期 MAE（分鐘）")
    ax.set_title("混合專家：只換專家數、其他設定相同（驗證期）", loc="left", fontsize=12, fontweight="bold")
    save(fig, "res_05_moe_k")


def fig_importance():
    """M4 在 forecast 那一次訓練（資料最多）的特徵重要度：每個特徵在所有分裂上降低損失的總量（gain）占比。"""
    p = RESULTS / "params" / "M4_lgbm_importance.csv"
    if not p.exists():
        return None
    imp = pl.read_csv(p)
    share = (imp["gain"] / imp["gain"].sum()).to_numpy()
    imp = imp.with_columns(pl.Series("share", share)).sort("share", descending=True)
    top = imp.head(15)
    fig, ax = plt.subplots(figsize=(8.4, 5.4))
    y = np.arange(top.height)
    v = top["share"].to_numpy()
    ax.barh(y, v, height=0.62, color=SERIES[0])
    for i, val in enumerate(v):
        ax.text(val + 0.004, i, f"{val:.1%}", va="center", fontsize=8.5, color=INK)
    ax.set_yticks(y)
    ax.set_yticklabels([FEATURE_LABEL.get(f, f) for f in top["feature"]], fontsize=9)
    ax.invert_yaxis()
    ax.set_xlim(0, v.max() * 1.18)
    ax.set_xlabel("占全部分裂增益（gain）的比例")
    v = json.loads((RESULTS / "params" / "M4_lgbm.json").read_text()).get("final_cfg", {}).get("variant")
    ax.set_title(f"LightGBM {'修正查表值時' if v == 'resid' else ''}最依賴的特徵（前 15 名）", loc="left", fontsize=12, fontweight="bold")
    save(fig, "res_06_importance")
    return [{"feature": f, "label": FEATURE_LABEL.get(f, f), "share": float(x)}
            for f, x in zip(imp["feature"], imp["share"])]


def m4_shrinkage():
    """M4（學查表殘差）對查表值做了什麼修正，和實際需要的修正比。
    修正量＝M4 預測 − 查表＋水準校正（測試列的 base 就是它）；需要的修正＝y − base；都是 ln 尺度。
    對「查表值比平常同時段高多少」（lift＝base − y_ref）回歸，並看 lift 最高 10% 的格子修多少（中位數，換成 %）。
    另外看訓練資料（forecast fold 的連假窗口，base 用留一連假的查表值）：樹就是從這裡學修正的。"""
    import m0_baselines as m0
    k = ["corridor", "t"]
    tb = bt.table().select(k + ["y_ref", "y"])

    def med(d, c):          # 中位數（評分是 MAE，最佳的位移是中位數；實際值右尾很長，平均會被少數大塞拉走）
        return float((np.exp(d[c].median()) - 1) * 100)

    def summarize(d, with_corr=True):
        q90 = d["lift"].quantile(0.9)
        top, rest = d.filter(pl.col("lift") > q90), d.filter(pl.col("lift") <= q90)
        lift = d["lift"].to_numpy()
        r = {"need_slope": float(np.polyfit(lift, d["need"].to_numpy(), 1)[0]),
             "need_top10_pct": med(top, "need"), "need_rest_pct": med(rest, "need")}
        if with_corr:
            r.update(slope=float(np.polyfit(lift, d["corr"].to_numpy(), 1)[0]),
                     corr_top10_pct=med(top, "corr"), corr_rest_pct=med(rest, "corr"))
        return r

    out = {}
    for sp in ("valid", "test"):
        try:
            a = bt.load_pred("M4_lgbm", sp).select(k + ["y_hat", "usable"])
        except FileNotFoundError:
            return None
        b = bt.load_pred("B1_lookup_norm", sp).select(k + [pl.col("y_hat").alias("base")])
        d = (a.join(b, on=k).join(tb, on=k).filter(pl.col("usable"))
             .with_columns((pl.col("y_hat") - pl.col("base")).alias("corr"), (pl.col("y") - pl.col("base")).alias("need"),
                           (pl.col("base") - pl.col("y_ref")).alias("lift"))
             .filter(pl.col("corr").is_finite() & pl.col("lift").is_finite() & pl.col("need").is_finite()))
        out[sp] = summarize(d)
    f = bt.folds("forecast")[0]
    train, _ = bt.fold_data(f)
    d = (train.with_columns(pl.Series("base", np.asarray(m0.Lookup(normalize=True).oof(train), dtype=float)))
         .filter(pl.col("hol_ref").is_not_null() & pl.col("usable"))
         .with_columns((pl.col("y") - pl.col("base")).alias("need"), (pl.col("base") - pl.col("y_ref")).alias("lift"))
         .filter(pl.col("need").is_finite() & pl.col("lift").is_finite()))
    out["train"] = summarize(d, with_corr=False)
    return out


def fig_fitcheck():
    """欠擬合／過擬合檢查（只用驗證期）：轉模型的複雜度旋鈕，看訓練誤差和驗證誤差。
    KNN 不畫：距離加權時自己是自己最近的鄰居，直接算的訓練誤差會是 0；fitcheck.json 裡的 KNN 訓練誤差是
    把自己那一天拿掉再算的，算法和其他模型不同，不放在同一張圖；數字寫在報告 5.10 節。
    資料來自 e2_fitcheck.py 的 results/eval/fitcheck.json；選定的設定畫空心圈並標「選定」。"""
    p = RESULTS / "eval" / "fitcheck.json"
    if not p.exists():
        return None
    fc = json.loads(p.read_text())
    n4 = fc["M4_lgbm"]["n_selected"]
    panels = [(fc["M1b_ridge"]["rows"], "M1b 分時段 Ridge", "正則化強度 alpha（往右越簡單）", None),
              (fc["M4_lgbm"]["leaves"], f"M4 LightGBM（{n4} 棵樹）", "每棵樹的葉子數（往右越複雜）", None),
              (fc["M4_lgbm"]["trees"], "M4 LightGBM", "樹的棵數（往右越複雜）", [15, 30, 60, 150, 300, 600, 1800])]
    hp = RESULTS / "params" / "HYB.json"
    hyb = json.loads(hp.read_text()) if hp.exists() else None
    has_h = bool(hyb and hyb["final"].get("train_curve"))
    if has_h:                    # 第四格：最終的混合系統，旋鈕是收縮 s
        fig, axes = plt.subplots(2, 2, figsize=(12.4, 8.2), gridspec_kw={"hspace": 0.42, "wspace": 0.18})
        axes = axes.ravel()
    else:
        fig, axes = plt.subplots(1, 3, figsize=(13.2, 4.3))
    for ax, (rows, title, xl, ticks) in zip(axes, panels):
        x = np.array([r["x"] for r in rows], dtype=float)
        tr = np.array([r["train"] for r in rows])
        va = np.array([r["valid"] for r in rows])
        ax.plot(x, va, "-o", color=SERIES[0], ms=4.5, label="驗證誤差（沒看過的連假）", zorder=3)
        ax.plot(x, tr, "-o", color=MUTED, ms=4.5, label="訓練誤差（訓練資料裡的連假）", zorder=3)
        s = next(i for i, r in enumerate(rows) if r["selected"])
        ax.plot(x[s], va[s], "o", ms=13, mfc="none", mec=INK, mew=1.6, zorder=4)
        ax.annotate(f"選定 {rows[s]['x']:g}\n驗證 {va[s]:.2f}", (x[s], va[s]), xytext=(0, 16), textcoords="offset points",
                    ha="center", va="bottom", fontsize=9, color=INK)
        ax.set_xscale("log")
        ticks = x if ticks is None else np.array(ticks, dtype=float)
        ax.set_xticks(ticks)
        ax.set_xticklabels([f"{v:g}" for v in ticks], fontsize=8)
        ax.minorticks_off()
        lo, hi = min(tr.min(), va.min()), max(tr.max(), va.max())
        ax.set_ylim(max(0, lo - 0.6), hi + 0.9)
        ax.set_xlabel(xl)
        ax.set_title(title, fontsize=11)
    if has_h:
        ax = axes[3]
        x = np.array(hyb["s_grid"], dtype=float)
        tr, va = np.array(hyb["final"]["train_curve"]), np.array(hyb["final"]["loho_curve"])
        ax.plot(x, va, "-o", color=SERIES[0], ms=4, zorder=3)
        ax.plot(x, tr, "-o", color=MUTED, ms=4, zorder=3)
        i = int(np.argmin(np.abs(x - hyb["final"]["s"])))
        ax.plot(x[i], va[i], "o", ms=13, mfc="none", mec=INK, mew=1.6, zorder=4)
        ax.annotate(f"選定 s＝{x[i]:.2f}\n驗證 {va[i]:.2f}", (x[i], va[i]), xytext=(0, 16), textcoords="offset points",
                    ha="center", va="bottom", fontsize=9, color=INK)
        lo, hi = min(tr.min(), va.min()), max(tr.max(), va.max())
        ax.set_ylim(max(0, lo - 0.25), hi + 0.3)
        ax.set_xticks([0, 0.25, 0.5, 0.75, 1]); ax.set_xticklabels(["0", "0.25", "0.5", "0.75", "1"], fontsize=8)
        anc = LABEL.get(hyb["final"]["anchor"], hyb["final"]["anchor"])
        ax.set_xlabel(f"收縮 s（0＝各情況權重自由，1＝只用 {anc}；往右越簡單）")
        ax.set_title("M7 混合系統（最終系統；驗證＝留一連假）", fontsize=11)
        axes[2].set_ylabel("MAE（分鐘）")
    axes[0].set_ylabel("MAE（分鐘）")
    h, lab = axes[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="upper center", ncol=2, bbox_to_anchor=(0.5, 1.0 if has_h else 1.04), fontsize=10)
    fig.suptitle("有沒有欠擬合或過擬合（只用驗證期 6 個連假）", x=0.01, y=1.04 if has_h else 1.09, ha="left", fontsize=12, fontweight="bold")
    save(fig, "res_07_fitcheck")
    return True


def fig_hybrid():
    """M7 混合系統：(左) 三種情況下各模型的權重（用 6 個驗證連假定的最終權重）；
    (右) 驗證期逐連假，混合系統（巢狀留一連假）和它的單一最佳成員比。資料來自 m7_hybrid.py 的 results/params/HYB.json。"""
    p = RESULTS / "params" / "HYB.json"
    if not p.exists():
        return None
    h = json.loads(p.read_text())
    W = np.array(h["final"]["weights"])                       # 情況 × 成員
    mem, regs = h["members"], h["regimes"]
    order = [j for j in np.argsort(-W.mean(0)) if W[:, j].max() >= 0.01]
    rest = [j for j in range(len(mem)) if j not in order and W[:, j].max() > 0]
    cols = SERIES[:len(order)]
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(13.2, 4.4), gridspec_kw={"width_ratios": [1.55, 1], "wspace": 0.28})
    y = np.arange(len(regs))
    left = np.zeros(len(regs))
    for c, j in zip(cols, order):
        ax.barh(y, W[:, j] * 100, left=left, height=0.62, color=c, edgecolor="white", linewidth=1.5,
                label=LABEL.get(mem[j], mem[j]))
        for i in range(len(regs)):
            if W[i, j] >= 0.06:
                ax.text(left[i] + W[i, j] * 50, i, f"{W[i, j] * 100:.0f}%", ha="center", va="center", fontsize=8.5,
                        color="white", fontweight="bold")
        left += W[:, j] * 100
    if rest:
        ax.barh(y, W[:, rest].sum(1) * 100, left=left, height=0.62, color=MUTED, edgecolor="white", linewidth=1.5,
                label="其他（各 < 1%）")
    share = np.array(h["final"]["regime_share_valid"], dtype=float)
    ax.set_yticks(y)
    ax.set_yticklabels([f"{r}\n驗證期 {s / share.sum() * 100:.0f}% 的列" for r, s in zip(regs, share)])
    ax.invert_yaxis(); ax.set_xlim(0, 100); ax.grid(axis="y", visible=False)
    ax.set_xlabel(f"權重（%）；r＝查表＋水準校正事前預測的行車時間 ÷ 不塞時間；收縮 s＝{h['final']['s']:.2f}")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=4, fontsize=8.5)
    ax.set_title("三種情況下，各模型佔多少", fontsize=11)
    v = h["valid"]
    hols = list(v["by_holiday"])
    dif = np.array([v["by_holiday"][k] - v["anchor_by_holiday"][k] for k in hols])
    yy = np.arange(len(hols))
    bx.barh(yy, dif, height=0.55, color=INK2)
    bx.axvline(0, color=INK2, linewidth=1)
    for i, (k, x) in enumerate(zip(hols, dif)):
        a2, b2 = (np.floor(v[key][k] * 100 + 0.5) / 100 for key in ("anchor_by_holiday", "by_holiday"))
        bx.text(x + (0.008 if x >= 0 else -0.008), i, f"{b2 - a2:+.2f}\n{a2:.2f}→{b2:.2f}",
                va="center", ha="left" if x >= 0 else "right", fontsize=8, color=INK, linespacing=1.1)
    anc = LABEL.get(h["final"]["anchor"], h["final"]["anchor"])
    bx.set_yticks(yy); bx.set_yticklabels(hols)
    bx.invert_yaxis(); bx.grid(axis="y", visible=False)
    m = max(abs(dif).max(), 0.05)
    bx.set_xlim(-m * 1.9, m * 1.9)
    bx.set_xlabel(f"混合系統 − {anc}（分鐘；負的＝混合較準）")
    bx.set_title(f"驗證期逐連假：{v['wins']}／{v['n_holidays']} 個連假比較準\n合併 {v['anchor_mae']:.2f} → {v['mae']:.2f} 分（巢狀留一連假）",
                 fontsize=11)
    fig.suptitle("M7 混合系統：權重只用驗證期決定", x=0.01, y=1.02, ha="left", fontsize=12, fontweight="bold")
    save(fig, "res_08_hybrid")
    return True


def results():
    ev = json.loads((RESULTS / "eval" / "eval.json").read_text())
    st = {}
    st["fitcheck_fig"] = fig_fitcheck()
    st["hybrid_fig"] = fig_hybrid()
    fig_models(ev); fig_paired(ev)
    st["pred_actual"] = fig_pred_actual(ev)
    st["cost"] = fig_cost(ev)
    st["moe_k"] = kc = moe_k_compare()
    if kc and kc["selected_K"] == 1:     # 只有一位專家：門控權重永遠是 1，分工圖沒有意義，改畫 K 的比較
        sv = {r["model"]: r for r in ev["scores_valid"]}
        fig_moe_k(kc, sv.get(ev["ref"], {}).get("mae"))
        st["moe_fig"] = None
    else:
        st["moe_fig"] = fig_moe_gates()
    st["importance_top"] = fig_importance()
    st["m4_shrink"] = m4_shrinkage()
    (RESULTS / "eval" / "figures.json").write_text(json.dumps(st, ensure_ascii=False, indent=1, default=str))


# ---------------------------------------------------------------- 2027 預測
def forecast():
    h = pl.read_csv(RESULTS / "forecast" / "cny2027_hourly.csv", try_parse_dates=True)
    reco = pl.read_csv(RESULTS / "forecast" / "cny2027_reco.csv", try_parse_dates=True)
    fig, axes = plt.subplots(2, 4, figsize=(15, 7.6), sharex=True, sharey=True)
    dates = sorted(h["date"].unique().to_list())
    for ax, code in zip(axes.ravel(), CODES):
        d = h.filter(pl.col("corridor") == code).sort("date", "hour")
        M = d["ratio"].to_numpy().reshape(len(dates), 24)
        im = ax.imshow(M, aspect="auto", cmap=SEQ, vmin=1.0, vmax=2.6, interpolation="nearest")
        ax.grid(False)
        r = reco.filter(pl.col("corridor") == code).sort("date")
        if np.nanmax(M) >= CONGEST:                      # 黑線圍起來的＝預測會塞（≥ 1.3 倍）
            P = np.pad((M >= CONGEST).astype(float), 1); U = np.kron(P, np.ones((8, 8)))
            xs = (np.arange(U.shape[1]) + 0.5) / 8 - 1.5; ys = (np.arange(U.shape[0]) + 0.5) / 8 - 1.5
            ax.contour(xs, ys, U, levels=[0.5], colors=INK, linewidths=0.9)
            ax.set_xlim(-0.5, 23.5); ax.set_ylim(len(dates) - 0.5, -0.5)   # 不設回去，四周會多一圈白邊
        ax.set_title(name(code), fontsize=10)
        ax.set_yticks(range(len(dates)))
        ax.set_yticklabels([f"{x.month}/{x.day} {l}" for x, l in zip(r["date"], r["day_label"])], fontsize=7)
        ax.set_xticks(range(0, 24, 3))
        for s in ax.spines.values():
            s.set_visible(False)
    for ax in axes[-1]:
        ax.set_xlabel("出發時刻（時）")
    cb = fig.colorbar(im, ax=axes, shrink=0.8, pad=0.01, extend="max")
    cb.set_label("預測行車時間 ÷ 不塞時的時間（倍）", color=INK2); cb.outline.set_visible(False)
    fig.suptitle(f"2027 春節預測：每天每個出發時刻會塞多久（黑線圍起來的＝預測會塞，≥ 不塞時的 {CONGEST} 倍）",
                 x=0.06, ha="left", fontsize=13, fontweight="bold")
    save(fig, "fc_01_heatmap")
    # 重點日：每條路線畫第四章歷年平均最塞的那一天（eda.cny_peak_cell；現在是國1 南下初一、北上初三，國5 南下初一、北上初四）
    picks = keyday_picks(json.loads((RESULTS / "eda" / "eda.json").read_text())["cny_peak_cell"])
    fig, axes = plt.subplots(2, 2, figsize=(12, 6.6), sharex=True)
    for ax, (code, off) in zip(axes.ravel(), picks):
        d = h.filter((pl.col("corridor") == code) & (pl.col("festival_offset") == off)).sort("hour")
        x = d["hour"].to_numpy()
        ax.fill_between(x, d["lo"].to_numpy(), d["hi"].to_numpy(), color=SERIES[1], alpha=0.12, linewidth=0, label="80% 預測區間")
        ax.plot(x, d["tt_hat"].to_numpy(), color=SERIES[1], label="2027 預測")
        if d["tt_2024"].is_not_null().any():
            ax.plot(x, d["tt_2024"].to_numpy(), color=MUTED, linewidth=1.5, label="2024 同一天實際")
        dd = d["date"][0]
        lab = reco.filter((pl.col("corridor") == code) & (pl.col("date") == dd))["day_label"][0]
        ax.set_title(f"{name(code)}　{dd.month}/{dd.day}（{lab}）", fontsize=10)
        ax.set_xticks(range(0, 24, 3)); ax.set_ylabel("行車時間（分）")
    axes[0, 0].legend(loc="upper left")
    for ax in axes[-1]:
        ax.set_xlabel("出發時刻（時）")
    fig.suptitle("2027 春節重點日：預測與不確定性", x=0.06, ha="left", fontsize=13, fontweight="bold")
    save(fig, "fc_02_keydays")


def need_cjk_font():
    """圖上的中文用 Noto Sans CJK TC。沒有這個字型時 matplotlib 只印警告、中文全變成方框，所以畫圖前先檢查，缺了就停。"""
    from matplotlib import font_manager
    try:
        font_manager.findfont("Noto Sans CJK TC", fallback_to_default=False)
    except ValueError:
        raise SystemExit("找不到字型 Noto Sans CJK TC，圖上的中文會變成方框；安裝方法見 README.md 的「環境」。") from None


if __name__ == "__main__":
    need_cjk_font()
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what in ("eda", "all"):
        eda()
    if what in ("results", "all"):
        results()
    if what in ("forecast", "all"):
        forecast()
