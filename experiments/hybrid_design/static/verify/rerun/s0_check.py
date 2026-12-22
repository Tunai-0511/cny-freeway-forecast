"""Scorer check + single-model table (validation, 6 holidays)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
import polars as pl  # noqa: E402

from sb_common import HOLIDAYS, Data, per_holiday, score  # noqa: E402

# independent check with the project's own scorer function (import only score(); it reads nothing at import)
sys.path.insert(0, "/home/nutc/ds-final-v2/pipeline")
import backtest as bt  # noqa: E402

d = Data()
print(f"rows {d.N}, scored rows {int(d.ok.sum())}, models {d.M}")
iM4 = d.models.index("M4_lgbm")
ens_members = ["M4_lgbm", "M6_moe", "B1_lookup_norm"]
ens = d.ff * np.exp(d.L[:, [d.models.index(m) for m in ens_members]].mean(axis=1))
for name, th in [("M4_lgbm", d.T[:, iM4]), ("ENS(M4,M6,B1norm)", ens),
                 ("B1_lookup_norm", d.T[:, d.models.index("B1_lookup_norm")])]:
    s = score(d, th)
    s_bt = bt.score(d.frame.with_columns(pl.Series("tt_hat", th)))
    print(f"{name:<20s} MAE {s['mae']:.3f}  day {s['mae_day']:.3f}  bias {s['bias']:+.3f}  n {s['n']}"
          f"   | project scorer MAE {s_bt['mae']:.3f} day {s_bt['mae_day']:.3f} n {s_bt['n']}")

print("\nsingle models (MAE, day, bias, cost s) and per-holiday MAE:")
print(f"{'model':<16s} {'MAE':>6s} {'day':>6s} {'bias':>6s} {'cost':>7s}  " + " ".join(f"{h:>8s}" for h in HOLIDAYS))
for j, m in enumerate(d.models):
    s = score(d, d.T[:, j])
    ph = per_holiday(d, d.T[:, j])
    print(f"{m:<16s} {s['mae']:6.3f} {s['mae_day']:6.3f} {s['bias']:+6.2f} {d.cost[m]:7.1f}  "
          + " ".join(f"{v:8.3f}" for v in ph))
print("\nper-holiday bias:")
for j, m in enumerate(d.models):
    print(f"{m:<16s} " + " ".join(f"{score(d, d.T[:, j], d.hol == h)['bias']:+8.2f}" for h in range(6)))
print("\ncorrelation of log-space errors (L - y) on scored rows:")
E = d.L[d.ok] - d.y[d.ok][:, None]
C = np.corrcoef(E.T)
print(" " * 16 + " ".join(f"{m[:6]:>6s}" for m in d.models))
for j, m in enumerate(d.models):
    print(f"{m:<16s}" + " ".join(f"{C[j, k]:6.2f}" for k in range(d.M)))
