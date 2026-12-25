// 真的開網頁、打字、截圖：node web-next/tools/shot.mjs <輸出資料夾> [只拍名字含這個字的] [第幾份/共幾份]
// Linux 的 snap 版 Chromium 連不到 localhost（和 deck/tools/shot.mjs 一樣改用 file://）；file:// 不能 fetch，車速包由這裡讀檔交給網頁。
import { createRequire } from 'node:module';
import path from 'node:path'; import fs from 'node:fs'; import { fileURLToPath } from 'node:url';
const here = path.dirname(fileURLToPath(import.meta.url)), root = path.join(here, '..');
const require = createRequire(path.join(here, '../../deck/package.json')), puppeteer = require('puppeteer-core');
const { findChrome } = await import(path.join(here, '../../deck/tools/chrome.mjs'));
const out = process.argv[2] || '.', only = process.argv[3] || '', [part, parts] = (process.argv[4] || '1/1').split('/').map(Number); let seq = 0; fs.mkdirSync(out, { recursive: true });
const b = await puppeteer.launch({ executablePath: findChrome(), pipe: true, headless: 'new', args: ['--allow-file-access-from-files', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader', '--hide-scrollbars'] });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms)), errs = [];
/** 每張都查：有沒有字疊字、超出畫面、字太小、按的地方太小、完全不透明的色塊（會在 WebGL 畫布上挖洞） */
async function check(p, name) {
  const bad = await p.evaluate(() => {
    const out = [], W = innerWidth, H = innerHeight, vis = (e) => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return e.checkVisibility({ visibilityProperty: true, opacityProperty: true }) && r.width > 1 && r.height > 1 && !e.closest('.sr') && +s.opacity > 0; };
    if (document.documentElement.scrollWidth > W) out.push(`水平捲動 ${document.documentElement.scrollWidth}`);
    const open = document.querySelector('dialog[open]'), T = [];
    for (const e of document.querySelectorAll('button, .w, .t, .txt, .slot b, .slot small, #ask4, #tip, #hint, #due, #sub, #key, #now b, #now small, #knob span, #end, #axis span, #labels span, #labels .end b, #pin b, #pick small, #pick p, #try p')) {
      if (!vis(e) || (open && !e.closest('dialog'))) continue; const r = e.getBoundingClientRect(), t = e.textContent.trim(), fs = parseFloat(getComputedStyle(e).fontSize); if (!t) continue;
      if (fs && fs < 13) out.push(`字太小 ${fs} ${t}`); if ((r.left < 0 || r.right > W || r.top < 0 || r.bottom > H) && !e.closest('#labels') && !e.closest('#pin') && !(matchMedia('(max-width: 800px), (max-width: 1100px) and (orientation: portrait)').matches && e.closest('#try div'))) out.push(`超出畫面 ${t} ${[r.left, r.top, r.right, r.bottom].map(Math.round)}`);
      if (e.matches('button') && Math.min(r.height, r.width) < 40 && !e.closest('#sub, #due')) out.push(`按的地方太小 ${t} ${Math.round(r.width)}x${Math.round(r.height)}`); if (e.closest('#sub, #due') && e.matches('button') && r.height < 40) out.push(`按的地方太小 ${t} ${Math.round(r.height)}`);
      if (e.matches('.ln .t, .ln .txt, .type .txt, .slot b, .slot small, #ask4, #go, #tip, #hint, #due, #sub, #key, #now b, #now small, #knob span, #end, #pause, #peak, #axis span, #try p, #name, #again, #acc, #try button, #labels span:not(.end), #labels .end b, #pin b, #pick button')) { const k = e.matches('.t, .ln .txt, #ask4') ? r.height * .2 : e.matches('button') && !e.matches('#go') ? Math.max(0, (r.height - fs * 1.3) / 2) : 2; T.push([t, r.left + 1, r.top + k, r.right - 1, r.bottom - k]); }
    }
    for (const e of document.querySelectorAll('body *')) { const m = getComputedStyle(e).backgroundColor.match(/[\d.]+/g), r = e.getBoundingClientRect(); if (m && (m[3] ?? 1) >= 1 && r.width * r.height > 3000 && vis(e)) out.push(`不透明的色塊 ${e.id || e.className || e.tagName} ${Math.round(r.width)}x${Math.round(r.height)}`); }
    T.forEach((a, i) => T.slice(i + 1).forEach((b) => { if (a[1] < b[3] && a[3] > b[1] && a[2] < b[4] && a[4] > b[2]) out.push(`字疊字 ${a[0]} × ${b[0]}`); }));
    return out;
  });
  if (bad.length) errs.push(...bad.slice(0, 8).map((x) => `${name} ${x}`));
}
/** at：把網頁的時鐘調到這個時刻（2026-12-22T21:50） */
async function shot(name, vp, q, act, at) {
  if ((only && !name.includes(only)) || seq++ % parts !== part - 1) return;   // 分成幾份同時跑
  const p = await b.newPage(); await p.setViewport(vp);
  if (at) await p.evaluateOnNewDocument((t) => { const D = Date, off = new D(t).getTime() - D.now(); window.Date = class extends D { constructor(...a) { if (a.length) super(...a); else super(D.now() + off); } static now() { return D.now() + off; } }; }, `${at}:00+08:00`);
  await p.exposeFunction('__read', (k) => fs.readFileSync(path.join(root, 'data/packs', path.basename(k))).toString('base64'));
  await p.evaluateOnNewDocument(() => { window.fetch = async (u) => { const s = String(u); if (!s.endsWith('.bin')) return { ok: false }; const b64 = await window.__read(s.split('/').pop()), t = atob(b64), a = new Uint8Array(t.length); for (let i = 0; i < t.length; i++) a[i] = t.charCodeAt(i); return { ok: true, arrayBuffer: async () => a.buffer }; }; });
  p.on('pageerror', (e) => errs.push(`${name} ${e.message}`)); p.on('console', (m) => m.type() === 'error' && errs.push(`${name} ${m.text()}`));
  await p.goto(`file://${root}/index.html${q ? `?q=${encodeURIComponent(q)}` : ''}`); await p.waitForFunction('window.__app', { timeout: 40000 }); await p.evaluate(() => { window.__app.scene.fixed = true; }); await sleep(900);
  if (act) await act(p);
  await check(p, name);
  await p.screenshot({ path: path.join(out, `${name}.png`), fullPage: !!vp.isMobile && !vp.half }); await p.close(); console.log(name);
}
const D = { width: 1440, height: 900 }, L = { width: 1280, height: 720 }, M = { width: 390, height: 844, isMobile: true, hasTouch: true, deviceScaleFactor: 2, half: 1 };
const hour = (h) => async (p) => { await sleep(3200); await p.evaluate((x) => { window.__app.stop(); window.__app.scene.setHour(x); }, h); await sleep(700); };
const done = (p) => p.waitForFunction("document.body.className === 'a'", { timeout: 20000 });
await shot('1-首頁清晨', D, '', hour(7.15)); await shot('1-首頁傍晚', D, '', hour(16.75)); await shot('1-首頁夜', D, '', hour(21.5)); await shot('1-首頁小', L, '', hour(11));
await shot('1-打一整句', D, '', async (p) => { await hour(9)(p); await p.type('#q', '初四從台中回台北，晚上八點前要到'); await sleep(300); });
const english = (name) => async (p) => { await hour(9)(p); await p.type('#q', 'Driving from Hsinchu to Tainan this Saturday, need to arrive by 3pm'); await sleep(300); if (!(await p.evaluate(() => document.querySelector('#box').classList.contains('ready') && document.querySelector('#s-to b').textContent === 'Tainan'))) errs.push(`${name} 英文地名沒有放進格子`); };
await shot('1-打英文', D, '', english('1-打英文')); await shot('8-手機英文', M, '', english('8-手機英文'));
// 週二問，答這週五；週五晚上問，六點已經過了，答下週五
const miss18 = (name, date) => async (p) => {
  await p.evaluate(() => { const f = window.fetch, need = { from: '南港', to: '日月潭', dates: [], depart_after: 17, depart_before: 20, arrive_by: -1, want_hour: -1 }; window.fetch = async (u, o) => (String(u).includes('/api/trip') ? { ok: true, json: async () => ({ need }) } : f(u, o)); });
  await p.type('#q', '我在南港展覽館上班，週五六點下班要直接去日月潭'); await p.keyboard.press('Enter'); await done(p); await sleep(3500);
  const g = await p.evaluate(() => { const { h, date } = window.__app.S.pick.go; return { h, date }; }); if (g.h !== 18 || g.date !== date) errs.push(`${name} 答 ${g.date} ${g.h} 點，應該 ${date} 18 點`);
};
await shot('5-Claude漏了鐘點', D, '', miss18('5-Claude漏了鐘點', '2026-12-25'), '2026-12-22T09:30'); await shot('5-週五晚上說週五', D, '', miss18('5-週五晚上說週五', '2027-01-01'), '2026-12-25T23:10');
await shot('1-點格子', D, '', async (p) => { await hour(9)(p); await p.click('#s-from'); await sleep(400); });
await shot('1-打到一半', D, '', async (p) => { await hour(9)(p); await p.type('#q', '初二從新'); await sleep(400); });
await shot('1-很長一句', D, '', async (p) => { await hour(9)(p); await p.type('#q', '我們一家四口初四中午吃完飯想從台中的外婆家開車回台北，小孩會暈車所以不想在路上塞太久，晚上八點以前要到家，因為隔天一早還要上班，拜託幫我看看幾點出門最好'); await sleep(400); });
await shot('1-沒打就按', D, '', async (p) => { await hour(9)(p); await p.click('#go'); await sleep(300); });
// 只用點的：三格點完，句子自己寫好，按下去就算
await shot('1-只用點的', D, '', async (p) => {
  const pick = async (t) => { await p.evaluate((t) => [...document.querySelectorAll('#pick button')].find((b) => b.textContent === t).click(), t); await sleep(250); };
  await p.click('#s-when'); await sleep(200); await pick('初二'); await pick('台中'); await pick('屏東'); const v = await p.$eval('#q', (e) => e.value); console.log('   點三下 →', v); if (v !== '初二從台中去屏東') errs.push(`1-只用點的 句子是 ${v}`);
  await p.click('#s-to'); await sleep(200); await pick('墾丁'); const w = await p.$eval('#q', (e) => e.value); if (w !== '初二從台中去墾丁') errs.push(`1-只用點的 換終點 ${w}`); await p.keyboard.press('Escape'); await p.click('#go'); await done(p); await sleep(2500); console.log('   →', await p.evaluate(() => window.__app.text()));
});
await shot('8-手機點格子', M, '', async (p) => { await sleep(1500); await p.tap('#s-to'); await sleep(400); });
await shot('8-手機打字', M, '', async (p) => { await sleep(1500); await p.type('#q', '初四從台中回台北，晚上八點前要到'); await sleep(400); });
await shot('2-台北台南', D, '', async (p) => { await p.type('#q', '週五下班從台北回台南'); await p.keyboard.press('Enter'); await done(p); await sleep(6200); });
await shot('3-初四', D, '初四從台中回台北，晚上八點前要到', async (p) => { await done(p); await sleep(5200); });
await shot('3-初四小', L, '初四從台中回台北，晚上八點前要到', async (p) => { await done(p); await sleep(5200); });
await shot('3-初四塞', D, '初四從台中回台北，晚上八點前要到', async (p) => { await done(p); await sleep(2500); await p.click('#peak'); await sleep(4500); });
await shot('4-宜蘭', D, '清明連假第一天早上八點從板橋去礁溪', async (p) => { await done(p); await sleep(3600); await p.evaluate(() => [...document.querySelectorAll('#sub button')].find((x) => /早上 8/.test(x.textContent))?.click()); await sleep(3000); });
await shot('5-沒說起點', D, '我想去阿里山看日出', () => sleep(1500));
await shot('6-換日子', D, '初四從台中回台北', async (p) => { await done(p); await sleep(2500); await p.click('#w-date'); await sleep(3500); });
await shot('6-換日子小', L, '初四從台中回台北', async (p) => { await done(p); await sleep(2500); await p.click('#w-date'); await sleep(3500); });
await shot('6-換路線', D, '週五下班從台北回台南', async (p) => { await done(p); await sleep(2500); await p.click('#w-dur'); await sleep(900); });
await shot('6-換地方', D, '初四從台中回台北', async (p) => { await done(p); await sleep(2500); await p.click('#w-to'); await sleep(600); });
await shot('7-準不準', D, '初四從台中回台北', async (p) => { await done(p); await sleep(2500); await p.click('#acc'); await sleep(500); });
await shot('8-手機首頁', M, '', hour(7.6)); await shot('8-手機結果', M, '初四從台中回台北，晚上八點前要到', async (p) => { await done(p); await sleep(5200); });
const TAB = { width: 820, height: 1180 }; await shot('1-首頁平板直拿', TAB, '', hour(9)); await shot('8-平板直拿台南', TAB, '週五下班從台北回台南', async (p) => { await done(p); await sleep(3000); }); await shot('1-首頁平板橫拿', { width: 1024, height: 768 }, '', hour(9));
await shot('8-手機台南', M, '週五下班從台北回台南', async (p) => { await done(p); await sleep(6000); });
await shot('8-手機缺起點', M, '我想去阿里山看日出', () => sleep(1500));
await shot('8-手機墾丁', M, '這週末從新竹去墾丁玩', async (p) => { await done(p); await sleep(6000); });
// 起點不能寫成「往日月潭」；同一個地名從終點換成起點也要跟著改
await shot('21-來回換方向', { width: 1280, height: 720 }, '明天早上從台中去墾丁', async (p) => {
  const ends = () => p.evaluate(() => [...document.querySelectorAll('#labels .end b')].map((e) => e.textContent).join('、'));
  await done(p); await sleep(1500); const go = await ends(); console.log('   去：', go);
  await p.evaluate(() => { const set = (id, v) => { const e = document.querySelector(id); e.value = v; e.dispatchEvent(new Event('input', { bubbles: true })); e.dispatchEvent(new Event('change', { bubbles: true })); }; set('#n-from', '墾丁'); set('#n-to', '台中'); });
  await sleep(4000); const back = await ends(); console.log('   回：', back);
  if (go !== '台中、往墾丁' || back.split('、').sort().join('、') !== ['墾丁', '台中'].sort().join('、')) errs.push(`來回換方向 ${go} ／ ${back}`);
});
// 介於手機和一般電腦之間的寬度、很大的螢幕
for (const [w, h] of [[820, 1180], [1100, 760], [1920, 1080]]) await shot(`22-寬${w}`, { width: w, height: h }, '初四從台中回台北，晚上八點前要到', async (p) => { await done(p); await sleep(3000); });
// 說了幾點就照那個時間回答，半夜也一樣；小字再說別的時間會不會比較快
for (const [n, vp, q, w] of [['凌晨兩點', D, '明天凌晨兩點從高雄回台北', '凌晨 2 點'], ['初四晚上十點', D, '初四晚上十點從台中回台北', '晚上 10 點'], ['今晚十二點', D, '今晚十二點從台北回台南', '凌晨 12 點'], ['趕不上', D, '初四下午六點出發從台中回台北，晚上八點前要到', '早上 6 點'], ['凌晨前要到', D, '初四從台中回台北，凌晨一點前要到', '早上 6 點'], ['手機凌晨兩點', M, '明天凌晨兩點從高雄回台北', '凌晨 2 點']])
  await shot(`23-半夜${n}`, vp, q, async (p) => { await done(p); await sleep(5000); const [h, s, a] = await p.evaluate(() => [document.querySelector('#w-time .txt').textContent, document.querySelector('#say').innerText.replace(/\s+/g, ''), [...document.querySelectorAll('#due, #sub')].map((e) => e.innerText).join('').replace(/\s+/g, '')]); console.log(`   ${q} → ${s} ｜ ${a}`); if (h.replace(/\s/g, '') !== w.replace(/\s/g, '')) errs.push(`${q} 應該答 ${w}，寫的是 ${h}`); });
// 今天：只建議還沒過的時間
for (const [n, vp, at, q, w, has] of [['晚上問今天', D, '21:50', '今天從台北回台南', '今天晚上 11 點', '今天剩下的時間'], ['下午問早上', D, '14:20', '今天早上八點從台北回台南', '今天晚上 9 點', '早上 8 點已經過了'], ['下午問現在', D, '14:20', '現在從台北回台南', '今天下午 2 點', ''],
  ['快半夜問今天', D, '23:20', '今天從台北回台南', '明天早上 6 點', '今天已經沒有時間出發了'], ['趕不上', D, '18:40', '今天從台北回台南，晚上八點前要到', '今天晚上 7 點', '到不了'], ['剩一個鐘點', D, '22:30', '今天從台北回台南', '今天晚上 11 點', '只剩這時候'], ['手機等一下', M, '14:20', '等一下從台北回台南', '今天下午 3 點', '你說的時段裡'], ['下午問下午', D, '14:20', '今天下午從台北回台南', '今天下午 3 點', '還沒過完']])
  await shot(`24-今天${n}`, vp, q, async (p) => { await done(p); await sleep(5000); const [d, h, a] = await p.evaluate(() => ['#w-date .txt', '#w-time .txt', '#due, #sub'].map((s) => [...document.querySelectorAll(s)].map((e) => e.innerText).join('').replace(/\s+/g, ''))); console.log(`   ${at} ${q} → ${d}${h} ｜ ${a}`); if (d + h !== w.replace(/\s/g, '') || !a.includes(has.replace(/\s/g, ''))) errs.push(`${at} ${q} 應該答 ${w}（${has}），寫的是 ${d}${h} ${a}`); }, `2026-12-22T${at}`);
// 窄手機配長地名：最容易被右邊切掉
for (const [n, q] of [['阿里山', '明天早上從新竹去阿里山'], ['從日月潭回', '後天從日月潭回新北'], ['桃園機場', '明天早上從台中去桃園機場']]) await shot(`20-窄手機${n}`, { ...M, width: 360, height: 740 }, q, async (p) => { await done(p); await sleep(3000); });
await shot('8-手機換日子', M, '初四從台中回台北', async (p) => { await done(p); await sleep(2500); await p.click('#w-date'); await sleep(3000); });
await shot('9-短程', D, '板橋去礁溪', async (p) => { await done(p); await sleep(4000); });
await shot('9-跨日', D, '除夕晚上十一點從台北回高雄', async (p) => { await done(p); await sleep(6000); });
await shot('9-桌機墾丁', D, '這週末從新竹去墾丁玩', async (p) => { await done(p); await sleep(6000); });
// 操作：每一步都真的點、拖、按鍵，再把畫面上的字印出來
await shot('操作', L, '我想去阿里山看日出', async (p) => {
  const t = () => p.evaluate(() => window.__app.text() + ' ｜ ' + (document.querySelector('#sub').checkVisibility() ? document.querySelector('#sub').textContent : ''));
  const log = async (n) => console.log('  ', n, '→', await t()), mid = (q) => p.$eval(q, (e) => { const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2, r.left, r.width]; });
  await sleep(600); console.log('   沒說起點 →', await t(), await p.$eval('#hint', (e) => e.textContent));
  await p.evaluate(() => [...document.querySelectorAll('#pick button')].find((b) => b.textContent === '台中').click()); await done(p); await sleep(3000); await log('補起點台中');
  let [x, y] = await mid('#w-time'); await p.mouse.move(x, y); await p.mouse.down(); await p.mouse.move(x + 60, y, { steps: 6 }); await p.mouse.move(x + 14 * 9, y, { steps: 6 }); await p.mouse.up(); await sleep(900); await log('大字往右拖 9 格');
  const [, by, bx, bw] = await mid('#hours'), hx = (h) => bx + (bw * h) / 24; await p.mouse.move(hx(8), by); await p.mouse.down(); await p.mouse.move(hx(13), by, { steps: 6 }); await p.mouse.move(hx(17), by, { steps: 6 }); await p.mouse.up(); await sleep(900); await log('天色帶拖到 17 點');
  await p.mouse.click(hx(9), by); await sleep(700); await log('點 9 點');
  await p.focus('#w-time'); await p.keyboard.press('ArrowLeft'); await sleep(700); await log('大字按左鍵'); await p.focus('#hours'); await p.keyboard.press('ArrowRight'); await p.keyboard.press('ArrowRight'); await sleep(700); await log('天色帶按右鍵兩次');
  await p.click('#w-date'); await sleep(2500); await p.evaluate(() => [...document.querySelectorAll('#pick .bar button')].find((x) => /後/.test(x.textContent)).click()); await sleep(1500); await p.evaluate(() => document.querySelectorAll('.days button:not([disabled])')[4].click()); await sleep(2500); await log('換日子（往後翻，第 5 格）');
  await p.evaluate(() => { const i = document.querySelector('#n-date'); i.value = '2027-02-09'; i.dispatchEvent(new Event('change')); }); await sleep(3000); await log('換日子（自己挑 2/9）'); await p.keyboard.press('Escape');
  await p.click('#w-dur'); await sleep(500); console.log('   路線選項 →', await p.$$eval('#pick .way', (b) => b.map((e) => [...e.children].map((c) => c.textContent).join(' ')).join('；'))); await p.evaluate(() => { const b = document.querySelectorAll('#pick .way'); b[b.length - 1].click(); }); await sleep(1800); await log('換最後一條路線'); await p.keyboard.press('Escape');
  await p.click('#w-to'); await p.type('#n-to', '火星'); await p.keyboard.press('Tab'); await sleep(400); console.log('   亂填地點 →', await p.$eval('#hint', (e) => e.textContent), '｜', await t());
  await p.click('#w-to'); await p.type('#n-to', '日月'); await sleep(300); await p.evaluate(() => document.querySelector('#pick .words button').click()); await sleep(3500); await log('改去日月潭（點選項）'); await p.click('#w-to'); await p.type('#n-to', '墾丁'); await p.keyboard.press('Enter'); await sleep(3500); await log('改去墾丁');
  const pin = () => p.evaluate(() => [document.querySelector('#pause').textContent, document.querySelector('#pin b').textContent].join(' ')); const a = await pin(); await p.click('#pause'); await sleep(200); const b1 = await pin(); await sleep(900); console.log('   暫停 →', a, '／', b1, '／過 1 秒', await pin());
  await p.click('#acc'); await sleep(300); console.log('   準不準 →', (await p.$eval('#about .body', (e) => e.textContent)).slice(0, 70)); await p.keyboard.press('Escape');
  await p.click('#again'); await sleep(1200); console.log('   重新問 →', await t()); await p.keyboard.press('Escape'); await p.evaluate(() => document.querySelectorAll('#try button')[0].click()); await done(p); await sleep(3000); await log('點第 1 個例句');
  const f = await p.evaluate(() => new Promise((r) => { let n = 0; const a = performance.now(); const g = () => (++n < 60 ? requestAnimationFrame(g) : r(60000 / (performance.now() - a))); requestAnimationFrame(g); })); console.log('   每秒張數', f.toFixed(0));
});
await b.close(); console.log(errs.length ? '有問題：\n' + errs.join('\n') : '沒有錯誤'); process.exitCode = errs.length ? 1 : 0;
