# 前端：春節返鄉，幾點出門？

2027 春節（2/1–2/13）國道 8 條路線逐時預測的立體時刻表。設計規格見 `DESIGN.md`。

## 打開
瀏覽器不讓 `file://` 載入 ES module，要用本機伺服器：

```bash
cd ~/ds-final-v2/web && python3 -m http.server 8766
```

再開 http://localhost:8766 。網址可以帶狀態，例如 `?r=N1_TPE_KHH&d=2027-02-05&h=10`（路線、日期、出發時刻）。

## 檔案
- `index.html`、`style.css`、`app.js`：頁面本體（three.js 0.180，放在 `vendor/`，不連外網）。
- `data.js`：由 `build_web_data.py` 產生，不要手改。預測或成績重跑後執行 `.venv/bin/python web/build_web_data.py`。
- `fonts/Huninn-Regular.ttf`：粉圓，和簡報同一套。
- `tools/shot.mjs`：用 headless Chrome 截 1440／768／390 三種寬度，自評用。
  `node web/tools/shot.mjs <輸出資料夾> [網址查詢字串] [1440,768,390]`；加 `OPEN=1` 會順便截手機抽屜打開的樣子，`REDUCE=1` 模擬「減少動態效果」。

## 數字從哪裡來
全部來自 `results/forecast/`（逐時預測、每日建議）和 `results/numbers.json`（正式考成績），頁面上不寫死任何數字。
句子裡的差值（多開幾分鐘）用四捨五入後的分鐘相減，和同一句的其他數字對得起來。
