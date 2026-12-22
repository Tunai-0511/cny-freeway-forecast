/* 5 分鐘版的 7 頁（使用者 12/22：做精美一點，參考他的南投客運決賽簡報）。
 * 只在 ?v=5 時定義；id 和完整版相同，D.flow 以後定義的為準，所以完整版不受影響。
 * 每頁：一句話標題 → 一張大圖（真實資料）→ 一兩句話。顏色全簡報一套：順（綠）、塞（橘）、很塞（紅）。
 * 資料線、長條、色格用 SVG 照數值畫；p5.brush 只畫路、門架、指示牌、圈和箭頭。數字全從 data.js、trip.js。 */
(function () {
  if (!D.short) return;
  const tx = D.tx, N = window.N, E = G.em, DD = N.deck, TR = window.TRIP;
  const T = N.target, ETL = N.etl, DL = N.download, FO = N.follow;
  const fmt = (v) => Number(v).toLocaleString('en-US');
  const rn = (s) => s.replace(/^國(\d) /, '國 $1 ');
  const R = Math.round;
  const corr = (code) => T.corridors.find((c) => c.code === code);
  const SRC = '資料：交通部高速公路局 TDCS M06A；行政院人事行政總處辦公日曆';
  const FC = DD.folds.find((f) => f.split === 'forecast'), FY = FC.holiday.slice(0, 4);
  const ymd = (s) => s.split('-').map(Number).join('/');
  const md = (s) => `${+s.slice(5, 7)}/${+s.slice(8, 10)}`;
  const gapM = R(N.design.gap_days / 30);
  const LV = { ok: '#8fcaa8', slow: '#f2a63c', jam: '#c8302c' };
  // 「塞」全簡報只有這一種定義：要開的時間是不塞時的幾倍。第 2 頁的時速也由它換算
  const CR = N.design.congest_ratio, JR = 2;
  const byRatio = (r) => (r < CR ? 'ok' : r < JR ? 'slow' : 'jam');
  // 返鄉＝南下（連假第一天）、回程＝北上（預測最塞那天）；封面和答案頁用同一組
  const GO = N.forecast.reco.find((x) => x.corridor === 'N1_TPE_TXG' && x.date === N.calendar.cny_2027.start);
  const BACK = N.forecast.reco.filter((x) => x.corridor === 'N1_TXG_TPE').reduce((a, b) => (b.worst_tt > a.worst_tt ? b : a));
  const ttAt = (r, h) => N.hourly2027[r.corridor][r.date].tt[h];
  const sub = (s, at = 0.2) => tx('p', 122, 190, s, at, 'font-size:32px;color:var(--ink2);white-space:nowrap');
  const P = (s, x, y, at, size = 34, st = '') => tx('p', x, y, s, at, `font-size:${size}px;white-space:nowrap;${st}`);
  const right = 'transform:translateX(-100%);';

  // ------------------------------------------------------------ 小客車、國道梅花盾牌（SVG）
  let clipN = 0;
  /** 小客車側面朝右；x＝車身中點、y＝輪子著地；frac＝只把左邊這個比例塗上 fill（比例圖用） */
  function car(x, y, w, fill, o = {}) {
    const s = w / 100, st = `stroke="${K.C.ink}" stroke-width="${o.sw || 2.4}" stroke-linejoin="round" vector-effect="non-scaling-stroke"`;
    const body = 'M5 30Q2 30 2 26L3 21Q4 17 10 16L24 14L35 4Q37 2 41 2L65 2Q69 2 72 5L82 14L92 17Q98 18 98 23L98 27Q98 30 95 30Z';
    let g = `<path d="${body}" fill="${o.frac == null ? fill : '#ffffff'}"/>`;
    if (o.frac > 0) {
      const id = `car${clipN++}`;
      g += `<clipPath id="${id}"><rect x="0" y="0" width="${(100 * o.frac).toFixed(1)}" height="42"/></clipPath><path d="${body}" fill="${fill}" clip-path="url(#${id})"/>`;
    }
    g += `<path d="${body}" fill="none" ${st}/>`;
    g += `<path d="M37 6L50 6L50 14L29 14ZM55 6L66 6L75 14L55 14Z" fill="#ffffff" ${st}/>`;
    g += `<rect x="3" y="20" width="5" height="5" fill="${K.C.red}"/><rect x="92" y="20" width="5" height="5" fill="#f4c24a"/>`;
    [23, 77].forEach((cx) => { g += `<circle cx="${cx}" cy="31" r="8" fill="${K.C.ink}"/><circle cx="${cx}" cy="31" r="3" fill="#ffffff"/>`; });
    return `<g transform="translate(${(x - w / 2).toFixed(1)} ${(y - 39 * s).toFixed(1)}) scale(${s.toFixed(3)})">${g}</g>`;
  }
  D.carSvg = car;
  /** 國道路線標誌：梅花形白底黑框（號碼在文字層） */
  function shield(cx, cy, r) {
    const J = [0, 1, 2, 3, 4].map((k) => { const a = ((-54 + 72 * k) * Math.PI) / 180; return [cx + 0.72 * r * Math.cos(a), cy + 0.72 * r * Math.sin(a)]; });
    let d = `M${J[4][0].toFixed(1)} ${J[4][1].toFixed(1)}`;
    J.forEach((p) => { d += `A${0.43 * r} ${0.43 * r} 0 0 1 ${p[0].toFixed(1)} ${p[1].toFixed(1)}`; });
    return `<path d="${d}Z" fill="#ffffff" stroke="${K.C.ink}" stroke-width="3.5" stroke-linejoin="round"/>`;
  }
  /** 圖例：順／塞／很塞 */
  function levels(x, y, items, at) {
    let svg = '', html = '', cx = x;
    items.forEach(([k, label]) => {
      svg += G.rect(cx, y + 8, 30, 20, { fill: LV[k], rx: 4 });
      html += tx('sm', cx + 40, y + 3, label, at, 'font-size:24px;color:var(--ink)');
      cx += 40 + G.tw(label, 24) + 44;
    });
    return G.svg(svg, at) + html;
  }
  /** 路面（畫布）：淡灰路身、兩條路緣、中間車道虛線 */
  function road(t, x0, x1, yTop, yBot, at, seed) {
    const rv = K.at(t, at, 0.8, V.E.io2);
    if (rv <= 0) return;
    K.box([[x0, yTop], [x0 + (x1 - x0) * rv, yTop], [x0 + (x1 - x0) * rv, yBot], [x0, yBot]], { fill: '#eef0ec', noInk: true, fillAt: 0, seed });
    [yTop, yBot].forEach((y, i) => V.ink([[x0, y], [(x0 + x1) / 2, y - 2], [x1, y]], { smooth: true, w: 1.1, reveal: rv, taper: [8, 8], wob: 0.8, seed: seed + 1 + i }));
    const mid = (yTop + yBot) / 2;
    for (let i = 0, x = x0 + 30; x < x1 - 50; i++, x += 96) {
      const r = V.clamp(K.at(t, at + 0.3, 0.8) * 24 - i);
      if (r > 0) V.ink([[x, mid], [x + 46, mid]], { brush: 'gray', color: K.C.pencil, w: 1.0, reveal: r, taper: [3, 3], wob: 0.3, seed: seed + 10 + i, step: 6 });
    }
  }

  // ============================================================ 1 封面：國道上的車流、門架上的情報板
  {
    const r = GO, bh = BACK.best_hour;   // 早上那個整點和答案頁同一個
    const A = window.AUTHOR || {}, fill = (v) => (v ? v : '<span style="background:#f4c95a">（請填寫）</span>');
    const od = r.name.split(' ')[1];
    let html = '', svg = '';
    html += tx('h1', 120, 92, '連假返鄉，', 0, 'font-size:132px');
    html += tx('h1', 120, 244, '幾點出門最不塞？', 0.12, 'font-size:132px');
    html += P('用國道 ETC 門架的過路紀錄，猜春節返鄉、回程每個整點出發要開多久', 124, 428, 0.35, 40);
    html += P('資料科學期末報告　2026 年 12 月', 124, 510, 0.5, 30, 'color:var(--ink2)');
    html += P(`姓名：${fill(A.name)}　學號：${fill(A.id)}`, 124, 556, 0.5, 30, 'color:var(--ink2)');
    // 左邊的方向指示牌：梅花路線標誌＋往哪裡
    svg += shield(222, 728, 50);
    html += tx('lab', 222, 702, '1', 0.7, 'font-size:44px;transform:translateX(-50%)');
    html += tx('lab wht', 296, 690, `往 ${od.split('→')[1]}`, 0.7, 'font-size:40px');
    html += tx('sm wht', 298, 742, `${od.split('→')[0]}出發`, 0.7, 'font-size:24px;color:#d7e9e0');
    // 情報板的字
    html += tx('led', 1230, 612, `${r.day_label}返鄉　${od}`, 1.0, 'font-size:34px');
    html += tx('led', 1230, 668, `${bh}時出發　約${R(ttAt(r, bh))}分`, 1.15, 'font-size:50px');
    html += tx('led', 1230, 736, `${r.worst_hour}時出發　約${R(r.worst_tt)}分`, 1.3, 'font-size:50px');
    // 車流：左邊順（稀疏、綠），右邊回堵（密、紅）
    [[260, 916], [640, 916], [420, 968], [850, 968]].forEach(([x, y]) => { svg += car(x, y, 100, LV.ok); });
    [[1010, 916], [1150, 916], [1262, 916], [1370, 916], [1474, 916], [1578, 916], [1682, 916], [1786, 916],
      [1096, 968], [1210, 968], [1318, 968], [1424, 968], [1530, 968], [1634, 968], [1738, 968], [1840, 968]].forEach(([x, y], i) => {
      svg += car(x, y, 96, i < 1 || i === 8 ? LV.slow : LV.jam);
    });
    html = G.svg(svg, 0.6) + html;
    D.page({
      id: 'cover', name: '封面', dur: 2.0, html, street: false,
      short: `大家好，我們的題目是「連假返鄉，幾點出門最不塞」：用國道 ETC 門架的過路紀錄，猜 ${FY} 年春節返鄉和回程，每個整點出發要開多久。`,
      draw(t) {
        // 遠山
        V.ink([[40, 846], [190, 806], [300, 836], [430, 790], [590, 838], [760, 812], [930, 846], [1040, 828], [1180, 848], [1330, 832], [1470, 850], [1620, 824], [1760, 846], [1880, 836]], { smooth: true, brush: 'gray', color: K.C.pencil, w: 1.1, reveal: K.at(t, 0.3, 0.8), taper: [20, 20], wob: 0.8, seed: 3001 });
        road(t, 40, 1880, 860, 978, 0.2, 3010);
        // 指示牌和立柱
        const s = K.at(t, 0.55, 0.45);
        V.ink([[280, 790], [280, 858]], { w: 2.2, reveal: s, taper: [2, 2], wob: 0.3, seed: 3101 });
        K.guide(150, 662, 320, 130, { reveal: s, seed: 3102 });
        // 門架＋掛在橫樑下的情報板
        K.gantry(1140, 1830, 540, 858, { reveal: K.at(t, 0.7, 0.6), seed: 3200, bh: 34 });
        const c = K.at(t, 0.9, 0.4);
        [1290, 1690].forEach((x, i) => V.ink([[x, 574], [x, 594]], { w: 1.8, reveal: c, taper: [1, 1], wob: 0.2, seed: 3210 + i }));
        K.cms(1196, 594, 578, 214, { reveal: c, post: false, seed: 3220 });
      },
    });
  }

  // ============================================================ 2 問題：同一條路，兩個出發時間，車開到哪裡
  {
    const p = DD.problem, c = corr(p.code), seg = TR.segs, L = TR.length;
    const X0 = 430, X1 = 1540, W = X1 - X0;
    const xd = (km) => X0 + (km / L) * W;                       // 出發後開了幾公里 → x
    const vf = L / (p.ff / 60), v1 = R(vf / CR), v2 = R(vf / JR);   // 不塞時的平均時速，和 1.3 倍、2 倍換算出來的時速
    const xm = (mark) => xd(TR.segs[0].from - mark);            // 國道里程 → x
    /** 出發 min 分鐘時開到第幾公里 */
    const at = (run, min) => {
      let t = 0, d = 0;
      for (let i = 0; i < seg.length; i++) {
        if (t + run.min[i] >= min) return d + (seg[i].km * (min - t)) / run.min[i];
        t += run.min[i]; d += seg[i].km;
      }
      return d;
    };
    const rows = [[6, 424], [16, 624]];
    let svg = '', cars = '', html = '';
    const used = new Set();
    const cities = [['台中', TR.segs[0].from], ['苗栗', 132], ['新竹', 95], ['中壢', 62], ['五股', 34]];
    cities.forEach(([name, km], i) => {
      if (i > 0 && i < cities.length - 1) svg += G.line(xm(km), 318, xm(km), 668, { stroke: K.C.band, w: 2, dash: '3 8' });
      html += tx('sm c', xm(km), 674, name, 0.4, 'font-size:26px;color:var(--ink)');
    });
    rows.forEach(([h, y], k) => {
      const run = TR.runs[h], at0 = 0.5 + k * 0.5;
      let d = 0;
      seg.forEach((s, i) => {
        const lv = byRatio(run.min[i] / ((s.km / vf) * 60));
        used.add(lv);
        svg += G.rect(xd(d), y, (s.km / L) * W + 0.6, 24, { fill: LV[lv] });
        d += s.km;
      });
      svg += G.line(X0, y - 8, X0, y + 32, { stroke: K.C.ink, w: 5 }) + G.line(X1, y - 8, X1, y + 32, { stroke: K.C.ink, w: 5 });
      for (let m = 30; m < run.total - 10; m += 30) {
        const x = xd(at(run, m));
        cars += car(x, y - 2, 62, '#ffffff');
        html += tx('sm c', x, y - 62, `${m}分`, at0 + 0.3, 'font-size:22px');
      }
      cars += car(X1 + 2, y - 2, 74, k ? LV.jam : LV.ok);
      html += tx('lab', 122, y - 12, D.clock(h) + '出發', at0, 'font-size:40px');
      html += P(`${E(R(p.tt[h]))} 分鐘到`, 1612, y - 24, at0 + 0.6, 40);
    });
    html += sub(`以 ${p.date.slice(0, 4)} 年春節${p.day_label}回程、${rn(c.name)}（${R(c.length_km)} 公里）為例。小車是每過 30 分鐘開到的地方`);
    const lg = levels(430, 736, [['ok', `順（時速 ${v1} 公里以上）`], ['slow', `塞（${v2}～${v1} 公里）`], ['jam', `很塞（${v2} 公里以下）`]].filter(([k]) => used.has(k)), 1.4);
    const nN = T.corridors.filter((x) => x.code.endsWith('_TPE')).length, nS = T.corridors.length - nN;
    html += P(`我們要猜 ${FY} 春節 ${T.corridors.length} 條路線（返鄉 ${nS} 條、回程 ${nN} 條），每個整點出發要開多久`, 122, 818, 1.6, 38);
    html += P(`資料只到 ${ymd(N.design.last_day)}，離要猜的第一天還有 ${N.design.gap_days} 天，等於提前約 ${gapM} 個月猜`, 122, 880, 1.7, 32, 'color:var(--ink2)');
    const ratio = p.tt[16] / p.tt[6];
    D.page({
      id: 'problem', title: `晚 ${16 - 6} 小時出門，要開 ${ratio.toFixed(1)} 倍久`, dur: 2.6,
      html: G.svg(svg, 0.3) + G.svg(cars, 0.9) + lg + html,
      foot: `${SRC}；塞＝要開不塞時的 ${CR} 倍以上，很塞＝${JR} 倍以上；車的位置照每段路當時的實際車速推算`,
      short: `先看問題有多大。${p.date.slice(0, 4)} 年初四回程，台中到五股，早上 6 點出發，${R(p.tt[6])} 分鐘就到；下午 4 點出發，要 ${R(p.tt[16])} 分鐘，是 ${ratio.toFixed(1)} 倍，超過一半的路都很塞。`
        + `我們要猜 ${FY} 年春節，返鄉和回程各 ${nS} 條路線。資料只到 ${ymdSay(N.design.last_day).slice(7)}，等於提前約 ${gapM} 個月猜。`,
    });
  }

  // ============================================================ 3 資料與前處理：抓什麼、怎麼整理、接力法
  {
    const GB = R(DL.bytes_total / 1e9), yi = R(ETL.trips_total / 1e8);
    const run = TR.runs[6], seg = TR.segs, total = run.first.reduce((a, b) => a + b, 0);
    const hm = (min) => { const m = R(6 * 60 + min); return `${Math.floor(m / 60)}:${String(m % 60).padStart(2, '0')}`; };
    let svg = '', cars = '', html = '';
    // 上排：前處理 4 步（真的有先後順序）
    const steps = ['只留小客車', '一段段接力算車程', '對上日曆、拿掉颱風天', '換成「不塞時的幾倍」'];
    let x = 122;
    steps.forEach((s, i) => {
      const w = 68 + G.tw(s, 30) + 28, at = 0.4 + i * 0.15, hi = i === 1;
      svg += G.rect(x, 262, w, 62, { rx: 31, fill: hi ? '#e4f1ea' : '#ffffff', stroke: hi ? K.C.green : K.C.ink, w: 2.5 });
      svg += G.dot(x + 34, 293, 20, { fill: hi ? K.C.green : K.C.ink });
      html += tx('lab wht c', x + 34, 275, String(i + 1), at, 'font-size:26px');
      html += tx('lab', x + 66, 274, s, at, 'font-size:30px');
      x += w;
      if (i < steps.length - 1) {
        svg += G.line(x + 12, 293, x + 46, 293, { w: 2.5 }) + G.path([[x + 36, 284], [x + 47, 293], [x + 36, 302]], { w: 2.5 });
        x += 60;
      }
    });
    html += tx('lab', 122, 364, `第 2 步怎麼接：${ymd(TR.date)} 早上 6 點從台中出發，一座門架接一座`, 0.9, 'font-size:32px;color:var(--green)');
    // 中間：前 4 段路、5 座門架（等距示意，公里數寫在路段上）
    const GX = [220, 510, 800, 1090, 1380], ROAD = 650;
    let cum = 0;
    GX.forEach((gx, i) => {
      html += tx('lab c', gx, 424, hm(cum), 1.1 + i * 0.2, 'font-size:40px');
      if (i < GX.length - 1) {
        const mx = (gx + GX[i + 1]) / 2;
        html += tx('sm c', mx, ROAD + 40, `${seg[i].km.toFixed(1)} 公里`, 1.2 + i * 0.2, 'font-size:24px');
        html += tx('p c', mx, ROAD + 70, `開 ${E(run.first[i].toFixed(1))} 分`, 1.2 + i * 0.2, 'font-size:30px;white-space:nowrap');
        cum += run.first[i];
      }
    });
    cars += car(GX[0], ROAD - 4, 104, LV.ok);
    GX.slice(1).forEach((gx) => { cars += `<g opacity="0.32">${car(gx, ROAD - 4, 104, '#ffffff')}</g>`; });
    html += tx('sm c', GX[0], ROAD + 40, '台中', 1.0, 'font-size:24px;color:var(--ink)');
    html += tx('h2', 1470, 556, '……', 2.1, 'font-size:52px');
    html += tx('lab wht c', 1710, 522, `${hm(total)} 到五股`, 2.2, 'font-size:40px');
    html += tx('sm wht c', 1710, 580, `一共 ${R(total)} 分鐘`, 2.25, 'font-size:28px;color:#d7e9e0');
    html += P('每一段都用「車開到那裡的那 15 分鐘」大家實際開了多久；到下一座門架，換下一個時間的數字', 122, 790, 2.3, 32);
    html += P(`${E(yi)} 億趟過路紀錄，整理成 ${E(Math.floor(T.usable_rows / 1e4))} 萬筆「哪條路、哪天、幾點出發、要開幾分鐘」`, 122, 862, 2.45, 38);
    html += sub(`高公局交通資料庫裡每台車經過 ETC 門架的時間（${fmt(DL.days)} 天），加上政府辦公日曆`);
    D.page({
      id: 'prep', title: `${GB} GB 過路紀錄，接力成車程表`, dur: 2.8, html: G.svg(svg, 0.3) + G.svg(cars, 1.3) + html,
      foot: `來源：tisvcloud.freeway.gov.tw（TDCS M06A，${ymd(`${DL.first_day.slice(0, 4)}-${DL.first_day.slice(4, 6)}-${DL.first_day.slice(6)}`)}～${ymd(`${DL.last_day.slice(0, 4)}-${DL.last_day.slice(4, 6)}-${DL.last_day.slice(6)}`)}）；data.gov.tw 辦公日曆（資料集 14718）`,
      short: `資料從高公局的交通資料庫抓，每台車經過 ETC 門架都有紀錄，一共 ${fmt(DL.days)} 天、大約 ${GB} GB，再加政府的辦公日曆。`
        + `整理分 4 步：只留小客車；用接力法算車程，看車開到每一段的那 15 分鐘，大家實際開多久，一段接一段；對上日曆、拿掉颱風天；最後換成「不塞時的幾倍」，長短路線才能一起比。`,
      draw(t) {
        road(t, 122, 1470, ROAD - 6, ROAD + 34, 0.8, 3300);
        GX.forEach((gx, i) => K.gantry(gx - 46, gx + 46, 486, ROAD - 8, { reveal: K.at(t, 0.9 + i * 0.2, 0.5), seed: 3400 + i * 20, bh: 24, w: 0.55 }));
        for (let i = 0; i < GX.length - 1; i++) {
          K.arrow([[GX[i] + 66, 470], [(GX[i] + GX[i + 1]) / 2, 450], [GX[i + 1] - 66, 468]], { color: K.C.green, reveal: K.at(t, 1.2 + i * 0.2, 0.3), seed: 3500 + i, head: 16 });
        }
        V.ink([[1710, 640], [1710, 690]], { w: 1.4, reveal: K.at(t, 2.1, 0.3), taper: [2, 2], wob: 0.3, seed: 3601 });
        K.guide(1570, 500, 280, 140, { reveal: K.at(t, 2.1, 0.45), seed: 3602 });
      },
    });
  }

  // ============================================================ 4 解釋：去年塞，今年照樣塞
  {
    const pc = FO.persist, after = pc.after_cong.pct, free = pc.after_free.pct, S = FO.S, Nn = FO.N, cr = FO.congest_ratio;
    const cheng = (p) => (p < 5 ? '不到 1 成' : `約 ${R(p / 10)} 成`);
    let svg = '', html = '';
    const row = (y, pct, fillc) => {
      for (let i = 0; i < 10; i++) svg += car(196 + i * 134, y, 116, fillc, { frac: Math.max(0, Math.min(1, pct / 10 - i)) });
    };
    html += tx('lab', 122, 270, '去年塞的 10 個時段，今年', 0.3, 'font-size:36px');
    row(400, after, LV.jam);
    html += P(`${E(R(after / 10))} 個又塞`, 1560, 340, 0.7, 48);
    html += tx('lab', 122, 452, '去年不塞的 10 個時段，今年', 0.9, 'font-size:36px');
    row(582, free, LV.jam);
    html += P(free < 10 ? `不到 ${E(1)} 個塞` : `${E(R(free / 10))} 個塞`, 1560, 522, 1.3, 48);
    html += tx('lab', 122, 660, '我們的解讀', 1.5, 'font-size:30px;color:var(--green)');
    html += P('大家習慣在同一天、同一個時間出門，所以每年塞的時候差不多', 122, 704, 1.55, 44, 'font-weight:700');
    html += P(`像連假第一天，南下白天 ${E(cheng(S.first.pct))}的時段塞；收假日換北上，${E(cheng(Nn.last.pct))}（平常日只有 1～2 成）`, 122, 796, 1.8, 36);
    html += P('這是「一起發生」的比例，不能證明誰造成誰', 122, 872, 1.9, 26, 'color:var(--ink2)');
    html += sub(`「塞」＝要開的時間是不塞時的 ${cr} 倍以上。一台小車代表一個時段`);
    const until = FO.until.split('-')[0];
    D.page({
      id: 'eda-pct', title: `去年這個時段塞，今年 ${R(after / 10)} 成照樣塞`, dur: 2.6, html: G.svg(svg, 0.5) + html,
      foot: `${SRC}；只用 ${until} 年底以前的資料；時段＝同一個連假、同一天、同一條路線、同一個整點，和前一年比`,
      short: `資料裡最明顯的規律：去年這個時段塞，今年有 ${R(after)}% 照樣塞；去年不塞的，今年只有 ${R(free)}% 會塞。`
        + '我們的解讀是，大家習慣在同一天、同一個時間出門。'
        + `像連假第一天，南下白天${cheng(S.first.pct)}的時段塞；收假日換北上，${cheng(Nn.last.pct)}。不過這只是一起發生，不能證明誰造成誰。`,
    });
  }

  // ============================================================ 5 訓練：一題長什麼樣＋越練越準的曲線
  {
    const X = DD.train_example, c = corr(X.code), Rw = DD.train_rows;
    const tr = N.fitcheck.M4_lgbm.trees, sel = tr.find((r) => r.selected), last = tr[tr.length - 1];
    const [, xm, xd] = X.date.split('-').map(Number), WD = '一二三四五六日';
    const wan = `${Math.floor(Rw.rows / 1e4)} 萬多`;
    let svg = '', html = '';
    // 左：考卷上的一題
    html += tx('lab', 170, 294, `一題長這樣（${X.holiday.slice(0, 4)} 春節，模擬考）`, 0.3, 'font-size:33px');
    const Q = [['哪條路', rn(c.name)], ['哪一天', `${xm}/${xd} ${X.day_label}，星期${WD[X.weekday - 1]}`], ['幾點出發', D.clock(X.hour)], ['查往年紀錄', `猜 ${R(X.lookup)} 分鐘`]];
    Q.forEach(([k, v], i) => {
      const y = 368 + i * 62;
      html += tx('sm', 170, y + 5, k, 0.45 + i * 0.1, 'font-size:26px');
      html += tx('p', 350, y, v, 0.45 + i * 0.1, 'font-size:32px;white-space:nowrap');
      svg += G.line(170, y + 50, 720, y + 50, { stroke: K.C.band, w: 1.5 });
    });
    html += tx('sm', 170, 646, '猜完才對答案，實際開了', 1.0, 'font-size:26px;color:var(--ink)');
    html += P(`${E(R(X.tt))} 分鐘`, 170, 692, 1.1, 60);
    const miss = R(X.guess) - R(X.tt);
    html += P(`電腦猜 ${R(X.guess)} 分鐘，${miss > 0 ? '多' : '少'}了 ${Math.abs(miss)} 分`, 172, 786, 1.15, 26, 'color:var(--ink2)');
    // 右：決策樹加到第幾棵 × 平均猜錯幾分鐘
    const X0 = 930, X1 = 1780, Y0 = 690, Y1 = 320, lo = 3, hi = 6.5;
    const lx = G.lin(Math.log10(tr[0].x), Math.log10(last.x), X0, X1), px = (v) => lx(Math.log10(v)), py = G.lin(lo, hi, Y0, Y1);
    const ya = G.yAxis({ x0: X0, x1: X1, ticks: [3, 4, 5, 6], py, at: 0.6, size: 24 });
    svg += G.rect(px(sel.x), Y1, X1 - px(sel.x), Y0 - Y1, { fill: '#f3c3bb', fo: 0.35 }) + ya.svg + G.line(X0, Y0, X1, Y0, { w: 2.5 });
    const c2 = G.path(tr.map((r) => [px(r.x), py(r.train)]), { stroke: K.C.ink2, w: 3.5, dash: '10 8' })
      + G.path(tr.map((r) => [px(r.x), py(r.valid)]), { stroke: K.C.ink, w: 5 })
      + G.dot(px(sel.x), py(sel.valid), 9, { fill: K.C.red });
    html += ya.html;
    const val = (r, k, dy, st = '', dx = 0) => tx('sm c', px(r.x) + dx, py(r[k]) + dy, r[k].toFixed(2), 1.3, `font-size:24px;color:var(--ink);${st}`);
    html += val(tr[0], 'valid', 12, '', 40) + val(sel, 'valid', 26, 'color:var(--red);font-weight:700') + val(last, 'valid', -40) + val(last, 'train', -40);
    html += G.xTicks({ ticks: [15, 60, 300, 1800], px, y: Y0 + 12, at: 0.6, size: 24 });
    html += tx('sm c', (X0 + X1) / 2, Y0 + 46, '決策樹加了幾棵小樹', 0.6, 'font-size:24px');
    html += tx('sm', X0 - 36, Y1 - 58, '平均猜錯幾分鐘', 0.6, 'font-size:24px');
    html += tx('lab', X0 + 14, py(tr[0].valid) - 62, '模擬考（沒看過的連假）', 1.2, 'font-size:28px');
    html += tx('sm', X0 + 14, py(3.75), '練習題（做過的）', 1.2, 'font-size:26px;color:var(--ink)');
    html += tx('lab', px(sel.x) + 16, Y1 + 10, '死背答案區', 1.4, 'font-size:28px;color:var(--red)');
    html += P(`樹加到 ${E(sel.x)} 棵以後，模擬考就不再進步，再多只是死背`, X0 - 36, 778, 1.6, 34);
    html += P('做法：先拿往年同一天當起點，再一棵一棵加「小樹」（一串是非題），專門修正還猜錯的地方', 122, 866, 1.8, 32);
    html += sub(`訓練＝讓電腦做 ${wan}題練習、每題對答案。題目只放 ${gapM} 個月前就知道的事`);
    D.page({
      id: 'train', title: '讓電腦做練習題，每題對答案', dur: 2.8, html: G.svg(svg, 0.4) + G.svg(c2, 0.9) + html,
      foot: `曲線是決策樹在 6 個模擬考連假上的平均誤差；${wan}題是全部能用的練習題，決策樹只練連假前後的 ${Math.floor(Rw.win_rows / 1e4)} 萬多題`,
      short: `怎麼訓練？每條路線、每個整點都是一題，題目只放 ${gapM} 個月前就知道的事，答案是實際開了幾分鐘。左邊是模擬考的一題，練習題也長這樣，只是先給電腦看答案。`
        + `以決策樹為例：先拿往年同一天當起點，再一棵一棵加小樹，修正猜錯的地方。練習題越做越準，但沒看過的模擬考到 ${sel.x} 棵就不再進步，再多只是死背，所以停在 ${sel.x} 棵。`,
      draw(t) {
        K.box(K.rr(132, 262, 640, 570, 14), { fill: '#ffffff', ink: K.C.ink2, reveal: K.at(t, 0.2, 0.6), seed: 3700, w: 0.45, fillAt: 0.3 });
        V.ink([[170, 634], [720, 632]], { w: 0.8, reveal: K.at(t, 0.9, 0.4), taper: [4, 4], wob: 0.8, seed: 3701 });
        K.loop(px(sel.x), py(sel.valid), 30, 26, { reveal: K.at(t, 1.5, 0.5), seed: 3702 });
      },
    });
  }

  // ============================================================ 6 預測：2027 春節每一格先猜出來，正式考成績照實寫
  {
    const Vt = DD.vote, code = Vt.code, c = corr(code), H = N.hourly2027[code], days = Object.keys(H).sort(), FIN = DD.texts.final_model;
    const label = Object.fromEntries(N.forecast.reco.filter((r) => r.corridor === code).map((r) => [r.date, r.day_label.replace(/(\d)天/, ' $1 天')]));
    const tF = DD.folds.filter((f) => f.split === 'test'), tY = [...new Set(tF.map((f) => f.holiday.slice(0, 4)))].sort();
    const nHyb = N.params.HYB.members.length, Rw = DD.train_rows;
    // 正式考成績：全部時段、會塞的時段、照農曆查表、照預測挑時間比真正最快的多幾分
    const mae = (m, set = 'scores_test') => N.eval[set].find((r) => r.model === m).mae;
    const LK = 'B1_lookup', me = mae(FIN), lk = mae(LK), dec = N.eval.decision_test.find((r) => r.model === FIN);
    const cong = N.eval.by_level_test.filter((r) => r.model === FIN && N.design.levels.find((l) => l[2] === r.level)[0] >= CR);
    const meC = cong.reduce((a, r) => a + r.mae * r.n, 0) / cong.reduce((a, r) => a + r.n, 0);
    const rankV = [...N.eval.scores_valid].sort((a, b) => a.mae - b.mae).findIndex((r) => r.model === LK) + 1;
    if (!(lk < me)) console.error('fc-how：照農曆查表沒有比較準，畫面和講稿的說法要改');
    const X0 = 330, Y0 = 312, CW = 42, CH = 32, GB = Y0 + days.length * CH;
    let svg = '', html = '';
    html += tx('lab', 122, 258, `${rn(c.name)}（返鄉方向）：一格＝那天那個整點出發`, 0.3, 'font-size:30px');
    days.forEach((d, j) => {
      const h = H[d];
      h.tt.forEach((v, i) => { svg += G.rect(X0 + i * CW + 1.5, Y0 + j * CH + 1.5, CW - 3, CH - 3, { fill: LV[byRatio(v / h.ff)], rx: 4 }); });
      html += tx('sm', X0 - 14, Y0 + j * CH + 2, `${md(d)} ${label[d]}`, 0.5 + j * 0.04, `${right}font-size:22px;color:var(--ink)`);
    });
    [0, 3, 6, 9, 12, 15, 18, 21].forEach((i) => { html += tx('sm c', X0 + i * CW + CW / 2, GB + 6, `${i} 時`, 0.5, 'font-size:22px'); });
    const vx = X0 + Vt.hour * CW, vy = Y0 + days.indexOf(Vt.date) * CH;
    const box = G.rect(vx - 2, vy - 2, CW + 4, CH + 4, { fill: 'none', stroke: K.C.ink, w: 6, rx: 6 });
    const lg = levels(X0, GB + 42, [['ok', `順（不到 ${CR} 倍）`], ['slow', `塞（${CR}～${JR} 倍）`], ['jam', `很塞（${JR} 倍以上）`]], 1.2);
    // 右：黑框那一格怎麼猜出來的
    const RX = 1420;
    html += tx('lab', RX, 312, '黑框那一格', 1.3, 'font-size:34px');
    html += tx('sm', RX, 360, `${md(Vt.date)}（${Vt.day_label}）${D.clock(Vt.hour)}出發`, 1.3, 'font-size:26px;color:var(--ink)');
    const top = [...Vt.members].filter((m) => m.w > 0.0005).sort((a, b) => b.w - a.w);
    top.forEach((m, i) => {
      const y = 422 + i * 62;
      html += tx('p', RX, y, DD.texts.labels[m.model].replace(/（.*）/, ''), 1.4 + i * 0.1, 'font-size:30px;white-space:nowrap');
      html += tx('p', RX + 220, y, `猜 ${R(m.tt)} 分`, 1.45 + i * 0.1, 'font-size:30px;white-space:nowrap');
      html += tx('sm', RX + 356, y + 6, `比重 ${R(m.w * 100)}%`, 1.45 + i * 0.1, 'font-size:24px');
    });
    const yy = 422 + top.length * 62 + 8;
    svg += G.line(RX, yy, RX + 460, yy, { w: 2.5 });
    html += P(`照比重平均 ${E(R(Vt.hyb))} 分鐘`, RX, yy + 22, 1.7, 36);
    html += P(`這條路不塞時只要 ${R(Vt.ff)} 分鐘`, RX, yy + 90, 1.75, 26, 'color:var(--ink2)');
    html += P(`另外 ${nHyb - top.length} 種猜法在塞車時段的比重是 0`, RX, yy + 128, 1.8, 24, 'color:var(--ink2)');
    // 下：正式考成績。挑時間很準、猜分鐘數沒那麼準，兩件事都寫
    html += P(`正式考（${tY[0]}、${tY[tY.length - 1]} 年 ${tF.length} 個連假）照預測挑白天出發時間，只比真正最快的多 ${E(dec.regret.toFixed(1))} 分鐘，隨便挑多 ${R(dec.regret_random)} 分鐘`, 122, 826, 2.0, 32);
    html += P(`會塞的時段平均猜錯 ${E(R(meC))} 分鐘。全部時段平均錯 ${me.toFixed(1)} 分，只翻往年連假同一天的查表是 ${lk.toFixed(1)} 分，比我們準`, 122, 886, 2.15, 32);
    html += sub(`資料用到 ${ymd(Rw.train_end)}，一共猜 ${fmt(T.forecast_rows)} 個時段。${nHyb} 種猜法照比重平均，會塞的時候主要聽${DD.texts.labels[top[0].model].replace(/（.*）/, '')}`);
    D.page({
      id: 'fc-how', title: `${FY} 春節的每個整點，先猜出來`, dur: 2.8, html: G.svg(svg, 0.5) + G.svg(box, 1.3) + lg + html,
      foot: `隨便挑＝白天 ${N.design.day_hours[1] - N.design.day_hours[0] + 1} 個整點裡排中間的那個；${nHyb} 種猜法合起來的做法，是看過單一猜法的正式考成績後才加入的，比重只用模擬考決定`,
      short: `最後怎麼預測？${nHyb} 種猜法照比重平均，會塞的時候主要聽決策樹，一共猜 ${fmt(T.forecast_rows)} 個時段。`
        + `準不準？拿 ${tF.length} 個連假做正式考，照預測挑白天的出發時間，平均只比真正最快的多 ${dec.regret.toFixed(1)} 分鐘，隨便挑要多 ${R(dec.regret_random)} 分鐘。`
        + `但要老實說，會塞的時段平均會猜錯 ${R(meC)} 分鐘；而且只翻往年連假同一天的查表，平均錯 ${lk.toFixed(1)} 分，比我們的 ${me.toFixed(1)} 分還準。它在模擬考只排第 ${rankV}，事前看不出來。`,
    });
  }

  // ============================================================ 7 答案：返鄉（連假第一天南下）和回程（最塞那天北上）各一張
  {
    const Y0 = 724, Y1 = 392, bh = BACK.best_hour;
    const both = GO.calm_hours.filter((h) => BACK.calm_hours.includes(h)), run = D.hourRuns(both).find(([a, b]) => a <= bh && bh <= b);
    if (!run) console.error('答案頁：返鄉和回程沒有共同的順暢時段，標題要改');
    const PN = [[GO, '返鄉', 200], [BACK, '回程', 1070]], W = 740, bw = W / 24;
    const vmax = Math.ceil(Math.max(...PN.flatMap(([r]) => N.hourly2027[r.corridor][r.date].tt)) / 50) * 50, py = G.lin(0, vmax, Y0, Y1);
    const ticks = []; for (let v = 0; v <= vmax; v += 50) ticks.push(v);
    const braces = [];
    let axis = '', bars = '', ffl = '', html = '';
    PN.forEach(([r, name, X0], k) => {
      const h = N.hourly2027[r.corridor][r.date], xi = (i) => X0 + (i + 0.5) * bw, at = 0.3 + k * 0.4;
      const ya = G.yAxis({ x0: X0 - 6, x1: X0 + W, ticks, py, at, size: 22 });
      axis += ya.svg + G.line(X0 - 6, Y0, X0 + W, Y0, { w: 2.5 });
      html += ya.html;
      h.tt.forEach((v, i) => { bars += G.rect(xi(i) - bw * 0.37, py(v), bw * 0.74, Y0 - py(v), { fill: LV[byRatio(v / h.ff)], rx: 4 }); });
      ffl += G.line(X0 - 6, py(h.ff), X0 + W, py(h.ff), { stroke: K.C.ink, w: 2.5, dash: '4 7' });
      [0, 3, 6, 9, 12, 15, 18, 21].forEach((i) => { html += tx('sm c', xi(i), Y0 + 8, `${i} 時`, at, 'font-size:22px;color:var(--ink)'); });
      html += tx('lab', X0 - 78, 254, `<span class="grn">${name}</span>　${md(r.date)} ${r.day_label}，${rn(r.name)}`, at, 'font-size:34px');
      html += P(`${bh} 時出發約 ${E(R(h.tt[bh]))} 分，最塞 ${r.worst_hour} 時要 ${E(R(r.worst_tt))} 分`, X0 - 78, 300, at + 0.6, 34);
      D.hourRuns(r.calm_hours).forEach(([a, b]) => braces.push([xi(a) - bw * 0.4, xi(b) + bw * 0.4, py(Math.max(...h.tt.slice(a, b + 1))) - 20]));
    });
    html += tx('sm', 1070 + W + 10, py(BACK.ff) - 16, `不塞 ${R(BACK.ff)}`, 0.9, 'font-size:22px');
    const lg = levels(194, 776, [['ok', '順'], ['slow', `塞（不塞時的 ${CR} 倍以上）`], ['jam', `很塞（${JR} 倍以上）`]], 1.2);
    html += tx('sm', 1064, 779, '綠色括號是建議的出發時段，長條高度是要開幾分鐘', 1.3, 'font-size:24px;color:var(--ink)');
    const pk = N.eval.decision_test.find((r) => r.model === DD.texts.final_model).peak_bias;
    if (!(pk < 0)) console.error('答案頁：最塞的時間沒有偏低，說法要改');
    html += P(`越塞越難猜準：${BACK.day_label} ${BACK.worst_hour} 時可能要 ${R(BACK.worst_lo)}～${R(BACK.worst_hi)} 分。正式考裡，塞車日最塞的時間平均少猜 ${R(-pk)} 分`, 122, 862, 1.8, 34);
    html += tx('lab', 1690, 860, '謝謝大家', 2.0, 'font-size:42px;color:var(--green)');
    html += sub(`${FY} 春節的預測。返鄉看連假第一天，回程看最塞的那天`);
    D.page({
      id: 'answer-N1_TXG_TPE', title: `返鄉、回程，${run[0]}～${run[1]} 時出發都順`, dur: 2.8,
      html: G.svg(axis, 0.3) + G.svg(bars, 0.6) + G.svg(ffl, 0.9) + lg + html,
      foot: `緊鄰塞車時段的整點不列入建議（模擬考裡這種整點有 ${R(N.forecast.edge_check.valid.edge_rate * 100)}% 已經塞了）。範圍設計成十次約有八次落在裡面，${D.bandCheck}`,
      short: `結果分兩趟看。返鄉看連假第一天${GO.day_label}，五股到台中，${bh} 時出發約 ${R(ttAt(GO, bh))} 分鐘，最塞 ${GO.worst_hour} 時要 ${R(GO.worst_tt)} 分鐘。`
        + `回程看${BACK.day_label}，台中到五股，${bh} 時約 ${R(BACK.best_tt)} 分鐘，${BACK.worst_hour} 時要 ${R(BACK.worst_tt)} 分鐘。`
        + `兩趟都順的是 ${run[0]} 到 ${run[1]} 時。大塞車的時候，我們通常猜得太少，所以寧可早出門。`,
      draw(t) {
        braces.forEach(([x0, x1, y], i) => {
          const m = (x0 + x1) / 2;
          V.ink([[x0, y + 14], [x0 + 6, y], [m - 10, y], [m, y - 13], [m + 10, y], [x1 - 6, y], [x1, y + 14]], { color: K.C.green, w: 0.9, reveal: K.at(t, 1.2 + i * 0.15, 0.5), taper: [3, 3], wob: 0.5, seed: 3900 + i });
        });
      },
    });
  }

  function ymdSay(s) { const [y, m, d] = s.split('-').map(Number); return `${y} 年 ${m} 月 ${d} 日`; }
})();
