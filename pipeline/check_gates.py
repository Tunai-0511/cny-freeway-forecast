"""ETL 後的檢查：門架改編會讓某條路線某幾天的車數突然變 0 或大跌。

做三件事：
  1. 每條路線、每天的小客車車數（corridor 表）→ results/corridor_daily.csv
  2. 列出可疑日期：車數 0，或低於前後 14 天中位數的一半。
     同一天「全部門架總車流」也大跌的標成 network_low（全網車流低：多半是颱風、除夕這種大家都不出門的日子），
     不是資料缺漏也不是改編。真正的來源端缺資料是「某幾個小時全網幾乎 0」（例如 2024-01-16 12～15 時），
     日總量看不出來；目標值（s5 接力法）遇到那種時段會自己判成車流中斷、給缺值。
  3. 對路線用到的每個檢查點（含別名），找出全期整天沒車的日子；有的話，
     列出同國道、同方向、里程 ±3 km 內那幾天有車的其他門架，附上它全期出現的天數（days_seen），
     天數少的就是新代碼候選。

用法：python -I pipeline/check_gates.py
"""
import sys
from pathlib import Path

import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CORRIDORS, DATA, RESULTS  # noqa: E402

CAR = 31


def read_all(table: str, cols: list[str], vt_filter=True) -> pl.DataFrame:
    files = sorted((DATA / table).glob("*.parquet"))
    lf = pl.scan_parquet(files, include_file_paths="path").select(*cols, "path")
    if vt_filter:
        lf = lf.filter(pl.col("vt") == CAR)
    return lf.with_columns(pl.col("path").str.extract(r"(\d{8})\.parquet$").str.to_date("%Y%m%d").alias("day"))


def main():
    RESULTS.mkdir(exist_ok=True)
    codes = [c for c, *_ in CORRIDORS]

    # 1. 每條路線每天的小客車車數（沒有任何一台的天補 0）
    cor = (read_all("corridor", ["corridor", "vt"]).group_by("day", "corridor").len("n").collect())
    days = pl.DataFrame({"day": sorted(cor["day"].unique())})
    grid = days.join(pl.DataFrame({"corridor": codes}), how="cross")
    daily = (grid.join(cor, on=["day", "corridor"], how="left").with_columns(pl.col("n").fill_null(0))
             .sort("corridor", "day"))
    wide = daily.pivot(on="corridor", index="day", values="n").select("day", *codes)
    wide.write_csv(RESULTS / "corridor_daily.csv")

    # 全部門架每天的小客車總通過量（判斷是不是整天資料缺漏）
    vol = read_all("volume", ["g", "vt", "n"]).group_by("day", "g").agg(pl.col("n").sum()).collect()
    total = vol.group_by("day").agg(pl.col("n").sum().alias("all_gates")).sort("day")
    total = total.with_columns(
        pl.col("all_gates").rolling_median(29, center=True, min_samples=5).alias("all_med"))

    # 2. 可疑日期
    daily = daily.with_columns(
        pl.col("n").rolling_median(29, center=True, min_samples=5).over("corridor").alias("med"))
    sus = (daily.join(total, on="day")
           .filter((pl.col("n") == 0) | (pl.col("n") < 0.5 * pl.col("med")))
           .with_columns((pl.col("all_gates") < 0.7 * pl.col("all_med")).alias("network_low"))
           .sort("day", "corridor"))

    print(f"已處理 {days.height} 天（{days['day'].min()} ～ {days['day'].max()}）")
    print("\n每條路線每天小客車車數（全期）")
    with pl.Config(tbl_hide_dataframe_shape=True, tbl_hide_column_data_types=True, tbl_rows=50):
        print(daily.group_by("corridor").agg(
            pl.col("n").min().alias("最少"), pl.col("n").median().alias("中位數"),
            pl.col("n").max().alias("最多"), (pl.col("n") == 0).sum().alias("0 的天數"))
            .sort(pl.col("corridor").replace_strict(codes, list(range(len(codes))))))

    print(f"\n可疑（車數 0 或低於前後 14 天中位數一半）：{sus.height} 筆，"
          f"其中同一天全網車流也偏低（颱風、除夕等）{sus['network_low'].sum()} 筆")
    with pl.Config(tbl_hide_dataframe_shape=True, tbl_hide_column_data_types=True, tbl_rows=200):
        print(sus.select("day", "corridor", "n", "med", "all_gates", "network_low"))

    # 3. 路線門架那天是否消失，以及附近的新代碼候選
    gates = sorted({g for _, _, a, b in CORRIDORS for x in (a, b) for g in x.split("|")})
    groups = {}  # 同一檢查點的別名群組
    for _, _, a, b in CORRIDORS:
        for x in (a, b):
            for g in x.split("|"):
                groups[g] = x.split("|")
    seen_days = vol.group_by("g").agg(pl.col("day").n_unique().alias("days_seen"))
    vol_k = vol.join(seen_days, on="g").with_columns(
        pl.col("g").str.slice(0, 3).alias("hw"), pl.col("g").str.slice(7, 1).alias("dir"),
        pl.col("g").str.slice(3, 4).cast(pl.Int32, strict=False).alias("k"))
    present = vol.filter(pl.col("n") > 0).select("day", "g")
    # 一個檢查點的任何別名那天有車，就算在
    miss = []
    for g in gates:
        alias = groups[g]
        have = present.filter(pl.col("g").is_in(alias))["day"].unique()
        gone = days.filter(~pl.col("day").is_in(have.implode()))["day"]
        if len(gone) and g == alias[0]:
            miss.append((g, alias, gone))
    print(f"\n路線門架整天沒車（含別名）：{len(miss)} 個檢查點")
    for g, alias, gone in miss:
        hw, k, d = g[:3], int(g[3:7]), g[7]
        cand = (vol_k.filter(pl.col("day").is_in(gone.implode()), pl.col("hw") == hw, pl.col("dir") == d,
                             pl.col("k").is_between(k - 30, k + 30), ~pl.col("g").is_in(alias))
                .group_by("g", "days_seen").agg(pl.col("day").n_unique().alias("缺的那幾天出現"),
                                                pl.col("n").sum().alias("車數"))
                .sort("缺的那幾天出現", descending=True))
        rng = f"{gone.min()} ～ {gone.max()}"
        print(f"  {'|'.join(alias)}：{len(gone)} 天沒車（{rng}）")
        print(f"    日期：{[str(x) for x in gone.to_list()][:40]}")
        with pl.Config(tbl_hide_dataframe_shape=True, tbl_hide_column_data_types=True):
            print(cand)

    sus.write_csv(RESULTS / "corridor_suspicious.csv")


if __name__ == "__main__":
    main()
