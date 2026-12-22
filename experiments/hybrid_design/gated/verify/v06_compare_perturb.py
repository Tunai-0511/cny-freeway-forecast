"""Compare perturbed-holiday caches (v04) with the unperturbed reproduction, then rebuild the outer prediction for h.

usage: python -I v06_compare_perturb.py <holiday index> [<holiday index> ...]
"""
import itertools
import pickle
import sys

import numpy as np
import polars as pl

V = "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated/verify"
PRED = "/home/nutc/ds-final-v2/data/preds"
MODELS = ["B0_weekday", "B1_lookup_naive", "B1_lookup", "B1_lookup_norm", "M1a_ols_main", "M1b_ridge",
          "M2_knn", "M3_kmeans", "M4_lgbm", "M5_lstm", "M6_moe"]
HOLS = ["2023中秋", "2023國慶", "2024元旦", "2024春節", "2024清明", "2024端午"]
TAGS = ["cheap_min_n", "cheap_min_s", "cheap_log_n", "cheap_log_s"]
ALPHAS = [0.0, 0.25, 0.5, 0.75, 1.0]

base = None
for m in MODELS:
    f = pl.read_parquet(f"{PRED}/{m}.valid.parquet")
    f = f.select("corridor", "t", "hol_ref", "tt", "usable", pl.col("tt_hat").alias(m)) if base is None \
        else f.select("corridor", "t", pl.col("tt_hat").alias(m))
    base = f if base is None else base.join(f, on=["corridor", "t"], how="inner", validate="1:1")
base = base.sort("corridor", "t")
hol = base["hol_ref"].to_numpy()
tt = base["tt"].to_numpy().astype(np.float64)
scored = (base["usable"] & base["tt"].is_not_null()).to_numpy()
E11 = np.column_stack([base[m].to_numpy().astype(np.float64) for m in MODELS])
repro_pred = np.load(f"{V}/v02_repro.npy")

R, RTS = {}, None
for t in TAGS:
    R[t] = np.load(f"{V}/repro/cache_{t}.npy", mmap_mode="r")
    RTS = pickle.load(open(f"{V}/repro/cache_{t}.pkl", "rb"))["TS"]

for hi in map(int, sys.argv[1:]):
    h = HOLS[hi]
    print(f"=== perturbed holiday {h}")
    Pp = {}
    worst = 0.0
    for t in TAGS:
        Pp[t] = np.load(f"{V}/perturb_{hi}/cache_{t}.npy")
        PTS = pickle.load(open(f"{V}/perturb_{hi}/cache_{t}.pkl", "rb"))["TS"]
        assert len(PTS) == 6 and all(h not in T for T in PTS)
        for k, T in enumerate(PTS):
            d = float(np.abs(Pp[t][k].astype(np.float64) - R[t][RTS.index(T)].astype(np.float64)).max())
            worst = max(worst, d)
        print(f"  {t}: max |perturbed - reproduction| over 6 training sets x 78 configs x 11,328 rows = "
              f"{max(float(np.abs(Pp[t][k].astype(np.float64) - R[t][RTS.index(T)].astype(np.float64)).max()) for k, T in enumerate(PTS)):.2e} min")
        TSp = PTS
    # rebuild the outer prediction for h from the perturbed caches only (selection uses the other holidays only)
    others = [x for x in HOLS if x != h]
    tr = scored & np.isin(hol, others)
    anchor = int(np.argmin(np.abs(E11[tr] - tt[tr, None]).mean(0)))
    cands = []
    for t in TAGS:
        for al in ALPHAS:
            num, den = np.zeros(Pp[t].shape[1]), 0
            for h2 in others:
                k = TSp.index(tuple(x for x in HOLS if x not in (h, h2)))
                r = (hol == h2) & scored
                num += np.abs((1 - al) * E11[r, anchor][None, :] + al * Pp[t][k][:, r].astype(np.float64)
                              - tt[r][None, :]).sum(1)
                den += int(r.sum())
            cands += [(num[ci] / den, t, al, ci) for ci in range(len(num))]
    sc, t, al, ci = min(cands, key=lambda c: c[0])
    k = TSp.index(tuple(others))
    m = hol == h
    p = (1 - al) * E11[m, anchor] + al * Pp[t][k, ci, m].astype(np.float64)
    mm = scored[m]
    print(f"  outer {h} rebuilt from perturbed caches: {t} ci={ci} alpha={al:g} inner {sc:.4f}; "
          f"max |diff vs reproduction outer pred| {np.abs(p - repro_pred[m]).max():.2e}; "
          f"MAE on real tt {np.abs(p[mm] - tt[m][mm]).mean():.4f} vs reproduction {np.abs(repro_pred[m][mm] - tt[m][mm]).mean():.4f}")
