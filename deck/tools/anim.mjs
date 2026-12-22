// 逐格算出每頁的「畫出來」動畫（連文字）→ out/anim/NN.mp4，給 out/播放.html 用；停住的畫面用 tools/shot.mjs 的 out/slides/NN.png
// 用法：node tools/anim.mjs [頁碼...]
import { findChrome } from './chrome.mjs';
import { createRequire } from 'node:module';
import { spawn } from 'node:child_process';
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const CHROME = findChrome();
const require = createRequire(import.meta.url);
const puppeteer = require('puppeteer-core');
const FFMPEG = process.env.FFMPEG || 'ffmpeg';
const FPS = 30;

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
// V=5：5 分鐘版（網址加 &v=5），輸出到 out5/anim
const V5 = process.env.V === '5';
const outDir = path.join(root, V5 ? 'out5' : 'out', 'anim');
fs.mkdirSync(outDir, { recursive: true });
const args = process.argv.slice(2);
// 輸出倍率：1920×1080 × SCALE；預設 1.575 → 3024×1701，對齊 14 吋 MacBook Pro 螢幕原生寬度
const SCALE = Number(process.env.SCALE) || 1.575;
const withText = true;
const only = args.filter((a) => /^\d+$/.test(a)).map(Number);

const mime = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.png': 'image/png', '.jpg': 'image/jpeg', '.ttf': 'font/ttf', '.woff2': 'font/woff2', '.json': 'application/json', '.svg': 'image/svg+xml' };
const server = http.createServer((req, res) => {
  const u = decodeURIComponent(req.url.split('?')[0].split('#')[0]);
  const f = path.join(root, u === '/' ? 'index.html' : u);
  if (!f.startsWith(root) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { res.statusCode = 404; return res.end('nf'); }
  res.setHeader('content-type', mime[path.extname(f)] || 'application/octet-stream');
  fs.createReadStream(f).pipe(res);
});
await new Promise((r) => server.listen(0, r));

const LAUNCH = {
  executablePath: CHROME, pipe: true,
  headless: 'new',
  args: [...(process.platform === 'darwin' ? ['--use-angle=metal'] : ['--allow-file-access-from-files']), '--ignore-gpu-blocklist', '--enable-gpu-rasterization', '--hide-scrollbars', `--force-device-scale-factor=${SCALE}`],
  defaultViewport: { width: 1920, height: 1080, deviceScaleFactor: SCALE },
};
const URL_ = `${process.platform === 'linux' ? 'file://' + root : 'http://localhost:' + server.address().port}/index.html?export&pd=${SCALE}${V5 ? '&v=5' : ''}`;
// 高解析逐格截圖累積幾百格後 Chrome 會卡死或斷線，所以每頁用一個新的瀏覽器
async function open() {
  const browser = await puppeteer.launch(LAUNCH);
  const pg = await browser.newPage();
  pg.on('pageerror', (e) => console.log('[pageerror]', e.message));
  await pg.goto(URL_);
  await pg.waitForFunction('window.__ready === true', { timeout: 120000 });
  return { browser, pg };
}
const timeout = (ms, what) => new Promise((_, rej) => setTimeout(() => rej(new Error(`${what} 超過 ${ms / 1000}s`)), ms));

let pages = only;
if (!pages.length) {
  const { browser, pg } = await open();
  const n = await pg.evaluate(() => D.slides.length);
  await browser.close();
  pages = Array.from({ length: n }, (_, i) => i + 1);
}

async function renderPage(p) {
  const { browser, pg } = await open();
  const i = p - 1;
  const name = String(p).padStart(2, '0');
  const mp4 = path.join(outDir, name + '.mp4');
  let ff;
  try {
    const dur = await pg.evaluate((i) => window.slideDur(i), i);
    const frames = Math.ceil((dur + 0.35) * FPS);
    ff = spawn(FFMPEG, ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', String(FPS), '-c:v', 'png', '-i', '-',
      '-vf', 'pad=ceil(iw/2)*2:ceil(ih/2)*2:0:0:color=0xeceeea', '-c:v', 'libx264', '-preset', 'slow', '-crf', '14', '-pix_fmt', 'yuv420p', '-tune', 'animation', '-movflags', '+faststart', mp4], { stdio: ['pipe', 'inherit', 'inherit'] });
    const t0 = Date.now();
    for (let f = 0; f < frames; f++) {
      const shot = await Promise.race([(async () => {
        await pg.evaluate(async (i, t, txt) => { await window.renderAt(i, t, txt); }, i, f / FPS, withText);
        return pg.screenshot({ type: 'png' });
      })(), timeout(20000, `第 ${f} 格`)]);
      if (!ff.stdin.write(shot)) await new Promise((r) => ff.stdin.once('drain', r));
    }
    ff.stdin.end();
    await new Promise((r) => ff.on('close', r));
    console.log(`${p}: ${frames} 格 → ${path.relative(root, mp4)}（${((Date.now() - t0) / 1000).toFixed(1)}s）`);
  } catch (e) {
    if (ff) ff.kill('SIGKILL');
    throw e;
  } finally {
    await Promise.race([browser.close(), new Promise((r) => setTimeout(r, 5000))]);
    try { browser.process()?.kill('SIGKILL'); } catch {}
  }
}
for (const p of pages) {
  for (let k = 1; k <= 3; k++) {
    try { await renderPage(p); break; } catch (e) {
      console.log(`${p}: 第 ${k} 次失敗（${e.message.split('\n')[0]}）`);
      if (k === 3) process.exitCode = 1;
    }
  }
}
server.close();
process.exit(process.exitCode || 0);
