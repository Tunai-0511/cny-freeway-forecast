"""① 篩選＋② 前置處理：下載高公局 M06A 逐車旅次，每天彙整成三張小表。

在 DGX Spark 上跑（20 核 CPU；polars 一天 300 萬筆約 1 秒）。
每天輸出（data/<表>/<日期>.parquet）：
  corridor  每台車在返鄉路線上的出發時間與實際行車時間（分鐘）
  segment   相鄰門架之間、每 15 分鐘的小客車中位數車速
  volume    每座門架、每 15 分鐘、各車種的通過量
原始 tar.gz 處理完就刪（約 160 MB／天，隨時能重新下載）。

用法：python pipeline/s1_etl.py 20260401 20260410 [--workers 3]
"""
import argparse
import datetime as dt
import shutil
import subprocess
import sys
import tarfile
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CORRIDORS, DATA, M06A_URL, RAW  # noqa: E402

COLS = ["vt", "t_o", "g_o", "t_d", "g_d", "len", "end", "info"]
TABLES = ("corridor", "segment", "volume")


def out_path(table: str, day: str) -> Path:
    return DATA / table / f"{day}.parquet"


def done(day: str) -> bool:
    return all(out_path(t, day).exists() for t in TABLES)


def download(day: str) -> Path:
    dest = RAW / "M06A" / f"M06A_{day}.tar.gz"
    dest.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(4):
        r = subprocess.run(["curl", "-sfL", "--max-time", "900", "-o", str(dest),
                            M06A_URL.format(d=day)])
        if r.returncode == 0 and dest.stat().st_size > 1_000_000:
            return dest
        time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"{day} 下載失敗（curl {r.returncode}）")


def passages(trips: pl.DataFrame) -> pl.DataFrame:
    """把 TripInformation 攤開成「每台車經過每座門架的時間」。"""
    return (
        trips.with_row_index("trip")
        .select("trip", "vt", pl.col("info").str.split("; "))
        .explode("info")
        .select(
            "trip", "vt",
            pl.col("info").str.slice(0, 19).str.to_datetime("%Y-%m-%d %H:%M:%S").alias("t"),
            pl.col("info").str.slice(20, 8).alias("g"),
        )
    )


def corridor_table(p: pl.DataFrame) -> pl.DataFrame:
    gates = {g for _, _, a, b in CORRIDORS for x in (a, b) for g in x.split("|")}
    cp = p.filter(pl.col("g").is_in(list(gates)))
    out = []
    for code, _, a, b in CORRIDORS:
        o = cp.filter(pl.col("g").is_in(a.split("|"))).select("trip", "vt", pl.col("t").alias("dep"))
        d = cp.filter(pl.col("g").is_in(b.split("|"))).select("trip", pl.col("t").alias("arr"))
        j = (o.join(d, on="trip")
             .filter(pl.col("arr") > pl.col("dep"))
             .select(pl.lit(code).alias("corridor"), "vt", "dep",
                     ((pl.col("arr") - pl.col("dep")).dt.total_seconds() / 60)
                     .cast(pl.Float32).alias("tt_min")))
        out.append(j)
    return pl.concat(out)


def segment_table(p: pl.DataFrame) -> pl.DataFrame:
    s = (
        p.filter(pl.col("vt") == 31)
        .sort("trip", "t")
        .with_columns(
            pl.col("g").shift(-1).over("trip").alias("g2"),
            pl.col("t").shift(-1).over("trip").alias("t2"),
        )
        .drop_nulls("g2")
        # 同一條國道、同一個方向才算一段
        .filter((pl.col("g").str.slice(0, 3) == pl.col("g2").str.slice(0, 3))
                & (pl.col("g").str.slice(7, 1) == pl.col("g2").str.slice(7, 1)))
        .with_columns(
            # 匝道門架（如 05FR113）沒有里程，strict=False 轉成 null 後丟掉
            ((pl.col("g").str.slice(3, 4).cast(pl.Int32, strict=False)
              - pl.col("g2").str.slice(3, 4).cast(pl.Int32, strict=False)).abs() / 10).alias("km"),
            (pl.col("t2") - pl.col("t")).dt.total_seconds().alias("sec"),
        )
        .filter((pl.col("sec") > 0) & (pl.col("km") > 0))  # null 也會被濾掉
        .with_columns((pl.col("km") / pl.col("sec") * 3600).alias("kmh"))
        .filter(pl.col("kmh").is_between(1, 200))
    )
    return (s.group_by("g", "g2", pl.col("t").dt.truncate("15m").alias("bin"))
            .agg(pl.col("kmh").median().cast(pl.Float32).alias("kmh"),
                 pl.len().cast(pl.Int32).alias("n"),
                 pl.col("km").first().cast(pl.Float32)))


def volume_table(p: pl.DataFrame) -> pl.DataFrame:
    return (p.group_by("g", "vt", pl.col("t").dt.truncate("15m").alias("bin"))
            .agg(pl.len().cast(pl.Int32).alias("n")))


def process(day: str) -> str:
    if done(day):
        return f"{day} 已有"
    t0 = time.time()
    tgz = download(day)
    work = RAW / "M06A" / f"x_{day}"
    with tarfile.open(tgz) as tf:
        tf.extractall(work, filter="data")
    # 早期的壓縮檔多包一層 M06A/，所以遞迴找
    csvs = sorted(work.rglob("TDCS_M06A_*.csv"))
    if not csvs:
        raise RuntimeError(f"{day} 壓縮檔裡沒有 CSV")
    # 來源端偶爾整個小時沒有資料（空檔或缺檔，例如 2024-01-16 的 13、14 時）。
    # 跳過空檔、照常處理其餘小時，並把缺的小時寫進 log；下游把那段時間當缺值。
    csvs = [c for c in csvs if c.stat().st_size > 0]
    if not csvs:
        raise RuntimeError(f"{day} 的 CSV 全是空的")
    missing = sorted({f"{h:02d}" for h in range(24)} - {c.stem[-6:-4] for c in csvs})
    trips = pl.read_csv(csvs, has_header=False, new_columns=COLS,
                        schema_overrides={"vt": pl.Int8, "info": pl.Utf8})
    p = passages(trips)
    for name, df in (("corridor", corridor_table(p)),
                     ("segment", segment_table(p)),
                     ("volume", volume_table(p))):
        path = out_path(name, day)
        path.parent.mkdir(parents=True, exist_ok=True)
        df.write_parquet(path.with_suffix(".tmp"))
        path.with_suffix(".tmp").rename(path)
    n = trips.height
    shutil.rmtree(work)
    tgz.unlink()
    note = f"（缺 {len(missing)} 個小時：{'、'.join(missing)}）" if missing else ""
    return f"{day} {n:,} 筆旅次 {time.time() - t0:.0f}s{note}"


def days(a: str, b: str):
    d = dt.datetime.strptime(a, "%Y%m%d").date()
    e = dt.datetime.strptime(b, "%Y%m%d").date()
    while d <= e:
        yield d.strftime("%Y%m%d")
        d += dt.timedelta(days=1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("start")
    ap.add_argument("end")
    ap.add_argument("--workers", type=int, default=3)
    a = ap.parse_args()
    todo = [d for d in days(a.start, a.end) if not done(d)]
    print(f"要處理 {len(todo)} 天", flush=True)
    with ProcessPoolExecutor(a.workers) as ex:
        futs = {ex.submit(process, d): d for d in todo}
        for f in as_completed(futs):
            try:
                print(f.result(), flush=True)
            except Exception as e:  # 單日失敗不影響其他天，最後重跑一次即可補
                print(f"{futs[f]} 失敗：{e}", flush=True)
