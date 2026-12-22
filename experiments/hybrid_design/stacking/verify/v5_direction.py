"""Verifier check 5: S4 vs M4 by direction / hour block (S4 nested predictions from res pkl, already shown equal to the
independent re-implementation within 2.5e-8). Reads only corridor, t, direction from model_table.
python -I v5_direction.py"""
import pickle, sys
sys.dont_write_bytecode = True
import numpy as np, polars as pl
P = "/home/nutc/ds-final-v2/data"
ref = pl.read_parquet(f"{P}/preds/M4_lgbm.valid.parquet").sort("corridor", "t")
tb = pl.read_parquet(f"{P}/model_table.parquet", columns=["corridor", "t", "direction"])
ref = ref.join(tb, on=["corridor", "t"], how="left", maintain_order="left")
with open("/tmp/claude-1000/s/439792840054/scratchpad/hybrid/stacking/res/S4_l2_convex_shrunk_to_M4_cheap.pkl", "rb") as fh:
    r = pickle.load(fh)
tt, ff = ref["tt"].to_numpy().astype(float), ref["ff"].to_numpy().astype(float)
ok = ref["usable"].to_numpy() & ~np.isnan(tt)
def mae(yh, m): m = m & ok; return np.abs(ff[m]*np.exp(yh[m]) - tt[m]).mean(), int(m.sum())
m4 = ref["y_hat"].to_numpy()
for d in ["S", "N"]:
    m = (ref["direction"] == d).to_numpy()
    a, n = mae(r["nested"], m); b, _ = mae(m4, m)
    print(f"direction {d}: S4 {a:.3f}  M4 {b:.3f}  diff {a-b:+.3f}  n {n}")
h = ref["hour"].to_numpy()
for lo, hi_ in [(0, 5), (6, 11), (12, 17), (18, 23)]:
    m = (h >= lo) & (h <= hi_)
    a, n = mae(r["nested"], m); b, _ = mae(m4, m)
    print(f"hours {lo:02d}-{hi_:02d}: S4 {a:.3f}  M4 {b:.3f}  diff {a-b:+.3f}  n {n}")
