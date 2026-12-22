// 錄一段操作：node web-next/tools/clip.mjs <輸出.mp4>（做法同 shot.mjs，一格一格截圖再用 ffmpeg 接）
import { createRequire } from 'node:module';
import path from 'node:path'; import fs from 'node:fs'; import os from 'node:os'; import { fileURLToPath } from 'node:url'; import { execFileSync } from 'node:child_process';
const here = path.dirname(fileURLToPath(import.meta.url)), root = path.join(here, '..');
const require = createRequire(path.join(here, '../../deck/package.json')), puppeteer = require('puppeteer-core');
const { findChrome } = await import(path.join(here, '../../deck/tools/chrome.mjs'));
const b = await puppeteer.launch({ executablePath: findChrome(), pipe: true, headless: 'new', args: ['--allow-file-access-from-files', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader', '--hide-scrollbars'] });
const p = await b.newPage(); await p.setViewport({ width: 1440, height: 900 });
await p.exposeFunction('__read', (k) => fs.readFileSync(path.join(root, 'data/packs', path.basename(k))).toString('base64'));
await p.evaluateOnNewDocument(() => {
  window.fetch = async (u) => { const s = String(u); if (!s.endsWith('.bin')) return { ok: false }; const t = atob(await window.__read(s.split('/').pop())), a = new Uint8Array(t.length); for (let i = 0; i < t.length; i++) a[i] = t.charCodeAt(i); return { ok: true, arrayBuffer: async () => a.buffer }; };
  let T = 0; const q = []; performance.now = () => T; window.requestAnimationFrame = (f) => q.push(f);        // 時間由錄影的人推進，才不會掉格
  window.__tick = (ms) => { T += ms; const r = q.splice(0); r.forEach((f) => f(T)); };
});
await p.goto(`file://${root}/index.html`); await p.waitForFunction('window.__app', { timeout: 40000, polling: 200 }); await p.evaluate(() => { window.__app.scene.fixed = true; });
const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'clip-')); let n = 0;
const roll = async (sec) => { for (let i = 0; i < sec * 24; i++) { await p.evaluate(() => window.__tick(1000 / 24)); await p.screenshot({ path: path.join(dir, `${String(n++).padStart(5, '0')}.jpg`), type: 'jpeg', quality: 90 }); } };
await p.evaluate(() => window.__tick(1)); await new Promise((r) => setTimeout(r, 800)); await p.evaluate(() => window.__app.scene.setHour(5.6)); await roll(7);
for (const c of '初四下午三點從台中回台北') { await p.type('#q-when', c); await roll(1 / 12); }
await p.keyboard.press('Enter'); await new Promise((r) => setTimeout(r, 1500)); await roll(5);
await p.evaluate(() => [...document.querySelectorAll('#sub button[data-h]')].at(-1).click()); await new Promise((r) => setTimeout(r, 500)); await roll(16);
await b.close();
execFileSync('ffmpeg', ['-v', 'error', '-y', '-framerate', '24', '-i', path.join(dir, '%05d.jpg'), '-c:v', 'libx264', '-crf', '20', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', process.argv[2]]);
const px = execFileSync('ffmpeg', ['-v', 'error', '-i', process.argv[2], '-vf', 'crop=300:300:900:200,scale=1:1,format=gray', '-f', 'rawvideo', '-'], { maxBuffer: 1e8 });
const dark = [...px].filter((v) => v < 4).length; console.log('整塊變黑的格數', dark); if (dark) process.exitCode = 1;
fs.rmSync(dir, { recursive: true }); console.log(n, '格');
