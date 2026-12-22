/* kit.js — 手繪的裝飾與標註（p5.brush）：路面、右上角指示牌、情報板、紅筆圈、底線、箭頭。
 * 圖表不在這裡畫：資料線、軸、長條、熱力格一律用 charts.js 的 SVG 照數值畫。
 * t 是進頁後秒數，reveal 0..1 是畫到哪裡。
 */
(function () {
  const K = (window.K = {});
  V.LINEART = false; // 允許上色（指示牌綠、情報板黑）

  K.C = {
    ink: '#22252a',
    ink2: '#545a60',
    pencil: '#9aa0a3',
    paper: '#eceeea',
    green: '#0d6a4d',
    red: '#c8302c',
    redSoft: '#f0c9c2',
    amber: '#f4a614',
    board: '#1b1d1f',
    band: '#c3c8c6',
    cream: '#f6f7f4',
  };

  K.initBrushes = function () {
    // 紅色麥克筆：圈重點用
    brush.add('marker', { type: 'default', weight: 6, scatter: 0.3, sharpness: 0.8, grain: 16, opacity: 225, spacing: 0.05, pressure: [0.9, 1, 0.85], rotate: 'none', noise: 0.1 });
    // 灰鉛筆：格線、輔助線
    brush.add('gray', { type: 'default', weight: 2.4, scatter: 0.45, sharpness: 0.6, grain: 10, opacity: 170, spacing: 0.07, pressure: [0.8, 1, 0.8], rotate: 'none', noise: 0.3 });
  };

  /** 進度：t 秒時、從 a 秒開始、花 d 秒，回傳 0..1（out2 緩動） */
  K.at = (t, a, d = 0.6, e = V.E.out2) => e(V.prog(t, a, d));

  /** 紅筆隨手圈（多繞一點、頭尾不閉合） */
  K.loop = function (cx, cy, rx, ry, o = {}) {
    const turns = o.turns || 1.12, n = 56, a0 = o.a0 == null ? -2.3 : o.a0, pts = [];
    for (let i = 0; i <= n; i++) {
      const u = i / n, a = a0 + u * turns * Math.PI * 2, k = 1 + 0.07 * (u - 0.5);
      pts.push([cx + Math.cos(a) * rx * k, cy + Math.sin(a) * ry * k]);
    }
    V.ink(pts, Object.assign({ brush: 'marker', color: K.C.red, w: 1, taper: [8, 26], wob: 2.2, step: 8 }, o));
  };

  /** 底線（微彎） */
  K.under = function (x, y, w, o = {}) {
    V.ink([[x, y + 2], [x + w * 0.5, y - 3], [x + w, y + 2]], Object.assign({ smooth: true, brush: 'marker', color: K.C.red, w: 0.9, taper: [6, 30], wob: 1.5 }, o));
  };

  /** 箭頭：沿點畫線，尾端兩撇 */
  K.arrow = function (pts, o = {}) {
    const op = Object.assign({ smooth: true, w: 0.9, taper: [4, 0], wob: 1.2, head: 22, reveal: 1, color: K.C.ink, brush: 'ink' }, o);
    const line = op.smooth ? V.smoothPts(pts, false, 12) : pts;
    // op.head 是箭頭兩撇的長度；V.ink 的 head 是筆尖壓力，不能傳過去（會在畫到一半時變成大黑點）
    V.ink(line, Object.assign({}, op, { smooth: false, head: 1 }));
    if (op.reveal < 0.98) return;
    const a = line[line.length - 1], b = line[line.length - 4] || line[0];
    const ang = Math.atan2(a[1] - b[1], a[0] - b[0]);
    [-0.5, 0.5].forEach((d, i) => {
      const x2 = a[0] - Math.cos(ang + d) * op.head, y2 = a[1] - Math.sin(ang + d) * op.head;
      V.ink([[x2, y2], a], { w: op.w, color: op.color, brush: op.brush, taper: [3, 0], wob: 0.4, seed: 40 + i, step: 6 });
    });
  };

  /** 每頁底部的路面：路緣一條墨線，下面一排車道虛線 */
  K.street = function (t, o = {}) {
    const y = o.y || 968, rv = K.at(t, o.at || 0, 0.9, V.E.io2);
    V.ink([[40, y + 2], [960, y - 1], [1880, y + 1]], { smooth: true, w: 1.25, reveal: rv, taper: [20, 40], wob: 1.4, seed: 11 });
    const dv = K.at(t, (o.at || 0) + 0.3, 0.9);
    for (let i = 0, x = 120; x < 1800; i++, x += 150) {
      const r = V.clamp(dv * 12 - i);
      if (r > 0) V.ink([[x, y + 16], [x + 70, y + 16]], { brush: 'gray', color: K.C.pencil, w: 1.1, reveal: r, taper: [4, 4], wob: 0.5, seed: 12 + i, step: 6 });
    }
  };

  /** 5 分鐘版每頁底部的路線導覽：一條國道綠的線、每段一個點，小車停在現在這一段（字在 D.navHtml） */
  K.progress = function (t, sec, n) {
    const Y = 1014, x = (k) => D.NAVX(k, n), rv = K.at(t, 0.05, 0.7, V.E.io2);
    V.ink([[x(1) - 140, Y], [x(n) + 140, Y]], { color: K.C.green, w: 0.9, reveal: rv, taper: [3, 3], wob: 0.5, seed: 1201 });
    for (let k = 1; k <= n; k++) V.dot(x(k), Y, k === sec ? 8 : 6, k <= sec ? K.C.green : K.C.pencil, { seed: 1210 + k });
  };

  // ------------------------------------------------------------ 形狀

  /** 圓角矩形的點 */
  K.rr = function (x, y, w, h, r) {
    r = Math.min(r, w / 2, h / 2);
    const p = [];
    [[x + w - r, y + r, -Math.PI / 2, 0], [x + w - r, y + h - r, 0, Math.PI / 2], [x + r, y + h - r, Math.PI / 2, Math.PI], [x + r, y + r, Math.PI, Math.PI * 1.5]].forEach(([cx, cy, a0, a1]) => {
      for (let i = 0; i <= 6; i++) { const a = a0 + ((a1 - a0) * i) / 6; p.push([cx + Math.cos(a) * r, cy + Math.sin(a) * r]); }
    });
    return p;
  };

  /** 上色＋描邊的封閉形狀（reveal 先描邊、後上色） */
  K.box = function (pts, o = {}) {
    V.shape(pts, { fill: o.fill === undefined ? K.C.cream : o.fill, alpha: o.alpha == null ? 1 : o.alpha, water: false, w: o.w == null ? 0.8 : o.w, reveal: o.reveal == null ? 1 : o.reveal, seed: o.seed || 1, closed: true, fillAt: o.fillAt == null ? 0.45 : o.fillAt, wob: o.wob == null ? 0.8 : o.wob, inkColor: o.ink, brush: o.brush, ink: o.noInk ? false : true });
  };

  // ------------------------------------------------------------ 國道設施

  /** 每頁右上角的國道指示牌（綠底），字在文字層 */
  K.nav = function (t, o = {}) {
    K.box(K.rr(1560, 54, 256, 78, 12), { fill: K.C.green, reveal: K.at(t, 0.15, 0.4), seed: 191, w: 0.8, fillAt: 0.2 });
  };

  /** 資訊可變標誌（情報板）：深色板面＋立柱＋LED 點陣；字在文字層（.led） */
  K.cms = function (x, y, w, h, o = {}) {
    const rv = o.reveal == null ? 1 : o.reveal, seed = o.seed || 500;
    if (o.post !== false) {
      V.ink([[x + w * 0.5, y + h], [x + w * 0.5, y + h + (o.postH || 120)]], { w: 1.6, reveal: rv, taper: [2, 2], wob: 0.6, seed: seed + 1 });
    }
    K.box(K.rr(x, y, w, h, 10), { fill: K.C.board, reveal: rv, seed: seed, w: 0.9, fillAt: 0.15 });
    if (rv < 0.6) return;
    const g = 14;
    for (let yy = y + 18; yy < y + h - 10; yy += g) {
      for (let xx = x + 18; xx < x + w - 10; xx += g) V.dot(xx, yy, 1.3, '#2b2e30', { seed: seed + xx * 3 + yy });
    }
  };

  /** 綠底白框的大型指示牌（路線牌、各段開頭的門架牌）；字在文字層 */
  K.guide = function (x, y, w, h, o = {}) {
    const rv = o.reveal == null ? 1 : o.reveal, seed = o.seed || 700;
    K.box(K.rr(x, y, w, h, 18), { fill: K.C.green, reveal: rv, seed, w: 0.9, fillAt: 0.2 });
    const rb = V.clamp((rv - 0.45) / 0.55);
    if (rb > 0) {
      const p = K.rr(x + 14, y + 14, w - 28, h - 28, 12);
      V.ink(p.concat([p[0]]), { color: '#ffffff', w: 0.75, reveal: rb, taper: [0, 0], wob: 0.35, seed: seed + 3 });
    }
  };

  /** 門架：兩根立柱＋桁架橫樑（橫樑上緣在 y、高 bh；柱子立到 ground） */
  K.gantry = function (x0, x1, y, ground, o = {}) {
    const rv = o.reveal == null ? 1 : o.reveal, seed = o.seed || 720, bh = o.bh || 40, a = x0 - 30, b = x1 + 30, k = o.w || 1;   // w：線的粗細倍率
    [x0, x1].forEach((x, i) => V.ink([[x, ground], [x, y + bh]], { w: 2.2 * k, reveal: rv, taper: [2, 2], wob: 0.4, seed: seed + i }));
    const rb = V.clamp(rv * 1.5 - 0.5);
    if (rb <= 0) return;
    V.ink([[a, y], [b, y]], { w: 1.8 * k, reveal: rb, taper: [2, 2], wob: 0.4, seed: seed + 5 });
    V.ink([[a, y + bh], [b, y + bh]], { w: 1.8 * k, reveal: rb, taper: [2, 2], wob: 0.4, seed: seed + 6 });
    const n = Math.max(2, Math.round((b - a) / bh)), st = (b - a) / n, zig = [];
    for (let i = 0; i <= n; i++) zig.push([a + i * st, i % 2 ? y + bh : y]);
    V.ink(zig, { w: 0.8 * k, reveal: rb, taper: [1, 1], wob: 0.3, seed: seed + 7 });
  };

  /** 小客車側面（base＝輪子著地的 y） */
  K.car = function (x, base, w, o = {}) {
    const rv = o.reveal == null ? 1 : o.reveal, seed = o.seed || 740, h = w * 0.34, P = (u, v) => [x + u * w, base - v * h];
    K.box([P(0.03, 0.2), P(0, 0.42), P(0.05, 0.56), P(0.25, 0.62), P(0.36, 1), P(0.68, 1), P(0.82, 0.62), P(0.97, 0.55), P(1, 0.36), P(0.98, 0.2)],
      { fill: o.fill || K.C.band, reveal: rv, seed, w: 0.9, fillAt: 0.3 });
    K.box([P(0.39, 0.9), P(0.51, 0.9), P(0.51, 0.66), P(0.3, 0.66)], { fill: K.C.paper, reveal: rv, seed: seed + 1, w: 0.6, fillAt: 0.3 });
    K.box([P(0.55, 0.9), P(0.66, 0.9), P(0.77, 0.66), P(0.55, 0.66)], { fill: K.C.paper, reveal: rv, seed: seed + 2, w: 0.6, fillAt: 0.3 });
    const r = w * 0.1;
    [0.24, 0.78].forEach((u, i) => K.box(V.ellipsePts(x + u * w, base - r, r, r, 22), { fill: K.C.ink, reveal: rv, seed: seed + 3 + i, w: 0.6, fillAt: 0.3 }));
  };

  // ------------------------------------------------------------ 限制頁的小圖示（s＝大約的邊長）
  /** 三角錐 */
  K.cone = function (cx, base, s, o = {}) {
    const rv = o.reveal == null ? 1 : o.reveal, seed = o.seed || 760;
    K.box([[cx - 0.3 * s, base], [cx - 0.07 * s, base - s], [cx + 0.07 * s, base - s], [cx + 0.3 * s, base]], { fill: K.C.red, reveal: rv, seed, w: 0.7, fillAt: 0.3 });
    K.box([[cx - 0.2 * s, base - 0.38 * s], [cx - 0.15 * s, base - 0.56 * s], [cx + 0.15 * s, base - 0.56 * s], [cx + 0.2 * s, base - 0.38 * s]], { fill: K.C.paper, reveal: rv, seed: seed + 1, w: 0.4, fillAt: 0.3 });
    V.ink([[cx - 0.46 * s, base], [cx + 0.46 * s, base]], { w: 1.6, reveal: rv, taper: [2, 2], wob: 0.3, seed: seed + 2 });
  };
  /** 禁止進入（紅圓白槓） */
  K.noEntry = function (cx, cy, r, o = {}) {
    const rv = o.reveal == null ? 1 : o.reveal, seed = o.seed || 770;
    K.box(V.ellipsePts(cx, cy, r, r, 30), { fill: K.C.red, reveal: rv, seed, w: 0.7, fillAt: 0.3 });
    K.box([[cx - 0.62 * r, cy - 0.17 * r], [cx + 0.62 * r, cy - 0.17 * r], [cx + 0.62 * r, cy + 0.17 * r], [cx - 0.62 * r, cy + 0.17 * r]], { fill: '#ffffff', reveal: rv, seed: seed + 1, w: 0, noInk: true, fillAt: 0 });
  };
  /** 日曆；mark:[列, 行] 用紅筆圈一格 */
  K.calendar = function (x, y, s, o = {}) {
    const rv = o.reveal == null ? 1 : o.reveal, seed = o.seed || 780, h = s * 0.9;
    K.box(K.rr(x, y, s, h, 6), { fill: K.C.cream, reveal: rv, seed, w: 0.7, fillAt: 0.3 });
    K.box(K.rr(x, y, s, h * 0.24, 6), { fill: K.C.ink2, reveal: rv, seed: seed + 1, w: 0.5, fillAt: 0.3 });
    if (rv < 0.6) return;
    for (let i = 0; i < 3; i++) for (let j = 0; j < 4; j++) V.dot(x + s * (0.17 + j * 0.22), y + h * (0.42 + i * 0.2), 2.6, K.C.ink2, { seed: seed + i * 7 + j });
    if (o.mark) K.loop(x + s * (0.17 + o.mark[1] * 0.22), y + h * (0.42 + o.mark[0] * 0.2), s * 0.15, s * 0.12, { reveal: V.clamp((rv - 0.6) / 0.4), seed: seed + 9, w: 0.7 });
  };
  /** 時鐘 */
  K.clock = function (cx, cy, r, o = {}) {
    const rv = o.reveal == null ? 1 : o.reveal, seed = o.seed || 790;
    K.box(V.ellipsePts(cx, cy, r, r, 30), { fill: K.C.cream, reveal: rv, seed, w: 0.8, fillAt: 0.3 });
    V.ink([[cx, cy], [cx, cy - r * 0.65]], { w: 1.2, reveal: rv, taper: [1, 1], wob: 0.2, seed: seed + 1 });
    V.ink([[cx, cy], [cx + r * 0.45, cy + r * 0.2]], { w: 1.2, reveal: rv, taper: [1, 1], wob: 0.2, seed: seed + 2 });
  };
})();
