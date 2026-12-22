"""Nested LOHO evaluation of regime-wise convex blends (soft, inner-LOHO shrinkage s), the s=0 version
(no shrinkage, diagnostic), the hard switch (single best model per regime), and an auto-select variant that
picks definition + kind + s inside each outer fold by inner LOHO only. Writes nested_preds.parquet,
nested_results.json and prints every number used in the report."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np  # noqa: E402
import polars as pl  # noqa: E402
import rb_lib as R  # noqa: E402

T0 = time.perf_counter()
d = R.load()
defs = R.regime_defs(d)
M = len(R.MODELS)
iM4 = R.MODELS.index("M4_lgbm")

# ---------------------------------------------------------------- scorer check (reference values)
ref = {
    "M4_lgbm": d["P"][:, iM4],
    "ENS": d["ff"] * np.exp((d["yh"]["M4_lgbm"] + d["yh"]["M6_moe"] + d["yh"]["B1_lookup_norm"]) / 3),
    "B1_lookup_norm": d["P"][:, R.MODELS.index("B1_lookup_norm")],
}
print("== scorer check (11,076 scored rows expected) ==")
for k, v in ref.items():
    s = R.score(v, d)
    print(f"  {k:16s} MAE {s['mae']:.4f}  day {s['mae_day']:.4f}  bias {s['bias']:+.4f}  n {s['n']}")
m4_hol = R.per_holiday(ref["M4_lgbm"], d)

# ---------------------------------------------------------------- nested LOHO for every definition
bl = R.Blender(d, defs)
res = {}
for name, df in defs.items():
    t = time.perf_counter()
    res[name] = R.nested(bl, df)
    print(f"  nested {name:12s} done in {time.perf_counter() - t:5.1f}s (LPs so far {bl.n_lp})")

# ---------------------------------------------------------------- auto-select (definition, kind, s) per outer fold
N = len(d["tt"])
auto = np.full(N, np.nan)
auto_pick = {}
for H in R.HOLS:
    cands = []
    for name in defs:
        f = res[name]["folds"][H]
        cands.append((f["inner_soft"], name, "soft", f["s"]))
        cands.append((f["inner_hard"], name, "hard", None))
    best = min(cands, key=lambda c: (c[0], c[1], c[2]))
    te = d["hol"] == H
    auto[te] = res[best[1]][best[2]][te]
    auto_pick[H] = dict(inner_mae=best[0], definition=best[1], kind=best[2], s=best[3])


# ---------------------------------------------------------------- final fits on all 6 holidays
def final_fit(name):
    """s chosen by LOHO over the 6 holidays (fits on 5 = the outer-fold fits), then refit on all 6."""
    df = defs[name]
    reg_h, glob_h = np.full(N, np.nan), np.full(N, np.nan)
    for H in R.HOLS:
        f = bl.fit(df, [h for h in R.HOLS if h != H])
        te = d["hol"] == H
        reg_h[te], glob_h[te], _ = bl.predict(df, f, te)
    m = d["usable"] & ~np.isnan(d["tt"])
    curve = [float(np.abs((1 - s) * reg_h[m] + s * glob_h[m] - d["tt"][m]).mean()) for s in R.S_GRID]
    s = R.choose_s(curve)
    f = bl.fit(df, R.HOLS)
    Wf = (1 - s) * f["Wg"] + s * f["wglob"][None, :]
    return dict(s=s, curve=curve, gmap=f["gmap"], n_g=f["n_g"], Wg=f["Wg"], wglob=f["wglob"], Wfinal=Wf,
                best_g=f["best_g"], mae_g=f["mae_g"])


finals = {name: final_fit(name) for name in defs}


def used_models_soft(W):
    return sorted({R.MODELS[j] for j in range(M) if (W[:, j] > 1e-6).any()}, key=R.MODELS.index)


def cost_of(models):
    return float(sum(sum(d["cost"][m]) for m in models))


# ---------------------------------------------------------------- variant table
variants = []


def add(vname, pred, desc, n_params, used_final, used_union):
    s = R.score(pred, d)
    ph = R.per_holiday(pred, d)
    beats = sum(ph[h] < m4_hol[h] for h in R.HOLS)
    variants.append(dict(name=vname, description=desc, nested_mae=s["mae"], nested_mae_day=s["mae_day"],
                         nested_bias=s["bias"], n=s["n"], per_holiday=ph, holidays_beating_m4=beats,
                         n_params=n_params, used_final=used_final, cost_final=cost_of(used_final),
                         used_union=used_union, cost_union=cost_of(used_union)))


for name, df in defs.items():
    r, fz = res[name], finals[name]
    G = int(fz["gmap"].max() + 1)
    # union over outer folds of the models that actually received weight in the held-out prediction
    un_soft, un_s0, un_hard = set(), set(), set()
    for H in R.HOLS:
        fo = r["folds"][H]
        Wg, wg = np.array(fo["Wg"]), np.array(fo["wglob"])
        un_soft |= set(used_models_soft((1 - fo["s"]) * Wg + fo["s"] * wg[None, :]))
        un_s0 |= set(used_models_soft(Wg))
        un_hard |= {R.MODELS[j] for j in fo["best_g"]}
    srt = lambda s: sorted(s, key=R.MODELS.index)  # noqa: E731
    if name == "global":
        add("global:soft", r["soft"], "one convex L1 blend for all rows (no regimes)", M - 1,
            used_models_soft(fz["Wg"]), srt(un_soft))
        add("global:hard", r["hard"], "single model with lowest training MAE (no mixing)", 1,
            [R.MODELS[fz["best_g"][0]]], srt(un_hard))
        continue
    add(f"{name}:soft", r["soft"], f"convex L1 blend per {name} regime, shrunk to global by inner-LOHO s",
        G * (M - 1) + (M - 1) + 1, used_models_soft(fz["Wfinal"]), srt(un_soft))
    add(f"{name}:soft_s0", r["soft0"], f"convex L1 blend per {name} regime, no shrinkage (s=0)",
        G * (M - 1), used_models_soft(fz["Wg"]), srt(un_s0))
    add(f"{name}:hard", r["hard"], f"hard switch: best single model per {name} regime", G,
        srt({R.MODELS[j] for j in fz["best_g"]}), srt(un_hard))
add("auto:select", auto, "per outer fold: definition+kind+s chosen by inner LOHO among all of the above",
    None, [], [])

print(f"\n== nested LOHO results (pooled over 6 held-out holidays; {variants[0]['n']} scored rows) ==")
print(f"  {'variant':22s} {'MAE':>7s} {'day':>7s} {'bias':>7s} {'beatM4':>6s} {'params':>6s}  "
      + " ".join(f"{h:>8s}" for h in R.HOLS))
print(f"  {'M4_lgbm (reference)':22s} {R.score(ref['M4_lgbm'], d)['mae']:7.4f} "
      f"{R.score(ref['M4_lgbm'], d)['mae_day']:7.4f} {R.score(ref['M4_lgbm'], d)['bias']:+7.3f} {'':>6s} {'':>6s}  "
      + " ".join(f"{m4_hol[h]:8.4f}" for h in R.HOLS))
for v in sorted(variants, key=lambda v: v["nested_mae"]):
    print(f"  {v['name']:22s} {v['nested_mae']:7.4f} {v['nested_mae_day']:7.4f} {v['nested_bias']:+7.3f} "
          f"{v['holidays_beating_m4']:6d} {str(v['n_params']):>6s}  "
          + " ".join(f"{v['per_holiday'][h]:8.4f}" for h in R.HOLS))

print("\n== auto-select picks per outer fold (chosen with inner LOHO only) ==")
for H, p in auto_pick.items():
    print(f"  held-out {H}: {p['definition']}:{p['kind']} s={p['s']} inner MAE {p['inner_mae']:.4f}")

print("\n== inner-LOHO shrinkage s per outer fold (soft variants) and merged groups ==")
for name in defs:
    if name == "global":
        continue
    ss = [res[name]["folds"][H]["s"] for H in R.HOLS]
    ng = [len(set(res[name]["folds"][H]["gmap"])) for H in R.HOLS]
    print(f"  {name:12s} s per fold {ss}  groups per fold {ng}  final s(all-6 LOHO)={finals[name]['s']} "
          f"final groups {int(finals[name]['gmap'].max() + 1)}")

print("\n== inner-LOHO MAE per outer fold: best soft vs best hard per definition ==")
for H in R.HOLS:
    row = " ".join(f"{n}:{res[n]['folds'][H]['inner_soft']:.3f}/{res[n]['folds'][H]['inner_hard']:.3f}"
                   for n in defs)
    print(f"  {H}: {row}")

# ---------------------------------------------------------------- save
out = d["frame"].with_columns(*[pl.Series(f"{nm}:{k}", res[nm][k]) for nm in defs for k in ("soft", "soft0", "hard")],
                              pl.Series("auto:select", auto), pl.Series("M4_lgbm", ref["M4_lgbm"]))
out.write_parquet(f"{R.OUT}/nested_preds.parquet")


def js(x):
    if isinstance(x, np.ndarray):
        return x.tolist()
    if isinstance(x, (np.floating, np.integer)):
        return x.item()
    raise TypeError(type(x))


with open(f"{R.OUT}/nested_results.json", "w") as fh:
    json.dump(dict(models=R.MODELS, holidays=R.HOLS, s_grid=R.S_GRID, m4_per_holiday=m4_hol,
                   reference={k: R.score(v, d) for k, v in ref.items()}, variants=variants, auto_pick=auto_pick,
                   folds={n: res[n]["folds"] for n in defs},
                   finals={n: {k: v for k, v in finals[n].items()} for n in defs},
                   labels={n: defs[n]["labels"] for n in defs},
                   cost={m: d["cost"][m] for m in R.MODELS}),
              fh, default=js, ensure_ascii=False, indent=1)
print(f"\nLPs solved: {bl.n_lp}; total {time.perf_counter() - T0:.1f}s")
