"""Verifier: would an a-priori-natural, in-fold member-selection rule have found 'drop M5_lstm' by itself?
Candidates: pool = all 11 or all 11 minus one member (12 pools) x anchor {global, best} x cong3 soft (24 candidates),
picked per outer fold by inner-LOHO MAE only (agent's own nested() code)."""
import sys

sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/regime/verify/rerun")
import numpy as np  # noqa: E402
import rb_lib as R  # noqa: E402

d = R.load()
defs = R.regime_defs(d)
m4 = d["P"][:, R.MODELS.index("M4_lgbm")]
m4h = R.per_holiday(m4, d)
cand, inner = {}, {}
pools = {"all11": R.MODELS} | {f"-{m}": [x for x in R.MODELS if x != m] for m in R.MODELS}
for pn, mem in pools.items():
    for anc in ("global", "best"):
        bl = R.Blender(d, defs, members=mem, anchor=anc)
        for dn in ("cong3", "global"):
            r = R.nested(bl, defs[dn])
            nm = f"{pn}/{anc}|{dn}:soft"
            cand[nm] = r["soft"]
            inner[nm] = {H: r["folds"][H]["inner_soft"] for H in R.HOLS}


def run(tag, pool):
    pred = np.full(len(m4), np.nan)
    picks = []
    for H in R.HOLS:
        b = min(pool, key=lambda nm: (inner[nm][H], nm))
        pred[d["hol"] == H] = cand[b][d["hol"] == H]
        picks.append(f"{H}:{b}")
    s = R.score(pred, d)
    ph = R.per_holiday(pred, d)
    diffs = np.array([ph[h] - m4h[h] for h in R.HOLS])
    print(f"{tag:52s} nested {s['mae']:.4f} wins {int((diffs < 0).sum())}/6 mean hol diff {diffs.mean():+.4f}")
    print("     " + "; ".join(picks))


print(f"M4_lgbm {R.score(m4, d)['mae']:.4f}")
run("leave-one-member-out pools x anchor, cong3 (24 cand.)", [nm for nm in inner if nm.endswith("|cong3:soft")])
run("leave-one-member-out pools x anchor, cong3+global (48)", list(inner))
run("leave-one-member-out pools, global anchor only, cong3", [nm for nm in inner if "/global|cong3" in nm])
for nm in ["all11/global|cong3:soft", "-M5_lstm/best|cong3:soft", "-M5_lstm/global|cong3:soft"]:
    s = R.score(cand[nm], d)
    print(f"   fixed {nm:30s} nested {s['mae']:.4f}")
