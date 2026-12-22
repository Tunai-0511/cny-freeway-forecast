"""Final-fit summary, fold stability, 2024春節 behaviour and cost for one variant (default: best nested gate variant).

usage: python -I s04_final.py [variant_name]
"""
import json
import pickle
import sys

sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated")
import numpy as np

import gm_common as C
from gm_report import (CONFIGS, META, TIDX, TS, cfg_name, cost, df, eff_gate, full_weights, groups, hol, m4, n_params,
                       r_pred, scored, summarize_gate, t_minus, tt)

V = {v["name"]: v for v in pickle.load(open(f"{C.OUT}/variants.pkl", "rb"))["variants"]}
name = sys.argv[1] if len(sys.argv) > 1 else min((v for v in V.values() if v["name"].startswith("gate")),
                                                  key=lambda v: v["nested_mae"])["name"]
v = V[name]
print(f"variant {name}: nested MAE {v['nested_mae']}  day {v['nested_mae_day']}  bias {v['nested_bias']}  "
      f"beats M4 {v['holidays_beating_m4']}/6")
print("per holiday (nested vs M4_lgbm):")
m4ph = C.per_holiday(df, m4)
for h in C.HOLS:
    print(f"  {h}: {v['per_holiday'][h]:.3f}  vs M4 {m4ph[h]:.3f}  diff {v['per_holiday'][h] - m4ph[h]:+.3f}")
out = {"variant": name}

# ------------------------------------------------------------------ final fit on all 6 holidays
t, ci = v["_final"]
ti_all = TIDX[frozenset(C.HOLS)]
w, scale, names, p = eff_gate(t, ti_all, ci)
W11 = full_weights(w, names)
fs, lam = CONFIGS[ci]
print(f"\nFINAL FIT (all 6 holidays): config {cfg_name(t, ci)}  (6-fold LOHO MAE of this config {v['final_config_loho_mae']})")
print(f"  experts S = {names}")
print(f"  gate features kept = {p['names']}  n_params = {n_params(t, ci, ti_all)}")
print(f"  scale: mean {scale.mean():.4f} (min {scale.min():.4f}, max {scale.max():.4f})")
summ = summarize_gate(W11)
out["final"] = {"config": cfg_name(t, ci), "experts": names, "features": p["names"], "scale_mean": float(scale.mean()),
                "gate_summary": summ}
for k in ("overall",):
    print(f"  {k}: {summ[k]}")
for blk in ("by_r_level", "by_hour_block", "by_direction"):
    print(f"  {blk}:")
    for kk, vv in summ[blk].items():
        print(f"    {kk:22s} {vv}")
# gate parameters (seed-averaged logit weights, standardized features) for the slide
li = 0 if lam is None else p["lambdas"].index(lam)
ns = len(p["seeds"])
Wm = p["W"][li * ns:(li + 1) * ns].mean(0)
bm = p["b"][li * ns:(li + 1) * ns].mean(0)
print("  seed-mean bias b (logits):", {m: round(float(x), 3) for m, x in zip(names, bm)})
if Wm.shape[0]:
    for j, fn in enumerate(p["names"]):
        print(f"  W[{fn:12s}]", {m: round(float(x), 3) for m, x in zip(names, Wm[j])})
cny = hol == "2024春節"
print("  final-fit gate on 2024春節 rows:", summarize_gate(W11, cny)["overall"])
print("  final-fit gate on other rows   :", summarize_gate(W11, ~cny)["overall"])
out["final"]["gate_on_2024cny_rows"] = summarize_gate(W11, cny)["overall"]
out["final"]["gate_on_other_rows"] = summarize_gate(W11, ~cny)["overall"]

# ------------------------------------------------------------------ cost
need = set(names) | ({"B1_lookup_norm"} if fs != "static" and any(k in ("r", "rb") for k in META[t]["FS"][fs]) else set())
base_cost = sum(cost[m] for m in need)
gate_sec = META[t]["fit_sec"][(ti_all, fs)]
print(f"\nCOST: base models needed {sorted(need)} -> fit+pred {base_cost:.2f}s ; "
      f"gate training batch on all 6 holidays ({len(p['lambdas'])} lambdas x {ns} seeds in parallel) {gate_sec:.1f}s")
out["cost"] = {"models": sorted(need), "base_sec": base_cost, "gate_batch_sec": gate_sec}

