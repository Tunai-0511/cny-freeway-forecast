// 對話框：點格子選的字寫回句子裡，寫完再聽一次要一樣。執行：node web-next/test/ask.mjs
import { write, whenText, guess, lost, english, whole } from '../ask.js';
import { parseLocal, emptyNeed, today } from '../talk.js';
const N = '2026-12-24'; let bad = 0, n = 0;
const is = (name, got, want) => { n++; if (JSON.stringify(got) !== JSON.stringify(want)) { bad++; console.log(`✗ ${name}\n   得到 ${JSON.stringify(got)}\n   應該 ${JSON.stringify(want)}`); } };
const W = (v, k, w) => write(v, k, w, parseLocal(v, N), N);
is('空的，先選起點', W('', 'from', '新竹'), '從新竹');
is('再選終點', W('從新竹', 'to', '墾丁'), '從新竹去墾丁');
is('最後選日子', W('從新竹去墾丁', 'when', '初二'), '初二從新竹去墾丁');
is('先選日子', W('', 'when', '明天'), '明天');
is('日子、終點', W('明天', 'to', '台南'), '明天去台南');
is('補起點，插在前面', W('明天去台南', 'from', '板橋'), '明天從板橋去台南');
is('換起點', W('週五下班從台北回台南', 'from', '桃園'), '週五下班從桃園回台南');
is('換終點', W('初四從台中回台北，晚上八點前要到', 'to', '宜蘭'), '初四從台中回宜蘭，晚上八點前要到');
is('換日子，後面的條件留著', W('初四從台中回台北，晚上八點前要到', 'when', '初二'), '初二從台中回台北，晚上八點前要到');
is('句子沒有說起點', W('我想去阿里山看日出', 'from', '台中'), '我想從台中去阿里山看日出');
is('沒有動詞', W('明天台北高雄', 'to', '台南'), '明天台北台南');
is('打到一半的從', W('明天從', 'from', '彰化'), '明天從彰化');
is('打到一半的去', W('明天從彰化去', 'to', '台東'), '明天從彰化去台東');
// 隨便組合：每一種句子換每一格，聽到的都要對
const S = ['', '明天', '週五下班從台北回台南', '這週末從新竹去墾丁玩', '初四從台中回台北，晚上八點前要到', '我想去阿里山看日出', '清明連假第一天從板橋去礁溪', '從台北', '去日月潭', '下禮拜三回屏東', '竹科下班回彰化', '台北到高雄', 'Driving from Hsinchu to Tainan this Saturday', '人在南港，週六要去羅東吃飯', '晚上從嘉義走，回桃園'];
for (const s of S) for (const [k, L] of [['when', ['今天', '明天', '週五下班', '這週末', '除夕', '初二', '清明連假第一天']], ['from', ['台北', '新竹', '日月潭', '墾丁']], ['to', ['高雄', '宜蘭', '阿里山']]]) for (const w of L) {
  const a = parseLocal(s, N); if (a[{ from: 'to', to: 'from' }[k]] === w) continue;   // 選項裡不會有另一頭的地名
  const o = W(s, k, w), b = parseLocal(o, N); n++;
  const ok = k === 'when' ? b.dates.join() === parseLocal(w, N).dates.join() && b.from === a.from && b.to === a.to : b[k] === w && b[k === 'from' ? 'to' : 'from'] === a[k === 'from' ? 'to' : 'from'] && b.dates.join() === a.dates.join();
  if (!ok) { bad++; console.log(`✗ 「${s}」${k}→${w}：「${o}」聽成 ${b.dates} ${b.from}→${b.to}`); }
}
const T = (v) => whenText(parseLocal(v, today()), v);
is('日子＋時段', T('初三下午從嘉義回台北'), '初三下午'); is('幾點前到', T('初四從台中回台北，晚上八點前要到'), '初四，晚上 8 點前到'); is('兩天', /^週六、週日$|^週日$|^\d+ 月 \d+ 日、/.test(T('這週末從新竹去墾丁玩')), true);
is('說了幾點', T('明天早上六點從高雄到台中'), '明天，早上 6 點'); is('沒說', T('從台北去台中'), ''); is('空的', whenText(emptyNeed()), '');
is('地名打到一半', guess('明天從新')?.list.slice(0, 2), ['新竹', '新店']); is('打完了就不猜', guess('明天從新竹'), null); is('不是地名', guess('週六到週日'), null);
is('查不到的地方', lost('明天從火星去台中', 'from'), '火星'); is('查不到的終點', lost('明天從台中去火星', 'to'), '火星'); is('回家不算', lost('明天從台中回家', 'to'), '');
is('英文', english('Driving from Hsinchu to Tainan this Saturday, need to arrive by 3pm'), { when: 'this Saturday', from: 'Hsinchu', to: 'Tainan' }); is('不像一句', whole('明天早上'), false); is('像一句', whole('回台南'), true);
console.log(bad ? `${bad} 個不對／${n}` : `${n} 個都對`); process.exitCode = bad ? 1 : 0;
