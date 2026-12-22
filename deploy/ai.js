// 用 Claude Haiku 5.5 把一句話拆成行程需求（路線、日子、出發時段、幾點前要到）。
// AI 只做這件事，而且只能照 SCHEMA 填固定欄位、不寫任何文字；時間由網頁用預測表查（web/plan.js）。
// 就算有人在句子裡塞指令，回來的也只會是合格的欄位，網頁端還會再丟掉不認得的值。
import Anthropic from '@anthropic-ai/sdk';

// 日子和路線要跟 web/data.js 一致；不一致的值會在網頁端被丟掉（plan.js 的 needFromAI）。

export const ROUTES = ['N1_TPE_TXG', 'N1_TPE_KHH', 'N3_TPE_TXG', 'N5_TPE_ILA', 'N1_TXG_TPE', 'N1_KHH_TPE', 'N3_TXG_TPE', 'N5_ILA_TPE'];
export const DAYS = [
  ['2027-02-01', '除夕前4天', '一'], ['2027-02-02', '除夕前3天', '二'], ['2027-02-03', '除夕前2天', '三'],
  ['2027-02-04', '小年夜', '四'], ['2027-02-05', '除夕', '五'], ['2027-02-06', '初一', '六'], ['2027-02-07', '初二', '日'],
  ['2027-02-08', '初三', '一'], ['2027-02-09', '初四', '二'], ['2027-02-10', '初五', '三'], ['2027-02-11', '初六', '四'],
  ['2027-02-12', '初七', '五'], ['2027-02-13', '初八', '六'],
];

export const SCHEMA = {
  type: 'object',
  properties: {
    routes: { type: 'array', items: { type: 'string', enum: ROUTES } },
    days: { type: 'array', items: { type: 'string', enum: DAYS.map((d) => d[0]) } },
    depart_after: { type: 'integer' },
    depart_before: { type: 'integer' },
    arrive_by: { type: 'integer' },
    want_hour: { type: 'integer' },
  },
  required: ['routes', 'days', 'depart_after', 'depart_before', 'arrive_by', 'want_hour'],
  additionalProperties: false,
};

export const SYSTEM = `You read one message (Traditional Chinese, sometimes English) from someone planning a drive in Taiwan during the 2027 Lunar New Year holiday, and fill in the JSON fields. Extract only what the message says. Never estimate travel times.

routes: which of our predicted routes fit (direction matters):
N1_TPE_KHH 國1 五股(台北) → 高雄
N1_KHH_TPE 國1 高雄 → 五股(台北)
N1_TPE_TXG 國1 五股(台北) → 台中
N1_TXG_TPE 國1 台中 → 五股(台北)
N3_TPE_TXG 國3 土城(台北) → 霧峰(台中)
N3_TXG_TPE 國3 霧峰(台中) → 土城(台北)
N5_TPE_ILA 國5 南港(台北) → 頭城(宜蘭)
N5_ILA_TPE 國5 羅東(宜蘭) → 南港(台北)
- 台北 side: 台北, 新北, 基隆, 板橋, 三重, 新莊, 林口, 汐止, 內湖, 南港. 宜蘭 side: 宜蘭, 頭城, 礁溪, 羅東, 蘇澳.
- To or from 台中 with no freeway named: give both N1 and N3. 五股/林口 means 國1; 土城/霧峰/大里/草屯/南投 means 國3.
- 回X, 去X, 到X, 往X, 回娘家在X, 老家在X: X is where they are going. 北上, 收假回來 = toward 台北. 南下 = away from 台北. If only one end is named, the other end is 台北.
- A place along a route but not at its end (桃園, 新竹, 苗栗, 彰化, 雲林, 嘉義, 台南): choose the route that passes it.
- Beyond the end of a route: 屏東 → the 高雄 route; 花蓮, 台東 → the 宜蘭 route.
- Not about a drive between these areas (a trip inside one city, weather, anything else): routes = [] and days = [].

days: dates they would leave on, from this list only:
${DAYS.map((d) => `${d[1]} = ${d[0]}（週${d[2]}）`).join('\n')}
- 除夕前 / 過年前 with no number = 2027-02-01 to 2027-02-04. 春節連假 = 2027-02-04 to 2027-02-10. 收假 = 2027-02-10.
- Ranges are inclusive ("初四到初六" = 3 dates). No date mentioned = [].

Hours are 0–23 on the 24-hour clock. Leave all four hour fields at -1 unless the message mentions a time or a part of the day; never add a window of your own.
- depart_after / depart_before: the window they are willing to leave in. 早上 5–11, 中午 11–13, 下午 12–17, 傍晚 16–19, 晚上 18–23, 凌晨 or 半夜 0–5. "不想半夜開車" = 6–21.
- 以後, 之後, 後, or 再走 / 再出發 right after a time or a part of the day means "not before then": set only depart_after (the start of that part of the day) and leave depart_before at -1 ("早上十點以後" = 10; "傍晚之後再出發" = 16).
- arrive_by: the hour they must arrive by, same day ("晚上十點前要到" = 22; 年夜飯前 with no time = 18; 中午前到 = 12). A part of the day that belongs to the arrival time is not a departure window: "下午五點前要到" sets arrive_by = 17 and leaves depart_after and depart_before at -1.
- want_hour: a specific departure hour they already have in mind ("兩點出發" = 14).
- A bare 1–4點 with no 凌晨/半夜 means afternoon (13–16).`;

