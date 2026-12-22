"""Black-box leakage test of the agent's unmodified selection code (s05b_shrink_outer.select), cheap tags.

For each outer holiday h: overwrite tt (random garbage) and usable (random) on h's rows, rebuild the module-level
row masks, rerun select(), and require the outer predictions on h's rows and the chosen (tag, config, alpha, anchor)
to be identical to the unperturbed run.  If the selection used h's targets anywhere, they would change.

usage: python -I v03_perturb_select.py <cache_dir> <prefix>
"""
import os
import sys

GATED = "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated"
cache_dir, prefix = sys.argv[1], sys.argv[2]
os.environ["CACHE_PREFIX"] = prefix
sys.path.insert(0, GATED)
import numpy as np  # noqa: E402

import gm_common as C  # noqa: E402

C.OUT = cache_dir
import gm_report as R  # noqa: E402
import s05b_shrink_outer as B  # noqa: E402

tags = [t for t in R.TAGS if t.startswith("cheap")]
print("tags", tags, "cache", cache_dir, prefix)
pred0, ch0 = B.select(tags)
s0 = C.score(R.df, pred0)
print(f"unperturbed: nested MAE {s0['mae']:.4f} n {s0['n']}")
tt_orig, sc_orig = R.tt.copy(), R.scored.copy()
rng = np.random.default_rng(7)
ok_all = True
for h in C.HOLS:
    m = R.hol == h
    R.tt[m] = rng.uniform(15, 400, m.sum())
    R.scored[m] = rng.random(m.sum()) < 0.5
    B.rows.update({x: (R.hol == x) & R.scored for x in C.HOLS})
    B.cnt.update({x: int(((R.hol == x) & R.scored).sum()) for x in C.HOLS})
    pred1, ch1 = B.select(tags)
    same_pred = np.array_equal(pred0[m], pred1[m])
    same_choice = ch0[h] == ch1[h]
    other_changed = int((~np.isclose(pred0[~m], pred1[~m])).sum())
    ok_all &= same_pred and same_choice
    print(f"  perturb {h}: outer pred on {h} identical={same_pred} choice identical={same_choice} "
          f"(rows of OTHER holidays whose prediction changed: {other_changed}, expected > 0)")
    R.tt[:] = tt_orig
    R.scored[:] = sc_orig
    B.rows.update({x: (R.hol == x) & R.scored for x in C.HOLS})
    B.cnt.update({x: int(((R.hol == x) & R.scored).sum()) for x in C.HOLS})
print("SELECTION LEAK TEST PASSED" if ok_all else "SELECTION LEAK TEST FAILED")
