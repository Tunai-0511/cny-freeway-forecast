"""5 分鐘版簡報用的字型：昭源環方（Chiron GoRound TC，SIL OFL 1.1），留粗細 400～900，只留簡報用得到的字。
來源 raw/fonts/chiron-goround/（github.com/google/fonts，2026-12-22 下載，51 MB 不進 git）。
執行：.venv/bin/python -I deck/build_font.py（簡報加了新的字就重跑；shot.mjs 會檢查有沒有缺字）"""
import shutil
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

DECK = Path(__file__).resolve().parent
SRC = DECK.parent / "raw/fonts/chiron-goround"
OUT = DECK / "fonts"

text = "".join(p.read_text(encoding="utf-8") for p in [*(DECK / "src").rglob("*.js"), DECK / "author.js"])
chars = "".join(sorted({c for c in text if c.isprintable()} | {chr(c) for c in range(0x20, 0x7F)}))
f = TTFont(SRC / "ChironGoRoundTC-wght.ttf", lazy=True)
missing = "".join(c for c in chars if ord(c) not in f.getBestCmap())
if missing:
    raise SystemExit(f"字型裡沒有這些字：{missing}")
s = subset.Subsetter(subset.Options(layout_features=["*"], hinting=False, name_IDs=["*"], notdef_outline=True))
s.populate(text=chars)
s.subset(f)
g = instancer.instantiateVariableFont(f, {"wght": (400, 900)})
g.flavor = "woff"
g.save(OUT / "ChironGoRoundTC-deck.woff")
(OUT / "ChironGoRoundTC-deck.txt").write_text(chars, encoding="utf-8")   # 有哪些字，shot.mjs 檢查缺字用
shutil.copyfile(SRC / "OFL.txt", OUT / "OFL-ChironGoRoundTC.txt")
print(f"{len(chars)} 字，{(OUT / 'ChironGoRoundTC-deck.woff').stat().st_size // 1024} KB")
