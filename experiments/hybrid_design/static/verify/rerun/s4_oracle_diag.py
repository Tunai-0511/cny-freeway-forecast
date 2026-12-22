"""ORACLE diagnostics (use the answer of the scored holiday; NOT valid models, only to size the headroom).

- in-sample convex L1 blend fitted on all 6 holidays and scored on the same 6 (static weights known in advance)
- per-holiday convex L1 blend fitted on each holiday itself (weights allowed to change per holiday)
- per-holiday best single model
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import sb_engine as E  # noqa: E402
from sb_common import HOLIDAYS, Data, per_holiday, score  # noqa: E402

d = Data()
E.init(d)
r = d.rows(E.ALL, True)
w = E.l1_lp(d.T[r], d.tt[r], True)
p_all = d.T @ w
print(f"oracle static convex L1 (fit+score on all 6): MAE {score(d, p_all)['mae']:.4f}  weights "
      + ", ".join(f"{m}={x:.3f}" for m, x in zip(d.models, w) if x > 0))
p_hol = np.full(d.N, np.nan)
p_best = np.full(d.N, np.nan)
for h in range(6):
    rh = d.rows([h], True)
    wh = E.l1_lp(d.T[rh], d.tt[rh], True)
    ra = d.rows([h])
    p_hol[ra] = d.T[ra] @ wh
    j = int(np.argmin(np.abs(d.T[rh] - d.tt[rh][:, None]).mean(0)))
    p_best[ra] = d.T[ra, j]
    print(f"  {HOLIDAYS[h]}: own-holiday L1 weights " + ", ".join(f"{m}={x:.2f}" for m, x in zip(d.models, wh) if x > 0.005)
          + f" | best single {d.models[j]}")
print(f"oracle per-holiday convex L1 weights: MAE {score(d, p_hol)['mae']:.4f}  per-holiday "
      + " ".join(f"{x:.3f}" for x in per_holiday(d, p_hol)))
print(f"oracle per-holiday best single model: MAE {score(d, p_best)['mae']:.4f}  per-holiday "
      + " ".join(f"{x:.3f}" for x in per_holiday(d, p_best)))
