/* deck.js — 翻頁引擎。
 * 每頁 = { id, dur, html, draw(t) }：html 是文字層（DOM，手寫字型），draw(t) 用 p5.brush 一筆一筆畫（t＝進頁後秒數）。
 * 鍵盤：→／空白／PageDown 下一頁（動畫還在跑時先補完），← 上一頁，Home／End，F 全螢幕，R 重播本頁。
 * 網址 #12 直接跳第 12 頁；?export 給 Puppeteer 用（只畫完成狀態）；?v=5 是 5 分鐘版（頁序見 flow.js 的 SHORT，講稿用各頁的 short）。
 */
(function () {
  const D = (window.D = { slides: [], i: 0, t0: 0, T: 0, done: false, els: [] });
  const qs = new URLSearchParams(location.search);
  D.exportMode = qs.has('export');
  D.short = qs.get('v') === '5';
  // 5 分鐘版：白底，每頁底部是同一條路（路上寫四段的名字），不放右上角的段落牌；零件在 road.js
  if (D.short) { K.C.paper = '#ffffff'; document.documentElement.classList.add('v5'); }
  D.add = (s) => D.slides.push(Object.assign({ dur: 2.5, html: '', draw() {} }, s));

  D.SECS = D.short ? ['', '主題介紹', '資料前處理', '模型訓練與評估', '成果展示'] : ['', '做什麼', '資料來源', '模型訓練', '視覺化圖表', '結論'];
  /** 整份簡報的段落與頁序只在這裡定：parts＝[[段落, [頁 id…]], …]；每頁的段落（右上角指示牌）由這裡決定，沒列到的頁不播 */
  D.flow = function (parts) {
    const byId = new Map(D.slides.map((s) => [s.id, s])), out = [];
    parts.forEach(([sec, ids]) => ids.forEach((id) => {
      const s = byId.get(id);
      if (!s) { console.error('D.flow：找不到頁 ' + id); return; }
      s.sec = sec;
      if (D.short) {   // 5 分鐘版：講稿換成各頁的 short；頁數少，不放右上角的段落指示牌
        s.sign = false;
        if (typeof s.short !== 'string') console.error('5 分鐘版：這頁沒有短講稿 ' + id);
        s.notes = s.short || '';
      }
      out.push(s);
      byId.delete(id);
    }));
    if (!D.short) byId.forEach((s, id) => console.error('D.flow：這頁沒排進去 ' + id));
    D.slides = out;
    // 頁序定了，才把 D.ref 的記號換成頁碼；找不到的頁 id 留著記號，術語檢查會擋
    D.slides.forEach((s, i) => ['title', 'name', 'html', 'foot', 'notes'].forEach((k) => {
      if (typeof s[k] !== 'string') return;
      s[k] = s[k].replace(/\{\{頁:([\w-]+)\}\}/g, (m, id) => {
        const j = D.slides.findIndex((x) => x.id === id);
        if (j < 0) { console.error('D.ref：找不到頁 ' + id); return m; }
        return j === i + 1 ? '下一頁' : j === i - 1 ? '上一頁' : `第 ${j + 1} 頁`;
      });
    }));
  };
  /** 指到別頁一律用 D.ref('頁 id')：D.flow 排好頁序後換成「下一頁」「上一頁」或「第 N 頁」。寫死的「第 N 頁」加頁、換頁序就會指錯，shot.mjs 會擋 */
  D.ref = (id) => `{{頁:${id}}}`;
  /** 某一段的第一頁是第幾頁（1 起算） */
  D.firstPage = (sec) => D.slides.findIndex((s) => s.sec === sec) + 1;
  /** 一個文字元件：cls 見 deck.css；at＝第幾秒出現 */
  D.tx = (cls, x, y, s, at = 0, style = '') => `<div class="t ${cls}" data-at="${at}" style="left:${x}px;top:${y}px;${style}">${s}</div>`;
  /** 可以點開的區塊（頁面的 links：[{ url, name, box: [x, y, w, h] }]）：透明的 <a>，轉 PDF 會變成連結；pptx 由 w2_slides.py 照同一份座標加 */
  D.linkHtml = (L = []) => L.map(({ url, name, box: [x, y, w, h] }) => `<a class="hot" href="${url}" target="_blank" rel="noopener" aria-label="${name}" style="left:${x}px;top:${y}px;width:${w}px;height:${h}px"></a>`).join('');
  /** 標準頁：標題、右上角指示牌（段落，由 D.flow 決定；sign:false 不畫）、底部路面與資料來源 */
  D.page = function (o) {
    let html = '';
    if (o.title) html += D.tx('h1', 120, D.short ? 50 : 58, o.title, 0);
    html += o.html || '';
    if (o.foot) html += D.tx('src', 120, D.short ? Rd.Y + 71 : 992, o.foot, 0.6);
    const userDraw = o.draw || (() => {});
    D.add(Object.assign({}, o, { html, draw(t) {
      if (D.short && this.sec) Rd.base(); else if (this.street !== false) K.street(t, { at: 0.05 });
      if (this.sec && this.sign !== false) K.nav(t);
      userDraw(t);
    } }));
  };

  let stage, txt, hud;

  function fit() {
    const s = Math.min(innerWidth / 1920, innerHeight / 1080);
    stage.style.transform = `translate(${(innerWidth - 1920 * s) / 2}px, ${(innerHeight - 1080 * s) / 2}px) scale(${s})`;
  }

  /** 文字層元素在畫布座標的位置 [x, y, w, h]（排版完成後才準） */
  D.box = function (sel) {
    const e = typeof sel === 'string' ? txt.querySelector(sel) : sel;
    if (!e) return [0, 0, 0, 0];
    const r = e.getBoundingClientRect(), sr = stage.getBoundingClientRect(), k = 1920 / sr.width;
    return [(r.left - sr.left) * k, (r.top - sr.top) * k, r.width * k, r.height * k];
  };

  function mount() {
    const s = D.slides[D.i];
    const sign = s.sec && s.sign !== false ? D.tx('lab', 1688, 78, D.SECS[s.sec], 0.35, 'color:var(--paper);transform:translateX(-50%)') : '';
    const nav = D.short && s.sec ? Rd.navHtml(s.sec, D.i + 1, D.slides.length) : '';
    txt.innerHTML = sign + (s.html || '') + nav + D.linkHtml(s.links);   // 底部的路名和小車放最上層，頁面的底圖才不會蓋到車
    if (D.short) Rd.paint(txt);
    D.els = [...txt.querySelectorAll('[data-at]')];
    hud.textContent = `${D.i + 1} / ${D.slides.length}`;
    if (!D.exportMode) history.replaceState(null, '', '#' + (D.i + 1));
  }

  D.go = function (i, instant = false) {
    D.i = Math.max(0, Math.min(D.slides.length - 1, i));
    mount();
    D.t0 = performance.now() - (instant ? 1e6 : 0);
    D.done = false;
    document.documentElement.classList.toggle('instant', !!instant);
    if (D.exportMode) redraw(); else loop();
  };

  function finish() {
    D.t0 = performance.now() - 1e6;
    document.documentElement.classList.add('instant');
    loop();
  }

  function onKey(e) {
    const k = e.key;
    if (k === 'ArrowRight' || k === ' ' || k === 'PageDown' || k === 'Enter') {
      e.preventDefault();
      if (!D.done) finish();
      else if (D.i < D.slides.length - 1) D.go(D.i + 1);
    } else if (k === 'ArrowLeft' || k === 'PageUp' || k === 'Backspace') {
      e.preventDefault();
      D.go(D.i - 1, true);
    } else if (k === 'Home') D.go(0);
    else if (k === 'End') D.go(D.slides.length - 1, true);
    else if (k === 'r' || k === 'R') D.go(D.i);
    else if (k === 'f' || k === 'F') {
      if (document.fullscreenElement) document.exitFullscreen();
      else document.documentElement.requestFullscreen();
    }
  }

  async function setup() {
    stage = document.getElementById('stage');
    txt = document.getElementById('txt');
    hud = document.getElementById('hud');
    if (D.exportMode) document.documentElement.classList.add('export');
    pixelDensity(Number(qs.get('pd')) || 1);
    createCanvas(V.W, V.H, WEBGL).parent('cv');
    frameRate(30);
    noLoop();
    V.initBrushes();
    K.initBrushes();
    try { await Promise.all((D.short ? ['500 40px GoRound'] : ['700 40px Hand', '400 40px Hand']).map((f) => document.fonts.load(f, '連假返鄉'))); } catch (e) {}
    await document.fonts.ready;
    if (D.short) await Rd.load();
    fit();
    addEventListener('resize', fit);
    addEventListener('keydown', onKey);
    stage.addEventListener('click', (e) => e.target.closest('a') || onKey({ key: 'ArrowRight', preventDefault() {} }));
    const h = parseInt(location.hash.slice(1), 10);
    D.go(Number.isFinite(h) ? h - 1 : 0, D.exportMode);
    window.__ready = true;
  }

  function draw() {
    const s = D.slides[D.i];
    const t = D.fixedT != null ? D.fixedT : (performance.now() - D.t0) / 1000;
    D.T = t;
    resetMatrix();
    translate(-width / 2, -height / 2);
    V.mReset();
    V.tick = 0;
    V.resetBrush();
    background(K.C.paper);
    try { s.draw(t); } catch (err) { console.error(err); }
    V.flush();
    if (D.fixedT != null) textAt(t);
    else for (const e of D.els) e.classList.toggle('on', t >= Number(e.dataset.at));
    if (t > s.dur + 0.15) { D.done = true; noLoop(); }
  }

  /** 逐格輸出用：文字淡入照 t 算，不靠 CSS transition */
  function textAt(t) {
    for (const e of D.els) {
      const k = V.E.out3(V.clamp((t - Number(e.dataset.at)) / 0.45));
      e.style.transition = 'none';
      e.classList.toggle('on', k > 0);
      e.style.opacity = k;
      e.style.translate = `0 ${12 * (1 - k)}px`;
      if (e.tagName === 'svg') {
        const kd = V.E.out3(V.clamp((t - Number(e.dataset.at)) / 1.1));
        e.querySelectorAll('.draw').forEach((p) => { p.style.transition = 'none'; p.style.strokeDashoffset = 1 - kd; });
      }
    }
  }

  /** Puppeteer：第 i 頁（0 起算）在 t 秒的畫面；text=false 只留畫布 */
  window.renderAt = async function (i, t, text = true) {
    if (D.i !== i || !D.els.length && D.slides[i].html) { D.i = i; mount(); }
    document.getElementById('txt').style.visibility = text ? 'visible' : 'hidden';
    D.fixedT = t;
    await redraw();
    await new Promise((r) => requestAnimationFrame(r));
  };
  window.slideDur = (i) => D.slides[i].dur;

  /** Puppeteer：畫第 i 頁（0 起算）的完成狀態 */
  window.renderSlide = async function (i) {
    D.fixedT = null;
    D.go(i, true);
    await Promise.all([...document.querySelectorAll('#txt image')].map((e) => e.decode()));   // 圖沒解碼完就截圖會缺
    await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
  };

  window.setup = setup;
  window.draw = draw;
})();
