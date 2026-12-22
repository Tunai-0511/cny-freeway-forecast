"""Detail report for chosen variants: per-holiday nested vs M4, deltas, fold-to-fold stability, final all-6 fit, cost.

python -I s10_best.py <variant> [<variant> ...]
"""
import pickle
import sys

sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/stacking")
import numpy as np  # noqa: E402

import stackcommon as sc  # noqa: E402
import stackfw as fw  # noqa: E402

D = sc.get_data()
hi = fw.hol_index(D)
m4 = D.X[:, fw.IDX["M4_lgbm"]]
per_m4 = np.array([D.score(m4, hi == i)["mae"] for i in range(6)])
n_h = np.array([D.score(m4, hi == i)["n"] for i in range(6)])

for name in sys.argv[1:]:
    with open(f"{sc.OUT}/res/{name}.pkl", "rb") as fh:
        r = pickle.load(fh)
    s = r["score"]
    per = np.array(r["per_h"])
    d = per - per_m4
    print(f"\n==================== {name}")
    print(f"nested MAE {s['mae']:.3f} (M4 {D.score(m4)['mae']:.3f}, diff {s['mae'] - D.score(m4)['mae']:+.3f})  "
          f"mae_day {s['mae_day']:.3f} (M4 {D.score(m4)['mae_day']:.3f})  bias {s['bias']:+.3f} (M4 {D.score(m4)['bias']:+.3f})")
    print(f"{'holiday':<10s}{'n':>6s}{'nested':>9s}{'M4':>9s}{'diff':>9s}")
    for i, h in enumerate(sc.HOLS):
        print(f"{h:<10s}{n_h[i]:6d}{per[i]:9.3f}{per_m4[i]:9.3f}{d[i]:+9.3f}")
    print(f"beats M4 on {int((d < 0).sum())}/6 holidays; mean per-holiday diff {d.mean():+.3f}, sd {d.std(ddof=1):.3f}, "
          f"se {d.std(ddof=1) / np.sqrt(6):.3f}  (t = {d.mean() / (d.std(ddof=1) / np.sqrt(6)):+.2f})")
    # day-hour and by direction / congestion tercile of the pooled nested prediction vs M4
    nested = r["nested"]
    for lab, mask in [("direction S (返鄉)", D.south), ("direction N (收假)", ~D.south)]:
        a, b = D.score(nested, mask), D.score(m4, mask)
        print(f"  {lab:<22s} nested {a['mae']:.3f}  M4 {b['mae']:.3f}  diff {a['mae'] - b['mae']:+.3f}")
    print("chosen hyperparameters per outer fold (fit on the other 5 holidays):")
    for i, h in enumerate(sc.HOLS):
        print(f"  outer {h}: {r['chosen_labels'][i]}")
        print(f"      {r['fold_summaries'][i]}")
    print(f"final fit on all 6 holidays (hyperparameters by LOHO-6, LOHO-6 MAE {r['final_loho6']:.3f}): {r['final_label']}")
    print(f"  {r['final_summary']}")
    print(f"meta-model fit time on all 6: {r['meta_fit_sec']:.2f}s; whole nested run {r['sec']:.0f}s")
