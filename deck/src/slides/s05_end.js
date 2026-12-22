/* 結論段：用這份預測要注意的事（限制）與結論 */
(function () {
  const tx = D.tx, N = window.N, E = G.em, DD = N.deck, TX = DD.texts, EV = N.eval, FC = N.forecast;
  const LAB = TX.labels, FIN = TX.final_model, REF = EV.ref, md = D.md;
  const by = (arr) => Object.fromEntries(arr.map((r) => [r.model, r]));
  const PT = by(EV.paired_test), DT = by(EV.decision_test), ST = by(EV.scores_test), SV = by(EV.scores_valid);
  const nameOf = (code) => N.target.corridors.find((c) => c.code === code).name.replace(/^國(\d) /, '國 $1 ');
  /** 講稿要唸的路線名：同一條國道同方向只有一條路線就說短稱（國 5 北上）；有好幾條（國 1 南下有到台中、到高雄）就說起訖點（國 1 五股到台中） */
  const rd = (code) => {
    const road = nameOf(code).replace(/ [^ ]*$/, ''), north = code.endsWith('_TPE');
    const n = N.target.corridors.filter((c) => c.code.endsWith('_TPE') === north && nameOf(c.code).startsWith(`${road} `)).length;
    return n > 1 ? D.say(nameOf(code)) : `${road} ${north ? '北上' : '南下'}`;
  };
  const reco = (code, date) => FC.reco.find((r) => r.corridor === code && r.date === date);
  const C27 = N.calendar.cny_2027, [H0, H1] = N.design.day_hours;
  /** 幾點，講給外行人聽：8 → 早上 8 點、20 → 晚上 8 點 */
  const part = (h) => (h < 5 ? '凌晨' : h < 12 ? '早上' : h === 12 ? '中午' : h < 18 ? '下午' : '晚上');
  const h12 = (h) => (h > 12 ? h - 12 : h);
  const clock = (h) => `${part(h)} ${h12(h)} 點`;
  /** 連續的整點 → [[起, 迄], …]（含頭含尾） */
  const runs = (hs) => hs.reduce((o, h) => { const l = o[o.length - 1]; if (l && h === l[1] + 1) l[1] = h; else o.push([h, h]); return o; }, []);
  /** 一段連續的整點怎麼說：從 0 時開始＝「…以前」，到 23 時為止＝「…以後」 */
  const span = ([s, e]) => (s === 0 ? `${clock(e)}以前` : e === 23 ? `${clock(s)}以後` : s === e ? clock(s)
    : part(s) === part(e) ? `${part(s)} ${h12(s)}～${h12(e)} 點` : `${clock(s)}～${clock(e)}`);
  /** 估計一段文字排成幾行（<br> 分開算）。字寬照手寫字型量過：中文、全形字 1 個字寬，數字 0.62、空白 0.3、
   *  小數點和斜線 0.3、其他英文 0.7；紅色重點數字（G.em）放大 1.32 倍 */
  const cw = (c) => (c.charCodeAt(0) >= 0x2000 ? 1 : /[0-9]/.test(c) ? 0.62 : /[ .,:;/]/.test(c) ? 0.3 : 0.7);
  const nLines = (html, w, fs) => html.split(/<br\s*\/?>/).reduce((n, row) => {
    let u = 0;
    row.split(/(<span class="em">[^<]*<\/span>)/).forEach((seg) => {
      const k = seg.startsWith('<span class="em">') ? 1.32 : 1;
      for (const c of seg.replace(/<[^>]*>/g, '')) u += cw(c) * k;
    });
    return n + Math.max(1, Math.ceil((u * fs) / (w * 0.97)));
  }, 0);
  /** 數字和單位不拆到兩行 */
  const NW = (s) => `<span style="white-space:nowrap">${s}</span>`;
  const EU = (v, u = '分') => NW(`${E(v)} ${u}`);
  const ymd = (d) => d.split('-').map(Number).join('/');

  // ------------------------------------------------------------ 要注意的事：一列一件事，左邊小圖示＋粗體重點，右邊說明
  {
    // 最塞時猜太低：比較基準自己也猜低的部分（這個數會跟著它的「依今年路況調整」變，不能當成事前無從得知的大小），加上決策樹把尖峰往下修過頭的部分（第 26 頁）。
    // 這是「實際有塞車的日子」算的（不是預測會塞的時段），所以標籤寫「真的塞起來的時候」。
    // 都取一位小數，以 0.1 分為單位的整數來算：決策樹那部分＝顯示的總數減顯示的比較基準，加起來一定等於總數
    const t1 = (v) => Math.round(v * 10), f1 = (k) => (k / 10).toFixed(1);
    const pbF = t1(-DT[FIN].peak_bias), pbR = t1(-DT[REF].peak_bias), pbX = pbF - pbR;
    if (!(pbR > 0 && pbX > 0)) console.error('limits：最塞值猜低的拆法不成立（比較基準沒有猜低，或混合系統沒有比它猜得更低）');
    // 連假前最後一個上班日：和日曆排法一樣的 2024 年那天比，2027 預測低最多的兩條路線（依 d 由小到大）
    const d0 = new Date(C27.start + 'T00:00:00Z');
    d0.setUTCDate(d0.getUTCDate() - 1);
    const lastWork = d0.toISOString().slice(0, 10);
    const pre = [...FC.vs_2024_pre].sort((a, b) => a.d - b.d).slice(0, 2);
    if (pre.some((r) => r.date !== lastWork)) console.error('limits：2027 預測比 2024 低最多的，不是連假前最後一個上班日');
    const p1 = pre.find((r) => r.corridor.startsWith('N1_')) || pre[0];   // 畫面舉國 1 當例子
    const at27 = (r) => Math.round(N.hourly2027[r.corridor][r.date].tt[r.peak_2024]);   // 2027 預測：2024 最塞的同一個時刻
    const south = N.target.corridors.map((c) => c.code).filter((c) => !c.endsWith('_TPE'));
    // 建議的出發時段：南下每條都預測比較順，而且排法一樣的 2024 年那天實際也沒塞（這列自己說這天預測可能偏低，不能只看 2027 的預測）
    const jam24 = (c, h) => { const x = N.hourly2027[c][lastWork]; return x.tt2024[h] != null && x.tt2024[h] >= N.design.congest_ratio * x.ff; };
    const calmPre = runs([...Array(24).keys()].filter((h) => south.every((c) => reco(c, lastWork).calm_hours.includes(h) && !jam24(c, h))));
    const preWhen = calmPre.map(span).join('或');
    // 收假最後一天：2027 預測比往年同一天低最多的那天；同樣初幾收假的往年，實際最塞多少
    const top = FC.vs_2024.top, same = top.history.filter((h) => h.day_label === top.day_label);
    if (top.date !== C27.end) console.error('limits：2027 預測比往年低最多的那天，不是收假最後一天');
    const rT = reco(top.corridor, top.date), early = runs(rT.near_hours.filter((h) => rT.calm_hours.includes(h)));
    const sameYrs = same.map((h) => h.date.slice(0, 4)).join('、'), sameTT = same.map((h) => Math.round(h.peak_tt));
    // 連假太少：一個連假算一場，和比較基準比；95% 可能範圍跨過 0＝分不出高下
    const d = PT[FIN], nHol = d.n_hol, cross = d.ci_lo <= 0 && d.ci_hi >= 0, better = d.mean_diff < 0;
    const [yy, mm, dd] = N.design.last_day.split('-').map(Number);
    const items = [
      ['真的塞起來的時候', `常猜太低：正式考有塞車的日子，當天最塞值平均少猜 ${EU(f1(pbF))}；約 ${EU(f1(pbR))}${NW('連比較基準也猜不到')}，`
        + `約 ${EU(f1(pbX))}是決策樹把尖峰修過頭${NW(`（${D.ref('importance')}）`)}。<br>預測會塞的時段，自己多抓時間`],
      ['連假前最後一個上班日', `${md(lastWork)}（${p1.weekday}）下午南下，可能比預測塞很多：日曆排法一樣的 ${ymd(p1.date_2024)}，${nameOf(p1.corridor)} ${NW(`${p1.peak_2024} 時出發`)}要 `
        + `${EU(Math.round(p1.peak_tt_2024))}，2027 只預測 ${at27(p1)} 分。這天南下請${preWhen}出發`],
      ['收假最後一天', `${md(top.date)}（${top.day_label}）${nameOf(top.corridor)}：模型猜 ${EU(Math.round(top.worst_tt))}，但同樣${top.day_label}收假的 ${sameYrs} 年要 `
        + `${NW(`${sameTT.map(E).join('、')} 分`)}。保險起見請照往年抓時間，或${early.map(span).join('或')}出門（約 ${Math.round(rT.best_tt)} 分）`],
      ['交通管制、五楊高架', '高乘載、匝道封閉如果和往年不同，預測會偏；在匝道口排隊等的時間也沒算進去。<br>國 1 只算平面路段，走五楊高架的時間可能不同'],
      ['連假太少', `正式考只有 ${nHol} 個連假：${LAB[FIN]}贏比較基準 ${d.wins} 個、輸 ${d.losses} 個。<br>95% 可能範圍`
        + (cross ? '跨過 0，分不出高下' : `整段在 0 的${better ? '左' : '右'}邊，`
          + (better ? '看起來不只是運氣；不過連假這麼少，還不能說得太肯定' : `${LAB[FIN]}比較不準`)) + NW(`（${D.ref('paired')}）`)],
      ['資料的時間', `資料只到 ${yy}/${mm}/${dd}；高公局的資料要過一陣子才會公開，之後的連假還拿不到`],
    ];
    // 每列的高度照說明有幾行決定（說明 28px、行高 1.45）；列和列之間留 GAP，中間畫一條分隔線
    const LX = 236, BX = 600, BW = 1200, FS = 28, LH = FS * 1.45, GAP = 34, AT = 0.3, IX = 160;
    const Y = [];
    items.reduce((y, [, body]) => { Y.push(y); return y + nLines(body, BW, FS) * LH + GAP; }, 222);
    let svg = '', html = '';
    items.forEach(([lead, body], i) => {
      const y = Y[i], at = AT + i * 0.15;
      if (i) svg += G.line(120, y - GAP / 2, 1800, y - GAP / 2, { stroke: K.C.band, w: 1.5 });
      html += tx('lab', LX, y, lead, at, 'font-size:30px');
      html += tx('p', BX, y + 1, body, at, `width:${BW}px;font-size:${FS}px`);
    });
    html = G.svg(svg, AT) + html;
    // 每列的小圖示（y＝該列文字頂端；圖示中心大約在 y＋18）
    const icons = [
      (y, rv) => K.cone(IX, y + 46, 58, { reveal: rv, seed: 901 }),
      (y, rv) => K.calendar(IX - 33, y - 10, 66, { reveal: rv, seed: 920, mark: [0, 2] }),
      (y, rv) => K.calendar(IX - 33, y - 10, 66, { reveal: rv, seed: 930, mark: [1, 3] }),
      (y, rv) => K.noEntry(IX, y + 18, 26, { reveal: rv, seed: 905 }),
      (y, rv) => {   // 正式考的連假，一個點一個
        const c = Math.ceil(nHol / 2), n = Math.round(rv * nHol);
        for (let j = 0; j < n; j++) V.dot(IX - (c - 1) * 6 + (j % c) * 12, y + 8 + Math.floor(j / c) * 22, 4, K.C.ink, { seed: 910 + j });
      },
      (y, rv) => K.clock(IX, y + 18, 26, { reveal: rv, seed: 940 }),
    ];
    D.page({
      id: 'limits', title: '這幾種時候，要自己多抓時間', foot: '', dur: 2.0, html,
      notes: '這幾種時候，要自己多抓時間。'
        + `第一，真的塞起來的時候常猜太低：有塞車的日子，最塞值平均少猜 ${f1(pbF)} 分，約 ${f1(pbR)} 分連比較基準也猜不到，約 ${f1(pbX)} 分是決策樹把尖峰修過頭，預測會塞時多抓時間。`
        + `第二，${md(lastWork)} 連假前最後一個上班日，排法一樣的 2024 年那天，${rd(p1.corridor)} ${p1.peak_2024} 時要 ${Math.round(p1.peak_tt_2024)} 分，`
        + `2027 只預測 ${at27(p1)} 分；南下請${preWhen}出發。`
        + `第三，${md(top.date)} 收假那天，${rd(top.corridor)}模型只猜 ${Math.round(top.worst_tt)} 分，同樣${top.day_label}收假的往年卻要 ${sameTT.join('、')} 分，保險起見請照往年抓時間。`
        + `另外，管制改了、走五楊高架會不準；連假太少，${cross ? '和比較基準分不出高下' : '還不能說得太肯定'}；資料只到 ${yy} 年 ${mm} 月。`,
      draw(t) { icons.forEach((f, i) => f(Y[i], K.at(t, AT + i * 0.15, 0.45))); },
    });
  }

  // ------------------------------------------------------------ 結論：左邊幾點，右邊情報板寫 2027 的答案（呼應封面）
  {
    const worst = (code) => FC.reco.filter((x) => x.corridor === code).reduce((a, b) => (b.worst_tt > a.worst_tt ? b : a));
    const S = worst('N1_TPE_TXG'), Nn = worst('N1_TXG_TPE'), fy = S.date.slice(0, 4);
    // 北上第二塞的那天和最塞那天差不多就一起講（和 fc-heat「本來就差不多」同一個檢查：倍數差不到 near_pct）
    const rt = (r) => r.worst_tt / r.ff, n2 = FC.reco.filter((x) => x.corridor === 'N1_TXG_TPE').sort((a, b) => rt(b) - rt(a))[1];
    const nNear = !!n2 && rt(n2) >= (1 - N.design.near_pct) * rt(Nn);
    const RP = EV.selection.single_rule_pick, rpName = LAB[RP].replace(/（.*?）/, '');   // 決策樹
    const f = ST[FIN].mae, lg = ST[RP].mae, rf = ST[REF].mae;
    // 輸贏看可能範圍（和第 24 頁、要注意的事同一個標準）：整段在 0 左邊才算贏，整段在 0 右邊才算輸，跨過 0 就分不出高下
    const HA = EV.hybrid_vs_anchor, dL = HA && HA.anchor === RP ? HA.test : null, dR = PT[FIN];
    const vs = (d, diff) => (d ? (d.ci_hi < 0 ? 1 : d.ci_lo > 0 ? -1 : 0) : -Math.sign(diff));
    const vL = vs(dL, f - lg), vR = vs(dR, f - rf);
    const ph = (v, who) => (v > 0 ? `贏過${who}` : v < 0 ? `輸給${who}` : `和${who}分不出高下`);
    const ranked = Object.keys(ST).sort((a, b) => ST[a].mae - ST[b].mae), best = ranked[0];
    const ahead = ranked.slice(0, ranked.indexOf(FIN));   // 正式考平均誤差比混合系統低的（看了正式考才知道）
    // 逐連假和混合系統比（N.vs_hyb）：區間整段 < 0＝確實比混合系統準（better）、跨過 0＝分不出高下（unclear）、整段 > 0＝混合系統確實比較準（worse）
    const vh = (split) => Object.fromEntries(((N.vs_hyb || {})[split] || []).map((r) => [r.model, r]));
    const VT = vh('test'), VV = vh('valid');
    const sure = Object.values(VT).filter((r) => r.verdict === 'better' && r.model !== ahead[0]).sort((a, b) => a.mean_diff - b.mean_diff).map((r) => r.model);
    const slight = Object.values(VT).filter((r) => r.verdict === 'unclear' && r.mean_diff < 0 && r.model !== ahead[0]).sort((a, b) => a.mean_diff - b.mean_diff).map((r) => r.model);
    const validWin = ahead.filter((m) => VV[m] && VV[m].verdict === 'worse');   // 正式考比混合系統低，模擬考卻是混合系統確實比較準
    const short = (m) => LAB[m].replace(/（.*?）/, '').replace('：', '');   // 講稿唸的名稱：查表照農曆、神經網路…
    const dt = DT[FIN], useful = dt.regret < 0.2 * dt.regret_random;
    // 查表照連假第幾天 → 照農曆，少猜錯多少（兩個顯示值相減）；和複雜的模型比，正式考、模擬考各看一次。
    // 要寫清楚是哪兩種查表比：上一點剛列混合系統和比較基準，只寫「少猜錯 1 分」會被聽成比我們的系統少
    const c2 = (v) => Math.round(v * 100), s2 = (v) => (c2(v) / 100).toFixed(2), how = (m) => LAB[m].replace(/^查表：/, '');
    const naive = ST.B1_lookup_naive.mae, lunar = ST.B1_lookup.mae, gain = ((c2(naive) - c2(lunar)) / 100).toFixed(2);
    const lunarT = lunar < f, lunarV = SV.B1_lookup.mae < SV[FIN].mae;
    const lunarTxt = `查表從「${how('B1_lookup_naive')}」改成「${how('B1_lookup')}」，<br>就少猜錯 ${EU(gain)}（${s2(naive)}→${s2(lunar)}），`
      + (lunarT ? `比換複雜的模型更有用；<br>${lunarV ? '模擬考也一樣' : `不過模擬考是${LAB[FIN]}比較準，還不能下定論`}` : '也有幫助');
    const items = [
      [`${fy} 春節國 1 五股和台中之間，最塞的時候`, `南下 ${md(S.date)}（${S.day_label}）${E(S.worst_hour)} 時出發；北上 ${md(Nn.date)}（${Nn.day_label}）${E(Nn.worst_hour)} 時出發`],
      [`${LAB[FIN]}${ph(vL, rpName)}，${ph(vR, '比較基準')}`,
        `正式考平均誤差 ${EU(f.toFixed(2))}；${rpName}單獨用 ${E(lg.toFixed(2))}、比較基準 ${E(rf.toFixed(2))}`],
      ...(best === 'B1_lookup' ? [[`正式考最準的反而是「${LAB.B1_lookup}」（平均誤差 ${EU(s2(lunar))}）`, lunarTxt]]
        : [...(best !== FIN ? [[`正式考最準的反而是「${LAB[best]}」`, `平均誤差 ${EU(ST[best].mae.toFixed(2))}，比${LAB[FIN]}少 ${EU((f - ST[best].mae).toFixed(2))}`]] : []),
          ['查表照農曆（初一對初一）', lunarTxt]]),
      [`照預測挑白天（${clock(H0)}到${clock(H1)}）出發，${useful ? '幾乎不吃虧' : '能少塞一些'}`,
        `${useful ? '只' : ''}比事後才知道的最快時間多 ${EU(dt.regret.toFixed(1))}；<br>挑一個不快不慢的時間，要多 ${EU(dt.regret_random.toFixed(1))}`],
    ];
    // 每點的高度照字數決定（32px、行高 1.45）；點和點之間留 GAP，中間畫一條分隔線
    const W = 1000, FS = 32, LH = FS * 1.45, GAP = 48;
    let html = '', svg = '', y = 290;
    items.forEach(([lead, rest], i) => {
      if (i) svg += G.line(120, y - GAP / 2, 120 + W, y - GAP / 2, { stroke: K.C.band, w: 1.5 });
      html += tx('p', 120, y, `<b>${lead}</b><br>${rest}`, 0.3 + i * 0.2, `width:${W}px;font-size:${FS}px`);
      y += (nLines(lead, W, FS) + nLines(rest, W, FS)) * LH + GAP;
    });
    html = G.svg(svg, 0.3) + html;
    const BX = 1196, BY = 290, BW = 624, BH = 330;
    [[S, 0], [Nn, 1]].forEach(([r, k]) => {
      const y = BY + 28 + k * 150, at = 1.3 + k * 0.2;
      html += tx('led', BX + 34, y, `${r.name.replace(/^國(\d) /, '國道$1號 ')}　${md(r.date)}（${r.day_label}）`, at, 'font-size:30px');
      html += tx('led', BX + 34, y + 46, `${r.best_hour}時出發　約${Math.round(r.best_tt)}分`, at + 0.1, 'font-size:48px');
    });
    html += tx('sm', BX, BY - 42, '最塞那天，白天最快的出發時刻', 1.2);   // 放板子上面：放下面會碰到立柱
    const sayV = `${ph(vL, `${rpName}單獨用`)}，${ph(vR, '比較基準')}`;
    D.page({
      id: 'conclusion', title: useful ? '預測拿來挑出門時間夠用' : '照預測挑時間，能少塞一些', foot: '', dur: 2.2, html,
      notes: `最後總結。${fy} 春節國 1 五股和台中之間，南下最塞是${S.day_label} ${S.worst_hour} 時出發，北上是${Nn.day_label} ${Nn.worst_hour} 時出發${nNear ? `，${n2.day_label}差不多` : ''}；`
        + `右邊情報板是${S.day_label === Nn.day_label ? S.day_label : `${S.day_label}、${Nn.day_label}`}白天最快的時刻。`
        + `${LAB[FIN]}正式考平均猜錯 ${f.toFixed(2)} 分鐘，${sayV}；拿來挑白天的出發時間，${useful ? '只' : ''}比事後才知道的最快時間多 ${dt.regret.toFixed(1)} 分鐘。`
        + (ahead.length ? `要老實說：正式考最準的是${short(ahead[0])}`
          + (sure.length ? `，${sure.map(short).join('、')}也比${LAB[FIN]}準` : '')
          + (slight.length ? `，${slight.map(short).join('、')}也比${LAB[FIN]}略好但分不出高下` : '')
          + `，${sure.length || slight.length ? '這都' : '但這'}是看了正式考才知道的；拿正式考來換模型，正式考就不算數了`
          + `。${LAB[FIN]}也是看過正式考才加進來，但比重只看模擬考`
          + (validWin.length ? `。不過在模擬考，${LAB[FIN]}比${validWin.map(short).join('、')}準，所以還不能下定論。` : '。') : '')
        + '謝謝大家。',
      draw(t) { K.cms(BX, BY, BW, BH, { reveal: K.at(t, 1.0, 0.4), postH: 966 - BY - BH, seed: 950 }); },
    });
  }
})();
