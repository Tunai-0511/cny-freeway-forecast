// 一句話 → 需求 → 出發時間。
// AI（或下面的關鍵字比對）只負責把使用者的話拆成「需求」；時間全部從預測表 FC 查，不讓 AI 編數字。
//
// 需求（Need）：
//   routes   路線代碼，可以不只一條（例如到台中可以走國1或國3）
//   days     日子的索引（FC.days），空的代表沒說，整個連假都算
//   after    最早幾點出發（-1＝沒說）
//   before   最晚幾點出發（-1＝沒說）
//   arriveBy 當天幾點前要到（-1＝沒說），用八成範圍的上緣算，保守一點
//   want     使用者自己想幾點出發（-1＝沒說），拿來跟最好的時間比
//   note     地點不在路線端點時的提醒（placeNote 依關鍵字產生的固定句子，不是 AI 寫的）

// 每條路線的兩端屬於哪一區
export const ROUTE_ENDS = {
  N1_TPE_TXG: ['TPE', 'TXG'], N1_TPE_KHH: ['TPE', 'KHH'], N3_TPE_TXG: ['TPE', 'TXG'], N5_TPE_ILA: ['TPE', 'ILA'],
  N1_TXG_TPE: ['TXG', 'TPE'], N1_KHH_TPE: ['KHH', 'TPE'], N3_TXG_TPE: ['TXG', 'TPE'], N5_ILA_TPE: ['ILA', 'TPE'],
};

export const emptyNeed = () => ({ routes: [], days: [], after: -1, before: -1, arriveBy: -1, want: -1, note: '' });

// AI 回來的 JSON（日子是日期字串）→ Need；不認得的值一律丟掉
export function needFromAI(FC, j) {
  const n = emptyNeed();
  if (!j || typeof j !== 'object') return n;
  const okHour = (v) => (Number.isInteger(v) && v >= 0 && v <= 24 ? Math.min(v, 23) : -1);
  n.routes = [...new Set((j.routes || []).filter((r) => r in ROUTE_ENDS))];
  const idx = Object.fromEntries(FC.days.map((d, i) => [d.date, i]));
  n.days = [...new Set((j.days || []).map((s) => idx[s]).filter((i) => i !== undefined))].sort((a, b) => a - b);
  n.after = okHour(j.depart_after);
  n.before = okHour(j.depart_before);
  n.arriveBy = Number.isInteger(j.arrive_by) && j.arrive_by >= 1 && j.arrive_by <= 24 ? j.arrive_by : -1;
  n.want = okHour(j.want_hour);
  // 「三點出發」有時會被 AI 同時填成 15–15 的時段，這樣就沒得比了，只留 want
  if (n.want >= 0 && n.after === n.want && n.before === n.want) n.after = n.before = -1;
  return n;
}

// AI 沒填的地方用關鍵字比對補：AI 比較懂各種說法，關鍵字比對抓到的字（「下午」「五股」）不會漏。
// 路線取交集（例如 AI 給國1和國3，但句子裡寫了五股，就只留國1）；出發時段兩個欄位一起補。
export function mergeNeed(ai, kw) {
  const n = { ...ai };
  // 關鍵字比對抓到「回X」「去X」時方向很明確，跟 AI 衝突就聽關鍵字的
  if (!n.routes.length) n.routes = kw.routes;
  else if (kw.routes.length) {
    const both = n.routes.filter((r) => kw.routes.includes(r));
    n.routes = both.length ? both : kw.routes;
  }
  if (!n.days.length) n.days = kw.days;
  if (n.after < 0 && n.before < 0) { n.after = kw.after; n.before = kw.before; }
  if (n.arriveBy < 0) n.arriveBy = kw.arriveBy;
  if (n.want < 0) n.want = kw.want;
  n.note = kw.note;
  return n;
}

// ---------- 查表 ----------
const cellOf = (FC, code, d, h) => {
  const c = FC.corridors.find((x) => x.code === code);
  return { route: code, d, h, tt: c.tt[d][h], lo: c.lo[d][h], hi: c.hi[d][h], ff: c.ff };
};

