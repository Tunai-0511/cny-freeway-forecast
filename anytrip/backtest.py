"""驗證 engine：1) 用當天的真實路況開，和 s5_relay 的目標值一不一樣；2) 只用以前的日子猜，差幾分鐘。
設定（看最近幾天）只用 valid（2023-09～2024-12）選；test（2025-01～2026-10-05）選完才看一次。
用法：python -I anytrip/backtest.py parity|valid|test"""
import datetime as dt
import sys
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engine as E

SPAN = {"N1_TPE_TXG": ("N1", 33.9, 177.4), "N1_TPE_KHH": ("N1", 33.9, 364.0), "N3_TPE_TXG": ("N3", 44.7, 210.0), "N5_TPE_ILA": ("N5", 0.0, 30.9),
        "N1_TXG_TPE": ("N1", 177.4, 33.9), "N1_KHH_TPE": ("N1", 364.0, 33.9), "N3_TXG_TPE": ("N3", 210.0, 44.7), "N5_ILA_TPE": ("N5", 43.8, 0.1)}
GAP = 119


def di(d): return (d - E.FIRST).days


def random_trips(L, n=60, seed=7):
    """同一條國道上隨機兩個交流道、至少 20 公里。"""
    rng, C, out = np.random.default_rng(seed), E.chains(), []
    while len(out) < n:
        road = rng.choice(["N1", "N1", "N3", "N3", "N5"])
        ic = C[(road, "S")]["ic"]
        a, b = rng.choice(len(ic), 2, replace=False)
        if abs(ic[a][1] - ic[b][1]) >= 20: out.append((f"{road} {ic[a][0]}→{ic[b][0]}", E.pieces(L, road, ic[a][1], ic[b][1]), abs(ic[a][1] - ic[b][1])))
    return out


def run(split, configs, trips, S, T, gap=GAP):
    lo, hi = {"valid": (dt.date(2023, 9, 26), dt.date(2024, 12, 31)), "test": (dt.date(2025, 1, 1), E.LAST - dt.timedelta(days=1))}[split]
    days = T.filter(pl.col("date").is_between(lo, hi) & pl.col("ok"))
    hol = days.filter(pl.col("hol_ref").is_not_null())["date"].to_list()
    nor = days.filter(pl.col("hol_ref").is_null())["date"].to_list()[::4]      # 平常日每 4 天抽一天
    win = {r["hol_ref"]: r["date"] for r in T.filter(pl.col("hol_ref").is_not_null()).group_by("hol_ref").agg(pl.col("date").min()).to_dicts()}
    hr = {r["date"]: r["hol_ref"] for r in T.select("date", "hol_ref").to_dicts()}
    st = np.arange(24) * 60 + 30
    res = {}
    for name, path, km in trips:
        need = {}
        for grp, D in (("連假", hol), ("平常", nor)):
            act = E.drive(S, path, [di(d) for d in D], st)
            for cfg in configs:
                P, Lo, Hi = [], [], []
                for d in D:
                    cut = (win[hr[d]] if hr[d] else d) - dt.timedelta(days=gap)
                    A = E.analogs(T, d, cut, *cfg)
                    if not A: P.append(np.full(24, np.nan)); Lo.append(P[-1]); Hi.append(P[-1]); continue
                    k = tuple(A)
                    if k not in need: need[k] = E.drive(S, path, [di(a) for a in A], st)
                    x = need[k]
                    with np.errstate(all="ignore"):
                        P.append(np.nanmedian(x, 0)); Lo.append(np.nanquantile(x, .1, axis=0)); Hi.append(np.nanquantile(x, .9, axis=0))
                ff = np.nanquantile(act, .05)
                res.setdefault((grp, cfg), []).append((name, act, np.array(P), np.array(Lo), np.array(Hi), ff, km))
    return res


def report(res):
    out = {}
    for (grp, cfg), R in res.items():
        e, day, cong, cov, rel, reg, rnd = [], [], [], [], [], [], []
        for _, a, p, lo, hi, ff, km in R:
            m = np.isfinite(a) & np.isfinite(p)
            x = np.abs(a - p)
            e.append(x[m]); d = m.copy(); d[:, :6] = False; d[:, 22:] = False
            day.append(x[d]); c = d & (a >= 1.3 * ff); cong.append(x[c]); rel.append((x / a)[d])
            cov.append(((a >= lo - 1) & (a <= hi + 1))[d])
            A, B = a[:, 6:22], p[:, 6:22]; ok = np.isfinite(A).all(1) & np.isfinite(B).all(1)
            reg.append(A[ok][np.arange(ok.sum()), B[ok].argmin(1)] - A[ok].min(1)); rnd.append(np.median(A[ok], 1) - A[ok].min(1))
        f = lambda z: np.concatenate(z).mean()
        print(f"{grp} 設定{cfg}  全天 {f(e):5.2f}  白天 {f(day):5.2f}（{f(rel):.1%}）  會塞時 {f(cong):5.2f}（占白天 {len(np.concatenate(cong))/len(np.concatenate(day)):.0%}）  落在範圍 {f(cov):.0%}  挑時間多花 {f(reg):.2f}（隨便挑 {f(rnd):.2f}）")
        out[grp] = {"day": round(float(f(day)), 2), "jam": round(float(f(cong)), 2), "pick": round(float(f(reg)), 2), "random": round(float(f(rnd)), 2)}
    return out


if __name__ == "__main__":
    S, L = E.build_speed(); S = np.asarray(S); T = E.day_table()
    eight = [(k, E.pieces(L, *v), abs(v[1] - v[2])) for k, v in SPAN.items()]
    mode = sys.argv[1]
    if mode == "parity":
        t = pl.read_parquet(E.DATA / "target_60m.parquet").with_columns(pl.col("corridor").cast(pl.Utf8))
        for k, path, km in eight:
            x = t.filter(pl.col("corridor") == k).sort("t"); g = np.full((S.shape[1], 24), np.nan)
            g[(x["t"].dt.date() - E.FIRST).dt.total_days().to_numpy(), x["t"].dt.hour().to_numpy()] = x["tt"].fill_null(np.nan).to_numpy()
            a = E.drive(S, path, range(S.shape[1]), np.arange(24) * 60 + 22.5)
            m = np.isfinite(a) & np.isfinite(g); print(f"{k}: 差 {np.abs(a-g)[m].mean():.2f} 分，偏 {(a-g)[m].mean():+.2f}，相關 {np.corrcoef(a[m],g[m])[0,1]:.4f}，會塞時差 {np.abs(a-g)[m & (g>1.3*np.nanquantile(g,.05))].mean():.2f}")
    elif mode == "valid":
        cfgs = [(6, 3), (12, 5), (12, 8), (26, 20)]
        print("— 原本 8 條路線"); report(run("valid", cfgs, eight, S, T))
        print("— 隨機 60 組交流道"); report(run("valid", cfgs, random_trips(L), S, T))
    else:
        cfg = [tuple(map(int, sys.argv[2].split(",")))]
        print("— 原本 8 條路線"); report(run("test", cfg, eight, S, T))
        print("— 隨機 60 組交流道（另一組）"); acc = report(run("test", cfg, random_trips(L, seed=11), S, T))
        import json
        (E.ROOT / "web-next" / "data" / "accuracy.js").write_text("// 由 anytrip/backtest.py test 產生，不要手改\nexport default " + json.dumps({"from": "2025-01-01", "to": str(E.LAST), "trips": 60, "hol": acc["連假"], "normal": acc["平常"]}) + ";\n")
