"""POST-HOC extension (designed after seeing s05): shrink the gate toward an anchor chosen on the OUTER training set.

s05 chose the anchor (best single model) inside every training set, including the 4-holiday inner sets, where M5_lstm
sometimes wins (e.g. T = 中秋+國慶+元旦+清明) and then wrecks the inner scores.  Here, for outer holiday h:
  anchor a_h  = lowest training MAE on the 5 outer training holidays (h never used)
  alpha, gate config = argmin inner LOHO over the other 5 holidays, with the anchor fixed to a_h
  prediction  = (1 - alpha) * a_h + alpha * gate        (gate fitted on all \\ {h})
The outer estimate stays honest (h is never used); the inner scores are mildly optimistic for the anchor because a_h was
chosen on data that include the inner validation holiday.  Because this variant was added after looking at nested
results, its score carries extra researcher-choice optimism.
"""
import json
import sys

sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated")
import numpy as np

import gm_common as C
import gm_report as R

ALPHAS = [0.0, 0.25, 0.5, 0.75, 1.0]
E11 = R.Emin
M4MAE = C.score(R.df, R.m4)["mae"]
cnt = {h: int(((R.hol == h) & R.scored).sum()) for h in C.HOLS}
rows = {h: (R.hol == h) & R.scored for h in C.HOLS}


def best_single(T):
    tr = R.scored & np.isin(R.hol, T)
    return int(np.argmin(np.abs(E11[tr] - R.tt[tr, None]).mean(0)))


def select(tags):
    """Nested selection; returns (outer predictions, {h: (inner_mae, tag, ci, alpha, anchor_idx)})."""
    pred = np.full(R.n, np.nan)
    chosen = {}
    for h in C.HOLS:
        a = best_single([x for x in C.HOLS if x != h])
        anc = E11[:, a]
        best = None
        for t in tags:
            Pt = R.P[t]
            for al in ALPHAS:
                num = np.zeros(len(R.CONFIGS))
                den = 0
                for h2 in C.HOLS:
                    if h2 == h:
                        continue
                    m = rows[h2]
                    ti = R.t_minus(h, h2)
                    mix = (1 - al) * anc[m][None, :] + al * Pt[ti][:, m].astype(np.float64)
                    num += np.abs(mix - R.tt[m][None, :]).sum(1)
                    den += cnt[h2]
                sc = num / den
                ci = int(np.argmin(sc))
                if best is None or sc[ci] < best[0] - 1e-12:
                    best = (sc[ci], t, ci, al, a)
        sc_, t, ci, al, a = best
        m = R.hol == h
        pred[m] = (1 - al) * E11[m, a] + al * R.P[t][R.t_minus(h), ci, m]
        chosen[h] = best
    return pred, chosen


def final_config(tags):
    """Top level: (tag, ci, alpha) with the lowest 6-fold LOHO MAE (anchor per outer fold), refit on all 6."""
    best = None
    for t in tags:
        for al in ALPHAS:
            e = np.zeros(len(R.CONFIGS))
            for h in C.HOLS:
                a = best_single([x for x in C.HOLS if x != h])
                m = rows[h]
                e += np.abs((1 - al) * E11[m, a][None, :] + al * R.P[t][R.t_minus(h)][:, m] - R.tt[m][None, :]).sum(1)
            e /= sum(cnt.values())
            ci = int(np.argmin(e))
            if best is None or e[ci] < best[0] - 1e-12:
                best = (e[ci], t, ci, al)
    return best


def run(tags, name):
    pred, ch = select(tags)
    chosen = {h: f"anchor={C.MODELS[a]} alpha={al:g} gate={R.cfg_name(t, ci)} inner={sc_:.4f}"
              for h, (sc_, t, ci, al, a) in ch.items()}
    s, ph, beat = R.describe(pred)
    print(f"{name:28s} nested MAE {s['mae']:.4f}  day {s['mae_day']:.4f}  bias {s['bias']:+.4f}  beats M4 {beat}/6  "
          + " ".join(f"{h[2:]}={ph[h]:.3f}" for h in C.HOLS), flush=True)
    for h, c in chosen.items():
        print(f"    outer {h}: {c}")
    return {"name": name, "nested_mae": round(s["mae"], 4), "nested_mae_day": round(s["mae_day"], 4),
            "nested_bias": round(s["bias"], 4), "holidays_beating_m4": int(beat),
            "per_holiday": {h: round(ph[h], 4) for h in C.HOLS}, "chosen": chosen}


def main():
    print("outer anchors:", {h: C.MODELS[best_single([x for x in C.HOLS if x != h])] for h in C.HOLS},
          " all-6 anchor:", C.MODELS[best_single(C.HOLS)])
    out = []
    main_tags = [t for t in R.TAGS if not t.startswith("cheap")]
    for t in R.TAGS:
        out.append(run([t], f"shrinkO_{t}"))
    out.append(run(main_tags, "shrinkO_auto"))
    if any(t.startswith("cheap") for t in R.TAGS):
        out.append(run([t for t in R.TAGS if t.startswith("cheap")], "shrinkO_auto_cheap"))

    # LOHO (not nested) of fixed alpha with the static / r-gate configs, to see whether mixing toward M4 helps at all
    print("\nfixed-config LOHO MAE of (1-alpha)*anchor + alpha*gate (NOT nested; hindsight):")
    for t in main_tags:
        line = []
        for al in (0.25, 0.5, 0.75):
            vals = []
            for ci in range(len(R.CONFIGS)):
                e = 0.0
                for h in C.HOLS:
                    a = best_single([x for x in C.HOLS if x != h])
                    m = rows[h]
                    e += np.abs((1 - al) * E11[m, a] + al * R.P[t][R.t_minus(h), ci, m] - R.tt[m]).sum()
                vals.append(e / sum(cnt.values()))
            vals = np.array(vals)
            line.append(f"a={al:g}: static {vals[0]:.3f} best {vals.min():.3f} median {np.median(vals):.3f} "
                        f"share<M4 {np.mean(vals < M4MAE):.2f}")
        print(f"  {t:10s} " + " | ".join(line))
    json.dump(out, open(f"{C.OUT}/variants_shrink_outer.json", "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
