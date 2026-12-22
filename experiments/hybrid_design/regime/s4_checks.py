"""Checks for the recommended design (pool without M5_lstm, cong3 regimes, shrink toward the best single member):
 1) per-holiday: with vs without M5 (same anchor) -> is the gain only the 端午 fold?
 2) cost diagnostic: also drop M6_moe (pool of members costing < 5 s each)
 3) cluster bootstrap of the nested MAE difference vs M4_lgbm (resample days, and resample holidays)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np  # noqa: E402
import rb_lib as R  # noqa: E402

d = R.load()
defs = R.regime_defs(d)
m4 = d["P"][:, R.MODELS.index("M4_lgbm")]
m4_hol = R.per_holiday(m4, d)
NO_M5 = [m for m in R.MODELS if m != "M5_lstm"]
CHEAP = [m for m in R.MODELS if m not in ("M5_lstm", "M6_moe")]
pools = {"all11/best": dict(anchor="best"), "noM5/best": dict(members=NO_M5, anchor="best"),
         "noM5M6/best": dict(members=CHEAP, anchor="best")}
preds = {}
print(f"{'variant':26s} {'MAE':>7s} {'day':>7s} {'bias':>7s} beat  " + " ".join(f"{h:>8s}" for h in R.HOLS) + "   s per fold")
print(f"{'M4_lgbm':26s} {R.score(m4, d)['mae']:7.4f} {R.score(m4, d)['mae_day']:7.4f} {R.score(m4, d)['bias']:+7.3f}       "
      + " ".join(f"{m4_hol[h]:8.4f}" for h in R.HOLS))
for pn, kw in pools.items():
    bl = R.Blender(d, defs, **kw)
    for dn in ("global", "cong3"):
        r = R.nested(bl, defs[dn])
        nm = f"{pn}|{dn}:soft"
        preds[nm] = r["soft"]
        s = R.score(r["soft"], d)
        ph = R.per_holiday(r["soft"], d)
        print(f"{nm:26s} {s['mae']:7.4f} {s['mae_day']:7.4f} {s['bias']:+7.3f} {sum(ph[h] < m4_hol[h] for h in R.HOLS):4d}  "
              + " ".join(f"{ph[h]:8.4f}" for h in R.HOLS) + f"   {[r['folds'][H]['s'] for H in R.HOLS]}")
    if pn == "noM5M6/best":
        names = [R.MODELS[c] for c in bl.cols]
        f = bl.fit(defs["cong3"], R.HOLS)
        print("   cheap pool, all-6 regime LP weights (before shrinkage):")
        for g in range(f["gmap"].max() + 1):
            print("     ", defs["cong3"]["labels"][g], ", ".join(f"{names[j]} {100 * f['Wg'][g, j]:.0f}"
                                                         for j in np.argsort(-f["Wg"][g]) if f["Wg"][g, j] > 0.005))
        print(f"   cheap pool cost (fit+pred of all its members) {sum(sum(d['cost'][m]) for m in CHEAP):.2f}s")

# ---- cluster bootstrap of MAE(design) - MAE(M4) on the scored rows
rng = np.random.default_rng(20261210)
msk = d["usable"] & ~np.isnan(d["tt"])
day_id = np.unique(np.char.add(d["hol"].astype(str), d["frame"]["t"].dt.date().cast(str).to_numpy().astype(str)),
                   return_inverse=True)[1]
hol_id = np.unique(d["hol"], return_inverse=True)[1]
for nm in ["noM5/best|cong3:soft", "noM5/best|global:soft", "noM5M6/best|cong3:soft"]:
    diff = np.abs(preds[nm] - d["tt"]) - np.abs(m4 - d["tt"])
    for lab, cid in (("days", day_id), ("holidays", hol_id)):
        c = cid[msk]
        dm = diff[msk]
        K = c.max() + 1
        sums = np.bincount(c, weights=dm, minlength=K)
        cnts = np.bincount(c, minlength=K)
        bs = []
        for _ in range(4000):
            pick = rng.integers(0, K, K)
            bs.append(sums[pick].sum() / cnts[pick].sum())
        bs = np.array(bs)
        print(f"{nm:26s} MAE diff vs M4 {dm.mean():+.4f}; bootstrap over {K} {lab}: 95% CI "
              f"[{np.quantile(bs, 0.025):+.4f}, {np.quantile(bs, 0.975):+.4f}], P(diff>=0) {np.mean(bs >= 0):.3f}")
