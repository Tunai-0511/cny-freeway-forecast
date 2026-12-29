// 術語檢查（shot.mjs 每頁都跑）：聽眾沒學過統計、機器學習，畫面和講稿（講稿是要唸出來的）都不能出現沒解釋的術語。
// re：出現就算；gloss：同一頁（畫面＋講稿）有這個白話說法就放行；say：要怎麼改。
export const RULES = [
  { re: '\\{\\{|\\}\\}', say: '有沒換掉的記號：D.ref 的頁 id 打錯了？' },
  { re: 'MAE|RMSE', say: '改說「平均誤差（平均猜錯幾分鐘）」' },
  { re: 'Spearman|Pearson', say: '改說「一起變的程度」，並說明 +1／−1／0 的意思' },
  { re: '\\bARI\\b', say: '改說「兩種分法有多一致（0＝無關，1＝完全一樣）」' },
  { re: 'bootstrap|Wilcoxon|p\\s*[=＝<＜]\\s*0|p 值|顯著', flags: 'i', say: '改說「差距是不是只是運氣」' },
  { re: '信賴區間', say: '改說「95% 可能範圍：真正的平均差距大概在這個範圍裡」（不要說「換一批連假再比會落在這裡」，那是常見的誤讀）' },
  { re: '巢狀|留一', say: '改說「輪流把一個連假藏起來當考題」' },
  { re: '線性規劃|對偶|單純形', say: '改說「找一組讓誤差最小的權重」' },
  { re: '收縮', say: '改說「往下修」或「往最準的單一模型拉回一半」' },
  { re: '增益', say: '改說「模型做判斷時用到這項資訊的比重」' },
  { re: 'z\\s*分數|最小最大', flags: 'i', say: '改說「換成同一把尺」「縮到 0～1」' },
  { re: '對數|\\bln\\b|\\blog\\b', flags: 'i', say: '改說「看慢幾倍」；對數刻度改說「刻度每格 ×10」' },
  { re: '百分位', say: '改說「最塞的 5%」「偏快的四分之一」這類說法' },
  { re: '特徵(?!縮放)', say: '改說「資訊」「線索」' },
  { re: '交互作用|自我相關|落後值|殘差|超參數|梯度提升|門控|隱藏層|週期編碼|\\b(?:sin|cos)\\b|右偏|旅次|窗口|水準校正|滾動原點|亂數', say: '換成白話（見用語表）' },
  { re: '參數', say: '改說「設定」' },
  { re: '\\b(?:folds?|baseline|regimes?|bins?|ff)\\b|(?:^|[^A-Za-z])y\\s*[=＝]', flags: 'i', say: '不用英文術語、代號' },
  { re: '過擬合', gloss: '背答案|死背', say: '同一頁要說「死背答案」' },
  { re: '欠擬合', gloss: '學太少|太簡單', say: '同一頁要說「學太少／太簡單」' },
  { re: '驗證期|驗證誤差', gloss: '模擬考', say: '改說「模擬考」，或同一頁先說「模擬考（驗證期）」' },
  { re: '測試期', gloss: '正式考', say: '改說「正式考」，或同一頁先說「正式考（測試期）」' },
  { re: '訓練誤差|訓練資料', gloss: '練習', say: '改說「練習題」，或同一頁先說清楚' },
  { re: '回測', gloss: '回到過去|假裝', say: '同一頁要說「假裝回到過去考試」' },
  { re: '迴歸', gloss: '公式', say: '同一頁要說「公式」' },
  { re: '標準化', gloss: '同一把尺', say: '同一頁要說「換成同一把尺」' },
  { re: '上游', gloss: '車子來的方向|後方', say: '同一頁要說「車子來的方向」' },
  { re: '相關\\s*[-−+]?\\d', gloss: '一起變', say: '同一頁要說明「一起變的程度」' },
  { re: 'GPU|CPU', gloss: '顯示卡|處理器', say: '同一頁要說「顯示卡／處理器」' },
  { re: '預測區間', gloss: '十次有八次|10 次有 8 次', say: '同一頁要說「十次有八次會落在這個範圍」' },
  // 寫法要一致（不是術語，但審查一再抓到）：畫面上的路線名「國 1 五股→台中」、連假代號「2025 春節」
  { re: '國\\d [\\u4e00-\\u9fff]{2,3}→', say: '路線名寫成「國 1 五股→台中」（國和數字之間空一格；用 rn() 轉）' },
  { re: '20\\d\\d(?:春節|清明|端午|中秋|國慶|元旦|二二八|兒童|勞動|教師|光復|雙十)', say: '連假代號年份後空一格（2025 春節）' },
];

