"""產生 web-next/data/terrain.webp、sea.webp：台灣和周圍海底的真實高度，座標和 land.js 同一套（公里）。
來源：AWS Open Data「elevation-tiles-prod」（Terrarium 格式；陸地多為 SRTM，海底 ETOPO1），raw/dem/ 下載於 2026-12-22。
R、G＝高度＋12000 公尺的高低位元組；B＝這一點比周圍高還是低（山谷暗、稜線亮）。
執行：.venv/bin/python -I web-next/build_terrain.py"""
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates

ROOT = Path(__file__).resolve().parent.parent
LON_MIN, LAT_MAX, PAD = 119.95, 25.36, 4.0
KX, KY = 111.32 * math.cos(math.radians(23.7)), 110.9


def mosaic(z, xs, ys):
    M = np.zeros((256 * len(ys), 256 * len(xs)), np.float32)
    for i, x in enumerate(xs):
        for j, y in enumerate(ys):
            a = np.asarray(Image.open(ROOT / f"raw/dem/{z}_{x}_{y}.png").convert("RGB")).astype(np.float32)
            M[j * 256:j * 256 + 256, i * 256:i * 256 + 256] = a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768
    return M


def grid(M, z, x0, y0, X0, Y0, W, H, res):
    x = X0 + (np.arange(W) + .5) * res; y = Y0 + (np.arange(H) + .5) * res
    lon, lat = LON_MIN + (x - PAD) / KX, LAT_MAX - (y - PAD) / KY
    n = 2 ** z * 256
    px = (lon + 180) / 360 * n - x0 * 256 - .5
    py = (1 - np.arcsinh(np.tan(np.radians(lat))) / math.pi) / 2 * n - y0 * 256 - .5
    P = np.meshgrid(py, px, indexing="ij")
    return map_coordinates(M, P, order=1, mode="nearest")


def save(h, name, q):
    d = np.clip((h - gaussian_filter(h, 7)) / q, -1, 1)
    v = np.clip(np.round(h + 12000), 0, 65535).astype(np.uint16)
    Image.fromarray(np.dstack([v >> 8, v & 255, np.round(127.5 + 127.5 * d).astype(np.uint8)]).astype(np.uint8)).save(ROOT / "web-next/data" / name, lossless=True, quality=100, method=6)
    print(name, h.shape, int(h.min()), int(h.max()), (ROOT / "web-next/data" / name).stat().st_size // 1024, "KB")


A = dict(X0=-10., Y0=-8., W=800, H=1360, res=.3)
h = grid(mosaic(9, range(425, 430), range(218, 225)), 9, 425, 218, **A)
save(gaussian_filter(h, .5), "terrain.webp", 500)
B = dict(X0=-740., Y0=-700., W=770, H=760, res=2.2)
s = grid(mosaic(6, range(52, 55), range(26, 29)), 6, 52, 26, **B)
save(gaussian_filter(s, .8), "sea.webp", 900)
(ROOT / "web-next/data/terrain.js").write_text("// 由 build_terrain.py 產生\nexport default " + json.dumps({"fine": A, "wide": B}) + ";\n")
v = lambda x, y: h[int((y - A["Y0"]) / A["res"]), int((x - A["X0"]) / A["res"])]
for nm, lon, lat, real in (("玉山", 120.957, 23.47, 3952), ("雪山", 121.232, 24.383, 3886), ("台中市區", 120.68, 24.14, 85)):
    x, y = (lon - LON_MIN) * KX + PAD, (LAT_MAX - lat) * KY + PAD
    i, j = int((y - A["Y0"]) / A["res"]), int((x - A["X0"]) / A["res"]); print(nm, "附近最高", int(h[i - 5:i + 6, j - 5:j + 6].max()), "實際", real)
