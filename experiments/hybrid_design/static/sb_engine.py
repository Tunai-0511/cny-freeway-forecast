"""Engine for the static-blend study: exact solvers, blend variants, nested LOHO machinery.

Call init(Data()) first. Every fit uses only rows of the holidays in the frozenset F it is given
(usable & tt not null); predictions are made for any rows. Fits are cached per (variant, F).
"""
import time

import numpy as np
import scipy.sparse as sp
from scipy.optimize import linprog

from sb_common import HOLIDAYS

d = None
TT = None
M = None
ALL = frozenset(range(len(HOLIDAYS)))
_CACHE = {}
LP_LOG = []


def init(data):
    global d, TT, M
    d, TT, M = data, data.tt, data.M
    _CACHE.clear()


# ----------------------------------------------------------------------------- solvers
def wmedian(r, w):
    """argmin_c sum_i w_i |c - r_i| (lower weighted median)."""
    o = np.argsort(r, kind="stable")
    cw = np.cumsum(w[o])
    return float(r[o][np.searchsorted(cw, 0.5 * cw[-1])])


def l1_lp(T, tt, simplex=True):
    """min sum e  s.t.  e >= T w - tt,  e >= tt - T w,  w >= 0  (+ sum w = 1 if simplex). Exact LP (HiGHS)."""
    n, m = T.shape
    c = np.r_[np.zeros(m), np.ones(n)]
    Ts, eye = sp.csr_matrix(T), sp.identity(n, format="csr")
    A_ub = sp.vstack([sp.hstack([Ts, -eye]), sp.hstack([-Ts, -eye])], format="csr")
    b_ub = np.r_[tt, -tt]
    kw = {}
    if simplex:
        kw = {"A_eq": sp.csr_matrix(np.r_[np.ones(m), np.zeros(n)][None, :]), "b_eq": np.array([1.0])}
    t0 = time.perf_counter()
    res = linprog(c, A_ub=A_ub, b_ub=b_ub, bounds=(0, None), method="highs", **kw)
    assert res.status == 0, res.message
    w = res.x[:m].copy()
    w[w < 1e-10] = 0.0
    if simplex:
        w /= w.sum()
    LP_LOG.append({"n": n, "sec": time.perf_counter() - t0, "lp_obj_mae": res.fun / n,
                   "check_mae": float(np.abs(T @ w - tt).mean())})
    return w


def robust_l1_lp(T, tt, groups, ref_mae, mode):
    """Convex weights (w >= 0, sum w = 1), L1 in minutes, with per-holiday guards against a reference model.
    mode "safe":    min pooled MAE  s.t.  MAE_h(w) <= ref_mae[h] for every fitting holiday h
    mode "minimax": min max_h (MAE_h(w) - ref_mae[h]); ties broken by a second LP that minimises pooled MAE
                    subject to every holiday keeping that optimal regret (+1e-7)."""
    n, m = T.shape
    ug = np.unique(groups)
    Ts, eye = sp.csr_matrix(T), sp.identity(n, format="csr")
    A_e = sp.vstack([sp.hstack([Ts, -eye]), sp.hstack([-Ts, -eye])], format="csr")   # e >= |T w - tt|
    G = sp.csr_matrix((np.concatenate([np.full((groups == g).sum(), 1.0 / (groups == g).sum()) for g in ug]),
                       (np.concatenate([np.full((groups == g).sum(), k) for k, g in enumerate(ug)]),
                        np.concatenate([np.flatnonzero(groups == g) for g in ug]))), shape=(len(ug), n))
    ref = np.array([ref_mae[g] for g in ug])
    A_eq_w = np.r_[np.ones(m), np.zeros(n)]

    def solve(extra_t, cap):
        # variables [w, e] (+ t if extra_t)
        nt = 1 if extra_t else 0
        Z = lambda r: sp.csr_matrix((r, nt))  # noqa: E731
        A_ub = sp.vstack([sp.hstack([A_e, Z(2 * n)]),
                          sp.hstack([sp.csr_matrix((len(ug), m)), G, -sp.csr_matrix(np.ones((len(ug), nt)))])],
                         format="csr")
        b_ub = np.r_[tt, -tt, cap]
        c = np.r_[np.zeros(m), np.zeros(n) if extra_t else np.ones(n) / n, np.ones(nt)]
        bounds = [(0, None)] * (m + n) + [(None, None)] * nt
        r = linprog(c, A_ub=A_ub, b_ub=b_ub, A_eq=sp.csr_matrix(np.r_[A_eq_w, np.zeros(nt)][None, :]),
                    b_eq=np.array([1.0]), bounds=bounds, method="highs")
        assert r.status == 0, r.message
        return r

    t0 = time.perf_counter()
    if mode == "safe":
        r = solve(False, ref)
    else:
        t_star = solve(True, ref).x[-1]
        r = solve(False, ref + t_star + 1e-7)
    w = r.x[:m].copy()
    w[w < 1e-10] = 0.0
    w /= w.sum()
    LP_LOG.append({"n": n, "sec": time.perf_counter() - t0, "lp_obj_mae": float(np.abs(T @ w - tt).mean()),
                   "check_mae": float(np.abs(T @ w - tt).mean())})
    return w


