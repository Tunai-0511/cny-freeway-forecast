// 用 headless Chrome 把每頁的完成狀態存成 PNG（out/slides/NN.png），可選擇再合成 PDF。
// 用法：node tools/shot.mjs            → 全部頁
//       node tools/shot.mjs 3 5        → 只輸出第 3、5 頁（1 起算）
//       node tools/shot.mjs --pdf      → 全部頁＋ ../report/連假返鄉幾點出門最不塞_簡報.pdf（文字和圖表是向量）
//       node tools/shot.mjs --check    → 只做版面檢查、不存圖
// 每一頁都會做版面檢查（文字互相重疊、超出畫面、標題壓到右上角指示牌、字太小；5 分鐘版再加：字型裡沒有的字）和用語檢查（tools/jargon.mjs：完整版不能有沒解釋的術語；5 分鐘版用報告用語，不能有口號句型和考試的比喻），
// 有問題就列出來並以代碼 1 結束。
import { findChrome, GL_ARGS } from './chrome.mjs';
import { createRequire } from 'node:module';
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { RULES, FORMAL, jargonIssues } from './jargon.mjs';

const CHROME = findChrome();
const require = createRequire(import.meta.url);
const puppeteer = require('puppeteer-core');

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
// V=5：5 分鐘版（網址加 &v=5），輸出到 out5/，完整版的 out/ 不動
const V5 = process.env.V === '5', OUT = path.join(root, V5 ? 'out5' : 'out');
const outDir = path.join(OUT, 'slides');
fs.mkdirSync(outDir, { recursive: true });
const args = process.argv.slice(2);
// 輸出倍率：1920×1080 × SCALE；預設 1.575 → 3024×1701，對齊 14 吋 MacBook Pro 螢幕原生寬度
const SCALE = Number(process.env.SCALE) || 1.575;
const wantPdf = args.includes('--pdf');
const checkOnly = args.includes('--check');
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
const port = server.address().port;

const browser = await puppeteer.launch({
  executablePath: CHROME, pipe: true,
  headless: 'new',
  args: [...GL_ARGS, '--ignore-gpu-blocklist', '--enable-gpu-rasterization', '--hide-scrollbars', `--force-device-scale-factor=${SCALE}`],
  defaultViewport: { width: 1920, height: 1080, deviceScaleFactor: SCALE },
});
const pg = await browser.newPage();
pg.on('console', (m) => { if (m.type() === 'error' || m.type() === 'warning') console.log('[page]', m.text()); });
let boot = true;   // 還沒準備好就出錯（例如拿不到 WebGL）：馬上停，不要空等
pg.on('pageerror', (e) => { console.log('[pageerror]', e.message); if (boot) process.exit(1); });
pg.on('console', (m) => { if (m.type() === 'error') console.log('[console.error]', m.text()); });
await pg.goto(`${process.platform === 'linux' ? 'file://' + root : 'http://localhost:' + port}/index.html?export&pd=${SCALE}${V5 ? '&v=5' : ''}`);
await pg.waitForFunction('window.__ready === true', { timeout: 120000 });
boot = false;
const n = await pg.evaluate(() => D.slides.length);
// 指到別頁一律用 D.ref('頁 id')：寫死的「第 N 頁」在加頁、換頁序後會指錯（12/11 加了資料清理頁，好幾處就指錯了）
const hard = [];
for (const f of fs.readdirSync(path.join(root, 'src', 'slides')).filter((f) => f.endsWith('.js'))) {
  const code = fs.readFileSync(path.join(root, 'src', 'slides', f), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:])\/\/.*$/gm, '$1');
  for (const m of code.matchAll(/第\s*\d+\s*頁/g)) hard.push(`${f}「${m[0]}」`);
}
if (hard.length) console.log(`寫死的頁碼（改用 D.ref('頁 id')）：${hard.join('、')}`);
const pages = only.length ? only : Array.from({ length: n }, (_, i) => i + 1);
// 版面檢查：用文字實際佔的範圍（Range），不是 div 的寬度
function layoutIssues() {
  const st = document.getElementById('stage').getBoundingClientRect(), k = 1920 / st.width;
  const els = [...document.querySelectorAll('#txt > .t')].filter((e) => !e.classList.contains('chart') && e.textContent.trim());
  const bx = (e) => {
    const rg = document.createRange();
    rg.selectNodeContents(e);
    const r = rg.getBoundingClientRect();
    return { x: (r.left - st.left) * k, y: (r.top - st.top) * k, r: (r.right - st.left) * k, b: (r.bottom - st.top) * k, t: e.textContent.trim().slice(0, 16), e };
  };
  const B = els.map(bx), out = [];
  const minSize = (e) => (e.classList.contains('src') ? 17 : e.classList.contains('sm') || e.classList.contains('lab') || e.classList.contains('led') ? 20 : 24);
  B.forEach((a, i) => {
    if (a.x < 0 || a.r > 1910 || a.b > 1078 || a.y < 0) out.push(`超出畫面：「${a.t}」`);
    const fs_ = parseFloat(getComputedStyle(a.e).fontSize);
    if (fs_ < minSize(a.e) - 0.1) out.push(`字太小（${fs_}px）：「${a.t}」`);
    if (a.e.classList.contains('h1') && document.querySelector('#txt .lab[style*="translateX(-50%)"]') && a.r > 1535 && a.y < 200) out.push(`標題壓到指示牌（右緣 ${Math.round(a.r)}）：「${a.t}」`);
    for (let j = i + 1; j < B.length; j++) {
      const c = B[j], w = Math.min(a.r, c.r) - Math.max(a.x, c.x), h = Math.min(a.b, c.b) - Math.max(a.y, c.y);
      if (w > 2 && h > 2) out.push(`文字重疊：「${a.t}」×「${c.t}」`);
    }
  });
  return out;
}