// 範例故意跟測試句不同（測試句在 deploy/tools/ai-cases.mjs）
const EX = (o) => JSON.stringify({ routes: [], days: [], depart_after: -1, depart_before: -1, arrive_by: -1, want_hour: -1, ...o });
const EXAMPLES = [
  ['初六下午從板橋回台中', EX({ routes: ['N1_TPE_TXG', 'N3_TPE_TXG'], days: ['2027-02-11'], depart_after: 12, depart_before: 17 })],
  ['除夕前2天到小年夜之間要從頭城回台北，晚上九點前要到', EX({ routes: ['N5_ILA_TPE'], days: ['2027-02-03', '2027-02-04'], arrive_by: 21 })],
  ['爸媽住屏東，我初七回去，大概三點走', EX({ routes: ['N1_TPE_KHH'], days: ['2027-02-12'], want_hour: 15 })],
  ['台北市區哪裡停車方便', EX({})],
];
// 說明和範例都放在 system，整段固定不變，可以被快取
const PROMPT = `${SYSTEM}

Examples:
${EXAMPLES.map(([q, a]) => `${q}\n→ ${a}`).join('\n\n')}`;

export const MODEL = 'claude-haiku-5-5';

// 只留認得的值，其他丟掉
export function clean(j) {
  const hour = (v) => (Number.isInteger(v) && v >= -1 && v <= 24 ? v : -1);
  const dates = new Set(DAYS.map((d) => d[0]));
  return {
    routes: [...new Set((Array.isArray(j?.routes) ? j.routes : []).filter((r) => ROUTES.includes(r)))],
    days: [...new Set((Array.isArray(j?.days) ? j.days : []).filter((d) => dates.has(d)))],
    depart_after: hour(j?.depart_after),
    depart_before: hour(j?.depart_before),
    arrive_by: hour(j?.arrive_by),
    want_hour: hour(j?.want_hour),
  };
}

// 回傳 { need, usage }；Claude 拒答或沒寫完時 need 是 null，網頁會改用關鍵字比對
export async function parseTrip(apiKey, text) {
  const client = new Anthropic({ apiKey, timeout: 10_000, maxRetries: 1 });
  const res = await client.messages.create({
    model: MODEL,
    max_tokens: 1024,
    system: [{ type: 'text', text: PROMPT, cache_control: { type: 'ephemeral' } }],
    messages: [{ role: 'user', content: text }],
    output_config: { effort: 'low', format: { type: 'json_schema', schema: SCHEMA } },
  });
  if (res.stop_reason !== 'end_turn') return { need: null, usage: res.usage, stop: res.stop_reason };
  const block = res.content.find((b) => b.type === 'text');
  return { need: block ? clean(JSON.parse(block.text)) : null, usage: res.usage };
}
