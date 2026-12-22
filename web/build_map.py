"""產生 web/map.js：網站上台灣地圖用的幾何（座標單位是公里，原點在地圖左上角）。

來源（都在 raw/map/）：
- counties-10t.json：taiwan-atlas 2021.9.20（MIT，資料來自內政部）的縣市界 TopoJSON，取 nation 當陸地、縣市共用的邊當縣市界。
- ETag.xml：高公局 ETC 門架位置。國1、國3、國5 的線用同方向門架依里程串起來，8 條路線的起訖也取門架。
- SectionShape.xml：高公局國道路段形狀。離國1／國3／國5 很遠的路段當成「其他國道」（國2、國4、國6、國8、國10 等）畫淡一點。

只畫台灣本島和附近小島（龜山島、綠島、蘭嶼、小琉球）；澎湖、金門、馬祖離國道太遠，放進來地圖會縮得太小，所以不畫。

執行：.venv/bin/python web/build_map.py
"""
import json
import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "raw" / "map"
OUT = ROOT / "web" / "map.js"
NS = "{http://traffic.transportdata.tw/standard/traffic/schema/}"

# 本島範圍（經度、緯度）；超出的島不畫
LON_MIN, LON_MAX, LAT_MIN, LAT_MAX = 119.95, 122.1, 21.85, 25.36
LAT0 = 23.7
KX = 111.32 * math.cos(math.radians(LAT0))   # 每一度經度幾公里
KY = 110.9                                   # 每一度緯度幾公里
PAD = 4.0                                    # 公里


def proj(lon, lat):
    return ((lon - LON_MIN) * KX + PAD, (LAT_MAX - lat) * KY + PAD)


def inside(lon, lat):
    return LON_MIN <= lon <= LON_MAX and LAT_MIN <= lat <= LAT_MAX


# ---------- 簡化（Douglas–Peucker） ----------
def simplify(pts, tol):
    if len(pts) < 3:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        ax, ay = pts[a]
        bx, by = pts[b]
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy) or 1e-9
        best, bi = -1.0, -1
        for i in range(a + 1, b):
            px, py = pts[i]
            d = abs(dy * px - dx * py + bx * ay - by * ax) / L
            if d > best:
                best, bi = d, i
        if best > tol:
            keep[bi] = True
            stack += [(a, bi), (bi, b)]
    return [p for p, k in zip(pts, keep) if k]


def simplify_ring(pts, tol):
    """閉合的環頭尾是同一點，直接簡化會整圈只剩兩點；先在離起點最遠的地方切成兩半。"""
    x0, y0 = pts[0]
    k = max(range(len(pts)), key=lambda i: (pts[i][0] - x0) ** 2 + (pts[i][1] - y0) ** 2)
    return simplify(pts[: k + 1], tol) + simplify(pts[k:], tol)[1:]


def path(lines, closed=False):
    out = []
    for pts in lines:
        if len(pts) < 2:
            continue
        s = "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in pts)
        out.append(s + ("Z" if closed else ""))
    return "".join(out)


# ---------- TopoJSON ----------
def decode_arcs(topo):
    sx, sy = topo["transform"]["scale"]
    tx, ty = topo["transform"]["translate"]
    arcs = []
    for arc in topo["arcs"]:
        x = y = 0
        pts = []
        for dx, dy in arc:
            x += dx
            y += dy
            pts.append((x * sx + tx, y * sy + ty))
        arcs.append(pts)
    return arcs


def ring(arcs, idx):
    pts = []
    for i in idx:
        a = arcs[i] if i >= 0 else arcs[~i][::-1]
        pts.extend(a if not pts else a[1:])
    return pts


def polygons(geom):
    if geom["type"] == "Polygon":
        return [geom["arcs"]]
    if geom["type"] == "MultiPolygon":
        return geom["arcs"]
    return []


topo = json.loads((RAW / "counties-10t.json").read_text(encoding="utf-8"))
arcs = decode_arcs(topo)

land = []
for g in topo["objects"]["nation"]["geometries"]:
    for poly in polygons(g):
        for r in poly:
            pts = ring(arcs, r)
            if not all(inside(*p) for p in pts):
                continue
            xy = simplify_ring([proj(*p) for p in pts], 0.12)
            if len(xy) >= 4:
                land.append(xy)

# 縣市界：被兩個縣市共用的弧
use = {}
for g in topo["objects"]["counties"]["geometries"]:
    for poly in polygons(g):
        for r in poly:
            for i in r:
                k = i if i >= 0 else ~i
                use[k] = use.get(k, 0) + 1
borders = []
for k, n in use.items():
    if n >= 2 and all(inside(*p) for p in arcs[k]):
        borders.append(simplify([proj(*p) for p in arcs[k]], 0.2))

# ---------- 門架 ----------
gantry = {}
for e in ET.parse(RAW / "ETag.xml").getroot().iter(NS + "ETag"):
    gid = e.find(NS + "ETagGantryID").text
    lon = float(e.find(NS + "PositionLon").text)
    lat = float(e.find(NS + "PositionLat").text)
    gantry[gid] = proj(lon, lat)


