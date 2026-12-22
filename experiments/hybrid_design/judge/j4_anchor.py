"""Which member has the lowest pooled training MAE on every training-holiday subset used by nested LOHO
(4- and 5-holiday sets), the final LOHO-6 (5-holiday sets) and the final fit (6)?  8-member pool (spec) and 9 (with M6)."""
import itertools
import numpy as np
import polars as pl

PRED = "/home/nutc/ds-final-v2/data/preds"
MEM = ["B1_lookup_naive", "B1_lookup", "B1_lookup_norm", "M1a_ols_main", "M1b_ridge", "M2_knn", "M3_kmeans", "M4_lgbm", "M6_moe"]
base = None
for m in MEM:
    p = pl.read_parquet(f"{PRED}/{m}.valid.parquet").sort("corridor", "t")
    if base is None:
        base = p.select("corridor", "t", "hol_ref", "usable", "tt")
    base = base.with_columns(p["tt_hat"].alias(m))
fit = (base["usable"] & base["tt"].is_not_null()).to_numpy()
tt = base["tt"].cast(pl.Float64).to_numpy(); hol = base["hol_ref"].to_numpy()
HOLS = ["2023中秋", "2023國慶", "2024元旦", "2024春節", "2024清明", "2024端午"]
for k in (3, 4, 5, 6):
    for T in itertools.combinations(HOLS, k):
        m = fit & np.isin(hol, T)
        maes = {c: float(np.abs(base[c].to_numpy()[m] - tt[m]).mean()) for c in MEM}
        r8 = sorted([c for c in MEM if c != "M6_moe"], key=maes.get)
        if r8[0] != "M4_lgbm" or k >= 5:
            print(k, T, "best8:", r8[0], round(maes[r8[0]], 3), "| M4", round(maes["M4_lgbm"], 3), "| 2nd", r8[1], round(maes[r8[1]], 3))
