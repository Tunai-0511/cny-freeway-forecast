/* road.js — 5 分鐘版（?v=5）的共用零件。設計規則：
 * - 路面就是圖表：資料畫在柏油路上，色帶、長條、車的位置都照數值（SVG，不抖）；路身和標線用 p5.brush 畫。車、門架、封面的遠景是 GPT 生成的插圖（img/），圖裡不放文字和數字。
 * - 每頁底部是同一條路，左右兩端同高、虛線間距整除頁寬，換頁往左推的時候接得起來；路上寫四段的名字，綠色小車停在現在這一段。
 * - 顏色只給路況：順（綠）、塞（橘）、很塞（紅）。預測的數字寫在情報板上（琥珀色點陣），真實紀錄的重點數字用紅字。
 */
(function () {
  if (!D.short) return;
  const Rd = (window.Rd = {});
  const INK = K.C.ink;
  const C = (Rd.C = {
    asphalt: '#42484f', grit1: '#59616a', grit2: '#30353b', paint: '#f3f4f0', yellow: '#f2b632',   // 柏油、標線
    base: '#e4e8e3', hero: '#2f9e76', led: '#ffb42e', ledOff: '#2c2f33', board: '#191b1e',
    ok: '#63bd8f', slow: '#f0a033', jam: '#cf332d',   // 順、塞、很塞（色弱也分得開，投影機洗白了還看得到）
  });

  V.C.ink = '#3f464d';   // 筆刷會疊色，用淺一點的灰，疊出來才是鋼構的深灰，不是死黑

  // ------------------------------------------------------------ 路
  /** 標線：不透明的漆，邊緣有一點毛（筆刷畫在深色上會疊成髒色，所以用色塊） */
  Rd.stripe = function (x0, x1, y, w, color, seed) {
    const r = V.rng(seed), n = Math.max(2, Math.round((x1 - x0) / 9)), up = [], dn = [];
    for (let i = 0; i <= n; i++) { const x = x0 + ((x1 - x0) * i) / n; up.push([x, y - w / 2 + (r() - 0.5) * 0.7]); dn.unshift([x, y + w / 2 + (r() - 0.5) * 0.7]); }
    V.fill(up.concat(dn), { color, seed, step: 2.5 });   // 取樣要密，不然轉角會被削成斜的
  };
  Rd.Y = 968;   // 底部那條路的上緣
  /** 底部的路（每頁都一樣，兩端不抖，換頁才接得起來） */
  Rd.base = function () {
    const y = Rd.Y;
    V.fill([[-20, y], [1940, y], [1940, 1100], [-20, 1100]], { color: C.base, seed: 5 });
    V.ink([[-20, y], [1940, y]], { w: 1.15, wob: 0, taper: [0, 0], seed: 11 });
    for (let x = 40; x < 1920; x += 160) Rd.stripe(x, x + 80, y + 60, 6, '#ffffff', 12);
  };
  /** 柏油路面：底色、顆粒、上緣黃線、下緣白線；lanes 是車道虛線的 y */
  Rd.asphalt = function (x0, y0, x1, y1, o = {}) {
    const seed = o.seed || 300, r = V.rng(seed);
    V.fill([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], { color: C.asphalt, seed, step: 2 });
    const n = ((x1 - x0) * (y1 - y0)) / (o.grit || 520);
    for (let i = 0; i < n; i++) V.dot(x0 + 3 + r() * (x1 - x0 - 6), y0 + 3 + r() * (y1 - y0 - 6), 0.7 + r() * 0.9, r() < 0.55 ? C.grit1 : C.grit2, { seed: seed + i });
    const m = o.margin == null ? 8 : o.margin;
    Rd.stripe(x0, x1, y0 + m, 5, C.yellow, seed + 1);
    Rd.stripe(x0, x1, y1 - m, 5, C.paint, seed + 2);
    (o.lanes || []).forEach((y, k) => { for (let x = x0 + 36; x < x1 - 60; x += 128) Rd.stripe(x, x + 64, y, 5, C.paint, seed + 5 + k); });
  };

  // ------------------------------------------------------------ 插圖素材（img/，build_art.py 產生；尺寸在 src/art.js）
  const ART = window.ART;
  /** 放一張圖：寬 w，高照比例（或指定 h）；ver 指定哪個版本，沒指定時小圖用縮小版 */
  Rd.img = (k, x, y, w, h, ver) => {
    const a = ART[k];
    return `<image href="${a[ver] || (a.small && w < 280 * (k === 'gantry' ? 1.5 : 0.4) ? a.small : a.src)}" x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${w.toFixed(1)}" height="${(h || (w * a.h) / a.w).toFixed(1)}" preserveAspectRatio="none"/>`;
  };
  /** 全部先載入解碼，換頁時才不會閃一下 */
  Rd.load = () => Promise.all(Object.values(ART).flatMap((a) => [a.src, a.small, a.bare, a.off]).filter(Boolean).map((src) => { const i = new Image(); i.src = src; (Rd.kept = Rd.kept || []).push(i); return i.decode(); }));
  /** 車子側面，車頭朝右。front＝車頭的 x、ground＝輪子著地的 y、w＝車長 */
  Rd.car = (k, front, ground, w) => Rd.img(k, front - w, ground - (w * ART[k].h) / ART[k].w, w);
  /** 車尾＋地上的影子。cx＝中心、ground＝輪子著地的 y、w＝車寬 */
  Rd.rear = (k, cx, ground, w, ver) => `<ellipse cx="${cx.toFixed(1)}" cy="${(ground - w * 0.015).toFixed(1)}" rx="${(w * 0.51).toFixed(1)}" ry="${(w * 0.05).toFixed(1)}" fill="#15171a" fill-opacity="0.5"/>` + Rd.img(k, cx - w / 2, ground - (w * ART[k].h) / ART[k].w, w, 0, ver);

  // ------------------------------------------------------------ 情報板：真的點陣
  /** lines：[{ t:'6時出發', d:24 }…]，d＝字高幾個點；pitch＝點距 px。字的內容同時放一份看不見的，版面檢查和術語檢查讀得到 */
  Rd.led = function (x, y, w, h, lines, o = {}) {
    const p = o.pitch || 4, cfg = JSON.stringify({ w, h, p, lines, gap: o.gap || 6 });
    return `<div class="t led" data-at="${o.at || 0}" data-led='${cfg}' style="left:${x}px;top:${y}px;font-size:${Math.min(...lines.map((l) => l.d)) * p}px"><canvas style="display:block;width:${w}px;height:${h}px"></canvas><span class="sr">${lines.map((l) => l.t).join('，')}</span></div>`;
  };
  /** 換頁後把情報板畫出來（要等字型載入） */
  Rd.paint = function (root) {
    root.querySelectorAll('[data-led]').forEach((e) => {
      const o = JSON.parse(e.dataset.led), cv = e.querySelector('canvas'), k = window.devicePixelRatio || 1, pad = 14;
      cv.width = Math.round(o.w * k); cv.height = Math.round(o.h * k);
      const g = cv.getContext('2d');
      g.scale(k, k);
      g.fillStyle = C.board; g.strokeStyle = INK; g.lineWidth = 4;
      g.beginPath(); g.roundRect(2, 2, o.w - 4, o.h - 4, 12); g.fill(); g.stroke();
      const cols = Math.floor((o.w - 2 * pad) / o.p), rows = Math.floor((o.h - 2 * pad) / o.p);
      const ox = (o.w - cols * o.p) / 2, oy = (o.h - rows * o.p) / 2;
      const m = document.createElement('canvas');
      m.width = cols; m.height = rows;
      const q = m.getContext('2d', { willReadFrequently: true });
      q.fillStyle = '#fff'; q.textBaseline = 'middle';
      const sum = o.lines.reduce((a, l) => a + l.d, 0) + o.gap * (o.lines.length - 1);
      let yy = Math.round((rows - sum) / 2);
      o.lines.forEach((l) => {
        q.font = `${l.wt || 500} ${l.d}px GoRound`;
        const tw = q.measureText(l.t).width;
        if (tw > cols) console.error(`情報板的字太長：「${l.t}」要 ${Math.ceil(tw)} 點，只有 ${cols} 點`);
        q.fillText(l.t, l.left == null ? Math.round((cols - tw) / 2) : l.left, yy + l.d * 0.52);
        yy += l.d + o.gap;
      });
      const a = q.getImageData(0, 0, cols, rows).data;
      for (let j = 0; j < rows; j++) for (let i = 0; i < cols; i++) {
        const lit = a[(j * cols + i) * 4 + 3] > 118;
        g.fillStyle = lit ? C.led : C.ledOff;
        g.beginPath(); g.arc(ox + (i + 0.5) * o.p, oy + (j + 0.5) * o.p, o.p * (lit ? 0.46 : 0.26), 0, 7); g.fill();
      }
    });
  };

  // ------------------------------------------------------------ 指示牌、立柱
  /** 綠底白框的牌子（SVG，字在文字層） */
  Rd.plate = function (x, y, w, h) {
    const r = Math.min(16, h * 0.24), b = Math.max(5, Math.min(10, h * 0.08));
    return G.rect(x, y, w, h, { fill: K.C.green, stroke: INK, w: 3.5, rx: r }) + G.rect(x + b, y + b, w - 2 * b, h - 2 * b, { fill: 'none', stroke: '#ffffff', w: h > 100 ? 3.5 : 2.2, rx: Math.max(3, r - b * 0.6) });
  };
  /** 立柱（SVG）：鋼管，左邊亮、右邊暗 */
  Rd.post = (x, y0, y1) => G.rect(x - 6, y0, 12, y1 - y0, { fill: '#8b969c', stroke: INK, w: 3 }) + G.rect(x - 3.5, y0, 3, y1 - y0, { fill: '#b9c4c9' });
  /** 小圖例：順、塞、很塞（一小段路況色帶） */
  Rd.levels = function (x, y, items, at) {
    let svg = '', html = '', cx = x;
    items.forEach(([k, label]) => {
      svg += G.rect(cx, y + 9, 40, 16, { fill: C[k], rx: 3 });
      html += D.tx('sm', cx + 50, y, label, at);
      cx += 50 + G.tw(label, 26) + 40;
    });
    return G.svg(svg, at) + html;
  };

  // ------------------------------------------------------------ 路上的四段名字、頁碼
  Rd.NAV = [0, 300, 700, 1100, 1500];
  Rd.navHtml = function (sec, page, total) {
    let h = G.svg(Rd.car('hero_side', Rd.NAV[sec] - 24, Rd.Y + 45, 96), 0.1);
    for (let k = 1; k < D.SECS.length; k++) h += D.tx('nav' + (k === sec ? ' cur' : ''), Rd.NAV[k], Rd.Y + 10, D.SECS[k], 0.1);
    return h + D.tx('nav', 1800, Rd.Y + 10, `${page}/${total}`, 0.1, 'transform:translateX(-100%)');
  };
})();
