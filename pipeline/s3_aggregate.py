"""③ 彙整：把逐車的路線行車時間，彙整成「路線 × 出發時段」的統計表。

輸入  data/corridor/日期.parquet   每台車一列：corridor, vt, dep（通過起點門架的時間）, tt_min
輸出  data/agg/tt_60m.parquet（s5 用來驗證接力法）
      每個（路線, 時段起點 t）一列：n、p10、p25、p50、p75、p90、mean（分鐘），只算小客車

日檔是用「旅次起點時間」歸檔的：D 日的檔案裡，會有 D+1 凌晨才通過路線起點的車
（旅次在 D 日深夜從更上游出發）。所以這裡一律用 dep 的實際時間分組，不用檔名當日期，
同一個時段會自動把相鄰兩個日檔的車合在一起算。

用法：python -I pipeline/s3_aggregate.py
"""
import sys
import time
from pathlib import Path

import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CORRIDORS, DATA  # noqa: E402

CAR = 31
RES = {"60m": "1h"}
QS = {"p10": 0.10, "p25": 0.25, "p50": 0.50, "p75": 0.75, "p90": 0.90}


def main():
    t0 = time.time()
    files = sorted((DATA / "corridor").glob("*.parquet"))
    trips = (pl.scan_parquet(files)
             .filter(pl.col("vt") == CAR)
             .select(pl.col("corridor").cast(pl.Enum([c for c, *_ in CORRIDORS])), "dep", "tt_min")
             .collect())
    print(f"讀入 {len(files)} 個日檔、小客車 {trips.height:,} 趟（{time.time() - t0:.0f}s，"
          f"dep 範圍 {trips['dep'].min()} ～ {trips['dep'].max()}）")

    out = DATA / "agg"
    out.mkdir(exist_ok=True)
    for name, every in RES.items():
        agg = (trips.group_by("corridor", pl.col("dep").dt.truncate(every).alias("t"))
               .agg(pl.len().cast(pl.Int32).alias("n"),
                    *[pl.col("tt_min").quantile(q, interpolation="linear").cast(pl.Float32).alias(k)
                      for k, q in QS.items()],
                    pl.col("tt_min").mean().cast(pl.Float32).alias("mean"))
               .sort("corridor", "t"))
        agg.write_parquet(out / f"tt_{name}.parquet")
        print(f"  tt_{name}.parquet：{agg.height:,} 列，每格車數中位數 {agg['n'].median():.0f}")
    print(f"完成（{time.time() - t0:.0f}s）")


if __name__ == "__main__":
    main()
