"""Compact summary from results.json (+ bootstrap.json if present): ranking, best variant details, cost."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

from sb_common import OUT_DIR  # noqa: E402

R = json.load(open(OUT_DIR / "results.json"))
res, fin, models, hols, cost = R["results"], R["final"], R["models"], R["holidays"], R["cost"]
m4 = R["m4"]
bs = json.load(open(OUT_DIR / "bootstrap.json")) if (OUT_DIR / "bootstrap.json").exists() else {}
fam = [n for n in fin if n not in ("M4_lgbm+c",)]
print(f"M4_lgbm: MAE {m4['mae']:.4f} day {m4['mae_day']:.4f} bias {m4['bias']:+.3f}; per-holiday "
      + " ".join(f"{h}={x:.3f}" for h, x in zip(hols, m4["per_holiday"])))
print("\nfamily ranked by nested MAE:")
for n in sorted(fam, key=lambda n: res[n]["mae"]):
    r = res[n]
    b = bs.get(n)
    btxt = f"  dMAE CI95 [{b['ci95'][0]:+.3f},{b['ci95'][1]:+.3f}] P(better) {b['p_better']:.3f}" if b else ""
    print(f"  {n:<22s} {r['mae']:.4f} (day {r['mae_day']:.4f}, bias {r['bias']:+.3f}, beats M4 {r['beats_m4']}/6, "
          f"n_params {r['n_params']}){btxt}")
best = min((n for n in fam if n != "sel_all"), key=lambda n: res[n]["mae"])
print(f"\nbest family variant by nested MAE: {best}")
r = res[best]
print("per-holiday nested MAE vs M4:")
for h, a, b in zip(hols, r["per_holiday"], m4["per_holiday"]):
    print(f"  {h}: {best} {a:.3f}  M4 {b:.3f}  diff {a - b:+.3f}")
print("hyper-parameter per outer fold:", [f["hp"] for f in r["folds"]])
W = np.array([f["weights"] for f in r["folds"]])
print("weights per outer fold (rows = models with any weight; columns = held-out holiday):")
for j, m in enumerate(models):
    if W[:, j].max() > 0:
        print(f"  {m:<16s} " + " ".join(f"{x:.3f}" for x in W[:, j]) + f"  range {W[:, j].min():.3f}-{W[:, j].max():.3f}")
f = fin[best]
print(f"final fit on all 6: hp={f['hp']} extra={f['extra']} in-sample MAE {f['insample_mae']:.4f}")
print("  weights: " + ", ".join(f"{m}={x:.3f}" for m, x in f["weights"].items() if x > 0))
print(f"  members {f['members']} cost fit+pred (sum over the 6 validation folds) {f['cost_sec']:.1f}s: "
      + ", ".join(f"{m} {cost[m]:.1f}s" for m in f["members"]))
print("\nfinal fits on all 6 holidays for the main variants:")
for n in fam:
    f = fin[n]
    wt = "" if f["weights"] is None else ", ".join(f"{m}={x:.3f}" for m, x in f["weights"].items() if x > 0)
    print(f"  {n:<22s} hp={f['hp']} {({k: (round(v, 4) if isinstance(v, float) else v) for k, v in f['extra'].items()})} "
          f"cost {f['cost_sec']:.1f}s | {wt}")
