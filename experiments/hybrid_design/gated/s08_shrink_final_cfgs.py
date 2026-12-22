"""Final (6-fold LOHO-selected) config and parameter count of every shrinkO variant (gate params + scale + alpha)."""
import sys
sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated")
import gm_report as R
import s05b_shrink_outer as B

ti_all = R.TIDX[frozenset(R.C.HOLS)]
groups = {t: [t] for t in R.TAGS}
groups["auto"] = [t for t in R.TAGS if not t.startswith("cheap")]
groups["auto_cheap"] = [t for t in R.TAGS if t.startswith("cheap")]
for name, tags in groups.items():
    loho, t, ci, al = B.final_config(tags)
    npar = R.n_params(t, ci, ti_all) + (1 if 0 < al < 1 else 0)
    print(f"shrinkO_{name:12s} final: alpha={al:g} gate={R.cfg_name(t, ci):28s} LOHO {loho:.4f}  n_params {npar}")
