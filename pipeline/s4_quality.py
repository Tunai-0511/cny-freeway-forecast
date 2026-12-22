"""④ 資料品質標記（日層級）：哪些日子不是「一般日」。兩種都不拿來算參考水準（s6 的 normal）；
全線車流異常低的日子也不當訓練資料、不評分（s6 的 usable），疫情三級警戒的日子仍留在訓練資料裡。

  1. 全線車流異常低（low_traffic）：颱風、停班停課。資料是真的，但不是一般日。
     判定：非連假日的全門架小客車日車流，低於「前後 4 週同星期別」中位數的 75%。
     第二輪把異常低的日子排除後重算一次，避免連續颱風天互相拉低基準。
  2. 疫情三級警戒（covid_l3）：2021-06-22～07-26，車流明顯比往年同期少
     （全門架小客車日車流的中位數約為 2022～2025 年同期的四分之三）。

逐小時的問題（門架遷移造成的旅次斷鏈、來源端某幾個小時沒資料）不在這裡處理：
目標值改用 s5 的路段接力法之後，接力時遇到斷鏈或車流中斷就直接給缺值並記下原因（reason），
不會有「只剩開得快的車」的倖存者偏誤，所以原本為直達旅次設計的逐小時遮罩已經拿掉。

輸出：data/quality_day.parquet   每個日期一列：all_vol（全門架小客車日車流）、all_ratio（÷ 平常）、low_traffic、covid_l3
用法：python -I pipeline/s4_quality.py
"""
import datetime as dt
import sys
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA  # noqa: E402

CAR = 31
WINDOW = 28            # 前後幾天內找「平常」
LOW_RATIO = 0.75       # 全門架日車流低於平常的這個比例 → 颱風等異常低
COVID_L3_END = dt.date(2021, 7, 26)


def typical(dates: np.ndarray, values: np.ndarray, usable: np.ndarray, cls: np.ndarray | None = None) -> np.ndarray:
    """每一天的「平常值」：前後 WINDOW 天內、同一組（預設同星期別）、usable 的日子的中位數（不含自己）。"""
    out = np.full(len(values), np.nan)
    wd = np.array([d.weekday() for d in dates]) if cls is None else cls
    ordinal = np.array([d.toordinal() for d in dates])
    for i in range(len(values)):
        m = (np.abs(ordinal - ordinal[i]) <= WINDOW) & (wd == wd[i]) & usable & (ordinal != ordinal[i])
        if m.sum() >= 3:
            out[i] = np.median(values[m])
    return out


def main():
    cal = pl.read_parquet(DATA / "calendar.parquet")
    special = set(cal.filter(pl.col("holiday").is_not_null() | pl.col("pre_holiday").is_not_null()
                             | pl.col("post_holiday").is_not_null()
                             | (pl.col("is_off") & (pl.col("weekday") <= 5)))["date"].to_list())

    # 全門架每天的小客車通過量（用 bin 的實際時間，不用檔名；n 是 Int32，先轉 Int64 再加總）
    vol = pl.scan_parquet(sorted((DATA / "volume").glob("*.parquet"))).filter(pl.col("vt") == CAR)
    daily = (vol.group_by(pl.col("bin").dt.date().alias("date")).agg(pl.col("n").cast(pl.Int64).sum().alias("all_vol"))
             .sort("date").collect())
    # 資料尾端：最後一個日檔只收到隔日 06:00 前、且只有前一天出發的車，那一天不完整，丟掉
    daily = daily.filter(pl.col("date") < daily["date"].max())
    dates = np.array(daily["date"].to_list())
    is_special = np.array([d in special for d in dates])
    all_vol = daily["all_vol"].to_numpy().astype(float)
    typ_day = typical(dates, all_vol, ~is_special)
    low_traffic = (~is_special) & (all_vol / typ_day < LOW_RATIO)
    typ_day = typical(dates, all_vol, ~is_special & ~low_traffic)     # 第二輪
    day_ratio = all_vol / typ_day
    low_traffic = (~is_special) & (day_ratio < LOW_RATIO)

    qd = pl.DataFrame({"date": list(dates), "all_vol": all_vol.astype(np.int64), "all_ratio": day_ratio,
                       "low_traffic": low_traffic}).with_columns((pl.col("date") <= COVID_L3_END).alias("covid_l3"))
    qd.write_parquet(DATA / "quality_day.parquet")

    pl.Config.set_tbl_rows(100); pl.Config.set_tbl_hide_dataframe_shape(True)
    pl.Config.set_tbl_hide_column_data_types(True); pl.Config.set_float_precision(2)
    print(f"涵蓋 {dates[0]} ～ {dates[-1]}，共 {len(dates)} 天")
    lt = qd.filter("low_traffic").select("date", "all_ratio")
    print(f"\n全線車流異常低（颱風等）：{lt.height} 天")
    print(lt)
    edge = qd.filter(~pl.col("low_traffic") & (pl.col("all_ratio") < 0.85))
    print(f"門檻附近（0.75～0.85，沒標記）：{[(str(d), round(r, 2)) for d, r in zip(edge['date'], edge['all_ratio']) if d not in special]}")
    print(f"疫情三級警戒：{qd.filter('covid_l3').height} 天（到 {COVID_L3_END}）")


if __name__ == "__main__":
    main()
