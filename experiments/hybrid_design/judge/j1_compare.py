"""Judge check: re-score the verified finalists on the same 11,076 rows, paired per-holiday differences,
day-block bootstrap of pooled differences, per-regime breakdown, forward-in-time check for the regime design,
and a row-level comparison of the project's existing HYB.valid.parquet with the regime agent's nested predictions.

Reads only data/preds/*.valid.parquet (+ HYB.valid.parquet), data/model_table.parquet (via rb_lib: corridor, t,
direction, rel_start, rel_end) and scratchpad outputs. Never opens test/forecast files, writes nothing under
/home/nutc/ds-final-v2.  Run: python -I -B j1_compare.py
"""
import json
import pickle
import sys

sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/regime")
import numpy as np  # noqa: E402
import polars as pl  # noqa: E402
import rb_lib as R  # noqa: E402

HY = "/tmp/claude-1000/s/439792840054/scratchpad/hybrid"
PRED = "/home/nutc/ds-final-v2/data/preds"
HOLS = R.HOLS
KEY = ["corridor", "t"]

_l1_orig = R.l1_blend


def _l1_robust(P_, y_, simplex=True):
    # HiGHS dual simplex returns 'model status Unknown' on 1 of 66 LPs for the 9-member pool in this row order
    # (see j0b_lpdebug.py); fall back to the primal LP, which solves it (same objective as highs-ipm).
    try:
        return _l1_orig(P_, y_, simplex)
    except AssertionError:
        return R.l1_blend_primal(P_, y_, simplex)


R.l1_blend = _l1_robust
d = R.load()
defs = R.regime_defs(d)
frame = d["frame"]                                   # rb_lib order: sorted by hol_ref, corridor, t
N = frame.height
iM4 = R.MODELS.index("M4_lgbm")
P = {"M4_lgbm": d["P"][:, iM4]}
r = np.exp(d["yh"]["B1_lookup_norm"])

# ---------------------------------------------------------------- regime family, recomputed with the agent's library
NO_M5 = [m for m in R.MODELS if m != "M5_lstm"]
NO_M5M6 = [m for m in R.MODELS if m not in ("M5_lstm", "M6_moe")]
NO_M5B0 = [m for m in R.MODELS if m not in ("M5_lstm", "B0_weekday")]          # = MEMBERS of the project m7_hybrid.py
NO_M5M6B0 = [m for m in R.MODELS if m not in ("M5_lstm", "M6_moe", "B0_weekday")]
fold_s = {}
for name, mem, dn in [("REG_A noM5|cong3", NO_M5, "cong3"), ("REG_B noM5M6|cong3", NO_M5M6, "cong3"),
                      ("REG_A' noM5,noB0|cong3", NO_M5B0, "cong3"), ("REG_B' noM5M6,noB0|cong3", NO_M5M6B0, "cong3"),
                      ("GLOB noM5|global", NO_M5, "global"), ("GLOB noM5M6|global", NO_M5M6, "global")]:
    bl = R.Blender(d, defs, members=mem, anchor="best")
    print("running", name, flush=True)
    res = R.nested(bl, defs[dn])
    P[name] = res["soft"]
    fold_s[name] = [res["folds"][H]["s"] for H in HOLS]

# ---------------------------------------------------------------- other families' verified nested predictions
_m4ct = pl.read_parquet(f"{PRED}/M4_lgbm.valid.parquet").sort("corridor", "t")
keys_ct = _m4ct.select(KEY)
ff_ct = _m4ct["ff"].cast(pl.Float64).to_numpy()


def attach_ct(arr, name):
    """arr is in (corridor, t) sort order (gated/stacking agents); map it to rb_lib order through the keys."""
    q = keys_ct.with_columns(pl.Series(name, np.asarray(arr, dtype=np.float64)))
    j = frame.select(KEY).join(q, on=KEY, how="left", maintain_order="left")
    assert j.height == N and j[name].null_count() == 0
    return j[name].to_numpy()


P["GATE shrinkO_auto_cheap"] = attach_ct(np.load(f"{HY}/gated/verify/v02_agentcache.npy"), "g")
with open(f"{HY}/stacking/res/S4_l2_convex_shrunk_to_M4_cheap.pkl", "rb") as fh:
    s4 = pickle.load(fh)
