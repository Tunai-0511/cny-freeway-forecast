// 測試用：拿拆出來的需求（plan.js 的 need）和 ai-cases.mjs 的預期答案比對。
// 回傳 { got, diff }，diff 是 [欄位, 應該是] 的陣列，空的就是對。
// 出發時段比的是 plan() 實際會挑的鐘點：沒寫的那端當 0／23（plan.js 的 plan() 也這樣補），
// 所以「18 點以後」和「18–23 時」算同一個答案。
const span = (a, b) => (a < 0 && b < 0 ? null : [a < 0 ? 0 : a, b < 0 ? 23 : b]);
const sorted = (v) => JSON.stringify([...v].sort());

export function diffNeed(FC, n, want) {
  const got = {
    routes: n.routes, days: n.days.map((i) => +FC.days[i].date.slice(8)),
    window: span(n.after, n.before), arriveBy: n.arriveBy, want: n.want,
  };
  const exp = {
    routes: want.routes, days: want.days,
    window: span(want.after ?? -1, want.before ?? -1), arriveBy: want.arriveBy ?? -1, want: want.want ?? -1,
  };
  const same = (k) => (k === 'routes' || k === 'days' ? sorted(got[k]) === sorted(exp[k]) : JSON.stringify(got[k]) === JSON.stringify(exp[k]));
  return { got, diff: Object.keys(exp).filter((k) => !same(k)).map((k) => [k, exp[k]]) };
}
