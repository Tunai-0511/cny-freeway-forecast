/* road.js — 5 分鐘版（?v=5）的共用零件。設計規則：
 * - 路面就是圖表：資料畫在柏油路上，色帶、長條、車的位置都照數值（SVG，不抖）；路身、標線、門架、遠山是裝飾，用 p5.brush 畫。
 * - 每頁底部是同一條路，左右兩端同高、虛線間距整除頁寬，換頁往左推的時候接得起來；路上寫四段的名字，綠色小車停在現在這一段。
 * - 顏色只給路況：順（綠）、塞（橘）、很塞（紅）。預測的數字寫在情報板上（琥珀色點陣），真實紀錄的重點數字用紅字。
 */
(function () {
  if (!D.short) return;
  const Rd = (window.Rd = {});
  const INK = K.C.ink;
  const C = (Rd.C = {
    asphalt: '#42484f', grit1: '#59616a', grit2: '#30353b', paint: '#f3f4f0', yellow: '#f2b632',   // 柏油、標線
    base: '#e4e8e3', glass: '#dfe9ee', hero: '#2f9e76', led: '#ffb42e', ledOff: '#2c2f33', board: '#191b1e',
    ok: '#63bd8f', slow: '#f0a033', jam: '#cf332d',   // 順、塞、很塞（色弱也分得開，投影機洗白了還看得到）
  });

  V.C.ink = '#3f464d';   // 筆刷會疊色，用淺一點的灰，疊出來才是鋼構的深灰，不是死黑

  // ------------------------------------------------------------ 路
  /** 標線：不透明的漆，邊緣有一點毛（筆刷畫在深色上會疊成髒色，所以用色塊） */
  Rd.stripe = function (x0, x1, y, w, color, seed) {
    const r = V.rng(seed), n = Math.max(2, Math.round((x1 - x0) / 9)), up = [], dn = [];
    for (let i = 0; i <= n; i++) { const x = x0 + ((x1 - x0) * i) / n; up.push([x, y - w / 2 + (r() - 0.5) * 1.5]); dn.unshift([x, y + w / 2 + (r() - 0.5) * 1.5]); }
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

  // ------------------------------------------------------------ 車（SVG）
  let clipN = 0;
  const st = (w, o = {}) => `stroke="${o.c || INK}" stroke-width="${w}" stroke-linejoin="round" stroke-linecap="round"`;
  /** 小客車側面，車頭朝右。front＝車頭的 x、ground＝輪子著地的 y、w＝車長；frac＝只塗左邊這個比例；bags＝車頂綁行李 */
  Rd.car = function (front, ground, w, fill, o = {}) {
    const s = w / 200, k = Math.max(3.2, 2.2 / s);   // 線寬照車的大小換算，小車的線不會糊成一團
    const body = 'M12 66C7 66 4 63 4 57L5 44C6 37 9 34 16 32L27 14C30 8 34 6 41 6L103 6C112 6 118 8 125 13L148 31L177 36C190 39 196 45 196 55L196 60C196 64 194 66 190 66Z';
    let g = '';
    if (o.bags) {
      g += `<rect x="42" y="-15" width="33" height="19" rx="5" fill="#d8dcd7" ${st(k)}/><rect x="72" y="-10" width="30" height="14" rx="4" fill="#f4f5f2" ${st(k)}/><path d="M52 -15L52 4M66 -15L66 4M36 4L110 4" fill="none" ${st(k)}/>`;
    }
    g += `<path d="${body}" fill="${o.frac == null ? fill : '#ffffff'}"/>`;
    if (o.frac > 0) {
      const id = `cp${clipN++}`;
      g += `<clipPath id="${id}"><rect x="0" y="-20" width="${(200 * o.frac).toFixed(1)}" height="110"/></clipPath><path d="${body}" fill="${fill}" clip-path="url(#${id})"/>`;
    }
    g += `<path d="M5 54L196 54L196 60C196 64 194 66 190 66L12 66C7 66 4 63 4 57Z" fill="${INK}" fill-opacity="0.16"/>`;   // 側裙的陰影
    g += `<path d="${body}" fill="none" ${st(k)}/>`;
    g += `<path d="M27 31L36 17C37 14 39 13 43 13L66 13L66 31Z M73 13L102 13C108 13 112 14 116 17L134 31L73 31Z" fill="${C.glass}" ${st(k * 0.8)}/>`;
    g += `<path d="M69.5 33L69.5 60M79 41L89 41M50 41L59 41" fill="none" ${st(k * 0.7)}/>`;
    g += `<path d="M4.5 40L14 40L14 49L4.5 49Z" fill="${C.jam}" ${st(k * 0.6)}/><path d="M182 41L194 46L195 52L182 50Z" fill="#ffe9a8" ${st(k * 0.6)}/>`;
    [44, 155].forEach((cx) => { g += `<circle cx="${cx}" cy="66" r="18" fill="${INK}"/><circle cx="${cx}" cy="66" r="8.5" fill="#e9ecea"/><circle cx="${cx}" cy="66" r="2.6" fill="${INK}"/>`; });
    return `<g transform="translate(${(front - w).toFixed(1)} ${(ground - 84 * s).toFixed(1)}) scale(${s.toFixed(4)})"${o.op ? ` opacity="${o.op}"` : ''}>${g}</g>`;
  };
  /** 車尾（封面塞車用）。cx＝中心、ground＝輪子著地的 y、w＝車寬；kind：car、suv、bus；on＝煞車燈亮 */
  Rd.rear = function (cx, ground, w, fill, o = {}) {
    const s = w / 200, k = Math.max(3.4, 1.7 / s), kind = o.kind || 'car', lamp = o.on === false ? '#8d2f2b' : '#ff3b30';
    let g = `<ellipse cx="100" cy="170" rx="98" ry="8" fill="#15171a" opacity="0.45"/>`;
    g += `<rect x="20" y="132" width="34" height="40" rx="8" fill="${INK}"/><rect x="146" y="132" width="34" height="40" rx="8" fill="${INK}"/>`;
    if (kind === 'bus') {
      g += `<path d="M12 150L12 -92Q12 -112 32 -112L168 -112Q188 -112 188 -92L188 150Q188 158 180 158L20 158Q12 158 12 150Z" fill="${fill}" ${st(k)}/>`;
      g += `<path d="M30 -30L30 -84Q30 -94 40 -94L160 -94Q170 -94 170 -84L170 -30Z" fill="#39434c" ${st(k * 0.8)}/><path d="M12 -8L188 -8M12 96L188 96" ${st(k * 0.8)}/>`;
      g += `<rect x="20" y="60" width="26" height="28" rx="6" fill="${lamp}" ${st(k * 0.6)}/><rect x="154" y="60" width="26" height="28" rx="6" fill="${lamp}" ${st(k * 0.6)}/>`;
      g += `<rect x="72" y="112" width="56" height="22" rx="3" fill="#ffffff" ${st(k * 0.6)}/>`;
      return `<g transform="translate(${(cx - w / 2).toFixed(1)} ${(ground - 172 * s).toFixed(1)}) scale(${s.toFixed(4)})">${g}</g>`;
    }
    const top = kind === 'suv' ? -8 : 14;
    if (o.bags) g += `<rect x="56" y="${top - 34}" width="50" height="32" rx="6" fill="#d8dcd7" ${st(k)}/><rect x="104" y="${top - 26}" width="40" height="24" rx="5" fill="#f4f5f2" ${st(k)}/><path d="M50 ${top - 2}L150 ${top - 2}M72 ${top - 34}L72 ${top - 2}M90 ${top - 34}L90 ${top - 2}" fill="none" ${st(k * 0.9)}/>`;
    g += `<path d="M30 78L${kind === 'suv' ? 38 : 48} ${top + 14}Q${kind === 'suv' ? 40 : 52} ${top} 66 ${top}L134 ${top}Q${kind === 'suv' ? 160 : 148} ${top} ${kind === 'suv' ? 162 : 152} ${top + 14}L170 78Z" fill="${fill}" ${st(k)}/>`;
    g += `<path d="M48 72L${kind === 'suv' ? 53 : 61} ${top + 18}Q${kind === 'suv' ? 54 : 63} ${top + 11} 71 ${top + 11}L129 ${top + 11}Q${kind === 'suv' ? 146 : 137} ${top + 11} ${kind === 'suv' ? 147 : 139} ${top + 18}L152 72Z" fill="#39434c" ${st(k * 0.8)}/>`;
    g += `<path d="M12 100Q12 80 32 77L168 77Q188 80 188 100L188 138Q188 150 176 150L24 150Q12 150 12 138Z" fill="${fill}" ${st(k)}/>`;
    g += `<rect x="18" y="86" width="40" height="19" rx="6" fill="${lamp}" ${st(k * 0.6)}/><rect x="142" y="86" width="40" height="19" rx="6" fill="${lamp}" ${st(k * 0.6)}/>`;
    if (o.on !== false) g += `<rect x="84" y="${top + 5}" width="32" height="5" rx="2" fill="${lamp}"/>`;
    g += `<rect x="74" y="100" width="52" height="20" rx="3" fill="#ffffff" ${st(k * 0.6)}/><path d="M14 128L186 128" ${st(k * 0.7)}/>`;
    return `<g transform="translate(${(cx - w / 2).toFixed(1)} ${(ground - 172 * s).toFixed(1)}) scale(${s.toFixed(4)})">${g}</g>`;
  };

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
  /** 立柱（筆刷） */
  Rd.post = (x, y0, y1, seed = 400, w = 2) => V.ink([[x, y0], [x, y1]], { w, wob: 0.3, taper: [0, 0], seed });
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
    let h = G.svg(Rd.car(Rd.NAV[sec] - 24, Rd.Y + 45, 96, C.hero, { bags: true }), 0.1);
    for (let k = 1; k < D.SECS.length; k++) h += D.tx('nav' + (k === sec ? ' cur' : ''), Rd.NAV[k], Rd.Y + 10, D.SECS[k], 0.1);
    return h + D.tx('nav', 1800, Rd.Y + 10, `${page}/${total}`, 0.1, 'transform:translateX(-100%)');
  };
})();
