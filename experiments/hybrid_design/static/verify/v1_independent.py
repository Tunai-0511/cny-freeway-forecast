"""Independent re-implementation (does NOT import sb_common / sb_engine).

1. Load the 11 *.valid.parquet with an explicit 1:1 join on (corridor, t); assert every key and the
   y / tt / ff / usable / date / hour / hol_ref / pos_key columns agree across files.
2. Scorer: usable & tt not null, MAE in minutes; M4_lgbm, ENS (mean y_hat of M4, M6, B1_norm), B1_lookup_norm.
3. h_minimax_L1_min re-implemented with a DIFFERENT LP form (equality form T w + u - v = tt, explicit
   per-holiday MAE rows, stage 1 by interior point, stage 2 by dual simplex); outer LOHO; compare with the
   builder's nested_preds.parquet.
4. d_convex_L2_log+c re-implemented (SLSQP + weighted-median c) as the best of the requested (a)-(f).
5. Per-holiday (variant - M4) differences, mean, wins; all-6 final fit; own bootstrap; member cost.
Reads only data/preds/{M}.valid.parquet (11 base models) and the builder's nested_preds.parquet.
"""
import os

for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[k] = "8"
import sys
import numpy as np
import polars as pl
import scipy.sparse as sp
from scipy.optimize import linprog, minimize

PRED = "/home/nutc/ds-final-v2/data/preds"
BUILDER = "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/static/nested_preds.parquet"
MODELS = ["B0_weekday", "B1_lookup_naive", "B1_lookup", "B1_lookup_norm", "M1a_ols_main",
          "M1b_ridge", "M2_knn", "M3_kmeans", "M4_lgbm", "M5_lstm", "M6_moe"]
HOLS = ["2023中秋", "2023國慶", "2024元旦", "2024春節", "2024清明", "2024端午"]
for m in MODELS:
    p = f"{PRED}/{m}.valid.parquet"
    assert p.endswith(".valid.parquet") and "test" not in os.path.basename(p) and "forecast" not in p

# ------------------------------------------------------------------ 1. load + align
KEY = ["corridor", "t"]
SHARED = ["date", "hour", "hol_ref", "pos_key", "y", "tt", "ff", "usable"]
raw = {m: pl.read_parquet(f"{PRED}/{m}.valid.parquet") for m in MODELS}
J = None
for m, f in raw.items():
    assert f.height == 11328, (m, f.height)
    assert f.select(KEY).n_unique() == f.height, f"duplicate keys in {m}"
    g = f.select(KEY + [pl.col(c).alias(f"{c}__{m}") for c in SHARED + ["y_hat", "tt_hat", "fit_sec", "pred_sec"]])
    J = g if J is None else J.join(g, on=KEY, how="full", coalesce=True, validate="1:1")
assert J.height == 11328, J.height
for m in MODELS:   # every key present in every file (no nulls from the full join)
    assert J[f"y_hat__{m}"].null_count() == 0, m
ref = "M4_lgbm"
mism = []
for m in MODELS:
    for c in SHARED:
        a, b = J[f"{c}__{ref}"], J[f"{c}__{m}"]
        same = (a.eq_missing(b)).all()
        if not same:
            mism.append((m, c))
print("alignment: rows", J.height, "| mismatching (model, column) pairs vs M4:", mism or "none")
J = J.sort(KEY)
y_hat = np.column_stack([J[f"y_hat__{m}"].to_numpy().astype(float) for m in MODELS])
tt_hat_file = np.column_stack([J[f"tt_hat__{m}"].to_numpy().astype(float) for m in MODELS])
ff = J[f"ff__{ref}"].to_numpy().astype(float)
tt = J[f"tt__{ref}"].to_numpy().astype(float)
yv = J[f"y__{ref}"].to_numpy().astype(float)
usable = J[f"usable__{ref}"].to_numpy().astype(bool)
hour = J[f"hour__{ref}"].to_numpy().astype(int)
hol = np.array([HOLS.index(h) for h in J[f"hol_ref__{ref}"].to_list()])
T = ff[:, None] * np.exp(y_hat)
print("max |tt_hat(file) - ff*exp(y_hat)| over all models:", float(np.nanmax(np.abs(tt_hat_file - T))))
print("finite y_hat for all rows/models:", bool(np.isfinite(y_hat).all()))
ok = usable & np.isfinite(tt)
print("usable rows", int(usable.sum()), "| tt not null", int(np.isfinite(tt).sum()), "| scored", int(ok.sum()),
      "| usable == tt-not-null:", bool((usable == np.isfinite(tt)).all()))
