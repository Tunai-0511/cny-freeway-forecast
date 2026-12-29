#!/usr/bin/env bash
# 從「已彙整好的每日資料」重跑全部分析、圖、報告與簡報。
# 第一步 s1_etl.py（下載並彙整 1,932 天的 M06A，約 3 小時、需要約 3 GB 硬碟）要另外先跑，
# 輸出要存進 logs/etl.log（每天的旅次筆數只記在這裡，r0_numbers.py 會讀）：
#   mkdir -p logs && .venv/bin/python -I pipeline/s1_etl.py 20210622 20261005 | tee -a logs/etl.log
set -euo pipefail
cd "$(dirname "$0")/.."
# 少了 ETL 的紀錄，r0_numbers.py 要等模型全部跑完才會停，所以一開始就先檢查
grep -qE '^[0-9]{8} [0-9,]+ 筆旅次' logs/etl.log 2>/dev/null || {
  echo "logs/etl.log 不存在或裡面沒有每天的旅次筆數：先照 README 跑 s1_etl.py，輸出用 tee 存進 logs/etl.log。" >&2
  echo "（已經處理過的日子重跑不會再印筆數；要補記，得先刪掉 data/corridor、data/segment、data/volume 裡那些天的檔案再跑。）" >&2
  exit 1
}
# 執行緒上限要在 numpy／sklearn／torch 載入前就設好（它們載入時就決定開幾條執行緒），所以在這裡統一匯出
export OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8
PY=".venv/bin/python -I"
$PY pipeline/s2_calendar.py          # 辦公日曆 → 連假、第幾天、距初一幾天
$PY pipeline/s3_aggregate.py         # 直達旅次的逐小時統計（驗證接力法用）
$PY pipeline/s4_quality.py           # 日層級品質旗標（颱風等車流異常低、疫情三級）
$PY pipeline/s5_relay.py             # 路段接力法 → 預測目標
$PY pipeline/s6_dataset.py           # 模型資料表、回測切分
for s in valid test forecast; do $PY pipeline/m0_baselines.py "$s"; done
# 每個模型：tune 只看驗證期選參數 → test 測試期只跑一次 → forecast 2027 春節
for m in m1_ridge m2_knn m3_kmeans; do
  for mode in tune test forecast; do $PY "pipeline/$m.py" "$mode"; done
done
$PY pipeline/m3_kmeans.py demo       # 特徵縮放示範
# LightGBM（CPU）：tune 含收尾；forecast 另外寫特徵重要度與 2027 的 SHAP；gpu 是 CPU／GPU 計時比較
for mode in tune test forecast gpu; do $PY pipeline/m4_lgbm.py "$mode"; done
# LSTM（GPU）：tune 分 4 階、同一階的設定同時跑；finalize 選定設定並做 CPU／GPU 計時
for mode in tune finalize test forecast; do $PY pipeline/m5_lstm.py "$mode"; done
$PY pipeline/m5_lstm.py fixcheck     # 修正實驗（只用驗證期）：拿掉 7 個認得連假的特徵、早停改看完整連假，和正式版比
# 混合專家（GPU）：forecast 另外寫各專家的平均輸出與成員組成 M6_moe_experts.json
for mode in tune test forecast; do $PY pipeline/m6_moe.py "$mode"; done
$PY pipeline/m6_moe.py fixcheck      # 修正實驗（只用驗證期）：同上，另比 3、6 位專家
$PY pipeline/m7_hybrid.py           # 混合系統：多個模型依情況加權（權重只用驗證期決定，驗證分數用巢狀留一連假）
$PY experiments/hybrid_design/make_summary.py   # 混合系統設計比較的數字 → summary.json（讀 m7 的 HYB.json，報告 5.9 節）
$PY pipeline/e1_evaluate.py          # 評分、配對比較、決策指標、預測區間、前三名平均、選最終模型
$PY pipeline/e2_fitcheck.py          # 有沒有欠擬合／過擬合（只用驗證期）：複雜度旋鈕 × 訓練／驗證誤差、種子、選模穩定度
$PY pipeline/r1_forecast.py          # 2027 春節的出發時刻建議
$PY pipeline/f1_figures.py all       # 全部的圖
$PY pipeline/r0_numbers.py           # 報告用的數字 → results/numbers.json
$PY experiments/hybrid_design/rolling_weights.py   # 事後檢查：換一批連假決定混合系統的權重（報告 6.1.3 節）→ results/eval/rolling_weights.json
$PY pipeline/r2_detail.py links      # 報告逐步說明用的數字（重新訓練例子那一折，並核對和正式預測相同）→ results/detail.json
$PY pipeline/f2_detail.py            # 逐步說明用的圖（det_*.png）
$PY pipeline/w1_report.py            # Word 報告（要用 LibreOffice 算目錄頁碼）
$PY deck/build_data.py              # 簡報用的資料 → deck/src/data.js
(cd deck && node tools/shot.mjs && node tools/notes.mjs)   # 簡報每頁 PNG（含版面檢查）、講稿、播放頁
$PY pipeline/w2_slides.py            # PNG 一頁一張包成 pptx（講稿放備註）
$PY pipeline/w3_package.py           # 原始程式碼壓縮檔
