// 幾點出門：2027 春節國道逐時預測（平面版）
// 一列＝一天，往右＝出發時刻；格子顏色＝行車時間是不塞時的幾倍，格子裡＝預估要開幾分鐘。
// 3D 桌上模型版留在 video/diorama/，給系統介紹影片用。
import { parseLocal, needFromAI, mergeNeed, plan } from './plan.js';

const FC = window.FC;
const DAYS = FC.days;
const ND = DAYS.length, NH = 24;
const ROUTES = Object.fromEntries(FC.corridors.map((c) => [c.code, c]));
// 每條路：[路線牌, 離開台北的方向, 回台北的方向]
const PAIRS = [
  ['國1', 'N1_TPE_TXG', 'N1_TXG_TPE'],
  ['國1', 'N1_TPE_KHH', 'N1_KHH_TPE'],
  ['國3', 'N3_TPE_TXG', 'N3_TXG_TPE'],
  ['國5', 'N5_TPE_ILA', 'N5_ILA_TPE'],
];
// 和簡報 deck/src/charts.js 的 G.LEVELS 同一組：行車時間是不塞時的幾倍
const LEVELS = [
  { max: 1.1, color: '#dde1dd', label: '不到 1.1 倍' },
  { max: 1.3, color: '#f0d0c8', label: '1.1–1.3 倍' },
  { max: 1.6, color: '#e39383', label: '1.3–1.6 倍' },
  { max: 2.0, color: '#cc5241', label: '1.6–2 倍' },
  { max: Infinity, color: '#93231f', label: '2 倍以上' },
];
const levelOf = (ratio) => LEVELS.findIndex((l) => ratio < l.max);
const [DAY0, DAY1] = FC.day_hours;
const HOL = DAYS.map((d, i) => (d.holiday ? i : -1)).filter((i) => i >= 0);
const REDUCE = matchMedia('(prefers-reduced-motion: reduce)').matches;
const MOBILE = matchMedia('(max-width: 900px)');

