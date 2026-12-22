// 春節返鄉，幾點出門？2027 國道逐時預測的立體時刻表
// 一條車道＝一天，往右＝一天裡的出發時刻；疊高＝比不塞時多開的時間，顏色＝是不塞時的幾倍。
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';

const FC = window.FC;
const DAYS = FC.days;
const ND = DAYS.length, NH = 24, NC = ND * NH;
const ROUTES = Object.fromEntries(FC.corridors.map((c) => [c.code, c]));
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
const REDUCE = matchMedia('(prefers-reduced-motion: reduce)').matches;

// 尺寸（世界座標，1＝一格出發時刻的寬）
const PX = 1.0, PZ = 1.42, TILE = 0.88, BASE_H = 0.07, LH = 0.36, GAP = 0.045, MAX_LAYERS = 11;
const STEPS = [5, 10, 15, 20, 30, 60];
const X = (h) => (h - 11.5) * PX;
const Z = (d) => (d - 6) * PZ;
const GX0 = X(0) - PX / 2, GX1 = X(23) + PX / 2, GZ0 = Z(0) - PZ / 2, GZ1 = Z(ND - 1) + PZ / 2;
const BOARD = { x0: GX0 - 3.7, x1: GX1 + 0.9, z0: GZ0 - 0.9, z1: GZ1 + 2.35 };
const HOUR_Z = GZ1 + 0.8, DAYBAR_Z = GZ1 + 1.7;
const HOL_X = GX0 - 2.95;            // 春節連假括號的位置
const SIGN_W = 6.0;
const HOL = DAYS.map((d, i) => (d.holiday ? i : -1)).filter((i) => i >= 0);

const $ = (s, el = document) => el.querySelector(s);
const R = Math.round;
const dur = (m) => {
  m = R(m);
  const h = Math.floor(m / 60), r = m % 60;
  return h ? (r ? `${h} 小時 ${r} 分` : `${h} 小時`) : `${r} 分`;
};
const md = (iso) => { const [, m, d] = iso.split('-').map(Number); return `${m}/${d}`; };
const mdLong = (iso) => { const [, m, d] = iso.split('-').map(Number); return `${m} 月 ${d} 日`; };
const shortLabel = (s) => (s.startsWith('除夕前') ? '前' + s.slice(3) : s);
const destOf = (c) => c.name.split('→')[1];
const pct = (x) => `${R(x * 100)}%`;
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
function mulberry32(a) {
  return () => { a |= 0; a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}

// ── 狀態 ──
const q = new URLSearchParams(location.search);
const S = { route: null, d: 0, h: 0, hover: -1 };
{
  const r = ROUTES[q.get('r')] ? q.get('r') : 'N1_TPE_KHH';
  S.route = r;
  const di = DAYS.findIndex((x) => x.date === q.get('d'));
  const hi = q.has('h') ? clamp(parseInt(q.get('h'), 10) || 0, 0, 23) : -1;
  if (di >= 0) { S.d = di; S.h = hi >= 0 ? hi : ROUTES[r].reco[di].worst; }
  else {
    // 預設：這條路線預測最塞的那一格（面板會接著告訴你同一天什麼時候最快）
    const c = ROUTES[r]; let best = -1;
    c.tt.forEach((row, d) => row.forEach((v, h) => { if (v > best) { best = v; S.d = d; S.h = h; } }));
    if (hi >= 0) S.h = hi;
  }
}
const route = () => ROUTES[S.route];
const stepOf = (c) => {
  let mx = 0;
  c.tt.forEach((row) => row.forEach((v) => { mx = Math.max(mx, v - c.ff); }));
  return STEPS.find((s) => mx / s <= 10) ?? 60;
};

// ── 介面骨架 ──
const roadsEl = $('#routes .roads');
for (const [fw, a, b] of PAIRS) {
  const tag = document.createElement('span');
  tag.className = 'fw'; tag.textContent = fw; tag.setAttribute('aria-hidden', 'true');
  roadsEl.append(tag);
  for (const code of [a, b]) {
    const btn = document.createElement('button');
    btn.type = 'button'; btn.setAttribute('role', 'radio'); btn.dataset.code = code;
    btn.textContent = ROUTES[code].name.replace(/^國\d+ /, '');
    btn.setAttribute('aria-label', ROUTES[code].name);
    btn.addEventListener('click', () => setRoute(code));
    roadsEl.append(btn);
  }
}
roadsEl.addEventListener('keydown', (e) => {
  if (!['ArrowRight', 'ArrowLeft', 'ArrowDown', 'ArrowUp'].includes(e.key)) return;
  e.preventDefault();
  const codes = PAIRS.flatMap((p) => [p[1], p[2]]);
  const i = codes.indexOf(S.route) + (e.key === 'ArrowRight' || e.key === 'ArrowDown' ? 1 : -1);
  setRoute(codes[(i + codes.length) % codes.length]);
  $(`.roads button[data-code="${S.route}"]`).focus();
});

const daysEl = $('#detail .days');
DAYS.forEach((d, i) => {
  const btn = document.createElement('button');
  btn.type = 'button'; btn.setAttribute('role', 'radio');
  if (d.holiday) btn.classList.add('hol');
  btn.innerHTML = `${shortLabel(d.label)}<span>${md(d.date)}</span>`;
  btn.setAttribute('aria-label', `${d.label} ${mdLong(d.date)}（${d.weekday}）`);
  btn.addEventListener('click', () => select(i, S.h));
  daysEl.append(btn);
});
document.querySelectorAll('.hstep button').forEach((b) => b.addEventListener('click', () => select(S.d, clamp(S.h + Number(b.dataset.dh), 0, 23))));

const levelsEl = $('#legend .levels');
for (const l of LEVELS) {
  const li = document.createElement('li');
  li.innerHTML = `<i style="background:${l.color}"></i>${l.label}`;
  levelsEl.append(li);
}

const grip = $('#detail .grip');
grip.addEventListener('click', () => {
  const open = $('#detail').classList.toggle('open');
  document.body.classList.toggle('sheet-open', open);
  grip.setAttribute('aria-expanded', String(open));
  grip.setAttribute('aria-label', open ? '收合資訊面板' : '展開資訊面板');
});

// ── 3D 場景 ──
const canvas = $('#scene');
let renderer = null;
try {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
} catch (e) { renderer = null; }

let dirty = true;
const anims = new Set();
let scene, camera, controls, layers, bases, labels = [], flags = [], sign, led, marker, ring, colStripe, rowStripe, boardTex;
const cur = new Float32Array(NC), from = new Float32Array(NC), to = new Float32Array(NC);
const cellColor = Array.from({ length: NC }, () => new THREE.Color());
let viewMode = 'land', labelMode = 'land', fitInfo = null;

async function initScene() {
  try { await document.fonts.load('40px Huninn'); } catch (e) { /* 用後備字 */ }
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.NeutralToneMapping;
  renderer.toneMappingExposure = 1.0;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;

  scene = new THREE.Scene();
  const BG = new THREE.Color('#26292c');
  scene.background = BG;
  scene.fog = new THREE.Fog(BG, 70, 150);
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  scene.environmentIntensity = 0.5;

  camera = new THREE.PerspectiveCamera(26, 1, 0.5, 400);
  controls = new OrbitControls(camera, canvas);
  controls.enableDamping = true;
  controls.dampingFactor = 0.085;
  controls.minPolarAngle = 0.12;
  controls.maxPolarAngle = 1.22;
  controls.minAzimuthAngle = -1.85;
  controls.maxAzimuthAngle = 0.75;
  controls.screenSpacePanning = false;
  controls.rotateSpeed = 0.7;
  controls.zoomSpeed = 0.8;

  scene.add(new THREE.HemisphereLight('#e6ebee', '#2a2d30', 1.0));
  const sun = new THREE.DirectionalLight('#fff4e6', 2.3);
  sun.position.set(-16, 30, 18);
  sun.target.position.set(-2, 0, 1);
  sun.castShadow = true;
  sun.shadow.mapSize.set(4096, 4096);
  Object.assign(sun.shadow.camera, { left: -27, right: 27, top: 24, bottom: -24, near: 5, far: 90 });
  sun.shadow.bias = -0.0003;
  sun.shadow.normalBias = 0.025;
  scene.add(sun, sun.target);

  buildGround();
  buildBoard();
  buildLabels();
  buildStacks();
  buildFlags();
  buildSelection();
  buildSign();

  bindPointer();
  addEventListener('resize', onResize);
  new ResizeObserver(onResize).observe(document.body);
  onResize();
  setRoute(S.route, true);
  requestAnimationFrame(frame);
}

function grainTexture(size, base, seed, amount = 1) {
  const cv = document.createElement('canvas'); cv.width = cv.height = size;
  const g = cv.getContext('2d');
  g.fillStyle = base; g.fillRect(0, 0, size, size);
  const rnd = mulberry32(seed);
  for (let i = 0; i < size * size * 0.09 * amount; i++) {
    const x = rnd() * size, y = rnd() * size, light = rnd() < 0.45;
    g.fillStyle = light ? `rgba(255,255,255,${0.025 + rnd() * 0.06})` : `rgba(0,0,0,${0.05 + rnd() * 0.09})`;
    const s = rnd() < 0.08 ? 2.2 : 1.1;
    g.fillRect(x, y, s, s);
  }
  return cv;
}

function buildGround() {
  const tex = new THREE.CanvasTexture(grainTexture(512, '#26292c', 3, 0.8));
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(36, 36);
  tex.anisotropy = 8;
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(320, 320), new THREE.MeshStandardMaterial({ map: tex, roughness: 0.96 }));
  ground.rotation.x = -Math.PI / 2;
  ground.position.y = -0.36;
  ground.receiveShadow = true;
  scene.add(ground);
}

