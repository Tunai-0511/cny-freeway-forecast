"""Re-score saved nested predictions with a verbatim copy of pipeline/backtest.py score() (polars), and check
that every one of the 11,328 rows has a prediction."""
import glob
import os

os.environ["POLARS_MAX_THREADS"] = "8"
import polars as pl

DAY_HOURS = (6, 21)


def score(pred):   # copied from /home/nutc/ds-final-v2/pipeline/backtest.py score() (by=None branch)
    p = pred.filter(pl.col("usable") & pl.col("tt").is_not_null() & pl.col("tt_hat").is_not_null())
    day = pl.col("hour").is_between(*DAY_HOURS)
    aggs = [
        (pl.col("tt_hat") - pl.col("tt")).abs().mean().alias("mae"),
        (pl.col("tt_hat") - pl.col("tt")).abs().filter(day).mean().alias("mae_day"),
        ((pl.col("tt_hat") - pl.col("tt")).abs() / pl.col("tt")).mean().alias("mape"),
        (pl.col("tt_hat") - pl.col("tt")).mean().alias("bias"),
        pl.len().alias("n"),
    ]
    return p.select(aggs).to_dicts()[0]


for f in sorted(glob.glob("/tmp/claude-1000/s/439792840054/scratchpad/hybrid/regime/verify/rerun/nested_*__*.parquet")):
    p = pl.read_parquet(f)
    nn = p["tt_hat"].is_null().sum() + p["tt_hat"].is_nan().sum()
    s = score(p)
    m4 = score(p.with_columns(pl.col("tt_hat_M4").alias("tt_hat")))
    print(f"{f.split('/')[-1]:45s} rows {p.height} missing preds {nn}  MAE {s['mae']:.4f} day {s['mae_day']:.4f} "
          f"bias {s['bias']:+.4f} n {s['n']} | M4 {m4['mae']:.4f}")
