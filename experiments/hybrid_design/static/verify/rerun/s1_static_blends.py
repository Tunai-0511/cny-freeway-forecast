"""Static weighted blends of the 11 base models, evaluated with nested leave-one-holiday-out (LOHO).

Protocol
  outer: hold out holiday o; everything (member ranking, k, steps, weights, shrinkage, c) is fitted on the other 5.
  hyper-parameters (k, Caruana steps, shrinkage lam) are chosen by an inner LOHO over those 5 (fit on 4, predict
  the 5th, pooled inner MAE in minutes). Meta-selectors (sel_*) choose between variants by an inner LOHO in which
  each candidate again picks its own hyper-parameter by LOHO over 4 holidays (fits on 3) -> 3-level nesting.
  Fit rows = usable & tt not null; prediction for every row; score = pipeline/backtest.py score().
Engine (solvers, variants, LOHO) is in sb_engine.py.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
import polars as pl  # noqa: E402
from scipy.optimize import minimize  # noqa: E402

import sb_engine as E  # noqa: E402
from sb_common import HOLIDAYS, OUT_DIR, Data, per_holiday, score  # noqa: E402

T0 = time.perf_counter()
d = Data()
E.init(d)
M, ALL = d.M, E.ALL
V = E.build_variants()
FAMILY, DIAG, META = V["family"], V["diag"], V["meta"]
VARIANTS = V["refs"] + FAMILY + DIAG + META

iM4 = d.models.index("M4_lgbm")
m4 = d.T[:, iM4]
m4_ph = per_holiday(d, m4)
s_m4 = score(d, m4)
print(f"scorer check: M4_lgbm MAE {s_m4['mae']:.3f} (n={s_m4['n']})")

results, preds = {}, {}
for v in VARIANTS:
    t0 = time.perf_counter()
    pr, folds = E.nested(v)
    assert np.isfinite(pr).all()
    s = score(d, pr)
    ph = per_holiday(d, pr)
    beat = int(sum(a < b for a, b in zip(ph, m4_ph)))
    results[v.name] = {"kind": v.kind, "n_params": v.n_params, **s, "per_holiday": ph, "beats_m4": beat,
                       "folds": folds, "sec": time.perf_counter() - t0}
    preds[v.name] = pr
    print(f"{v.name:<24s} nested MAE {s['mae']:.4f}  day {s['mae_day']:.4f}  bias {s['bias']:+.3f}  "
          f"beats M4 on {beat}/6  [{time.perf_counter() - t0:5.1f}s]", flush=True)

# ----------------------------------------------------------------------------- report
print("\n=== nested LOHO results (pooled over the 6 held-out holidays, n=11076) ===")
print(f"{'variant':<24s} {'MAE':>7s} {'day':>7s} {'bias':>7s} {'vsM4':>7s} beat  "
      + " ".join(f"{h:>8s}" for h in HOLIDAYS))
for name, r in results.items():
    print(f"{name:<24s} {r['mae']:7.4f} {r['mae_day']:7.4f} {r['bias']:+7.3f} {r['mae'] - s_m4['mae']:+7.4f} "
          f"{r['beats_m4']:>3d}/6 " + " ".join(f"{x:8.3f}" for x in r["per_holiday"]))

print("\n=== hyper-parameters chosen in each outer fold (held-out order: " + ", ".join(HOLIDAYS) + ") ===")
for v in FAMILY + DIAG + META:
    row = []
    for f in results[v.name]["folds"]:
        ex = {k: (round(x, 4) if isinstance(x, float) else x) for k, x in f["extra"].items()}
        row.append(f"hp={f['hp']} {ex}" if (f["hp"] is not None or ex) else "-")
    print(f"{v.name:<24s} " + " | ".join(row))

print("\n=== effective weights per outer fold (blending space of each variant; columns = held-out holiday) ===")
for v in FAMILY + META:
    W = [f["weights"] for f in results[v.name]["folds"]]
    if any(w is None for w in W):
        continue
    W = np.array(W)
    print(f"-- {v.name}")
    for j, m in enumerate(d.models):
        if W[:, j].max() > 0:
            print(f"   {m:<16s} " + " ".join(f"{x:6.3f}" for x in W[:, j])
                  + f"   min {W[:, j].min():.3f} max {W[:, j].max():.3f} nonzero {int((W[:, j] > 0).sum())}/6")

print("\n=== final fit on all 6 holidays (hyper-parameter by LOHO over the 6) ===")
final = {}
for v in FAMILY + DIAG + META:
    hp, curve = E.select_hp(v, ALL)
    p = v.fitc(ALL)[hp]
    w = v.weights(p)
    mem = v.members(p)
    cost = sum(d.cost[m] for m in mem)
    insample = score(d, v.predict(p, np.arange(d.N)))
    final[v.name] = {"hp": hp, "weights": None if w is None else dict(zip(d.models, map(float, w))),
                     "extra": v.extra(p), "members": mem, "cost_sec": cost, "insample_mae": insample["mae"],
                     "loho6_curve": curve}
    wtxt = "" if w is None else ", ".join(f"{m}={x:.3f}" for m, x in zip(d.models, w) if x > 0)
    ex = {k: (round(x, 4) if isinstance(x, float) else x) for k, x in v.extra(p).items()}
    print(f"{v.name:<24s} hp={hp} {ex} cost {cost:.1f}s in-sample MAE {insample['mae']:.4f}\n    {wtxt}")
    if curve is not None:
        ks = list(curve)
        show = ks if len(ks) <= 11 else [k for k in ks if k <= 12 or k % 4 == 0]
        print("    LOHO-6 curve (MAE of fixed hp, weights refit per fold): "
              + " ".join(f"{k}:{curve[k]:.4f}" for k in show))

print("\nLP solves:", len(E.LP_LOG), "max |lp_obj - check| =",
      max(abs(x["lp_obj_mae"] - x["check_mae"]) for x in E.LP_LOG) if E.LP_LOG else None,
      "total LP sec", round(sum(x["sec"] for x in E.LP_LOG), 1))

# cross-check of the exact simplex least squares against SLSQP on the full data
r = d.rows(ALL, True)
w_ex = E.simplex_ls(d.L[r], d.y[r])
obj = lambda w: float(np.mean((d.L[r] @ w - d.y[r]) ** 2))  # noqa: E731
sl = minimize(obj, np.full(M, 1 / M), method="SLSQP", bounds=[(0, 1)] * M,
              constraints=[{"type": "eq", "fun": lambda w: w.sum() - 1}], options={"ftol": 1e-14, "maxiter": 1000})
print(f"simplex_ls check: exact obj {obj(w_ex):.8f}  SLSQP obj {obj(sl.x):.8f}  max|dw| {np.abs(w_ex - sl.x).max():.4f}")

# ----------------------------------------------------------------------------- save
out = d.frame.select("corridor", "t", "date", "hol_ref", "hour", "usable", "tt", "ff")
out = out.with_columns([pl.Series(n, p) for n, p in preds.items()])
out.write_parquet(OUT_DIR / "nested_preds.parquet")


def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(x) for k, x in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(x) for x in o]
    if isinstance(o, np.ndarray):
        return [float(x) for x in o]
    if isinstance(o, (np.floating, np.integer)):
        return o.item()
    return o


json.dump(_clean({"m4": {**s_m4, "per_holiday": m4_ph}, "results": results, "final": final,
                  "cost": d.cost, "fit_sec": d.fit_sec, "pred_sec": d.pred_sec,
                  "models": d.models, "holidays": HOLIDAYS}),
          open(OUT_DIR / "results.json", "w"), ensure_ascii=False, indent=1)
print(f"\nsaved {OUT_DIR / 'nested_preds.parquet'} and {OUT_DIR / 'results.json'}; total {time.perf_counter() - T0:.0f}s")