def simplex_ls(A, b):
    """Exact min ||A w - b||^2 s.t. w >= 0, sum w = 1: enumerate supports, solve the equality-constrained
    least squares on each support, keep the best feasible one (the optimum's support is among them)."""
    n, m = A.shape
    G, g = A.T @ A / n, A.T @ b / n
    best_obj, best_w = np.inf, None
    for mask in range(1, 1 << m):
        S = [j for j in range(m) if mask >> j & 1]
        k = len(S)
        K = np.zeros((k + 1, k + 1))
        K[:k, :k] = G[np.ix_(S, S)]
        K[:k, k] = 1.0
        K[k, :k] = 1.0
        sol = np.linalg.lstsq(K, np.r_[g[S], 1.0], rcond=None)[0]
        wS = sol[:k]
        if (wS < -1e-12).any() or abs(wS.sum() - 1) > 1e-8:
            continue
        w = np.zeros(m)
        w[S] = np.clip(wS, 0, None)
        w /= w.sum()
        obj = w @ G @ w - 2 * g @ w
        if obj < best_obj - 1e-15:
            best_obj, best_w = obj, w
    return best_w


# ----------------------------------------------------------------------------- variants
class V:
    grid = (None,)
    kind = ""
    n_params = 0

    def fitc(self, F):
        key = (self.name, F)
        if key not in _CACHE:
            _CACHE[key] = self.fit(F)
        return _CACHE[key]

    def weights(self, p):
        return None

    def extra(self, p):
        return {}

    def members(self, p):
        w = self.weights(p)
        return [] if w is None else [d.models[j] for j in np.flatnonzero(w > 0)]


class Fixed(V):
    def __init__(self, m):
        self.name, self.m, self.kind = m, m, "single model (reference)"

    def fit(self, F):
        return {None: d.models.index(self.m)}

    def predict(self, p, rows):
        return d.T[rows, p]

    def weights(self, p):
        w = np.zeros(M)
        w[p] = 1.0
        return w


class TopK(V):
    """Equal-weight mean / median of the k models with the lowest MAE on the fitting holidays."""

    def __init__(self, name, agg, space, grid=None, kind="", n_params=1):
        self.name, self.agg, self.space, self.kind, self.n_params = name, agg, space, kind, n_params
        self.grid = tuple(grid) if grid else tuple(range(1, 12))

    def fit(self, F):
        r = d.rows(F, True)
        mae = np.abs(d.T[r] - TT[r][:, None]).mean(0)
        order = np.argsort(mae, kind="stable")
        return {k: tuple(int(j) for j in order[:k]) for k in self.grid}

    def predict(self, p, rows):
        cols = list(p)
        X = (d.L if self.space == "log" else d.T)[np.ix_(rows, cols)]
        z = X.mean(1) if self.agg == "mean" else np.median(X, 1)
        return d.ff[rows] * np.exp(z) if self.space == "log" else z

    def weights(self, p):
        w = np.zeros(M)
        w[list(p)] = 1.0 / len(p)
        return w


class L1LP(V):
    def __init__(self, name, simplex, kind="", n_params=10):
        self.name, self.simplex, self.kind, self.n_params = name, simplex, kind, n_params

    def fit(self, F):
        r = d.rows(F, True)
        return {None: l1_lp(d.T[r], TT[r], self.simplex)}

    def predict(self, p, rows):
        return d.T[rows] @ p

    def weights(self, p):
        return p

    def extra(self, p):
        return {"sum_w": float(p.sum())}


class RobustL1(V):
    """Convex L1 blend in minutes guarded per fitting holiday against the best single model on those holidays."""

    def __init__(self, name, mode, kind="", n_params=10):
        self.name, self.mode, self.kind, self.n_params = name, mode, kind, n_params

    def fit(self, F):
        r = d.rows(F, True)
        j = int(np.argmin(np.abs(d.T[r] - TT[r][:, None]).mean(0)))
        g = d.hol[r]
        ref = {h: float(np.abs(d.T[r[g == h], j] - TT[r[g == h]]).mean()) for h in np.unique(g)}
        return {None: robust_l1_lp(d.T[r], TT[r], g, ref, self.mode)}

    def predict(self, p, rows):
        return d.T[rows] @ p

    def weights(self, p):
        return p


