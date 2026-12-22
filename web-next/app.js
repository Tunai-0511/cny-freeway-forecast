import { NET, CAL, DATES, routes, loadPack, speedAt, trace, LEVEL, xyAt, icKm } from './trip.js';
import { ALL, byName, lookup, mentions, norm } from './places.js';
import { parseLocal, needFromAI, addDays, dayPlan, choose, gone, clockNow, today } from './talk.js';
import { Scene, skyColor, soft } from './scene.js';
import { apart, NOW, md, wday, icName, hourWord, clockWord, dur, tick, dayWord, dayRest, dayTag, same, usual, roadWord } from './words.js';
import { put, plain, flip } from './type.js';
import ACC from './data/accuracy.js';

const $ = (s) => document.querySelector(s), el = (t, c, h) => { const e = document.createElement(t); if (t === 'button') e.type = 'button'; if (c) e.className = c; if (h != null) e.innerHTML = h; return e; };
const clamp = (x, a, b) => Math.min(b, Math.max(a, x)), still = matchMedia('(prefers-reduced-motion: reduce)').matches, narrow = () => innerWidth <= 800;
const S = { mode: 'q', need: null, routes: null, plans: {}, date: NOW, h: 8, r: null, tl: null, play: null, aim: null };
const cur = () => S.plans[`${S.need.from}|${S.need.to}|${S.date}`];
const cell = (h = S.h) => { const p = cur(), r = S.r ?? p.best[h].r; return { ...p.tables[r][h], r }; };