def mile(gid):
    return int(gid[3:7]) / 10


def chain(road, direction, m0=None, m1=None):
    """同一條國道、同方向的門架，依里程排好。"""
    ids = sorted((g for g in gantry if g[:3] == road and g[-1] == direction and g[3:7].isdigit()), key=mile)
    if m0 is not None:
        lo, hi = min(m0, m1), max(m0, m1)
        ids = [g for g in ids if lo - 1e-6 <= mile(g) <= hi + 1e-6]
        if m0 > m1:
            ids = ids[::-1]
    return [gantry[g] for g in ids]


roads = {r: chain(f"{r[1:]:0>2}F", "S") for r in ("N1", "N3", "N5")}

# 8 條路線：起訖門架同 pipeline/common.py（國5 北上的目標起點延伸到羅東）
SPANS = {
    "N1_TPE_TXG": ("01F0339S", "01F1774S"),
    "N1_TPE_KHH": ("01F0339S", "01F3640S"),
    "N3_TPE_TXG": ("03F0447S", "03F2100S"),
    "N5_TPE_ILA": ("05F0000S", "05F0309S"),
    "N1_TXG_TPE": ("01F1774N", "01F0340N"),
    "N1_KHH_TPE": ("01F3640N", "01F0340N"),
    "N3_TXG_TPE": ("03F2100N", "03F0447N"),
    "N5_ILA_TPE": ("05F0438N", "05F0001N"),
}
routes = {}
for code, (a, b) in SPANS.items():
    routes[code] = chain(a[:3], a[-1], mile(a), mile(b))
    assert routes[code][0] == gantry[a] and routes[code][-1] == gantry[b], code

# ---------- 其他國道 ----------
def seg_dist(p, a, b):
    ax, ay = a
    bx, by = b
    px, py = p
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy or 1e-9
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


near_lines = [chain(r, d) for r in ("01F", "03F", "05F", "01H", "03A") for d in ("S", "N")]


def near_main(p, tol=1.6):
    for ln in near_lines:
        for a, b in zip(ln, ln[1:]):
            if seg_dist(p, a, b) < tol:
                return True
    return False


other = []
for e in ET.parse(RAW / "SectionShape.xml").getroot().iter(NS + "SectionShape"):
    wkt = e.find(NS + "Geometry").text
    for part in re.findall(r"\(([^()]+)\)", wkt):
        ll = [tuple(map(float, q.split())) for q in part.split(",")]
        if not all(inside(*p) for p in ll):
            continue
        xy = [proj(*p) for p in ll]
        sample = xy[:: max(1, len(xy) // 6)] + [xy[-1]]
        far = sum(not near_main(p) for p in sample)
        if far >= len(sample) * 0.6:
            other.append(simplify(xy, 0.25))

# ---------- 地名 ----------
# 路線起訖用門架位置；城市標籤用市中心的大約位置，只當地圖上的參考字
ENDS = {
    "五股": gantry["01F0339S"], "台中": gantry["01F1774S"], "高雄": gantry["01F3640S"],
    "土城": gantry["03F0447S"], "霧峰": gantry["03F2100S"],
    "南港": gantry["05F0000S"], "頭城": gantry["05F0309S"], "羅東": gantry["05F0438N"],
}
CITIES = {
    "台北": (121.52, 25.05), "新竹": (120.97, 24.80), "台中": (120.68, 24.14), "嘉義": (120.45, 23.48),
    "台南": (120.21, 22.99), "高雄": (120.30, 22.63), "宜蘭": (121.75, 24.76), "花蓮": (121.60, 23.98),
    "台東": (121.15, 22.76),
}

xs = [x for pts in land for x, _ in pts]
ys = [y for pts in land for _, y in pts]
W = math.ceil(max(xs) + PAD)
H = math.ceil(max(ys) + PAD)


def r1(pts):
    return [[round(x, 1), round(y, 1)] for x, y in pts]


data = {
    "w": W, "h": H, "unit": "km",
    "land": path(land, closed=True),
    "borders": path(borders),
    "other": path(other),
    "roads": {k: r1(v) for k, v in roads.items()},
    "routes": {k: r1(v) for k, v in routes.items()},
    "ends": {k: [round(v[0], 1), round(v[1], 1)] for k, v in ENDS.items()},
    "cities": {k: [round(c, 1) for c in proj(*v)] for k, v in CITIES.items()},
    "credit": "地圖：內政部縣市界（taiwan-atlas）；國道：交通部高速公路局",
}
OUT.write_text("// 由 web/build_map.py 產生，不要手改\nwindow.TWMAP = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
print(f"{OUT.name}: {OUT.stat().st_size / 1024:.0f} KB, {W}×{H} km, land {len(land)} rings, borders {len(borders)}, other {len(other)} lines")