function buildBoard() {
  const ppu = 72;
  const W = Math.round((BOARD.x1 - BOARD.x0) * ppu), H = Math.round((BOARD.z1 - BOARD.z0) * ppu);
  const cv = document.createElement('canvas'); cv.width = W; cv.height = H;
  const g = cv.getContext('2d');
  const px = (x) => (x - BOARD.x0) * ppu, pz = (z) => (z - BOARD.z0) * ppu;
  g.fillStyle = '#3a3e42'; g.fillRect(0, 0, W, H);
  // 柏油的骨材顆粒（全頁唯一的紋理）
  const rnd = mulberry32(11);
  for (let i = 0; i < (W * H) / 11; i++) {
    const x = rnd() * W, y = rnd() * H, light = rnd() < 0.48;
    g.fillStyle = light ? `rgba(255,255,255,${0.03 + rnd() * 0.07})` : `rgba(0,0,0,${0.05 + rnd() * 0.11})`;
    const s = rnd() < 0.07 ? 2.6 : 1.3;
    g.fillRect(x, y, s, s);
  }
  // 車道虛線：一天一條車道
  g.fillStyle = 'rgba(233,235,230,0.72)';
  for (let d = 0; d < ND - 1; d++) {
    const z = Z(d) + PZ / 2;
    for (let h = 0; h < NH; h++) g.fillRect(px(X(h) - 0.3), pz(z) - 0.03 * ppu, 0.6 * ppu, 0.06 * ppu);
  }
  // 邊線：內側黃、外側白
  g.fillStyle = '#d9b23e';
  g.fillRect(px(GX0 - 0.25), pz(GZ0 - 0.12) - 0.045 * ppu, (GX1 - GX0 + 0.5) * ppu, 0.09 * ppu);
  g.fillStyle = 'rgba(233,235,230,0.86)';
  g.fillRect(px(GX0 - 0.25), pz(GZ1 + 0.12) - 0.045 * ppu, (GX1 - GX0 + 0.5) * ppu, 0.09 * ppu);
  // 春節連假的括號
  const hz0 = Z(HOL[0]) - PZ / 2 + 0.12, hz1 = Z(HOL[HOL.length - 1]) + PZ / 2 - 0.12, hx = HOL_X;
  g.fillStyle = '#d9b23e';
  g.fillRect(px(hx) - 0.03 * ppu, pz(hz0), 0.06 * ppu, (hz1 - hz0) * ppu);
  g.fillRect(px(hx), pz(hz0), 0.22 * ppu, 0.06 * ppu);
  g.fillRect(px(hx), pz(hz1) - 0.06 * ppu, 0.22 * ppu, 0.06 * ppu);
  // 白天出發（6–21 時）的括號，中間留給字
  g.fillStyle = 'rgba(233,235,230,0.5)';
  const bx0 = X(DAY0) - 0.42, bx1 = X(DAY1) + 0.42, mid = (X(DAY0) + X(DAY1)) / 2;
  g.fillRect(px(bx0), pz(DAYBAR_Z) - 0.02 * ppu, (mid - 1.35 - bx0) * ppu, 0.04 * ppu);
  g.fillRect(px(mid + 1.35), pz(DAYBAR_Z) - 0.02 * ppu, (bx1 - mid - 1.35) * ppu, 0.04 * ppu);
  g.fillRect(px(bx0), pz(DAYBAR_Z - 0.2), 0.04 * ppu, 0.2 * ppu);
  g.fillRect(px(bx1) - 0.04 * ppu, pz(DAYBAR_Z - 0.2), 0.04 * ppu, 0.2 * ppu);

  boardTex = new THREE.CanvasTexture(cv);
  boardTex.colorSpace = THREE.SRGBColorSpace;
  boardTex.anisotropy = renderer.capabilities.getMaxAnisotropy();
  const side = new THREE.MeshStandardMaterial({ color: '#767c7a', roughness: 0.9 });
  const top = new THREE.MeshStandardMaterial({ map: boardTex, roughness: 0.93 });
  const slab = new THREE.Mesh(new THREE.BoxGeometry(BOARD.x1 - BOARD.x0, 0.36, BOARD.z1 - BOARD.z0), [side, side, top, side, side, side]);
  slab.position.set((BOARD.x0 + BOARD.x1) / 2, -0.18, (BOARD.z0 + BOARD.z1) / 2);
  slab.receiveShadow = true;
  slab.castShadow = true;
  scene.add(slab);
}

// 路面上的字：每個字是一片平貼在路上的面，跟著視角轉成正的（從前面看或從左邊看）
function textCanvas(text, { size = 0.4, color = '#e9ebe6', vertical = false } = {}) {
  const ppu = 150, fs = Math.round(size * ppu);
  const cv = document.createElement('canvas'); const g = cv.getContext('2d');
  const font = `${fs}px Huninn, "Noto Sans TC", sans-serif`;
  g.font = font;
  const chars = [...text];
  let w, h;
  if (vertical) { w = Math.ceil(fs * 1.3); h = Math.ceil(chars.length * fs * 1.1 + fs * 0.3); }
  else { w = Math.ceil(g.measureText(text).width + fs * 0.3); h = Math.ceil(fs * 1.35); }
  cv.width = w; cv.height = h;
  g.font = font; g.fillStyle = color; g.textAlign = 'center'; g.textBaseline = 'middle';
  if (vertical) chars.forEach((ch, i) => g.fillText(ch, w / 2, fs * 0.15 + fs * 0.55 + i * fs * 1.1));
  else g.fillText(text, w / 2, h / 2 + fs * 0.05);
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = renderer.capabilities.getMaxAnisotropy();
  return { tex, w: w / ppu, h: h / ppu };
}

