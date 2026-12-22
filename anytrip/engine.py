"""任意起訖、任意日期的行車時間：把「過去同一種日子」每一天的實際路況各開一遍，取中間那趟。

- 路況：data/segment（相鄰門架每 15 分鐘的小客車中位車速）→ 現行門架鏈上每一段、每半小時的車速，每一天一張表。
  一天存 30 小時（到隔天早上 6 點），半夜出發的長途才接得完。
- 哪些天算「同一種日子」：連假照 pos_key（春節照農曆、其他連假照長度×第幾天、連假前後幾天、最後一天），平常日照星期幾。
- 一趟車：照 s5_relay 的路段接力法，開到哪一段就用那一刻的車速。
每一天各開一遍再取中位數，不是先把每一段的車速平均：塞車的位置每年不一樣，先平均會把塞車抹掉。
"""
import datetime as dt
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import polars as pl

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
DATA, CACHE = ROOT / "data", ROOT / "data" / "anytrip"
NS = "{http://traffic.transportdata.tw/standard/traffic/schema/}"
FIRST, LAST = dt.date(2021, 6, 22), dt.date(2026, 10, 5)
BINS = 60            # 30 小時 × 每半小時
MAIN = {"國道1號": "N1", "國道3號": "N3", "國道5號": "N5"}


def km_of(g):
    return int(g[3:7]) / 10


def chains():
    """{('N1','S'): {'km': 門架里程（照行車方向）, 'g': 代碼, 'ic': [(交流道, 里程)], 'xy': 經緯度}}
    交流道的里程＝前一座門架（終點是它）和後一座門架（起點是它）的中間。"""
    rows = {}
    for e in ET.parse(ROOT / "raw" / "map" / "ETag.xml").getroot().iter(NS + "ETag"):
        f = lambda t: e.findtext(".//" + NS + t)
        g, road = f("ETagGantryID"), MAIN.get(f("RoadName"))
        if road and g[3:7].isdigit() and g[2] == "F":
            rows.setdefault((road, f("RoadDirection")), []).append((km_of(g), g, f("Start"), f("End"), float(f("PositionLon")), float(f("PositionLat"))))
    out = {}
    for key, L in rows.items():
        L.sort(reverse=key[1] == "N")
        ic, seen = [], {}
        for i, (km, g, a, b, *_) in enumerate(L):
            seen.setdefault(a, []).append(km)
            seen.setdefault(b, []).append(km)
        for name, ks in seen.items():
            ic.append((name, round(float(np.mean(ks)), 2)))
        ic.sort(key=lambda x: x[1], reverse=key[1] == "N")
        out[key] = {"km": np.array([r[0] for r in L]), "g": [r[1] for r in L], "ic": ic, "xy": [(r[4], r[5]) for r in L]}
    return out