const $ = (s, el = document) => el.querySelector(s);
const R = Math.round;
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const dur = (m) => {
  m = R(m);
  const h = Math.floor(m / 60), r = m % 60;
  return h ? (r ? `${h} 小時 ${r} 分` : `${h} 小時`) : `${r} 分`;
};
const md = (iso) => { const [, m, d] = iso.split('-').map(Number); return `${m}/${d}`; };
const mdLong = (iso) => { const [, m, d] = iso.split('-').map(Number); return `${m} 月 ${d} 日`; };
const shortLabel = (s) => (s.startsWith('除夕前') ? '前' + s.slice(3) : s);
const pct = (x) => `${R(x * 100)}%`;
const endsOf = (c) => c.name.replace(/^國\d+ /, '').split('→');
function mulberry32(a) {
  return () => { a |= 0; a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
const SVGNS = 'http://www.w3.org/2000/svg';
function el(tag, attrs = {}, parent) {
  const e = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (parent) parent.append(e);
  return e;
}
function txt(parent, s, attrs) { const t = el('text', attrs, parent); t.textContent = s; return t; }

// ── 狀態（網址帶著走：?r=路線&d=日期&h=時） ──
const q = new URLSearchParams(location.search);
const S = { route: 'N1_TPE_KHH', d: 0, h: 0, hover: null, tab: 'level', nums: null };
{
  if (ROUTES[q.get('r')]) S.route = q.get('r');
  const c = ROUTES[S.route];
  const di = DAYS.findIndex((x) => x.date === q.get('d'));
  const hi = q.has('h') ? clamp(parseInt(q.get('h'), 10) || 0, 0, 23) : -1;
  if (di >= 0) { S.d = di; S.h = hi >= 0 ? hi : c.reco[di].worst; }
  else {
    // 預設：這條路線預測最塞的那一格（面板接著告訴你同一天什麼時候最快）
    let top = -1;
    c.tt.forEach((row, d) => row.forEach((v, h) => { if (v > top) { top = v; S.d = d; S.h = h; } }));
    if (hi >= 0) S.h = hi;
  }
}
const route = () => ROUTES[S.route];
const pairOf = (code) => PAIRS.findIndex((p) => p[1] === code || p[2] === code);

// ── 柏油的骨材顆粒（全頁唯一的紋理） ──
{
  const size = 240, cv = document.createElement('canvas');
  cv.width = cv.height = size;
  const g = cv.getContext('2d');
  g.fillStyle = '#313539'; g.fillRect(0, 0, size, size);
  const rnd = mulberry32(11);
  for (let i = 0; i < size * size * 0.1; i++) {
    const x = rnd() * size, y = rnd() * size, light = rnd() < 0.46;
    g.fillStyle = light ? `rgba(255,255,255,${0.02 + rnd() * 0.05})` : `rgba(0,0,0,${0.05 + rnd() * 0.1})`;
    g.fillRect(x, y, rnd() < 0.07 ? 2 : 1, rnd() < 0.07 ? 2 : 1);
  }
  document.body.style.backgroundImage = `url(${cv.toDataURL('image/png')})`;
}

// ── 面板骨架 ──
const roadsEl = $('#panel .roads');
PAIRS.forEach(([fw, a], i) => {
  const b = document.createElement('button');
  b.type = 'button'; b.setAttribute('role', 'radio'); b.dataset.pair = i;
  const [from, to] = endsOf(ROUTES[a]);
  b.innerHTML = `<span class="fw">${fw}</span>${from}–${to}`;
  b.setAttribute('aria-label', `${fw} ${from}到${to}`);
  b.addEventListener('click', () => {
    const dir = PAIRS[pairOf(S.route)].indexOf(S.route);   // 保留原本的方向
    setRoute(PAIRS[i][dir]);
  });
  roadsEl.append(b);
});
roadsEl.addEventListener('keydown', (e) => {
  const mv = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
  if (!mv) return;
  e.preventDefault();
  const p = (pairOf(S.route) + mv + PAIRS.length) % PAIRS.length;
  roadsEl.children[p].click();
  roadsEl.children[p].focus();
});
$('#panel .swap').addEventListener('click', () => {
  const p = PAIRS[pairOf(S.route)];
  setRoute(p[1] === S.route ? p[2] : p[1]);
});

const daysEl = $('#panel .days');
DAYS.forEach((d, i) => {
  const b = document.createElement('button');
  b.type = 'button'; b.setAttribute('role', 'radio');
  if (d.holiday) b.classList.add('hol');
  b.innerHTML = `${shortLabel(d.label)}<span>${md(d.date)}</span>`;
  b.setAttribute('aria-label', `${d.label} ${mdLong(d.date)}（${d.weekday}）`);
  b.addEventListener('click', () => select(i, S.h));
  daysEl.append(b);
});
daysEl.addEventListener('keydown', (e) => {
  const mv = { ArrowRight: 1, ArrowDown: 7, ArrowLeft: -1, ArrowUp: -7 }[e.key];
  if (!mv) return;
  e.preventDefault();
  const d = clamp(S.d + mv, 0, ND - 1);
  select(d, S.h);
  daysEl.children[d].focus();
});

const hourIn = $('#hour');
hourIn.addEventListener('input', () => select(S.d, Number(hourIn.value)));
$('#panel .ticks').innerHTML = [0, 3, 6, 9, 12, 15, 18, 21].map((v) => `<span style="--v:${v}">${v}</span>`).join('');

$('#legend .levels').innerHTML = LEVELS.map((l) => `<li><i style="background:${l.color}"></i>${l.label}</li>`).join('');

const panel = $('#panel'), grip = $('#panel .grip');
function setSheet(open) {
  panel.classList.toggle('open', open);
  document.body.classList.toggle('sheet-open', open);
  grip.setAttribute('aria-expanded', String(open));
  grip.setAttribute('aria-label', open ? '收合資訊面板' : '展開資訊面板');
  if (!open) panel.scrollTop = 0;
}
grip.addEventListener('click', () => setSheet(!panel.classList.contains('open')));

// ── 逐時表的版面 ──
const board = $('#board'), grid = $('#grid');
const signEl = $('#board .sign'), ptrEl = $('#board .sign-ptr');
let L = null;
const cells = [];
let gNums, ring, hov, colStripe, rowStripe, flags = [], dayLabs = [], hourLabs = [];

const LED_COLS = 140, LED_ROWS = 36;

function computeLayout() {
  const W = board.clientWidth, H = board.clientHeight;
  const mobile = MOBILE.matches;
  const ctlW = mobile ? 10 : 18;   // 右上角的按鈕在逐時表上方，橫放時不用再讓出一欄
  const signW = (mode) => R(clamp(mode === 'land' ? W * 0.3 : W * 0.56, 200, 340));
  const signH = (sw) => R(sw * LED_ROWS / LED_COLS) + 16 + 14;   // 點陣高＋外框＋下面的小三角
  const legendH = mobile ? 50 + 14 : 34;

  const landLW = W < 760 ? 76 : 108;
  const landTop = signH(signW('land')) + 26;
  const land = {
    mode: 'land', labelW: landLW, top: landTop, bottom: 30 + legendH,
    cw: Math.min(54, (W - landLW - ctlW - 8) / NH),
    ch: Math.min(52, (H - landTop - 30 - legendH - 8) / ND),
  };
  land.score = Math.min(land.cw, land.ch * 1.15);

  const portTop = signH(signW('port')) + 62;
  const port = {
    mode: 'port', labelW: 30, top: portTop, bottom: legendH + 6, rightW: 30,
    cw: Math.min(64, (W - 30 - 30 - 8) / ND),
    ch: Math.min(34, (H - portTop - legendH - 6) / NH),
  };
  port.score = Math.min(port.cw, port.ch * 1.15);

  const P = land.score >= port.score * 0.92 ? land : port;
  const cols = P.mode === 'land' ? NH : ND, rows = P.mode === 'land' ? ND : NH;
  P.W = W; P.H = H; P.cols = cols; P.rows = rows;
  P.gw = cols * P.cw; P.gh = rows * P.ch;
  const avail = W - P.labelW - (P.mode === 'land' ? ctlW : P.rightW + 4);
  P.x0 = P.labelW + Math.max(0, (avail - P.gw) / 2);
  P.y0 = P.top + Math.max(0, (H - P.top - P.bottom - P.gh) / 2);
  P.signW = signW(P.mode);
  P.signTop = P.y0 - (P.top - 4);
  if (P.mode === 'land') { P.px = 1.5; P.py = clamp(P.ch * 0.15, 3, 7); }
  else { P.px = clamp(P.cw * 0.13, 3, 6); P.py = 1.2; }
  P.iw = P.cw - 2 * P.px; P.ih = P.ch - 2 * P.py;
  P.autoNums = P.iw >= 21 && P.ih >= 15;
  P.nfs = clamp(Math.min(P.iw * 0.4, P.ih * 0.62), 9, 13);
  L = P;
}

// 格子左上角（含間隔）的位置
const slotXY = (d, h) => (L.mode === 'land' ? [L.x0 + h * L.cw, L.y0 + d * L.ch] : [L.x0 + d * L.cw, L.y0 + h * L.ch]);

function buildGrid() {
  const { W, H, mode, x0, y0, gw, gh, cw, ch } = L;
  const land = mode === 'land';
  grid.setAttribute('viewBox', `0 0 ${W} ${H}`);
  grid.replaceChildren();
  grid.style.setProperty('--nfs', `${L.nfs}px`);
  grid.setAttribute('aria-label', `逐時表：${land ? '一列是一天，往右是出發時刻' : '一欄是一天，往下是出發時刻'}。方向鍵可以換格子。`);

  colStripe = el('rect', { class: 'stripe', rx: 6 }, grid);
  rowStripe = el('rect', { class: 'stripe', rx: 6 }, grid);

  // 車道線：一天一條車道；內側黃、外側白
  const gL = el('g', {}, grid);
  if (land) {
    const dash = `${cw * 0.45} ${cw * 0.55}`, off = cw * 0.725;
    for (let r = 1; r < ND; r++) el('line', { class: 'lane', x1: x0, x2: x0 + gw, y1: y0 + r * ch, y2: y0 + r * ch, 'stroke-dasharray': dash, 'stroke-dashoffset': off }, gL);
    el('line', { class: 'edge-y', x1: x0 - 4, x2: x0 + gw + 4, y1: y0 - 1, y2: y0 - 1 }, gL);
    el('line', { class: 'edge-w', x1: x0 - 4, x2: x0 + gw + 4, y1: y0 + gh + 1, y2: y0 + gh + 1 }, gL);
  } else {
    const dash = `${ch * 0.45} ${ch * 0.55}`, off = ch * 0.725;
    for (let c = 1; c < ND; c++) el('line', { class: 'lane', y1: y0, y2: y0 + gh, x1: x0 + c * cw, x2: x0 + c * cw, 'stroke-dasharray': dash, 'stroke-dashoffset': off }, gL);
    el('line', { class: 'edge-y', y1: y0 - 4, y2: y0 + gh + 4, x1: x0 - 1, x2: x0 - 1 }, gL);
    el('line', { class: 'edge-w', y1: y0 - 4, y2: y0 + gh + 4, x1: x0 + gw + 1, x2: x0 + gw + 1 }, gL);
  }

  // 格子
  const gC = el('g', { class: 'cells' }, grid);
  gNums = el('g', { class: 'nums' }, grid);
  cells.length = 0;
  for (let d = 0; d < ND; d++) {
    for (let h = 0; h < NH; h++) {
      const [x, y] = slotXY(d, h);
      const r = el('rect', { x: x + L.px, y: y + L.py, width: L.iw, height: L.ih, rx: Math.min(4, L.iw / 5) }, gC);
      const t = el('text', { x: x + cw / 2, y: y + ch / 2 + L.nfs * 0.36, 'text-anchor': 'middle' }, gNums);
      cells.push({ r, t });
    }
  }

  // 白天最快的小旗
  const gF = el('g', {}, grid);
  flags = DAYS.map(() => {
    const g = el('g', { class: 'flag' }, gF);
    el('line', { x1: 0, y1: -5, x2: 0, y2: 8 }, g);
    el('path', { d: 'M0.7,-5 L8,-2 L0.7,1 Z' }, g);
    return g;
  });

  hov = el('rect', { class: 'hov', rx: 5, visibility: 'hidden' }, grid);
  ring = el('rect', { class: 'ring', rx: 5.5 }, grid);

  // 字：日子、時刻、括號
  const gT = el('g', {}, grid);
  dayLabs = []; hourLabs = [];
  if (land) {
    const two = ch >= 30, short = L.labelW < 100;
    DAYS.forEach((d, i) => {
      const cy = y0 + (i + 0.5) * ch;
      const t = txt(gT, short ? shortLabel(d.label) : d.label, { class: 'lab' + (d.holiday ? ' hol' : ''), x: x0 - 10, y: two ? cy - 1 : cy + 4.5, 'text-anchor': 'end' });
      if (two) txt(gT, short ? md(d.date) : `${md(d.date)}（${d.weekday}）`, { class: 'sm', x: x0 - 10, y: cy + 13, 'text-anchor': 'end' });   // 窄欄放不下星期，會壓到連假括號
      dayLabs.push(t);
    });
    for (let h = 0; h < NH; h++) {
      hourLabs.push(txt(gT, String(h), { class: 'hr' + (h % 3 === 0 ? ' strong' : ''), x: x0 + (h + 0.5) * cw, y: y0 - 10, 'text-anchor': 'middle' }));
    }
    txt(gT, '出發時刻', { class: 'sm', x: x0 - 10, y: y0 - 10, 'text-anchor': 'end' });
    // 春節連假：左邊一道黃色括號
    const hx = x0 - L.labelW + 10, hy0 = y0 + HOL[0] * ch + 4, hy1 = y0 + (HOL[HOL.length - 1] + 1) * ch - 4;
    el('path', { class: 'holbr', d: `M${hx + 6},${hy0} H${hx} V${hy1} H${hx + 6}` }, gT);
    const mid = (hy0 + hy1) / 2;
    [...'春節連假'].forEach((c, k) => txt(gT, c, { class: 'holtxt', x: hx - 9, y: mid + (k - 1.5) * 13 + 4, 'text-anchor': 'middle' }));
    // 白天出發（6–21 時）的括號，中間留給字
    const by = y0 + gh + 16, bx0 = x0 + DAY0 * cw + 3, bx1 = x0 + (DAY1 + 1) * cw - 3, bm = (bx0 + bx1) / 2;
    el('path', { class: 'bracket', d: `M${bx0},${by - 6} V${by} H${bm - 48} M${bm + 48},${by} H${bx1} V${by - 6}` }, gT);
    txt(gT, `白天 ${DAY0}–${DAY1} 時`, { class: 'sm', x: bm, y: by + 4, 'text-anchor': 'middle' });
  } else {
    DAYS.forEach((d, i) => {
      const cx = x0 + (i + 0.5) * cw;
      const chars = [...shortLabel(d.label)];
      const t = el('text', { class: 'lab' + (d.holiday ? ' hol' : ''), 'text-anchor': 'middle' }, gT);
      chars.forEach((c, k) => { const s = el('tspan', { x: cx, y: y0 - 10 - (chars.length - 1 - k) * 14.5 }, t); s.textContent = c; });
      t.style.fontSize = '12.5px';
      dayLabs.push(t);
    });
    for (let h = 0; h < NH; h++) {
      hourLabs.push(txt(gT, String(h), { class: 'hr' + (h % 3 === 0 ? ' strong' : ''), x: x0 - 8, y: y0 + (h + 0.5) * ch + 4, 'text-anchor': 'end' }));
    }
    // 春節連假：日子上方一道黃色括號
    const hy = y0 - 58, hx0 = x0 + HOL[0] * cw + 3, hx1 = x0 + (HOL[HOL.length - 1] + 1) * cw - 3;
    el('path', { class: 'holbr', d: `M${hx0},${hy + 5} V${hy} H${hx1} V${hy + 5}` }, gT);
    txt(gT, '春節連假', { class: 'holtxt', x: (hx0 + hx1) / 2, y: hy - 5, 'text-anchor': 'middle' });
    // 白天：右邊的括號
    const bx = x0 + gw + 12, by0 = y0 + DAY0 * ch + 2, by1 = y0 + (DAY1 + 1) * ch - 2, bm = (by0 + by1) / 2;
    el('path', { class: 'bracket', d: `M${bx - 5},${by0} H${bx} V${bm - 18} M${bx},${bm + 18} V${by1} H${bx - 5}` }, gT);
    [...'白天'].forEach((c, k) => txt(gT, c, { class: 'sm', x: bx, y: bm + (k - 0.5) * 14 + 4, 'text-anchor': 'middle' }));
  }

  // 圖例、說明卡的位置
  const lg = $('#legend');
  const mobile = MOBILE.matches;
  lg.style.left = land && !mobile ? `${x0}px` : '12px';
  lg.style.right = mobile ? '100px' : '';
  lg.style.top = `${y0 + gh + (land ? 34 : 10)}px`;
  placeTips();
}

// 說明卡貼在逐時表下緣，放在選到的格子的另一邊，不擋住它
function placeTips() {
  if (!L) return;
  const tips = $('#tips');
  tips.style.top = 'auto';
  tips.style.bottom = `${L.H - (L.y0 + L.gh) + 10}px`;
  if (MOBILE.matches) { tips.style.left = ''; return; }
  const k = L.mode === 'land' ? S.h : S.d;
  tips.style.left = k < L.cols / 2 ? `${L.x0 + L.gw - 342}px` : `${L.x0 + 12}px`;
}

function paintCells(animate) {
  const c = route();
  for (let d = 0; d < ND; d++) {
    for (let h = 0; h < NH; h++) {
      const { r, t } = cells[d * NH + h];
      const v = c.tt[d][h], lv = levelOf(v / c.ff);
      r.style.transitionDelay = t.style.transitionDelay = animate && !REDUCE ? `${h * 14 + d * 3}ms` : '0ms';
      r.setAttribute('fill', LEVELS[lv].color);
      t.textContent = R(v);
      t.setAttribute('fill', lv >= 3 ? '#fbf6f4' : '#22252a');
    }
  }
  showNums();
  for (let d = 0; d < ND; d++) {
    const [x, y] = slotXY(d, c.reco[d].best);
    flags[d].setAttribute('transform', `translate(${x + L.px + 3},${y + L.py})`);
  }
}

function showNums() {
  const on = S.nums ?? L.autoNums;
  gNums.style.display = on ? '' : 'none';
  $('#btn-num').setAttribute('aria-pressed', String(on));
}

function placeRing(rect, d, h, pad) {
  const [x, y] = slotXY(d, h);
  rect.setAttribute('x', x + L.px - pad); rect.setAttribute('y', y + L.py - pad);
  rect.setAttribute('width', L.iw + pad * 2); rect.setAttribute('height', L.ih + pad * 2);
}

function placeSelection() {
  placeRing(ring, S.d, S.h, 3);
  const land = L.mode === 'land';
  const [x, y] = slotXY(S.d, S.h);
  const set = (e, o) => Object.entries(o).forEach(([k, v]) => e.setAttribute(k, v));
  if (land) {
    set(colStripe, { x, y: L.y0 - 24, width: L.cw, height: L.gh + 28 });
    set(rowStripe, { x: L.x0 - L.labelW + 22, y, width: L.gw + L.labelW - 18, height: L.ch });
  } else {
    set(colStripe, { x, y: L.y0 - 50, width: L.cw, height: L.gh + 54 });
    set(rowStripe, { x: L.x0 - 28, y, width: L.gw + 30, height: L.ch });
  }
  dayLabs.forEach((t, i) => t.classList.toggle('on', i === S.d));
  hourLabs.forEach((t, i) => t.classList.toggle('on', i === S.h));
}

// ── 可變資訊標誌（LED 點陣）：跟著選到的時刻滑過去，字由左往右換掉 ──
const led = (() => {
  const cv = $('canvas', signEl), g = cv.getContext('2d');
  const raster = document.createElement('canvas');
  raster.width = LED_COLS; raster.height = LED_ROWS;
  const rg = raster.getContext('2d', { willReadFrequently: true });
  let shown = new Uint8Array(LED_COLS * LED_ROWS), next = shown, pitch = 2, dpr = 1, token = 0;
  function bits(l1, l2) {
    rg.clearRect(0, 0, LED_COLS, LED_ROWS);
    rg.fillStyle = '#fff'; rg.textAlign = 'center'; rg.textBaseline = 'alphabetic';
    rg.font = '16px Huninn, "Noto Sans TC", sans-serif';
    rg.fillText(l1, LED_COLS / 2, 15);
    rg.fillText(l2, LED_COLS / 2, 34);
    const data = rg.getImageData(0, 0, LED_COLS, LED_ROWS).data;
    const out = new Uint8Array(LED_COLS * LED_ROWS);
    for (let i = 0; i < out.length; i++) out[i] = data[i * 4 + 3] > 100 ? 1 : 0;
    return out;
  }
  function draw(wipe) {
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.fillStyle = '#121314'; g.fillRect(0, 0, LED_COLS * pitch, LED_ROWS * pitch);
    const edge = wipe == null ? LED_COLS + 10 : wipe * (LED_COLS + 10);
    const rOn = pitch * 0.42, rOff = pitch * 0.3;
    for (const want of [0, 1]) {
      g.fillStyle = want ? '#f4a614' : '#2a2722';
      g.beginPath();
      for (let r = 0; r < LED_ROWS; r++) {
        for (let c = 0; c < LED_COLS; c++) {
          const i = r * LED_COLS + c;
          const on = c < edge - 6 ? next[i] : c < edge ? 0 : shown[i];
          if (on !== want) continue;
          const x = (c + 0.5) * pitch, y = (r + 0.5) * pitch, rr = on ? rOn : rOff;
          g.moveTo(x + rr, y); g.arc(x, y, rr, 0, Math.PI * 2);
        }
      }
      g.fill();
    }
  }
  function size(w) {
    pitch = w / LED_COLS; dpr = Math.min(devicePixelRatio || 1, 2);
    cv.width = R(w * dpr); cv.height = R(LED_ROWS * pitch * dpr);
    cv.style.width = `${w}px`; cv.style.height = `${LED_ROWS * pitch}px`;
    draw(null);
  }
  function set(l1, l2, animate) {
    const b = bits(l1, l2);
    const me = ++token;
    if (!animate || REDUCE) { shown = next = b; draw(null); return; }
    next = b;
    const t0 = performance.now();
    const step = (now) => {
      if (me !== token) return;
      const t = clamp((now - t0) / 380, 0, 1);
      draw(t);
      if (t < 1) requestAnimationFrame(step); else shown = next;
    };
    requestAnimationFrame(step);
  }
  return { size, set };
})();

const sign = { x: null, tx: 0, p: null, tp: 0, raf: 0, last: 0 };
function placeSign(animate) {
  const sw = signEl.offsetWidth;
  const k = L.mode === 'land' ? S.h : S.d;
  const colC = L.x0 + (k + 0.5) * L.cw;
  const rightLimit = L.W - sw - (MOBILE.matches ? 8 : 70);
  sign.tx = clamp(colC - sw / 2, 8, Math.max(8, rightLimit));
  sign.tp = colC;
  if (!animate || REDUCE || sign.x == null) { sign.x = sign.tx; sign.p = sign.tp; applySign(); return; }
  if (!sign.raf) { sign.last = 0; sign.raf = requestAnimationFrame(signStep); }
}
function applySign() {
  const h = signEl.offsetHeight;
  signEl.style.transform = `translate(${sign.x}px, ${L.signTop}px)`;
  ptrEl.style.transform = `translate(${sign.p}px, ${L.signTop + h}px)`;
}
function signStep(now) {
  const dt = sign.last ? Math.min(0.05, (now - sign.last) / 1000) : 0.016;
  sign.last = now;
  const k = 1 - Math.exp(-dt * 12);
  sign.x += (sign.tx - sign.x) * k; sign.p += (sign.tp - sign.p) * k;
  applySign();
  if (Math.abs(sign.tx - sign.x) < 0.3 && Math.abs(sign.tp - sign.p) < 0.3) { sign.x = sign.tx; sign.p = sign.tp; applySign(); sign.raf = 0; return; }
  sign.raf = requestAnimationFrame(signStep);
}
const ledText = () => {
  const c = route(), d = DAYS[S.d];
  return [`${shortLabel(d.label)} ${S.h}時出發`, `到${endsOf(c)[1]} 預估${R(c.tt[S.d][S.h])}分`];
};

// ── 指標：滑過格子看數字、點一下選 ──
const tipEl = $('#tip');
function cellAt(ev) {
  const r = grid.getBoundingClientRect();
  const x = ev.clientX - r.left, y = ev.clientY - r.top;
  const col = Math.floor((x - L.x0) / L.cw), row = Math.floor((y - L.y0) / L.ch);
  if (col < 0 || row < 0 || col >= L.cols || row >= L.rows) return null;
  return L.mode === 'land' ? { d: row, h: col } : { d: col, h: row };
}
function setHover(hc, src) {
  S.hover = hc;
  if (!hc) { hov.setAttribute('visibility', 'hidden'); tipEl.hidden = true; return; }
  placeRing(hov, hc.d, hc.h, 2);
  hov.setAttribute('visibility', 'visible');
  if (src === 'grid') {
    const c = route(), v = c.tt[hc.d][hc.h];
    const gr = grid.getBoundingClientRect();
    const [x, y] = slotXY(hc.d, hc.h);
    tipEl.innerHTML = `${DAYS[hc.d].label} ${hc.h} 時出發　<b>${dur(v)}</b>`;
    tipEl.style.left = `${gr.left + x + L.cw / 2}px`;
    tipEl.style.top = `${gr.top + y + L.py}px`;
    tipEl.hidden = false;
  } else tipEl.hidden = true;
}
grid.addEventListener('pointermove', (ev) => { if (ev.pointerType === 'mouse') setHover(cellAt(ev), 'grid'); });
grid.addEventListener('pointerleave', () => setHover(null));
grid.addEventListener('click', (ev) => { const hc = cellAt(ev); if (hc) { setHover(null); select(hc.d, hc.h); } });

// 方向鍵：照畫面上的方向移動（橫放時上下換一天，直放時左右換一天）
addEventListener('keydown', (e) => {
  if (e.key === 'Escape') { closeAbout(); if (!$('#tips').hidden) showTips(false); return; }
  const a = document.activeElement;
  if (a && a !== document.body && a !== grid) return;
  if (!$('#about').hidden) return;
  const land = L && L.mode === 'land';
  const mv = { ArrowLeft: land ? [0, -1] : [-1, 0], ArrowRight: land ? [0, 1] : [1, 0], ArrowUp: land ? [-1, 0] : [0, -1], ArrowDown: land ? [1, 0] : [0, 1] }[e.key];
  if (!mv) return;
  e.preventDefault();
  select(S.d + mv[0], S.h + mv[1]);
});

$('#btn-num').addEventListener('click', () => { S.nums = !(S.nums ?? L.autoNums); showNums(); });

// ── 三件事先知道 ──
const TIPS_KEY = 'fc-tips-seen';
function showTips(open) {
  $('#tips').hidden = !open;
  if (open) placeTips();
  $('#btn-help').setAttribute('aria-pressed', String(open));
  if (!open) { try { localStorage.setItem(TIPS_KEY, '1'); } catch (e) { /* 無痕模式 */ } }
}
$('#tips .ok').addEventListener('click', () => { showTips(false); grid.focus(); });
$('#btn-help').addEventListener('click', () => showTips($('#tips').hidden));

// ── 台灣地圖（國道路網圖）：點終點換路線，選到的路線照這個時刻上塞車色 ──
// 幾何是 web/build_map.py 產生的 map.js（公里座標）；這裡換成像素再畫，線寬和字才不會跟著地圖縮放。
const TW = window.TWMAP;
const mapEl = $('#map'), tw = $('#map .tw');
const MAPCOL = matchMedia('(min-width: 1360px)');
const SHIELDS = [['國1', 'N1', 24, -17, 0], ['國3', 'N3', 52, 16, 0], ['國5', 'N5', 1, 6, -15]];   // 路線牌：第幾個門架旁、偏移（px）
const LEFT_SIDE = new Set(['台中', '高雄', '五股', '土城', '南港']);
// 北端擠著路線牌和三條國道：地名、到達時間往上寫（y 是相對於點的位置）
const LABEL_Y = { 五股: [4.2, -11], 土城: [-7, -21], 南港: [-7, -21] };                                      // 地名寫在點的左邊
const CITY_SHOW = ['花蓮', '台東'];   // 西部的城市名會壓到國道，只標東部
let MP = null;

function smoothD(pts) {   // Catmull-Rom 轉成貝茲曲線；門架之間的折線看起來像真的路
  const f = (v) => v.toFixed(1);
  let d = `M${f(pts[0][0])} ${f(pts[0][1])}`;
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[i - 1] || pts[i], p1 = pts[i], p2 = pts[i + 1], p3 = pts[i + 2] || p2;
    d += `C${f(p1[0] + (p2[0] - p0[0]) / 6)} ${f(p1[1] + (p2[1] - p0[1]) / 6)} ${f(p2[0] - (p3[0] - p1[0]) / 6)} ${f(p2[1] - (p3[1] - p1[1]) / 6)} ${f(p2[0])} ${f(p2[1])}`;
  }
  return d;
}

const PAD_MAP = [42, 8, 10, 10];   // 左、右、上、下（px）；左邊留給地名
function placeMap() {
  const col = MAPCOL.matches && !MOBILE.matches;
  document.body.classList.toggle('mapcol', col);
  if (col) document.body.insertBefore(mapEl, board);
  else $('#panel .map-slot').append(mapEl);
}

// 寬螢幕地圖下面的清單：四條路在這個時刻出發各要開多久，點了換路（方向不變）
const mapList = $('#map .map-routes');
PAIRS.forEach(([fw], i) => {
  const b = document.createElement('button');
  b.type = 'button'; b.setAttribute('role', 'radio');
  b.innerHTML = `<span class="fw">${fw}</span><span class="n"></span><span class="t"></span><i class="chip"></i>`;
  b.addEventListener('click', () => setRoute(PAIRS[i][PAIRS[pairOf(S.route)].indexOf(S.route)]));
  b.addEventListener('pointerenter', () => previewRoute(i, true));
  b.addEventListener('pointerleave', () => previewRoute(i, false));
  mapList.append(b);
});
mapList.addEventListener('keydown', (e) => {
  const mv = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
  if (!mv) return;
  e.preventDefault();
  const p = (pairOf(S.route) + mv + PAIRS.length) % PAIRS.length;
  mapList.children[p].click();
  mapList.children[p].focus();
});
function renderMapList() {
  const dir = PAIRS[pairOf(S.route)].indexOf(S.route);
  PAIRS.forEach((p, i) => {
    const c = ROUTES[p[dir]], v = c.tt[S.d][S.h], b = mapList.children[i];
    const [a, z] = endsOf(c);
    $('.n', b).textContent = `${a}→${z}`;
    $('.t', b).textContent = dur(v);
    $('.chip', b).style.background = LEVELS[levelOf(v / c.ff)].color;
    b.setAttribute('aria-checked', String(p[dir] === S.route));
    b.setAttribute('aria-label', `${p[0]} ${a}到${z}，${DAYS[S.d].label} ${S.h} 時出發約 ${dur(v)}`);
  });
}
function previewRoute(i, on) {
  if (!MP) return;
  const code = PAIRS[i][PAIRS[pairOf(S.route)].indexOf(S.route)];
  if (on && code !== S.route) MP.pre.setAttribute('d', smoothD(TW.routes[code].map(MP.P)));
  MP.pre.setAttribute('visibility', on && code !== S.route ? 'visible' : 'hidden');
}

function buildMap() {
  const w = tw.clientWidth, h = tw.clientHeight;
  if (!w || !h) { MP = null; return; }
  const [pl, pr, pt, pb] = PAD_MAP;
  const k = Math.min((w - pl - pr) / TW.w, (h - pt - pb) / TW.h);
  const ox = pl + (w - pl - pr - TW.w * k) / 2, oy = pt + (h - pt - pb - TW.h * k) / 2;
  const P = ([x, y]) => [ox + x * k, oy + y * k];
  tw.setAttribute('viewBox', `0 0 ${w} ${h}`);
  tw.replaceChildren();
  const st = el('g', { class: 'st', transform: `translate(${ox} ${oy}) scale(${k})` }, tw);
  el('path', { class: 'land', d: TW.land }, st);
  el('path', { class: 'cty', d: TW.borders }, st);
  el('path', { class: 'other', d: TW.other }, st);
  for (const r of ['N1', 'N3', 'N5']) {
    const d = smoothD(TW.roads[r]);
    el('path', { class: 'rd-c', d }, st);
    el('path', { class: 'rd', d }, st);
  }
  const gc = el('g', { class: 'city', 'aria-hidden': 'true' }, tw);
  for (const n of CITY_SHOW) {
    const [x, y] = P(TW.cities[n]);
    el('circle', { cx: x, cy: y, r: 1.8 }, gc);
    txt(gc, n, { x: x + 5, y: y + 3.6, 'font-size': 10.5 });
  }
  MP = { P, code: null };
  MP.pre = el('path', { class: 'pre', visibility: 'hidden' }, tw);
  MP.selC = el('path', { class: 'sel-c' }, tw);
  MP.sel = el('path', { class: 'sel' }, tw);
  MP.chev = el('g', {}, tw);
  for (const [t, r, i, dx, dy] of SHIELDS) {     // 路線牌壓在選到的路線上面
    const [x, y] = P(TW.roads[r][i]);
    const g = el('g', { class: 'shield', transform: `translate(${x + dx} ${y + dy})`, 'aria-hidden': 'true' }, tw);
    el('rect', { x: -11, y: -7.5, width: 22, height: 15, rx: 3.5 }, g);
    txt(g, t, { y: 3.6, 'text-anchor': 'middle', 'font-size': 9.5 });
  }
  MP.stops = el('g', {}, tw);
  updateMap(false);
}

function updateMap(animate) {
  renderMapList();
  if (!MP) return;
  const c = route(), code = S.route;
  MP.sel.style.stroke = LEVELS[levelOf(c.tt[S.d][S.h] / c.ff)].color;
  if (MP.code !== code) {
    MP.code = code;
    const d = smoothD(TW.routes[code].map(MP.P));
    for (const p of [MP.selC, MP.sel]) {
      p.setAttribute('d', d);
      p.style.transition = ''; p.style.strokeDasharray = ''; p.style.strokeDashoffset = '';
      if (animate && !REDUCE) {      // 換路線時，路線從起點畫到終點（和格子換色同一個時刻）
        const len = p.getTotalLength();
        p.style.transition = 'none'; p.style.strokeDasharray = `${len} ${len}`; p.style.strokeDashoffset = len;
        p.getBoundingClientRect();
        p.style.transition = 'stroke-dashoffset 0.55s cubic-bezier(0.3, 0.7, 0.2, 1), stroke 0.3s ease-out';
        p.style.strokeDashoffset = 0;
      }
    }
    // 行車方向的小箭頭
    MP.chev.replaceChildren();
    const len = MP.sel.getTotalLength(), n = Math.max(2, Math.floor(len / 48));
    for (let i = 0; i < n; i++) {
      const at = (i + 0.5) * len / n;
      const a = MP.sel.getPointAtLength(Math.max(0, at - 1)), b = MP.sel.getPointAtLength(Math.min(len, at + 1));
      const ang = Math.atan2(b.y - a.y, b.x - a.x) * 180 / Math.PI;
      el('path', { class: 'chev', d: 'M-2.2,-2.8 L1.4,0 L-2.2,2.8', transform: `translate(${((a.x + b.x) / 2).toFixed(1)} ${((a.y + b.y) / 2).toFixed(1)}) rotate(${ang.toFixed(0)})` }, MP.chev);
    }
    MP.chev.style.transition = 'none'; MP.chev.style.opacity = animate && !REDUCE ? 0 : 1;
    if (animate && !REDUCE) { MP.chev.getBoundingClientRect(); MP.chev.style.transition = 'opacity 0.2s 0.45s'; MP.chev.style.opacity = 1; }
    buildStops();
  }
  // 終點旁邊寫預估要開多久
  const eta = MP.stops.querySelector('.eta');
  if (eta) {
    eta.textContent = `約 ${dur(c.tt[S.d][S.h])}`;
    // 寫不下（頭城在地圖右緣、高雄在左緣）就換到點的另一邊
    eta.setAttribute('x', eta.dataset.x); eta.setAttribute('text-anchor', eta.dataset.anchor);
    const bb = eta.getBBox(), gx = +eta.parentNode.dataset.x;
    // 可以伸進卡片的內距（12px），再出去才換邊
    if (bb.width && gx + bb.x + bb.width > tw.viewBox.baseVal.width + 10) { eta.setAttribute('x', '-9'); eta.setAttribute('text-anchor', 'end'); }
    else if (bb.width && gx + bb.x < -10) { eta.setAttribute('x', '9'); eta.setAttribute('text-anchor', 'start'); }
  }
}

function buildStops() {
  MP.stops.replaceChildren();
  const pi = pairOf(S.route), dir = PAIRS[pi].indexOf(S.route);   // 1 南下（返鄉）、2 北上（收假）
  const stop = (pt, name, cls, label) => {
    const [x, y] = MP.P(pt);
    const left = LEFT_SIDE.has(name);
    const g = el('g', { class: `stop ${cls}`, transform: `translate(${x.toFixed(1)} ${y.toFixed(1)})`, 'data-x': x.toFixed(1) }, MP.stops);
    el('circle', { class: 'hit', r: 15 }, g);
    el('circle', { r: cls.includes('from') ? 4.2 : 4.6 }, g);
    const tx = left ? -9 : 9, anchor = left ? 'end' : 'start';
    const [ny, ey] = LABEL_Y[name] || [4.2, 20];
    txt(g, name, { x: tx, y: ny, 'text-anchor': anchor, 'font-size': 12.5 });
    if (cls.includes('to')) txt(g, '', { class: 'eta', x: tx, y: ey, 'text-anchor': anchor, 'font-size': 11.5, 'data-x': tx, 'data-anchor': anchor });
    if (label) {
      g.setAttribute('role', 'button'); g.setAttribute('tabindex', '0'); g.setAttribute('aria-label', label);
    } else g.setAttribute('aria-hidden', 'true');
    return g;
  };
  // 選到的路線，台北那一端
  const sel = TW.routes[S.route], [from, to] = endsOf(route());
  if (dir === 1) stop(sel[0], from, 'from on');
  else stop(sel[sel.length - 1], to, 'to on');
  // 四條路的另一端：點了就換那條路（方向不變）
  PAIRS.forEach((p, i) => {
    const code = p[dir], pts = TW.routes[code], [a, b] = endsOf(ROUTES[code]);
    const far = dir === 1 ? pts[pts.length - 1] : pts[0], name = dir === 1 ? b : a;
    const mine = i === pi;
    const cls = mine ? (dir === 1 ? 'to on' : 'from on') : 'other-end';
    const g = stop(far, name, cls, mine ? null : `換成${p[0]} ${a}到${b}`);
    if (mine) return;
    const go = () => setRoute(code);
    g.addEventListener('click', go);
    g.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } });
    g.addEventListener('pointerenter', () => previewRoute(i, true));
    g.addEventListener('pointerleave', () => previewRoute(i, false));
    g.addEventListener('focus', () => previewRoute(i, true));
    g.addEventListener('blur', () => previewRoute(i, false));
  });
}

