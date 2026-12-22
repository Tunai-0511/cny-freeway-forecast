"""Verifier: independent re-implementation of the regime-wise convex blend with nested LOHO.

Own loader + key/column checks, own regime coding (np.where instead of searchsorted), own neighbour merging,
PRIMAL L1 LP (w, u+, u-) with HiGHS instead of the agent's dual, own nested loop, and the project scorer
pipeline/backtest.py score() exec'd from its source text (no import => no __pycache__ written in the project).
Only reads data/preds/*.valid.parquet and pipeline/backtest.py.
"""
import os

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "POLARS_MAX_THREADS"):
    os.environ[_k] = "8"
import ast  # noqa: E402
import json  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402

import numpy as np  # noqa: E402
import polars as pl  # noqa: E402
from scipy import sparse  # noqa: E402
from scipy.optimize import linprog  # noqa: E402

BASE = "/home/nutc/ds-final-v2"
V = "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/regime/verify"
MODELS = ["B0_weekday", "B1_lookup_naive", "B1_lookup", "B1_lookup_norm", "M1a_ols_main", "M1b_ridge",
          "M2_knn", "M3_kmeans", "M4_lgbm", "M5_lstm", "M6_moe"]
HOLS = ["2023中秋", "2023國慶", "2024元旦", "2024春節", "2024清明", "2024端午"]
K2 = ["corridor", "t"]
SH = ["date", "hour", "hol_ref", "pos_key", "y", "tt", "ff", "usable"]

# ------------------------------------------------------------------ project scorer, verbatim from source
src = open(f"{BASE}/pipeline/backtest.py", encoding="utf-8").read()
ns = {"pl": pl}
for node in ast.parse(src).body:
    if (isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "DAY_HOURS" for t in node.targets)) or \
            (isinstance(node, ast.FunctionDef) and node.name == "score"):
        exec(compile(ast.Module([node], []), "backtest.py", "exec"), ns)
proj_score = ns["score"]
assert ns["DAY_HOURS"] == (6, 21)

# ------------------------------------------------------------------ load + alignment checks
frames = {m: pl.read_parquet(f"{BASE}/data/preds/{m}.valid.parquet") for m in MODELS}
base = frames["M4_lgbm"].select(K2 + SH).sort(K2)
assert base.height == 11328 and base.select(pl.struct(K2).n_unique()).item() == 11328
for m, p in frames.items():
    q = p.sort(K2)
    assert q.height == 11328, m
    assert q.select(K2).equals(base.select(K2)), m                       # identical key set and order
    for c in SH:
        a, b = q[c], base[c]
        same = (a.is_null() & b.is_null()) | (a == b).fill_null(False)
        assert same.all(), (m, c)                                          # identical shared column
    assert q["y_hat"].is_null().sum() == 0 and q["tt_hat"].is_null().sum() == 0, m
    assert np.isfinite(q["tt_hat"].to_numpy()).all() and np.isfinite(q["y_hat"].to_numpy()).all(), m
    # tt_hat really is ff*exp(y_hat)
    assert np.allclose(q["tt_hat"].to_numpy(), q["ff"].to_numpy() * np.exp(q["y_hat"].to_numpy()), rtol=1e-9), m
    frames[m] = q
print("alignment: 11 files, 11328 rows each, identical (corridor,t) keys and identical", SH)
print("hol_ref values:", sorted(base["hol_ref"].unique().to_list()))

hol = base["hol_ref"].to_numpy()
tt = base["tt"].cast(pl.Float64).to_numpy()
usable = base["usable"].to_numpy().astype(bool)
scored = usable & np.isfinite(tt)
P = np.column_stack([frames[m]["tt_hat"].to_numpy() for m in MODELS]).astype(np.float64)
YH = {m: frames[m]["y_hat"].to_numpy().astype(np.float64) for m in MODELS}
N = len(tt)
print("rows", N, "scored", int(scored.sum()), "usable", int(usable.sum()), "tt null", int(base["tt"].null_count()))


def psc(pred):
    """project scorer on a full-length prediction vector."""
    return proj_score(base.with_columns(pl.Series("tt_hat", pred)))


