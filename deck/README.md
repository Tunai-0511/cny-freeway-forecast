# 簡報（deck/）

網頁簡報：1920×1080 的一頁一頁，手繪的部分（路面、右上角的段落指示牌、情報板、標註圈）用 p5.brush 畫，
**圖表一律用 SVG 照數值精準畫**（`src/charts.js`），數字全部從 `src/data.js` 讀，不寫死。

## 檔案

| 檔案 | 做什麼 |
|---|---|
| `build_data.py` | 把 `results/numbers.json`、2027 逐時預測、幾張圖要用的原始序列整理成 `src/data.js` |
| `author.js` | 封面的姓名、學號（空著就顯示黃底「請填寫」） |
| `src/labels.js` | 簡報用的白話模型名稱（例如「決策樹（LightGBM）」）；報告和 `figures/` 的圖仍用 `pipeline/common.py` 的 MODEL_LABEL |
| `src/core.js`、`src/kit.js` | p5.brush 的筆刷與手繪零件 |
| `src/road.js` | 5 分鐘版共用的零件：柏油路面、底部那條路、小車、情報板（點陣字）、綠色指示牌 |
| `build_art.py`、`img/`、`src/art.js` | 5 分鐘版的插圖：GPT 生成的車、門架、封面遠景，去背、縮圖後放這裡；原圖和提示詞不在 repo |
| `build_font.py`、`fonts/` | 5 分鐘版的字型：從原檔挑出用得到的字，做成 `ChironGoRoundTC-deck.woff` |
| `src/charts.js` | SVG 圖表零件：軸、格線、折線、區間帶、長條、圖例 |
| `src/deck.js` | 翻頁引擎（鍵盤、逐格輸出用的 `renderAt`） |
| `src/slides/*.js` | 各頁：`s01_intro` 封面、問題、資料來源、接力法、回測，`s02_eda` 探索，`s03_models` 模型、有沒有死背答案、混合專家、混合系統、運算成本，`s03b_results` 預測準不準與決策樹看什麼，`s04_2027` 預測，`s05_end` 限制與結論，`s_answer` 「幾點出門」頁的共用版型，`s_how` 從頭到尾怎麼做的四頁（前處理 6 步、換成幾成、一題練習題、2027 怎麼預測；原始檔大小由 `pipeline/s1_size.py` 向伺服器查詢） |
| `src/slides/flow.js` | **頁序只在這裡定**：五段（做什麼 → 資料來源 → 用什麼模型訓練 → 視覺化圖表 → 結論）各有哪些頁、第 2 頁的路線牌（目錄）和各段開頭的門架牌；每頁右上角的段落也由這裡決定 |
| `tools/shot.mjs` | 每頁完成畫面 → `out/slides/NN.png`；同時做版面檢查（文字重疊、超出畫面、標題壓到指示牌、字太小）和術語檢查 |
| `tools/jargon.mjs` | 術語檢查的清單：聽眾沒學過統計，畫面和講稿不能有沒解釋的術語（例如 MAE、信賴區間），有的話 `shot.mjs` 以代碼 1 結束 |
| `tools/notes.mjs` | 講稿 → `講稿.md`、`out/notes.js`、`out/notes.json`，並放好 `out/播放.html` |
| `tools/anim.mjs` | 每頁「畫出來」的動畫 → `out/anim/NN.mp4`（要 ffmpeg；可省略，播放頁沒有動畫就直接顯示圖） |
| `tools/scan.mjs` | 檢查動畫中途有沒有殘影 |
| `tools/chrome.mjs` | 上面幾支工具共用：找 Chrome／Chromium 的執行檔（環境變數 `CHROME` 優先） |

## 用法

要 Node.js 22.12 以上與 Chrome（或 Chromium）。瀏覽器裝在一般位置會自動找到；裝在別處就在指令前面加 `CHROME=瀏覽器執行檔的完整路徑`，例如 `CHROME=/opt/google/chrome/chrome node tools/shot.mjs`。

```bash
npm install                                  # 第一次
(cd .. && .venv/bin/python -I deck/build_data.py)   # 分析重跑過才需要
node tools/shot.mjs                          # 全部頁（預設 3024×1701）；SCALE=1 node tools/shot.mjs 3 5 只輸出第 3、5 頁
node tools/notes.mjs
node tools/anim.mjs                          # 可選
```

