"""⑤ 目標變數：用「路段接力法」算每條路線、每個出發時刻的行車時間。

為什麼不直接用「走完全程的車」的中位數（s3_aggregate 的結果）：
  1. 樣本太少：五股→高雄每小時只有約 5 台車走完全程，中位數的抽樣誤差有十幾分鐘。
  2. 混進休息時間：走完全程的車有一部分會進服務區，中位數反映的是「開車＋休息」，不是塞不塞。
  3. 門架遷移或來源端異常時旅次會被切斷，快的車先到、慢的車被切掉，留下來的中位數會偏低。

路段接力法（文獻上叫 trajectory method）：
  相鄰兩個門架之間，每 15 分鐘通常有幾百台小客車，它們的行車時間中位數很準（data/segment）。
  一台 t 時刻通過起點門架的車，第一段用 t 那一格的時間；到了下一個門架已經是 t+Δ，
  第二段就用 t+Δ 那一格的時間，一段一段接到終點。這樣算出來的是「不停車、照當時車流走」的行車時間。

驗證（本檔最後會印出來）：跟實際走完全程的車比，接力時間大約落在那些車的第 25 百分位，
逐小時相關係數 0.95 以上；國5 路程短、很少車進石碇服務區，兩者幾乎完全一樣。

資料不能用的情況一律給缺值，並記下原因（reason）：
  1 = 斷鏈：門架遷移／新增的過渡期，當天找不到下一個門架的配對（例如 2022-01-22～24 國1 01F0492 上線前）
  2 = 車流中斷：該路段該時段的車數不到平常的兩成（夜間施工封閉、隧道維護、來源端資料中斷）
  3 = 樣本不足：該格與前後 30 分鐘都湊不到 5 台車

起訖點：用 common.TARGET_SPAN（國5 北上的起點往南延伸到羅東，原因見 common.py）。
  跟實際走完全程的車比對時，要用同一組起訖點，所以另外算一份 tt_core（CORRIDORS 的檢查門架之間）。
  延伸的依據另外存成 results/eda/n5_extension.json：頭城以南那一段（北上 05F0438N→05F0309N、
  南下 05F0309S→05F0439S）在上班日、週末、連假首日／中間／收假日、春節各天的白天平均與最長行車時間。

輸出：
  data/relay_15m.parquet   每個（路線, 出發時刻）一列：tt（分鐘，模型目標）、tt_core（檢查門架之間，驗證用）、
                           nmin（途中樣本最少的一格有幾台車）、reason
  data/target_60m.parquet  逐小時：tt＝該小時 4 個出發時刻的平均（至少 3 個有值），tt_core 同理，
                           另附實際走完全程的車數與分位數（n_obs、p25_obs、p50_obs）供對照

用法：python -I pipeline/s5_relay.py [輸出資料夾，預設 data/]
      python -I pipeline/s5_relay.py n5ext   只重算 results/eda/n5_extension.json（含只用測試期以前資料的版本）
"""
import datetime as dt
import json
import sys
import time
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CORRIDORS, DATA, FIRST_DAY, RESULTS, TARGET_SPAN, gantry_km  # noqa: E402
from s6_dataset import FF_UNTIL  # noqa: E402

BIN = 15                     # 分鐘
PER_DAY = 1440 // BIN        # 一天 96 格
MIN_N = 5                    # 一格至少要幾台車才直接採用
POOL_N = 30                  # 不到這個數就跟前後 30 分鐘合併取加權中位數
POOL_K = 2                   # 前後各幾格
LINK_MIN_DAILY = 500         # 一條連結一天不到這麼多台，當成當天不存在
COLLAPSE = 0.20              # 車數低於「平常」的這個比例 → 車流中斷
TYP_MIN = 12                 # 平常車數至少這麼多，才判斷中斷（深夜本來就沒車的不判）
EPOCH = dt.datetime.strptime(FIRST_DAY, "%Y%m%d")


