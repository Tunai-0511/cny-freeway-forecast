"""第 0 階：兩個不用學的基準。後面每個模型都要先贏過它們，才算有用。

B0「照平常的星期幾」：目標日前 240～120 天、同路線、同星期類別、同小時的普通日中位數（s6 的 ref_wk）。
    等於完全不管連假，代表「不知道要放假」的人會怎麼估。
B1「查歷史表」：訓練期所有連假裡，同路線、同「位置」、同小時的 y 中位數。
    位置怎麼定是關鍵（pos_key，見 s6）：
      春節核心日 → 距初一幾天（cny-2＝小年夜…）；其他連假 → 連假長度×第幾天（L3d1…）；
      連假前 1～3 天 → pre1～3；收假後 1～3 天 → post1～3；最後一天 → last（春節另外一組，c 開頭）
    對照組 B1-naive 用原本設計的「連假第幾天」（春節也一樣），看農曆對齊值多少。
    查不到同位置的（例如第一次出現的 5 天連假）退回去用比較粗的鍵，最後退回 B0。

用法：python -I pipeline/m0_baselines.py [valid|test|both]
"""
import sys
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import backtest as bt  # noqa: E402


def key_full(df: pl.DataFrame) -> pl.Expr:
    """主要的位置鍵：春節的前後幾天、最後一天和其他連假分開。"""
    return (pl.when(pl.col("cny") & ~pl.col("pos_key").str.starts_with("cny")).then(pl.lit("c") + pl.col("pos_key"))
            .otherwise(pl.col("pos_key")))


def key_coarse(df: pl.DataFrame) -> pl.Expr:
    """退一步：非春節連假不分長度，只看第幾天（L5d2 → d2）。"""
    return pl.col("_k1").str.replace(r"^L\d+", "")


def key_naive(df: pl.DataFrame) -> pl.Expr:
    """原本設計的「連假第幾天」：春節也用第幾天，不分長度。"""
    return (pl.when(pl.col("rel_start") < 0).then(pl.format("pre{}", -pl.col("rel_start")))
            .when(pl.col("rel_end") > 0).then(pl.format("post{}", pl.col("rel_end")))
            .otherwise(pl.format("d{}", pl.col("rel_start") + 1)))


class B0:
    """照平常的星期幾。"""

    def fit(self, train):
        # 參考窗口剛好沒有資料的小時（高雄線深夜施工封閉），用訓練期同路線、同小時的普通日中位數補
        self.fill = (train.filter(pl.col("normal")).group_by("corridor", "hour")
                     .agg(pl.col("y").median().alias("_fill")))

    def predict(self, test):
        t = test.join(self.fill, on=["corridor", "hour"], how="left")
        return t.select(pl.coalesce("y_ref", "_fill", pl.lit(0.0))).to_series().to_numpy()


class Lookup:
    """查歷史表：同路線、同位置、同小時的中位數。"""

    def __init__(self, naive=False, normalize=False):
        self.naive, self.normalize = naive, normalize
        self.b0 = B0()

    def _keys(self, df):
        if self.naive:
            return df.with_columns(key_naive(df).alias("_k1")).with_columns(pl.col("_k1").alias("_k2"))
        return (df.with_columns(key_full(df).alias("_k1"))
                .with_columns(key_coarse(df).alias("_k2")))

    def _target(self, df):
        # normalize：先扣掉「這段期間平常就偏塞多少」（ref_mid），查表後再加回測試期的水準
        return pl.col("y") - pl.col("ref_mid").log() if self.normalize else pl.col("y")

    def fit(self, train):
        self.b0.fit(train)
        w = self._keys(train.filter(pl.col("hol_ref").is_not_null())).with_columns(self._target(train).alias("_v"))
        self.t1 = w.group_by("corridor", "_k1", "hour").agg(pl.col("_v").median().alias("_p1"))
        self.t2 = w.group_by("corridor", "_k2", "hour").agg(pl.col("_v").median().alias("_p2"))

    def predict(self, test):
        t = (self._keys(test).with_row_index("_i")
             .join(self.t1, on=["corridor", "_k1", "hour"], how="left")
             .join(self.t2, on=["corridor", "_k2", "hour"], how="left").sort("_i"))
        p = t.select(pl.coalesce("_p1", "_p2")).to_series().to_numpy().astype(float)
        if self.normalize:
            p = p + np.log(t["ref_mid"].to_numpy())
        miss = np.isnan(p)
        if miss.any():
            p[miss] = self.b0.predict(test)[miss]
        self.coverage = 1 - miss.mean()
        return p

    def oof(self, train: pl.DataFrame) -> np.ndarray:
        """給「學殘差」的模型用：訓練資料每一列的查表值，但查表時拿掉這一列自己所屬的連假（留一連假）。
        不這樣做的話，只出現過一次的位置（例如某個 5 天連假的第 3 天）查到的就是自己的答案，殘差全是 0。
        連假窗口外的日子沒有位置可查，用 B0。"""
        out = np.full(train.height, np.nan)
        idx = train.with_row_index("_r")
        win = idx.filter(pl.col("hol_ref").is_not_null())
        for h in win["hol_ref"].unique().to_list():
            part = win.filter(pl.col("hol_ref") == h)
            m = Lookup(naive=self.naive, normalize=self.normalize)
            m.fit(train.filter(pl.col("hol_ref").is_null() | (pl.col("hol_ref") != h)))
            out[part["_r"].to_numpy()] = m.predict(part.drop("_r"))
        rest = idx.filter(pl.col("hol_ref").is_null())
        if rest.height:
            b0 = B0()
            b0.fit(train)
            out[rest["_r"].to_numpy()] = b0.predict(rest.drop("_r"))
        return out


MODELS = {
    "B0_weekday": lambda f: B0(),
    "B1_lookup_naive": lambda f: Lookup(naive=True),
    "B1_lookup": lambda f: Lookup(),
    "B1_lookup_norm": lambda f: Lookup(normalize=True),
}

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "valid"
    splits = ["valid", "test"] if which == "both" else [which]
    for split in splits:
        print(f"== {split}")
        for name, make in MODELS.items():
            bt.run(name, make, split)
