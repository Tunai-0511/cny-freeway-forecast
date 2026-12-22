/* 「從頭到尾怎麼做」的四頁（使用者 12/17：要講從哪裡抓哪些資料、怎麼前處理、怎麼解釋、怎麼訓練、最後怎麼預測）：
 *   prep      資料從下載到能用的 6 步（前處理），各步的細節在後面幾頁
 *   eda-pct   把「一起變的程度」換成「幾成」：往年塞今年也塞、連假第一天／收假日依方向（只用 2024 年底以前）
 *   train     一題練習題長什麼樣、決策樹怎麼一棵一棵修正
 *   fc-how    2027 春節的預測怎麼算出來：重練 → 出題 → 投票 → 範圍 → 挑時間，附一格 8 個模型的票
 * 數字全從 data.js（numbers.json 的 download、follow；deck 的 train_example、train_rows、vote）。 */
(function () {
  const tx = D.tx, N = window.N, E = G.em, DD = N.deck, LAB = DD.texts.labels;
  const T = N.target, ETL = N.etl, CAL = N.calendar, DL = N.download, FO = N.follow;
  const fmt = (v) => Number(v).toLocaleString('en-US');
  const rn = (s) => s.replace(/^國(\d) /, '國 $1 ');
  const corr = (code) => T.corridors.find((c) => c.code === code);
  const dirOf = (code) => (code.endsWith('_TPE') ? '北上' : '南下');
  const SRC = '資料：交通部高速公路局 TDCS M06A；行政院人事行政總處辦公日曆';
  const FC = DD.folds.find((f) => f.split === 'forecast'), FY = FC.holiday.slice(0, 4);
  const ymd = (s) => s.split('-').map(Number).join('/');
  // 講稿是唸出來的：「國1 五股→台中」唸成「國1從五股到台中」，日期唸成「2026 年 10 月 5 日」
  const say = (name) => { const [road, od] = name.split(' '), [a, b] = od.split('→'); return `${road}從${a}到${b}`; };
  const ymdSay = (s) => { const [y, m, d] = s.split('-').map(Number); return `${y} 年 ${m} 月 ${d} 日`; };
  const WD = '一二三四五六日';
  const nHyb = N.params.HYB.members.length, nCor = T.corridors.length;

  // ------------------------------------------------------------ 從下載到能用（prep）：6 步＝一條國道上的 6 個出口
  {
    const GB = Math.round(DL.bytes_total / 1e9), PQ = (ETL.bytes_parquet / 1e9).toFixed(1), yi = Math.round(ETL.trips_total / 1e8);
    const host = DL.url.replace(/^https?:\/\//, '').split('/')[0];
    // 一頁一個重點：資料從左邊的原始檔開上一條國道，經過 6 個出口（＝前處理的 6 步），右邊出來是一張表。
    // 出口牌像真的路邊一樣上下交錯（1、3、5 在路的上方，2、4、6 在下方），每塊牌子只寫出口名和一個數字；步驟的說明放講稿。
    const steps = [
      ['下載', '高公局資料庫'],
      ['只留小客車', `原本 ${yi} 億趟`],
      ['接力算車程', `${fmt(T.model_table_rows)} 筆`],
      ['對上日曆', '政府辦公日曆'],
      ['清理', '颱風天不用'],
      ['換成慢幾倍', '例：慢 1.5 倍'],
    ];
    const RX0 = 380, RX1 = 1480, RT = 520, RB = 610, SW = 260, SH = 112, gap = (RX1 - RX0) / steps.length;
    const sx = (i) => RX0 + gap * (i + 0.5), up = (i) => i % 2 === 0;
    const sy = (i) => (up(i) ? RT - 108 - SH : RB + 108);
    let html = '';
    steps.forEach(([h, num], i) => {
      const at = 0.6 + i * 0.15;
      html += tx('lab wht c', sx(i), sy(i) + 16, h, at, 'font-size:32px');
      html += tx('sm wht c', sx(i), sy(i) + 64, num, at + 0.05, 'font-size:24px;color:#d7e9e0');
    });
    // 路的兩頭：數字留在句子裡放大紅字
    html += tx('p', 120, RT - 14, `原始檔<br>${E(GB)} GB`, 0.3, 'font-size:40px;line-height:1.3');
    html += tx('p', RX1 + 40, RT - 14, `一張表<br>能用 ${E(Math.floor(T.usable_rows / 1e4))} 萬筆`, 1.6, 'font-size:40px;line-height:1.3');
    html += tx('p', 120, 186, `高公局每天一個壓縮檔，我們抓了 ${fmt(DL.days)} 天；經過 6 個出口，才變成每條路線、每個整點要開幾分鐘的表：`, 0.2, 'font-size:34px;color:var(--ink2);white-space:nowrap');
    D.page({
      id: 'prep', title: '前處理：原始檔變成一張表', dur: 2.4, html,
      foot: `來源：${host}（M06A，${ymd(`${DL.first_day.slice(0, 4)}-${DL.first_day.slice(4, 6)}-${DL.first_day.slice(6)}`)}～${ymd(`${DL.last_day.slice(0, 4)}-${DL.last_day.slice(4, 6)}-${DL.last_day.slice(6)}`)}，檔案大小 ${DL.checked} 向伺服器查詢）；data.gov.tw 辦公日曆（資料集 14718）`,
      notes: `資料怎麼來、怎麼整理，一共 6 步。第一步下載：高公局交通資料庫每天一個壓縮檔，我們寫程式一天一天抓，${fmt(DL.days)} 天加起來大約 ${GB} GB，整理完就刪掉原始檔。`
        + `第二步，把每趟車拆成幾點經過哪個門架，只看小客車，算出每段路每 15 分鐘的車速，${yi} 億趟車程縮成 ${PQ} GB。`
        + `第三步用接力法，算出 ${nCor} 條路線每個整點出發要開幾分鐘，共 ${Math.floor(T.model_table_rows / 1e4)} 萬多筆。`
        + '第四步對上辦公日曆，標出連假第幾天、離初一幾天；第五步清理；'
        + `第六步換成同一把尺：用要開的分鐘除以不塞時的分鐘，看慢幾倍，長短路線才能一起比。第三、五、六步後面幾頁會再細講。`,
      short: `資料從高公局的交通資料庫下載：每台車經過 ETC 門架都會留下紀錄。我們寫程式一天一天抓，${fmt(DL.days)} 天、大約 ${GB} GB，再對上政府的辦公日曆。`
        + '整理分 6 步：下載、只留小客車、一段段接起來算出每個整點出發要開幾分鐘、標上連假第幾天、清掉有問題的資料，最後換成「是不塞時的幾倍」，長短路線才能一起比。',
      draw(t) {
        const rv = K.at(t, 0.1, 0.9, V.E.io2);
        // 路面：兩條路緣＋中間的車道虛線
        V.ink([[RX0 + 10, RT], [(RX0 + RX1) / 2, RT - 3], [RX1 + 10, RT]], { smooth: true, w: 1.3, reveal: rv, taper: [6, 6], wob: 1.0, seed: 951 });
        V.ink([[RX0 + 10, RB], [(RX0 + RX1) / 2, RB + 2], [RX1 + 10, RB]], { smooth: true, w: 1.3, reveal: rv, taper: [6, 6], wob: 1.0, seed: 952 });
        for (let i = 0, x = RX0 + 40; x < RX1 - 40; i++, x += 92) {
          const r = V.clamp(K.at(t, 0.4, 0.8) * 14 - i);
          if (r > 0) V.ink([[x, (RT + RB) / 2], [x + 48, (RT + RB) / 2]], { brush: 'gray', color: K.C.pencil, w: 1.1, reveal: r, taper: [3, 3], wob: 0.4, seed: 960 + i, step: 6 });
        }
        // 6 個出口牌：綠底白框，一根柱子立到路緣（上方的往下立、下方的往上立）
        steps.forEach((_, i) => {
          const a = 0.45 + i * 0.15, post = up(i) ? [[sx(i), sy(i) + SH], [sx(i), RT - 4]] : [[sx(i), RB + 4], [sx(i), sy(i)]];
          V.ink(post, { w: 1.6, reveal: K.at(t, a, 0.3), taper: [2, 2], wob: 0.3, seed: 980 + i });
          K.guide(sx(i) - SW / 2, sy(i), SW, SH, { reveal: K.at(t, a, 0.45), seed: 990 + i * 7 });
        });
      },
    });
  }

  // ------------------------------------------------------------ 換成幾成（eda-pct）：一起變的程度 → 有幾成的時段會塞
  {
    const pc = (s) => s.pct, r0 = (v) => Math.round(v);
    const cheng = (p) => (p < 5 ? '不到 1 成' : `約 ${Math.round(p / 10)} 成`);
    const P = FO.persist, yrs = FO.years, cr = FO.congest_ratio, [h0, h1] = FO.day_hours;
    const until = FO.until.split('-').map(Number);
    // 左：去年同一格塞不塞 → 今年塞的比例
    const LX = 120, LB = 470, LW = 400, LY = 330, BH = 54, GAP = 44, lx = G.lin(0, 100, LB, LB + LW);
    const left = [['去年這格塞', P.after_cong, K.C.ink], ['只看春節：去年這格塞', P.cny_after_cong, K.C.ink], ['去年這格不塞', P.after_free, K.C.band]];
    let grid = '', svg = '', html = '';
    html += tx('lab', LX, 256, '往年同一格塞不塞 → 今年有幾成會塞', 0.3, 'font-size:30px');
    left.forEach(([lab, s, c], i) => {
      const y = LY + i * (BH + GAP);
      svg += G.rect(LB, y, lx(pc(s)) - LB, BH, { fill: c });
      html += tx('sm', LB - 14, y + BH / 2 - 16, lab, 0.4, 'transform:translateX(-100%);font-size:26px;color:var(--ink)');
      html += tx('lab', lx(pc(s)) + 12, y + BH / 2 - 18, `${r0(pc(s))}%`, 0.5 + i * 0.1, 'font-size:30px');
    });
    const lBot = LY + left.length * (BH + GAP) - GAP;
    [0, 50, 100].forEach((v) => { grid += G.line(lx(v), LY - 16, lx(v), lBot + 16, { stroke: v ? K.C.band : K.C.ink, w: v ? 1.5 : 2.5 }); html += tx('sm c', lx(v), lBot + 22, `${v}%`, 0.3, 'font-size:22px'); });
    html += tx('sm', LX, lBot + 66, `一格＝同一個連假、連假裡同一天、同一條路線、同一個整點；<br>${yrs[0]}～${yrs[yrs.length - 1]} 年各和前一年比，共 ${fmt(P.after_cong.n + P.after_free.n)} 對`, 0.6, 'font-size:22px;line-height:1.45');
    // 右：白天出發有幾成時段會塞：平常日、連假第一天、收假日 × 南下、北上
    const RB = 1300, RW = 420, RY = 330, GH = 128, BH2 = 44, rx = G.lin(0, 100, RB, RB + RW);
    const rows = [['平常日', 'normal'], ['連假第一天', 'first'], ['收假日', 'last']];
    html += tx('lab', 1010, 256, `白天出發，有幾成的時段會塞`, 0.3, 'font-size:30px');
    rows.forEach(([lab, k], i) => {
      const y = RY + i * GH, at = 0.7 + i * 0.12;
      html += tx('sm', RB - 14, y + BH2 - 16, lab, at, 'transform:translateX(-100%);font-size:26px;color:var(--ink)');
      [['S', K.C.ink], ['N', K.C.pencil]].forEach(([d, c], j) => {
        const v = pc(FO[d][k]), yy = y + j * BH2;
        svg += G.rect(RB, yy, rx(v) - RB, BH2 - 6, { fill: c });
        html += tx('lab', rx(v) + 10, yy + 2, `${r0(v)}%`, at + 0.05, 'font-size:26px');
      });
    });
    const rBot = RY + rows.length * GH - (GH - 2 * BH2);
    [0, 50, 100].forEach((v) => { grid += G.line(rx(v), RY - 16, rx(v), rBot + 10, { stroke: v ? K.C.band : K.C.ink, w: v ? 1.5 : 2.5 }); html += tx('sm c', rx(v), rBot + 16, `${v}%`, 0.3, 'font-size:22px'); });
    const lg = G.legend([{ kind: 'rect', color: K.C.ink, label: '南下（返鄉方向）' }, { kind: 'rect', color: K.C.pencil, label: '北上（收假方向）' }], 1010, rBot + 58, 0.8, 22);
    html = G.svg(grid + svg, 0.3) + G.svg(lg.svg, 0.8) + html + lg.html;
    // 說法要和數字對得上：去年塞→今年塞遠高於去年不塞；第一天南下、收假日北上都高於平常日，反方向都低於平常日
    const S = FO.S, Nn = FO.N;
    if (!(pc(P.after_cong) > 50 && pc(P.after_free) < 10 && pc(S.first) > pc(S.normal) && pc(Nn.last) > pc(Nn.normal) && pc(Nn.first) < pc(Nn.normal) && pc(S.last) < pc(S.normal)))
      console.error('eda-pct：數字和畫面、講稿的說法對不上，要改字');
    html += tx('p', 120, 186, `${D.short ? '' : '把上一頁「一起變的程度」換成「幾成」：'}塞＝要開不塞時的 ${cr} 倍以上`, 0.2, 'font-size:38px');
    html += tx('p', 120, 832, `→ 連假第一天，南下白天 ${E(cheng(pc(S.first)))}的時段會塞（平常日${cheng(pc(S.normal))}）；收假日換北上，${E(cheng(pc(Nn.last)))}`, 1.0, 'font-size:32px;white-space:nowrap');
    html += tx('p', 120, 886, '這是「一起發生」的比例，不是證明誰造成誰；「大家同一天出門」是我們對原因的解讀', 1.1, 'font-size:26px;color:var(--ink2)');
    D.page({
      id: 'eda-pct', title: `去年這格塞，今年 ${cheng(pc(P.after_cong)).replace('約 ', '')}也塞`, dur: 2.2, html,
      foot: `${SRC}；只用 ${until[0]} 年底以前的資料（正式考之前）；白天＝${D.clock(h0)}到${D.clock(h1)}出發；平常日＝不是連假前後、不是颱風日或疫情期間`,
      notes: `上一頁的一起變的程度不好想像，換成幾成來說。塞車的意思是要開不塞時的 ${cr} 倍以上。`
        + `左邊：同一個連假、連假裡同一天、同一條路、同一個整點，如果去年塞，今年有 ${r0(pc(P.after_cong))}%，${cheng(pc(P.after_cong))}也塞；只看春節更高，${r0(pc(P.cny_after_cong))}%；去年不塞的，今年只有 ${r0(pc(P.after_free))}% 會塞。`
        + '所以先翻往年的紀錄來猜，就能猜對一大半，這就是我們的查表。'
        + `右邊：連假第一天大家一起往南走，南下白天有 ${r0(pc(S.first))}% 的時段會塞，平常日只有 ${r0(pc(S.normal))}%；同一天北上只有 ${r0(pc(Nn.first))}%。收假日反過來，北上 ${r0(pc(Nn.last))}%、南下 ${r0(pc(S.last))}%。`
        + '要提醒一下，這些是一起發生的比例，大家同一天出門是我們的解讀，不是數字直接證明的。',
      short: `資料裡最明顯的規律：去年這個時段塞，今年有 ${r0(pc(P.after_cong))}%，${cheng(pc(P.after_cong))}也會塞；去年不塞的，今年只有 ${r0(pc(P.after_free))}%。`
        + `連假第一天，南下白天${cheng(pc(S.first))}的時段會塞，平常日${cheng(pc(S.normal))}；收假日換北上，${cheng(pc(Nn.last))}。`
        + '我們的解讀是：大家習慣在同一天、同一個時間出門，所以每年塞的時段都差不多；數字本身只說明它們一起發生。',
    });
  }

  // ------------------------------------------------------------ 電腦怎麼學（train）：一題長什麼樣、決策樹怎麼一棵一棵修正
  {
    const X = DD.train_example, TR = DD.train_rows, c = corr(X.code);
    const ts = N.fitcheck ? N.fitcheck.M4_lgbm.trees.find((r) => r.selected).x : N.params.M4_lgbm.best.n_estimators;
    const [, xm, xd] = X.date.split('-').map(Number), R = Math.round;
    const ratio = (X.tt / X.ff).toFixed(2), miss = R(X.guess) - R(X.tt);
    const wan = (v) => `${Math.floor(v / 1e4)} 萬多`;
    // 左：一題（題目＋答案）
    const CX = 120, CW = 900, CY = 262;
    let svg = '', html = '';
    html += tx('lab', CX + 30, CY + 22, `一題長這樣（${X.holiday.slice(0, 4)} 春節，是模擬考的題目）`, 0.3, 'font-size:30px');
    html += tx('sm', CX + 30, CY + 76, '題目：電腦看得到的，4 個月前就知道', 0.4, 'font-size:24px;color:var(--ink)');
    const Q = [
      ['哪條路', `${rn(c.name)}（${dirOf(X.code)}）`],
      ['哪一天', `${xm}/${xd}，春節${X.day_label}，連假 ${X.hol_len} 天的第 ${X.hol_day} 天，星期${WD[X.weekday - 1]}`],
      ['幾點出發', D.clock(X.hour)],
      [`平常的星期${WD[X.weekday - 1]}這時候`, `要開 ${R(X.usual)} 分`],
      ['查表：往年同一天', `猜 ${R(X.lookup)} 分`],
    ];
    Q.forEach(([k, v], i) => {
      const y = CY + 122 + i * 52;
      html += tx('lab', CX + 30, y, k, 0.45 + i * 0.06, 'font-size:26px');
      html += tx('p', CX + 280, y - 2, v, 0.45 + i * 0.06, 'font-size:26px;white-space:nowrap');
    });
    const AY = CY + 122 + Q.length * 52 + 26;
    svg += G.line(CX + 30, AY - 14, CX + CW - 30, AY - 14, { stroke: K.C.band, w: 2, dash: '8 6' });
    html += tx('sm', CX + 30, AY, '答案：練習題才給看；模擬考先蓋住，猜完再對', 0.8, 'font-size:24px;color:var(--ink)');
    html += tx('p', CX + 30, AY + 40, `實際開了 ${R(X.tt)} 分＝不塞時 ${R(X.ff)} 分的 ${E(ratio)} 倍`, 0.9, 'font-size:32px');
    html += tx('p', CX + 30, AY + 96, `這題${LAB[X.model]}猜 ${R(X.guess)} 分，${miss > 0 ? '猜多' : '猜少'}了 ${Math.abs(miss)} 分`, 1.0, 'font-size:28px');
    svg = G.rect(CX, CY, CW, AY + 96 + 64 - CY, { fill: K.C.cream }) + svg;
    // 右：決策樹怎麼練（從查表出發，一棵一棵修正）
    const RX = 1110, RW = 740;
    html += tx('lab', RX, 262, `以${LAB.M4_lgbm.replace(/（.*）/, '')}為例，怎麼練`, 0.6, 'font-size:30px');
    const steps = ['先拿查表的答案當起點', '對答案：每一題還差多少', '加一棵小樹，專門修正還猜錯的地方'];
    steps.forEach((s, i) => { html += tx('p', RX + 50, 330 + i * 96, `${i + 1}　${s}`, 0.7 + i * 0.15, `width:${RW - 60}px;font-size:30px`); });
    html += tx('p', RX + 50, 330 + 3 * 96, `回到 2，重複到第 ${E(ts)} 棵`, 1.2, 'font-size:30px');
    html += tx('sm', RX + 50, 330 + 3 * 96 + 52, `再多就開始死背答案${D.short ? '' : `（${D.ref('fitcheck')}）`}`, 1.2, 'font-size:24px;color:var(--ink)');
    html += G.side([
      `預測 ${FY} 春節時，練習題有 ${E(wan(TR.rows))}題：<br>到 ${ymd(TR.train_end)} 為止，每條路線、每個整點一題`,
      TR.tree_scope === 'win' ? `${LAB.M4_lgbm.replace(/（.*）/, '')}只練連假前後那 ${wan(TR.win_rows)}題（${TR.win_holidays} 個連假）` : '',
    ].filter(Boolean), { x: RX, y: 720, w: RW, gap: 118, at: 1.3, size: 28 });
    html = G.svg(svg, 0.3) + html;
    html += tx('p', 120, 186, '訓練＝讓電腦做練習題、對答案；題目只放事前就知道的事，答案是「慢幾倍」', 0.2, 'font-size:38px');
    D.page({
      id: 'train', title: `做 ${Math.floor(TR.rows / 1e4)} 萬題練習，每題對答案`, dur: 2.4, html,
      foot: `${SRC}；左邊這題：${X.holiday.slice(0, 4)} 春節${rn(c.name)}白天會塞的 ${X.n_cells} 個時段裡，${LAB[X.model]}猜錯分鐘數排正中間的一格`,
      notes: '怎麼訓練？把每條路線、每個整點都當成一題。左邊是一題的樣子：'
        + `${say(c.name)}，${X.holiday.slice(0, 4)} 年春節${X.day_label}，${D.clock(X.hour)}出發。電腦看得到的只有 4 個月前就知道的事：哪條路、連假第幾天、星期幾、幾點、平常這時候開多久、往年同一天的紀錄。`
        + `答案是實際開了 ${R(X.tt)} 分鐘，也就是不塞時的 ${ratio} 倍。練習題給電腦看答案；模擬考先蓋住，猜完再對，這題猜了 ${R(X.guess)} 分。`
        + `以決策樹為例：先拿查表的答案當起點，對答案，再加一棵小樹專門修正還猜錯的地方，一直重複到第 ${ts} 棵。`
        + `預測 ${FY} 春節時，練習題有 ${wan(TR.rows)}題。`,
      short: `怎麼訓練？把每條路線、每個整點都當成一題。題目只放 ${Math.round(N.design.gap_days / 30)} 個月前就知道的事：哪條路、連假第幾天、幾點、往年同一天開多久；答案是實際開了幾分鐘。`
        + `電腦做了 ${wan(TR.rows)}題練習，每題對答案。以決策樹為例：先拿往年的紀錄當起點，再一棵一棵加小樹，專門修正還猜錯的地方，加到第 ${ts} 棵。`,
      draw(t) {
        // 「回到 2」的迴圈箭頭：從第 4 行左邊繞回第 2 行
        K.arrow([[RX + 34, 330 + 3 * 96 + 22], [RX + 6, 330 + 2 * 96], [RX + 34, 330 + 96 + 22]], { reveal: K.at(t, 1.25, 0.4), seed: 921, head: 16 });
      },
    });
  }

  // ------------------------------------------------------------ 2027 春節的預測怎麼來（fc-how）：步驟＋一格的 8 個模型投票
  {
    const V = DD.vote, TR = DD.train_rows, H = N.params.HYB, R = Math.round, c = corr(V.code);
    const days = Math.round((Date.parse(FC.win_end) - Date.parse(FC.win_start)) / 864e5) + 1;
    const [, vm, vd] = V.date.split('-').map(Number);
    const reg = H.regimes[V.regime].split('（')[0];
    const steps = [
      ['重新練習', `用到 ${ymd(TR.train_end)} 的全部資料，把每個模型重練一次`],
      ['出題', `${ymd(FC.win_start).slice(5)}～${ymd(FC.win_end).slice(5)}，${nCor} 條路線 × ${days} 天 × 24 個整點＝${E(fmt(T.forecast_rows))} 題；<br>題目只有日曆、農曆、往年紀錄，答案空白`],
      ['投票', `${nHyb} 個模型各猜一個分鐘數，照比重平均；<br>比重在模擬考就定好了`],
      ['給範圍', '用過去猜錯多少，算出十次約有八次會落在的範圍'],
      ['挑時間', '每條路線、每一天，挑出最快和最塞的出發時間'],
    ];
    let html = '', svg = '', y = 270;
    steps.forEach(([h, d], i) => {
      if (i) svg += G.line(120, y - 20, 900, y - 20, { stroke: K.C.band, w: 1.5 });
      html += tx('lab', 120, y, `${i + 1}　${h}`, 0.3 + i * 0.12, 'font-size:30px');
      html += tx('p', 120, y + 44, d, 0.35 + i * 0.12, 'width:800px;font-size:26px;line-height:1.4');
      y += 44 + d.split('<br>').length * 26 * 1.4 + 46;
    });
    // 右：一格的投票（長條＝分鐘數，從 0 畫起；黑＝這種情況有比重的模型）
    const NX = 1330, X0 = 1350, X1 = 1630, VX = 1650, WX = 1750, RY = 392, RH = 50, BH = 34;
    const vmax = Math.ceil(Math.max(...V.members.map((m) => m.tt)) / 50) * 50, px = G.lin(0, vmax, X0, X1);
    html += tx('lab', 1000, 262, `例：${vm}/${vd}（${V.day_label}）${D.clock(V.hour)}出發，${rn(c.name)}`, 0.5, 'font-size:28px');
    html += tx('sm', 1000, 306, `查表猜這格慢 ${V.regime_ratio.toFixed(1)} 倍 → 算「${reg}」，用這種情況的比重`, 0.55, 'font-size:24px;color:var(--ink)');
    const ms = [...V.members].sort((a, b) => b.w - a.w || b.tt - a.tt);
    ms.forEach((m, i) => {
      const yy = RY + i * RH, on = m.w > 0.0005;
      svg += G.rect(X0, yy, px(m.tt) - X0, BH, { fill: on ? K.C.ink : K.C.band });
      html += tx('sm', NX, yy + 2, LAB[m.model].replace(/（.*）/, ''), 0.6, `transform:translateX(-100%);font-size:22px;color:var(--ink)${on ? ';font-weight:700' : ''}`);
      const st = `font-size:22px;color:var(--ink)${on ? ';font-weight:700' : ''}`;
      html += tx('sm', VX, yy + 2, `${R(m.tt)} 分`, 0.7, st) + tx('sm', WX, yy + 2, on ? `${R(m.w * 100)}%` : '0', 0.7, st);
    });
    html += tx('sm', VX, RY - 46, '猜幾分', 0.6, 'font-size:22px') + tx('sm', WX, RY - 46, '比重', 0.6, 'font-size:22px');
    const yb = RY + ms.length * RH - (RH - BH);
    svg += G.line(X0, RY - 14, X0, yb + 14, { w: 2.5 });
    svg += G.line(px(V.ff), RY - 14, px(V.ff), yb + 14, { stroke: K.C.ink2, w: 2, dash: '3 7' });
    svg += G.line(px(V.hyb), RY - 24, px(V.hyb), yb + 14, { stroke: K.C.red, w: 3.5 });
    html += tx('sm c', px(V.ff), RY - 46, `不塞 ${R(V.ff)} 分`, 0.6, 'font-size:22px');
    html += tx('sm c', px(V.hyb), yb + 20, `${LAB.HYB} ${R(V.hyb)} 分`, 0.9, 'font-size:22px;color:var(--red);font-weight:700');
    html += tx('p', 1000, yb + 70, `照比重平均＝${E(R(V.hyb))} 分；十次約有八次落在 ${R(V.lo)}～${R(V.hi)} 分`, 1.0, 'font-size:28px');
    html = G.svg(svg, 0.3) + html;
    html += tx('p', 120, 186, `同一套做法最後再做一次：資料用到 ${ymd(TR.train_end)}，猜 ${FY} 春節 ${fmt(T.forecast_rows)} 格`, 0.2, 'font-size:38px');
    // 數字要和熱力圖那頁同一格一致（那頁用 reco 的 worst_tt）
    const rec = N.forecast.reco.filter((r) => r.corridor === V.code).reduce((a, b) => (b.worst_tt > a.worst_tt ? b : a));
    if (Math.abs(rec.worst_tt - V.hyb) > 0.01) console.error('fc-how：例子和熱力圖那格的分鐘數不一樣');
    const top = ms.filter((m) => m.w > 0.0005);
    // 5 分鐘版講稿用：正式考的連假（年份）和混合系統的平均誤差
    const tF = DD.folds.filter((f) => f.split === 'test'), tY = [...new Set(tF.map((f) => f.holiday.slice(0, 4)))].sort();
    const mae = N.eval.scores_test.find((r) => r.model === N.deck.texts.final_model).mae;
    D.page({
      id: 'fc-how', title: `${FY} 春節的預測怎麼來`, dur: 2.4, html,
      foot: `預測：${LAB.HYB}（${nHyb} 個模型一起投票）；長條從 0 畫起；比重 0 的模型照樣算，只是這種情況不採用`,
      notes: `最後怎麼預測 ${FY} 春節？同一套做法再做一次。先用到 ${ymdSay(TR.train_end)}的全部資料，把每個模型重練一次。`
        + `再出題：${nCor} 條路線、${days} 天、每天 24 個整點，共 ${fmt(T.forecast_rows)} 題，題目只有日曆、農曆和往年紀錄。`
        + `${nHyb} 個模型各猜一個分鐘數，照比重平均。右邊是一格的例子：${vm} 月 ${vd} 日${V.day_label}${D.clock(V.hour)}，${say(c.name)}。`
        + `查表猜這格很塞，所以用會塞時的比重：${top.map((m) => `${LAB[m.model].replace(/（.*）/, '')}占 ${R(m.w * 100)}%`).join('、')}，平均出來 ${R(V.hyb)} 分鐘。`
        + `再用過去猜錯的幅度算出範圍，十次約有八次落在 ${R(V.lo)} 到 ${R(V.hi)} 分；最後挑出每天最快、最塞的出發時間，就是下一頁。`,
      short: `最後怎麼預測？用到 ${ymdSay(TR.train_end)}的資料重練一次，再出 ${fmt(T.forecast_rows)} 題：${FY} 春節 ${nCor} 條路線、${days} 天、每個整點。`
        + `${nHyb} 個模型，也就是 ${nHyb} 種猜法，各猜一個分鐘數，再照比重平均；像右邊這格平均出來 ${R(V.hyb)} 分鐘，十次約有八次落在 ${R(V.lo)} 到 ${R(V.hi)} 分。`
        + `拿 ${tY[0]}、${tY[tY.length - 1]} 年的 ${tF.length} 個連假考過，每次只用那之前的資料，平均只猜錯約 ${Math.round(mae)} 分鐘。`,
    });
  }
})();
