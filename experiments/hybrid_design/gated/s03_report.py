"""Nested LOHO selection + report for the gated mixture of experts (reads the caches written by s02_nested.py).

Nested protocol per outer holiday h:
  inner score(config) = pooled MAE over the 5 inner holidays h' != h of the model fitted on all \\ {h, h'}
  config*(h)          = argmin inner score         (feature set, lambda; for 'auto' also expert set, space, scale)
  outer prediction    = model fitted on all \\ {h} with config*(h), predicting h
Nested MAE = score of the 6 pooled outer predictions.  Final fit: config chosen by 6-fold LOHO, fitted on all 6.
"""
import json
import pickle
import sys

sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated")
import numpy as np

import gm_common as C
from gm_report import *  # noqa: F401,F403
from gm_report import (CONFIGS, M4PH, META, TAGS, TIDX, cfg_name, describe, df, loho_score, m4, n_params, nested)
STATIC = json.load(open(f"{C.OUT}/static_results.json"))
variants = []


def add_variant(name, desc, cands):
    pred, chosen, final = nested(cands)
    s, ph, beat = describe(pred)
    ti_all = TIDX[frozenset(C.HOLS)]
    v = {"name": name, "description": desc, "nested_mae": round(s["mae"], 4), "nested_mae_day": round(s["mae_day"], 4),
         "nested_bias": round(s["bias"], 4), "holidays_beating_m4": int(beat),
         "per_holiday": {h: round(ph[h], 4) for h in C.HOLS},
         "chosen_per_outer_fold": {h: {"config": cfg_name(*c), "inner_mae": round(sc, 4)} for h, (c, sc) in chosen.items()},
         "final_config": cfg_name(*final), "final_config_loho_mae": round(loho_score(*final), 4),
         "n_params": n_params(final[0], final[1], ti_all), "_pred": pred, "_chosen": chosen, "_final": final}
    variants.append(v)
    print(f"{name:28s} nested MAE {s['mae']:.3f}  day {s['mae_day']:.3f}  bias {s['bias']:+.3f}  beats M4 {beat}/6  "
          f"final={cfg_name(*final)} (LOHO {loho_score(*final):.3f})", flush=True)
    return v


print("reference: M4_lgbm", {k: round(v, 3) for k, v in C.score(df, m4).items()}, " per holiday",
      {h: round(x, 3) for h, x in M4PH.items()})
for k in ("LP_convex", "LP_nonneg", "M4_scale"):
    r = STATIC["res"][k]
    print(f"{k:28s} LOHO MAE {r['score']['mae']:.3f}  day {r['score']['mae_day']:.3f}  bias {r['score']['bias']:+.3f}  "
          f"beats M4 {r['beats_m4']}/6")
print()
for t in TAGS:
    e, sp, sc = t.split("_")
    base = (f"experts={dict(all='all 11', l1='L1-blend-selected', cheap='9 cheap (no M5_lstm/M6_moe)')[e]}, "
            f"{'minutes' if sp == 'min' else 'log'} space, {'with' if sc == 's' else 'no'} scale")
    add_variant(f"static_{t}", f"bias-only gate (= static softmax blend), {base}", [(t, 0)])
    add_variant(f"gate_{t}", f"softmax gate, feature set & lambda chosen by inner LOHO (static allowed), {base}",
                [(t, ci) for ci in range(len(CONFIGS))])
    add_variant(f"gateonly_{t}", f"softmax gate with context features only (static excluded), {base}",
                [(t, ci) for ci in range(1, len(CONFIGS))])
add_variant("auto", "everything (expert set all-11 or L1-selected, space, scale, feature set, lambda) chosen by inner LOHO",
            [(t, ci) for t in TAGS if not t.startswith("cheap") for ci in range(len(CONFIGS))])
if any(t.startswith("cheap") for t in TAGS):
    add_variant("auto_cheap", "extension: as auto but only the 9 cheap experts (no M5_lstm, no M6_moe)",
                [(t, ci) for t in TAGS if t.startswith("cheap") for ci in range(len(CONFIGS))])
    add_variant("auto_with_cheap", "extension: as auto, candidate expert sets all-11, L1-selected and cheap-9",
                [(t, ci) for t in TAGS for ci in range(len(CONFIGS))])

# fixed-config LOHO table (not nested; for insight only)
print("\nfixed-config LOHO MAE (NOT nested; insight only) - best lambda per feature set:")
for t in TAGS:
    row = []
    for fs in META[t]["FS"]:
        cis = [ci for ci, (f, _) in enumerate(CONFIGS) if f == fs]
        best = min(cis, key=lambda ci: loho_score(t, ci))
        row.append(f"{fs}={loho_score(t, best):.3f}" + ("" if CONFIGS[best][1] is None else f"@{CONFIGS[best][1]:g}"))
    print(f"  {t:10s} " + "  ".join(row))

json.dump([{k: v for k, v in x.items() if not k.startswith("_")} for x in variants],
          open(f"{C.OUT}/variants.json", "w"), ensure_ascii=False, indent=1)
pickle.dump({"variants": variants}, open(f"{C.OUT}/variants.pkl", "wb"))

# best fixed configuration chosen WITH HINDSIGHT on the 6 outer folds (optimistic upper bound, not a valid estimate)
allc = [(t, ci) for t in TAGS for ci in range(len(CONFIGS))]
bt_, bc_ = min(allc, key=lambda c: loho_score(*c))
print(f"\nhindsight-best fixed config over {len(allc)} configs: {cfg_name(bt_, bc_)}  LOHO MAE {loho_score(bt_, bc_):.4f}  "
      f"(M4_lgbm {C.score(df, m4)['mae']:.4f}); configs with LOHO MAE < M4: "
      f"{sum(loho_score(*c) < C.score(df, m4)['mae'] for c in allc)}")
