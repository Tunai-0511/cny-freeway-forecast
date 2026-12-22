// 檢查動畫中途的殘影：筆觸只會越畫越多，所以「中途是深色、完成時是淺色」的像素就是不該出現的東西（例如大黑點）
// 用法：node tools/scan.mjs [頁碼...]
// 圖表是文字層的 SVG（不在畫布上），這裡只檢查 p5.brush 畫的部分：路面、指示牌、情報板、紅筆圈。
import { findChrome } from './chrome.mjs';
import { createRequire } from 'node:module';
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const CHROME = findChrome();
const require = createRequire(import.meta.url);
const puppeteer = require('puppeteer-core');
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const only = process.argv.slice(2).filter((a) => /^\d+$/.test(a)).map(Number);

const server = http.createServer((req, res) => {
  const u = decodeURIComponent(req.url.split('?')[0]);
  const f = path.join(root, u === '/' ? 'index.html' : u);
  if (!f.startsWith(root) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { res.statusCode = 404; return res.end(); }
  res.setHeader('content-type', { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.ttf': 'font/ttf' }[path.extname(f)] || 'application/octet-stream');
  fs.createReadStream(f).pipe(res);
});
await new Promise((r) => server.listen(0, r));
const browser = await puppeteer.launch({ executablePath: CHROME, pipe: true, headless: 'new', args: [...(process.platform === 'darwin' ? ['--use-angle=metal'] : ['--allow-file-access-from-files']), '--ignore-gpu-blocklist'], defaultViewport: { width: 1920, height: 1080 } });
const pg = await browser.newPage();
await pg.goto(`${process.platform === 'linux' ? 'file://' + root : 'http://localhost:' + server.address().port}/index.html?export`);
await pg.waitForFunction('window.__ready === true', { timeout: 120000 });
const n = await pg.evaluate(() => D.slides.length);
const pages = only.length ? only : Array.from({ length: n }, (_, i) => i + 1);
await pg.evaluate(() => {
  const W = 480, H = 270, c = document.createElement('canvas');
  c.width = W; c.height = H;
  const x = c.getContext('2d', { willReadFrequently: true });
  window.__grab = () => { x.drawImage(document.querySelector('#cv canvas'), 0, 0, W, H); return x.getImageData(0, 0, W, H).data; };
});
for (const p of pages) {
  const r = await pg.evaluate(async (i) => {
    const lum = (d, k) => 0.3 * d[k] + 0.59 * d[k + 1] + 0.11 * d[k + 2];
    await window.renderAt(i, 99, false);
    const fin = window.__grab().slice();
    let worst = { n: 0, t: 0, x: 0, y: 0 };
    for (let t = 0.1; t < window.slideDur(i); t += 0.1) {
      await window.renderAt(i, t, false);
      const d = window.__grab();
      let cnt = 0, sx = 0, sy = 0;
      for (let k = 0; k < d.length; k += 4) if (lum(d, k) < 90 && lum(fin, k) > 200) { cnt++; sx += (k / 4) % 480; sy += Math.floor(k / 4 / 480); }
      if (cnt > worst.n) worst = { n: cnt, t: +t.toFixed(1), x: Math.round((sx / cnt) * 4), y: Math.round((sy / cnt) * 4) };
    }
    return worst;
  }, p - 1);
  console.log(`${p}: ${r.n ? `最多 ${r.n} 個殘影像素（t=${r.t}s，約在 ${r.x},${r.y}）` : '乾淨'}`);
}
await browser.close();
server.close();