class L2Log(V):
    def __init__(self, name, kind="", n_params=10):
        self.name, self.kind, self.n_params = name, kind, n_params

    def fit(self, F):
        r = d.rows(F, True)
        return {None: simplex_ls(d.L[r], d.y[r])}

    def predict(self, p, rows):
        return d.ff[rows] * np.exp(d.L[rows] @ p)

    def weights(self, p):
        return p


class Caruana(V):
    """Greedy forward selection with replacement (Caruana et al. 2004): start empty, add the model that gives
    the lowest MAE (minutes) of the running average on the fitting rows; weight = count / steps."""

    def __init__(self, name, space, steps=40, kind="", n_params=11):
        self.name, self.space, self.kind, self.n_params = name, space, kind, n_params
        self.grid = tuple(range(1, steps + 1))

    def fit(self, F):
        r = d.rows(F, True)
        tt, ff = TT[r], d.ff[r]
        P = d.T[r] if self.space == "min" else d.L[r]
        cnt, s_sum, path = np.zeros(M), np.zeros(len(r)), {}
        for s in self.grid:
            best_e, best_j = np.inf, None
            for j in range(M):
                b = (s_sum + P[:, j]) / s
                e = np.abs((b if self.space == "min" else ff * np.exp(b)) - tt).mean()
                if e < best_e - 1e-12:
                    best_e, best_j = e, j
            cnt[best_j] += 1
            s_sum += P[:, best_j]
            path[s] = cnt / s
        return path

    def predict(self, p, rows):
        return d.T[rows] @ p if self.space == "min" else d.ff[rows] * np.exp(d.L[rows] @ p)

    def weights(self, p):
        return p


class Shrink(V):
    """w(lam) = (1 - lam) * w_base + lam * onehot(best single model on the fitting holidays), lam by inner LOHO.
    Base must be a variant without its own hyper-parameter whose weights live in its blending space."""

    def __init__(self, name, base, lams=tuple(np.round(np.arange(0, 1.0001, 0.1), 2)), kind="", n_params=11):
        self.name, self.base, self.kind, self.n_params = name, base, kind, n_params
        self.grid = tuple(float(x) for x in lams)
        self.space = "min" if isinstance(base, L1LP) else "log"

    def fit(self, F):
        wb = self.base.fitc(F)[None]
        r = d.rows(F, True)
        e = np.zeros(M)
        e[int(np.argmin(np.abs(d.T[r] - TT[r][:, None]).mean(0)))] = 1.0
        return {lam: (1 - lam) * wb + lam * e for lam in self.grid}

    def predict(self, p, rows):
        return d.T[rows] @ p if self.space == "min" else d.ff[rows] * np.exp(d.L[rows] @ p)

    def weights(self, p):
        return p


class WithC(V):
    """prediction = c * base blend (minutes); c = argmin L1 on the fitting holidays = weighted median of tt/B."""

    def __init__(self, base, kind=""):
        self.base, self.name, self.grid = base, base.name + "+c", base.grid
        self.kind = kind or (base.kind + " + bias factor c")
        self.n_params = base.n_params + 1

    def fit(self, F):
        path, r, out = self.base.fitc(F), d.rows(F, True), {}
        for hp, p in path.items():
            B = self.base.predict(p, r)
            out[hp] = (p, wmedian(TT[r] / B, B))
        return out

    def predict(self, p, rows):
        return p[1] * self.base.predict(p[0], rows)

    def weights(self, p):
        return self.base.weights(p[0])

    def extra(self, p):
        return {"c": p[1], **self.base.extra(p[0])}

    def members(self, p):
        return self.base.members(p[0])


class Select(V):
    """Choose one candidate variant by LOHO over the fitting holidays (each candidate picks its own
    hyper-parameter by LOHO inside each of those folds), then refit it on all fitting holidays."""

    def __init__(self, name, cands, kind=""):
        self.name, self.cands, self.kind = name, cands, kind
        self.n_params = 1 + max(c.n_params for c in cands)

    def fit(self, F):
        sc = {}
        for c in self.cands:
            errs = []
            for h in sorted(F):
                rh = d.rows([h], True)
                errs.append(np.abs(fit_select_predict(c, F - {h}, rh)[0] - TT[rh]))
            sc[c.name] = float(np.concatenate(errs).mean())
        best = min(self.cands, key=lambda c: (sc[c.name], self.cands.index(c)))
        hp, _ = select_hp(best, F)
        return {None: (best, best.fitc(F)[hp], hp, sc)}

    def predict(self, p, rows):
        return p[0].predict(p[1], rows)

    def weights(self, p):
        return p[0].weights(p[1])

    def extra(self, p):
        return {"chosen": p[0].name, "chosen_hp": p[2], **p[0].extra(p[1])}

    def members(self, p):
        return p[0].members(p[1])


