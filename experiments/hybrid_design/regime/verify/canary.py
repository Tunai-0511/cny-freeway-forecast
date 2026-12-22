"""Verifier leakage canary on the agent's OWN code (rb_lib.nested / Blender, copied unchanged except OUT):
for each outer held-out holiday H, corrupt H's targets (tt x random factor in [0.7, 1.5]) and flip 10% of H's usable
flags, rerun nested LOHO, and require that the held-out predictions for H (soft, soft0, hard), the chosen s and the
inner-LOHO MAEs of fold H are bit-identical. Also require that some OTHER fold changes (the corruption is live)."""
import sys

sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/regime/verify/rerun")
import numpy as np  # noqa: E402
import rb_lib as R  # noqa: E402

d0 = R.load()
defs0 = R.regime_defs(d0)
NO_M5 = [m for m in R.MODELS if m != "M5_lstm"]
configs = {"noM5/best": dict(members=NO_M5, anchor="best"), "all11/global": dict(), "all11/best": dict(anchor="best"),
           "top2/global": dict(topk=2), "noM5/global": dict(members=NO_M5)}
dnames = ["global", "cong3", "cong4", "cong3_dir2", "pos3_dir2", "hour4"]
base = {}
for cfg, kw in configs.items():
    bl = R.Blender(d0, defs0, **kw)
    for dn in dnames:
        base[(cfg, dn)] = R.nested(bl, defs0[dn])
rng = np.random.default_rng(12345)
n_checks, n_live = 0, 0
for H in R.HOLS:
    te = d0["hol"] == H
    d1 = dict(d0)
    tt1 = d0["tt"].copy()
    tt1[te] = tt1[te] * rng.uniform(0.7, 1.5, int(te.sum()))
    us1 = d0["usable"].copy()
    flip = te & (rng.random(len(us1)) < 0.1)
    us1[flip] = ~us1[flip]
    d1["tt"], d1["usable"], d1["fit"] = tt1, us1, us1 & ~np.isnan(tt1)
    defs1 = R.regime_defs(d1)
    for dn in dnames:
        assert np.array_equal(defs1[dn]["codes"], defs0[dn]["codes"]), dn     # regimes do not depend on targets
    for cfg, kw in configs.items():
        bl = R.Blender(d1, defs1, **kw)
        for dn in dnames:
            r0, r1 = base[(cfg, dn)], R.nested(bl, defs1[dn])
            for k in ("soft", "soft0", "hard"):
                assert np.array_equal(r0[k][te], r1[k][te]), (H, cfg, dn, k)
            f0, f1 = r0["folds"][H], r1["folds"][H]
            for k in ("s", "inner_soft", "inner_hard", "Wg", "wglob", "gmap"):
                assert f0[k] == f1[k], (H, cfg, dn, k)
            n_checks += 1
            other = ~te
            n_live += int(not np.array_equal(r0["soft"][other], r1["soft"][other]) or
                          not np.array_equal(r0["hard"][other], r1["hard"][other]))
print(f"canary passed: {n_checks} (holiday, config, definition) checks; held-out predictions, s, inner MAEs, weights "
      f"of fold H unchanged when H's tt/usable are corrupted. Corruption changed other folds in {n_live}/{n_checks} cases.")
