/* 第四段的前半：正式考的結果（各模型平均誤差、準不準、逐連假和比較基準比、2026 春節預測與實際、決策樹最看重哪些資訊）。
 * 聽眾沒學過統計：測試期說「正式考」、驗證期說「模擬考」、MAE 說「平均誤差（平均猜錯幾分鐘）」、信賴區間說「可能範圍」。
 * 依正式考結果分歧的寫法都留著：混合系統是不是最準、可能範圍有沒有跨過 0、尖峰猜得偏高還是偏低。 */
(function () {
  const tx = D.tx, N = window.N, E = G.em, DD = N.deck, TX = DD.texts, EV = N.eval;
  const LAB = TX.labels, REF = EV.ref, FIN = TX.final_model;
  const LK = 'B1_lookup';   // 照農曆查表：和比較基準一樣初一對初一，只是少了「依今年路況調整」
  const TEST = N.target.folds.test, nTest = TEST.length, yrs = TEST.map((h) => +h.slice(0, 4));
  const FY = N.target.folds.forecast[0].slice(0, 4);   // 要預測的春節是哪一年
  const ORG = '資料：交通部高速公路局 TDCS M06A', TESTS = `${Math.min(...yrs)}～${Math.max(...yrs)} 年的 ${nTest} 個連假`;
  const SRC = `${ORG}；正式考：${TESTS}`;
  const by = (arr) => Object.fromEntries(arr.map((r) => [r.model, r]));
  const SV = by(EV.scores_valid), ST = by(EV.scores_test), PT = by(EV.paired_test), DT = by(EV.decision_test);
  const pct = (v, nd = 1) => (v * 100).toFixed(nd);
  const f2 = (v) => v.toFixed(2);
  const bestT = Object.keys(ST).reduce((a, b) => (ST[b].mae < ST[a].mae ? b : a));
  /** 標題、講稿用的短名：去掉括號裡的英文名，「查表：照農曆」寫成「照農曆查表」 */
  const short = (m) => LAB[m].replace(/（[^）]*）$/, '').replace(/^查表：(.+)$/, '$1查表');
  /** 「A、B 和 C」 */
  const list = (ms) => ms.map(short).join('、').replace(/、([^、]+)$/, '和$1');
  /** 標題要短（≥100px 的字，太長會壓到右上角的指示牌）：從候選裡挑第一個放得下的 */
  const fit = (cands) => cands.find((s) => G.tw(s, 104) <= 1400) || cands[cands.length - 1];
  /** 可能範圍（信賴區間）的信心水準：N.design.ci_level（例如 0.95）。N 還沒有這個欄位時只寫「可能範圍」，不寫死 95 */
  const CIL = N.design.ci_level, CIN = CIL ? `${Math.round(CIL * 100)}% 可能範圍` : '可能範圍';
  const ref = D.ref;   // 指到別頁：排好頁序後換成「下一頁」或「第 N 頁」（deck.js）

  // ------------------------------------------------------------ 正式考：各模型平均誤差
  {
    const ms = Object.keys(ST).sort((a, b) => ST[a].mae - ST[b].mae);
    const X0 = 520, X1 = 1420, Y0 = 300, RH = ms.length > 12 ? 46 : 50, BH = 30;
    const vmax = Math.ceil(Math.max(...ms.map((m) => Math.max(ST[m].mae, SV[m].mae)))), px = G.lin(0, vmax, X0, X1);
    let svg = '', html = '';
    for (let v = 0; v <= vmax; v += 2) {
      svg += G.line(px(v), Y0 - 16, px(v), Y0 + ms.length * RH - 10, { stroke: K.C.band, w: 1.5 });
      html += tx('sm c', px(v), Y0 + ms.length * RH - 4, String(v), 0.3, 'font-size:22px');
    }
    ms.forEach((m, i) => {
      const y = Y0 + i * RH, dark = m === FIN || m === bestT;   // 黑條（混合系統）、紅條（正式考最準）
      svg += G.rect(X0, y, px(ST[m].mae) - X0, BH, { fill: m === FIN ? K.C.ink : m === bestT ? K.C.red : '#c9cdca' });
      svg += G.line(px(SV[m].mae), y - 6, px(SV[m].mae), y + BH + 6, { stroke: K.C.ink, w: 3.5 });
      html += tx('sm', X0 - 16, y + 1, LAB[m], 0.3, `transform:translateX(-100%);font-size:24px;color:var(--ink)${dark ? ';font-weight:700' : ''}`);
      // 正式考的數字寫在長條裡、靠右對齊長條尾端（深色條白字、灰條墨色字）；模擬考短線旁不放數字，免得被讀成模擬考分數
      html += tx(dark ? 'sm wht' : 'sm', px(ST[m].mae) - 10, y + 1, f2(ST[m].mae), 0.5, `transform:translateX(-100%);font-size:24px${dark ? '' : ';color:var(--ink)'}`);
    });
    svg += G.line(X0, Y0 - 16, X0, Y0 + ms.length * RH - 10, { w: 2.5 });
    const lg = G.legend([{ kind: 'rect', color: K.C.ink, label: LAB[FIN] },
      ...(bestT !== FIN ? [{ kind: 'rect', color: K.C.red, label: '正式考最準' }] : []),
      { kind: 'rect', color: '#c9cdca', label: '其他模型' }, { kind: 'vtick', color: K.C.ink, w: 3.5, label: '模擬考平均誤差' }], 160, 933, 0.8, 22);
    html = G.svg(svg, 0.2) + G.svg(lg.svg, 0.8) + html + lg.html;
    html += tx('sm', X0, Y0 - 50, '長條：正式考平均誤差（平均猜錯幾分鐘），越短越準', 0.3, 'font-size:24px;color:var(--ink)');
    html += tx('sm', X1 + 30, Y0 + ms.length * RH - 4, '分鐘', 0.3, 'font-size:22px');
    const won = bestT === FIN, rank = ms.indexOf(FIN) + 1;
    html += tx('p', 120, 186, `${LAB[FIN]}平均猜錯 ${E(f2(ST[FIN].mae))} 分鐘，` + (won ? '是所有模型裡最少的' : `排第 ${rank}；最準的是「${LAB[bestT]}」，${E(f2(ST[bestT].mae))} 分鐘`), 0.3, 'font-size:40px');
    const nBet = ms.filter((m) => SV[m] && ST[m].mae < SV[m].mae).length, nAll = ms.filter((m) => SV[m]).length, easier = nBet === nAll;
    const EM = EV.ens_members || [];   // 前三名平均＝模擬考最準的幾個單一模型直接平均
    html += G.side([`${LAB[FIN]}投票的比重<br>只看模擬考決定；<br>它的正式考只考這一次`,
      easier ? '每個模型的正式考<br>都比模擬考準：<br>可能是這幾個連假比較好猜，<br>也可能是往年資料變多了'
        : nBet ? `${nAll} 個模型裡，<br>${nBet} 個的正式考<br>比模擬考準` : `${nAll} 個模型裡，<br>沒有一個的正式考<br>比模擬考準`,
      ...(ST.ENS && EM.length ? [`${LAB.ENS}：模擬考最準的<br>${EM.length} 個單一模型直接平均`] : [])], { x: 1500, y: 300, w: 380, gap: 240, at: 1.0, size: 28 });
    // 照農曆查表贏比較基準：差在「依今年路況調整」這一步（模擬考有幫助、正式考反而變差）
    const adj = ST[LK] && ST[REF] && SV[LK] && SV[REF] && ST[LK].mae < ST[REF].mae;
    const adjHigh = adj && ST[REF].bias > Math.max(0, ST[LK].bias);   // 調整把預測調高，正式考反而偏高
    const msV = Object.keys(SV).sort((a, b) => SV[a].mae - SV[b].mae), rankV = msV.indexOf(bestT) + 1;
    D.page({
      id: 'results', title: won ? `${LAB[FIN]}在正式考最準` : fit([`正式考最準的是${short(bestT)}`, `正式考最準：${short(bestT)}`, `${LAB[FIN]}在正式考沒拿第一`]),
      foot: SRC, dur: 2.2, html,
      // 講稿不超過 300 字：比混合系統準的模型名單畫面上看得到，講稿不再念一遍
      notes: `正式考 ${nTest} 個連假的成績，長條越短越準，長條裡的數字就是正式考；黑色短線是模擬考。`
        + `${LAB[FIN]}平均猜錯 ${f2(ST[FIN].mae)} 分鐘，${won ? '是最少的' : `排第 ${rank}`}。`
        + (adj ? `${short(LK)}和比較基準一樣是初一對初一，只差在沒有依今年路況調整；這個調整在模擬考${SV[REF].mae < SV[LK].mae ? '有幫助' : '就沒有幫助'}，`
          + `正式考${adjHigh ? '反而讓預測偏高' : '反而變差'}，平均誤差從 ${f2(ST[LK].mae)} 變 ${f2(ST[REF].mae)} 分。` : '')
        // 誠信：混合系統本身也是看過單一模型正式考才加進來的，不能說「看了正式考才換就像看答案」而不交代這件事
        + (won ? '' : `那為什麼不改用${short(bestT)}？它在模擬考是 ${f2(SV[bestT].mae)} 分，${msV.length} 個裡排第 ${rankV}，事前挑不到；`
          + `因為它正式考最準就換，正式考就變成又一次模擬考，成績不算數了。`
          + `${LAB[FIN]}雖然也是看過正式考才加進來（${ref('hybrid')}），但比重只看模擬考決定、正式考只考這一次。`)
        + (easier ? '每個模型的正式考都比模擬考準，可能是這幾個連假比較好猜，也可能是往年資料變多了。' : ''),
    });
  }

  // ------------------------------------------------------------ 準不準：誤差占車程幾 %
  {
    const x = ST[FIN], d = DT[FIN], dr = DT[REF], k = Math.round(x.within10 * 100);
    const [h0, h1] = N.design.day_hours, DAY = `早上 ${h0} 點到晚上 ${h1 - 12} 點`;   // 挑出發時間、白天的誤差都只看這段
    const GX = 1395, GY = 290, S = 44, GP = 5;
    let svg = '';
    for (let i = 0; i < 100; i++) {
      const r = Math.floor(i / 10), c = i % 10;
      svg += G.rect(GX + c * (S + GP), GY + r * (S + GP), S, S, { fill: i < k ? '#b9bfbc' : K.C.red, rx: 4 });
    }
    const wl = G.legend([{ kind: 'rect', color: '#b9bfbc', label: '誤差不到車程的 10%' }, { kind: 'rect', color: K.C.red, label: '超過 10%' }], GX, GY + 10 * (S + GP) + 8, 0.9, 22);
    let html = G.svg(svg, 0.6) + G.svg(wl.svg, 0.9) + wl.html;
    html += tx('sm', GX, GY - 72, `每 100 次預測，<br>有 ${k} 次誤差不到車程的 10%`, 0.6, 'font-size:24px;color:var(--ink)');
    const peak = Math.abs(d.peak_bias).toFixed(1), peakW = d.peak_bias < 0 ? '猜低' : '猜高';
    const hard = x.mape_cong > x.mape;
    // 有塞車的日子，當天最塞值猜低：比較基準自己也猜低的那幾分（這個數會跟著它的「依今年路況調整」變，不能當成事前無從得知的大小）；多出來的是決策樹把尖峰往下修過頭。
    // 兩部分都取一位小數；多出來的＝顯示的總數（peak）減顯示的比較基準（unk），念出來的兩個數加起來才等於總數
    const unk = dr ? (-dr.peak_bias).toFixed(1) : '', extra = dr ? ((Math.round(+peak * 10) - Math.round(+unk * 10)) / 10).toFixed(1) : '';
    const split = dr && d.peak_bias < dr.peak_bias && dr.peak_bias < 0 && +extra > 0;
    const lines = [
      `平均每次預測，誤差約是那趟車程的 ${E(pct(x.mape))}%（平均猜錯 ${E(f2(x.mae))} 分）；<br>一半的預測誤差不到 ${x.median_ae.toFixed(1)} 分——少數很塞的時段猜錯很多，把平均拉高`,
      `白天（${DAY}）平均猜錯 ${E(x.mae_day.toFixed(1))} 分，約車程的 ${pct(x.mape_day)}%；<br>全天的 ${f2(x.mae)} 分算進了好猜的半夜，所以比較低`,
      `真的會塞的時段${hard ? '比較不準' : ''}：誤差占車程 ${E(pct(x.mape_cong))}%；<br>有塞車的日子，當天最塞值平均${peakW} ${E(peak)} 分`,
      `照預測挑白天的出發時間，只比事後才知道的最快時間多 ${E(d.regret.toFixed(1))} 分；<br>挑一個不快不慢的時間，要多 ${d.regret_random.toFixed(1)} 分`,
    ];
    html += G.side(lines, { x: 120, y: 280, w: 1215, gap: 150, at: 0.3, size: 34 });
    D.page({
      id: 'accuracy', title: `平均每次猜錯約車程的 ${Math.round(x.mape * 100)}%`, dur: 2.2, html,
      foot: `${SRC}；共 ${x.n.toLocaleString('en-US')} 次預測（每條路線、每天、每個出發時刻各一次）`,
      notes: `${LAB[FIN]}在正式考，平均每次預測的誤差約是那趟車程的 ${pct(x.mape)}%，平均猜錯 ${f2(x.mae)} 分鐘；`
        + `全天來看，一半的預測誤差不到 ${x.median_ae.toFixed(1)} 分，是少數很塞的時段把平均拉高。右邊方格：100 次有 ${k} 次誤差不到車程的 10%。`
        + `只看白天，平均猜錯 ${x.mae_day.toFixed(1)} 分；全天比較低，是因為半夜好猜。`
        + `${hard ? '比較不準的是真的會塞的時候' : '真的會塞的時候'}：有塞車的日子，預測的當天最塞值平均比實際${d.peak_bias < 0 ? '低' : '高'} ${peak} 分。`
        + (split ? `約 ${unk} 分連比較基準也猜不到；約 ${extra} 分是決策樹把尖峰修太低，${ref('importance')}說。`
          : '')
        + `拿來挑出發時間還夠用：照預測挑白天的出發時間，只比事後才知道的最快時間多 ${d.regret.toFixed(1)} 分${dr ? `（比較基準是 ${dr.regret.toFixed(1)} 分）` : ''}；`
        + `挑一個不快不慢的時間，要多 ${d.regret_random.toFixed(1)} 分。`,
    });
  }

  // ------------------------------------------------------------ 一個連假一個連假和比較基準比
  {
    const lim = [-1.2, 1.4];
    const all = Object.keys(PT).filter((m) => m !== REF);
    const inR = all.filter((m) => PT[m].ci_lo >= lim[0] && PT[m].ci_hi <= lim[1]).sort((a, b) => PT[a].mean_diff - PT[b].mean_diff);
    const out = all.filter((m) => !inR.includes(m));
    // 圖下要放四行說明：列數多的時候列高縮小，免得壓到底部的路面
    const X0 = 560, X1 = 1180, Y0 = 300, RH = Math.min(54, Math.floor(450 / Math.max(1, inR.length))), px = G.lin(lim[0], lim[1], X0, X1);
    let svg = '', html = '';
    inR.forEach((m, i) => { if (m === FIN) svg += G.rect(X0 - 440, Y0 + i * RH - RH / 2 + 3, X1 - X0 + 440, RH - 6, { fill: K.C.redSoft, fo: 0.7 }); });
    const TY = Y0 + inR.length * RH - 18;
    for (let v = -1; v <= 1.01; v += 0.5) {
      svg += G.line(px(v), Y0 - RH / 2, px(v), Y0 + inR.length * RH - RH / 2, { stroke: Math.abs(v) < 1e-9 ? K.C.ink : K.C.band, w: Math.abs(v) < 1e-9 ? 2.5 : 1.5 });
      html += tx('sm c', px(v), TY, (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toFixed(1), 0.3, 'font-size:22px');
    }
    html += tx('sm', px(lim[0]) - 16, TY, '← 比基準準', 0.3, 'transform:translateX(-100%);font-size:22px;color:var(--ink)');
    html += tx('sm', X1 + 16, TY, '比基準差 →', 0.3, 'font-size:22px;color:var(--ink)');
    inR.forEach((m, i) => {
      const y = Y0 + i * RH, p = PT[m], better = p.ci_hi < 0, worse = p.ci_lo > 0;
      svg += G.line(px(p.ci_lo), y, px(p.ci_hi), y, { stroke: better ? K.C.ink : K.C.pencil, w: 4, cap: 'round' });
      svg += better ? G.dot(px(p.mean_diff), y, 10, { fill: K.C.ink }) : worse ? G.dot(px(p.mean_diff), y, 10, { fill: K.C.pencil }) : G.dot(px(p.mean_diff), y, 9, { fill: K.C.paper, stroke: K.C.ink2, w: 3 });
      html += tx('sm', X0 - 16, y - 15, LAB[m], 0.3, `transform:translateX(-100%);font-size:24px;color:var(--ink)${m === FIN ? ';font-weight:700' : ''}`);
      html += tx('sm', X1 + 16, y - 15, `${p.wins} 勝 ${p.losses} 敗`, 0.5, 'font-size:22px');
    });
    html += tx('sm', X1 + 16, Y0 - RH / 2 - 36, '一個連假算一場', 0.5, 'font-size:22px;color:var(--ink)');
    const f = PT[FIN], nH = f.n_hol, LY = Y0 + inR.length * RH + 24, md = Math.abs(f.mean_diff).toFixed(2);
    const lg = G.legend([{ kind: 'dot', color: K.C.ink, label: '橫線整段在 0 左邊：比基準準' }, { kind: 'ring', color: K.C.ink2, label: '橫線跨過 0：分不出高下' }, { kind: 'dot', color: K.C.pencil, label: '橫線整段在 0 右邊：比基準差' }], 140, LY, 0.8, 22);
    html = G.svg(svg, 0.3) + G.svg(lg.svg, 0.8) + html + lg.html;
    // 這頁每個連假算一票；第 22 頁是全部時段一起平均，時段多的連假份量重，兩個平均誤差相減和這裡的平均差不一樣。
    // 春節的時段比其他連假都多、混合系統每次春節都輸比較基準、而且那頁的差距真的比較不利於混合系統，才說是春節的關係
    const a2 = f2(ST[FIN].mae), b2 = f2(ST[REF].mae), d2 = Math.abs(+b2 - +a2).toFixed(2);
    const hol = (m) => Object.fromEntries(EV.by_holiday_test.filter((r) => r.model === m).map((r) => [r.hol_ref, r]));
    const HF = hol(FIN), HR = hol(REF), hs = Object.keys(HF).filter((h) => HR[h]);
    const cny = hs.filter((h) => h.includes('春節')), rest = hs.filter((h) => !cny.includes(h));
    const byCny = cny.length > 0 && Math.min(...cny.map((h) => HF[h].n)) > Math.max(...rest.map((h) => HF[h].n))
      && cny.every((h) => HF[h].mae > HR[h].mae) && ST[FIN].mae - ST[REF].mae > f.mean_diff;
    const why = byCny ? `春節時段最多、份量最重，而${LAB[FIN]}${{ 1: '那次春節', 2: '兩次春節都' }[cny.length] || `${cny.length} 次春節都`}輸比較基準`
      : '時段多的連假份量比較重';
    html += tx('sm', 140, LY + 38, `點：每個連假算一票，${nH} 個連假平均起來，和比較基準「${LAB[REF]}」差幾分`, 0.9, 'font-size:22px');
    html += tx('sm', 140, LY + 68, `${ref('results')}是全部時段一起平均（${a2} 對 ${b2}，差 ${d2}）：${why}；這頁每個連假一樣重，所以是 ${md}`, 0.9, 'font-size:22px');
    html += tx('sm', 140, LY + 98, `橫線：${CIN}，真正的平均差距大概在這個範圍裡`, 0.9, 'font-size:22px');
    if (out.length) html += tx('sm', 140, LY + 128, `${out.map((m) => LAB[m]).join('、')}：範圍超出這張圖，沒畫出來`, 0.9, 'font-size:22px');
    const better = all.filter((m) => PT[m].ci_hi < 0);
    // 範圍右端只比 0 多一點點（顯示到小數兩位是 0.00）：還算跨過 0，講稿交代一句
    const near = all.filter((m) => PT[m].ci_hi >= 0 && PT[m].ci_lo < 0 && PT[m].ci_hi.toFixed(2) === '0.00');
    const mdW = f.mean_diff < 0 ? '少猜錯' : '多猜錯';
    const V = f.ci_hi < 0 ? 'win' : f.ci_lo > 0 ? 'lose' : 'tie';
    const verdict = { win: `${CIN}整段在 0 左邊：<br>可以說比基準準`, lose: `${CIN}整段在 0 右邊：<br>可以說比基準差`, tie: `${CIN}跨過 0：<br>分不出高下，可能只是運氣` }[V];
    html += G.side([`${LAB[FIN]}：${E(f.wins)} 勝 ${E(f.losses)} 敗<br>平均每個連假${mdW} ${E(md)} 分<br>${verdict}`,
      better.length ? `橫線整段在 0 左邊的只有：<br>${better.map((m) => LAB[m]).join('、')}` : '沒有一個模型的橫線<br>整段在 0 左邊'], { x: 1330, y: 290, w: 540, gap: 270, at: 0.9, size: 32 });
    D.page({
      id: 'paired', title: { win: `${LAB[FIN]}贏過比較基準`, lose: `${LAB[FIN]}輸給比較基準`, tie: `${LAB[FIN]}和基準分不出高下` }[V], foot: SRC, dur: 2.2, html,
      notes: `這頁把 ${nH} 個連假一個一個拿來，和比較基準「${LAB[REF]}」比，每個連假算一票。${LAB[FIN]} ${f.wins} 勝 ${f.losses} 敗，平均每個連假${mdW} ${md} 分。`
        + `這和${ref('results')}的差距 ${d2} 不一樣：那頁是全部時段一起平均，${why}；這頁每個連假一樣重。`
        + `可是連假只有 ${nH} 個，差距也可能只是運氣，所以畫了橫線，叫「${CIN}」${CIL ? `（${Math.round(CIL * 100)}% 是有多大把握）` : ''}：真正的平均差距，大概在這個範圍裡。`
        + { win: `${LAB[FIN]}的橫線整段在 0 的左邊，可以說它比基準準。`, lose: `${LAB[FIN]}的橫線整段在 0 的右邊，可以說它比基準差。`,
          tie: `${LAB[FIN]}的橫線跨過 0，表示分不出誰比較好。` }[V]
        + (better.length ? `整段在 0 左邊的，只有${list(better)}。` : '沒有一個模型的橫線整段在 0 的左邊。')
        + (near.length ? `${list(near)}的範圍右端剛好碰到 0，差一點點，所以還算分不出來。` : ''),
    });
  }

  // ------------------------------------------------------------ 2026 春節：預測與實際
  {
    const pa = DD.pred_actual, F = N.figures.pred_actual, PM = pa.model || FIN, yr = pa.holiday.slice(0, 4);
    const X0 = 190, X1 = 1780;
    const CH = [['N1_TPE_TXG', '國 1 南下（五股→台中）', 290, 540], ['N1_TXG_TPE', '國 1 北上（台中→五股）', 640, 880]];
    let svg = '', html = '';
    const hours = pa.series.N1_TPE_TXG.t, n = hours.length, px = G.lin(0, n - 1, X0, X1);
    const idx = (d) => hours.findIndex((s) => s.slice(0, 10) === d);
    const hs = idx(pa.hol_start), he = hours.length - 1 - [...hours].reverse().findIndex((s) => s.slice(0, 10) === pa.hol_end);
    const r0 = (v) => Math.round(v);
    CH.forEach(([code, lab, ya, yb]) => {
      const s = pa.series[code], vals = s.actual.concat(s.model, s.ref).filter((v) => v != null);
      const vmax = Math.ceil(Math.max(...vals) / 50) * 50, py = G.lin(50, vmax, yb, ya);
      svg += G.rect(px(hs), ya, px(he + 1) - px(hs), yb - ya, { fill: '#e2e5e1' });
      const ticks = [];
      for (let v = 50; v <= vmax; v += 50) ticks.push(v);
      const ax = G.yAxis({ x0: X0, x1: X1, ticks, py, at: 0.3, size: 22 });
      svg += ax.svg + G.line(X0, yb, X1, yb, { w: 2 });
      svg += G.series(s.ref, px, py, { stroke: K.C.ink2, w: 2, dash: '7 6' }) + G.series(s.model, px, py, { stroke: K.C.red, w: 2.5 }) + G.series(s.actual, px, py, { stroke: K.C.ink, w: 3 });
      html += ax.html + tx('sm', X0 - 14, ya - 42, '分鐘', 0.3, 'transform:translateX(-100%);font-size:20px');
      html += tx('lab', X0 + 10, ya - 44, `${lab}：最塞時實際要開 ${E(r0(F[code].actual_max))} 分鐘，${LAB[PM]}猜 ${r0(F[code].pred_at_actual_max)}、${LAB[REF]}猜 ${r0(F[code].lookup_at_actual_max)}`, 0.4, 'font-size:28px;font-weight:400');
    });
    hours.forEach((h, i) => { if (h.endsWith('T00') || h.endsWith(' 00')) { svg += G.line(px(i), 880, px(i), 890, { w: 2 }); html += tx('sm c', px(i) + (px(24) - px(0)) / 2, 892, `${+h.slice(5, 7)}/${+h.slice(8, 10)}`, 0.3, 'font-size:20px'); } });
    const lg = G.legend([{ kind: 'line', color: K.C.ink, w: 3, label: '實際' }, { kind: 'line', color: K.C.red, w: 2.5, label: `${LAB[PM]}（預測）` },
      { kind: 'dash', color: K.C.ink2, label: `${LAB[REF]}（預測）` }, { kind: 'band', color: '#e2e5e1', fo: 1, label: '連假期間' }], X0, 928, 0.8, 22);
    html = G.svg(svg, 0.3) + G.svg(lg.svg, 0.8) + html + lg.html;
    html += tx('sm', X0 + lg.width, 928, '線上每一點：那個時刻出發，要開幾分鐘', 0.8, 'font-size:22px');
    const low = CH.every(([c]) => F[c].pred_at_actual_max < F[c].actual_max), high = CH.every(([c]) => F[c].pred_at_actual_max > F[c].actual_max);
    // 比較基準在最塞時反而比較接近：差在決策樹把尖峰往下修太多（下一頁）
    const refCloser = CH.every(([c]) => Math.abs(F[c].lookup_at_actual_max - F[c].actual_max) < Math.abs(F[c].pred_at_actual_max - F[c].actual_max));
    D.page({
      id: 'pred-actual', title: low || high ? `${yr} 春節：尖峰猜得${low ? '偏低' : '偏高'}` : fit([`${yr} 春節：尖峰猜得有高有低`, `${yr} 春節：尖峰有高有低`]), foot: SRC, dur: 2.2, html,
      notes: `這是正式考裡最近的一次春節，${yr} 年。上面南下、下面北上；橫軸是出發的日期和時刻，縱軸是那時出發要開幾分鐘。`
        + `黑線是實際，紅線是${LAB[PM]}假裝提前 ${N.design.gap_days} 天猜的，灰底是連假期間。哪幾天、幾點會塞大致都抓到了，`
        + (low ? '但最塞的時候猜得偏低：' : high ? '但最塞的時候猜得偏高：' : '最塞的時候有高有低：')
        + CH.map(([c, lab]) => `${lab.replace(/^國 1 |（.*）$/g, '')}實際最塞 ${r0(F[c].actual_max)} 分鐘，那時${low ? '只' : ''}猜 ${r0(F[c].pred_at_actual_max)}`).join('；') + '。'
        + (low && refCloser ? `虛線是比較基準，同樣只用事前的資料，它在最塞時猜 ${CH.map(([c]) => r0(F[c].lookup_at_actual_max)).join('、')}，反而比較接近；`
          + `差在${LAB[PM]}的主幹決策樹把尖峰往下修太多，${ref('importance')}說。` : ''),
    });
  }

  // ------------------------------------------------------------ 決策樹最看重哪些資訊（混合系統的主幹）
  {
    const IMP = N.figures.importance_top, imp = IMP.slice(0, 10);
    // 頁內對照表：資訊的白話名稱。沒列到的用原名，去掉「（週期編碼 sin）」這類寫法
    const NAME = {
      base_lift: '查表比平常多塞多少', base: '查表猜的時間', y_ref: '平常這個時段要開多久', corridor: '哪一條路線',
      hol_day_frac: '連假進行到幾成', rel_start_c: '離連假第一天幾天', rel_end_c: '離連假最後一天幾天', fest_day_c: '初一是連假第幾天',
      fest_off_c: '離初一幾天', hol_len_c: '連假放幾天', wd_sin: '星期幾（其中一項）', hour: '幾點出發', qingming: '是不是清明連假',
    };
    const nm = (f) => NAME[f.feature] || f.label.replace(/（[^）]*(?:sin|cos|週期編碼)[^）]*）/g, '');
    // 分組和報告（pipeline/w1_report.py）一樣：查表的答案、不算日曆的、在連假哪個位置（報告叫「連假位置」）
    const LOOK = ['base_lift', 'base'];
    const NONCAL = ['base', 'base_lift', 'y_ref', 'corridor', 'hour', 'h_sin', 'h_cos', 'h_sin2', 'h_cos2', 'pos_key', 'is_south', 'length_km'];
    const POS = ['hol_day_frac', 'rel_start_c', 'fest_day_c', 'hol_len_c', 'rel_end_c', 'fest_off_c', 'is_last', 'is_first', 'in_hol', 'is_pre', 'is_post', 'cny_core', 'in_win'];
    const WD = ['wd_sin', 'wd_cos', 'is_mon', 'is_fri', 'is_sat', 'is_sun'];   // 和星期幾有關的資訊（圖上的「星期幾」只是其中一項）
    const sum = (ok) => Math.round(IMP.filter((f) => ok(f.feature)).reduce((a, f) => a + f.share, 0) * 100);
    const look = sum((k) => LOOK.includes(k)), cal = sum((k) => !NONCAL.includes(k)), pos = sum((k) => POS.includes(k)), wd = sum((k) => WD.includes(k));
    // 日曆資訊（不在 NONCAL 裡的）有幾項、單項最多占多少（和長條上的 % 一樣取一位小數）
    const calF = IMP.filter((f) => !NONCAL.includes(f.feature)), nCal = calF.length, calMax = (Math.max(...calF.map((f) => f.share)) * 100).toFixed(1);
    const nPos = IMP.filter((f) => POS.includes(f.feature)).length, nWd = IMP.filter((f) => WD.includes(f.feature)).length;
    const posEx = IMP.filter((f) => POS.includes(f.feature)).sort((a, b) => b.share - a.share).slice(0, 2).map(nm).join('、');   // 舉例：這類裡用得最多的兩項
    const top2 = [...IMP].sort((a, b) => b.share - a.share).slice(0, 2).map((f) => f.feature);
    const resid = ((N.params.M4_lgbm || {}).final_cfg || {}).variant === 'resid';   // 決策樹學的是「查表要修正多少」
    // 修正的那個查表固定是 B1_lookup_norm（pipeline/m4_lgbm.py 的 resid）：比較基準也是它，才說「就是比較基準」（pred-actual 頁的虛線）
    const baseIsRef = resid && REF === 'B1_lookup_norm';
    const sh = (N.figures.m4_shrink || {}).test, down = !!sh && sh.slope < 0 && sh.corr_top10_pct < 0;
    const over = down && sh.corr_top10_pct < Math.min(sh.need_top10_pct, 0);
    const need = sh ? (-sh.need_top10_pct).toFixed(1) : '', corr = sh ? (-sh.corr_top10_pct).toFixed(1) : '';
    const X0 = 470, X1 = 1000, Y0 = 290, RH = 58, BH = 34, px = G.lin(0, 0.14, X0, X1);
    let svg = '', html = '';
    imp.forEach((f, i) => {
      const y = Y0 + i * RH;
      svg += G.rect(X0, y, px(f.share) - X0, BH, { fill: K.C.ink2 });
      html += tx('sm', X0 - 14, y + 2, nm(f), 0.3, 'transform:translateX(-100%);font-size:24px;color:var(--ink)');
      html += tx('sm', px(f.share) + 12, y + 2, `${(f.share * 100).toFixed(1)}%`, 0.5, 'font-size:24px;color:var(--ink)');
    });
    svg += G.line(X0, Y0 - 14, X0, Y0 + imp.length * RH - 10, { w: 2.5 });
    html = G.svg(svg, 0.2) + html;
    // 重要度是分裂增益（gain）：靠這項資訊的分裂一共減少多少誤差，占全部的比例
    html += tx('sm', X0, Y0 + imp.length * RH + 4, `前 10 名（共 ${IMP.length} 項資訊）；% 是決策樹減少的誤差裡，這項資訊占多少`, 0.6, 'font-size:22px');
    html += tx('sm', X0, Y0 + imp.length * RH + 34, `和星期幾有關的有 ${nWd} 項，加起來約 ${wd}%`, 0.6, 'font-size:22px');
    const lookTop = top2.every((k) => LOOK.includes(k));   // 前兩名都是查表的答案
    const items = [`${resid ? `決策樹在修正查表${baseIsRef ? '（比較基準）' : ''}：<br>` : ''}${lookTop ? '前兩名都是查表的答案，' : '查表的答案'}合計 ${E(look)}%`,
      `日曆資訊 ${nCal} 項加起來 ${E(cal)}%，單項最多 ${calMax}%；<br>其中「在連假哪個位置」這類<br>（${posEx}…）<br>${nPos} 項占 ${E(pos)}%`];
    if (down) items.push(over ? `查表說特別塞的時段，<br>決策樹往下修太多：<br>正式考該修約 ${need}%，它修了 ${E(corr)}%`
      : `查表說特別塞的時段，<br>決策樹會把查表的尖峰往下修一點<br>（正式考裡一般往下修 ${corr}%）`);
    // 說明欄：跟 G.side 一樣一段一段往下排、段與段之間一條細線，但段的高度照行數算（三段長短不一，間距才會一致）
    // 第三段（該修／修了）是用正式考算的：上面加一行紅字標籤（和 fc-lastday 的事後檢查同一個樣子），文字往下移 LABH
    const POST = 2, LABH = 40;
    let sy = 290, sideSvg = '';
    items.forEach((s, i) => {
      if (i) sideSvg += G.line(1130, sy - 26, 1830, sy - 26, { stroke: K.C.band, w: 1.5 });
      if (i === POST) {
        html += tx('lab', 1130, sy, '事後檢查（正式考之後才做，不拿來換模型）', 0.6 + i * 0.15, 'font-size:26px;color:var(--red);white-space:normal;width:700px');
        sy += LABH;
      }
      html += tx('p', 1130, sy, s, 0.6 + i * 0.15, 'width:700px;font-size:30px');
      sy += s.split('<br>').length * 30 * 1.45 + 52;
    });
    html += G.svg(sideSvg, 0.6);
    // 頁尾：長條和合計是預測 FY 那一次訓練的決策樹（資料到 last_day）；只有右邊「該修／修了」的 % 是正式考算的
    const [ly, lm, ld] = N.design.last_day.split('-').map(Number), tPct = down ? (over ? [need, corr] : [corr]) : [];
    const foot = `${ORG}；長條：預測 ${FY} 用的決策樹（用到 ${ly}/${lm}/${ld} 的資料）`
      + (tPct.length ? `；右邊的 ${tPct.map((v) => `${v}%`).join('、')}：正式考 ${TESTS}` : '');
    D.page({
      id: 'importance', title: lookTop ? '決策樹最看重查表的答案' : '決策樹最看重哪些資訊', foot, dur: 2.2, html,
      notes: `${LAB[FIN]}的主幹是決策樹：真的會塞的時候，幾乎只聽決策樹的。所以來看決策樹最看重哪些資訊。`
        + (resid ? `決策樹做的事是修正查表：先拿查表的答案${baseIsRef ? `（就是比較基準，${ref('pred-actual')}的虛線）` : ''}，再決定調高還是調低，所以` : '')
        + (lookTop ? `最有用的前兩名都是查表的答案，合計 ${look}%；` : `查表的答案合計 ${look}%；`)
        + `日曆資訊有 ${nCal} 項，加起來 ${cal}%，單項最多 ${calMax}%，其中在連假哪個位置這類，像${posEx}，${nPos} 項占 ${pos}%。`
        + `圖上的星期幾只是其中一項，和星期幾有關的 ${nWd} 項加起來約 ${wd}%。`
        + (down ? `查表說特別塞的時段，它會把尖峰往下修${over ? `，但修過頭了：正式考之後的事後檢查，大約該修 ${need}%，它修了 ${corr}%，這是最塞時猜得偏低的一大原因；模型不會因此重調` : '一點'}。` : ''),
    });
  }
})();