開 `index.html` 直接看（→／空白下一頁、← 上一頁、F 全螢幕）；上台用 `out/播放.html`（N 顯示講稿）。
交件的 pptx 由 `pipeline/w2_slides.py` 把 `out/slides/` 的 PNG 一頁一張包起來，講稿放備註。

**5 分鐘版**（上台只有 5 分鐘時用，17 頁）：頁序在 `flow.js` 的 `SHORT`，講稿是各頁的 `short`；看網頁開 `index.html?v=5`。
`V=5 node tools/shot.mjs`、`V=5 node tools/notes.mjs` 輸出到 `out5/`（上台開 `out5/播放.html`）和 `講稿_5分鐘.md`，`.venv/bin/python -I pipeline/w2_slides.py 5` → `report/走國道幾點出門最不塞_簡報_5分鐘.pptx`。交 PDF 用 `V=5 node tools/shot.mjs --pdf` → `report/走國道幾點出門最不塞_簡報_5分鐘.pdf`（背景是圖，文字和圖表是向量，可以放大、搜尋；不含講稿）。完整版的 `out/` 不受影響。
改了文字、用到新的字，先跑 `.venv/bin/python -I deck/build_font.py` 重做字型；漏跑的話 `shot.mjs` 會列出缺哪些字。

字型：5 分鐘版用昭源環方（Chiron GoRound TC，SIL OFL），字型檔跟著 repo，在哪台電腦輸出都一樣；原檔 51 MB 不在 repo，來源和放的位置寫在 `build_font.py`。
完整版的手寫字是 Hannotate TC（macOS 內建，只在 Mac 上有），沒有就退回粉圓。粉圓（Huninn，SIL OFL）請從
https://github.com/justfont/Huninn 下載 `Huninn-Regular.ttf` 放在 `fonts/`；壓縮檔不附這兩套。

## 5 分鐘版的版面（src/slides/s5.js）

