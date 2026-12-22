// 車速檔壞掉時不能拿來算：錯誤頁、只載到一半、連不上，都要重抓一次；還是不行就報錯，下次再問會重新抓
import fs from 'node:fs'; import { NET, loadPack } from '../trip.js';
const file = (k) => { const b = fs.readFileSync(new URL(`../data/packs/${k}.bin`, import.meta.url)); return b.buffer.slice(b.byteOffset, b.byteOffset + b.length); };
const ids = Object.keys(NET.packs), html = new TextEncoder().encode('<!doctype html><title>404</title>').buffer; let bad = 0; const no = (...a) => { bad++; console.log('✗', ...a); };
for (const id of ids.slice(3)) { const P = await loadPack(id, async (k) => file(k)).catch((e) => e); if (P.days !== NET.packs[id].length) no('正常的檔案被擋', id, P.message); }
for (const [i, [name, broken]] of [['錯誤頁', async () => html], ['只有一半', async (k) => file(k).slice(0, 5000)], ['連不上', async () => { throw new Error('offline'); }]].entries()) {
  const id = ids[i]; let n = 0;
  if (await loadPack(id, async (k) => { n++; return broken(k); }).then(() => true, () => false)) no(name, '收下了壞檔案'); if (n !== 2) no(name, `抓了 ${n} 次，應該 2 次`);
  n = 0; const P = await loadPack(id, async (k) => (n++ ? file(k) : broken(k))).catch(() => null); if (P?.days !== NET.packs[id].length) no(name, '第二次是好的卻沒用');
}
console.log(`${ids.length} 個車速檔，壞檔案 3 種，錯 ${bad}`); if (bad) process.exit(1);
