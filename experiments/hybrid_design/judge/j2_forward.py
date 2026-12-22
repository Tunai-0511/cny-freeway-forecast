"""Diagnostic for the forward-in-time failure of the regime design: is it the anchor flip (best member on 2-3 early
holidays = M2_knn) or the shrinkage choice?  Forward = weights and s only from EARLIER validation holidays.
Variants: anchor = best training member (as specified) vs anchor fixed to M4_lgbm (diagnostic only: M4 being the
best single model is known from all 6 holidays) ; s by inner LOHO vs s fixed 0.5."""
import sys
sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/regime")
import numpy as np
import rb_lib as R

_orig = R.l1_blend
def _rob(P_, y_, simplex=True):
    try:
        return _orig(P_, y_, simplex)
    except AssertionError:
        return R.l1_blend_primal(P_, y_, simplex)
R.l1_blend = _rob

d = R.load(); defs = R.regime_defs(d); HOLS = R.HOLS
tt, hol = d["tt"], d["hol"]; sc = d["fit"]; N = len(tt)
m4 = d["P"][:, R.MODELS.index("M4_lgbm")]
mae = lambda p, m: float(np.abs(p[m] - tt[m]).mean())


class FixedAnchor(R.Blender):
    def fit(self, defn, train_hols):
        f = super().fit(defn, train_hols)
        w = np.zeros(self.P.shape[1]); w[list(self.cols).index(R.MODELS.index("M4_lgbm"))] = 1.0
        f = dict(f); f["wglob"] = w
        return f


def forward(bl, dn, s_fixed=None):
    out = np.full(N, np.nan); info = {}
    for k in range(2, 6):
        T, H = HOLS[:k], HOLS[k]
        ireg, iglob = np.full(N, np.nan), np.full(N, np.nan)
        for j in T:
            f = bl.fit(defs[dn], [h for h in T if h != j]); te = hol == j
            ireg[te], iglob[te], _ = bl.predict(defs[dn], f, te)
        m = sc & np.isin(hol, T)
        curve = [mae((1 - s) * ireg + s * iglob, m) for s in R.S_GRID]
        s_ = R.choose_s(curve) if s_fixed is None else s_fixed
        f = bl.fit(defs[dn], T); te = hol == H
        reg, glob, _ = bl.predict(defs[dn], f, te)
        out[te] = (1 - s_) * reg + s_ * glob
        info[H] = s_
    return out, info


NO_M5M6 = [m for m in R.MODELS if m not in ("M5_lstm", "M6_moe", "B0_weekday")]
NO_M5 = [m for m in R.MODELS if m not in ("M5_lstm", "B0_weekday")]
mF = sc & np.isin(hol, HOLS[2:])
print(f"M4 on the 4 later holidays: {mae(m4, mF):.4f}")
print("training-MAE ranking on the early sets:")
for k in range(2, 6):
    tr = sc & np.isin(hol, HOLS[:k])
    maes = {m: mae(d["P"][:, R.MODELS.index(m)], tr) for m in NO_M5}
    best = sorted(maes, key=maes.get)[:3]
    print(f"   train {HOLS[:k]} -> best {[(b, round(maes[b], 3)) for b in best]}")
for lab, mem in [("noM5 (A)", NO_M5), ("noM5M6 (B)", NO_M5M6)]:
    for alab, cls in [("anchor=best member", R.Blender), ("anchor=M4 fixed", FixedAnchor)]:
        for dn in ("cong3", "global"):
            for sf in (None, 0.5):
                bl = cls(d, defs, members=mem, anchor="best")
                fw, info = forward(bl, dn, sf)
                dd = [mae(fw, sc & (hol == h)) - mae(m4, sc & (hol == h)) for h in HOLS[2:]]
                print(f"  {lab:11s} {alab:19s} {dn:6s} s={'LOHO' if sf is None else sf}: pooled {mae(fw, mF) - mae(m4, mF):+.4f} "
                      f"wins {sum(x < 0 for x in dd)}/4  " + ", ".join(f"{h} {x:+.3f} (s={info[h]})" for h, x in zip(HOLS[2:], dd)))
