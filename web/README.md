# 前端：春節返鄉，幾點出門？

2027 春節（2/1–2/13）國道 8 條路線逐時預測的互動逐時表（平面版）。設計規格見 `DESIGN.md`。
3D 桌上模型版移到 `../video/diorama/`，只給系統介紹影片用。

## 打開
瀏覽器不讓 `file://` 載入 module 腳本，要用本機伺服器：

```bash
cd ~/ds-final-v2/web && python3 -m http.server 8766
```

再開 http://localhost:8766 。網址可以帶狀態，例如 `?r=N1_TPE_KHH&d=2027-02-05&h=10`（路線、日期、出發時刻）；加 `tips=0` 不跳「三件事先知道」。

## 上線
網址 https://freeway.tun9i.com （Cloudflare Worker `tun9i-freeway`，免費方案）。部署設定在 `../deploy/`：

```bash
cd ~/ds-final-v2/deploy && npm run deploy
```

`build.sh` 把這裡的檔案複製到 `deploy/dist/`，字型只留頁面用得到的字（4.5 MB → 約 200 KB），檔名帶內容雜湊，換字就換網址。改了 `web/` 之後重跑上面那行就會更新。
本機先看上線版：`npm run preview`（http://localhost:8787，加 `-- --port 8790` 換埠）。這台 Spark 的 wrangler 已登入；登入過期時跑 `npx wrangler login`，要你本人在瀏覽器按允許。

### 說說你的行程（Claude）
`deploy/worker.js` 的 `/api/plan` 把一句話交給 Claude Haiku 5.5（`deploy/ai.js`），只回路線、日子、時段這幾個欄位；網頁再用 `plan.js` 查預測表挑時間，AI 不提供數字。
- 金鑰不進程式碼也不進 git。本機預覽：`bash deploy/tools/set-key.sh` 貼上，會先問 Anthropic 這把能不能用，能用才存進 `deploy/.dev.vars`（已在 `.gitignore`）；換了金鑰要重開 `npm run preview`。正式站：`bash deploy/tools/push-key.sh` 把 `.dev.vars` 裡那把設成 Worker 的 secret（等於 `npx wrangler secret put ANTHROPIC_API_KEY`，但不用再貼）。
- 沒設金鑰、Claude 出錯、或問太多次時，網頁改用 `plan.js` 的關鍵字比對，功能照常。
- 次數限制在 `wrangler.jsonc` 的 `ratelimits`：每個 IP 每分鐘 6 次、全站每分鐘 60 次（各機房分開算，不精確）。花費的硬上限請在 Anthropic Console 的 Limits 設每月上限。
- 花費：說明文字約 2,300 token、有快取（5 分鐘內再問就讀快取）。讀到快取每次約 US$0.0001，快取過期重寫約 US$0.0003。
- 測試：`node web/tools/test-plan.mjs`（關鍵字比對＋查表，不花錢）；`node deploy/tools/try-ai.mjs`（真的問 Claude，要先 `npm run preview -- --port 8790`；本機預覽的 `/api/plan` 會多回 token 用量和錯誤原因）。測試句在 `deploy/tools/ai-cases.mjs`，`HOLD` 那組是調 prompt 時沒看過的，不要拿來調。比對方式在 `deploy/tools/score.mjs`：出發時段比實際會挑的鐘點，「18 點以後」和「18–23 時」算一樣。
- 2026-12-11 結果：24 句全對（一般 12、難的 4、沒看過的 8），24 次共 US$0.0024，等待中位數 1.7 秒、最慢 3.8 秒。第一版說明有 3 句把「晚上十點前到」的「晚上」、「下午以後」誤當出發時段，補了兩條規則後修好。

## 檔案
- `index.html`、`style.css`、`app.js`：頁面本體，沒有任何外部套件；唯一的連線是送「說說你的行程」那句話到同網站的 `/api/plan`。
- `plan.js`：一句話拆成的需求 → 從預測表挑出發時間；也有 AI 不能用時的關鍵字比對。
- `map.js`：台灣地圖的幾何，由 `build_map.py` 產生，不要手改。來源在 `raw/map/`：內政部縣市界（taiwan-atlas 2021.9.20，MIT）、高公局 `ETag.xml`（門架位置）和 `SectionShape.xml`（路段形狀），2026-12-11 下載。重跑：`.venv/bin/python web/build_map.py`。
- `data.js`：由 `build_web_data.py` 產生，不要手改。預測或成績重跑後執行 `.venv/bin/python web/build_web_data.py`。
- `fonts/Huninn-Regular.ttf`：粉圓，和簡報同一套。
- `tools/shot.mjs`：用 headless Chrome 截 1440／768／390 三種寬度，自評用。
  `node web/tools/shot.mjs <輸出資料夾> [網址查詢字串] [1440,768,390]`；加 `OPEN=1` 會順便截手機抽屜打開的樣子，`REDUCE=1` 模擬「減少動態效果」。
- `screens/`：目前這一版的截圖。

## 數字從哪裡來
全部來自 `results/forecast/`（逐時預測、每日建議）和 `results/numbers.json`（正式考成績），頁面上不寫死任何數字。
句子裡的差值（多開幾分鐘）用四捨五入後的分鐘相減，和同一句的其他數字對得起來。
