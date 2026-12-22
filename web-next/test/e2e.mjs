// 句子 → 路線 → 時間 → 畫線用的座標，整串跑一遍（不開瀏覽器）
import fs from 'node:fs';
import { routes, trace } from '../trip.js'; import { byName, ALL } from '../places.js'; import { parseLocal, dayPlan, choose } from '../talk.js';
const get = async (k) => { const b = fs.readFileSync(new URL(`../data/packs/${k}.bin`, import.meta.url)); return b.buffer.slice(b.byteOffset, b.byteOffset + b.length); };
const m = (x) => `${Math.floor(x / 60)}:${String(Math.round(x % 60)).padStart(2, '0')}`;
let bad = 0, n = 0;
const check = (T, who) => { n++; if (T.pts.some((p) => !(p[0] > 0 && p[1] > 0)) || T.at.some((t, i) => t !== t || (i && t < T.at[i - 1] - 1e-6)) || T.lv.length !== T.pts.length - 1 || T.at.length !== T.pts.length) { bad++; if (bad < 6) console.log('壞掉', who, T.pts.length, T.lv.length, T.at.length); } };
for (const q of ['週五下班從台北回台南', '這週末從新竹去墾丁玩', '初四從台中回台北，晚上八點前要到', '清明連假第一天早上八點從板橋去礁溪', '1/6 早上從高雄去桃園機場，中午前要到']) {
  const w = parseLocal(q, '2026-12-22', 720), R = routes(byName[w.from].on, byName[w.to].on), P = []; for (const d of w.dates) P.push(await dayPlan(R, d, get));
  const c = choose(P, w, { date: '2026-12-22', min: 720 }), b = c.go, pl = P.find((p) => p.date === b.date);
  console.log(q, '→', b.date, `${b.h}:00`, m(b.tt), R[b.r].name, `不塞 ${m(pl.free)}`, c.latest ? `最晚 ${c.latest.h}:00` : '', c.worst ? `最塞 ${c.worst.h}:00 ${m(c.worst.tt)}` : '');
  check(trace(pl.P, b.mid, R[b.r], b.h * 60), q);
}
for (let i = 0; i < 400; i++) { const a = ALL[(i * 37) % ALL.length], b = ALL[(i * 101 + 13) % ALL.length], R = routes(a.on, b.on); if (!R.length) continue; const p = await dayPlan(R, '2027-02-09', get); for (const r of R) check(trace(p.P, 0, r, 480), `${a.name}→${b.name} ${r.name}`); if (!(p.free > 0) || p.best.some((x) => !(x.tt > 0))) { bad++; console.log('沒有時間', a.name, b.name); } }
console.log(`${n} 條路線，壞掉 ${bad}`); if (bad) process.exit(1);