function addLabel(spec) {
  // spec: { land: {text, opt, x, z, anchor}, port: {...} }，anchor: 'c' | 'r' | 'l'（以讀字方向算）
  const geo = new THREE.PlaneGeometry(1, 1);
  const mat = new THREE.MeshStandardMaterial({ transparent: true, depthWrite: false, roughness: 0.9, polygonOffset: true, polygonOffsetFactor: -2 });
  const mesh = new THREE.Mesh(geo, mat);
  mesh.rotation.order = 'YXZ';
  mesh.rotation.x = -Math.PI / 2;
  mesh.position.y = 0.004;
  mesh.receiveShadow = true;
  mesh.renderOrder = 1;
  const modes = {};
  for (const k of ['land', 'port']) {
    const m = spec[k];
    if (!m) continue;
    modes[k] = { ...m, ...textCanvas(m.text, m.opt) };
  }
  scene.add(mesh);
  labels.push({ mesh, modes });
}

function applyLabelMode(mode) {
  labelMode = mode;
  for (const f of flags) f.rotation.y = mode === 'port' ? -Math.PI / 2 : 0;   // 旗面朝鏡頭那一側
  for (const L of labels) {
    const m = L.modes[mode] || L.modes.land;
    L.mesh.material.map = m.tex; L.mesh.material.needsUpdate = true;
    L.mesh.scale.set(m.w, m.h, 1);
    const yaw = mode === 'port' ? -Math.PI / 2 : 0;
    L.mesh.rotation.y = yaw;
    // 讀字方向：land 是 +x，port 是 +z
    const dir = mode === 'port' ? new THREE.Vector3(0, 0, 1) : new THREE.Vector3(1, 0, 0);
    const up = mode === 'port' ? new THREE.Vector3(1, 0, 0) : new THREE.Vector3(0, 0, -1);   // 畫面上方
    const off = m.anchor === 'r' ? -m.w / 2 : m.anchor === 'l' ? m.w / 2 : 0;
    const offUp = m.anchor === 't' ? -m.h / 2 : 0;
    L.mesh.position.set(m.x + dir.x * off + up.x * offUp, 0.004, m.z + dir.z * off + up.z * offUp);
  }
  dirty = true;
}

function buildLabels() {
  const paint = '#e9ebe6', dim = 'rgba(233,235,230,0.68)';
  DAYS.forEach((d, i) => {
    const c = d.holiday ? paint : dim;
    addLabel({
      land: { text: d.label, opt: { size: 0.46, color: c }, x: GX0 - 0.3, z: Z(i) - 0.16, anchor: 'r' },
      // 側邊看時，一天一欄，日子的名字直寫
      port: { text: shortLabel(d.label), opt: { size: 0.46, color: c, vertical: true }, x: GX0 - 0.25, z: Z(i), anchor: 't' },
    });
    addLabel({
      land: { text: `${md(d.date)}（${d.weekday}）`, opt: { size: 0.29, color: dim }, x: GX0 - 0.3, z: Z(i) + 0.36, anchor: 'r' },
      port: { text: md(d.date), opt: { size: 0.32, color: dim }, x: GX0 - 2.12, z: Z(i), anchor: 't' },
    });
  });
  for (let h = 0; h < NH; h++) {
    const strong = h % 3 === 0;
    const opt = { size: strong ? 0.44 : 0.34, color: strong ? paint : dim };
    const optP = { size: 0.44, color: strong ? paint : dim };
    addLabel({ land: { text: String(h), opt, x: X(h), z: HOUR_Z, anchor: 'c' }, port: { text: String(h), opt: optP, x: X(h), z: HOUR_Z, anchor: 'c' } });
  }
  addLabel({
    land: { text: '出發時刻', opt: { size: 0.3, color: dim }, x: GX0 - 0.3, z: HOUR_Z, anchor: 'r' },
    port: { text: '出發時刻', opt: { size: 0.3, color: dim }, x: GX0 - 0.55, z: HOUR_Z + 0.2, anchor: 'l' },
  });
  const mid = (X(DAY0) + X(DAY1)) / 2;
  const dayOpt = { size: 0.28, color: dim };
  addLabel({
    land: { text: `白天 ${DAY0}–${DAY1} 時`, opt: dayOpt, x: mid, z: DAYBAR_Z, anchor: 'c' },
    port: { text: `白天 ${DAY0}–${DAY1} 時`, opt: dayOpt, x: mid, z: DAYBAR_Z, anchor: 'c' },
  });
  const hzMid = (Z(HOL[0]) + Z(HOL[HOL.length - 1])) / 2;
  addLabel({
    land: { text: '春節連假', opt: { size: 0.32, color: '#e2b83c', vertical: true }, x: HOL_X - 0.36, z: hzMid, anchor: 'c' },
    port: { text: '春節連假', opt: { size: 0.32, color: '#e2b83c' }, x: HOL_X - 0.12, z: hzMid, anchor: 't' },
  });
  applyLabelMode('land');
}

const _m = new THREE.Matrix4(), _p = new THREE.Vector3(), _q = new THREE.Quaternion(), _s = new THREE.Vector3();

// 方塊一層一層疊：只畫用得到的層（緊密排在前面），省掉空的實例
const instCell = new Int16Array(NC * MAX_LAYERS), cellStart = new Int32Array(NC), cellLen = new Int8Array(NC);

function buildStacks() {
  const layerGeo = new RoundedBoxGeometry(TILE * 0.93, LH - GAP, TILE * 0.93, 2, 0.05);
  const baseGeo = new RoundedBoxGeometry(TILE, BASE_H, TILE, 2, 0.028);
  const matL = new THREE.MeshStandardMaterial({ roughness: 0.58, metalness: 0 });
  const matB = new THREE.MeshStandardMaterial({ roughness: 0.7, metalness: 0 });
  layers = new THREE.InstancedMesh(layerGeo, matL, NC * MAX_LAYERS);
  bases = new THREE.InstancedMesh(baseGeo, matB, NC);
  layers.castShadow = layers.receiveShadow = true;
  bases.castShadow = bases.receiveShadow = true;
  const white = new THREE.Color('#ffffff');
  for (let c = 0; c < NC; c++) {
    const d = Math.floor(c / NH), h = c % NH;
    _m.makeTranslation(X(h), BASE_H / 2, Z(d));
    bases.setMatrixAt(c, _m);
    bases.setColorAt(c, white);
  }
  for (let i = 0; i < NC * MAX_LAYERS; i++) layers.setColorAt(i, white);
  layers.count = 0;
  // 實例一直在變，用固定的大範圍當外框（點選時的射線檢查要用）
  const sphere = new THREE.Sphere(new THREE.Vector3((GX0 + GX1) / 2, 2, (GZ0 + GZ1) / 2), 26);
  layers.boundingSphere = sphere;
  layers.boundingBox = new THREE.Box3(new THREE.Vector3(GX0, 0, GZ0), new THREE.Vector3(GX1, BASE_H + MAX_LAYERS * LH, GZ1));
  layers.frustumCulled = false;
  scene.add(bases, layers);
}

function topY(c) { return BASE_H + Math.max(0, cur[c]); }

// 顏色代表塞的程度，選到的格子不改色（靠白框和箭頭標出來）；滑過去只稍微提亮
function cellPaint(c, out) {
  out.copy(cellColor[c]);
  if (c === S.hover) out.offsetHSL(0, 0, 0.07);
  return out;
}
const _c = new THREE.Color();

