// 一句話 → 需求（從哪、去哪、哪幾天、幾點）→ 用過去的車速算出該幾點走。
// AI（/api/trip）或下面的關鍵字比對只負責聽懂；時間一律用 trip.js 算，不讓 AI 編數字。
//   need = { from, to（地名）, dates:[YYYY-MM-DD], after, before, arriveBy, want（小時，-1＝沒說） }
import { CAL, DATES, dayTable, loadPack, freeTime, icKm } from './trip.js';
import { byName, lookup, mentions, norm } from './places.js';

export const emptyNeed = () => ({ from: '', to: '', dates: [], after: -1, before: -1, arriveBy: -1, want: -1 });
const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
export const today = () => { const t = iso(new Date(Date.now() + (new Date().getTimezoneOffset() + 480) * 60000)); return t < DATES[0] ? DATES[0] : t; };
/** 台灣現在是今天的第幾分鐘 */
const nowMin = () => { const d = new Date(Date.now() + 480 * 60000); return d.getUTCHours() * 60 + d.getUTCMinutes(); };
export const clockNow = () => ({ date: today(), min: nowMin() });
/** 這個出發時刻是不是已經過去了；slack：晚幾分鐘還算數 */
export const gone = (d, h, now, slack = 0) => d < now.date || (d === now.date && h * 60 + slack < now.min);
export const addDays = (s, n) => { const [y, m, d] = s.split('-').map(Number); return iso(new Date(y, m - 1, d + n)); };
const WD = { 一: 1, 二: 2, 三: 3, 四: 4, 五: 5, 六: 6, 日: 7, 天: 7 };
const CN = { 零: 0, 一: 1, 二: 2, 兩: 2, 三: 3, 四: 4, 五: 5, 六: 6, 七: 7, 八: 8, 九: 9, 十: 10 };
const num = (s) => (/^\d+$/.test(s) ? +s : s === '十' ? 10 : s.length === 3 ? CN[s[0]] * 10 + CN[s[2]] : s[0] === '十' ? 10 + CN[s[1]] : s[1] === '十' ? CN[s[0]] * 10 : CN[s] ?? NaN);
const N = '(\\d{1,2}|二十[一二三四五六七八九]?|三十一?|十[一二三四五六七八九]?|[零一二兩三四五六七八九])';
const TIL = '[十一二兩三四五六七八九]*(?:點|時)';   // 後面接的是鐘點：「週五六點」的六不是週六

// ---------- 日子 ----------
const HOLS = [['春節', /春節|過年|農曆年|新年連假/], ['二二八', /二二八|228|和平紀念/], ['清明', /清明|兒童節|掃墓/], ['勞動節', /勞動節|五一/], ['端午', /端午/], ['中秋', /中秋/], ['教師節', /教師節/], ['國慶', /國慶|雙十/], ['光復節', /光復節/], ['行憲紀念日', /行憲|聖誕|耶誕/], ['元旦', /元旦|跨年/]];
const hol = (name, now) => { const D = DATES.filter((d) => CAL[d].hol === name && CAL[d].rs >= 0 && CAL[d].re <= 0 && d >= now); if (!D.length) return []; const end = D.findIndex((d) => CAL[d].re === 0); return D.slice(0, end + 1); };

