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
S |= set("家人小孩老公老婆外婆阿嬤阿公娘家婆家親戚同事朋友女兒兒子寶寶狗貓車機場高鐵火車巴士客運騎租停吃飯午餐晚餐早餐年夜飯團圓喝咖啡買東西逛街夜市溫泉泡湯露營爬山海邊沙灘看日出夕陽煙火跨年演唱會婚禮喜宴掃墓祭祖拜拜進香旅行度假住宿飯店民宿退房入住值班加班請假放假補班補課考試面試開會出差搬家看醫生醫院掛號接送搭船飛行李東西累睡醒休息暈塞堵慢快順遠近久長短趕急準時遲到提早提前盡量大概左右可能應該希望打算計畫預計決定需要必須幫忙拜託謝請問怎麼什哪誰為因所以但如果或者還是然後先再就才只都也很太最比較更多少沒有不別要會能該讓把被給跟和與及對於關這那些個位次趟天夜號星期禮拜初末連假春節清明端午中秋國慶元旦除夕開始結束出發抵達離經過轉彎直接路線國道交流道休息站服務區我們你他她它您咱大家自己一起帶載坐騎走跑等待想知道告訴說話聽見覺得喜歡怕擔心忙空閒方便麻煩安全下雨天氣颱風霧冷熱北部中部南部東部鄉鎮市區縣村里路口附近旁邊前後左右上下裡外內間工作班員老師生同業務店面廠辦")   # 打進對話框的句子常見的字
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
