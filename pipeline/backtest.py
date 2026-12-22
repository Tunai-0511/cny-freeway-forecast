"""回測框架：所有模型用同一套切分、同一套評分。

模型只要有兩個方法：
    fit(train: pl.DataFrame) -> None          train＝訓練截止日以前、usable 的列（含普通日；要只用連假窗口的自己篩）
    predict(test: pl.DataFrame) -> np.ndarray 回傳每一列的 y（ln(行車時間 ÷ ff)）預測值

run(name, make, split) 對 split（valid／test／forecast）裡的每個連假：
    訓練資料＝ date ≤ train_end 且 usable；測試資料＝這個連假窗口（前後各 3 天）的全部列
    預測存到 data/preds/{name}.{split}.parquet，回傳同一份表
評分只算「有目標值、usable」的格子，單位換回分鐘。
"""
import os
import sys
import time
from pathlib import Path

# 這台是 10 大核＋10 小核；執行緒開太多反而慢（LightGBM 預設 20 執行緒比 8 執行緒慢 4 倍以上）
for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(k, "8")

import numpy as np  # noqa: E402
import polars as pl  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA  # noqa: E402

PRED_DIR = DATA / "preds"
DAY_HOURS = (6, 21)          # 「白天」＝ 6～21 時出發（夜間很多路段施工封閉，也很少人那時出門）
_TABLE = None


def table() -> pl.DataFrame:
    global _TABLE
    if _TABLE is None:
        _TABLE = pl.read_parquet(DATA / "model_table.parquet")
    return _TABLE


def folds(split: str) -> list[dict]:
    f = pl.read_csv(DATA / "folds.csv", try_parse_dates=True)
    return f.filter(pl.col("split") == split).sort("win_start").to_dicts()


def fold_data(f: dict) -> tuple[pl.DataFrame, pl.DataFrame]:
    tb = table()
    train = tb.filter((pl.col("date") <= f["train_end"]) & pl.col("usable"))
    test = tb.filter(pl.col("hol_ref") == f["holiday"])
    return train, test


def run(name: str, make, split: str = "valid", verbose: bool = True) -> pl.DataFrame:
    """make(fold_dict) -> model。回傳並存檔每個測試格子的預測。"""
    out, t_fit, t_pred = [], 0.0, 0.0
    for f in folds(split):
        train, test = fold_data(f)
        m = make(f)
        t0 = time.perf_counter()
        m.fit(train)
        t1 = time.perf_counter()
        yhat = np.asarray(m.predict(test), dtype=np.float64)
        t2 = time.perf_counter()
        t_fit, t_pred = t_fit + t1 - t0, t_pred + t2 - t1
        if yhat.shape != (test.height,):
            raise ValueError(f"{name} 在 {f['holiday']} 回傳 {yhat.shape}，應該是 ({test.height},)")
        out.append(test.select("corridor", "t", "date", "hour", "hol_ref", "pos_key", "y", "tt", "ff", "usable")
                   .with_columns(pl.Series("y_hat", yhat), pl.lit(name).alias("model")))
    pred = pl.concat(out).with_columns((pl.col("ff") * pl.col("y_hat").exp()).alias("tt_hat"))
    pred = pred.with_columns(pl.lit(t_fit).alias("fit_sec"), pl.lit(t_pred).alias("pred_sec"))
    PRED_DIR.mkdir(exist_ok=True)
    pred.write_parquet(PRED_DIR / f"{name}.{split}.parquet")
    if verbose and split != "forecast":
        s = score(pred)
        print(f"  {name:<28s} {split}: MAE {s['mae']:.2f} 分（白天 {s['mae_day']:.2f}）、MAPE {s['mape']:.1%}、"
              f"訓練 {t_fit:.1f}s、預測 {t_pred:.2f}s")
    return pred


def score(pred: pl.DataFrame, by: list[str] | None = None) -> dict | pl.DataFrame:
    p = pred.filter(pl.col("usable") & pl.col("tt").is_not_null() & pl.col("tt_hat").is_not_null())
    day = pl.col("hour").is_between(*DAY_HOURS)
    aggs = [
        (pl.col("tt_hat") - pl.col("tt")).abs().mean().alias("mae"),
        (pl.col("tt_hat") - pl.col("tt")).abs().filter(day).mean().alias("mae_day"),
        ((pl.col("tt_hat") - pl.col("tt")).abs() / pl.col("tt")).mean().alias("mape"),
        (pl.col("tt_hat") - pl.col("tt")).mean().alias("bias"),
        pl.len().alias("n"),
    ]
    if by:
        return p.group_by(by).agg(aggs).sort(by)
    return p.select(aggs).to_dicts()[0]


def load_pred(name: str, split: str) -> pl.DataFrame:
    return pl.read_parquet(PRED_DIR / f"{name}.{split}.parquet")
