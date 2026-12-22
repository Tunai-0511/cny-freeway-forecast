"""Where does the nested gain over M4_lgbm come from, and is it distinguishable from noise?

usage: python -I v05_analysis.py <nested_pred.npy>
"""
import sys

import numpy as np
import polars as pl
from scipy import stats

PRED = "/home/nutc/ds-final-v2/data/preds"
HOLS = ["2023中秋", "2023國慶", "2024元旦", "2024春節", "2024清明", "2024端午"]
a = pl.read_parquet(f"{PRED}/M4_lgbm.valid.parquet").select("corridor", "t", "date", "hour", "hol_ref", "tt", "usable",
                                                             pl.col("tt_hat").alias("m4"))
b = pl.read_parquet(f"{PRED}/B1_lookup_norm.valid.parquet").select("corridor", "t", pl.col("y_hat").alias("lr"))
d = a.join(b, on=["corridor", "t"], validate="1:1").sort("corridor", "t")
d = d.with_columns(pl.Series("v", np.load(sys.argv[1])))
d = d.filter(pl.col("usable") & pl.col("tt").is_not_null())
assert d.height == 11076 and d["v"].is_nan().sum() == 0
d = d.with_columns((pl.col("v") - pl.col("tt")).abs().alias("ev"), (pl.col("m4") - pl.col("tt")).abs().alias("e4"),
                   pl.col("lr").exp().alias("r"))
d = d.with_columns((pl.col("ev") - pl.col("e4")).alias("dd"))
tot = float(d["dd"].sum())
print(f"pooled: variant {d['ev'].mean():.4f}  M4 {d['e4'].mean():.4f}  diff {d['dd'].mean():+.4f}  "
      f"(total abs-error change {tot:+.1f} min over {d.height} rows)")


def brk(name, expr):
    g = (d.with_columns(expr.alias("k")).group_by("k")
         .agg(pl.len().alias("n"), pl.col("ev").mean().alias("variant"), pl.col("e4").mean().alias("M4"),
              pl.col("dd").mean().alias("diff"), (pl.col("dd").sum() / tot).alias("share_of_gain")).sort("k"))
    print(f"\nby {name}:")
    print(g)


brk("day (6-21) vs night", pl.when(pl.col("hour").is_between(6, 21)).then(pl.lit("day 06-21")).otherwise(pl.lit("night")))
brk("hour block", (pl.col("hour") // 4 * 4).cast(pl.Int32))
brk("predicted congestion r = exp(y_hat B1_lookup_norm)",
    pl.when(pl.col("r") < 1.1).then(pl.lit("a r<1.1")).when(pl.col("r") < 1.3).then(pl.lit("b 1.1-1.3"))
    .when(pl.col("r") < 1.6).then(pl.lit("c 1.3-1.6")).otherwise(pl.lit("d >=1.6")))
brk("actual congestion tt/ff-free proxy: M4 error size", pl.when(pl.col("e4") < 5).then(pl.lit("a |e4|<5"))
    .when(pl.col("e4") < 20).then(pl.lit("b 5-20")).otherwise(pl.lit("c >=20")))

# holiday-level paired test (6 units)
ph = d.group_by("hol_ref").agg(pl.col("ev").mean(), pl.col("e4").mean()).sort("hol_ref")
ph = ph.with_columns((pl.col("ev") - pl.col("e4")).alias("diff"))
x = ph["diff"].to_numpy()
print("\nper-holiday diffs:", dict(zip(ph["hol_ref"].to_list(), np.round(x, 4))))
print(f"mean {x.mean():+.4f}  median {np.median(x):+.4f}  wins {(x < 0).sum()}/6  paired t p={stats.ttest_1samp(x, 0).pvalue:.3f}  "
      f"sign test p(two-sided)={stats.binomtest(int((x < 0).sum()), 6).pvalue:.3f}  "
      f"Wilcoxon p={stats.wilcoxon(x).pvalue:.3f}")
print(f"pooled diff without the best holiday for the variant (2024元旦): "
      f"{d.filter(pl.col('hol_ref') != '2024元旦')['dd'].mean():+.4f}")

# day-cluster bootstrap of the pooled diff (clusters = holiday x date; corridors and hours of a day move together)
d = d.with_columns(pl.concat_str([pl.col("hol_ref"), pl.col("date").cast(pl.Utf8)]).alias("cl"))
cl = d.group_by("cl").agg(pl.col("dd").sum().alias("s"), pl.len().alias("n"))
s, nn = cl["s"].to_numpy(), cl["n"].to_numpy()
rng = np.random.default_rng(0)
B = 20000
idx = rng.integers(0, len(s), size=(B, len(s)))
boot = s[idx].sum(1) / nn[idx].sum(1)
print(f"\nday-cluster bootstrap ({len(s)} holiday-days, {B} resamples): pooled diff {s.sum() / nn.sum():+.4f}, "
      f"95% CI [{np.quantile(boot, 0.025):+.4f}, {np.quantile(boot, 0.975):+.4f}], P(diff >= 0) = {(boot >= 0).mean():.3f}")
# holiday-cluster bootstrap (6 clusters)
hs = d.group_by("hol_ref").agg(pl.col("dd").sum().alias("s"), pl.len().alias("n"))
s6, n6 = hs["s"].to_numpy(), hs["n"].to_numpy()
idx = rng.integers(0, 6, size=(B, 6))
boot6 = s6[idx].sum(1) / n6[idx].sum(1)
print(f"holiday-cluster bootstrap (6 holidays): 95% CI [{np.quantile(boot6, 0.025):+.4f}, {np.quantile(boot6, 0.975):+.4f}], "
      f"P(diff >= 0) = {(boot6 >= 0).mean():.3f}")
