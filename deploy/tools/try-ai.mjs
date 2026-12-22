// 用真的 /api/plan（Claude）跑測試句，算 AI＋關鍵字合起來拆對幾句，順便算花費和等多久。
// 每句約 US$0.00006（說明文字讀快取）到 US$0.0003（快取過期、重寫）。
// 先跑 npm run preview -- --port 8790（需要 .dev.vars 裡的 ANTHROPIC_API_KEY，用 bash tools/set-key.sh 放），再：
//   node tools/try-ai.mjs [網址，預設 http://localhost:8790] [CASES|HARD|HOLD，預設全部]
// 每個 IP 每分鐘只能問 6 次，所以每句之間等 10.5 秒。用量只有本機預覽（LOCAL_DEV）才會回。
import fs from 'node:fs';
import { needFromAI, parseLocal, mergeNeed } from '../../web/plan.js';
import * as SETS from './ai-cases.mjs';
import { diffNeed } from './score.mjs';

const BASE = process.argv[2] || 'http://localhost:8790';
const pick = process.argv[3];
const src = fs.readFileSync(new URL('../../web/data.js', import.meta.url), 'utf8');
const FC = JSON.parse(src.slice(src.indexOf('=') + 1).trim().replace(/;$/, ''));
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

// Haiku 5.5（提示 ≤100K token）：輸入 $0.10、輸出 $0.50／百萬 token；讀快取 0.1 倍、寫 5 分鐘快取 1.25 倍
const PRICE = { in: 0.10, out: 0.50, read: 0.01, write: 0.125 };
const cost = (u) => ((u.input_tokens || 0) * PRICE.in + (u.output_tokens || 0) * PRICE.out
  + (u.cache_read_input_tokens || 0) * PRICE.read + (u.cache_creation_input_tokens || 0) * PRICE.write) / 1e6;
let usd = 0, calls = 0, hits = 0;
const times = [];

const score = (n, want) => diffNeed(FC, n, want);

for (const [name, cases] of Object.entries(SETS).filter(([k]) => !pick || k === pick)) {
  let okAI = 0, okAll = 0;
  for (const [text, want] of cases) {
    const t0 = performance.now();
    const r = await fetch(`${BASE}/api/plan`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ text }) });
    const j = await r.json();
    times.push(performance.now() - t0);
    if (j.usage) { usd += cost(j.usage); calls++; hits += (j.usage.cache_read_input_tokens || 0) > 0; }
    if (!j.need) { console.log('  ERR', r.status, j.error, j.debug ? JSON.stringify(j.debug) : '', text); await wait(10500); continue; }
    const ai = score(needFromAI(FC, j.need), want);
    const all = score(mergeNeed(needFromAI(FC, j.need), parseLocal(FC, text)), want);
    okAI += !ai.diff.length; okAll += !all.diff.length;
    console.log(all.diff.length ? '  ✗' : '  ✓', text,
      ai.diff.length ? `｜AI 單獨：${JSON.stringify(ai.got)}` : '',
      all.diff.length ? `｜合併差：${JSON.stringify(all.diff)}` : '');
    await wait(10500);
  }
  console.log(`== ${name}：AI 單獨 ${okAI}/${cases.length}，AI＋關鍵字 ${okAll}/${cases.length}\n`);
}

times.sort((a, b) => a - b);
const q = (p) => (times[Math.min(times.length - 1, Math.floor(p * times.length))] / 1000).toFixed(1);
console.log(`花費：${calls} 次共 US$${usd.toFixed(5)}，平均每次 US$${(usd / Math.max(1, calls)).toFixed(5)}；讀到快取 ${hits}/${calls} 次`);
console.log(`等多久：中位數 ${q(0.5)} 秒，最慢 ${q(1)} 秒`);
