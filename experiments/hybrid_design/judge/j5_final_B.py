"""Final all-6 fit of the recommended design (8 members, cong3, anchor = best member, s by LOHO-6), same code path
as rb_lib/s3_final.py; prints the 3x8 weight table, s curve, regime row counts and the non-M4 share."""
import sys
sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/regime")
import numpy as np
import rb_lib as R

d = R.load(); defs = R.regime_defs(d); HOLS = R.HOLS; N = len(d["tt"])
MEM = [m for m in R.MODELS if m not in ("M5_lstm", "M6_moe", "B0_weekday")]
bl = R.Blender(d, defs, members=MEM, anchor="best")
df = defs["cong3"]
reg_h, glob_h = np.full(N, np.nan), np.full(N, np.nan)
for H in HOLS:
    f = bl.fit(df, [h for h in HOLS if h != H]); te = d["hol"] == H
    reg_h[te], glob_h[te], _ = bl.predict(df, f, te)
m = d["fit"]
curve = [float(np.abs((1 - s) * reg_h[m] + s * glob_h[m] - d["tt"][m]).mean()) for s in R.S_GRID]
s = R.choose_s(curve)
f = bl.fit(df, HOLS)
W = (1 - s) * f["Wg"][f["gmap"]] + s * f["wglob"][None, :]
print("members", MEM)
print("s_fin", s, "LOHO-6 curve: s=0 %.4f, min %.4f, s=1 %.4f" % (curve[0], min(curve), curve[-1]))
print("groups", f["gmap"].tolist(), "rows", f["n_g"].tolist(), "anchor", [MEM[j] for j in np.nonzero(f["wglob"])[0]])
for k, lab in enumerate(["r<1.1", "1.1<=r<1.3", "r>=1.3"]):
    print(f"  {lab:11s} raw " + ", ".join(f"{MEM[j]} {f['Wg'][f['gmap'][k], j] * 100:.1f}" for j in np.argsort(-f['Wg'][f['gmap'][k]]) if f['Wg'][f['gmap'][k], j] > 5e-4))
    print(f"  {lab:11s} fin " + ", ".join(f"{MEM[j]} {W[k, j] * 100:.1f}" for j in np.argsort(-W[k]) if W[k, j] > 5e-4))
codes = df["codes"]
share = np.bincount(codes[m], minlength=3) / m.sum()
nonM4 = 1 - W[:, MEM.index("M4_lgbm")]
print("valid row share per regime", np.round(share, 3), "non-M4 weight per regime", np.round(nonM4, 3),
      "row-weighted non-M4 share %.3f" % float((share * nonM4).sum()))
pred = (d["P"][:, [R.MODELS.index(x) for x in MEM]] * W[codes]).sum(1)
print("in-sample MAE of final weights on the 6 holidays (optimistic): %.4f" % float(np.abs(pred[m] - d["tt"][m]).mean()))
