"""Library: nested LOHO selection machinery for the gated mixture of experts (reads the caches written by s02_nested.py).

Nested protocol per outer holiday h:
  inner score(config) = pooled MAE over the 5 inner holidays h' != h of the model fitted on all \\ {h, h'}
  config*(h)          = argmin inner score         (feature set, lambda; for 'auto' also expert set, space, scale)
  outer prediction    = model fitted on all \\ {h} with config*(h), predicting h
Nested MAE = score of the 6 pooled outer predictions.  Final fit: config chosen by 6-fold LOHO, fitted on all 6.
"""
import json
import pickle
import sys

sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated")
import numpy as np

import gm_common as C
import gm_fit as G

TAGS = [f"{e}_{sp}_{sc}" for e in ("all", "l1", "cheap") for sp in ("min", "log") for sc in ("n", "s")]
PREFIX = __import__("os").environ.get("CACHE_PREFIX", "cachem")      # merged caches (lambda 1e-4 .. 10)
TAGS = [t for t in TAGS if __import__("os").path.exists(f"{C.OUT}/{PREFIX}_{t}.npy")]

df, cost = C.load()
n = df.height
hol = df["hol_ref"].to_numpy()
scored = df["scored"].to_numpy()
tt = df["tt"].to_numpy().astype(np.float64)
ff = df["ff"].to_numpy().astype(np.float64)
hour = df["hour"].to_numpy()
south = df["direction"].to_numpy() == "S"
r_pred = np.exp(df["yh_B1_lookup_norm"].to_numpy())
m4 = df["tt_M4_lgbm"].to_numpy()
Emin = np.column_stack([df[f"tt_{m}"].to_numpy() for m in C.MODELS])
Elog = np.column_stack([df[f"yh_{m}"].to_numpy() for m in C.MODELS])
groups = C.feature_groups(df)
H = np.column_stack([(hol == h) & scored for h in C.HOLS]).astype(np.float64)      # [n, 6]
cnt = H.sum(0)

P, META, S = {}, {}, {}
for t in TAGS:
    P[t] = np.load(f"{C.OUT}/{PREFIX}_{t}.npy")                                    # [22, n_cfg, n]
    META[t] = pickle.load(open(f"{C.OUT}/{PREFIX}_{t}.pkl", "rb"))
    A = np.where(scored[None, None, :], np.abs(P[t].astype(np.float64) - tt[None, None, :]), 0.0)
    S[t] = A @ H                                                                     # [22, n_cfg, 6] abs-error sums
TS = META[TAGS[0]]["TS"]
CONFIGS = META[TAGS[0]]["CONFIGS"]
assert all(META[t]["CONFIGS"] == CONFIGS and META[t]["TS"] == TS for t in TAGS)
TIDX = {frozenset(T): i for i, T in enumerate(TS)}


def t_minus(*hs):
    return TIDX[frozenset(set(C.HOLS) - set(hs))]


def hi(h):
    return C.HOLS.index(h)


def inner_score(t, ci, h):
    num = sum(S[t][t_minus(h, h2), ci, hi(h2)] for h2 in C.HOLS if h2 != h)
    return num / sum(cnt[hi(h2)] for h2 in C.HOLS if h2 != h)


def loho_score(t, ci):
    return sum(S[t][t_minus(h), ci, hi(h)] for h in C.HOLS) / cnt.sum()


def cfg_name(t, ci):
    fs, lam = CONFIGS[ci]
    return f"{t}:{fs}" + ("" if lam is None else f":lam={lam:g}")


def nested(cands):
    pred = np.full(n, np.nan)
    chosen = {}
    for h in C.HOLS:
        best = min(cands, key=lambda c: (inner_score(c[0], c[1], h), cands.index(c)))
        chosen[h] = (best, inner_score(best[0], best[1], h))
        m = hol == h
        pred[m] = P[best[0]][t_minus(h), best[1], m]
    final = min(cands, key=lambda c: (loho_score(*c), cands.index(c)))
    return pred, chosen, final


def eff_gate(t, ti, ci, rows=None):
    """Seed-averaged effective gate weights [n, K_S] (normalized), scale [n], expert names; recomputed from params."""
    meta = META[t]
    fs, lam = CONFIGS[ci]
    p = meta["params"][(ti, fs)]
    T = TS[ti]
    tr = scored & np.isin(hol, T)
    Xraw, _ = C.build_X(groups, meta["FS"][fs])
    Xs, keep = C.standardize(Xraw, tr)
    assert np.array_equal(keep, p["keep"])
    li = 0 if lam is None else p["lambdas"].index(lam)
    ns = len(p["seeds"])
    sub = {"W": p["W"][li * ns:(li + 1) * ns], "b": p["b"][li * ns:(li + 1) * ns], "a": p["a"][li * ns:(li + 1) * ns],
           "space": p["space"], "lambdas": [lam], "seeds": p["seeds"]}
    g = G.gates_np(sub, Xs)                                                          # [ns, n, K]
    if p["space"] == "min":
        w = (np.exp(sub["a"])[:, None, None] * g).mean(0)
        scale = w.sum(-1)
        w = w / scale[:, None]
    else:
        w = g.mean(0)
        scale = np.full(n, float(np.exp(sub["a"].mean())))
    # sanity: recompute the cached prediction from the effective gate
    E = Emin if p["space"] == "min" else Elog
    Es = E[:, p["S"]]
    pred = scale * (w * Es).sum(-1) if p["space"] == "min" else ff * scale * np.exp((w * Es).sum(-1))
    assert np.allclose(pred, P[t][ti, ci], rtol=2e-5, atol=1e-3), (t, ti, ci, np.abs(pred - P[t][ti, ci]).max())
    names = [C.MODELS[i] for i in p["S"]]
    return w, scale, names, p


def full_weights(w, names):
    out = np.zeros((w.shape[0], len(C.MODELS)))
    for j, m in enumerate(names):
        out[:, C.MODELS.index(m)] = w[:, j]
    return out


def summarize_gate(W11, mask=None):
    """Average gate weight per model overall / by predicted congestion level / hour block / direction."""
    mask = np.ones(n, bool) if mask is None else mask
    used = [m for j, m in enumerate(C.MODELS) if W11[mask][:, j].mean() > 0.005]

    def avg(sel):
        sel = sel & mask
        return {m: round(float(W11[sel, C.MODELS.index(m)].mean()), 3) for m in used} | {"n_rows": int(sel.sum())}
    res = {"overall": avg(np.ones(n, bool)), "by_r_level": {}, "by_hour_block": {}, "by_direction": {}}
    for a, b, name in C.R_LEVELS:
        res["by_r_level"][name] = avg((r_pred >= a) & (r_pred < b))
    for a, b in C.HOUR_BLOCKS:
        res["by_hour_block"][f"{a:02d}-{b:02d}"] = avg((hour >= a) & (hour <= b))
    res["by_direction"]["S (south, going home)"] = avg(south)
    res["by_direction"]["N (north, returning)"] = avg(~south)
    return res


def n_params(t, ci, ti):
    fs, lam = CONFIGS[ci]
    p = META[t]["params"][(ti, fs)]
    K, F = len(p["S"]), int(p["keep"].sum())
    return F * K + K + (1 if META[t]["scale"] else 0)


M4PH = C.per_holiday(df, m4)


def describe(pred):
    s = C.score(df, pred)
    ph = C.per_holiday(df, pred)
    return s, ph, sum(ph[h] < M4PH[h] for h in C.HOLS)


