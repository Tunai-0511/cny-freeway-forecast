# 走國道，幾點出門最不塞？

資料科學期末報告的原始程式碼。報告以連假返鄉為例，用高速公路 ETC 門架的逐車旅次資料，預測 8 條返鄉路線在連假每一天、每個出發時刻的小客車行車時間，
由簡到難做了查表法、複迴歸、KNN、k-means、LightGBM、LSTM、混合專家（MoE），再把多個模型的預測依情況加權混合成最終系統（M7 混合系統），
最後預測 2027 年春節幾點出門最快。

**網站：https://freeway.tun9i.com** 用一句話問任何日期、任何地點，例如「週五下班從台北回台南」，回答幾點走、走哪條、要開多久。
網站的算法和報告不同：報告是提前 4 個月猜春節，網站是把過去同一種日子的實際車速重開一遍，取中間那趟，細節見 `web-next/README.md`。

**影片：** 45 秒，介紹網站怎麼用；模型和訓練過程請看簡報和報告。GitHub 的播放器預設是靜音，要聽配樂請點一下喇叭。

https://github.com/user-attachments/assets/3055242f-6a6b-4507-bf4b-9e57fdfc3316

這裡放的是壓縮過的版本，畫質最好的原檔（45 MB）[在這裡下載](https://github.com/Tunai-0511/cny-freeway-forecast/releases/download/demo-video/freeway-demo.mp4)，說明在 [Releases](https://github.com/Tunai-0511/cny-freeway-forecast/releases/tag/demo-video)。
配樂："Inspired" Kevin MacLeod (incompetech.com)，以 [CC BY 4.0](http://creativecommons.org/licenses/by/4.0/) 授權，配合影片長度剪接過。

## 資料夾

| 資料夾 | 內容 |
|---|---|
| `pipeline/`、`experiments/`、`results/`、`figures/`、`report/` | 期末報告：下載資料、訓練、評估、報告檔 |
| `deck/` | 簡報 |
| `web-next/`、`anytrip/`、`deploy/` | 現在的網站：網頁、算法（Python 版和回測）、打包上線 |
| `web/` | 舊網站，只有 2027 春節的 8 條路線，已經下線 |

## 資料來源

- 交通部高速公路局「交通資料庫」：TDCS 各類車種旅次路徑原始資料（M06A），2021-06-22～2026-10-05
- 行政院人事行政總處：中華民國政府行政機關辦公日曆表（政府資料開放平臺 dataset 14718）
- `raw/special_days.csv`：颱風、豪雨停班停課日（整理自各颱風的維基百科條目與新聞報導，並用全路網車流量核對）
- `raw/dem/`：網站地圖的地形高度，AWS Open Data 的 Terrain Tiles（陸地多為 SRTM，海底 ETOPO1）

壓縮檔不含資料本身（彙整後約 2.3 GB），可以用 `s1_etl.py` 重新下載。

## 環境

Python 3.12，套件版本見 `requirements.txt`。PyTorch 請依自己的 CUDA 版本安裝（我們用 CUDA 13 的 aarch64 版）。
LSTM 和混合專家在 GPU 上訓練，沒有 GPU 時會自動改用 CPU（會慢幾倍），LSTM 的 CPU／GPU 計時就只計 CPU，報告也跟著寫成用 CPU；
LightGBM 的 GPU 計時要有支援 OpenCL 的 LightGBM，跑不起來只記下錯誤，報告略過那一句。其他模型都用 CPU。

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

報告的圖用 Noto Sans CJK TC 字型。Ubuntu：`sudo apt install fonts-noto-cjk`；Mac、Windows：從
https://github.com/notofonts/noto-cjk 的 `Sans/OTF/TraditionalChinese/` 下載 `NotoSansCJKtc-Regular.otf` 與 `NotoSansCJKtc-Bold.otf` 安裝
（Google Fonts 的 Noto Sans TC 字型名稱不同，不能代替），裝好後刪掉 matplotlib 的字型快取資料夾（位置用 `matplotlib.get_cachedir()` 查）。
沒有這個字型，`f1_figures.py` 會停下來提醒，不會畫出中文變成方框的圖。

簡報要用 Node.js 22.12 以上與 Chrome（或 Chromium）輸出圖片，第一次先在 `deck/` 裡跑 `npm install`。
瀏覽器裝在一般位置（Mac 的 /Applications、Linux 的 /usr/bin 或 snap、Windows 的 Program Files）會自動找到；
裝在別處就用環境變數指定，例如 `CHROME=/opt/google/chrome/chrome bash pipeline/run_all.sh`。

## 執行

```bash
mkdir -p logs
.venv/bin/python -I pipeline/s1_etl.py 20210622 20261005 | tee -a logs/etl.log   # 下載並彙整 1,932 天的 M06A（約 3 小時）
bash pipeline/run_all.sh                    # 其餘全部：目標值、模型、評估、圖、報告、簡報
```

每天的旅次筆數只印在 `s1_etl.py` 的輸出裡，報告 2.1 節的旅次統計由 `r0_numbers.py` 從 `logs/etl.log` 讀，所以 `s1_etl.py` 那一行要用 `tee -a` 存下來。
中斷了就重跑同一行：已處理的日子會跳過，新的紀錄接在後面。

| 程式 | 做什麼 |
|---|---|
| `s1_etl.py` | 逐日下載 M06A，彙整成相鄰門架的路段時間、門架通過量、直達旅次三張表 |
| `s2_calendar.py` | 下載辦公日曆，標出連假、連假第幾天、距初一幾天 |
| `s3_aggregate.py` | 直達旅次（真的從起點開到終點的車）的逐小時統計，用來驗證接力法 |
| `s4_quality.py` | 日層級品質旗標：颱風等全線車流異常低、疫情三級警戒 |
| `s5_relay.py` | 路段接力法：每條路線每 15 分鐘出發的行車時間（預測目標） |
| `s6_dataset.py` | 模型資料表、不塞時間、參考水準、滾動原點回測切分 |
| `features.py`、`backtest.py` | 共用特徵、回測框架（每個連假只用 119 天以前的資料訓練） |
| `common.py` | 共用設定：資料路徑、8 條路線的起訖門架（含新舊代碼）、國 5 北上延伸到羅東的目標起點、圖表用的中文名稱 |
| `m0_baselines.py`～`m6_moe.py` | 各模型；`tune` 只看驗證期、`test` 設定都定案後才跑測試期（國 5 北上起點改到羅東之後，全部模型照同樣方法重調、重跑過一輪，理由與經過見報告）、`forecast` 預測 2027 春節（LightGBM、LSTM 另有 CPU／GPU 計時比較的步驟，順序見 `run_all.sh`） |
| `m7_hybrid.py` | 混合系統（最終系統）：依查表事前預測的塞車程度分三種情況，每種情況一組只用驗證期決定的權重；驗證分數用巢狀留一連假；測試期只評過一次 |
| `e1_evaluate.py` | 評分、逐連假配對比較、決策指標、預測區間、前三名平均；記下最終系統與原本規則（驗證期 MAE 最小）會選的單一模型 |
| `e2_fitcheck.py` | 欠擬合／過擬合檢查：只用驗證期，看訓練誤差與驗證誤差隨模型複雜度的變化 |
| `r1_forecast.py` | 2027 春節每條路線每天的出發時刻建議 |
| `f1_figures.py` | 全部的圖 |
| `r0_numbers.py` | 報告與簡報用到的數字大多收進 `results/numbers.json`；少數由 `w1_report.py`、`deck/build_data.py` 直接讀 `data/`、`results/` 的檔（例如 5.3 節 KNN 的例子、2027 逐時預測） |
| `r2_detail.py` | 逐步說明用的細節數字 → `results/detail.json`：每一步剩幾筆、路線之間的相關、一個例子從原始紀錄算到預測；和正式預測對不上就停下。5 分鐘簡報第 6 頁用它的路線相關 |
| `f2_detail.py`、`w1_detail.py`、`omml.py` | 報告「逐步說明」用的圖（`figures/det_*.png`）、那幾節的內文、Word 的數學式 |
| `w1_report.py`、`w2_slides.py`、`w3_package.py` | 產生 Word 報告（目錄頁碼用 LibreOffice 和 pdftotext 算）、簡報 pptx（把 `deck/` 每頁的 PNG 包起來，講稿放備註）、這個壓縮檔 |
| `deck/` | 簡報本體：網頁簡報，手繪裝飾用 p5.brush，圖表用 SVG 照數值畫；用法見 `deck/README.md` |
| `check_gates.py` | 檢查門架改編（每條路線每天的車數突然變 0 或掉一半的日期）；不在 `run_all.sh` 裡，ETL 之後另外跑 |
| `experiments/hybrid_design/` | 混合系統的設計實驗：比較四類混合方法（只用驗證期），`make_summary.py` 把存好的結果整理成報告 5.9 節用的 summary.json（讀 m7 的結果，`run_all.sh` 排在 m7 之後）；`run_all.sh` 不重跑四類方法，要重跑先照該資料夾的 README 改路徑 |
