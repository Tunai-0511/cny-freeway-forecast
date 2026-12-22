"""Uncertainty of the nested-MAE difference (variant - M4_lgbm): day-block bootstrap, stratified by holiday.

Block = one departure date (all corridors and hours of that date), resampled with replacement within each
holiday, 4000 replicates. Reads nested_preds.parquet written by s1_static_blends.py.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
import polars as pl  # noqa: E402

from sb_common import OUT_DIR  # noqa: E402

p = pl.read_parquet(OUT_DIR / "nested_preds.parquet").filter(pl.col("usable") & pl.col("tt").is_not_null())
res = json.load(open(OUT_DIR / "results.json"))["results"]
names = [n for n in res if n not in ("B0_weekday", "B1_lookup_naive", "B1_lookup", "M1a_ols_main", "M1b_ridge",
                                     "M2_knn", "M3_kmeans", "M4_lgbm")]
tt = p["tt"].to_numpy()
blocks = p.select((pl.col("hol_ref") + "|" + pl.col("date").cast(pl.Utf8)).alias("b"))["b"].to_numpy()
hol = p["hol_ref"].to_numpy()
ub, inv = np.unique(blocks, return_inverse=True)
nb = len(ub)
bh = np.array([b.split("|")[0] for b in ub])
cnt = np.bincount(inv, minlength=nb)
rng = np.random.default_rng(42)
B = 4000
# multinomial resampling weights per block, stratified by holiday
Wt = np.zeros((B, nb))
for h in np.unique(bh):
    idx = np.flatnonzero(bh == h)
    Wt[:, idx] = rng.multinomial(len(idx), np.full(len(idx), 1 / len(idx)), size=B)
err4 = np.abs(p["M4_lgbm"].to_numpy() - tt)
s4 = np.bincount(inv, weights=err4, minlength=nb)
den = Wt @ cnt
print(f"{nb} day-blocks, {len(tt)} rows, {B} replicates")
print(f"{'variant':<24s} {'dMAE':>8s} {'95% CI':>18s}  P(variant better)")
out = {}
for n in names:
    e = np.abs(p[n].to_numpy() - tt)
    sv = np.bincount(inv, weights=e, minlength=nb)
    dm = (Wt @ (sv - s4)) / den
    point = (sv.sum() - s4.sum()) / cnt.sum()
    lo, hi = np.quantile(dm, [0.025, 0.975])
    out[n] = {"d_mae": point, "ci95": [lo, hi], "p_better": float((dm < 0).mean())}
    print(f"{n:<24s} {point:+8.4f} [{lo:+7.4f}, {hi:+7.4f}]  {np.mean(dm < 0):.3f}")
json.dump(out, open(OUT_DIR / "bootstrap.json", "w"), indent=1)