print("y == ln(tt/ff) on scored rows: max diff", float(np.abs(yv[ok] - np.log(tt[ok] / ff[ok])).max()))
print("rows per holiday:", {HOLS[h]: int((hol == h).sum()) for h in range(6)},
      "scored:", {HOLS[h]: int((ok & (hol == h)).sum()) for h in range(6)})
cost = {m: float(J[f"fit_sec__{m}"][0]) + float(J[f"pred_sec__{m}"][0]) for m in MODELS}
for m in MODELS:
    assert J[f"fit_sec__{m}"].n_unique() == 1 and J[f"pred_sec__{m}"].n_unique() == 1


# ------------------------------------------------------------------ 2. scorer
def sc(p, mask=None):
    mm = ok & np.isfinite(p) if mask is None else ok & np.isfinite(p) & mask
    e = p[mm] - tt[mm]
    dm = mm & (hour >= 6) & (hour <= 21)
    return dict(mae=float(np.abs(e).mean()), day=float(np.abs(p[dm] - tt[dm]).mean()), bias=float(e.mean()),
                n=int(mm.sum()))


def ph(p):
    return np.array([sc(p, hol == h)["mae"] for h in range(6)])


iM4 = MODELS.index("M4_lgbm")
m4 = T[:, iM4]
ens = ff * np.exp(y_hat[:, [MODELS.index(x) for x in ("M4_lgbm", "M6_moe", "B1_lookup_norm")]].mean(1))
for name, p in [("M4_lgbm (ff*exp)", m4), ("M4_lgbm (file tt_hat)", tt_hat_file[:, iM4]), ("ENS", ens),
                ("B1_lookup_norm", T[:, MODELS.index("B1_lookup_norm")])]:
    s = sc(p)
    print(f"scorer {name:<22s} MAE {s['mae']:.4f} day {s['day']:.4f} bias {s['bias']:+.4f} n {s['n']}")
m4_ph = ph(m4)


# ------------------------------------------------------------------ 3. minimax LP (independent form)
def minimax_weights(F, eps=1e-7, verbose=False):
    r = np.flatnonzero(np.isin(hol, list(F)) & ok)
    A, b, g = T[r], tt[r], hol[r]
    n, m = A.shape
    maes = np.abs(A - b[:, None]).mean(0)
    j = int(np.argmin(maes))
    hs = sorted(set(g.tolist()))
    refh = np.array([np.abs(A[g == h, j] - b[g == h]).mean() for h in hs])
    # variables: w (m) | u (n) | v (n) | t (1)
    Aeq = sp.hstack([sp.csr_matrix(A), sp.identity(n), -sp.identity(n), sp.csr_matrix((n, 1))], format="csr")
    Aeq = sp.vstack([Aeq, sp.csr_matrix(np.r_[np.ones(m), np.zeros(2 * n + 1)][None, :])], format="csr")
    beq = np.r_[b, 1.0]
    rows, cols, vals = [], [], []
    for k, h in enumerate(hs):
        idx = np.flatnonzero(g == h)
        nh = len(idx)
        for off in (m, m + n):
            rows += [k] * nh
            cols += list(off + idx)
            vals += [1.0 / nh] * nh
    Gh = sp.csr_matrix((vals, (rows, cols)), shape=(len(hs), m + 2 * n + 1))
    bounds = [(0, None)] * (m + 2 * n) + [(None, None)]
    # stage 1: min t  s.t. MAE_h(w) - ref_h <= t
    Aub1 = (Gh - sp.csr_matrix((np.ones(len(hs)), (np.arange(len(hs)), np.full(len(hs), m + 2 * n))),
                                shape=Gh.shape)).tocsr()
    c1 = np.zeros(m + 2 * n + 1)
    c1[-1] = 1.0
    r1 = linprog(c1, A_ub=Aub1, b_ub=refh, A_eq=Aeq, b_eq=beq, bounds=bounds, method="highs-ipm")
    assert r1.status == 0, r1.message
    t_star = r1.x[-1]
    # stage 2: min pooled MAE  s.t. MAE_h(w) <= ref_h + t* + eps   (t fixed to 0 via bounds)
    c2 = np.r_[np.zeros(m), np.ones(2 * n) / n, 0.0]
    bounds2 = bounds[:-1] + [(0, 0)]
    r2 = linprog(c2, A_ub=Gh, b_ub=refh + t_star + eps, A_eq=Aeq, b_eq=beq, bounds=bounds2, method="highs-ds")
    assert r2.status == 0, r2.message
    w = r2.x[:m].copy()
    w[w < 1e-10] = 0
    w /= w.sum()
    reg = np.array([np.abs(A[g == h] @ w - b[g == h]).mean() for h in hs]) - refh
    return w, dict(ref_model=MODELS[j], t_star=float(t_star), regret=dict(zip([HOLS[h] for h in hs], reg)),
                   pooled=float(np.abs(A @ w - b).mean()))


