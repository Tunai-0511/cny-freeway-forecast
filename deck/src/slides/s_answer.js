/* 「幾點出門」頁：某條路線某一天的逐時預測（2027 春節）。D.answerPage(code[, date])，date 不給就用預測最塞的那一天。
 * 每個整點分三種（N.forecast.reco 的 cong_hours／edge_hours／calm_hours）：
 *   會塞＝預測要開不塞時 1.3 倍以上；邊緣＝緊鄰會塞的前後一小時（可能已經塞了）；比較順＝其餘。
 * 邊緣這條規則只用模擬考定（N.forecast.edge_check.valid）。 */
(function () {
  const tx = D.tx, N = window.N, TX = N.deck.texts, LAB = TX.labels, FIN = TX.final_model, FC = N.forecast;
  const md = (d) => `${+d.slice(5, 7)}/${+d.slice(8, 10)}`;
  const pct = (v) => Math.round(v * 100);
  /** 講稿用的路線名（要唸出來）：「國1 五股→台中」→「國 1 五股到台中」 */
  const say = (name) => name.replace(/^國(\d) /, '國 $1 ').replace('→', '到');
  /** 連續的時段：[[起, 迄], ...]（含頭含尾） */
  D.runs = (flags) => {
    const out = [];
    let s = null;
    flags.forEach((f, i) => {
      if (f && s == null) s = i;
      if (s != null && (!f || i === flags.length - 1)) { out.push([s, f ? i : i - 1]); s = null; }
    });
    return out;
  };
  /** 整點清單（例如 [0,1,2,19,20]）→ 連續的時段 */
  D.hourRuns = (hours) => D.runs(Array.from({ length: 24 }, (_, i) => hours.includes(i)));
  D.span = ([s, e]) => (s === e ? `${s} 時` : `${s}～${e} 時`);
  /** 整點 → 口語時刻：6 → 早上 6 點、21 → 晚上 9 點 */
  const period = (h) => (h === 0 ? '半夜' : h < 6 ? '凌晨' : h < 12 ? '早上' : h === 12 ? '中午' : h < 18 ? '下午' : '晚上');
  const h12 = (h) => (h % 12 === 0 ? 12 : h % 12);
  D.clock = (h) => `${period(h)} ${h12(h)} 點`;
  D.clockSpan = ([s, e]) => (s === e ? D.clock(s) : period(s) === period(e) ? `${period(s)} ${h12(s)}～${h12(e)} 點` : `${D.clock(s)}～${D.clock(e)}`);
  D.md = md;
  D.say = say;

  // 整份共用的說法（FIXES 第 2 節第 3、6 點）
  const IV = N.eval.intervals[FIN], hardest = IV.by_level[IV.by_level.length - 1], CN = '零一二三四五六七八九十';
  /** 灰色範圍的實測：正式考整體、實際最塞那一層 */
  D.bandCheck = `正式考實測約 ${pct(IV.coverage)}%；真的很塞的時候只有約${CN[Math.round(hardest.coverage * 10)]}成`;
  const EC = FC.edge_check.valid;
  /** 邊緣（緊鄰會塞時段的整點）的理由：只用模擬考。calm_rate 只算列為「比較順」的整點（不是邊緣以外的全部，也不含會塞的整點）。
   *  分兩句存：答案頁畫面上一句一行，講稿接成一句 */
  const EW = [`模擬考裡這種整點有 ${pct(EC.edge_rate)}% 其實已經塞了`, `列為「比較順」的整點只有 ${pct(EC.calm_rate)}% 塞了`];
  D.edgeWhy = EW.join('，');

  D.answerPage = function (code, date, o = {}) {
    const recs = FC.reco.filter((r) => r.corridor === code);
    const r = date ? recs.find((x) => x.date === date) : recs.reduce((a, b) => (b.worst_tt > a.worst_tt ? b : a));
    const h = N.hourly2027[code][r.date];
    const ff = h.ff, cong = N.design.congest_ratio, [H0, H1] = N.design.day_hours;
    const X0 = 190, X1 = 1180, Y0 = 790, Y1 = 330;
    const vmax = Math.ceil(Math.max(...h.hi, ...h.tt2024.filter((v) => v != null)) / 50) * 50;
    const vmin = Math.floor((ff * 0.8) / 50) * 50;
    const px = G.lin(0, 23, X0, X1), py = G.lin(vmin, vmax, Y0, Y1);
    const congRuns = D.hourRuns(r.cong_hours), edgeRuns = D.hourRuns(r.edge_hours), calmRuns = D.hourRuns(r.calm_hours);
    const b = r.best_hour, w = r.worst_hour;
    // 標題寫起訖點（「台中→五股」），不寫「北上」：同方向的其他路線（例如國 1 高雄→五股）不一定適用同一個建議
    const seg = r.name.replace(/^國\d+ /, '');
    const bt = Math.round(r.best_tt), wt = Math.round(r.worst_tt);
    // 標題的建議：白天最快的時刻落在哪一段「比較順」的時段，就建議那一段
    // （找不到＝白天最快的時刻也在會塞或邊緣裡；整天都比較順就直接講白天最快的時刻）
    const run = calmRuns.find(([s, e]) => s <= b && b <= e), allCalm = run && run[0] === 0 && run[1] === 23;
    const when = !run || allCalm ? `白天 ${b} 時最快`
      : run[1] === 23 ? `${run[0]} 時後出發` : run[0] === 0 ? `${run[1]} 時以前出發` : `${D.span(run)}出發`;
    const lead = !run ? '這天白天沒有比較順的時段' : allCalm ? '整天都不太塞' : `${when}比較好`;
    // 不怕早起：凌晨（0～5 時）最快的時刻所在的那段「比較順」，標題沒講到才另外列
    const nb = r.night_best_hour, nbRun = calmRuns.find(([s, e]) => s <= nb && nb <= e), nRun = nbRun !== run ? nbRun : null;
    const nWhen = nRun && (nRun[0] === 0 ? `${D.clock(nRun[1])}以前` : D.clockSpan(nRun)), nt = Math.round(r.night_best_tt);
    const y24 = r.date_2024.slice(0, 4);   // 對照年（同樣日曆排法的那一年）
    const ticks = [];
    for (let v = vmin; v <= vmax; v += 50) ticks.push(v);

    // 圖：格線、灰色範圍（實際車程大概會落的地方；和 paired 頁的「可能範圍」不是同一個東西）、2024 實際、不塞的水準、預測、會塞時段、最快與最塞的點
    const ya = G.yAxis({ x0: X0, x1: X1, ticks, py, at: 0.3 });
    let s1 = ya.svg + G.line(X0, Y0, X1, Y0, { stroke: K.C.ink, w: 2.5 }) + G.line(X0, Y0, X0, Y1 - 10, { stroke: K.C.ink, w: 2.5 });
    for (let hr = 0; hr <= 23; hr++) s1 += G.line(px(hr), Y0, px(hr), Y0 + (hr % 3 ? 6 : 12), { stroke: K.C.ink, w: 2 });
    const s2 = G.band(h.hi, h.lo, px, py);
    const s3 = G.series(h.tt2024, px, py, { stroke: K.C.ink2, w: 2.5, dash: '9 7' })
      + G.line(X0, py(ff), X1, py(ff), { stroke: K.C.ink2, w: 2, dash: '3 7' });
    const s4 = G.series(h.tt, px, py, { stroke: K.C.ink, w: 5, draw: true });
    const s5 = congRuns.map(([s, e]) => G.line(px(s) - 4, Y0 + 22, px(e) + 4, Y0 + 22, { stroke: K.C.red, w: 9, cap: 'round' })).join('')
      + G.dot(px(w), py(h.tt[w]), 9, { fill: K.C.red }) + G.dot(px(b), py(h.tt[b]), 8, { fill: K.C.ink });

    const LY = 912;
    const lg = G.legend([
      { kind: 'line', label: '預測', w: 5 },
      { kind: 'band', color: K.C.band, label: '設計成十次約有八次落在灰色範圍裡' },
      { kind: 'dash', color: K.C.ink2, label: `${y24} 年${r.day_label}（實際）` },
      { kind: 'line', color: K.C.red, w: 9, label: `會塞：要開不塞時的 ${cong} 倍以上` },
    ], X0, LY, 1.0);

    let html = '';
    html += G.svg(s1, 0.2) + G.svg(s2, 0.5) + G.svg(s3, 0.8) + G.svg(s4, 0.6) + G.svg(s5, 1.3) + G.svg(lg.svg, 1.0);
    html += tx('p', 120, 196,
      `${r.name.replace(/^國(\d) /, '國 $1 ')}　${md(r.date)}（${r.day_label}）${G.em(b)} 時出發約 ${G.em(bt)} 分，最塞 ${G.em(w)} 時要 ${G.em(wt)} 分`, 0.3, 'font-size:44px');
    html += ya.html;
    html += G.xTicks({ ticks: [0, 3, 6, 9, 12, 15, 18, 21], px, y: Y0 + 34, at: 0.3 });
    html += tx('sm', X0 - 14, Y1 - 60, '要開幾分鐘', 0.3, 'transform:translateX(-100%) translateX(110px);font-size:24px');
    html += tx('sm c', (X0 + X1) / 2, Y0 + 66, '幾點出發', 0.3, 'font-size:24px');
    html += tx('sm', X0 + 14, py(ff) + 4, `不塞的話 ${Math.round(ff)} 分`, 0.9, 'font-size:24px');
    html += lg.html;
    // 情報板：白天最快的出發時刻（板子比圖頂高一點，下面才放得下邊緣的理由三行和「不怕早起」，不碰到圖例）
    const CX = 1270, CY = 322, CW = 440, CH = 236, RW = 590, POST = 28;
    const road = r.name.replace(/^國(\d) /, '國道$1號 ');
    html += tx('sm', CX, CY - 44, `白天（${D.clock(H0)}～${D.clock(H1)}）最快`, 1.2, 'font-size:24px;color:var(--ink)');
    html += tx('led', CX + 36, CY + 30, road, 1.3, 'font-size:34px');
    html += tx('led', CX + 36, CY + 92, `${b}時出發`, 1.45, 'font-size:46px');
    html += tx('led', CX + 36, CY + 156, `約 ${bt} 分鐘`, 1.6, 'font-size:46px');
    // 板子下面：比較順／邊緣／會塞各一行（30px），邊緣的理由三行（24px：定義、模擬考的兩個比例），最後是不怕早起
    const calmTxt = calmRuns.map(D.span).join('、'), edgeTxt = edgeRuns.map(D.span).join('、'), congTxt = congRuns.map(D.span).join('、');
    const RY = CY + CH + POST + 12, LH = 45, row = (y, s, at, st = '') => tx('p', CX, y, s, at, `width:${RW}px;font-size:30px;color:var(--ink);${st}`);
    html += row(RY, calmRuns.length ? `比較順：<b>${calmTxt}</b> 出發` : '這天沒有比較順的時段', 1.8);
    html += row(RY + LH, edgeRuns.length ? `邊緣（可能已經塞了）：${edgeTxt}` : '這天沒有邊緣的時段', 1.85, 'color:var(--ink2)');
    html += row(RY + 2 * LH, congRuns.length ? `會塞：${congTxt} 出發` : '這天預測都不會塞', 1.9, 'color:var(--red)');
    const EY = RY + 3 * LH + 7, EL = 24 * 1.3;
    html += tx('p', CX, EY, `邊緣＝會塞時段的前後一小時：<br>${EW.join('，<br>')}`, 2.0, `width:${RW}px;font-size:24px;line-height:1.3;color:var(--ink2)`);
    if (nRun) html += row(EY + 3 * EL + 18, `不怕早起：${nWhen}出發，約 ${G.em(nt)} 分`, 2.1);

    D.page({
      id: o.id || `answer-${code}`,
      title: o.title || `${r.day_label}${seg} ${when}`,
      foot: `資料：交通部高速公路局 TDCS M06A；預測：${LAB[FIN]}；灰色範圍用過去預測猜錯多少估出來，${D.bandCheck}`,
      dur: 2.6,
      short: o.short || `結果：${r.date.slice(0, 4)} 年春節${r.day_label}走${say(r.name)}，${lead}：${b} 時出發約 ${bt} 分鐘；最塞是 ${w} 時出發，要 ${wt} 分鐘，差了 ${wt - bt} 分鐘。`,
      notes: o.notes || (`${r.day_label}走${say(r.name)}，${lead}：白天最快是 ${b} 時出發，約 ${bt} 分鐘；最塞是 ${w} 時出發，要 ${wt} 分鐘。`
        + (congRuns.length ? `紅色是會塞的時段，前後一小時算邊緣，${D.edgeWhy}。` : '這天預測都不會塞。')
        + `灰色範圍是實際車程大概會落的地方，設計成十次約有八次落在裡面，${D.bandCheck}。`
        + `這頁黑線是預測，虛線才是 ${y24} 年${r.day_label}的實際車程。`
        + (nRun ? `不怕早起的話，${nWhen}出發約 ${nt} 分鐘。` : '')),
      html,
      draw(t) {
        K.loop(px(b), py(h.tt[b]), 34, 30, { reveal: K.at(t, 1.6, 0.5), seed: 130 });
        K.cms(CX, CY, CW, CH, { reveal: K.at(t, 1.1, 0.4), postH: POST, seed: 140 });
      },
    });
  };
})();
