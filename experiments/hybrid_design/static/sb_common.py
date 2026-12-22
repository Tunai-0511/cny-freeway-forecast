"""Shared loading + scoring for the static-blend study (validation preds only).

Reads ONLY data/preds/{M}.valid.parquet for the 11 base models. Never touches ENS.*,
M6_moe_gates.*, *.test.parquet, *.forecast.parquet or results/.
"""
import os

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_k, "8")

from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402
import polars as pl  # noqa: E402

PRED_DIR = Path("/home/nutc/ds-final-v2/data/preds")
OUT_DIR = Path(__file__).resolve().parent
MODELS = ["B0_weekday", "B1_lookup_naive", "B1_lookup", "B1_lookup_norm", "M1a_ols_main",
          "M1b_ridge", "M2_knn", "M3_kmeans", "M4_lgbm", "M5_lstm", "M6_moe"]
HOLIDAYS = ["2023中秋", "2023國慶", "2024元旦", "2024春節", "2024清明", "2024端午"]
DAY_HOURS = (6, 21)  # inclusive, same as pipeline/backtest.py


class Data:
    """Aligned matrices. Row order = sort by (corridor, t) of M4_lgbm."""

    def __init__(self):
        frames = {}
        for m in MODELS:
            p = PRED_DIR / f"{m}.valid.parquet"
            assert "test" not in p.name and "forecast" not in p.name
            frames[m] = pl.read_parquet(p).sort("corridor", "t")
        base = frames["M4_lgbm"]
        keys = ["corridor", "t", "date", "hour", "hol_ref", "pos_key"]
        for m, f in frames.items():
            assert f.height == base.height == 11328, (m, f.height)
            assert f.select(keys).equals(base.select(keys)), f"key mismatch in {m}"
            for c in ("y", "tt", "ff", "usable"):
                assert f[c].equals(base[c], null_equal=True), f"column {c} mismatch in {m}"
            assert f["y_hat"].null_count() == 0 and np.isfinite(f["y_hat"].to_numpy()).all(), m
            # tt_hat in the file must be ff*exp(y_hat)
            chk = np.abs(f["tt_hat"].to_numpy() - f["ff"].to_numpy() * np.exp(f["y_hat"].to_numpy()))
            assert chk.max() < 1e-3, (m, chk.max())
        self.frame = base.select(keys + ["y", "tt", "ff", "usable"])
        self.models = list(MODELS)
        self.L = np.column_stack([frames[m]["y_hat"].to_numpy().astype(np.float64) for m in MODELS])
        self.ff = base["ff"].to_numpy().astype(np.float64)
        self.T = self.ff[:, None] * np.exp(self.L)            # minutes, = tt_hat of each model
        self.y = base["y"].to_numpy().astype(np.float64)
        self.tt = base["tt"].to_numpy().astype(np.float64)  # null -> nan
        self.usable = base["usable"].to_numpy()
        self.ok = self.usable & np.isfinite(self.tt)          # fit rows == scored rows
        self.hour = base["hour"].to_numpy().astype(int)
        self.day = (self.hour >= DAY_HOURS[0]) & (self.hour <= DAY_HOURS[1])
        hol = base["hol_ref"].to_list()
        assert set(hol) == set(HOLIDAYS)
        self.hol = np.array([HOLIDAYS.index(h) for h in hol])
        self.cost = {m: float(frames[m]["fit_sec"][0]) + float(frames[m]["pred_sec"][0]) for m in MODELS}
        self.fit_sec = {m: float(frames[m]["fit_sec"][0]) for m in MODELS}
        self.pred_sec = {m: float(frames[m]["pred_sec"][0]) for m in MODELS}
        self.N, self.M = self.L.shape

    def rows(self, hols, fit_only=False):
        r = np.isin(self.hol, list(hols))
        if fit_only:
            r &= self.ok
        return np.flatnonzero(r)


def score(d: Data, tt_hat: np.ndarray, mask=None) -> dict:
    """Same filter/metrics as pipeline/backtest.py score(): usable & tt not null & tt_hat not null."""
    m = d.ok & np.isfinite(tt_hat)
    if mask is not None:
        m &= mask
    e = tt_hat[m] - d.tt[m]
    dm = m & d.day
    return {"mae": float(np.abs(e).mean()), "mae_day": float(np.abs(tt_hat[dm] - d.tt[dm]).mean()),
            "bias": float(e.mean()), "n": int(m.sum())}


def per_holiday(d: Data, tt_hat: np.ndarray) -> list[float]:
    return [score(d, tt_hat, d.hol == h)["mae"] for h in range(len(HOLIDAYS))]
