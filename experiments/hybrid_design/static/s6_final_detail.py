"""Per-holiday in-sample regret of the final (all-6) guarded blends vs M4_lgbm, and exact member costs."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

from sb_common import HOLIDAYS, OUT_DIR, Data, per_holiday, score  # noqa: E402

d = Data()
R = json.load(open(OUT_DIR / "results.json"))
m4 = d.T[:, d.models.index("M4_lgbm")]
print("cost (fit_sec + pred_sec, summed over the 6 validation folds):",
      {m: round(d.fit_sec[m] + d.pred_sec[m], 3) for m in d.models})
for name in ("h_minimax_L1_min", "h_safe_L1_min", "c_convex_L1_min", "d_convex_L2_log+c"):
    f = R["final"][name]
    w = np.array([f["weights"][m] for m in d.models])
    p = d.T @ w if not name.startswith("d_") else f["extra"]["c"] * d.ff * np.exp(d.L @ w)
    s = score(d, p)
    ph, p4 = per_holiday(d, p), per_holiday(d, m4)
    print(f"{name}: final weights " + ", ".join(f"{m}={x:.4f}" for m, x in zip(d.models, w) if x > 0)
          + f" | in-sample MAE {s['mae']:.4f} day {s['mae_day']:.4f} bias {s['bias']:+.3f} | cost "
          + f"{sum(d.cost[m] for m, x in zip(d.models, w) if x > 0):.2f}s")
    print("   in-sample per-holiday MAE minus M4: " + " ".join(f"{h}={a - b:+.3f}" for h, a, b in zip(HOLIDAYS, ph, p4)))
