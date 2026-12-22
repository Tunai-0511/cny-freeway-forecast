// 任意起訖、任意日子要開多久：把過去同一種日子每一天的實際車速各開一遍，取中間那趟。
// 和 anytrip/engine.py 同一套算法（test/parity.mjs 會對照）；全部在瀏覽器裡算。
import NET from './data/net.js';

export { NET };
export const HOURS = [...Array(24).keys()];
export const CAL = Object.fromEntries(NET.cal.map(([date, wd, off, hol, rs, re, cny, note, pack]) => [date, { date, wd, off: !!off, hol, rs, re, cny, note, pack }]));
export const DATES = NET.cal.map((c) => c[0]);
const LINKS = NET.links.map(([road, dir, a, b], i) => ({ i, road, dir, a, b }));
const BINS = NET.bins, NL = LINKS.length;

// ---------- 路線：同一條國道直達，或在系統交流道換一次、兩次 ----------
export const icKm = (road, name) => { const x = NET.roads[road].ic.find((q) => q[0] === name); if (!x) throw new Error(`沒有這個交流道：${road} ${name}`); return x[1]; };
export function xyAt(road, km) {
  const P = NET.roads[road].pts;
  if (km <= P[0][0]) return [P[0][1], P[0][2]];
  let lo = 0, hi = P.length - 1;
  if (km >= P[hi][0]) return [P[hi][1], P[hi][2]];
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (P[m][0] <= km) lo = m; else hi = m; }
  const u = (km - P[lo][0]) / (P[hi][0] - P[lo][0] || 1);
  return [P[lo][1] + (P[hi][1] - P[lo][1]) * u, P[lo][2] + (P[hi][2] - P[lo][2]) * u];
}
const X = [   // 換國道的地方；via＝中間走的那條國道（沒有門架資料，用時速 80 估）
  ['N1', '汐止&汐止系統', 'N3', '汐止系統', ''], ['N1', '機場系統', 'N3', '鶯歌系統', '國2'], ['N1', '新竹系統', 'N3', '新竹系統', ''],
  ['N1', '臺中系統', 'N3', '中港系統', '國4'], ['N1', '彰化系統', 'N3', '彰化系統', ''], ['N1', '臺南系統', 'N3', '新化系統', '國8'],
  ['N1', '鼎金系統', 'N3', '燕巢系統', '國10'], ['N3', '南港系統', 'N5', '南港系統', ''],
].flatMap(([r1, a, r2, b, via]) => {
  const p = xyAt(r1, icKm(r1, a)), q = xyAt(r2, icKm(r2, b)), km = via ? Math.hypot(p[0] - q[0], p[1] - q[1]) * 1.15 : 1;
  const e = { min: via ? (km / 80) * 60 : 2, km, via };
  return [{ ...e, r1, a: icKm(r1, a), r2, b: icKm(r2, b) }, { ...e, r1: r2, a: icKm(r2, b), r2: r1, b: icKm(r1, a) }];
});

const byRoad = {};
for (const l of LINKS) (byRoad[l.road + l.dir] ||= []).push(l);
export function pieces(road, a, b) {
  const dir = b > a ? 'S' : 'N', s = dir === 'S' ? 1 : -1, L = byRoad[road + dir], out = [];
  L.forEach((l, j) => {
    const lo = j ? l.a * s : -1e9, hi = j < L.length - 1 ? l.b * s : 1e9;
    const f = Math.max(lo, a * s), t = Math.min(hi, b * s);
    if (t > f) out.push({ i: l.i, km: t - f, road, k0: f * s, k1: t * s });
  });
  return out;
}

const RN = { N1: '國 1', N3: '國 3', N5: '國 5' };
/** from、to：{ N1:'交流道', N3:…, N5:… }。回傳候選路線，最多三條，照里程先排。 */
export function routes(from, to) {
  const found = [];
  const walk = (road, km, legs, used) => {
    if (to[road]) { const k = icKm(road, to[road]); if (Math.abs(k - km) > .5) found.push([...legs, { road, a: km, b: k }]); }
    if (used.length >= 3) return;
    for (const x of X) if (x.r1 === road && !used.includes(x.r2)) {
      if (Math.abs(x.a - km) < .3 && legs.length) continue;
      walk(x.r2, x.b, [...legs, ...(Math.abs(x.a - km) > .3 ? [{ road, a: km, b: x.a }] : []), { hop: x }], [...used, x.r2]);
    }
  };
  for (const r in from) walk(r, icKm(r, from[r]), [], [r]);
  const all = found.map((legs) => {
    const path = legs.flatMap((l) => (l.hop ? [{ i: -1, min: l.hop.min, km: l.hop.km, hop: l.hop }] : pieces(l.road, l.a, l.b)));
    const km = path.reduce((s, p) => s + p.km, 0), rk = {};
    for (const p of path) if (p.road) rk[p.road] = (rk[p.road] || 0) + p.km;
    const names = [...new Set(legs.filter((l) => l.road).map((l) => l.road))].filter((r) => rk[r] > 4 || Object.keys(rk).length === 1);
    return { legs, path, km, main: Object.entries(rk).sort((a, b) => b[1] - a[1])[0]?.[0], name: names.map((r) => RN[r]).join('、') };
  }).filter((r) => r.main).sort((a, b) => a.km - b.km);
  const best = all[0]?.km || 0, seen = new Set(), out = [];
  for (const r of all) {
    if (r.km > best * 1.3 + 8 || seen.has(r.name)) continue;
    seen.add(r.name); out.push(r);
    if (out.length === 3) break;
  }
  return out;
}

