"""字型子集：全站用昭源環方（Chiron GoRound TC，SIL OFL 1.1），標題和時刻 700、其他 500。只留網頁用得到的字，使用者自己打的罕見字退回系統字型。
來源 raw/fonts/chiron-goround/（github.com/google/fonts，2026-12-22 下載）。執行：.venv/bin/python -I <這個資料夾>/build_fonts.py（改了網頁上的字或地名就重跑）"""
import io
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

W = Path(__file__).resolve().parent
SRC = W.parent / "raw/fonts/chiron-goround/ChironGoRoundTC-wght.ttf"
S = set("".join(f.read_text() for f in [W / "index.html", W / "data/net.js", *W.glob("*.js")]))
S |= {chr(c) for c in range(0x20, 0x7F)} | set("，。、：；？！（）「」～—…·零一二三四五六七八九十百千日月年週點時分秒早晚上下午凌晨半夜明後天今回去到從往想要玩家公司學校爸媽朋友出門開車走前之以")
chars = "".join(sorted(c for c in S if c.isprintable()))
f = TTFont(SRC, lazy=True)
print("字型裡沒有：", "".join(c for c in chars if ord(c) not in f.getBestCmap()) or "無")
o = subset.Options(layout_features=["*"], hinting=False, name_IDs=["*"], notdef_outline=True)
s = subset.Subsetter(o); s.populate(text=chars); s.subset(f)
buf = io.BytesIO(); f.save(buf)
for out, w in (("Big.woff", 700), ("Text.woff", 500)):
    buf.seek(0); g = instancer.instantiateVariableFont(TTFont(buf), {"wght": w}); g.flavor = "woff"; g.save(W / "fonts" / out)
    print(out, (W / "fonts" / out).stat().st_size // 1024, "KB")
print(len(chars), "字")
