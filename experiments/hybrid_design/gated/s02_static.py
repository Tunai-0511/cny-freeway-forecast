"""Static comparisons under leave-one-holiday-out (no hyperparameters -> LOHO score is already the nested score).

  LP_convex   : exact L1 convex blend in minutes (w >= 0, sum w = 1), weights fitted on the 5 training holidays
  LP_nonneg   : same LP without the sum-to-one constraint (w >= 0) = convex blend x free scale
  M4_scale    : M4_lgbm x one scale factor s = argmin sum |s*tt_hat - tt| (exact weighted median), single-model reference
Also prints the LP weights per outer fold (stability) and when fitted on all 6 holidays.
"""
import json
import sys

sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated")
import numpy as np

import gm_common as C
import gm_fit as G


def wmedian_scale(x, y):
    """argmin_s sum |s x - y| = weighted median of y/x with weights x (x > 0)."""
    r = y / x
    o = np.argsort(r)
    cw = np.cumsum(x[o])
    return float(r[o][np.searchsorted(cw, 0.5 * cw[-1])])


df, cost = C.load()
hol = df["hol_ref"].to_numpy()
scored = df["scored"].to_numpy()
tt = df["tt"].to_numpy().astype(np.float64)
Emin = np.column_stack([df[f"tt_{m}"].to_numpy() for m in C.MODELS])
m4 = df["tt_M4_lgbm"].to_numpy()

out = {k: np.full(df.height, np.nan) for k in ("LP_convex", "LP_nonneg", "M4_scale")}
weights = {"LP_convex": {}, "LP_nonneg": {}, "M4_scale": {}}
for h in C.HOLS + ["ALL"]:
    tr = scored & (hol != h)
    wc, _ = G.l1_convex_blend_sparse(Emin[tr], tt[tr], sum_to_one=True)
    wn, _ = G.l1_convex_blend_sparse(Emin[tr], tt[tr], sum_to_one=False)
    s = wmedian_scale(m4[tr], tt[tr])
    weights["LP_convex"][h] = {m: round(float(x), 4) for m, x in zip(C.MODELS, wc) if x > 1e-4}
    weights["LP_nonneg"][h] = {m: round(float(x), 4) for m, x in zip(C.MODELS, wn) if x > 1e-4}
    weights["M4_scale"][h] = round(s, 4)
    if h != "ALL":
        te = hol == h
        out["LP_convex"][te] = Emin[te] @ wc
        out["LP_nonneg"][te] = Emin[te] @ wn
        out["M4_scale"][te] = s * m4[te]

m4_ph = C.per_holiday(df, m4)
res = {}
for k, p in out.items():
    s = C.score(df, p)
    ph = C.per_holiday(df, p)
    beat = sum(ph[h] < m4_ph[h] for h in C.HOLS)
    res[k] = {"score": s, "per_holiday": ph, "beats_m4": beat}
    print(f"{k:10s} LOHO MAE {s['mae']:.3f}  day {s['mae_day']:.3f}  bias {s['bias']:+.3f}  beats M4 on {beat}/6  "
          + "  ".join(f"{h} {ph[h]:.3f}" for h in C.HOLS))
print(f"{'M4_lgbm':10s}      MAE {C.score(df, m4)['mae']:.3f}  " + "  ".join(f"{h} {m4_ph[h]:.3f}" for h in C.HOLS))
for k in weights:
    print(f"\n{k} weights per training set (fold = held-out holiday; ALL = fitted on all 6):")
    for h, w in weights[k].items():
        print(f"  {h:9s} {w}")
np.save(f"{C.OUT}/static_preds.npy", np.stack([out[k] for k in ("LP_convex", "LP_nonneg", "M4_scale")]))
json.dump({"res": res, "weights": weights}, open(f"{C.OUT}/static_results.json", "w"), ensure_ascii=False, indent=1)
