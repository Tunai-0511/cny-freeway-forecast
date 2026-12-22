"""Reproduce the HiGHS failure seen in j1: run the noM5/best|cong3 nested fits and report every LP that does not
return status 0, then retry that LP a few times and with other HiGHS methods."""
import sys
sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/regime")
import numpy as np
import rb_lib as R
from scipy.optimize import linprog

d = R.load()
defs = R.regime_defs(d)
NO_M5 = [m for m in R.MODELS if m != "M5_lstm"]
cols = [R.MODELS.index(m) for m in NO_M5]
P = d["P"][:, cols]
import itertools
bad = 0
tot = 0
for k in (4, 5, 6):
    for T in itertools.combinations(R.HOLS, k):
        tr = d["fit"] & np.isin(d["hol"], list(T))
        codes = defs["cong3"]["codes"]
        gmap = R.merge_cells(np.bincount(codes[tr], minlength=3), defs["cong3"]["adj"])
        for g in range(gmap.max() + 1):
            rows = tr & np.isin(codes, np.where(gmap == g)[0])
            y = d["tt"][rows]; X = P[rows]
            n, M = X.shape
            stats = []
            for rep in range(3):
                res = linprog(np.r_[-y, -1.0], A_ub=np.hstack([X.T, np.ones((M, 1))]), b_ub=np.zeros(M),
                              bounds=[(-1, 1)] * n + [(None, None)], method="highs")
                stats.append(res.status)
            tot += 1
            if any(s != 0 for s in stats):
                bad += 1
                alt = {}
                for meth in ("highs-ds", "highs-ipm"):
                    r2 = linprog(np.r_[-y, -1.0], A_ub=np.hstack([X.T, np.ones((M, 1))]), b_ub=np.zeros(M),
                                 bounds=[(-1, 1)] * n + [(None, None)], method=meth)
                    alt[meth] = (r2.status, r2.message[:60])
                print("FAIL", T, "group", g, "n", n, "status per try", stats, alt)
print(f"{bad} failing LPs out of {tot}")
