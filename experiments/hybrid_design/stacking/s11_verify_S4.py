"""Independent re-implementation of S4 (cheap L2 convex mix shrunk toward M4) with plain loops and a different solver
(NNLS with a heavily weighted sum-to-one row instead of SLSQP), to check the nested-LOHO runner.

python -I s11_verify_S4.py
"""
import os

os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np  # noqa: E402
import polars as pl  # noqa: E402
from scipy.optimize import nnls  # noqa: E402

ROOT = "/home/nutc/ds-final-v2/data/preds"
CHEAP = ["B0_weekday", "B1_lookup_naive", "B1_lookup", "B1_lookup_norm", "M1a_ols_main", "M1b_ridge", "M2_knn",
         "M3_kmeans", "M4_lgbm"]
HOLS = ["2023中秋", "2023國慶", "2024元旦", "2024春節", "2024清明", "2024端午"]
LAMS = [0.0, 0.1, 0.2, 0.3, 0.5, 0.7, 1.0]

base = pl.read_parquet(f"{ROOT}/M4_lgbm.valid.parquet").sort("corridor", "t")
X = np.column_stack([pl.read_parquet(f"{ROOT}/{m}.valid.parquet").sort("corridor", "t")["y_hat"].to_numpy() for m in CHEAP])
y = base["y"].to_numpy().astype(float)
tt = base["tt"].to_numpy().astype(float)
ff = base["ff"].to_numpy().astype(float)
hol = base["hol_ref"].to_numpy()
hour = base["hour"].to_numpy()
ok = base["usable"].to_numpy() & ~np.isnan(tt) & ~np.isnan(y)
m4 = X[:, CHEAP.index("M4_lgbm")]


def mae(yhat, rows):
    r = rows & ok
    return np.abs(ff[r] * np.exp(yhat[r]) - tt[r]).mean()


def fit_convex(tr, wmode):
    w = np.ones(tr.sum()) if wmode == "1" else tt[tr] / tt[tr].mean()
    w = w / w.sum()
    Xt, yt = X[tr], y[tr]
    xm, ym = w @ Xt, w @ yt
    sw = np.sqrt(w)[:, None]
    A = (Xt - xm) * sw
    b = (yt - ym) * sw[:, 0]
    M = 1e3
    A2 = np.vstack([A, M * np.ones((1, X.shape[1]))])
    b2 = np.concatenate([b, [M]])
    beta, _ = nnls(A2, b2, maxiter=10000)
    beta = beta / beta.sum()
    return beta, ym - xm @ beta


def pred(beta, b0, lam, rows):
    return (1 - lam) * m4[rows] + lam * (X[rows] @ beta + b0)


nested = np.full(len(y), np.nan)
for h in HOLS:
    rest = [g for g in HOLS if g != h]
    best = (np.inf, None)
    for wm in ("1", "tt"):
        inner = {lam: np.full(len(y), np.nan) for lam in LAMS}
        for h2 in rest:
            tr = ok & (hol != h) & (hol != h2)
            beta, b0 = fit_convex(tr, wm)
            te = hol == h2
            for lam in LAMS:
                inner[lam][te] = pred(beta, b0, lam, te)
        for lam in LAMS:
            sc_ = mae(inner[lam], hol != h)
            if sc_ < best[0]:
                best = (sc_, (wm, lam))
    wm, lam = best[1]
    beta, b0 = fit_convex(ok & (hol != h), wm)
    te = hol == h
    nested[te] = pred(beta, b0, lam, te)
    print(f"outer {h}: chosen w={wm} lam={lam} (inner {best[0]:.3f}); held-out MAE {mae(nested, te):.3f} vs M4 {mae(m4, te):.3f}")
day = (hour >= 6) & (hour <= 21)
print(f"nested MAE {mae(nested, np.ones(len(y), bool)):.3f}  mae_day {mae(nested, day):.3f}  "
      f"bias {(ff[ok] * np.exp(nested[ok]) - tt[ok]).mean():+.3f}  (M4 {mae(m4, np.ones(len(y), bool)):.3f})  n {ok.sum()}")
