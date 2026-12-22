"""Consolidated table of every evaluated variant (reads the json outputs of s02_static, s03, s05, s05b)."""
import json
import sys

sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated")
import gm_common as C

OUT = C.OUT
rows = []
st = json.load(open(f"{OUT}/static_results.json"))
for k, n_par in (("LP_convex", 10), ("LP_nonneg", 11), ("M4_scale", 1)):
    r = st["res"][k]
    rows.append((k, r["score"]["mae"], r["score"]["mae_day"], r["score"]["bias"], r["beats_m4"], n_par, r["per_holiday"],
                 "static LP reference (LOHO = nested, no hyperparameters)"))
for f, tag in (("variants.json", "pre-specified"), ("variants_shrink.json", "post-hoc shrink (anchor per training set)"),
               ("variants_shrink_outer.json", "post-hoc shrink (anchor = outer-fold best single)")):
    try:
        V = json.load(open(f"{OUT}/{f}"))
    except FileNotFoundError:
        continue
    for v in V:
        grp = tag
        if "cheap" in v["name"]:
            grp = (tag + "; " if tag != "pre-specified" else "") + "extension: cheap 9-model expert set (cost-motivated)"
        rows.append((v["name"], v["nested_mae"], v["nested_mae_day"], v["nested_bias"], v["holidays_beating_m4"],
                     v.get("n_params"), v["per_holiday"], grp))
rows.sort(key=lambda r: r[1])
print(f"{'variant':30s} {'nestedMAE':>9s} {'day':>7s} {'bias':>7s} {'>M4':>4s} {'npar':>5s}  " +
      " ".join(f"{h[2:]:>6s}" for h in C.HOLS) + "  group")
for r in rows:
    print(f"{r[0]:30s} {r[1]:9.4f} {r[2]:7.4f} {r[3]:+7.4f} {r[4]:4d} {str(r[5] or ''):>5s}  " +
          " ".join(f"{r[6][h]:6.3f}" for h in C.HOLS) + f"  {r[7]}")
