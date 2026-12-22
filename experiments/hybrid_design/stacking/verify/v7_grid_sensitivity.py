"""Verifier check 7: does S4's nested result depend on the particular lam grid? (independent code from v2, exact solver)
python -I v7_grid_sensitivity.py"""
import sys, types
sys.dont_write_bytecode = True
src = open("/tmp/claude-1000/s/439792840054/scratchpad/hybrid/stacking/verify/v2_s4_independent.py").read()
head = src.split("# ---------------------------------------------------------------- S4 reproduction")[0]
ns = {}
exec(compile(head, "v2_head", "exec"), ns)
import numpy as np
for grid in ([0.0, 0.1, 0.2, 0.3, 0.5, 0.7, 1.0], [round(x, 2) for x in np.arange(0, 1.0001, 0.05)],
             [0.0, 0.25, 0.5, 0.75, 1.0], [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]):
    ns["LAMS"][:] = grid
    pred, picks = ns["nested"](ns["IDX_C"])
    s = ns["score"](pred)
    d = np.array([ns["score"](pred, ns["hi"] == i)[0] - ns["score"](ns["m4"], ns["hi"] == i)[0] for i in range(6)])
    print(f"lam grid {grid}: nested MAE {s[0]:.4f} (M4 5.8175, diff {s[0]-5.8175:+.4f}) wins {(d<0).sum()}/6 "
          f"picks {[(p[0], p[1]) for p in picks.values()]}")
