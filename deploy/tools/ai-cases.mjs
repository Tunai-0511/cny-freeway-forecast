// 拆需求的測試句：CASES 是一般說法、HARD 是關鍵字比對比較難的、HOLD 是調 prompt 時沒看過的（寫好就不再改）
// 預期值：routes 路線、days 日期的「日」、after/before 出發時段、arriveBy 幾點前到、want 想幾點出發；沒寫的時間欄位應該是 -1
export const CASES = [
  ['初二下午想從台北回高雄，幾點出門最不塞？', { routes: ['N1_TPE_KHH'], days: [7], after: 12, before: 17 }],
  ['除夕前要回台中老家，不想半夜開車', { routes: ['N1_TPE_TXG', 'N3_TPE_TXG'], days: [1, 2, 3, 4], after: 6, before: 21 }],
  ['初三晚上十點前要從高雄回到台北', { routes: ['N1_KHH_TPE'], days: [8], arriveBy: 22 }],
  ['小年夜去宜蘭，早上出發', { routes: ['N5_TPE_ILA'], days: [4], after: 5, before: 11 }],
  ['初五收假從羅東回台北，下午以後再走', { routes: ['N5_ILA_TPE'], days: [10], after: 12 }],
  ['我住土城，初一要去霧峰拜年，中午前到', { routes: ['N3_TPE_TXG'], days: [6], arriveBy: 12 }],
  ['2/12 從台中回台北', { routes: ['N1_TXG_TPE', 'N3_TXG_TPE'], days: [12] }],
  ['初四到初六之間從高雄北上，什麼時候最好', { routes: ['N1_KHH_TPE'], days: [9, 10, 11] }],
  ['除夕當天從台北回高雄，想在晚上六點年夜飯前到', { routes: ['N1_TPE_KHH'], days: [5], arriveBy: 18 }],
  ['初二想兩點出發從五股去台中，會很塞嗎', { routes: ['N1_TPE_TXG'], days: [7], want: 14 }],
  ['我要去台南，初一', { routes: ['N1_TPE_KHH'], days: [6] }],
  ['明天天氣如何', { routes: [], days: [] }],
];
// 關鍵字比對比較難的說法（只拿來比 AI）
export const HARD = [
  ['過年要載爸媽回嘉義，初一早上出門會不會太塞', { routes: ['N1_TPE_KHH'], days: [6], after: 5, before: 11 }],
  ['收假前一天想從台中北上，晚上吃完飯再走', { routes: ['N1_TXG_TPE', 'N3_TXG_TPE'], days: [9], after: 18 }],
  ['我們初二回娘家在高雄，想避開人潮', { routes: ['N1_TPE_KHH'], days: [7] }],
  ['Leaving Taipei for Kaohsiung on Feb 7 in the afternoon', { routes: ['N1_TPE_KHH'], days: [7], after: 12, before: 17 }],
];
// 調 prompt 時沒看過的句子（寫好就不再改）
export const HOLD = [
  ['初七晚上想從宜蘭回台北，不要太晚到家，最好十點前', { routes: ['N5_ILA_TPE'], days: [12], after: 18, before: 23, arriveBy: 22 }],
  ['年初三要從台中回新北上班，什麼時候出門比較好', { routes: ['N1_TXG_TPE', 'N3_TXG_TPE'], days: [8] }],
  ['小年夜晚上下班後直接從南港開去礁溪', { routes: ['N5_TPE_ILA'], days: [4], after: 18, before: 23 }],
  ['我初二要從新竹回高雄', { routes: ['N1_TPE_KHH'], days: [7] }],
  ['除夕早上從高雄出發回台北吃年夜飯', { routes: ['N1_KHH_TPE'], days: [5], after: 5, before: 11, arriveBy: 18 }],
  ['2月9號下午三點從台北出發去台中會塞嗎', { routes: ['N1_TPE_TXG', 'N3_TPE_TXG'], days: [9], want: 15 }],
  ['初八上班，前一天從霧峰回土城', { routes: ['N3_TXG_TPE'], days: [12] }],
  ['過年要回花蓮，初一中午出發', { routes: ['N5_TPE_ILA'], days: [6], after: 11, before: 13 }],
];
