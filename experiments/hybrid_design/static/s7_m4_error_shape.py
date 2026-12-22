"""Why the L1-fitted bias factor c is ~1: M4_lgbm's error median is ~0 while its mean is -2 (long tail)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

from sb_common import Data  # noqa: E402

d = Data()
ok = d.ok
e = d.T[ok, d.models.index("M4_lgbm")] - d.tt[ok]
print("M4 error (pred - actual) on scored rows: mean %.3f median %.3f  p10 %.2f p90 %.2f  share under-predicted %.3f"
      % (e.mean(), np.median(e), np.quantile(e, .1), np.quantile(e, .9), (e < 0).mean()))
