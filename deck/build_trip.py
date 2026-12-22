"""5 分鐘版簡報用的「一趟車」資料：同一條路、同一天，不同整點出發，車子一段一段開到哪裡。

做法和 pipeline/s5_relay.py 的路段接力法一樣：相鄰兩個門架之間用當下那 15 分鐘的中位行車時間，
到下一個門架時換成那一刻的時間。每個整點＝該小時 4 個出發時刻的平均（和 target_60m 一致），
輸出前會和 data.js 裡那個整點的分鐘數對照，對不上就停。

用法：python -I deck/build_trip.py   → 寫 deck/src/trip.js
"""
import datetime as dt
import json
import re
from pathlib import Path

import polars as pl

DECK = Path(__file__).resolve().parent
ROOT = DECK.parent
N = json.loads(re.sub(r"^.*?window\.N\s*=\s*", "", (DECK / "src" / "data.js").read_text(), flags=re.S).rstrip().rstrip(";"))
P = N["deck"]["problem"]
CODE, DATE = P["code"], P["date"]
ORIG, DESTS = "01F1774N", ("01F0339N", "01F0340N")          # common.py 的 TARGET_SPAN[N1_TXG_TPE]
assert CODE == "N1_TXG_TPE", "路線換了要改起訖門架"
HOURS = (6, 16)

day = dt.date.fromisoformat(DATE)
files = [ROOT / "data" / "segment" / f"{day + dt.timedelta(d):%Y%m%d}.parquet" for d in (-1, 0, 1)]
seg = (pl.concat([pl.read_parquet(f) for f in files])
       .with_columns((pl.col("km") / pl.col("kmh") * 60).alias("tt"))
       .group_by("g", "g2", "bin")
       .agg(((pl.col("tt") * pl.col("n")).sum() / pl.col("n").sum()).alias("tt"), pl.col("n").sum(), pl.col("km").first()))

# 下一個門架＝當天配對車數最多的那個
today = seg.filter(pl.col("bin").dt.date() == day).group_by("g", "g2").agg(pl.col("n").sum(), pl.col("km").first())
succ = {r["g"]: (r["g2"], r["km"]) for r in today.sort("n").iter_rows(named=True)}
cell = {(r["g"], r["g2"], r["bin"]): (r["tt"], r["n"]) for r in seg.iter_rows(named=True)}

pos = lambda g: int(g[3:7]) / 10                              # 01F1774N → 國道里程 177.4


def relay(dep: dt.datetime):
    g, t, out = ORIG, dep, []
    while g not in DESTS:
        g2, km = succ[g]
        b = t.replace(minute=t.minute // 15 * 15, second=0, microsecond=0)
        tt, n = cell[(g, g2, b)]
        assert n >= 30, f"{g}→{g2} {b} 只有 {n} 台車，要照 s5_relay 併前後時段"
        out.append((g, g2, float(km), float(tt)))
        t += dt.timedelta(minutes=float(tt))
        g = g2
    return out


runs = {}
for h in HOURS:
    trips = [relay(dt.datetime(day.year, day.month, day.day, h, m)) for m in (0, 15, 30, 45)]
    assert len({tuple((a, b) for a, b, *_ in tr) for tr in trips}) == 1
    mins = [sum(tr[i][3] for tr in trips) / 4 for i in range(len(trips[0]))]
    total = sum(mins)
    want = P["tt"][h]
    assert abs(total - want) < 0.15, f"{h} 時接力 {total:.2f} 分，data.js 是 {want} 分"
    runs[h] = {"total": round(total, 2), "min": [round(x, 3) for x in mins], "first": [round(x[3], 3) for x in trips[0]]}
    print(f"{h:>2} 時出發：{len(mins)} 段，{total:.2f} 分（data.js {want}）")

path = relay(dt.datetime(day.year, day.month, day.day, HOURS[0]))
segs = [{"g": a, "g2": b, "km": round(km, 3), "from": pos(a), "to": pos(b)} for a, b, km, _ in path]
out = {"code": CODE, "date": DATE, "orig": ORIG, "segs": segs, "length": round(sum(s["km"] for s in segs), 2), "runs": runs}
(DECK / "src" / "trip.js").write_text("// 由 build_trip.py 產生，不要手改\nwindow.TRIP = " + json.dumps(out, ensure_ascii=False) + ";\n")
print("寫入 src/trip.js：", len(segs), "段，共", out["length"], "公里")
