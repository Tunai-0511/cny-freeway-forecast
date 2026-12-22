"""Regime-wise (per-situation) convex blends of the 11 trained models.

Shared code: loading + key checks, the project scorer (minutes), regime definitions built only from
information known before the holiday, neighbour merging (>= MIN_ROWS usable rows per regime in every
training set), the L1-in-minutes convex LP, and nested leave-one-holiday-out with inner LOHO.
Reads only data/preds/*.valid.parquet (no ENS, no gates) and allowed columns of data/model_table.parquet.
"""
import os

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "POLARS_MAX_THREADS"):
    os.environ[_k] = "8"

import numpy as np  # noqa: E402
import polars as pl  # noqa: E402
from scipy import sparse  # noqa: E402
from scipy.optimize import linprog  # noqa: E402

BASE = "/home/nutc/ds-final-v2"
PRED_DIR = f"{BASE}/data/preds"
OUT = "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/regime/verify/rerun"
MODELS = ["B0_weekday", "B1_lookup_naive", "B1_lookup", "B1_lookup_norm", "M1a_ols_main", "M1b_ridge",
          "M2_knn", "M3_kmeans", "M4_lgbm", "M5_lstm", "M6_moe"]
HOLS = ["2023中秋", "2023國慶", "2024元旦", "2024春節", "2024清明", "2024端午"]
KEY = ["corridor", "t"]
SHARED = ["date", "hour", "hol_ref", "pos_key", "y", "tt", "ff", "usable"]
CTX = ["direction", "rel_start", "rel_end"]          # calendar / corridor facts, known in advance
MIN_ROWS = 500
S_GRID = np.round(np.linspace(0.0, 1.0, 21), 4)     # shrinkage toward the global blend


# ----------------------------------------------------------------------------------------------- data
def load():
    base, th, yh, cost = None, {}, {}, {}
    for m in MODELS:
        p = pl.read_parquet(f"{PRED_DIR}/{m}.valid.parquet")
        assert p.height == 11328, (m, p.height)
        assert p.select(pl.struct(KEY).is_unique().all()).item(), m
        if base is None:
            base = p.select(KEY + SHARED).sort(["hol_ref"] + KEY)
        assert p.join(base, on=KEY, how="anti").height == 0, m
        j = base.join(p.select(KEY + SHARED + ["y_hat", "tt_hat"]), on=KEY, how="left", suffix="_m",
                      maintain_order="left")
        assert j.height == base.height and j.select(KEY).equals(base.select(KEY)), m
        for c in SHARED:
            assert j[c].eq_missing(j[c + "_m"]).all(), (m, c)
        assert j["y_hat"].null_count() == 0 and j["tt_hat"].null_count() == 0, m
        yh[m] = j["y_hat"].to_numpy().astype(np.float64)
        th[m] = j["tt_hat"].to_numpy().astype(np.float64)
        assert p["fit_sec"].n_unique() == 1 and p["pred_sec"].n_unique() == 1
        cost[m] = (float(p["fit_sec"][0]), float(p["pred_sec"][0]))
    ctx = pl.read_parquet(f"{BASE}/data/model_table.parquet", columns=KEY + CTX)
    d = base.join(ctx, on=KEY, how="left", maintain_order="left")
    assert d.height == base.height and d.select(KEY).equals(base.select(KEY))
    assert sum(d[c].null_count() for c in CTX) == 0
    assert d["usable"].null_count() == 0
    data = dict(
        frame=d.select(KEY + ["hol_ref", "hour", "usable", "tt", "ff"]),
        hol=d["hol_ref"].to_numpy(),
        hour=d["hour"].to_numpy().astype(np.int64),
        tt=d["tt"].cast(pl.Float64).to_numpy(),
        ff=d["ff"].cast(pl.Float64).to_numpy(),
        usable=d["usable"].to_numpy().astype(bool),
        direction=d["direction"].to_numpy(),
        rel_start=d["rel_start"].to_numpy().astype(np.int64),
        rel_end=d["rel_end"].to_numpy().astype(np.int64),
        P=np.column_stack([th[m] for m in MODELS]),       # tt_hat in minutes, N x M
        yh=yh, cost=cost,
    )
    data["fit"] = data["usable"] & ~np.isnan(data["tt"])   # rows used to fit (usable, target present)
    return data


