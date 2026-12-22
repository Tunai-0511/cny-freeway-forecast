"""Verifier check 6: uncertainty of the S4 - M4 pooled MAE difference.
(a) day-level cluster bootstrap (clusters = corridor x date, stratified by holiday) - optimistic, ignores
    holiday-level correlation; (b) holiday-level view is in v2 (t, sign-flip).
python -I v6_bootstrap.py"""
import pickle, sys
sys.dont_write_bytecode = True
import numpy as np, polars as pl
ref = pl.read_parquet("/home/nutc/ds-final-v2/data/preds/M4_lgbm.valid.parquet").sort("corridor", "t")
with open("/tmp/claude-1000/s/439792840054/scratchpad/hybrid/stacking/res/S4_l2_convex_shrunk_to_M4_cheap.pkl", "rb") as fh:
    r = pickle.load(fh)
tt, ff = ref["tt"].to_numpy().astype(float), ref["ff"].to_numpy().astype(float)
ok = ref["usable"].to_numpy() & ~np.isnan(tt)
e4 = np.abs(ff * np.exp(ref["y_hat"].to_numpy()) - tt)
es = np.abs(ff * np.exp(r["nested"]) - tt)
d = (es - e4)[ok]
df = ref.filter(pl.Series(ok)).select("hol_ref", "corridor", "date").with_columns(pl.Series("d", d))
cl = df.group_by("hol_ref", "corridor", "date").agg(pl.col("d").sum().alias("s"), pl.len().alias("n"))
print("pooled diff", d.mean(), "clusters", cl.height)
rng = np.random.default_rng(0)
B = 4000
groups = [g for _, g in cl.group_by("hol_ref")]
out = np.empty(B)
for b in range(B):
    S = N = 0.0
    for g in groups:
        idx = rng.integers(0, g.height, g.height)
        S += g["s"].to_numpy()[idx].sum(); N += g["n"].to_numpy()[idx].sum()
    out[b] = S / N
print(f"day-level cluster bootstrap 95% CI for pooled diff: [{np.quantile(out, .025):+.4f}, {np.quantile(out, .975):+.4f}];"
      f" P(diff >= 0) = {(out >= 0).mean():.3f}")