def psc_hol(pred):
    return {r["hol_ref"]: r["mae"] for r in
            proj_score(base.with_columns(pl.Series("tt_hat", pred)), by=["hol_ref"]).to_dicts()}


# ------------------------------------------------------------------ reference values
iM4 = MODELS.index("M4_lgbm")
ens = base["ff"].to_numpy() * np.exp((YH["M4_lgbm"] + YH["M6_moe"] + YH["B1_lookup_norm"]) / 3.0)
for nm, pr in [("M4_lgbm", P[:, iM4]), ("ENS(recomputed)", ens), ("B1_lookup_norm", P[:, MODELS.index("B1_lookup_norm")])]:
    s = psc(pr)
    print(f"  {nm:16s} MAE {s['mae']:.4f} day {s['mae_day']:.4f} bias {s['bias']:+.4f} n {s['n']}")
m4_hol = psc_hol(P[:, iM4])

# ------------------------------------------------------------------ regimes (own coding)
r = np.exp(YH["B1_lookup_norm"])
CODES = {
    "cong3": np.where(r < 1.1, 0, np.where(r < 1.3, 1, 2)),
    "cong4": np.where(r < 1.1, 0, np.where(r < 1.3, 1, np.where(r < 1.6, 2, 3))),
    "global": np.zeros(N, int),
}


def merge_chain(counts, min_rows=500):
    groups = [[k] for k in range(len(counts))]
    cnt = lambda g: sum(counts[k] for k in g)  # noqa: E731
    while len(groups) > 1:
        small = [i for i, g in enumerate(groups) if cnt(g) < min_rows]
        if not small:
            break
        i = min(small, key=lambda i: (cnt(groups[i]), i))
        j = min([x for x in (i - 1, i + 1) if 0 <= x < len(groups)], key=lambda x: (cnt(groups[x]), x))
        lo, hi = sorted((i, j))
        groups[lo] = groups[lo] + groups[hi]
        del groups[hi]
    return groups


# ------------------------------------------------------------------ primal L1 convex LP
N_LP = [0]


def l1_convex(Pm, y):
    n, M = Pm.shape
    c = np.r_[np.zeros(M), np.ones(2 * n)]
    I = sparse.identity(n, format="csr")
    A = sparse.vstack([sparse.hstack([sparse.csr_matrix(Pm), I, -I]),
                       sparse.hstack([sparse.csr_matrix(np.ones((1, M))), sparse.csr_matrix((1, 2 * n))])]).tocsr()
    res = linprog(c, A_eq=A, b_eq=np.r_[y, 1.0], bounds=(0, None), method="highs")
    assert res.status == 0, res.message
    N_LP[0] += 1
    w = np.clip(res.x[:M], 0, None)
    w = w / w.sum()
    return w


CACHE = {}


def fit(train, members, dname, anchor):
    key = (frozenset(train), tuple(members), dname, anchor)
    if key in CACHE:
        return CACHE[key]
    cols = [MODELS.index(m) for m in members]
    Pm = P[:, cols]
    tr = scored & np.isin(hol, list(train))
    codes = CODES[dname]
    K = codes.max() + 1
    counts = [int((tr & (codes == k)).sum()) for k in range(K)]
    groups = merge_chain(counts)
    cell2g = np.zeros(K, int)
    W = []
    for gi, cells in enumerate(groups):
        cell2g[cells] = gi
        rows = tr & np.isin(codes, cells)
        W.append(l1_convex(Pm[rows], tt[rows]))
    W = np.array(W)
    mae = np.abs(Pm[tr] - tt[tr, None]).mean(0)
    if anchor == "best":
        wa = np.zeros(len(cols))
        wa[int(np.argmin(mae))] = 1.0
    else:  # global convex blend of the pool on the same training set
        wa = fit(train, members, "global", "best")["W"][0] if dname != "global" else W[0]
    f = dict(cols=cols, W=W, cell2g=cell2g, groups=groups, wa=wa, mae=mae, counts=counts, train=frozenset(train))
    CACHE[key] = f
    return f


