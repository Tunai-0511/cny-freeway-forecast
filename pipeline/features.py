"""所有模型共用的特徵。全部是「約 4 個月（119 天）前就知道」的東西：日曆、路線、時段、四個月前的路況水準。

day_frame(df)  → 每列加上日層級的數值特徵（DAY_COLS），連假窗口外的日子也有定義（用旗標＋截斷值）
hour_cols      → 時段特徵
CORR_COLS      → 路線的 one-hot
INSTANCE_COLS  → DAY_COLS 裡「認得出是哪一次連假」的 7 個（各模型的 cal 特徵組拿掉它們）

不放進來的東西（會洩漏，或約 4 個月前還不知道）：當天或前幾小時的實際行車時間、當天的 k-means 型態、天氣、颱風、事故。
"""
import numpy as np
import polars as pl

CODES = ["N1_TPE_TXG", "N1_TPE_KHH", "N3_TPE_TXG", "N5_TPE_ILA", "N1_TXG_TPE", "N1_KHH_TPE", "N3_TXG_TPE", "N5_ILA_TPE"]
CORR_COLS = [f"c_{c}" for c in CODES]
HOUR_COLS = ["h_sin", "h_cos", "h_sin2", "h_cos2"]

# 日層級特徵（數值），說明見 day_frame
DAY_COLS = [
    "is_off", "wd_sin", "wd_cos", "is_mon", "is_fri", "is_sat", "is_sun",
    "in_win", "in_hol", "is_pre", "is_post", "is_last", "is_first",
    "rel_start_c", "rel_end_c", "hol_len_c", "hol_day_frac",
    "cny", "cny_core", "fest_off_c", "fest_day_c", "qingming",
    "to_next_c", "from_prev_c", "next_len_c", "prev_len_c",
    "makeup", "worker_off", "single_hol", "near_single",
    "ref_mid_log", "doy_sin", "doy_cos",
]
# DAY_COLS 裡「認得出是哪一次連假」的 7 個：一年中的第幾天、當時的路況水準、離前後連假幾天／多長。
# 每次連假這些值的組合幾乎都不一樣，模型可以靠它們把某一次連假特有的偏差背下來。
# M4 的 featset＝cal、M5／M6 的 feats＝cal 拿掉這 7 個。
INSTANCE_COLS = ["doy_sin", "doy_cos", "ref_mid_log", "to_next_c", "from_prev_c", "next_len_c", "prev_len_c"]


def day_frame(df: pl.DataFrame) -> pl.DataFrame:
    """在 df（model_table 的列）加上 DAY_COLS、HOUR_COLS、CORR_COLS。"""
    win = pl.col("hol_ref").is_not_null()
    hol = pl.col("holiday").is_not_null()
    doy = pl.col("date").dt.ordinal_day().cast(pl.Float64) / 365.25 * 2 * np.pi
    wd = (pl.col("weekday").cast(pl.Float64) - 1) / 7 * 2 * np.pi
    h = pl.col("hour").cast(pl.Float64) / 24 * 2 * np.pi
    out = df.with_columns(
        pl.col("is_off").cast(pl.Float64),
        wd.sin().alias("wd_sin"), wd.cos().alias("wd_cos"),
        (pl.col("weekday") == 1).cast(pl.Float64).alias("is_mon"),
        (pl.col("weekday") == 5).cast(pl.Float64).alias("is_fri"),
        (pl.col("weekday") == 6).cast(pl.Float64).alias("is_sat"),
        (pl.col("weekday") == 7).cast(pl.Float64).alias("is_sun"),
        win.cast(pl.Float64).alias("in_win"),
        hol.cast(pl.Float64).alias("in_hol"),
        (win & (pl.col("rel_start") < 0)).cast(pl.Float64).alias("is_pre"),
        (win & (pl.col("rel_end") > 0)).cast(pl.Float64).alias("is_post"),
        (hol & (pl.col("rel_end") == 0)).cast(pl.Float64).alias("is_last"),
        (hol & (pl.col("rel_start") == 0)).cast(pl.Float64).alias("is_first"),
        # 窗口外的日子：離連假很遠，給一個窗口外的截斷值（−4／+4），再由 in_win 區分
        pl.col("rel_start").fill_null(-4).clip(-4, 10).cast(pl.Float64).alias("rel_start_c"),
        pl.col("rel_end").fill_null(4).clip(-10, 4).cast(pl.Float64).alias("rel_end_c"),
        pl.col("ref_len").fill_null(0).cast(pl.Float64).alias("hol_len_c"),
        pl.when(hol).then((pl.col("holiday_day").cast(pl.Float64) - 0.5) / pl.col("holiday_len").cast(pl.Float64))
        .otherwise(pl.when(win & (pl.col("rel_start") < 0)).then(0.0).otherwise(pl.when(win).then(1.0).otherwise(-1.0)))
        .alias("hol_day_frac"),
        pl.col("cny").fill_null(False).cast(pl.Float64),
        (pl.col("cny").fill_null(False) & hol & (pl.col("rel_end") < 0)).cast(pl.Float64).alias("cny_core"),
        # 距節日當天：只對春節有意義（其他連假的「節日」位置變化不大，用 rel_start／rel_end 就夠）
        pl.when(pl.col("cny").fill_null(False)).then(pl.col("festival_offset").clip(-7, 9)).otherwise(0)
        .cast(pl.Float64).alias("fest_off_c"),
        pl.when(pl.col("cny").fill_null(False)).then(pl.col("ref_fest_day")).otherwise(0).cast(pl.Float64).alias("fest_day_c"),
        (pl.col("ref_name") == "清明").fill_null(False).cast(pl.Float64).alias("qingming"),
        pl.col("to_next_hol").fill_null(60).clip(0, 60).cast(pl.Float64).alias("to_next_c"),
        pl.col("from_prev_hol").fill_null(60).clip(0, 60).cast(pl.Float64).alias("from_prev_c"),
        pl.col("next_len").fill_null(3).cast(pl.Float64).alias("next_len_c"),
        pl.col("prev_len").fill_null(3).cast(pl.Float64).alias("prev_len_c"),
        pl.col("makeup_workday").cast(pl.Float64).alias("makeup"),
        pl.col("worker_off").cast(pl.Float64),
        pl.col("single_holiday").cast(pl.Float64).alias("single_hol"),
        pl.col("near_single").cast(pl.Float64),
        pl.col("ref_mid").log().alias("ref_mid_log"),
        doy.sin().alias("doy_sin"), doy.cos().alias("doy_cos"),
        h.sin().alias("h_sin"), h.cos().alias("h_cos"), (2 * h).sin().alias("h_sin2"), (2 * h).cos().alias("h_cos2"),
        *[(pl.col("corridor").cast(pl.Utf8) == c).cast(pl.Float64).alias(f"c_{c}") for c in CODES],
    )
    return out


def matrix(df: pl.DataFrame, cols: list[str]) -> np.ndarray:
    return df.select(cols).to_numpy().astype(np.float64)
