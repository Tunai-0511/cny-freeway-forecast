"""Verifier check 2: independent re-implementation of S4 (L2 convex mix + intercept over the 9 cheap models,
shrunk toward M4_lgbm by lam; weight mode and lam chosen by inner LOHO), with an EXACT solver for the simplex-constrained
weighted least squares (enumerate every support set, solve the equality-constrained KKT system, keep feasible ones).
Shares no code with the stacking agent (no stackcommon / stackfw import).

Also: per-holiday paired differences vs M4, exact sign-flip test, anchor check (is M4 the best single model on every
5-holiday training set?), decomposition diagnostics, forward-in-time check.

python -I v2_s4_independent.py
"""
import itertools
import os
import pickle
import sys

sys.dont_write_bytecode = True
for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "POLARS_MAX_THREADS"):
    os.environ[k] = "8"
import numpy as np  # noqa: E402
import polars as pl  # noqa: E402

P = "/home/nutc/ds-final-v2/data/preds"
ALL = ["B0_weekday", "B1_lookup_naive", "B1_lookup", "B1_lookup_norm", "M1a_ols_main", "M1b_ridge",
       "M2_knn", "M3_kmeans", "M4_lgbm", "M5_lstm", "M6_moe"]
CHEAP = [m for m in ALL if m not in ("M5_lstm", "M6_moe")]
HOLS = ["2023中秋", "2023國慶", "2024元旦", "2024春節", "2024清明", "2024端午"]   # chronological
LAMS = [0.0, 0.1, 0.2, 0.3, 0.5, 0.7, 1.0]
WMODES = ["1", "tt"]
KEYS = ["corridor", "t"]

ref = pl.read_parquet(f"{P}/M4_lgbm.valid.parquet").sort(KEYS)
XA = np.column_stack([ref.select(KEYS).join(pl.read_parquet(f"{P}/{m}.valid.parquet").select(KEYS + ["y_hat"]), on=KEYS,
                                           how="left", maintain_order="left")["y_hat"].to_numpy() for m in ALL])
y = ref["y"].to_numpy().astype(float)
tt = ref["tt"].to_numpy().astype(float)
ff = ref["ff"].to_numpy().astype(float)
hour = ref["hour"].to_numpy()
hol = ref["hol_ref"].to_numpy()
ok = ref["usable"].to_numpy() & ~np.isnan(tt)
assert ok.sum() == 11076 and not np.isnan(y[ok]).any()
hi = np.array([HOLS.index(h) for h in hol])
iM4 = ALL.index("M4_lgbm")
m4 = XA[:, iM4]
day = (hour >= 6) & (hour <= 21)


def score(yh, rows=None):
    r = ok if rows is None else ok & rows
    e = ff[r] * np.exp(yh[r]) - tt[r]
    d = day[r]
    return np.abs(e).mean(), np.abs(e[d]).mean(), e.mean(), int(r.sum())


SUBSETS = {p: [np.array(s) for k in range(1, p + 1) for s in itertools.combinations(range(p), k)] for p in (9, 11)}


def simplex_wls(X, yv, w, intercept=True):
    """exact argmin_b sum w (y - b0 - X b)^2, b >= 0, sum b = 1 (b0 free if intercept)."""
    w = w / w.sum()
    if intercept:
        xm, ym = w @ X, w @ yv
        Xc, yc = X - xm, yv - ym
    else:
        xm, ym = np.zeros(X.shape[1]), 0.0
        Xc, yc = X, yv
    G = (Xc * w[:, None]).T @ Xc
    c = (Xc * w[:, None]).T @ yc
    p = X.shape[1]
    best = (np.inf, None)
    for S in SUBSETS[p]:
        k = len(S)
        K = np.zeros((k + 1, k + 1))
        K[:k, :k] = 2 * G[np.ix_(S, S)]
        K[:k, k] = 1
        K[k, :k] = 1
        rhs = np.concatenate([2 * c[S], [1.0]])
        sol = np.linalg.lstsq(K, rhs, rcond=None)[0]
        b = sol[:k]
        if (b < -1e-12).any() or abs(b.sum() - 1) > 1e-9:
            continue
        full = np.zeros(p)
        full[S] = np.clip(b, 0, None)
        full /= full.sum()
        obj = full @ G @ full - 2 * c @ full
        if obj < best[0] - 1e-15:
            best = (obj, full)
    beta = best[1]
    # KKT check: gradient on the support equal, off-support >= that value
    g = 2 * G @ beta - 2 * c
    on = beta > 1e-10
    lam_ = g[on].mean()
    assert np.allclose(g[on], lam_, atol=1e-8) and (g[~on] >= lam_ - 1e-8).all(), "KKT violated"
    b0 = float(ym - xm @ beta) if intercept else 0.0
    return beta, b0