function packLayers() {
  let n = 0;
  for (let c = 0; c < NC; c++) {
    cellStart[c] = n;
    const d = Math.floor(c / NH), h = c % NH, x = X(h), z = Z(d);
    const hgt = Math.max(0, cur[c]);
    const full = Math.floor(hgt / LH + 1e-6), frac = hgt / LH - full;
    cellPaint(c, _c);
    for (let k = 0; k <= Math.min(full, MAX_LAYERS - 1); k++) {
      if (k < full) { _p.set(x, BASE_H + k * LH + LH / 2, z); _s.set(1, 1, 1); }
      else if (frac > 0.05) { const ph = (LH - GAP) * frac; _p.set(x, BASE_H + k * LH + GAP / 2 + ph / 2, z); _s.set(1, frac, 1); }
      else break;
      layers.setMatrixAt(n, _m.compose(_p, _q.identity(), _s));
      layers.setColorAt(n, _c);
      instCell[n] = c;
      n++;
    }
    cellLen[c] = n - cellStart[c];
  }
  layers.count = n;
  layers.instanceMatrix.needsUpdate = true;
  layers.instanceColor.needsUpdate = true;
  dirty = true;
}

function paintCell(c) {
  cellPaint(c, _c);
  bases.setColorAt(c, _c);
  for (let i = cellStart[c]; i < cellStart[c] + cellLen[c]; i++) layers.setColorAt(i, _c);
  bases.instanceColor.needsUpdate = true;
  layers.instanceColor.needsUpdate = true;
  dirty = true;
}

function buildFlags() {
  const poleGeo = new THREE.CylinderGeometry(0.025, 0.025, 0.78, 8);
  const flagShape = new THREE.Shape();
  flagShape.moveTo(0, 0); flagShape.lineTo(0.42, -0.13); flagShape.lineTo(0, -0.26); flagShape.closePath();
  const flagGeo = new THREE.ShapeGeometry(flagShape);
  const poleMat = new THREE.MeshStandardMaterial({ color: '#e9ebe6', roughness: 0.5 });
  const flagMat = new THREE.MeshStandardMaterial({ color: '#0d6a4d', roughness: 0.6, side: THREE.DoubleSide });
  for (let d = 0; d < ND; d++) {
    const g = new THREE.Group();
    const pole = new THREE.Mesh(poleGeo, poleMat); pole.position.y = 0.39; pole.castShadow = true;
    const flag = new THREE.Mesh(flagGeo, flagMat); flag.position.set(0.02, 0.78, 0); flag.castShadow = true;
    g.add(pole, flag);
    g.position.set(0, 0, Z(d));
    scene.add(g);
    flags.push(g);
  }
}

function placeFlags() {
  const c = route();
  for (let d = 0; d < ND; d++) {
    const h = c.reco[d].best, cell = d * NH + h;
    flags[d].position.set(X(h) - 0.28, topY(cell), Z(d) - 0.28);
  }
}

function buildSelection() {
  ring = new THREE.Group();
  const rm = new THREE.MeshStandardMaterial({ color: '#f5f6f2', roughness: 0.4 });
  const L = TILE + 0.1, T = 0.045, Hh = 0.11;
  for (const [w, dd, x, z] of [[L, T, 0, -L / 2], [L, T, 0, L / 2], [T, L, -L / 2, 0], [T, L, L / 2, 0]]) {
    const m = new THREE.Mesh(new THREE.BoxGeometry(w, Hh, dd), rm); m.position.set(x, Hh / 2, z); m.castShadow = true; ring.add(m);
  }
  scene.add(ring);
  marker = new THREE.Mesh(new THREE.ConeGeometry(0.24, 0.5, 24), new THREE.MeshStandardMaterial({ color: '#f5f6f2', roughness: 0.35 }));
  marker.rotation.x = Math.PI;
  marker.castShadow = true;
  scene.add(marker);
  const sm = new THREE.MeshBasicMaterial({ color: '#ffffff', transparent: true, opacity: 0.1, depthWrite: false });
  colStripe = new THREE.Mesh(new THREE.PlaneGeometry(PX * 0.98, GZ1 - GZ0 + 0.3), sm);
  colStripe.rotation.x = -Math.PI / 2; colStripe.position.set(0, 0.003, (GZ0 + GZ1) / 2);
  rowStripe = new THREE.Mesh(new THREE.PlaneGeometry(GX1 - GX0 + 0.3, PZ * 0.96), sm);
  rowStripe.rotation.x = -Math.PI / 2; rowStripe.position.set((GX0 + GX1) / 2, 0.003, 0);
  scene.add(colStripe, rowStripe);
}

function placeSelection() {
  const c = S.d * NH + S.h;
  // 白框套在那一疊的最上面，從上往下看一定看得到
  ring.position.set(X(S.h), Math.max(0, topY(c) - 0.1), Z(S.d));
  marker.position.set(X(S.h), topY(c) + 0.75, Z(S.d));
  colStripe.position.x = X(S.h);
  rowStripe.position.z = Z(S.d);
  dirty = true;
}

// ── 路邊的可變資訊標誌（LED 點陣） ──
function buildLed() {
  const cols = 176, rows = 40, pitch = 5.5, pad = 16;
  const W = Math.round(cols * pitch + pad * 2), H = Math.round(rows * pitch + pad * 2);
  const cv = document.createElement('canvas'); cv.width = W; cv.height = H;
  const g = cv.getContext('2d');
  const raster = document.createElement('canvas'); raster.width = cols; raster.height = rows;
  const rg = raster.getContext('2d', { willReadFrequently: true });
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 8;
  let shown = new Uint8Array(cols * rows), next = shown;
  function bits(l1, l2) {
    rg.clearRect(0, 0, cols, rows);
    rg.fillStyle = '#fff'; rg.textAlign = 'center'; rg.textBaseline = 'alphabetic';
    rg.font = '18px Huninn, "Noto Sans TC", sans-serif';
    rg.fillText(l1, cols / 2, 17);
    rg.fillText(l2, cols / 2, 37);
    const data = rg.getImageData(0, 0, cols, rows).data;
    const out = new Uint8Array(cols * rows);
    for (let i = 0; i < cols * rows; i++) out[i] = data[i * 4 + 3] > 96 ? 1 : 0;
    return out;
  }
  function draw(wipe) {
    g.fillStyle = '#141516'; g.fillRect(0, 0, W, H);
    const edge = wipe == null ? cols + 10 : wipe * (cols + 10);
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        const i = r * cols + c;
        const on = c < edge - 6 ? next[i] : c < edge ? 0 : shown[i];
        const x = pad + c * pitch + pitch / 2, y = pad + r * pitch + pitch / 2;
        g.fillStyle = on ? '#f4a614' : '#2a2722';
        g.beginPath(); g.arc(x, y, pitch * (on ? 0.4 : 0.34), 0, Math.PI * 2); g.fill();
      }
    }
    tex.needsUpdate = true;
    dirty = true;
  }
  function set(l1, l2, animate) {
    const b = bits(l1, l2);
    if (!animate || REDUCE) { shown = next = b; draw(null); return; }
    next = b;
    const t0 = performance.now();
    anims.add((now) => {
      const t = clamp((now - t0) / 380, 0, 1);
      draw(t);
      if (t >= 1) { shown = next; return false; }
      return true;
    });
  }
  return { tex, set, aspect: W / H };
}

