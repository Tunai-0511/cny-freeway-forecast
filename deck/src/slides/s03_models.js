/* 第三段：用什麼模型訓練（模型由簡到難、會不會死背答案、專家分工、混合系統、算多久）
 * 聽眾沒學過統計：練習題＝訓練資料、模擬考＝驗證期、正式考＝測試期；平均誤差＝平均猜錯幾分鐘。 */
(function () {
  const tx = D.tx, N = window.N, E = G.em, TX = N.deck.texts, EV = N.eval;
  const LAB = TX.labels, REF = EV.ref, FIN = TX.final_model;   // 最終系統一定是混合系統（HYB）
  const HY = N.params.HYB, ANC = HY.final.anchor;               // 最準的單一模型：混合系統最後的比重裡，有一部分是「全部聽它」
  const by = (arr) => Object.fromEntries(arr.map((r) => [r.model, r]));
  const SV = by(EV.scores_valid), ST = by(EV.scores_test);
  const nm = (m) => LAB[m].split('（')[0];                      // 唸的時候用短名：決策樹（LightGBM）→ 決策樹
  const f2 = (v) => v.toFixed(2);
  const nOf = (split) => N.deck.folds.filter((f) => f.split === split).length;
  const nValid = nOf('valid'), nTest = nOf('test');
  const d2 = (a, b) => (Math.round(a * 100) - Math.round(b * 100)) / 100;   // 兩個數差多少：用畫面上顯示的兩位小數相減
  const and = (xs) => (xs.length === 2 ? xs.join('和') : xs.join('、'));
  const OUT = ['B0_weekday', 'M5_lstm', 'M6_moe'].filter((m) => !HY.members.includes(m));   // 做過但沒放進混合系統的模型
  const KIND = { B0_weekday: '照星期幾', B1_lookup_naive: '查表', B1_lookup: '查表', B1_lookup_norm: '查表', M1a_ols_main: '公式', M1b_ridge: '公式',
    M2_knn: '找相似日', M3_kmeans: '分型', M4_lgbm: '決策樹', M5_lstm: '神經網路', M6_moe: '專家分工' };
  const kindN = new Map();
  HY.members.forEach((m) => kindN.set(KIND[m], (kindN.get(KIND[m]) || 0) + 1));
  const kinds = [...kindN].map(([k, n]) => (n > 1 ? `${k} ${n} 種` : k)).join('、');   // 投票的是哪幾類：查表 3 種、公式 2 種、找相似日…
  // 決策樹同一個設定重跑幾次，模擬考最多差多少（models 頁比差距、fitcheck 頁畫面都用這個）
  const seedV = N.fitcheck ? N.fitcheck.M4_lgbm.seeds.map((s) => s.valid) : [];
  const rerun = seedV.length ? Math.max(...seedV) - Math.min(...seedV) : null;

  // ------------------------------------------------------------ 模型由簡到難（models）：每個模型一句白話＋模擬考平均誤差
  {
    const steps = [
      ['B0_weekday', '不管連假，平常那個星期幾多塞，就猜多塞'],
      ['B1_lookup_naive', '翻往年連假同一天的紀錄：第 1 天對第 1 天'],
      ['B1_lookup', '翻往年農曆同一天的紀錄：初一對初一'],
      [REF, '照農曆查表，再依今年平常的路況調高或調低'],   // ＝上一列再加今年路況的調整
      ['M1a_ols_main', '每項日曆資訊各算一個影響多大，再加起來'],   // 「比重」只留給投票用
      ['M1b_ridge', '每條路線、每個小時各算一條公式'],
      ['M2_knn', '在歷史上找日曆最像的幾天，取它們的平均'],
      ['M3_kmeans', '先把每天的塞車曲線分成幾型，再猜這天是哪一型'],
      ['M4_lgbm', '幾百棵小決策樹（一連串是非題）接力，每棵修正前面猜錯的地方'],
      ['M5_lstm', '一次讀一整天 24 個小時，會記得前後時段的神經網路'],
      ['M6_moe', '幾個小神經網路分工，由一個分派員決定聽誰的'],
      [FIN, `${kinds}，共 ${HY.members.length} 個一起投票`],   // 上面列了 11 列，要講清楚投票的是哪 8 個
    ];
    const ms = steps.map(([m]) => m);
    const cx = ms.slice(ms.indexOf(REF) + 1).filter((m) => m !== FIN);   // 比比較基準複雜的單一模型
    // 比比較基準少錯幾分：畫面上的兩位小數相減（c100＝以 0.01 分為單位的整數）。
    // 少錯的比「同一個模型重跑的最大差距」的 2 倍還多才算贏得多；0＜少錯≦2 倍只算差不多（tie）
    // 「贏得多」只表示差距比重跑的大，不代表每個連假都贏（第 24 頁的可能範圍跨過 0），所以不說「明顯」
    const c100 = (v) => Math.round(v * 100), rr = rerun == null ? null : c100(rerun), nSeed = seedV.length;
    const lead = (m) => c100(SV[REF].mae) - c100(SV[m].mae);
    const win = cx.filter((m) => lead(m) > (rr == null ? 0 : 2 * rr)), lose = cx.filter((m) => !win.includes(m));
    const tie = rr == null ? [] : cx.filter((m) => lead(m) > 0 && lead(m) <= 2 * rr);
    const rank = ms.slice().sort((a, b) => SV[a].mae - SV[b].mae), best = rank[0], second = rank[1];
    const gap = d2(SV[second].mae, SV[best].mae);   // 最準和第二準差幾分
    const n = steps.length, Y0 = 292, RH = 52, yEnd = Y0 + n * RH, XN = 190, XD = 620, XT = 1450, XV = 1790;
    let svg = '', html = '';
    svg += G.line(130, Y0 + 4, 130, yEnd - 12, { stroke: K.C.ink2, w: 3 }) + G.path([[118, yEnd - 26], [130, yEnd - 4], [142, yEnd - 26]], { stroke: K.C.ink2, w: 3 });
    html += tx('sm c', 130, Y0 - 36, '簡', 0.2, 'font-size:24px;color:var(--ink)') + tx('sm c', 130, yEnd + 2, '難', 0.2, 'font-size:24px;color:var(--ink)');
    html += tx('sm', XN, Y0 - 34, '模型', 0.2, 'font-size:22px') + tx('sm', XD, Y0 - 34, '怎麼猜', 0.2, 'font-size:22px') + tx('sm', XV, Y0 - 34, '模擬考平均誤差', 0.2, 'transform:translateX(-100%);font-size:22px');
    const hl = (m) => m === FIN || m === REF;   // 底色標出來的兩列
    steps.forEach(([m, desc], i) => {
      const y = Y0 + i * RH, cy = y + RH / 2, at = 0.3 + i * 0.07, tag = m === FIN ? '最終系統' : m === REF ? '比較基準' : '';
      if (tag) svg += G.rect(XN - 20, y + 3, XV - XN + 40, RH - 6, { fill: m === FIN ? K.C.ink : '#dde1dd' });
      else if (i && !hl(steps[i - 1][0])) svg += G.line(XN - 20, y, XV + 20, y, { stroke: K.C.band, w: 1.5 });
      const ink = m === FIN ? 'color:var(--paper)' : 'color:var(--ink)';
      const code = `<span style="margin-left:12px;font-size:20px;font-weight:400;color:${m === FIN ? K.C.band : K.C.ink2}">${TX.codes[m]}</span>`;   // 書面報告裡的代號
      html += tx('lab', XN, cy - 16, LAB[m] + code, at, `font-size:28px;${ink}`);
      html += tx('p', XD, cy - 19, desc, at, `font-size:26px;${ink}`);
      if (tag) html += tx('sm', XT, cy - 13, tag, at, `font-size:22px;${ink}`);
      html += tx('p', XV, cy - 19, `${f2(SV[m].mae)} 分`, at, `transform:translateX(-100%);font-size:26px;${ink}`);
    });
    html = G.svg(svg, 0.2) + html;
    html += tx('p', 120, 186, `大家考同一份模擬考；${LAB[REF]}不用調任何設定就很準，拿來當${E('比較基準')}`, 0.3, 'font-size:40px');
    const lessBy = (ws) => `（少 ${ws.map((m) => f2(lead(m) / 100)).join('、')} 分）`;
    const beat = rr == null ? (win.length === cx.length ? '都比它準' : win.length ? `只有${and(win.map(nm))}贏它` : '都沒贏它')
      : win.length === cx.length ? `都贏得多${lessBy(win)}` : win.length ? `只有${and(win.map(nm))}贏得多${lessBy(win)}` : tie.length ? '沒有一個贏得多' : '都沒贏它';
    // rerun＝同一個設定重跑 nSeed 次，模擬考最大減最小；第一次提到講完整，之後簡稱（沒有 fitcheck 時 rerun 是 null，tie 一定是空的）
    const rrFull = rr == null ? '' : `同一個模型重跑 ${nSeed} 次（模型裡有隨機成分，每次結果會差一點，${D.ref('fitcheck')}說）的最大差距（${f2(rerun)} 分）`, rrShort = `重跑 ${nSeed} 次的最大差距`;
    const tieTxt = tie.length ? `；${and(tie.map(nm))}只少 ${tie.map((m) => f2(lead(m) / 100)).join('、')} 分，跟${rrFull}差不多` : '';
    const close = rr != null && c100(gap) <= 2 * rr;   // 差距和同一個模型重跑的差距差不多
    D.page({
      id: 'models', title: lose.length ? '複雜的模型不一定比查表準' : '複雜的模型都比查表準', dur: 2.2, html,
      foot: '平均誤差＝平均猜錯幾分鐘；名字旁的小字是書面報告的代號。混合系統的模擬考分數：輪流把一個連假藏起來當考題，用其他連假決定投票的比重',
      notes: '模型從簡單排到複雜，右邊是模擬考平均猜錯幾分鐘，越小越準。'
        + `查表是翻往年同一天的紀錄；照農曆查就是初一對初一，再依今年路況調整，就是比較基準「${LAB[REF]}」，只猜錯 ${f2(SV[REF].mae)} 分鐘。`
        + `比它複雜的 ${cx.length} 個模型，${beat}${tieTxt}。`
        + `最後的混合系統讓 ${HY.members.length} 個模型一起投票，猜錯 ${f2(SV[FIN].mae)} 分鐘`
        + (best !== FIN ? `，比${nm(best)}多 ${f2(d2(SV[FIN].mae, SV[best].mae))} 分。`
          : rerun == null ? `，數字最小；不過和${nm(second)}只差 ${f2(gap)} 分，還要看正式考。`
            : close ? `，數字最小；不過和${nm(second)}只差 ${f2(gap)} 分，${tie.length ? `也跟${rrShort}` : `跟${rrFull}`}差不多，要看正式考。`
              : `，數字最小，比${nm(second)}少 ${f2(gap)} 分，超過${tie.length ? rrShort : rrFull}。`),
    });
  }

  // ------------------------------------------------------------ 會不會死背答案（fitcheck）：決策樹的棵數 × 練習題／模擬考的誤差（只用模擬考）
  if (N.fitcheck) {
    const FC = N.fitcheck, g4 = FC.M4_lgbm, tr = g4.trees, ts = tr.find((r) => r.selected), last = tr[tr.length - 1];
    const X0 = 220, X1 = 1110, Y0 = 300, Y1 = 830;
    const lx = (v) => Math.log10(v), px = (v) => G.lin(lx(tr[0].x), lx(last.x), X0, X1)(lx(v));
    const lo = Math.floor(Math.min(...tr.map((r) => r.train)) - 0.5), hi = Math.ceil(Math.max(...tr.map((r) => r.valid)) + 0.3);
    const py = G.lin(lo, hi, Y1, Y0), ticks = [];
    for (let v = lo; v <= hi + 1e-9; v += 1) ticks.push(v);
    const ax = G.yAxis({ x0: X0, x1: X1, ticks, py, at: 0.2, size: 22 });
    let svg = ax.svg + G.line(X0, Y1, X1, Y1, { w: 2 });
    let html = ax.html + tx('sm', X0 - 60, Y0 - 58, '平均誤差（分鐘）', 0.2, 'font-size:22px');
    const xt = [15, 30, 60, 150, 300, 600, 1800].filter((v) => v >= tr[0].x && v <= last.x);
    html += G.xTicks({ ticks: xt, px, y: Y1 + 12, at: 0.2, size: 22 });
    html += tx('sm c', (X0 + X1) / 2, Y1 + 50, `${nm('M4_lgbm')}用幾棵小樹（往右越多、越複雜）`, 0.2, 'font-size:22px');
    svg += G.line(px(ts.x), Y0 - 10, px(ts.x), Y1, { stroke: K.C.band, w: 2, dash: '6 6' });
    svg += G.path(tr.map((r) => [px(r.x), py(r.train)]), { stroke: K.C.ink2, w: 3, dash: '9 7' });
    svg += G.path(tr.map((r) => [px(r.x), py(r.valid)]), { stroke: K.C.ink, w: 4 });
    tr.forEach((r) => { svg += G.dot(px(r.x), py(r.valid), 6, { fill: K.C.ink }) + G.dot(px(r.x), py(r.train), 5, { fill: K.C.ink2 }); });
    svg += G.dot(px(ts.x), py(ts.valid), 16, { fill: 'none', stroke: K.C.red, w: 4 });
    html += tx('sm', px(ts.x) + 24, py(ts.valid) - 72, `選 ${ts.x} 棵<br>模擬考 ${E(f2(ts.valid))} 分`, 0.6, 'font-size:24px;color:var(--ink)');
    html += tx('sm', px(last.x) - 8, py(last.valid) - 46, `模擬考 ${f2(last.valid)}`, 0.6, 'transform:translateX(-100%);font-size:22px;color:var(--ink)');
    html += tx('sm', px(last.x) - 8, py(last.train) + 14, `練習題 ${f2(last.train)}`, 0.6, 'transform:translateX(-100%);font-size:22px');
    const lg = G.legend([{ kind: 'line', color: K.C.ink, w: 4, label: '模擬考的誤差（沒看過的連假）' }, { kind: 'dash', color: K.C.ink2, w: 3, label: '練習題的誤差（練習過的連假）' }], X0, 935, 0.8, 22);
    html = G.svg(svg, 0.3) + G.svg(lg.svg, 0.8) + html + lg.html;
    // 右欄：其他設定、同一個模型重跑的差距、少考一個連假再挑一次
    const atMin = (rows) => Math.abs(rows.find((r) => r.selected).valid - Math.min(...rows.map((r) => r.valid))) < 1e-9;
    const hf = HY.final, hRows = HY.s_grid.map((x, i) => ({ x, valid: hf.loho_curve[i], selected: Math.abs(x - hf.s) < 1e-9 }));
    const sp = Math.round(hf.s * 100);   // 找到的比重和「全部聽決策樹」照 (100−sp) 比 sp 混在一起
    const knobs = [['每棵樹多大', g4.leaves], ['找相似日找幾天', FC.M2_knn.rows], ['分時段公式多保守', FC.M1b_ridge.rows], [`混合系統要往「全部聽${nm(ANC)}」靠多少`, hRows]];
    const okK = knobs.filter(([, rows]) => atMin(rows)).map(([n]) => n), all = okK.length === knobs.length;
    const pc = FC.selection.pick_counts, top = Object.keys(pc).reduce((a, b) => (pc[b] > pc[a] ? b : a)), nSel = FC.selection.rows.length;
    const allSame = pc[top] === nSel, same = (em) => (allSame ? `${em(nSel)} 次都挑到` : `${nSel} 次有 ${em(pc[top])} 次挑到`) + nm(top);
    const kl = okK.length > 2 ? [okK.slice(0, 2).join('、')].concat(okK.slice(2)) : [okK.join('、')];   // 第一行兩項，之後一行一項
    html += G.side([
      `其他設定也${all ? '都' : ''}挑在模擬考誤差最低的地方：<br>${kl.join('、<br>')}`,
      `同一個模型重跑 ${g4.seeds.length} 次，<br>模擬考最多差 ${E(f2(rerun))} 分：<br>差這麼一點，不算真的比較好`,
      `輪流少考一個連假，<br>在單一模型裡重挑：<br>${same(E)}${allSame ? '，<br>表示它不是靠某一個連假運氣好' : ''}`,
    ], { x: 1250, y: 278, w: 610, gap: 218, at: 1.0, size: 30 });
    // 選的棵數以後都沒有更準：才能說「以後就不再進步」；多錯幾分用畫面上的兩個數相減
    const flat = tr.filter((r) => r.x > ts.x).every((r) => r.valid >= ts.valid - 1e-9), over = d2(last.valid, ts.valid);
    html += tx('p', 120, 186, flat
      ? `樹越多，練習題越準；模擬考 ${E(ts.x)} 棵以後就不再進步，到 ${last.x} 棵反而多錯 ${E(f2(over))} 分，這才是死背答案`
      : `樹越多，練習題越準；模擬考在 ${E(ts.x)} 棵最準，再多就是死背答案`, 0.3, 'font-size:36px');
    const hOk = atMin(hRows), hSel = hRows.find((r) => r.selected).valid, h0 = hf.loho_curve[0];   // 藏起來的連假：混之前、混完以後
    // 混完以後的比重裡，決策樹在每種情況各占多少（hybrid 頁圖上黑色那段，同樣四捨五入到整數 %）：講稿只講最小到最大
    const ia = HY.members.indexOf(ANC), ancP = hf.weights.map((w) => Math.round(w[ia] * 100)), aLo = Math.min(...ancP), aHi = Math.max(...ancP);
    D.page({
      id: 'fitcheck', title: all ? '設定都停在死背答案之前' : '樹的棵數停在死背答案之前', dur: 2.2, html,
      foot: `只用模擬考的 ${nValid} 個連假，沒碰正式考。練習題的誤差：模型練習過的那些連假（含前後 ${N.design.window_pad_days} 天），再讓它猜一次的平均誤差`,
      // 講稿上限 300 字：練習題的數字和「其他設定也都挑在最準的地方」畫面上都有（副標、右欄第一段），講稿不再唸
      notes: `以${nm('M4_lgbm')}為例，樹越多，練習題越準；`
        + (flat ? `模擬考卻在 ${ts.x} 棵以後就不再進步，到 ${last.x} 棵反而多錯 ${f2(over)} 分，這才是死背答案。`
          : `模擬考卻在 ${ts.x} 棵最準，再多就是死背答案。`)
        + `同一個模型重跑 ${g4.seeds.length} 次（每棵小樹會隨機挑一部分資訊來用，每次挑的不一樣），模擬考最多差 ${f2(rerun)} 分，差這麼一點不算數。`
        + `輪流拿掉一個連假、在單一模型裡重挑，${same(String)}${allSame ? '，不是靠某個連假運氣好' : ''}。`
        + `混合系統的比重太自由也會死背：學比重的連假只錯 ${f2(hf.train_curve[0])} 分，藏起來的卻錯 ${f2(h0)} 分；`
        + `所以把找到的比重和「全部聽${nm(ANC)}」照 ${100 - sp} 比 ${sp} 混在一起，藏起來的${hSel < h0 ? '降到' : '是'} ${f2(hSel)} 分${hOk ? '，這樣最準' : ''}；`
        + `混完以後，${nm(ANC)}的比重${aLo === aHi ? `都是 ${aLo}%` : `在 ${aLo}% 到 ${aHi}% 之間`}，${D.ref('hybrid')}會看到。`,
    });
  }

  // ------------------------------------------------------------ 專家分工（moe）：幾位專家最準
  {
    const MK = N.figures.moe_k, rows = MK.rows, sel = MK.selected_K, one = sel === 1;
    const M6 = N.params.M6_moe.best || {}, fromRef = M6.mode === 'resid', h0 = MK.same_cfg.H, h1 = M6.H;
    const X0 = 260, BASE = 820, HMAX = 460, BW = 140, GAP = 70;
    const vmax = 8, py = G.lin(0, vmax, BASE, BASE - HMAX);
    let svg = '', html = '';
    for (let v = 0; v <= vmax; v += 2) { svg += G.line(X0 - 20, py(v), X0 + rows.length * (BW + GAP), py(v), { stroke: K.C.band, w: 1.5 }); html += tx('sm', X0 - 32, py(v) - 15, String(v), 0.3, 'transform:translateX(-100%);font-size:22px'); }
    rows.forEach((r, i) => {
      const x = X0 + i * (BW + GAP);
      svg += G.rect(x, py(r.mae), BW, BASE - py(r.mae), { fill: r.K === sel ? K.C.ink : '#c9cdca' });
      html += tx('lab c', x + BW / 2, py(r.mae) - 44, f2(r.mae), 0.5, 'font-size:28px');
      html += tx('sm c', x + BW / 2, BASE + 12, `${r.K} 位專家`, 0.3, 'font-size:24px;color:var(--ink)');
    });
    svg += G.line(X0 - 20, BASE, X0 + rows.length * (BW + GAP), BASE, { w: 2.5 });
    html = G.svg(svg, 0.2) + html;
    html += tx('sm', X0 - 20, 290, '模擬考平均誤差（分鐘）', 0.3, 'font-size:24px');
    html += tx('p', 120, 186, `${nm('M6_moe')}這個模型，只改專家人數來比`, 0.3, 'font-size:40px');
    const side = ['原本的想法：幾個小神經網路分工，<br>由一個分派員決定聽誰的'];
    side.push(one ? `結果 ${E(sel)} 位專家最準：<br>分派員只能聽它的，沒有分工` : `結果 ${E(sel)} 位專家最準`);
    if (one) side.push(`所以它其實就是一個神經網路，<br>${fromRef ? '從查表的答案出發，再修正' : '直接猜要開多久'}`);
    html += G.side(side, { x: 1200, y: 290, w: 640, gap: 170, at: 0.6, size: 30 });
    const size = h1 === h0 ? '最後選定的版本也是這個大小' : h1 === 2 * h0 ? '最後選定的版本把神經網路再加大一倍' : `最後選定的版本，神經網路是這裡的 ${h1 / h0} 倍大`;
    // 最後選定的版本在模擬考的分數（模型頁那個數字）；和圖上同樣大小的 1 位專家不一樣，頁尾交代
    const finV = SV.M6_moe ? `，模擬考 ${f2(SV.M6_moe.mae)} 分（${D.ref('models')}的分數）` : '';
    D.page({
      id: 'moe', title: one ? `${sel} 位專家最準，等於沒分工` : `${sel} 位專家最準`, dur: 2.2, html,
      foot: `只改專家人數，其他設定都一樣；${size}${finV}`,
      notes: '專家分工原本的想法是：每一種塞車型態請一位專家，再由一個分派員決定這個時段聽誰的。'
        + `我們只改專家人數來比，模擬考的平均誤差是 ${rows.map((r) => `${r.K} 位 ${f2(r.mae)}`).join('、')} 分鐘，${sel} 位最準。`
        + (one ? `只有 ${sel} 位專家，分派員每次都只能聽它的，就沒有分工可看。所以它其實就是一個神經網路${fromRef ? '：從查表的答案出發，只猜要再加減幾分鐘' : ''}。` : ''),
    });
  }

  // ------------------------------------------------------------ 混合系統（hybrid）：多個模型一起投票（各情況的比重，100% 堆疊長條）＋模擬考／正式考成績
  {
    const W = HY.final.weights, mem = HY.members, anc = ANC, ia = mem.indexOf(anc);
    const LK = ['B1_lookup_naive', 'B1_lookup', 'B1_lookup_norm'].filter((m) => mem.includes(m));
    const G3 = ['M2_knn', 'M6_moe'].filter((m) => mem.includes(m));
    // 沒放進來的模型：用同樣的模擬考（輪流藏一個連假）比「加回來」的分數，加上要多算多久。
    // 秒數是模擬考 6 個連假的（＝hybrid_design.adopted 的 cost_sec、M6_cost_sec）；第 20 頁是正式考 14 個連假，不能直接比
    const V = HY.valid;
    const useSec = HY.used.reduce((a, m) => a + HY.member_cost[m].fit_sec + HY.member_cost[m].pred_sec, 0);
    const why = (m) => {   // [名稱, 畫面上的原因, 講稿裡的原因]
      const r = Object.values(HY.sensitivity).find((x) => x.members.includes(m)), d = r.mae - V.mae;
      const c = HY.excluded_cost_valid[m], t1 = Math.round(useSec), t2 = Math.round(useSec + c.fit_sec + c.pred_sec);
      if (Math.abs(d) < 0.0005) return [nm(m), '放進來比重是 0', '放進來比重也是 0'];
      if (d > 0) return [nm(m), `放進來反而多猜錯 ${f2(d)} 分`, `放進來反而多猜錯 ${f2(d)} 分`];
      return [nm(m), `只少猜錯 ${f2(-d)} 分；模擬考 ${V.n_holidays} 個連假要算的時間從 ${t1} 秒變 ${t2} 秒`,
        `只少猜錯 ${f2(-d)} 分，模擬考 ${V.n_holidays} 個連假要算的時間卻從 ${t1} 秒變 ${t2} 秒`];
    };
    const outs = OUT.map(why);
    const GRP = [[LAB[anc], [anc], K.C.ink, 'var(--paper)'],
      [`查表（${LK.length} 種）`, LK, K.C.ink2, 'var(--paper)'],
      ...(G3.length ? [[G3.map(nm).join('、'), G3, K.C.pencil, 'var(--ink)']] : [])];
    const rest = mem.filter((m) => !GRP.some(([, ms]) => ms.includes(m)));
    const share = (k) => {
      const v = GRP.map(([, ms]) => ms.reduce((a, m) => a + (mem.includes(m) ? W[k][mem.indexOf(m)] : 0), 0));
      return v.concat([Math.max(0, 1 - v.reduce((a, b) => a + b, 0))]);
    };
    const cols = GRP.map((g) => g[2]).concat([K.C.band]), inks = GRP.map((g) => g[3]).concat(['var(--ink)']);
    // 其餘的模型照模型頁「混合系統」那列的分類說法：同一類有好幾個寫「公式 2 種」，只有一個寫它的名稱
    const restK = new Map();
    rest.forEach((m) => restK.set(KIND[m], (restK.get(KIND[m]) || []).concat(m)));
    const names = GRP.map((g) => g[0]).concat([[...restK].map(([k, ms]) => (ms.length > 1 ? `${k} ${ms.length} 種` : nm(ms[0]))).join('、')]);
    const nRow = HY.final.regime_share_valid, tot = nRow.reduce((a, b) => a + b, 0);
    const X0 = 520, X1 = 1150, Y0 = 330, BH = 92, GAP = 70, px = G.lin(0, 1, X0, X1);
    let svg = '', html = '';
    [0, 0.25, 0.5, 0.75, 1].forEach((v) => {
      svg += G.line(px(v), Y0 - 18, px(v), Y0 + 3 * (BH + GAP) - GAP + 18, { stroke: K.C.band, w: 1.5 });
      html += tx('sm c', px(v), Y0 + 3 * (BH + GAP) - GAP + 26, `${Math.round(v * 100)}%`, 0.3, 'font-size:22px');
    });
    HY.regimes.forEach((lab, k) => {
      const y = Y0 + k * (BH + GAP), v = share(k), at = 0.3 + k * 0.1;
      let x = X0;
      v.forEach((w, j) => {
        if (w <= 0) return;
        svg += G.rect(x, y, Math.max(0, px(w) - X0 - 2), BH, { fill: cols[j] });
        if (w >= 0.08) html += tx('sm c', x + (px(w) - X0) / 2, y + BH / 2 - 16, `${Math.round(w * 100)}%`, 0.5 + k * 0.1, `font-size:24px;color:${inks[j]}`);
        x += px(w) - X0;
      });
      const c = HY.cuts, rng = k === 0 ? `不到不塞時的 ${c[0]} 倍久` : k === c.length ? `不塞時的 ${c[k - 1]} 倍久以上` : `不塞時的 ${c[k - 1]}～${c[k]} 倍久`;
      html += tx('lab', X0 - 24, y + 2, lab.split('（')[0], at, 'transform:translateX(-100%);font-size:30px');
      html += tx('sm', X0 - 24, y + 42, `查表猜：${rng}`, at, 'transform:translateX(-100%);font-size:22px');
      html += tx('sm', X0 - 24, y + 70, `模擬考裡 ${Math.round(nRow[k] / tot * 100)}% 的時段`, at, 'transform:translateX(-100%);font-size:22px');
    });
    const lg = G.legend(names.map((n, j) => ({ kind: 'rect', color: cols[j], label: n })), 140, 836, 0.8, 22);
    html = G.svg(svg, 0.3) + G.svg(lg.svg, 0.8) + html + lg.html;
    html += tx('sm', 140, 874, '每一列：那種情況下，各模型在投票裡佔多少（加起來 100%）；最後的分鐘數＝各模型猜的分鐘數照這個比例平均', 0.8, 'font-size:22px');
    if (outs.length) html += tx('sm', 140, 910, `沒放進來：${outs.map(([n, w]) => `${n}（${w}）`).join('、')}`, 0.8, 'font-size:22px;color:var(--ink)');
    const tv = (EV.hybrid_vs_anchor || {}).test, hasT = !!(ST[FIN] && tv);
    const side = [`模擬考（輪流藏一個連假當考題）<br>平均猜錯幾分鐘：<br>${LAB[FIN]} ${E(f2(V.mae))}、${nm(anc)} ${f2(V.anchor_mae)}<br>${V.n_holidays} 個連假贏 ${V.wins} 個`];
    if (hasT) side.push(`正式考（混合系統只考這一次）<br>${LAB[FIN]} ${E(f2(ST[FIN].mae))}、${nm(anc)} ${f2(ST[anc].mae)}<br>${tv.n_hol} 個連假贏 ${tv.wins} 個、輸 ${tv.losses} 個`
      + (ST[FIN].mae >= ST[anc].mae ? `<br>平均沒有贏${nm(anc)}` : ''));
    side.push('看過各模型的正式考成績才加進來；<br>比重只用模擬考決定，<br>但挑模擬考最好的做法，模擬考分數偏樂觀');
    html += G.side(side, { x: 1270, y: 278, w: 600, gap: 210, at: 0.9, size: 30 });   // 最後一行要和下面的圖例留空
    const a2 = W[W.length - 1][ia], o0 = 1 - W[0][ia], pc = (v) => `${Math.round(v * 100)}%`;
    const sp = Math.round(HY.final.s * 100);   // 最後的比重＝找到的最佳比重占 (100−sp)%＋「全部聽決策樹」占 sp%
    html += tx('p', 120, 186, `先用查表猜這個時段會不會塞；不塞時其他模型也有份，會塞時${a2 >= 0.85 ? '幾乎只聽' : '主要聽'}${nm(anc)}`, 0.3, 'font-size:40px');
    D.page({
      id: 'hybrid', title: a2 >= 0.85 ? `${mem.length} 個模型投票，塞車聽${nm(anc)}` : `最後讓 ${mem.length} 個模型一起投票`, dur: 2.4, html,
      foot: `比重：每種情況找一組讓模擬考誤差最小的比重；最後的比重＝找到的最佳比重占 ${100 - sp}%＋「全部聽${nm(anc)}」占 ${sp}%，混在一起，免得被少數連假帶偏`,
      // 模擬考的分數在畫面右上，models 頁也唸過，這裡不再唸
      notes: `${mem.length} 個模型一起投票，先用查表猜這個時段會不會塞：`
        + `不塞時其他模型合起來占 ${pc(o0)}，會塞時${nm(anc)}占 ${pc(a2)}。`
        + `比重只看模擬考：每種情況先找最準的比重，再和「全部聽${nm(anc)}」照 ${100 - sp} 比 ${sp} 混在一起，免得被少數連假帶偏。`
        + (outs.length ? `沒放進來的：${outs.map(([n, , w]) => `${n}${w}`).join('；')}。` : '')
        + (hasT ? `混合系統的正式考只考這一次：${f2(ST[FIN].mae)} 對${nm(anc)} ${f2(ST[anc].mae)}，`
          + (ST[FIN].mae < ST[anc].mae ? `${tv.n_hol} 個連假贏 ${tv.wins} 個。` : `平均沒有贏${nm(anc)}。`) : '')
        + '老實說，它是看過各模型正式考成績才加進來的；做法試了很多種，再挑模擬考最好的那種，就像模擬考考很多次只記最高分，分數會比實力好看。',
    });
  }

  // ------------------------------------------------------------ 算多久、準不準（cost）：一列一個模型，秒數的刻度每格 ×10
  {
    const cs = N.figures.cost.slice().sort((a, b) => a.seconds - b.seconds), C = by(cs);
    const RH = cs.length > 12 ? 42 : 46, X0 = 600, X1 = 1300, Y0 = 320, XM = 1560;
    const px = (sec) => G.lin(-1, 3, X0, X1)(Math.log10(sec));
    const secLab = (s) => (s < 10 ? s.toFixed(1) : String(Math.round(s)));   // 點旁邊的秒數；講稿提到秒數也用這個寫法
    let svg = '', html = '';
    cs.forEach((c, i) => { if (c.model === FIN) svg += G.rect(120, Y0 + i * RH - RH / 2 + 3, XM - 100, RH - 6, { fill: K.C.redSoft, fo: 0.7 }); });
    [0.1, 1, 10, 100, 1000].forEach((v) => {
      svg += G.line(px(v), Y0 - RH / 2, px(v), Y0 + cs.length * RH - RH / 2, { stroke: K.C.band, w: 1.5 });
      html += tx('sm c', px(v), Y0 + cs.length * RH - 14, String(v), 0.3, 'font-size:22px');
    });
    cs.forEach((c, i) => {
      const y = Y0 + i * RH, bold = c.model === FIN ? ';font-weight:700' : '';
      svg += G.line(X0, y, px(c.seconds), y, { stroke: K.C.pencil, w: 1.5, dash: '2 5' }) + G.dot(px(c.seconds), y, 9, { fill: K.C.ink });
      html += tx('sm', X0 - 16, y - 15, LAB[c.model], 0.3, `transform:translateX(-100%);font-size:24px;color:var(--ink)${bold}`);
      html += tx('sm', px(c.seconds) + 16, y - 15, secLab(c.seconds), 0.5, 'font-size:22px');
      html += tx('sm', XM, y - 15, f2(ST[c.model].mae), 0.5, `transform:translateX(-100%);font-size:24px;color:var(--ink)${bold}`);
    });
    html += tx('sm c', (X0 + X1) / 2, Y0 + cs.length * RH + 16, `練習加預測，總共花幾秒（正式考 ${nTest} 個連假合計；刻度每格 ×10）`, 0.3, 'font-size:22px');
    html += tx('sm', XM, Y0 - 50, '正式考平均誤差（分鐘）', 0.3, 'transform:translateX(-100%);font-size:22px');
    html = G.svg(svg, 0.2) + html;
    // 乾跑資料的 figures.cost 沒有混合系統：那時就拿它往回拉的決策樹來比
    const ref = C[REF] || cs[0], fin = C[FIN] || C[ANC], slow = cs[cs.length - 1];
    const slowBest = ST[slow.model].mae <= Math.min(...cs.map((c) => ST[c.model].mae));
    const sec = (s) => (s < 1 ? s.toFixed(1) : String(Math.round(s)));
    html += tx('p', 120, 186, `${LAB[REF]} ${E(sec(ref.seconds))} 秒、${nm(fin.model)} ${E(sec(fin.seconds))} 秒`
      + (slow.model !== fin.model ? `、${nm(slow.model)} ${E(sec(slow.seconds))} 秒（約 ${Math.round(slow.seconds / 60)} 分鐘）` : ''), 0.3, 'font-size:38px');
    const gpu = (N.params.M4_lgbm.gpu || {}).gpu_over_cpu;
    if (gpu) html += tx('p', 1620, Y0 - 18, `${nm('M4_lgbm')}用顯示卡算，<br>反而比一般處理器<br>慢 ${E(gpu.toFixed(1))} 倍，<br>所以用一般處理器`, 1.0, 'font-size:28px');
    // 差幾分：右邊顯示的兩位小數相減
    const d = Math.abs(d2(ST[fin.model].mae, ST[slow.model].mae)), slowWins = ST[slow.model].mae < ST[fin.model].mae;
    // 講稿：右邊的正式考平均誤差，最準的是哪個、算幾秒（secLab：和圖上點旁的秒數同一個寫法）；算最久的在這幾個模型裡排第幾
    const byMae = cs.slice().sort((a, b) => ST[a.model].mae - ST[b.model].mae), bestC = byMae[0], slowRank = byMae.indexOf(slow) + 1;
    const say = (m) => LAB[m].replace(/（[^）]*）$/, '').replace(/^查表：(.+)$/, '$1查表');   // 唸的名稱：查表：照農曆 → 照農曆查表
    const cnum = (k) => (k <= 10 ? '一二三四五六七八九十'[k - 1] : k < 20 ? `十${'一二三四五六七八九'[k - 11] || ''}` : String(k));   // 第二、第十三
    // 前三名平均在這頁第一次出現，右邊又是正式考分數：先講清楚「前三名」是模擬考的前幾名
    const EM = EV.ens_members || [], ensDef = C.ENS && EM.length ? `${LAB.ENS}＝模擬考最準的 ${EM.length} 個單一模型直接平均；` : '';
    D.page({
      id: 'cost', title: slowBest ? `${nm(slow.model)}最準，但最慢` : '算最久的不一定最準', dur: 2.2, html,
      foot: `${ensDef}秒數：同一台電腦上實際量到的時間，正式考 ${nTest} 個連假合計；${D.ref('hybrid')}的秒數是模擬考 ${nValid} 個連假，兩者不能直接比`,
      notes: `這頁比較每個模型要算多久，是正式考 ${nTest} 個連假加起來的秒數；${D.ref('hybrid')}是模擬考 ${nValid} 個連假，不能直接比。`
        + `${LAB[REF]}${ref.seconds < 1 ? '不到 1 秒' : `要 ${sec(ref.seconds)} 秒`}；`
        + `${nm(fin.model)}大約 ${sec(fin.seconds)} 秒${fin.model === FIN ? `，是 ${HY.members.length} 個模型各自算的時間加起來` : ''}`
        + (slow.model !== fin.model ? `；${nm(slow.model)}要 ${Math.round(slow.seconds)} 秒，大約 ${Math.round(slow.seconds / 60)} 分鐘，是${nm(fin.model)}的 ${Math.round(slow.seconds / fin.seconds)} 倍。`
          + `右邊是正式考的平均誤差，${D.ref('results')}細講：`
          + (slowBest ? `最準的就是算最久的${nm(slow.model)}，比${nm(fin.model)}少 ${f2(d)} 分，但要等很久`
            : `最準的${say(bestC.model)}${bestC.seconds < fin.seconds ? '只要' : '要'} ${secLab(bestC.seconds)} 秒；算最久的${nm(slow.model)}排第${cnum(slowRank)}，`
              + (slowWins ? `比${nm(fin.model)}少 ${f2(d)} 分，但要等很久` : `反而比${nm(fin.model)}多 ${f2(d)} 分，算得久不一定比較準`)) : '')
        + '。'
        + (gpu ? `另外，${nm('M4_lgbm')}用顯示卡算，反而比一般處理器慢 ${gpu.toFixed(1)} 倍，所以用一般處理器。` : ''),
    });
  }
})();
