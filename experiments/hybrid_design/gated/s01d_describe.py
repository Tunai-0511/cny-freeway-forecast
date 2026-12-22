"""Descriptive only (not used for any fitting/selection): per-model MAE by predicted congestion level / hour block / holiday."""
import sys
sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated")
import numpy as np
import gm_common as C
df, cost = C.load()
sc = df["scored"].to_numpy(); tt = df["tt"].to_numpy().astype(float); hour = df["hour"].to_numpy()
r = np.exp(df["yh_B1_lookup_norm"].to_numpy()); hol = df["hol_ref"].to_numpy()
rows = [("all", sc)] + [(n, sc & (r >= a) & (r < b)) for a, b, n in C.R_LEVELS] + \
       [(f"h{a:02d}-{b:02d}", sc & (hour >= a) & (hour <= b)) for a, b in C.HOUR_BLOCKS] + [(h, sc & (hol == h)) for h in C.HOLS] + \
       [("south", sc & (df["direction"].to_numpy() == "S")), ("north", sc & (df["direction"].to_numpy() == "N"))]
print(f"{'slice':10s} {'n':>5s} " + " ".join(f"{m[:9]:>9s}" for m in C.MODELS))
for name, m in rows:
    print(f"{name:10s} {m.sum():5d} " + " ".join(f"{np.abs(df[f'tt_{x}'].to_numpy()[m] - tt[m]).mean():9.3f}" for x in C.MODELS))
# oracle: best single model per row (upper bound on any gate)
E = np.column_stack([df[f"tt_{x}"].to_numpy() for x in C.MODELS])
print("oracle per-row best expert MAE", np.abs(E[sc] - tt[sc, None]).min(1).mean().round(3))