// ── 說說你的行程：一句話 → 需求 → 出發時間 ──
// /api/plan 用 Claude 把句子拆成需求，AI 沒填的地方用關鍵字比對補；連不上或次數到了就只用關鍵字比對。
// 時間一律查 FC（plan.js），AI 不提供任何數字。
const askEl = $('#panel .ask');
const askForm = $('.ask-form', askEl), askText = $('#ask-text'), askGo = $('.go', askEl), askOut = $('.ask-out', askEl);
const routeName = (code) => { const c = ROUTES[code]; return `${c.name.split(' ')[0]} ${endsOf(c).join('→')}`; };
const dayName = (i) => `${DAYS[i].label}（${md(DAYS[i].date)}）`;
function daysText(ds) {
  if (ds.length === 1) return dayName(ds[0]);
  const run = ds.every((d, i) => i === 0 || d === ds[i - 1] + 1);
  return run ? `${DAYS[ds[0]].label}到${DAYS[ds.at(-1)].label}（${md(DAYS[ds[0]].date)}–${md(DAYS[ds.at(-1)].date)}）` : ds.map((d) => DAYS[d].label).join('、');
}
function needChips(n) {
  const out = [];
  if (n.routes.length) out.push(['路線', n.routes.map(routeName).join('、')]);
  out.push(['日子', n.days.length ? daysText(n.days) : '沒說，2/1–2/13 都比']);
  if (n.after >= 0 && n.before >= 0) out.push(['出發', `${n.after}–${n.before} 時`]);
  else if (n.after >= 0) out.push(['出發', `${n.after} 時以後`]);
  else if (n.before >= 0) out.push(['出發', `${n.before} 時以前`]);
  if (n.want >= 0) out.push(['想', `${n.want} 時出發`]);
  if (n.arriveBy >= 0) out.push(['抵達', `${n.arriveBy} 時前`]);
  return out;
}
const at = (x) => `${dayName(x.d)} ${x.h} 時`;
function optCard(x, k, cls, t1, t2) {
  return `<button type="button" class="card ${cls}" data-r="${x.route}" data-d="${x.d}" data-h="${x.h}" aria-label="${t1}，約 ${dur(x.tt)}，${t2}"><span class="k" aria-hidden="true">${k}</span><span><span class="t1">${t1}</span><span class="t2" style="display:block">${t2}</span></span><span class="dur">${dur(x.tt)}</span></button>`;
}
function applyPick(x) {
  S.d = x.d; S.h = x.h;
  setRoute(x.route);
  askOut.querySelectorAll('.card').forEach((b) => b.classList.toggle('on', b.dataset.r === x.route && +b.dataset.d === x.d && +b.dataset.h === x.h));
}
function renderAsk(n, res, via) {
  $('.need', askOut).innerHTML = needChips(n).map(([k, v]) => `<li><b>${k}</b>${v}</li>`).join('');
  const ans = $('.ans', askOut), opts = $('.opts', askOut);
  opts.innerHTML = '';
  if (!res.ok && res.why === 'route') {
    ans.textContent = '聽不出要從哪裡到哪裡。目前算得到：台北⇄台中（國1、國3）、台北⇄高雄（國1）、台北⇄宜蘭（國5）。';
  } else if (!res.ok) {
    const e = res.early;
    ans.textContent = `${dayName(e.d)}就算 ${e.h} 時出發，也不一定能在 ${n.arriveBy} 時前到（慢的話要開 ${dur(e.hi)}）。可以考慮早一天出發。`;
    opts.innerHTML = optCard(e, '早', 'night', `最早 ${at(e)}出發`, `八成機會在 ${dur(e.lo)} 到 ${dur(e.hi)} 之間`);
  } else {
    const b = res.best;
    const lines = [`建議${n.routes.length > 1 ? `走${ROUTES[b.route].name.split(' ')[0]}，` : ''}${at(b)}出發，約 ${dur(b.tt)}。`];
    const cards = [optCard(b, '快', 'fast', `${at(b)}出發`, n.after >= 0 || n.before >= 0 ? '你的時段裡最快' : '白天最快')];
    if (res.night && res.night.tt < b.tt - 0.5) {
      const nt = res.night;
      lines.push(`願意半夜開的話，${nt.d === b.d ? '' : dayName(nt.d)}${nt.h} 時出發約 ${dur(nt.tt)}，再少 ${dur(b.tt - nt.tt)}。`);
      cards.push(optCard(nt, '夜', 'night', `${nt.d === b.d ? '' : DAYS[nt.d].label + ' '}半夜 ${nt.h} 時出發`, `比白天再少 ${dur(b.tt - nt.tt)}`));
    }
    if (res.latest && res.latest.h !== b.h) {
      lines.push(`要在 ${n.arriveBy} 時前到，最晚 ${res.latest.h} 時出發，八成機會趕得上。`);
      cards.push(optCard(res.latest, '晚', 'night', `最晚 ${res.latest.h} 時出發`, `八成機會 ${n.arriveBy} 時前到`));
    }
    if (res.want) {
      const w = res.want, diff = w.tt - b.tt;
      lines.push(diff >= 1 ? `你想的 ${w.h} 時出發約 ${dur(w.tt)}，比建議的多開 ${dur(diff)}。` : `你想的 ${w.h} 時出發就是最快的。`);
      if (diff >= 1) cards.push(optCard(w, '你', w.tt / w.ff >= 1.3 ? 'slow' : 'night', `你想的 ${w.h} 時出發`, `比建議多 ${dur(diff)}`));
    }
    if (res.byRoute.length === 2) {
      const [x, y] = res.byRoute.slice().sort((p, q) => p.tt - q.tt);
      const gap = y.tt - x.tt;
      lines.push(gap >= 1 ? `${ROUTES[x.route].name.split(' ')[0]}比${ROUTES[y.route].name.split(' ')[0]}快 ${dur(gap)}。` : '國1 和國3 差不多。');
    }
    if (res.byDay.length > 1) {
      const rest = res.byDay.filter((x) => x.d !== b.d).sort((p, q) => p.tt - q.tt).slice(0, 2);
      lines.push(`其他天最好的：${rest.map((x) => `${DAYS[x.d].label} ${x.h} 時 ${dur(x.tt)}`).join('、')}。`);
    }
    ans.textContent = lines.join('');
    opts.innerHTML = cards.join('');
    applyPick(b);
  }
  const note = [n.note, via === 'ai' ? '' : via === 'busy' ? '現在問的人比較多，這次先用關鍵字比對拆需求。' : 'AI 這次沒有回應，先用關鍵字比對拆需求。'].filter(Boolean);
  $('.ask-note', askOut).textContent = note.join('');
  $('.ask-note', askOut).hidden = !note.length;
  askOut.hidden = false;
}
async function ask() {
  const text = askText.value.trim();
  if (!text || askGo.disabled) return;
  askGo.disabled = true; askGo.textContent = '排時間中…';
  const kw = parseLocal(FC, text);
  let need = kw, via = 'kw';
  try {
    const r = await fetch('/api/plan', {
      method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ text: text.slice(0, 200) }), signal: AbortSignal.timeout(15000),
    });
    const j = await r.json();
    if (r.ok && j.need) { need = mergeNeed(needFromAI(FC, j.need), kw); via = 'ai'; }
    else if (j.error === 'busy') via = 'busy';
  } catch { /* 本機預覽沒有 /api/plan、斷線、逾時：都用關鍵字比對 */ }
  askGo.disabled = false; askGo.textContent = '幫我排時間';
  renderAsk(need, plan(FC, need), via);
}
askForm.addEventListener('submit', (e) => { e.preventDefault(); ask(); });
askText.addEventListener('keydown', (e) => {
  // Enter 送出、Shift+Enter 換行；注音選字時的 Enter 不算
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && e.keyCode !== 229) { e.preventDefault(); ask(); }
});
askOut.addEventListener('click', (e) => {
  const b = e.target.closest('.card');
  if (b) applyPick({ route: b.dataset.r, d: +b.dataset.d, h: +b.dataset.h });
});