def predict(f, dname, rows):
    Pm = P[rows][:, f["cols"]]
    g = f["cell2g"][CODES[dname][rows]]
    reg = np.einsum("ij,ij->i", Pm, f["W"][g])
    return reg, Pm @ f["wa"]


S_GRID = np.round(np.arange(21) * 0.05, 2)


def nested(members, dname, anchor):
    pred, pred0 = np.full(N, np.nan), np.full(N, np.nan)
    info = {}
    for H in HOLS:
        T = [h for h in HOLS if h != H]
        ireg, ianc = np.full(N, np.nan), np.full(N, np.nan)
        for j in T:
            tr_set = [h for h in T if h != j]
            assert H not in tr_set and j not in tr_set
            f = fit(tr_set, members, dname, anchor)
            rows = hol == j
            ireg[rows], ianc[rows] = predict(f, dname, rows)
        m = scored & np.isin(hol, T)
        assert not (m & (hol == H)).any()
        curve = [float(np.abs((1 - s) * ireg[m] + s * ianc[m] - tt[m]).mean()) for s in S_GRID]
        best = min(curve)
        s_star = float(max(s for s, v in zip(S_GRID, curve) if v <= best + 1e-12))
        f = fit(T, members, dname, anchor)
        assert H not in f["train"]
        rows = hol == H
        reg, anc = predict(f, dname, rows)
        pred[rows] = (1 - s_star) * reg + s_star * anc
        pred0[rows] = reg
        info[H] = dict(s=s_star, groups=f["groups"], anchor=[members[k] for k in np.nonzero(f["wa"] > 1e-6)[0]],
                       W=np.round(f["W"], 4).tolist())
    return pred, pred0, info


NO_M5 = [m for m in MODELS if m != "M5_lstm"]
designs = {
    "noM5/best|cong3:soft": (NO_M5, "cong3", "best"),
    "noM5/best|cong4:soft": (NO_M5, "cong4", "best"),
    "all11/global|cong4:soft": (MODELS, "cong4", "global"),
    "all11/global|cong3:soft": (MODELS, "cong3", "global"),
    "noM5M6/best|cong3:soft": ([m for m in NO_M5 if m != "M6_moe"], "cong3", "best"),
}
out = {}
saved = base.select(K2 + ["hol_ref"])
t0 = time.perf_counter()
for nm, (mem, dn, anc) in designs.items():
    pred, pred0, info = nested(mem, dn, anc)
    assert np.isfinite(pred).all()
    s = psc(pred)
    ph = psc_hol(pred)
    diffs = {h: ph[h] - m4_hol[h] for h in HOLS}
    out[nm] = dict(nested=s, per_holiday=ph, diff_vs_m4=diffs, mean_diff=float(np.mean(list(diffs.values()))),
                   wins=sum(d < 0 for d in diffs.values()), s=[info[h]["s"] for h in HOLS],
                   groups=[info[h]["groups"] for h in HOLS], anchor=[info[h]["anchor"] for h in HOLS])
    saved = saved.with_columns(pl.Series(nm, pred))
    print(f"\n{nm}: nested MAE {s['mae']:.4f} day {s['mae_day']:.4f} bias {s['bias']:+.4f} n {s['n']} "
          f"wins {out[nm]['wins']}/6 mean per-holiday diff {out[nm]['mean_diff']:+.4f}  ({time.perf_counter() - t0:.0f}s, LPs {N_LP[0]})")
    print(f"   s per fold {out[nm]['s']}  groups {[len(g) for g in out[nm]['groups']]}  anchor {out[nm]['anchor'][0] if anc == 'best' else 'global blend'}")
    for h in HOLS:
        print(f"   {h:8s} {ph[h]:8.4f}  M4 {m4_hol[h]:8.4f}  diff {diffs[h]:+.4f}")
    sys.stdout.flush()

saved.with_columns(pl.Series("M4_lgbm", P[:, iM4])).write_parquet(f"{V}/indep_preds.parquet")
with open(f"{V}/indep_results.json", "w") as fh:
    json.dump(dict(out=out, m4_per_holiday=m4_hol), fh, ensure_ascii=False, indent=1, default=float)
print("\ndone", f"{time.perf_counter() - t0:.0f}s")
