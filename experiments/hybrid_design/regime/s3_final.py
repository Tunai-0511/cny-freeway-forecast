"""Final fit on all 6 holidays + fold stability + cost for chosen (pool/anchor, definition) designs.
usage: s3_final.py CONFIG DEFINITION [CONFIG DEFINITION ...]   CONFIG in {all11/global, all11/best, noM5/global, noM5/best}
For each design: nested result (recomputed), per-holiday vs M4, s and weights per outer fold, then s chosen by
LOHO over all 6 holidays, refit on all 6, printed as a models x regimes weight table."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np  # noqa: E402
import polars as pl  # noqa: E402
import rb_lib as R  # noqa: E402

d = R.load()
defs = R.regime_defs(d)
NO_M5 = [m for m in R.MODELS if m != "M5_lstm"]
CONF = {"all11/global": dict(), "all11/best": dict(anchor="best"),
        "noM5/global": dict(members=NO_M5), "noM5/best": dict(members=NO_M5, anchor="best"),
        "noM5M6/best": dict(members=[m for m in NO_M5 if m != "M6_moe"], anchor="best")}
m4 = d["P"][:, R.MODELS.index("M4_lgbm")]
m4_hol = R.per_holiday(m4, d)
N = len(d["tt"])
args = sys.argv[1:]
assert len(args) % 2 == 0 and args
summary = {}
for cfg, dn in zip(args[::2], args[1::2]):
    bl = R.Blender(d, defs, **CONF[cfg])
    names = [R.MODELS[c] for c in bl.cols]
    df = defs[dn]
    r = R.nested(bl, df)
    s = R.score(r["soft"], d)
    ph = R.per_holiday(r["soft"], d)
    tag = f"{cfg}|{dn}:soft"
    print(f"\n################ {tag} ################")
    print(f"nested MAE {s['mae']:.4f}  day {s['mae_day']:.4f}  bias {s['bias']:+.4f}  n {s['n']}  "
          f"beats M4 on {sum(ph[h] < m4_hol[h] for h in R.HOLS)}/6")
    print("  holiday     nested     M4_lgbm   diff")
    for h in R.HOLS:
        print(f"  {h:8s}  {ph[h]:8.4f}  {m4_hol[h]:8.4f}  {ph[h] - m4_hol[h]:+.4f}")
    # ---- stability across outer folds
    print("per outer fold (fit on the other 5): s, anchor, merged groups, final weights per regime (nonzero, %)")
    fold_w = {}
    for H in R.HOLS:
        fo = r["folds"][H]
        Wg, wg = np.array(fo["Wg"]), np.array(fo["wglob"])
        Wf = (1 - fo["s"]) * Wg + fo["s"] * wg[None, :]
        gmap = fo["gmap"]
        anc = [names[j] for j in np.nonzero(wg > 1e-6)[0]]
        print(f"  w/o {H}: s={fo['s']:.2f} anchor={anc if len(anc) < 4 else 'global blend'} groups={gmap}")
        for c in range(df["K"]):
            w = Wf[gmap[c]]
            fold_w.setdefault(df["labels"][c], []).append(w)
            print(f"      {df['labels'][c]:24s} " + ", ".join(f"{names[j]} {100 * w[j]:.0f}" for j in np.argsort(-w)
                                                          if w[j] > 0.005))
    print("weight range across the 6 outer folds (min-max, %), per regime:")
    for lab, ws in fold_w.items():
        ws = np.array(ws)
        print(f"  {lab:24s} " + ", ".join(f"{names[j]} {100 * ws[:, j].min():.0f}-{100 * ws[:, j].max():.0f}"
                                          for j in range(len(names)) if ws[:, j].max() > 0.005))
    # ---- final fit on all 6 holidays; s from LOHO over the 6 (each 5-holiday fit = an outer-fold fit)
    reg_h, glob_h = np.full(N, np.nan), np.full(N, np.nan)
    for H in R.HOLS:
        f = bl.fit(df, [h for h in R.HOLS if h != H])
        te = d["hol"] == H
        reg_h[te], glob_h[te], _ = bl.predict(df, f, te)
    msk = d["usable"] & ~np.isnan(d["tt"])
    curve = [float(np.abs((1 - x) * reg_h[msk] + x * glob_h[msk] - d["tt"][msk]).mean()) for x in R.S_GRID]
    s_fin = R.choose_s(curve)
    f = bl.fit(df, R.HOLS)
    Wf = (1 - s_fin) * f["Wg"] + s_fin * f["wglob"][None, :]
    anc = [names[j] for j in np.nonzero(f["wglob"] > 1e-6)[0]]
    print(f"FINAL (all 6 holidays): s={s_fin} (LOHO-6 curve min {min(curve):.4f} at s={s_fin}; s=0 {curve[0]:.4f}; "
          f"s=1 {curve[-1]:.4f}); anchor={anc if len(anc) < 4 else 'global blend'}; groups={f['gmap'].tolist()}")
    G = f["gmap"].max() + 1
    glabels = [" + ".join(df["labels"][c] for c in range(df["K"]) if f["gmap"][c] == g) for g in range(G)]
    used = [j for j in range(len(names)) if (Wf[:, j] > 1e-6).any()]
    head = f"  {'model':16s} " + " ".join(f"{gl[:16]:>16s}" for gl in glabels)
    print("final weights (%), models x regimes  [regime LP weight -> after shrinkage]:")
    print(head)
    for j in used:
        print(f"  {names[j]:16s} " + " ".join(f"{100 * f['Wg'][g, j]:6.1f} -> {100 * Wf[g, j]:5.1f} " for g in range(G)))
    print(f"  {'rows':16s} " + " ".join(f"{f['n_g'][g]:>16d}" for g in range(G)))
    print(f"  {'hard-switch pick':16s} " + " ".join(f"{names[f['best_g'][g]][:16]:>16s}" for g in range(G)))
    in_s = R.score((d["P"][:, bl.cols] * Wf[f["gmap"][df["codes"]]]).sum(1), d)
    print(f"  in-sample MAE of the final weights on the 6 holidays (optimistic): {in_s['mae']:.4f}")
    used_names = [names[j] for j in used]
    cost = sum(sum(d["cost"][m]) for m in used_names)
    union = sorted({names[j] for H in R.HOLS for j in range(len(names))
                    if ((1 - r['folds'][H]['s']) * np.array(r['folds'][H]['Wg'])
                        + r['folds'][H]['s'] * np.array(r['folds'][H]['wglob'])[None, :])[:, j].max() > 1e-6},
                   key=R.MODELS.index)
    cost_u = sum(sum(d["cost"][m]) for m in union)
    print(f"models with weight in final fit: {used_names}  cost {cost:.2f}s (fit+pred, sum over the 6 valid folds)")
    print(f"models with weight in any outer fold: {union}  cost {cost_u:.2f}s")
    summary[tag] = dict(nested=s, per_holiday=ph, s_final=s_fin, curve=curve, gmap=f["gmap"].tolist(),
                        group_labels=glabels, models=names, W_regime=f["Wg"].tolist(), w_anchor=f["wglob"].tolist(),
                        W_final=Wf.tolist(), n_g=f["n_g"].tolist(), used=used_names, cost=cost,
                        union=union, cost_union=cost_u, s_folds=[r["folds"][H]["s"] for H in R.HOLS])
    keyname = tag.replace("/", "_").replace("|", "__").replace(":", "_")
    d["frame"].with_columns(pl.Series("tt_hat", r["soft"]), pl.Series("tt_hat_M4", m4)).write_parquet(
        f"{R.OUT}/nested_{keyname}.parquet")
with open(f"{R.OUT}/final_{'_'.join(a.replace('/', '-') for a in args)}.json", "w") as fh:
    json.dump(summary, fh, ensure_ascii=False, indent=1, default=float)