function hoursOf(need) {
  const a = need.after >= 0 ? need.after : 0;
  const b = need.before >= 0 ? need.before : 23;
  const hs = [];
  for (let h = 0; h < 24; h++) if (a <= b ? h >= a && h <= b : h >= a || h <= b) hs.push(h);   // 22 點到 2 點這種跨半夜的也算
  return hs;
}

// 回傳 { ok, why, best, night, want, latest, byRoute, byDay }
//   best   符合需求、預估最短的那一格；沒指定時段時只在白天（6–21 時）裡挑，跟頁面上「白天最快」一致
//   night  沒指定時段、而且半夜出發更快時，另外給半夜最快的一格
//   want   使用者自己說的時間（同一條路、同一天）
//   latest 有「幾點前要到」時，最晚還來得及出發的那一格
//   byRoute／byDay 多條路、多天時各自最好的一格，給比較用
export function plan(FC, need) {
  const routes = need.routes.filter((r) => r in ROUTE_ENDS);
  if (!routes.length) return { ok: false, why: 'route' };
  const days = need.days.length ? need.days : FC.days.map((_, i) => i);
  const hours = hoursOf(need);
  const fits = (x) => need.arriveBy < 0 || x.h * 60 + x.hi <= need.arriveBy * 60;

  const all = [];
  for (const r of routes) for (const d of days) for (const h of hours) all.push(cellOf(FC, r, d, h));
  const ok = all.filter(fits);
  const by = (a, b) => a.tt - b.tt || a.d - b.d || a.h - b.h;
  if (!ok.length) {
    // 時間太趕：給最早出發的那一格，讓使用者知道要多早走
    const early = all.filter((x) => x.d === days[0]).sort((a, b) => a.h - b.h || a.tt - b.tt)[0];
    return { ok: false, why: 'tight', early };
  }
  const [D0, D1] = FC.day_hours;
  const isNight = (x) => x.h < D0 || x.h > D1;
  const fastest = ok.slice().sort(by)[0];
  const res = { ok: true, best: fastest, night: null, want: null, latest: null, byRoute: [], byDay: [] };
  if (need.after < 0 && need.before < 0 && isNight(fastest)) {
    const day = ok.filter((x) => !isNight(x)).sort(by)[0];
    if (day) { res.best = day; res.night = fastest; }
  }
  const best = res.best;
  const pool = need.after < 0 && need.before < 0 && res.night ? ok.filter((x) => !isNight(x)) : ok;
  if (need.want >= 0) res.want = cellOf(FC, best.route, best.d, need.want);
  if (need.arriveBy >= 0) res.latest = ok.filter((x) => x.route === best.route && x.d === best.d).sort((a, b) => b.h - a.h)[0];
  if (routes.length > 1) res.byRoute = routes.map((r) => pool.filter((x) => x.route === r).sort(by)[0]).filter(Boolean);
  if (days.length > 1 && days.length <= 7) res.byDay = days.map((d) => pool.filter((x) => x.d === d).sort(by)[0]).filter(Boolean);
  return res;
}

// ---------- 沒有 AI 時的備案：關鍵字比對 ----------
// AI 連不上（或今天的免費額度用完）時用這個，常見的說法都聽得懂；聽不懂的部分留給使用者自己點選。
const AREA = [
  ['TPE', /台北|臺北|新北|北部|五股|林口|板橋|三重|新莊|土城|南港|汐止|內湖|基隆|中和|永和/g],
  ['TXG', /台中|臺中|霧峰|大里|太平|南投|草屯|中部/g],
  ['KHH', /高雄|彰化|雲林|嘉義|台南|臺南|屏東|南部/g],   // 彰化以南走往高雄那條
  ['ILA', /宜蘭|頭城|羅東|礁溪|蘇澳|五結|冬山|花蓮|台東|臺東/g],
  ['MID', /桃園|新竹|苗栗/g],   // 台北和台中之間：跟台北配對時算台中那頭，跟南部配對時算台北那頭
];
const CN = { 零: 0, 一: 1, 二: 2, 兩: 2, 三: 3, 四: 4, 五: 5, 六: 6, 七: 7, 八: 8, 九: 9, 十: 10 };
const num = (s) => {
  if (/^\d+$/.test(s)) return +s;
  if (s === '十') return 10;
  if (s.startsWith('十')) return 10 + CN[s[1]];
  if (s.endsWith('十')) return CN[s[0]] * 10;
  if (s.length === 3 && s[1] === '十') return CN[s[0]] * 10 + CN[s[2]];
  return CN[s] ?? NaN;
};
const H = '(\\d{1,2}|[零一二兩三四五六七八九十]{1,3})\\s*(?:點|時)(半)?';
const PERIOD = '(?:早上|上午|清晨|早晨|中午|下午|午後|傍晚|晚上|晚間|夜裡|半夜|凌晨|深夜)';
const SHIFT = [[/早上|上午|清晨|早晨/, 0], [/中午/, 12], [/下午|午後|傍晚|晚上|晚間|夜裡/, 12], [/半夜|凌晨|深夜/, 0]];

