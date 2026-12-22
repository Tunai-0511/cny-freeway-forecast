/* 探索性分析：第二段（資料來源）的塞車倍數分布、春節熱力圖、門架塞車地圖、關聯性，和第三段的特徵縮放（頁序只在 flow.js 定）
 * 聽眾沒學過統計：畫面和講稿都用白話（用語表見 tools/jargon.mjs）；數字一律從 window.N 來。 */
(function () {
  const tx = D.tx, N = window.N, E = G.em, DD = N.deck, EDA = N.eda, LAB = DD.texts.labels;
  const SRC = '資料：交通部高速公路局 TDCS M06A；行政院人事行政總處辦公日曆';
  const nCor = N.target.corridors.length, gap = N.design.gap_days, cong = N.design.congest_ratio;
  const name = (code) => N.target.corridors.find((c) => c.code === code).name;
  const rn = (s) => s.replace(/^國(\d) /, '國 $1 ');          // 畫面上的路線名：「國1 五股→台中」→「國 1 五股→台中」
  const say = (s) => rn(s).replace('→', '到');                // 講稿要唸出來：「國 1 五股到台中」
  // 「2024-12-31」→「2024 年底以前」
  const until = (d) => `${d.slice(0, 4)} 年${d.endsWith('-12-31') ? '底' : ` ${+d.slice(5, 7)} 月 ${+d.slice(8, 10)} 日`}以前`;
  // until 的下一天：「2024-12-31」→「2025 年起」；不是年底就寫那一天（「2024-06-30」→「2024 年 7 月 1 日起」）
  const since = (d) => {
    const t = new Date(Date.UTC(+d.slice(0, 4), +d.slice(5, 7) - 1, +d.slice(8, 10) + 1));
    return `${t.getUTCFullYear()} 年${d.endsWith('-12-31') ? '' : ` ${t.getUTCMonth() + 1} 月 ${t.getUTCDate()} 日`}起`;
  };
  // 塞車倍數的分級名稱，不用不等號：cuts＝分界（例如 [1.1, 1.3, 1.6, 2]），i＝第幾級
  const band = (cuts, i) => (i === 0 ? `不到 ${cuts[0]} 倍` : i === cuts.length ? `${cuts[i - 1]} 倍以上` : `${cuts[i - 1]}～${cuts[i]}`);
  const sg = (v, d = 2) => (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toFixed(d);
  // 圖旁的說明欄（樣子同 G.side），每段的高度照行數（<br>）算，段與段中間的細線上下留一樣的空
  const side = (items, { x, y, w, size, at = 0.9, step = 0.15, pad = 30 }) => {
    let svg = '', html = '', yy = y;
    items.forEach((s, i) => {
      if (i) { svg += G.line(x, yy, x + w, yy, { stroke: K.C.band, w: 1.5 }); yy += pad; }
      html += tx('p', x, yy, s, at + i * step, `width:${w}px;font-size:${size}px`);
      yy += s.split('<br>').length * size * 1.45 + pad;
    });
    return G.svg(svg, at) + html;
  };

  // ------------------------------------------------------------ 資料集的分布（eda-dist）：行車時間是不塞時的幾倍，各區間佔幾 %
  {
    const ds = EDA.distribution, A = 0, B = 2;          // 平常日子（N 裡叫「其他日子」：不在連假前後 3 天內）、連假期間
    const GRP = { [A]: '平常日子', [B]: ds.groups[B] };
    const nb = ds.band_labels.length, ic = ds.bands.indexOf(ds.congest) + 1;
    const pc = (v) => (v * 100 >= 10 ? (v * 100).toFixed(0) : (v * 100).toFixed(1));   // 10% 以上取整數，不到 10% 留一位小數（9.52 → 9.5）
    const X0 = 250, X1 = 1130, Y0 = 330, Y1 = 800;
    const top = Math.ceil(Math.max(...ds.share[A], ...ds.share[B]) * 10) * 10;
    const py = G.lin(0, top, Y1, Y0), gw = (X1 - X0) / nb, bw = gw * 0.34;
    let svg = '', html = '';
    const ax = G.yAxis({ x0: X0, x1: X1, ticks: [0, 20, 40, 60].filter((v) => v <= top), py, fmt: (v) => `${v}%`, at: 0.2 });
    svg += ax.svg; html += ax.html;
    for (let i = 0; i < nb; i++) {
      const cx = X0 + gw * (i + 0.5);
      [[A, cx - bw - 4, K.C.band], [B, cx + 4, K.C.ink]].forEach(([g, x, c]) => {
        const v = ds.share[g][i] * 100;
        svg += G.rect(x, py(v), bw, Y1 - py(v), { fill: c });
        html += tx('sm c', x + bw / 2, py(v) - 34, pc(ds.share[g][i]), 0.4 + i * 0.05, `font-size:22px;color:var(--ink)${g === B && i >= ic ? ';font-weight:700' : ''}`);
      });
      svg += G.rect(cx - 52, Y1 + 18, 104, 14, { fill: G.LEVELS[i].color });
      html += tx('sm c', cx, Y1 + 42, band(ds.bands, i), 0.3, 'font-size:24px;color:var(--ink)');
    }
    svg += G.line(X0, Y1, X1, Y1, { w: 2.5 });
    const xc = X0 + gw * ic;
    svg += G.line(xc, Y0 - 10, xc, Y1, { stroke: K.C.ink2, w: 2, dash: '8 6' });
    html += tx('sm', xc + 14, Y0 - 6, `${ds.congest} 倍以上算塞車 →`, 0.6, 'font-size:24px;color:var(--ink)');
    html += tx('sm c', (X0 + X1) / 2, Y1 + 86, '行車時間是不塞時的幾倍', 0.3, 'font-size:24px');
    const lg = G.legend([{ kind: 'rect', color: K.C.band, label: GRP[A] }, { kind: 'rect', color: K.C.ink, label: GRP[B] }], X0, 262, 0.3);
    html = G.svg(svg, 0.3) + G.svg(lg.svg, 0.3) + html + lg.html;
    html += tx('sm', X0 + lg.width + 10, 262, '（長條上的數字：佔全部時段的幾 %）', 0.3, 'font-size:24px');
    const cs = ds.cong_share, sh = ds.share, dc = ds.corridors;
    // 每條路線：連假期間和平常日子比，排中間的行車時間差幾分（取最大的那條）、最塞的 5% 差幾分（最少、最多各是哪條路線）
    const dMed = (c) => Math.abs(c.holiday.p50 - c.other.p50), d95 = (c) => c.holiday.p95 - c.other.p95;
    const dmed = Math.max(...dc.map(dMed)).toFixed(1);
    const cLo = dc.reduce((a, c) => (d95(c) < d95(a) ? c : a)), cHi = dc.reduce((a, c) => (d95(c) > d95(a) ? c : a));
    const lo = d95(cLo).toFixed(1), hi = d95(cHi).toFixed(1);
    html += tx('p', 120, 186, `${nCor} 條路線、每天、每個出發時刻各算一筆，能用的共 ${E(Number(ds.rows).toLocaleString('en-US'))} 筆行車時間`, 0.4, 'font-size:40px');
    html += side([
      `${ds.congest} 倍以上算塞車：<br>連假 ${E(pc(cs[B]))}% 的時段塞車，<br>${GRP[A]}只有 ${pc(cs[A])}%`,
      `一般時段，連假和平常最多只差 ${dmed} 分；<br>最塞的那 5% 時段，連假要多開<br>${E(lo)} 分（${rn(cLo.name)}）到<br>${E(hi)} 分（${rn(cHi.name)}）`,
    ], { x: 1250, y: 300, w: 640, size: 32 });
    D.page({
      id: 'eda-dist', title: '連假只有某些時段特別塞', foot: SRC, dur: 2.2, html,
      notes: `能用的 ${Math.round(ds.rows / 1e4)} 萬筆行車時間，都換成「是不塞時的幾倍」。大部分時候不塞，連假也有 ${pc(sh[B][0])}% 的時段不到 ${ds.bands[0]} 倍。`
        + `差別在塞的時段：${ds.congest} 倍以上算塞車，連假有 ${pc(cs[B])}% 的時段塞車，平常只有 ${pc(cs[A])}%。`
        + `一般時段，連假和平常最多只差 ${dmed} 分；最塞的那 5% 時段，連假要多開 ${lo} 分（${say(cLo.name)}）到 ${hi} 分（${say(cHi.name)}）。`
        // 不說「壓小」：聽起來像故意猜小（後面預測對實際那頁剛好講尖峰猜偏低）
        // 只用正式考以前的資料（pre_test_until 以前），每一組也都是倍數比縮小後偏得多，才加最後一句
        + '少數時段塞很久，所以模型學的時候先把很大的倍數縮小來看，免得被少數超塞的時段牽著走；猜完會再換回分鐘'
        + ((ds.skew_pre_test || []).length && ds.skew_pre_test.every((s) => s.ratio > s.log) ? `。只看 ${until(ds.pre_test_until)}的資料（${since(ds.pre_test_until)}的資料留到最後檢查準不準），也一樣是少數時段塞很久。` : '。'),
    });
  }

  // ------------------------------------------------------------ 春節熱力圖（eda-cny）
  {
    const pk = EDA.cny_peak_cell, nCny = N.calendar.holiday_times['春節'], codes = Object.keys(pk);
    const isN = (c) => c.endsWith('_TPE');                      // 往台北端（五股、土城、南港）的是北上收假
    // 每條路線白天哪天最塞：day_max（每天 6～21 時最塞的倍數，存 4 位小數）取最大的那天；倍數顯示一律取一位小數
    const top = (c) => Object.entries(pk[c].day_max).reduce((a, b) => (b[1] > a[1] ? b : a));   // [哪天, 倍數]
    const r1 = (c) => top(c)[1].toFixed(1);
    // 最塞那一格（pk[c].hour）要落在白天最塞的那天，講「哪天幾時、幾倍」才對得上
    codes.forEach((c) => { if (pk[c].day !== top(c)[0] || pk[c].hour < 6 || pk[c].hour > 21) console.error(`eda-cny：${c} 最塞的一格不在白天最塞的那天，講稿的說法要改`); });
    // 標題用每個方向各路線的多數決；ex＝最塞那天和多數不一樣的路線
    const vote = (north) => {
      const cs = codes.filter((c) => isN(c) === north), n = {};
      cs.forEach((c) => { n[top(c)[0]] = (n[top(c)[0]] || 0) + 1; });
      const day = Object.keys(n).reduce((a, b) => (n[b] > n[a] ? b : a));
      if (Object.values(n).filter((v) => v === n[day]).length > 1) console.error(`eda-cny：${north ? '北上' : '南下'}最塞的日子沒有多數，標題要改字`);
      return { day, cs, ex: cs.filter((c) => top(c)[0] !== day) };
    };
    const VS = vote(false), VN = vote(true);
    // 畫面只畫國 1 五股↔台中這兩段：圖名、副標、講稿都寫出起訖點，免得被當成整個方向
    const S1 = 'N1_TPE_TXG', N1 = 'N1_TXG_TPE';
    const when = (c) => `${top(c)[0]} ${pk[c].hour} 時`;   // 「初一 14 時」
    const od = (c) => rn(name(c)).replace(/^國 \d /, ''), odSay = (c) => od(c).replace('→', '到');   // 「五股→台中」、唸「五股到台中」
    const MAPS = [[S1, `${rn(name(S1))}（返鄉）`, 262], [N1, `${rn(name(N1))}（收假）`, 1132]];
    const CW = 27, CH = 34, Y0 = 336;
    let svg = '', html = '';
    const loops = [];
    MAPS.forEach(([code, lab, x0]) => {
      const m = DD.cny_heat[code];
      m.M.forEach((row, i) => row.forEach((v, j) => { if (v != null) svg += G.rect(x0 + j * CW, Y0 + i * CH, CW - 1.5, CH - 1.5, { fill: G.ratioColor(v) }); }));
      m.labels.forEach((l, i) => { html += tx('sm', x0 - 12, Y0 + i * CH + 3, l, 0.3, 'transform:translateX(-100%);font-size:22px;color:var(--ink)'); });
      [0, 6, 12, 18].forEach((h) => { html += tx('sm c', x0 + h * CW + CW / 2, Y0 + m.M.length * CH + 8, String(h), 0.3, 'font-size:22px'); });
      html += tx('lab', x0, Y0 - 52, lab, 0.2, 'font-size:30px');
      let bi = 0, bj = 0;
      m.M.forEach((row, i) => row.forEach((v, j) => { if (v != null && v > m.M[bi][bj]) { bi = i; bj = j; } }));
      loops.push([x0 + bj * CW + CW / 2, Y0 + bi * CH + CH / 2]);
    });
    html += tx('sm c', 262 + 12 * CW, Y0 + 13 * CH + 40, '出發時刻（時）', 0.3, 'font-size:22px');
    html += tx('sm c', 1132 + 12 * CW, Y0 + 13 * CH + 40, '出發時刻（時）', 0.3, 'font-size:22px');
    const cuts = G.LEVELS.slice(0, -1).map((l) => l.max), LT = '顏色：要開不塞時的幾倍', LY = 856;
    html += tx('sm', 262, LY, LT, 0.8, 'font-size:24px;color:var(--ink)');
    const lg = G.legend(G.LEVELS.map((l, i) => ({ kind: 'rect', color: l.color, label: band(cuts, i) })), 262 + G.tw(LT, 24) + 30, LY, 0.8);
    const ring = loops.map(([x, y]) => G.dot(x, y, 25, { fill: 'none', stroke: K.C.paper, w: 8 }) + G.dot(x, y, 25, { fill: 'none', stroke: K.C.ink, w: 3.5 })).join('');
    html = G.svg(svg, 0.3) + G.svg(ring, 1.2) + G.svg(lg.svg, 0.8) + html + lg.html;
    html += tx('sm', 262, LY + 42, '圈起來的是最塞的時段', 0.8, 'font-size:24px');
    // 副標的時刻、倍數只屬於畫面上這兩段（圖名就在正下方，寫「國 1」會太長、擠到右緣）
    html += tx('p', 120, 186, `過去 ${nCny} 年平均：${od(S1)}${top(S1)[0]} ${E(pk[S1].hour)} 時出發最塞，${E(r1(S1))} 倍；${od(N1)}${top(N1)[0]} ${E(pk[N1].hour)} 時，${E(r1(N1))} 倍`, 0.4, 'font-size:40px');
    // 8 條路線裡白天最塞、半夜最塞的各是哪條；畫面上只有國 1 兩條，其他路線要說「畫面上沒有」
    const onScr = MAPS.map((m) => m[0]), off = (c) => (onScr.includes(c) ? '' : '（畫面上沒有）');
    const worst = codes.reduce((a, b) => (top(b)[1] > top(a)[1] ? b : a));
    // 多數決的結果和例外：「南下 4 條都是初一最塞；北上只有國 5 羅東到南港例外：初四最塞，也是 8 條裡最塞的，15 時 3.0 倍（畫面上沒有）」
    let last = null;
    const exSay = (c) => { last = c; return `${say(name(c))}例外：${top(c)[0]}最塞${c === worst ? `，也是 ${nCor} 條裡最塞的` : ''}，${pk[c].hour} 時 ${r1(c)} 倍${off(c)}`; };
    const voteSay = (V, dir) => (V.ex.length ? `${dir}只有${V.ex.map(exSay).join('；')}` : `${dir} ${V.cs.length} 條都是${V.day}最塞`);
    let votes = `${voteSay(VS, '南下')}；${voteSay(VN, '北上')}。`;
    if (![...VS.ex, ...VN.ex].includes(worst)) { last = worst; votes += `${nCor} 條路線裡最塞的是${say(name(worst))}${off(worst)}，${when(worst)} ${r1(worst)} 倍。`; }
    const byNight = (a, b) => (pk[b].night_max.ratio > pk[a].night_max.ratio ? b : a);
    const nc = codes.reduce(byNight), nt = pk[nc].night_max;
    const sc = onScr.reduce(byNight), st = pk[sc].night_max;
    let night = `半夜出發幾乎不塞，最多 ${nt.ratio.toFixed(1)} 倍。`;
    if (nt.ratio >= cong) {
      night = `連半夜也會塞：${nc === last ? '這條路' : say(name(nc)) + off(nc)}${nt.day} ${nt.hour} 時出發也要 ${nt.ratio.toFixed(1)} 倍`
        + (sc !== nc && st.ratio >= cong ? `；畫面上的${odSay(sc)}，${st.day} ${st.hour} 時也要 ${st.ratio.toFixed(1)} 倍。` : '。');
    }
    D.page({
      id: 'eda-cny', title: `春節南下${VS.day}、北上${VN.day}最塞`, foot: SRC, dur: 2.2, html,
      notes: `左邊是${say(name(S1))}，右邊是${odSay(N1)}：每一列是春節的一天，往右是出發時刻，顏色越深越塞。`
        + `這是過去 ${nCny} 年的平均；${N.calendar.cny_2027.start.slice(0, 4)} 年哪天最塞不一定一樣，後面再看。`
        + `${odSay(S1)}${when(S1)}出發最塞，要開不塞時的 ${r1(S1)} 倍；${odSay(N1)}${when(N1)}，${r1(N1)} 倍。`
        + votes + night,
    });
  }

  // ------------------------------------------------------------ 門架塞車地圖（eda-gantry）
  {
    const g = DD.gantry, gm = EDA.gantry_map, step = (24 * 60) / g.V[0].length;
    const X0 = 300, X1 = 1640, Y0 = 280, Y1 = 820;
    const e = g.edges, kmin = Math.min(...e), kmax = Math.max(...e);
    const px = G.lin(0, 96, X0, X1), py = G.lin(kmin, kmax, Y0, Y1);      // 五股（里程小）在上，車往上開
    const SPD = [{ min: 80, color: G.LEVELS[0].color, label: '80 以上' }, { min: 60, color: G.LEVELS[1].color, label: '60～80' },
      { min: 40, color: G.LEVELS[2].color, label: '40～60' }, { min: 20, color: G.LEVELS[3].color, label: '20～40' }, { min: -1, color: G.LEVELS[4].color, label: '不到 20' }];
    let svg = '';
    g.V.forEach((row, i) => {
      const ya = py(e[i]), yb = py(e[i + 1]);
      row.forEach((v, j) => { if (v != null) svg += G.rect(px(j), Math.min(ya, yb), px(j + 1) - px(j) + 0.4, Math.abs(yb - ya) + 0.4, { fill: SPD.find((s) => v >= s.min).color }); });
    });
    svg += G.rect(X0, Y0, X1 - X0, Y1 - Y0, { fill: 'none', stroke: K.C.ink, w: 2 });
    let html = '';
    for (let h = 0; h <= 24; h += 3) { svg += G.line(px(h * 4), Y1, px(h * 4), Y1 + 10, { w: 2 }); html += tx('sm c', px(h * 4), Y1 + 16, String(h), 0.3); }
    g.towns.forEach((tw) => {
      const y = py(tw.km);
      svg += G.line(X1, y, X1 + 12, y, { w: 2 });
      html += tx('sm', X1 + 20, y - 15, `${tw.name}（${Math.round(tw.km)}k）`, 0.3, 'color:var(--ink)');
    });
    html += tx('sm c', (X0 + X1) / 2, Y1 + 48, '時刻（時）', 0.3);
    html += tx('sm', 120, Y0 - 4, '↑ 往五股', 0.3, 'color:var(--ink)');
    html += tx('sm', 120, Y1 - 30, '台中出發', 0.3, 'color:var(--ink)');
    const LT = '平均時速（公里）：', LX = 120 + G.tw(LT, 24) + 16;
    html += tx('sm', 120, 905, LT, 0.8, 'color:var(--ink)');
    const lg = G.legend(SPD.map((s) => ({ kind: 'rect', color: s.color, label: s.label })), LX, 905, 0.8);
    html = G.svg(svg, 0.3) + G.svg(lg.svg, 0.8) + html + lg.html;
    html += tx('sm', LX + lg.width + 24, 905, '時間越晚，紅色越往下長＝塞車往後排', 0.9, 'color:var(--ink)');
    html += tx('p', 120, 186, `${gm.date.slice(0, 4)} 春節${g.day_label}，國 1 北上：${gm.slow_peak_time} 有 ${E(Math.round(gm.slow_share_max * 100))}% 的路段時速不到 ${gm.slow_kmh} 公里`, 0.4, 'font-size:40px');
    D.page({
      id: 'eda-gantry', title: '塞車從卡住的地方一路排回去', foot: SRC, dur: 2.2, html,
      notes: `這張是 ${gm.date.slice(0, 4)} 年春節${g.day_label}，國 1 北上 ${gm.links} 個路段、每 ${step} 分鐘的平均時速；車從下面的台中往上開到五股。`
        + '上午先在幾個地方卡住，接著紅色的慢速區越來越往下長：塞車從卡住的地方，往車子來的方向一路排回去。'
        + `${gm.slow_peak_time} 有 ${Math.round(gm.slow_share_max * 100)}% 的路段時速不到 ${gm.slow_kmh} 公里。`
        + '整條路不是一起變慢，所以算行車時間，要跟著車子一段一段接著算。',
    });
  }

  // ------------------------------------------------------------ 關聯性（eda-corr）
  {
    const sp = EDA.spearman, acf = EDA.acf_N1_TPE_TXG, cc = EDA.corridor_corr, wi = EDA.spearman_within_ref;
    // 這兩列不畫：兩個都隨日期一起變大，外行人看不懂為什麼南下都是負的
    const DROP = ['連假第幾天（連假前為負）', '收假後第幾天（收假前為負）'];
    DROP.forEach((f) => { if (!(f in sp.S)) console.error('eda-corr：N 裡找不到 ' + f); });
    const feats = Object.keys(sp.S).filter((f) => !DROP.includes(f)), REF = '四個月前的平常塞車水準';
    // 圖上的資訊名稱改白話（N 裡是報告用的名稱）；沒列到的照原名
    // 「距初一幾天」只在春節窗口裡算（不是春節一律是 0，一起算等於在比是不是春節）：南下負＝越後面越不塞、北上正＝越後面越塞
    const CNY = '距初一幾天（只看春節期間）';
    const PLAIN = { 連假首日: '連假第一天', 連假長度: '連假放幾天', [CNY]: '春節期間越後面的日子', [REF]: '這條路平常有多塞（主要在分哪條路）', '季節（cos）': '季節' };
    Object.keys(PLAIN).forEach((f) => { if (!(f in sp.S)) console.error('eda-corr：N 裡找不到 ' + f); });
    const mon = Math.round(gap / 30);   // 提前幾個月（問題那頁說「約 4 個月」，回測那頁才解釋天數）
    const nm = (f) => PLAIN[f] || f;
    // 「這條路平常有多塞」：合併同方向 4 條路線算的相關，大半來自路線之間；同一條路線裡各自算的範圍
    const f2 = (v) => (Math.round(v * 100) / 100 || 0).toFixed(2);      // −0.001 寫成 0.00，不寫 −0.00
    const wv = Object.values(wi).flatMap((d) => Object.values(d)), nPer = Object.keys(wi.S).length;
    // 南下、北上顯示出來一樣才說「都是」，不一樣就各寫一個
    const [refS, refN] = [sp.S[REF], sp.N[REF]].map((v) => v.toFixed(2)), refTxt = refS === refN ? `南下、北上都是 ${refS}` : `南下 ${refS}、北上 ${refN}`;
    // 路線之間每天塞車程度的相關：國 1、國 3 同方向（含國 1 台中段×高雄段）；國 5 和同方向的國 1、國 3
    const dirOf = (c) => (c.endsWith('_TPE') ? 'N' : 'S'), isN5 = (c) => c.startsWith('N5');
    const rng = (keep) => {
      const ks = Object.keys(cc), v = [];
      ks.forEach((a, i) => ks.slice(i + 1).forEach((b) => { if (dirOf(a) === dirOf(b) && keep(a, b)) v.push(cc[a][b]); }));
      return `${Math.min(...v).toFixed(2)}～${Math.max(...v).toFixed(2)}`;
    };
    const r13 = rng((a, b) => !isN5(a) && !isN5(b)), r5 = rng((a, b) => isN5(a) !== isN5(b));
    const X0 = 560, X1 = 1150, Y0 = 322, RH = 38, RING = 14;   // RING：北上空心圈的半徑（南下實心點是 9）
    const px = G.lin(-0.3, 0.35, X0, X1);
    let svg = '', html = '';
    const hot = ['連假首日', '收假日'];
    feats.forEach((f, i) => {
      const y = Y0 + i * RH;
      if (hot.includes(f)) svg += G.rect(X0 - 400, y - RH / 2 + 2, X1 - X0 + 400, RH - 4, { fill: K.C.redSoft, fo: 0.7 });
    });
    [-0.2, -0.1, 0, 0.1, 0.2, 0.3].forEach((v) => {
      svg += G.line(px(v), Y0 - RH / 2, px(v), Y0 + feats.length * RH - RH / 2, { stroke: v === 0 ? K.C.ink : K.C.band, w: v === 0 ? 2.5 : 1.5 });
      html += tx('sm c', px(v), Y0 + feats.length * RH - 8, v === 0 ? '0' : sg(v, 1), 0.3, 'font-size:22px');
    });
    html += tx('sm', px(0) - 12, Y0 - RH / 2 - 36, '← 越不塞', 0.3, 'transform:translateX(-100%);color:var(--ink)');
    html += tx('sm', px(0) + 12, Y0 - RH / 2 - 36, '越塞 →', 0.3, 'color:var(--ink)');
    feats.forEach((f, i) => {
      const y = Y0 + i * RH, a = sp.S[f], b = sp.N[f];
      svg += G.line(px(a), y, px(b), y, { stroke: K.C.pencil, w: 2 });
      // 北上的空心圈比南下的實心點大、先畫，南下的點畫在圈上面：兩個數字幾乎一樣時（「這條路平常有多塞」），看得到圈裡的點
      svg += G.dot(px(b), y, RING, { fill: K.C.paper, stroke: K.C.ink, w: 3 }) + G.dot(px(a), y, 9, { fill: K.C.ink });
      html += tx('sm', X0 - 16, y - 15, nm(f), 0.3, `transform:translateX(-100%);font-size:24px;color:var(--ink)${hot.includes(f) ? ';font-weight:700' : ''}`);
    });
    const LY = Y0 + feats.length * RH + 36, CX = 140;
    const lg = G.legend([{ kind: 'dot', color: K.C.ink, label: '南下' }, { kind: 'ring', color: K.C.ink, r: RING, label: '北上' }], CX, LY, 0.8);
    // 一起變的程度只量「一路變塞或變順」；先升後降的關係算出來也會靠近 0
    html += tx('sm', CX + lg.width, LY, '靠近 0：整體看不出變塞或變順（不代表沒關係）', 0.8);
    html = G.svg(svg, 0.3) + G.svg(lg.svg, 0.8) + html + lg.html;
    html += tx('sm', CX, LY + 40, `只看連假前後幾天的白天，用 ${until(EDA.corr_until)}的資料`, 0.8);
    html += tx('sm', CX, LY + 80, `「這條路平常有多塞」${refTxt}，是同方向 ${nPer} 條路線合起來算；同一條路線裡各自算，只有 ${f2(Math.min(...wv))}～${f2(Math.max(...wv))}`, 0.8);
    html += tx('p', 120, 186, '關聯性分析：每項事前知道的資訊和塞車程度一起變的程度（−1～+1）', 0.4, 'font-size:40px');
    const f1 = sp.S['連假首日'], n1 = sp.N['連假首日'];
    // 右欄和講稿的說法（連假第一天南下正、北上負，收假日相反；春節期間越後面南下越不塞、北上越塞；同一條路線裡幾乎沒關係）要和數字對得上
    if (!(f1 > 0 && n1 < 0 && sp.S['收假日'] < 0 && sp.N['收假日'] > 0 && sp.S[CNY] < 0 && sp.N[CNY] > 0 && Math.max(...wv) < 0.1)) console.error('eda-corr：數字和畫面、講稿的說法對不上，要改字');
    html += side([
      `連假第一天：南下 ${E(sg(f1))} 比較塞，<br>北上 ${E(sg(n1))}，稍微比較不塞；<br>收假日正好相反 → 要和方向一起看`,
      `國 1、國 3 同方向走勢很像（${r13}），<br>國 5 也有點像（${r5}）<br>→ ${nCor} 條路線共用一個模型、互相借資料，<br>再告訴它是哪條路、南下還是北上`,
      `同一條路，這一小時和前一小時<br>幾乎一樣（${acf['1'].toFixed(2)}，算法和左邊不同）；<br>但要提前約 ${mon} 個月（${gap} 天）預測，<br>那時拿不到 → 不用`,
    ], { x: 1230, y: 290, w: 660, size: 30 });
    D.page({
      id: 'eda-corr', title: '同一件事，南下北上方向相反', foot: SRC, dur: 2.2, html,
      notes: '連假第一天，南下的點在右邊比較塞，北上在左邊稍微比較不塞；收假日正好相反。'
        + `靠近 0 不代表沒關係：春節接近 0，但不是春節不塞；${PLAIN[CNY]}，南下越不塞、北上越塞，也就是南下前幾天塞、後幾天順，北上反過來；同一個方向整段平均起來就抵掉了，所以要看第幾天、哪個方向。`
        + '「這條路平常有多塞」大半在分哪條路：平常比較塞的路線連假也比較塞，同一條路線裡幾乎沒關係。'
        + `同方向的路線走勢很像，所以共用一個模型；前一小時的路況提前約 ${mon} 個月拿不到，不用。`,
    });
  }

  // ------------------------------------------------------------ 特徵縮放（eda-scaling）
  {
    const sc = EDA.scaling, knn = sc.knn_mae, km = sc.kmeans_k8;
    // 縮放方式、分群輸入的白話名稱（N 裡是報告用的名稱）
    const KN = { 不縮放: '原本的數字', 最小最大縮放: '縮到 0～1', '標準化（z 分數）': '換成同一把尺' };
    const KM = { 原始分鐘: '直接用分鐘', 'ln(行車時間÷ff)': '看慢幾倍', 各路線標準化: '每條路線各自換尺' };
    const kk = Object.keys(knn), best = kk.reduce((a, b) => (knn[b] < knn[a] ? b : a));
    if (best !== '標準化（z 分數）' || knn['最小最大縮放'] < knn['不縮放']) console.error('eda-scaling：縮放實驗的結果和畫面、講稿的說法對不上，要改字');
    const reps = Object.keys(km), nk = km[reps[0]].sizes.length;
    // 先分型再猜實際用的輸入是「看慢幾倍」（m3_kmeans.py：y＝ln(行車時間÷ff)）；右圖和左圖一樣，黑＝選了這個
    const PICK = 'ln(行車時間÷ff)';
    if (!(PICK in km) || !(km[PICK].ari_corridor < km['原始分鐘'].ari_corridor && km['各路線標準化'].ari_corridor < km['原始分鐘'].ari_corridor)) console.error('eda-scaling：分群實驗的結果和畫面、講稿的說法對不上，要改字');
    const ffs = N.target.corridors.map((c) => c.ff), cLong = N.target.corridors[ffs.indexOf(Math.max(...ffs))], cShort = N.target.corridors[ffs.indexOf(Math.min(...ffs))];
    // 左：找相似日的平均誤差（長條從 0 開始）；右：分出來的型跟「哪條路線」有多一致。兩邊的長條對齊同一排
    const LX0 = 400, LX1 = 860, LY0 = 330, BH = 56, GAP = 40, BOT = LY0 + 3 * (BH + GAP) - GAP;
    const lx = G.lin(0, 8, LX0, LX1);
    let svg = '', html = '';
    kk.forEach((k, i) => {
      const y = LY0 + i * (BH + GAP);
      svg += G.rect(LX0, y, lx(knn[k]) - LX0, BH, { fill: k === best ? K.C.ink : K.C.band });
      html += tx('sm', LX0 - 14, y + BH / 2 - 15, KN[k] || k, 0.3, 'transform:translateX(-100%);color:var(--ink)');
      html += tx('lab', lx(knn[k]) + 12, y + BH / 2 - 18, `${knn[k].toFixed(2)} 分`, 0.5, 'font-size:28px');
    });
    svg += G.line(LX0, LY0 - 20, LX0, BOT + 20, { w: 2.5 });
    html += tx('lab', 140, 256, `${LAB.M2_knn}：模擬考平均猜錯幾分鐘`, 0.2, 'font-size:30px');
    const CAP = 'font-size:24px;line-height:1.4;width:800px;color:var(--ink)';
    html += tx('p', 140, BOT + 30, `${KN['標準化（z 分數）']}：每一欄都改看「比平均高或低幾個平常的起伏」，<br>這樣每欄的數字都差不多大`, 0.6, CAP);
    // 只寫實測結果，不寫原因（原因沒有另外驗證；連假間隔已截在 60 天，不是「特別大的數字」）
    html += tx('p', 140, BOT + 108, `${KN['最小最大縮放']} 實測沒有比較好`, 0.7, CAP);
    // 右：分出來的型跟「哪條路線」有多一致（直接用分鐘時最高：分出來的主要是長路線、短路線）
    const RX0 = 1300, RX1 = 1760;
    const rx = G.lin(0, 0.4, RX0, RX1);
    reps.forEach((r, i) => {
      const y = LY0 + i * (BH + GAP), v = km[r].ari_corridor;
      svg += G.rect(RX0, y, rx(v) - RX0, BH, { fill: r === PICK ? K.C.ink : K.C.band });
      html += tx('sm', RX0 - 14, y + BH / 2 - 15, KM[r] || r, 0.3, 'transform:translateX(-100%);color:var(--ink)');
      html += tx('lab', rx(v) + 12, y + BH / 2 - 18, v.toFixed(2), 0.5, 'font-size:28px');
    });
    svg += G.line(RX0, LY0 - 20, RX0, BOT + 20, { w: 2.5 });
    html += tx('lab', 1000, 256, `${LAB.M3_kmeans}：分出的 ${nk} 型跟哪條路線有多一致`, 0.2, 'font-size:30px');
    html = G.svg(svg, 0.3) + html;
    html += tx('sm', 1000, BOT + 30, '（0＝和路線無關，1＝完全照路線分；越低＝分出的型越不是只在分哪條路）', 0.6);
    html += tx('p', 1000, BOT + 68, `${KM['各路線標準化']}也不會只分長短路線，但換完的數字，<br>在每條路線代表的塞車程度不一樣；「慢 1.5 倍」在哪條路線都是同一個意思`, 0.7, CAP.replace('width:800px', 'width:880px'));
    html += tx('sm', 1000, BOT + 146, `兩個實驗都只用 ${until(N.design.ff_until)}的資料（正式考之前）`, 0.6);
    html += tx('p', 120, 186, `特徵縮放：比兩天像不像之前，每個欄位要先換成同一把尺，不然數字大的會蓋過數字小的`, 0.4, 'font-size:34px;white-space:nowrap');
    html += tx('p', 120, 800, `直接用分鐘，分出來的型主要在分長路線（不塞要 ${Math.round(cLong.ff)} 分）和短路線（${Math.round(cShort.ff)} 分）`, 1.0, 'font-size:34px;white-space:nowrap');
    html += tx('p', 120, 866, `→ 模型一律看${E('「比不塞時慢幾倍」')}：不管路線長短，意思都一樣`, 1.1, 'font-size:34px;white-space:nowrap');
    D.page({
      id: 'eda-scaling', title: '先換成同一把尺，再比像不像', foot: SRC, dur: 2.2, html,
      notes: '找相似日要比兩天像不像，但各欄數字差很多：離下個連假幾天可以到幾十，放不放假只有 0 或 1。'
        + `${KN[best]}最準；${KN['最小最大縮放']} 實測沒比較好。`
        + '右邊是剛才的先分型再猜。'
        + '直接用分鐘，分出的型主要在分長短路線；改看慢幾倍或每條路線各自換尺就不會。'
        + '但各自換尺以後，同一個數字在每條路線代表的塞車程度不一樣；慢 1.5 倍在哪條路線都是同一個意思，所以模型一律看慢幾倍。',
    });
  }
})();