def score(tt_hat, data, rows=None):
    """Same as pipeline/backtest.py score(): usable & tt & tt_hat present; minutes."""
    m = data["usable"] & ~np.isnan(data["tt"]) & ~np.isnan(tt_hat)
    if rows is not None:
        m = m & rows
    e = tt_hat[m] - data["tt"][m]
    h = data["hour"][m]
    day = (h >= 6) & (h <= 21)
    return dict(mae=float(np.abs(e).mean()), mae_day=float(np.abs(e[day]).mean()), bias=float(e.mean()),
                n=int(m.sum()))


def per_holiday(tt_hat, data):
    return {h: score(tt_hat, data, data["hol"] == h)["mae"] for h in HOLS}


# -------------------------------------------------------------------------------------------- regimes
def _chain(K):
    return [[j for j in (i - 1, i + 1) if 0 <= j < K] for i in range(K)]


def _two_way(Ka, la, lb):
    """cell = a*2 + b (a ordered, b = direction S/N). Merge along a inside the same direction."""
    K = Ka * 2
    adj = [[(a2 * 2 + b) for a2 in (a - 1, a + 1) if 0 <= a2 < Ka] for a in range(Ka) for b in range(2)]
    labels = [f"{la[a]} & {lb[b]}" for a in range(Ka) for b in range(2)]
    return K, adj, labels


def regime_defs(data):
    r = np.exp(data["yh"]["B1_lookup_norm"])                  # congestion predicted in advance
    cong3 = np.searchsorted([1.1, 1.3], r, side="right")
    cong4 = np.searchsorted([1.1, 1.3, 1.6], r, side="right")
    hour4 = data["hour"] // 6
    dir2 = np.where(data["direction"] == "S", 0, 1)
    rs, re = data["rel_start"], data["rel_end"]
    pos3 = np.where(rs <= 0, 0, np.where(re >= 0, 2, 1))     # pre-days+day1 / middle / last day+post-days
    pos5 = np.select([rs < 0, rs == 0, re > 0, re == 0], [0, 1, 4, 3], default=2)
    L = dict(
        cong3=["r<1.1", "1.1<=r<1.3", "r>=1.3"],
        cong4=["r<1.1", "1.1<=r<1.3", "1.3<=r<1.6", "r>=1.6"],
        hour4=["h0-5", "h6-11", "h12-17", "h18-23"],
        dir2=["S(home)", "N(return)"],
        pos3=["pre+day1", "middle", "last+post"],
        pos5=["pre", "day1", "middle", "last", "post"],
    )
    defs = {"global": dict(codes=np.zeros(len(r), np.int64), K=1, adj=[[]], labels=["all"])}
    for name, codes in [("cong3", cong3), ("cong4", cong4), ("hour4", hour4), ("pos3", pos3), ("pos5", pos5)]:
        K = len(L[name])
        defs[name] = dict(codes=codes.astype(np.int64), K=K, adj=_chain(K), labels=L[name])
    defs["dir2"] = dict(codes=dir2.astype(np.int64), K=2, adj=[[1], [0]], labels=L["dir2"])
    for a in ["cong3", "pos3", "hour4"]:
        Ka = len(L[a])
        K, adj, labels = _two_way(Ka, L[a], L["dir2"])
        defs[f"{a}_dir2"] = dict(codes=(defs[a]["codes"] * 2 + dir2).astype(np.int64), K=K, adj=adj,
                                 labels=labels)
    for k, v in defs.items():
        v["name"] = k
    return defs


