// 新版網站（web-next）用：把一句話拆成「從哪、去哪、哪幾天、幾點」。和 ai.js 同一個原則：
// AI 只能照 SCHEMA 填欄位、不寫文字也不估時間；地名只能從 places.js 的清單挑，網頁端還會再丟掉不認得的值。
import Anthropic from '@anthropic-ai/sdk';
import NET from '../web-next/data/net.js';
import { ALL } from '../web-next/places.js';
import { MODEL } from './ai.js';

const NAMES = ALL.map((p) => p.name);
const DATES = new Set(NET.cal.map((c) => c[0]));
const WD = '日一二三四五六日';
// 連假一覽：[名稱, 第一天, 最後一天]
const HOLS = [];
for (const [d, , , hol, rs, re] of NET.cal) { if (hol && rs === 0) HOLS.push([hol, d, d]); else if (hol && rs > 0 && re <= 0) HOLS[HOLS.length - 1][2] = d; }
const cny = NET.cal.filter((c) => c[6] != null && c[4] >= 0 && c[5] <= 0).map((c) => `${c[6] === -2 ? '小年夜' : c[6] === -1 ? '除夕' : `初${c[6] + 1}`}=${c[0]}`);

export const SCHEMA = {
  type: 'object',
  properties: {
    from: { type: 'string' }, to: { type: 'string' }, dates: { type: 'array', items: { type: 'string' } },
    depart_after: { type: 'integer' }, depart_before: { type: 'integer' }, arrive_by: { type: 'integer' }, want_hour: { type: 'integer' },
  },
  required: ['from', 'to', 'dates', 'depart_after', 'depart_before', 'arrive_by', 'want_hour'],
  additionalProperties: false,
};

export const PROMPT = `You read one message (Traditional Chinese, sometimes English) from someone planning a drive on Taiwan's freeways and fill in the JSON fields. Extract only what the message says. Never estimate travel times. The first line of the user turn gives today's date.

from / to: copy one name exactly from this list, the one closest to the place they mean (a landmark, district, school or shop maps to the nearest listed place). Empty string if they did not say.
${NAMES.join('、')}
- 回X, 去X, 到X, 往X, 老家在X: X is "to". 從X, 人在X, 住X, X出發: X is "from". Do not guess a missing end.
- Not about a drive: from = to = "", dates = [].

dates: the days they might leave, as YYYY-MM-DD, today or later, at most 14. Ranges are inclusive. No day mentioned = [].
- 這週X = that weekday in the current week (Monday to Sunday), next week if it has already passed. 下週X = that weekday next week. 週末 = Saturday and Sunday.
- A month and day with no year = the next time it comes.
- Holidays (first to last day): ${HOLS.map(([n, a, b]) => `${n} ${a}~${b}`).join('; ')}. A holiday with no day named = every day of it. 收假 / 最後一天 = its last day.
- Lunar New Year 2027: ${cny.join(', ')}

Hours are 0-23. Leave all four at -1 unless the message mentions a time or part of the day.
- depart_after / depart_before: the window they will leave in. 早上 5-11, 中午 11-13, 下午 12-17, 下班 17-20, 傍晚 16-19, 晚上 18-23, 凌晨 0-5. "不想半夜開車" = 6-21.
- X以後 / 之後 / 再走 sets only depart_after.
- arrive_by: the hour they must arrive by ("晚上十點前要到" = 22, 中午前到 = 12, 晚餐前 = 18). The part of day in it is not a departure window.
- want_hour: a specific departure hour they already have in mind ("兩點出發" = 14).
- A bare 1-5點 with no 凌晨 / 早上 means afternoon.`;

export function clean(j) {
  const h = (v) => (Number.isInteger(v) && v >= -1 && v <= 24 ? v : -1), name = (v) => (NAMES.includes(v) ? v : '');
  return { from: name(j?.from), to: name(j?.to), dates: [...new Set((Array.isArray(j?.dates) ? j.dates : []).filter((d) => DATES.has(d)))].slice(0, 14),
    depart_after: h(j?.depart_after), depart_before: h(j?.depart_before), arrive_by: h(j?.arrive_by), want_hour: h(j?.want_hour) };
}
/** 台灣現在的日期；今天會變，所以放在使用者那一段，前面的說明才能一直用快取 */
export const todayLine = (now = Date.now()) => { const d = new Date(now + 8 * 3600e3); return `Today: ${d.toISOString().slice(0, 10)} (週${WD[d.getUTCDay()]})`; };

export async function parseAnyTrip(apiKey, text) {
  const client = new Anthropic({ apiKey, timeout: 8_000, maxRetries: 0 });
  const res = await client.messages.create({
    model: MODEL, max_tokens: 1024,
    system: [{ type: 'text', text: PROMPT, cache_control: { type: 'ephemeral' } }],
    messages: [{ role: 'user', content: `${todayLine()}\nMessage: ${text}` }],
    output_config: { effort: 'low', format: { type: 'json_schema', schema: SCHEMA } },
  });
  if (res.stop_reason !== 'end_turn') return { need: null, usage: res.usage, stop: res.stop_reason };
  const block = res.content.find((b) => b.type === 'text');
  return { need: block ? clean(JSON.parse(block.text)) : null, usage: res.usage };
}
