"""Decision metrics (definitions as in pipeline/e1_evaluate.decisions: daytime 6-21, per corridor x date) on the
VALIDATION nested predictions of the finalists vs M4_lgbm. Only complete days (16 daytime hours, usable, tt present)."""
import numpy as np
import polars as pl

d = pl.read_parquet("/tmp/claude-1000/s/439792840054/scratchpad/hybrid/judge/preds_valid.parquet")
C = ["M4_lgbm", "REG_A noM5|cong3", "REG_B noM5M6|cong3", "GLOB noM5M6|global", "STACK S4", "GATE shrinkO_auto_cheap",
     "STATIC h_minimax"]
w = d.filter(pl.col("hour").is_between(6, 21)).sort("corridor", "date", "hour")
ok = w.group_by("corridor", "date").agg(pl.len().alias("k"), (pl.col("usable") & pl.col("tt").is_not_null()).all().alias("all_ok"))
ok = ok.filter((pl.col("k") == 16) & pl.col("all_ok"))
w = w.join(ok.select("corridor", "date"), on=["corridor", "date"])
rows = []
for (c, dte), g in w.group_by(["corridor", "date"], maintain_order=True):
    a, ff = g["tt"].to_numpy().astype(float), float(g["ff"][0])
    hours = g["hour"].to_numpy()
    for m in C:
        p = g[m].to_numpy()
        r = {"model": m, "hol": g["hol_ref"][0], "regret": float(a[np.argmin(p)] - a.min()),
             "congested": bool((a >= 1.3 * ff).any())}
        if r["congested"]:
            r["peak_h_err"] = float(abs(hours[np.argmax(p)] - hours[np.argmax(a)]))
            r["worst_in_top3"] = float(hours[np.argmax(a)] in hours[np.argsort(-p)[:3]])
            r["peak_err"] = float(p.max() - a.max())
        rows.append(r)
t = pl.DataFrame(rows, infer_schema_length=None)
print("complete days:", ok.height)
agg = t.group_by("model").agg(pl.col("regret").mean().alias("regret"), pl.col("peak_h_err").drop_nulls().mean().alias("peak_h_err"),
                              pl.col("worst_in_top3").drop_nulls().mean().alias("worst_in_top3"),
                              pl.col("peak_err").drop_nulls().abs().mean().alias("peak_mae"))
print(agg.with_columns(pl.col("model").cast(pl.Enum(C))).sort("model"))
ph = t.group_by("model", "hol").agg(pl.col("regret").mean()).pivot(on="hol", index="model", values="regret")
print(ph.with_columns(pl.col("model").cast(pl.Enum(C))).sort("model"))
# paired per-day regret difference vs M4 for REG_B and REG_A
base = t.filter(pl.col("model") == "M4_lgbm")["regret"].to_numpy()
for m in C[1:]:
    x = t.filter(pl.col("model") == m)["regret"].to_numpy()
    dd = x - base
    print(f"  {m:24s} regret diff vs M4: mean {dd.mean():+.3f} min/day, days better {int((dd < -1e-9).sum())}, worse {int((dd > 1e-9).sum())}, same {int((np.abs(dd) <= 1e-9).sum())}")
