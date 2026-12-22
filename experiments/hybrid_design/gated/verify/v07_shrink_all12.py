"""Reference: the agent's own shrinkO selection, but letting inner LOHO choose among ALL 12 expert-set/space/scale tags
(all-11, L1-selected, cheap-9) instead of restricting to the cheap set after the fact."""
import os, sys
GATED = "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated"
os.environ["CACHE_PREFIX"] = "cachem"
sys.path.insert(0, GATED)
import numpy as np
import gm_common as C
C.OUT = GATED
import gm_report as R
import s05b_shrink_outer as B
print("tags:", R.TAGS)
pred, ch = B.select(R.TAGS)
s, ph, beat = R.describe(pred)
print(f"shrinkO over all 12 tags: nested MAE {s['mae']:.4f} n {s['n']}  day {s['mae_day']:.4f}  beats M4 {beat}/6  "
      + " ".join(f"{h}={ph[h]:.3f}" for h in C.HOLS))
for h, (sc, t, ci, al, a) in ch.items():
    print(f"  outer {h}: anchor {C.MODELS[a]} alpha {al:g} gate {R.cfg_name(t, ci)} inner {sc:.4f}")
