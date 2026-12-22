"""Independent re-implementation of the shrinkO_auto_cheap nested LOHO selection (no gm_* imports).

usage: python -I v02_nested_indep.py <cache_dir> <prefix>     e.g.  <gated> cachem   or   <verify/repro> cache

For outer holiday h:
  anchor   = single model (of 11) with lowest MAE on the scored rows of the other 5 holidays
  (tag, alpha, config) = argmin over 4 cheap tags x 5 alphas x 78 configs of the pooled inner MAE over h2 != h of
             (1-alpha)*anchor + alpha*gate[T = all - {h, h2}]   on scored rows of h2
  outer prediction on h = (1-alpha)*anchor + alpha*gate[T = all - {h}]
Pooled score over all scored rows; per-holiday paired difference vs M4_lgbm.
"""
import itertools
import json
import pickle
import sys

import numpy as np
import polars as pl

ROOT = "/home/nutc/ds-final-v2"
PRED = f"{ROOT}/data/preds"
MODELS = ["B0_weekday", "B1_lookup_naive", "B1_lookup", "B1_lookup_norm", "M1a_ols_main", "M1b_ridge",
          "M2_knn", "M3_kmeans", "M4_lgbm", "M5_lstm", "M6_moe"]
HOLS = ["2023中秋", "2023國慶", "2024元旦", "2024春節", "2024清明", "2024端午"]
TAGS = ["cheap_min_n", "cheap_min_s", "cheap_log_n", "cheap_log_s"]
ALPHAS = [0.0, 0.25, 0.5, 0.75, 1.0]
cache_dir, prefix = sys.argv[1], sys.argv[2]
out_name = sys.argv[3] if len(sys.argv) > 3 else None

base = None
for m in MODELS:
    f = pl.read_parquet(f"{PRED}/{m}.valid.parquet")
    f = f.select("corridor", "t", "hol_ref", "hour", "tt", "usable", pl.col("tt_hat").alias(m)) if base is None \
        else f.select("corridor", "t", pl.col("tt_hat").alias(m))
    base = f if base is None else base.join(f, on=["corridor", "t"], how="inner", validate="1:1")
base = base.sort("corridor", "t")
n = base.height
hol = base["hol_ref"].to_numpy()
hour = base["hour"].to_numpy()
tt = base["tt"].to_numpy().astype(np.float64)
scored = (base["usable"] & base["tt"].is_not_null()).to_numpy()
E11 = np.column_stack([base[m].to_numpy().astype(np.float64) for m in MODELS])
m4 = E11[:, MODELS.index("M4_lgbm")]

TS = [tuple(c) for k in (4, 5, 6) for c in itertools.combinations(HOLS, k)]
P, CONFIGS = {}, None
for t in TAGS:
    P[t] = np.load(f"{cache_dir}/{prefix}_{t}.npy")
    meta = pickle.load(open(f"{cache_dir}/{prefix}_{t}.pkl", "rb"))
    assert meta["TS"] == TS, t
    CONFIGS = CONFIGS or meta["CONFIGS"]
    assert meta["CONFIGS"] == CONFIGS
    assert P[t].shape == (len(TS), len(CONFIGS), n), P[t].shape
    assert not np.isnan(P[t]).any()


def mae(p, mask):
    return float(np.abs(p[mask] - tt[mask]).mean())


pred = np.full(n, np.nan)
chosen = {}
for h in HOLS:
    others = [x for x in HOLS if x != h]
    tr = scored & np.isin(hol, others)
    anchor = int(np.argmin(np.abs(E11[tr] - tt[tr, None]).mean(0)))
    cands = []
    for t in TAGS:
        for al in ALPHAS:
            num, den = np.zeros(len(CONFIGS)), 0
            for h2 in others:
                T = tuple(x for x in HOLS if x not in (h, h2))
                ti = TS.index(T)
                assert h not in T and h2 not in T
                r = (hol == h2) & scored
                mix = (1 - al) * E11[r, anchor][None, :] + al * P[t][ti][:, r].astype(np.float64)
                num += np.abs(mix - tt[r][None, :]).sum(1)
                den += int(r.sum())
            cands += [(num[ci] / den, t, al, ci) for ci in range(len(CONFIGS))]
    sc, t, al, ci = min(cands, key=lambda c: c[0])
    ti = TS.index(tuple(others))
    assert h not in TS[ti]
    m = hol == h
    pred[m] = (1 - al) * E11[m, anchor] + al * P[t][ti, ci, m].astype(np.float64)
    fs, lam = CONFIGS[ci]
    chosen[h] = dict(anchor=MODELS[anchor], tag=t, alpha=al, fs=fs, lam=lam, inner=round(sc, 4))
    print(f"outer {h}: anchor {MODELS[anchor]} alpha {al:g} gate {t}:{fs}:lam={lam} inner {sc:.4f}")

mask = scored & ~np.isnan(pred)
assert mask.sum() == scored.sum() == 11076, (mask.sum(), scored.sum())
e = pred[mask] - tt[mask]
day = (hour[mask] >= 6) & (hour[mask] <= 21)
res = dict(nested_mae=float(np.abs(e).mean()), mae_day=float(np.abs(e[day]).mean()), bias=float(e.mean()),
           n=int(mask.sum()), m4_mae=mae(m4, scored))
print(f"\nnested MAE {res['nested_mae']:.4f}  day {res['mae_day']:.4f}  bias {res['bias']:+.4f}  n {res['n']}   "
      f"(M4_lgbm {res['m4_mae']:.4f}; pooled diff {res['nested_mae'] - res['m4_mae']:+.4f})")
diffs = {}
for h in HOLS:
    mm = scored & (hol == h)
    diffs[h] = mae(pred, mm) - mae(m4, mm)
    print(f"  {h}: variant {mae(pred, mm):.4f}  M4 {mae(m4, mm):.4f}  diff {diffs[h]:+.4f}  n {int(mm.sum())}")
d = np.array(list(diffs.values()))
print(f"per-holiday diffs mean {d.mean():+.4f}  sd {d.std(ddof=1):.4f}  t {d.mean() / (d.std(ddof=1) / np.sqrt(6)):+.2f}  "
      f"wins {int((d < 0).sum())}/6")
res.update(per_holiday_diff=diffs, chosen=chosen)
if out_name:
    np.save(f"{out_name}.npy", pred)
    json.dump(res, open(f"{out_name}.json", "w"), ensure_ascii=False, indent=1)