def merge_cells(counts, adj, min_rows=MIN_ROWS):
    """Return cell -> group id. Repeatedly merge the smallest group (< min_rows) into its smaller
    neighbouring group (adjacency from the regime's natural order); fall back to the smallest other group."""
    K = len(counts)
    grp = list(range(K))
    while True:
        gids = sorted(set(grp))
        if len(gids) == 1:
            break
        gc = {g: sum(counts[c] for c in range(K) if grp[c] == g) for g in gids}
        small = [g for g in gids if gc[g] < min_rows]
        if not small:
            break
        g = min(small, key=lambda x: (gc[x], x))
        cells = [c for c in range(K) if grp[c] == g]
        nb = {grp[n] for c in cells for n in adj[c]} - {g}
        if not nb:
            nb = set(gids) - {g}
        h = min(nb, key=lambda x: (gc[x], x))
        grp = [h if x == g else x for x in grp]
    uniq = sorted(set(grp))
    return np.array([uniq.index(x) for x in grp], np.int64)


# ------------------------------------------------------------------------------------------------- LP
def l1_blend_primal(P, y, simplex=True):
    """min sum |y - P w|  s.t. w >= 0 (and sum w = 1 when simplex). Primal LP (slow; kept for checking)."""
    n, M = P.shape
    c = np.concatenate([np.zeros(M), np.ones(2 * n)])
    I = sparse.identity(n, format="csr")
    A = sparse.hstack([sparse.csr_matrix(P), I, -I], format="csr")
    b = y.astype(np.float64)
    if simplex:
        A = sparse.vstack([A, sparse.csr_matrix(np.r_[np.ones(M), np.zeros(2 * n)][None, :])], format="csr")
        b = np.append(b, 1.0)
    res = linprog(c, A_eq=A, b_eq=b, bounds=(0, None), method="highs")
    assert res.status == 0, res.message
    w = np.maximum(res.x[:M], 0.0)
    if simplex:
        w = w / w.sum()
    return w


def l1_blend(P, y, simplex=True):
    """Same LP solved through its dual (11 constraints instead of n; ~40x faster, identical solution):
    max y'l + mu  s.t. P'l + mu*1 <= 0, -1 <= l <= 1.  w = -(marginals of the M constraints)."""
    n, M = P.shape
    y = y.astype(np.float64)
    if simplex:
        c = np.r_[-y, -1.0]
        A = np.hstack([P.T, np.ones((M, 1))])
        bounds = [(-1, 1)] * n + [(None, None)]
    else:
        c = -y
        A = P.T
        bounds = [(-1, 1)] * n
    res = linprog(c, A_ub=A, b_ub=np.zeros(M), bounds=bounds, method="highs")
    assert res.status == 0, res.message
    w = np.maximum(-res.ineqlin.marginals, 0.0)
    if simplex:
        w = w / w.sum()
    l1 = np.abs(y - P @ w).sum()
    assert abs(l1 - (-res.fun)) <= 1e-6 * max(1.0, l1), (l1, -res.fun)   # strong duality = primal optimum
    return w