// ── 換路線、選格子 ──
function setRoute(code, first = false) {
  S.route = code;
  roadsEl.querySelectorAll('button').forEach((b, i) => b.setAttribute('aria-checked', String(i === pairOf(code))));
  const [from, to] = endsOf(route());
  $('.end.from b').textContent = from;
  $('.end.to b').textContent = to;
  if (L) paintCells(!first);
  select(S.d, S.h, first);
}

function select(d, h, quiet = false) {
  S.d = clamp(d, 0, ND - 1); S.h = clamp(h, 0, 23);
  if (L) {
    placeSelection();
    placeSign(!quiet);
    const [l1, l2] = ledText();
    led.set(l1, l2, !quiet);
  }
  renderPanel();
  drawChart();
  updateMap(!quiet);
  const u = new URL(location.href);
  u.searchParams.set('r', S.route); u.searchParams.set('d', DAYS[S.d].date); u.searchParams.set('h', String(S.h));
  history.replaceState(null, '', u);
}

// ── 面板內容 ──
function renderPanel() {
  const c = route(), d = DAYS[S.d], h = S.h, fw = PAIRS[pairOf(S.route)][0];
  const tt = c.tt[S.d][h], lo = c.lo[S.d][h], hi = c.hi[S.d][h], t24 = c.t24[S.d][h];
  const rc = c.reco[S.d];
  const extra = R(tt) - R(c.ff);

  $('.trip-note').textContent = `${fw}，這一段約 ${R(c.km)} 公里，不塞的話約 ${dur(c.ff)}。`;
  $('#panel .when').innerHTML = `<b>${d.label}</b>${mdLong(d.date)}（${d.weekday}）${h} 時出發`;
  $('#panel .big').textContent = dur(tt);
  $('#panel .sub').textContent = extra >= 1
    ? `預估 ${R(tt)} 分鐘，比不塞時多開 ${dur(extra)}，是不塞時的 ${(tt / c.ff).toFixed(1)} 倍。`
    : `預估 ${R(tt)} 分鐘，和不塞時差不多。`;

  hourIn.value = h;
  hourIn.setAttribute('aria-valuetext', `${h} 時出發，預估 ${dur(tt)}`);
  $('#panel .hour output').textContent = `${h} 時`;
  $('#panel .strip').innerHTML = c.tt[S.d].map((v) => `<span style="background:${LEVELS[levelOf(v / c.ff)].color}"></span>`).join('');
  daysEl.querySelectorAll('button').forEach((b, i) => b.setAttribute('aria-checked', String(i === S.d)));

  // 這一天怎麼選
  const save = R(rc.worst_tt) - R(rc.best_tt);   // 用四捨五入後的分鐘相減，和卡片上的兩個數字對得起來
  const near = rc.near_best && rc.near_best !== '—' && rc.near_best !== `${rc.best}時` ? `${rc.near_best}出發都差不多` : `${DAY0}–${DAY1} 時出發裡最快`;
  const cards = [];
  if (save < 5) {
    cards.push({ cls: 'fast', k: '快', h: rc.best, t1: '白天什麼時候出發都差不多', t2: `最快和最慢只差 ${dur(Math.max(save, 0))}`, v: rc.best_tt });
  } else {
    cards.push({ cls: 'fast', k: '快', h: rc.best, t1: `白天最快：${rc.best} 時出發`, t2: near, v: rc.best_tt });
    if (R(rc.night_best_tt) <= R(rc.best_tt) - 5) {
      cards.push({ cls: 'night', k: '夜', h: rc.night_best, t1: `半夜出發：${rc.night_best} 時`, t2: `比白天最快再少 ${dur(R(rc.best_tt) - R(rc.night_best_tt))}`, v: rc.night_best_tt });
    }
    cards.push({ cls: 'slow', k: '塞', h: rc.worst, t1: `最塞：${rc.worst} 時出發`, t2: `比最快多開 ${dur(save)}`, v: rc.worst_tt });
  }
  $('#panel .cards').innerHTML = cards.map((k) => `<button type="button" class="card ${k.cls}${k.h === h ? ' on' : ''}" data-h="${k.h}" aria-label="${k.t1}，約 ${dur(k.v)}，${k.t2}"><span class="k" aria-hidden="true">${k.k}</span><span><span class="t1">${k.t1}</span><span class="t2" style="display:block">${k.t2}</span></span><span class="dur">${dur(k.v)}</span></button>`).join('');

  // 細節
  $('#panel .range').innerHTML = `八成機會在 <b>${dur(lo)}</b> 到 <b>${dur(hi)}</b> 之間。`;
  const d24 = c.date24[S.d];
  $('#panel .cmp').innerHTML = t24 == null || !d24
    ? '2024 年同一天這個時刻沒有完整的紀錄。'
    : `2024 年的${d.label}（${md(d24)}）同一時刻出發，實際開了 <b>${dur(t24)}</b>。`;
  const edge = $('#panel .edge');
  if (c.edge[S.d][h]) {
    edge.hidden = false;
    edge.textContent = `這個時刻緊鄰預測會塞的時段，車潮可能提早或晚一點到。過去這種時刻，有 ${pct(FC.accuracy.edge_rate)} 實際已經塞了（其他預測不塞的時刻只有 ${pct(FC.accuracy.calm_rate)}）。`;
  } else edge.hidden = true;

  const counts = LEVELS.map(() => 0);
  c.tt[S.d].forEach((v) => counts[levelOf(v / c.ff)]++);
  $('#panel .mix').innerHTML = counts.map((n, i) => (n ? `<span style="flex:${n};background:${LEVELS[i].color}"></span>` : '')).join('');
  $('#panel .mix-key').innerHTML = counts.map((n, i) => (n ? `<li><i style="background:${LEVELS[i].color}"></i>${LEVELS[i].label} ${n} 小時</li>` : '')).join('');
  const parts = [rc.congested === '—' ? '這一天預測都不會塞到不塞時的 1.3 倍。' : `預測會塞（不塞時的 1.3 倍以上）：${rc.congested}出發。`];
  if (rc.edge && rc.edge !== '—') parts.push(`前後一小時要留意：${rc.edge}。`);
  $('#panel .bands').textContent = parts.join('');

  $('#dock-h').textContent = `${d.label} ${md(d.date)}（${d.weekday}），每個時刻出發要開多久`;
}
$('#panel .cards').addEventListener('click', (e) => {
  const b = e.target.closest('.card');
  if (b) select(S.d, Number(b.dataset.h));
});

