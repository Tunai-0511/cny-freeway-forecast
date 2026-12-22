/* 簡報用的白話模型名稱：聽眾沒學過機器學習，先講它在做什麼，括號裡才是正式名稱。
 * 報告和 figures/ 的圖仍用 pipeline/common.py 的 MODEL_LABEL（含 B0、M4 這類代號）；第 15 頁「模型」會把代號和這裡的名稱對起來。
 * 這支要在 data.js 之後、各頁之前載入（index.html）。 */
(function () {
  window.N.deck.texts.labels = {
    B0_weekday: '照平常星期幾',
    B1_lookup_naive: '查表：照連假第幾天',
    B1_lookup: '查表：照農曆',
    B1_lookup_norm: '查表＋今年路況',
    M1a_ols_main: '一條公式（複迴歸）',
    M1b_ridge: '分時段公式（Ridge）',
    M2_knn: '找相似日（KNN）',
    M3_kmeans: '先分型再猜（k-means）',
    M4_lgbm: '決策樹（LightGBM）',
    M5_lstm: '神經網路（LSTM）',
    M6_moe: '專家分工（MoE）',
    ENS: '前三名平均',
    HYB: '混合系統',
  };
  window.N.deck.texts.codes = {   // 報告裡的代號，只在模型頁小字標出來，方便對照報告
    B0_weekday: 'B0', B1_lookup_naive: 'B1', B1_lookup: 'B1', B1_lookup_norm: 'B1', M1a_ols_main: 'M1a', M1b_ridge: 'M1b',
    M2_knn: 'M2', M3_kmeans: 'M3', M4_lgbm: 'M4', M5_lstm: 'M5', M6_moe: 'M6', ENS: 'ENS', HYB: 'M7',
  };
})();
