// 數字和日子怎麼說成一句話。只管說法，時間都是 trip.js 算好的。
import { CAL, NET } from './trip.js';
import { today, addDays } from './talk.js';

export const NOW = today();
const W = '日一二三四五六日', CN = '一二三四五六七八九十', HN = { 行憲紀念日: '行憲' };
export const md = (d) => `${+d.slice(5, 7)}/${+d.slice(8)}`;
export const wday = (d) => `週${W[CAL[d].wd]}`;
export const icName = (n) => n.replace(/\(.*\)/, '').replace(/&.*/, '').replace('臺', '台');

const per = (h) => (h < 5 ? '凌晨' : h < 12 ? '早上' : h === 12 ? '中午' : h < 18 ? '下午' : '晚上');
const h12 = (h) => (h % 12 || 12);
/** 6 → 早上 6 點 */
export const hourWord = (h) => `${per(h)} ${h12(h)} 點`;
/** 幾點幾分；和出發同一個時段就不再說一次早上、下午 */
export function clockWord(min, since = -1) {
  const m = Math.round(min), h = Math.floor(m / 60) % 24, r = m % 60, p = per(h);
  return `${since >= 0 && per(since) === p ? '' : `${p} `}${h12(h)} 點${r ? ` ${r} 分` : ''}`;
}
/** 88 → 1 小時 28 分 */
export function dur(min) { const m = Math.round(min), h = Math.floor(m / 60), r = m % 60; return h ? `${h} 小時${r ? ` ${r} 分` : ''}` : `${r} 分鐘`; }
/** 差幾分鐘：畫面上兩個時間相減，不是拿沒四捨五入的去減（會差一分） */
export const apart = (a, b) => Math.round(a) - Math.round(b);
/** 地圖上跟著車跑的時刻 */
export const tick = (min) => { const m = Math.round(min); return `${Math.floor(m / 60) % 24}:${String(m % 60).padStart(2, '0')}`; };

/** 這一天是什麼日子 */
export function dayName(d) {
  const c = CAL[d];
  if (!c.hol) return c.note && c.off ? c.note : wday(d);
  if (cny(d)) return c.cny === -2 ? '小年夜' : c.cny === -1 ? '除夕' : `初${CN[c.cny]}`;
  const n = HN[c.hol] || c.hol;
  if (c.rs < 0) return `${n}連假前 ${-c.rs} 天`;
  if (c.re > 0) return `${n}連假後 ${c.re} 天`;
  return c.re === 0 ? `${n}連假最後一天` : `${n}連假第 ${c.rs + 1} 天`;
}
export const cny = (d) => { const c = CAL[d]; return c.hol === '春節' && c.cny != null && c.rs >= 0 && c.re <= 0; };
const NEAR = { [NOW]: '今天', [addDays(NOW, 1)]: '明天', [addDays(NOW, 2)]: '後天' };
/** 大句子裡的日子：今天、週五、初四，太遠的說幾月幾日 */
export const dayWord = (d) => NEAR[d] || (cny(d) ? dayName(d) : d < addDays(NOW, 7) ? wday(d) : `${+d.slice(5, 7)} 月 ${+d.slice(8)} 日`);
/** 大句子沒說到的部分：日期、週幾、什麼連假 */
export function dayRest(d) {
  const w = dayWord(d), n = dayName(d);
  return [[/月/.test(w) ? '' : md(d), w === wday(d) ? '' : wday(d)].filter(Boolean).join(' '), n === wday(d) || n === w ? '' : n].filter(Boolean).join('，');
}
/** 日曆格子裡的短說法 */
export const dayTag = (d) => (cny(d) ? dayName(d) : CAL[d].hol && CAL[d].rs >= 0 && CAL[d].re <= 0 ? '連假' : wday(d));
/** 算的是過去哪些日子 */
export const same = (d) => { const n = NET.packs[CAL[d].pack].length; return CAL[d].hol ? `過去 ${n} 次同樣的日子` : `最近 ${n} 個${CAL[d].off && CAL[d].note ? '放一天的節日' : wday(d)}`; };
/** 首頁畫的是哪一種日子 */
export const usual = (d) => (CAL[d].hol ? `以往${dayName(d)}的樣子` : CAL[d].off && CAL[d].note ? '以往放一天假的樣子' : `平常${wday(d)}的樣子`);
/** 國 1、國 3 → 國道 1 號轉 3 號 */
export const roadWord = (name) => { const [a, ...b] = name.split('、').map((x) => x.replace('國 ', '')); return `國道 ${a} 號${b.length ? `轉 ${b.map((x) => `${x} 號`).join('、')}` : ''}`; };