function buildSign() {
  led = buildLed();
  sign = new THREE.Group();
  const PW = SIGN_W, PH = PW / led.aspect, POST = 0.55;
  const housingMat = new THREE.MeshStandardMaterial({ color: '#1e2123', roughness: 0.55, metalness: 0.25 });
  const housing = new THREE.Mesh(new RoundedBoxGeometry(PW + 0.26, PH + 0.26, 0.28, 2, 0.05), housingMat);
  const cy = POST + (PH + 0.26) / 2;
  housing.position.y = cy; housing.castShadow = true;
  const face = new THREE.Mesh(new THREE.PlaneGeometry(PW, PH), new THREE.MeshBasicMaterial({ map: led.tex, toneMapped: false }));
  face.position.set(0, cy, 0.142);
  const postMat = new THREE.MeshStandardMaterial({ color: '#9aa0a3', roughness: 0.45, metalness: 0.6 });
  for (const sx of [-1, 1]) {
    const post = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.08, cy, 12), postMat);
    post.position.set(sx * (PW / 2 - 0.55), cy / 2, -0.05); post.castShadow = true;
    sign.add(post);
  }
  sign.add(housing, face);
  sign.position.y = -0.36;
  sign.userData = { x: 0, z: 0, yaw: 0, tx: 0, tz: 0, tyaw: 0, H: cy + PH / 2 + 0.13, W: PW + 0.26 };
  scene.add(sign);
}

const SIGN_OFF = 2.3;   // 標誌離路段板邊緣多遠
function signTarget() {
  const u = sign.userData, half = SIGN_W / 2 - 0.4;
  if (labelMode === 'port') { u.tx = BOARD.x0 - SIGN_OFF; u.tz = clamp(Z(S.d), GZ0 + half, GZ1 - half); u.tyaw = -Math.PI / 2; }
  else { u.tx = clamp(X(S.h), GX0 + half, GX1 - half); u.tz = BOARD.z1 + SIGN_OFF; u.tyaw = 0; }
  if (!anims.has(signAnim)) anims.add(signAnim);
}
let lastSignT = 0;
function signAnim(now) {
  const u = sign.userData;
  const dt = lastSignT ? Math.min(0.05, (now - lastSignT) / 1000) : 0.016;
  lastSignT = now;
  const k = REDUCE ? 1 : 1 - Math.exp(-dt * 11);
  u.x += (u.tx - u.x) * k; u.z += (u.tz - u.z) * k; u.yaw += (u.tyaw - u.yaw) * k;
  sign.position.x = u.x; sign.position.z = u.z; sign.rotation.y = u.yaw;
  dirty = true;
  const done = Math.abs(u.tx - u.x) < 0.002 && Math.abs(u.tz - u.z) < 0.002 && Math.abs(u.tyaw - u.yaw) < 0.001;
  if (done) { lastSignT = 0; return false; }
  return true;
}

function ledText() {
  const c = route(), d = DAYS[S.d];
  return [`${d.label} ${S.h}時出發`, `到${destOf(c)} 預估${R(c.tt[S.d][S.h])}分`];
}

// ── 換路線、選格子 ──
function setRoute(code, first = false) {
  S.route = code;
  const c = route();
  document.querySelectorAll('.roads button').forEach((b) => b.setAttribute('aria-checked', String(b.dataset.code === code)));
  const step = stepOf(c);
  $('#legend .step').textContent = `每一層 ${step} 分鐘`;
  if (renderer && scene) {
    for (let cell = 0; cell < NC; cell++) {
      const d = Math.floor(cell / NH), h = cell % NH;
      const tt = c.tt[d][h];
      to[cell] = (Math.max(0, tt - c.ff) / step) * LH;
      from[cell] = first ? 0 : cur[cell];
      cellColor[cell].set(LEVELS[levelOf(tt / c.ff)].color);
    }
    for (let cell = 0; cell < NC; cell++) paintCell(cell);
    grow();
  }
  if ($('#table-view').hidden === false) buildTable();
  select(S.d, S.h, first);
}

function easeOutBack(t) { const s = 1.25; t -= 1; return t * t * ((s + 1) * t + s) + 1; }
function grow() {
  const t0 = performance.now();
  anims.add((now) => {
    let running = false;
    for (let cell = 0; cell < NC; cell++) {
      const d = Math.floor(cell / NH), h = cell % NH;
      const t = REDUCE ? 1 : clamp((now - t0 - h * 16 - d * 5) / 560, 0, 1);
      if (t < 1) running = true;
      cur[cell] = from[cell] + (to[cell] - from[cell]) * easeOutBack(t);
    }
    packLayers();
    placeFlags();
    placeSelection();
    dirty = true;
    return running;
  });
}

function select(d, h, quiet = false) {
  const prev = S.d * NH + S.h;
  S.d = clamp(d, 0, ND - 1); S.h = clamp(h, 0, 23);
  const now = S.d * NH + S.h;
  if (renderer && scene) {
    if (prev !== now) { paintCell(prev); }
    paintCell(now);
    placeSelection();
    signTarget();
    const [l1, l2] = ledText();
    led.set(l1, l2, !quiet);
  }
  renderPanel();
  const u = new URL(location.href);
  u.searchParams.set('r', S.route); u.searchParams.set('d', DAYS[S.d].date); u.searchParams.set('h', String(S.h));
  history.replaceState(null, '', u);
  if (!$('#table-view').hidden) markTable();
}

// ── 面板 ──
function renderPanel() {
  const c = route(), d = DAYS[S.d], h = S.h;
  const tt = c.tt[S.d][h], lo = c.lo[S.d][h], hi = c.hi[S.d][h], t24 = c.t24[S.d][h];
  const rc = c.reco[S.d];
  const extra = R(tt) - R(c.ff);
  $('#detail .when').innerHTML = `<b>${d.label}</b>${mdLong(d.date)}（${d.weekday}）${h} 時出發`;
  $('#detail .main').innerHTML = `${dur(tt)}<small>${c.name}，預估 ${R(tt)} 分鐘。` +
    (extra >= 1 ? `不塞的話 ${dur(c.ff)}，這時出發多開 ${dur(extra)}。` : `和不塞時（${dur(c.ff)}）差不多。`) + '</small>';
  $('#detail .range').textContent = `八成機會在 ${dur(lo)} 到 ${dur(hi)} 之間。`;
  document.querySelectorAll('.hstep button').forEach((b) => { b.disabled = (b.dataset.dh === '-1' && h === 0) || (b.dataset.dh === '1' && h === 23); });
  daysEl.querySelectorAll('button').forEach((b, i) => b.setAttribute('aria-checked', String(i === S.d)));

  const d24 = c.date24[S.d];
  $('#detail .cmp').innerHTML = t24 == null || !d24
    ? '2024 年同一天這個時刻沒有完整的紀錄。'
    : `2024 年的${d.label}（${md(d24)}）同一時刻出發，實際開了 <b>${dur(t24)}</b>。`;

  const edge = $('#detail .edge');
  if (c.edge[S.d][h]) {
    edge.hidden = false;
    edge.textContent = `這個時刻緊鄰預測會塞的時段，車潮可能提早或晚一點到。過去這種時刻，有 ${pct(FC.accuracy.edge_rate)} 實際已經塞了（其他預測不塞的時刻只有 ${pct(FC.accuracy.calm_rate)}）。`;
  } else edge.hidden = true;

  $('#detail figcaption').textContent = `${d.label}這一天，幾點出發要開多久`;
  drawChart();

  const near = rc.near_best && rc.near_best !== '—' && rc.near_best !== `${rc.best}時` ? `；${rc.near_best}出發都差不多` : '';
  let reco;
  const save = R(rc.worst_tt) - R(rc.best_tt);   // 用四捨五入後的分鐘相減，和句子裡的兩個數字對得起來
  if (save < 5) reco = `這一天白天各個時刻差不多（最快和最慢只差 ${dur(Math.max(save, 0))}），什麼時候出發都可以。`;
  else reco = `這一天白天最快是 <b>${rc.best} 時出發</b>，約 ${dur(rc.best_tt)}${near}。最塞是 ${rc.worst} 時出發，約 ${dur(rc.worst_tt)}，比最快多開 ${dur(save)}。`;
  if (R(rc.night_best_tt) <= R(rc.best_tt) - 5) reco += `願意半夜出發的話，${rc.night_best} 時出發約 ${dur(rc.night_best_tt)}。`;
  $('#detail .reco').innerHTML = reco;
  const parts = [];
  parts.push(rc.congested === '—' ? '這一天預測都不會塞到不塞時的 1.3 倍。' : `預測會塞（不塞時的 1.3 倍以上）：${rc.congested}出發。`);
  if (rc.edge && rc.edge !== '—') parts.push(`前後一小時要留意：${rc.edge}。`);
  $('#detail .bands').textContent = parts.join('');
}