def load_links():
    """所有日檔合併成（連結, 15 分鐘格）的行車時間與車數。
    凌晨的格子會出現在相鄰兩個日檔裡（日檔依旅次起點時間歸檔），用車數加權平均合併。"""
    files = sorted((DATA / "segment").glob("*.parquet"))
    seg = (pl.scan_parquet(files)
           .with_columns((pl.col("km") / pl.col("kmh") * 60).alias("tt"))
           .group_by("g", "g2", "bin")
           .agg(((pl.col("tt") * pl.col("n")).sum() / pl.col("n").sum()).cast(pl.Float32).alias("tt"),
                pl.col("n").sum().cast(pl.Int32))
           .with_columns(((pl.col("bin") - EPOCH).dt.total_minutes() // BIN).cast(pl.Int32).alias("b"))
           .collect())
    last_day = dt.datetime.strptime(files[-1].stem, "%Y%m%d")
    n_days = (last_day - EPOCH).days + 1
    nb = (n_days + 1) * PER_DAY                      # 多留一天，讓最後一天出發的車接得完
    links = seg.select("g", "g2").unique().sort("g", "g2").with_row_index("lid")
    seg = seg.join(links, on=["g", "g2"]).filter(pl.col("b").is_between(0, nb - 1))
    tt = np.full((links.height, nb), np.nan, dtype=np.float32)
    n = np.zeros((links.height, nb), dtype=np.int32)
    tt[seg["lid"].to_numpy(), seg["b"].to_numpy()] = seg["tt"].to_numpy()
    n[seg["lid"].to_numpy(), seg["b"].to_numpy()] = seg["n"].to_numpy()
    return links, tt, n, n_days


def weighted_median_pool(tt, n, need):
    """need 標出的格子，改用前後 POOL_K 格（含自己）的加權中位數；合計不到 MIN_N 台就給缺值。"""
    li, bi = np.nonzero(need)
    out = np.full(len(li), np.nan, dtype=np.float32)
    nb = tt.shape[1]
    step = 2_000_000
    for s in range(0, len(li), step):
        l, b = li[s:s + step], bi[s:s + step]
        offs = np.arange(-POOL_K, POOL_K + 1)
        bb = np.clip(b[:, None] + offs[None, :], 0, nb - 1)
        v = tt[l[:, None], bb].astype(np.float64)
        w = n[l[:, None], bb].astype(np.float64)
        w[np.isnan(v)] = 0
        v[np.isnan(v)] = np.inf
        order = np.argsort(v, axis=1)
        vs = np.take_along_axis(v, order, axis=1)
        ws = np.take_along_axis(w, order, axis=1)
        cw = np.cumsum(ws, axis=1)
        tot = cw[:, -1]
        k = (cw >= (tot / 2)[:, None]).argmax(axis=1)
        val = vs[np.arange(len(l)), k]
        val[tot < MIN_N] = np.nan
        out[s:s + step] = val
    res = tt.copy()
    res[li, bi] = out
    return res


def main(out_dir: Path = DATA, only_ext: bool = False):
    t0 = time.time()
    links, tt, n, n_days = load_links()
    nl, nb = tt.shape
    print(f"連結 {nl} 條 × {nb:,} 個 15 分鐘格（{n_days} 天），有資料的格子 {np.isfinite(tt).mean():.1%}（{time.time() - t0:.0f}s）")

    cal = pl.read_parquet(DATA / "calendar.parquet")
    off = dict(zip(cal["date"].to_list(), cal["is_off"].to_list()))
    day_off = np.array([off[(EPOCH + dt.timedelta(days=i)).date()] for i in range(nb // PER_DAY)])

    # ---- 每條連結每天是否存在；「平常」的車數（分上班日／放假日、一天中的哪一格）----
    n3 = n.reshape(nl, nb // PER_DAY, PER_DAY)
    daily = n3.sum(axis=2)
    exists = daily >= LINK_MIN_DAILY
    typ = np.zeros((nl, 2, PER_DAY), dtype=np.float32)
    for cls in (0, 1):
        sel = day_off == bool(cls)
        for l in range(nl):
            m = exists[l] & sel
            if m.sum() >= 5:
                typ[l, cls] = np.median(n3[l, m], axis=0)
    typ_full = typ[:, day_off.astype(int), :].reshape(nl, nb)          # 每格對應的平常車數
    collapsed = (typ_full >= TYP_MIN) & (n < COLLAPSE * typ_full) & np.repeat(exists, PER_DAY, axis=1)
    del typ_full

    # ---- 樣本少的格子做合併；車流中斷的格子不合併、直接當缺值 ----
    need = (n < POOL_N) & ~collapsed & np.repeat(exists, PER_DAY, axis=1)
    ttf = weighted_median_pool(tt, n, need)
    ttf[collapsed] = np.nan
    print(f"合併樣本少的格子 {need.mean():.1%}，車流中斷 {collapsed.mean():.2%}（{time.time() - t0:.0f}s）")

    # ---- 每個門架每天的下一個門架：當天配對數最多的那個 ----
    gl = sorted(set(links["g"]) | set(links["g2"]))
    gid = {g: i for i, g in enumerate(gl)}
    lg = np.array([gid[g] for g in links["g"]])
    lg2 = np.array([gid[g] for g in links["g2"]])
    nd = nb // PER_DAY
    best = np.zeros((len(gl), nd), dtype=np.int64)
    succ = np.full((len(gl), nd), -1, dtype=np.int32)
    succ_l = np.full((len(gl), nd), -1, dtype=np.int32)
    for l in range(nl):
        m = (daily[l] > best[lg[l]]) & exists[l]
        best[lg[l], m] = daily[l, m]
        succ[lg[l], m] = lg2[l]
        succ_l[lg[l], m] = l

    def relay(orig: str, dests: list[str]):
        ndep = n_days * PER_DAY
        dep = np.arange(ndep, dtype=np.float64) * BIN
        t = dep.copy()
        cur = np.full(ndep, gid[orig], dtype=np.int32)
        done = np.zeros(ndep, bool)
        reason = np.zeros(ndep, dtype=np.int8)
        nmin = np.full(ndep, np.iinfo(np.int32).max, dtype=np.int32)
        dset = np.array([gid[d] for d in dests if d in gid])
        for _ in range(120):
            act = ~done & (reason == 0)
            if not act.any():
                break
            for u in np.unique(cur[act]):
                m = np.nonzero(act & (cur == u))[0]
                b = (t[m] // BIN).astype(np.int64)
                day = b // PER_DAY
                l = succ_l[u, day]
                r = np.zeros(len(m), dtype=np.int8)
                r[l < 0] = 1
                ok = l >= 0
                d = np.full(len(m), np.nan)
                d[ok] = ttf[l[ok], b[ok]]
                r[ok & collapsed[np.maximum(l, 0), b]] = 2
                r[(r == 0) & ~np.isfinite(d)] = 3
                reason[m] = r
                g = r == 0
                mm = m[g]
                t[mm] += d[g]
                nmin[mm] = np.minimum(nmin[mm], n[l[g], b[g]])
                cur[mm] = succ[u, day[g]]
                done[mm] = np.isin(cur[mm], dset)
        if (~done & (reason == 0)).any():
            raise RuntimeError(f"{orig} 接力超過 120 段還沒到終點")
        return np.where(done, t - dep, np.nan).astype(np.float32), np.where(done, nmin, 0), reason

    # ---- 國5 起點延伸的依據：頭城以南那一段在各種日子的白天行車時間 ----
    cls_of = {}
    for row in cal.iter_rows(named=True):
        if row["holiday"] is not None:
            k = "春節" if "春節" in row["holiday"] else "其他連假"
            pos = "首日" if row["holiday_day"] == 1 else ("收假日" if row["holiday_day"] == row["holiday_len"] else "中間")
            cls_of[row["date"]] = k + pos
        elif row["day_type"] in ("workday", "weekend"):
            cls_of[row["date"]] = {"workday": "上班日", "weekend": "週末"}[row["day_type"]]
    ddates = [(EPOCH + dt.timedelta(days=i)).date() for i in range(n_days)]
    ext = {}
    for key, (o, d) in {"north": ("05F0438N", "05F0309N"), "south": ("05F0309S", "05F0439S")}.items():
        e, _, _ = relay(o, [d])
        e2 = e.reshape(n_days, PER_DAY)[:, 6 * 4:22 * 4]                       # 6:00～21:45 出發
        with np.errstate(all="ignore"):
            day = np.nanmean(e2, axis=1)
        def by_class(keep):
            by = {}
            for c in ("上班日", "週末", "其他連假首日", "其他連假中間", "其他連假收假日", "春節首日", "春節中間", "春節收假日"):
                m = np.array([cls_of.get(x) == c for x in ddates]) & np.isfinite(day) & keep
                if m.any():
                    by[c] = {"days": int(m.sum()), "day_mean": round(float(day[m].mean()), 2),
                             "day_p90": round(float(np.quantile(day[m], 0.9)), 2), "max_15m": round(float(np.nanmax(e2[m])), 1)}
            return by
        by = by_class(np.ones(n_days, dtype=bool))
        ext[key] = {"from": o, "to": d, "km": round(abs(gantry_km(o) - gantry_km(d)), 1),
                    "night_median": round(float(np.nanmedian(e.reshape(n_days, PER_DAY)[:, 2 * 4:5 * 4])), 2), "by_day": by,
                    # 同樣的統計只用測試期以前的日子：改起點是設計決定，依據也要能只靠測試期以前的資料成立
                    "pre_test_until": str(FF_UNTIL), "by_day_pre_test": by_class(np.array([x <= FF_UNTIL for x in ddates]))}
        print(f"國5 延伸段 {o}→{d}：", {k: v["day_mean"] for k, v in by.items()})
    (RESULTS / "eda").mkdir(parents=True, exist_ok=True)
    (RESULTS / "eda" / "n5_extension.json").write_text(json.dumps(ext, ensure_ascii=False, indent=1))
    if only_ext:                                   # 只更新 n5_extension.json，不重算目標（relay_15m、target_60m 不動）
        print(f"\n只更新 n5_extension.json（{time.time() - t0:.0f}s）")
        return

    times = [EPOCH + dt.timedelta(minutes=BIN * i) for i in range(n_days * PER_DAY)]
    parts = []
    print("\n路線           可用比例   斷鏈    中斷   樣本不足   中位數   P99    最大（分鐘）")
    for code, _, a, b in CORRIDORS:
        core, nm, why = relay(a.split("|")[0], b.split("|"))
        o, d = TARGET_SPAN[code]
        r = core
        if (o, d) != (a.split("|")[0], b):          # 目標的起訖點跟檢查門架不同（國5 北上）→ 另外接力一次
            r, nm, why = relay(o, d.split("|"))
        parts.append(pl.DataFrame({"corridor": [code] * len(times), "t": times, "tt": r, "tt_core": core,
                                   "nmin": nm.astype(np.int32), "reason": why}))
        print(f"{code:<14} {np.isfinite(r).mean():>7.2%} {(why == 1).mean():>7.2%} {(why == 2).mean():>6.2%} "
              f"{(why == 3).mean():>8.2%} {np.nanmedian(r):>8.1f} {np.nanpercentile(r, 99):>6.1f} {np.nanmax(r):>7.1f}"
              + (f"   （起訖 {o}→{d}；檢查門架之間中位數 {np.nanmedian(core):.1f}）" if o != a.split("|")[0] else ""))
    relay15 = pl.concat(parts).with_columns(pl.col("corridor").cast(pl.Enum([c for c, *_ in CORRIDORS])))
    out_dir.mkdir(parents=True, exist_ok=True)
    relay15.write_parquet(out_dir / "relay_15m.parquet")

    # ---- 逐小時目標，並附上實際走完全程的車供對照 ----
    hourly = (relay15.group_by("corridor", pl.col("t").dt.truncate("1h").alias("t"))
              .agg(pl.col("tt").drop_nans().mean().alias("tt"), pl.col("tt").is_not_nan().sum().alias("k"),
                   pl.col("tt_core").drop_nans().mean().alias("tt_core"), pl.col("tt_core").is_not_nan().sum().alias("kc"),
                   pl.col("nmin").min(), pl.col("reason").max())
              .with_columns(pl.when(pl.col("k") >= 3).then(pl.col("tt")).otherwise(None).cast(pl.Float32).alias("tt"),
                            pl.when(pl.col("kc") >= 3).then(pl.col("tt_core")).otherwise(None).cast(pl.Float32).alias("tt_core"))
              .drop("k", "kc").sort("corridor", "t"))
    obs = (pl.read_parquet(DATA / "agg" / "tt_60m.parquet")
           .select("corridor", "t", pl.col("n").alias("n_obs"), pl.col("p25").alias("p25_obs"), pl.col("p50").alias("p50_obs")))
    hourly = hourly.join(obs, on=["corridor", "t"], how="left").with_columns(pl.col("n_obs").fill_null(0))
    hourly.write_parquet(out_dir / "target_60m.parquet")
    print(f"\n逐小時目標 {hourly.height:,} 列，有值 {hourly['tt'].is_not_null().mean():.2%}")

    # ---- 驗證：跟實際走完全程的車比（只看該小時實際車數夠多的格子）----
    print("\n驗證：接力時間 vs 實際走完全程的車（逐小時）")
    print("路線            格數    r(p25)  r(p50)   p25−接力  p50−接力（中位數，分鐘）")
    for code, *_ in CORRIDORS:
        v = hourly.filter((pl.col("corridor") == code) & pl.col("tt_core").is_not_null() & (pl.col("n_obs") >= 30))
        if v.height < 200:
            v = hourly.filter((pl.col("corridor") == code) & pl.col("tt_core").is_not_null() & (pl.col("n_obs") >= 15))
        x, p25, p50 = v["tt_core"].to_numpy(), v["p25_obs"].to_numpy(), v["p50_obs"].to_numpy()
        print(f"{code:<14} {v.height:>6} {np.corrcoef(x, p25)[0, 1]:>8.3f} {np.corrcoef(x, p50)[0, 1]:>7.3f} "
              f"{np.median(p25 - x):>9.1f} {np.median(p50 - x):>9.1f}")
    print(f"\n完成（{time.time() - t0:.0f}s）")


if __name__ == "__main__":
    if sys.argv[1:] == ["n5ext"]:
        main(only_ext=True)
    else:
        main(Path(sys.argv[1]) if len(sys.argv) > 1 else DATA)
