"""Collect every variant, build the fully nested 'AUTO' selectors, print the summary table.

AUTO_<fam>: for each outer holiday i, pick the (variant, hyperparameter) with the lowest inner-LOHO MAE among all
variants of that family (inner scores only use the 5 other holidays), then use that variant's outer prediction.
This is the honest number for "pick the best stacker inside the family", because the choice of variant is itself
made inside the nested loop.

python -I s9_summary.py
"""
import glob
import json
import pickle
import sys

sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/stacking")
import numpy as np  # noqa: E402

import stackcommon as sc  # noqa: E402
import stackfw as fw  # noqa: E402

D = sc.get_data()
hi = fw.hol_index(D)
rows_of = [np.where(hi == i)[0] for i in range(6)]
m4 = D.X[:, fw.IDX["M4_lgbm"]]
per_m4 = [D.score(m4, hi == i)["mae"] for i in range(6)]

R = {}
for f in sorted(glob.glob(f"{sc.OUT}/res/*.pkl")):
    with open(f, "rb") as fh:
        r = pickle.load(fh)
    R[r["name"]] = r


def family(name):
    if name.startswith("BC_"):
        return "bc"
    return name[0].lower()


def members_used(r):
    """base models the deployable (final, all-6) fit actually needs."""
    fs = r["final_summary"]
    name = r["name"]
    if name.startswith("D"):
        k = int(r["final_label"].split("k=")[-1])
        return ["M4_lgbm"] if k == 0 else list(sc.MODELS)
    if "effective_weights" in fs:
        return [m for m in sc.MODELS if m in fs["effective_weights"]]
    if "groups" in fs:
        used = set()
        for gname, gv in fs["groups"].items():
            used |= set(gv["w"].keys())
        return [m for m in sc.MODELS if m in used]
    if "w" in fs:
        return [m for m in sc.MODELS if m in fs["w"]]
    if "shift" in fs:
        return ["M4_lgbm"]
    used = set()
    for k, v in fs["coef"].items():
        if v == 0:
            continue
        for m in sc.MODELS:
            if k == m or k.startswith(m + "*") or k.startswith(m + "|"):
                used.add(m)
    if any(k.startswith("implied_main_weight") for k in fs):
        used.add("M4_lgbm")
    return [m for m in sc.MODELS if m in used]


def n_params(r):
    fs = r["final_summary"]
    name = r["name"]
    if name.startswith("D"):
        k = int(r["final_label"].split("k=")[-1])
        leaves = int(r["final_label"].split("leaves=")[1].split(",")[0])
        return k * leaves
    if "effective_weights" in fs:
        return len(fs["convex_mix"]) + 2          # convex weights + intercept + lam
    if "groups" in fs:
        return sum(len(g["w"]) + (1 if g["intercept"] != 0 else 0) for g in fs["groups"].values())
    if "w" in fs:
        return len(fs["w"])
    if "shift" in fs:
        return 1
    return sum(1 for v in fs["coef"].values() if v != 0) + 1


def cost(models):
    return sum(D.cost[m] for m in models)


rows = []
for name, r in R.items():
    used = members_used(r)
    rows.append({"name": name, "family": family(name), "nested_mae": r["score"]["mae"], "nested_mae_day": r["score"]["mae_day"],
                 "nested_bias": r["score"]["bias"], "beats": r["beats"], "per_h": r["per_h"], "n_params": n_params(r),
                 "used": used, "cost": cost(used), "final_label": r["final_label"], "final_loho6": r["final_loho6"]})


def auto(names, tag):
    """nested selection across variants: per outer fold pick argmin inner MAE over all (variant, g)."""
    pred = np.full(len(D.y), np.nan)
    picks = []
    for i in range(6):
        best = (np.inf, None, None)
        for nm in names:
            im = R[nm]["inner_mae"][:, i]
            g = int(np.argmin(im))
            if im[g] < best[0]:
                best = (float(im[g]), nm, g)
        _, nm, g = best
        pred[rows_of[i]] = R[nm]["outerP"][g, rows_of[i]]
        picks.append(f"{nm}[{R[nm]['labels'][g]}] inner {best[0]:.3f}")
    s = D.score(pred)
    per_h = [D.score(pred, hi == i)["mae"] for i in range(6)]
    beats = int(sum(a < b for a, b in zip(per_h, per_m4)))
    return {"name": tag, "family": "auto", "nested_mae": s["mae"], "nested_mae_day": s["mae_day"], "nested_bias": s["bias"],
            "beats": beats, "per_h": per_h, "picks": picks, "n_params": None, "used": None, "cost": None}


fams = sorted(set(r["family"] for r in rows))
autos = [auto([n for n in R if family(n) == f], f"AUTO_{f}") for f in fams]
autos.append(auto(list(R), "AUTO_all"))

print(f"M4_lgbm reference: MAE {D.score(m4)['mae']:.3f}  per-holiday " + " ".join(f"{v:.3f}" for v in per_m4))
print(f"\n{'variant':<38s}{'nestedMAE':>10s}{'day':>8s}{'bias':>8s}{'beat':>5s}{'npar':>6s}{'cost_s':>8s}  per-holiday ({', '.join(sc.HOLS)})")
for r in sorted(rows, key=lambda r: r["nested_mae"]):
    print(f"{r['name']:<38s}{r['nested_mae']:10.3f}{r['nested_mae_day']:8.3f}{r['nested_bias']:+8.3f}{r['beats']:5d}"
          f"{r['n_params']:6d}{r['cost']:8.1f}  " + " ".join(f"{v:.3f}" for v in r["per_h"]))
print()
for a in autos:
    print(f"{a['name']:<38s}{a['nested_mae']:10.3f}{a['nested_mae_day']:8.3f}{a['nested_bias']:+8.3f}{a['beats']:5d}"
          f"{'':6s}{'':8s}  " + " ".join(f"{v:.3f}" for v in a["per_h"]))
    for i, p in enumerate(a["picks"]):
        print(f"      outer {sc.HOLS[i]}: {p}")

with open(f"{sc.OUT}/summary.json", "w") as fh:
    json.dump({"rows": rows, "autos": autos, "per_m4": per_m4}, fh, ensure_ascii=False, indent=1, default=float)