function niceStep(span) {
  const steps = [5, 10, 15, 20, 30, 60, 90, 120];
  return steps.find((s) => span / s <= 4) ?? 120;
}

const SVGNS = 'http://www.w3.org/2000/svg';
function el(tag, attrs = {}, parent) {
  const e = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (parent) parent.append(e);
  return e;
}

function drawChart() {
  const svg = $('#detail .chart');
  const c = route(), di = S.d;
  const W = svg.clientWidth || 320, H = svg.clientHeight || 184;
  const m = { l: 34, r: 12, t: 12, b: 24 };
  const tt = c.tt[di], lo = c.lo[di], hi = c.hi[di], t24 = c.t24[di];
  const vals = [...lo, ...hi, ...t24.filter((v) => v != null), c.ff];
  const vmin = Math.min(...vals), vmax = Math.max(...vals);
  const st = niceStep(vmax - vmin);
  const y0 = Math.floor(vmin / st) * st, y1 = Math.ceil(vmax / st) * st;
  const x = (h) => m.l + (h / 23) * (W - m.l - m.r);
  const y = (v) => m.t + (1 - (v - y0) / (y1 - y0)) * (H - m.t - m.b);
  svg.replaceChildren();
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  const rc = c.reco[di];
  svg.setAttribute('aria-label', `${DAYS[di].label}每個時刻出發的預估行車時間：最快 ${rc.best} 時約 ${R(rc.best_tt)} 分鐘，最塞 ${rc.worst} 時約 ${R(rc.worst_tt)} 分鐘。`);
  for (let v = y0; v <= y1 + 1e-6; v += st) {
    el('line', { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), stroke: '#d6d9d3', 'stroke-width': 1 }, svg);
    const t = el('text', { x: m.l - 6, y: y(v) + 3.5, 'text-anchor': 'end' }, svg); t.textContent = v;
  }
  const yl = el('text', { x: m.l - 6, y: m.t - 2, 'text-anchor': 'end' }, svg); yl.textContent = '分鐘';
  yl.setAttribute('y', 6);
  for (let h = 0; h < 24; h += 3) { const t = el('text', { x: x(h), y: H - 6, 'text-anchor': 'middle' }, svg); t.textContent = h; }
  const xl = el('text', { x: W - m.r, y: H - 6, 'text-anchor': 'end' }, svg); xl.textContent = '時';
  // 八成範圍
  let band = '';
  for (let h = 0; h < 24; h++) band += `${h ? 'L' : 'M'}${x(h)},${y(hi[h])}`;
  for (let h = 23; h >= 0; h--) band += `L${x(h)},${y(lo[h])}`;
  el('path', { d: band + 'Z', fill: '#c3c8c6', opacity: 0.75 }, svg);
  // 不塞時
  el('line', { x1: m.l, x2: W - m.r, y1: y(c.ff), y2: y(c.ff), stroke: '#0d6a4d', 'stroke-width': 1, opacity: 0.55 }, svg);
  const ffl = el('text', { x: W - m.r, y: y(c.ff) + 13, 'text-anchor': 'end', fill: '#0d6a4d' }, svg); ffl.textContent = `不塞 ${R(c.ff)}`;
  ffl.setAttribute('style', 'fill:#0d6a4d');
  // 2024 實際
  let p24 = '', pen = false;
  for (let h = 0; h < 24; h++) {
    if (t24[h] == null) { pen = false; continue; }
    p24 += `${pen ? 'L' : 'M'}${x(h)},${y(t24[h])}`; pen = true;
  }
  if (p24) el('path', { d: p24, fill: 'none', stroke: '#545a60', 'stroke-width': 1.4, 'stroke-dasharray': '3 3', 'stroke-linejoin': 'round' }, svg);
  // 2027 預測
  let pl = '';
  for (let h = 0; h < 24; h++) pl += `${h ? 'L' : 'M'}${x(h)},${y(tt[h])}`;
  el('path', { d: pl, fill: 'none', stroke: '#22252a', 'stroke-width': 2, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }, svg);
  // 選到的時刻
  el('line', { x1: x(S.h), x2: x(S.h), y1: m.t, y2: H - m.b, stroke: '#22252a', 'stroke-width': 1, opacity: 0.28 }, svg);
  // 白天最快
  el('circle', { cx: x(rc.best), cy: y(tt[rc.best]), r: 4.5, fill: '#0d6a4d', stroke: '#eceeea', 'stroke-width': 2 }, svg);
  el('circle', { cx: x(S.h), cy: y(tt[S.h]), r: 5, fill: '#22252a', stroke: '#eceeea', 'stroke-width': 2 }, svg);
  // 滑過去看數字、點一下選時刻
  const guide = el('line', { y1: m.t, y2: H - m.b, stroke: '#22252a', 'stroke-width': 1, 'stroke-dasharray': '2 3', opacity: 0 }, svg);
  const hit = el('rect', { x: m.l - 6, y: 0, width: W - m.l - m.r + 12, height: H, fill: 'transparent', class: 'hit' }, svg);
  const tip = $('#detail .ctip');
  const hourAt = (ev) => {
    const r = svg.getBoundingClientRect();
    const px = ((ev.clientX - r.left) / r.width) * W;
    return clamp(R(((px - m.l) / (W - m.l - m.r)) * 23), 0, 23);
  };
  hit.addEventListener('pointermove', (ev) => {
    const h = hourAt(ev);
    guide.setAttribute('x1', x(h)); guide.setAttribute('x2', x(h)); guide.setAttribute('opacity', 0.5);
    tip.hidden = false;
    tip.style.left = `${(x(h) / W) * 100}%`;
    tip.textContent = `${h} 時出發 ${dur(tt[h])}（八成在 ${R(lo[h])}–${R(hi[h])} 分）` + (t24[h] != null ? `，2024 年 ${R(t24[h])} 分` : '');
  });
  hit.addEventListener('pointerleave', () => { guide.setAttribute('opacity', 0); tip.hidden = true; });
  hit.addEventListener('click', (ev) => { tip.hidden = true; select(S.d, hourAt(ev)); });
}

