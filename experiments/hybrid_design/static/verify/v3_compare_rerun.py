"""Compare the re-run outputs (verify/rerun/) with the builder's original outputs, column by column."""
import json

import numpy as np
import polars as pl

O = "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/static"
R = O + "/verify/rerun"
a = pl.read_parquet(f"{O}/nested_preds.parquet")
b = pl.read_parquet(f"{R}/nested_preds.parquet")
assert a.columns == b.columns and a.height == b.height
assert a.select("corridor", "t").equals(b.select("corridor", "t"))
worst = max(((c, float(np.nanmax(np.abs(a[c].to_numpy() - b[c].to_numpy())))) for c in a.columns[8:]),
            key=lambda x: x[1])
print("nested_preds: columns", len(a.columns) - 8, "| largest |orig - rerun| prediction difference:", worst)
ra = json.load(open(f"{O}/results.json"))
rb = json.load(open(f"{R}/results.json"))
dm = max(abs(ra["results"][k]["mae"] - rb["results"][k]["mae"]) for k in ra["results"])
print("results.json: max |nested MAE orig - rerun| over", len(ra["results"]), "variants:", dm)
for k in ("h_minimax_L1_min", "h_safe_L1_min", "d_convex_L2_log+c", "sel_all"):
    print(f"  {k:<20s} orig {ra['results'][k]['mae']:.6f} rerun {rb['results'][k]['mae']:.6f} "
          f"per-holiday orig {[round(x, 4) for x in ra['results'][k]['per_holiday']]}")
fa, fb = ra["final"]["h_minimax_L1_min"], rb["final"]["h_minimax_L1_min"]
print("final h_minimax weights orig:", {k: round(v, 4) for k, v in fa["weights"].items() if v > 0},
      "in-sample", round(fa["insample_mae"], 4), "cost", round(fa["cost_sec"], 3))
print("final h_minimax weights rerun:", {k: round(v, 4) for k, v in fb["weights"].items() if v > 0},
      "in-sample", round(fb["insample_mae"], 4))
print("sel_all choices per fold orig:", [f["extra"].get("chosen") for f in ra["results"]["sel_all"]["folds"]])
print("sel_all choices per fold rerun:", [f["extra"].get("chosen") for f in rb["results"]["sel_all"]["folds"]])