# ----------------------------------------------------------------------------- LOHO machinery
def select_hp(v, F):
    """hyper-parameter by LOHO over the holidays in F (pooled MAE in minutes); ties -> earlier grid value."""
    if len(v.grid) == 1:
        return v.grid[0], None
    err = {hp: [] for hp in v.grid}
    for h in sorted(F):
        path, rh = v.fitc(F - {h}), d.rows([h], True)
        for hp in v.grid:
            err[hp].append(np.abs(v.predict(path[hp], rh) - TT[rh]))
    mae = {hp: float(np.concatenate(err[hp]).mean()) for hp in v.grid}
    return min(v.grid, key=lambda hp: (mae[hp], v.grid.index(hp))), mae


def fit_select_predict(v, F, rows):
    hp, curve = select_hp(v, F)
    p = v.fitc(F)[hp]
    return v.predict(p, rows), hp, p, curve


def nested(v, outer=None):
    """Outer LOHO. Returns predictions for every row of the held-out holidays and per-fold details."""
    out, folds = np.full(d.N, np.nan), []
    for o in (sorted(ALL) if outer is None else outer):
        ro = d.rows([o])                     # every row of the held-out holiday (usable or not)
        pr, hp, p, curve = fit_select_predict(v, ALL - {o}, ro)
        out[ro] = pr
        folds.append({"held_out": HOLIDAYS[o], "hp": hp, "weights": v.weights(p), "extra": v.extra(p),
                      "members": v.members(p), "inner_curve": curve})
    return out, folds


def build_variants():
    A = TopK("a_topk_mean_log", "mean", "log", kind="(a) equal-weight mean in log space of the top-k models "
             "(ranked by MAE on the fitting holidays), k by inner LOHO")
    A2 = TopK("a2_topk_mean_min", "mean", "min", kind="(a') same as (a) but averaged in minutes")
    B1 = TopK("b_median_all_log", "median", "log", grid=(11,), kind="(b) median of all 11 models in log space",
              n_params=0)
    B2 = TopK("b_topk_median_log", "median", "log",
              kind="(b) median in log space of the top-k models, k by inner LOHO")
    C = L1LP("c_convex_L1_min", simplex=True, kind="(c) convex weights minimizing L1 in minutes (exact LP)")
    D = L2Log("d_convex_L2_log", kind="(d) convex weights minimizing squared error in log space, then exp")
    E1 = Caruana("e_caruana_min", "min", kind="(e) Caruana greedy selection with replacement, blend in minutes, "
                 "steps (1-40) by inner LOHO")
    E2 = Caruana("e_caruana_log", "log", kind="(e') Caruana greedy selection with replacement, blend in log "
                 "space, steps (1-40) by inner LOHO")
    BASES = [A, A2, B1, B2, C, D, E1, E2]
    WITHC = [WithC(v) for v in BASES]
    FNN = L1LP("f_nonneg_L1_min", simplex=False, n_params=11,
               kind="(f) w >= 0 only (no sum-to-1), L1 in minutes (exact LP): weights absorb the scale")
    SEL_AE_C = WithC(Select("sel_a_to_e", BASES, kind="best of (a)-(e) chosen by inner LOHO"),
                     kind="(f) best of (a)-(e) chosen by inner LOHO inside each outer fold, + bias factor c")
    G1 = Shrink("g_shrink_L1_min", C, kind="(g, extra) (c) shrunk toward the best single model on the fitting "
                "holidays: w = (1-lam) w_c + lam e_best, lam in {0,.1,..,1} by inner LOHO")
    G2 = Shrink("g_shrink_L2_log", D, kind="(g, extra) (d) shrunk toward the best single model (log space), "
                "lam by inner LOHO")
    H1 = RobustL1("h_safe_L1_min", "safe", kind="(h, extra) convex L1 blend in minutes that may not be worse than "
                  "the best single model (on the fitting holidays) on ANY fitting holiday; exact LP")
    H2 = RobustL1("h_minimax_L1_min", "minimax", kind="(h, extra) convex L1 blend in minutes minimising the worst "
                  "per-holiday regret vs the best single model on the fitting holidays; exact LP (2 stages)")
    EXTRA = [G1, G2, WithC(G1), WithC(G2), H1, H2]
    FAMILY = BASES + WITHC + [FNN, SEL_AE_C] + EXTRA
    SEL_ALL = Select("sel_all", FAMILY, kind="meta: whole static-blend family; the variant itself is chosen by "
                     "inner LOHO inside each outer fold (honest estimate of 'pick the best blend by LOHO')")
    M4C = WithC(Fixed("M4_lgbm"), kind="diagnostic, NOT a blend: M4_lgbm alone x bias factor c")
    return {"refs": [Fixed(m) for m in d.models], "family": FAMILY, "diag": [M4C], "meta": [SEL_ALL]}