// ── 表格檢視 ──
function buildTable() {
  const c = route();
  $('#table-view h2').textContent = `${c.name}：每個時刻出發，預估要開幾分鐘`;
  const tb = $('#table-view table');
  let html = '<thead><tr><th scope="col">日期＼出發</th>';
  for (let h = 0; h < 24; h++) html += `<th scope="col">${h} 時</th>`;
  html += '</tr></thead><tbody>';
  DAYS.forEach((d, i) => {
    html += `<tr><th scope="row">${d.label}<span>${md(d.date)}（${d.weekday}）</span></th>`;
    for (let h = 0; h < 24; h++) {
      const v = c.tt[i][h], lv = levelOf(v / c.ff);
      const cls = [lv >= 3 ? 'dark' : '', c.reco[i].best === h ? 'best' : ''].filter(Boolean).join(' ');
      html += `<td data-d="${i}" data-h="${h}" class="${cls}" style="background:${LEVELS[lv].color}">${R(v)}</td>`;
    }
    html += '</tr>';
  });
  html += '</tbody>';
  tb.innerHTML = html;
  let note = $('#table-view .tv-note');
  if (!note) { note = document.createElement('div'); note.className = 'tv-note'; $('#table-view .tv-scroll').append(note); }
  note.innerHTML = `<div class="tv-key">${LEVELS.map((l) => `<span><i style="background:${l.color}"></i>${l.label}</span>`).join('')}<span><i style="box-shadow:inset 0 0 0 2px #0d6a4d"></i>白天最快</span></div>` +
    `<p>不塞時約 ${R(c.ff)} 分鐘。顏色是行車時間為不塞時的幾倍。點任何一格，回到立體畫面看那個時刻。</p>`;
  markTable();
}
function markTable() {
  document.querySelectorAll('#table-view td.sel').forEach((td) => td.classList.remove('sel'));
  const td = $(`#table-view td[data-d="${S.d}"][data-h="${S.h}"]`);
  if (td) td.classList.add('sel');
}
$('#table-view table').addEventListener('click', (e) => {
  const td = e.target.closest('td');
  if (!td) return;
  select(Number(td.dataset.d), Number(td.dataset.h));
  if (renderer) toggleOverlay('table-view', false);
});

// ── 準不準？ ──
function buildAbout() {
  const A = FC.accuracy, E = FC.etl;
  const yi = (s) => `${s.slice(0, 4)} 年 ${Number(s.slice(4, 6))} 月 ${Number(s.slice(6, 8))} 日`;
  $('#about .about-body').innerHTML = `<div>
    <h3>資料從哪裡來</h3>
    <p>高速公路局公開的 ETC 門架紀錄，從 ${yi(E.first_day)} 到 ${yi(E.last_day)}，共 ${E.days_files.toLocaleString()} 天、約 ${R(E.trips_total / 1e8)} 億趟車程。每一趟都知道幾點經過哪個門架，所以算得出「某個時刻出發，整段路要開多久」。</p>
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
      <li>真的很塞的日子，預測的「當天最塞」通常偏低，平均比實際少 ${Math.abs(A.peak_bias).toFixed(1)} 分鐘。看到很高的方塊，實際可能更高。</li>
      <li>颱風、大雨、事故、臨時封路都猜不到。</li>
      <li>旁邊標「前後一小時要留意」的時刻，緊鄰預測會塞的時段；過去這種時刻有 ${pct(A.edge_rate)} 實際已經塞了。</li>
    </ul>
  </div>`;
}

function toggleOverlay(id, open) {
  const box = $('#' + id);
  const btn = id === 'table-view' ? $('#btn-table') : $('#btn-about');
  if (open == null) open = box.hidden;
  if (open) {
    for (const other of ['table-view', 'about']) if (other !== id) toggleOverlay(other, false);
    if (id === 'table-view') buildTable(); else buildAbout();
  }
  box.hidden = !open;
  btn.setAttribute('aria-pressed', String(open));
  if (open) $('.close', box).focus();
  else if (document.activeElement && box.contains(document.activeElement)) btn.focus();
}
$('#btn-table').addEventListener('click', () => toggleOverlay('table-view'));
$('#btn-about').addEventListener('click', () => toggleOverlay('about'));
$('#table-view .close').addEventListener('click', () => toggleOverlay('table-view', false));
$('#about .close').addEventListener('click', () => toggleOverlay('about', false));
$('#btn-reset').addEventListener('click', () => fitCamera(true));
addEventListener('keydown', (e) => {
  if (e.key === 'Escape') { toggleOverlay('table-view', false); toggleOverlay('about', false); return; }
  // 焦點不在按鈕或面板裡時，方向鍵直接換格（上下換一天、左右換一小時）
  const a = document.activeElement;
  if (a && a !== document.body && a !== canvas) return;
  if (!$('#table-view').hidden || !$('#about').hidden) return;
  const mv = { ArrowLeft: [0, -1], ArrowRight: [0, 1], ArrowUp: [-1, 0], ArrowDown: [1, 0] }[e.key];
  if (!mv) return;
  e.preventDefault();
  select(S.d + mv[0], S.h + mv[1]);
});

// ── 指標：滑過顯示、點一下選格子 ──
const ray = new THREE.Raycaster();
const ndc = new THREE.Vector2();
function cellAt(ev) {
  const r = canvas.getBoundingClientRect();
  ndc.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
  ray.setFromCamera(ndc, camera);
  const hits = ray.intersectObjects([layers, bases], false);
  if (!hits.length) return -1;
  const hh = hits[0];
  return hh.object === layers ? instCell[hh.instanceId] : hh.instanceId;
}
function setHover(c, ev) {
  const tip = $('#tip');
  if (c !== S.hover) {
    const old = S.hover; S.hover = c;
    if (old >= 0) paintCell(old);
    if (c >= 0) paintCell(c);
    canvas.classList.toggle('pointing', c >= 0);
  }
  if (c < 0 || !ev) { tip.hidden = true; return; }
  const d = Math.floor(c / NH), h = c % NH, rt = route();
  tip.innerHTML = `<b>${DAYS[d].label} ${h} 時出發</b>${dur(rt.tt[d][h])}`;
  tip.hidden = false;
  const tw = tip.offsetWidth, th = tip.offsetHeight;
  const x = clamp(ev.clientX + 14, 8, innerWidth - tw - 8), y = clamp(ev.clientY - th - 12, 8, innerHeight - th - 8);
  tip.style.transform = `translate(${x}px, ${y}px)`;
}
function bindPointer() {
  let down = null, pending = null;
  canvas.addEventListener('pointerdown', (ev) => { down = { x: ev.clientX, y: ev.clientY, t: performance.now() }; });
  canvas.addEventListener('pointermove', (ev) => {
    if (ev.pointerType === 'touch') return;
    if (ev.buttons) { setHover(-1); return; }
    if (pending) return;
    pending = requestAnimationFrame(() => { pending = null; setHover(cellAt(ev), ev); });
  });
  canvas.addEventListener('pointerleave', () => setHover(-1));
  canvas.addEventListener('pointerup', (ev) => {
    if (!down) return;
    const moved = Math.hypot(ev.clientX - down.x, ev.clientY - down.y);
    if (moved < 6 && performance.now() - down.t < 600) {
      const c = cellAt(ev);
      if (c >= 0) select(Math.floor(c / NH), c % NH);
    }
    down = null;
  });
  controls.addEventListener('change', () => { dirty = true; });
}

// ── 鏡頭：讓整段路剛好放進沒被面板蓋住的地方 ──
function safeRect() {
  const W = innerWidth, H = innerHeight, mobile = W <= 900;
  const box = (sel, pad = 8) => {
    const e = $(sel); if (!e || e.hidden) return null;
    const r = e.getBoundingClientRect(); if (!r.width) return null;
    return { l: r.left - pad, t: r.top - pad, r: r.right + pad, b: r.bottom + pad };
  };
  const hdr = $('#routes').getBoundingClientRect();
  const r = { W, H, left: 10, right: W - 10, top: 10, bottom: H - 10, obstacles: [] };
  if (mobile) {
    r.top = hdr.bottom + 6;
    r.bottom = $('#legend').getBoundingClientRect().top - 6;
    r.obstacles.push(box('#btn-reset'));
    r.cy = (r.top + r.bottom) / 2;
  } else {
    r.left = 18; r.right = $('#detail').getBoundingClientRect().left - 18;
    r.obstacles.push(box('#routes .roads', 10), box('#routes h1', 6), box('#routes .sub', 6), box('#tools'), box('#legend'));
    r.cy = (hdr.bottom * 0.6 + r.bottom) / 2;
  }
  r.obstacles = r.obstacles.filter(Boolean);
  r.cx = (r.left + r.right) / 2;
  return r;
}

