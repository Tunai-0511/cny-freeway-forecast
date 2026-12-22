/* charts.js — 圖表一律用 SVG 照數值精準畫：資料線、區間帶、軸、格線、長條、熱力格都不加抖動。
 * 手繪筆觸（p5.brush，kit.js）只用在裝飾與標註：底部路面、指示牌、情報板、紅筆圈。
 * 每個 G.svg(...) 是一層蓋滿畫面的 SVG（座標＝1920×1080 畫布座標），放在文字層，跟文字一樣用 data-at 控制出現時間。
 */
(function () {
  const G = (window.G = {});

  /** 線性比例尺 */
  G.lin = (d0, d1, r0, r1) => (v) => r0 + ((v - d0) * (r1 - r0)) / (d1 - d0);
  const n1 = (v) => (Math.round(v * 10) / 10).toString();
  const attrs = (o) => Object.entries(o).filter(([, v]) => v != null && v !== false).map(([k, v]) => `${k}="${v}"`).join(' ');

  /** 一層 SVG */
  G.svg = (inner, at = 0) => `<svg class="t chart" data-at="${at}" style="left:0;top:0" width="1920" height="1080" viewBox="0 0 1920 1080">${inner}</svg>`;

  G.d = (pts) => pts.map((p, i) => (i ? 'L' : 'M') + n1(p[0]) + ' ' + n1(p[1])).join('');

  /** 折線／多邊形。draw:true 進場時沿線畫出（不能和 dash 同時用） */
  G.path = (pts, o = {}) => `<path ${attrs({
    d: G.d(pts) + (o.close ? 'Z' : ''), fill: o.fill || 'none', 'fill-opacity': o.fo,
    stroke: o.stroke === undefined ? (o.fill ? 'none' : K.C.ink) : o.stroke, 'stroke-width': o.w == null ? 3 : o.w,
    'stroke-dasharray': o.draw ? null : o.dash, 'stroke-linejoin': 'round', 'stroke-linecap': o.cap || 'round',
    pathLength: o.draw ? 1 : null, class: o.draw ? 'draw' : null, opacity: o.op,
  })}/>`;
  G.line = (x1, y1, x2, y2, o = {}) => G.path([[x1, y1], [x2, y2]], Object.assign({ cap: 'butt' }, o));
  G.rect = (x, y, w, h, o = {}) => `<rect ${attrs({ x: n1(x), y: n1(y), width: n1(Math.max(0, w)), height: n1(Math.max(0, h)), rx: o.rx, fill: o.fill || K.C.ink, 'fill-opacity': o.fo, stroke: o.stroke, 'stroke-width': o.w, 'stroke-dasharray': o.dash })}/>`;
  G.dot = (x, y, r, o = {}) => `<circle ${attrs({ cx: n1(x), cy: n1(y), r, fill: o.fill || K.C.ink, stroke: o.stroke, 'stroke-width': o.w })}/>`;

  /** 有缺值的序列：切成好幾段折線 */
  G.series = (vals, px, py, o = {}) => {
    const segs = [];
    let cur = [];
    vals.forEach((v, i) => {
      if (v == null) { if (cur.length) segs.push(cur); cur = []; return; }
      cur.push([px(i), py(v)]);
    });
    if (cur.length) segs.push(cur);
    return segs.map((s) => (s.length > 1 ? G.path(s, o) : G.dot(s[0][0], s[0][1], (o.w || 3) / 2, { fill: o.stroke || K.C.ink }))).join('');
  };

  /** 區間帶：上緣、下緣兩條序列 */
  G.band = (hi, lo, px, py, o = {}) => {
    const top = hi.map((v, i) => [px(i), py(v)]), bot = lo.map((v, i) => [px(i), py(v)]).reverse();
    return G.path(top.concat(bot), Object.assign({ fill: K.C.band, fo: 0.7, close: true, stroke: 'none' }, o));
  };

  /** 文字寬度估計（px）：中日文全形 1 字寬，英數約 0.56 字寬 */
  G.tw = (s, px) => [...String(s).replace(/<[^>]+>/g, '')].reduce((a, ch) => a + (/[⺀-￯]/.test(ch) ? 1 : 0.56), 0) * px;

  /** y 軸：格線（SVG）＋刻度字（HTML）；ticks 是數值清單 */
  G.yAxis = function ({ x0, x1, ticks, py, fmt = String, at = 0, size = 24, grid = true }) {
    let svg = '', html = '';
    ticks.forEach((v) => {
      if (grid) svg += G.line(x0, py(v), x1, py(v), { stroke: K.C.band, w: 1.5 });
      html += D.tx('sm', x0 - 14, py(v) - size * 0.62, fmt(v), at, `transform:translateX(-100%);font-size:${size}px`);
    });
    return { svg, html };
  };

  /** x 軸刻度字 */
  G.xTicks = function ({ ticks, px, y, fmt = String, at = 0, size = 24 }) {
    return ticks.map((v) => D.tx('sm c', px(v), y, fmt(v), at, `font-size:${size}px`)).join('');
  };

  /** 圖下的符號說明。items：{kind:'line'|'dash'|'band'|'rect'|'dot'|'ring'|'vtick', color, label, w} */
  G.legend = function (items, x, y, at = 0, size = 24) {
    let svg = '', html = '', cx = x;
    const cy = y + size * 0.62;
    items.forEach((it) => {
      const c = it.color || K.C.ink;
      if (it.kind === 'line') svg += G.line(cx, cy, cx + 44, cy, { stroke: c, w: it.w || 4, cap: 'round' });
      else if (it.kind === 'dash') svg += G.line(cx, cy, cx + 44, cy, { stroke: c, w: it.w || 2.5, dash: it.dash || '8 6' });
      else if (it.kind === 'band') svg += G.rect(cx, cy - 12, 44, 24, { fill: c, fo: it.fo == null ? 0.7 : it.fo });
      else if (it.kind === 'rect') svg += G.rect(cx + 6, cy - 14, 32, 28, { fill: c, stroke: it.stroke, w: it.stroke ? 1.5 : null });
      else if (it.kind === 'dot') svg += G.dot(cx + 22, cy, it.r || 9, { fill: c });
      else if (it.kind === 'vtick') svg += G.line(cx + 22, cy - 16, cx + 22, cy + 16, { stroke: c, w: it.w || 3.5 });
      else if (it.kind === 'ring') svg += G.dot(cx + 22, cy, it.r || 8, { fill: K.C.paper, stroke: c, w: 3 });
      html += D.tx('sm', cx + 56, y, it.label, at, `font-size:${size}px;color:var(--ink)`);
      cx += 56 + G.tw(it.label, size) + 48;
    });
    return { svg, html, width: cx - x };
  };

  /** 塞車倍數（行車時間 ÷ 不塞時間）的分級顏色：同一個色相由淺到深 */
  G.LEVELS = [
    { max: 1.1, color: '#dde1dd', label: '不到 1.1 倍' },
    { max: 1.3, color: '#f0d0c8', label: '1.1～1.3' },
    { max: 1.6, color: '#e39383', label: '1.3～1.6' },
    { max: 2.0, color: '#cc5241', label: '1.6～2' },
    { max: Infinity, color: '#93231f', label: '2 倍以上' },
  ];
  G.ratioColor = (r) => (r == null ? null : G.LEVELS.find((l) => r < l.max).color);

  /** 圖旁的說明欄：一段一段往下排，段與段之間一條細線（gap＝每段的起點間距） */
  G.side = function (items, { x, y, w, gap, at = 0.8, size = 30, step = 0.15 }) {
    let svg = '', html = '';
    items.forEach((s, i) => {
      const yy = y + i * gap;
      if (i) svg += G.line(x, yy - 24, x + w, yy - 24, { stroke: K.C.band, w: 1.5 });
      html += D.tx('p', x, yy, s, at + i * step, `width:${w}px;font-size:${size}px`);
    });
    return G.svg(svg, at) + html;
  };

  /** 數字：句子裡的重點數字（紅、放大），單位留原字級 */
  G.em = (v) => `<span class="em">${v}</span>`;

  /** 長條上的手繪紅圈要對準的中心 */
  G.center = (x, y, w, h) => [x + w / 2, y + h / 2];
})();
