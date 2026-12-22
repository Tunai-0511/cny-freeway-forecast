"""Scorer check + per-model table on the 6 validation holidays.

python -I s0_check.py
"""
import sys

sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/stacking")
import numpy as np  # noqa: E402

import stackcommon as sc  # noqa: E402

D = sc.get_data()
df = D.df
print("rows", df.height, "scored rows", int(D.usable.sum()))
print("null y_hat per model:", {m: int(np.isnan(D.X[:, j]).sum()) for j, m in enumerate(sc.MODELS)})
print("null y_hat on scored rows:", {m: int(np.isnan(D.X[D.usable, j]).sum()) for j, m in enumerate(sc.MODELS)})

print("\n== reference scores (pooled, scored rows) ==")
for j, m in enumerate(sc.MODELS):
    s = D.score(D.X[:, j])
    print(f"{m:<16s} MAE {s['mae']:.3f}  mae_day {s['mae_day']:.3f}  bias {s['bias']:+.3f}  n {s['n']}  cost {D.cost[m]:.1f}s")
ens = D.X[:, [sc.MODELS.index(m) for m in ["M4_lgbm", "M6_moe", "B1_lookup_norm"]]].mean(axis=1)
s = D.score(ens)
print(f"{'ENS(recomputed)':<16s} MAE {s['mae']:.3f}  mae_day {s['mae_day']:.3f}  bias {s['bias']:+.3f}  n {s['n']}")

print("\n== per-holiday MAE ==")
print(f"{'model':<16s}" + "".join(f"{h:>10s}" for h in sc.HOLS))
for j, m in enumerate(sc.MODELS + ["ENS"]):
    yh = ens if m == "ENS" else D.X[:, j]
    print(f"{m:<16s}" + "".join(f"{D.score(yh, D.hol == h)['mae']:10.3f}" for h in sc.HOLS))
print(f"{'n scored':<16s}" + "".join(f"{D.score(D.X[:, 0], D.hol == h)['n']:10d}" for h in sc.HOLS))

print("\n== per-holiday bias (minutes) ==")
for j, m in enumerate(sc.MODELS):
    print(f"{m:<16s}" + "".join(f"{D.score(D.X[:, j], D.hol == h)['bias']:+10.3f}" for h in sc.HOLS))

u = D.usable
E = D.X[u] - D.y[u][:, None]
print("\n== correlation of log errors (scored rows) ==")
C = np.corrcoef(E.T)
short = [m.replace("B1_lookup", "B1").replace("_naive", "nv")[:8] for m in sc.MODELS]
print(" " * 16 + "".join(f"{s:>9s}" for s in short))
for j, m in enumerate(sc.MODELS):
    print(f"{m:<16s}" + "".join(f"{C[j, k]:9.2f}" for k in range(len(sc.MODELS))))

# oracle-ish diagnostic (in-sample, NOT a result): best fixed convex mix over all 6 holidays
print("\nmean |log err| per model:", {m: round(float(np.abs(E[:, j]).mean()), 4) for j, m in enumerate(sc.MODELS)})