// 5 分鐘版（?v=5）用報告用語：可以用專業術語，但同一頁要附一句解釋；
// 不能有口號句型、擬人和考試的比喻。title：只檢查標題。
export const FORMAL = [
  ...RULES.filter((r) => /記號|空一格/.test(r.say)),
  { re: '[，、：！？]', title: true, say: '標題寫成一個完整的名詞片語或一句話，不要「半句，再半句」的口號句型' },
  { re: '聽誰的|說了算|照樣|沒那麼|還比較準|學偏|摻一點|那台|這台|老實說|說穿了|關鍵在於', say: '口語、擬人，改成報告用語' },
  { re: '模擬考|正式考|考卷|考題|練習題|對答案|死背|背答案', say: '考試的比喻，改說驗證資料、測試資料、訓練資料、實際值、過度擬合' },
  { re: '猜', say: '改說「預測」' },
  { re: '(?:很|會|又|越)塞(?!車)|(?<!最)不塞(?!車)|最塞', say: '改說「順暢／壅塞／嚴重壅塞」「自由流（不塞車時）」「尖峰」' },
  { re: '比重', say: '改說「權重」' },
  { re: '自由流', gloss: '不塞車時', say: '同一頁要寫「自由流（不塞車時）」' },
  { re: '過度擬合', gloss: '只記住訓練資料|驗證誤差|驗證資料只有', say: '同一頁要說明過度擬合是什麼' },
  { re: 'MAE', gloss: '平均絕對誤差', say: '同一頁要寫「平均絕對誤差」' },
  { re: 'RMSE|MSE', gloss: '平方', say: '同一頁要說明先平方再平均、開根號' },
  { re: '偏態', gloss: '左右對稱', say: '同一頁要說明偏態係數怎麼看' },
  { re: '標準化', gloss: '統一單位|平均數', say: '同一頁要說明標準化在做什麼' },
  { re: '相關係數', gloss: '同增同減', say: '同一頁要說明相關係數怎麼看' },
  { re: 'k-means', gloss: '最近的群?中心|分群', say: '同一頁要說明 k-means 在做什麼' },
];

// 在頁面裡跑（puppeteer evaluate）：k 是第幾頁（0 起算）
export function jargonIssues(rules, k) {
  const face = [...document.querySelectorAll('#txt > .t')].map((e) => e.textContent).join('\n');
  const notes = (D.slides[k] && D.slides[k].notes) || '';
  const both = face + '\n' + notes, out = [], head = D.slides[k].id === 'cover' ? '' : [...document.querySelectorAll('#txt > .h1')].map((e) => e.textContent).join('\n');   // 封面是報告的正式名稱，不檢查句型
  for (const r of rules) {
    const re = new RegExp(r.re, r.flags || '');
    if (r.title) { if (re.test(head)) out.push(`標題「${head}」：${r.say}`); continue; }
    const where = [re.test(face) ? '畫面' : '', re.test(notes) ? '講稿' : ''].filter(Boolean);
    if (!where.length || (r.gloss && new RegExp(r.gloss).test(both))) continue;
    out.push(`術語「${(face.match(re) || notes.match(re))[0].trim()}」在${where.join('、')}：${r.say}`);
  }
  return out;
}
