/* 封面、做什麼（問題）、資料來源（來源、整理成的路線、接力法、資料清理）、假裝回到過去考試（練習題／模擬考／正式考） */
(function () {
  const tx = D.tx, N = window.N, E = G.em;
  const T = N.target, ETL = N.etl, CAL = N.calendar, DD = N.deck;
  const fmt = (v) => Number(v).toLocaleString('en-US');
  const ym = (s) => `${s.slice(0, 4)} 年 ${Number(s.slice(4, 6))} 月`;
  const SRC = '資料：交通部高速公路局 TDCS M06A；行政院人事行政總處辦公日曆';
  const corr = (code) => T.corridors.find((c) => c.code === code);
  const rn = (s) => s.replace(/^國(\d) /, '國 $1 ');          // 畫面上的路線名：「國1 五股→台中」→「國 1 五股→台中」（和其他頁一樣）
  // 講稿是唸出來的：「國1 台中→五股」唸成「國1從台中到五股」，17 時唸成「下午 5 點」
  const say = (name) => { const [road, od] = name.split(' '), [a, b] = od.split('→'); return `${road}從${a}到${b}`; };
  const clock = (h) => (h === 0 ? '半夜 12 點' : h < 5 ? `凌晨 ${h} 點` : h < 12 ? `早上 ${h} 點` : h === 12 ? '中午 12 點' : h < 18 ? `下午 ${h - 12} 點` : `晚上 ${h - 12} 點`);
  const nHyb = N.params.HYB.members.length;   // 混合系統裡一起投票的模型數
  const FY = DD.folds.find((f) => f.split === 'forecast').holiday.slice(0, 4);   // 要預測的春節是哪一年
  // 4 段路：從南下（五股、土城、南港出發）那條找回頭的北上；北上起點不一樣的（國 5 從羅東）記在 from
  const SEGS = T.corridors.filter((c) => c.code.split('_')[1] === 'TPE').map((c) => {
    const [r, , to] = c.code.split('_'), [a, b] = c.name.split(' ')[1].split('→');
    const back = T.corridors.find((d) => d.code === `${r}_${to}_TPE`), b2 = back ? back.name.split(' ')[1].split('→')[0] : b;
    return { a, b, from: b2 !== b ? b2 : null, road: `國${'〇一二三四五六七八九'[r.slice(1)]}` };   // 講稿唸「國五」
  });
  const FAR = SEGS.find((s) => s.from);   // 北上起點往外延伸的那段（國 5：收假車潮會塞過頭城，所以從羅東算）

  // ------------------------------------------------------------ 封面（cover）
  {
    const r = N.forecast.reco.filter((x) => x.corridor === 'N1_TXG_TPE').reduce((a, b) => (b.worst_tt > a.worst_tt ? b : a));
    const CX = 1250, CY = 520, CW = 560, CH = 310, yr = r.date.slice(0, 4);
    const [road, od] = r.name.split(' ');   // 「國1」「台中→五股」
    const dir = r.corridor.split('_')[1] === 'TPE' ? '南下' : '北上';   // 從台北端（TPE：五股、土城、南港）出發的是南下
    let html = '';
    html += tx('h1', 120, 230, '走國道，', 0, 'font-size:132px');
    html += tx('h1', 120, 390, '幾點出門最不塞？', 0.15, 'font-size:132px');
    html += tx('p', 124, 572, '以連假返鄉為例，用高速公路 ETC 門架的紀錄，<br>預測春節幾點出門要開多久', 0.4, 'font-size:40px;white-space:nowrap');
    html += tx('p', 124, 760, '資料科學期末報告　2026 年 12 月', 0.6, 'font-size:30px;color:var(--ink2)');
    const A = window.AUTHOR || {}, fill = (v) => (v ? v : '<span style="background:#f4c95a">（請填寫）</span>');
    html += tx('p', 124, 820, `姓名：${fill(A.name)}　學號：${fill(A.id)}`, 0.6, 'font-size:30px;color:var(--ink2)');
    html += tx('led', CX + 40, CY + 30, `${yr} 春節${r.day_label}`, 1.0, 'font-size:34px');
    html += tx('led', CX + 40, CY + 80, `國道${road.slice(1)}號${dir} ${od}`, 1.05, 'font-size:34px');
    html += tx('led', CX + 40, CY + 144, `${r.best_hour}時出發　約${Math.round(r.best_tt)}分`, 1.15, 'font-size:48px');
    html += tx('led', CX + 40, CY + 216, `${r.worst_hour}時出發　約${Math.round(r.worst_tt)}分`, 1.3, 'font-size:48px');
    D.page({
      id: 'cover', name: '封面', dur: 1.8, html,
      short: `大家好，我們的題目是「走國道，幾點出門最不塞」：用高速公路 ETC 門架的紀錄，預測 ${yr} 年春節幾點出門要開多久。`,
      notes: '大家好，我們的題目是「走國道，幾點出門最不塞」。我們以連假返鄉為例，用高速公路 ETC 門架的紀錄，預測春節期間每條返鄉路線、每一天、每個時間出門要開多久，再挑出最快的出門時間。'
        + `右邊這塊看板，就是最後答案的樣子：${yr} 年春節${r.day_label}，走${say(r.name)}，${clock(r.best_hour)}出發大約 ${Math.round(r.best_tt)} 分鐘，${clock(r.worst_hour)}出發要 ${Math.round(r.worst_tt)} 分鐘。`,
      draw(t) { K.cms(CX, CY, CW, CH, { reveal: K.at(t, 0.7, 0.4), postH: 120, seed: 21 }); },
    });
  }

  // ------------------------------------------------------------ 問題（problem）
  {
    const p = DD.problem, c = corr(p.code), day = [];
    for (let h = 6; h <= 21; h++) day.push(h);
    const b = day.reduce((a, h) => (p.tt[h] < p.tt[a] ? h : a)), w = day.reduce((a, h) => (p.tt[h] > p.tt[a] ? h : a));
    const ratio = p.tt[w] / p.tt[b], mon = Math.round(N.design.gap_days / 30);
    const X0 = 200, X1 = 1640, Y0 = 790, Y1 = 330;
    const vmax = Math.ceil(Math.max(...p.tt) / 50) * 50, px = G.lin(0, 23, X0, X1), py = G.lin(50, vmax, Y0, Y1);
    const ticks = [];
    for (let v = 50; v <= vmax; v += 50) ticks.push(v);
    const ya = G.yAxis({ x0: X0, x1: X1, ticks, py, at: 0.3 });
    let s1 = ya.svg + G.line(X0, Y0, X1, Y0, { w: 2.5 }) + G.line(X0, Y0, X0, Y1 - 10, { w: 2.5 })
      + G.line(X0, py(p.ff), X1, py(p.ff), { stroke: K.C.ink2, w: 2, dash: '3 7' });
    for (let hr = 0; hr <= 23; hr++) s1 += G.line(px(hr), Y0, px(hr), Y0 + (hr % 3 ? 6 : 12), { w: 2 });
    const s2 = G.series(p.tt, px, py, { w: 5, draw: true }) + G.dot(px(b), py(p.tt[b]), 10, { fill: K.C.ink }) + G.dot(px(w), py(p.tt[w]), 11, { fill: K.C.red });
    let html = G.svg(s1, 0.2) + G.svg(s2, 0.5) + ya.html;
    html += tx('p', 120, 186, `以 ${p.date.slice(0, 4)} 年春節${p.day_label}、${rn(c.name)}為例，每個整點出發要開幾分鐘：`, 0.3, 'font-size:34px;color:var(--ink2)');
    html += G.xTicks({ ticks: [0, 3, 6, 9, 12, 15, 18, 21], px, y: Y0 + 34, at: 0.3 });
    html += tx('sm', X1 + 16, Y0 + 22, '幾點出發', 0.3);
    html += tx('sm', X0 - 14, Y1 - 60, '要開幾分鐘', 0.3, 'transform:translateX(-100%) translateX(110px)');
    html += tx('sm', X1 + 16, py(p.ff) - 16, `不塞 ${Math.round(p.ff)} 分`, 0.4);
    // 兩個標註：數字留在句子裡放大紅字，手繪箭頭指到曲線上那一點
    const A = [px(b) - 150, py(p.tt[b]) - 262], B = [px(w) + 70, Y1 - 72];
    html += tx('p', A[0], A[1], `${clock(b)}出發，${E(Math.round(p.tt[b]))} 分鐘`, 0.9, 'font-size:38px');
    html += tx('p', B[0], B[1], `${clock(w)}出發，要 ${E(Math.round(p.tt[w]))} 分鐘`, 1.1, 'font-size:38px');
    html += tx('p', 120, 872, `所以要提前約 ${mon} 個月，猜出 ${FY} 春節 ${T.corridors.length} 條路線、每個整點出發要開幾分鐘`, 1.3, 'font-size:34px;white-space:nowrap');
    D.page({
      id: 'problem', title: `晚幾小時出門，要開 ${ratio.toFixed(1)} 倍久`, foot: SRC, dur: 2.2, html,
      short: `先看一個例子：${p.date.slice(0, 4)} 年春節${p.day_label}，走${say(c.name)}，${clock(b)}出發約 ${Math.round(p.tt[b])} 分鐘，${clock(w)}出發要 ${Math.round(p.tt[w])} 分鐘，差了 ${ratio.toFixed(1)} 倍。`
        + `所以我們要提前 ${mon} 個月，猜好春節每條路線、每個整點出發要開幾分鐘。`,
      notes: `先看一個真實的例子。${p.date.slice(0, 4)} 年春節${p.day_label}，走${say(c.name)}：${clock(b)}出發大約 ${Math.round(p.tt[b])} 分鐘，${clock(w)}出發要 ${Math.round(p.tt[w])} 分鐘，差了 ${ratio.toFixed(1)} 倍。`
        + `所以我們想幫 ${T.corridors.length} 條返鄉路線、連假每一天、每個整點出發，都先猜好要開幾分鐘，再挑出最快的出門時間。`
        + `難的是要提前大約 ${mon} 個月就猜好，所以只能用日曆、農曆和今年平常的路況這些事先就知道的事，不能看當天的路況。`,
      draw(t) {
        K.arrow([[px(b) - 10, A[1] + 66], [px(b) + 6, (A[1] + 66 + py(p.tt[b])) / 2], [px(b), py(p.tt[b]) - 22]], { color: K.C.red, reveal: K.at(t, 1.0, 0.4), seed: 33, head: 18 });
        K.arrow([[B[0] - 14, B[1] + 30], [B[0] - 50, B[1] + 70], [px(w) + 12, py(p.tt[w]) - 20]], { color: K.C.red, reveal: K.at(t, 1.2, 0.4), seed: 35, head: 18 });
      },
    });
  }

  // ------------------------------------------------------------ 資料來源
  {
    const GX0 = 170, GX1 = 880, GY = 400, GROUND = 966, SX = [330, 430, 530];
    const yi = Math.round(ETL.trips_total / 1e8);
    let html = '';
    html += tx('lab', 120, 236, 'ETC 門架', 0.3, 'font-size:34px');
    html += tx('sm', 120, 286, `資料裡共 ${ETL.gantries} 個；車從底下經過，門架就記下時間`, 0.4, 'font-size:26px;color:var(--ink)');
    html += tx('lab', 600, GY + 80, '門架編號 01F0339S', 0.9, 'font-size:26px');
    html += tx('sm', 600, GY + 118, '國 1、33.9 公里處、南下', 1.0, 'font-size:22px');
    html += tx('lab', 590, 872, '車種 31＝小客車', 1.2, 'font-size:26px');
    html += tx('sm', 590, 910, '通過時間記到秒', 1.3, 'font-size:22px');
    const RX = 980, RW = 820;
    const rows = [
      ['交通部高速公路局　ETC 門架紀錄（M06A）', `一筆紀錄＝一台車走一趟：依序經過哪些門架、各在幾點幾分<br>${ym(ETL.first_day)}到 ${ym(ETL.last_day)}，共 ${E(yi)} 億筆`],
      ['行政院人事行政總處　辦公日曆', `標出哪天放假、哪天補班，算出連假第幾天、離初一幾天<br>這段期間共 ${E(CAL.long_holidays_in_data)} 個 3 天以上的連假`],
      // 辦公日曆沒有停班停課日：整理自維基百科各颱風條目與新聞報導，資料期間內的日子再用全國道車流量核對（pipeline/s2_calendar.py、報告 2.2）
      // 名單有 special_days 天，其中 special_days_in_data 天在資料期間內（之後的 special_after_data 還沒有車流可核對）；實際排除的是期間內這些天
      ['維基百科、新聞報導　颱風、豪雨停班停課日', `從維基百科各颱風條目和新聞整理出 ${E(CAL.special_days)} 天（資料期間內 ${CAL.special_days_in_data} 天），<br>資料期間內的日子再用當天全國道的車流量核對；<br>這些天不拿來教電腦，也不算成績`],
    ];
    let svg = '';
    rows.forEach(([h, d], i) => {
      const y = 236 + i * 166;
      if (i) svg += G.line(RX, y - 22, RX + RW, y - 22, { stroke: K.C.band, w: 1.5 });
      html += tx('lab', RX, y, h, 0.5 + i * 0.2, 'font-size:30px');
      html += tx('p', RX, y + 46, d, 0.6 + i * 0.2, `width:${RW}px;font-size:26px`);
    });
    // M06A 原始資料一筆紀錄的欄位（深色＝我們用到的）；停班停課那段是 3 行，表格往下放
    const F = [['VehicleType', '車種', 1], ['DetectionTime_O', '起點時間'], ['GantryID_O', '起點門架'], ['DetectionTime_D', '終點時間'],
      ['GantryID_D', '終點門架'], ['TripLength', '行駛公里'], ['TripEnd', '這一趟是否結束'], ['TripInformation', '經過每個門架的時間', 1]];
    const CW = 200, CH = 64, FY = 794, FH = 'M06A 原始資料的一筆紀錄';
    html += tx('lab', RX, FY - 46, FH, 1.1, 'font-size:26px') + tx('sm', RX + G.tw(FH, 26) + 24, FY - 44, '（黑底＝我們用到的欄位）', 1.1, 'font-size:22px');
    F.forEach(([en, zh, used], k) => {
      const x = RX + (k % 4) * (CW + 6), y = FY + Math.floor(k / 4) * (CH + 8), ink = used ? 'color:var(--paper)' : 'color:var(--ink)';
      svg += G.rect(x, y, CW, CH, used ? { fill: K.C.ink } : { fill: '#e2e5e1' });
      html += tx('sm mono', x + 10, y + 5, en, 1.2, `font-size:20px;${ink}`) + tx('sm', x + 10, y + 33, zh, 1.2, `font-size:20px;${ink}`);
    });
    html = G.svg(svg, 0.5) + html;
    D.page({
      id: 'datasrc', title: '每台車過門架都有紀錄', foot: '來源：交通部高速公路局交通資料庫 tisvcloud.freeway.gov.tw；政府資料開放平臺 data.gov.tw（資料集 14718）；維基百科各颱風條目、新聞報導', dur: 2.4, html,
      notes: `資料有三個來源。第一是高速公路局的 ETC 門架紀錄：車子經過門架就會記下時間，一台車走一趟是一筆，`
        + `${ym(ETL.first_day)}到 ${ym(ETL.last_day)}共 ${yi} 億筆。第二是人事行政總處的辦公日曆，標出哪天放假、連假第幾天、離初一幾天。`
        + `第三是颱風、豪雨停班停課的日子：辦公日曆沒有，我們從維基百科和新聞整理出 ${CAL.special_days} 天，資料期間內有 ${CAL.special_days_in_data} 天，這些日子再用當天全國道的車流量核對；它們路況特殊，不拿來教電腦，也不算成績。`,
      draw(t) {
        K.gantry(GX0, GX1, GY, GROUND, { reveal: K.at(t, 0.1, 0.7), seed: 731 });
        SX.forEach((x, i) => K.box([[x - 22, GY + 40], [x + 22, GY + 40], [x + 22, GY + 76], [x - 22, GY + 76]], { fill: K.C.ink, reveal: K.at(t, 0.6 + i * 0.05, 0.3), seed: 735 + i, w: 0.5 }));
        K.car(260, GROUND - 2, 300, { reveal: K.at(t, 0.5, 0.5), seed: 741 });
        // 偵測線：從中間那個感應器一路到車頂（車頂＝GROUND−2−0.34×300）
        const sc = K.at(t, 1.0, 0.5), nd = Math.floor((GROUND - 2 - 102 - 18 - (GY + 86)) / 26) + 1;
        for (let i = 0; i < nd; i++) {
          const y = GY + 86 + i * 26;
          V.ink([[SX[1], y], [SX[1], y + 12]], { color: K.C.red, w: 0.9, reveal: V.clamp(sc * nd - i), taper: [1, 1], wob: 0.2, seed: 750 + i });
        }
      },
    });
  }

  // ------------------------------------------------------------ 8 條路線（data）
  {
    // 路網示意圖（不是比例地圖）：國 1 在西、國 3 在東，國 5 往宜蘭
    const NODES = {
      五股: [300, 330], 台中: [300, 590], 高雄: [300, 850], 土城: [430, 360], 霧峰: [430, 620], 南港: [560, 320], 頭城: [680, 420], 羅東: [700, 520],
    };
    const ROADS = [['國 1', ['五股', '台中', '高雄']], ['國 3', ['土城', '霧峰']], ['國 5', ['南港', '頭城', '羅東']]];
    let html = '';
    Object.entries(NODES).forEach(([n, [x, y]]) => { html += tx('lab', x + 22, y - 18, n, 0.6, 'font-size:28px'); });
    ROADS.forEach(([n, ns]) => { const [x, y] = NODES[ns[0]]; html += tx('sm', x - 16, y - 66, n, 0.5, 'transform:translateX(-50%);font-size:26px;color:var(--green);font-weight:700'); });
    const RX = 880, RW = 940, km = T.corridors.map((c) => c.length_km), nCor = T.corridors.length;
    const nRoad = SEGS.length, far = FAR;   // 幾段路（南下、北上算同一段）
    // 畫面：「五股到台中、五股到高雄、土城到霧峰、<br>南港到頭城（北上從羅東算：…）」，有括號的那段換到下一行（粉圓沒有「↔」，破折號又像「一」，所以寫「到」）
    const segTxt = SEGS.map((s) => `${s.a}到${s.b}` + (s.from ? `（北上從${s.from}算：收假車潮會塞過${s.b}）` : '')).join('、').replace(/、(?=[^、]*（)/, '、<br>');
    const segSay = SEGS.map((s) => `${s.a}到${s.b}`).join('、');
    // 右欄：每段行數不同，照行數往下排，段與段之間一條細線
    const LH = 34 * 1.45, GAP = 60, items = [
      [`每天約 ${E(Math.round(ETL.trips_per_day_median / 1e4))} 萬趟車程，只留小客車`, 1],
      [`${nRoad} 段路，各分南下（返鄉）和北上（收假）：<br>${segTxt}<br>每條長 ${Math.round(Math.min(...km))}～${Math.round(Math.max(...km))} 公里`, 4],
      [`每條路線、每一天、每個整點出發，<br>各算一次要開幾分鐘：共 ${E(fmt(T.model_table_rows))} 筆`, 2],
    ];
    let side = '', y = 262;
    items.forEach(([s, lines], i) => {
      if (i) side += G.line(RX, y - GAP / 2, RX + RW, y - GAP / 2, { stroke: K.C.band, w: 1.5 });
      html += tx('p', RX, y, s, 0.5 + i * 0.15, `width:${RW}px;font-size:34px`);
      y += lines * LH + GAP;
    });
    html += G.svg(side, 0.5);
    html += tx('p', RX, y - GAP + 12, `（含 ${FY} 春節要預測、還沒有車程的 ${fmt(T.forecast_rows)} 筆；能用的筆數${D.ref('clean')}說）`, 0.95, `width:${RW}px;font-size:26px;color:var(--ink2)`);
    D.page({
      id: 'data', title: `${nCor} 條返鄉路線，每小時算車程`, foot: SRC, dur: 2.2, html,
      notes: `每天大約 ${Math.round(ETL.trips_per_day_median / 1e4)} 萬趟車程，我們只留小客車，整理成 ${nRoad} 段路：${segSay}，各分南下返鄉和北上收假，共 ${nCor} 條路線。`
        + (far ? `${far.road}北上從${far.from}開始算，因為收假的車潮會一路塞過${far.b}。` : '')
        + `每條路線、每一天、每個整點出發，都算一次要開幾分鐘，總共 ${Math.floor(T.model_table_rows / 1e4)} 萬多筆；`
        + `其中 ${fmt(T.forecast_rows)} 筆是 ${FY} 春節要預測的，還沒有車程。能用的有多少，${D.ref('clean')}再說。`,
      draw(t) {
        ROADS.forEach(([, ns], k) => {
          const pts = ns.map((n) => NODES[n]);
          V.ink(pts, { w: 2.2, reveal: K.at(t, 0.2 + k * 0.15, 0.6), taper: [2, 2], wob: 0.5, seed: 40 + k });
        });
        Object.values(NODES).forEach(([x, y], i) => K.box(V.ellipsePts(x, y, 11, 11, 20), { fill: K.C.paper, reveal: K.at(t, 0.5, 0.3), seed: 50 + i, w: 0.8 }));
      },
    });
  }

  // ------------------------------------------------------------ 接力法（relay）
  {
    // 一起變的程度：每條路線各自用「開完全程的車夠多」的小時算一次（f1_figures.py：每小時 ≥30 台，不到 200 小時放寬到 ≥15 台；
    // rv 每條路線一筆、hours 是比了幾個小時）；圖上只畫了其中一天一條路線
    const rl = DD.relay, rv = N.eda.relay_validation, rs = Object.values(rv).map((v) => v.r_p25), nRv = rs.length;
    // 高雄線兩個方向能比的小時都不到其他路線最少那條的十分之一，講稿才補一句「這種小時很少」
    const othH = Object.entries(rv).filter(([k]) => !k.includes('KHH')).map(([, v]) => v.hours);
    const khhFew = ['N1_TPE_KHH', 'N1_KHH_TPE'].every((c) => rv[c] && rv[c].hours < Math.min(...othH) / 10);
    const rLo = Math.min(...rs).toFixed(2), rHi = Math.max(...rs).toFixed(2);
    const X0 = 190, X1 = 1100, Y0 = 860, Y1 = 590;
    const all = rl.relay.concat(rl.p25, rl.p50).filter((v) => v != null);
    const vmin = Math.floor(Math.min(...all) / 20) * 20, vmax = Math.ceil(Math.max(...all) / 20) * 20;
    const px = G.lin(0, 23, X0, X1), py = G.lin(vmin, vmax, Y0, Y1);
    const ticks = [];
    for (let v = vmin; v <= vmax; v += 40) ticks.push(v);
    const ya = G.yAxis({ x0: X0, x1: X1, ticks, py, at: 0.9 });
    let s1 = ya.svg + G.line(X0, Y0, X1, Y0, { w: 2.5 }) + G.line(X0, Y0, X0, Y1 - 10, { w: 2.5 });
    const s2 = G.series(rl.p50, px, py, { stroke: K.C.pencil, w: 2.5, dash: '9 7' }) + G.series(rl.p25, px, py, { stroke: K.C.ink2, w: 2.5 })
      + G.series(rl.relay, px, py, { w: 5, draw: true });
    const lg = G.legend([{ kind: 'line', w: 5, label: '接力算的車程（要猜的）' }, { kind: 'line', color: K.C.ink2, w: 2.5, label: '開完全程：比較快的四分之一車' },
      { kind: 'dash', color: K.C.pencil, label: '開完全程：中間值（含休息）' }], X0 - 70, 922, 1.4, 22);
    // 上方示意：一條路、幾個門架、車依到達時刻接力
    const GX = [180, 330, 470, 640, 800, 960, 1100], RY = 300;
    let html = G.svg(s1, 0.8) + G.svg(s2, 1.1) + G.svg(lg.svg, 1.4) + ya.html + lg.html;
    html += G.xTicks({ ticks: [0, 6, 12, 18], px, y: Y0 + 22, at: 0.9 });
    html += tx('sm', X0 + 10, Y1 - 44, `${rl.date.slice(0, 4)} 春節${rl.day_label} ${rn(corr(rl.code).name)}：幾點出發、要開幾分鐘`, 0.9);
    GX.forEach((x, i) => { if (i < GX.length - 1) html += tx('sm c', (x + GX[i + 1]) / 2, RY + 30, `第 ${i + 1} 段`, 0.4, 'font-size:22px'); });
    html += tx('p', 180, 370, '每一段、每 15 分鐘，看通過的幾百台車，取排在正中間那台的速度；<br>車開到哪一段，就接著用那一段當時的速度', 0.6, 'width:940px;font-size:30px');
    const RX = 1250;
    html += G.side([`只看開完全程的車不行：<br>高雄線白天每小時只有約 ${Math.round(corr('N1_TPE_KHH').direct_n_day_median)} 台，<br>還會算進停休息站的時間`,
      `接力算的車程，和開完全程裡<br>比較快的四分之一車，走勢幾乎一樣<br>${nRv} 條路線各比一次，一起變的程度<br>都在 ${E(rLo)}～${E(rHi)}（1 是完全一起變）`], { x: RX, y: 280, w: 580, gap: 240, at: 0.8, size: 32 });
    D.page({
      id: 'relay', title: '分段接力，算出不休息的車程', foot: SRC, dur: 2.4, html,
      notes: '車程怎麼算？只看開完全程的車不行：高雄線每小時只有幾台，而且有人會停休息站。'
        + '所以我們分段接力：每段每 15 分鐘看幾百台車，取排在正中間那台的速度，一段段接到終點。'
        + '圖上粗線是接力算的；細線是開完全程裡比較快的四分之一車，大多沒停下來休息，兩條幾乎重疊；虛線算進了休息時間，所以比較高。'
        + `${nRv} 條路線各自把資料裡開完全程的車夠多的小時都拿來比${khhFew ? '（高雄線這種小時很少）' : ''}，兩條線一起變的程度都在 ${rLo} 到 ${rHi}，1 代表完全一起變。`,
      draw(t) {
        V.ink([[150, RY], [1130, RY]], { w: 2.4, reveal: K.at(t, 0.1, 0.5), taper: [4, 4], wob: 0.4, seed: 61 });
        GX.forEach((x, i) => V.ink([[x, RY - 26], [x, RY + 4]], { w: 1.6, reveal: K.at(t, 0.3 + i * 0.04, 0.2), taper: [1, 1], wob: 0.3, seed: 62 + i }));
        K.arrow([[GX[0], RY - 52], [GX[3], RY - 60], [GX[6], RY - 52]], { reveal: K.at(t, 0.5, 0.7), seed: 70, w: 0.9, head: 18 });
      },
    });
  }

  // ------------------------------------------------------------ 資料清理（clean）：報告 3.2 表 3 的處理，和清理前後的筆數
  {
    const nAll = T.model_table_rows, nFc = T.forecast_rows, nTt = T.rows_with_target, nUse = T.usable_rows;
    const nBlank = nAll - nFc - nTt;   // 有日期、算不出車程（資料缺漏、車子的紀錄斷掉）→ 留空
    const nDrop = nTt - nUse;          // 颱風、豪雨停班停課的日子（全國道車流特別少的日子全在其中）
    const wan = Math.floor(nUse / 1e4);
    // 左：遇到的問題 → 怎麼處理
    const LX = 120, LW = 900, HY = 232, fixes = [
      ['門架換了編號', '新舊編號當成同一個門架'],
      ['凌晨的車，前後兩天的檔案都有記到', '合併成一份，不重複算'],
      ['某段資料缺漏、車子的紀錄斷掉', '那個小時留空，不亂補'],
      // 實際排除的是資料期間內的那幾天（名單另有幾天在資料截止之後）
      [`颱風、豪雨停班停課 ${CAL.special_days_in_data} 天（已用全國道車流核對）`, '不拿來教電腦，也不算成績'],
      [`疫情三級警戒 ${T.covid_l3_days} 天`, '不拿來算「平常的路況」'],
    ];
    let html = tx('lab', LX, HY, '遇到的問題　→　怎麼處理', 0.3, 'font-size:30px'), svg = '';
    fixes.forEach(([q, a], i) => {
      const y = HY + 66 + i * 126;
      if (i) svg += G.line(LX, y - 22, LX + LW, y - 22, { stroke: K.C.band, w: 1.5 });
      html += tx('p', LX, y, q, 0.4 + i * 0.12, `width:${LW}px;font-size:30px`);
      html += tx('p', LX + 24, y + 46, `→ ${a}`, 0.45 + i * 0.12, `width:${LW}px;font-size:30px;font-weight:700`);
    });
    // 右：清理前後的筆數（長條照數值，從 0 畫起）；淡紅＝跟「全部」比少掉的
    const RX = 1110, BW = 640, BH = 46, px = G.lin(0, nAll, 0, BW), HL = '清理前後的筆數';
    const lg = G.legend([{ kind: 'rect', color: K.C.redSoft, label: '少掉的' }], RX + G.tw(HL, 30) + 40, HY + 4, 0.7, 24);
    html += tx('lab', RX, HY, HL, 0.7, 'font-size:30px') + G.svg(lg.svg, 0.7) + lg.html;
    [
      [`全部　${fmt(nAll)} 筆`, nAll, K.C.band, '一筆＝一條路線、一天、一個整點出發'],
      [`有車程的　${fmt(nTt)} 筆`, nTt, K.C.ink2, `少掉 ${FY} 春節要預測的 ${fmt(nFc)} 筆、留空的 ${fmt(nBlank)} 筆`],
      [`能用的　${E(fmt(nUse))} 筆`, nUse, K.C.ink, `再少掉颱風等特殊日子的 ${fmt(nDrop)} 筆`],
    ].forEach(([lab, v, c, note], i) => {
      const y = HY + 66 + i * 200, at = 0.8 + i * 0.3;
      html += tx('lab', RX, y, lab, at, 'font-size:30px');
      html += G.svg(G.rect(RX, y + 54, px(v), BH, { fill: c }) + (v < nAll ? G.rect(RX + px(v), y + 54, BW - px(v), BH, { fill: K.C.redSoft }) : ''), at);
      html += tx('sm', RX, y + 114, note, at + 0.05, 'font-size:24px;color:var(--ink)');
    });
    html = G.svg(svg, 0.4) + html;
    D.page({
      id: 'clean', title: `清理後，能用的有 ${wan} 萬多筆`, foot: `${SRC}；停班停課日整理自維基百科、新聞報導`, dur: 2.4, html,
      notes: `資料先清理過，能用的有 ${wan} 萬多筆。門架換了編號，新舊編號當成同一個；凌晨的車在前後兩天的檔案都有，就合併；某段資料缺漏、車子紀錄斷掉，那個小時留空，不亂補。`
        + `颱風、豪雨停班停課那 ${CAL.special_days_in_data} 天，不拿來教電腦，也不算成績；疫情三級那 ${T.covid_l3_days} 天，只是不拿來算平常的路況。`
        + `右邊是筆數：全部 ${Math.floor(nAll / 1e4)} 萬多筆，扣掉 ${FY} 春節要預測的、留空的，再扣掉特殊日子，剩下 ${wan} 萬多筆。`,
    });
  }

  // ------------------------------------------------------------ 假裝回到過去考試（backtest）：練習題、模擬考（驗證期）、正式考（測試期）
  {
    const F = DD.folds, gap = N.design.gap_days;
    const day = (s) => Date.UTC(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10)) / 864e5;
    const X0 = 140, X1 = 1780, Y = 450, BH = 96;
    const d0 = day('2021-06-01'), d1 = day('2027-03-01'), px = G.lin(d0, d1, X0, X1);
    const COL = { train: K.C.band, valid: K.C.ink2, test: K.C.ink, forecast: K.C.red };
    let s1 = G.line(X0, Y + BH / 2, X1, Y + BH / 2, { stroke: K.C.pencil, w: 2 });
    F.forEach((f) => { s1 += G.rect(px(day(f.win_start)), Y, Math.max(6, px(day(f.win_end) + 1) - px(day(f.win_start))), BH, { fill: COL[f.split] }); });
    let html = '';
    for (let y = 2022; y <= 2027; y++) {
      const x = px(day(`${y}-01-01`));
      s1 += G.line(x, Y + BH + 8, x, Y + BH + 22, { w: 2 });
      html += tx('sm c', x, Y + BH + 30, String(y), 0.3);
    }
    F.filter((f) => f.holiday.includes('春節')).forEach((f) => { html += tx('sm c', px(day(f.win_start)) + 8, Y - 40, `${f.holiday.slice(0, 4)} 春節`, 0.5, 'font-size:22px'); });
    const fc = F.find((f) => f.split === 'forecast'), cut = fc.train_end.split('-').map(Number).join('/');
    const [cy, cm, cd] = fc.train_end.split('-').map(Number), cutSay = `${cy} 年 ${cm} 月 ${cd} 日`;   // 講稿唸的日期
    const fy = fc.holiday.slice(0, 4);   // 要預測的春節是哪一年
    const a = px(day(fc.train_end)), b = px(day(fc.win_start)), AY = Y + BH + 100;
    const s2 = G.line(a, Y - 10, a, AY + 10, { stroke: K.C.red, w: 2.5, dash: '6 6' }) + G.line(a, AY, b, AY, { stroke: K.C.red, w: 3 })
      + G.path([[b - 14, AY - 8], [b, AY], [b - 14, AY + 8]], { stroke: K.C.red, w: 3 }) + G.path([[a + 14, AY - 8], [a, AY], [a + 14, AY + 8]], { stroke: K.C.red, w: 3 });
    html += tx('sm', a - 16, AY + 18, `真的要猜時，資料只到 ${cut}，離要猜的第一天還有 ${E(gap)} 天`, 1.0, 'transform:translateX(-100%);font-size:26px;color:var(--ink)');
    const cnt = (k) => F.filter((f) => f.split === k).length;
    // 每一組連假直接在時間軸上方標出來：練習題／模擬考／正式考（括號＋名稱）
    const BY = Y - 78;
    let s3 = '';
    [['train', '練習題'], ['valid', '模擬考'], ['test', '正式考']].forEach(([k, name], i) => {
      const fs = F.filter((f) => f.split === k), xa = px(day(fs[0].win_start)), xb = px(day(fs[fs.length - 1].win_end) + 1);
      s3 += G.path([[xa, BY + 12], [xa, BY], [xb, BY], [xb, BY + 12]], { stroke: K.C.ink2, w: 2.5, cap: 'butt' });
      html += tx('lab c', (xa + xb) / 2, BY - 48, `${name}　${cnt(k)} 個連假`, 0.6 + i * 0.15, 'font-size:30px');
    });
    const lg = G.legend([{ kind: 'rect', color: COL.train, label: '練習題' }, { kind: 'rect', color: COL.valid, label: '模擬考（驗證期）：挑模型和設定' },
      { kind: 'rect', color: COL.test, label: '正式考（測試期）：設定都定案後才考' }, { kind: 'rect', color: COL.forecast, label: `真的要猜的：${fy} 春節` }], X0, 744, 0.8);
    html = G.svg(s1, 0.2) + G.svg(s2, 1.0) + G.svg(s3, 0.6) + G.svg(lg.svg, 0.8) + html + lg.html;
    // 練習題越來越多：每考一個連假，都用那時已有的全部連假來練習（含前面考過的模擬考、正式考）
    html += tx('sm', X0, 790, '每考一個連假，那時已有的連假（含考過的）都拿來練習，越後面練習資料越多', 0.9, 'font-size:22px');
    html += tx('p', 120, 196, `每個連假都假裝回到 ${E(gap)} 天前再猜，就像考試不能先偷看答案`, 0.3, 'font-size:40px');
    html += tx('p', X0, 838, `混合系統（${nHyb} 個模型一起投票）的比重只看${E('模擬考')}決定；它的正式考只考這一次`, 1.2, 'font-size:34px');
    D.page({
      id: 'backtest', title: `只用 ${gap} 天前的資料來猜`, foot: SRC, dur: 2.2, html,
      // 正式考：單一模型考過兩輪（國 5 北上起點改到羅東之後，照原本的方法只看模擬考重挑設定、重考），混合系統只考一次
      // 講稿第一次講到混合系統就先定義「比重」（後面幾頁直接用）；整段不超過 300 字
      notes: `真的要猜 ${fy} 春節時，資料只到 ${cutSay}，離要猜的第一天還有 ${gap} 天。每個連假都假裝回到 ${gap} 天前，只用當時的資料來猜。`
        + `淺灰色 ${cnt('train')} 個連假是練習題；深灰色 ${cnt('valid')} 個是模擬考，挑模型和設定；黑色 ${cnt('test')} 個是正式考，設定都定案後才考。`
        + `第一輪正式考後，資料檢查發現收假車潮會塞過${FAR.b}，${FAR.road}北上改從${FAR.from}算起，所有模型照原本的方法、只看模擬考重新挑設定，再考一次；改的理由是資料，不是成績，分數都是重考的。`
        + `混合系統：${nHyb} 個模型各猜一個分鐘數，再照每個模型的票有多重來平均；這個輕重叫比重。混合系統是看過各模型的正式考成績後才加進來的；比重只看模擬考決定，正式考只考這一次。`,
    });
  }
})();
