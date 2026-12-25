// 說了幾點走，就要照那個時間回答：24 個鐘點、各種說法、幾條路線都問一遍。node test/hours.mjs [舊版資料夾：沒說時間的句子要和它答得一樣]
import fs from 'node:fs'; import path from 'node:path'; import { pathToFileURL } from 'node:url';
import { routes } from '../trip.js'; import { byName } from '../places.js'; import { parseLocal, needFromAI, dayPlan, choose, addDays } from '../talk.js';
const get = async (k) => { const b = fs.readFileSync(new URL(`../data/packs/${k}.bin`, import.meta.url)); return b.buffer.slice(b.byteOffset, b.byteOffset + b.length); };
const NOW = '2026-12-22', CN = '零一二三四五六七八九十'.split('').concat('十一', '十二'), memo = {};
const plan = async (n, d) => { const R = routes(byName[n.from].on, byName[n.to].on); return (memo[`${n.from}|${n.to}|${d}`] ||= await dayPlan(R, d, get)); };
const NOON = { date: NOW, min: 720 }, answer = async (n, pick = choose, at = NOON) => { const P = []; for (const d of n.dates) P.push(await plan(n, d)); return pick(P, n, at); };
let bad = 0, all = 0; const miss = (...a) => { if (++bad < 12) console.log('✗', ...a); };
// [說法, 幾點, 往後幾天]
const SAY = []; for (let h = 0; h < 24; h++) SAY.push([`${h}點`, h >= 1 && h <= 5 ? h + 12 : h, 0]);
for (let h = 1; h <= 5; h++) SAY.push([`凌晨${CN[h]}點`, h, 0], [`半夜${h}點`, h, 0]);
SAY.push(['凌晨十二點', 0, 0], ['半夜十二點', 0, 0], ['晚上十二點', 0, 1], ['晚上12點', 0, 1], ['晚上一點', 1, 1], ['晚上兩點', 2, 1], ['深夜十一點', 23, 0], ['中午十二點', 12, 0], ['傍晚四點', 16, 0], ['傍晚六點', 18, 0]);
for (let h = 5; h <= 11; h++) SAY.push([`早上${CN[h]}點`, h, 0]); for (let h = 1; h <= 5; h++) SAY.push([`下午${CN[h]}點`, h + 12, 0]); for (let h = 6; h <= 11; h++) SAY.push([`晚上${CN[h]}點`, h + 12, 0]);
const DAYS = [['初四', '2027-02-09'], ['明天', '2026-12-23'], ['12/25', '2026-12-25']], WAY = [['台中', '台北'], ['台北', '高雄'], ['板橋', '礁溪']];
for (const [dw, d] of DAYS) for (const [a, b] of WAY) for (const [w, h, k] of SAY) { all++;
  const q = `${dw}${/^\d.*\d$/.test(dw) ? ' ' : ''}${w}從${a}去${b}`, c = await answer(parseLocal(q, NOW, 720)), D = addDays(d, k); if (c.go.h !== h || c.go.date !== D) miss(q, `答 ${c.go.date} ${c.go.h} 點，應該 ${D} ${h} 點`);
  // Claude 漏掉鐘點、只回一段時間、早晚弄反，也要照你說的
  for (const [x, y, z] of [[-1, -1, -1], [17, 20, -1], [5, 11, -1], [12, 17, -1], [18, 23, -1], ...(/[早午晚夜晨]/.test(w) ? [[-1, -1, (h + 12) % 24]] : [])]) { all++;
    const v = /^([1-9]|1[0-2])點$/.test(w) && x >= 0 && !(h >= x && h <= y) ? [h + 12, h - 12].find((i) => i >= x && i <= y) ?? h : h;   // 只說「8點」，早上晚上看 Claude 說的時段
    const e = await answer(needFromAI({ from: a, to: b, dates: [d], depart_after: x, depart_before: y, arrive_by: -1, want_hour: z }, q, NOW, 720)); if (e.go.h !== v || e.go.date !== D) miss('Claude 漏了', [x, y, z].join(), q, `答 ${e.go.date} ${e.go.h} 點，應該 ${D} ${v} 點`); } }
