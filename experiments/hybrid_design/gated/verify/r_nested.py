"""Wrapper: run the agent's unmodified s02_nested.main() but write the caches into verify/repro (not the agent's dir).

usage: python -I r_nested.py <experts> <space> <scale 0|1>     (LAMS env as in run_ext.sh)
"""
import os
import sys

GATED = "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated"
OUT = f"{GATED}/verify/repro"
os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, GATED)
import gm_common as C  # noqa: E402

C.OUT = OUT
sys.argv = ["s02_nested.py"] + sys.argv[1:]
import s02_nested as N  # noqa: E402

N.main()