- 17 頁是另外寫的，只在 `?v=5` 定義；和完整版同 id 的頁以後定義的為準，完整版不受影響。
- 路面就是圖表：行車過程、時段、測試結果都畫在柏油路上，位置和長度照數值算。同一個東西整份同一個樣子：情報板的琥珀色字＝預測，紅字＝重點數字，綠牌＝地點或步驟，載行李的綠車＝主角。
- 每頁底部是同一條路（車停在目前講到的那一段），左右兩頁接得起來，所以 `播放.html` 和 pptx 換頁都是整頁往左推。改底部的路要維持虛線週期 160 px，不然接縫會斷。
- 一頁只講一件事；大標 100 px 以上、內文 24 px 以上、出處 17 px 以上（`shot.mjs` 會擋）。
- 第 2 頁的「一趟車」資料在 `src/trip.js`，用 `python -I deck/build_trip.py` 從 `data/segment` 重算；分鐘數和 `data.js` 對不上會直接停。
- 用語：這一版用報告用語（驗證資料、平均絕對誤差、權重、過度擬合、自由流），同一頁附一句解釋。標題寫成完整的名詞片語，不用「半句，再半句」的口號，也不用考試的比喻；`tools/jargon.mjs` 的 `FORMAL` 會擋。完整版仍照原本的白話規則。
- 顏色一套：順暢（綠）、壅塞（橘，行車時間達自由流的 1.3 倍以上）、嚴重壅塞（紅，2 倍以上）；第 2 頁的時速門檻也由這兩個倍數換算。
- 頁序：封面、問題、原始資料的彙整與清理、對數轉換與標準化、前後兩年的相關分析、路線之間的相關分析、k-means 分群、五種模型的公式、五個模型各一頁（查表法、複迴歸、KNN、k-means、LightGBM）、訓練與過度擬合、加權平均、誤差指標、結尾（QR code）。前處理各頁的數字由 `build_data.py` 的 `prep_figs()` 算，誤差指標由 `errors()` 算，都從樣本表和測試預測重算，不手打。
- 第 3 頁要讓人看懂樣本數怎麼來：一根長條＝一筆樣本（某路線、某天、某整點出發的行車時間），24 × 天數 × 路線數，再扣缺值和異常值。範例由 `sample_example()` 從路段資料重算，和樣本表對不上就停。
- 「幾倍」一律寫成「不塞車時的幾倍」，自由流只在公式的符號說明出現（`tools/jargon.mjs` 會擋「自由流的倍數」）。第 4、5 頁用第 2 頁那個時段（初四 16 時台中→五股）示範怎麼算、怎麼跟去年比，資料在 `prep_figs()` 的 `pair.ex`。
- 第 4～7 頁只放實際用過的前處理和分析：對數轉換（附轉換前後的偏態係數）、標準化（附 KNN 的驗證誤差比較）、去年和今年的相關係數、8 條路線之間的相關係數、k-means 分群（K 由驗證誤差選）。
- 第 6 頁的相關係數和「最壅塞的 10% 日子重疊幾成」由 `pipeline/r2_detail.py` 的 `route_corr()` 算，和報告 2.4.4 節同一份；用藍色是因為綠、橘、紅只給路況。三組的說法（同方向最高、國 5 的星期不同、連假頭尾方向相反）和資料不符時，頁面會在主控台報錯。
- 第 8 頁：五種模型的預測公式、符號說明、設定、驗證和測試的平均絕對誤差（`MAE5()`，從 `eval.json` 讀，紅字是最低），和同一個時段（和第 15 頁的例子相同）各自預測幾分鐘。符號全部頁一致：y、ŷ 是取對數後的值，T、T̂ 是分鐘；程式的設定變了 `s5.js` 會報錯。
- 第 9～13 頁：五個模型各一頁，格式相同（公式、做法的圖、同一個範例怎麼算出來、該模型的誤差）。模型的限制不放在畫面上，寫在書面報告。資料由 `build_data.py` 的 `model_steps()` 照公式重算，和 `data/preds` 存的預測差超過 0.01 分鐘就停止；群的名稱、樹的條件、特徵名稱寫在 `s5.js`，資料變了會報錯。
- 第 14 頁左下是五種模型各自防止過度擬合的做法；右邊四張小圖是訓練誤差和驗證誤差（`e2_fitcheck.py` → `fitcheck.json`），一律往右越複雜，縱軸都涵蓋 4.5 分鐘。只轉一個旋鈕、其他設定固定；第 7 頁的三個 K 也用同一組，兩頁數字才會一樣。查表法沒有旋鈕，所以沒有圖。
- 第 15 頁：五種模型（查表法、複迴歸、KNN、k-means、LightGBM）的加權平均。照歷史中位數分順暢、車多、壅塞，各用 6 個驗證連假求一組誤差最小的權重，再把 55% 固定給單獨誤差最低的模型。數字由 `mix_rule()` 從 `results/params/HYB.json` 和驗證資料的預測重算，對不上就停。最下面的算式寫到小數一位，照畫面上的數字驗算要對得起來。沒用上的模型不列；成員或權重變了，頁面會在主控台報錯。
- 第 16 頁列本系統在測試資料的 MAE、RMSE、MAPE，分全部和壅塞時段，各附公式和一句解釋。不放和查表法的比較，那部分在書面報告裡；因此這一頁不能寫「比其他方法準」（測試資料上，查表法和複迴歸的 RMSE 比本系統低）。
- 第 17 頁：和封面同一座門架，掛兩個 QR code（GitHub 專案、YouTube 影片）。格子資料在 `src/qr.js`，頁面上印的網址也從那裡讀；指示牌和網站的網址可以點開（該頁的 `links`，PDF 是網頁連結，pptx 由 `w2_slides.py` 蓋透明的方塊）；換網址要照檔案開頭的指令重算，再用手機掃過。四周留白 4 格不能縮。
- 插圖（`Rd.img`、`Rd.car`、`Rd.rear`）只當裝飾，圖裡不放文字和數字；情報板、指示牌、路況色帶、圖表仍由程式照資料畫。換圖：把新的去背 PNG 放進原圖資料夾，重跑 `build_art.py 原圖資料夾`。
- Linux 上截圖要用軟體 WebGL（`tools/chrome.mjs` 的 `GL_ARGS`），Chromium 159 起不加會畫不出路面。