P["STACK S4"] = attach_ct(ff_ct * np.exp(np.asarray(s4["nested"], dtype=np.float64)), "s4")   # stacking works in log space
st = pl.read_parquet(f"{HY}/static/nested_preds.parquet").select(KEY + ["h_minimax_L1_min"])
P["STATIC h_minimax"] = frame.select(KEY).join(st, on=KEY, how="left", maintain_order="left")["h_minimax_L1_min"].to_numpy()
hyb = pl.read_parquet(f"{PRED}/HYB.valid.parquet")
print("project HYB.valid.parquet columns:", hyb.columns, "rows", hyb.height, "model", hyb["model"].unique().to_list())
P["PROJECT HYB.valid"] = frame.select(KEY).join(hyb.select(KEY + ["tt_hat"]), on=KEY, how="left",
                                                maintain_order="left")["tt_hat"].to_numpy()

tt, hol, hour = d["tt"], d["hol"], d["hour"]
sc = d["usable"] & ~np.isnan(tt)
for k, v in P.items():
    assert not np.isnan(v[sc]).any(), k


def mae(p, m):
    return float(np.abs(p[m] - tt[m]).mean())


m4ph = {h: mae(P["M4_lgbm"], sc & (hol == h)) for h in HOLS}
# alignment checks against the agents' own per-holiday numbers
assert np.allclose([mae(P["STACK S4"], sc & (hol == h)) for h in HOLS], s4["per_h"], atol=1e-9)
gj = json.load(open(f"{HY}/gated/verify/v02_agentcache.json"))
assert np.allclose([mae(P["GATE shrinkO_auto_cheap"], sc & (hol == h)) - m4ph[h] for h in HOLS],
                   [gj["per_holiday_diff"][h] for h in HOLS], atol=1e-9)
regA_file = pl.read_parquet(f"{HY}/regime/nested_noM5_best__cong3_soft.parquet").select(KEY + ["tt_hat"])
fA = frame.select(KEY).join(regA_file, on=KEY, how="left", maintain_order="left")["tt_hat"].to_numpy()
print(f"recomputed REG_A vs agent file: max |diff| {np.nanmax(np.abs(fA - P['REG_A noM5|cong3'])):.2e}")
print(f"project HYB.valid vs REG_A (with B0 in pool): max |diff| {np.nanmax(np.abs(P['PROJECT HYB.valid'] - P['REG_A noM5|cong3'])):.2e}")
KA2, KB2 = "REG_A' noM5,noB0|cong3", "REG_B' noM5M6,noB0|cong3"
print("project HYB.valid vs REG_A' (B0 dropped):    max |diff| %.2e" % np.nanmax(np.abs(P['PROJECT HYB.valid'] - P[KA2])))
print("REG_B vs REG_B' (B0 dropped):                max |diff| %.2e" % np.nanmax(np.abs(P['REG_B noM5M6|cong3'] - P[KB2])))
print("inner-LOHO s per outer fold:", {k: v for k, v in fold_s.items()})

# ---------------------------------------------------------------- table
print(f"\n{'variant':28s} {'MAE':>7s} {'day':>7s} {'bias':>7s} {'dM4':>7s} wins  " + " ".join(f"{h:>8s}" for h in HOLS))
day = (hour >= 6) & (hour <= 21)
tab = {}
for k, v in P.items():
    ph = {h: mae(v, sc & (hol == h)) for h in HOLS}
    dd = np.array([ph[h] - m4ph[h] for h in HOLS])
    tab[k] = dict(mae=mae(v, sc), day=mae(v, sc & day), bias=float((v[sc] - tt[sc]).mean()), ph=ph, d=dd)
    print(f"{k:28s} {tab[k]['mae']:7.4f} {tab[k]['day']:7.4f} {tab[k]['bias']:+7.3f} {tab[k]['mae'] - tab['M4_lgbm']['mae']:+7.4f} "
          f"{int((dd < 0).sum()):4d}  " + " ".join(f"{dd_:+8.4f}" for dd_ in dd))

