"""Verifier: how much does the post-hoc pool choice (drop M5_lstm, anchor = best member) matter?
Re-does model/pool selection INSIDE the outer loop with inner LOHO only (agent's own nested() code), over
several candidate sets, plus paired per-holiday tests of the recommended design vs M4_lgbm."""
import itertools
import sys

sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/regime/verify/rerun")
import numpy as np  # noqa: E402
from scipy import stats  # noqa: E402
import rb_lib as R  # noqa: E402

d = R.load()
defs = R.regime_defs(d)
NO_M5 = [m for m in R.MODELS if m != "M5_lstm"]
m4 = d["P"][:, R.MODELS.index("M4_lgbm")]
m4h = R.per_holiday(m4, d)
configs = {"all11/global": dict(), "all11/best": dict(anchor="best"),
           "noM5/global": dict(members=NO_M5), "noM5/best": dict(members=NO_M5, anchor="best")}
cand, inner = {}, {}
for cfg, kw in configs.items():
    bl = R.Blender(d, defs, **kw)
    for dn, df in defs.items():
        r = R.nested(bl, df)
        cand[f"{cfg}|{dn}:soft"] = r["soft"]
        inner[f"{cfg}|{dn}:soft"] = {H: r["folds"][H]["inner_soft"] for H in R.HOLS}
        if cfg.endswith("/global"):
            cand[f"{cfg}|{dn}:hard"] = r["hard"]
            inner[f"{cfg}|{dn}:hard"] = {H: r["folds"][H]["inner_hard"] for H in R.HOLS}


def auto(pool):
    pred = np.full(len(m4), np.nan)
    picks = {}
    for H in R.HOLS:
        b = min(pool, key=lambda nm: (inner[nm][H], nm))
        te = d["hol"] == H
        pred[te] = cand[b][te]
        picks[H] = b
    return pred, picks


def show(tag, pred, picks=None):
    s = R.score(pred, d)
    ph = R.per_holiday(pred, d)
    diffs = np.array([ph[h] - m4h[h] for h in R.HOLS])
    print(f"{tag:58s} nested {s['mae']:.4f}  wins {int((diffs < 0).sum())}/6  mean hol diff {diffs.mean():+.4f}")
    if picks:
        print("      picks: " + "; ".join(f"{h}:{p}" for h, p in picks.items()))
    return diffs


print(f"M4_lgbm {R.score(m4, d)['mae']:.4f}")
sets = {
    "in-fold M5 choice, cong3 + best anchor only {all11,noM5}": ["all11/best|cong3:soft", "noM5/best|cong3:soft"],
    "in-fold M5 + anchor choice, cong3 only": [f"{c}|cong3:soft" for c in configs],
    "in-fold M5 + anchor + definition (soft only)": [nm for nm in inner if nm.endswith(":soft")],
    "in-fold M5 + anchor + definition + soft/hard": list(inner),
    "specified pool+anchor only (all11/global)": [nm for nm in inner if nm.startswith("all11/global|")],
}
for tag, pool in sets.items():
    show(tag, *auto(pool))

print("\nInner-LOHO MAE, all11/best|cong3 vs noM5/best|cong3, per outer fold:")
for H in R.HOLS:
    a, b = inner["all11/best|cong3:soft"][H], inner["noM5/best|cong3:soft"][H]
    print(f"   {H}: all11 {a:.4f}  noM5 {b:.4f}  -> {'noM5' if b < a else 'all11'}")

# ---- paired tests for the recommended design
print("\nPaired tests, noM5/best|cong3:soft vs M4_lgbm:")
diffs = show("noM5/best|cong3:soft (post-hoc)", cand["noM5/best|cong3:soft"])
print("   per-holiday diffs:", dict(zip(R.HOLS, np.round(diffs, 4))))
t = stats.ttest_1samp(diffs, 0.0)
print(f"   paired t over 6 holidays: t={t.statistic:.3f}, two-sided p={t.pvalue:.3f}")
signs = np.array(list(itertools.product([-1, 1], repeat=6)))
perm = (signs * np.abs(diffs)).mean(1)
print(f"   exact sign-flip randomization (64 patterns): P(mean <= observed {diffs.mean():+.4f}) = "
      f"{np.mean(perm <= diffs.mean() + 1e-12):.3f} one-sided, two-sided {np.mean(np.abs(perm) >= abs(diffs.mean()) - 1e-12):.3f}")
print(f"   sign test 4/6 wins: one-sided p = {stats.binomtest(int((diffs < 0).sum()), 6, 0.5, alternative='greater').pvalue:.3f}")
w = stats.wilcoxon(diffs)
print(f"   Wilcoxon signed-rank: p={w.pvalue:.3f}")