// ---------- 地圖上的字：不和頁面上的字疊在一起 ----------
const CITY = ['基隆', '台北', '桃園', '新竹', '苗栗', '台中', '彰化', '雲林', '嘉義', '台南', '高雄', '屏東', '宜蘭'].map((n) => { const [r, ic] = Object.entries(byName[n].on)[0]; return [n, xyAt(r, icKm(r, ic))]; });
CITY.push(['花蓮', [172.2, 157]], ['台東', [126.3, 292.3]]);
const EAST = ['宜蘭', '花蓮', '台東', '屏東', '基隆'], L = $('#labels'), tags = {};
const tag = (k, c, t) => { let e = tags[k]; if (!e) { e = tags[k] = el('span', c, c ? '<b></b>' : ''); const x = c ? e.firstChild : e; x.textContent = t; L.append(e); e.w = x.offsetWidth; } return e; };
let TAKEN = [];
function relayout() { shade(); TAKEN = ['.ln', '#due', '#sub', '#hint', '#try', '#pick', '#name', '#again', '#acc', '#now', '#pause', '#key', '#peak', '#hours', '#axis'].flatMap((q) => [...document.querySelectorAll(q)]).map((e) => [e.getBoundingClientRect(), e.matches('button') ? 8 : 0]).filter(([r]) => r.width).map(([r, v]) => [r.left - 12, r.top - 4 + v, r.width + 24, r.height + 8 - 2 * v]); }   // 按鈕上下多出來的按壓範圍不算
const over = (R, X, Y, w, h) => R.some(([a, b, c, d]) => X < a + c && X + w > a && Y < b + d && Y + h > b);
const show = (e, on) => { const v = on ? '' : 'hidden'; if (e.style.visibility !== v) e.style.visibility = v; };
const at = (e, x, y) => { e.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px)`; };
function labels(sc) {
  const P = S.tl?.pts, used = [], ends = P ? [[S.need.from, P[0], P[P.length - 1], ''], [S.need.to, P[P.length - 1], P[0], byName[S.need.to].beyond ? '往' : '']] : [];
  for (const k in tags) if (k.startsWith('e-') && !ends.some(([n, , , to]) => `e-${to}${n}` === k)) { tags[k].remove(); delete tags[k]; }
  for (const [n, p, q, to] of ends) {
    const e = tag(`e-${to}${n}`, 'end', to + n), b = e.firstChild, [x, y] = sc.px(p), west = x < sc.px(q)[0], W = innerWidth, w = e.w;
    // 寫在路線的外側；放不下就寫在點的上面、下面
    const X = clamp(west ? x - w + 6 : x - 6, 8, W - w - 8), C = [west ? [x - w - 18, y - 19] : [x + 18, y - 19], [X, y - 48], [X, y + 12], west ? [x + 18, y - 19] : [x - w - 18, y - 19]], c = C.find(([X, Y]) => X > 6 && X + w < W - 6 && !over(TAKEN, X, Y, w, 38));
    at(e, x, y); show(e, !over(TAKEN, x - 6, y - 6, 12, 12)); show(b, !!c); used.push([x - 8, y - 8, 16, 16]); if (c) { used.push([c[0], c[1], w, 38]); at(b, c[0] - x, c[1] - y); }
  }
  if (S.at) { const [x, y] = sc.px(S.at), up = x + 90 > innerWidth || over(used, x + 20, y - 14, 64, 28), g = $('#pin').classList.contains('go'); at($('#pin'), x, y); $('#pin').classList.toggle('up', up); used.push(!g ? [x - 12, y - 12, 24, 24] : up ? [x - 34, y - 46, 68, 58] : [x - 12, y - 14, 98, 30]); }
  for (const [n, p] of CITY) {
    const e = tag(n, '', n), [x, y] = sc.px(p), X = n === '台北' ? x - (narrow() ? e.w / 2 + 6 : e.w + 2) : EAST.includes(n) ? x + 13 : x - e.w - 13, Y = n === '台北' ? y - (narrow() ? 25 : 32) : y - 10;
    const hit = (P && (S.need.from === n || S.need.to === n)) || X < 4 || X + e.w > innerWidth - 4 || Y < 4 || Y > innerHeight - 24 || over(used, X - 4, Y, e.w + 8, 20) || over(TAKEN, X, Y, e.w, 20);
    show(e, !hit); if (!hit) used.push([X, Y, e.w, 20]); at(e, X, Y);
  }
}
let scene; try { scene = new Scene($('#map'), labels); } catch { document.body.textContent = '這個瀏覽器不能顯示 3D 地圖，換 Chrome、Edge 或 Safari 新版試試。'; throw new Error('no webgl2'); }
/** 大字寫到哪裡（期限那一行沒有的時候就是句子） */
const foot = () => Math.max($('#say').getBoundingClientRect().bottom, $('#due').getBoundingClientRect().bottom);
/** 照片要壓暗的地方跟著字走：句子的右邊、天色帶的上面；手機是句子底下、小字上面 */
function shade() {
  const box = (q) => $(q).getBoundingClientRect(), small = narrow(), low = box(S.mode === 'a' ? '#sub' : '#try'), pick = !$('#pick').hidden;
  if (small) { const b = foot(), f = innerHeight - (low.height ? low.top : box('#band').top - 30); scene.want = [-2, -1, b - 10, b + 90, f, f + 70, pick ? 1 : 0]; return; }
  const R = Math.max(...[...document.querySelectorAll('.ln')].map((e) => e.getBoundingClientRect().right), box('#due').right, low.right, pick ? box('#pick').left + 620 : 0), f = innerHeight - box('#band').top;
  scene.want = [R - 150, R + 250, -2, -1, f + 6, f + 130, 0];
}
/** 路線（或整個台灣）要擺在字以外的地方 */
function pads() {
  const b = innerHeight - $('#band').getBoundingClientRect().top, s = $('#say').getBoundingClientRect(), a = S.mode === 'a';
  if (narrow()) return a ? { t: Math.min(foot() + 40, innerHeight * .5), b: Math.max(b + 30, innerHeight - $('#sub').getBoundingClientRect().top + 24), l: 66, r: 66 } : { t: s.bottom + 26, b: innerHeight - $('#try').getBoundingClientRect().top + 2, l: 90, r: 50 };
  return a ? { t: 104, b: b + 52, l: clamp(72 + S.wide + 60, innerWidth * .52, innerWidth * .62), r: innerWidth * (S.routes[cell().r].km < 90 ? .04 : .15) } : { t: 62, b: b + 34, l: innerWidth * .5, r: 110 };
}

// ---------- 句子的字級：這一天每個時刻的句子都放得下，拖的時候字才不會忽大忽小 ----------
const ruler = document.createElement('canvas').getContext('2d');
const wide = (t) => ruler.measureText(t).width / 100 - (t.split(' ').length - 1) * .09;   // 和 style.css 的 word-spacing 一致
function fit() {
  const W = innerWidth, H = innerHeight, small = narrow(), col = small ? W - 40 : Math.min(W * .58 - 72, 900); ruler.font = '100px Big';
  let big = small ? Math.min(52, H * .061) : Math.min(H * (H < 800 ? .092 : .1), W * .066), n = 4; if (small) big = Math.min(big, (W - 134) / 4.94);
  if (S.mode === 'a') {
    const p = cur(), t = byName[S.need.to], T = S.r == null ? p.best : p.tables[S.r]; n = t.beyond ? 5 : 4; big = small ? Math.min(46, H * (n > 4 ? .046 : .053)) : Math.min(H * (n > 4 ? .084 : .094), W * .06);
    const all = T.filter((x) => small || (x.h > 4 && x.h < 22)).flatMap((x) => { const a = clockWord(x.h * 60 + x.tt, x.h); return [dayWord(S.date) + hourWord(x.h), `開 ${dur(x.tt)}`, t.beyond ? `${a}下國道` : `${a}到${S.need.to}`]; });
    const most = Math.max(...all.map(wide), wide(`從${S.need.from}${byName[S.need.from].beyond ? '上國道' : '走'}`)); big = Math.min(big, col / most); S.wide = big * (most + 1);
  }
  const root = document.documentElement.style; root.setProperty('--fs', `${big.toFixed(1)}px`); root.setProperty('--col', `${col}px`); root.setProperty('--top', `${small ? 64 : Math.round(clamp(H * .5 - big * .68 * (n + (S.mode === 'a' && S.need.arriveBy >= 0 ? .6 : 0)) - H * (S.mode === 'a' ? .10 : .14), 84, 170))}px`);
}

// ---------- 問：什麼時候，從哪裡，去哪裡 ----------
const F = { when: ['#w-when', '#q-when', '什麼時候'], from: ['#w-from', '#n-from', '哪裡'], to: ['#w-to', '#n-to', '哪裡'] };
for (const k in F) { const [w, i, ph] = F[k]; F[k] = { w: $(w), i: $(i), t: $(`${w} .txt`), ph }; }
const val = (k) => F[k].i.value.trim(), focused = (k) => document.activeElement === F[k].i;
function fill(k, v, opt) { const f = F[k]; f.i.value = v; f.w.classList.toggle('empty', !v); f.w.classList.remove('bad'); return opt === 0 ? (plain(f.t, v || f.ph), 0) : put(f.t, v || f.ph, opt); }
const hint = (t = '') => { $('#hint').textContent = t; };
const place = (v) => lookup(v) || mentions(norm(v))[0]?.p || null;
/** 第一格打的是一整句（提到地方或「從、去」，英文是 from、to）時，後面兩格先收起來 */
function whole() { const v = val('when'), y = S.mode === 'q' && v.length > 2 && (/[從去到回往]|\b(?:from|to)\s+[a-z]/i.test(v) || mentions(norm(v)).length > 0); document.body.classList.toggle('free', y); return y; }
function ready() { $('#go').classList.toggle('ready', S.mode === 'q' && (whole() ? mentions(norm(val('when'))).length > 1 || /\bfrom\s.*\bto\s|\bto\s.*\bfrom\s/i.test(val('when')) : !!(val('from') && val('to')))); }
function edit(k) { const f = F[k]; plain(f.t, f.i.value || f.ph); f.w.classList.toggle('empty', !f.i.value); f.w.classList.remove('bad'); f.dirty = true; hint(); ready(); if (k !== 'when') suggest(k); else if (S.mode === 'q') f.i.value ? closePick() : openPick('when', 'when'); }

/** 改好一格。問的時候補滿就算；看答案的時候馬上重算 */
function commit(k) {
  const v = val(k), p = v && place(v), was = S.need?.[k];
  if (v && !p) { const say = `找不到「${v}」，換附近的城市或交流道試試。`; if (S.mode === 'a') fill(k, was, 0); else F[k].w.classList.add('bad'); hint(say); relayout(); return false; }
  if (S.mode === 'a') { if (!v || p.name === was) { fill(k, was, 0); return true; } hint(); fill(k, p.name, 0); S.need[k] = p.name; run(solve()); return true; }
  if (!p) return false;
  hint(); F[k].dirty = false; if (S.need) { S.need[k] = p.name; if (S.need.from && S.need.to && !F.when.dirty) run(solve()); } return true;
}
const next = () => { const k = ['when', 'from', 'to'].find((x) => !val(x) && !focused(x)); if (k && !(val('from') && val('to'))) F[k].i.focus(); else $('#go').focus(); };
for (const k in F) {
  const { i } = F[k];
  i.onfocus = () => { plain(F[k].t, i.value || F[k].ph); if (k !== 'when') i.select(); if (k !== 'when' || !i.value) openPick(k === 'when' ? 'when' : 'place', k); };
  i.oninput = () => edit(k);
  i.onchange = () => k !== 'when' && commit(k);
  i.onblur = () => { if (S.mode === 'a' && k !== 'when' && !val(k)) fill(k, S.need[k], 0); if (S.pick0 === k) closePick(); };
  i.onkeydown = (e) => {
    if (e.key === 'Escape') { if (S.mode === 'a') fill(k, S.need[k], 0); i.blur(); }
    if (e.key !== 'Enter' || e.isComposing || e.shiftKey) return; e.preventDefault();
    if (S.mode === 'a') return i.blur();
    if (k === 'when' && whole()) return send();
    if (k !== 'when' && i.value && !commit(k)) return; if (S.busy) return;
    if (val('from') && val('to')) send(); else next();
  };
}
function send() {
  if (S.busy) return; const w = val('when');
  if (whole()) return ask(w);
  for (const k of ['from', 'to']) if (val(k) && !place(val(k))) { commit(k); return F[k].i.focus(); }
  if (!val('from') || !val('to')) { hint(!w && !val('from') && !val('to') ? '點空格填，或直接打一整句。' : !val('from') ? '從哪裡出發？' : '想去哪裡？'); return F[!w && !val('from') && !val('to') ? 'when' : !val('from') ? 'from' : 'to'].i.focus(); }
  if (S.need && !F.when.dirty) { S.need.from = place(val('from')).name; S.need.to = place(val('to')).name; return run(solve()); }
  ask(`${w}從${val('from')}去${val('to')}`, null, { from: place(val('from')).name, to: place(val('to')).name });
}
$('#say').onsubmit = (e) => { e.preventDefault(); if (S.mode === 'q') send(); }; $('#ask4').onclick = () => send();

/** 回到空格。keep＝留著已經知道的 */
function question(keep) {
  const n = keep ? S.need : null, was = S.mode === 'a'; if (!keep) { S.need = null; job++; } busy(false); closePick(); hint();
  const go = () => {
    S.mode = 'q'; document.body.className = 'q'; S.tl = S.play = S.at = null; scene.setRoute(null); $('#pin').hidden = true;
    if (!keep) for (const k in F) fill(k, '', 0); else { if (n.dates.length && (was || !val('when'))) fill('when', n.dates.length > 1 ? `${dayWord(n.dates[0])}到${dayWord(n.dates[n.dates.length - 1])}` : dayWord(n.dates[0])); fill('from', n.from); fill('to', n.to); }
    for (const k in F) F[k].dirty = false; $('#t-far').textContent = ''; whole(); ready(); fit();
  };
  if (was) flip([F.from.w, F.to.w, [$('#name'), $('#ask4')]], go, 700); else go();
  if (was) { lapse = !still; t0 = performance.now(); home(); scene.look(null, pads(), 1600); } pauseText(); relayout();
}
$('#name').onclick = $('#again').onclick = () => { history.replaceState(null, '', location.pathname); question(false); F.when.i.focus({ preventScroll: true }); };

// ---------- 答案：同一句話長出來 ----------
function hero(o = {}) {
  const c = cell(), n = S.need, far = byName[n.to].beyond, near = byName[n.from].beyond, D = {}; let k = 0;
  const w = (q, t) => { D[q] = (o.delay || 0) + k * (o.step ?? 24); k += put($(q), t, { ...o, delay: (o.delay || 0) + k * (o.step ?? 24) }); };
  w('#w-date .txt', dayWord(S.date)); w('#w-time .txt', hourWord(S.h)); if (F.from.t.t !== n.from) k += fill('from', n.from, { ...o, delay: (o.delay || 0) + k * (o.step ?? 24) }); w('#t-go', near ? '上國道，' : '走，');
  w('#t-k', '開 '); w('#w-dur .txt', dur(c.tt)); w('#t-c', '，'); w('#t-arr', clockWord(S.h * 60 + c.tt, S.h)); w('#t-at', far ? '下國道，' : '到'); $('.far').hidden = !far; w('#t-far', far ? '再往' : ''); if (F.to.t.t !== n.to) fill('to', n.to, { ...o, delay: (o.delay || 0) + k * (o.step ?? 24) }); w('#t-end', '。');
  const R = S.routes[c.r]; $('#w-date').setAttribute('aria-label', `${dayWord(S.date)}，按一下換日子`); $('#w-dur').setAttribute('aria-label', `開 ${dur(c.tt)}，走${roadWord(R.name)}，按一下換路線`);
  for (const q of ['#w-time', '#hours']) { $(q).setAttribute('aria-valuenow', S.h); $(q).setAttribute('aria-valuetext', `${hourWord(S.h)}走，開 ${dur(c.tt)}`); }
  return D;   // 每一段從第幾毫秒開始換
}
const say = () => { const c = cell(), n = S.need; $('#said').textContent = `${dayWord(S.date)}${hourWord(S.h)}從${n.from}走，開 ${dur(c.tt)}，${clockWord(S.h * 60 + c.tt)}${byName[n.to].beyond ? '下國道' : `到${n.to}`}。`; };
/** 大句子底下那行小字：日期、走哪條、這個時間好不好、你說過的條件 */
function note() {
  const p = cur(), c = cell(), R = S.routes[c.r], n = S.need, k = S.pick, best = k.best, w = k.slow, far = byName[n.to].beyond, near = byName[n.from].beyond, tiny = (far || near) && R.km < 15;
  const jump = (x) => `<button type="button" data-d="${x.date || S.date}" data-h="${x.h}">${x.date && x.date !== S.date ? dayWord(x.date) : ''}${hourWord(x.h)}</button>`;
  const gap = apart(c.tt, best.tt), isBest = S.date === best.date && S.h === best.h && gap < 1, some = n.after >= 0 || n.before >= 0, mine = k.want && k.want.h === S.h && k.want.date === S.date, out = [];
  out.push(`${S.note || ''}${dayRest(S.date)}，走<button type="button" data-way="1">${roadWord(R.name)}</button>。`);
  if (gone(S.date, S.h, clockNow(), 30)) out.push('這個時間已經過了。'); else if (k.missed && S.date === best.date) out.push(k.missed === 'want' ? `${hourWord(n.want)}已經過了。` : '你說的時段已經過了。');
  out.push(tiny ? `這趟大半不在國道 1、3、5 號上，這裡只算得到 ${Math.round(R.km)} 公里。` : k.tight ? ''
    : S.date === best.date && S.h === best.h && !isBest ? `比走${roadWord(S.routes[best.r].name)}多花 ${dur(gap)}。`
    : !isBest ? (gap >= 3 ? `比${jump(best)}走多花 ${dur(gap)}。` : gap <= -3 ? `比${jump(best)}走還快 ${dur(-gap)}。` : mine ? `照你想的時間走就很順，和${jump(best)}走差不多。` : `和${jump(best)}走差不多。`)
    : k.left === 1 ? '今天只剩這時候能走。'
    : k.left ? (w.tt - c.tt < 5 ? '今天剩下的時間，什麼時候走都差不多。' : some && !k.missed ? (k.cut ? '你說的時段還沒過完，剩下的時間這時候最順。' : '你說的時段裡，這時候最順。') : k.night ? '今天晚上 9 點以前，這時候最順。' : '今天剩下的時間裡，這時候最順。')
    : w && w.tt - c.tt >= 5 ? (some ? '你說的時段裡，這時候最順。' : k.many ? '這幾天裡，這時候最順。' : best.h >= 18 ? '早上 6 點到晚上 9 點之間，這時候最順。' : '白天就屬這時候最順。') : '這一天什麼時候走都差不多。');
  if (S.h * 60 + c.tt >= 1440) out.push('到的時候是隔天了。');
  if (!k.tight) {
    if (k.want && !mine) out.push(k.late ? `你想的${jump(k.want)}走會趕不上。` : `你想的${jump(k.want)}走，要 ${dur(k.want.tt)}。`);
    if (k.night && !k.latest && k.night.tt < c.tt - 4) out.push(`${jump(k.night)}走更快，只要 ${dur(k.night.tt)}。`);
  }
  if (far) out.push(`沒算${far}。`); else if (near) out.push('上國道前的路沒算。');
  const wrap = (t) => t.split(/(?<=[，。])/).map((x) => `<span>${x}</span>`).join('<wbr>');   // 只在標點後面換行，不把詞拆開
  $('#sub').innerHTML = wrap(out.join('')); $('#due').innerHTML = n.arriveBy < 0 ? '' : wrap(due(k, c, `${hourWord(n.arriveBy % 24)}`, jump));
}
/** 說了幾點前要到：最晚幾點走，放大寫在答案底下 */
function due(k, c, by, jump) {
  if (k.tight) return `${by}前到不了，最早也要這時候到。`;
  if (k.latest.h === S.h && k.latest.date === S.date) return `${by}前要到，最晚就是<b>這時候</b>走。`;
  return `${S.date === k.best.date && S.h * 60 + c.tt > S.need.arriveBy * 60 ? `趕不上${by}` : `${by}前要到`}，最晚${jump(k.latest)}走。`;
}
$('#sub').onclick = $('#due').onclick = (e) => { const b = e.target.closest('button'); if (!b) return; if (b.dataset.way) return openPick('way', '#w-dur'); jumpTo(b.dataset.d, +b.dataset.h); };
async function jumpTo(d, h) { const other = d !== S.date; S.date = d; await plan(d); S.h = h; S.r = null; if (other) fit(); refresh(other); }

/** 換了時刻、日子或路線之後，整頁跟著變 */
function route(live) {
  const p = cur(), c = cell(), R = S.routes[c.r]; scene.setPack(p.P, c.mid, S.date); S.tl = trace(p.P, c.mid, R, S.h * 60);
  // 播放的是最接近中間的那一天，到達時刻對齊到顯示的分鐘數
  const T0 = S.tl.at[0], f = c.tt / (S.tl.at[S.tl.at.length - 1] - T0); S.tl.at = S.tl.at.map((t) => T0 + (t - T0) * f); S.tl.pts = soft(S.tl.pts);
  scene.setRoute(S.tl, live);
}
function refresh(move, delay = 500, o) { hero(o); note(); say(); route(!move); band(); relayout(); if (move) scene.look(S.tl.pts, pads()); ride(delay); if (S.kind === 'way') openPick('way', '#w-dur'); else if (S.kind === 'date') marks(); }

function answer() {
  const first = S.mode === 'q'; busy(false); hint();
  if (!first) { fit(); return refresh(true); }
  closePick(); document.activeElement?.blur?.();
  let D; const go = () => { S.mode = 'a'; document.body.className = 'a'; for (const q of ['#w-date .txt', '#w-time .txt', '#t-go', '#t-k', '#w-dur .txt', '#t-c', '#t-arr', '#t-at', '#t-far', '#t-end']) { $(q).textContent = ''; $(q).t = ''; } fit(); D = hero({ step: 25, delay: 300, ms: 480 }); };
  flip([F.from.w, F.to.w, [$('#ask4'), $('#name')]], go, 620); dial(S.h); refresh(true, 1900, {});
  if (still) return; const soon = (e, d, k, o) => e.animate(k, { duration: 520, delay: d, fill: 'backwards', easing: 'cubic-bezier(.2,.75,.2,1)', ...o }), line = [{ transform: 'scaleX(0)' }, { transform: 'none' }];
  for (const q of ['#w-date', '#w-dur']) soon($(q), D[`${q} .txt`], line, { pseudoElement: '::after' });
  for (const [e, d] of [[$('.rule'), D['#w-time .txt'] + 160], [$('#tip'), 1100], [$('#due'), 800], [$('#sub'), 900], [$('#band'), 400], [$('#again'), 500], [$('#acc'), 500]]) soon(e, d, [{ opacity: 0 }, { opacity: 1 }]);
}

// ---------- 算 ----------
let job = 0;
const busy = (on) => { S.busy = on; document.body.classList.toggle('busy', on); };
const run = (p) => p.catch((e) => { console.error(e); busy(false); hint('車速資料沒有載到，重新整理再試一次。'); });
async function solve() {
  const me = ++job, n = S.need;
  if (!n.dates.length) { n.dates = [addDays(NOW, 1)]; S.note = '你沒說哪一天，先用明天算。'; }
  if (!n.from || !n.to) { question(true); hint(n.to ? '從哪裡出發？' : '想去哪裡？'); F[n.to ? 'from' : 'to'].i.focus({ preventScroll: true }); relayout(); return; }
  const R = routes(byName[n.from].on, byName[n.to].on);
  if (!R.length) { question(true); hint(`${n.from}和${n.to}在同一個交流道附近，不用上國道。`); relayout(); return; }
  S.routes = R; busy(true); const plans = [];
  for (const d of n.dates) { plans.push(await plan(d)); await new Promise((r) => setTimeout(r)); if (me !== job) return; }
  S.pick = choose(plans, n);
  if (S.pick.over) {   // 今天沒有鐘點可以走了
    const d = addDays(NOW, 1); if (!CAL[d]) { question(true); hint('今天已經沒有時間出發了。'); relayout(); return; }
    Object.assign(n, { dates: [d], after: -1, before: -1, arriveBy: -1, want: -1 }); S.note = '今天已經沒有時間出發了，先用明天算。'; return solve();
  }
  S.pick.many = plans.length > 1;
  const g = S.pick.go; S.date = g.date; S.r = null; S.h = g.h;   // 你說了幾點，就照你說的
  answer();
}
async function plan(d) { const k = `${S.need.from}|${S.need.to}|${d}`; return (S.plans[k] ||= await dayPlan(S.routes, d)); }
/** parts：把句子拆開填進空格的字；ends：空格裡已經填好的起點終點，照用，不讓 AI 改 */
async function ask(text, parts, ends = parts && { from: place(parts.from).name, to: place(parts.to).name }) {
  const q = text.trim(); if (!q || S.busy) return;
  if (today() !== NOW) return location.assign(`?q=${encodeURIComponent(q)}`);   // 頁面開著過了半夜：重新載入，「今天」才會是今天
  S.plans = {}; S.note = ''; closePick(); hint(); if (S.mode === 'a') question(false); busy(true);
  if (parts) { let k = 0; for (const f in F) k += fill(f, parts[f], { step: 42, delay: k * 42, ms: 300 }); document.body.classList.remove('free'); ready(); }
  else if (!val('when') && !val('from')) { fill('when', q, 0); whole(); ready(); }
  const wait = new Promise((r) => setTimeout(r, still ? 0 : parts ? 900 : 250)); let n = null;
  try {
    const r = await fetch('/api/trip', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ text: q, today: NOW }), signal: AbortSignal.timeout(9000) });
    if (r.ok) n = needFromAI((await r.json()).need, q, NOW);
  } catch { /* 連不上就用關鍵字比對 */ }
  await wait; S.need = Object.assign(n || parseLocal(q, NOW), ends); busy(false);
  history.replaceState(null, '', `?q=${encodeURIComponent(q)}`);
  if (!parts && (!S.need.from || !S.need.to) && whole()) { F.when.i.value = ''; document.body.classList.remove('free'); }
  await run(solve());
}
const TRY = [['週五下班從台北回台南', '週五下班', '台北', '台南'], ['這週末從新竹去墾丁玩', '這週末', '新竹', '墾丁'], ['初四從台中回台北，晚上八點前要到', '初四', '台中', '台北'], ['清明連假第一天從板橋去礁溪', '清明連假第一天', '板橋', '礁溪']];
for (const [q, when, from, to] of TRY) { const b = el('button', '', q); b.onclick = () => ask(q, { when, from, to }); $('#try div').append(b); }

// ---------- 改字時的選項：日子、地方、路線，都開在句子底下 ----------
const WHEN = ['今天', '明天', '週五下班', '這週末', '除夕', '初二', '初四', '清明連假第一天'], TOWN = ['台北', '板橋', '桃園', '新竹', '台中', '彰化', '嘉義', '台南', '高雄', '屏東', '宜蘭', '墾丁', '日月潭', '阿里山'];
function closePick() { $('#pick').hidden = true; S.kind = S.pick0 = null; document.body.classList.remove('picking'); document.querySelectorAll('.w.open').forEach((e) => e.classList.remove('open')); relayout(); }
function openPick(kind, k) {
  closePick(); S.kind = kind; S.pick0 = k; const box = $('#pick'); box.innerHTML = ''; box.hidden = false; document.body.classList.add('picking'); (F[k]?.w || $(k)).classList.add('open');
  if (kind === 'when') words(WHEN, (v) => { fill('when', v, 0); F.when.dirty = true; hint(); ready(); next(); });
  if (kind === 'place') suggest(k);
  if (kind === 'way') {
    const p = cur(), r = cell().r;
    S.routes.map((q, i) => [q, i, p.tables[i][S.h].tt]).sort((a, b) => a[2] - b[2]).forEach(([q, i, t], j) => { const b = el('button', 'way', `<span>${roadWord(q.name)}</span><span>${dur(t)}</span><small><u>${Math.round(q.km)} 公里${j ? '' : '，'}</u>${j ? '' : '最快'}</small>`); b.setAttribute('aria-pressed', i === r); b.onclick = () => { S.r = i === p.best[S.h].r ? null : i; refresh(true, 900); }; box.append(b); });
    if (S.routes.length < 2) box.append(el('p', '', '這兩個地方之間，只有這條國道。'));
  }
  if (kind === 'date') { S.wk = S.date; days(); }
  relayout();
}
function words(list, f) { const w = el('div', 'words'); for (const t of list) { const b = el('button', '', t); b.onpointerdown = (e) => e.preventDefault(); b.onclick = () => f(t); w.append(b); } $('#pick').replaceChildren(w); relayout(); }
function suggest(k) {
  if (S.kind !== 'place' || S.pick0 !== k) return openPick('place', k);
  const v = norm(val(k)), other = k === 'from' ? 'to' : 'from', hit = [];   // 名字開頭相符的排前面；別名（新莊）也找得到，寫清楚會算到哪裡（五股）
  if (v && v !== S.need?.[k]) for (const p of ALL) { const w = p.words.find((x) => x.startsWith(v)) || p.words.find((x) => x.includes(v)); if (w) hit.push([w === p.words[0] ? w : `${w}（${p.name}）`, (w.startsWith(v) ? 0 : 2) + (w === p.words[0] ? 0 : 1)]); }
  const list = hit.length ? hit.sort((a, b) => a[1] - b[1]).map((x) => x[0]) : v && v !== S.need?.[k] ? [] : TOWN;
  words(list.filter((n) => n !== val(other)).slice(0, 14), (n) => { fill(k, n.replace(/（.*/, ''), 0); if (commit(k)) { if (S.mode === 'a') F[k].i.blur(); else if (!S.busy) next(); } });
}
function bar(box, ...more) { const b = el('div', 'bar'), x = el('button', '', '收起'); x.onclick = () => { const w = document.querySelector('.w.open'); closePick(); w?.focus(); }; b.append(...more, x); box.append(b); }
const LAST = DATES[DATES.length - 1], day = (d) => { S.need.dates = [d]; S.note = ''; return run(solve()); };
function days() {   // 兩個星期（矮螢幕一個星期），底下的線越粗，那天白天越塞
  const N = !narrow() && innerHeight < 800 ? 7 : 14, box = $('#pick'), mon = (d) => addDays(d, 1 - CAL[d].wd), g = el('div', 'days'); let d0 = mon(S.wk); if (N > 7 && S.wk === S.date && d0 > NOW && CAL[S.date].wd < 4) d0 = addDays(d0, -7);
  S.days = Array.from({ length: N }, (_, i) => addDays(d0, i));
  for (const d of S.days) { const b = el('button', '', `<b>${d.slice(8) === '01' || d === S.days[0] ? md(d) : +d.slice(8)}</b><small>${CAL[d] ? dayTag(d) : ''}</small><i></i>`); b.dataset.d = d; b.disabled = !CAL[d] || d < NOW; b.onclick = () => day(d); g.append(b); }
  const go = (t, n) => { const b = el('button', '', t), d = addDays(d0, n); b.disabled = n < 0 ? d0 <= NOW : !CAL[d]; b.hidden = b.disabled; b.onclick = () => { S.wk = n < 0 && d < NOW ? NOW : d; days(); }; return b; };
  const pick = el('label', '', '<span>挑別的日子</span><input type="date" id="n-date" aria-label="挑別的日子">'), i = pick.lastChild; i.min = NOW; i.max = LAST; i.value = S.date; i.onclick = () => { try { i.showPicker(); } catch { /* 自己會開 */ } }; i.onchange = () => { if (CAL[i.value] && i.value >= NOW) { S.wk = i.value; day(i.value).then(() => S.kind === 'date' && days()); } };
  box.replaceChildren(g); bar(box, go(N > 7 ? '前兩週' : '前一週', -N), go(N > 7 ? '後兩週' : '後一週', N), pick); marks(); peek(S.days);
}
function marks() { document.querySelectorAll('.days button').forEach((b) => { const d = b.dataset.d, p = S.plans[`${S.need.from}|${S.need.to}|${d}`]; b.setAttribute('aria-pressed', d === S.date); b.classList.toggle('on', d === S.date); if (p) { const x = p.best.slice(6, 22).reduce((a, q) => (q.tt > a.tt ? q : a)); b.lastChild.style.setProperty('--t', `${(1 + (thick(x.tt / p.free) - 4) / 7).toFixed(1)}px`); b.title = `白天最塞約 ${dur(x.tt)}`; } }); }
async function peek(D) { const me = S.days; for (const d of D) { if (S.days !== me || S.kind !== 'date') return; if (CAL[d] && d >= NOW) { try { await plan(d); marks(); } catch { /* 那天的資料晚點再抓 */ } } await new Promise((r) => setTimeout(r, 30)); } }
$('#w-date').onclick = () => (S.kind === 'date' ? closePick() : openPick('date', '#w-date')); $('#w-dur').onclick = () => (S.kind === 'way' ? closePick() : openPick('way', '#w-dur'));
$('#w-date').onkeydown = (e) => { const s = { ArrowLeft: -1, ArrowRight: 1 }[e.key], d = s && addDays(S.date, s); if (d && CAL[d] && d >= NOW) { e.preventDefault(); day(d); } };
addEventListener('keydown', (e) => { if (e.key === 'Escape' && !$('#pick').hidden) closePick(); });
addEventListener('pointerdown', (e) => { if ((S.kind === 'date' || S.kind === 'way') && !e.target.closest('#pick, .w, #hours, #due, #sub, dialog')) closePick(); });

// ---------- 換時刻：拖大字、拖天色帶、按左右鍵，都是同一件事 ----------
const thick = (ratio) => 4 + 42 * clamp((ratio - 1.04) / 1.25, 0, 1) ** .9;   // 不塞的時候 4 像素，塞到兩倍多的時間最粗
let wait;
const dial = (hf) => { $('.rule i').style.setProperty('--h', hf); $('#knob').style.left = `${(hf / 24) * 100}%`; };
function turn(hf) {
  hf = clamp(hf, 0, 23.49); dial(Math.min(23, hf)); S.aim = hf; lapse = false;
  if (S.mode === 'q') { pauseText(); return; }
  const h = Math.min(23, Math.round(hf)), dir = h > S.h ? 1 : -1; clearTimeout(wait); $('#tip').classList.add('off');
  if (h !== S.h) { S.h = h; S.play = null; hero({ step: 0, ms: 190, dir }); note(); route(true); band(true); S.at = S.tl.pts[0]; $('#pin').classList.remove('go'); $('#bead').classList.remove('go'); pauseText(); }
  wait = setTimeout(() => { if (S.mode !== 'a') return; dial(S.h); S.aim = S.h; say(); relayout(); if (S.kind === 'way') openPick('way', '#w-dur'); ride(200); }, 320);
}
function drag(e, from) {   // from(e) → 小時
  let id = null; e.onpointerdown = (v) => { if (v.button) return; id = v.pointerId; e.setPointerCapture(id); e.classList.add('drag'); from(v, true); }; e.onpointermove = (v) => v.pointerId === id && from(v, false);
  e.onpointerup = e.onpointercancel = () => { id = null; e.classList.remove('drag'); if (S.mode === 'a') dial(S.h); };
}
const now = () => (S.mode === 'a' ? S.h : ((scene.hour % 24) + 24) % 24);
{ let x0 = 0, h0 = 0; drag($('#w-time'), (v, start) => { if (start) { x0 = v.clientX; h0 = S.h; } else if (Math.abs(v.clientX - x0) > 3) turn(h0 + (v.clientX - x0) / parseFloat(getComputedStyle($('.rule')).getPropertyValue('--s'))); }); }
drag($('#hours'), (v) => { const r = $('#hours').getBoundingClientRect(); turn(((v.clientX - r.left) / r.width) * 24); });
for (const q of ['#w-time', '#hours']) $(q).onkeydown = (e) => { const d = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1, Home: -24, End: 24 }[e.key]; if (d) { e.preventDefault(); turn(clamp(Math.round(now()) + d, 0, 23)); } };

// ---------- 最底下的天色帶：越塞越粗 ----------
const RIB = { a: Array(25).fill(4), b: null, t0: 0 }, path = $('#hours path');
$('#sky').innerHTML = Array.from({ length: 49 }, (_, i) => `<stop offset="${(i / 48).toFixed(4)}"/>`).join('');
function sky(date) { [...$('#sky').children].forEach((s, i) => { const c = skyColor(i / 2, date).match(/\d+/g).map(Number), k = clamp((190 - Math.max(...c)) / 110, 0, 1) * .72, N = [84, 104, 196]; s.setAttribute('stop-color', `rgb(${c.map((v, j) => Math.round(v + (N[j] - v) * k))})`); }); }
function ribbon(T) { RIB.a = shape(performance.now()); RIB.b = [...T, T[23]]; RIB.t0 = performance.now(); RIB.on = true; }
const shape = (now) => { const u = still ? 1 : clamp((now - RIB.t0) / 700, 0, 1), e = 1 - (1 - u) ** 3; return RIB.b ? RIB.a.map((v, i) => v + (RIB.b[i] - v) * e) : RIB.a; };
function drawRibbon(now) {
  const T = shape(now), svg = path.ownerSVGElement, H = (RIB.H ||= $('#hours').clientHeight), n = 96, E = (RIB.E ||= (24 * $('#band').offsetLeft) / $('#hours').clientWidth), top = [], bot = [];   // 兩頭一直畫到畫面邊
  for (let i = 0; i <= n; i++) { const x = -E + (i / n) * (24 + 2 * E), y = clamp(x, 0, 24), j = Math.min(23, Math.floor(y)), u = y - j, s = u * u * (3 - 2 * u), t = (T[j] + (T[j + 1] - T[j]) * s) / 2; top.push(`${(x * 10).toFixed(1)} ${(H / 2 - t).toFixed(2)}`); bot.unshift(`${(x * 10).toFixed(1)} ${(H / 2 + t).toFixed(2)}`); }
  svg.setAttribute('viewBox', `0 0 240 ${H}`); path.setAttribute('d', `M${top.join('L')}L${bot.join('L')}Z`); if (now - RIB.t0 > 720) RIB.on = false;
}
function band(live) {
  const p = cur(), c = cell(), T = S.r == null ? p.best : p.tables[S.r], w = T.reduce((a, x) => (x.tt > a.tt ? x : a)), b = T.reduce((a, x) => (x.tt < a.tt ? x : a));
  if (!live) { sky(S.date); ribbon(T.map((x) => thick(x.tt / p.free))); dial(S.h); }
  const W = $('#hours').clientWidth, to = S.h + c.tt / 60, edge = $('#band').offsetLeft, end = $('#end'), gap = (Math.min(c.tt / 60, 24) / 24) * W, near = gap < 32;   // 太近就不寫「到」，免得疊在「走」上
  $('#span').style.left = end.style.left = $('#bead').style.left = `${(S.h / 24) * 100}%`; $('#span').style.width = `${Math.min(gap, W - (S.h / 24) * W + edge)}px`; end.style.left = `${(to / 24) * 100}%`; end.style.visibility = to > 24 ? 'hidden' : ''; end.classList.toggle('dot', near);
  const k = $('#peak'); k.hidden = w.tt - b.tt < 5; k.innerHTML = `${hourWord(w.h)}走最久，${dur(w.tt)}`; k.onclick = () => turn(w.h);
  if (!live && !k.hidden) { const x = (w.h / 24) * W, half = k.offsetWidth / 2; k.style.transform = `translateX(${clamp(x - half, $('#key').offsetWidth + 24, W - 2 * half - (narrow() ? 0 : 90)).toFixed(1)}px)`; }
}

// ---------- 還沒問的時候：平常這種日子的國道，一天縮成 40 秒 ----------
let lapse = !still, t0 = performance.now(), net = null;
scene.date = NOW; scene.hour = new Date().getHours() + new Date().getMinutes() / 60;
function home() { scene.date = NOW; if (net) { scene.setPack(net.P, net.day, NOW); sky(NOW); ribbon(net.T); } }
/** 過去同樣的日子，每一段路每半小時取中間那個車速，當作「平常」 */
function typical(P) {
  const n = P.d.length / P.days, d = new Uint8Array(n), v = [];
  for (let i = 0; i < n; i++) { v.length = 0; for (let k = 0; k < P.days; k++) { const x = P.d[k * n + i]; if (x) v.push(x); } d[i] = v.sort((a, b) => a - b)[v.length >> 1] || 0; }
  return { d, days: 1, dates: P.dates };
}
loadPack(CAL[NOW].pack).then((Q) => {   // 每個鐘點，全台灣國道有多長正在塞
  const P = typical(Q), day = 0, all = NET.links.reduce((s, l) => s + Math.abs(l[3] - l[2]), 0);
  net = { P, day, T: Array.from({ length: 24 }, (_, h) => { const bad = NET.links.reduce((s, l, i) => { const v = speedAt(P, day, i, h * 60); return s + (v && LEVEL(100 / v) ? Math.abs(l[3] - l[2]) : 0); }, 0); return 4 + 42 * clamp((bad / all) / .3, 0, 1); }) };
  if (S.mode === 'q') home();
}).catch((e) => console.error(e));   // 沒載到就只有地形，不畫車流；問的時候會再抓一次
function clock() { const t = `${hourWord(Math.floor(now()))}的國道`, e = $('#now b'); if (e.t !== t) { e.textContent = e.t = t; } if (S.aim == null) $('#knob').style.left = `${(now() / 24) * 100}%`; }
function pauseText() { const b = $('#pause'), t = S.mode === 'q' ? (lapse ? '暫停' : '播放一天') : S.play ? (S.play.held == null ? '暫停' : '繼續') : '再開一次'; if (b.t !== t) b.textContent = b.t = t; }
$('#pause').onclick = () => { if (S.mode === 'q') { lapse = !lapse; S.aim = null; } else if (!S.play) ride(0); else if (S.play.held == null) S.play.held = performance.now() - S.play.t0; else { S.play.t0 = performance.now() - S.play.held; S.play.held = null; } pauseText(); };

function loop(now) {
  const dt = (now - t0) / 1000; t0 = now;
  if (!document.hidden) {
    if (S.mode === 'q' && lapse) scene.setHour((scene.hour + Math.min(.05, dt) * .55) % 24);
    if (S.play) drive(now);
    if (S.aim != null) { if (scene.hour > 24) scene.hour -= 24; const d = S.aim - scene.hour; if (Math.abs(d) < .02 || still) { scene.setHour(S.aim); if (S.mode === 'a' || lapse) S.aim = null; } else scene.setHour(scene.hour + d * (1 - Math.exp(-dt * 5.5))); }
    if (S.mode === 'q') clock(); if (RIB.on) drawRibbon(now);
    scene.frame(now, dt);
  }
  requestAnimationFrame(loop);
}

// ---------- 開一趟：車往前開，天色跟著走 ----------
function drive(now) {
  const p = S.play, A = S.tl.at, T0 = A[0], T1 = A[A.length - 1]; if (p.held != null || now < p.t0) return;
  const u = Math.min(1, (now - p.t0) / p.ms), t = T0 + (T1 - T0) * u;
  while (p.i < A.length - 2 && A[p.i + 1] < t) p.i++;
  const a = S.tl.pts[p.i], b = S.tl.pts[p.i + 1], v = Math.min(1, (t - A[p.i]) / (A[p.i + 1] - A[p.i] || 1)), w = tick(t), B = $('#pin b');
  S.at = [a[0] + (b[0] - a[0]) * v, a[1] + (b[1] - a[1]) * v]; S.aim = null; scene.setHour(t / 60); if (B.t !== w) B.textContent = B.t = w;
  $('#bead').style.left = `${(t / 1440) * 100}%`; $('#bead').classList.toggle('go', u > 0 && u < 1);
  $('#pin').classList.toggle('go', u > 0 && u < 1); if (u >= 1) { S.play = null; pauseText(); }
}
function ride(delay = 0) {
  $('#pin').hidden = false; $('#pin').classList.remove('go'); $('#bead').classList.remove('go'); const b = $('#pin b'); b.textContent = b.t = tick(S.tl.at[0]); S.at = S.tl.pts[0]; S.aim = S.h; S.play = still ? null : { t0: performance.now() + delay, ms: Math.min(16000, 6500 + (S.tl.at[S.tl.at.length - 1] - S.tl.at[0]) * 32), i: 0 }; pauseText();
}

// ---------- 準不準 ----------
$('#acc').onclick = () => {
  let own = '';
  if (S.mode === 'a') {
    const c = cell(), R = S.routes[c.r], legs = R.legs.filter((l) => l.road), n = S.need, via = R.legs.filter((l) => l.hop?.via).map((l) => l.hop.via.replace('國', '國道 ') + ' 號'), on = icName(byName[n.from].on[legs[0].road] || ''), off = icName(byName[n.to].on[legs[legs.length - 1].road] || '');
    own = `<p>這一趟，${same(S.date)}要 ${dur(c.lo)}到 ${dur(c.hi)}，句子裡寫的是中間那次。從${on}上國道，${off}下，其他的路沒算。${via.length ? `${via.join('、')}沒有車速資料，用時速 80 估。` : ''}</p>`;
  }
  $('#about .body').innerHTML = `${own}<p>時間是把過去同樣日子的真實車速，一段一段開過一遍算出來的。拿 2025 年到 ${+ACC.to.slice(0, 4)} 年 ${+ACC.to.slice(5, 7)} 月的日子試過：平常日白天平均差 ${Math.round(ACC.normal.day)} 分鐘，連假差 ${Math.round(ACC.hol.day)} 分鐘。真的塞起來會差到 ${Math.round(Math.max(ACC.normal.jam, ACC.hol.jam))} 分鐘左右。照這裡挑的時間走，平均只比當天真正最快的多 ${ACC.hol.pick.toFixed(1)} 分鐘。</p><p>事故、施工、颱風算不到，出門前還是看一下即時路況。</p><p>資料：交通部高速公路局、行政院人事行政總處、內政部。地形：AWS Terrain Tiles（SRTM、ETOPO1）。</p>`;
  $('#about').showModal();
};

addEventListener('resize', () => { if (!scene.ready) return; RIB.H = RIB.E = 0; RIB.on = true; fit(); scene.resize(); if (S.mode === 'a') band(); scene.look(S.tl?.pts || null, pads(), 0); relayout(); });
$('#now i').textContent = usual(NOW); for (const k in F) fill(k, '', 0); fit(); pauseText();
await Promise.all([scene.load(), document.fonts.load('100px Big', '初四'), document.fonts.load('18px Text', '初四')]);
fit(); relayout(); drawRibbon(performance.now()); scene.look(null, pads(), 0); if (!still) scene.intro();
requestAnimationFrame(loop);
window.__app = { S, scene, ask, cur, cell, stop: () => { lapse = false; S.aim = null; pauseText(); }, text: () => [...document.querySelectorAll('.ln')].filter((e) => e.offsetParent).map((e) => [...e.querySelectorAll('.txt, .t')].filter((x) => x.offsetParent || x.closest('.w')?.offsetParent).map((x) => x.t ?? x.textContent).join('')).join('') };
const q = new URLSearchParams(location.search).get('q'); if (q) ask(q);