export function parseDates(t, now = today()) {
  const out = [], add = (...d) => d.forEach((x) => CAL[x] && x >= now && !out.includes(x) && out.push(x)), wd = CAL[now]?.wd || 1;
  const lunar = (k) => DATES.find((d) => d >= now && CAL[d].cny === k);
  const one = (s) => {   // 單一個日子的說法 → 日期
    let m;
    if (/^大後天/.test(s)) return addDays(now, 3);
    if (/^後天/.test(s)) return addDays(now, 2);
    if (/^(明天|明早|明晚|明)/.test(s)) return addDays(now, 1);
    if (/^今/.test(s)) return now;
    if ((m = s.match(/^(下下|下|這|本)?(?:個)?(?:週|周|星期|禮拜)([一二三四五六日天])/))) {
      const x = WD[m[2]], plus = m[1] === '下' ? 7 : m[1] === '下下' ? 14 : 0;
      return addDays(now, x - wd + (plus || (x < wd ? 7 : 0)));
    }
    if ((m = s.match(/^初([一二三四五六七八])/))) return lunar(CN[m[1]] - 1);
    if (/^小年夜/.test(s)) return lunar(-2);
    if (/^除夕/.test(s)) return lunar(-1);
    if ((m = s.match(new RegExp(`^(?:(20\\d\\d)[年/-])?${N}(?:月|/|-)${N}`)))) {
      const mo = num(m[2]), d = num(m[3]), y = m[1] ? +m[1] : +now.slice(0, 4), f = (q) => `${q}-${String(mo).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
      return f(y) >= now || m[1] ? f(y) : f(y + 1);
    }
    if ((m = s.match(new RegExp(`^(下下|下|這|本)個?月${N}[號日]`)))) { const [y, mo] = now.split('-').map(Number), D = num(m[2]), x = iso(new Date(y, mo - 1 + ({ 下: 1, 下下: 2 }[m[1]] || 0), D)); return +x.slice(8) === D ? x : null; }
    if ((m = s.match(new RegExp(`^${N}[號日]`)))) { for (let i = 0; i < 62; i++) if (+addDays(now, i).slice(8) === num(m[1])) return addDays(now, i); }
    return null;
  };
  const RE = new RegExp(`大後天|後天|明天|明早|明晚|今天|今晚|今早|(?:下下|下|這|本)?(?:個)?(?:週|周|星期|禮拜)[一二三四五六日天](?!點|時)|初[一二三四五六七八](?!月)|小年夜|除夕(?!前)|(?:下下|下|這|本)個?月${N}[號日]|(?:20\\d\\d[年/-])?${N}(?:月|/)${N}[日號]?|(?<![\\d月/])\\d{1,2}日|(?<![\\d月/一二三四五六七八九十]|國道?)${N}號`, 'g');
  const hit = [];
  for (const m of t.matchAll(RE)) {
    const d = one(m[0]), all = [d]; let end = m.index + m[0].length, r; if (!d) continue;
    // 「週五六日」「週六、日」：後面接著講的隔天
    if (/[週周期拜][一二三四五六]$/.test(m[0])) for (let w = WD[m[0].slice(-1)]; (r = t.slice(end).match(new RegExp(`^[、或]?([二三四五六日])(?![月個位人天]|${TIL})`))) && WD[r[1]] === w + 1; w++) { all.push(addDays(d, all.length)); end += r[0].length; }
    hit.push({ i: m.index, end, d, all });
  }
  if (hit.length >= 2 && /^[^，。]{0,3}(到|至|~|～|-|－)[^，。]{0,3}$/.test(t.slice(hit[0].end, hit[1].i)) && hit[1].d > hit[0].d) for (let d = hit[0].d; d <= hit[1].d && out.length < 14; d = addDays(d, 1)) add(d);
  else hit.forEach((x) => add(...x.all));
  if (out.length) return out.sort();
  for (const [name, re] of HOLS) if (re.test(t)) {
    const D = hol(name, now);
    if (!D.length) { const d = DATES.find((x) => x >= now && CAL[x].off && re.test(CAL[x].note)); if (d) return [d]; continue; }   // 只放一天的節日
    if (/收假|最後一天|回程/.test(t)) return [D[D.length - 1]];
    if (/第一天|首日|開始/.test(t)) return [D[0]];
    const m = t.match(/第([二三四五六七八九])天/); if (m && D[CN[m[1]] - 1]) return [D[CN[m[1]] - 1]];
    if (name === '春節' && /年前|過年前/.test(t)) return [-4, -3, -2, -1].map((k) => addDays(D[0], k)).filter((d) => d >= now);
    return D;
  }
  const sat = addDays(now, 6 - wd + (wd > 6 ? 7 : 0));
  if (/下(個)?(週|周)末/.test(t)) add(addDays(sat, 7), addDays(sat, 8));
  else if (/(週|周)末|假日|(?<![\d月一二三四五十週周期拜])六日(?!月)/.test(t)) { if (wd === 7) add(now); else add(sat, addDays(sat, 1)); }
  else if (/平日/.test(t)) for (let i = 0; i < 7; i++) { const d = addDays(now, i); if (CAL[d] && !CAL[d].off) add(d); }
  else if (/下(個)?(週|周|星期|禮拜)(?![一二三四五六日天])/.test(t)) for (let i = 0; i < 7; i++) add(addDays(now, 8 - wd + i));
  else if (/連假/.test(t)) { const f = DATES.find((d) => d >= now && CAL[d].rs === 0); if (f) return hol(CAL[f].hol, now); }
  return out;
}

// ---------- 幾點 ----------
// 「早一點」「想睡飽一點」「一點都不想塞」是一點點，不是一點鐘；「下午一點」「一點從台北走」才是
const BIT = '(?!一點[都也兒時點])(?!(?<!^|[，。、！？,!?天日號末假節旦夕午晨夜上間或我在等]|[今明][早晚]|一早|[週周初期拜][一二三四五六]|不多|[剛最正]好|接近)(?:(?<=[早晚快慢前])一點|一點(?![多半整鐘左從去回出走開])))';
const DAY = `(?<![\\d週周初]|星期|禮拜)${BIT}`;   // 前面是週、初的那個字是日子：「週五六點」是六點，「初二十點」是十點
const H = `${DAY}${N}(?:點|時|:[0-5]\\d)(半|[\\d一二三四五十]{1,3}分|[一三]刻)?`;
/** 只說了早上、下午的時候是幾點到幾點（和 deploy/ai-trip.js 給 Claude 的說明一樣） */
const PART = [[/凌晨|半夜(?!開|開車)|深夜/, 0, 5], [/早上|上午|清晨|一早|明早|今早/, 5, 11], [/中午/, 11, 13], [/下午|午後/, 12, 17], [/下班/, 17, 20], [/傍晚/, 16, 19], [/晚上|晚間|今晚|明晚/, 18, 23]];
/** 鐘點後面接著走、從哪、去哪，或就停在這裡，才是出發的時間；「三點要開會」「兩點的飛機」不是 */
const GO = /^(?:多|整|鐘|左右|的時候|之間|再|才|就|要|想|會|都?可以|都行|都好)*(?:$|[，。,！？!?]|從|由|自|去|回|往|開(?:車|去|回|往)|南下|北上|上(?:國道|路|高速)|離開|出發|出門|走)/;
const OFF = /^(?:多|左右)?(?:才|要|就)?下班/;
const PER = '(?:早上|上午|清晨|早晨|一早|明早|今早|中午|下午|午後|傍晚|晚上|晚間|今晚|明晚|半夜|凌晨|深夜)';
/** 鐘點前面六個字，看有沒有說早上、晚上。「最晚三點」「早點走，三點」的早和晚不算 */
const lead = (t, i) => t.slice(Math.max(0, i - 6), i).replace(/[最越再提][早晚](?=[也要在到是]*$)|[早晚](?:一?點|些)/g, '');
/** 這句話說的是幾點。過了半夜就是隔天：24＝隔天 0 點、25＝隔天 1 點（晚上十二點、今晚凌晨一點） */
function clock(t, i, raw, small) {
  let h = num(raw); if (!(h <= 24)) return -1;
  const pre = lead(t, i), deep = /(?:半夜|凌晨|深夜)的?$/.test(pre);
  if (deep) {
    if (h >= 9 && h < 12 && !/凌晨的?$/.test(pre)) return h + 12;   // 深夜十一點
    if (h === 12) h = 0;
    return h < 6 && (/晚(?:上|間)?的?(?:半夜|凌晨|深夜)的?$/.test(pre) || (!small && /今天?的?(?:半夜|凌晨|深夜)的?$/.test(pre))) ? h + 24 : h;
  }
  if (/(?<!傍)晚(?:上|間)?的?$/.test(pre)) return h === 12 || h === 0 ? 24 : h <= 4 ? h + 24 : h < 12 ? h + 12 : h;
  if (h === 0) return !small && /今[天日]的?$/.test(pre) ? 24 : 0;   // 今天零點說的是今晚
  if (/下午|午後|傍晚|晚/.test(pre)) { if (h < 12) h += 12; } else if (/中午/.test(pre)) { if (h < 6) h += 12; } else if (!/早|上午|晨/.test(pre) && h >= 1 && h <= 5) h += 12;
  return h;
}
/** 要到的鐘點比出發還早：沒說早晚的先當成晚上（六點下班，八點前要到），不然就是隔天（晚上十點出發，早上六點前要到） */
const untangle = (n, bare) => { const go = n.want >= 0 ? n.want : n.after, x = n.arriveBy; if (x >= 0 && x < go) n.arriveBy = bare && x < 12 && x + 12 > go ? x + 12 : (bare ? x % 12 : x) + 24; };
/** 回傳：日子要跟著移幾天（過了半夜 +1、前一晚出發 -1、0＝不用移但是半夜的事），null＝平常的時間 */
/** heard：句子裡每個鐘點 [幾點, 沒說早晚, 後面還有幾分]；said：哪幾格是明講的出發、要到的鐘點 */
function parseHours(t, n, small, { heard, said }) {
  const bare = (i, raw) => num(raw) > 0 && num(raw) < 13 && !/[早晨午晚夜]/.test(lead(t, i));
  for (const m of t.matchAll(new RegExp(H, 'g'))) { const h = clock(t, m.index, m[1], small), b = bare(m.index, m[1]), off = b && h < 12 && OFF.test(t.slice(m.index + m[0].length)); if (h >= 0) heard.push([off ? h + 12 : h, b && !off, +/[半分刻]$|:(?!00)\d\d$/.test(m[0])]); }
  const tell = (m, ...F) => { const e = m.index + m[0].length; if (GO.test(t.slice(e)) || mentions(t).some((x) => x.i === e)) for (const f of F) said[f] = true; };
  const ARR = '[^，。,！？]{0,4}?(?:以前|之前|前)[^，。,！？]{0,8}?(?:到|抵達|進|趕)';
  let used = [], night = '';   // night：「凌晨一點前要到」的凌晨前面那個字
  const each = (re, f) => { for (const m of t.matchAll(re)) { if (used.some(([a, b]) => m.index < b && m.index + m[0].length > a)) continue; const i = m.index + (m[0].startsWith(m[1]) ? 0 : m[0].lastIndexOf(m[1])); f(clock(t, i, m[1], small), i, m); used.push([m.index, m.index + m[0].length]); } };
  let loose = false; const by = (h, i, x) => { n.arriveBy = h; said.arriveBy = h >= 0; loose = bare(i, x[1]); const m = t.slice(0, i).match(/(^|.)(?:半夜|凌晨|深夜)的?$/); night = h > 5 ? '' : m ? m[1] || '，' : h === 0 ? t[i - 1] || '，' : ''; };
  each(new RegExp(H + ARR, 'g'), by);
  each(new RegExp(`(?:到|抵達|趕在)[^，。,！？\\d]{0,8}?${H}(?:以前|之前|前)`, 'g'), by);
  // 一段時間：「兩三點」「十一二點」「兩點到四點」「3-4點」。第二個數字沒說早晚，就跟第一個一樣
  const span = (m, a, b, own) => { if (used.some(([x, y]) => m.index < y && m.index + m[0].length > x)) return; const lo = clock(t, m.index, a, small); let hi = own ? clock(t, m.index + m[0].lastIndexOf(b), b, small) : clock(t, m.index, b, small);
    if (lo < 0 || hi < 0) return; if (hi < lo) hi += 12; n.after = lo; n.before = lo < 24 ? Math.min(23, hi < lo ? 23 : hi) : hi; tell(m, 'after', 'before'); used.push([m.index, m.index + m[0].length]); };
  const MORE = '(?!半?(?:左右)?(?:以後|之後|後|過後|以前|之前|前))';
  for (const m of t.matchAll(new RegExp(`${DAY}(?<![月/])${N}(?:(?:點|時|:[0-5]\\d)半?)?(?:到|至|~|～|-|－|、)(${PER})?${N}(?:點|時|:[0-5]\\d)${MORE}`, 'g'))) span(m, m[1], m[3], m[2]);
  for (const m of t.matchAll(new RegExp(`${DAY}(?<!十)(十?)([一二兩三四五六七八九])、?([二兩三四五六七八九十])點${MORE}`, 'g'))) if (CN[m[3]] === CN[m[2]] + 1) span(m, m[1] + m[2], m[1] + m[3].replace('兩', '二'));
  each(new RegExp(`${H}(?:以後|之後|後|過後)`, 'g'), (h, i, m) => { n.after = h; if (h >= 0) tell(m, 'after'); if (h >= 24) n.before = 29; });
  each(new RegExp(`${H}(?:以前|之前|前)`, 'g'), (h, i, m) => { n.before = Math.min(23, Math.max(0, h - 1)); if (h >= 0) tell(m, 'before'); });
  each(new RegExp(`${H}(?:多|左右)?(?:才|要|就)?下班`, 'g'), (h, i) => { n.want = h > 3 && h < 12 && !/早|上午|晨|夜/.test(lead(t, i)) ? h + 12 : h; said.want = h >= 0; said.off = true; });   // 六點下班是晚上六點
  each(new RegExp(`${H}(?:左右)?(?:要|就)?(?:出發|出門|上路|開車|走|離開)`, 'g'), (h) => { n.want = h; said.want = h >= 0; });
  if (n.arriveBy < 0 && /(中午|正午)[^，。]{0,3}前[^，。]{0,6}到/.test(t)) n.arriveBy = 12;
  if (n.arriveBy < 0 && /(年夜飯|晚餐|吃晚飯)[^，。]{0,3}前/.test(t)) n.arriveBy = 18;
  if (n.want < 0 && n.after < 0) each(new RegExp(H, 'g'), (h, i, m) => { const was = said.want; said.want = false; tell(m, 'want'); if (n.arriveBy < 0 || said.want) n.want = h; else said.want = was; });
  const rest = t.replace(new RegExp(`${PER}?(?:[\\d一二兩三四五六七八九十]{1,3}(?:點?(?:到|至|~|～|-|－)|、)?)?${H}`, 'g'), '').replace(/(中午|正午|年夜飯|晚餐)[^，。]{0,3}前/g, '');
  const P = PART.filter(([re]) => re.test(rest));
  if (/不(?:想|要|喜歡)[^，。]{0,3}(?:半夜|熬夜|太早|摸黑)|白天/.test(t)) { if (n.after < 0) n.after = 6; if (n.before < 0) n.before = 21; } else if (P.length && n.want < 0 && n.after < 0 && n.before < 0) {
    n.after = Math.min(...P.map((p) => p[1]));
    if (!/(以後|之後|再走|再出發)/.test(rest)) n.before = Math.max(...P.map((p) => p[2]));
    if (n.after === 0 && n.before === 5 && (/晚(?:上|間)?的?(?:半夜|凌晨|深夜)/.test(rest) || (!small && /今天?的?(?:半夜|凌晨|深夜)/.test(rest)))) { n.after = 24; n.before = 29; }
  }
  // 出發已經過了半夜：日子往後一天，鐘點換回 0–23
  if (n.want >= 24 || n.after >= 24) { if (n.want >= 24) n.want -= 24; if (n.after >= 24) { n.after -= 24; n.before -= 24; } if (n.arriveBy >= 24) n.arriveBy -= 24; return 1; }
  // 凌晨幾點前要到：前一晚就出發了。「初四凌晨一點前」是初三走，「初四回台北，凌晨一點前」是初四走
  const go = n.want >= 0 ? n.want : n.after;
  if (!night || (go >= 0 && n.arriveBy > go) || (small && !n.dates.length)) { if (said.arriveBy) untangle(n, loose); return null; }
  n.arriveBy += 24; return /[天日號夕假末節\d一二三四五六]/.test(night) ? -1 : 0;
}

// ---------- 從哪、去哪 ----------
function parsePlaces(t, n) {
  const m = mentions(t); if (!m.length) return;
  const pre = (x, k = 3) => t.slice(Math.max(0, x.i - k), x.i), post = (x, k = 3) => t.slice(x.end, x.end + k);
  const to = (x) => (/(回|到|去|往|前往|抵達|飛奔)$/.test(pre(x)) ? 3 : /(家|老家|娘家|婆家|爸媽)(在|住)?$/.test(pre(x)) ? 2 : /^(玩|旅行|旅遊|看|吃|找)/.test(post(x)) ? 2 : 0);
  const fr = (x) => (/(從|由|自|在|住|人在)$/.test(pre(x, 2)) && !to(x) ? 3 : /^(出發|上班|開車|下班|開到|到|回|去|往|→|-)/.test(post(x)) ? 2 : 0);
  let b = m.filter((x) => to(x) > fr(x)).sort((p, q) => to(q) - to(p) || q.i - p.i)[0];
  let a = m.filter((x) => x !== b && x.p !== b?.p).sort((p, q) => fr(q) - fr(p) || p.i - q.i)[0];
  if (!b) { if (a && m.length > 1) b = m.find((x) => x.p !== a.p && x.i > a.i) || m.find((x) => x.p !== a.p); else if (a && fr(a) < 2) { b = a; a = null; } }
  if (a) n.from = a.p.name;
  if (b) n.to = b.p.name;
  if (!n.from && n.to && n.to !== '台北' && /南下/.test(t)) n.from = '台北';
  if (!n.to && n.from && n.from !== '台北' && /北上/.test(t)) n.to = '台北';
}
/** 兩個地方的交流道隔幾公里；不在同一條國道上就當很遠 */
const apart = (a, b) => Math.min(Infinity, ...Object.keys(a.on).filter((r) => b.on[r]).map((r) => Math.abs(icKm(r, a.on[r]) - icKm(r, b.on[r]))));
/** AI 說的地方句子裡沒有，旁邊卻有一個明講了、還沒用到的地名：用明講的。說九份就是九份，不是基隆 */
function exact(from, to, t) {
  const M = [...new Set(mentions(t).map((x) => x.p))], fix = (p, other) => (!p || M.includes(p) ? p : M.filter((q) => q !== other && apart(p, q) < 15).sort((a, b) => apart(p, a) - apart(p, b))[0] || p);
  const a = fix(from, to); return [a, fix(to, a)];
}
/** min：現在是今天的第幾分鐘。「現在」「等一下」「今天 10 點」是幾點，都要看現在幾點才知道 */
export function parseLocal(text, now = today(), min = nowMin()) { const { t, n } = listen(text, now, min); return nextWeek(t, n, now, min); }
/** 今天就是週五，說「週五六點」而六點已經過了：說的是下週五。講了「今天」「這週五」的不算 */
function nextWeek(t, n, now, min) {
  if (n.dates.length !== 1 || n.dates[0] !== now || /今[天日早晚]|現在|馬上|立刻|等一?下|待會/.test(t) || !CAL[addDays(now, 7)]) return n;
  if (![...t.matchAll(/(?<![這本下]個?)(?:週|周|星期|禮拜)([一二三四五六日天])(?!點|時)/g)].some((m) => WD[m[1]] === CAL[now].wd)) return n;
  const C = { date: now, min }, left = Array.from({ length: 24 }, (_, h) => h).some((h) => (n.want >= 0 ? h === n.want : inWindow(n, h)) && !gone(now, h, C, h === n.want ? 30 : 0) && (n.arriveBy < 0 || h < n.arriveBy));
  if (!left) n.dates = [addDays(now, 7)];
  return n;
}
/** 全形數字換半形；「12/25 8點」先補成「12/25日8點」，不然空格拿掉會黏成 12/258 */
const tidy = (s) => s.replace(/[０-９]/g, (c) => String.fromCharCode(c.charCodeAt(0) - 0xfee0)).replace(/：/g, ':').replace(/／/g, '/').replace(/(\d{1,2}[/月]\s?\d{1,2})\s+(?=[\d一二兩三四五六七八九十])/g, '$1日').replace(/(\d)\s+(?=\d)/g, '$1，');
const move = (D, k) => D.map((d) => addDays(d, k)).filter((d) => CAL[d]);
/** n：聽到的需求；shift：半夜的事，日子移了幾天（null＝不是）；soon：說的是現在、等一下 */
function listen(text, now, min) {
  const t = norm(tidy(text)), n = emptyNeed(), small = min < 300, ear = { heard: [], said: {} };
  n.dates = parseDates(t, now); let shift = parseHours(t, n, small, ear);
  if (shift > 0) n.dates = move(n.dates, 1);
  if (shift < 0) { const D = move(n.dates, -1).filter((d) => d >= now); if (D.length) n.dates = D; else if (small) { n.arriveBy -= 24; shift = null; } }   // 前一晚已經過了：說的是今晚；現在就是凌晨，說的是等一下
  const soon = shift === null && nearNow(t, n, now, min); parsePlaces(t, n);
  return { t, n, shift, soon, ...ear };
}
/** 「現在」走就是最接近的鐘點，「等一下」是接下來兩、三個鐘點；晚上說「今天 10 點」是晚上 10 點 */
function nearNow(t, n, now, min) {
  const soon = /等一下|等下|待會/.test(t);
  if (!n.dates.length && (soon || /現在|馬上|立刻/.test(t)) && !HOLS.some(([, re]) => re.test(t))) {
    n.dates = [now]; if (n.want >= 0 || n.after >= 0 || n.before >= 0) return true;
    if (soon) { n.after = Math.ceil(min / 60); n.before = n.after + 2; if (n.after < 24) n.before = Math.min(23, n.before); } else n.want = Math.round(min / 60);
    if (Math.max(n.want, n.after) >= 24) { const d = addDays(now, 1); if (CAL[d]) n.dates = [d]; for (const f of ['want', 'after', 'before']) if (n[f] >= 24) n[f] -= 24; }
    return true;
  }
  if (n.dates.length !== 1 || n.dates[0] !== now || /早|上午|晨|半夜|深夜/.test(t)) return false;
  let hit = false; for (const f of ['want', 'arriveBy']) if (n[f] >= 1 && n[f] < 12 && n[f] * 60 + 30 < min && (n[f] + 12) * 60 + 30 >= min) { n[f] += 12; hit = true; }
  return hit;
}

/** 「不要六點走」「避開七點到九點」：這些鐘點不是要出發的時間 */
const NOT = new RegExp(`(?:(?:不要|不想|不能|不會|別|除了)[^，。,]{0,6}?|(?<![離分])開)${PER}?的?${H}`);
/** Claude 有時會漏掉明講的鐘點（「六點下班」只回下班的時段）。它給的鐘點在句子裡都找不到，才照這裡聽到的補；找得到就聽它的 */
function recall(n, k, heard, said) {
  const told = (v, d = 0) => v >= 0 && heard.some(([h, bare, more]) => [0, d, more].some((x) => (bare ? (v - h - x) % 12 === 0 : v === h + x)));   // 沒說早晚的，早上晚上都算；六點半說成 6 或 7 都算
  if (said.arriveBy && !told(n.arriveBy)) { for (const f of ['after', 'before', 'arriveBy', 'want']) n[f] = k[f]; return; }
  if (told(n.want) || (!said.arriveBy && told(n.arriveBy)) || !(said.want || said.after || said.before)) return;
  const a = told(n.after), b = told(n.before, -1), whole = [...PART.map((p) => p.slice(1)), [6, 21]].some(([x, y]) => n.after === x && n.before === y);   // whole：只回了整個早上、整個下班時段
  if (said.off ? a && b : !whole && (a || b) && (a || n.after < 0 || !said.want) && (b || n.before < 0 || !said.want)) return;
  const was = { ...n }; for (const f of ['after', 'before', 'want']) n[f] = said[f] ? k[f] : -1;
  // 沒說早晚的鐘點，看 Claude 說的是哪個時段：「下班後先吃飯，八點走」是晚上八點
  const alt = (n.want + 12) % 24; if (n.want >= 0 && !said.off && was.after >= 0 && was.before >= 0 && !inWindow(was, n.want) && inWindow(was, alt) && heard.some(([h, bare]) => h === n.want && bare)) n.want = alt;
}
/** AI 回來的 JSON → need；不認得的地名、日期、鐘點一律丟掉，缺的用關鍵字比對補 */
export function needFromAI(j, text, now = today(), min = nowMin()) {
  const { t, n: k, shift, soon, heard, said } = listen(text, now, min), n = emptyNeed(), h = (v, top = 23) => (Number.isInteger(v) && v >= 0 && v <= 24 ? Math.min(v, top) : -1);
  const [a, b] = exact(lookup(j?.from), lookup(j?.to), t); n.from = a?.name || k.from; n.to = b?.name || k.to;
  if (n.from === n.to) { n.from = k.from; n.to = k.to; }
  const D = [...new Set((Array.isArray(j?.dates) ? j.dates : []).filter((d) => CAL[d] && d >= now))].sort().slice(0, 14);
  n.dates = D.length ? D : k.dates;
  n.after = h(j?.depart_after); n.before = h(j?.depart_before); n.arriveBy = h(j?.arrive_by, 24); n.want = h(j?.want_hour);
  if (n.want >= 0 && n.after === n.want && n.before === n.want) n.after = n.before = -1;
  // 過了半夜算隔天、「現在」是幾點，這裡的規則說了算。日子和 AI 聽到的差超過一天，就是這裡沒聽懂日子，日子聽 AI 的
  const near = !D.length || k.dates.some((x) => D.some((y) => Math.abs(DATES.indexOf(x) - DATES.indexOf(y)) < 2));
  if (shift !== null || (soon && near)) { for (const f of ['after', 'before', 'arriveBy', 'want']) n[f] = k[f]; n.dates = near ? k.dates : move(D, shift); }
  else if (!soon) { if (!NOT.test(t)) recall(n, k, heard, said); untangle(n, !heard.some(([x, bare]) => x === n.arriveBy && !bare)); }
  return nextWeek(t, n, now, min);
}

// ---------- 挑時間 ----------
export const inWindow = (n, h) => { const a = n.after < 0 ? 0 : n.after, b = n.before < 0 ? 23 : n.before; return a <= b ? h >= a && h <= b : h >= a || h <= b; };
/** 一天：每條候選路線的 24 個出發時刻，加上「這個時刻走哪條最快」 */
export async function dayPlan(routes, date, get) {
  const P = await loadPack(CAL[date].pack, get), T = routes.map((r) => dayTable(P, r.path));
  const frees = T.map(freeTime);                        // 每條路自己不塞的時候要多久；繞遠路不算塞
  return { date, P, tables: T, frees, free: Math.min(...frees), best: T[0].map((_, h) => { let r = 0; T.forEach((x, i) => { if (x[h].tt < T[r][h].tt) r = i; }); return { ...T[r][h], r }; }) };
}
export function choose(plans, n, now = clockNow()) {
  const every = plans.flatMap((p) => p.best.map((x) => ({ ...x, date: p.date, free: p.frees[x.r] })));
  // 已經過去的時刻不拿來建議；你自己說的鐘點，晚半小時內還算數
  const mine = n.want >= 0 ? every.filter((x) => x.h === n.want && !gone(x.date, x.h, now, 30)) : [], all = every.filter((x) => mine.includes(x) || !gone(x.date, x.h, now));
  if (!all.length) return { over: true };
  const passed = !all.some((x) => inWindow(n, x.h)), missed = n.want >= 0 && !mine.length ? 'want' : passed ? 'when' : '';   // 你說的鐘點、時段已經過了
  const ok = all.filter((x) => (passed || inWindow(n, x.h)) && (n.arriveBy < 0 || x.h * 60 + x.slow <= n.arriveBy * 60));   // 要趕時間：用過去偏慢的那幾趟算，寬一點
  const fast = (a, b) => Math.round(a.tt) - Math.round(b.tt) || a.date.localeCompare(b.date) || Math.abs(a.h - 9) - Math.abs(b.h - 9);
  if (!ok.length) { const best = all.filter((x) => x.date === all[0].date).sort((a, b) => a.h * 60 + a.tt - b.h * 60 - b.tt)[0]; return { tight: true, best, go: best }; }
  const free = passed || (n.after < 0 && n.before < 0), day = ok.filter((x) => x.h >= 6 && x.h <= 21);
  const best = (free && day.length ? day : ok).slice().sort(fast)[0], same = ok.filter((x) => x.date === best.date);
  // 說了幾點走，就照那個時間回答（半夜也一樣）；只有會趕不上要到的時間才換
  const said = mine.sort(fast), rest = all.filter((x) => x.date === best.date), fits = said.filter((x) => n.arriveBy < 0 || x.h * 60 + x.slow <= n.arriveBy * 60);
  return { best, missed, left: rest.length < 24 ? rest.length : 0, cut: every.some((x) => x.date === best.date && inWindow(n, x.h) && gone(x.date, x.h, now)), go: fits[0] || best, late: said.length > 0 && !fits.length, night: free ? ok.filter((x) => x.h < 6 || x.h > 21).sort(fast).find((x) => x.tt < best.tt - 4) || null : null,
    latest: n.arriveBy >= 0 ? same.sort((a, b) => b.h - a.h)[0] : null,
    want: fits[0] || said[0] || null,
    slow: rest.sort((a, b) => b.tt - a.tt)[0], worst: every.filter((x) => x.date === best.date).sort((a, b) => b.tt - a.tt)[0] };   // left：今天還剩幾個鐘點能走（0＝整天都還在）；slow 只看剩下的，worst 看整天
}
export { byName };
