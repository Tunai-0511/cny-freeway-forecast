"""Black-box leakage test of the agent's unmodified gate TRAINING code (s02_nested.main).

usage: python -I v04_perturb_train.py <experts> <space> <scale 0|1> <holiday index 0..5>

gm_common.load is patched so that tt (random garbage) and usable (random) are overwritten on the rows of one holiday h;
the training sets are restricted to the 6 that exclude h (the outer one all-{h} and the 5 inner ones all-{h,h2});
caches go to verify/perturb_<idx>/.  If the code only uses the rows of T, every cached prediction (all 11,328 rows) of
those 6 training sets must equal the unperturbed reproduction (up to float noise).
"""
import os
import sys

import numpy as np
import polars as pl

GATED = "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated"
sys.path.insert(0, GATED)
import gm_common as C  # noqa: E402

HI = int(sys.argv[4])
H = C.HOLS[HI]
C.OUT = f"{GATED}/verify/perturb_{HI}"
os.makedirs(C.OUT, exist_ok=True)
_orig = C.load


def load_perturbed():
    df, cost = _orig()
    m = (df["hol_ref"] == H).to_numpy()
    rng = np.random.default_rng(2024 + HI)
    tt = df["tt"].to_numpy().astype(np.float64).copy()
    tt[m] = rng.uniform(15, 400, m.sum())
    us = df["usable"].to_numpy().copy()
    us[m] = rng.random(m.sum()) < 0.5
    out = df.with_columns(pl.Series("tt", tt, nan_to_null=True), pl.Series("usable", us))
    out = out.with_columns((pl.col("usable") & pl.col("tt").is_not_null()).alias("scored"))
    assert out.filter(pl.col("hol_ref") != H)["scored"].equals(df.filter(pl.col("hol_ref") != H)["scored"])
    print(f"perturbed {H}: {int(m.sum())} rows; scored on {H} {int(df.filter(pl.col('hol_ref') == H)['scored'].sum())}"
          f" -> {int(out.filter(pl.col('hol_ref') == H)['scored'].sum())}", flush=True)
    return out, cost


C.load = load_perturbed
sys.argv = ["s02_nested.py"] + sys.argv[1:4]
import s02_nested as N  # noqa: E402

N.TS = [T for T in N.TS if H not in T]
assert len(N.TS) == 6, N.TS
N.main()
