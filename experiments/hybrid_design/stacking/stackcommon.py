"""Shared loader, scorer and LOHO helpers for the stacking family.

Only reads data/preds/{M}.valid.parquet and data/model_table.parquet (pre-holiday columns only).
Never touches *.test.parquet / *.forecast.parquet.
"""
import os

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "POLARS_MAX_THREADS"):
    os.environ.setdefault(_k, "8")

import numpy as np
import polars as pl

ROOT = "/home/nutc/ds-final-v2"
OUT = "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/stacking"
MODELS = ["B0_weekday", "B1_lookup_naive", "B1_lookup", "B1_lookup_norm", "M1a_ols_main", "M1b_ridge",
          "M2_knn", "M3_kmeans", "M4_lgbm", "M5_lstm", "M6_moe"]
HOLS = ["2023中秋", "2023國慶", "2024元旦", "2024春節", "2024清明", "2024端午"]
# pre-holiday context columns we allow ourselves to read from model_table
SAFE_CTX = ["hour", "direction", "route", "length_km", "weekday", "holiday_name", "holiday_len", "holiday_day",
            "days_to_end", "rel_start", "rel_end", "festival_offset", "cny", "pos_key",
            "ref_name", "ref_len", "ref_start_wd", "ref_fest_day", "y_ref", "ref_wk", "ref_mid"]


def load() -> pl.DataFrame:
    """One row per (corridor, t): y, tt, ff, usable, hol_ref, hour + yh_<M> and cost per model + safe context."""
    base = None
    cost = {}
    for m in MODELS:
        d = pl.read_parquet(f"{ROOT}/data/preds/{m}.valid.parquet")
        assert d.height == 11328, (m, d.height)
        assert d.select("corridor", "t").is_duplicated().sum() == 0, m
        cost[m] = float(d["fit_sec"][0]) + float(d["pred_sec"][0])
        assert d["fit_sec"].n_unique() == 1 and d["pred_sec"].n_unique() == 1, m
        d = d.sort("corridor", "t")
        if base is None:
            base = d.select("corridor", "t", "date", "hour", "hol_ref", "pos_key", "y", "tt", "ff", "usable")
        else:
            # keys and target columns must match exactly across files
            for c in ["corridor", "t", "date", "hour", "hol_ref", "pos_key", "usable"]:
                assert d[c].equals(base[c]), (m, c)
            for c in ["y", "tt", "ff"]:
                a, b = d[c].to_numpy(), base[c].to_numpy()
                assert np.array_equal(np.isnan(a), np.isnan(b)), (m, c, "null pattern")
                ok = ~np.isnan(a)
                assert np.array_equal(a[ok], b[ok]), (m, c)
            assert d[["y", "tt"]].null_count().equals(base[["y", "tt"]].null_count()), m
        base = base.with_columns(d["y_hat"].alias(f"yh_{m}"))
    tb = pl.read_parquet(f"{ROOT}/data/model_table.parquet", columns=["corridor", "t"] + SAFE_CTX[0:1] + SAFE_CTX[1:])
    tb = tb.drop("hour").rename({"pos_key": "pos_key_tb"})
    df = base.join(tb, on=["corridor", "t"], how="left", validate="1:1")
    assert df.height == 11328
    assert (df["pos_key"] == df["pos_key_tb"]).all()
    df = df.drop("pos_key_tb")
    assert set(df["hol_ref"].unique().to_list()) == set(HOLS)
    return df, cost


def yh_matrix(df: pl.DataFrame, models=MODELS) -> np.ndarray:
    return np.column_stack([df[f"yh_{m}"].to_numpy().astype(np.float64) for m in models])


def score_np(tt_hat, tt, usable, hour):
    """Same as pipeline/backtest.py score(): usable & tt not null; minutes."""
    tt = np.asarray(tt, dtype=np.float64)
    m = np.asarray(usable, bool) & ~np.isnan(tt) & ~np.isnan(tt_hat)
    e = tt_hat[m] - tt[m]
    day = (hour[m] >= 6) & (hour[m] <= 21)
    return {"mae": float(np.abs(e).mean()), "mae_day": float(np.abs(e[day]).mean()),
            "bias": float(e.mean()), "n": int(m.sum())}


class Data:
    """numpy view of the joined frame."""

    def __init__(self, df: pl.DataFrame, cost: dict):
        self.df = df
        self.cost = cost
        self.y = df["y"].to_numpy().astype(np.float64)
        self.tt = df["tt"].to_numpy().astype(np.float64)
        self.ff = df["ff"].to_numpy().astype(np.float64)
        self.usable = df["usable"].to_numpy() & ~np.isnan(self.tt) & ~np.isnan(self.y)
        self.hour = df["hour"].to_numpy().astype(np.int64)
        self.hol = df["hol_ref"].to_numpy()
        self.X = yh_matrix(df)
        assert set(df["direction"].unique().to_list()) == {"S", "N"}
        self.south = (df["direction"] == "S").to_numpy()   # S = 返鄉 (TPE -> south), N = 收假
        # numeric pre-holiday context for the LightGBM meta-model (nulls -> NaN, LightGBM handles them)
        route_code = df["route"].replace_strict({"N1": 0, "N3": 1, "N5": 2}, return_dtype=pl.Float64)
        ctx = df.select(
            pl.col("hour").cast(pl.Float64),
            (pl.col("direction") == "S").cast(pl.Float64).alias("south"),
            route_code.alias("route_code"),
            pl.col("length_km").cast(pl.Float64),
            pl.col("weekday").cast(pl.Float64),
            pl.col("ref_len").cast(pl.Float64),
            pl.col("holiday_day").cast(pl.Float64),
            pl.col("days_to_end").cast(pl.Float64),
            pl.col("rel_start").cast(pl.Float64),
            pl.col("rel_end").cast(pl.Float64),
            pl.col("festival_offset").cast(pl.Float64),
            pl.col("cny").cast(pl.Float64),
            pl.col("y_ref").cast(pl.Float64),
            pl.col("ref_mid").cast(pl.Float64),
            pl.col("ref_start_wd").cast(pl.Float64),
            pl.col("ref_fest_day").cast(pl.Float64),
        )
        self.ctx_names = ctx.columns
        self.ctx = ctx.to_numpy().astype(np.float64)

    def score(self, yhat, rows=None):
        tt_hat = self.ff * np.exp(yhat)
        if rows is None:
            return score_np(tt_hat, self.tt, self.usable, self.hour)
        return score_np(tt_hat[rows], self.tt[rows], self.usable[rows], self.hour[rows])


def get_data():
    df, cost = load()
    return Data(df, cost)
