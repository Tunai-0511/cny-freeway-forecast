"""⑥ 建模資料表：每個（路線, 日期, 出發小時）一列，目標值＋事前就知道的特徵＋回測切分。

輸入  data/target_60m.parquet（s5 接力法的行車時間）、data/calendar.parquet、data/quality_day.parquet
輸出  data/model_table.parquet   2021-06-22～2026-10-05 的每一小時，加上 2027 春節前後要預測的日子（目標值空白）
      data/folds.csv             驗證與測試用的連假，以及各自的訓練截止日

目標值
  y = ln(行車時間 ÷ 自由車流時間)。自由車流時間 ff＝該路線 2021～2024 年行車時間的第 5 百分位（深夜不塞時的水準）。
  用比值的對數，八條路線（23～200 分鐘）才放得進同一個模型，誤差也比較接近「百分比」。評估時換回分鐘。

特徵（全部是約 4 個月（119 天）前就知道的，不用任何「當天或前幾小時的實際車況」）
  日曆：見 s2_calendar.py。這裡另外整理成模型好用的形式（位置鍵 pos_key、春節旗標等）
  參考水準：目標日前 240～120 天之間「普通日」的行車時間。連假窗口裡的日子再截在該連假的訓練截止日
            （窗口第一天前 GAP 天）：預測 2027 春節時資料只到 2026-10-05，窗口後段的日子拿不到 120 天前以後的資料，
            回測也一樣截，才不會比實際預測多看到幾天
    ref_wk    同路線、同「星期類別」（一／二～四／五／六／日）、同小時的中位數 → 基準 B0「照平常的星期幾」
    ref_mid   同路線、普通日 6～21 時的中位數 ÷ ff → 這段期間路況整體偏塞多少（施工、車流成長）

普通日＝上班日或一般週末，不在任何連假前後 3 天內，不是颱風／豪雨停班停課、勞工勞動節、單日國定假日與其前後一天，
       不在疫情三級警戒期間，全路網車流也沒有異常低。

回測（以連假為單位的滾動原點）
  每個要評估的連假 H，「窗口」＝ H 本身加前後各 3 天；訓練資料只能用到窗口第一天前 GAP 天（含）。
  GAP＝119 天，和最後預測 2027 春節時的情況一樣。
  驗證（選超參數）：2023-07～2024 年的 6 個連假（含和 2027 春節同型的 2024 春節）
  測試（只在最後跑一次）：2025～2026 年資料內的 14 個連假

用法：python -I pipeline/s6_dataset.py
"""
import datetime as dt
import sys
import time
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CORRIDORS, DATA, TARGET_SPAN, gantry_km  # noqa: E402

LAST_DAY = dt.date(2026, 10, 5)
GAP = 119                                  # 2027-02-01 − 2026-10-05
REF_FROM, REF_TO = 240, 120                # 參考水準：目標日前 240～120 天
FF_UNTIL = dt.date(2024, 12, 31)           # 自由車流時間只用測試期以前的資料算
FORECAST = ("2027春節",)                   # 要預測、沒有目標值的連假
VALID_FROM, TEST_FROM = dt.date(2023, 7, 1), dt.date(2025, 1, 1)
CODES = [c for c, *_ in CORRIDORS]


def week_class(wd):
    """星期類別：1 一、2 二～四、3 五、4 六、5 日（polars 的 weekday 1＝一）。"""
    return pl.when(wd == 1).then(1).when(wd <= 4).then(2).when(wd == 5).then(3).when(wd == 6).then(4).otherwise(5)


