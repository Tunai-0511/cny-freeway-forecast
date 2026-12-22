"""Gated mixture of experts over the 11 trained models: fit every (training set, config) once and cache predictions.

usage: python -I s02_nested.py <experts: all|l1|cheap> <space: min|log> <scale: 0|1>

Training sets T = every subset of the 6 validation holidays with 4, 5 or 6 holidays (15 + 6 + 1 = 22).
  outer fold h            -> model fitted on T = all \\ {h}
  inner fold (h, h')      -> model fitted on T = all \\ {h, h'}   (shared by outer h and outer h')
  final fit               -> T = all 6
Everything that is fitted (expert subset via the L1 convex blend LP, feature standardization / clipping, gate W and b,
scale) is fitted on the usable rows of T only.  Predictions are produced for every row (all 11,328).
Configs = feature set x lambda (+ the bias-only static gate).  Selection happens later (s03_report.py).
"""
import itertools
import os
import pickle
import sys
import time

sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated")
import numpy as np

import gm_common as C
import gm_fit as G

EXPERTS, SPACE, SCALE = sys.argv[1], sys.argv[2], bool(int(sys.argv[3]))
TAG = f"{EXPERTS}_{SPACE}_{'s' if SCALE else 'n'}"
SEEDS = [0, 1, 2]
LAMS = [1e-4, 3e-4, 1e-3, 3e-3, 1e-2, 3e-2, 1e-1]
STEPS, LR = 600, 0.1
if os.environ.get("SMOKE"):                 # pipeline smoke test only (results not used)
    STEPS, TAG = 10, TAG + "_smoke"
FS = {"static": [], "r": ["r"], "h": ["h"], "rh": ["r", "h"], "rhd": ["r", "h", "dir"], "rhbd": ["r", "hb", "dir"],
      "rhdR": ["r", "h", "dir", "route"], "rhdRp": ["r", "h", "dir", "route", "pos"]}
# second pass: the first grid's best lambda sat on the upper edge (0.1), so the grid is extended upward.
# LAMS env overrides the lambda list; EXT=1 skips the (unchanged) static config and writes cache_<tag>_x.*
if os.environ.get("LAMS"):
    LAMS = [float(x) for x in os.environ["LAMS"].split(",")]
if os.environ.get("EXT"):
    FS = {k: v for k, v in FS.items() if k != "static"}
    TAG = TAG + "_x"
L1_THRESHOLD = 0.01                      # an expert is "picked" by the L1 convex blend if its weight > 1%

TS = [tuple(c) for k in (4, 5, 6) for c in itertools.combinations(C.HOLS, k)]
CONFIGS = ([("static", None)] if "static" in FS else []) + [(fs, lam) for fs in FS if fs != "static" for lam in LAMS]


def main():
    df, _ = C.load()
    hol = df["hol_ref"].to_numpy()
    scored = df["scored"].to_numpy()
    tt = df["tt"].to_numpy().astype(np.float64)
    ff = df["ff"].to_numpy().astype(np.float64)
    Emin = np.column_stack([df[f"tt_{m}"].to_numpy() for m in C.MODELS])
    Elog = np.column_stack([df[f"yh_{m}"].to_numpy() for m in C.MODELS])
    E = Emin if SPACE == "min" else Elog
    groups = C.feature_groups(df)

    preds = np.full((len(TS), len(CONFIGS), df.height), np.nan, dtype=np.float64)
    params, fit_sec, l1w = {}, {}, {}
    t_all = time.perf_counter()
    for ti, T in enumerate(TS):
        tr = scored & np.isin(hol, T)
        if EXPERTS == "l1":
            w, _ = G.l1_convex_blend_sparse(Emin[tr], tt[tr])
            S = np.flatnonzero(w > L1_THRESHOLD)
            l1w[ti] = w
        elif EXPERTS == "cheap":                 # extension: drop the two expensive deep models (M5_lstm, M6_moe)
            S = np.array([i for i, m in enumerate(C.MODELS) if m not in ("M5_lstm", "M6_moe")])
        else:
            S = np.arange(len(C.MODELS))
        for fs, keys in FS.items():
            Xraw, names = C.build_X(groups, keys)
            Xs, keep = C.standardize(Xraw, tr)
            lams = [0.0] if fs == "static" else LAMS
            t0 = time.perf_counter()
            p = G.train_gate(E[tr][:, S], ff[tr], tt[tr], Xs[tr], lams, SEEDS, space=SPACE, scale=SCALE,
                             steps=STEPS, lr=LR)
            fit_sec[(ti, fs)] = time.perf_counter() - t0
            pr = G.seed_average(p, E[:, S], ff, Xs)                       # [n_lambda, n_rows]
            for li, lam in enumerate(lams):
                ci = CONFIGS.index((fs, None if fs == "static" else lam))
                preds[ti, ci] = pr[li]
            p.update({"S": S, "keep": keep, "names": [n for n, k in zip(names, keep) if k]})
            params[(ti, fs)] = p
        print(f"[{TAG}] T={'+'.join(T)} experts={[C.MODELS[i] for i in S]} "
              f"elapsed {time.perf_counter() - t_all:.0f}s", flush=True)
    np.save(f"{C.OUT}/cache_{TAG}.npy", preds.astype(np.float32))
    with open(f"{C.OUT}/cache_{TAG}.pkl", "wb") as f:
        pickle.dump({"TS": TS, "CONFIGS": CONFIGS, "FS": FS, "LAMS": LAMS, "SEEDS": SEEDS, "params": params,
                     "fit_sec": fit_sec, "l1w": l1w, "experts": EXPERTS, "space": SPACE, "scale": SCALE,
                     "steps": STEPS, "lr": LR}, f)
    print(f"[{TAG}] done in {time.perf_counter() - t_all:.0f}s", flush=True)


if __name__ == "__main__":
    main()