function keyPoints(mode) {
  const pts = [];
  const edge = (a, b, n) => { for (let i = 0; i <= n; i++) pts.push(new THREE.Vector3().lerpVectors(a, b, i / n)); };
  const V = (x, y, z) => new THREE.Vector3(x, y, z);
  // 路段板的四邊（取樣，避免邊穿過標題或圖例）
  edge(V(BOARD.x0, 0, BOARD.z0), V(BOARD.x1, 0, BOARD.z0), 10);
  edge(V(BOARD.x1, 0, BOARD.z0), V(BOARD.x1, 0, BOARD.z1), 8);
  edge(V(BOARD.x1, 0, BOARD.z1), V(BOARD.x0, 0, BOARD.z1), 10);
  edge(V(BOARD.x0, 0, BOARD.z1), V(BOARD.x0, 0, BOARD.z0), 8);
  // 最高的方塊大概會到的高度（後排）
  const maxH = BASE_H + 10 * LH * 0.75;
  edge(V(GX0, maxH, GZ0), V(GX1, maxH, GZ0), 6);
  edge(V(GX0, maxH, GZ0), V(GX0, maxH, GZ1), 6);
  const u = sign.userData, half = SIGN_W / 2 - 0.4, top = u.H - 0.36;
  if (mode === 'port') {
    for (const z of [GZ0 + half - u.W / 2, GZ1 - half + u.W / 2]) for (const y of [top, -0.36]) pts.push(V(BOARD.x0 - SIGN_OFF, y, z));
  } else {
    for (const x of [GX0 + half - u.W / 2, GX1 - half + u.W / 2]) for (const y of [top, -0.36]) pts.push(V(x, y, BOARD.z1 + SIGN_OFF));
  }
  return pts;
}

const VIEWS = { land: { az: -0.3, polar: 0.84 }, port: { az: -1.5, polar: 0.7 } };
function solveView(mode, rect, cx = rect.cx, cy = rect.cy) {
  const { az, polar } = VIEWS[mode];
  const pts = keyPoints(mode);
  const target = new THREE.Box3().setFromPoints(pts).getCenter(new THREE.Vector3());
  target.y = 0.4;
  camera.aspect = rect.W / rect.H;
  camera.setViewOffset(rect.W, rect.H, rect.W / 2 - cx, rect.H / 2 - cy, rect.W, rect.H);
  const dir = new THREE.Vector3(Math.sin(polar) * Math.sin(az), Math.cos(polar), Math.sin(polar) * Math.cos(az));
  const v = new THREE.Vector3();
  const fits = (dist) => {
    camera.position.copy(target).addScaledVector(dir, dist);
    camera.lookAt(target);
    camera.updateMatrixWorld(); camera.updateProjectionMatrix();
    for (const p of pts) {
      v.copy(p).project(camera);
      if (v.z > 1) return false;
      const sx = ((v.x + 1) / 2) * rect.W, sy = ((1 - v.y) / 2) * rect.H;
      if (sx < rect.left || sx > rect.right || sy < rect.top || sy > rect.bottom) return false;
      for (const o of rect.obstacles) if (sx > o.l && sx < o.r && sy > o.t && sy < o.b) return false;
    }
    return true;
  };
  let lo = 5, hi = 500;
  for (let i = 0; i < 34; i++) { const mid = (lo + hi) / 2; if (fits(mid)) hi = mid; else lo = mid; }
  return { mode, dist: hi * 1.01, target, dir, cx, cy };
}

function fitCamera(animate = false) {
  const startPos = camera.position.clone(), startTarget = controls.target.clone();
  const rect = safeRect();
  // 畫面中心在可用區域裡小範圍挪動，找能放最大的位置（避開標題、圖例）
  const best = (mode) => {
    const all = [];
    const aw = rect.right - rect.left, ah = rect.bottom - rect.top;
    for (const fx of [-0.12, -0.06, 0, 0.06, 0.12]) for (const fy of [-0.12, -0.06, 0, 0.06, 0.12]) {
      const r = solveView(mode, rect, rect.cx + fx * aw, rect.cy + fy * ah);
      r.off = Math.hypot(fx, fy);
      all.push(r);
    }
    // 幾乎一樣大時，取最靠中間的，免得整段路貼在一邊
    const min = Math.min(...all.map((r) => r.dist));
    return all.filter((r) => r.dist <= min * 1.015).sort((a, b) => a.off - b.off)[0];
  };
  const L = best('land'), P = best('port');
  // 直放的窄畫面改從側邊看（一天一欄），只有明顯比較大時才換，路面字在正面比較好讀
  const pick = P.dist < L.dist * 0.88 ? P : L;
  viewMode = pick.mode;
  solveView(pick.mode, rect, pick.cx, pick.cy);     // 把 view offset 設回選中的那個
  const { dist, target, dir } = pick;
  scene.fog.near = dist * 1.5; scene.fog.far = dist * 3.4;
  const endPos = target.clone().addScaledVector(dir, dist);
  controls.minDistance = dist * 0.32;
  controls.maxDistance = dist * 1.6;
  fitInfo = { target, dist, mode: pick.mode };
  if (animate && !REDUCE) {
    camera.position.copy(startPos);
    const s0 = performance.now();
    anims.add((now) => {
      const t = clamp((now - s0) / 650, 0, 1), e = 1 - Math.pow(1 - t, 3);
      camera.position.lerpVectors(startPos, endPos, e);
      controls.target.lerpVectors(startTarget, target, e);
      controls.update();
      dirty = true;
      return t < 1;
    });
  } else {
    camera.position.copy(endPos);
    controls.target.copy(target);
    controls.update();
  }
  dirty = true;
}


function onResize() {
  const rb = $('#btn-reset');
  if (innerWidth <= 900) rb.style.top = `${$('#routes').getBoundingClientRect().bottom + 6}px`;
  else rb.style.top = '';
  if (!renderer) return;
  const W = innerWidth, H = innerHeight;
  renderer.setSize(W, H, false);
  fitCamera(false);
  if (S.route) drawChart();
}

function checkOrientation() {
  const az = controls.getAzimuthalAngle();
  const want = labelMode === 'land' ? (az < -0.86 ? 'port' : 'land') : (az > -0.7 ? 'land' : 'port');
  if (want !== labelMode) { applyLabelMode(want); signTarget(); }
}

function frame(now) {
  requestAnimationFrame(frame);
  let active = controls.update();
  for (const a of [...anims]) { if (!a(now)) anims.delete(a); active = true; }
  checkOrientation();
  if (active || dirty) {
    renderer.render(scene, camera);
    dirty = false;
  }
  if (!window.__ready && anims.size === 0 && !active) window.__ready = true;   // 截圖工具等這個
}

// ── 開始 ──
if (renderer) {
  initScene();
} else {
  $('#nogl').hidden = false;
  $('#legend').hidden = true;
  $('#hint').hidden = true;
  $('#btn-reset').hidden = true;
  setRoute(S.route, true);
  toggleOverlay('table-view', true);
}
window.__fc = { S, select, setRoute, fitCamera, anims, get controls() { return controls; }, get camera() { return camera; }, get fit() { return fitInfo; }, get renderer() { return renderer; }, get scene() { return scene; } };
