// 用 headless Chrome 在三種寬度截前端的圖（自評用）：node web/tools/shot.mjs <輸出資料夾> [網址查詢字串]
// puppeteer-core 借用 deck/node_modules；瀏覽器找法和 deck/tools/chrome.mjs 相同。
import { createRequire } from 'node:module';
import path from 'node:path';
import fs from 'node:fs';
import http from 'node:http';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(path.join(here, '../../deck/package.json'));
const puppeteer = require('puppeteer-core');
const { findChrome } = await import(path.join(here, '../../deck/tools/chrome.mjs'));

const out = process.argv[2] || '.';
const query = process.argv[3] || '';
const only = process.argv[4] || '';
fs.mkdirSync(out, { recursive: true });
const root = path.join(here, '..');
const types = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.ttf': 'font/ttf', '.json': 'application/json' };
const server = http.createServer((req, res) => {
  const p = path.join(root, decodeURIComponent(new URL(req.url, 'http://x').pathname));
  if (!p.startsWith(root) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) {
    const idx = path.join(p, 'index.html');
    if (p.startsWith(root) && fs.existsSync(idx)) { res.writeHead(200, { 'content-type': 'text/html' }); return fs.createReadStream(idx).pipe(res); }
    res.writeHead(404); return res.end();
  }
  res.writeHead(200, { 'content-type': types[path.extname(p)] || 'application/octet-stream' });
  fs.createReadStream(p).pipe(res);
});
await new Promise((r) => server.listen(0, '127.0.0.1', r));
const port = server.address().port;

const browser = await puppeteer.launch({
  executablePath: findChrome(), pipe: true, headless: 'new',
  args: ['--allow-file-access-from-files', '--ignore-gpu-blocklist', '--enable-gpu-rasterization', '--hide-scrollbars'],
});
const sizes = [
  { name: '1440', width: 1440, height: 900 },
  { name: '768', width: 768, height: 1024, isMobile: true, hasTouch: true },
  { name: '390', width: 390, height: 844, isMobile: true, hasTouch: true },
].filter((s) => !only || only.split(',').includes(s.name));
for (const s of sizes) {
  const pg = await browser.newPage();
  pg.on('pageerror', (e) => console.log(`[${s.name} pageerror]`, e.message));
  pg.on('console', (m) => { if (['error', 'warn', 'warning'].includes(m.type())) console.log(`[${s.name} ${m.type()}]`, m.text()); });
  if (process.env.REDUCE) await pg.emulateMediaFeatures([{ name: 'prefers-reduced-motion', value: 'reduce' }]);
  await pg.setViewport({ width: s.width, height: s.height, deviceScaleFactor: 1, isMobile: !!s.isMobile, hasTouch: !!s.hasTouch });
  // Linux 的 snap 版 Chromium 連不到 localhost，和 deck/tools/shot.mjs 一樣改用 file://
  const base = process.platform === 'linux' ? 'file://' + root : `http://127.0.0.1:${port}`;
  await pg.goto(`${base}/index.html${query ? '?' + query : ''}`);
  await pg.waitForFunction('window.__ready === true', { timeout: 60000 });
  if (process.env.OPEN && s.width <= 900) { await pg.click('#panel .grip'); await new Promise((r) => setTimeout(r, 600)); }
  // ASK=一句話：在「說說你的行程」打這句話送出，等結果出來再拍（本機沒有 /api/plan，會走關鍵字比對）
  if (process.env.ASK) {
    if (s.width <= 900 && process.env.OPEN) await pg.$eval('#ask-text', (e) => e.scrollIntoView({ block: 'center' }));
    await pg.type('#ask-text', process.env.ASK);
    await pg.keyboard.press('Enter');
    await pg.waitForSelector('.ask-out:not([hidden])', { timeout: 20000 });
    await new Promise((r) => setTimeout(r, 900));
  }
  // SCROLL=選擇器：抽屜打開後捲到那個元素（例如 SCROLL='#map' 看抽屜裡的地圖）
  if (process.env.OPEN && process.env.SCROLL && s.width <= 900) { await pg.$eval(process.env.SCROLL, (e) => e.scrollIntoView({ block: 'center' })); await new Promise((r) => setTimeout(r, 300)); }
  const tag = process.env.OPEN && s.width <= 900 ? (process.env.SCROLL ? '-open-' + process.env.SCROLL.replace(/\W/g, '') : '-open') : '';
  const f = path.join(out, `${s.name}${tag}.png`);
  await pg.screenshot({ path: f });
  console.log('寫出', f);
  await pg.close();
}
await browser.close();
server.close();
