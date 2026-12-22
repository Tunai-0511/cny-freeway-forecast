"""Robustness checks inside the regime-blend family (all nested LOHO, every choice fitted in-fold):
  pools : all 11 members | all but M5_lstm (cost) | top-k members by training MAE, k=2,3,4 (picked in-fold)
  anchor: shrink regime weights toward the global convex blend (specified) | toward the single best member
Also an auto-select over every (pool, anchor, definition, kind) candidate by inner LOHO only."""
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
iM4 = R.MODELS.index("M4_lgbm")
m4 = d["P"][:, iM4]
m4_hol = R.per_holiday(m4, d)
NO_M5 = [m for m in R.MODELS if m != "M5_lstm"]
configs = {
    "all11/global": dict(),
    "all11/best": dict(anchor="best"),
    "noM5/global": dict(members=NO_M5),
    "noM5/best": dict(members=NO_M5, anchor="best"),
}
for k in (2, 3, 4):
    configs[f"top{k}/global"] = dict(topk=k)
    configs[f"top{k}/best"] = dict(topk=k, anchor="best")

N = len(d["tt"])
cand = {}            # name -> held-out prediction
inner = {}           # name -> {H: inner MAE}
info = {}
for cfg, kw in configs.items():
    bl = R.Blender(d, defs, **kw)
    names = [R.MODELS[c] for c in bl.cols]
    for dn, df in defs.items():
        r = R.nested(bl, df)
        kinds = ["soft", "soft0"] + (["hard"] if cfg in ("all11/global", "noM5/global") else [])
        for k in kinds:
            if dn == "global" and k == "soft0" and kw.get("anchor") != "best":
                continue                                    # identical to global:soft
            nm = f"{cfg}|{dn}:{k}"
            cand[nm] = r[k]
            if k == "soft":
                inner[nm] = {H: r["folds"][H]["inner_soft"] for H in R.HOLS}
            elif k == "hard":
                inner[nm] = {H: r["folds"][H]["inner_hard"] for H in R.HOLS}
        info[f"{cfg}|{dn}"] = dict(
            s=[r["folds"][H]["s"] for H in R.HOLS],
            kept=[[names[j] for j in bl.fit(df, [h for h in R.HOLS if h != H])["keep"]] for H in R.HOLS],
            anchor=[[names[j] for j in np.nonzero(bl.fit(df, [h for h in R.HOLS if h != H])["wglob"] > 1e-6)[0]]
                    for H in R.HOLS])
    print(f"  {cfg:13s} done, LPs {bl.n_lp}, {time.perf_counter() - T0:.1f}s")


def auto(pool):
    pred = np.full(N, np.nan)
    picks = {}
    for H in R.HOLS:
        best = min(pool, key=lambda nm: (inner[nm][H], nm))
        te = d["hol"] == H
        pred[te] = cand[best][te]
        picks[H] = (best, round(inner[best][H], 4))
    return pred, picks


autos = {
    "AUTO[all candidates]": [nm for nm in inner],
    "AUTO[anchor=best only]": [nm for nm in inner if "/best|" in nm],
    "AUTO[all11/global only]": [nm for nm in inner if nm.startswith("all11/global|")],
    "AUTO[noM5 pools]": [nm for nm in inner if nm.startswith("noM5/")],
}
auto_picks = {}
for an, pool in autos.items():
    cand[an], auto_picks[an] = auto(pool)

rows = []
for nm, p in cand.items():
    s = R.score(p, d)
    ph = R.per_holiday(p, d)
    rows.append(dict(name=nm, mae=s["mae"], mae_day=s["mae_day"], bias=s["bias"], ph=ph,
                     beats=sum(ph[h] < m4_hol[h] for h in R.HOLS)))
rows.sort(key=lambda r: r["mae"])
sm4 = R.score(m4, d)
print(f"\n== {len(rows)} nested variants; M4_lgbm {sm4['mae']:.4f} (day {sm4['mae_day']:.4f}, bias {sm4['bias']:+.3f}) ==")
print(f"  {'variant':38s} {'MAE':>7s} {'day':>7s} {'bias':>7s} {'beat':>4s}  " + " ".join(f"{h:>8s}" for h in R.HOLS))
print(f"  {'M4_lgbm':38s} {sm4['mae']:7.4f} {sm4['mae_day']:7.4f} {sm4['bias']:+7.3f} {'':4s}  "
      + " ".join(f"{m4_hol[h]:8.4f}" for h in R.HOLS))
for r in rows[:30]:
    print(f"  {r['name']:38s} {r['mae']:7.4f} {r['mae_day']:7.4f} {r['bias']:+7.3f} {r['beats']:4d}  "
          + " ".join(f"{r['ph'][h]:8.4f}" for h in R.HOLS))
print("\n== best variant per pool/anchor config ==")
for cfg in configs:
    r = min((r for r in rows if r["name"].startswith(cfg + "|")), key=lambda r: r["mae"])
    print(f"  {cfg:13s} best {r['name']:38s} {r['mae']:.4f}  beats M4 on {r['beats']}/6")
print("\n== auto-select (inner LOHO only) ==")
for an in autos:
    r = next(r for r in rows if r["name"] == an)
    print(f"  {an:26s} nested MAE {r['mae']:.4f} day {r['mae_day']:.4f} bias {r['bias']:+.3f} beats M4 {r['beats']}/6"
          f"  ({len(autos[an])} candidates)")
    for H, (nm, im) in auto_picks[an].items():
        print(f"      held-out {H}: {nm} (inner {im})")
print("\n== members kept / anchor per outer fold (top-k pools, cong3) ==")
for cfg in ["top2/global", "top3/global", "top4/global", "all11/best"]:
    print(f"  {cfg}: kept {info[cfg + '|cong3']['kept']}")
    print(f"  {cfg}: anchor {info[cfg + '|cong3']['anchor']}  s {info[cfg + '|cong3']['s']}")

pl.DataFrame({nm: p for nm, p in cand.items()}).with_columns(
    pl.Series("hol_ref", d["hol"])).write_parquet(f"{R.OUT}/robust_preds.parquet")
with open(f"{R.OUT}/robust_results.json", "w") as fh:
    json.dump(dict(rows=rows, auto_picks=auto_picks, info=info), fh, ensure_ascii=False, indent=1)
print(f"\ntotal {time.perf_counter() - T0:.1f}s")
