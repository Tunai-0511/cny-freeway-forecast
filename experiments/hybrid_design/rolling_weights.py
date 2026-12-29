"""事後檢查（看過測試期之後才做，不改正式系統）：混合系統的權重如果跟著新的連假更新，壅塞時段的誤差會不會變小。

正式系統的權重只用驗證期 6 個連假決定，之後固定。這裡比較兩種更新方式，成員、分情況的方法、收縮 s 都和正式系統一樣：
  rolling  往前滾動：評某個測試連假時，權重用「窗口在該連假的訓練截止日以前就結束」的所有連假決定（驗證期＋更早的測試連假），沒有偷看
  loho     留一連假：驗證＋測試 20 個連假輪流拿掉一個、用其餘 19 個決定權重。會用到比較晚的連假，只當作
           「2027 的權重改用全部 20 個連假決定」大概會怎樣的估計
輸出：results/eval/rolling_weights.json        用法：python -I experiments/hybrid_design/rolling_weights.py（約 20 秒）
"""
import json
import sys
from pathlib import Path

import numpy as np
import polars as pl

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))
import backtest as bt  # noqa: E402
import e1_evaluate as e1  # noqa: E402
import m7_hybrid as m7  # noqa: E402

H = json.loads((ROOT / "results/params/HYB.json").read_text())
KEY = ["corridor", "date", "hour"]


def load(split, name, extra=()):
    return bt.load_pred(name, split).filter(pl.col("usable") & pl.col("tt").is_not_null()).select(*KEY, *extra, pl.col("tt_hat").cast(pl.Float64).alias(name))


def main():
    mem = H["members"]
    d = []
    for sp in ("valid", "test"):
        x = load(sp, mem[0], ("hol_ref", "tt", "ff"))
        for m in [*mem[1:], "HYB"]:
            x = x.join(load(sp, m), on=KEY, how="inner")
        d.append(x.with_columns(pl.lit(sp).alias("split")))
    d = pl.concat(d)
    f = {x["holiday"]: x for x in pl.read_csv(ROOT / "data/folds.csv", try_parse_dates=True).filter(pl.col("split").is_in(["valid", "test"])).to_dicts()}
    P, tt, ff, hol = d.select(mem).to_numpy(), d["tt"].to_numpy().astype(float), d["ff"].to_numpy().astype(float), d["hol_ref"].to_numpy()
    reg = np.searchsorted(H["cuts"], d[H["regime_model"]].to_numpy() / ff, side="right")
    test, jam, s = d["split"].to_numpy() == "test", tt >= e1.CONGEST * ff, H["final"]["s"]

    def weights(hols):
        tr = np.isin(hol, list(hols))
        a = np.zeros(len(mem))
        a[np.abs(P[tr] - tt[tr, None]).mean(0).argmin()] = 1
        return np.array([(1 - s) * m7.l1_weights(P[tr & (reg == g)], tt[tr & (reg == g)]) + s * a for g in range(3)])

    def score(p, m):
        e = (p - tt)[m]
        return {"n": int(m.sum()), "mae": round(float(np.abs(e).mean()), 3), "mse": round(float((e ** 2).mean()), 1), "rmse": round(float(np.sqrt((e ** 2).mean())), 2), "bias": round(float(e.mean()), 2)}

    both = lambda p: {"all": score(p, test), "jam": score(p, test & jam)}
    now = (P * weights([h for h, x in f.items() if x["split"] == "valid"])[reg]).sum(1)
    assert np.abs(now - d["HYB"].to_numpy())[test].max() < 1e-2, "和正式系統的預測對不起來"
    roll, loho, used = np.full(len(tt), np.nan), np.full(len(tt), np.nan), {}
    for h, x in f.items():
        if x["split"] != "test":
            continue
        q, early = hol == h, [g for g, y in f.items() if y["win_end"] <= x["train_end"]]
        used[h] = len(early)
        roll[q] = (P[q] * weights(early)[reg[q]]).sum(1)
        loho[q] = (P[q] * weights([g for g in f if g != h])[reg[q]]).sum(1)
    W = weights(f)
    out = {"now": both(now), "rolling": both(roll), "loho": both(loho), "ref": both(P[:, mem.index(H["regime_model"])]), "n_early": used, "s": s, "members": mem,
           "weights_all20": [[round(float(v), 4) for v in w] for w in W]}
    (ROOT / "results/eval/rolling_weights.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    for k in ("now", "rolling", "loho", "ref"):
        print(k, out[k])
    print(used, "\n", mem, "\n", W.round(3))


if __name__ == "__main__":
    main()
