"""Descriptive only (not used for any selection): how the in-sample best median convex mix changes per holiday.
python -I s0b_heterogeneity.py"""
import sys
sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/stacking")
import numpy as np
import stackcommon as sc, stackfw as fw
D = sc.get_data()
hi = fw.hol_index(D)
print("per-holiday in-sample convex LAD weights (tt-weighted, log space, intercept) -- each fitted on that holiday ALONE")
for i, h in enumerate(sc.HOLS):
    tr = D.usable & (hi == i)
    beta, b0 = fw.lad_lp(D.X[tr], D.y[tr], D.tt[tr] / D.tt[tr].mean(), nonneg=True, sum1=True, intercept=True)
    yh = D.X[hi == i] @ beta + b0
    s = D.score(yh, None) if False else None
    full = np.full(len(D.y), np.nan); full[hi == i] = yh
    print(f"{h}: in-sample MAE {D.score(full, hi == i)['mae']:.3f} (M4 {D.score(D.X[:, fw.IDX['M4_lgbm']], hi == i)['mae']:.3f})  "
          f"b={b0:+.4f}  " + ", ".join(f"{m}={w:.2f}" for m, w in zip(sc.MODELS, beta) if w > 0.005))
