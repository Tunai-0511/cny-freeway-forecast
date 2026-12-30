/* 5 分鐘版的各頁。只在 ?v=5 時定義；id 和完整版相同的頁，D.flow 以後定義的為準，所以完整版不受影響。
 * 每頁：一句話標題 → 一張大圖（真實資料）→ 一兩句話。路面就是圖表：資料畫在柏油路上，零件和用色規則在 road.js。
 * 資料線、長條、色帶、色格用 SVG 照數值畫；p5.brush 只畫路身、門架、指示牌、遠山、紅筆和箭頭。數字全從 data.js、trip.js。 */
(function () {
  if (!D.short) return;
  const tx = D.tx, N = window.N, E = G.em, DD = N.deck, TR = window.TRIP, C = Rd.C, INK = K.C.ink;
  const T = N.target, ETL = N.etl, DL = N.download, FO = N.follow;
  const fmt = (v) => Number(v).toLocaleString('en-US');
  const rn = (s) => s.replace(/^國(\d) /, '國 $1 ');
  const od = (r) => r.name.split(' ')[1];   // 「五股→台中」
  const R = Math.round;
  const corr = (code) => T.corridors.find((c) => c.code === code);
  const plain = (m) => DD.texts.labels[m].replace(/（.*）/, '');
  const SRC = '資料：交通部高速公路局 TDCS M06A；行政院人事行政總處辦公日曆';
  const FY = DD.folds.find((f) => f.split === 'forecast').holiday.slice(0, 4);
  const ymd = (s) => s.split('-').map(Number).join('/');
  const md = (s) => `${+s.slice(5, 7)}/${+s.slice(8, 10)}`;
  const gapM = R(N.design.gap_days / 30);
  // 「壅塞」全簡報只有這一種定義：行車時間是不塞車時的幾倍。第 2 頁的時速也由它換算
  const CR = N.design.congest_ratio, JR = 2;
  const byRatio = (r) => (r < CR ? 'ok' : r < JR ? 'slow' : 'jam');
  // 返鄉＝南下（連假第一天）、回程＝北上（預測最塞那天）；封面和答案頁用同一組
  const GO = N.forecast.reco.find((x) => x.corridor === 'N1_TPE_TXG' && x.date === N.calendar.cny_2027.start);
  const BACK = N.forecast.reco.filter((x) => x.corridor === 'N1_TXG_TPE').reduce((a, b) => (b.worst_tt > a.worst_tt ? b : a));
  const ttAt = (r, h) => N.hourly2027[r.corridor][r.date].tt[h];
  const LX = 120, RX = 1800;   // 左右邊界，全簡報一樣
  const RT = 'transform:translateX(-100%);';
  const sub = (s) => tx('p', LX + 2, 178, s, 0.2, 'color:var(--ink2)');

  /** 國道路線標誌：梅花形白底黑框（號碼在文字層） */
  function shield(cx, cy, r) {
    const J = [0, 1, 2, 3, 4].map((k) => { const a = ((-54 + 72 * k) * Math.PI) / 180; return [cx + 0.72 * r * Math.cos(a), cy + 0.72 * r * Math.sin(a)]; });
    let d = `M${J[4][0].toFixed(1)} ${J[4][1].toFixed(1)}`;
    J.forEach((p) => { d += `A${0.43 * r} ${0.43 * r} 0 0 1 ${p[0].toFixed(1)} ${p[1].toFixed(1)}`; });
    return `<path d="${d}Z" fill="#ffffff" stroke="${INK}" stroke-width="3.5" stroke-linejoin="round"/>`;
  }

  // ============================================================ 1 封面：同一條路，早上 6 點和上午 11 點
  {
    const r = GO, bh = BACK.best_hour;   // 早上那個整點和答案頁同一個
    const A = window.AUTHOR || {}, fill = (v) => (v ? v : '<span style="background:#f4c95a">（請填寫）</span>');
    // 透視：所有縱向的線收到同一個消失點；s＝1 是畫面底、越遠越小
    const VX = 1110, H = 694, X = (xb, s) => VX + (xb - VX) * s, Y = (s) => H + (1080 - H) * s, FAR = 0.035;
    const WAY = [[210, 1040], [1180, 1960]];   // 兩條路在畫面底的左右緣
    const lane = (k, i) => WAY[k][0] + 30 + ((WAY[k][1] - WAY[k][0] - 60) * (i + 0.5)) / 3;
    const GS = 0.47, BY = 486;                 // 門架在多遠、橫樑多高
    let svg = '', html = '';
    const quad = (x0, x1, a, b, fill) => G.path([[X(x0, a), Y(a)], [X(x1, a), Y(a)], [X(x1, b), Y(b)], [X(x0, b), Y(b)]], { fill, close: true });
    // 兩條路：柏油、邊線、車道虛線、顆粒
    let road = quad(WAY[0][1] - 4, WAY[1][0] + 4, FAR, 1.02, '#7f8a87');   // 中央分隔帶的路肩
    WAY.forEach(([a, b], k) => {
      road += quad(a, b, FAR, 1.02, C.asphalt);
      const r2 = V.rng(60 + k);
      for (let i = 0; i < 420; i++) { const q = 0.18 + 0.82 * Math.sqrt(r2()); road += G.dot(X(a + 34 + r2() * (b - a - 68), q), Y(q), (0.6 + q * 1.1).toFixed(1), { fill: r2() < 0.55 ? C.grit1 : C.grit2 }); }
      road += quad(a + 14, a + 24, FAR, 1.02, k ? C.yellow : C.paint) + quad(b - 24, b - 14, FAR, 1.02, k ? C.paint : C.yellow);
      [1, 2].forEach((i) => { const x = a + 30 + ((b - a - 60) * i) / 3; for (let z = 0.99; z < 16; z += 0.62) road += quad(x - 5, x + 5, 1 / (z + 0.3), 1 / z, C.paint); });
      [a, b].forEach((x) => { road += G.line(X(x, FAR), Y(FAR), X(x, 1.02), Y(1.02), { w: 3 }); });
    });
    // 中央護欄：左面、頂面、右面，邊線收到消失點
    const top = (xb, q) => [X(xb, q), Y(q) - 74 * q];
    [[1052, 1084, '#a9b3b0'], [1084, 1136, '#e3e7e3'], [1136, 1168, '#c2c9c5']].forEach(([a, b, c], i) => {
      const pa = (q) => (i === 0 ? [X(a, q), Y(q)] : top(a, q)), pb = (q) => (i === 2 ? [X(b, q), Y(q)] : top(b, q));
      road += G.path([pa(FAR), pb(FAR), pb(1.3), pa(1.3)], { fill: c, close: true }) + G.path([pa(FAR), pa(1.3)], { w: 3 }) + (i === 2 ? G.path([pb(FAR), pb(1.3)], { w: 3 }) : '');
    });
    // 右邊的車陣：三線道，一台接一台；離得遠的先畫
    const FLEET = ['sedan_rear', 'hatch_rear', 'suv_rear', 'blue_rear', 'truck_rear', 'sedan_rear', 'hatch_rear', 'blue_rear', 'suv_rear', 'sedan_rear', 'hatch_rear'];
    const cars = [];
    [0, 1, 2].forEach((i) => { for (let j = 0; j < 17; j++) cars.push({ i, j, z: 1.0 + [0.0, 0.2, 0.08][i] + j * 0.4 }); });
    cars.sort((a, b) => b.z - a.z).forEach(({ i, j, z }) => {
      const s = 1 / z;
      if (s < 0.1) return;
      svg += Rd.rear(j === 3 && i === 2 ? 'coach_rear' : FLEET[(i * 4 + j * 3) % FLEET.length], X(lane(1, i), s), Y(s) - 6 * s, 180 * s);
    });
    // 左邊只有兩台，照常開
    [['hatch_rear', 0.2, 'off'], ['hero_rear', 0.62]].forEach(([k, s, ver]) => { svg += Rd.rear(k, X(lane(0, 1), s), Y(s) - 6 * s, 180 * s, ver); });
    // 門架橫跨兩條路，情報板掛在橫樑下（圖的柱腳踩在 GS 那個距離的地面上）
    const g0 = X(WAY[0][0] - 26, GS), g1 = X(WAY[1][1] + 44, GS), gw = (g1 - g0) * 1.053;
    const gantry = Rd.img('gantry', (g0 + g1) / 2 - gw / 2, BY - 34, gw, Y(GS) - BY + 34, 'bare');
    html += tx('h1', LX, 46, '走國道，', 0, 'font-size:142px');
    html += tx('h1', LX, 212, '幾點出門最不塞？', 0.1, 'font-size:142px');
    html += tx('p', LX + 4, 390, `以連假返鄉為例，用 ETC 門架資料預測 ${FY} 年春節各時段的行車時間`, 0.3, 'font-size:34px');
    html += tx('sm', LX + 4, 484, '資料科學期末報告', 0.4, 'color:var(--ink2)');
    html += tx('sm', LX + 4, 522, `2026 年 12 月`, 0.4, 'color:var(--ink2)');
    html += tx('sm', LX + 4, 560, `${fill(A.name)}　${fill(A.id)}`, 0.4, 'color:var(--ink2)');
    const bx = (k) => X((WAY[k][0] + WAY[k][1]) / 2, GS), BW = 372, BH = 200;
    [[bh, ttAt(r, bh)], [r.worst_hour, r.worst_tt]].forEach(([h, v], k) => {
      html += Rd.led(bx(k) - BW / 2, BY + 44, BW, BH, [{ t: `${h}時出發`, d: 26 }, { t: `約${R(v)}分`, d: 26 }], { pitch: 3, at: 0.6 + k * 0.2, gap: 5 });
    });
    const SX = 1560, SY = 548, SW = 268;
    html += tx('sm wht', SX + 106, SY + 20, `${r.day_label}返鄉`, 0.5, 'font-weight:700');
    html += tx('sm wht', SX + 106, SY + 58, od(r), 0.5);
    html += tx('lab', SX + 58, SY + 33, '1', 0.5, 'font-size:38px;font-weight:800;transform:translateX(-50%)');
    const sh = [SX + 60, SX + SW - 60].map((x) => `<ellipse cx="${x}" cy="791" rx="24" ry="5" fill="#6fa787" fill-opacity="0.55"/>` + Rd.post(x, SY + 110, 792)).join('') + Rd.plate(SX, SY, SW, 116) + shield(SX + 58, SY + 58, 38);
    const BG = window.ART.cover_bg, scene = Rd.img('cover_bg', 0, H - (BG.horizon * 1920) / BG.w, 1920);   // 地平線對準路的消失點
    D.page({
      id: 'cover', name: '封面', dur: 2.0, html: G.svg(scene, 0) + G.svg(road + gantry + svg, 0.4) + G.svg(sh, 0.5) + html, street: false,
      short: `大家好，我們的題目是「走國道，幾點出門最不塞」。以連假返鄉為例，用國道 ETC 門架資料，預測 ${FY} 年春節各時段的行車時間。`,
    });
  }

  // ============================================================ 2 問題：同一條路、同樣開 82 分鐘，兩台車開到哪裡
  {
    const p = DD.problem, c = corr(p.code), seg = TR.segs, L = TR.length, HA = 6, HB = 16;
    const xd = (km) => LX + (km / L) * (RX - LX);               // 出發後開了幾公里 → x
    const xm = (mark) => xd(seg[0].from - mark);                // 國道里程 → x
    const vf = L / (p.ff / 60), v1 = R(vf / CR), v2 = R(vf / JR);   // 不塞時的平均時速，和 1.3 倍、2 倍換算出來的時速
    /** 出發 min 分鐘時開到第幾公里 */
    const at = (run, min) => {
      let t = 0, d = 0;
      for (let i = 0; i < seg.length; i++) {
        if (t + run.min[i] >= min) return d + (seg[i].km * (min - t)) / run.min[i];
        t += run.min[i]; d += seg[i].km;
      }
      return d;
    };
    const SH = 92, YA = 318, YB = 490, cities = [['台中', seg[0].from], ['苗栗', 132], ['新竹', 95], ['中壢', 62], ['五股', seg[seg.length - 1].to]];
    const same = TR.runs[HA].total, kmB = at(TR.runs[HB], same), mark = seg[0].from - kmB;   // 早上那台到的時候，下午那台在哪
    const passed = [...cities].reverse().find(([, m]) => m > mark && m < seg[0].from);
    if (!passed || (mark < passed[1] - 8)) console.error(`問題頁：下午那台在里程 ${mark.toFixed(1)}，不能說「只到${passed && passed[0]}附近」`);
    let rib = '', cars = '', html = '';
    const used = new Set();
    [[HA, YA], [HB, YB]].forEach(([h, y], k) => {
      const run = TR.runs[h];
      let d = 0;
      seg.forEach((s, i) => {
        const lv = byRatio(run.min[i] / ((s.km / vf) * 60));
        used.add(lv);
        rib += G.rect(xd(d), y + 46, (s.km / L) * (RX - LX) + 0.6, 24, { fill: C[lv] });
        d += s.km;
      });
      for (let m = 30; m < run.total - 10; m += 30) {
        const x = xd(at(run, m));
        rib += G.dot(x, y + 58, 6, { fill: '#ffffff', stroke: INK, w: 2.5 });
        html += tx('sm wht c', x, y + 14, `${m} 分`, 0.6 + k * 0.2, 'font-size:22px');
      }
      cars += Rd.car(k ? 'sedan_side' : 'hero_side', xd(at(run, same)), y + SH - 8, 138);
    });
    html += tx('key', LX, 246, `${D.clock(HA)}出發`, 0.3) + tx('key', RX, 246, `行車時間 ${E(R(p.tt[HA]))} 分鐘`, 0.6, RT);
    html += tx('key', LX, 592, `${D.clock(HB)}出發`, 0.5) + tx('key', RX, 592, `行車時間 ${E(R(p.tt[HB]))} 分鐘`, 0.8, RT);
    html += tx('p', 452, 604, `同樣行駛 ${R(same)} 分鐘，只到${passed[0]}附近`, 0.9, 'font-weight:700');
    const cw = 92;
    cities.forEach(([name, km], i) => {
      const x = i === 0 ? LX + cw / 2 : i === cities.length - 1 ? RX - cw / 2 : xm(km);
      rib += Rd.plate(x - cw / 2, 426, cw, 48);
      html += tx('sm wht c', x, 433, name, 0.4, 'font-weight:700');
    });
    html += sub(`以 ${p.date.slice(0, 4)} 年春節${p.day_label}回程、${rn(c.name)}（${R(c.length_km)} 公里）為例`);
    const lg = Rd.levels(LX, 680, [['ok', `順暢（時速 ${v1} 公里以上）`], ['slow', `壅塞（${v2}～${v1}）`], ['jam', `嚴重壅塞（${v2} 以下）`]].filter(([k]) => used.has(k)), 1.0)
      + tx('sm', RX, 680, '白點為每 30 分鐘的位置', 1.0, RT);
    const nN = T.corridors.filter((x) => x.code.endsWith('_TPE')).length, nS = T.corridors.length - nN;
    html += tx('key', LX, 778, `預測目標：${FY} 年春節各整點出發的行車時間`, 1.1);
    html += tx('p', LX, 852, `返鄉、回程各 ${nS} 條路線；資料截至 ${ymd(N.design.last_day)}，提前約 ${gapM} 個月預測`, 1.2);
    html += Rd.led(1400, 752, 400, 168, [{ t: '？時出發', d: 21 }, { t: '約？？？分', d: 21 }], { pitch: 3, at: 1.2, gap: 4 });
    const ratio = p.tt[HB] / p.tt[HA];
    D.page({
      id: 'problem', title: '出發時刻對行車時間的影響', dur: 2.0,
      html: G.svg(rib + [1470, 1730].map((x) => Rd.post(x, 914, Rd.Y)).join(''), 0.3) + G.svg(cars, 0.7) + lg + html,
      foot: `${SRC}；壅塞＝行車時間達不塞車時的 ${CR} 倍以上，嚴重壅塞＝${JR} 倍以上；車輛位置依各路段當時的車速推算`,
      short: `以 ${p.date.slice(0, 4)} 年春節${p.day_label}、台中到五股為例，${D.clock(HA)}出發要 ${R(p.tt[HA])} 分鐘，${D.clock(HB)}要 ${R(p.tt[HB])} 分鐘，是 ${ratio.toFixed(1)} 倍。`
        + `我們提前 ${gapM} 個月，預測返鄉和回程各 ${nS} 條路線。`,
      draw() {
        Rd.asphalt(LX, YA, RX, YA + SH, { seed: 320 });
        Rd.asphalt(LX, YB, RX, YB + SH, { seed: 340 });
      },
    });
  }

  // ------------------------------------------------------------ 公式：分數、上下標、連加都用 HTML 排，字型和內文同一套
  const fr = (a, b) => `<span style="display:inline-block;vertical-align:middle;text-align:center;line-height:1.12;margin:0 .1em"><span style="display:block;border-bottom:3px solid currentColor;padding:0 .18em .06em">${a}</span><span style="display:block;padding:.06em .18em 0">${b}</span></span>`;
  const sb = (s) => `<sub style="font-size:.62em;line-height:0">${s}</sub>`;
  const T0 = 'T' + sb('0'), TH = '<span style="position:relative">T<span style="position:absolute;left:0;right:0;top:-.17em;line-height:1;text-align:center">ˆ</span></span>', NB = '<span style="letter-spacing:-.06em">||</span>';   // NB：範數（距離）的雙直線；TH：預測的行車時間 T 加帽號（分鐘），ŷ 只用在取對數之後的值
  const fx = (x, y, s, at, size = 46, st = '') => tx('p', x, y, s, at, `font-size:${size}px;font-weight:600;line-height:1.15;${st}`);
  const dim = 'color:var(--ink2);';
  const note = (x, y, s, at, st = '') => tx('sm', x, y, s, at, dim + st);
  const pc0 = (v) => R(v * 100) + '%';
  const PREP = DD.prep, ERR = DD.errors;

  // ============================================================ 3 原始資料的彙整與清理：原本多少、每一步怎麼做＋一筆樣本的例子
  {
    const Q = PREP.clean, GB = R(DL.bytes_total / 1e9), yi = R(ETL.trips_total / 1e8);
    let svg = '', html = sub(`高速公路局 TDCS M06A：車輛通過 ETC 門架的時間，共 ${fmt(DL.days)} 天、${GB} GB；另加政府辦公日曆`);
    // 右上角：車子通過 ETC 門架，說明資料從哪裡來
    const GX = 1540, GW = 260, GY = 206;
    svg += G.path([[GX + 62, 128], [GX + GW - 62, 128], [GX + GW - 14, GY], [GX + 14, GY]], { fill: C.asphalt, close: true, stroke: INK, w: 3 }) + [[0.5, 0.86, 0.98], [0.5, 0.5, 0.66]].map(([, a, b]) => G.line(GX + GW / 2, 128 + 78 * a, GX + GW / 2, 128 + 78 * b, { stroke: C.paint, w: 4 })).join('');
    svg += Rd.img('gantry', GX, 62, GW, 132) + Rd.rear('hero_rear', GX + 86, 188, 62) + Rd.rear('hatch_rear', GX + 174, 188, 62, 'off');
    const XB = 300, Y0 = 240, RH = 56, yp = R(Q.passages / 1e8);
    // 上半：原本多少、每一步怎麼做、剩幾筆
    const rows = [
      ['原始資料', '全國國道、所有車種，每一趟車通過各門架的時間', `${yi} 億趟`],
      ['篩選', `取 ${Q.routes} 條路線的小客車；一輛車每經過一個路段，記為一筆`, `${yp} 億筆`],
      ['彙整', '每個路段每 15 分鐘取行車時間中位數，再沿路線逐段相加', `${fmt(Q.cells)} 筆`],
      ['缺值', `門架異動、封閉施工、車輛不足 ${N.design.min_n} 輛的時段予以排除，不填補`, `－${fmt(Q.missing)} 筆`],
      ['異常值', `排除颱風、豪雨停班停課與車流異常偏低的 ${Q.off_days} 天`, `－${fmt(Q.off_rows)} 筆`],
      ['可用樣本', '併入辦公日曆的連假名稱、連假第幾天等欄位', `${fmt(Q.usable)} 筆`],
    ];
    rows.forEach(([a, b, c], i) => {
      const y = Y0 + i * RH, last = i === rows.length - 1, at = 0.3 + i * 0.12, red = last || /^－/.test(c);
      svg += G.line(LX, y + RH - 8, RX, y + RH - 8, { stroke: i >= rows.length - 2 ? INK : K.C.band, w: i >= rows.length - 2 ? 3 : 1.5 });
      html += tx('p', LX, y, a, at, 'font-weight:800') + tx('p', XB, y, b, at, 'font-size:30px;margin-top:2px') + tx('p', RX, last ? y - 3 : y, c, at, RT + `font-weight:800;${last ? 'font-size:40px;' : ''}${red ? 'color:var(--red);' : ''}`);
    });
    // 左下：一筆樣本怎麼彙整出來。每個路段的寬度＝它的中位數（分鐘），接起來就是這一趟
    const X = Q.example, ec = corr(X.code), eh = X.hour, YL = 602, S0 = LX, S1 = 900, sum = X.mins.reduce((a, b) => a + b, 0), ps = G.lin(0, sum, S0, S1), YS = 742, HS = 54;
    if (X.date !== DD.problem.date || X.code !== DD.problem.code || Math.max(...X.tt) > 240) console.error('清理頁：範例和上一頁不是同一趟，或超出圖的範圍');
    if (Q.cells !== 24 * Q.days * Q.routes || Q.cells - Q.missing - Q.off_rows !== Q.usable) console.error('清理頁：筆數算式對不起來');
    if (R(sum) !== R(X.tt[eh]) || X.mins.length !== X.segs) console.error(`清理頁：各路段相加 ${sum.toFixed(1)}，和樣本 ${X.tt[eh]} 對不起來`);
    html += tx('lab', LX, YL, `範例：${X.date.slice(0, 4)} 年春節${DD.problem.day_label}${D.clock(eh)}，${od(ec)}`, 0.9);
    html += note(LX, YL + 44, `${X.segs} 個路段，每段約 ${fmt(R(X.cars / X.segs / 100) * 100)} 輛小客車，各取中位數`, 0.9);
    let strip = '', t0 = 0;
    X.mins.forEach((m, i) => { strip += G.rect(ps(t0), YS, ps(t0 + m) - ps(t0), HS, { fill: i % 2 ? '#86cba9' : C.ok, stroke: '#ffffff', w: 2 }); if (m >= 4) html += tx('sm c', ps(t0 + m / 2), YS + 13, m.toFixed(1), 1.1, 'font-size:22px;font-weight:700'); t0 += m; });
    strip += G.rect(S0, YS, S1 - S0, HS, { fill: 'none', stroke: INK, w: 3 }) + Rd.car('hero_side', S1, YS - 3, 84);
    html += tx('sm', S0, YS - 38, od(ec).split('→')[0], 1.1, 'font-weight:700') + tx('sm', S1 - 100, YS - 38, od(ec).split('→')[1], 1.1, RT + 'font-weight:700');
    html += note(LX, YS + HS + 10, '每格為一個路段，寬度與數字為行車時間中位數（分鐘）', 1.1, 'font-size:24px');
    html += tx('key', LX, 862, `${X.mins[0].toFixed(1)} ＋ ${X.mins[1].toFixed(1)} ＋ … ＋ ${X.mins[X.segs - 1].toFixed(1)} ＝ ${E(R(sum))} 分鐘`, 1.4, 'font-size:40px');
    html += tx('sm', S1, 876, '一筆樣本', 1.4, RT + 'font-weight:700');
    // 右下：同一天 24 根長條就是 24 筆，再乘上天數和路線數
    const X0 = 1040, W = RX - X0, bw = W / 24, YB = 826, py = G.lin(0, 240, YB, YB - 160), xi = (h) => X0 + (h + 0.5) * bw;
    let bars = '';
    const ya = G.yAxis({ x0: X0, x1: X0 + W, ticks: [0, 100, 200], py, at: 0.9, size: 22 });
    X.tt.forEach((v, h) => { bars += G.rect(xi(h) - bw * 0.39, py(v), bw * 0.78, YB - py(v), { fill: h === eh ? C.jam : '#b4c0bb', rx: 3 }); });
    bars += G.line(X0, YB, X0 + W, YB, { w: 3 });
    svg += ya.svg + G.line(950, YL + 4, 950, 924, { stroke: K.C.band, w: 2 });
    html += ya.html + G.xTicks({ ticks: [0, 6, 12, 18, 23], px: xi, y: YB + 6, fmt: (v) => `${v} 時`, at: 0.9 });
    html += tx('lab', 990, YL, '同一天共 24 筆', 0.9) + tx('sm', RX, YL + 4, '每根長條為一個整點（分鐘）', 0.9, RT + dim);
    html += tx('sm c', xi(eh), py(X.tt[eh]) - 34, `${R(X.tt[eh])}`, 1.2, 'font-weight:800;color:var(--red)');
    html += tx('p', RX, 878, `24 筆 × ${fmt(Q.days)} 天 × ${Q.routes} 條路線 ＝ ${fmt(Q.cells)} 筆`, 1.5, RT + 'font-weight:800;font-size:34px');
    D.page({
      id: 'prep', title: '原始資料的彙整與清理', dur: 2.0, html: G.svg(svg, 0.3) + G.svg(bars, 0.9) + G.svg(strip, 1.0) + html,
      foot: `來源：tisvcloud.freeway.gov.tw（TDCS M06A，${ymd(`${DL.first_day.slice(0, 4)}-${DL.first_day.slice(4, 6)}-${DL.first_day.slice(6)}`)}～${ymd(N.design.last_day)}）；data.gov.tw 辦公日曆（資料集 14718）；一筆樣本為該小時內 4 個出發時刻的平均`,
      short: `資料來自高速公路局的 ETC 門架紀錄，共 ${yi} 億趟。取 ${Q.routes} 條路線的小客車，共 ${yp} 億筆；每個路段每 15 分鐘取中位數，再沿路線相加，例如${D.clock(eh)}台中到五股 ${R(sum)} 分鐘，就是一筆。`
        + `總共 ${Math.floor(Q.cells / 1e4)} 萬筆，扣掉缺值和颱風等異常日，剩 ${Math.floor(Q.usable / 1e4)} 萬筆。`,
    });
  }

  // ============================================================ 4 對數轉換與標準化
  {
    const Q = PREP.dist, sc = N.eda.scaling.knn_mae, none = sc['不縮放'], mm = sc['最小最大縮放'], std = sc['標準化（z 分數）'];
    if (!(Q.log.skew < Q.ratio.skew && Q.log.skew > 0.5)) console.error('對數頁：偏態沒有降低，或已經不是右偏，說法要改');
    if (!(std < none && std < mm)) console.error('對數頁：標準化不是誤差最低的，說法要改');
    const EX = PREP.pair.ex, e1 = EX.years[1], EN = rn(corr(EX.code).name), ffs = Object.values(Q.ff), xr = e1.tt.toFixed(1) / EX.ff.toFixed(1);
    if (EX.pos_key !== 'cny3' || e1.date !== DD.problem.date || Math.abs(DD.problem.tt[EX.hour] - e1.tt) > 0.1) console.error('對數頁：範例和問題頁不是同一個時段');
    if (xr.toFixed(2) !== e1.ratio.toFixed(2) || Math.log(xr).toFixed(2) !== e1.y.toFixed(2)) console.error('對數頁：照畫面的數字算不出範例的倍數');
    if (!(Q.scale.share > 0.9)) console.error('對數頁：不統一單位時，距離不是幾乎都由天數決定，說法要改');
    const binShare = (a, b) => R(Q.ratio.pct.reduce((q, v, i) => { const x = Q.ratio.lo + (i + 0.5) * Q.ratio.w; return q + (x >= a && x < b ? v : 0); }, 0));
    let svg = '', html = sub(`路線長短不同（不塞車時 ${R(Math.min(...ffs))}～${R(Math.max(...ffs))} 分鐘），先將行車時間換成「不塞車時的幾倍」，才能一起比較`);
    // 左：對數轉換
    const PA = 1110;
    html += tx('key', LX, 250, '對數轉換', 0.3, 'font-weight:800') + fx(LX + 220, 236, `y = ln ${fr('T', T0)}`, 0.4);
    html += note(LX + 520, 246, `T：行車時間`, 0.4) + note(LX + 520, 282, `${T0}：自由流，不塞車時的行車時間`, 0.4);
    html += tx('p', LX, 366, `<b style="font-weight:800">範例</b>　${EN.replace(/^國 \d /, '')}，${e1.date.slice(0, 4)} 年初四 ${EX.hour} 時：${e1.tt.toFixed(1)} 分 ÷ 不塞車時 ${EX.ff.toFixed(1)} 分 ＝ <b style="font-weight:800;color:var(--red)">${e1.ratio.toFixed(2)} 倍</b>`, 0.45, 'font-size:26px');
    const HY = 778, HH = 336, WD = 400;
    [[Q.ratio, LX + 50, '轉換前', [1, 1.5, 2, 2.5, 3, 3.5], (v) => `${v}`, `不塞車時的幾倍（T ÷ ${T0}）`, '#9aa7ad', e1.ratio, `範例 ${e1.ratio.toFixed(2)} 倍`], [Q.log, LX + 550, '轉換後', [0, 0.4, 0.8, 1.2], (v) => `${v}`, `取對數後：ln（T ÷ ${T0}）`, C.hero, e1.y, `範例 ${e1.y.toFixed(2)}`]].forEach(([q, x0, nm, ticks, f, ax, col, ev, et], k) => {
      const hi = q.lo + q.w * q.pct.length, px = G.lin(q.lo, hi, x0, x0 + WD), py = G.lin(0, 24, HY, HY - HH), at = 0.5 + k * 0.3;
      const ya = G.yAxis({ x0, x1: x0 + WD, ticks: [0, 10, 20], py, fmt: (v) => v + '%', at, size: 24 });
      svg += ya.svg;
      q.pct.forEach((v, i) => { if (v > 0) svg += G.rect(px(q.lo + i * q.w) + 0.8, py(v), px(q.lo + (i + 1) * q.w) - px(q.lo + i * q.w) - 1.6, HY - py(v), { fill: col }); });
      svg += G.line(x0, HY, x0 + WD, HY, { w: 3 }) + G.line(px(ev), HY, px(ev), HY - 58, { stroke: C.jam, w: 3 }) + G.dot(px(ev), HY - 58, 8, { fill: C.jam });
      html += tx('sm c', px(ev), HY - 104, et, at + 0.2, 'color:var(--red);font-weight:800');
      html += ya.html + G.xTicks({ ticks, px, y: HY + 8, fmt: f, at }) + tx('sm c', x0 + WD / 2, HY + 42, ax, at, dim);
      html += tx('lab', x0 + 130, HY - HH + 60, nm, at) + tx('p', x0 + 130, HY - HH + 108, `偏態係數 ${k ? E(q.skew.toFixed(2)) : `<b style="font-weight:800">${q.skew.toFixed(2)}</b>`}`, at);
    });
    html += tx('sm', LX, 866, `${binShare(0, CR)}% 的時段不到 ${CR} 倍，${binShare(JR, 99)}% 超過 ${JR} 倍；取對數可縮小極端值的差距`, 1.2) + tx('sm', LX, 902, '偏態係數為 0 時左右對稱，越大表示右側的極端值越多；轉換後仍為右偏', 1.2);
    // 右：標準化
    svg += G.line(PA + 12, 250, PA + 12, 920, { stroke: K.C.band, w: 2 });
    const PX = PA + 60;
    html += tx('key', PX, 250, '標準化', 0.6, 'font-weight:800') + fx(PX + 190, 236, `z = ${fr('x − μ', 'σ')}`, 0.7);
    html += note(PX + 450, 246, 'μ：平均數', 0.7) + note(PX + 450, 282, 'σ：標準差', 0.7);
    html += tx('p', PX, 358, `「距下一個假日幾天」為 ${Q.scale.min}～${Q.scale.max}，<br>「是否放假」為 0 或 1；不統一單位，<br>兩天的距離幾乎都由天數決定`, 0.8, 'font-size:29px');
    html += tx('lab', PX, 504, 'KNN 的平均絕對誤差（驗證資料）', 0.9);
    [['未處理', none, 0], ['最小最大縮放', mm, 0], ['標準化', std, 1]].forEach(([nm, v, on], i) => {
      const y = 556 + i * 78, x0 = PX + 180, PM = 42;
      svg += G.rect(x0, y, v * PM, 46, { fill: on ? C.hero : '#c3cbc8', rx: 4 });
      html += tx('sm', x0 - 14, y + 7, nm, 0.9 + i * 0.1, RT + (on ? 'font-weight:800' : '')) + tx('sm', x0 + v * PM + 12, y + 7, `${v.toFixed(2)} 分`, 0.9 + i * 0.1, on ? 'font-weight:800;color:var(--red)' : '');
    });
    svg += G.line(PX + 180, 546, PX + 180, 556 + 3 * 78 - 20, { w: 3 });
    html += tx('sm', PX, 822, '標準化套用於複迴歸、KNN，以及', 1.2) + tx('sm', PX, 858, 'k-means 分群後的型態預測', 1.2);
    D.page({
      id: 'log', title: '對數轉換與標準化', dur: 2.0, html: G.svg(svg, 0.4) + html,
      foot: `${SRC}；分布圖為 ${Q.until.slice(0, 4)} 年底以前連假日間 ${fmt(Q.n)} 筆，縱軸為占樣本的比例；最小最大縮放＝將數值換算到 0～1`,
      short: `路線有長有短，不塞車時最短 ${R(Math.min(...ffs))} 分鐘、最長 ${R(Math.max(...ffs))} 分鐘，不能直接比分鐘數，所以先換成「不塞車時的幾倍」。例如台中到五股，不塞車要 ${R(EX.ff)} 分鐘，初四${D.clock(EX.hour)}開了 ${R(e1.tt)} 分鐘，就是 ${e1.ratio.toFixed(2)} 倍。`
        + `再取對數，偏態係數從 ${Q.ratio.skew.toFixed(1)} 降到 ${Q.log.skew.toFixed(1)}，減少極端值的影響。日曆特徵有的是天數、有的只有 0 和 1，要先標準化、統一單位，KNN 的驗證誤差從 ${none.toFixed(2)} 降到 ${std.toFixed(2)} 分鐘。`,
    });
  }

  // ============================================================ 5 相關分析：去年和今年的同一個時段
  {
    const Q = PREP.pair, pt = FO.persist, a = R(pt.after_cong.pct), b = R(pt.after_free.pct);
    if (!(Q.r > 0.7 && Q.n === pt.after_cong.n + pt.after_free.n)) console.error('相關頁：r 不到 0.7，不能說高度正相關；或筆數對不上');
    const EX = Q.ex, [p0, p1] = EX.years, EN = rn(corr(EX.code).name);
    if (EX.pos_key !== 'cny3' || !(p0.ratio >= CR && p1.ratio >= CR)) console.error('相關頁：範例不是初四，或不是兩年都壅塞');
    let svg = '', html = sub('檢查去年壅塞的時段，今年是否仍然壅塞');
    const S = 566, X0 = 1160, Y1 = 856, lo = Math.log(0.95), hi = Math.log(3.6), px = (v) => G.lin(lo, hi, X0, X0 + S)(Math.log(v)), py = (v) => G.lin(lo, hi, Y1, Y1 - S)(Math.log(v));
    if (Q.dots.some(([x, y]) => Math.max(x, y) > 3.6)) console.error('相關頁：有點超出圖的範圍');
    svg += G.rect(px(CR), Y1 - S, X0 + S - px(CR), py(CR) - (Y1 - S), { fill: '#fae3df' });
    [1, 1.5, 2, 3].forEach((v) => {
      svg += G.line(X0, py(v), X0 + S, py(v), { stroke: K.C.band, w: 1.5 }) + G.line(px(v), Y1, px(v), Y1 - S, { stroke: K.C.band, w: 1.5 });
      html += tx('sm c', px(v), Y1 + 8, `${v} 倍`, 0.4, 'font-size:24px') + tx('sm', X0 - 14, py(v) - 16, `${v} 倍`, 0.4, RT + 'font-size:24px');
    });
    let dots = '';
    Q.dots.forEach(([x, y]) => { dots += `<circle cx="${px(x).toFixed(1)}" cy="${py(y).toFixed(1)}" r="4.2" fill="${x >= CR && y >= CR ? C.jam : '#5f6f78'}" fill-opacity="0.42"/>`; });
    svg += G.line(X0, Y1, X0 + S, Y1, { w: 3 }) + G.line(X0, Y1, X0, Y1 - S, { w: 3 });
    const cut = G.line(px(CR), Y1, px(CR), Y1 - S, { w: 2.5, dash: '9 7' }) + G.line(X0, py(CR), X0 + S, py(CR), { w: 2.5, dash: '9 7' });
    html += tx('sm c', X0 + S / 2, Y1 + 42, '去年：不塞車時的幾倍', 0.4, dim) + tx('sm', X0 - 104, Y1 - S / 2 - 18, '今年：不塞車時的幾倍', 0.4, dim + 'transform:translateX(-50%) rotate(-90deg)');
    html += tx('sm', X0 + S + 10, py(CR) - 18, `${CR} 倍`, 0.9) + tx('sm', px(CR) + 16, Y1 - S + 12, '兩年皆壅塞', 0.9, 'color:var(--red);font-weight:800');
    html += note(X0, 238, `一點為一個時段，${fmt(Q.n)} 個時段的相關係數為 ${Q.r.toFixed(2)}`, 0.5);
    const mark = G.dot(px(p0.ratio), py(p1.ratio), 13, { fill: C.jam, stroke: '#ffffff', w: 4 });
    html += tx('sm', px(p0.ratio) + 22, py(p1.ratio) - 18, '範例', 1.0, 'font-weight:800;background:#fae3df;padding:0 4px');
    // 左：先看一個例子，再看全部的比例，最後才是相關係數
    html += tx('lab', LX, 244, `範例：${EN}，春節初四 ${EX.hour} 時`, 0.4);
    [['不塞車時', EX.ff, '#c3cbc8', ''], [`去年 ${p0.date.slice(0, 4)}`, p0.tt, '#e8a29b', `${p0.ratio.toFixed(2)} 倍`], [`今年 ${p1.date.slice(0, 4)}`, p1.tt, C.jam, `${p1.ratio.toFixed(2)} 倍`]].forEach(([nm, v, col, x], i) => {
      const y = 298 + i * 46, x0 = LX + 160, w = v * 2.15, at = 0.5 + i * 0.12;
      svg += G.rect(x0, y, w, 34, { fill: col, rx: 3 });
      html += tx('p', LX, y - 3, nm, at, 'font-size:28px') + tx('p', x0 + w + 14, y - 3, `${v.toFixed(1)} 分${x ? `，<b style="font-weight:800">${x}</b>` : ''}`, at, 'font-size:28px');
    });
    html += tx('key', LX, 450, `去年壅塞的時段，今年 ${E(a + '%')} 仍然壅塞`, 1.0);
    html += tx('key', LX, 530, `去年未壅塞的時段，今年 ${E(b + '%')} 壅塞`, 1.1);
    svg += G.line(LX, 612, 1000, 612, { stroke: K.C.band, w: 2 });
    html += fx(LX, 628, `r = ${fr('Cov(x, y)', `σ${sb('x')} σ${sb('y')}`)} = ${E(Q.r.toFixed(2))}`, 1.2, 38);
    html += tx('sm', LX + 420, 644, '相關係數 r 介於 −1 與 1，越接近 1，', 1.2) + tx('sm', LX + 420, 682, '兩年同增同減的程度越高', 1.2);
    html += tx('p', LX, 746, '<b style="font-weight:800">解讀</b>　返鄉與收假的日期固定，出門時間也相近', 1.3, 'font-size:30px');
    html += tx('p', LX, 796, '<b style="font-weight:800">應用</b>　將歷年同時段的中位數作為模型特徵', 1.4, 'font-size:30px');
    html += tx('p', LX, 846, '<b style="font-weight:800">限制</b>　相關性不代表因果關係', 1.5, 'font-size:30px');
    D.page({
      id: 'eda-pct', title: '前後兩年同時段的相關分析', dur: 2.0, html: G.svg(svg, 0.4) + G.svg(dots, 0.6) + G.svg(cut + mark, 0.9) + html,
      foot: `${FO.until.slice(0, 4)} 年底以前的資料，圖上隨機抽樣 ${fmt(Q.dots.length)} 個；同一時段＝同路線、同連假的同一天、同一小時；壅塞＝不塞車時的 ${CR} 倍以上；x、y 為兩年的倍數取對數`,
      short: `接著檢查去年壅塞的時段，今年是不是仍然壅塞。同樣是初四${D.clock(EX.hour)}、台中到五股，${p0.date.slice(0, 4)} 年開了 ${R(p0.tt)} 分鐘，${p1.date.slice(0, 4)} 年開了 ${R(p1.tt)} 分鐘，兩年都是不塞車時的 ${Math.floor(Math.min(p0.ratio, p1.ratio))} 倍以上。`
        + `把全部時段放在一起看，去年壅塞的，今年 ${a}% 仍然壅塞；去年沒有壅塞的，今年只有 ${b}% 壅塞。相關係數 ${Q.r.toFixed(2)}，屬於高度正相關。因為返鄉和收假的日期固定，所以把歷年中位數放進模型。`,
    });
  }

  // ============================================================ 6 相關分析：8 條路線之間，每天的壅塞程度
  {
    const Q = PREP.routes, S13 = ['N1_TPE_TXG', 'N3_TPE_TXG', 'N1_TPE_KHH'], N13 = ['N1_TXG_TPE', 'N3_TXG_TPE', 'N1_KHH_TPE'], S5 = 'N5_TPE_ILA', N5 = 'N5_ILA_TPE';
    const CD = [...S13, S5, ...N13, N5], v = (a, b) => Q.corr[a][b], isS = (c) => c === S5 || S13.includes(c), f2 = (x) => x.toFixed(2).replace('-', '−');
    // 三組範圍：同方向的國 1／國 3、國 5 和同方向的國 1／國 3、反方向
    const KIND = (a, b) => (a === b ? null : isS(a) !== isS(b) ? 'opp' : a === S5 || b === S5 || a === N5 || b === N5 ? 'n5' : 'same');
    const span = (k) => { const L = []; CD.forEach((a) => CD.forEach((b) => { if (KIND(a, b) === k) L.push(v(a, b)); })); return [Math.min(...L), Math.max(...L)]; };
    const sm = span('same'), n5 = span('n5'), op = span('opp'), A0 = 'N1_TPE_TXG', B0 = 'N3_TPE_TXG', C0 = 'N1_TXG_TPE';
    const wk = (c) => Q.weekday[c].indexOf(Math.max(...Q.weekday[c])), WD = '一二三四五六日';
    if (CD.length !== T.corridors.length || Q.codes.some((c) => !CD.includes(c))) console.error('路線相關頁：路線和資料對不上');
    if (!(sm[0] > 0.7 && sm[0] > n5[1] && sm[0] > op[1])) console.error('路線相關頁：同方向的國 1、國 3 不是最高的一組，說法要改');
    if (!(wk(A0) === 4 && wk(S5) === 5)) console.error('路線相關頁：國 1、國 5 南下最壅塞的星期和寫的不同');
    if (!(FO.S.first.pct > 5 * FO.N.first.pct && FO.N.last.pct > 5 * FO.S.last.pct)) console.error('路線相關頁：連假頭尾的方向差異和寫的不同');
    let svg = '', cells = '', html = sub(`比較 ${CD.length} 條路線每一天的壅塞程度：各取 6～21 時的平均，兩條一組計算等級相關係數`);
    // 左：相關係數矩陣。南下、北上之間留一道縫，四塊一眼分得出來
    const X0 = 352, Y0 = 356, W = 78, H = 61, GAP = 10, cx = (i) => X0 + i * W + (i > 3 ? GAP : 0), cy = (i) => Y0 + i * H + (i > 3 ? GAP : 0);
    const mix = (t) => { const p = [238, 243, 248], q = [28, 86, 145], k = Math.max(0, Math.min(1, t)); return `rgb(${p.map((c, i) => R(c + (q[i] - c) * k)).join(',')})`; };
    const no = (c) => corr(c).name.split(' ')[0].replace('國', '國 '), ends = (c) => od(corr(c)).split('→');
    CD.forEach((a, i) => {
      html += tx('sm', X0 - 14, cy(i) + H / 2 - 17, rn(corr(a).name), 0.4, RT);
      html += tx('sm c', cx(i) + W / 2, Y0 - 70, no(a), 0.4, 'font-size:24px;' + dim) + tx('sm c', cx(i) + W / 2, Y0 - 38, isS(a) ? ends(a)[1] : ends(a)[0], 0.4, 'font-size:24px');
      CD.forEach((b, j) => {
        const x = v(a, b);
        cells += G.rect(cx(j) + 1.5, cy(i) + 1.5, W - 3, H - 3, { fill: mix(x), rx: 4 });
        html += tx('sm c', cx(j) + W / 2, cy(i) + H / 2 - 17, a === b ? '1' : f2(x), 0.6 + (i + j) * 0.03, `font-weight:${KIND(a, b) === 'same' ? 800 : 500};${x > 0.62 ? 'color:#ffffff' : ''}`);
      });
    });
    [['往台中、高雄、宜蘭', 0], ['往台北', 4]].forEach(([s, i]) => { html += tx('lab c', cx(i) + 2 * W, Y0 - 114, `${i ? '回程' : '返鄉'}，${s}`, 0.4, 'font-size:26px'); });
    // 色階
    const YL = cy(7) + H + 22;
    for (let i = 0; i < 50; i++) cells += G.rect(X0 + i * 4, YL, 4.6, 20, { fill: mix(i / 49) });
    html += tx('sm', X0 - 14, YL - 7, '0', 0.8, RT + 'font-size:24px') + tx('sm', X0 + 212, YL - 7, '1', 0.8, 'font-size:24px') + note(X0 + 260, YL - 7, '對角線為同一條路線，必為 1', 0.8, 'font-size:24px');
    // 右：怎麼算、三組怎麼看
    const PX = 1066, TX = PX + 104;
    html += fx(PX, 238, `ρ = r（R${sb('x')}, R${sb('y')}）`, 0.5, 46) + note(PX + 330, 252, `R：${fmt(Q.days)} 天依壅塞程度的名次`, 0.5);
    html += tx('p', PX, 314, '介於 −1 與 1，越接近 1，兩條路線同增同減的程度越高', 0.6, 'font-size:28px');
    // 小地圖：這一列在說矩陣的哪幾格
    const mini = (y, k) => { let s = ''; CD.forEach((a, i) => CD.forEach((b, j) => { s += G.rect(PX + j * 10 + (j > 3 ? 3 : 0), y + i * 10 + (i > 3 ? 3 : 0), 8.6, 8.6, { fill: KIND(a, b) === k ? '#1c5691' : '#dfe4e2' }); })); return s; };
    const pcT = pc0(Q.top_q), row = (y, k, nm, rg, l1, l2, at) => {
      svg += mini(y + 6, k);
      html += tx('lab', TX, y, nm, at, 'font-size:34px;font-weight:800') + tx('lab', RX, y - 2, `${f2(rg[0])}～${f2(rg[1])}`, at, RT + 'font-size:38px;font-weight:800;color:var(--red)');
      html += tx('sm', TX, y + 48, l1, at) + tx('sm', TX, y + 82, l2, at);
    };
    row(382, 'same', '國 1 與國 3 同方向', sm, `${rn(corr(A0).name)}最壅塞的 ${pcT} 日子中，`, `${rn(corr(B0).name)}有 <b style="font-weight:800;color:var(--red)">${pc0(Q.both[A0][B0])}</b> 同為最壅塞的 ${pcT}`, 0.9);
    row(520, 'n5', '國 5 與同方向路線', n5, `各日平均，國 1 往台中以週${WD[wk(A0)]}最壅塞，`, `國 5 往頭城則以週${WD[wk(S5)]}最壅塞`, 1.1);
    row(658, 'opp', '反方向', op, `${rn(corr(A0).name)}最壅塞的 ${pcT} 日子中，`, `${rn(corr(C0).name)}僅 <b style="font-weight:800;color:var(--red)">${pc0(Q.both[A0][C0])}</b> 同為最壅塞的 ${pcT}`, 1.3);
    svg += G.line(PX, 790, RX, 790, { stroke: K.C.band, w: 2 });
    html += tx('p', PX, 806, `<b style="font-weight:800">解讀</b>　連假第一天南下 ${R(FO.S.first.pct)}% 時段壅塞，北上僅 ${R(FO.N.first.pct)}%`, 1.5, 'font-size:28px');
    html += tx('p', PX, 856, `<b style="font-weight:800">應用</b>　合併 ${CD.length} 條路線訓練 LightGBM，並以路線為特徵`, 1.6, 'font-size:28px');
    D.page({
      id: 'eda-route', title: '不同路線之間的相關分析', dur: 2.2, html: G.svg(cells, 0.4) + G.svg(svg, 0.8) + html,
      foot: `${SRC}；${Q.until.slice(0, 4)} 年底以前 ${CD.length} 條路線皆有資料的 ${fmt(Q.days)} 天，最壅塞的 ${pcT} 為 ${Q.top_n} 天；兩條路線無關時，重疊比例約為 ${pcT}`,
      short: `${CD.length} 條路線中，國 1 和國 3 同方向的相關係數 ${sm[0].toFixed(2)} 以上，通常同一天壅塞；反方向最低是負 ${Math.abs(op[0]).toFixed(2)}，因為連假開始壅塞的是南下，收假是北上。`
        + '所以合併訓練，並加入路線特徵。',
    });
  }

  let KMN = {};   // 群的名稱和顏色，k-means 預測頁也用
  // ============================================================ 7 k-means：把每天的 24 小時曲線分成幾種型態
  {
    const Q = PREP.kmeans, c = corr(Q.route), g = Object.fromEntries(Q.groups.map((x) => [x.k, x])), sum = (v, L) => L.reduce((q, i) => q + v[i], 0);
    const pk = (x) => x.curve.indexOf(Math.max(...x.curve)), top = (x) => Math.max(...x.curve);
    // 名稱照資料取：share 是「這一群有多少比例符合名稱」，不到一半就不能這樣叫
    const NAMED = [
      { x: g[3], nm: '連假上午壅塞', col: C.jam, what: '為連假', share: (x) => x.hol / x.n, ok: (x) => pk(x) < 12 && top(x) >= CR },
      { x: g[4], nm: '週六上午壅塞', col: '#e8a317', what: '為週六', share: (x) => x.wd[5] / x.n, ok: (x) => pk(x) < 12 && top(x) >= CR },
      { x: g[6], nm: '週五下午壅塞', col: '#8e3f8f', what: '為週五', share: (x) => x.wd[4] / x.n, ok: (x) => pk(x) >= 12 && top(x) >= CR },
      { x: g[0], nm: '平日通勤車流', col: '#2f80c9', what: '為週一至週四', share: (x) => sum(x.wd, [0, 1, 2, 3]) / x.n, ok: (x) => pk(x) >= 7 && pk(x) <= 9 },
      { x: g[9], nm: '全日順暢', col: '#57b894', what: '為週日或連假', share: null, ok: (x) => top(x) < CR },
    ];
    NAMED.forEach((m) => { if (!m.ok(m.x) || (m.share && m.share(m.x) < 0.5)) console.error(`分群頁：「${m.nm}」和資料不符，名稱要改`); });
    KMN = Object.fromEntries(NAMED.map((m) => [m.x.k, { nm: m.nm, col: m.col }]));
    const col = Object.fromEntries(NAMED.map((m) => [m.x.k, m.col])), GREY = '#b9c1be', rest = Q.n - NAMED.reduce((q, m) => q + m.x.n, 0);
    const ks = Object.entries(Q.mae_by_k).map(([k, v]) => [+k, v]), best = ks.reduce((p, q) => (q[1] < p[1] ? q : p));
    if (best[0] !== Q.k) console.error('分群頁：驗證誤差最低的群數不是採用的群數');
    let svg = '', html = sub(`每一天以 24 個整點的行車時間表示，歸入距離最近的群中心，中心再移到該群的平均，重複至穩定`);
    html += fx(LX, 244, `min Σ${sb('k')} Σ${sb('x∈C<sub style="font-size:.8em">k</sub>')} ${NB} x − μ${sb('k')} ${NB}<sup style="font-size:.62em;line-height:0">2</sup>`, 0.3, 44);
    html += note(LX + 480, 238, `x：一天的 24 小時曲線（取對數）`, 0.3) + note(LX + 480, 274, `μ${sb('k')}：第 k 群的中心`, 0.3);
    html += tx('p', 1010, 236, `群數 K ＝ ${E(Q.k)}，由驗證誤差選出`, 0.4, 'font-weight:700') + note(1010, 286, `K ＝ ${ks[0][0]} 時 ${ks[0][1].toFixed(2)} 分，K ＝ ${Q.k} 時 ${best[1].toFixed(2)} 分，K ＝ ${ks[ks.length - 1][0]} 時 ${ks[ks.length - 1][1].toFixed(2)} 分`, 0.4);
    // 左：群中心的 24 小時曲線
    const X0 = 190, X1 = 900, Y0 = 760, YT = 400, px = G.lin(0, 23, X0, X1), py = G.lin(1, 2.2, Y0, YT);
    const ya = G.yAxis({ x0: X0, x1: X1, ticks: [1, 1.4, 1.8, 2.2], py, fmt: (v) => v.toFixed(1), at: 0.5 });
    svg += ya.svg + G.line(X0, Y0, X1, Y0, { w: 3 });
    html += tx('lab', LX, 344, '各群中心的 24 小時曲線', 0.5) + note(LX + 380, 348, '縱軸：不塞車時的幾倍', 0.5) + ya.html + G.xTicks({ ticks: [0, 4, 8, 12, 16, 20], px, y: Y0 + 18, fmt: (v) => `${v} 時`, at: 0.5 });
    let lines = '';
    NAMED.slice().reverse().forEach((m) => { lines += G.path(m.x.curve.map((v, h) => [px(h), py(v)]), { stroke: m.col, w: 6 }); });
    // 右：上午 × 下午，每點一天
    const SX = 1090, SW = 700, SY = 760, SH = 360, gx = (v) => G.lin(Math.log(1), Math.log(2.6), SX, SX + SW)(Math.log(v)), gy = (v) => G.lin(Math.log(1), Math.log(2.6), SY, SY - SH)(Math.log(v));
    if (Q.dots.some(([a, b]) => Math.max(a, b) > 2.6)) console.error('分群頁：有點超出圖的範圍');
    [1, 1.5, 2, 2.5].forEach((v) => {
      svg += G.line(SX, gy(v), SX + SW, gy(v), { stroke: K.C.band, w: 1.5 }) + G.line(gx(v), SY, gx(v), SY - SH, { stroke: K.C.band, w: 1.5 });
      html += tx('sm c', gx(v), SY + 18, v.toFixed(1), 0.7, 'font-size:24px') + tx('sm', SX - 14, gy(v) - 16, v.toFixed(1), 0.7, RT + 'font-size:24px');
    });
    svg += G.line(SX, SY, SX + SW, SY, { w: 3 }) + G.line(SX, SY, SX, SY - SH, { w: 3 });
    html += tx('lab', 1010, 344, '每日分群結果', 0.7) + note(1010 + 210, 348, '每點為一天；橫軸：上午平均，縱軸：下午平均', 0.7);
    let dots = '';
    Q.dots.forEach(([a, b, k]) => { dots += `<circle cx="${gx(a).toFixed(1)}" cy="${gy(b).toFixed(1)}" r="4.6" fill="${col[k] || GREY}" fill-opacity="0.6"/>`; });
    NAMED.forEach((m) => { dots += G.dot(gx(m.x.am), gy(m.x.pm), 13, { fill: m.col, stroke: '#ffffff', w: 4 }); });
    // 下：圖例，兩張圖共用
    const LX5 = [120, 440, 768, 1096, 1500];
    NAMED.forEach((m, i) => {
      const x = LX5[i];
      svg += G.rect(x, 836, 26, 26, { fill: m.col, rx: 5 });
      html += tx('sm', x + 38, 832, m.nm, 1.0 + i * 0.08, 'font-weight:800') + note(x + 38, 868, `${m.x.n} 天${m.share ? `，${pc0(m.share(m.x))} ${m.what}` : ''}`, 1.0 + i * 0.08, 'font-size:24px');
    });
    html += note(LX, 914, `灰點為其餘 ${Q.k - NAMED.length} 群，共 ${rest} 天；大圓點為群中心`, 1.3, 'font-size:24px');
    const H3 = g[3];
    D.page({
      id: 'kmeans', title: '以 k-means 區分每日壅塞型態', dur: 2.2, html: G.svg(svg, 0.4) + G.svg(lines, 0.6) + G.svg(dots, 0.8) + html,
      foot: `${rn(c.name)} ${fmt(Q.n)} 天，分群使用 8 條路線共 ${fmt(Q.n_all)} 天；以 24 小時曲線分群，散布圖只呈現上午和下午的平均，因此各群會有重疊`.replace('8 條', `${T.corridors.length} 條`),
      short: `接著用 k-means 分群，把每一天的 24 小時曲線歸入最近的中心，再更新中心，直到穩定，共 ${Q.k} 群。`
        + `例如紅色這群，${pc0(H3.hol / H3.n)} 是連假，${D.clock(pk(H3))}的行車時間是不塞車時的 ${top(H3).toFixed(0)} 倍。`,
    });
  }

  // ============================================================ 8 五種預測模型的公式
  {
    const V8 = DD.vote, got = (m) => V8.members.find((x) => x.model === m).tt, P5 = N.params, rb = P5.M1b_ridge.best, kb = P5.M2_knn.best, cb = P5.M3_kmeans.best, lc = P5.M4_lgbm.final_cfg;
    if (!(kb.weights === 'distance' && kb.scaling === 'standard' && cb.soft && cb.k === PREP.kmeans.k && lc.variant === 'resid')) console.error('公式頁：模型的設定變了，公式要改');
    let svg = '', html = sub('模型預測的 y 是「不塞車時的幾倍」取對數後的值，預測完再換算回分鐘');
    html += fx(LX, 248, `y = ln(T ÷ ${T0})`, 0.3, 42) + tx('p', LX + 330, 254, '換算回分鐘', 0.3, dim) + fx(LX + 520, 248, `${TH} = ${T0} · e<sup style="font-size:.66em;line-height:0">ŷ</sup>`, 0.3, 42) + note(LX + 780, 262, `T：行車時間；${T0}：自由流，不塞車時的行車時間`, 0.3);
    const XF = 370, XN = 790, XS = 1500, YH = 316, Y0 = 376, RH = 106, sq = '<sup style="font-size:.62em;line-height:0">2</sup>';
    html += tx('sm', LX, YH, '模型', 0.5, dim) + tx('sm', XF, YH, '預測公式', 0.5, dim) + tx('sm', XN, YH, '符號說明', 0.5, dim) + tx('sm', XS, YH, '設定', 0.5, RT + dim)
      + tx('sm', RX, YH - 36, `範例：初二 10 時`, 0.5, RT + 'font-weight:800').replace('初二 10', `${V8.day_label} ${V8.hour}`) + tx('sm', RX, YH, rn(corr(V8.code).name), 0.5, RT + dim);
    svg += G.line(LX, Y0 - 14, RX, Y0 - 14, { w: 3 });
    [['查表法', '歷史中位數', [`ŷ = median { y${sb('i')} }`], [`y${sb('i')}：往年同路線、同假期位置、同一小時的 y`, '假期位置：例如初四、連假前一天'], '無', 'B1_lookup'],
      ['複迴歸', '線性模型', [`ŷ = β${sb('0')} + Σ${sb('j')} β${sb('j')} z${sb('j')}`, `min Σ (y − ŷ)${sq} + α Σ${sb('j')} β${sb('j')}${sq}`], [`z${sb('j')}：標準化後的特徵；β${sb('j')}：迴歸係數`, 'α：限制係數大小，降低過度擬合'], `α ＝ ${rb.alpha}`, 'M1b_ridge'],
      ['KNN', '相似日期加權平均', [`ŷ = ${fr(`Σ${sb('i')} w${sb('i')} y${sb('i')}`, `Σ${sb('i')} w${sb('i')}`)}<span style="margin-left:1.1em">w${sb('i')} = ${fr('1', `d${sb('i')}`)}</span>`], [`y${sb('i')}：特徵最相似的 K 天，同一小時的 y`, `d${sb('i')}：兩天的特徵距離，距離越近權重越大`], `K ＝ ${kb.k} 天`, 'M2_knn'],
      ['k-means', '依壅塞型態分群', [`ŷ = Σ${sb('k')} p${sb('k')} μ${sb('k')}`], [`μ${sb('k')}：第 k 群的平均曲線`, `p${sb('k')}：屬於第 k 群的機率，由邏輯斯迴歸求得`], `K ＝ ${cb.k} 群`, 'M3_kmeans'],
      ['LightGBM', '梯度提升決策樹', [`ŷ = F${sb('0')} + η Σ${sb('m')} h${sb('m')}(x)`], [`F${sb('0')}：歷史中位數；h${sb('m')}：第 m 棵決策樹`, `η：學習率 ${lc.learning_rate}，每棵樹修正的幅度`], `${lc.n_estimators} 棵樹`, 'M4_lgbm'],
    ].forEach(([nm, how, f, nt, set, id], i) => {
      const y = Y0 + i * RH, at = 0.6 + i * 0.15;
      html += tx('p', LX, y + 8, nm, at, 'font-weight:800') + note(LX, y + 52, how, at, 'font-size:24px');
      if (f.length === 2) html += fx(XF, y - 1, f[0], at, 36) + fx(XF, y + 46, f[1], at, 32);
      else html += fx(XF, y + (/display:block/.test(f[0]) ? 2 : 24), f[0], at, /display:block/.test(f[0]) ? 34 : 38);
      nt.forEach((s, j) => { html += tx('sm', XN, y + 8 + j * 40, s, at, 'font-size:25px'); });
      html += tx('p', XS, y + 24, set, at, RT) + tx('p', RX, y + 24, `${got(id).toFixed(1)} 分`, at + 0.1, RT + 'font-weight:800');
      if (i < 4) svg += G.line(LX, y + RH - 11, RX, y + RH - 11, { stroke: K.C.band, w: 1.5 });
    });
    D.page({
      id: 'formulas', title: '五種預測模型的公式', dur: 2.2, html: G.svg(svg, 0.4) + html,
      foot: `範例為 ${FY} 年春節；設定由驗證誤差選出；標準化＝將各特徵統一單位；複迴歸為每條路線、每小時各一條方程式，共 ${T.corridors.length * 24} 條；查表法和複迴歸各有多個版本，列出主要的一種`,
      short: `接下來說明五種預測模型，公式都列在這張表。每個模型預測的 y，就是前面說的「不塞車時的幾倍」取對數後的值，預測完再換算回分鐘。`
        + `後面用同一個範例，${V8.day_label}${D.clock(V8.hour)}、五股到台中，逐一說明每個模型怎麼算。`,
    });
  }

  // ============================================================ 9～13 每個模型各一頁：公式、做法、同一個範例怎麼算出來
  // 範例和加權平均頁同一格（DD.vote）；每一步由 build_data.py 的 model_steps() 照公式重算，和系統存的預測不一致就停
  const ST = DD.steps, SA = ST.hour, CNM = rn(corr(ST.code).name), EXN = `${FY} 年春節${ST.day_label} ${SA} 時，${CNM}`, m1 = (v) => v.toFixed(1);
  if (ST.date !== DD.vote.date || ST.hour !== DD.vote.hour || ST.code !== DD.vote.code) console.error('模型頁：範例和加權平均頁不是同一格');
  const posOf = (k) => { const v = +k.replace('cny', ''); return v < 0 ? (v === -1 ? '除夕' : '小年夜') : '初' + '一二三四五六七八'[v]; };
  const YB3 = 806;   // 下面三行：範例、解讀、限制
  const three = (rows) => rows.map(([k, v], i) => tx('p', LX, YB3 + i * 46, `<b style="font-weight:800">${k}</b>　${v}`, 1.3 + i * 0.15, 'font-size:29px')).join('');
  // 24 小時曲線：lines＝[{v, col, w, op}]，直線標出範例的時刻
  const day24 = (X0, X1, Y0, Y1, lines, at) => {
    const hi = Math.ceil(Math.max(...lines.flatMap((l) => l.v)) / 40) * 40, px = G.lin(0, 23, X0, X1), py = G.lin(60, hi, Y0, Y1), ticks = [];
    for (let v = 80; v <= hi; v += 40) ticks.push(v);
    const ya = G.yAxis({ x0: X0, x1: X1, ticks, py, at });
    const s = ya.svg + G.line(X0, Y0, X1, Y0, { w: 3 }) + G.line(px(SA), Y0, px(SA), Y1 - 6, { w: 2.5, dash: '7 7', stroke: C.jam });
    const c = lines.map((l) => G.path(l.v.map((v, h) => [px(h), py(v)]), { stroke: l.col, w: l.w, op: l.op })).join('');
    return { s, c, px, py, h: ya.html + G.xTicks({ ticks: [0, 4, 8, 12, 16, 20], px, y: Y0 + 10, fmt: (v) => `${v} 時`, at }) + tx('sm c', px(SA), Y1 - 40, `${SA} 時`, at, 'font-weight:800;color:var(--red)') };
  };
  const pale = (hex, t) => { const n = parseInt(hex.slice(1), 16); return `rgb(${[n >> 16, (n >> 8) & 255, n & 255].map((c) => R(255 + (c - 255) * t)).join(',')})`; };

  // ------------------------------------------------------------ 9 查表法
  {
    const Q = ST.lookup, L = Q.years.map((y) => ({ ...y, x: y.tt[y.hours.indexOf(SA)] })).sort((a, b) => a.x - b.x), mid = L[(L.length - 1) / 2], sv = (m) => N.eval.scores_valid.find((x) => x.model === m).mae;
    if (L.length % 2 === 0 || Math.abs(mid.x - ST.ff * Math.exp(Q.y)) > 0.02) console.error('查表法頁：中位數不是中間那一筆');
    if (posOf(Q.key) !== ST.day_label || !(sv('B1_lookup') < sv('B1_lookup_naive'))) console.error('查表法頁：假期位置或農曆對齊的說法要改');
    let svg = '', html = sub('找出往年同路線、同假期位置、同一小時的紀錄，取中位數作為預測');
    html += fx(LX, 246, `ŷ = median { y${sb('1')}, y${sb('2')}, …, y${sb('n')} }`, 0.3, 46) + note(LX + 620, 240, `y${sb('i')}：往年同一時段的行車時間，取對數後的值`, 0.3) + note(LX + 620, 276, '假期位置：春節以距離初一的天數對齊，其他連假以連假的第幾天對齊', 0.3);
    const K1 = day24(190, 960, 734, 408, [...L.map((y) => ({ v: y.tt, col: '#b4bcc1', w: 4 })), { v: Q.curve, col: INK, w: 7 }], 0.5);
    svg += K1.s;
    html += tx('lab', LX, 332, `歷年${ST.day_label}的 24 小時行車時間`, 0.5) + K1.h;
    const lg = G.legend([{ kind: 'line', color: '#b4bcc1', label: `各年${ST.day_label}` }, { kind: 'line', color: INK, label: '中位數' }], 640, 338, 0.6, 24);
    // 右：五筆由小到大，中間那筆
    const PX = 1070, BX = 1310, w = G.lin(0, 200, 0, 400), Y1 = 398, H = 70;
    html += tx('lab', PX, 332, `${SA} 時的 ${L.length} 筆紀錄，由小到大排列`, 0.7);
    L.forEach((y, i) => {
      const b = y === mid, yy = Y1 + i * H, at = 0.8 + i * 0.12, d = y.date.split('-').map(Number);
      svg += G.rect(BX, yy, w(y.x), 44, { fill: b ? C.jam : '#c3cacb', rx: 4 });
      html += tx('p', PX, yy + 2, `${d[0]} 年`, at, `font-weight:${b ? 800 : 500}`) + note(PX + 130, yy + 7, `${d[1]}/${d[2]}`, at) + tx('p', BX + w(y.x) + 14, yy + 2, `${m1(y.x)} 分`, at, b ? 'font-weight:800;color:var(--red)' : '');
      if (b) html += tx('sm', BX + 14, yy + 6, '中位數', at, 'color:#ffffff;font-weight:800');
    });
    html += three([['範例', `${EXN}，預測為 ${E(m1(mid.x))} 分鐘`],
      ['解讀', `春節的國曆日期每年不同；改以農曆對齊後，驗證誤差由 ${sv('B1_lookup_naive').toFixed(2)} 分降為 ${sv('B1_lookup').toFixed(2)} 分`],
      ['限制', `每個時段只有 ${L.length} 筆往年紀錄，且未考慮當天是星期幾`]]);
    D.page({
      id: 'm-lookup', title: '以查表法預測行車時間', dur: 2.2, html: G.svg(svg + lg.svg, 0.4) + G.svg(K1.c, 0.7) + html + lg.html,
      foot: '取對數前先換成不塞車時的幾倍，圖中已換算為分鐘；系統另採用兩種查表版本：以連假的第幾天對齊，以及依近期壅塞水準調整',
      short: `第一種是查表法，找出往年同路線、同假期位置、同一小時的紀錄，取中位數。以初二早上 ${SA} 點五股到台中為例，過去 ${L.length} 年的初二分別是 ${R(L[0].x)} 到 ${R(L[L.length - 1].x)} 分鐘，中位數 ${R(mid.x)} 分鐘就是預測值。`
        + `春節要用農曆對齊，驗證誤差才會從 ${sv('B1_lookup_naive').toFixed(1)} 分降到 ${sv('B1_lookup').toFixed(1)} 分。`,
    });
  }

  // ------------------------------------------------------------ 10 複迴歸
  {
    const Q = ST.ridge, best = N.params.M1b_ridge.best, NAME = { 'key:cny1': ST.day_label, cny_core: '春節期間', in_hol: '連假期間', is_off: '放假日' }, nEq = T.corridors.length * 24;
    if (Q.items.some((x) => !NAME[x.key]) || Q.items[0].key !== 'key:cny1' || Q.items.some((x) => x.v <= 0) || Q.rest <= 0) console.error('複迴歸頁：影響最大的特徵變了，名稱和說法要改');
    const f3 = (v) => v.toFixed(3), sq = '<sup style="font-size:.62em;line-height:0">2</sup>';
    const S = [Q.b0, ...Q.items.map((x) => x.v)], tot = +f3(Q.y), rest = Q.rest;
    if (Math.abs(S.reduce((a, b) => a + b, rest) - Q.y) > 0.0005) console.error('複迴歸頁：各項加起來不是合計');
    let svg = '', html = sub(`每個特徵乘上係數後相加；每條路線、每小時各訓練一條方程式，共 ${nEq} 條`);
    html += fx(LX, 246, `ŷ = β${sb('0')} + Σ${sb('j')} β${sb('j')} z${sb('j')}`, 0.3, 46) + note(LX + 400, 240, `z${sb('j')}：標準化（統一單位）後的特徵`, 0.3) + note(LX + 400, 276, `β${sb('j')}：迴歸係數，正值使行車時間增加`, 0.3);
    html += fx(1010, 246, `min Σ (y − ŷ)${sq} + α Σ${sb('j')} β${sb('j')}${sq}`, 0.4, 42) + note(1530, 240, 'α：限制係數的大小，', 0.4) + note(1530, 276, '降低過度擬合', 0.4);
    // 左：一項一項加上去
    const rows = [['平均水準 β' + sb('0'), S[0], '#aab4b0'], ...Q.items.map((x, i) => [NAME[x.key], S[i + 1], '#9a6bb0']), [`其餘 ${Q.n_feat - Q.items.length} 項`, rest, '#cdb4d8']], X = G.lin(0, 0.7, 340, 860), Y1 = 392, H = 52;
    html += tx('lab', LX, 332, '範例的計算過程：各特徵的影響依序相加', 0.5);
    let acc = 0;
    rows.forEach(([nm, v, col], i) => {
      const y = Y1 + i * H, at = 0.6 + i * 0.12;
      svg += G.rect(X(acc), y, Math.max(3, X(acc + v) - X(acc)), 36, { fill: col, rx: 3 }) + G.line(X(acc + v), y + 36, X(acc + v), y + H, { stroke: '#8b959c', w: 2 });
      html += tx('p', 320, y - 2, nm, at, RT + 'font-size:28px') + tx('p', X(acc + v) + 12, y - 2, (i ? '＋' : '') + f3(v), at, 'font-size:28px;font-weight:700');
      acc += v;
    });
    const yT = Y1 + rows.length * H;
    svg += G.rect(X(0), yT, X(tot) - X(0), 36, { fill: C.jam, rx: 3 }) + G.line(X(0), Y1 - 8, X(0), yT + 44, { w: 3 });
    html += tx('p', 320, yT - 2, '合計 ŷ', 1.3, RT + 'font-size:28px;font-weight:800') + tx('p', X(tot) + 12, yT - 2, f3(tot), 1.3, 'font-size:28px;font-weight:800;color:var(--red)');
    // 右：α 怎麼選
    const A = Q.alpha, lx = G.lin(0, Math.log10(A[A.length - 1][0]), 1100, 1770), px = (a) => lx(Math.log10(a)), py = G.lin(6, 7.5, 716, 420), ya = G.yAxis({ x0: 1100, x1: 1770, ticks: [6, 6.5, 7, 7.5], py, fmt: m1, at: 0.7 });
    svg += ya.svg + G.line(1100, 716, 1770, 716, { w: 3 });
    const c2 = G.path(A.map(([a, v]) => [px(a), py(v)]), { stroke: INK, w: 6 }) + A.map(([a, v]) => G.dot(px(a), py(v), a === best.alpha ? 12 : 8, { fill: a === best.alpha ? C.jam : INK, stroke: '#ffffff', w: 3 })).join('');
    html += tx('lab', 1040, 332, 'α 與驗證誤差', 0.7) + note(1250, 338, '縱軸：平均絕對誤差（分鐘）', 0.7) + ya.html + G.xTicks({ ticks: A.map((a) => a[0]), px, y: 726, at: 0.7 });
    A.forEach(([a, v]) => { html += tx('sm c', px(a) + (a === 100 ? 6 : 0), py(v) + (a === best.alpha || a === 100 ? 18 : -46), v.toFixed(2), 0.9, `font-weight:800;${a === best.alpha ? 'color:var(--red)' : ''}`); });
    html += three([['範例', `${EXN}：T${sb('0')} · e<sup style="font-size:.66em;line-height:0">ŷ</sup> ＝ ${m1(ST.ff)} × e<sup style="font-size:.66em;line-height:0">${f3(tot)}</sup> ＝ ${E(m1(ST.ff * Math.exp(Q.y)))} 分鐘`],
      ['解讀', `「${ST.day_label}」這個特徵的影響最大；α ＝ ${best.alpha} 時驗證誤差最低，因此採用`],
      ['限制', '各特徵的影響只能相加，無法自動學習特徵之間的搭配']]);
    if (Math.abs(ST.ff * Math.exp(tot) - ST.ff * Math.exp(Q.y)) > 0.06) console.error('複迴歸頁：照畫面的數字算不出範例的分鐘數');
    D.page({
      id: 'm-ridge', title: '以複迴歸預測行車時間', dur: 2.2, html: G.svg(svg, 0.4) + G.svg(c2, 0.9) + html,
      foot: `T${sb('0')}：自由流，不塞車時的行車時間；這條方程式採用 ${Q.n_rows} 筆連假前後的樣本、${Q.n_feat} 個特徵；各項為四捨五入後的值；過度擬合：只記住訓練資料，對新資料的預測失準`,
      short: `第二種是複迴歸，每個特徵乘上係數再相加，每條路線、每小時各一條，共 ${nEq} 條方程式。同一個範例，平均水準是 ${f3(S[0])}，「初二」加 ${f3(S[1])}，其他特徵再加一些，合計 ${f3(tot)}，換算回來是 ${R(ST.ff * Math.exp(Q.y))} 分鐘。`
        + `公式後面的 α 用來限制係數大小，驗證誤差最低的是 ${best.alpha}。`,
    });
  }

  // ------------------------------------------------------------ 11 KNN
  {
    const Q = ST.knn, L = Q.days, best = N.params.M2_knn.best, W = '一二三四五六日', a = L[0], blue = '#2f78b4', mx = a.w;
    if (posOf(a.pos) !== ST.day_label || a.weekday !== ST.weekday || !(a.w > 0.4) || L.some((d) => d.tt.some((v) => v == null))) console.error('KNN 頁：最相似的一天不是同一個假期位置、同一個星期，說法要改');
    let svg = '', html = sub(`在訓練資料中找出特徵最相似的 ${L.length} 天，依距離加權平均，距離越近權重越大`);
    html += fx(LX, 226, `ŷ = ${fr(`Σ${sb('i')} w${sb('i')} y${sb('i')}`, `Σ${sb('i')} w${sb('i')}`)}`, 0.3, 36) + fx(LX + 330, 226, `w${sb('i')} = ${fr('1', `d${sb('i')}`)}`, 0.3, 36) + fx(LX + 570, 242, `d${sb('i')} = ${NB} z − z${sb('i')} ${NB}`, 0.3, 42);
    html += note(1010, 240, `y${sb('i')}：第 i 個相似日在同一小時的值（行車時間取對數）`, 0.3) + note(1010, 276, `z：標準化（統一單位）後的特徵；d${sb('i')}：兩天的距離`, 0.3);
    const K1 = day24(190, 900, 734, 408, [...L.slice().reverse().map((d) => ({ v: d.tt, col: pale(blue, 0.25 + 0.75 * d.w / mx), w: 3 + 5 * d.w / mx })), { v: Q.curve, col: INK, w: 7 }], 0.5);
    svg += K1.s;
    html += tx('lab', LX, 332, `${L.length} 個相似日的 24 小時行車時間`, 0.5) + K1.h;
    const lg = G.legend([{ kind: 'line', color: blue, label: '相似日' }, { kind: 'line', color: INK, label: '加權平均' }], 610, 338, 0.6, 24);
    const X = [1000, 1200, 1450, 1480, RX], Y1 = 386, H = 44, bw = G.lin(0, mx, 0, 130);
    [['日期', 0], ['假期位置', 1], ['距離', 2], ['權重', 3], [`${SA} 時`, 4]].forEach(([s, i]) => { html += tx('sm', X[i], 340, s, 0.6, dim + (i === 2 || i === 4 ? RT : '')); });
    svg += G.line(1000, Y1 - 8, RX, Y1 - 8, { w: 3 });
    L.forEach((d, i) => {
      const y = Y1 + i * H, at = 0.7 + i * 0.08, b = i === 0 ? 'font-weight:800;' : '';
      svg += G.rect(X[3], y + 6, Math.max(3, bw(d.w)), 26, { fill: pale(blue, 0.25 + 0.75 * d.w / mx), rx: 3 }) + G.line(1000, y + H - 5, RX, y + H - 5, { stroke: K.C.band, w: 1.5 });
      html += tx('sm', X[0], y + 1, d.date.replace(/-0?/g, '/'), at, b) + tx('sm', X[1], y + 1, `${posOf(d.pos)}（週${W[d.weekday - 1]}）`, at, b) + tx('sm', X[2], y + 1, d.d.toFixed(2), at, RT + b)
        + tx('sm', X[3] + bw(d.w) + 10, y + 1, pc0(d.w), at, b) + tx('sm', X[4], y + 1, `${m1(d.tt[SA])} 分`, at, RT + b);
    });
    const k0 = Q.k[0], k1 = Q.k[Q.k.length - 1];
    html += three([['範例', `${EXN}，加權平均為 ${E(m1(ST.ff * Math.exp(Q.y)))} 分鐘`],
      ['解讀', `最相似的是 ${a.date.slice(0, 4)} 年${posOf(a.pos)}，兩天同為週${W[a.weekday - 1]}，權重占 ${pc0(a.w)}`],
      ['設定', `K ＝ ${best.k} 時驗證誤差 ${best.mae.toFixed(2)} 分最低；K ＝ ${k0[0]} 時 ${k0[1].toFixed(2)} 分，K ＝ ${k1[0]} 時 ${k1[1].toFixed(2)} 分`]]);
    D.page({
      id: 'm-knn', title: '以 KNN 預測行車時間', dur: 2.2, html: G.svg(svg + lg.svg, 0.4) + G.svg(K1.c, 0.7) + html + lg.html,
      foot: `KNN：K 個最近鄰居；特徵包含星期、假期位置、連假長度等 ${Q.n_feat} 項；加權平均在取對數後計算，再換算回分鐘；相似日限同一條路線`,
      short: `第三種是 KNN，找出特徵最相似的 ${L.length} 天，用距離的倒數當權重，再加權平均。同一個範例，最像的是 ${a.date.slice(0, 4)} 年初二，同樣是星期日，權重占 ${pc0(a.w)}；${L.length} 天加權起來是 ${R(ST.ff * Math.exp(Q.y))} 分鐘。`
        + `K 取 ${best.k}，是因為驗證誤差最低。`,
    });
  }

  // ------------------------------------------------------------ 12 k-means 分群後的預測
  {
    const Q = ST.kmeans, g5 = PREP.kmeans.groups.find((x) => x.k === 5), CN = { ...KMN, 5: { nm: '週日下午壅塞', col: '#5fa8a0' } }, L = Q.groups.filter((g) => g.p >= 0.03), rest = Q.groups.filter((g) => g.p < 0.03), hol = Q.groups.find((g) => g.k === 3), nH = PREP.kmeans.groups.find((x) => x.k === 3).n;
    if (!(g5.wd[6] / g5.n > 0.5 && g5.curve.indexOf(Math.max(...g5.curve)) >= 12 && Math.max(...g5.curve) >= CR)) console.error('k-means 預測頁：第 5 群的名稱和資料不符');
    if (L.some((g) => !CN[g.k]) || !L.includes(hol) || L[0].k !== 6) console.error('k-means 預測頁：機率較高的群變了，名稱和說法要改');
    const others = ['B1_lookup', 'M1b_ridge', 'M2_knn', 'M4_lgbm'].map((m) => DD.vote.members.find((x) => x.model === m).tt), me = ST.ff * Math.exp(Q.y);
    if (!(Math.min(...others) - me > 30)) console.error('k-means 預測頁：預測沒有明顯低於其他模型，說法要改');
    let svg = '', html = sub('先估計該日屬於各群的機率，再以機率為權重，將各群的平均曲線相加');
    html += fx(LX, 246, `ŷ = Σ${sb('k')} p${sb('k')} μ${sb('k')}`, 0.3, 46) + note(LX + 310, 240, `μ${sb('k')}：第 k 群的平均曲線（k-means 分群的結果）`, 0.3) + note(LX + 310, 276, `p${sb('k')}：該日屬於第 k 群的機率，由邏輯斯迴歸估計`, 0.3);
    html += fx(1070, 226, `p${sb('k')} = ${fr(`e<sup style="font-size:.66em;line-height:0">s<sub style="font-size:.7em">k</sub></sup>`, `Σ${sb('j')} e<sup style="font-size:.66em;line-height:0">s<sub style="font-size:.7em">j</sub></sup>`)}`, 0.4, 36) + note(1326, 240, `s${sb('k')}：第 k 群的分數，`, 0.4) + note(1326, 276, '由標準化（統一單位）後的特徵加權相加', 0.4);
    const K1 = day24(190, 900, 734, 408, [...L.slice().reverse().map((g) => ({ v: g.tt, col: CN[g.k].col, w: 3 + 5 * g.p / L[0].p })), { v: Q.curve, col: INK, w: 7 }], 0.5);
    svg += K1.s;
    html += tx('lab', LX, 332, '各群的平均曲線與加權結果', 0.5) + K1.h;
    const lg = G.legend([{ kind: 'line', color: INK, label: '加權結果' }], 700, 338, 0.6, 24);
    const PX = 1000, BX = 1290, bw = G.lin(0, L[0].p, 0, 250), Y1 = 392, H = 50;
    html += tx('sm', PX, 340, '型態', 0.6, dim) + tx('sm', BX, 340, `機率 p${sb('k')}`, 0.6, dim) + tx('sm', RX, 340, `${SA} 時的平均`, 0.6, RT + dim);
    svg += G.line(PX, Y1 - 12, RX, Y1 - 12, { w: 3 });
    [...L, null].forEach((g, i) => {
      const y = Y1 + i * H, at = 0.7 + i * 0.1, p = g ? g.p : rest.reduce((q, x) => q + x.p, 0);
      if (g) svg += G.rect(PX, y + 6, 24, 24, { fill: CN[g.k].col, rx: 5 }) + G.rect(BX, y + 3, Math.max(3, bw(p)), 30, { fill: CN[g.k].col, rx: 3 });
      svg += G.line(PX, y + H - 9, RX, y + H - 9, { stroke: K.C.band, w: 1.5 });
      html += tx('sm', g ? PX + 36 : PX, y + 1, g ? CN[g.k].nm : `其餘 ${rest.length} 群`, at, g ? 'font-weight:700' : dim) + tx('sm', BX + (g ? Math.max(3, bw(p)) + 10 : 0), y + 1, p < 0.01 ? `${(p * 100).toFixed(1)}%` : pc0(p), at, 'font-weight:800') + (g ? tx('sm', RX, y + 1, `${m1(g.tt[SA])} 分`, at, RT) : '');
    });
    html += three([['範例', `${EXN}，加權後為 ${E(m1(me))} 分鐘`],
      ['解讀', `機率最高的是「${CN[L[0].k].nm}」，「${CN[3].nm}」只有 ${pc0(hol.p)}，因此低於其他四種模型的 ${R(Math.min(...others))}～${R(Math.max(...others))} 分`],
      ['限制', `「${CN[3].nm}」在這條路線的訓練資料中只有 ${nH} 天，邏輯斯迴歸可學習的例子較少`]]);
    D.page({
      id: 'm-kmeans', title: '以 k-means 分群結果預測行車時間', dur: 2.2, html: G.svg(svg + lg.svg, 0.4) + G.svg(K1.c, 0.7) + html + lg.html,
      foot: `各群的平均為${CNM}的資料；加權在取對數後計算，圖表已換算為分鐘；南下、北上各訓練一個邏輯斯迴歸；線越粗表示機率越高`,
      short: `第四種用前面 k-means 分出的 ${N.params.M3_kmeans.best.k} 群來預測。先用邏輯斯迴歸估計這一天屬於每一群的機率，再把各群的平均曲線依機率相加。同一個範例，機率最高的是週五下午壅塞，${pc0(L[0].p)}，連假上午壅塞只有 ${pc0(hol.p)}，`
        + `所以預測只有 ${R(me)} 分鐘，明顯低於其他模型。可能的原因是這條路線連假上午壅塞的日子只有 ${nH} 天，可以學習的例子比較少。`,
    });
  }

  // ------------------------------------------------------------ 13 LightGBM
  {
    const Q = ST.lgbm, cfg = N.params.M4_lgbm.final_cfg, tt = Q.tt, n = Q.n, last = tt[n], t50 = tt[50];
    if (cfg.n_estimators !== n || cfg.objective !== 'huber' || cfg.variant !== 'resid') console.error('LightGBM 頁：設定變了，公式和說明要改');
    if (!((t50 - tt[0]) / (last - tt[0]) > 0.9 && Q.leaf > 0)) console.error('LightGBM 頁：「前 50 棵修正最多」不成立了');
    const COND = { fest_day_c: '初一在連假的第 3 天以內', qingming: '清明連假', wd_sin: '週六', cny_core: '春節（最後一天除外）', corridor: '路線為國 5 羅東→南港' };
    if (Q.path.some((p) => !COND[p.feat]) || Q.path[0].text !== '初一是連假第幾天 ≤ 3' || !/國5 羅東→南港$/.test(Q.path[Q.path.length - 1].text) || Q.path[2].text !== '週六') console.error('LightGBM 頁：第 1 棵樹的條件變了：' + Q.path.map((p) => p.text).join('／'));
    let svg = '', html = sub(`從歷史中位數開始，每棵決策樹修正前面累積的誤差，共 ${n} 棵`);
    html += fx(LX, 246, `F${sb('m')}(x) = F${sb('m−1')}(x) + η · h${sb('m')}(x)`, 0.3, 46);
    html += note(LX + 590, 240, `F${sb('0')}：歷史中位數；h${sb('m')}：第 m 棵決策樹`, 0.3) + note(LX + 590, 276, `η：學習率 ${cfg.learning_rate}，每棵樹修正的幅度`, 0.3) + note(1216, 240, `預測值 ŷ ＝ F${sb(String(n))}(x)`, 0.3) + note(1216, 276, '損失函數 Huber：誤差小時取平方，大時取絕對值', 0.3);
    // 左：第 1 棵樹走過的條件；走的那邊畫綠色，另一邊畫灰色短枝
    const Y1 = 386, H = 66, BW = 480, cx = LX + 200;
    html += tx('lab', LX, 332, '第 1 棵決策樹對範例的判斷', 0.5);
    Q.path.forEach((p, i) => {
      const y = Y1 + i * H, at = 0.6 + i * 0.14;
      svg += G.line(cx, y + 42, cx, y + H, { stroke: C.hero, w: 5 }) + G.line(LX + BW, y + 21, LX + BW + 70, y + 21, { stroke: '#b9c1be', w: 4 }) + G.dot(LX + BW + 80, y + 21, 10, { fill: '#b9c1be' }) + G.rect(LX, y, BW, 42, { fill: '#e3e8e5', rx: 8 });
      html += tx('sm', LX + 18, y + 3, COND[p.feat] + '？', at, 'font-weight:700') + tx('sm', cx + 14, y + 40, p.yes ? '是' : '否', at + 0.05, 'font-weight:800;font-size:22px;color:#1c7a57') + note(LX + BW + 102, y + 4, p.yes ? '否' : '是', at, 'font-size:24px');
    });
    const yL = Y1 + Q.path.length * H;
    svg += G.rect(LX, yL, BW, 46, { fill: C.hero, rx: 8 });
    html += tx('sm', LX + 18, yL + 5, `第 1 棵樹的修正：＋${Q.leaf.toFixed(4)}`, 1.4, 'color:#ffffff;font-weight:800');
    // 右：樹一棵一棵加上去，範例的預測怎麼變
    const X0 = 1010, X1 = 1770, px = G.lin(0, n, X0, X1), py = G.lin(158, 170, 734, 408), ya = G.yAxis({ x0: X0, x1: X1, ticks: [160, 164, 168], py, at: 0.6 });
    if (Math.min(...tt) < 158 || Math.max(...tt) > 170) console.error('LightGBM 頁：範例的預測超出圖的範圍');
    svg += ya.svg + G.line(X0, 734, X1, 734, { w: 3 });
    const c2 = G.path(tt.map((v, i) => [px(i), py(v)]), { stroke: C.hero, w: 5 }) + G.dot(px(0), py(tt[0]), 10, { fill: '#8b959c', stroke: '#ffffff', w: 3 }) + G.dot(px(n), py(last), 12, { fill: C.jam, stroke: '#ffffff', w: 3 });
    html += tx('lab', 950, 332, '範例的預測值隨樹的數量變化', 0.6) + note(1420, 338, '縱軸：分鐘', 0.6) + ya.html + G.xTicks({ ticks: [0, 50, 100, 200, 300], px, y: 744, fmt: (v) => `${v} 棵`, at: 0.6 });
    html += tx('sm', px(0) + 20, py(tt[0]) - 14, `F${sb('0')} ＝ ${m1(tt[0])} 分`, 1.0, 'font-weight:800') + tx('sm', px(n), py(last) + 20, `${m1(last)} 分`, 1.3, RT + 'font-weight:800;color:var(--red)');
    html += three([['範例', `${EXN}：由 ${m1(tt[0])} 分修正為 ${E(m1(last))} 分鐘`],
      ['解讀', `前 50 棵樹的修正最多，由 ${m1(tt[0])} 分增加到 ${m1(t50)} 分，之後只做小幅調整`],
      ['優點', '決策樹依序判斷多個條件，可以學習特徵之間的搭配，例如「春節」與「路線」']]);
    D.page({
      id: 'm-lgbm', title: '以 LightGBM 預測行車時間', dur: 2.2, html: G.svg(svg, 0.4) + G.svg(c2, 0.9) + html,
      foot: `F 為取對數後的值，圖中已換算為分鐘；F${sb('0')} 採用依近期壅塞水準調整的查表版本，因此與查表法的 ${m1(ST.ff * Math.exp(ST.lookup.y))} 分不同；決策樹只畫出範例經過的條件`,
      short: `第五種是 LightGBM，從歷史中位數開始，每一棵決策樹修正前面累積的誤差，修正的幅度乘上學習率 ${cfg.learning_rate}。左邊是第一棵樹的判斷過程，依序看初一落在連假的第幾天、是不是清明、是不是週六、是不是春節、是哪一條路線，最後得到一個修正值。`
        + `同一個範例，從 ${R(tt[0])} 分鐘開始，加到 ${n} 棵樹之後是 ${R(last)} 分鐘。`,
    });
  }

  // ============================================================ 14 訓練：依時間切分、逐棵修正、過度擬合
  {
    const Rw = DD.train_rows, cfg = N.params.M4_lgbm.final_cfg;
    const tr = N.fitcheck.M4_lgbm.trees, sel = tr.find((r) => r.selected), last = tr[tr.length - 1];
    if (cfg.n_estimators !== sel.x || cfg.objective !== 'huber' || cfg.variant !== 'resid') console.error('訓練頁：LightGBM 的設定變了，公式和說明要改');
    // 左上：資料切分。一格一個連假，依時間先後排，格數就是比例（照日期畫的話，相鄰的連假會疊在一起數不出來）
    const F = [...DD.folds].sort((a, b) => a.win_start.localeCompare(b.win_start)), X0a = LX, X1a = 800, by = (k) => F.filter((f) => f.split === k), TL = 410, CW = (X1a - X0a) / F.length;
    const known = F.filter((f) => f.split !== 'forecast').length, part = (k) => by(k).length / known, pct = (k) => R(part(k) * 100), tenth = (k) => `${'零一兩三四五六七八九'[R(part(k) * 10)]}成`;
    if (F.map((f) => f.split).filter((k, i, a) => k !== a[i - 1]).join() !== 'train,valid,test,forecast') console.error('訓練頁：切分不是照時間先後');
    if (pct('train') + pct('valid') + pct('test') !== 100 || R(part('train') * 10) + R(part('valid') * 10) + R(part('test') * 10) !== 10) console.error('訓練頁：切分比例四捨五入之後加起來不是 100%');
    let svg = '', html = sub(`${known} 個連假依時間先後切分；每預測一個連假，只用約 ${gapM} 個月以前的資料重新訓練，避免使用未來資料`);
    html += tx('lab', LX, 246, '資料切分', 0.3) + note(LX + 150, 250, '每一格為一個連假，依時間先後排列', 0.3);
    [['train', '#aab4b0', '訓練'], ['valid', '#3f7fc4', '驗證'], ['test', C.jam, '測試'], ['forecast', C.hero, '預測']].forEach(([k, col, nm]) => {
      const L = by(k), i0 = F.indexOf(L[0]), mid = X0a + (i0 + L.length / 2) * CW;
      L.forEach((_, i) => { svg += G.rect(X0a + (i0 + i) * CW + 1.5, TL - 40, CW - 3, 40, { fill: col }); });
      html += tx('sm c', mid, TL - 114, k === 'forecast' ? nm : `${nm} ${pct(k)}%`, 0.5, 'font-weight:800') + tx('sm c', mid, TL - 78, `${L.length} 個`, 0.5, dim + 'font-size:24px');
    });
    // 年份：同一年的連假底下畫一條線（元旦的窗口從前一年底開始，所以看連假的名字，不看窗口第一天）
    [...new Set(F.map((f) => f.holiday.slice(0, 4)))].forEach((y) => { const L = F.filter((f) => f.holiday.slice(0, 4) === y), x = X0a + F.indexOf(L[0]) * CW; svg += G.line(x + 3, TL + 8, x + L.length * CW - 3, TL + 8, { w: 3 }); html += tx('sm c', x + L.length * CW / 2, TL + 14, y, 0.4, 'font-size:24px'); });
    const ex = by('valid').find((f) => /春節/.test(f.holiday));
    html += tx('sm', LX, TL + 54, `例：驗證 ${ex.holiday.slice(0, 4)} 春節時，訓練資料截至 ${ymd(ex.train_end)}`, 0.7);
    // 左下：各模型的設定都由驗證誤差決定（LightGBM 的公式在它自己的頁）
    {
      const P5 = N.params, rg = (L) => [Math.min(...L), Math.max(...L)].join('～'), kb = Object.keys(P5.M3_kmeans.best_by_k).map(Number), X = [LX, 296, 632, 800];
      const M = [['查表法', '無', '—', N.eval.scores_valid.find((x) => x.model === 'B1_lookup').mae], ['複迴歸', `α：${rg(ST.ridge.alpha.map((x) => x[0]))}`, P5.M1b_ridge.best.alpha, P5.M1b_ridge.best.mae], ['KNN', `K：${rg(ST.knn.k.map((x) => x[0]))}`, P5.M2_knn.best.k, P5.M2_knn.best.mae],
        ['k-means', `分群數 K：${rg(kb)}`, P5.M3_kmeans.best.k, P5.M3_kmeans.best.mae], ['LightGBM', `棵數：${rg(tr.map((x) => x.x))}`, sel.x, sel.valid]];
      html += tx('lab', LX, 524, '各模型的設定', 0.8) + note(LX + 220, 528, '取驗證誤差最低者', 0.8);
      ['模型', '嘗試的範圍', '採用', '驗證誤差'].forEach((t, i) => { html += tx('sm', X[i], 576, t, 0.9, dim + (i > 1 ? RT : '')); });
      svg += G.line(LX, 616, 800, 616, { w: 3 });
      M.forEach(([a, b, c, e], i) => {
        const y = 628 + i * 57, at = 1.0 + i * 0.1;
        html += tx('p', X[0], y, a, at, 'font-weight:800;font-size:29px') + tx('p', X[1], y, b, at, 'font-size:29px') + tx('p', X[2], y, String(c), at, RT + 'font-size:29px;font-weight:700') + tx('p', X[3], y, `${e.toFixed(2)} 分`, at, RT + 'font-size:29px');
        svg += G.line(LX, y + 48, 800, y + 48, { stroke: K.C.band, w: 1.5 });
      });
    }
    // 右：樹的數量 × 平均絕對誤差
    const X0 = 960, X1 = 1774, Y0 = 740, Y1 = 330;
    const lx = G.lin(Math.log10(tr[0].x), Math.log10(last.x), X0, X1), px = (v) => lx(Math.log10(v)), py = G.lin(3, 6.5, Y0, Y1);
    const ya = G.yAxis({ x0: X0, x1: X1, ticks: [3, 4, 5, 6], py, at: 0.6, size: 26 });
    svg += G.rect(px(sel.x), Y1, X1 - px(sel.x), Y0 - Y1, { fill: '#f7dcd7' }) + ya.svg + G.line(X0, Y0, X1, Y0, { w: 3 });
    const c2 = G.path(tr.map((r) => [px(r.x), py(r.train)]), { stroke: '#7d858b', w: 5, dash: '4 11' })
      + G.path(tr.map((r) => [px(r.x), py(r.valid)]), { stroke: INK, w: 7 }) + G.dot(px(sel.x), py(sel.valid), 11, { fill: C.jam, stroke: '#ffffff', w: 3 });
    html += ya.html + G.xTicks({ ticks: [15, 60, 300, 1800], px, y: Y0 + 12, at: 0.6, size: 26 });
    const val = (r, k, dx, dy, st = '') => tx('sm c', px(r.x) + dx, py(r[k]) + dy, r[k].toFixed(2), 1.2, `font-weight:700;${st}`);
    html += val(tr[0], 'valid', 38, 12) + val(sel, 'valid', -46, 24, 'color:var(--red)') + val(last, 'valid', -34, -46) + val(last, 'train', -92, -4);
    html += tx('lab', X0 - 40, 246, '樹的數量與平均絕對誤差', 0.6) + note(X0 - 40, Y1 - 44, '分鐘', 0.6) + tx('sm c', (X0 + X1) / 2, Y0 + 48, '樹的數量', 0.6, dim);
    html += tx('lab', X0 + 140, py(tr[0].valid) - 62, '驗證誤差（未參與訓練）', 1.1) + tx('lab', X0 + 20, py(4.86), '訓練誤差', 1.1, 'color:#646c72');
    html += tx('lab', px(sel.x) + 22, Y1 + 14, '過度擬合', 1.3, 'color:var(--red)');
    html += tx('key', X0 - 40, 836, `取驗證誤差最低的 ${E(sel.x)} 棵`, 1.5);
    html += note(X0 - 40, 904, '過度擬合：只記住訓練資料，對新資料的預測失準', 1.6);
    D.page({
      id: 'train', title: '模型訓練與過度擬合檢查', dur: 2.2, html: G.svg(svg, 0.4) + G.svg(c2, 0.8) + html,
      foot: `曲線為 LightGBM 在 ${by('valid').length} 個驗證連假的誤差；LightGBM 採用連假前後的 ${fmt(Rw.win_rows)} 筆樣本；驗證誤差為全部時段的平均絕對誤差`,
      short: `${known} 個連假依時間先後切分，約${tenth('train')}訓練、${tenth('valid')}驗證、${tenth('test')}測試。每預測一個連假，都只用它約 ${gapM} 個月以前的資料重新訓練，避免用到未來的資訊。各模型的設定都取驗證誤差最低的。LightGBM 的每棵新樹都修正前面累積的誤差；`
        + `超過 ${sel.x} 棵，驗證誤差開始回升，就是過度擬合，所以取 ${sel.x} 棵。`,
    });
  }

  // 預測系統實際採用的五種模型。同一種有好幾個版本的，權重加起來算；第一個版本是預測 2027 時用得最多的
  const MEM = N.params.HYB.members, WF = N.params.HYB.final.weights, MX = DD.mix;
  const FAM = [['查表法', '歷史中位數', ['B1_lookup', 'B1_lookup_naive', 'B1_lookup_norm'], '#8b959c'], ['複迴歸', '線性模型', ['M1b_ridge', 'M1a_ols_main'], '#b78fc9'], ['KNN', '相似日期加權平均', ['M2_knn'], '#4f8fc0'], ['k-means', '依壅塞型態分群', ['M3_kmeans'], '#7a5fb0'], ['LightGBM', '梯度提升決策樹', ['M4_lgbm'], C.hero]]
    .map(([name, how, L, color]) => ({ name, how, L, color, w: WF.map((g) => L.reduce((q, m) => q + g[MEM.indexOf(m)], 0)), mae: MX.regimes.map((g) => Math.min(...L.map((m) => g.mae[m]))) }));
  const BEST = FAM.find((m) => m.L[0] === MX.anchor);
  // 寫在畫面上的權重：整數，一組加起來剛好 100
  WF.forEach((_, k) => { const v = FAM.map((m) => m.w[k] * 100), n = v.map(Math.floor); v.map((x, i) => [x - n[i], i]).sort((a, b) => b[0] - a[0]).slice(0, 100 - n.reduce((a, b) => a + b)).forEach(([, i]) => n[i]++); FAM.forEach((m, i) => { (m.pc = m.pc || [])[k] = n[i]; }); });
  if (FAM.flatMap((m) => m.L).sort().join() !== [...MEM].sort().join() || FAM.some((m) => !m.w.some((v) => v > 0.005))) console.error('預測系統的成員或權重變了，五種模型的說法要改');

  // ============================================================ 15 加權平均：公式、三種時段的權重、一個算得出來的例子
  {
    const J = 2, [c0, c1] = MX.cuts, S = MX.s, others = FAM.filter((m) => m !== BEST), Vt = DD.vote;
    if (!(BEST.name === 'LightGBM' && MX.regimes.every((_, k) => others.every((m) => m.mae[k] > BEST.mae[k])))) console.error('加權頁：LightGBM 不是每種情況都最準，說法要改');
    if (Vt.regime !== J) console.error('加權頁：範例不是壅塞時段，說法要改');
    // 一位小數的權重，一欄加起來剛好 100.0
    const W1 = [0, 1, 2].map((k) => { const v = FAM.map((m) => m.w[k] * 1000), n = v.map(Math.floor); v.map((x, i) => [x - n[i], i]).sort((a, b) => b[0] - a[0]).slice(0, 1000 - n.reduce((a, b) => a + b)).forEach(([, i]) => n[i]++); return n.map((x) => x / 10); });
    let svg = '', html = sub(`時段依歷史中位數分為三類，各自以 ${MX.holidays.length} 個驗證連假求出使平均絕對誤差最小的權重`);
    html += fx(LX, 246, `${TH} = Σ${sb('m')} w${sb('m')} · ${TH}${sb('m')}`, 0.3, 50) + note(LX + 400, 240, `${TH}${sb('m')}：第 m 種模型預測的行車時間`, 0.3) + note(LX + 400, 276, `w${sb('m')}：該模型的權重，總和為 100%`, 0.3);
    html += fx(1190, 246, `min Σ |T − ${TH}|`, 0.3, 44) + note(1510, 240, 'T：實際行車時間', 0.3) + note(1510, 276, `限制 w${sb('m')} ≥ 0`, 0.3);
    // 表：模型、做法、壅塞時段的驗證誤差、三種時段的權重
    const Y0 = 432, RH = 64, XM = 720, XW = [870, 1190, 1510], BW = 270;
    html += tx('sm', LX, 372, '模型', 0.5, dim) + tx('sm', XM, 336, '驗證誤差', 0.5, RT + dim) + tx('sm', XM, 372, '（壅塞時段）', 0.5, RT + dim);
    [['順暢時段', `${c0} 倍以內`], ['車多時段', `${c0}～${c1} 倍`], ['壅塞時段', `${c1} 倍以上`]].forEach(([a, b], k) => { html += tx('sm', XW[k], 336, `${a}的權重`, 0.5, 'font-weight:800') + tx('sm', XW[k], 372, `不塞車時的 ${b}`, 0.5, dim); });
    svg += G.line(LX, Y0 - 16, RX, Y0 - 16, { w: 3 });
    FAM.forEach((m, i) => {
      const y = Y0 + i * RH, b = m === BEST, at = 0.6 + i * 0.1;
      html += tx('p', LX, y, m.name, at, `font-weight:${b ? 800 : 700}`) + note(LX + 176, y + 6, m.how, at) + tx('p', XM, y, `${m.mae[J].toFixed(1)} 分`, at, RT + (b ? 'font-weight:800' : ''));
      XW.forEach((x, k) => {
        const v = W1[k][i], w = (v / 100) * BW;
        if (v > 0) svg += G.rect(x, y + 5, Math.max(3, w), 36, { fill: m.color, rx: 4 });
        const inside = w > 150;
        html += tx('sm', inside ? x + w - 12 : x + Math.max(3, w) + 10, y + 6, v > 0 ? `${v.toFixed(1)}%` : '0', at + 0.1, (inside ? RT + 'color:#ffffff;' : '') + (v > 0 ? 'font-weight:800' : dim));
      });
      svg += G.line(LX, y + RH - 10, RX, y + RH - 10, { stroke: K.C.band, w: 1.5 });
    });
    // 權重怎麼來、一個例子
    const YB = Y0 + 5 * RH + 10, used = FAM.map((m, i) => ({ ...m, w1: W1[J][i], tt: Vt.members.find((x) => x.model === m.L.find((l) => Vt.members.find((q) => q.model === l).w > 0.005) || x.model === m.L[0]).tt })).filter((m) => m.w1 > 0).sort((a, b) => b.w1 - a.w1);
    html += tx('p', LX, YB, `<b style="font-weight:800">權重</b>　${pc0(S)} 固定給各時段誤差最低的 ${BEST.name}，其餘 ${pc0(1 - S)} 依上式最小化驗證誤差的結果分配，降低過度擬合的風險`, 1.2);
    const line = used.map((m) => `${m.tt.toFixed(1)} × ${m.w1.toFixed(1)}%`).join(' ＋ '), tot = used.reduce((q, m) => q + m.tt * m.w1 / 100, 0);
    if (tot.toFixed(1) !== Vt.hyb.toFixed(1)) console.error(`加權頁：照畫面上的數字算是 ${tot.toFixed(1)}，系統是 ${Vt.hyb.toFixed(1)}`);
    html += tx('p', LX, YB + 56, `<b style="font-weight:800">範例</b>　${FY} 年春節${Vt.day_label} ${Vt.hour} 時，${rn(corr(Vt.code).name)}：`, 1.4) + tx('key', LX + 96, YB + 118, `${line} ＝ ${E(Vt.hyb.toFixed(1))} 分鐘`, 1.5);
    D.page({
      id: 'fc-mix', title: '五種模型的加權平均', dur: 2.2, html: G.svg(svg, 0.4) + html,
      foot: `驗證資料共 ${fmt(MX.regimes.reduce((q, r) => q + r.n, 0))} 筆，誤差為平均絕對誤差；${pc0(S)} 由留一連假交叉驗證選出；查表法和複迴歸各有多個版本，誤差列最低者，權重為合計`,
      short: `再把五種模型加權平均。${pc0(S)} 固定給驗證誤差最低的 LightGBM，其餘 ${pc0(1 - S)} 依 ${MX.holidays.length} 個驗證連假求出誤差最小的分配。`
        + `例如${Vt.day_label}${D.clock(Vt.hour)}，五股到台中，加權後是 ${R(Vt.hyb)} 分鐘。`,
    });
  }

  // ============================================================ 16 測試：實際值對預測值、三個誤差指標（這一頁不放 MSE）
  {
    const FIN = DD.texts.final_model, tF = DD.folds.filter((f) => f.split === 'test'), tY = [...new Set(tF.map((f) => f.holiday.slice(0, 4)))].sort();
    const A = ERR.all, B = ERR.jam, rg = N.eval.decision_test.find((r) => r.model === FIN).regret, rnd = N.eval.departures_test.day.loss.all.any, x2 = A.rmse / A.mae;
    if (ERR.model !== FIN || Math.abs(Math.sqrt(A.mse) - A.rmse) > 0.01 || Math.abs(Math.sqrt(B.mse) - B.rmse) > 0.01) console.error('測試頁：MSE 和 RMSE 對不起來');
    if (!(x2 > 1.9 && x2 < 2.3 && ERR.jam_sq_share > 0.5)) console.error('測試頁：「RMSE 約為 MAE 的 2 倍」「主要來自壅塞時段」不成立了');
    let svg = '', dots = '', html = sub(`測試資料：${tY[0]}、${tY[tY.length - 1]} 年共 ${tF.length} 個連假、${fmt(A.n)} 筆；訓練資料截至各連假前約 ${gapM} 個月`);
    // 左：實際值 × 預測值
    const S = 540, X0 = 210, Y0 = 846, M = 500, px = G.lin(0, M, X0, X0 + S), py = G.lin(0, M, Y0, Y0 - S);
    if (Math.max(...ERR.max) > M) console.error('測試頁：有點超出圖的範圍');
    [0, 100, 200, 300, 400, 500].forEach((v) => {
      svg += G.line(X0, py(v), X0 + S, py(v), { stroke: K.C.band, w: 1.5 }) + G.line(px(v), Y0, px(v), Y0 - S, { stroke: K.C.band, w: 1.5 });
      html += tx('sm c', px(v), Y0 + 8, String(v), 0.4, 'font-size:24px') + tx('sm', X0 - 14, py(v) - 16, String(v), 0.4, RT + 'font-size:24px');
    });
    ERR.dots.slice().sort((a, b) => a[2] - b[2]).forEach(([a, b, j]) => { dots += `<circle cx="${px(a).toFixed(1)}" cy="${py(b).toFixed(1)}" r="4.2" fill="${j ? C.jam : '#5f6f78'}" fill-opacity="0.45"/>`; });
    svg += G.line(X0, Y0, X0 + S, Y0, { w: 3 }) + G.line(X0, Y0, X0, Y0 - S, { w: 3 });
    const dg = G.line(px(0), py(0), px(M), py(M), { w: 3, dash: '10 8' });
    html += tx('lab', LX, 238, '實際值與預測值', 0.4) + tx('sm c', X0 + S / 2, Y0 + 42, '實際行車時間（分鐘）', 0.4, dim) + tx('sm', LX + 6, Y0 - S / 2 - 18, '預測行車時間（分鐘）', 0.4, dim + 'transform:translateX(-50%) rotate(-90deg)');
    const lg = G.legend([{ kind: 'dot', color: C.jam, label: '壅塞時段' }, { kind: 'dot', color: '#5f6f78', label: '其他' }], X0 + 230, 240, 0.6, 26);
    html += tx('sm', px(250), py(430), '虛線：預測等於實際', 0.8, dim + 'transform:translateX(-50%)');
    // 右：指標表
    const PX = 880, XF = 1240, XA = 1600, XB = RX, YT = 304, RH = 158, n1 = `${fr('1', 'n')}`;
    html += tx('sm', XA, 246, '全部時段', 0.6, RT + 'font-weight:800') + tx('sm', XB, 246, '壅塞時段', 0.6, RT + 'font-weight:800;color:var(--red)');
    svg += G.line(PX, YT - 14, RX, YT - 14, { w: 3 });
    [['MAE', '平均絕對誤差', '平均相差幾分鐘', `${n1} Σ |${TH} − T|`, (e) => `${e.mae.toFixed(1)}<span style="font-size:.6em"> 分</span>`],
      ['RMSE', '均方根誤差', '先平方，放大較大的誤差', `${n1} Σ (${TH} − T)²`, (e) => `${e.rmse.toFixed(1)}<span style="font-size:.6em"> 分</span>`],
      ['MAPE', '平均絕對百分比誤差', '占實際行車時間的比例', `${n1} Σ ${fr(`|${TH} − T|`, 'T')}`, (e) => `${(e.mape * 100).toFixed(1)}<span style="font-size:.6em">%</span>`]].forEach(([k, nm, d, f, v], i) => {
      const y = YT + 14 + i * RH, at = 0.7 + i * 0.15;
      html += tx('p', PX, y, k, at, 'font-weight:800;font-size:34px') + tx('sm', PX, y + 46, nm, at, 'font-size:24px;font-weight:700') + note(PX, y + 77, d, at, 'font-size:24px');
      html += fx(XF, y + (/<span/.test(f) ? 14 : 34), f, at, 34);
      if (k === 'RMSE') svg += G.path([[XF - 34, y + 66], [XF - 25, y + 60], [XF - 14, y + 98], [XF - 2, y + 9], [XF + 196, y + 9]], { w: 3 });   // 根號：蓋住整個算式
      html += tx('key', XA, y + 26, v(A), at + 0.1, RT) + tx('key', XB, y + 26, v(B), at + 0.1, RT + 'color:var(--red)');
      svg += G.line(PX, y + RH - 22, RX, y + RH - 22, { stroke: K.C.band, w: 1.5 });
    });
    html += tx('p', PX, 804, `RMSE 約為 MAE 的 ${x2.toFixed(1)} 倍，表示少數時段的誤差特別大；`, 1.4, 'font-size:29px') + tx('p', PX, 844, `壅塞時段占 ${pc0(ERR.jam_share)} 的筆數、${pc0(ERR.jam_sq_share)} 的平方誤差`, 1.4, 'font-size:29px');
    html += tx('p', PX, 900, `依預測選擇日間出發時刻，平均只比最佳時刻多 ${E(rg.toFixed(1))} 分鐘`, 1.6, 'font-size:29px;font-weight:700');
    D.page({
      id: 'fc-test', title: '測試資料的誤差指標', dur: 2.2, html: G.svg(svg + lg.svg, 0.4) + G.svg(dots, 0.6) + G.svg(dg, 0.8) + html + lg.html,
      foot: `T：實際行車時間，${TH}：預測行車時間，n：筆數；圖上隨機抽樣 ${fmt(ERR.dots.length)} 筆；壅塞＝不塞車時的 ${CR} 倍以上；任選日間時刻平均多 ${R(rnd)} 分鐘；加權平均的做法是在看過各模型的測試結果後才加入`,
      short: `測試資料是 ${tY[0]} 和 ${tY[tY.length - 1]} 年的 ${tF.length} 個連假。平均絕對誤差 MAE 是 ${A.mae.toFixed(1)} 分鐘；均方根誤差 RMSE 會放大較大的誤差，是 ${A.rmse.toFixed(1)} 分鐘。`
        + `RMSE 是 MAE 的兩倍，因為壅塞時段的誤差特別大，MAE 是 ${B.mae.toFixed(1)} 分鐘。`,
    });
  }

  // ============================================================ 17 預測與建議：返鄉、回程各一張 13 天 × 24 小時的圖
  {
    const bh = BACK.best_hour, both = GO.calm_hours.filter((h) => BACK.calm_hours.includes(h)), run = D.hourRuns(both).find(([a, b]) => a <= bh && bh <= b);
    if (!run) console.error('答案頁：返鄉和回程沒有共同的順暢時段，標題要改');
    // 建議時段只對圖上這兩趟成立：同一條路線找出「建議時段裡就已經壅塞」的日子，寫在下面
    const jamAt = (d) => { const h = N.hourly2027[GO.corridor][d]; for (let i = run[0]; i <= run[1]; i++) if (h.tt[i] / h.ff >= CR) return i; return -1; };
    const ex = N.forecast.reco.filter((x) => x.corridor === GO.corridor && jamAt(x.date) >= 0);
    if (ex.length !== 1) console.error('答案頁：建議時段不適用的日子變了，說法要改', ex.map((x) => x.date).join());
    const EX = ex[0], exH = jamAt(EX.date), CW = 27.5, CH = 32, Y0 = 378, GX = [276, 1140];
    let svg = '', cells = '', box = '', html = '';
    [[GO, '返鄉'], [BACK, '回程']].forEach(([r, name], k) => {
      const H = N.hourly2027[r.corridor], days = Object.keys(H).sort(), X0 = GX[k], W = CW * 24, at = 0.3 + k * 0.3;
      const label = Object.fromEntries(N.forecast.reco.filter((q) => q.corridor === r.corridor).map((q) => [q.date, q.day_label.replace(/(\d)天/, ' $1 天')]));
      svg += Rd.plate(X0, 236, 196, 112);
      html += tx('p wht', X0 + 24, 246, name, at, 'font-weight:800;font-size:36px') + tx('sm wht', X0 + 24, 298, od(r), at);
      html += Rd.led(X0 + 210, 236, W - 210, 112, [{ t: `${md(r.date)}${r.day_label}  ${bh}時約${R(H[r.date].tt[bh])}分`, d: 17 }, { t: `${r.worst_hour}時約${R(r.worst_tt)}分`, d: 17 }], { pitch: 2.4, at: at + 0.3, gap: 4 });
      days.forEach((d, j) => {
        H[d].tt.forEach((v, i) => { cells += G.rect(X0 + i * CW + 1.2, Y0 + j * CH + 1.2, CW - 2.4, CH - 2.4, { fill: C[byRatio(v / H[d].ff)], rx: 4 }); });
        html += tx('sm', X0 - 12, Y0 + j * CH + 1, `${md(d)} ${label[d]}`, at, RT + 'font-size:23px;' + (d === r.date ? 'font-weight:800' : ''));
        if (d === r.date) {
          box += G.rect(X0 - 3, Y0 + j * CH - 3, W + 6, CH + 6, { fill: 'none', stroke: INK, w: 5, rx: 7 });
          box += G.rect(X0 + run[0] * CW - 1, Y0 + j * CH - 3, (run[1] - run[0] + 1) * CW + 2, CH + 6, { fill: 'none', stroke: '#ffffff', w: 11, rx: 6 }) + G.rect(X0 + run[0] * CW - 1, Y0 + j * CH - 3, (run[1] - run[0] + 1) * CW + 2, CH + 6, { fill: 'none', stroke: '#1d4fd7', w: 7, rx: 6 });
        }
      });
      [0, 3, 6, 9, 12, 15, 18, 21].forEach((i) => { html += tx('sm c', X0 + (i + 0.5) * CW, Y0 + days.length * CH + 12, `${i} 時`, at, 'font-size:23px'); });
    });
    const pk = N.eval.decision_test.find((r) => r.model === DD.texts.final_model).peak_bias;
    if (!(pk < 0)) console.error('答案頁：尖峰沒有低估，說法要改');
    const IV = N.eval.intervals[DD.texts.final_model];
    html += sub(`每格為該日該整點出發的預測行車時間；黑框為上方情報板的日期，藍框為該日的建議時段`);
    const lg = Rd.levels(LX, 846, [['ok', `順暢（不塞車時的 ${CR} 倍以內）`], ['slow', `壅塞（${CR}～${JR} 倍）`], ['jam', `嚴重壅塞（${JR} 倍以上）`]], 1.0);
    html += tx('key', LX, 896, `兩趟皆建議 ${E(`${run[0]}～${run[1]}`)} 時出發`, 1.5, 'font-size:42px') + tx('sm', 700, 908, `其他日期不同，例如${EX.day_label}南下 ${exH} 時已壅塞；測試中尖峰平均低估 ${R(-pk)} 分鐘，應預留時間`, 1.6);
    D.page({
      id: 'answer-N1_TXG_TPE', title: `${FY} 年春節預測與出發建議`, dur: 2.4, html: G.svg(svg, 0.3) + G.svg(cells, 0.5) + G.svg(box, 0.9) + lg + html,
      foot: `資料截至 ${ymd(N.design.last_day)}；回程尖峰的預測區間 ${R(BACK.worst_lo)}～${R(BACK.worst_hi)} 分，區間目標涵蓋率 80%、測試結果 ${pc0(IV.coverage)}；其餘 ${T.corridors.length - 2} 條路線見書面報告`,
      short: `返鄉以${GO.day_label}為例，五股到台中，${D.clock(bh)}約 ${R(ttAt(GO, bh))} 分鐘，${D.clock(GO.worst_hour)}約 ${R(GO.worst_tt)} 分鐘。`
        + `回程以${BACK.day_label}為例，${D.clock(bh)}約 ${R(BACK.best_tt)} 分鐘，${D.clock(BACK.worst_hour)}約 ${R(BACK.worst_tt)} 分鐘。`
        + `兩趟都建議 ${run[0]} 到 ${run[1]} 點出發；尖峰平均低估 ${R(-pk)} 分鐘，請預留時間。`,
    });
  }

  // ============================================================ 18 結尾：和封面同一座門架，掛兩面指示牌，各一個 QR code
  {
    const M = 11, QUIET = 4, SW = 620, SH = 612, SY = 330, HEAD = 84;   // M＝一格幾 px；四周留白 4 格是 QR code 的規定，少了會掃不到
    /** 白底深色格；整個碼畫成一條路徑，放大或轉 PDF 才不會在格子之間露出細縫 */
    const code = (q, x, y) => {
      const n = q.rows.length, side = (n + 2 * QUIET) * M;
      let d = '';
      q.rows.forEach((r, j) => { for (const m of r.matchAll(/1+/g)) d += `M${x + (QUIET + m.index) * M} ${y + (QUIET + j) * M}h${m[0].length * M}v${M}h${-m[0].length * M}z`; });
      return G.rect(x, y, side, side, { fill: '#ffffff', rx: 6 }) + `<path d="${d}" fill="#14171a" shape-rendering="crispEdges"/>`;
    };
    const side = (window.QR.repo.rows.length + 2 * QUIET) * M;
    let signs = '', html = sub('掃描 QR code，開啟專案的原始碼與影片示範');
    [[window.QR.repo, 'GitHub 原始碼'], [window.QR.film, '影片示範（45 秒）']].forEach(([q, name], k) => {
      const cx = 960 + (k ? 370 : -370), at = 0.6 + k * 0.2;
      signs += Rd.plate(cx - SW / 2, SY, SW, SH) + code(q, cx - side / 2, SY + HEAD);
      html += tx('key wht c', cx, SY + 18, name, at, 'font-size:40px;font-weight:800');
      html += tx('sm wht c', cx, SY + HEAD + side + 16, q.url.replace('https://', ''), at, 'font-size:25px');
    });
    // 影片介紹的網站和前面的模型是兩種算法，要講清楚。年底：網站日曆到 2027-12-31；26 個：平常日的取樣數（都在 web-next/trip.js）
    html += tx('lab', 1010, 80, '影片中的網站：freeway.tun9i.com', 0.4) + tx('sm', 1010, 134, '可查詢 2027 年底前任何一天的行車時間', 0.4, dim) + tx('sm', 1010, 174, '不用前面的模型，取過去同類日子（如最近 26 個週日）的中位數', 0.4, dim);
    const BG = window.ART.cover_bg, bgH = (1920 * BG.h) / BG.w, gate = Rd.img('gantry', 130, 262, 1660, Rd.Y - 262, 'bare');
    D.page({
      id: 'end', title: '謝謝大家', dur: 2.0, html: G.svg(Rd.img('cover_bg', 0, Rd.Y - 3 - bgH, 1920), 0) + G.svg(gate, 0.3) + G.svg(signs, 0.5) + html,
      foot: 'GitHub 專案包含資料處理與訓練的程式、書面報告和簡報；影片中的手機對話為示意，路線與時間由網站程式實際計算',
      short: '專案的原始碼和 45 秒的影片示範，都可以掃描畫面上的 QR code 開啟。影片裡的網站可以查 2027 年底前的任何一天，取的是過去同類日子的中位數。',
    });
  }
})();
