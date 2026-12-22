"""Find the LP(s) that HiGHS fails on for the 9-member pool of the project's m7_hybrid.py (no B0, no M5) in rb_lib row
order (hol_ref, corridor, t), and test fallbacks: other HiGHS methods, the primal LP, and a row-order permutation."""
import itertools
import sys
sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/regime")
import numpy as np
import rb_lib as R
from scipy.optimize import linprog

d = R.load()
defs = R.regime_defs(d)
for label, drop in [("noM5,noB0 (project MEMBERS)", ("M5_lstm", "B0_weekday")),
                    ("noM5,noM6,noB0", ("M5_lstm", "M6_moe", "B0_weekday")), ("noM5 (with B0)", ("M5_lstm",)),
                    ("noM5M6 (with B0)", ("M5_lstm", "M6_moe"))]:
    mem = [m for m in R.MODELS if m not in drop]
    P = d["P"][:, [R.MODELS.index(m) for m in mem]]
    tot = bad = 0
    for k in (4, 5, 6):
        for T in itertools.combinations(R.HOLS, k):
            tr = d["fit"] & np.isin(d["hol"], list(T))
            codes = defs["cong3"]["codes"]
            gmap = R.merge_cells(np.bincount(codes[tr], minlength=3), defs["cong3"]["adj"])
            for g in range(gmap.max() + 1):
                rows = tr & np.isin(codes, np.where(gmap == g)[0])
                y, X = d["tt"][rows], P[rows]
                n, M = X.shape
                A = np.hstack([X.T, np.ones((M, 1))])
                res = linprog(np.r_[-y, -1.0], A_ub=A, b_ub=np.zeros(M), bounds=[(-1, 1)] * n + [(None, None)], method="highs")
                tot += 1
                if res.status == 0:
                    continue
                bad += 1
                out = {}
                for meth in ("highs-ds", "highs-ipm"):
                    r2 = linprog(np.r_[-y, -1.0], A_ub=A, b_ub=np.zeros(M), bounds=[(-1, 1)] * n + [(None, None)], method=meth)
                    if r2.status == 0:
                        w = np.maximum(-r2.ineqlin.marginals, 0); w /= w.sum()
                        out[meth] = (0, round(float(np.abs(y - X @ w).sum()), 6), round(-r2.fun, 6))
                    else:
                        out[meth] = (r2.status,)
                perm = np.random.default_rng(0).permutation(n)
                r3 = linprog(np.r_[-y[perm], -1.0], A_ub=np.hstack([X[perm].T, np.ones((M, 1))]), b_ub=np.zeros(M),
                             bounds=[(-1, 1)] * n + [(None, None)], method="highs")
                wp = R.l1_blend_primal(X, y)
                out["permuted rows"] = (r3.status,)
                out["primal LP"] = round(float(np.abs(y - X @ wp).sum()), 6)
                print(f"  FAIL {label}: T={T} group {g} n={n}: {res.message[:70]} | fallbacks {out}")
                print("      primal weights", {m: round(x, 4) for m, x in zip(mem, wp) if x > 1e-6})
    print(f"{label}: {bad} failing LPs of {tot}")
