"""Independent checks of s1_static_blends.py.

1. Re-implement (a), (c), (d), (e-min) nested LOHO with plain loops and DIFFERENT solvers
   ((c): e+/e- equality-form LP instead of the slack-inequality LP; (d): SLSQP instead of support enumeration)
   and compare with nested_preds.parquet.
2. Leakage test: overwrite tt and y of a held-out holiday with random numbers, refit with a fresh cache and
   recompute that holiday's nested prediction for every family variant (incl. sel_all). It must not change.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
import polars as pl  # noqa: E402
import scipy.sparse as sp  # noqa: E402
from scipy.optimize import linprog, minimize  # noqa: E402

import sb_engine as E  # noqa: E402
from sb_common import HOLIDAYS, OUT_DIR, Data, score  # noqa: E402

d = Data()
saved = pl.read_parquet(OUT_DIR / "nested_preds.parquet")
res = json.load(open(OUT_DIR / "results.json"))["results"]
H = range(6)


def fit_rows(hs):
    return np.flatnonzero(np.isin(d.hol, list(hs)) & d.ok)


def mae_rows(pred, rows):
    return np.abs(pred - d.tt[rows]).mean()


# ---------------------------------------------------------------- (c) convex L1, equality-form LP
def l1_eq(T, tt):
    n, m = T.shape
    # variables w (m), u (n), v (n) >= 0 with T w + u - v = tt, min sum(u+v), sum w = 1
    A = sp.hstack([sp.csr_matrix(T), sp.identity(n), -sp.identity(n)], format="csr")
    A = sp.vstack([A, sp.csr_matrix(np.r_[np.ones(m), np.zeros(2 * n)][None, :])], format="csr")
    r = linprog(np.r_[np.zeros(m), np.ones(2 * n)], A_eq=A, b_eq=np.r_[tt, 1.0], bounds=(0, None), method="highs")
    return r.x[:m]


def check(name, pred):
    s = score(d, pred)
    diff = np.abs(pred - saved[name].to_numpy()).max()
    print(f"{name:<20s} independent nested MAE {s['mae']:.4f} | s1 {res[name]['mae']:.4f} | max|pred diff| {diff:.2e}")


pc = np.full(d.N, np.nan)
pd_ = np.full(d.N, np.nan)
for o in H:
    tr = fit_rows(set(H) - {o})
    ro = np.flatnonzero(d.hol == o)
    w = l1_eq(d.T[tr], d.tt[tr])
    pc[ro] = d.T[ro] @ w
    A, b = d.L[tr], d.y[tr]
    sl = minimize(lambda w: float(np.mean((A @ w - b) ** 2)), np.full(d.M, 1 / d.M), method="SLSQP",
                  bounds=[(0, 1)] * d.M, constraints=[{"type": "eq", "fun": lambda w: w.sum() - 1}],
                  options={"ftol": 1e-15, "maxiter": 2000})
    pd_[ro] = d.ff[ro] * np.exp(d.L[ro] @ sl.x)
check("c_convex_L1_min", pc)
check("d_convex_L2_log", pd_)


# ---------------------------------------------------------------- (a) top-k mean log, k by inner LOHO
def topk_pred(fit_h, rows, k):
    r = fit_rows(fit_h)
    order = np.argsort(np.abs(d.T[r] - d.tt[r][:, None]).mean(0), kind="stable")[:k]
    return d.ff[rows] * np.exp(d.L[np.ix_(rows, order)].mean(1))


pa = np.full(d.N, np.nan)
for o in H:
    F = set(H) - {o}
    inner = []
    for k in range(1, 12):
        errs = [np.abs(topk_pred(F - {h}, fit_rows([h]), k) - d.tt[fit_rows([h])]) for h in sorted(F)]
        inner.append(np.concatenate(errs).mean())
    k = int(np.argmin(inner)) + 1
    ro = np.flatnonzero(d.hol == o)
    pa[ro] = topk_pred(F, ro, k)
check("a_topk_mean_log", pa)


# ---------------------------------------------------------------- (e) Caruana in minutes, steps by inner LOHO
def caruana_w(fit_h, steps=40):
    r = fit_rows(fit_h)
    P, tt = d.T[r], d.tt[r]
    cnt, out = np.zeros(d.M), []
    for s in range(1, steps + 1):
        cur = P @ cnt
        errs = [np.abs((cur + P[:, j]) / s - tt).mean() for j in range(d.M)]
        cnt[int(np.argmin(errs))] += 1
        out.append(cnt / s)
    return out


pe = np.full(d.N, np.nan)
for o in H:
    F = set(H) - {o}
    acc = np.zeros(40)
    n = 0
    for h in sorted(F):
        W = caruana_w(F - {h})
        rh = fit_rows([h])
        acc += np.array([np.abs(d.T[rh] @ w - d.tt[rh]).sum() for w in W])
        n += len(rh)
    s = int(np.argmin(acc / n)) + 1
    ro = np.flatnonzero(d.hol == o)
    pe[ro] = d.T[ro] @ caruana_w(F)[s - 1]
check("e_caruana_min", pe)

# ---------------------------------------------------------------- leakage perturbation test
rng = np.random.default_rng(0)
V = None
for o in (0, 3):          # 2023中秋 and 2024春節
    t0 = time.perf_counter()
    dp = Data()
    m = dp.hol == o
    fin = m & np.isfinite(dp.tt)
    dp.tt[fin] = rng.uniform(40, 400, fin.sum())
    dp.y[fin] = np.log(dp.tt[fin] / dp.ff[fin])
    E.init(dp)            # fresh cache, perturbed truth for the held-out holiday
    V = E.build_variants()
    worst = 0.0
    for v in V["family"] + V["diag"] + V["meta"]:
        pr, _ = E.nested(v, outer=[o])
        diff = float(np.abs(pr[m] - saved[v.name].to_numpy()[m]).max())
        worst = max(worst, diff)
        if diff > 1e-9:
            print(f"  LEAK? {v.name} held-out {HOLIDAYS[o]} max diff {diff:.3e}")
    print(f"leakage test held-out {HOLIDAYS[o]}: {len(V['family'] + V['diag'] + V['meta'])} variants, "
          f"max |pred change| after scrambling its tt/y = {worst:.3e}  [{time.perf_counter() - t0:.0f}s]")
