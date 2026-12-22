// JS 和 Python 的算法要一樣：python 那邊先寫出答案（test/parity.py），這裡逐格比。
import fs from 'node:fs';
import { NET, routes, loadPack, drive, pieces, HOURS } from '../trip.js';
import { ALL } from '../places.js';
const get = async (k) => { const b = fs.readFileSync(new URL(`../data/packs/${k}.bin`, import.meta.url)); return b.buffer.slice(b.byteOffset, b.byteOffset + b.length); };
let worst = 0, n = 0;
for (const c of JSON.parse(fs.readFileSync(process.argv[2], 'utf8'))) {
  const P = await loadPack(c.pack, get), path = pieces(c.road, c.a, c.b);
  c.tt.forEach((row, k) => row.forEach((v, h) => { const x = drive(P, k, path, h * 60 + 30); if (v == null || x !== x) { if ((v == null) !== (x !== x)) throw new Error('缺值不一致'); return; } worst = Math.max(worst, Math.abs(x - v)); n++; }));
}
console.log(`和 Python 比 ${n} 趟，最大差 ${worst.toFixed(4)} 分`);
if (worst > .05) process.exit(1);
let bad = 0;
for (const p of ALL) for (const r in p.on) if (!NET.roads[r].ic.some((x) => x[0] === p.on[r])) { bad++; console.log('交流道名稱不對', p.name, r, p.on[r]); }
let none = 0;
for (const a of ALL) for (const b of ALL) if (a !== b && !routes(a.on, b.on).length) { const same = JSON.stringify(a.on) === JSON.stringify(b.on); if (!same) { none++; if (none < 8) console.log('走不到', a.name, b.name); } }
console.log(`地名 ${ALL.length} 個，名稱錯 ${bad}，走不到的組合 ${none}`);
for (const [a, b] of [['台北', '台南'], ['台北', '宜蘭'], ['新竹', '高雄'], ['台中', '台北'], ['板橋', '花蓮'], ['高雄', '墾丁'], ['桃園機場', '日月潭']]) { const f = (n) => ALL.find((p) => p.name === n).on; console.log(a, b, routes(f(a), f(b)).map((r) => `${r.name} ${r.km.toFixed(0)}km`).join(' | ')); }