// ---------- 車速包 ----------
const packs = new Map();
export function loadPack(id, get = async (k) => (await fetch(new URL(`./data/packs/${k}.bin`, import.meta.url))).arrayBuffer()) {
  // 大小不對（錯誤頁、只載到一半）就不能算：再抓一次，還是不對就當作沒載到
  const read = async () => { const d = new Uint8Array(await get(id)); if (d.length !== NET.packs[id].length * NL * BINS) throw new Error(`bad pack ${id}`); return d; };
  if (!packs.has(id)) packs.set(id, read().catch(read).then((d) => {
    for (let r = 0; r < d.length; r += BINS) for (let b = 1; b < BINS; b++) d[r + b] = (d[r + b] + d[r + b - 1]) & 255;   // 存的是差值
    return { d, days: d.length / (NL * BINS), dates: NET.packs[id] };
  }).catch((e) => { packs.delete(id); throw e; }));
  return packs.get(id);
}
/** 第 k 天、第 i 段、當天第 t 分鐘的車速 */
export const speedAt = (P, k, i, t) => P.d[(k * NL + i) * BINS + Math.min(BINS - 1, Math.max(0, (t / 30) | 0))];

/** 在第 k 天 start 分鐘出發；回傳總分鐘（缺資料 NaN）。marks：每一段開完的時刻 */
export function drive(P, k, path, start, marks) {
  let t = start, bad = false;
  for (const p of path) {
    if (p.i < 0) { t += p.min; marks?.push(t); continue; }
    let left = p.km;
    const base = (k * NL + p.i) * BINS;
    for (let g = 0; g < 12 && left > 1e-6; g++) {
      const b = Math.min(BINS - 1, (t / 30) | 0);
      let v = P.d[base + b];
      if (!v) { bad = true; v = 3; }
      v = Math.max(v, 3);
      const go = b === BINS - 1 ? left : Math.min(left, (v * ((b + 1) * 30 - t)) / 60);
      t += (go / v) * 60 + (go < left ? 1e-6 : 0);
      left -= go;
    }
    marks?.push(t);
  }
  return bad ? NaN : t - start;
}
const median = (a) => { const s = a.filter((x) => x === x).sort((x, y) => x - y), n = s.length; return n ? (n % 2 ? s[n >> 1] : (s[n / 2 - 1] + s[n / 2]) / 2) : NaN; };

/** 一條路一天 24 個出發時刻：[{ h, tt, lo, hi, all, mid }]；mid＝最接近中位數的那一天（播放車程用） */
export function dayTable(P, path) {
  return HOURS.map((h) => {
    const all = Array.from({ length: P.days }, (_, k) => drive(P, k, path, h * 60)), tt = median(all), ok = all.filter((x) => x === x).sort((x, y) => x - y);
    let mid = 0;
    all.forEach((x, k) => { if (Math.abs(x - tt) < Math.abs((all[mid] ?? 1e9) - tt) || all[mid] !== all[mid]) mid = k; });
    return { h, tt, lo: ok[0], hi: ok[ok.length - 1], slow: ok[Math.min(ok.length - 1, Math.floor(ok.length * .8))], all, mid };
  });
}
/** 不塞的時候要多久：這些天凌晨 1～5 點出發裡偏快的那一趟 */
export const freeTime = (table) => { const a = table.filter((x) => x.h >= 1 && x.h <= 5).flatMap((x) => x.all).filter((x) => x === x).sort((x, y) => x - y); return a[Math.floor(a.length * .2)]; };
export const LEVEL = (ratio) => (ratio < 1.3 ? 0 : ratio < 2 ? 1 : 2);

/** 一趟車的細節：每一小段的座標、時刻、塞的程度（畫路線和播放用） */
export function trace(P, k, route, start) {
  const marks = [], pts = [], lv = [], at = [];
  drive(P, k, route.path, start, marks);
  let t0 = start;
  route.path.forEach((p, i) => {
    const t1 = marks[i];
    if (p.i < 0) {
      const q = route.path[i + 1], e = pts[pts.length - 1], f = q ? xyAt(q.road, q.k0) : e;
      if (!e) pts.push(f), at.push(t0);
      else { pts.push(f); at.push(t1); lv.push(0); }
    } else {
      const n = Math.max(1, Math.ceil(p.km / .5)), free = Math.min(105, Math.max(80, speedAt(P, k, p.i, 180))), L = LEVEL(free / (p.km / ((t1 - t0) / 60)));
      for (let j = pts.length ? 1 : 0; j <= n; j++) { const u = j / n; pts.push(xyAt(p.road, p.k0 + (p.k1 - p.k0) * u)); at.push(t0 + (t1 - t0) * u); if (pts.length > 1) lv.push(L); }
    }
    t0 = t1;
  });
  return { pts, lv, at };
}
