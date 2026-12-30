"""簡報（交件用的 pptx）：手繪簡報（deck/）每頁的 PNG 一頁一張包成 pptx，講稿放在備註。

簡報本體是 deck/ 的網頁簡報（p5.brush 手繪＋SVG 圖表），上台用 deck/out/播放.html；這支只負責包成老師要的 pptx。
先跑：
  .venv/bin/python -I deck/build_data.py                    # numbers.json 等 → deck/src/data.js
  cd deck && node tools/shot.mjs && node tools/notes.mjs    # 每頁 PNG（含版面檢查）、講稿
封面的姓名、學號在 deck/author.js；空著的話，pptx 封面會蓋一個可以直接打字的黃框。
用法：python -I pipeline/w2_slides.py   → report/走國道幾點出門最不塞_簡報.pptx
      python -I pipeline/w2_slides.py 5 → 5 分鐘版（deck/out5/，先跑 V=5 的 shot.mjs、notes.mjs）→ …_簡報_5分鐘.pptx
"""
import json
import re
import sys
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE
from pptx.oxml import parse_xml
from pptx.util import Emu, Pt

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402

DECK = ROOT / "deck"
V5 = sys.argv[1:2] == ["5"]
SRC = DECK / ("out5" if V5 else "out")
OUT = ROOT / "report" / f"走國道幾點出門最不塞_簡報{'_5分鐘' if V5 else ''}.pptx"
W, H = Emu(12192000), Emu(6858000)   # 16:9（13.333 × 7.5 吋）
px = lambda v: Emu(round(v / 1920 * W))   # 1920×1080 畫布座標 → EMU


def author_missing():
    s = (DECK / "author.js").read_text()
    return any(not re.search(rf"{k}:\s*'[^']+'", s) for k in ("name", "id"))


def name_box(slide):
    """封面的姓名、學號：黃底文字框，蓋在 PNG 上的「（請填寫）」那一行（位置同 s01_intro.js 的 124, 820）。"""
    tb = slide.shapes.add_textbox(px(112), px(514 if V5 else 806), px(530 if V5 else 820), px(50 if V5 else 62))   # 5 分鐘版封面見 s5.js（124, 522）
    tb.fill.solid()
    tb.fill.fore_color.rgb = RGBColor(0xF4, 0xC9, 0x5A)
    tf = tb.text_frame
    tf.word_wrap, tf.auto_size, tf.vertical_anchor = True, MSO_AUTO_SIZE.NONE, MSO_ANCHOR.MIDDLE   # 框不跟著字縮，才蓋得住底下那行
    tf.text = "姓名：（請填寫）　學號：（請填寫）"
    r = tf.paragraphs[0].runs[0]
    r.font.size = Pt(15)
    r.font.color.rgb = RGBColor(0x22, 0x25, 0x2A)
    tb.name = "姓名學號（請填寫）"


def push(slide):
    """換頁效果「推入」（新的一頁從右邊推進來）：5 分鐘版每頁底部是同一條路，往左推的時候路會接起來。"""
    P, MC, P14 = ("http://schemas.openxmlformats.org/presentationml/2006/main", "http://schemas.openxmlformats.org/markup-compatibility/2006",
                  "http://schemas.microsoft.com/office/powerpoint/2010/main")
    slide._element.clrMapOvr.addnext(parse_xml(
        f'<mc:AlternateContent xmlns:mc="{MC}" xmlns:p="{P}">'
        f'<mc:Choice xmlns:p14="{P14}" Requires="p14"><p:transition spd="slow" p14:dur="700"><p:push dir="l"/></p:transition></mc:Choice>'
        '<mc:Fallback><p:transition spd="med"><p:push dir="l"/></p:transition></mc:Fallback></mc:AlternateContent>'))


def link(slide, url, name, box):
    """可以點開的區塊：全透明的實心矩形。沒有填色的圖形，放映時只有邊框點得到，所以用透明度 100% 的填色。"""
    s = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, *(px(v) for v in box))
    s.name = f"連結：{name}"
    s.fill.solid()
    s.fill.fore_color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    s.fill._xPr.solidFill[0].append(parse_xml('<a:alpha xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" val="0"/>'))
    s.line.fill.background()
    s.shadow.inherit = False
    s.click_action.hyperlink.address = url


def main():
    pngs = sorted((SRC / "slides").glob("[0-9][0-9].png"))
    rows = json.loads((SRC / "notes.json").read_text())
    if len(pngs) != len(rows):
        raise SystemExit(f"PNG {len(pngs)} 張、講稿 {len(rows)} 頁，數量不同：先重跑 deck/tools/shot.mjs 與 notes.mjs")
    src = max(f.stat().st_mtime for f in [DECK / "author.js", DECK / "index.html", *(DECK / "src").rglob("*.*")])
    stale = [p.name for p in pngs if p.stat().st_mtime < src]
    if stale:
        raise SystemExit(f"這些 PNG 比簡報原始檔舊，先重跑 deck/tools/shot.mjs：{', '.join(stale)}")
    if (SRC / "notes.json").stat().st_mtime < src:
        raise SystemExit(f"講稿（{SRC.name}/notes.json）比簡報原始檔舊，先重跑 deck/tools/notes.mjs")
    prs = Presentation()
    prs.slide_width, prs.slide_height = W, H
    blank = prs.slide_layouts[6]
    for png, r in zip(pngs, rows):
        s = prs.slides.add_slide(blank)
        pic = s.shapes.add_picture(str(png), 0, 0, W, H)
        pic.name = r["title"] or r["id"]
        s.notes_slide.notes_text_frame.text = r["notes"]
        if r["id"] == "cover" and author_missing():
            name_box(s)
        for x in r.get("links", []):       # 位置和網址寫在該頁的 links（s5.js）
            link(s, x["url"], x["name"], x["box"])
        if V5 and r["id"] != "cover":
            push(s)
    OUT.parent.mkdir(exist_ok=True)
    prs.save(OUT)
    print(f"寫入 {OUT.relative_to(ROOT)}（{len(pngs)} 頁，{OUT.stat().st_size / 1e6:.1f} MB）")


if __name__ == "__main__":
    main()