// ── 下方：這一天的曲線（橫軸和上面的時刻欄對齊） ──
const chart = $('#dock .chart'), readout = $('#dock .readout');
const KEYS = {
  level: '底下的顏色和上面的格子同一套，越深越塞',
  band: '灰色帶是八成機會的範圍',
  y24: '虛線是 2024 年同一天實際開的時間',
};
function niceStep(span) { return [10, 15, 20, 30, 60, 90, 120].find((s) => span / s <= 4) ?? 120; }

function readoutFor(h, hovering) {
  const c = route(), di = S.d;
  const v = c.tt[di][h], t24 = c.t24[di][h];
  let s = `<b>${h} 時出發 ${R(v)} 分</b>`;
  if (S.tab === 'band' || hovering) s += `，八成在 ${R(c.lo[di][h])}–${R(c.hi[di][h])} 分`;
  if ((S.tab === 'y24' || hovering) && t24 != null) s += `，2024 年 ${R(t24)} 分`;
  return s + `<span class="key">${KEYS[S.tab]}</span>`;
}

let chartHover = null;
function drawChart() {
  const wrap = chart.parentElement;
  const W = wrap.clientWidth, H = wrap.clientHeight;
  if (!W || !H) return;
  chart.setAttribute('viewBox', `0 0 ${W} ${H}`);
  chart.replaceChildren();
  const c = route(), di = S.d, rc = c.reco[di];
  const tt = c.tt[di], lo = c.lo[di], hi = c.hi[di], t24 = c.t24[di];

  let xOf, step;
  const docked = !MOBILE.matches && L && L.mode === 'land';
  if (docked) {
    const off = board.getBoundingClientRect().left - chart.getBoundingClientRect().left;
    step = L.cw; xOf = (h) => off + L.x0 + (h + 0.5) * L.cw;
  } else {
    const ml = 48, mr = 10; step = (W - ml - mr) / 24; xOf = (h) => ml + (h + 0.5) * step;
  }
  const xL = xOf(-0.5), xR = xOf(23.5);
  const mt = 12, mb = 20;
  const vals = [...lo, ...hi, ...tt, ...t24.filter((v) => v != null), c.ff];
  const vmin = Math.min(...vals), vmax = Math.max(...vals);
  const st = niceStep(vmax - vmin);
  const y0 = Math.floor(vmin / st) * st, y1 = Math.ceil(vmax / st) * st;
  const y = (v) => mt + (1 - (v - y0) / (y1 - y0)) * (H - mt - mb);
  const yb = y(y0);

  for (let v = y0; v <= y1 + 1e-6; v += st) {
    el('line', { x1: xL, x2: xR, y1: y(v), y2: y(v), stroke: 'rgba(233,235,230,0.08)' }, chart);
    txt(chart, v + (v + st > y1 + 1e-6 ? ' 分' : ''), { x: xL - 7, y: y(v) + 3.5, 'text-anchor': 'end' });
  }
  for (let h = 0; h < 24; h += 3) txt(chart, h, { x: xOf(h), y: H - 4, 'text-anchor': 'middle' });
  if (xR + 16 < W) txt(chart, '時', { x: xR + 4, y: H - 4 });

  const line = (arr) => {
    let p = `M${xL},${y(arr[0])}`;
    for (let h = 0; h < 24; h++) p += `L${xOf(h)},${y(arr[h])}`;
    return p + `L${xR},${y(arr[23])}`;
  };
  if (S.tab === 'level') {
    // 像海拔剖面的坡度上色：每個時刻那一段塗成上面格子的顏色
    const defs = el('defs', {}, chart);
    const gr = el('linearGradient', { id: 'lv', gradientUnits: 'userSpaceOnUse', x1: xL, x2: xR, y1: 0, y2: 0 }, defs);
    for (let h = 0; h < 24; h++) {
      const col = LEVELS[levelOf(tt[h] / c.ff)].color;
      el('stop', { offset: h / 24, 'stop-color': col }, gr);
      el('stop', { offset: (h + 1) / 24, 'stop-color': col }, gr);
    }
    el('path', { d: `${line(tt)}L${xR},${yb}L${xL},${yb}Z`, fill: 'url(#lv)', opacity: 0.9 }, chart);
    for (let h = 1; h < 24; h++) el('line', { x1: xOf(h - 0.5), x2: xOf(h - 0.5), y1: yb, y2: y(Math.min(tt[h - 1], tt[h])), stroke: '#1f2225', 'stroke-width': 1, opacity: 0.55 }, chart);
  } else if (S.tab === 'band') {
    let band = `M${xL},${y(hi[0])}`;
    for (let h = 0; h < 24; h++) band += `L${xOf(h)},${y(hi[h])}`;
    band += `L${xR},${y(hi[23])}L${xR},${y(lo[23])}`;
    for (let h = 23; h >= 0; h--) band += `L${xOf(h)},${y(lo[h])}`;
    el('path', { d: band + `L${xL},${y(lo[0])}Z`, fill: '#5a6167', opacity: 0.8 }, chart);
  } else {
    let p = '', pen = false;
    for (let h = 0; h < 24; h++) {
      if (t24[h] == null) { pen = false; continue; }
      p += `${pen ? 'L' : 'M'}${xOf(h)},${y(t24[h])}`; pen = true;
    }
    if (p) el('path', { d: p, fill: 'none', stroke: '#c9cdc9', 'stroke-width': 1.6, 'stroke-dasharray': '4 3', 'stroke-linejoin': 'round' }, chart);
  }
  // 不塞時的基準線
  el('line', { x1: xL, x2: xR, y1: y(c.ff), y2: y(c.ff), stroke: '#3aa57c', 'stroke-width': 1.2, 'stroke-dasharray': '5 4' }, chart);
  txt(chart, `不塞 ${R(c.ff)}`, { x: xR - 2, y: y(c.ff) - 5, 'text-anchor': 'end' }).style.fill = '#3aa57c';
  // 2027 預測
  el('path', { d: line(tt), fill: 'none', stroke: '#e9ebe6', 'stroke-width': S.tab === 'level' ? 1.6 : 2, 'stroke-linejoin': 'round' }, chart);
  // 選到的時刻、白天最快
  el('line', { x1: xOf(S.h), x2: xOf(S.h), y1: mt - 6, y2: yb, stroke: '#e9ebe6', 'stroke-width': 1, opacity: 0.4 }, chart);
  el('circle', { cx: xOf(rc.best), cy: y(tt[rc.best]), r: 4.5, fill: '#3aa57c', stroke: '#1f2225', 'stroke-width': 2 }, chart);
  el('circle', { cx: xOf(S.h), cy: y(tt[S.h]), r: 5, fill: '#e9ebe6', stroke: '#1f2225', 'stroke-width': 2.2 }, chart);

  const guide = el('line', { y1: mt - 6, y2: yb, stroke: '#e9ebe6', 'stroke-width': 1, 'stroke-dasharray': '2 3', visibility: 'hidden' }, chart);
  const gdot = el('circle', { r: 3.5, fill: '#1f2225', stroke: '#e9ebe6', 'stroke-width': 1.6, visibility: 'hidden' }, chart);
  const hit = el('rect', { class: 'hit', x: xL, y: 0, width: xR - xL, height: H, fill: 'transparent' }, chart);
  const hourAt = (ev) => {
    const r = chart.getBoundingClientRect();
    return clamp(Math.floor((ev.clientX - r.left - xL) / step), 0, 23);
  };
  hit.addEventListener('pointermove', (ev) => {
    const h = hourAt(ev);
    if (h === chartHover) return;
    chartHover = h;
    guide.setAttribute('x1', xOf(h)); guide.setAttribute('x2', xOf(h)); guide.setAttribute('visibility', 'visible');
    gdot.setAttribute('cx', xOf(h)); gdot.setAttribute('cy', y(tt[h])); gdot.setAttribute('visibility', 'visible');
    readout.innerHTML = readoutFor(h, true);
    setHover({ d: S.d, h }, 'chart');
  });
  hit.addEventListener('pointerleave', () => {
    chartHover = null;
    guide.setAttribute('visibility', 'hidden'); gdot.setAttribute('visibility', 'hidden');
    readout.innerHTML = readoutFor(S.h, false);
    setHover(null);
  });
  hit.addEventListener('click', (ev) => { chartHover = null; select(S.d, hourAt(ev)); });
  chart.setAttribute('aria-label', `${DAYS[di].label}每個時刻出發的預估行車時間：白天最快 ${rc.best} 時約 ${R(rc.best_tt)} 分鐘，最塞 ${rc.worst} 時約 ${R(rc.worst_tt)} 分鐘，不塞時約 ${R(c.ff)} 分鐘。`);
  readout.innerHTML = readoutFor(S.h, false);
}