# ---------------------------------------------------------------- paired tests + day-block bootstrap
days = frame["date"].to_numpy() if "date" in frame.columns else None
dkey = pl.DataFrame({"hol": hol, "t": frame["t"]}).with_columns(pl.col("t").dt.date().alias("day"))["day"].to_numpy()
# note: 'day' = calendar date of departure; clusters = (holiday, date)
cl_hol, cl_day = [], []
rng = np.random.default_rng(20261211)


def boot(a, b, B=10000):
    ea, eb = np.abs(P[a] - tt), np.abs(P[b] - tt)
    df_ = pl.DataFrame({"hol": hol[sc], "day": dkey[sc], "da": ea[sc] - eb[sc]})
    g = df_.group_by(["hol", "day"]).agg(pl.col("da").sum().alias("s"), pl.len().alias("n"))
    out = np.zeros(B)
    parts = [(g.filter(pl.col("hol") == h)["s"].to_numpy(), g.filter(pl.col("hol") == h)["n"].to_numpy()) for h in HOLS]
    for i in range(B):
        S = Nn = 0.0
        for s_, n_ in parts:
            idx = rng.integers(0, len(s_), len(s_))
            S += s_[idx].sum()
            Nn += n_[idx].sum()
        out[i] = S / Nn
    obs = float((ea[sc] - eb[sc]).mean())
    return obs, np.percentile(out, [2.5, 97.5]), float((out >= 0).mean()), g.height


def signflip(dd):
    pats = np.array(np.meshgrid(*[[1, -1]] * len(dd))).reshape(len(dd), -1).T
    means = (pats * np.abs(dd)).mean(1)
    obs = dd.mean()
    return float((np.abs(means) >= abs(obs) - 1e-15).mean())


print("\npaired comparisons (a - b): pooled diff, day-block bootstrap 95% CI, P(diff>=0); per-holiday mean, t, sign-flip p (2-sided), wins of a")
pairs = [("REG_A noM5|cong3", "M4_lgbm"), ("REG_B noM5M6|cong3", "M4_lgbm"), ("REG_A noM5|cong3", "REG_B noM5M6|cong3"),
         ("REG_B noM5M6|cong3", "GLOB noM5M6|global"), ("REG_A noM5|cong3", "GLOB noM5|global"),
         ("REG_B noM5M6|cong3", "STACK S4"), ("REG_A noM5|cong3", "STACK S4"),
         ("REG_B noM5M6|cong3", "GATE shrinkO_auto_cheap"), ("REG_A noM5|cong3", "GATE shrinkO_auto_cheap"),
         ("REG_B noM5M6|cong3", "STATIC h_minimax"), ("STACK S4", "M4_lgbm"), ("GATE shrinkO_auto_cheap", "M4_lgbm"),
         ("STATIC h_minimax", "M4_lgbm"), ("GLOB noM5M6|global", "M4_lgbm")]
for a, b in pairs:
    obs, ci, pge, ncl = boot(a, b)
    dd = np.array([tab[a]["ph"][h] - tab[b]["ph"][h] for h in HOLS])
    t = dd.mean() / (dd.std(ddof=1) / np.sqrt(6))
    print(f"  {a:24s} - {b:24s} pooled {obs:+.4f}  CI [{ci[0]:+.4f}, {ci[1]:+.4f}]  P>=0 {pge:.3f}  ({ncl} days) | "
          f"per-hol mean {dd.mean():+.4f} t {t:+.2f} signflip p {signflip(dd):.3f} wins {int((dd < 0).sum())}/6  "
          + " ".join(f"{x:+.3f}" for x in dd))

# ---------------------------------------------------------------- per predicted-congestion regime
cut = np.searchsorted([1.1, 1.3], r, side="right")
lab = ["r<1.1", "1.1<=r<1.3", "r>=1.3"]
print("\nper predicted-congestion regime (r = exp(y_hat B1_lookup_norm)); MAE of variant minus M4, all holidays | 2024春節 only")
for k in ["REG_A noM5|cong3", "REG_B noM5M6|cong3", "GLOB noM5M6|global", "STACK S4", "GATE shrinkO_auto_cheap", "STATIC h_minimax"]:
    row = []
    for g in range(3):
        m = sc & (cut == g)
        mc = m & (hol == "2024春節")
        row.append(f"{lab[g]} n={int(m.sum())} {mae(P[k], m) - mae(P['M4_lgbm'], m):+.3f} | CNY n={int(mc.sum())} "
                   f"{mae(P[k], mc) - mae(P['M4_lgbm'], mc):+.3f}")
    print(f"  {k:24s} " + ";  ".join(row))
