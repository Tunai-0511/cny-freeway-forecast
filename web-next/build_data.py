"""產生 web-next/data/：net.js（路網、交流道、日曆、同一種日子是哪幾天）和 packs/*.bin（那幾天每一段、每半小時的車速）。
執行：.venv/bin/python -I web-next/build_data.py    （先跑過 anytrip/engine.py 的 build_speed；沒有會自己做）"""
import datetime as dt
import hashlib
import heapq
import json
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import polars as pl

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "anytrip"))
import engine as E  # noqa: E402

OUT = ROOT / "web-next" / "data"
FROM, TO = dt.date(2026, 12, 22), dt.date(2027, 12, 31)
LON_MIN, LAT_MAX, LAT0, PAD = 119.95, 25.36, 23.7, 4.0        # 和 web/build_map.py 同一個投影，單位公里
KX, KY = 111.32 * math.cos(math.radians(LAT0)), 110.9
proj = lambda lon, lat: ((lon - LON_MIN) * KX + PAD, (LAT_MAX - lat) * KY + PAD)
# 國5 宜蘭那一段中間沒有門架，交流道位置不能用「前後門架的中間」，照里程牌
FIX = {("N5", "宜蘭(四城、大福)"): 36.0, ("N5", "宜蘭(壯圍)"): 39.0, ("N5", "羅東"): 47.0, ("N5", "蘇澳"): 54.0}
SKIP = ("服務區", "出口匝道", "高公局", "交控中心", "五甲系統")


def road_shape():
    """路的形狀：把高公局路段的座標連成網，兩座門架之間走最短的那條；接不起來就直線。"""
    nodes, adj, grid = [], [], {}

    def node(p):
        k = (round(p[0] / .06), round(p[1] / .06))             # 60 公尺內當成同一點
        if k not in grid:
            grid[k] = len(nodes); nodes.append(p); adj.append([])
        return grid[k]
    for g in ET.parse(ROOT / "raw/map/SectionShape.xml").getroot().iter(E.NS + "Geometry"):
        pts = [proj(*map(float, q.split())) for q in g.text[g.text.index("(") + 1:-1].split(",")]
        ids = [node(p) for p in pts]
        for a, b in zip(ids, ids[1:]):
            if a != b:
                w = math.dist(nodes[a], nodes[b]); adj[a].append((b, w)); adj[b].append((a, w))
    P = np.array(nodes)

    def path(p, q):
        near = lambda z: int(np.argmin(((P - z) ** 2).sum(1)))
        a, b, lim = near(p), near(q), math.dist(p, q) * 1.35 + .5
        D, prev, h = {a: 0}, {}, [(0, a)]
        while h:
            d, u = heapq.heappop(h)
            if u == b: break
            if d > D.get(u, 1e9): continue
            for v, w in adj[u]:
                if d + w < min(D.get(v, 1e9), lim): D[v] = d + w; prev[v] = u; heapq.heappush(h, (d + w, v))
        if b not in D: return None
        out = [b]
        while out[-1] != a: out.append(prev[out[-1]])
        return [tuple(P[i]) for i in out[::-1]]
    return path


def main():
    S, L = E.build_speed(); S = np.asarray(S); T = E.day_table(); C = E.chains()
    find, roads, miss = road_shape(), {}, 0
    for r in ("N1", "N3", "N5"):
        c = C[(r, "S")]; xy = [proj(*p) for p in c["xy"]]; pts = []
        for i in range(len(xy) - 1):
            seg = find(xy[i], xy[i + 1])
            if seg is None: seg = [xy[i], xy[i + 1]]; miss += 1
            cum = np.concatenate([[0], np.cumsum([math.dist(a, b) for a, b in zip(seg, seg[1:])])])
            k0, k1 = c["km"][i], c["km"][i + 1]
            keep = [0]
            for j in range(1, len(seg)):
                if cum[j] - cum[keep[-1]] > .35 or j == len(seg) - 1: keep.append(j)
            for j in keep[(1 if i else 0):]: pts.append([round(float(k0 + (k1 - k0) * cum[j] / max(cum[-1], 1e-6)), 2), round(seg[j][0], 2), round(seg[j][1], 2)])
        ic = [[n, FIX.get((r, n), k)] for n, k in c["ic"] if not any(s in n for s in SKIP)]
        have = {n for n, _ in ic}
        ic += [[n, k] for n, k in C[(r, "N")]["ic"] if n not in have and not any(s in n for s in SKIP)]
        roads[r] = {"pts": pts, "ic": sorted(ic, key=lambda x: x[1])}
    print("路形：接不起來改直線的段數", miss, {r: len(v["pts"]) for r, v in roads.items()})

    cal, packs = [], {}
    for r in T.filter(pl.col("date").is_between(FROM, TO)).iter_rows(named=True):
        A = E.analogs(T, r["date"], E.LAST)
        k = hashlib.sha1(",".join(map(str, A)).encode()).hexdigest()[:8]
        packs[k] = A
        cal.append([str(r["date"]), int(r["weekday"]), int(bool(r["is_off"])), r["ref_name"] or "", None if r["rel_start"] is None else int(r["rel_start"]),
                    None if r["rel_end"] is None else int(r["rel_end"]), int(r["festival_offset"]) if r["ref_name"] == "春節" and r["festival_offset"] is not None else None, r["note"] or "", k])
    (OUT / "packs").mkdir(parents=True, exist_ok=True)
    for f in (OUT / "packs").glob("*.bin"): f.unlink()
    for k, A in packs.items():
        # [天][段][60 格]；同一段相鄰的時間差很小，存差值壓縮得比較好
        x = S[:, [(a - E.FIRST).days for a in A]].transpose(1, 0, 2).copy()
        d = x.copy(); d[:, :, 1:] = (x[:, :, 1:].astype(np.int16) - x[:, :, :-1].astype(np.int16)).astype(np.uint8)
        (OUT / "packs" / f"{k}.bin").write_bytes(d.tobytes())
    net = {"from": str(FROM), "to": str(TO), "last": str(E.LAST), "bins": E.BINS,
           "links": [[l["road"], l["dir"], l["a"], l["b"]] for l in L], "roads": roads,
           "cal": cal, "packs": {k: [str(a) for a in A] for k, A in packs.items()}}
    (OUT / "net.js").write_text("// 由 build_data.py 產生，不要手改\nexport default " + json.dumps(net, ensure_ascii=False, separators=(",", ":")) + ";\n")
    print("net.js", (OUT / "net.js").stat().st_size // 1024, "KB；車速包", len(packs), "個，共", sum(f.stat().st_size for f in (OUT / "packs").iterdir()) // 1024, "KB")


if __name__ == "__main__":
    main()
