"""Cell-by-cell comparison of the from-scratch retrained caches (verify/repro/cache_*) with the agent's (cachem_*)."""
import pickle

import numpy as np

G = "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated"
for t in ("cheap_min_n", "cheap_min_s", "cheap_log_n", "cheap_log_s"):
    A = np.load(f"{G}/cachem_{t}.npy", mmap_mode="r")
    B = np.load(f"{G}/verify/repro/cache_{t}.npy", mmap_mode="r")
    ma, mb = pickle.load(open(f"{G}/cachem_{t}.pkl", "rb")), pickle.load(open(f"{G}/verify/repro/cache_{t}.pkl", "rb"))
    assert ma["TS"] == mb["TS"] and ma["CONFIGS"] == mb["CONFIGS"] and ma["LAMS"] == mb["LAMS"]
    assert A.shape == B.shape
    d = np.abs(A.astype(np.float64) - B.astype(np.float64))
    print(f"{t}: shape {A.shape}  max |agent - rerun| {d.max():.2e} min  mean {d.mean():.2e}  "
          f"cells > 1e-3: {int((d > 1e-3).sum())}  NaN in rerun: {int(np.isnan(B).sum())}")