ALL = set(range(6))
nest = np.full(len(tt), np.nan)
print("\n=== h_minimax_L1_min, independent LP, outer LOHO ===")
fold_w = []
for o in range(6):
    w, info = minimax_weights(ALL - {o})
    ro = np.flatnonzero(hol == o)
    nest[ro] = T[ro] @ w
    fold_w.append(w)
    print(f"held-out {HOLS[o]}: ref={info['ref_model']} t*={info['t_star']:+.5f} weights "
          + ", ".join(f"{MODELS[k]}={x:.4f}" for k, x in enumerate(w) if x > 0))
s = sc(nest)
p_ = ph(nest)
dif = p_ - m4_ph
print(f"INDEPENDENT nested MAE {s['mae']:.4f} day {s['day']:.4f} bias {s['bias']:+.3f} n {s['n']} | M4 {sc(m4)['mae']:.4f}"
      f" | pooled diff {s['mae'] - sc(m4)['mae']:+.4f}")
for h in range(6):
    print(f"  {HOLS[h]}: minimax {p_[h]:.4f}  M4 {m4_ph[h]:.4f}  diff {dif[h]:+.4f}")
print(f"mean of per-holiday diffs {dif.mean():+.4f}; wins {int((dif < 0).sum())}/6")

bp = pl.read_parquet(BUILDER)
# align builder file on (corridor, t)
bp = bp.sort(KEY)
assert bp.select(KEY).equals(J.select(KEY))
bh = bp["h_minimax_L1_min"].to_numpy()
print("max |independent - builder| prediction (h_minimax_L1_min):", float(np.abs(bh - nest).max()),
      "| builder col nested MAE", round(sc(bh)["mae"], 4))
bm4 = bp["M4_lgbm"].to_numpy()
print("builder M4 column == M4 tt (ff*exp):", float(np.abs(bm4 - m4).max()))

# sensitivity of the minimax answer to the stage-2 tolerance
for eps in (1e-9, 1e-5, 1e-3):
    pe = np.full(len(tt), np.nan)
    for o in range(6):
        w, _ = minimax_weights(ALL - {o}, eps=eps)
        ro = np.flatnonzero(hol == o)
        pe[ro] = T[ro] @ w
    print(f"eps {eps:g}: nested MAE {sc(pe)['mae']:.4f}")

# all-6 fit
w6, info6 = minimax_weights(ALL)
p6 = T @ w6
print("\nall-6 fit weights: " + ", ".join(f"{MODELS[k]}={x:.4f}" for k, x in enumerate(w6) if x > 0)
      + f" | in-sample MAE {sc(p6)['mae']:.4f} | per-holiday regret vs M4 "
      + " ".join(f"{k}={v:+.4f}" for k, v in info6["regret"].items()))
