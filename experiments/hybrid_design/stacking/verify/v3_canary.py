"""Verifier check 3 (dynamic leakage test on the agent's OWN code path).

For a variant V and outer holiday i: scramble the labels (y and tt) of holiday i only, re-run the agent's
stackfw.run_variant end to end, and require that
  (a) the inner-LOHO scores used to pick hyperparameters for outer fold i (inner_mae[:, i]) are unchanged, and
  (b) the nested prediction for holiday i is unchanged.
If anything fitted for fold i (weights, cut points, alpha, lam, weight mode, k rounds, ...) touched holiday i's labels,
(a) or (b) would move. Also checks that an unperturbed run reproduces the saved res/<V>.pkl nested predictions.

python -I v3_canary.py <hol-indices e.g. 012345> <variant> [<variant> ...]
Nothing is written to the agent's directory (save=False, no bytecode).
"""
import copy
import os
import pickle
import sys
import time

sys.dont_write_bytecode = True
for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "POLARS_MAX_THREADS"):
    os.environ[k] = "8"
os.environ["LGB_THREADS"] = "8"
SD = "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/stacking"
sys.path.insert(0, SD)
import numpy as np  # noqa: E402

import stackcommon as sc  # noqa: E402
import stackfw as fw  # noqa: E402
import variants  # noqa: E402

hols = [int(c) for c in sys.argv[1]]
names = sys.argv[2:]
D0 = sc.get_data()
hi = fw.hol_index(D0)
ALLV = {V.name: V for g in variants.GROUPS.values() for V in g()}
rng = np.random.default_rng(12345)

for name in names:
    V = ALLV[name]
    t0 = time.perf_counter()
    base = fw.run_variant(D0, V, verbose=False, save=False)
    with open(f"{SD}/res/{name}.pkl", "rb") as fh:
        saved = pickle.load(fh)
    rep = np.abs(base["nested"] - saved["nested"]).max()
    print(f"\n### {name}: rerun nested MAE {base['score']['mae']:.4f} (saved {saved['score']['mae']:.4f}); "
          f"max |rerun - saved| nested = {rep:.2e}; chosen {base['chosen_labels']}", flush=True)
    for i in hols:
        D = copy.copy(D0)
        D.y = D0.y.copy()
        D.tt = D0.tt.copy()
        r = hi == i
        ok = ~np.isnan(D0.y[r])
        yi = D0.y[r].copy()
        yi[ok] = rng.permutation(yi[ok]) + rng.normal(0.3, 0.3, ok.sum())     # big, structure-destroying change
        D.y[r] = yi
        tti = D0.tt[r].copy()
        tti[~np.isnan(tti)] = (D0.ff[r] * np.exp(np.where(np.isnan(yi), 0, yi)))[~np.isnan(tti)]
        D.tt[r] = tti
        assert np.abs(D.y[r][ok] - D0.y[r][ok]).mean() > 0.2
        res = fw.run_variant(D, V, verbose=False, save=False)
        d_inner = np.nanmax(np.abs(res["inner_mae"][:, i] - base["inner_mae"][:, i]))
        d_pred = np.abs(res["nested"][r] - base["nested"][r]).max()
        # sanity: other folds DO change (their training data include holiday i)
        d_other = np.abs(res["nested"][~r] - base["nested"][~r]).max()
        same_pick = res["chosen"][i] == base["chosen"][i]
        print(f"   scramble {sc.HOLS[i]}: fold-{i} inner scores max change {d_inner:.2e}; fold-{i} nested prediction max change "
              f"{d_pred:.2e}; same pick {same_pick}; (other folds max change {d_other:.2e})"
              f"  -> {'PASS' if d_inner < 1e-9 and d_pred < 1e-9 and same_pick else 'FAIL'}", flush=True)
    print(f"   [{time.perf_counter() - t0:.0f}s]", flush=True)
