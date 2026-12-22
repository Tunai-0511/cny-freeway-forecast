"""第 7 階：混合系統（HYB）：把多個模型的預測，依「事前預測的塞車程度」分情況加權，混成一個預測。

為什麼
  使用者 12/10：要的是「使用多個模型讓預測更準」，不是比較完挑一個。驗證期 6 個連假裡，沒有一個模型每次都最準
  （LightGBM 最準 3 次，LSTM、B1 查表（連假第幾天）、B1 查表＋水準校正各 1 次），
  單一模型各有擅長的情況：查表、KNN 抓得到平常的水準，LightGBM 比較會抓塞車。所以把它們的預測加權平均，權重隨情況改變。

做法（權重只用驗證期的預測決定；測試期只評一次）
  1. 情況：用查表法（B1_lookup_norm，只用歷史資料，事前就知道）預測的「行車時間 ÷ 不塞時」r 分三種：
     r < 1.1（預計不塞）、1.1 ≤ r < 1.3（預計車多）、r ≥ 1.3（預計塞車；1.3 倍也是報告裡「塞車」的定義）。
  2. 每種情況各解一個線性規劃：權重 ≥ 0、加總 1，讓「加權後的分鐘數」和實際行車時間的絕對誤差總和最小
     （評分就是分鐘 MAE，所以直接最小化它）。某種情況在訓練連假裡可用的列少於 MIN_ROWS，就併到相鄰的情況。
  3. 收縮：最終權重＝(1−s)·情況權重＋s·單一最佳成員（訓練連假上 MAE 最小的那個，6 個 fold 都是 LightGBM）。
     s 用內層留一連假選（0～1，每 0.05 一格；同分取大的 s，比較保守）。只有 5 個訓練連假，權重估得不穩，
     收縮讓它不要離最穩的單一模型太遠。
  4. 驗證分數用巢狀留一連假：輪流拿掉一個驗證連假，1～3 全部只用另外 5 個連假決定，再預測拿掉的那個；
     6 個拿掉的預測合起來就是 HYB.valid（混合這一層沒有用被評分的那個連假來定；但成員各自的設定是用全部 6 個驗證連假挑的，
     所以 HYB 的驗證分數和單一模型的驗證分數一樣，帶著調參的樂觀）。
  5. 測試期與 2027 預測：用全部 6 個驗證連假定權重（s 用這 6 個連假的留一連假選），
     套到各成員的 test／forecast 預測上。測試期評的就是 2027 要用的同一個系統。

成員（MEMBERS）
  前面做過的單一模型裡的 8 個，拿掉三個：
  * B0（照平常星期幾）：放進來權重一律是 0，分數完全一樣。
  * M5（LSTM）：太慢（單獨跑測試期 14 個連假的訓練＋預測約是 LightGBM 的 60 多倍；驗證期記下的秒數是調參時
    多個行程同時用 GPU 量的，偏高，不拿來比），而且忽好忽壞；加回來巢狀分數變差。
    拿掉 M5 是看過巢狀結果之後才決定的。
  * M6（混合專家）：要用 GPU、秒數約是其他 8 個成員加總的 6 倍；加回來巢狀 MAE 只少 0.010 分，
    沒過專案事先定的採用門檻（合併 MAE 至少少 0.05 分、6 個連假至少贏 4 個；m5、m6 的 fixcheck 用的也是這個門檻），
    所以用比較簡單的 8 成員版。這是依驗證期決定的；拿掉它只會讓驗證分數變差，不會偏樂觀
    （M6 的單一模型測試期成績比 LightGBM 好，所以這個決定也不是往測試期好看的方向挑）。
  HYB.json 的 sensitivity 記下「加回 M6」「加回 M5」「加回 B0」用同樣巢狀驗證的分數；
  四類混合方法的比較、「連挑設定也放進巢狀驗證」的分數、評審比較 8／9 成員版的紀錄在 experiments/hybrid_design/。
  報告 5.9 節照實寫。

輸出
  data/preds/HYB.{valid,test,forecast}.parquet  欄位和其他模型一樣（model＝HYB；y_hat＝ln(tt_hat ÷ ff)）
  results/params/HYB.json                       最終權重表、每個外層 fold 的 s 與權重、逐連假分數、成員成本、敏感度
用法：python -I pipeline/m7_hybrid.py           # 巢狀驗證 → 用 6 個驗證連假定權重 → 套到 test、forecast
      python -I pipeline/m7_hybrid.py valid     # 只做巢狀驗證（不讀 test／forecast）
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import polars as pl
import scipy.sparse as sp
from scipy.optimize import linprog

sys.path.insert(0, str(Path(__file__).resolve().parent))
import backtest as bt  # noqa: E402
from common import RESULTS  # noqa: E402

NAME = "HYB"
MEMBERS = ["B1_lookup_naive", "B1_lookup", "B1_lookup_norm", "M1a_ols_main", "M1b_ridge", "M2_knn", "M3_kmeans",
           "M4_lgbm"]
REGIME_MODEL = "B1_lookup_norm"      # 用它的預測判斷「預計多塞」（只用歷史資料，事前就知道）
CUTS = (1.1, 1.3)                    # r＝exp(y_hat) 的切點
REGIMES = ["預計不塞（r<1.1）", "預計車多（1.1≤r<1.3）", "預計塞車（r≥1.3）"]
MIN_ROWS = 500                       # 每種情況在訓練連假裡至少要有的可用列數，不夠就併到相鄰的情況
S_GRID = np.round(np.arange(0.0, 1.0 + 1e-9, 0.05), 2)
KEY = ["corridor", "t"]
SHARED = ["date", "hour", "hol_ref", "pos_key", "y", "tt", "ff", "usable"]
PARAMS = RESULTS / "params"


# ---------------------------------------------------------------- 資料
def load(split: str, members: list[str] | None = None) -> dict:
    """各成員在 split 的預測排成矩陣（分鐘），檢查所有成員的格子與目標值完全一致。members 預設是 MEMBERS。"""
    members = list(MEMBERS if members is None else members)
    names = list(dict.fromkeys(members + [REGIME_MODEL]))
    base, P, cost, yreg = None, {}, {}, None
    for m in names:
        p = bt.load_pred(m, split).sort(KEY)
        if base is None:
            base = p.select(KEY + SHARED)
        elif not p.select(KEY + SHARED).equals(base):
            raise ValueError(f"{m}.{split} 的格子或目標值和其他成員對不起來")
        if p["tt_hat"].null_count() or p["y_hat"].null_count():
            raise ValueError(f"{m}.{split} 有空的預測")
        P[m] = p["tt_hat"].to_numpy().astype(np.float64)
        cost[m] = {"fit_sec": float(p["fit_sec"][0]), "pred_sec": float(p["pred_sec"][0])}
        if m == REGIME_MODEL:
            yreg = p["y_hat"].to_numpy().astype(np.float64)
    tt = base["tt"].cast(pl.Float64).fill_null(np.nan).to_numpy()
    usable = base["usable"].to_numpy().astype(bool)
    return dict(frame=base, members=members, P=np.column_stack([P[m] for m in members]), cost=cost, tt=tt,
                hol=base["hol_ref"].to_numpy(), hour=base["hour"].to_numpy(),
                fit=usable & ~np.isnan(tt),                     # 擬合與評分都只用這些列（和 backtest.score 一樣）
                regime=np.searchsorted(CUTS, np.exp(yreg), side="right"))


# ---------------------------------------------------------------- 線性規劃：分鐘 L1、權重在單形上
LP_LOG: list[dict] = []              # 每次解線性規劃用了哪種解法（寫進 HYB.json 的 lp_solves）


def l1_weights(P: np.ndarray, y: np.ndarray) -> np.ndarray:
    """min Σ|y − P w|，w ≥ 0、Σw = 1。
    先解對偶問題（max y'λ + μ，P'λ + μ ≤ 0，−1 ≤ λ ≤ 1）：限制式只有成員數那麼多，比原問題快很多；
    w＝對偶限制式的影子價格，用強對偶（兩邊目標值相等）檢查解是對的。
    備援：HiGHS 的對偶單純形法偶爾回傳 status 15（評審重算時，9 成員、換一種列順序的 66 個 LP 裡遇過 1 次），
    這時改用內點法解同一個對偶問題；再不行就直接解原問題（w, e⁺, e⁻ ≥ 0，P w + e⁺ − e⁻ = y，Σw = 1，min Σe）。"""
    n, M = P.shape

    def dual(method):
        res = linprog(np.r_[-y, -1.0], A_ub=np.hstack([P.T, np.ones((M, 1))]), b_ub=np.zeros(M),
                      bounds=[(-1, 1)] * n + [(None, None)], method=method)
        if res.status != 0 or res.ineqlin is None:
            return None
        w = np.maximum(-res.ineqlin.marginals, 0.0)
        if w.sum() <= 0:
            return None
        w = w / w.sum()
        l1 = float(np.abs(y - P @ w).sum())
        return w if abs(l1 + res.fun) <= 1e-6 * max(1.0, l1) else None

    def primal():
        A = sp.vstack([sp.hstack([sp.csr_matrix(P), sp.eye(n), -sp.eye(n)]),
                       sp.csr_matrix(np.r_[np.ones(M), np.zeros(2 * n)][None, :])])
        res = linprog(np.r_[np.zeros(M), np.ones(2 * n)], A_eq=A, b_eq=np.r_[y, 1.0],
                      bounds=[(0, None)] * (M + 2 * n), method="highs")
        if res.status != 0:
            return None
        w = np.maximum(res.x[:M], 0.0)
        return w / w.sum()

    for name, solve in (("dual-simplex", lambda: dual("highs")), ("dual-ipm", lambda: dual("highs-ipm")),
                        ("primal", primal)):
        w = solve()
        if w is not None:
            LP_LOG.append({"n": int(n), "method": name, "l1": float(np.abs(y - P @ w).sum())})
            return w
    raise RuntimeError(f"三種解法都失敗（{n} 列 × {M} 個成員）")


def merge_regimes(counts: np.ndarray) -> np.ndarray:
    """列數不夠的情況併到相鄰（列數較少的那一側）的情況；回傳 情況 → 組別。"""
    K = len(counts)
    grp = list(range(K))
    while len(set(grp)) > 1:
        gc = {g: int(sum(counts[c] for c in range(K) if grp[c] == g)) for g in set(grp)}
        small = [g for g in gc if gc[g] < MIN_ROWS]
        if not small:
            break
        g = min(small, key=lambda x: (gc[x], x))
        cells = [c for c in range(K) if grp[c] == g]
        nb = {grp[n] for c in cells for n in (c - 1, c + 1) if 0 <= n < K} - {g}
        h = min(nb, key=lambda x: (gc[x], x))
        grp = [h if x == g else x for x in grp]
    u = sorted(set(grp))
    return np.array([u.index(x) for x in grp])


# ---------------------------------------------------------------- 混合器
class Hybrid:
    """fit(連假集合)：每種情況一組權重＋單一最佳成員；同一個連假集合只算一次（巢狀留一連假會重複用到）。"""

    def __init__(self, d: dict):
        self.d, self.cache = d, {}

    def fit(self, hols) -> dict:
        key = frozenset(hols)
        if key not in self.cache:
            d = self.d
            tr = d["fit"] & np.isin(d["hol"], list(hols))
            mae = np.abs(d["P"][tr] - d["tt"][tr, None]).mean(0)
            gmap = merge_regimes(np.bincount(d["regime"][tr], minlength=len(REGIMES)))
            W = np.zeros((gmap.max() + 1, d["P"].shape[1]))
            n_g = []
            for g in range(len(W)):
                rows = tr & np.isin(d["regime"], np.nonzero(gmap == g)[0])
                W[g] = l1_weights(d["P"][rows], d["tt"][rows])
                n_g.append(int(rows.sum()))
            self.cache[key] = dict(gmap=gmap, W=W, anchor=int(np.argmin(mae)), n_g=n_g, train_mae=mae)
        return self.cache[key]

    def weights(self, f: dict, s: float) -> np.ndarray:
        """每種情況（不是組別）最後用的權重：(1−s)·情況權重＋s·單一最佳成員。"""
        a = np.zeros(len(self.d["members"]))
        a[f["anchor"]] = 1.0
        return (1 - s) * f["W"][f["gmap"]] + s * a

    def parts(self, f: dict, rows: np.ndarray, d: dict | None = None) -> tuple[np.ndarray, np.ndarray]:
        """(情況權重的預測, 單一最佳成員的預測)；d 預設是驗證期，也可以傳 test／forecast 的資料。"""
        d = self.d if d is None else d
        P = d["P"][rows]
        return (P * f["W"][f["gmap"][d["regime"][rows]]]).sum(1), P[:, f["anchor"]]


def choose_s(bl: Hybrid, hols: list[str]) -> tuple[float, list[float]]:
    """在 hols 上做留一連假：每次用其餘連假定權重、預測拿掉的連假，畫出 s 的誤差曲線，取最低點（同分取大的 s）。"""
    d = bl.d
    reg, anc = np.full(len(d["tt"]), np.nan), np.full(len(d["tt"]), np.nan)
    for j in hols:
        te = d["hol"] == j
        reg[te], anc[te] = bl.parts(bl.fit([h for h in hols if h != j]), te)
    m = d["fit"] & np.isin(d["hol"], hols)
    curve = [float(np.abs((1 - s) * reg[m] + s * anc[m] - d["tt"][m]).mean()) for s in S_GRID]
    lo = min(curve)
    return float(max(s for s, v in zip(S_GRID, curve) if v <= lo + 1e-12)), curve


def nested(bl: Hybrid, hols: list[str]) -> tuple[np.ndarray, dict]:
    """外層留一連假：拿掉 H，s 和權重都只用其餘 5 個連假決定，再預測 H。"""
    d = bl.d
    out, folds = np.full(len(d["tt"]), np.nan), {}
    for H in hols:
        T = [h for h in hols if h != H]
        s, curve = choose_s(bl, T)
        f = bl.fit(T)
        te = d["hol"] == H
        reg, anc = bl.parts(f, te)
        out[te] = (1 - s) * reg + s * anc
        folds[H] = {"s": s, "inner_curve": curve, "anchor": d["members"][f["anchor"]], "groups": f["gmap"].tolist(),
                    "n_rows": f["n_g"], "weights": bl.weights(f, s).round(6).tolist()}
    return out, folds


# ---------------------------------------------------------------- 敏感度：換一組成員，同樣的巢狀驗證
ALTS = {"加回 M6（混合專家）": MEMBERS + ["M6_moe"],
        "加回 M5（LSTM）": MEMBERS + ["M5_lstm"],
        "加回 B0（照平常星期幾）": ["B0_weekday"] + MEMBERS}


def nested_score(members: list[str], hols: list[str]) -> dict:
    """只用驗證期：這組成員的巢狀留一連假 MAE、逐連假 MAE（評分列和 backtest.score 一樣：usable 且有實際值）。"""
    d = load("valid", members)
    nest, folds = nested(Hybrid(d), hols)
    m = d["fit"]
    hol = {h: float(np.abs(nest[m & (d["hol"] == h)] - d["tt"][m & (d["hol"] == h)]).mean()) for h in hols}
    return {"members": members, "mae": float(np.abs(nest[m] - d["tt"][m]).mean()), "by_holiday": hol,
            "s": [folds[h]["s"] for h in hols]}


# ---------------------------------------------------------------- 輸出
def write_pred(d: dict, tt_hat: np.ndarray, split: str, used: list[str], t_fit: float, t_pred: float) -> pl.DataFrame:
    """和 backtest.run 存的欄位一樣；成本＝用到的成員在這個 split 的訓練／預測秒數加總＋混合本身的時間。"""
    fit_sec = sum(d["cost"][m]["fit_sec"] for m in used) + t_fit
    pred_sec = sum(d["cost"][m]["pred_sec"] for m in used) + t_pred
    pred = (d["frame"].with_columns(pl.Series("tt_hat", tt_hat))
            .with_columns((pl.col("tt_hat") / pl.col("ff")).log().alias("y_hat"), pl.lit(NAME).alias("model"),
                          pl.lit(fit_sec).alias("fit_sec"), pl.lit(pred_sec).alias("pred_sec"))
            .select("corridor", "t", "date", "hour", "hol_ref", "pos_key", "y", "tt", "ff", "usable",
                    "y_hat", "model", "tt_hat", "fit_sec", "pred_sec"))
    pred.write_parquet(bt.PRED_DIR / f"{NAME}.{split}.parquet")
    return pred


def by_holiday(pred: pl.DataFrame) -> dict:
    return {r["hol_ref"]: r["mae"] for r in bt.score(pred, by=["hol_ref"]).to_dicts()}


def main(mode: str = "all"):
    hols = [f["holiday"] for f in bt.folds("valid")]
    d = load("valid")
    bl = Hybrid(d)
    t0 = time.perf_counter()
    nest, folds = nested(bl, hols)
    s_fin, curve = choose_s(bl, hols)
    f = bl.fit(hols)
    W = bl.weights(f, s_fin)                                   # 每種情況 × 成員
    t_fit = time.perf_counter() - t0
    # 欠擬合／過擬合檢查（只用驗證期）：s 是混合系統的複雜度旋鈕（0＝每種情況的權重完全自由，1＝只用單一最佳成員）。
    # 訓練誤差＝用 6 個連假定權重、再評同樣 6 個連假；驗證誤差＝choose_s 的留一連假曲線。
    reg_in, anc_in = bl.parts(f, d["fit"])
    train_curve = [float(np.abs((1 - s) * reg_in + s * anc_in - d["tt"][d["fit"]]).mean()) for s in S_GRID]
    def in_use(Ws):          # 權重不是 0 的成員，加上判斷情況用的模型（它的預測一定要算）
        return [m for m in dict.fromkeys(MEMBERS + [REGIME_MODEL])
                if m == REGIME_MODEL or max(float(np.max(np.asarray(w)[:, MEMBERS.index(m)])) for w in Ws) > 1e-9]
    used = in_use([W])
    used_nested = in_use([fo["weights"] for fo in folds.values()])
    pv = write_pred(d, nest, "valid", used_nested, t_fit, 0.0)
    sv = bt.score(pv)
    anchor = d["members"][f["anchor"]]
    sa = bt.score(bt.load_pred(anchor, "valid"))
    hv, ha = by_holiday(pv), by_holiday(bt.load_pred(anchor, "valid"))
    print(f"  {NAME} valid（巢狀留一連假）：MAE {sv['mae']:.4f}（白天 {sv['mae_day']:.4f}，偏差 {sv['bias']:+.3f}）"
          f"；{anchor} {sa['mae']:.4f}；贏 {sum(hv[h] < ha[h] for h in hols)}/{len(hols)} 個連假")
    for H in hols:
        print(f"    {H:<8s} {hv[H]:.4f} vs {ha[H]:.4f}（{hv[H] - ha[H]:+.4f}） s={folds[H]['s']:.2f}")
    print(f"  最終（6 個驗證連假）：s={s_fin:.2f}，單一最佳成員 {anchor}，各情況列數 {f['n_g']}，組別 {f['gmap'].tolist()}")
    for k, lab in enumerate(REGIMES):
        print(f"    {lab:<16s} " + "、".join(f"{MEMBERS[j]} {W[k, j] * 100:.1f}%" for j in np.argsort(-W[k]) if W[k, j] > 5e-4))

    rec = {
        "model": NAME, "members": MEMBERS, "regime_model": REGIME_MODEL, "cuts": list(CUTS), "regimes": REGIMES,
        "min_rows": MIN_ROWS, "s_grid": S_GRID.tolist(),
        "valid": {**sv, "by_holiday": hv, "anchor_by_holiday": ha, "anchor_mae": sa["mae"],
                  "wins": int(sum(hv[h] < ha[h] for h in hols)), "n_holidays": len(hols)},
        "folds": folds,
        "final": {"s": s_fin, "loho_curve": curve, "train_curve": train_curve, "anchor": anchor, "groups": f["gmap"].tolist(), "n_rows": f["n_g"],
                  "regime_weights": f["W"][f["gmap"]].round(6).tolist(), "weights": W.round(6).tolist(),
                  "train_mae": dict(zip(MEMBERS, f["train_mae"].round(4).tolist())),
                  "regime_share_valid": np.bincount(d["regime"][d["fit"]], minlength=len(REGIMES)).tolist()},
        "used": used, "used_nested": used_nested, "combine_sec": t_fit,
        "member_cost": {m: d["cost"][m] for m in d["cost"]},
    }
    # 敏感度（只用驗證期）：自己的分數用同一個函式重算一次，必須和上面 bt.score 的結果一樣
    me = nested_score(MEMBERS, hols)
    assert abs(me["mae"] - sv["mae"]) < 1e-9, (me["mae"], sv["mae"])
    rec["sensitivity"] = {}
    for lab, mem in ALTS.items():
        x = nested_score(mem, hols)
        x["wins"] = int(sum(x["by_holiday"][h] < ha[h] for h in hols))
        rec["sensitivity"][lab] = x
        print(f"  敏感度 {lab:<14s} 巢狀 MAE {x['mae']:.4f}（{'+' if x['mae'] >= sv['mae'] else ''}{x['mae'] - sv['mae']:.4f}），"
              f"贏 {anchor} {x['wins']}/{len(hols)}")
    rec["excluded_cost_valid"] = {m: {k: float(bt.load_pred(m, "valid")[k][0]) for k in ("fit_sec", "pred_sec")}
                                  for m in ("B0_weekday", "M5_lstm", "M6_moe") if m not in MEMBERS}
    if mode == "all":
        for split in ("test", "forecast"):
            e = load(split)
            t1 = time.perf_counter()
            rows = np.ones(len(e["tt"]), bool)
            reg, anc = bl.parts(f, rows, e)
            p = write_pred(e, (1 - s_fin) * reg + s_fin * anc, split, used, 0.0, time.perf_counter() - t1)
            rec[f"regime_share_{split}"] = np.bincount(e["regime"], minlength=len(REGIMES)).tolist()
            print(f"  {NAME} {split}：{p.height} 列（只產生預測；分數由 e1 評一次）")
    rec["lp_solves"] = {"total": len(LP_LOG), "by_method": {k: sum(x["method"] == k for x in LP_LOG) for k in
                                                         dict.fromkeys(x["method"] for x in LP_LOG)},
                        "fallbacks": [x for x in LP_LOG if x["method"] != "dual-simplex"]}
    print(f"  線性規劃：共 {len(LP_LOG)} 次，{rec['lp_solves']['by_method']}")
    PARAMS.mkdir(parents=True, exist_ok=True)
    (PARAMS / f"{NAME}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1, default=float))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "all")
