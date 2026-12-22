"""Verifier check 4: re-score every saved variant (res/*.pkl) with an independent scorer, check internal consistency
(nested = outerP[argmin inner] per fold), and recompute the AUTO (nested variant-selection) numbers with my own code.
Read-only on the agent's directory.

python -I v4_auto_and_table.py
"""
import glob
import os
import pickle
import sys

sys.dont_write_bytecode = True
os.environ["OMP_NUM_THREADS"] = "8"
import numpy as np  # noqa: E402
import polars as pl  # noqa: E402

P = "/home/nutc/ds-final-v2/data/preds"
SD = "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/stacking"
HOLS = ["2023中秋", "2023國慶", "2024元旦", "2024春節", "2024清明", "2024端午"]
ref = pl.read_parquet(f"{P}/M4_lgbm.valid.parquet").sort("corridor", "t")
tt = ref["tt"].to_numpy().astype(float)
ff = ref["ff"].to_numpy().astype(float)
hour = ref["hour"].to_numpy()
ok = ref["usable"].to_numpy() & ~np.isnan(tt)
hi = np.array([HOLS.index(h) for h in ref["hol_ref"].to_numpy()])
m4 = ref["y_hat"].to_numpy()


def mae(yh, rows=None):
    r = ok if rows is None else ok & rows
    return float(np.abs(ff[r] * np.exp(yh[r]) - tt[r]).mean())


per_m4 = np.array([mae(m4, hi == i) for i in range(6)])
R = {}
for f in sorted(glob.glob(f"{SD}/res/*.pkl")):
    with open(f, "rb") as fh:
        r = pickle.load(fh)
    R[r["name"]] = r
print(f"{len(R)} saved variants")
bad = []
for nm, r in R.items():
    assert not np.isnan(r["nested"]).any(), nm                       # a prediction for every row
    ch = [int(np.argmin(r["inner_mae"][:, i])) for i in range(6)]
    if ch != list(r["chosen"]):
        bad.append((nm, "chosen != argmin inner"))
    for i in range(6):
        if not np.array_equal(r["nested"][hi == i], r["outerP"][ch[i], hi == i]):
            bad.append((nm, f"nested != outerP[chosen] fold {i}"))
    m = mae(r["nested"])
    if abs(m - r["score"]["mae"]) > 1e-9:
        bad.append((nm, f"score mismatch {m} vs {r['score']['mae']}"))
print("internal consistency problems:", bad or "none")

rows = sorted(((mae(r["nested"]), nm) for nm, r in R.items()))
print("\nTop 8 by nested MAE (independent scorer):")
for m, nm in rows[:8]:
    d = np.array([mae(R[nm]["nested"], hi == i) for i in range(6)]) - per_m4
    print(f"  {nm:<36s} {m:.4f}  diff vs M4 {m - mae(m4):+.4f}  wins {(d < 0).sum()}/6  per-holiday diffs {np.round(d, 3).tolist()}")


def auto(names):
    pred = np.full(len(tt), np.nan)
    picks = []
    for i in range(6):
        best = min(((float(R[n]["inner_mae"][g, i]), n, g) for n in names for g in range(R[n]["inner_mae"].shape[0])),
                   key=lambda t: t[0])
        pred[hi == i] = R[best[1]]["outerP"][best[2], hi == i]
        picks.append(f"{best[1]}[{R[best[1]]['labels'][best[2]]}]")
    d = np.array([mae(pred, hi == i) for i in range(6)]) - per_m4
    return mae(pred), d, picks


def fam(n):
    return "bc" if n.startswith("BC_") else n[0].lower()


print(f"\nM4 pooled {mae(m4):.4f}")
for tag, names in [("AUTO_all", list(R)), ("AUTO_s", [n for n in R if fam(n) == "s"]),
                   ("AUTO_s_cheap(S3,S4)", ["S3_lad_convex_shrunk_to_M4_cheap", "S4_l2_convex_shrunk_to_M4_cheap"]),
                   ("AUTO_l2_S(S2,S4)", ["S2_l2_convex_shrunk_to_M4", "S4_l2_convex_shrunk_to_M4_cheap"]),
                   ("AUTO_d", [n for n in R if fam(n) == "d"]), ("AUTO_a", [n for n in R if fam(n) == "a"]),
                   ("AUTO_c", [n for n in R if fam(n) == "c"]), ("AUTO_b", [n for n in R if fam(n) == "b"]),
                   ("AUTO_bc", [n for n in R if fam(n) == "bc"]),
                   ("AUTO_all_without_S(pre-registered families a,b,c,bc,d)", [n for n in R if fam(n) != "s"])]:
    m, d, picks = auto(names)
    print(f"{tag:<52s} nested {m:.4f} (diff vs M4 {m - mae(m4):+.4f}) wins {(d < 0).sum()}/6 diffs {np.round(d, 3).tolist()}")
    if tag in ("AUTO_all", "AUTO_s", "AUTO_all_without_S(pre-registered families a,b,c,bc,d)"):
        for i, p in enumerate(picks):
            print(f"      {HOLS[i]}: {p}")
