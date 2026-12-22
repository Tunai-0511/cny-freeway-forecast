"""Optimizer calibration on TRAINING loss only (no held-out score is looked at).

1. exact LP L1 convex blend vs the Adam bias-only softmax gate (same objective, minutes space)
2. training objective of a context gate vs number of Adam steps / lr
Training set here = the 5 holidays other than 2024端午 (any training set would do).
"""
import sys
import time

sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated")
import numpy as np

import gm_common as C
import gm_fit as G

df, cost = C.load()
hol = df["hol_ref"].to_numpy()
sc = df["scored"].to_numpy()
tr = sc & (hol != "2024端午")
tt = df["tt"].to_numpy().astype(np.float64)
ff = df["ff"].to_numpy().astype(np.float64)
Emin = np.column_stack([df[f"tt_{m}"].to_numpy() for m in C.MODELS])
Elog = np.column_stack([df[f"yh_{m}"].to_numpy() for m in C.MODELS])

t0 = time.perf_counter()
w, fun = G.l1_convex_blend_sparse(Emin[tr], tt[tr])
print(f"LP convex blend: train MAE {fun:.4f}  ({time.perf_counter() - t0:.1f}s)")
print("  weights", {m: round(x, 3) for m, x in zip(C.MODELS, w) if x > 1e-4})
w2, fun2 = G.l1_convex_blend_sparse(Emin[tr], tt[tr], sum_to_one=False)
print(f"LP nonneg (free scale) blend: train MAE {fun2:.4f}  sum w {w2.sum():.4f}")
print("  weights", {m: round(x, 3) for m, x in zip(C.MODELS, w2) if x > 1e-4})

X0 = np.zeros((tr.sum(), 0))
for steps, lr in [(300, 0.05), (600, 0.05), (600, 0.1), (1000, 0.1)]:
    t0 = time.perf_counter()
    p = G.train_gate(Emin[tr], ff[tr], tt[tr], X0, [0.0], [0, 1, 2], space="min", steps=steps, lr=lr)
    print(f"bias-only gate min steps={steps} lr={lr}: train MAE per seed {np.round(p['fit_mae'], 4)}  ({time.perf_counter() - t0:.1f}s)")

groups = C.feature_groups(df)
Xraw, names = C.build_X(groups, ["r", "h", "dir"])
Xs, keep = C.standardize(Xraw, tr)
lams = [0.0, 1e-3, 1e-2, 1e-1, 1.0]
for space in ("min", "log"):
    E = Emin if space == "min" else Elog
    for steps, lr in [(300, 0.05), (600, 0.05), (1000, 0.05), (600, 0.1), (1500, 0.05)]:
        t0 = time.perf_counter()
        p = G.train_gate(E[tr], ff[tr], tt[tr], Xs[tr], lams, [0, 1, 2], space=space, scale=True, steps=steps, lr=lr)
        fm = p["fit_mae"].reshape(len(lams), 3)
        obj = fm + np.array(lams)[:, None] * (p["W"] ** 2).sum((1, 2)).reshape(len(lams), 3)
        print(f"gate r+h+dir {space} scale steps={steps} lr={lr}: objective per lambda (mean of 3 seeds) "
              f"{np.round(obj.mean(1), 4)}  seed spread {np.round(obj.max(1) - obj.min(1), 4)}  ({time.perf_counter() - t0:.1f}s)")