def main():
    t0 = time.time()
    cal = pl.read_parquet(DATA / "calendar.parquet")
    qd = (pl.read_parquet(DATA / "quality_day.parquet")
          .group_by("date").agg(pl.col("low_traffic").any(), pl.col("covid_l3").any()))

    # 1. 目標值與日期網格（資料期間每一小時都有一列，2027 春節窗口另外補上）
    y = (pl.read_parquet(DATA / "target_60m.parquet")
         .with_columns(pl.col("t").dt.date().alias("date"), pl.col("t").dt.hour().cast(pl.Int8).alias("hour"))
         .filter(pl.col("date") <= LAST_DAY))
    fc_days = cal.filter(pl.col("hol_ref").is_in(FORECAST))["date"]
    fc = (pl.DataFrame({"date": fc_days}).join(pl.DataFrame({"corridor": CODES}), how="cross")
          .join(pl.DataFrame({"hour": pl.Series(range(24), dtype=pl.Int8)}), how="cross")
          .with_columns(pl.col("corridor").cast(y["corridor"].dtype),
                        (pl.col("date").cast(pl.Datetime("us")) + pl.duration(hours=pl.col("hour"))).alias("t")))
    y = pl.concat([y, fc], how="diagonal_relaxed").sort("corridor", "t")

    # 2. 自由車流時間
    ff = (y.filter(pl.col("date") <= FF_UNTIL).group_by("corridor")
          .agg(pl.col("tt").quantile(0.05).alias("ff")))
    meta = pl.DataFrame({
        "corridor": CODES,
        "direction": ["S" if c.split("_")[1] == "TPE" else "N" for c in CODES],
        "route": [c[:2] for c in CODES],
        "length_km": [abs(gantry_km(TARGET_SPAN[c][1].split("|")[0]) - gantry_km(TARGET_SPAN[c][0])) for c in CODES],
    }).with_columns(pl.col("corridor").cast(y["corridor"].dtype))
    y = y.join(ff, on="corridor").join(meta, on="corridor")

    # 3. 日曆與資料品質
    y = (y.join(cal, on="date", how="left").join(qd, on="date", how="left")
         .with_columns(pl.col("low_traffic").fill_null(False), pl.col("covid_l3").fill_null(False),
                       week_class(pl.col("weekday")).cast(pl.Int8).alias("wk")))
    near_single = set()
    for d in cal.filter(pl.col("single_holiday"))["date"]:
        near_single |= {d - dt.timedelta(days=1), d, d + dt.timedelta(days=1)}
    y = y.with_columns(
        (pl.col("day_type").is_in(["workday", "weekend"]) & pl.col("hol_ref").is_null()
         & pl.col("special_kind").is_null() & ~pl.col("worker_off") & ~pl.col("date").is_in(list(near_single))
         & ~pl.col("covid_l3") & ~pl.col("low_traffic")).alias("normal"),
        pl.col("date").is_in(list(near_single)).alias("near_single"),
        pl.when(pl.col("tt") > 0).then((pl.col("tt") / pl.col("ff")).log()).alias("y"))

    # 4. 參考水準（目標日前 240～120 天的普通日）
    days = pl.date_range(y["date"].min(), y["date"].max(), "1d", eager=True)
    D = len(days)
    day_idx = {d: i for i, d in enumerate(days.to_list())}
    dinfo = (pl.DataFrame({"date": days}).join(y.select("date", "wk", "normal").unique("date"), on="date", how="left")
             .sort("date"))
    normal_d = dinfo["normal"].fill_null(False).to_numpy()
    wk_d = dinfo["wk"].fill_null(0).to_numpy()
    obs_last = day_idx[LAST_DAY]
    # 每一天參考水準能用到的最後一天（索引）：連假窗口裡的日子＝該連假的 train_end（窗口第一天前 GAP 天），
    # 和 folds.csv 的 train_end 同一個定義；其他日子不另外截（目標日前 REF_TO 天本來就早於任何截止日）
    ws = cal.filter(pl.col("hol_ref").is_not_null()).group_by("hol_ref").agg(pl.col("date").min().alias("win_start"))
    dcut = pl.DataFrame({"date": days}).join(cal.select("date", "hol_ref"), on="date", how="left").join(ws, on="hol_ref", how="left")
    cut_d = np.array([(w - days[0]).days - GAP if w is not None else D for w in dcut.sort("date")["win_start"].to_list()])
    ref_wk = np.full((len(CODES), D, 24), np.nan, np.float32)
    ref_mid = np.full((len(CODES), D), np.nan, np.float32)
    for ci, c in enumerate(CODES):
        sub = y.filter((pl.col("corridor") == c) & (pl.col("date") <= LAST_DAY)).select("date", "hour", "tt")
        grid = np.full((D, 24), np.nan, np.float32)
        grid[[day_idx[d] for d in sub["date"].to_list()], sub["hour"].to_numpy()] = sub["tt"].fill_null(np.nan).to_numpy()
        ffc = float(ff.filter(pl.col("corridor") == c)["ff"][0])
        for i in range(D):
            lo, hi = i - REF_FROM, min(i - REF_TO, obs_last, cut_d[i])
            if hi < 0:
                continue
            idx = np.arange(max(lo, 0), hi + 1)
            idx = idx[normal_d[idx]]
            if len(idx) < 20:                       # 資料起頭那幾個月窗口裡幾乎沒有資料
                continue
            mid = grid[idx][:, 6:22]
            ref_mid[ci, i] = np.nanmedian(mid) / ffc
            same = idx[wk_d[idx] == wk_d[i]]
            if len(same) >= 3:
                ref_wk[ci, i] = np.nanmedian(grid[same], axis=0)
    # 窗口裡沒有資料的（2021 年下半年），用資料最開頭 120 天的普通日代替（只影響訓練資料，不影響驗證與測試）
    first = np.arange(0, 120)
    first = first[normal_d[first]]
    for ci, c in enumerate(CODES):
        sub = y.filter((pl.col("corridor") == c) & pl.col("date").is_between(days[0], days[119])).select("date", "hour", "tt")
        grid = np.full((120, 24), np.nan, np.float32)
        grid[[day_idx[d] for d in sub["date"].to_list()], sub["hour"].to_numpy()] = sub["tt"].fill_null(np.nan).to_numpy()
        ffc = float(ff.filter(pl.col("corridor") == c)["ff"][0])
        miss = np.isnan(ref_mid[ci])
        ref_mid[ci, miss] = np.nanmedian(grid[first][:, 6:22]) / ffc
        for k in range(1, 6):
            same = first[wk_d[first] == k]
            rows = np.where(np.isnan(ref_wk[ci, :, 0]) & (wk_d == k))[0]
            ref_wk[ci, rows] = np.nanmedian(grid[same], axis=0)
    ci_map = {c: i for i, c in enumerate(CODES)}
    cidx = np.array([ci_map[c] for c in y["corridor"].cast(pl.Utf8).to_list()])
    didx = np.array([day_idx[d] for d in y["date"].to_list()])
    hidx = y["hour"].to_numpy().astype(int)
    y = y.with_columns(pl.Series("ref_wk", ref_wk[cidx, didx, hidx]), pl.Series("ref_mid", ref_mid[cidx, didx]))
    y = y.with_columns((pl.col("ref_wk") / pl.col("ff")).log().alias("y_ref"))

    # 5. 位置鍵（給查表基準與分組用）。每個連假的最後一天一律是 last（不分長度、不分初幾）；其餘連假日，春節用「距初一」、
    #    其他連假用「連假長度×第幾天」；連假前後用距起訖幾天（春節的 pre／post／last 在 m0 查表時再加 c 前綴另成一組）
    y = y.with_columns((pl.col("ref_name") == "春節").fill_null(False).alias("cny"))
    y = y.with_columns(
        pl.when(pl.col("hol_ref").is_null()).then(pl.lit(None, dtype=pl.String))
        .when(pl.col("rel_start") < 0).then(pl.format("pre{}", -pl.col("rel_start")))
        .when(pl.col("rel_end") > 0).then(pl.format("post{}", pl.col("rel_end")))
        .when(pl.col("rel_end") == 0).then(pl.lit("last"))
        .when(pl.col("cny")).then(pl.format("cny{}", pl.col("festival_offset")))
        .otherwise(pl.format("L{}d{}", pl.col("ref_len"), pl.col("rel_start") + 1)).alias("pos_key"))

    # 6. 可用於訓練／評估的列：有目標值、不是颱風停班停課、不是全路網車流異常低的日子
    y = y.with_columns((pl.col("y").is_not_null() & pl.col("special_kind").is_null() & ~pl.col("low_traffic")).alias("usable"))

    # 7. 回測切分
    hol = (cal.filter(pl.col("hol_ref").is_not_null()).group_by("hol_ref")
           .agg(pl.col("date").min().alias("win_start"), pl.col("date").max().alias("win_end"),
                pl.col("ref_name").first().alias("name"), pl.col("ref_len").first().alias("length"))
           .sort("win_start"))
    # 只留資料期間內的連假（2021-06-22 以前的連假沒有資料，列出來只會讓「訓練用連假數」看起來比較多）
    hol = hol.filter((pl.col("win_end") <= LAST_DAY) & (pl.col("win_start") >= y["date"].min())).with_columns(
        (pl.col("win_start") - pl.duration(days=GAP)).alias("train_end"),
        pl.when(pl.col("win_start") >= TEST_FROM).then(pl.lit("test"))
        .when(pl.col("win_start") >= VALID_FROM).then(pl.lit("valid")).otherwise(pl.lit("train")).alias("split"))
    fc_row = (cal.filter(pl.col("hol_ref").is_in(FORECAST)).group_by("hol_ref")
              .agg(pl.col("date").min().alias("win_start"), pl.col("date").max().alias("win_end"),
                   pl.col("ref_name").first().alias("name"), pl.col("ref_len").first().alias("length"))
              .with_columns((pl.col("win_start") - pl.duration(days=GAP)).alias("train_end"),
                            pl.lit("forecast").alias("split")))
    folds = pl.concat([hol, fc_row]).rename({"hol_ref": "holiday"})
    # 窗口有重疊時（兩個連假只隔幾天），同一天會屬於比較近的那個連假（s2 的 hol_ref），這裡照用
    folds.write_csv(DATA / "folds.csv")

    keep = ["corridor", "t", "date", "hour", "tt", "y", "ff", "y_ref", "ref_wk", "ref_mid", "usable", "normal",
            "nmin", "reason", "n_obs", "p25_obs", "p50_obs", "direction", "route", "length_km",
            "weekday", "wk", "is_off", "day_type", "makeup_workday", "single_holiday", "near_single", "worker_off",
            "holiday", "holiday_name", "holiday_len", "holiday_day", "days_to_end",
            "hol_ref", "ref_name", "ref_len", "ref_start_wd", "ref_fest_day", "rel_start", "rel_end", "festival_offset",
            "cny", "pos_key", "to_next_hol", "from_prev_hol", "next_len", "next_name", "prev_len", "prev_name",
            "special_kind", "covid_l3", "low_traffic"]
    y.select(keep).sort("corridor", "t").write_parquet(DATA / "model_table.parquet")

    print(f"model_table：{y.height:,} 列（{time.time() - t0:.1f}s）；有目標值 {y['y'].is_not_null().sum():,}；"
          f"可用 {y['usable'].sum():,}；連假窗口內可用 {y.filter(pl.col('hol_ref').is_not_null())['usable'].sum():,}")
    with pl.Config(tbl_rows=60, tbl_hide_dataframe_shape=True, tbl_hide_column_data_types=True, tbl_width_chars=160,
                   float_precision=1):
        print(ff.join(meta, on="corridor").sort("corridor"))
        print(folds.filter(pl.col("split") != "train"))
        print("各切分的連假數：", dict(folds.group_by("split").len().iter_rows()))


if __name__ == "__main__":
    main()