mem = [MODELS[k] for k in np.flatnonzero(w6 > 0)]
print("members", mem, "cost s", round(sum(cost[m] for m in mem), 3), {m: round(cost[m], 3) for m in mem})
memall = sorted({MODELS[k] for w in fold_w for k in np.flatnonzero(w > 0)})
print("union of members over outer folds", memall, "cost", round(sum(cost[m] for m in memall), 3))


# ------------------------------------------------------------------ 4. d_convex_L2_log + c (independent)
def l2log_w(F):
    r = np.flatnonzero(np.isin(hol, list(F)) & ok)
    A, b = y_hat[r], yv[r]
    best = None
    for x0 in (np.full(11, 1 / 11), np.eye(11)[iM4]):
        res = minimize(lambda w: float(np.mean((A @ w - b) ** 2)), x0, jac=lambda w: 2 * A.T @ (A @ w - b) / len(b),
                       method="SLSQP", bounds=[(0, 1)] * 11,
                       constraints=[{"type": "eq", "fun": lambda w: w.sum() - 1, "jac": lambda w: np.ones(11)}],
                       options={"ftol": 1e-16, "maxiter": 3000})
        if best is None or res.fun < best.fun:
            best = res
    w = np.clip(best.x, 0, None)
    w /= w.sum()
    B = ff[r] * np.exp(A @ w)
    rat = tt[r] / B
    o_ = np.argsort(rat, kind="stable")
    cw = np.cumsum(B[o_])
    c = float(rat[o_][np.searchsorted(cw, 0.5 * cw[-1])])
    return w, c


nd = np.full(len(tt), np.nan)
for o in range(6):
    w, c = l2log_w(ALL - {o})
    ro = np.flatnonzero(hol == o)
    nd[ro] = c * ff[ro] * np.exp(y_hat[ro] @ w)
sd = sc(nd)
pd_ = ph(nd)
print(f"\nINDEPENDENT d_convex_L2_log+c nested MAE {sd['mae']:.4f} (builder {sc(bp['d_convex_L2_log+c'].to_numpy())['mae']:.4f})"
      f" max|pred diff| {float(np.abs(nd - bp['d_convex_L2_log+c'].to_numpy()).max()):.2e}")
print("  per-holiday diff vs M4: " + " ".join(f"{d_:+.4f}" for d_ in pd_ - m4_ph)
      + f" | mean {np.mean(pd_ - m4_ph):+.4f} | wins {int((pd_ < m4_ph).sum())}/6")

# ------------------------------------------------------------------ 5. own bootstrap (date blocks within holiday)
dates = J[f"date__{ref}"].cast(pl.Utf8).to_numpy()
blk = np.array([f"{hol[i]}|{dates[i]}" for i in range(len(tt))])
okr = np.flatnonzero(ok)
ub, inv = np.unique(blk[okr], return_inverse=True)
bh_ = np.array([int(u.split("|")[0]) for u in ub])
cnt = np.bincount(inv)
e_v = np.bincount(inv, weights=np.abs(nest[okr] - tt[okr]))
e_4 = np.bincount(inv, weights=np.abs(m4[okr] - tt[okr]))
rng = np.random.default_rng(20261210)
B = 10000
D = np.empty(B)
for b_ in range(B):
    wts = np.zeros(len(ub))
    for h in range(6):
        ix = np.flatnonzero(bh_ == h)
        wts[ix] = np.bincount(rng.integers(0, len(ix), len(ix)), minlength=len(ix))
    D[b_] = (wts @ (e_v - e_4)) / (wts @ cnt)
print(f"\nbootstrap ({len(ub)} date blocks, {B} reps): dMAE {float((e_v.sum() - e_4.sum()) / cnt.sum()):+.4f} "
      f"CI95 [{np.quantile(D, .025):+.4f}, {np.quantile(D, .975):+.4f}] P(better) {np.mean(D < 0):.3f}")
# sign test on the 6 holidays (exact binomial, two-sided) for 4/6 wins
from math import comb
k = int((dif < 0).sum())
p_two = min(1.0, 2 * sum(comb(6, i) for i in range(max(k, 6 - k), 7)) / 64)
print(f"sign test: {k}/6 wins, two-sided p = {p_two:.3f}")
