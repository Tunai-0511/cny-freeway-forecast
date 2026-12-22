"""Positive control for v04: the same garbling of 2024元旦 MUST change a gate whose training set includes 2024元旦."""
import sys
sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated")
import numpy as np, polars as pl
import gm_common as C, gm_fit as G
df, _ = C.load()
H = "2024元旦"; m = (df["hol_ref"] == H).to_numpy(); rng = np.random.default_rng(2024 + 2)
tt = df["tt"].to_numpy().astype(np.float64).copy(); tt[m] = rng.uniform(15, 400, m.sum())
us = df["usable"].to_numpy().copy(); us[m] = rng.random(m.sum()) < 0.5
dp = df.with_columns(pl.Series("tt", tt, nan_to_null=True), pl.Series("usable", us))
dp = dp.with_columns((pl.col("usable") & pl.col("tt").is_not_null()).alias("scored"))
S = np.array([i for i, x in enumerate(C.MODELS) if x not in ("M5_lstm", "M6_moe")])
out = {}
for name, d in (("clean", df), ("garbled", dp)):
    sc = d["scored"].to_numpy(); T = d["tt"].to_numpy().astype(np.float64); ff = d["ff"].to_numpy().astype(np.float64)
    E = np.column_stack([d[f"yh_{x}"].to_numpy() for x in C.MODELS])[:, S]
    for label, hols in (("T=all6 (includes 2024元旦)", C.HOLS), ("T=all-2024元旦", [h for h in C.HOLS if h != H])):
        tr = sc & np.isin(d["hol_ref"].to_numpy(), hols)
        X, _ = C.build_X(C.feature_groups(d), ["r"]); Xs, _ = C.standardize(X, tr)
        p = G.train_gate(E[tr], ff[tr], T[tr], Xs[tr], [1e-4], [0, 1, 2], space="log", scale=True, steps=600, lr=0.1)
        out[(name, label)] = G.seed_average(p, E, ff, Xs)[0]
for label in ("T=all6 (includes 2024元旦)", "T=all-2024元旦"):
    print(f"{label}: max |garbled - clean| = {np.abs(out[('garbled', label)] - out[('clean', label)]).max():.3e} min")
