"""Extension: gate shrunk toward the best single expert of the training fold.

  g'(x) = (1 - alpha) * onehot(best single model on T) + alpha * g(x)       alpha in {0, .25, .5, .75, 1}
The anchor (lowest training MAE on the usable rows of T) and alpha are fitted inside every training set, and alpha is
chosen together with feature set / lambda by the same inner LOHO.  alpha = 0 is "no mixing" (anchor alone).
Implemented as virtual caches on top of the s02 caches (no retraining needed).
"""
import json
import pickle
import sys

sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated")
import numpy as np

import gm_common as C
import gm_report as R

ALPHAS = [0.0, 0.25, 0.5, 0.75]           # alpha = 1 is the un-shrunk gate (the original cache)
E11 = R.Emin
anchor_idx = []
for T in R.TS:
    tr = R.scored & np.isin(R.hol, T)
    mae = np.abs(E11[tr] - R.tt[tr, None]).mean(0)
    anchor_idx.append(int(np.argmin(mae)))
print("anchor (best single model on each training set):", sorted({C.MODELS[i] for i in anchor_idx}))
anchor = np.stack([E11[:, i] for i in anchor_idx])                     # [22, n]

H = np.column_stack([(R.hol == h) & R.scored for h in C.HOLS]).astype(np.float64)
base_tags = [t for t in R.TAGS]
for t in base_tags:
    for a in ALPHAS:
        v = f"{t}+a{a:g}"
        Pv = ((1 - a) * anchor[:, None, :] + a * R.P[t].astype(np.float64)).astype(np.float32)
        R.P[v] = Pv
        R.META[v] = R.META[t]
        A = np.where(R.scored[None, None, :], np.abs(Pv.astype(np.float64) - R.tt[None, None, :]), 0.0)
        R.S[v] = A @ H

variants = []


def add(name, desc, cands):
    pred, chosen, final = R.nested(cands)
    s, ph, beat = R.describe(pred)
    variants.append({"name": name, "description": desc, "nested_mae": round(s["mae"], 4),
                     "nested_mae_day": round(s["mae_day"], 4), "nested_bias": round(s["bias"], 4),
                     "holidays_beating_m4": int(beat), "per_holiday": {h: round(ph[h], 4) for h in C.HOLS},
                     "chosen_per_outer_fold": {h: {"config": R.cfg_name(*c), "inner_mae": round(sc, 4)}
                                               for h, (c, sc) in chosen.items()},
                     "final_config": R.cfg_name(*final), "final_config_loho_mae": round(R.loho_score(*final), 4)})
    print(f"{name:26s} nested MAE {s['mae']:.3f}  day {s['mae_day']:.3f}  bias {s['bias']:+.3f}  beats M4 {beat}/6  "
          f"final={R.cfg_name(*final)} (LOHO {R.loho_score(*final):.3f})  "
          + " ".join(f"{h[2:]}={ph[h]:.3f}" for h in C.HOLS), flush=True)


for t in base_tags:
    cands = [(f"{t}+a{a:g}", ci) for a in ALPHAS for ci in range(len(R.CONFIGS))] + \
            [(t, ci) for ci in range(len(R.CONFIGS))]
    add(f"shrink_{t}", f"gate shrunk toward the training-fold best single model, alpha by inner LOHO ({t})", cands)
main = [t for t in base_tags if not t.startswith("cheap")]
add("shrink_auto", "shrunk gate; expert set/space/scale/features/lambda/alpha all by inner LOHO (all-11 & L1 sets)",
    [(f"{t}+a{a:g}", ci) for t in main for a in ALPHAS for ci in range(len(R.CONFIGS))] +
    [(t, ci) for t in main for ci in range(len(R.CONFIGS))])
json.dump(variants, open(f"{C.OUT}/variants_shrink.json", "w"), ensure_ascii=False, indent=1)
