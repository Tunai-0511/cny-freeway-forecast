// 首頁的對話框：打的那句話是唯一的真相，下面三格只是「聽到了什麼」。點格子選的字也是寫回那句話裡。
import { parseLocal, today } from './talk.js';
import { ALL, mentions, norm } from './places.js';
import { dayWord, hourWord, wday, cny } from './words.js';

export const TOWN = ['台北', '板橋', '桃園', '新竹', '台中', '彰化', '嘉義', '台南', '高雄', '屏東', '宜蘭', '墾丁', '日月潭', '阿里山'];
const PART = /下班|清晨|一早|早上|上午|中午|下午|傍晚|晚上|半夜|深夜|凌晨|白天/;
/** 格子裡的「什麼時候」：日子＋你說的時段或幾點前要到 */
export function whenText(n, v = '') {
  const D = n.dates, w = (x) => (/天$/.test(dayWord(x)) && !cny(x) ? wday(x) : dayWord(x)), d = D.length > 1 ? `${w(D[0])}${D.length > 2 ? '到' : '、'}${w(D[D.length - 1])}` : D.length ? dayWord(D[0]) : '', part = v.match(PART)?.[0] || '';
  const t = n.arriveBy >= 0 ? `${hourWord(n.arriveBy % 24)}前到` : n.want >= 0 ? hourWord(n.want % 24) : n.after >= 0 || n.before >= 0 ? part || (n.after >= 0 ? `${hourWord(n.after % 24)}後` : `${hourWord((n.before + 1) % 24)}前`) : '';
  return d && t ? `${d}${/[\d點]/.test(t) || D.length > 1 ? '，' : ''}${t}` : d || t;
}
const EN = /\bfrom\s+([a-z][a-z' -]*?)\s+to\s+([a-z][a-z' -]*?)(?=\s+(?:this|next|on|at|by|before|after|tomorrow|today|tonight|in|and|for)\b|\s*[,.!?]|\s*$)/i;
/** 英文地名這裡認不得（Claude 才認得），先把原來的字放進格子 */
const DAY = /\b(?:(?:this|next|on)\s+)?(?:(?:mon|tues|wednes|thurs|fri|satur|sun)day|weekend)\b|\b(?:today|tonight|tomorrow)\b/i;
export const english = (v) => { const m = v.match(EN); return m ? { when: v.match(DAY)?.[0] || '', from: m[1], to: m[2] } : {}; };
/** 像不像一整句：提到地方，或說了從、去 */
export const whole = (v) => /[從去到回往]|\b(?:from|to)\s+[a-z]/i.test(v) || mentions(norm(v)).length > 0;

const GO = /[去回到往]$/;
/** 把選的字寫回句子裡。k：when、from、to；has：現在聽到的 */
export function write(v, k, w, has, now = today()) {
  const t = norm(v), M = mentions(t), of = (n) => M.find((m) => m.p.name === n), a = of(has.from), b = M.filter((m) => m.p.name === has.to).pop(), cut = (i, j, x) => t.slice(0, i) + x + t.slice(j); let s;
  const lead = (m) => (/[從去回到往]$/.test(t.slice(0, m.i)) ? m.i - 1 : m.i);
  if (k === 'when') {
    const i = Math.min(t.length, ...M.map(lead)), head = t.slice(0, i), old = parseLocal(head, now); s = (old.dates.length || PART.test(head) ? '' : head) + w + t.slice(i); if (!old.dates.length && head && !PART.test(head)) s = w + t;
  } else if (k === 'from') s = a ? cut(a.i, a.end, w) : /從$/.test(t) ? t + w : b ? cut(lead(b), b.i, `從${w}${t.slice(lead(b), b.i) || '去'}`) : `${t}從${w}`;
  else s = b ? cut(b.i, b.end, w) : GO.test(t) ? t + w : a ? cut(a.end, a.end + (GO.test(t.slice(0, a.end + 1)) ? 1 : 0), `${GO.test(t.slice(0, a.end + 1)) ? t[a.end] : '去'}${w}`) : `${t}去${w}`;
  // 寫完再聽一次，聽到的要和選的一樣；不一樣（英文、句子太怪）就重寫一句最簡單的
  const n = parseLocal(s, now), place = (x) => mentions(norm(x || ''))[0]?.p.name || '', want = { from: k === 'from' ? place(w) : has.from, to: k === 'to' ? place(w) : has.to };
  if (n.from === want.from && n.to === want.to && (k !== 'when' || n.dates.join() === parseLocal(w, now).dates.join())) return s;
  const when = k === 'when' ? w : has.dates.length ? whenText({ ...has, after: -1, before: -1 }).replace(/ /g, '') : '';
  return `${when}${want.from ? `從${want.from}` : ''}${want.to ? `去${want.to}` : ''}`;
}

/** 名字開頭相符的排前面；別名（新莊）也找得到，寫清楚會算到哪裡（五股） */
export function find(v) {
  const hit = []; for (const p of ALL) { const w = p.words.find((x) => x.startsWith(v)) || p.words.find((x) => x.includes(v)); if (w) hit.push([w === p.words[0] ? w : `${w}（${p.name}）`, (w.startsWith(v) ? 0 : 2) + (w === p.words[0] ? 0 : 1) - (TOWN.includes(w) ? .5 : 0)]); }
  return hit.sort((a, b) => a[1] - b[1]).map((x) => x[0]);
}
/** 地名打到一半：「從新」→ 新竹、新店… 回傳 { part, list }，沒有就是 null */
export function guess(v) {
  const m = v.match(/[從去回到往]([^從去回到往，。、,.\s]{1,5})$/), part = m && norm(m[1]); if (!part || ALL.some((p) => p.words.includes(part))) return null;
  const list = find(part).filter((x) => x.startsWith(part)).slice(0, 10); return list.length ? { part: m[1], list } : null;
}
/** 說了地方可是查不到：把那個詞說出來 */
export function lost(v, k) {
  const w = norm(v).match(k === 'from' ? /[從由自]([^從去回到往，。,]{1,6})(?=[去回到往])/ : /[去回到往]([^從去回到往，。,]{1,6})(?=$|[，。,])/)?.[1]; return w && !/[家裡]|這|那/.test(w) && !mentions(w).length ? w : '';
}
