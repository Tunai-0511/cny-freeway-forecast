"""Verifier check 1: independent load + alignment + scorer, using the project's own backtest.score().

Reads ONLY data/preds/{M}.valid.parquet for the 11 allowed models. No bytecode is written anywhere.
python -I v1_scorer_align.py
"""
import os
import sys

sys.dont_write_bytecode = True
for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "POLARS_MAX_THREADS"):
    os.environ[k] = "8"
sys.path.insert(0, "/home/nutc/ds-final-v2/pipeline")
import numpy as np  # noqa: E402
import polars as pl  # noqa: E402

import backtest as bt  # noqa: E402  (project scorer; import has no side effects besides constants)

P = "/home/nutc/ds-final-v2/data/preds"
MODELS = ["B0_weekday", "B1_lookup_naive", "B1_lookup", "B1_lookup_norm", "M1a_ols_main", "M1b_ridge",
          "M2_knn", "M3_kmeans", "M4_lgbm", "M5_lstm", "M6_moe"]
KEYS = ["corridor", "t"]
SHARED = ["date", "hour", "hol_ref", "pos_key", "usable", "y", "tt", "ff"]

frames = {m: pl.read_parquet(f"{P}/{m}.valid.parquet") for m in MODELS}
ref = frames["M4_lgbm"]
print("M4 columns:", ref.columns)
for m, d in frames.items():
    assert d.height == 11328, (m, d.height)
    assert d.select(KEYS).is_duplicated().sum() == 0, m
    # tt_hat consistent with ff*exp(y_hat)
    r = d.select(((pl.col("tt_hat") - pl.col("ff") * pl.col("y_hat").exp()).abs().max()).alias("e"))["e"][0]
    assert r < 1e-9, (m, r)
    # join on keys (not by position) and compare every shared column, null-aware
    j = ref.select(KEYS + SHARED).join(d.select(KEYS + SHARED), on=KEYS, how="full", suffix="_o", coalesce=True)
    assert j.height == 11328, (m, j.height)
    for c in SHARED:
        a, b = j[c], j[c + "_o"]
        same_null = (a.is_null() == b.is_null()).all()
        eq = (a.filter(a.is_not_null()) == b.filter(b.is_not_null())).all() if a.is_not_null().any() else True
        assert same_null and eq, (m, c)
    assert d["y_hat"].null_count() == 0 and np.isfinite(d["y_hat"].to_numpy()).all(), m
print("alignment: 11 files x 11,328 rows, keys unique, date/hour/hol_ref/pos_key/usable/y/tt/ff identical after a key join")

n_scored = ref.filter(pl.col("usable") & pl.col("tt").is_not_null()).height
n_y = ref.filter(pl.col("usable") & pl.col("tt").is_not_null() & pl.col("y").is_not_null()).height
print(f"scored rows (usable & tt not null): {n_scored}; of these with y not null: {n_y}")
print("holidays:", ref.group_by("hol_ref").len().sort("hol_ref").rows())


def with_yhat(yh):
    return ref.select(KEYS + SHARED).with_columns(pl.Series("y_hat", yh)).with_columns(
        (pl.col("ff") * pl.col("y_hat").exp()).alias("tt_hat"))


def yh(m):  # aligned to ref row order via key join
    return ref.select(KEYS).join(frames[m].select(KEYS + ["y_hat"]), on=KEYS, how="left", maintain_order="left")["y_hat"].to_numpy()


for m in ["M4_lgbm", "B1_lookup_norm"]:
    s = bt.score(frames[m])
    print(f"bt.score {m:<16s} MAE {s['mae']:.4f}  mae_day {s['mae_day']:.4f}  bias {s['bias']:+.4f}  n {s['n']}")
ens = (yh("M4_lgbm") + yh("M6_moe") + yh("B1_lookup_norm")) / 3
s = bt.score(with_yhat(ens))
print(f"bt.score {'ENS(recomputed)':<16s} MAE {s['mae']:.4f}  mae_day {s['mae_day']:.4f}  bias {s['bias']:+.4f}  n {s['n']}")
print("per-holiday M4 (bt.score by hol_ref):")
print(bt.score(frames["M4_lgbm"], by=["hol_ref"]).select("hol_ref", "mae", "n"))
print("cost (fit_sec + pred_sec):")
for m in MODELS:
    d = frames[m]
    print(f"  {m:<16s} fit {d['fit_sec'][0]:.3f}  pred {d['pred_sec'][0]:.3f}  total {d['fit_sec'][0] + d['pred_sec'][0]:.3f}  "
          f"(unique {d['fit_sec'].n_unique()},{d['pred_sec'].n_unique()})")