def wvec(rows, mode):
    return np.ones(int(rows.sum())) if mode == "1" else tt[rows].copy()


def fit(tr, mode, members, intercept=True):
    return simplex_wls(XA[tr][:, members], y[tr], wvec(tr, mode), intercept)


def predict(st, rows, lam, members):
    beta, b0 = st
    return (1 - lam) * m4[rows] + lam * (XA[rows][:, members] @ beta + b0)


def nested(members, intercept=True, train_sets=None, label=""):
    """nested LOHO: outer i -> inner LOHO over the other holidays picks (w, lam); refit on them; predict i."""
    out = np.full(len(y), np.nan)
    picks = {}
    folds = range(6) if train_sets is None else train_sets.keys()
    for i in folds:
        tr_h = [h for h in range(6) if h != i] if train_sets is None else train_sets[i]
        cand = []
        for mode in WMODES:
            inner = {lam: np.full(len(y), np.nan) for lam in LAMS}
            for j in tr_h:
                tr = ok & np.isin(hi, tr_h) & (hi != j)
                assert not (tr & (hi == i)).any()
                st = fit(tr, mode, members, intercept)
                for lam in LAMS:
                    inner[lam][hi == j] = predict(st, hi == j, lam, members)
            for lam in LAMS:
                cand.append((score(inner[lam], np.isin(hi, tr_h))[0], mode, lam))
        best = min(cand, key=lambda t: t[0])            # first minimum in (w, lam) order, same as argmin
        srt = sorted(c[0] for c in cand)
        tr = ok & np.isin(hi, tr_h)
        assert not (tr & (hi == i)).any()
        st = fit(tr, best[1], members, intercept)
        out[hi == i] = predict(st, hi == i, best[2], members)
        picks[i] = (best[1], best[2], round(best[0], 4), round(srt[1] - srt[0], 5), st)
    return out, picks


def report(name, pred, picks, folds=range(6)):
    rows = np.isin(hi, list(folds))
    s = score(pred, rows)
    sm = score(m4, rows)
    print(f"\n== {name}: nested MAE {s[0]:.4f}  mae_day {s[1]:.4f}  bias {s[2]:+.4f}  n {s[3]}   "
          f"(M4 on same rows {sm[0]:.4f} / {sm[1]:.4f} / {sm[2]:+.4f})")
    d = []
    for i in folds:
        a, b = score(pred, hi == i)[0], score(m4, hi == i)[0]
        d.append(a - b)
        w, lam, inner, gap, st = picks[i]
        print(f"   {HOLS[i]}: nested {a:.3f}  M4 {b:.3f}  diff {a - b:+.3f}   picked w={w} lam={lam} (inner {inner:.4f}, "
              f"gap to 2nd {gap:.5f})")
    d = np.array(d)
    n = len(d)
    t = d.mean() / (d.std(ddof=1) / np.sqrt(n))
    flips = np.array(list(itertools.product([-1, 1], repeat=n)))
    means = (flips * np.abs(d)).mean(axis=1)
    p1 = (means <= d.mean() + 1e-12).mean()
    p2 = (np.abs(means) >= abs(d.mean()) - 1e-12).mean()
    print(f"   per-holiday diffs {np.round(d, 3).tolist()}  mean {d.mean():+.4f}  sd {d.std(ddof=1):.4f}  t {t:+.2f}  "
          f"wins {(d < 0).sum()}/{n}  exact sign-flip p one-sided {p1:.3f}, two-sided {p2:.3f}")
    return s, d


IDX_C = [ALL.index(m) for m in CHEAP]
IDX_A = list(range(11))

# ---------------------------------------------------------------- S4 reproduction
pred_s4, picks_s4 = nested(IDX_C)
s4, d4 = report("S4 independent (exact simplex solver)", pred_s4, picks_s4)
with open("/tmp/claude-1000/s/439792840054/scratchpad/hybrid/stacking/res/S4_l2_convex_shrunk_to_M4_cheap.pkl", "rb") as fh:
    r4 = pickle.load(fh)