// 會趕不上的時候不能照說的
{ all++; const c = await answer(parseLocal('初四下午六點出發從台中回台北，晚上八點前要到', NOW, 720)); if (!c.late || c.go.h === 18) miss('趕不上還照答', c.go.h, c.late); }
console.log(`說了幾點：${all} 句，錯 ${bad}`);
// 今天：從早到晚每 10 分鐘問一遍，不能建議已經過去的時間；你自己說的鐘點過了要說一聲
{ const was = bad; let k = 0; const FREE = ['今天從台北回台南', '今天從台中回台北', '今天早上從台北回台南', '今天下午從台北回台南', '今天晚上從台中回台北', '今天從台北回台南，晚上八點前要到', '今天從台中回台北，不想半夜開車', '等一下從台北回台南', '現在從台北回台南'];
  for (let min = 0; min < 1440; min += 10) for (const q of [...FREE, '今天早上八點從台北回台南', '今天晚上九點從台中回台北', '這週二從台北回台南']) { k++;
    const n = parseLocal(q, NOW, min), at = { date: NOW, min }, c = await answer(n, choose, at), left = 23 * 60 >= min;
    if (c.over) { if (left) miss(min, q, '還有時間卻說沒有'); continue; }
    const g = c.go, said = n.want === g.h && n.dates.includes(g.date); if (g.date === NOW && g.h * 60 + (said ? 30 : 0) < min) miss(min, q, '建議了過去的', g.h);
    if (n.want >= 0 && n.dates[0] === NOW && n.want * 60 + 30 < min && c.missed !== 'want') miss(min, q, '沒說時間過了');
    for (const x of [c.best, c.night, c.latest]) if (x && x.date === NOW && x !== g && x.h * 60 + (x.h === n.want ? 30 : 0) < min) miss(min, q, '小字提到過去的', x.h); }
  console.log(`今天：${k} 種情況，錯 ${bad - was}`); }
// 今天就是週五，又說「週五幾點」：還沒過就是今天，過了就是下週五，鐘點不能變。關鍵字和 Claude 的回答（日子說今天、沒說、說下週）都要對
{ const was = bad; let k = 0; const F = '2026-12-25', NEXT = '2027-01-01';
  for (let min = 0; min < 1440; min += 10) {
    for (const [q, lo, hi] of [['週五六點下班從台北回台南', 18, 18], ['週五早上八點從台北回台南', 8, 8], ['週五下班從台北回台南', 17, 20], ['星期五晚上從台北回台南', 18, 23], ['禮拜五從台北回台南', 0, 23]]) {
      const same = lo === hi, late = hi * 60 + (same ? 30 : 0) < min, D = late ? NEXT : F, ok = (c) => !c.over && c.go.date === D && c.go.h >= lo && c.go.h <= hi, ai = (dates) => needFromAI({ from: '台北', to: '台南', dates, depart_after: lo && !same ? lo : -1, depart_before: lo && !same ? hi : -1, arrive_by: -1, want_hour: same ? lo : -1 }, q, F, min);
      for (const [who, n] of [['關鍵字', parseLocal(q, F, min)], ['Claude 說今天', ai([F])], ['Claude 沒說日子', ai([])]]) { k++; const c = await answer(n, choose, { date: F, min }); if (!ok(c)) miss('週五', min, q, who, c.over ? '沒時間' : `${c.go.date} ${c.go.h} 點`, '應該', D); }
      k++; const c = await answer(ai([NEXT]), choose, { date: F, min }); if (c.over || c.go.date !== NEXT) miss('週五', min, q, 'Claude 說下週卻沒聽');
    }
    for (const q of ['今天週五，六點從台北回台南', '這週五晚上六點從台北回台南']) { k++; if (parseLocal(q, F, min).dates[0] !== F) miss('週五', min, q, '講明了今天、這週，不能改成下週'); }
  }
  console.log(`今天是週五又說週五：${k} 種情況，錯 ${bad - was}`); }
if (process.argv[2]) {   // 沒說幾點的：和舊版逐句對
  const old = await import(pathToFileURL(path.resolve(process.argv[2], 'talk.js'))); let n = 0, diff = 0;
  const D2 = ['明天', '後天', '週五', '這週末', '下週三', '初一', '初四', '除夕', '清明連假', '端午收假那天', '元旦連假', '1/15', '二二八連假第一天'], T2 = ['', '早上', '下午', '傍晚', '晚上', '下班', '凌晨', '早上十點以後', '下午三點以前'], E2 = ['', '，晚上八點前要到', '，中午前要到', '，不想半夜開車'];
  for (const d of D2) for (const t of T2) for (const e of E2) for (const [a, b] of WAY.slice(0, 2)) { n++; const q = `${d}${t}從${a}去${b}${e}`, x = parseLocal(q, NOW, 720), y = old.parseLocal(q, NOW);
    const c = await answer(x), o = await answer(y, old.choose); if (JSON.stringify(x) !== JSON.stringify(y) || c.go.h !== o.best.h || c.go.date !== o.best.date) { diff++; if (diff < 8) console.log('和舊版不同', q, JSON.stringify(y), o.best.date, o.best.h, '→', JSON.stringify(x), c.go.date, c.go.h); } }
  console.log(`沒說幾點：${n} 句，和舊版不同 ${diff}`); bad += diff;
}
if (bad) process.exit(1);
