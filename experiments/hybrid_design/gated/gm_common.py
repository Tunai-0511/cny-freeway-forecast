"""Shared loading + scoring for the gated mixture-of-experts combiner study.

Reads ONLY data/preds/{M}.valid.parquet for the 11 base models and model_table.parquet
(pre-holiday columns only).  Never touches *.test / *.forecast files.
"""
import os

for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(k, "8")

import numpy as np
import polars as pl

ROOT = "/home/nutc/ds-final-v2"
PRED = f"{ROOT}/data/preds"
OUT = "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated"

MODELS = ["B0_weekday", "B1_lookup_naive", "B1_lookup", "B1_lookup_norm", "M1a_ols_main", "M1b_ridge",
          "M2_knn", "M3_kmeans", "M4_lgbm", "M5_lstm", "M6_moe"]
HOLS = ["2023中秋", "2023國慶", "2024元旦", "2024春節", "2024清明", "2024端午"]
DAY_HOURS = (6, 21)
# columns of model_table that are known before the holiday (whitelist; nothing measured on the day)
CTX_COLS = ["hour", "direction", "route", "length_km", "weekday", "holiday_name", "holiday_len", "holiday_day",
            "days_to_end", "rel_start", "rel_end", "festival_offset", "cny", "pos_key", "y_ref", "ref_wk", "ref_mid"]


def load():
    """Return (frame, models) with one row per (corridor, t); expert columns yh_<M> (log) and tt_<M> (minutes)."""
    base = None
    cost = {}
    for m in MODELS:
        p = pl.read_parquet(f"{PRED}/{m}.valid.parquet").sort("corridor", "t")
        cost[m] = float(p["fit_sec"][0]) + float(p["pred_sec"][0])
        if base is None:
            base = p.select("corridor", "t", "date", "hour", "hol_ref", "pos_key", "y", "tt", "ff", "usable")
        else:
            # keys and target columns must match exactly across files
            for c in ("corridor", "t", "date", "hour", "hol_ref", "pos_key", "usable"):
                assert p[c].equals(base[c]), (m, c)
            for c in ("y", "tt", "ff"):
                a, b = p[c].to_numpy(), base[c].to_numpy()
                assert np.array_equal(np.isnan(a), np.isnan(b)) and np.array_equal(a[~np.isnan(a)], b[~np.isnan(b)]), (m, c)
        base = base.with_columns(p["y_hat"].alias(f"yh_{m}"), p["tt_hat"].alias(f"tt_{m}"))
    assert base.height == 11328
    assert base.select("corridor", "t").is_unique().all()
    mt = pl.read_parquet(f"{ROOT}/data/model_table.parquet", columns=["corridor", "t"] + [c for c in CTX_COLS if c != "hour"])
    df = base.join(mt, on=["corridor", "t"], how="left", validate="1:1")
    assert df.height == 11328 and df["direction"].null_count() == 0
    df = df.with_columns((pl.col("usable") & pl.col("tt").is_not_null()).alias("scored"))
    return df, cost


def score_np(tt_hat, tt, hour, mask):
    e = tt_hat[mask] - tt[mask]
    day = (hour[mask] >= DAY_HOURS[0]) & (hour[mask] <= DAY_HOURS[1])
    return {"mae": float(np.abs(e).mean()), "mae_day": float(np.abs(e[day]).mean()), "bias": float(e.mean()),
            "n": int(mask.sum())}


def score(df, tt_hat):
    """Identical to pipeline/backtest.py score(): usable & tt not null, minutes."""
    tt = df["tt"].to_numpy().astype(np.float64)
    hour = df["hour"].to_numpy()
    mask = df["scored"].to_numpy() & ~np.isnan(tt_hat)
    return score_np(np.asarray(tt_hat, dtype=np.float64), tt, hour, mask)


def per_holiday(df, tt_hat):
    hol = df["hol_ref"].to_numpy()
    out = {}
    for h in HOLS:
        sub = df.filter(pl.col("hol_ref") == h)
        out[h] = score(sub, np.asarray(tt_hat)[hol == h])["mae"]
    return out


# ---------------------------------------------------------------- gate context features (all known before the holiday)
HOUR_BLOCKS = [(0, 3), (4, 7), (8, 11), (12, 15), (16, 19), (20, 23)]
R_LEVELS = [(0.0, 1.1, "r<1.1"), (1.1, 1.3, "1.1-1.3"), (1.3, 1.6, "1.3-1.6"), (1.6, 99.0, ">=1.6")]


def feature_groups(df):
    """Raw feature blocks.  log r = y_hat of B1_lookup_norm (the lookup model's PREDICTED congestion ratio)."""
    h = df["hour"].to_numpy().astype(np.float64)
    lr = df["yh_B1_lookup_norm"].to_numpy().astype(np.float64)
    r = np.exp(lr)
    g = {}
    g["h"] = (np.column_stack([np.sin(2 * np.pi * h / 24), np.cos(2 * np.pi * h / 24),
                               np.sin(4 * np.pi * h / 24), np.cos(4 * np.pi * h / 24)]),
              ["h_sin", "h_cos", "h_sin2", "h_cos2"])
    g["hb"] = (np.column_stack([((h >= a) & (h <= b)).astype(float) for a, b in HOUR_BLOCKS]),
               [f"hb{a:02d}-{b:02d}" for a, b in HOUR_BLOCKS])
    g["r"] = (lr[:, None], ["log_r"])
    g["rb"] = (np.column_stack([((r >= a) & (r < b)).astype(float) for a, b, _ in R_LEVELS]),
               [f"rb_{n}" for _, _, n in R_LEVELS])
    g["dir"] = ((df["direction"].to_numpy() == "S").astype(float)[:, None], ["south"])
    route = df["route"].to_numpy()
    g["route"] = (np.column_stack([(route == k).astype(float) for k in ("N1", "N3", "N5")]), ["N1", "N3", "N5"])
    g["pos"] = (np.column_stack([df["rel_start"].to_numpy().astype(float), df["rel_end"].to_numpy().astype(float),
                                 df["festival_offset"].to_numpy().astype(float), df["cny"].to_numpy().astype(float),
                                 df["holiday_day"].is_not_null().to_numpy().astype(float)]),
                ["rel_start", "rel_end", "festival_offset", "cny", "in_holiday"])
    return g


def build_X(groups, keys):
    if not keys:
        return np.zeros((len(next(iter(groups.values()))[0]), 0)), []
    X = np.column_stack([groups[k][0] for k in keys])
    names = [n for k in keys for n in groups[k][1]]
    return X, names


def standardize(X, train_mask):
    """Fit on training rows: drop constant columns, clip every row to the training [min, max], z-score."""
    if X.shape[1] == 0:
        return X, np.zeros(0, dtype=bool)
    Xt = X[train_mask]
    lo, hi = Xt.min(0), Xt.max(0)
    sd = Xt.std(0)
    keep = sd > 1e-9
    Xc = np.clip(X, lo, hi)[:, keep]
    mu, sd = Xc[train_mask].mean(0), Xc[train_mask].std(0)
    return (Xc - mu) / sd, keep
