// 關鍵字比對＋查表的回歸測試（不用網路、不花錢）：node web/tools/test-plan.mjs
// 失敗會列出差在哪個欄位，並以非 0 結束。
import fs from 'node:fs';
import { parseLocal, plan } from '../plan.js';
import { CASES } from '../../deploy/tools/ai-cases.mjs';
import { diffNeed } from '../../deploy/tools/score.mjs';

const src = fs.readFileSync(new URL('../data.js', import.meta.url), 'utf8');
const FC = JSON.parse(src.slice(src.indexOf('=') + 1).trim().replace(/;$/, ''));
let bad = 0;
for (const [text, want] of CASES) {
  const n = parseLocal(FC, text);
  const { got, diff } = diffNeed(FC, n, want);
  const p = plan(FC, n);
  if (want.routes.length && !p.ok) diff.push(['plan', p.why]);
  if (diff.length) { bad++; console.log('✗', text, JSON.stringify(got), '應該是', JSON.stringify(Object.fromEntries(diff))); }
}
console.log(`關鍵字比對＋查表：${CASES.length - bad}/${CASES.length}`);
process.exit(bad ? 1 : 0);
