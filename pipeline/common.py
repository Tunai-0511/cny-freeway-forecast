"""共用設定：路徑、返鄉路線的檢查門架。

門架代碼的讀法：01F1774S ＝ 國道 1 號（01F）、里程 177.4 公里、南向（S）。
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "raw"            # 原始 tar.gz（處理完就刪，可以重新下載）
DATA = ROOT / "data"          # 每日彙整後的 parquet
RESULTS = ROOT / "results"
FIGURES = ROOT / "figures"

M06A_URL = "https://tisvcloud.freeway.gov.tw/history/TDCS/M06A/M06A_{d}.tar.gz"
FIRST_DAY = "20210622"        # 高公局歷史資料庫最早一天

# 返鄉路線：(代號, 中文名, 起點門架, 終點門架)
# 南向＝返鄉，北向＝收假。門架代碼會改編（五股北向 2021 年是 01F0339N，後來改成 01F0340N），
# 同一個檢查點有多個代碼時用「|」分隔。
CORRIDORS = [
    ("N1_TPE_TXG", "國1 五股→台中", "01F0339S", "01F1774S"),
    ("N1_TPE_KHH", "國1 五股→高雄", "01F0339S", "01F3640S"),
    ("N3_TPE_TXG", "國3 土城→霧峰", "03F0447S", "03F2100S"),
    ("N5_TPE_ILA", "國5 南港→頭城", "05F0000S", "05F0309S"),
    ("N1_TXG_TPE", "國1 台中→五股", "01F1774N", "01F0339N|01F0340N"),
    ("N1_KHH_TPE", "國1 高雄→五股", "01F3640N", "01F0339N|01F0340N"),
    ("N3_TXG_TPE", "國3 霧峰→土城", "03F2100N", "03F0447N"),
    ("N5_ILA_TPE", "國5 頭城→南港", "05F0309N", "05F0001N"),
]

# 模型目標（s5 路段接力法）的起訖門架：多數路線跟上面的檢查門架相同。
# 國5 北上（收假）的回堵常越過頭城往宜蘭、羅東延伸：頭城以南 12.9 公里那段，連假收假日中午平均要 17～26 分
# （不塞約 8 分），頭城門架在隊伍中間、量不到隊尾。接力法不需要真的有車走完全程，所以起點往南移到
# 05F0438N（羅東—宜蘭(南)交流道之間）。南下頭城以南不會塞（連假首日、春節都跟平常一樣約 8 分），終點維持頭城。
TARGET_SPAN = {code: (a.split("|")[0], b) for code, _, a, b in CORRIDORS}
TARGET_SPAN["N5_ILA_TPE"] = ("05F0438N", "05F0001N")
TARGET_NAME = {code: name for code, name, *_ in CORRIDORS} | {"N5_ILA_TPE": "國5 羅東→南港"}
KEYDAY_CODES = ("N1_TPE_TXG", "N1_TXG_TPE", "N5_TPE_ILA", "N5_ILA_TPE")   # 圖 17（2027 重點日）的四條路線：每條畫第四章歷年平均最塞的那一天

# 報告、圖表用的模型名稱（e1_evaluate.ORDER 的順序）
MODEL_LABEL = {"B0_weekday": "B0 照平常星期幾", "B1_lookup_naive": "B1 查表（連假第幾天）", "B1_lookup": "B1 查表（農曆對齊）",
               "B1_lookup_norm": "B1 查表＋水準校正", "M1a_ols_main": "M1a 主效應複迴歸", "M1b_ridge": "M1b 分時段 Ridge",
               "M2_knn": "M2 KNN", "M3_kmeans": "M3 k-means＋分類", "M4_lgbm": "M4 LightGBM", "M5_lstm": "M5 LSTM",
               "M6_moe": "M6 混合專家 MoE", "ENS": "前三名平均",
               "HYB": "M7 混合系統"}

# 特徵的中文名稱（圖與報告用）。定義見 features.day_frame 與 m4_lgbm.design。
FEATURE_LABEL = {
    "is_off": "放假日", "wd_sin": "星期（週期編碼 sin）", "wd_cos": "星期（週期編碼 cos）",
    "is_mon": "週一", "is_fri": "週五", "is_sat": "週六", "is_sun": "週日",
    "in_win": "在連假前後窗口內", "in_hol": "連假期間", "is_pre": "連假前幾天", "is_post": "收假後幾天",
    "is_last": "連假最後一天", "is_first": "連假第一天",
    "rel_start_c": "距連假第一天幾天", "rel_end_c": "距連假最後一天幾天", "hol_len_c": "連假長度",
    "hol_day_frac": "連假進行到幾成", "cny": "春節", "cny_core": "春節（最後一天以前）",
    "fest_off_c": "距初一幾天", "fest_day_c": "初一是連假第幾天", "qingming": "清明連假",
    "to_next_c": "距下一個假日幾天", "from_prev_c": "距上一個假日幾天", "next_len_c": "下一段假期長度",
    "prev_len_c": "上一段假期長度", "makeup": "補班日", "worker_off": "只有勞工放假",
    "single_hol": "單日放假", "near_single": "單日假前後", "ref_mid_log": "近期平常路況水準",
    "doy_sin": "一年中的第幾天（sin）", "doy_cos": "一年中的第幾天（cos）",
    "h_sin": "出發時刻（sin）", "h_cos": "出發時刻（cos）", "h_sin2": "出發時刻（sin 2倍頻）", "h_cos2": "出發時刻（cos 2倍頻）",
    "hour": "出發時刻", "y_ref": "平常同時段水準", "corridor": "路線", "pos_key": "連假位置鍵",
    "is_south": "南下", "length_km": "路線長度", "base": "查表值", "base_lift": "查表值－平常水準",
}

VEHICLE = {31: "小客車", 32: "小貨車", 41: "大客車", 42: "大貨車", 5: "聯結車"}


def gantry_km(g: str) -> float:
    """01F1774S → 177.4"""
    return int(g[3:7]) / 10
