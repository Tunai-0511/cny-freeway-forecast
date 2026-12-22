// 小字裡的「多花幾分鐘」要等於畫面上兩個時間相減；說了幾點前要到，最晚幾點走要放大寫一次。真的開網頁，24 個鐘點、每條路線都看一遍。
// 不連網、不花錢。node web-next/test/note.mjs [別的資料夾]
import { createRequire } from 'node:module'; import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url';
const here = path.dirname(fileURLToPath(import.meta.url)), root = path.resolve(process.argv[2] || path.join(here, '..')), deck = path.join(here, '../../deck');
const puppeteer = createRequire(`${deck}/package.json`)('puppeteer-core'), { findChrome } = await import(`${deck}/tools/chrome.mjs`);
const ASK = ['週日下午從嘉義回台北', '週五下班從台北回台南', '初四從台中回台北，晚上八點前要到', '初二從台北回彰化，中午前要到', '清明連假第一天早上八點從板橋去礁溪', '這週末從新竹去墾丁玩', '初四從台中回台北，早上七點前要到'];
/** 在網頁裡：每條路線、每個鐘點都換過去，抄下畫面上的字 */
const read = async (q) => {
  const { S, ask, cur } = window.__app, bar = document.querySelector('#hours'), txt = (q) => { const e = document.querySelector(q); return e && e.getClientRects().length ? e.textContent.trim() : ''; }, out = [];
  await ask(q); for (let i = 0; i < 80 && S.mode !== 'a'; i++) await new Promise((r) => setTimeout(r, 100));
  for (const r of [null, ...S.routes.keys()]) for (let h = 0; h < 24; h++) {   // 先站到隔壁那一格，再按一下方向鍵走過來，畫面才會真的重寫
    S.r = r; S.h = h ? h - 1 : 1; bar.dispatchEvent(new KeyboardEvent('keydown', { key: h ? 'ArrowRight' : 'ArrowLeft', bubbles: true }));
    const p = cur(); out.push({ q, r, h, at: S.h, tt: (r == null ? p.best : p.tables[r])[h].tt, dur: document.querySelector('#w-dur .txt').t, best: S.pick.best.tt, latest: S.pick.latest?.h ?? null, tight: !!S.pick.tight, sub: txt('#sub'), due: txt('#due') });
  }
  return out;
};
const b = await puppeteer.launch({ executablePath: findChrome(), pipe: true, headless: 'new', args: ['--allow-file-access-from-files', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader', '--hide-scrollbars'] });
const one = async (q) => {
  const c = await b.createBrowserContext(), p = await c.newPage(); await p.setViewport({ width: 1440, height: 810 }); await p.emulateMediaFeatures([{ name: 'prefers-reduced-motion', value: 'reduce' }]);
  await p.evaluateOnNewDocument(() => { const D = Date, base = D.parse('2026-12-22T09:30:00+08:00'); window.Date = class extends D { constructor(...a) { if (a.length) super(...a); else super(base); } static now() { return base; } }; });
  await p.exposeFunction('__read', (k) => fs.readFileSync(path.join(root, 'data/packs', path.basename(k))).toString('base64'));
  await p.evaluateOnNewDocument(() => { window.fetch = async (u) => { const s = String(u); if (!s.endsWith('.bin')) return { ok: false }; const t = atob(await window.__read(s.split('/').pop())), a = new Uint8Array(t.length); for (let i = 0; i < t.length; i++) a[i] = t.charCodeAt(i); return { ok: true, arrayBuffer: async () => a.buffer }; }; });
  await p.goto(`file://${root}/index.html`); await p.waitForFunction('window.__app', { timeout: 40000, polling: 100 }); const R = await p.evaluate(read, q); await c.close(); return R;
};
const mins = (s) => { const m = s.match(/^(?:(\d+) 小時)?\s?(?:(\d+) 分)?/); return +(m[1] || 0) * 60 + +(m[2] || 0); }, word = (h) => `${h < 5 ? '凌晨' : h < 12 ? '早上' : h === 12 ? '中午' : h < 18 ? '下午' : '晚上'} ${h % 12 || 12} 點`;
let all = 0, gaps = 0, dues = 0, bad = 0; const miss = (...a) => { if (++bad <= 8) console.log('✗', ...a); };
try {
  for (const R of await Promise.all(ASK.map(one))) for (const x of R) {
    all++; const tag = `${x.q}｜路線 ${x.r ?? '最快'}｜${x.h} 點`; if (x.at !== x.h) { miss(tag, '沒換到這個鐘點', x.at); continue; }
    const now = mins(x.dur), best = Math.round(x.best); if (now !== Math.round(x.tt)) miss(tag, '大句子的時間', x.dur, x.tt);
    const g = x.sub.match(/(多花|還快) ((?:\d+ 小時)?\s?(?:\d+ 分鐘?)?)/); if (g) { gaps++; const said = mins(g[2]), want = g[1] === '多花' ? now - best : best - now; if (said !== want) miss(tag, `寫${g[0]}，畫面上相減是 ${want}`); }
    if (/前要到/.test(x.q) && !x.tight) { dues++; if (!x.due.includes(word(x.latest)) && !(x.latest === x.h && x.due.includes('這時候'))) miss(tag, `最晚 ${x.latest} 點走沒有放大寫`, x.due || '（沒有）'); if (/最晚/.test(x.sub)) miss(tag, '小字又寫了一次最晚'); }
  }
} finally { await b.close(); }
console.log(`${ASK.length} 句、${all} 個畫面：多花／還快 ${gaps} 次，期限 ${dues} 次，錯 ${bad}`); if (bad || !gaps || !dues) process.exit(1);