class Blender:
    """Caches fits by (definition, training-holiday set): nested LOHO over 6 holidays only ever trains on
    22 distinct sets (15 four-holiday, 6 five-holiday, 1 six-holiday)."""

    def __init__(self, data, defs, simplex=True, members=None, topk=None, anchor="global"):
        """members: fixed member list (default all 11). topk: inside each training set keep only the k members
        with the lowest training MAE (member selection fitted in-fold). anchor: shrink regime weights toward
        'global' (the global convex blend, the specified design) or 'best' (the single member with the lowest
        training MAE)."""
        self.d = data
        self.gdef = defs["global"]
        self.simplex = simplex
        self.topk = topk
        self.anchor = anchor
        self.cols = np.arange(len(MODELS)) if members is None else np.array([MODELS.index(m) for m in members])
        self.P = data["P"][:, self.cols]
        self.cache = {}
        self.n_lp = 0

    def _lp(self, rows, keep):
        self.n_lp += 1
        w = np.zeros(self.P.shape[1])
        w[keep] = l1_blend(self.P[rows][:, keep], self.d["tt"][rows], self.simplex)
        return w

    def fit(self, defn, train_hols):
        key = (defn["name"], frozenset(train_hols))
        if key in self.cache:
            return self.cache[key]
        d = self.d
        tr = d["fit"] & np.isin(d["hol"], list(train_hols))
        mae_all = np.abs(self.P[tr] - d["tt"][tr, None]).mean(0)          # training MAE of each member
        order = np.argsort(mae_all, kind="stable")
        keep = np.sort(order[: self.topk]) if self.topk else np.arange(self.P.shape[1])
        counts = np.bincount(defn["codes"][tr], minlength=defn["K"])
        gmap = merge_cells(counts, defn["adj"])
        G = gmap.max() + 1
        M = self.P.shape[1]
        Wg = np.zeros((G, M))
        best_g = np.zeros(G, np.int64)
        n_g = np.zeros(G, np.int64)
        mae_g = np.zeros((G, M))
        for g in range(G):
            rows = tr & np.isin(defn["codes"], np.where(gmap == g)[0])
            n_g[g] = rows.sum()
            Wg[g] = self._lp(rows, keep)
            mae_g[g] = np.abs(self.P[rows] - d["tt"][rows, None]).mean(0)
            best_g[g] = int(np.argmin(mae_g[g]))
        if self.anchor == "best":
            wglob = np.zeros(M)
            wglob[order[0]] = 1.0
        elif defn["name"] == "global":
            wglob = Wg[0]
        else:
            wglob = self.fit(self.gdef, train_hols)["Wg"][0]
        f = dict(gmap=gmap, Wg=Wg, best_g=best_g, n_g=n_g, mae_g=mae_g, wglob=wglob, counts=counts,
                 keep=keep, mae_all=mae_all)
        self.cache[key] = f
        return f

    def predict(self, defn, f, rows):
        g = f["gmap"][defn["codes"][rows]]
        Pr = self.P[rows]
        reg = (Pr * f["Wg"][g]).sum(1)
        glob = Pr @ f["wglob"]
        hard = Pr[np.arange(len(g)), f["best_g"][g]]
        return reg, glob, hard


def choose_s(curve):
    """argmin of the inner-LOHO MAE curve; ties -> larger s (more shrinkage = simpler)."""
    mn = min(curve)
    return float(max(s for s, v in zip(S_GRID, curve) if v <= mn + 1e-12))


def nested(bl, defn, hols=HOLS):
    """Nested LOHO. Returns held-out predictions (soft with inner-chosen s, soft s=0, hard) and per-fold info."""
    d = bl.d
    N = len(d["tt"])
    soft, soft0, hard = (np.full(N, np.nan) for _ in range(3))
    folds = {}
    for H in hols:
        T = [h for h in hols if h != H]
        ireg, iglob, ihard = (np.full(N, np.nan) for _ in range(3))
        for j in T:
            f = bl.fit(defn, [h for h in T if h != j])
            te = d["hol"] == j
            ireg[te], iglob[te], ihard[te] = bl.predict(defn, f, te)
        m = d["usable"] & ~np.isnan(d["tt"]) & np.isin(d["hol"], T)
        curve = [float(np.abs((1 - s) * ireg[m] + s * iglob[m] - d["tt"][m]).mean()) for s in S_GRID]
        s_star = choose_s(curve)
        inner_hard = float(np.abs(ihard[m] - d["tt"][m]).mean())
        f = bl.fit(defn, T)
        te = d["hol"] == H
        reg, glob, hd = bl.predict(defn, f, te)
        soft[te] = (1 - s_star) * reg + s_star * glob
        soft0[te] = reg
        hard[te] = hd
        folds[H] = dict(s=s_star, inner_curve=curve, inner_soft=min(curve), inner_hard=inner_hard,
                        gmap=f["gmap"].tolist(), n_g=f["n_g"].tolist(), Wg=f["Wg"].tolist(),
                        wglob=f["wglob"].tolist(), best_g=f["best_g"].tolist())
    return dict(soft=soft, soft0=soft0, hard=hard, folds=folds)
