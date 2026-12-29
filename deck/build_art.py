"""5 分鐘版的插圖素材：GPT 生成的原圖（去背 PNG）→ 裁掉空白邊、清掉去背殘渣、縮成簡報用的大小，存到 img/，尺寸寫進 src/art.js。
原圖約 12 MB，不在 repo；圖裡沒有文字和數字，情報板、路線、圖表都由程式照資料畫。
執行：.venv/bin/python -I deck/build_art.py 原圖資料夾"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

DECK = Path(__file__).resolve().parent
if len(sys.argv) < 2:
    sys.exit("用法：build_art.py 原圖資料夾")
SRC = Path(sys.argv[1])
OUT = DECK / "img"
OUT.mkdir(exist_ok=True)
# 名稱：原圖、最大寬度；small＝遠處的小車和頁尾用的縮小版（大圖縮到十幾 px，PDF 裡會有鋸齒）
CARS = {"hero_rear": "綠車_車尾", "sedan_rear": "白轎車_車尾", "hatch_rear": "銀灰車_車尾", "suv_rear": "深灰休旅_車尾", "blue_rear": "藍灰轎車_車尾",
        "coach_rear": "客運_車尾", "truck_rear": "小貨車_車尾", "hero_side": "綠車_側面", "sedan_side": "白車_側面"}


def biggest(mask):
    """只留最大的一塊（連通），去背殘留的小碎點丟掉"""
    from scipy import ndimage
    lab, n = ndimage.label(mask)
    return mask if n < 2 else lab == 1 + np.argmax(ndimage.sum(mask, lab, range(1, n + 1)))


def cut(name, keep_all=False):
    a = np.asarray(Image.open(SRC / f"{name}.png").convert("RGBA")).astype(float)
    al = np.clip((a[..., 3] - 40) / 175, 0, 1)          # 半透明的髒邊壓掉
    if not keep_all:
        al = al * biggest(al > 0)
    # 邊緣的顏色往墨線靠，疊在深色柏油上才沒有白邊、綠邊
    edge = (al < 1)[..., None]
    rgb = np.where(edge, np.array([35, 39, 44.0]), a[..., :3])
    ys, xs = np.where(al > 0.5)
    im = Image.fromarray(np.dstack([rgb, al * 255]).round().astype("uint8"), "RGBA")
    return im.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))


def save(im, key, w):
    # 先乘透明度再縮，邊緣才不會混進底色
    im = im.convert("RGBa").resize((w, round(im.height * w / im.width)), Image.LANCZOS).convert("RGBA") if im.width > w else im
    im.save(OUT / f"{key}.webp", quality=92, method=4, exact=False)
    return {"src": f"img/{key}.webp", "w": im.width, "h": im.height}


def make(key, name):
    im = cut(name)
    if key == "gantry":                       # 橫樑下的攝影機會被情報板蓋掉一半，另存一張沒有的給封面用
        a = np.asarray(im).copy()
        h, w = a.shape[:2]
        a[int(h * 0.222):, int(w * 0.045):int(w * 0.955), 3] = 0
        save(Image.fromarray(a, "RGBA"), "gantry_bare", 1900)
        return {**save(im, key, 1900), "bare": "img/gantry_bare.webp", "small": save(im, key + "_s", 640)["src"]}
    out = {**save(im, key, 760), "small": save(im, key + "_s", 300)["src"]}
    if key == "hatch_rear":                   # 順暢那一側的車沒踩煞車：把亮的燈壓暗
        a = np.asarray(im).astype(float)
        lit = (a[..., 0] > 150) & (a[..., 0] - a[..., 1] > 90) & (a[..., 0] - a[..., 2] > 90)
        a[lit, :3] *= [0.6, 0.55, 0.55]
        out["off"] = save(Image.fromarray(a.astype("uint8"), "RGBA"), key + "_off", 300)["src"]
    return out


def scene(field=440):
    """封面遠景：天空洗成純白（和頁面同色，看不出接縫）、裁掉多餘的天空，地平線以下的田拉長到畫面底。回傳圖和地平線在第幾列"""
    a = np.asarray(Image.open(SRC / "遠景_矮.png").convert("RGB")).astype(float)
    ink = np.where((a.min(axis=2) < 244).sum(axis=1) > 8)[0][0]          # 太陽的上緣
    hy = 515                                                             # 房子腳下那條線
    sky = a.min(axis=2) >= 244
    sky[hy:] = False
    a[sky] = 255
    y0 = max(0, ink - 12)
    im = Image.fromarray(a.round().astype("uint8"))
    top, low = im.crop((0, y0, im.width, hy + 14)), im.crop((0, hy + 14, im.width, im.height)).resize((im.width, field), Image.LANCZOS)
    out = Image.new("RGB", (im.width, top.height + field))
    out.paste(top, (0, 0))
    out.paste(low, (0, top.height))
    return out, int(hy - y0)


if __name__ == "__main__":
    with ProcessPoolExecutor(6) as ex:
        art = dict(zip([*CARS, "gantry"], ex.map(make, [*CARS, "gantry"], [*CARS.values(), "門架"])))
    bg, hy = scene()
    bg.save(OUT / "cover_bg.webp", quality=93, method=4)
    art["cover_bg"] = {"src": "img/cover_bg.webp", "w": bg.width, "h": bg.height, "horizon": hy}
    (DECK / "src/art.js").write_text("// 由 build_art.py 產生，不要手改\nwindow.ART = " + json.dumps(art, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8")
    print({k: (v["w"], v["h"]) for k, v in art.items()}, sum(f.stat().st_size for f in OUT.iterdir()) // 1024, "KB")
