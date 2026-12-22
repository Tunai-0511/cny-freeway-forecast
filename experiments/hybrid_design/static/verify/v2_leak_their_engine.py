"""Leakage perturbation test on the BUILDER's engine (unchanged copy in verify/rerun/), all 6 held-out holidays.

For held-out holiday o: replace tt / y of o with random values AND randomly flip 30% of o's fit mask (ok/usable),
refit from an empty cache, recompute the outer-fold prediction for o. If nothing fitted used o's rows, the
predictions for o must be bit-identical to the builder's saved nested_preds.parquet.
Positive control: the same variant fitted on ALL 6 holidays (i.e. deliberately leaky) must change.
"""
import sys
import time

sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/static/verify/rerun")
import numpy as np  # noqa: E402
import polars as pl  # noqa: E402

import sb_engine as E  # noqa: E402
from sb_common import HOLIDAYS, Data  # noqa: E402

saved = pl.read_parquet("/tmp/claude-1000/s/439792840054/scratchpad/hybrid/static/nested_preds.parquet")
d0 = Data()
assert saved.select("corridor", "t").equals(d0.frame.select("corridor", "t"))
NAMES = ["h_minimax_L1_min", "h_safe_L1_min", "d_convex_L2_log+c", "g_shrink_L2_log", "c_convex_L1_min",
         "b_median_all_log+c"]

# unperturbed all-6 fit of h_minimax, for the positive control
E.init(d0)
V0 = {v.name: v for v in E.build_variants()["family"]}
p_all_clean = V0["h_minimax_L1_min"].predict(V0["h_minimax_L1_min"].fitc(E.ALL)[None], np.arange(d0.N))

rng = np.random.default_rng(777)
for o in range(6):
    t0 = time.perf_counter()
    dp = Data()
    m = dp.hol == o
    fin = m & np.isfinite(dp.tt)
    dp.tt[fin] = rng.uniform(40, 400, fin.sum())
    dp.y[fin] = np.log(dp.tt[fin] / dp.ff[fin])
    flip = fin & (rng.random(dp.N) < 0.3)
    dp.ok[flip] = False
    dp.usable[flip] = False
    E.init(dp)
    V = {v.name: v for v in E.build_variants()["family"]}
    out = []
    for n in NAMES:
        pr, folds = E.nested(V[n], outer=[o])
        diff = float(np.abs(pr[m] - saved[n].to_numpy()[m]).max())
        out.append(f"{n}={diff:.1e}")
    # positive control: leaky fit on all 6 (includes perturbed o)
    v = V["h_minimax_L1_min"]
    p_leaky = v.predict(v.fitc(E.ALL)[None], np.flatnonzero(m))
    ctrl = float(np.abs(p_leaky - p_all_clean[m]).max())
    print(f"held-out {HOLIDAYS[o]}: max |pred change| " + ", ".join(out)
          + f" | positive control (fit incl. o) change {ctrl:.3f} [{time.perf_counter() - t0:.0f}s]", flush=True)
