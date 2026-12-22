"""Final-fit summary / stability / 2024春節 / cost for the M4-anchored shrunk gate (s05b), default = shrinkO_auto.

usage: python -I s04b_final_shrink.py [tag ...]      (no tag -> all-11 and L1 combos = shrinkO_auto)
Effective weight of model m (minutes space):  w_m(x) = (1-alpha)*1[m=anchor] + alpha*s*g_m(x)
(log-space gates: the gated part is ff*exp(sum g_m y_m + a); its g_m are reported as the share, an approximation)
"""
import json
import sys

sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated")
import numpy as np

import gm_common as C
import gm_report as R
import s05b_shrink_outer as B

tags = sys.argv[1:] or [t for t in R.TAGS if not t.startswith("cheap")]
name = "shrinkO_" + (("auto_cheap" if all(t.startswith("cheap") for t in tags) else "auto") if len(tags) > 1 else tags[0])
pred, chosen = B.select(tags)
s, ph, beat = R.describe(pred)
print(f"{name}: nested MAE {s['mae']:.4f}  day {s['mae_day']:.4f}  bias {s['bias']:+.4f}  beats M4 {beat}/6")
for h in C.HOLS:
    print(f"  {h}: {ph[h]:.3f}  vs M4 {R.M4PH[h]:.3f}  diff {ph[h] - R.M4PH[h]:+.3f}")


def effective(t, ti, ci, al, a):
    w, scale, names, p = R.eff_gate(t, ti, ci)
    W = R.full_weights(w, names)                             # gate weights over 11 models (rows sum to 1)
    if p["space"] == "min":
        Weff = al * scale[:, None] * W
        Weff[:, a] += 1 - al
        tot = Weff.sum(1)
        Weff = Weff / tot[:, None]
    else:
        Weff = al * W
        Weff[:, a] += 1 - al
        tot = (1 - al) + al * scale
    return Weff, tot, names, p


out = {"variant": name, "nested_mae": s["mae"], "per_holiday": ph}
loho, t, ci, al = B.final_config(tags)
a = B.best_single(C.HOLS)
ti_all = R.TIDX[frozenset(C.HOLS)]
Weff, tot, names, p = effective(t, ti_all, ci, al, a)
print(f"\nFINAL FIT (all 6): anchor {C.MODELS[a]}, alpha {al:g}, gate {R.cfg_name(t, ci)} (6-fold LOHO MAE {loho:.4f}, "
      f"hindsight-optimistic)\n  gate experts {names}; gate features {p['names']}; space {p['space']}; "
      f"overall scale factor mean {tot.mean():.4f}")
summ = R.summarize_gate(Weff)
print("  effective weight overall:", summ["overall"])
for blk in ("by_r_level", "by_hour_block", "by_direction"):
    print(f"  {blk}:")
    for k, v in summ[blk].items():
        print(f"    {k:22s} {v}")
cny = R.hol == "2024春節"
print("  on 2024春節 rows:", R.summarize_gate(Weff, cny)["overall"])
print("  on other rows   :", R.summarize_gate(Weff, ~cny)["overall"])
need = set(names) | {C.MODELS[a]}
fs = R.CONFIGS[ci][0]
if fs != "static" and any(k in ("r", "rb") for k in R.META[t]["FS"][fs]):
    need |= {"B1_lookup_norm"}
print(f"\nCOST: models {sorted(need)} -> fit+pred {sum(R.cost[m] for m in need):.2f}s ; "
      f"gate batch fit on all 6 ({len(p['lambdas'])} lambdas x 3 seeds) {R.META[t]['fit_sec'][(ti_all, fs)]:.1f}s")
out["final"] = {"anchor": C.MODELS[a], "alpha": al, "gate": R.cfg_name(t, ci), "loho": loho, "experts": names,
                "features": p["names"], "space": p["space"], "summary": summ,
                "cost_models": sorted(need), "cost_sec": sum(R.cost[m] for m in need)}

print("\nSTABILITY (per outer fold: choice and fold-average effective weight over all rows)")
F = []
for h in C.HOLS:
    sc_, tc, cc, alc, ac = chosen[h]
    We, tt_, nm, pc = effective(tc, R.t_minus(h), cc, alc, ac)
    F.append(We.mean(0))
    print(f"  outer {h}: anchor {C.MODELS[ac]} alpha {alc:g} gate {R.cfg_name(tc, cc)} inner {sc_:.4f}")
    print("     " + " ".join(f"{m[:10]}={x:.3f}" for m, x in zip(C.MODELS, We.mean(0)) if x > 0.005))
F = np.array(F)
stab = {}
for j, m in enumerate(C.MODELS):
    if F[:, j].max() > 0.005:
        stab[m] = [round(float(F[:, j].mean()), 3), round(float(F[:, j].std()), 3), round(float(F[:, j].min()), 3),
                   round(float(F[:, j].max()), 3)]
        print(f"    {m:16s} mean {F[:, j].mean():.3f} sd {F[:, j].std():.3f} range [{F[:, j].min():.3f}, {F[:, j].max():.3f}]")
out["stability"] = stab

h = "2024春節"
sc_, tc, cc, alc, ac = chosen[h]
We, _, nm, pc = effective(tc, R.t_minus(h), cc, alc, ac)
m = cny
print(f"\n2024春節 HELD OUT: anchor {C.MODELS[ac]} alpha {alc:g} gate {R.cfg_name(tc, cc)}; gate features {pc['names']}")
print("  effective weights on 2024春節 rows:", R.summarize_gate(We, m)["overall"])
for k, v in R.summarize_gate(We, m)["by_r_level"].items():
    print(f"    {k:10s} {v}")
for lo, hi_, nm_ in C.R_LEVELS:
    mm = m & R.scored & (R.r_pred >= lo) & (R.r_pred < hi_)
    print(f"    MAE {nm_:8s} n={mm.sum():4d}  shrunk gate {np.abs(pred[mm] - R.tt[mm]).mean():7.3f}  "
          f"M4 {np.abs(R.m4[mm] - R.tt[mm]).mean():7.3f}")
print(f"  MAE on 2024春節: {ph[h]:.3f} vs M4 {R.M4PH[h]:.3f}")
json.dump(out, open(f"{C.OUT}/final_{name}.json", "w"), ensure_ascii=False, indent=1, default=float)
