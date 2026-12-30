/* 整份簡報的順序：做什麼 → 資料來源 → 用什麼模型訓練 → 視覺化圖表 → 結論。
 * 5 分鐘版（網址加 ?v=5，工具加 V=5）只播 SHORT 這幾頁，講稿用各頁的 short，不放目錄和段落開頭牌。
 * 這支最後載入：先做路線牌（第 2 頁的目錄）和各段開頭的門架牌，再用 D.flow 排定頁序、決定每頁右上角的段落。
 * 要加頁、換順序，只改 PARTS。 */
(function () {
  const tx = D.tx, N = window.N, T = N.target;
  const gap = N.design.gap_days, nTest = N.deck.folds.filter((f) => f.split === 'test').length, nCor = T.corridors.length;
  const nHyb = N.params.HYB.members.length;   // 混合系統裡一起投票的模型數
  const fy = N.deck.folds.find((f) => f.split === 'forecast').holiday.slice(0, 4);   // 要預測的春節是哪一年
  const PARTS = [
    [0, ['cover', 'agenda']],
    [1, ['problem']],
    [2, ['part2', 'datasrc', 'prep', 'data', 'relay', 'clean', 'eda-dist', 'eda-cny', 'eda-gantry', 'eda-corr', 'eda-pct']],
    [3, ['part3', 'backtest', 'train', 'models', 'eda-scaling', 'fitcheck', 'moe', 'hybrid', 'cost']],
    [4, ['part4', 'results', 'accuracy', 'paired', 'pred-actual', 'importance', 'fc-how', 'fc-heat', 'answer-N1_TPE_TXG', 'answer-N1_TXG_TPE', 'fc-cms', 'fc-lastday']],
    [5, ['part5', 'limits', 'conclusion']],
  ];
  // 5 分鐘版：問題 → 前處理（清理、轉換、相關、分群）→ 訓練、加權、評估 → 預測和建議
  const SHORT = [
    [0, ['cover']],
    [1, ['problem']],
    [2, ['prep', 'log', 'eda-pct', 'eda-route', 'kmeans']],
    [3, ['formulas', 'm-lookup', 'm-ridge', 'm-knn', 'm-kmeans', 'm-lgbm', 'train', 'fc-mix', 'fc-test']],
    [4, ['answer-N1_TXG_TPE', 'end']],
  ];
  if (D.short) {
    D.flow(SHORT);
    const last = D.slides[D.slides.length - 1];
    last.notes += '謝謝大家。';
    return;
  }
  const first = {};
  let k = 0;
  PARTS.forEach(([sec, ids]) => { if (sec && first[sec] == null) first[sec] = k + 1; k += ids.length; });

  const NAME = { 1: '做什麼', 2: '資料來源', 3: '用什麼模型訓練', 4: '視覺化圖表', 5: '結論' };
  const SOFT = 'color:#d7e9e0';   // 綠牌上的次要字（白字調淡，對綠底約 5.5:1）

  // ------------------------------------------------------------ 路線牌（目錄）：像國道的距離牌，里程換成頁碼
  {
    const WHAT = {
      1: '晚出門要多開多久、我們要猜什麼',
      2: 'ETC 紀錄怎麼抓、怎麼整理、哪時最塞',
      3: '怎麼教電腦預測，怎麼確定它真的準',
      4: `猜得準不準、${fy} 春節幾點出門`,
      5: '哪裡還會猜不準、總結',
    };
    const SX = 230, SY = 236, SW = 1460, SH = 610, RH = 112, Y0 = SY + 54;
    const pg = (n) => `<span style="font-size:26px;font-weight:400">第 </span>${n}<span style="font-size:26px;font-weight:400"> 頁</span>`;
    let html = '';
    [1, 2, 3, 4, 5].forEach((sec, i) => {
      const y = Y0 + i * RH, at = 0.9 + i * 0.12;
      html += tx('lab wht', SX + 70, y, NAME[sec], at, 'font-size:54px');
      html += tx('p', SX + 580, y + 14, WHAT[sec], at, `font-size:30px;white-space:nowrap;${SOFT}`);
      html += tx('lab wht', SX + SW - 70, y, pg(first[sec]), at, 'font-size:54px;transform:translateX(-100%)');
    });
    D.page({
      id: 'agenda', title: '報告分五段', sign: false, dur: 2.2, html,
      notes: '報告分五段。第一段說我們要解決什麼問題；第二段是資料從哪裡來；第三段講怎麼教電腦預測，用了哪些猜的方法，也就是模型，還有怎麼確定它真的準；'
        + `第四段用圖表看猜得準不準，以及 ${fy} 春節幾點出門；最後說哪裡還會猜不準，然後總結。`,
      draw(t) {
        [SX + 300, SX + SW - 300].forEach((x, i) => V.ink([[x, SY + SH - 4], [x, 966]], { w: 2.4, reveal: K.at(t, 0.1, 0.4), taper: [2, 2], wob: 0.4, seed: 801 + i }));
        K.guide(SX, SY, SW, SH, { reveal: K.at(t, 0.3, 0.6), seed: 810 });
      },
    });
  }

  // ------------------------------------------------------------ 各段開頭：門架上的大指示牌
  const divider = (sec, sub, notes) => {
    const BY = 236, SX = 380, SY = 318, SW = 1160, SH = 420;
    let html = '';
    html += tx('lab', SX + 64, SY + 40, `第 ${sec} 段`, 0.9, `font-size:30px;${SOFT}`);
    html += tx('h1 wht', SX + 60, SY + 92, NAME[sec], 1.0, 'font-size:128px');
    html += tx('p', SX + 64, SY + 262, sub, 1.15, `width:${SW - 128}px;font-size:34px;${SOFT}`);
    D.page({
      id: 'part' + sec, name: `第 ${sec} 段：${NAME[sec]}`, sign: false, dur: 2.0, html, notes,
      draw(t) {
        K.gantry(170, 1750, BY, 966, { reveal: K.at(t, 0.1, 0.7), seed: 830 + sec * 10, bh: 44 });
        [SX + 220, SX + SW - 220].forEach((x, i) => V.ink([[x, BY + 44], [x, SY + 6]], { w: 1.6, reveal: K.at(t, 0.5, 0.2), taper: [1, 1], wob: 0.2, seed: 835 + sec * 10 + i }));
        K.guide(SX, SY, SW, SH, { reveal: K.at(t, 0.55, 0.5), seed: 840 + sec * 10 });
      },
    });
  };
  divider(2, `高速公路 ETC 門架記下的每一趟車程，加上政府的放假日曆<br>整理成 ${nCor} 條返鄉路線，再看看什麼時候最會塞`,
    `接下來講資料從哪裡來、怎麼整理成 ${nCor} 條返鄉路線各要開多久，再看看資料裡什麼時候最會塞。`);
  divider(3, `怎麼教電腦預測：從翻往年紀錄，到 ${nHyb} 個模型一起投票<br>怎麼確定它真的準：假裝回到 ${gap} 天前，只用當時的資料考它`,
    '第三段講怎麼教電腦預測，以及怎麼確定它真的準。這裡說的模型，就是一套讓電腦照著猜的方法。'
      + `我們從最簡單的翻往年紀錄開始，一路做到會自己找規律的決策樹、神經網路，最後讓 ${nHyb} 個模型一起投票，就是我們的混合系統。`
      + `要確定它真的準，就假裝提前 ${gap} 天，只用那天以前的資料來猜，再跟真正的結果對答案。`);
  divider(4, `正式考 ${nTest} 個連假猜得準不準；${fy} 春節最塞那幾天幾點出門`,
    `第四段用圖表看結果：先看正式考的 ${nTest} 個連假猜得準不準，再看 ${fy} 春節最塞那幾天幾點出門。`
      + '每條路線、每一天的建議，寫在書面報告第七章。');
  divider(5, '哪裡還會猜不準，以及結論',
    '最後一段，先講用這份預測要注意的幾件事：哪些時候它可能猜太低、要自己多抓時間，還有哪些事沒有算進去；再用幾句話總結。');

  D.flow(PARTS);
  [1, 2, 3, 4, 5].forEach((sec) => { if (D.firstPage(sec) !== first[sec]) console.error(`路線牌的頁碼不對：第 ${sec} 段`); });
})();