# ------------------------------------------------------------------ stability across the 6 outer folds
print("\nSTABILITY: config chosen by inner LOHO in each outer fold, and its average gate weight (all 11,328 rows)")
rows = {}
for h in C.HOLS:
    (tc, cc), sc_in = v["_chosen"][h]
    wf, sf, nf, pf = eff_gate(tc, t_minus(h), cc)
    Wf = full_weights(wf, nf)
    avg = Wf.mean(0)
    avg_h = Wf[hol == h].mean(0)
    rows[h] = avg
    print(f"  outer {h}: {cfg_name(tc, cc):34s} inner MAE {sc_in:.3f}  scale {sf.mean():.4f}  experts {len(nf)}")
    print("     avg gate (all rows)     " + " ".join(f"{m[:8]}={a:.3f}" for m, a in zip(C.MODELS, avg) if a > 0.005))
    print("     avg gate (held-out rows)" + " ".join(f"{m[:8]}={a:.3f}" for m, a in zip(C.MODELS, avg_h) if a > 0.005))
R = np.array([rows[h] for h in C.HOLS])
print("  per-model mean / std / min / max of the fold-average gate weight:")
stab = {}
for j, m in enumerate(C.MODELS):
    if R[:, j].max() > 0.005:
        stab[m] = {"mean": float(R[:, j].mean()), "std": float(R[:, j].std()), "min": float(R[:, j].min()),
                   "max": float(R[:, j].max())}
        print(f"    {m:16s} {R[:, j].mean():.3f} +- {R[:, j].std():.3f}  [{R[:, j].min():.3f}, {R[:, j].max():.3f}]")
out["stability"] = {"chosen": {h: cfg_name(*v["_chosen"][h][0]) for h in C.HOLS}, "fold_avg_gate": stab}

# ------------------------------------------------------------------ 2024春節 held out
h = "2024春節"
(tc, cc), _ = v["_chosen"][h]
wf, sf, nf, pf = eff_gate(tc, t_minus(h), cc)
Wf = full_weights(wf, nf)
m = hol == h
print(f"\n2024春節 HELD OUT: config {cfg_name(tc, cc)}; features kept in this fold {pf['names']}")
fsx = CONFIGS[cc][0]
if fsx != "static" and "pos" in META[tc]["FS"][fsx]:
    Xraw, nm = C.build_X(groups, META[tc]["FS"][fsx])
    tr = scored & np.isin(hol, TS[t_minus(h)])
    lo, hi_ = Xraw[tr].min(0), Xraw[tr].max(0)
    clipped = ((Xraw[m] < lo) | (Xraw[m] > hi_)).mean(0)
    print("  share of 2024春節 rows clipped to the training range:", {a: round(float(b), 3) for a, b in zip(nm, clipped) if b > 0})
print("  gate on 2024春節 rows (outer model, trained without any Lunar New Year):", summarize_gate(Wf, m)["overall"])
print("  gate on 2024春節 rows by predicted congestion level:")
for kk, vv in summarize_gate(Wf, m)["by_r_level"].items():
    print(f"    {kk:10s} {vv}")
print("  same outer model on the other 5 holidays' rows:", summarize_gate(Wf, ~m)["overall"])
sc_m = m & scored
static_pred = np.load(f"{C.OUT}/static_preds.npy")[0]
print(f"  MAE on 2024春節: nested gate {v['per_holiday'][h]:.3f} | M4_lgbm {m4ph[h]:.3f} | "
      f"LP convex static blend {np.abs(static_pred[sc_m] - tt[sc_m]).mean():.3f}")
for a, b, nm_ in C.R_LEVELS:
    mm = sc_m & (r_pred >= a) & (r_pred < b)
    if mm.sum():
        print(f"    {nm_:8s} n={mm.sum():4d}  gate {np.abs(v['_pred'][mm] - tt[mm]).mean():7.3f}  "
              f"M4 {np.abs(m4[mm] - tt[mm]).mean():7.3f}")
out["cny_holdout"] = {"config": cfg_name(tc, cc), "features": pf["names"], "gate_on_cny_rows": summarize_gate(Wf, m),
                      "mae_gate": v["per_holiday"][h], "mae_m4": m4ph[h]}
json.dump(out, open(f"{C.OUT}/final_{name}.json", "w"), ensure_ascii=False, indent=1)