// 5 分鐘版的字型只收用到的字（build_font.py），改了文字沒重做字型，缺的字會悄悄換成別的字型
const FONT = V5 ? new Set(fs.readFileSync(path.join(root, 'fonts', 'ChironGoRoundTC-deck.txt'), 'utf8')) : null;
const missing = async () => {
  if (!FONT) return [];
  const lack = [...new Set((await pg.evaluate(() => document.getElementById('txt').textContent)).replace(/\s/g, ''))].filter((c) => !FONT.has(c));
  return lack.length ? [`字型裡沒有這些字（重跑 build_font.py）：${lack.join('')}`] : [];
};

/** PDF 的一頁：背景（紙、馬路的筆觸）用圖，文字和圖表留向量，放大不會糊，也能搜尋 */
async function sheet(p) {
  const show = (v) => pg.evaluate(async (v) => { document.getElementById('txt').style.visibility = v; await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))); }, v);
  await show('hidden');
  const bg = Buffer.from(await pg.screenshot({ type: 'png' })).toString('base64');
  await show('visible');
  const txt = await pg.evaluate((k) => {
    const t = document.getElementById('txt'), c = t.cloneNode(true), to = c.querySelectorAll('canvas');
    // 電子看板的燈點畫在 canvas 上，複製不到內容，換成圖
    t.querySelectorAll('canvas').forEach((cv, i) => { const im = new Image(); im.src = cv.toDataURL(); im.alt = ''; im.style.cssText = cv.style.cssText; im.style.width = `${cv.offsetWidth}px`; im.style.height = `${cv.offsetHeight}px`; to[i].replaceWith(im); });
    c.querySelectorAll('.sr').forEach((e) => e.remove());
    // 各頁的裁切代號會撞名，排在同一份裡要分開
    return c.outerHTML.replace(/\bid="(?!txt")([^"]+)"/g, `id="p${k}-$1"`).replace(/url\((&quot;|["']?)#/g, `url($1#p${k}-`).replace(/href="#/g, `href="#p${k}-`);
  }, p);
  return `<section><img alt="" src="data:image/png;base64,${bg}">${txt}</section>`;
}

const files = [], sheets = [];
let bad = 0;
for (const p of pages) {
  const t0 = Date.now();
  await pg.evaluate(async (i) => { await window.renderSlide(i); }, p - 1);
  const issues = [...await pg.evaluate(layoutIssues), ...await pg.evaluate(jargonIssues, V5 ? FORMAL : RULES, p - 1), ...await missing()];
  if (issues.length) { bad++; issues.forEach((m) => console.log(`  第 ${p} 頁 ${m}`)); }
  if (checkOnly) continue;
  const f = path.join(outDir, String(p).padStart(2, '0') + '.png');
  fs.writeFileSync(f, await pg.screenshot({ type: 'png' }));
  files.push(f);
  if (wantPdf) sheets.push(await sheet(p));
  console.log(`${p} -> ${path.relative(root, f)} (${Date.now() - t0}ms)`);
}
console.log(bad ? `版面檢查：${bad} 頁有問題` : `版面檢查：${pages.length} 頁都通過`);

if (wantPdf) {
  await pg.evaluate(async (html) => {
    const css = document.createElement('style');
    css.textContent = '@page{size:1920px 1080px;margin:0}html,body{height:auto;overflow:visible;background:#fff}section{position:relative;width:1920px;height:1080px;overflow:hidden;break-after:page;break-inside:avoid}section:last-child{break-after:auto}section>img{position:absolute;left:0;top:0;width:1920px;height:1080px}';
    document.head.append(css); document.body.innerHTML = html;
    await Promise.all([...document.images, ...document.querySelectorAll('svg image')].map((i) => i.decode())); await document.fonts.ready;
  }, sheets.join(''));
  await pg.emulateMediaType('screen');
  const pdf = path.join(root, '..', 'report', `連假返鄉幾點出門最不塞_簡報${V5 ? '_5分鐘' : ''}.pdf`);
  await pg.pdf({ path: pdf, width: '1920px', height: '1080px', printBackground: true, timeout: 120000 });
  console.log(`pdf -> ${path.relative(root, pdf)} (${(fs.statSync(pdf).size / 1e6).toFixed(1)} MB)`);
}
// 簡報改過以後，舊的動畫（out/anim/NN.mp4）會和新的圖對不上：比原始檔舊、或頁碼已經不存在的就刪掉；
// 播放頁沒有動畫會直接顯示圖，要動畫就重跑 node tools/anim.mjs
if (!checkOnly) {
  const animDir = path.join(OUT, 'anim');
  const srcs = [path.join(root, 'index.html'), path.join(root, 'author.js'),
    ...fs.readdirSync(path.join(root, 'src'), { recursive: true }).map((f) => path.join(root, 'src', f))].filter((f) => fs.statSync(f).isFile());
  const srcTime = Math.max(...srcs.map((f) => fs.statSync(f).mtimeMs));
  const gone = fs.existsSync(animDir) ? fs.readdirSync(animDir).filter((f) => /^\d+\.mp4$/.test(f)
    && (Number(f.slice(0, -4)) > n || fs.statSync(path.join(animDir, f)).mtimeMs < srcTime)) : [];
  gone.forEach((f) => fs.unlinkSync(path.join(animDir, f)));
  if (gone.length) console.log(`刪掉 ${gone.length} 個過期的動畫（${gone.join('、')}）；要動畫就重跑 node tools/anim.mjs`);
}
await browser.close();
server.close();
if (bad || hard.length) process.exitCode = 1;