function clockAt(text, i, raw) {
  // 往前看幾個字找「下午／晚上」決定要不要加 12；什麼都沒說的 1–4 點當成下午（凌晨要特別講）
  let h = num(raw);
  if (Number.isNaN(h)) return -1;
  const before = text.slice(Math.max(0, i - 4), i);
  const s = SHIFT.find(([re]) => re.test(before));
  if (s) { if (s[1] && h < 12) h += s[1]; if (!s[1] && h === 12) h = 0; }
  else if (h >= 1 && h <= 4) h += 12;
  return h > 24 ? -1 : h;
}

// 地點不在路線端點時提醒一句（固定的句子，不讓 AI 寫）
export function placeNote(t) {
  let m;
  if ((m = t.match(/屏東|墾丁|恆春/))) return `時間只算到高雄，到${m[0]}還要再加一段。`;
  if ((m = t.match(/花蓮|台東|臺東/))) return `時間只算到國5 的頭城，後面到${m[0]}的路沒有算。`;
  if ((m = t.match(/桃園|新竹|苗栗|彰化|雲林|嘉義|台南|臺南/))) return `時間是整段路開到底，${m[0]}在半路上，實際會短一點。`;
  return '';
}

export function parseLocal(FC, text) {
  const n = emptyNeed();
  const t = text.replace(/\s+/g, '');

  // 地點：依出現順序；「回／到／去／往」後面的是目的地
  const hits = [];
  for (const [k, re] of AREA) for (const m of t.matchAll(re)) hits.push({ k, i: m.index, w: m[0] });
  hits.sort((a, b) => a.i - b.i);
  const other = hits.some((x) => x.k === 'TPE') ? 'TXG' : 'TPE';
  for (const x of hits) if (x.k === 'MID') x.k = other;
  // 「回X／去X／到X」最明確，「老家在X」次之；都沒有就照出現順序
  const destScore = (x) => {
    const pre = t.slice(Math.max(0, x.i - 3), x.i);
    return /[回到去往返]$|前往$/.test(pre) ? 2 : /(?:娘家|老家|家裡|爸媽家|家)(?:在|住)$/.test(pre) ? 1 : 0;
  };
  const top = hits.filter((x) => destScore(x) > 0).sort((a, b) => destScore(b) - destScore(a))[0];
  let to = top ? top.k : null;
  let from = hits.find((x) => x.k !== to)?.k || null;
  // 只講一個地方又沒說回／去：「北上」「從X」代表從那裡出發，其他情況當成要去那裡
  if (!top && new Set(hits.map((x) => x.k)).size === 1 && hits[0].k !== 'TPE'
    && !/北上|收假|上班|開工/.test(t) && !/[從由]$/.test(t.slice(Math.max(0, hits[0].i - 1), hits[0].i))) { to = hits[0].k; from = null; }
  if (!to && hits.length > 1) to = hits.find((x) => x.k !== from)?.k || null;
  if (from && !to && from !== 'TPE' && /回家|回去/.test(t)) to = 'TPE';
  if (to && !from && to !== 'TPE') from = 'TPE';
  if (from && !to && from !== 'TPE') to = 'TPE';
  if (from && to && from !== to) {
    // 起訖點本身就分得出國1（五股）和國3（土城、霧峰）
    const fw = /國3|國道3|國道三|三高|北二高|土城|霧峰|大里|草屯|南投/.test(t) ? ['N3'] : /國1|國道1|國道一|中山高|五股|林口/.test(t) ? ['N1'] : ['N1', 'N3'];
    n.routes = Object.entries(ROUTE_ENDS)
      .filter(([code, [a, b]]) => a === from && b === to && (code.startsWith('N5') || fw.includes(code.slice(0, 2))))
      .map(([code]) => code);
  }
  n.note = placeNote(t);

  // 日子
  const label = FC.days.map((d) => d.label);
  const dayAt = (s) => {
    let m;
    if ((m = s.match(/^初([一二三四五六七八])/))) return label.indexOf('初' + m[1]);
    if (/^小年夜/.test(s)) return label.indexOf('小年夜');
    if (/^除夕前([一二兩三四\d])天/.test(s)) return label.indexOf(`除夕前${num(s.match(/^除夕前(.)/)[1])}天`);
    if (/^除夕/.test(s)) return label.indexOf('除夕');
    if ((m = s.match(/^(?:2|二)\s*(?:\/|月)\s*(\d{1,2})/))) return FC.days.findIndex((d) => +d.date.slice(8) === +m[1]);
    return -1;
  };
  const DAY_RE = /初[一二三四五六七八]|小年夜|除夕前[一二兩三四\d]天|除夕(?!前)|(?:2|二)\s*(?:\/|月)\s*\d{1,2}(?:日|號)?/g;
  const ds = [...t.matchAll(DAY_RE)].map((m) => ({ i: m.index, end: m.index + m[0].length, d: dayAt(m[0]) })).filter((x) => x.d >= 0);
  if (ds.length >= 2 && /到|至|~|～|-|之間/.test(t.slice(ds[0].end, ds[1].i + 1))) {
    for (let d = Math.min(ds[0].d, ds[1].d); d <= Math.max(ds[0].d, ds[1].d); d++) n.days.push(d);
  } else n.days = [...new Set(ds.map((x) => x.d))];
  if (!n.days.length && /除夕前|過年前|年前/.test(t)) n.days = [0, 1, 2, 3];
  if (!n.days.length && /收假|開工/.test(t)) n.days = [9, 10];

  // 時間：「X 點前要到」「X 點出發」「X 點以後」
  const ARRIVE = '[^，。,！？]{0,4}?(?:以前|之前|前)[^，。,！？]{0,8}?(?:到|抵達)';
  for (const m of t.matchAll(new RegExp(H + ARRIVE, 'g'))) n.arriveBy = clockAt(t, m.index, m[1]);
  if (n.arriveBy < 0 && new RegExp('(?:中午|正午)' + ARRIVE).test(t)) n.arriveBy = 12;
  for (const m of t.matchAll(new RegExp(H + '(?:左右)?(?:出發|出門|上路|開車|走)', 'g'))) n.want = clockAt(t, m.index, m[1]);
  for (const m of t.matchAll(new RegExp(H + '(?:以後|之後|後)', 'g'))) n.after = clockAt(t, m.index, m[1]);
  // 時段的詞：先拿掉已經用掉的「晚上十點」「中午前到」，剩下的才當時段
  const rest = t.replace(new RegExp(PERIOD + '?' + H, 'g'), '').replace(new RegExp('(?:中午|正午)' + ARRIVE, 'g'), '');
  const P = [[/凌晨|半夜出發|深夜出發/, 0, 5], [/早上|上午|清晨|一早/, 5, 11], [/中午/, 11, 13], [/下午|午後/, 12, 17], [/傍晚/, 16, 19], [/晚上|晚間/, 18, 23]];
  const hit = P.filter(([re]) => re.test(rest));
  if (hit.length && n.want < 0 && n.after < 0) {
    n.after = Math.min(...hit.map((p) => p[1]));
    // 「下午以後」「晚上再走」只限制最早
    if (!new RegExp(PERIOD + '(?:以後|之後|後|再)').test(rest)) n.before = Math.max(...hit.map((p) => p[2]));
  }
  if (/不(?:想|要)半夜|不(?:想|要)(?:熬)?夜|避開半夜|白天/.test(t) && n.after < 0) { n.after = 6; n.before = 21; }
  return n;
}
