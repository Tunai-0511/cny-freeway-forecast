"""Sensitivity numbers for the recommended 8-member design, same nested procedure: +M6_moe, +M5_lstm, +B0_weekday."""
import sys
sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/regime")
import numpy as np
import rb_lib as R
_o = R.l1_blend
def _rob(P_, y_, simplex=True):
    try:
        return _o(P_, y_, simplex)
    except AssertionError:
        print("   (LP fallback to primal used)")
        return R.l1_blend_primal(P_, y_, simplex)
R.l1_blend = _rob
d = R.load(); defs = R.regime_defs(d)
BASE = ["B1_lookup_naive", "B1_lookup", "B1_lookup_norm", "M1a_ols_main", "M1b_ridge", "M2_knn", "M3_kmeans", "M4_lgbm"]
m4 = d["P"][:, R.MODELS.index("M4_lgbm")]
for lab, mem in [("spec (8)", BASE), ("+M6_moe", BASE + ["M6_moe"]), ("+M5_lstm", BASE + ["M5_lstm"]), ("+B0_weekday", ["B0_weekday"] + BASE)]:
    bl = R.Blender(d, defs, members=mem, anchor="best")
    res = R.nested(bl, defs["cong3"])
    p = res["soft"]; s = R.score(p, d); ph = R.per_holiday(p, d); pm = R.per_holiday(m4, d)
    print(f"{lab:12s} nested {s['mae']:.4f} day {s['mae_day']:.4f} bias {s['bias']:+.3f} wins {sum(ph[h] < pm[h] for h in R.HOLS)}/6 "
          f"s {[res['folds'][h]['s'] for h in R.HOLS]}")