def build_speed(force=False):
    """speed[段, 天, 30 小時的半小時格]，uint8 公里／小時（0＝沒資料）。段＝各鏈相鄰門架，順序見 links()。"""
    CACHE.mkdir(exist_ok=True)
    f = CACHE / "speed.npy"
    L = links()
    if f.exists() and not force:
        return np.load(f, mmap_mode="r"), L
    D = (LAST - FIRST).days + 1
    seg = (pl.scan_parquet(sorted((DATA / "segment").glob("*.parquet")))
           .with_columns((pl.col("bin") - dt.datetime.combine(FIRST, dt.time())).dt.total_minutes().floordiv(30).cast(pl.Int32).alias("b"))
           .filter(pl.col("b").is_between(0, (D + 1) * 48 - 1))
           .group_by("g", "g2", "b").agg((pl.col("n").sum() / (pl.col("n") / pl.col("kmh")).sum()).cast(pl.Float32).alias("kmh"), pl.col("n").sum().cast(pl.Int32))
           .collect())
    day_n = seg.with_columns((pl.col("b") // 48).alias("d")).group_by("g", "g2", "d").agg(pl.col("n").sum().alias("dn")).filter(pl.col("dn") >= 500)
    grid = np.zeros((len(L), (D + 1) * 48), np.float32)
    pairs = day_n.select("g", "g2").unique().to_dicts()
    info = [(p["g"], p["g2"], p["g"][:3], p["g"][7:], km_of(p["g"]), km_of(p["g2"])) for p in pairs if p["g"][3:7].isdigit() and p["g2"][3:7].isdigit()]
    by = {k: v for k, v in ((tuple(k), v) for k, v in seg.partition_by("g", "g2", as_dict=True).items())}
    dn = {tuple(k): v for k, v in day_n.partition_by("g", "g2", as_dict=True).items()}
    for i, l in enumerate(L):
        mid = (l["a"] + l["b"]) / 2
        # 門架改編過：現在這一段的中點，當天被哪一對門架蓋到就用那一對（短的優先）
        cand = [x for x in info if x[2] == l["g"][:3] and x[3] == l["g"][7:] and min(x[4], x[5]) - 0.05 <= mid <= max(x[4], x[5]) + 0.05 and (x[5] - x[4]) * (l["b"] - l["a"]) > 0]
        cand.sort(key=lambda x: -abs(x[5] - x[4]))
        for x in cand:
            s, ok = by[(x[0], x[1])], dn[(x[0], x[1])]["d"].to_numpy()
            b, v, n = s["b"].to_numpy(), s["kmh"].to_numpy(), s["n"].to_numpy()
            m = np.isin(b // 48, ok) & (n >= 5)
            grid[i, b[m]] = v[m]
    # 小洞：前後 1 小時內有值就用最近的；還是沒有就留 0
    for k in (1, 2):
        for s in (k, -k):
            r = np.roll(grid, s, axis=1)
            grid = np.where(grid == 0, r, grid)
    out = np.zeros((len(L), D, BINS), np.uint8)
    q = np.clip(np.round(grid), 0, 130).astype(np.uint8)
    for d in range(D):
        out[:, d] = q[:, d * 48:d * 48 + BINS]
    np.save(f, out)
    return out, L


def links():
    out = []
    for (road, di), c in sorted(chains().items()):
        for i in range(len(c["g"]) - 1):
            out.append({"road": road, "dir": di, "g": c["g"][i], "g2": c["g"][i + 1], "a": float(c["km"][i]), "b": float(c["km"][i + 1])})
    return out


def pieces(L, road, a, b):
    """同一條國道從里程 a 開到 b：[(段的索引, 公里)]；頭尾超出門架的部分用最近那一段的車速。"""
    di = "S" if b > a else "N"
    idx = [i for i, l in enumerate(L) if l["road"] == road and l["dir"] == di]
    s = 1 if di == "S" else -1
    out = []
    for j, i in enumerate(idx):
        lo, hi = L[i]["a"] * s, L[i]["b"] * s
        if j == 0: lo = -1e9
        if j == len(idx) - 1: hi = 1e9
        km = min(hi, b * s) - max(lo, a * s)
        if km > 0: out.append((i, km))
    return out


def drive(speed, path, days, starts):
    """path：[(段, 公里) 或 (None, 分鐘)]；days：天的索引；starts：出發分鐘。回傳 [天, 出發] 分鐘數（缺資料＝nan）。"""
    days, starts = np.asarray(days), np.asarray(starts, float)
    t = np.repeat(starts[None], len(days), 0)
    dd = np.arange(len(days))[:, None]
    bad = np.zeros(t.shape, bool)
    for i, km in path:
        if i is None:
            t = t + km
            continue
        v = speed[i][days].astype(np.float32)
        left = np.full(t.shape, float(km))
        for _ in range(12):                                  # 一段路可能跨好幾個半小時（很塞的時候）
            b = np.minimum((t // 30).astype(int), BINS - 1)
            k = v[dd, b]
            bad |= (k == 0) & (left > 0)
            k = np.maximum(k, 3)
            room = (b + 1) * 30 - t
            go = np.where(b == BINS - 1, left, np.minimum(left, k * room / 60))
            t = t + np.where(left > 0, go / k * 60 + 1e-6 * (go < left), 0)
            left = left - go
            if (left <= 1e-6).all(): break
    out = t - starts[None]
    out[bad] = np.nan
    return out


def day_table():
    """每一天：日期、是哪一種日子（key，粗的 key2）、能不能用。"""
    cal = pl.read_parquet(DATA / "calendar.parquet")
    q = pl.read_parquet(DATA / "quality_day.parquet").select("date", "low_traffic", "covid_l3")
    c = cal.join(q, on="date", how="left").sort("date")
    cny = (pl.col("ref_name") == "春節").fill_null(False)
    pre = pl.when(cny).then(pl.lit("c")).otherwise(pl.lit(""))
    pos = (pl.when(pl.col("hol_ref").is_null()).then(None)
           .when(pl.col("rel_start") < 0).then(pre + pl.format("pre{}", -pl.col("rel_start")))
           .when(pl.col("rel_end") > 0).then(pre + pl.format("post{}", pl.col("rel_end")))
           .when(pl.col("rel_end") == 0).then(pre + pl.lit("last"))
           .when(cny).then(pl.format("cny{}", pl.col("festival_offset")))
           .otherwise(pl.format("L{}d{}", pl.col("ref_len"), pl.col("rel_start") + 1)))
    c = c.with_columns(pos.alias("key"))
    c = c.with_columns(pl.when(pl.col("key").is_not_null()).then(pl.col("key").str.replace(r"^L\d+", ""))
                       .when(pl.col("day_type") == "single_holiday").then(pl.lit("single"))
                       .when(pl.col("day_type") == "makeup_workday").then(pl.lit("w5"))
                       .otherwise(pl.format("w{}", pl.col("weekday"))).alias("key2"))
    return c.with_columns(pl.coalesce("key", "key2").alias("key"),
                          (pl.col("special_kind").is_null() & ~pl.col("low_traffic").fill_null(False) & ~pl.col("covid_l3").fill_null(False)).alias("ok"))


def analogs(T, date, cutoff, n_week=26, n_hol=5):   # 26、5：backtest.py valid 選的
    """date 該看哪幾天：同一種日子、cutoff 以前、資料可用，最近的 n 天。連假照細的 key，不到 2 天就用粗的。"""
    r = T.row(by_predicate=pl.col("date") == date, named=True)
    past = T.filter((pl.col("date") <= cutoff) & (pl.col("date") >= FIRST) & pl.col("ok"))
    if r["hol_ref"] is None:
        k = past.filter(pl.col("key") == r["key"])
        if r["key"] == "single" and k.height < 2:
            k = past.filter(pl.col("key") == "w7")
        return k.tail(n_week)["date"].to_list()
    k = past.filter(pl.col("key") == r["key"])
    if k.height < 2:
        k = past.filter(pl.col("key2") == r["key2"])
    if k.height < 1:
        k = past.filter(pl.col("key") == ("w7" if r["is_off"] else f"w{r['weekday']}"))
    return k.tail(n_hol)["date"].to_list()