document.querySelectorAll('#dock .tabs button').forEach((b) => b.addEventListener('click', () => {
  S.tab = b.dataset.tab;
  document.querySelectorAll('#dock .tabs button').forEach((x) => x.setAttribute('aria-selected', String(x === b)));
  drawChart();
}));
$('#dock .tabs').addEventListener('keydown', (e) => {
  const mv = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
  if (!mv) return;
  const tabs = [...document.querySelectorAll('#dock .tabs button')];
  const i = (tabs.findIndex((t) => t.dataset.tab === S.tab) + mv + tabs.length) % tabs.length;
  tabs[i].click(); tabs[i].focus();
});

// ── 準不準？ ──
function buildAbout() {
  const A = FC.accuracy, E = FC.etl;
  const yi = (s) => `${s.slice(0, 4)} 年 ${Number(s.slice(4, 6))} 月 ${Number(s.slice(6, 8))} 日`;
  $('#about .about-body').innerHTML = `
    <h3>資料從哪裡來</h3>
    <p>高速公路局公開的 ETC 門架紀錄，從 ${yi(E.first_day)} 到 ${yi(E.last_day)}，共 ${E.days_files.toLocaleString()} 天、約 ${R(E.trips_total / 1e8)} 億趟車程。每一趟都知道幾點經過哪個門架，所以算得出「某個時刻出發，整段路要開多久」。</p>
    <p>地圖的海岸線和縣市界來自內政部（用 taiwan-atlas 整理好的版本），國道的位置來自高速公路局的門架和路段資料。</p>
    <p>「說說你的行程」會把你打的那句話送給 Anthropic 的 Claude（Haiku 5.5），請它拆成路線、日子和出發時段；建議的時間全部是從上面的預測表查出來的，AI 不提供任何數字。我們不保存你打的句子。AI 沒回應時改用關鍵字比對。</p>
    <h3>怎麼猜的</h3>
    <p>翻出往年同一個位置的日子（例如往年的除夕上午 10 點），看那時塞成怎樣，再依今年平常的車流多寡調整。8 種方法各猜一次，最後照它們在模擬考的表現，決定每一種聽幾分，合成一個答案。</p>
    <p>要猜 2027 年春節時，資料只到 ${yi(E.last_day)}，離連假還有 ${FC.gap_days} 天以上。所以測驗時也一樣：每個連假都假裝回到 ${FC.gap_days} 天前，只用那時有的資料來猜。</p>
    <h3>考過幾次試</h3>
    <p>前面的連假當練習題和模擬考，用來挑方法、定設定；最後 ${A.test_holidays} 個連假當正式考，設定全部定案以後才考，只考一次。只在模擬考考得好可能是<b>死背答案</b>，所以下面都是正式考的成績：</p>
    <ul>
      <li>白天出發的時刻，預測平均差 <b>${A.mae_day.toFixed(1)} 分鐘</b>（全天平均差 ${A.mae.toFixed(1)} 分鐘，半夜比較好猜）。</li>
      <li>100 次預測裡有 ${R(A.within10 * 100)} 次，誤差不到那趟車程的一成。</li>
      <li>照預測挑白天最快的時刻出門，平均只比「事後才知道的真正最快時刻」多開 <b>${A.regret.toFixed(1)} 分鐘</b>；挑一個不快不慢的白天時刻，平均要多開 ${A.regret_random.toFixed(1)} 分鐘。</li>
      <li>實際最塞的那個時刻，有 ${pct(A.worst_in_top3)} 落在預測最塞的前三名裡。</li>
      <li>面板上的「八成機會在⋯之間」，正式考時實際有 ${pct(A.coverage)} 落在範圍裡，比八成少一點。</li>
    </ul>
    <h3>要小心的地方</h3>
    <ul>
      <li>真的很塞的日子，預測的「當天最塞」通常偏低，平均比實際少 ${Math.abs(A.peak_bias).toFixed(1)} 分鐘。看到顏色很深的格子，實際可能更久。</li>
      <li>颱風、大雨、事故、臨時封路都猜不到。</li>
      <li>標「前後一小時要留意」的時刻，緊鄰預測會塞的時段；過去這種時刻有 ${pct(A.edge_rate)} 實際已經塞了。</li>
    </ul>`;
}
let aboutOpener = null;
function openAbout(from) {
  buildAbout();
  aboutOpener = from;
  $('#about').hidden = false;
  $('#about .close').focus();
}
function closeAbout() {
  if ($('#about').hidden) return;
  $('#about').hidden = true;
  if (aboutOpener) aboutOpener.focus();
}
$('#btn-about').addEventListener('click', (e) => openAbout(e.currentTarget));
$('#btn-about2').addEventListener('click', (e) => openAbout(e.currentTarget));
$('#about .close').addEventListener('click', closeAbout);
$('#about').addEventListener('click', (e) => { if (e.target.id === 'about') closeAbout(); });

