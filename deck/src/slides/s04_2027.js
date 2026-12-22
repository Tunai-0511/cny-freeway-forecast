/* 第四段：2027 春節預測（整段熱力圖、南下與北上的答案頁、四塊情報板、2/10 的事後檢查） */
(function () {
  const tx = D.tx, N = window.N, E = G.em, DD = N.deck, TX = DD.texts, FC = N.forecast;
  const LAB = TX.labels, FIN = TX.final_model, md = D.md, say = D.say;
  const SRC = `資料：交通部高速公路局 TDCS M06A；預測：${LAB[FIN]}（${N.params.HYB.members.length} 個模型一起投票）`;
  const CODES = N.target.corridors.map((c) => c.code), SOUTH = CODES.filter((c) => !c.endsWith('_TPE')), NORTH = CODES.filter((c) => c.endsWith('_TPE'));
  const nameOf = (code) => N.target.corridors.find((c) => c.code === code).name;
  const roadOf = (code) => nameOf(code).split(' ')[0].replace(/^國(\d)/, '國 $1');   // 「國 1」
  const segOf = (code) => nameOf(code).split(' ')[1];                                  // 「五股→台中」
  const recs = (code) => FC.reco.filter((r) => r.corridor === code);
  const worstDay = (code) => recs(code).reduce((a, b) => (b.worst_tt > a.worst_tt ? b : a));
  const [H0, H1] = N.design.day_hours;
  const R = Math.round;

  // ------------------------------------------------------------ 整段春節熱力圖
  {
    // 格子裡的倍數：無條件捨去到小數第二位。分級的邊界（1.1、1.3、1.6、2）都只有兩位小數，捨去後印出來的數字一定和顏色同一級
    // （四捨五入會把 1.098 印成 1.10，顏色卻是「不到 1.1 倍」）
    const x2 = (v) => (Math.floor(v * 100 + 1e-6) / 100).toFixed(2);
    const X0 = 400, CW = 106, RH = 54, Y0 = 418, GAPG = 30;
    const rowY = (code) => (SOUTH.includes(code) ? Y0 + SOUTH.indexOf(code) * RH : Y0 + SOUTH.length * RH + GAPG + NORTH.indexOf(code) * RH);
    let svg = '', html = '';
    const worst = { S: null, N: null };
    CODES.forEach((code) => {
      const y = rowY(code), g = SOUTH.includes(code) ? 'S' : 'N';
      recs(code).forEach((r, j) => {
        const v = r.worst_tt / r.ff, x = X0 + j * CW;
        svg += G.rect(x, y, CW - 3, RH - 3, { fill: G.ratioColor(v) });
        html += tx('sm c', x + (CW - 3) / 2, y + 10, x2(v), 0.5, `font-size:22px;color:${v >= 1.6 ? 'var(--paper)' : 'var(--ink)'}`);
        if (!worst[g] || v > worst[g].v) worst[g] = { v, x, y, r };
      });
      html += tx('sm', X0 - 16, y + 11, nameOf(code).replace(/^國(\d) /, '國 $1 '), 0.3, 'transform:translateX(-100%);font-size:24px;color:var(--ink)');
    });
    html += tx('lab', 120, Y0 + 10, '南下', 0.3, 'font-size:26px') + tx('lab', 120, Y0 + SOUTH.length * RH + GAPG + 10, '北上', 0.3, 'font-size:26px');
    // 欄標：日期、星期幾、農曆
    const r0 = recs(CODES[0]);
    r0.forEach((r, j) => {
      const cx = X0 + j * CW + (CW - 3) / 2;
      html += tx('sm c', cx, Y0 - 92, md(r.date), 0.3, 'font-size:22px;color:var(--ink)') + tx('sm c', cx, Y0 - 64, `週${r.weekday}`, 0.3, 'font-size:20px')
        + tx('sm c', cx, Y0 - 38, r.day_label, 0.3, 'font-size:20px');
    });
    // 連假期間
    const hol = r0.map((r, j) => (r.in_holiday ? j : -1)).filter((j) => j >= 0), ha = Math.min(...hol), hb = Math.max(...hol);
    const xa = X0 + ha * CW, xb = X0 + hb * CW + CW - 3, yb = Y0 - 106;
    svg += G.path([[xa, yb + 10], [xa, yb], [xb, yb], [xb, yb + 10]], { stroke: K.C.ink, w: 3, cap: 'butt' });
    html += tx('sm c', (xa + xb) / 2, yb - 36, `連假 ${md(r0[ha].date)}～${md(r0[hb].date)}`, 0.3, 'font-size:22px;color:var(--ink)');
    // 連假前最後一個上班日（連假第一天往前找第一個不是週末的日子）：南下下午可能比預測塞（第 33 頁）
    let lw = ha - 1;
    while (lw > 0 && /[六日]/.test(r0[lw].weekday)) lw--;
    const lastWork = r0[lw];
    // 南下、北上各自最塞的格子：精準的框
    const ring = Object.values(worst).map((w) => G.rect(w.x - 4, w.y - 4, CW + 5, RH + 5, { fill: 'none', stroke: K.C.ink, w: 4 })).join('');
    const LY = Y0 + (SOUTH.length + NORTH.length) * RH + GAPG + 24;
    const lg = G.legend(G.LEVELS.map((l) => ({ kind: 'rect', color: l.color, label: l.label })), X0, LY, 0.8, 22);
    html = G.svg(svg, 0.3) + G.svg(ring, 1.1) + G.svg(lg.svg, 0.8) + html + lg.html;
    html += tx('sm', X0 + lg.width + 4, LY, '數字：白天最塞時，要開不塞時的幾倍久', 0.8, 'font-size:22px;color:var(--ink)');
    html += tx('sm', 120, yb - 64, '黑框：南下、北上各自最塞的一格', 1.1, 'font-size:22px;color:var(--ink)');
    html += tx('sm', 120, yb - 32, `${md(lastWork.date)} 是連假前最後一個上班日：南下下午可能比預測塞（${D.ref('limits')}）`, 1.2, 'font-size:20px;color:var(--ink)');
    const S1 = 'N1_TPE_TXG', N1 = 'N1_TXG_TPE', s = worstDay(S1), n = worstDay(N1);
    html += tx('p', 120, 186, `${s.date.slice(0, 4)} 年${roadOf(S1)} ${segOf(S1)}最塞是 ${md(s.date)}（${s.day_label}）${E(s.worst_hour)} 時出發；${segOf(N1)}是 ${md(n.date)}（${n.day_label}）${E(n.worst_hour)} 時出發`, 0.3, 'font-size:38px');
    // 標題：每個方向的路線多數決。每條路線取一天（dayOf），票最多的那天＝這個方向最塞的那天，沒投給它的路線＝例外；同票就兩天都寫
    const vote = (codes, dayOf) => {
      const votes = new Map();
      codes.forEach((c) => votes.set(dayOf(c), (votes.get(dayOf(c)) || 0) + 1));
      const k = Math.max(...votes.values()), days = [...votes.keys()].filter((d) => votes.get(d) === k);
      const ex = codes.filter((c) => !days.includes(dayOf(c)));
      return { day: days.join('或'), n: codes.length - ex.length, of: codes.length, ex };
    };
    const ratio = (r) => r.worst_tt / r.ff, holRecs = (code) => recs(code).filter((r) => r.in_holiday);
    const top27 = (code) => holRecs(code).reduce((a, b) => (ratio(b) > ratio(a) ? b : a));   // 2027 預測：連假期間白天最塞倍數最大的那天
    const pk = N.eda.cny_peak_cell, nCny = N.calendar.holiday_times['春節'];
    const topHist = (code) => Object.entries(pk[code].day_max).reduce((a, b) => (b[1] > a[1] ? b : a))[0];   // 過去幾年平均（和 eda-cny 同一個算法）
    const top24 = (code) => holRecs(code).reduce((a, b) => (b.peak_tt_2024 > a.peak_tt_2024 ? b : a)).day_label;   // 2024 實際（同樣的日曆排法）
    const v = { S: vote(SOUTH, (c) => top27(c).day_label), N: vote(NORTH, (c) => top27(c).day_label) };
    const hist = { S: vote(SOUTH, topHist), N: vote(NORTH, topHist) }, v24 = { S: vote(SOUTH, top24), N: vote(NORTH, top24) };
    // 2024 年連假裡各方向最塞的日子：南下有例外就放括號列出來；北上和 2027 預測同一天說「也」、不同天說「卻」，不是每條都一樣說「多半」
    const ex24 = v24.S.ex.length ? `（${v24.S.of} 條有 ${v24.S.n} 條，${v24.S.ex.map((c) => `${say(nameOf(c))}是${top24(c)}`).join('、')}）` : '';
    const most24 = v24.N.n === v24.N.of ? '都' : v24.N.n > 1 ? '多半' : '';
    if (SOUTH.length !== NORTH.length) console.error('fc-heat：南下、北上的路線數不一樣，講稿「每個方向幾條路線」要改');
    // 例外的路線：多數那天的倍數和它自己最塞那天差不到 near_pct（5%，和「差不多快」同一個比例）就說「和多數那天差不多」
    const ex = (g) => {
      const t = v[g].ex.map((code) => {
        const r = top27(code), m = recs(code).find((x) => x.day_label === v[g].day);
        return `${say(nameOf(code))}${r.day_label}${m && ratio(m) >= (1 - N.design.near_pct) * ratio(r) ? `（和${v[g].day}差不多）` : ''}`;
      });
      return t.length ? `，例外是${t.join('、')}` : '';
    };
    const cnt = (g) => (v[g].n === v[g].of ? '都是' : `有 ${v[g].n} 條`);
    // 講稿：和 2024（同樣的日曆排法）比、北上前兩名差多少、第 10 頁（過去幾年平均）各自最塞的是哪天
    const h0 = r0[ha], y27 = h0.date.slice(0, 4), d24s = recs(S1).find((r) => r.date === h0.date).date_2024, y24 = d24s.slice(0, 4);
    const f24 = DD.folds.find((f) => f.holiday === `${y24}春節`), d24 = new Date(d24s + 'T00:00:00');
    const wd24 = '日一二三四五六'[d24.getDay()], len24 = +f24.length, len27 = N.calendar.cny_2027.days;
    const [n1st, n2nd] = recs(N1).slice().sort((a, b) => ratio(b) - ratio(a));
    if (wd24 !== h0.weekday || len24 !== len27) console.error(`fc-heat：${y24} 和 ${y27} 春節的日曆排法不一樣，講稿「一樣是週幾開始放」要改`);
    if (ratio(n2nd) < (1 - N.design.near_pct) * ratio(n1st)) console.error('fc-heat：國 1 北上最塞的兩天差超過 5%，講稿「本來就差不多」要改');
    D.page({
      // 標題開頭寫「預測」，和第 10 頁（過去 5 年平均：南下初一、北上初三）分開；年份放副標
      // （「2027 南下初二、北上初四最塞」右緣 1566，壓到指示牌，上限 1535）
      id: 'fc-heat', title: `預測南下${v.S.day}、北上${v.N.day}最塞`, foot: `${SRC}；格子裡的數字無條件捨去到小數第二位`, dur: 2.2, html,
      notes: `這是 ${y27} 春節的預測，每格是一條路線一天，數字是白天最塞時要開不塞時的幾倍久。`
        + `南下 ${SOUTH.length} 條路線${cnt('S')}${v.S.day}最塞${ex('S')}；北上${cnt('N')}${v.N.day}最塞${ex('N')}。`
        + `${D.ref('eda-cny')}的過去 ${nCny} 年平均是南下${hist.S.day}、北上${hist.N.day}；`
        + `${y27} 和 ${y24} 一樣週${h0.weekday}${h0.day_label}開始放、放 ${len27} 天，${y24} 年連假裡南下${v24.S.day === v.S.day ? '也' : ''}是${v24.S.day}最塞${ex24}，`
        + `北上${v24.N.day === v.N.day ? '也' : '卻'}${most24}是${v24.N.day}；`
        + `${n2nd.day_label}、${n1st.day_label}本來就差不多，${y27} 年${say(segOf(N1))}預測是 ${x2(ratio(n2nd))} 對 ${x2(ratio(n1st))} 倍。`
        + `${md(lastWork.date)} 是連假前最後一個上班日，南下下午可能比預測塞，${D.ref('limits')}說。`,
    });
  }

  // ------------------------------------------------------------ 答案頁：國 1 南下、北上
  D.answerPage('N1_TPE_TXG');
  D.answerPage('N1_TXG_TPE');

  // ------------------------------------------------------------ 四塊情報板
  {
    const pick = ['N1_TPE_TXG', 'N5_TPE_ILA', 'N1_TXG_TPE', 'N5_ILA_TPE'].filter((c) => CODES.includes(c));
    const BW = 790, BH = 222, POS = [[120, 262], [1010, 262], [120, 580], [1010, 580]];
    const led = ([s, e]) => (s === e ? `${s}時` : `${s}～${e}時`);                       // 情報板的寫法：「17～21時」
    const gap = (r) => R(r.worst_tt) - R(r.best_tt);                                      // 兩個顯示出來的整數相減
    const day = (h) => h >= H0 && h <= H1;
    let html = '';
    const boards = pick.map((code, i) => {
      const r = worstDay(code), [x, y] = POS[i], at = 0.5 + i * 0.25, tt = N.hourly2027[code][r.date].tt;
      const road = r.name.replace(/^國(\d) /, '國道$1號 ');
      // 比較順：只列白天裡的 calm_hours；分鐘數＝這些整點的預測車程（最快～最慢，取整後一樣就寫一個數）
      const calm = r.calm_hours.filter(day), mins = [...new Set(calm.map((h) => R(tt[h])))].sort((a, b) => a - b);
      const mTxt = mins.length > 1 ? `${mins[0]}～${mins[mins.length - 1]}` : `${mins[0]}`;
      // 避開：會塞＋邊緣（整天）
      const avoid = D.hourRuns([...r.cong_hours, ...r.edge_hours]);
      html += tx('led', x + 34, y + 24, `${road}　${md(r.date)}（${r.day_label}）`, at + 0.2, 'font-size:30px');
      html += tx('led', x + 34, y + 76, calm.length ? `${D.hourRuns(calm).map(led).join('、')}出發　約${mTxt}分鐘` : '白天沒有比較順的時段', at + 0.3, 'font-size:38px');
      html += tx('led', x + 34, y + 148, avoid.length ? `避開 ${avoid.map(led).join('、')} 出發` : '這天預測都不會塞', at + 0.4, 'font-size:32px');
      html += tx('sm', x, y + BH + 12, `同一天最塞是 ${r.worst_hour} 時出發，要 ${R(r.worst_tt)} 分，比最快多 ${gap(r)} 分`, at + 0.4, 'font-size:24px;color:var(--ink)');
      return [x, y, at];
    });
    const rs = pick.map(worstDay), big = rs.reduce((a, b) => (gap(b) > gap(a) ? b : a));
    // 8 條路線、每一天裡，挑對時間省最多的那一格
    const top = FC.reco.reduce((a, b) => (gap(b) > gap(a) ? b : a));
    html += tx('p', 120, 186, `${pick.length} 條路線各挑預測最塞的一天：白天（${D.clock(H0)}到${D.clock(H1)}）比較順的出發時間`, 0.3, 'font-size:36px');
    html += tx('p', 120, 870, `${CODES.length} 條路線裡，挑對時間省最多的是${top.name.replace(/^國(\d) /, '國 $1 ')}${top.day_label}：${top.best_hour} 時出發約 ${R(top.best_tt)} 分、${top.worst_hour} 時約 ${R(top.worst_tt)} 分，差 ${E(gap(top))} 分`, 1.6, 'font-size:30px');
    D.page({
      // 標題只寫起訖點：寫「國 1 北上」會和下面「國 1 高雄→五股…差 245 分」打架（兩條都是國 1 北上）
      id: 'fc-cms', title: `${segOf(big.corridor)}挑對時間省 ${gap(big)} 分`,
      foot: `${SRC}；「避開」＝預測會塞（要開不塞時 ${N.design.congest_ratio} 倍以上）和它前後一小時`, dur: 2.4, html,
      notes: `${pick.length} 條路線各挑預測最塞的一天，情報板寫的是白天比較順的出發時間；「避開」是預測會塞的時段，加上它前後一小時。`
        + `例如${say(big.name)}${big.day_label}，${D.hourRuns(big.calm_hours.filter(day)).map(D.span).join('、')}出發比較順，${big.best_hour} 時約 ${R(big.best_tt)} 分；${big.worst_hour} 時出發要 ${R(big.worst_tt)} 分，多 ${gap(big)} 分。`
        + `${CODES.length} 條路線裡，挑對時間省最多的是${say(top.name)}${top.day_label}：${top.best_hour} 時出發約 ${R(top.best_tt)} 分，${top.worst_hour} 時要 ${R(top.worst_tt)} 分，差 ${gap(top)} 分。`,
      draw(t) { boards.forEach(([x, y, at], i) => K.cms(x, y, BW, BH, { reveal: K.at(t, at, 0.4), post: false, seed: 600 + i * 7 })); },
    });
  }

  // ------------------------------------------------------------ 收假最後一天的事後檢查
  {
    const la = FC.last_day_alt, LA = DD.last_alt, code = LA.corridor;
    const y27 = la.y2027.find((r) => r.corridor === code), h = N.hourly2027[code][la.date];
    const rr = recs(code).find((r) => r.date === la.date), y24 = rr.date_2024.slice(0, 4);   // h.tt2024＝同樣日曆排法那年的實際值
    const same = LA.days.filter((d) => d.day_label === la.day_label);
    const X0 = 190, X1 = 1130, Y0 = 800, Y1 = 330;
    const all = [...h.tt, ...y27.split_hourly, ...h.tt2024.filter((v) => v != null), ...same.flatMap((d) => d.tt)];
    const vmax = Math.ceil(Math.max(...all) / 10) * 10, vmin = Math.floor(Math.min(...all, h.ff) / 10) * 10;
    const px = G.lin(0, 23, X0, X1), py = G.lin(vmin, vmax, Y0, Y1);
    const ticks = [];
    for (let v = vmin; v <= vmax; v += 10) ticks.push(v);
    const ax = G.yAxis({ x0: X0, x1: X1, ticks, py, at: 0.2, size: 22 });
    let svg = G.rect(px(H0), Y1, px(H1) - px(H0), Y0 - Y1, { fill: '#e2e5e1' }) + ax.svg + G.line(X0, Y0, X1, Y0, { w: 2.5 }) + G.line(X0, Y0, X0, Y1 - 10, { w: 2.5 });
    for (let hr = 0; hr <= 23; hr++) svg += G.line(px(hr), Y0, px(hr), Y0 + (hr % 3 ? 6 : 12), { w: 2 });
    const DASH = ['9 7', '2 7'], DL = la.day_label;
    let s2 = G.series(h.tt2024, px, py, { stroke: K.C.ink2, w: 2.5, dash: DASH[0] });
    same.forEach((d) => { s2 += G.series(d.tt, px, py, { stroke: K.C.ink2, w: 3, dash: DASH[1] }); });
    const s3 = G.series(h.tt, px, py, { stroke: K.C.ink, w: 5, draw: true }), s4 = G.series(y27.split_hourly, px, py, { stroke: K.C.red, w: 3.5, draw: true });
    const lg1 = G.legend([{ kind: 'line', w: 5, label: `我們的預測（${LAB[FIN]}）` }, { kind: 'line', color: K.C.red, w: 3.5, label: `另一種查表：只查${DL}收假的往年（預測）` }], X0, 880, 1.0, 22);
    const lg2 = G.legend([{ kind: 'dash', color: K.C.ink2, label: `${y24} ${DL}收假（實際）` },
      ...same.map((d) => ({ kind: 'dash', color: K.C.ink2, w: 3, dash: DASH[1], label: `${d.date.slice(0, 4)} ${d.day_label}收假（實際）` })), { kind: 'band', color: '#e2e5e1', fo: 1, label: '白天' }], X0, 920, 1.0, 22);
    let html = G.svg(svg, 0.2) + G.svg(s2, 0.5) + G.svg(s3, 0.7) + G.svg(s4, 1.0) + G.svg(lg1.svg + lg2.svg, 1.0) + ax.html + lg1.html + lg2.html;
    html += G.xTicks({ ticks: [0, 3, 6, 9, 12, 15, 18, 21], px, y: Y0 + 22, at: 0.2, size: 22 });
    html += tx('sm c', (X0 + X1) / 2, Y0 + 50, '幾點出發', 0.2, 'font-size:22px');
    html += tx('sm', X0 - 14, Y1 - 52, '要開幾分鐘', 0.2, 'transform:translateX(-100%) translateX(110px);font-size:22px');
    html += tx('p', 120, 186, `${nameOf(code).replace(/^國(\d) /, '國 $1 ')}　${md(la.date)}（${DL}，收假最後一天）`, 0.2, 'font-size:36px');
    // 歷年「收假那一天」白天最塞的實際值：vs_2024.top 就是這一格（2027 和 2024 差最多的那格），history 是它歷年同位置的值
    const top = FC.vs_2024.top;
    if (top.corridor !== code || top.date !== la.date) console.error('fc-lastday：vs_2024.top 不是這一格，歷年收假那天的數字要另外找');
    const sameY = top.history.filter((x) => x.day_label === DL), later = top.history.filter((x) => x.festival_offset > la.festival_offset);
    const yrs = sameY.map((x) => x.hol_ref.slice(0, 4)).join('、'), sameV = sameY.map((x) => R(x.peak_tt));
    const lv = later.map((x) => R(x.peak_tt)), laterTxt = `${Math.min(...lv)}～${Math.max(...lv)}`;
    const laterLab = [...new Set(later.map((x) => x.day_label))].join('、');   // 「初六、初八」
    const off = R(y27.official);
    // 要走這天：白天裡比較順、包含白天最快時刻的那一段
    const go = D.hourRuns(rr.calm_hours.filter((x) => x >= H0 && x <= H1)).find(([a, b]) => a <= rr.best_hour && rr.best_hour <= b) || [rr.best_hour, rr.best_hour];
    const goTxt = `${D.clockSpan(go)}出門（約 ${E(R(rr.best_tt))} 分）`;
    // 事後檢查：只算收假那一天（每條路線 24 個整點），比兩種查表（每年收假那天一起查 vs. 只查同樣初幾收假的往年），不是比混合系統。
    // 它是所有路線整天的平均；右下「照往年抓時間」講的是這條路這天白天的尖峰，兩件事不矛盾
    const tc = la.test_check, worse = tc.every((c) => c.mae_split > c.mae_pooled);
    const nC = new Set(tc.flatMap((c) => c.by_corridor.map((b) => b.corridor))).size;   // 幾條路線一起算
    if (tc.some((c) => c.by_corridor.length !== nC)) console.error('fc-lastday：兩次春節的事後檢查路線數不一樣，「幾條路線一起算」要改');
    if (tc.every((c) => c.mae_split < c.mae_pooled)) console.error('fc-lastday：分初幾在每次春節都比較準，「不能說分初幾就比較準」要改');
    const chk = `${worse ? '反而更不準' : '也沒有比較準'}，所以不能說分初幾就比較準`;
    const tcTxt = tc.map((c) => `${c.holiday.slice(0, 4)} 年（${c.day_label}收假）${c.mae_pooled.toFixed(2)} 變 ${c.mae_split.toFixed(2)} 分`).join('<br>');
    const RX = 1190, RW = 640, SEP = (y) => G.line(RX, y, RX + RW, y, { stroke: K.C.band, w: 1.5 });
    html += G.svg(SEP(430) + SEP(746), 1.1);
    html += tx('p', RX, 286, `這天模型猜白天最塞約 ${E(off)} 分，但同樣${DL}收假的 ${yrs} 年要 ${sameV.map(E).join('、')} 分；<br>比較晚（${laterLab}）收假的年份只有 ${laterTxt} 分`, 1.1, `width:${RW}px;font-size:28px`);
    html += tx('lab', RX, 450, '事後檢查（正式考之後才做，不拿來換模型）', 1.25, `font-size:26px;color:var(--red);white-space:normal;width:${RW}px`);
    // 右欄的長句在詞組之間斷行（每行都在欄寬以內），不會斷在「查｜表」「保險起見請｜預留」中間
    html += tx('p', RX, 490, `只算收假那一天、${nC} 條路線一起算，<br>比的是兩種查表：改成只查同樣初幾收假的往年，<br>${chk}`, 1.3, `width:${RW}px;font-size:28px`);
    html += tx('p', RX, 628, `平均猜錯：<br>${tcTxt}`, 1.35, `width:${RW}px;font-size:24px;color:var(--ink2)`);
    // 往年的 78、68 分在右欄最上面已經寫了，這裡只講兩件事怎麼接起來（和第 33 頁同一個說法）
    html += tx('p', RX, 764, `不過那是 ${nC} 條路線整天的平均；<br>這條路這天白天的尖峰，<br>保險起見請照往年抓時間，<br>或${goTxt}。`, 1.45, `width:${RW}px;font-size:28px`);
    // 講稿說明線型：虛線（同樣日曆排法那年）、點線（其他同樣初幾收假的年份）都是實際；和前一句的年份一樣就說「那兩年」，不一樣就寫出年份
    const lineYrs = [y24, ...same.map((d) => d.date.slice(0, 4))], sameYrs = sameY.map((x) => x.hol_ref.slice(0, 4));
    const asBefore = lineYrs.length === sameYrs.length && [...lineYrs].sort().join() === [...sameYrs].sort().join();
    const lineSay = `虛線${same.length ? '、點線' : ''}是${asBefore ? `那${'一兩三四五六七八九'[lineYrs.length - 1]}年` : ` ${lineYrs.join('、')} 年`}實際`;
    D.page({
      id: 'fc-lastday', title: `${roadOf(code)} ${code.endsWith('_TPE') ? '北上' : '南下'}收假日可能比預測塞`, foot: `${SRC}；白天＝${D.clock(H0)}到${D.clock(H1)}`, dur: 2.4, html,
      notes: `${la.date.slice(0, 4)} 年${DL}收假那天走${say(nameOf(code))}，模型猜白天最塞約 ${off} 分鐘，但同樣${DL}收假的 ${yrs} 年實際要 ${sameV.join('、')} 分鐘；比較晚收假的年份只有 ${laterTxt.replace('～', ' 到 ')} 分鐘。`
        + `黑線是我們的預測，紅線是只查${DL}收假往年的另一種查表，${lineSay}。`
        + `模型靠的查表，收假日不分初幾、每年混在一起看，所以黑線偏低。`
        + `正式考之後的事後檢查只算收假那天、${nC} 條路線一起算，比兩種查表：只查同樣初幾收假的往年${chk}；模型本來就不會因為事後檢查而換。`
        + `不過那是 ${nC} 條路線整天的平均；這條路這天的尖峰，保險起見請照往年抓時間，或${D.clockSpan(go).replace('～', ' 到 ')}出門，約 ${R(rr.best_tt)} 分鐘。`,
    });
  }
})();
