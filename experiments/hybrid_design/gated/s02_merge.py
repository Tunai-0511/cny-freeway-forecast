"""Merge pass-1 caches (lambda 1e-4..0.1) with pass-2 caches (lambda 0.3..10) into cachem_<tag>.* ; cheap_* is copied.

Merged config order: static, then for each feature set lambda ascending.
"""
import os
import pickle
import sys

sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated")
import numpy as np

import gm_common as C

for e in ("all", "l1", "cheap"):
    for sp in ("min", "log"):
        for sc in ("n", "s"):
            t = f"{e}_{sp}_{sc}"
            if not os.path.exists(f"{C.OUT}/cache_{t}.npy"):
                print("missing", t)
                continue
            P1 = np.load(f"{C.OUT}/cache_{t}.npy")
            M1 = pickle.load(open(f"{C.OUT}/cache_{t}.pkl", "rb"))
            if e == "cheap":
                np.save(f"{C.OUT}/cachem_{t}.npy", P1)
                pickle.dump(M1, open(f"{C.OUT}/cachem_{t}.pkl", "wb"))
                print("copied", t, P1.shape, "lambdas", M1["LAMS"])
                continue
            if not os.path.exists(f"{C.OUT}/cache_{t}_x.npy"):
                print("missing ext", t)
                continue
            P2 = np.load(f"{C.OUT}/cache_{t}_x.npy")
            M2 = pickle.load(open(f"{C.OUT}/cache_{t}_x.pkl", "rb"))
            assert M1["TS"] == M2["TS"] and M1["SEEDS"] == M2["SEEDS"]
            lams = sorted(set(M1["LAMS"]) | set(M2["LAMS"]))
            fsl = [f for f in M1["FS"] if f != "static"]
            configs = [("static", None)] + [(f, lam) for f in fsl for lam in lams]
            src = {c: (P1, M1["CONFIGS"].index(c)) for c in M1["CONFIGS"]}
            src.update({c: (P2, M2["CONFIGS"].index(c)) for c in M2["CONFIGS"]})
            P = np.stack([src[c][0][:, src[c][1], :] for c in configs], axis=1)
            params, fit_sec = {}, {}
            for (ti, f), p1 in M1["params"].items():
                if f == "static":
                    params[(ti, f)] = p1
                    fit_sec[(ti, f)] = M1["fit_sec"][(ti, f)]
                    continue
                p2 = M2["params"][(ti, f)]
                assert np.array_equal(p1["S"], p2["S"]) and np.array_equal(p1["keep"], p2["keep"]), (t, ti, f)
                q = dict(p1)
                for k in ("W", "b", "a", "fit_mae"):
                    q[k] = np.concatenate([p1[k], p2[k]], axis=0)
                q["lambdas"] = list(p1["lambdas"]) + list(p2["lambdas"])
                params[(ti, f)] = q
                fit_sec[(ti, f)] = M1["fit_sec"][(ti, f)] + M2["fit_sec"][(ti, f)]
            M = dict(M1)
            M.update({"CONFIGS": configs, "LAMS": lams, "params": params, "fit_sec": fit_sec})
            np.save(f"{C.OUT}/cachem_{t}.npy", P)
            pickle.dump(M, open(f"{C.OUT}/cachem_{t}.pkl", "wb"))
            print("merged", t, P.shape, "lambdas", lams)
