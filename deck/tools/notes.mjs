// 從每頁的 notes 產生講稿（講稿.md）、播放器用的 out/notes.js、包 pptx 用的 out/notes.json；用每分鐘約 230 字估時間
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
const CPM = 230;
// V=5：5 分鐘版（網址加 &v=5），寫到 講稿_5分鐘.md 和 out5/，完整版不動
const V5 = process.env.V === '5', OUT = path.join(root, V5 ? 'out5' : 'out'), MD = V5 ? '講稿_5分鐘.md' : '講稿.md';

const server = http.createServer((req, res) => {
  const u = decodeURIComponent(req.url.split('?')[0]);
  const f = path.join(root, u === '/' ? 'index.html' : u);
  if (!f.startsWith(root) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { res.statusCode = 404; return res.end(); }
  res.setHeader('content-type', { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.ttf': 'font/ttf', '.svg': 'image/svg+xml' }[path.extname(f)] || 'application/octet-stream');
  fs.createReadStream(f).pipe(res);
});
await new Promise((r) => server.listen(0, r));
const browser = await puppeteer.launch({ executablePath: CHROME, pipe: true, headless: 'new', args: [...(process.platform === 'darwin' ? ['--use-angle=metal'] : ['--allow-file-access-from-files'])] });
const pg = await browser.newPage();
await pg.goto(`${process.platform === 'linux' ? 'file://' + root : 'http://localhost:' + server.address().port}/index.html?export${V5 ? '&v=5' : ''}`);
await pg.waitForFunction('window.__ready === true', { timeout: 120000 });
const rows = await pg.evaluate(() => D.slides.map((s) => ({ id: s.id, title: s.name || s.title || '', sec: s.sec || 0, notes: s.notes || '' })));
await browser.close();
server.close();

const SECS = V5 ? ['開場', '一、問題', '二、資料', '三、訓練', '四、預測'] : ['開場', '一、做什麼', '二、資料來源', '三、用什麼模型訓練', '四、視覺化圖表', '五、結論'];
let md = `# 連假返鄉幾點出門最不塞 講稿${V5 ? '（5 分鐘版）' : ''}\n\n`;
md += `播放：開 \`${path.basename(OUT)}/播放.html\`（→／空白下一頁，← 上一頁，F 全螢幕，N 顯示講稿）。秒數是照每分鐘約 230 字估的，實際會因停頓和臨場補充變長。\n\n`;
let total = 0, lastSec = -1;
const fmt = (s) => { s = Math.round(s); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; };
rows.forEach((r, i) => {
  if (r.sec !== lastSec) { md += `## ${SECS[r.sec]}\n\n`; lastSec = r.sec; }
  const sec = Math.max(20, (r.notes.replace(/\s/g, '').length / CPM) * 60 + 6);
  md += `### ${String(i + 1).padStart(2, '0')}　${r.title || r.id}（約 ${fmt(sec)}，累計 ${fmt(total + sec)}）\n\n${r.notes}\n\n`;
  total += sec;
});
md += `---\n\n總長約 ${fmt(total)}。\n`;
fs.writeFileSync(path.join(root, MD), md);
fs.mkdirSync(OUT, { recursive: true });
fs.copyFileSync(path.join(root, 'tools', 'play.html'), path.join(OUT, '播放.html'));
fs.writeFileSync(path.join(OUT, 'notes.js'), 'window.NOTES = ' + JSON.stringify(rows.map((r) => r.notes)) + ';\n' + (V5 ? 'window.PUSH = true;\n' : ''));   // PUSH：換頁往左推（play.html）
fs.writeFileSync(path.join(OUT, 'notes.json'), JSON.stringify(rows, null, 1));
console.log('總長約', fmt(total), '／', rows.length, '頁');