// ── 版面切換（手機把曲線收進抽屜）、重排 ──
const dock = $('#dock');
function placeDock() {
  if (MOBILE.matches) $('#panel .dock-slot').append(dock);
  else document.body.insertBefore(dock, $('#about'));
  if (!MOBILE.matches) setSheet(false);
}
// ResizeObserver 本身就是每一格畫面最多呼叫一次，直接重排（分頁在背景時 requestAnimationFrame 會停，不能靠它）
function relayout() {
  computeLayout();
  buildGrid();
  paintCells(false);
  placeSelection();
  led.size(L.signW);
  placeSign(false);
  drawChart();
}
MOBILE.addEventListener('change', () => { placeDock(); placeMap(); relayout(); });
MAPCOL.addEventListener('change', () => { placeMap(); relayout(); });

async function init() {
  try { await document.fonts.load('16px Huninn'); } catch (e) { /* 用後備字 */ }
  placeDock();
  tw.style.aspectRatio = `${TW.w + PAD_MAP[0] + PAD_MAP[1]} / ${TW.h + PAD_MAP[2] + PAD_MAP[3]}`;
  placeMap();
  computeLayout();
  buildGrid();
  led.size(L.signW);
  setRoute(S.route, true);
  let first = true;
  new ResizeObserver(() => { if (first) { first = false; return; } relayout(); }).observe(board);
  new ResizeObserver(() => drawChart()).observe($('#dock .chart-wrap'));
  new ResizeObserver(() => buildMap()).observe(tw);
  let seen = false;
  try { seen = localStorage.getItem(TIPS_KEY) === '1'; } catch (e) { /* 無痕模式 */ }
  if (!seen && q.get('tips') !== '0') showTips(true);
  setTimeout(() => { window.__ready = true; }, 600);   // 截圖工具等這個
}
init();

window.__fc = { S, select, setRoute, get L() { return L; } };
