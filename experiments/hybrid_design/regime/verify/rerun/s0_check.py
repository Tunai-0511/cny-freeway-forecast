"""Scorer check (M4_lgbm, ENS recomputed from members, B1_lookup_norm) + regime cell counts + LP timing."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np  # noqa: E402
import rb_lib as R  # noqa: E402

d = R.load()
print("rows", len(d["tt"]), "scored rows", int((d["usable"] & ~np.isnan(d["tt"])).sum()))
for m in ["M4_lgbm", "B1_lookup_norm"]:
    s = R.score(d["P"][:, R.MODELS.index(m)], d)
    print(f"{m:16s} MAE {s['mae']:.4f} day {s['mae_day']:.4f} bias {s['bias']:+.4f} n {s['n']}")
ens = d["ff"] * np.exp((d["yh"]["M4_lgbm"] + d["yh"]["M6_moe"] + d["yh"]["B1_lookup_norm"]) / 3)
s = R.score(ens, d)
print(f"{'ENS(recomputed)':16s} MAE {s['mae']:.4f} day {s['mae_day']:.4f} bias {s['bias']:+.4f} n {s['n']}")
for m in R.MODELS:
    s = R.score(d["P"][:, R.MODELS.index(m)], d)
    c = d["cost"][m]
    print(f"  {m:16s} MAE {s['mae']:.4f} day {s['mae_day']:.4f} bias {s['bias']:+.4f} cost {c[0] + c[1]:8.2f}s")

defs = R.regime_defs(d)
print("\nusable rows per regime cell, per holiday:")
for name, df in defs.items():
    print(name)
    for k in range(df["K"]):
        row = [int((d["fit"] & (df["codes"] == k) & (d["hol"] == h)).sum()) for h in R.HOLS]
        print(f"   {df['labels'][k]:24s} " + " ".join(f"{x:5d}" for x in row) + f"  total {sum(row)}")

t0 = time.perf_counter()
w = R.l1_blend(d["P"][d["fit"]], d["tt"][d["fit"]])
print(f"\nLP on all {int(d['fit'].sum())} rows: {time.perf_counter() - t0:.2f}s")
print({m: round(float(x), 4) for m, x in zip(R.MODELS, w) if x > 1e-6})
print("in-sample MAE of that blend (optimistic, all 6 holidays):", R.score(d["P"] @ w, d)["mae"])
