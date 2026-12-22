"""Independent checks (does NOT import the other agent's gm_* modules).

1. row alignment across the 11 valid files via a polars JOIN on (corridor, t) (not positional)
2. scorer: M4_lgbm, ENS, B1_lookup_norm on usable & tt not null, minutes; per-holiday M4
3. context columns used by the gate: nulls / ranges on validation rows
4. NaN scan of the agent's cachem_cheap_* caches
"""
import os
import sys

import numpy as np
import polars as pl

ROOT = "/home/nutc/ds-final-v2"
PRED = f"{ROOT}/data/preds"
GATED = "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated"
MODELS = ["B0_weekday", "B1_lookup_naive", "B1_lookup", "B1_lookup_norm", "M1a_ols_main", "M1b_ridge",
          "M2_knn", "M3_kmeans", "M4_lgbm", "M5_lstm", "M6_moe"]
HOLS = ["2023中秋", "2023國慶", "2024元旦", "2024春節", "2024清明", "2024端午"]

# ---------------------------------------------------------------- 1. alignment by join
frames = {m: pl.read_parquet(f"{PRED}/{m}.valid.parquet") for m in MODELS}
ref = frames["M4_lgbm"]
print("M4 columns:", ref.columns, "rows", ref.height)
keycols = ["corridor", "t"]
cmp_cols = ["date", "hour", "hol_ref", "pos_key", "y", "tt", "ff", "usable"]
for m, f in frames.items():
    assert f.height == 11328, (m, f.height)
    assert f.select(keycols).is_unique().all(), m
    j = ref.select(keycols + cmp_cols).join(f.select(keycols + cmp_cols), on=keycols, how="full", suffix="_o",
                                            coalesce=True)
    assert j.height == 11328, (m, j.height)
    for c in cmp_cols:
        a, b = j[c], j[c + "_o"]
        same = (a == b) | (a.is_null() & b.is_null())
        assert same.fill_null(False).all(), (m, c, int((~same.fill_null(False)).sum()))
    # tt_hat == ff*exp(y_hat)
    d = (f["tt_hat"] - f["ff"] * f["y_hat"].exp()).abs().max()
    nn = f.filter(pl.col("usable") & pl.col("tt").is_not_null())["tt_hat"].null_count()
    nan = f.filter(pl.col("usable") & pl.col("tt").is_not_null())["tt_hat"].is_nan().sum()
    print(f"  {m:16s} join ok; max|tt_hat-ff*exp(y_hat)|={d:.2e}; null/NaN tt_hat on scored rows: {nn}/{nan}")

# ---------------------------------------------------------------- 2. scorer


def sc(p):
    q = p.filter(pl.col("usable") & pl.col("tt").is_not_null())
    e = q["tt_hat"] - q["tt"]
    day = q["hour"].is_between(6, 21)
    return dict(mae=round(float(e.abs().mean()), 4), mae_day=round(float(e.filter(day).abs().mean()), 4),
                bias=round(float(e.mean()), 4), n=q.height)


print("\nscored rows:", ref.filter(pl.col("usable") & pl.col("tt").is_not_null()).height)
for m in ("M4_lgbm", "B1_lookup_norm"):
    print(f"  {m:16s}", sc(frames[m]))
ens = (frames["M4_lgbm"].select(keycols + ["ff", "tt", "usable", "hour", pl.col("y_hat").alias("a")])
       .join(frames["M6_moe"].select(keycols + [pl.col("y_hat").alias("b")]), on=keycols)
       .join(frames["B1_lookup_norm"].select(keycols + [pl.col("y_hat").alias("c")]), on=keycols)
       .with_columns((pl.col("ff") * ((pl.col("a") + pl.col("b") + pl.col("c")) / 3).exp()).alias("tt_hat")))
print(f"  {'ENS':16s}", sc(ens))
m4ph = {h: sc(frames["M4_lgbm"].filter(pl.col("hol_ref") == h))["mae"] for h in HOLS}
print("  M4 per holiday:", m4ph)

# ---------------------------------------------------------------- 3. context columns used by the gate
mt = pl.read_parquet(f"{ROOT}/data/model_table.parquet",
                     columns=["corridor", "t", "direction", "route", "rel_start", "rel_end", "festival_offset", "cny",
                              "holiday_day", "hour"])
v = ref.select(keycols + ["hol_ref"]).join(mt, on=keycols, how="left")
print("\ncontext columns on validation rows: nulls")
print(v.null_count())
print(v.group_by("hol_ref").agg(pl.col("cny").mean(), pl.col("festival_offset").min().alias("fo_min"),
                                pl.col("festival_offset").max().alias("fo_max"), pl.col("rel_start").min(),
                                pl.col("rel_end").max(), pl.col("holiday_day").is_not_null().mean().alias("in_hol"))
      .sort("hol_ref"))
print("B1_lookup_norm y_hat nulls/NaN:", frames["B1_lookup_norm"]["y_hat"].null_count(),
      int(frames["B1_lookup_norm"]["y_hat"].is_nan().sum()))

# ---------------------------------------------------------------- 4. NaN scan of the agent's caches
for t in ("cheap_min_n", "cheap_min_s", "cheap_log_n", "cheap_log_s"):
    P = np.load(f"{GATED}/cachem_{t}.npy", mmap_mode="r")
    print(f"cache {t} shape {P.shape}  NaN count {int(np.isnan(P).sum())}  inf {int(np.isinf(P).sum())}  "
          f"min {float(np.nanmin(P)):.3f} max {float(np.nanmax(P)):.3f}")
