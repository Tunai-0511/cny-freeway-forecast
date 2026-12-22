"""Independent checks of the nested machinery (run after s03).

1. brute-force nested selection for one variant straight from the cached predictions (no precomputed error sums)
2. refit one (training set, feature set, lambda) from scratch and compare with the cached prediction (cache alignment)
3. every outer prediction comes from a training set that excludes the predicted holiday; inner ones exclude both
"""
import pickle
import sys

sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated")
import numpy as np

import gm_common as C
import gm_fit as G
import gm_report as R

tag = sys.argv[1] if len(sys.argv) > 1 else "all_min_n"
P = R.P[tag].astype(np.float64)
cfgs = list(range(len(R.CONFIGS)))
pred = np.full(R.n, np.nan)
for h in C.HOLS:
    best, bs = None, np.inf
    for ci in cfgs:
        err, cnt = 0.0, 0
        for h2 in C.HOLS:
            if h2 == h:
                continue
            T = tuple(x for x in C.HOLS if x not in (h, h2))
            ti = R.TS.index(T)
            assert h not in R.TS[ti] and h2 not in R.TS[ti]
            m = (R.hol == h2) & R.scored
            err += np.abs(P[ti, ci, m] - R.tt[m]).sum()
            cnt += m.sum()
        if err / cnt < bs - 1e-12:
            best, bs = ci, err / cnt
    T = tuple(x for x in C.HOLS if x != h)
    ti = R.TS.index(T)
    assert h not in R.TS[ti]
    pred[R.hol == h] = P[ti, best, R.hol == h]
    print(f"outer {h}: brute-force choice {R.cfg_name(tag, best)} inner {bs:.4f}")
s = C.score(R.df, pred)
p2, chosen, _ = R.nested([(tag, ci) for ci in cfgs])
print(f"brute-force nested MAE {s['mae']:.4f} | library nested MAE {C.score(R.df, p2)['mae']:.4f} | "
      f"max |diff| {np.nanmax(np.abs(pred - p2)):.2e}")

# 2. refit from scratch
T = tuple(x for x in C.HOLS if x != "2024端午")
ti = R.TS.index(T)
meta = R.META[tag]
fs, lam = "r", 0.1
ci = R.CONFIGS.index((fs, lam))
tr = R.scored & np.isin(R.hol, T)
p = meta["params"][(ti, fs)]
S = p["S"]
X, _ = C.build_X(R.groups, meta["FS"][fs])
Xs, keep = C.standardize(X, tr)
E = R.Emin if meta["space"] == "min" else R.Elog
q = G.train_gate(E[tr][:, S], R.ff[tr], R.tt[tr], Xs[tr], [lam], meta["SEEDS"], space=meta["space"],
                 scale=meta["scale"], steps=meta["steps"], lr=meta["lr"])
pr = G.seed_average(q, E[:, S], R.ff, Xs)[0]
d = np.abs(pr - P[ti, ci])
print(f"refit {tag} T=all-2024端午 {fs} lam={lam}: max |refit - cache| = {d.max():.2e} min "
      f"(cache MAE on 2024端午 {np.abs(P[ti, ci][(R.hol == '2024端午') & R.scored] - R.tt[(R.hol == '2024端午') & R.scored]).mean():.4f})")
