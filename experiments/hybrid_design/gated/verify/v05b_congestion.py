"""High-congestion breakdown of the nested variant vs M4_lgbm: by holiday at predicted r>=1.3, and by ACTUAL tt/ff."""
import sys
import numpy as np
import polars as pl
PRED = "/home/nutc/ds-final-v2/data/preds"
a = pl.read_parquet(f"{PRED}/M4_lgbm.valid.parquet").select("corridor", "t", "hour", "hol_ref", "tt", "ff", "usable",
                                                             pl.col("tt_hat").alias("m4"))
b = pl.read_parquet(f"{PRED}/B1_lookup_norm.valid.parquet").select("corridor", "t", pl.col("y_hat").alias("lr"))
d = a.join(b, on=["corridor", "t"], validate="1:1").sort("corridor", "t").with_columns(pl.Series("v", np.load(sys.argv[1])))
d = d.filter(pl.col("usable") & pl.col("tt").is_not_null())
d = d.with_columns((pl.col("v") - pl.col("tt")).abs().alias("ev"), (pl.col("m4") - pl.col("tt")).abs().alias("e4"),
                   pl.col("lr").exp().alias("r_pred"), (pl.col("tt") / pl.col("ff")).alias("r_true"))
agg = [pl.len().alias("n"), pl.col("ev").mean().round(3).alias("variant"), pl.col("e4").mean().round(3).alias("M4"),
       (pl.col("ev") - pl.col("e4")).mean().round(3).alias("diff")]
print("predicted r >= 1.3 (lookup predicts congestion), by holiday:")
print(d.filter(pl.col("r_pred") >= 1.3).group_by("hol_ref").agg(agg).sort("hol_ref"))
print("ACTUAL congestion tt/ff (analysis only):")
print(d.with_columns(pl.when(pl.col("r_true") < 1.1).then(pl.lit("a <1.1")).when(pl.col("r_true") < 1.3).then(pl.lit("b 1.1-1.3"))
      .when(pl.col("r_true") < 1.6).then(pl.lit("c 1.3-1.6")).otherwise(pl.lit("d >=1.6")).alias("k")).group_by("k").agg(agg).sort("k"))
print("daytime 06-21 by holiday:")
print(d.filter(pl.col("hour").is_between(6, 21)).group_by("hol_ref").agg(agg).sort("hol_ref"))
