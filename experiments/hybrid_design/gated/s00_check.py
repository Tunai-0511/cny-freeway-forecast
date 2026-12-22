"""Scorer check: recompute M4_lgbm, ENS (mean y_hat of M4_lgbm, M6_moe, B1_lookup_norm), B1_lookup_norm."""
import sys

sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated")
import numpy as np
import polars as pl

import gm_common as C

df, cost = C.load()
ff = df["ff"].to_numpy().astype(np.float64)
print("rows", df.height, "scored", int(df["scored"].sum()))
for m in C.MODELS:
    s = C.score(df, df[f"tt_{m}"].to_numpy())
    print(f"{m:16s} MAE {s['mae']:.3f}  day {s['mae_day']:.3f}  bias {s['bias']:+.3f}  n {s['n']}  cost {cost[m]:.2f}s")
ens = ff * np.exp(np.mean([df[f"yh_{m}"].to_numpy() for m in ("M4_lgbm", "M6_moe", "B1_lookup_norm")], axis=0))
s = C.score(df, ens)
print(f"{'ENS':16s} MAE {s['mae']:.3f}  day {s['mae_day']:.3f}  bias {s['bias']:+.3f}  n {s['n']}")
# cross-check against the project's backtest.score (read-only import; valid files only)
sys.dont_write_bytecode = True          # do not write __pycache__ into the project
sys.path.insert(0, "/home/nutc/ds-final-v2/pipeline")
import backtest as bt  # noqa: E402
for m in ("M4_lgbm", "B1_lookup_norm"):
    print("backtest.score", m, {k: round(v, 4) if isinstance(v, float) else v for k, v in bt.score(bt.load_pred(m, "valid")).items()})
print("per-holiday M4_lgbm", {k: round(v, 3) for k, v in C.per_holiday(df, df["tt_M4_lgbm"].to_numpy()).items()})
# tt_hat column equals ff*exp(y_hat)?
for m in C.MODELS:
    d = np.abs(df[f"tt_{m}"].to_numpy() - ff * np.exp(df[f"yh_{m}"].to_numpy())).max()
    assert d < 1e-6, (m, d)
print("tt_hat == ff*exp(y_hat) for all models: ok")
