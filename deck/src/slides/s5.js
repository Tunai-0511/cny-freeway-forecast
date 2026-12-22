/* 5 分鐘版的 8 頁。只在 ?v=5 時定義；id 和完整版相同的頁，D.flow 以後定義的為準，所以完整版不受影響。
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
  // 「塞」全簡報只有這一種定義：要開的時間是不塞時的幾倍。第 2 頁的時速也由它換算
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
    // 右邊的車陣：三線道，一台接一台；離得遠的先畫
    const KIND = ['car', 'suv', 'car', 'car', 'suv', 'car', 'bus', 'car', 'suv'], BODY = ['#f2f4f1', '#c9d0d2', '#8f9ba3', '#f2f4f1', '#5f6a73', '#b9c4c9', '#e8ebe7'];
    const cars = [];
    [0, 1, 2].forEach((i) => { for (let j = 0; j < 17; j++) cars.push({ i, j, z: 1.0 + [0.0, 0.2, 0.08][i] + j * 0.4 }); });
    cars.sort((a, b) => b.z - a.z).forEach(({ i, j, z }) => {
      const s = 1 / z, n = i * 5 + j * 3 + (i ? 0 : 1);
      if (s < 0.1) return;
      svg += Rd.rear(X(lane(1, i), s), Y(s) - 6 * s, 176 * s, BODY[n % BODY.length], { kind: j === 3 && i === 2 ? 'bus' : KIND[n % 6] });
    });
    // 左邊只有兩台，照常開
    [[1, 0.2, '#c9d0d2', 0], [1, 0.62, C.hero, 1]].forEach(([i, s, c, bags]) => { svg += Rd.rear(X(lane(0, i), s), Y(s) - 6 * s, 176 * s, c, { on: false, bags }); });
    html += tx('h1', LX, 46, '連假返鄉，', 0, 'font-size:142px');
    html += tx('h1', LX, 212, '幾點出門最不塞？', 0.1, 'font-size:142px');
    html += tx('p', LX + 4, 390, '用國道 ETC 門架的過路紀錄，猜春節每個整點出發要開多久', 0.3, 'font-size:34px');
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
    const sh = Rd.plate(SX, SY, SW, 116) + shield(SX + 58, SY + 58, 38);
    D.page({
      id: 'cover', name: '封面', dur: 2.0, html: G.svg(svg, 0.5) + G.svg(sh, 0.5) + html, street: false,
      short: `大家好，我們的題目是「連假返鄉，幾點出門最不塞」：用國道 ETC 門架的過路紀錄，猜 ${FY} 年春節返鄉和回程，每個整點出發要開多久。`,
      draw() {
        const poly = (pts, color, seed, o = {}) => V.fill(pts, Object.assign({ color, seed }, o));
        const strip = (x0, x1, a, b, color, seed) => poly([[X(x0, a), Y(a)], [X(x1, a), Y(a)], [X(x1, b), Y(b)], [X(x0, b), Y(b)]], color, seed);
        // 遠山、日出、草地：先鋪底色，再疊一層水彩。水彩會長出邊界外很遠，山稜線以上用白色蓋回去，天空才乾淨
        const curve = (q) => {   // 通過每個點的平滑曲線
          const out = [];
          for (let i = 0; i < q.length - 1; i++) {
            const [p0, p1, p2, p3] = [q[Math.max(0, i - 1)], q[i], q[i + 1], q[Math.min(q.length - 1, i + 2)]];
            for (let k = 0; k < 12; k++) {
              const t = k / 12;
              out.push([0, 1].map((d) => 0.5 * (2 * p1[d] + (p2[d] - p0[d]) * t + (2 * p0[d] - 5 * p1[d] + 4 * p2[d] - p3[d]) * t * t + (3 * p1[d] - p0[d] - 3 * p2[d] + p3[d]) * t * t * t)));
            }
          }
          return out.concat([q[q.length - 1]]);
        };
        const far = curve([[-60, 640], [120, 600], [300, 636], [480, 584], [650, 634], [820, 662], [1000, 630], [1180, 598], [1330, 640], [1500, 602], [1700, 562], [1860, 602], [1990, 588]]);
        const near = curve([[-60, 672], [160, 648], [420, 676], [700, 684], [980, 676], [1260, 684], [1480, 660], [1740, 636], [1990, 662]]);
        const ridgeY = (x) => { const i = Math.max(1, far.findIndex((q) => q[0] >= x)), [p0, p1] = [far[i - 1], far[i]]; return p0[1] + ((p1[1] - p0[1]) * (x - p0[0])) / (p1[0] - p0[0]); };
        const layer = (pts, base, water, seed) => { poly(pts, base, seed); V.fill(pts, { color: water, alpha: 0.7, flat: false, bleed: 0.06, tex: 0.4, border: 0.25, seed: seed + 1 }); };
        layer(far.concat([[1990, H + 8], [-60, H + 8]]), '#cfe5dc', '#7fb3a0', 30);
        layer(near.concat([[1990, H + 8], [-60, H + 8]]), '#9fcbb8', '#3f8a6c', 32);
        layer([[960, H], [1980, H], [1980, 1300], [-60, 1300], [-60, H]], '#d2ead5', '#8fc79c', 34);
        poly([[-60, -60], ...far, [1990, -60]], '#ffffff', 36);
        layer(V.ellipsePts(566, 590, 64, 64, 72).map(([x, y]) => [x, Math.min(y, ridgeY(x))]), '#fbc48a', '#f4772a', 38);
        // 兩條路：柏油、邊線、車道虛線
        WAY.forEach(([a, b], k) => {
          strip(a, b, FAR, 1.02, C.asphalt, 40 + k);
          strip(a + 14, a + 24, FAR, 1.02, k ? C.yellow : C.paint, 42 + k);
          strip(b - 24, b - 14, FAR, 1.02, k ? C.paint : C.yellow, 44 + k);
          [1, 2].forEach((i) => {
            const x = a + 30 + ((b - a - 60) * i) / 3;
            for (let z = 0.99, j = 0; z < 16; z += 0.62, j++) strip(x - 5, x + 5, 1 / (z + 0.3), 1 / z, C.paint, 46 + j);
          });
          const r2 = V.rng(60 + k);
          for (let i = 0; i < 260; i++) { const s = 0.18 + 0.82 * Math.sqrt(r2()); V.dot(X(a + 34 + r2() * (b - a - 68), s), Y(s), 0.6 + s * 0.9, r2() < 0.55 ? C.grit1 : C.grit2, { seed: 70 + i }); }
        });
        // 中央護欄
        const top = (xb, s) => [X(xb, s), Y(s) - 74 * s];
        [[1052, 1084, '#aeb6b3'], [1084, 1136, '#dfe3df'], [1136, 1168, '#c2c9c5']].forEach(([a, b, c], i) => {
          const pa = (s) => (i === 0 ? [X(a, s), Y(s)] : top(a, s)), pb = (s) => (i === 2 ? [X(b, s), Y(s)] : top(b, s));
          poly([pa(FAR), pb(FAR), pb(1.3), pa(1.3)], c, 80 + i);
        });
        [1084, 1136].forEach((x, i) => V.ink([top(x, FAR), top(x, 1.3)], { w: 0.7, wob: 0.4, taper: [2, 0], seed: 84 + i }));
        // 門架橫跨兩條路，情報板掛在橫樑下
        K.gantry(X(WAY[0][0] - 26, GS), X(WAY[1][1] + 26, GS), BY, Y(GS), { seed: 90, bh: 34 });
        [0, 1].forEach((k) => [-110, 110].forEach((d, i) => V.ink([[bx(k) + d, BY + 34], [bx(k) + d, BY + 48]], { w: 1.8, wob: 0.2, taper: [0, 0], seed: 96 + k * 2 + i })));
        [SX + 60, SX + SW - 60].forEach((x, i) => Rd.post(x, SY + 112, 792, 100 + i));
      },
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
    if (!passed || (mark < passed[1] - 8)) console.error(`問題頁：下午那台在里程 ${mark.toFixed(1)}，不能說「才剛過${passed && passed[0]}」`);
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
      cars += Rd.car(xd(at(run, same)), y + SH - 8, 168, k ? '#ffffff' : C.hero, { bags: !k });
    });
    html += tx('key', LX, 246, `${D.clock(HA)}出發`, 0.3) + tx('key', RX, 246, `${E(R(p.tt[HA]))} 分鐘就到五股`, 0.6, RT);
    html += tx('key', LX, 592, `${D.clock(HB)}出發`, 0.5) + tx('key', RX, 592, `${E(R(p.tt[HB]))} 分鐘才到`, 0.8, RT);
    html += tx('p', 452, 604, `早上那台到了，這台才剛過${passed[0]}`, 0.9, 'font-weight:700');
    const cw = 92;
    cities.forEach(([name, km], i) => {
      const x = i === 0 ? LX + cw / 2 : i === cities.length - 1 ? RX - cw / 2 : xm(km);
      rib += Rd.plate(x - cw / 2, 426, cw, 48);
      html += tx('sm wht c', x, 433, name, 0.4, 'font-weight:700');
    });
    html += sub(`以 ${p.date.slice(0, 4)} 年春節${p.day_label}回程、${rn(c.name)}（${R(c.length_km)} 公里）為例`);
    const lg = Rd.levels(LX, 680, [['ok', `順（時速 ${v1} 公里以上）`], ['slow', `塞（${v2}～${v1}）`], ['jam', `很塞（${v2} 以下）`]].filter(([k]) => used.has(k)), 1.0)
      + tx('sm', RX, 680, '白點是每過 30 分鐘開到的地方', 1.0, RT);
    const nN = T.corridors.filter((x) => x.code.endsWith('_TPE')).length, nS = T.corridors.length - nN;
    html += tx('key', LX, 778, `我們要猜 ${FY} 春節，每個整點出發要開多久`, 1.1);
    html += tx('p', LX, 852, `返鄉 ${nS} 條路線、回程 ${nN} 條。資料只到 ${ymd(N.design.last_day)}，等於提前約 ${gapM} 個月猜`, 1.2);
    html += Rd.led(1400, 752, 400, 168, [{ t: '？時出發', d: 21 }, { t: '約？？？分', d: 21 }], { pitch: 3, at: 1.2, gap: 4 });
    const ratio = p.tt[HB] / p.tt[HA];
    D.page({
      id: 'problem', title: `晚 ${HB - HA} 小時出門，要開 ${ratio.toFixed(1)} 倍久`, dur: 2.0,
      html: G.svg(rib, 0.3) + G.svg(cars, 0.7) + lg + html,
      foot: `${SRC}；塞＝要開不塞時的 ${CR} 倍以上，很塞＝${JR} 倍以上；車的位置照每段路當時的實際車速推算`,
      short: `${p.date.slice(0, 4)} 年初四回程，台中到五股，早上 6 點出發，${R(p.tt[HA])} 分鐘就到；下午 4 點出發，要 ${R(p.tt[HB])} 分鐘，是 ${ratio.toFixed(1)} 倍。早上那台到五股時，下午那台才剛過${passed[0]}。`
        + `我們要猜 ${FY} 年春節，返鄉和回程各 ${nS} 條路線。資料只到 ${ymdSay(N.design.last_day).slice(7)}，等於提前約 ${gapM} 個月猜。`,
      draw() {
        Rd.asphalt(LX, YA, RX, YA + SH, { seed: 320 });
        Rd.asphalt(LX, YB, RX, YB + SH, { seed: 340 });
        [1470, 1730].forEach((x, i) => Rd.post(x, 916, Rd.Y, 390 + i));
      },
    });
  }

  // ============================================================ 3 資料與前處理：抓什麼、怎麼整理、接力法
  {
    const GB = R(DL.bytes_total / 1e9), yi = R(ETL.trips_total / 1e8), H0 = 6;
    const run = TR.runs[H0], seg = TR.segs, total = run.first.reduce((a, b) => a + b, 0);
    const hm = (min) => { const m = R(H0 * 60 + min); return `${Math.floor(m / 60)}:${String(m % 60).padStart(2, '0')}`; };
    const steps = ['只留小客車', '一段一段接力算車程', '對上日曆、拿掉颱風天', '換成「不塞時的幾倍」'];
    let svg = '', cars = '', html = '';
    html += sub(`高公局交通資料庫：每台車經過 ETC 門架的時間，共 ${fmt(DL.days)} 天，再加政府辦公日曆`);
    html += tx('key', LX, 246, `${E(yi)} 億趟過路紀錄，整理成 ${E(Math.floor(T.usable_rows / 1e4))} 萬筆`, 0.3);
    html += tx('p', LX, 322, '一筆就是「哪條路、哪天、幾點出發、要開幾分鐘」', 0.4);
    // 右：像里程牌一樣的大牌子，寫整理的 4 步（真的有先後）
    const SX = 1280, SY = 246, SW = 520, SH = 276;
    svg += Rd.plate(SX, SY, SW, SH);
    steps.forEach((s, i) => {
      const y = SY + 24 + i * 58, c = 'font-size:36px;' + (i === 1 ? 'color:#ffd35c' : '');
      html += tx('lab wht', SX + 42, y, String(i + 1), 0.5, c) + tx('lab wht', SX + 96, y, s, 0.5, c);
    });
    // 下：前 4 段路、5 座門架（等距示意，公里數寫在路段下面），最後一台是到五股的時候
    const GX = [224, 506, 788, 1070, 1352], END = 1704, YT = 800, SHH = 92, TY = 576, GY = 652;
    html += tx('lab', LX, 418, `第 2 步怎麼接：${ymd(TR.date)} ${D.clock(H0)}從台中出發`, 0.6, 'color:var(--green)');
    html += tx('p', LX, 464, '開到哪一段，就看那 15 分鐘大家在這段開多久，再接下一段', 0.7);
    let cum = 0;
    GX.forEach((gx, i) => {
      html += tx('key c', gx, TY, hm(cum), 0.8 + i * 0.1);
      cars += Rd.car(gx + 84, YT + SHH - 8, 168, i ? '#ffffff' : C.hero, { bags: !i, op: i ? 0.42 : null });
      if (i < GX.length - 1) {
        html += tx('sm c', (gx + GX[i + 1]) / 2, YT + SHH + 14, `${seg[i].km.toFixed(1)} 公里 <b style="font-weight:800">${run.first[i].toFixed(1)} 分</b>`, 0.9 + i * 0.1);
        cum += run.first[i];
      }
    });
    html += tx('key c', END, TY, hm(total), 1.4) + tx('sm', RX - 112, YT + SHH + 14, `共 <b style="font-weight:800">${R(total)} 分</b>`, 1.4, RT);
    cars += Rd.car(END + 84, YT + SHH - 8, 168, C.hero, { bags: true });
    [1494, 1528, 1562].forEach((x) => { cars += G.dot(x, YT + 50, 7, { fill: C.paint }); });
    [['台中', LX + 46], ['五股', RX - 46]].forEach(([n, x]) => { svg += Rd.plate(x - 46, YT + SHH + 8, 92, 48); html += tx('sm wht c', x, YT + SHH + 15, n, 0.8, 'font-weight:700'); });
    D.page({
      id: 'prep', title: `${GB} GB 過路紀錄，接力成車程表`, dur: 2.0, html: G.svg(svg, 0.4) + G.svg(cars, 0.8) + html,
      foot: `來源：tisvcloud.freeway.gov.tw（TDCS M06A，${ymd(`${DL.first_day.slice(0, 4)}-${DL.first_day.slice(4, 6)}-${DL.first_day.slice(6)}`)}～${ymd(`${DL.last_day.slice(0, 4)}-${DL.last_day.slice(4, 6)}-${DL.last_day.slice(6)}`)}）；data.gov.tw 辦公日曆（資料集 14718）`,
      short: `資料從高公局的交通資料庫抓，每台車經過 ETC 門架都有紀錄，一共 ${fmt(DL.days)} 天、大約 ${GB} GB，再加政府的辦公日曆。`
        + `整理分 4 步：只留小客車；用接力法算車程，看車開到每一段的那 15 分鐘，大家實際開多久，一段接一段；對上日曆、拿掉颱風天；最後換成「不塞時的幾倍」，長短路線才能一起比。`,
      draw() {
        [-44, 44].forEach((dx, i) => Rd.post(SX + SW / 2 + dx, SY + SH, YT + 4, 460 + i, 2.2));
        [...GX, END].forEach((gx, i) => K.gantry(gx - 74, gx + 74, GY, YT + 4, { seed: 400 + i * 10, bh: 24, w: 0.62 }));
        Rd.asphalt(LX, YT, RX, YT + SHH, { seed: 440 });
        for (let i = 0; i < GX.length - 1; i++) K.arrow([[GX[i] + 66, TY + 34], [(GX[i] + GX[i + 1]) / 2, TY + 14], [GX[i + 1] - 66, TY + 32]], { color: K.C.green, w: 0.8, seed: 480 + i, head: 16 });
      },
    });
  }

  // ============================================================ 4 解釋：去年塞，今年照樣塞
  {
    const pc = FO.persist, after = pc.after_cong.pct, free = pc.after_free.pct, S = FO.S, Nn = FO.N;
    const cheng = (p) => (p < 5 ? '不到 1 成' : `約 ${R(p / 10)} 成`);
    const nm = [S.normal.pct, Nn.normal.pct].sort((a, b) => a - b), usual = `${Math.floor(nm[0] / 10)}～${Math.ceil(nm[1] / 10)} 成`;   // 平常日，南下和北上
    const Y0 = 318, LH = 134, STEP = (RX - LX) / 10;
    let svg = '';
    const row = (y, pct) => { for (let i = 0; i < 10; i++) svg += Rd.car(LX + (i + 0.5) * STEP + 74, y, 148, C.jam, { frac: Math.max(0, Math.min(1, pct / 10 - i)) }); };
    row(Y0 + LH - 24, after);
    row(Y0 + 2 * LH - 30, free);
    let html = sub(`一台小車代表一個時段。「塞」＝要開的時間是不塞時的 ${FO.congest_ratio} 倍以上`);
    html += tx('key', LX, 244, `去年塞的 10 個時段，今年 ${E(R(after / 10))} 個又塞`, 0.3);
    html += tx('key', LX, Y0 + 2 * LH + 14, free < 10 ? `去年不塞的 10 個時段，今年不到 ${E(1)} 個塞` : `去年不塞的 10 個時段，今年 ${E(R(free / 10))} 個塞`, 0.6);
    html += tx('key', LX, 730, '<span class="grn">我們的解讀：</span>大家習慣在同一天、同一個時間出門', 1.0);
    html += tx('p', LX, 806, `連假第一天南下，白天<b>${cheng(S.first.pct)}</b>的時段塞；收假日北上<b>${cheng(Nn.last.pct)}</b>；平常日只有 ${usual}`, 1.2);
    html += tx('sm', LX, 868, '這是「一起發生」的比例，不能證明誰造成誰', 1.3, 'color:var(--ink2)');
    D.page({
      id: 'eda-pct', title: `去年這個時段塞，今年 ${R(after / 10)} 成照樣塞`, dur: 2.0, html: G.svg(svg, 0.5) + html,
      foot: `${SRC}；只用 ${FO.until.split('-')[0]} 年底以前的資料；時段＝同一個連假、同一天、同一條路線、同一個整點`,
      short: `資料裡最明顯的規律：去年這個時段塞，今年有 ${R(after)}% 照樣塞；去年不塞的，今年只有 ${R(free)}% 會塞。`
        + '我們的解讀是，大家習慣在同一天、同一個時間出門。'
        + `像連假第一天，南下白天${cheng(S.first.pct)}的時段塞；收假日換北上，${cheng(Nn.last.pct)}。不過這只是一起發生，不能證明誰造成誰。`,
      draw() { Rd.asphalt(LX, Y0, RX, Y0 + 2 * LH, { seed: 520, lanes: [Y0 + LH] }); },
    });
  }

  // ============================================================ 5 訓練：考卷上的一題＋越練越準的曲線
  {
    const X = DD.train_example, c = corr(X.code), Rw = DD.train_rows;
    const tr = N.fitcheck.M4_lgbm.trees, sel = tr.find((r) => r.selected), last = tr[tr.length - 1];
    const [, xm, xd] = X.date.split('-').map(Number), WD = '一二三四五六日';
    const wan = `${Math.floor(Rw.rows / 1e4)} 萬多`, miss = R(X.guess) - R(X.tt);
    let svg = '', html = sub(`${wan}題練習。題目只放 ${gapM} 個月前就知道的事，答案是實際開了幾分鐘`);
    // 左：考卷上的一題，紅筆改答案
    const PX = 160, PV = 356;
    html += tx('key', PX, 268, '模擬考卷', 0.3, 'font-weight:800') + tx('sm', 726, 284, `${X.holiday.slice(0, 4)} 春節`, 0.3, RT);
    svg += G.line(PX, 340, 726, 340, { w: 3 }) + G.line(PX, 346, 726, 346, { w: 1.5 });
    [['哪條路', rn(c.name)], ['哪一天', `${xm}/${xd} ${X.day_label}，星期${WD[X.weekday - 1]}`], ['幾點出發', D.clock(X.hour)], ['往年紀錄', `${R(X.lookup)} 分鐘`]].forEach(([k, v], i) => {
      const y = 364 + i * 62;
      html += tx('sm', PX, y + 5, k, 0.4 + i * 0.1, 'color:var(--ink2)') + tx('p', PV, y, v, 0.4 + i * 0.1);
      svg += G.line(PX, y + 53, 726, y + 53, { stroke: K.C.band, w: 1.5 });
    });
    html += tx('sm', PX, 640, '電腦猜', 0.9, 'color:var(--ink2)') + tx('key', PV, 624, `${R(X.guess)} 分鐘`, 0.9);
    html += tx('sm red', PX, 730, '對答案', 1.1, 'color:var(--red);font-weight:700') + tx('key', PV, 712, `${R(X.tt)} 分鐘`, 1.1, 'color:var(--red);font-weight:800');
    html += tx('p', PV, 790, `${miss > 0 ? '多' : '少'}猜了 ${Math.abs(miss)} 分`, 1.2, 'color:var(--red);font-weight:700');
    // 右：決策樹加到第幾棵 × 平均猜錯幾分鐘
    const X0 = 900, X1 = 1774, Y0 = 700, Y1 = 300;
    const lx = G.lin(Math.log10(tr[0].x), Math.log10(last.x), X0, X1), px = (v) => lx(Math.log10(v)), py = G.lin(3, 6.5, Y0, Y1);
    const ya = G.yAxis({ x0: X0, x1: X1, ticks: [3, 4, 5, 6], py, at: 0.6, size: 26 });
    svg += G.rect(px(sel.x), Y1, X1 - px(sel.x), Y0 - Y1, { fill: '#f7dcd7' }) + ya.svg + G.line(X0, Y0, X1, Y0, { w: 3 });
    const c2 = G.path(tr.map((r) => [px(r.x), py(r.train)]), { stroke: '#7d858b', w: 5, dash: '4 11' })
      + G.path(tr.map((r) => [px(r.x), py(r.valid)]), { stroke: INK, w: 7 }) + G.dot(px(sel.x), py(sel.valid), 11, { fill: C.jam, stroke: '#ffffff', w: 3 });
    html += ya.html + G.xTicks({ ticks: [15, 60, 300, 1800], px, y: Y0 + 12, at: 0.6, size: 26 });
    const val = (r, k, dx, dy, st = '') => tx('sm c', px(r.x) + dx, py(r[k]) + dy, r[k].toFixed(2), 1.2, `font-weight:700;${st}`);
    html += val(tr[0], 'valid', 38, 12) + val(sel, 'valid', -46, 24, 'color:var(--red)') + val(last, 'valid', -34, -46) + val(last, 'train', -92, -4);
    html += tx('sm', X0 - 40, Y1 - 50, '平均猜錯幾分鐘', 0.6, 'color:var(--ink2)') + tx('sm c', (X0 + X1) / 2, Y0 + 48, '決策樹加了幾棵小樹', 0.6, 'color:var(--ink2)');
    html += tx('lab', X0 + 176, py(tr[0].valid) - 62, '模擬考（沒看過的連假）', 1.1) + tx('lab', X0 + 20, py(4.86), '練習題（做過的）', 1.1, 'color:#646c72');
    html += tx('lab', px(sel.x) + 22, Y1 + 14, '死背答案區', 1.3, 'color:var(--red)');
    html += tx('key', X0 - 40, 796, `加到 ${E(sel.x)} 棵就停，再多只是死背`, 1.5);
    html += tx('p', LX, 900, '做法：先拿往年同一天當起點，再一棵一棵加「小樹」（一串是非題），修正還猜錯的地方', 1.6);
    D.page({
      id: 'train', title: '讓電腦做練習題，每題對答案', dur: 2.2, html: G.svg(svg, 0.4) + G.svg(c2, 0.8) + html,
      foot: `曲線是決策樹在 6 個模擬考連假上的平均誤差；${wan}題是全部能用的練習題，決策樹只練連假前後的 ${Math.floor(Rw.win_rows / 1e4)} 萬多題`,
      short: `怎麼訓練？每條路線、每個整點都是一題，題目只放 ${gapM} 個月前就知道的事，答案是實際開了幾分鐘。左邊是模擬考的一題，練習題也長這樣，只是先給電腦看答案。`
        + `以決策樹為例：先拿往年同一天當起點，再一棵一棵加小樹，修正猜錯的地方。練習題越做越準，但沒看過的模擬考到 ${sel.x} 棵就不再進步，再多只是死背。`,
      draw() {
        K.box(K.rr(LX, 250, 646, 610, 8), { fill: '#ffffff', seed: 600, w: 0.7, fillAt: 0, wob: 0.9 });
        K.loop(PV + 92, 742, 128, 42, { turns: 1.0, a0: -2.6, w: 0.8, seed: 605 });
      },
    });
  }

  // ============================================================ 6 預測：2027 春節每一格先猜出來，黑框那格怎麼來的
  {
    const Vt = DD.vote, code = Vt.code, c = corr(code), H = N.hourly2027[code], days = Object.keys(H).sort();
    const label = Object.fromEntries(N.forecast.reco.filter((r) => r.corridor === code).map((r) => [r.date, r.day_label.replace(/(\d)天/, ' $1 天')]));
    const nHyb = N.params.HYB.members.length, Rw = DD.train_rows;
    const X0 = 330, Y0 = 250, CW = 44, CH = 42, GB = Y0 + days.length * CH;
    let svg = '', html = sub(`${rn(c.name)}（返鄉方向），一格是那天那個整點出發。資料用到 ${ymd(Rw.train_end)}`);
    days.forEach((d, j) => {
      const h = H[d];
      h.tt.forEach((v, i) => { svg += G.rect(X0 + i * CW + 1.5, Y0 + j * CH + 1.5, CW - 3, CH - 3, { fill: C[byRatio(v / h.ff)], rx: 5 }); });
      html += tx('sm', X0 - 16, Y0 + j * CH + 4, `${md(d)} ${label[d]}`, 0.4, RT + (d === Vt.date ? 'font-weight:800' : ''));
    });
    [0, 3, 6, 9, 12, 15, 18, 21].forEach((i) => { html += tx('sm c', X0 + i * CW + CW / 2, GB + 6, `${i} 時`, 0.4); });
    const vx = X0 + Vt.hour * CW, vy = Y0 + days.indexOf(Vt.date) * CH;
    const box = G.rect(vx - 3, vy - 3, CW + 6, CH + 6, { fill: 'none', stroke: INK, w: 7, rx: 8 });
    const lg = Rd.levels(X0, GB + 56, [['ok', `順（不塞時的 ${CR} 倍以內）`], ['slow', `塞（${CR}～${JR} 倍）`], ['jam', `很塞（${JR} 倍以上）`]], 1.0);
    html += tx('p', LX, 906, `${T.corridors.length} 條路線 × ${days.length} 天 × 24 個整點，一共猜 ${E(fmt(T.forecast_rows))} 格`, 1.6);
    // 右：黑框那一格怎麼猜出來的
    const PX = 1450, top = [...Vt.members].filter((m) => m.w > 0.0005).sort((a, b) => b.w - a.w);
    html += Rd.led(PX, Y0, RX - PX, 274, [{ t: `${md(Vt.date)}${Vt.day_label}`, d: 22 }, { t: `${Vt.hour}時出發`, d: 22 }, { t: `約${R(Vt.hyb)}分`, d: 22 }], { pitch: 3, at: 1.0, gap: 4 });
    html += tx('lab', PX, 552, '黑框那格怎麼猜的', 1.1);
    top.forEach((m, i) => {
      const y = 606 + i * 48;
      html += tx('sm', PX, y, plain(m.model), 1.2 + i * 0.1) + tx('sm', PX + 246, y, `${R(m.tt)} 分`, 1.2 + i * 0.1, RT + 'font-weight:700') + tx('sm', RX, y, `占 ${R(m.w * 100)}%`, 1.2 + i * 0.1, RT);
    });
    const yy = 606 + top.length * 48 + 6;
    svg += G.line(PX, yy, RX, yy, { w: 3 });
    html += tx('sm', PX, yy + 14, '照比重平均', 1.5, 'font-weight:700') + tx('sm', RX, yy + 14, `${R(Vt.hyb)} 分`, 1.5, RT + 'font-weight:800');
    html += tx('sm', PX, yy + 74, `其他 ${nHyb - top.length} 種猜法占 0%`, 1.6, 'color:var(--ink2)') + tx('sm', PX, yy + 114, `這條路不塞時 ${R(Vt.ff)} 分`, 1.6, 'color:var(--ink2)');
    D.page({
      id: 'fc-how', title: `${FY} 春節的每個整點，先猜出來`, dur: 2.2, html: G.svg(svg, 0.4) + G.svg(box, 0.9) + lg + html,
      foot: `${nHyb} 種猜法照比重平均；比重只用模擬考決定，塞車和不塞的時段各有一組。黑框那格屬於會塞的那組`,
      short: `最後怎麼預測？${nHyb} 種猜法照比重平均，會塞的時候主要聽${plain(top[0].model)}，一共猜 ${fmt(T.forecast_rows)} 個時段。像${Vt.day_label}${D.clock(Vt.hour)}，五股到台中，猜 ${R(Vt.hyb)} 分鐘，是不塞時的 ${R(Vt.hyb / Vt.ff)} 倍。`,
    });
  }

  // ============================================================ 7 正式考：挑時間很準，猜分鐘數沒那麼準
  {
    const FIN = DD.texts.final_model, LK = 'B1_lookup', nHyb = N.params.HYB.members.length;
    const tF = DD.folds.filter((f) => f.split === 'test'), tY = [...new Set(tF.map((f) => f.holiday.slice(0, 4)))].sort();
    const mae = (m) => N.eval.scores_test.find((r) => r.model === m).mae, dec = (m) => N.eval.decision_test.find((r) => r.model === m);
    const lvLo = (l) => N.design.levels.find((x) => x[2] === l)[0];
    const maeC = (m) => { const q = N.eval.by_level_test.filter((r) => r.model === m && lvLo(r.level) >= CR); return q.reduce((a, r) => a + r.mae * r.n, 0) / q.reduce((a, r) => a + r.n, 0); };
    const me = mae(FIN), lk = mae(LK), meC = maeC(FIN), lkC = maeC(LK), rg = dec(FIN).regret, rgL = dec(LK).regret, rnd = dec(FIN).regret_random;
    const rankV = [...N.eval.scores_valid].sort((a, b) => a.mae - b.mae).findIndex((r) => r.model === LK) + 1;
    if (!(lk < me && lkC < meC && rg < 1.5)) console.error('正式考頁：成績變了，標題和說法要改');
    // 上：同時出發，最快的到了，其他的還差幾分鐘。下：平均猜錯幾分鐘。兩張圖同一把尺（1 分鐘＝PM px）
    const PM = 62, X0 = 470, FL = 1700, Y0 = 306, LH = 78;
    let svg = '', cars = '', html = sub(`正式考：拿 ${tY[0]}、${tY[tY.length - 1]} 年的 ${tF.length} 個連假來猜，猜完再對答案`);
    html += tx('lab', LX, 252, '挑白天的出發時間，平均比最快的多開幾分鐘', 0.3) + tx('sm c', FL + 17, 266, '最快的到了', 0.6);
    [['照我們的預測', rg, C.hero, 1], ['翻往年紀錄', rgL, '#ffffff', 1], ['隨便挑', rnd, '#ffffff', 0]].forEach(([k, v, col, dp], i) => {
      const y = Y0 + i * LH, xf = FL - v * PM;
      html += tx('p', X0 - 26, y + 18, k, 0.4 + i * 0.15, RT + (i ? '' : 'font-weight:800'));
      cars += Rd.car(xf, y + LH - 11, 142, col, { bags: !i });
      if (v > 3) cars += G.line(xf + 14, y + 48, FL - 14, y + 48, { stroke: C.led, w: 4 }) + [[xf + 14, 1], [FL - 14, -1]].map(([x, d]) => G.path([[x + d * 13, y + 39], [x, y + 48], [x + d * 13, y + 57]], { stroke: C.led, w: 4 })).join('');
      html += v > 3 ? tx('lab wht c', (xf + FL) / 2, y + 4, `多 ${v.toFixed(0)} 分`, 0.6 + i * 0.15) : tx('lab wht', xf - 164, y + 20, `多 ${v.toFixed(dp)} 分`, 0.6 + i * 0.15, RT);
    });
    for (let j = 0; j < 3 * LH; j += 13) [0, 1].forEach((k) => { svg += G.rect(FL + 4 + k * 13, Y0 + j, 13, Math.min(13, 3 * LH - j), { fill: (j / 13 + k) % 2 ? '#ffffff' : INK }); });   // 終點線
    // 下：猜要開幾分鐘
    const Y2 = 612, BH = 34;
    html += tx('lab', LX, Y2 - 34, '猜要開多久，平均猜錯幾分鐘', 0.9);
    [['全部時段', me, lk], ['會塞的時段', meC, lkC]].forEach(([k, a, b], i) => {
      const y = Y2 + 22 + i * 112;
      html += tx('p', X0 - 26, y + 14, k, 1.0 + i * 0.2, RT);
      [[a, C.hero, '我們'], [b, '#a3abb0', '翻往年紀錄']].forEach(([v, col, who], j) => {
        svg += G.rect(X0, y + j * (BH + 6), v * PM, BH, { fill: col, rx: 4 });
        html += tx('sm', X0 + v * PM + 14, y + j * (BH + 6) - 1, `${who} <b style="font-weight:800">${v < 10 ? v.toFixed(1) : R(v)} 分</b>`, 1.1 + i * 0.2);
      });
    });
    svg += G.line(X0, Y2 + 12, X0, Y2 + 222, { w: 3 });
    html += tx('key', LX, 872, `會塞的時候平均猜錯 ${E(R(meC))} 分鐘，只翻往年紀錄還比較準`, 1.5);
    D.page({
      id: 'fc-test', title: '挑時間很準，猜分鐘數沒那麼準', dur: 2.2, html: G.svg(svg, 0.4) + G.svg(cars, 0.7) + html,
      foot: `隨便挑＝白天 ${N.design.day_hours[1] - N.design.day_hours[0] + 1} 個整點裡排中間的那個；${nHyb} 種猜法合起來的做法，是看過單一猜法的正式考成績後才加入的；翻往年紀錄在模擬考只排第 ${rankV}`,
      short: `準不準？拿 ${tF.length} 個連假做正式考。照預測挑白天的出發時間，平均只比最快的多 ${rg.toFixed(1)} 分鐘，隨便挑要多 ${R(rnd)} 分鐘。`
        + `但要老實說，會塞的時段平均猜錯 ${R(meC)} 分鐘，只翻往年紀錄反而比較準，錯 ${R(lkC)} 分鐘。它在模擬考只排第 ${rankV}，事前看不出來。`,
      draw() { Rd.asphalt(X0, Y0, RX, Y0 + 3 * LH, { seed: 720, lanes: [Y0 + LH, Y0 + 2 * LH] }); },
    });
  }

  // ============================================================ 8 答案：返鄉（連假第一天南下）和回程（最塞那天北上），門架框住各自的圖
  {
    const bh = BACK.best_hour, both = GO.calm_hours.filter((h) => BACK.calm_hours.includes(h)), run = D.hourRuns(both).find(([a, b]) => a <= bh && bh <= b);
    if (!run) console.error('答案頁：返鄉和回程沒有共同的順暢時段，標題要改');
    const Y0 = 868, Y1 = 474, W = 660, bw = W / 24, PN = [[GO, '返鄉', 150], [BACK, '回程', 1020]], PW = 750;   // 門架兩根柱子相距 PW
    const vmax = 300, py = G.lin(0, vmax, Y0, Y1), ticks = [0, 100, 200, 300];
    if (BACK.worst_hi > vmax) console.error('答案頁：範圍超出圖的上緣');
    const braces = [], TK = [1530, 74, 270, 92];   // 「謝謝大家」牌子
    let axis = '', bars = '', ffl = '', html = '';
    PN.forEach(([r, name, PX], k) => {
      const h = N.hourly2027[r.corridor][r.date], X0 = PX + 74, xi = (i) => X0 + (i + 0.5) * bw, at = 0.3 + k * 0.3;
      const ya = G.yAxis({ x0: X0, x1: X0 + W, ticks, py, at, size: 24 });
      axis += ya.svg + G.line(X0, Y0, X0 + W, Y0, { w: 3 });
      html += ya.html;
      h.tt.forEach((v, i) => { bars += G.rect(xi(i) - bw * 0.39, py(v), bw * 0.78, Y0 - py(v), { fill: C[byRatio(v / h.ff)], rx: 4 }); });
      ffl += G.line(X0, py(h.ff), X0 + W, py(h.ff), { stroke: INK, w: 2.5, dash: '3 7' });
      [0, 3, 6, 9, 12, 15, 18, 21].forEach((i) => { html += tx('sm c', xi(i), Y0 + 8, `${i} 時`, at, 'font-size:24px'); });
      // 門架上：左邊綠牌是哪一趟，右邊情報板是答案
      axis += Rd.plate(PX + 22, 290, 216, 156);
      html += tx('key wht', PX + 46, 300, name, at, 'font-weight:800') + tx('sm wht', PX + 46, 358, `${md(r.date)} ${r.day_label}`, at) + tx('sm wht', PX + 46, 391, od(r), at);
      html += Rd.led(PX + 252, 290, PW - 252 - 22, 156, [{ t: `${bh}時出發約${R(h.tt[bh])}分`, d: 21 }, { t: `${r.worst_hour}時出發約${R(r.worst_tt)}分`, d: 21 }], { pitch: 2.5, at: at + 0.3, gap: 6 });
      D.hourRuns(r.calm_hours).forEach(([a, b]) => {
        const y = py(Math.max(...h.tt.slice(a, b + 1))) - 28, tw = 100;   // tw：說明文字的一半寬，不超出圖的右緣
        braces.push([xi(a) - bw * 0.4, xi(b) + bw * 0.4, y]);
        html += tx('lab c', Math.min((xi(a) + xi(b)) / 2, X0 + W - tw), y - 56, `建議 ${a}～${b} 時`, 1.1, 'font-size:28px;color:var(--green)');
      });
      if (r === BACK) {   // 最塞那個整點可能的範圍
        const x = xi(r.worst_hour);
        ffl += G.line(x, py(r.worst_lo), x, py(r.worst_hi), { w: 4 }) + [r.worst_lo, r.worst_hi].map((v) => G.line(x - 9, py(v), x + 9, py(v), { w: 4 })).join('');
        html += tx('sm', x - 22, py(r.worst_hi) - 8, `${r.worst_hour} 時可能要 ${R(r.worst_lo)}～${R(r.worst_hi)} 分`, 1.0, RT + 'font-weight:700');
      }
    });
    const pk = N.eval.decision_test.find((r) => r.model === DD.texts.final_model).peak_bias;
    if (!(pk < 0)) console.error('答案頁：最塞的時間沒有偏低，說法要改');
    html += sub(`長條是那個整點出發要開幾分鐘。越塞越難猜準：塞車日最塞的時間，平均少猜 ${R(-pk)} 分鐘`);
    const lg = Rd.levels(224, 918, [['ok', '順'], ['slow', '塞'], ['jam', '很塞']], 1.0) + tx('sm', PN[0][2] + 74 + W, 918, `虛線：不塞時 ${R(BACK.ff)} 分`, 1.1, RT);
    axis += Rd.plate(...TK);
    html += tx('key wht c', TK[0] + TK[2] / 2, TK[1] + 17, '謝謝大家', 1.6, 'font-weight:800');
    D.page({
      id: 'answer-N1_TXG_TPE', title: `返鄉、回程，${run[0]}～${run[1]} 時出發都順`, dur: 2.4,
      html: G.svg(axis, 0.3) + G.svg(bars, 0.5) + G.svg(ffl, 0.8) + lg + html,
      foot: `緊鄰塞車時段的整點不列入建議（模擬考裡這種整點有 ${R(N.forecast.edge_check.valid.edge_rate * 100)}% 已經塞了）。範圍設計成十次約有八次落在裡面，${D.bandCheck}`,
      short: `結果分兩趟看。返鄉看連假第一天${GO.day_label}，五股到台中，${bh} 時出發約 ${R(ttAt(GO, bh))} 分鐘，最塞 ${GO.worst_hour} 時要 ${R(GO.worst_tt)} 分鐘。`
        + `回程看${BACK.day_label}，台中到五股，${bh} 時約 ${R(BACK.best_tt)} 分鐘，${BACK.worst_hour} 時要 ${R(BACK.worst_tt)} 分鐘。`
        + `兩趟都順的是 ${run[0]} 到 ${run[1]} 時。大塞車的時候，我們通常猜得太少，所以寧可早出門。`,
      draw() {
        [60, TK[2] - 60].forEach((dx, i) => Rd.post(TK[0] + dx, TK[1] + TK[3], 252, 840 + i));
        PN.forEach(([, , PX], k) => K.gantry(PX, PX + PW, 250, Rd.Y, { seed: 800 + k * 20, bh: 30, w: 0.9 }));
        braces.forEach(([x0, x1, y], i) => {
          const m = (x0 + x1) / 2;
          V.ink([[x0, y + 12], [x0 + 6, y], [m - 10, y], [m, y - 13], [m + 10, y], [x1 - 6, y], [x1, y + 12]], { color: K.C.green, w: 1.1, taper: [3, 3], wob: 0.4, seed: 850 + i });
        });
      },
    });
  }

  function ymdSay(s) { const [y, m, d] = s.split('-').map(Number); return `${y} 年 ${m} 月 ${d} 日`; }
})();