for g in range(3):
    m = sc & (cut == g)
    print(f"  M4 MAE in {lab[g]}: {mae(P['M4_lgbm'], m):.3f}; REG_B {mae(P['REG_B noM5M6|cong3'], m):.3f}; REG_A {mae(P['REG_A noM5|cong3'], m):.3f}")
# per holiday in the congested regime for REG_A / REG_B
for k in ["REG_A noM5|cong3", "REG_B noM5M6|cong3"]:
    print(f"  {k} r>=1.3 by holiday: " + ", ".join(
        f"{h} {mae(P[k], sc & (cut == 2) & (hol == h)) - mae(P['M4_lgbm'], sc & (cut == 2) & (hol == h)):+.3f}" for h in HOLS))
# actual congestion classes (analysis only)
ac = np.searchsorted([1.1, 1.3, 1.6], tt / d["ff"], side="right")
print("  by ACTUAL tt/ff (analysis only): " + "; ".join(
    f"{['<1.1', '1.1-1.3', '1.3-1.6', '>=1.6'][g]}: A {mae(P['REG_A noM5|cong3'], sc & (ac == g)) - mae(P['M4_lgbm'], sc & (ac == g)):+.3f} "
    f"B {mae(P['REG_B noM5M6|cong3'], sc & (ac == g)) - mae(P['M4_lgbm'], sc & (ac == g)):+.3f}" for g in range(4)))


# ---------------------------------------------------------------- forward-in-time check (weights only from EARLIER holidays)
def forward(members):
    bl = R.Blender(d, defs, members=members, anchor="best")
    out = np.full(N, np.nan)
    info = {}
    for k in range(2, 6):
        T, H = HOLS[:k], HOLS[k]
        ireg, iglob = np.full(N, np.nan), np.full(N, np.nan)
        for j in T:
            f = bl.fit(defs["cong3"], [h for h in T if h != j])
            te = hol == j
            ireg[te], iglob[te], _ = bl.predict(defs["cong3"], f, te)
        m = sc & np.isin(hol, T)
        curve = [float(np.abs((1 - s) * ireg[m] + s * iglob[m] - tt[m]).mean()) for s in R.S_GRID]
        s_ = R.choose_s(curve)
        f = bl.fit(defs["cong3"], T)
        te = hol == H
        reg, glob, _ = bl.predict(defs["cong3"], f, te)
        out[te] = (1 - s_) * reg + s_ * glob
        info[H] = dict(s=s_, groups=f["gmap"].tolist(), anchor=[R.MODELS[bl.cols[j]] for j in np.nonzero(f["wglob"])[0]])
    return out, info


print("\nforward-in-time (fit only on earlier validation holidays; s by inner LOHO among them):")
for nm, mem in [("REG_A noM5|cong3", NO_M5), ("REG_B noM5M6|cong3", NO_M5M6)]:
    fw, info = forward(mem)
    m = sc & np.isin(hol, HOLS[2:])
    dd = [mae(fw, sc & (hol == h)) - m4ph[h] for h in HOLS[2:]]
    print(f"  {nm:24s} pooled {mae(fw, m):.4f} vs M4 {mae(P['M4_lgbm'], m):.4f} ({mae(fw, m) - mae(P['M4_lgbm'], m):+.4f}); "
          f"per holiday " + ", ".join(f"{h} {x:+.4f} (s={info[h]['s']}, groups={info[h]['groups']}, anchor={info[h]['anchor']})"
                                      for h, x in zip(HOLS[2:], dd)))

# ---------------------------------------------------------------- save the assembled validation predictions (judge scratch only)
out = frame.select(KEY + ["hol_ref", "hour", "usable", "tt", "ff"]).with_columns(
    pl.Series("date", pl.DataFrame({"t": frame["t"]})["t"].dt.date()), pl.Series("r", r),
    *[pl.Series(k, v) for k, v in P.items()])
out.write_parquet("/tmp/claude-1000/s/439792840054/scratchpad/hybrid/judge/preds_valid.parquet")
print("saved", out.shape)