# their row order: sorted by (corridor, t) as well (stackcommon.load sorts each file)
print(f"   max |my nested - their nested| (log y) = {np.nanmax(np.abs(pred_s4 - r4['nested'])):.2e};  "
      f"their reported nested MAE {r4['score']['mae']:.4f}")
print("   their per-fold picks:", r4["chosen_labels"])
for i in range(6):
    beta, b0 = picks_s4[i][4]
    lam = picks_s4[i][1]
    eff = {CHEAP[k]: round(lam * b, 4) for k, b in enumerate(beta) if b > 1e-6}
    eff["M4_lgbm"] = round(eff.get("M4_lgbm", 0) + 1 - lam, 4)
    print(f"   fold {HOLS[i]} effective weights {eff}  eff. intercept {lam * b0:+.4f}")

# final all-6 fit with w=1, lam=0.2 (their final choice)
beta, b0 = fit(ok, "1", IDX_C)
print("\nfinal all-6 fit (w=1): convex mix", {CHEAP[k]: round(b, 4) for k, b in enumerate(beta) if b > 1e-6},
      f"intercept {b0:+.4f}")
# LOHO-6 grid for the final-hyperparameter claim
loho = []
for mode in WMODES:
    preds = {lam: np.full(len(y), np.nan) for lam in LAMS}
    for i in range(6):
        st = fit(ok & (hi != i), mode, IDX_C)
        for lam in LAMS:
            preds[lam][hi == i] = predict(st, hi == i, lam, IDX_C)
    for lam in LAMS:
        loho.append((score(preds[lam])[0], mode, lam))
print("LOHO-6 grid (MAE, w, lam):", [(round(a, 4), b, c) for a, b, c in sorted(loho)[:4]])

# ---------------------------------------------------------------- S2 (all 11 models) reproduction
pred_s2, picks_s2 = nested(IDX_A)
report("S2 independent (all 11 models)", pred_s2, picks_s2)

# ---------------------------------------------------------------- anchor check: best single model on each training set
print("\n== anchor check: best single base model by pooled MAE on the 5 training holidays of each outer fold")
for i in range(6):
    maes = {m: score(XA[:, k], hi != i)[0] for k, m in enumerate(ALL)}
    top = sorted(maes.items(), key=lambda t: t[1])[:3]
    print(f"   outer {HOLS[i]}: " + ", ".join(f"{m} {v:.3f}" for m, v in top))

# ---------------------------------------------------------------- decomposition diagnostics (nested too)
pred_noint, picks_noint = nested(IDX_C, intercept=False)
report("S4 without intercept (pure mixing, no shift)", pred_noint, picks_noint)
# shift-only analogue: M4 + lam * (mean residual), lam by inner LOHO (same grid) -> isolates the de-biasing part
out = np.full(len(y), np.nan)
pk = {}
for i in range(6):
    cand = []
    for mode in WMODES:
        inner = {lam: np.full(len(y), np.nan) for lam in LAMS}
        for j in range(6):
            if j in (i,):
                continue
            tr = ok & (hi != i) & (hi != j)
            w = wvec(tr, mode)
            b = float((w / w.sum()) @ (y[tr] - m4[tr]))
            for lam in LAMS:
                inner[lam][hi == j] = m4[hi == j] + lam * b
        for lam in LAMS:
            cand.append((score(inner[lam], hi != i)[0], mode, lam))
    best = min(cand, key=lambda t: t[0])
    tr = ok & (hi != i)
    w = wvec(tr, best[1])
    b = float((w / w.sum()) @ (y[tr] - m4[tr]))
    out[hi == i] = m4[hi == i] + best[2] * b
    srt = sorted(c[0] for c in cand)
    pk[i] = (best[1], best[2], round(best[0], 4), round(srt[1] - srt[0], 5), None)
report("M4 + lam * mean log residual (shift only, nested)", out, pk)

# ---------------------------------------------------------------- forward-in-time check (meta-weights only from earlier holidays)
fw_sets = {k: list(range(k)) for k in range(2, 6)}
pred_fw, picks_fw = nested(IDX_C, train_sets=fw_sets)
report("S4 forward-in-time (train on earlier validation holidays only; inner LOHO among them)", pred_fw, picks_fw,
       folds=list(fw_sets))
