// 句子換字：一樣的字不動，不一樣的一個一個換掉。
const still = matchMedia('(prefers-reduced-motion: reduce)').matches, OUT = 'cubic-bezier(.2,.75,.2,1)';
const make = (c) => { const e = document.createElement('span'); e.className = 'ch'; e.c = c; e.textContent = c; return e; };

/** 把 el 的字換成 text。step＝每個字差多久，dir＝從下面(1)或上面(-1)進來。回傳換了幾個字 */
export function put(el, text, { step = 24, delay = 0, dir = 1, ms = 420 } = {}) {
  if (el.t === text && el.children.length) return 0;
  if (!el.children.length) el.textContent = '';
  const K = [...el.children], a = [...(el.t && K.length ? el.t : '')], b = [...text]; el.t = text;
  let p = 0, s = 0;
  while (p < a.length && p < b.length && a[p] === b[p]) p++;
  while (s < a.length - p && s < b.length - p && a[a.length - 1 - s] === b[b.length - 1 - s]) s++;
  const old = K.slice(p, a.length - s), after = K[a.length - s] || null; let n = 0;
  for (let i = p; i < b.length - s; i++) {
    const e = make(b[i]), o = old[i - p]; el.insertBefore(e, after); n++;
    if (still) continue;
    const at = delay + (n - 1) * step;
    if (o && o.c.trim()) { const g = document.createElement('i'); g.textContent = o.c; e.append(g); g.animate([{ opacity: 1, transform: 'none' }, { opacity: 0, transform: `translateY(${-.42 * dir}em)` }], { duration: ms * .5, delay: at, easing: 'ease-in', fill: 'both' }).onfinish = () => g.remove(); }
    e.firstChild.nodeType === 3 && e.replaceChild(Object.assign(document.createElement('b'), { textContent: b[i] }), e.firstChild);
    e.querySelector('b').animate([{ opacity: 0, transform: `translateY(${.5 * dir}em)` }, { opacity: 1, transform: 'none' }], { duration: ms, delay: at + (o ? ms * .16 : 0), easing: OUT, fill: 'backwards' });
  }
  old.forEach((e) => e.remove());
  return n;
}
/** 不要動畫，直接放（打字的時候用，量寬度才會和輸入框一樣） */
export const plain = (el, text) => { el.textContent = text; el.t = text; };

/** change() 之後，els 從原來的位置滑到新的位置；[a, b] 是從 a 變成 b */
export function flip(els, change, ms = 900) {
  const A = els.map((e) => (Array.isArray(e) ? e[0] : e).getBoundingClientRect()); change(); if (still) return;
  els.forEach((e, i) => {
    const t = Array.isArray(e) ? e[1] : e, a = A[i], b = t.getBoundingClientRect(); if (!a.width || !b.width) return;
    t.animate([{ transform: `translate(${a.left - b.left}px,${a.top - b.top}px) scale(${a.height / b.height})`, transformOrigin: '0 0', opacity: t === e ? 1 : .2 }, { transform: 'none', transformOrigin: '0 0', opacity: 1 }], { duration: ms, easing: 'cubic-bezier(.5,0,.1,1)' });
  });
}
/** 一塊東西要不見了：留一份影子在原地淡掉 */
export function leave(e, ms = 260) {
  if (still) return; const r = e.getBoundingClientRect(), g = e.cloneNode(true);
  g.setAttribute('aria-hidden', 'true'); g.inert = true; Object.assign(g.style, { position: 'fixed', left: `${r.left}px`, top: `${r.top}px`, width: `${r.width}px`, height: `${r.height}px`, margin: 0, zIndex: 1 }); g.classList.remove('q'); document.body.append(g);
  g.animate([{ opacity: 1, transform: 'none' }, { opacity: 0, transform: 'scale(.97)' }], { duration: ms, easing: 'ease-in', fill: 'forwards' }).onfinish = () => g.remove();
}
