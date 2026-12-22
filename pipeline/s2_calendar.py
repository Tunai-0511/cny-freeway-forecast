"""② 連假標記：人事行政總處「中華民國政府行政機關辦公日曆表」（data.gov.tw 資料集 14718）。

下載 110～116 年（2021～2027）的 CSV 到 raw/calendar/，輸出：
  data/calendar.parquet  每天一列：是否放假、備註、屬於哪個連假、連假第幾天，以及模型要用的日曆特徵
  data/holidays.csv      每個連假一列：名稱、起訖、天數、節日當天

連假的定義：連續放假 3 天以上、而且其中有國定假日／補假／調整放假（一般週末只有 2 天，不算）。
同一年有更新版（例如 114 年 2025-10-20 加了教師節、光復節、行憲紀念日）時，取最新上架的那份。

日曆欄位（全部是事前就知道的，可以拿來預測還沒發生的連假）：
  holiday／holiday_name／holiday_len／holiday_day／days_to_end
        連假當天才有值：代號、名稱、共幾天、第幾天、離最後一天還有幾天
  hol_ref／ref_name／ref_len／ref_start_wd／ref_fest_day／rel_start／rel_end／festival_offset
        連假本身＋前後各 REF_PAD 天都有值（夾在兩個連假中間時取近的，一樣近取後面那個）。
        rel_start＝日期−連假第一天（第一天 0、前一天 −1）；rel_end＝日期−連假最後一天（最後一天 0、收假隔天 +1）
        festival_offset＝日期−節日當天。春節以初一為 0（除夕 −1、初二 +1）；
        春節每年從初一前幾天開始放都不一樣，「連假第幾天」跨年對不齊，要用這一欄
        ref_fest_day＝節日當天是連假第幾天（春節：初一是第 3／4／5 天）
  to_next_hol／from_prev_hol／next_len／next_name／prev_len／prev_name
        離下一個連假開始、上一個連假結束幾天（連假中為 0，此時 next＝prev＝這個連假）
  day_type        workday／weekend／long_holiday／single_holiday（平日的單日國定假日）／makeup_workday（補班週六）
  worker_off      2025 年以前的勞動節：勞工放假、公務日曆不放（貨車量只剩五成多，是實質上的假日）
  special_kind／special_name
        raw/special_days.csv 手工整理的特殊日（颱風、豪雨停班停課）。辦公日曆不會有，事前也不知道，
        只用來把這些日子從訓練與評估排除

用法：python -I pipeline/s2_calendar.py            # raw/calendar 已有檔案就直接用
      python -I pipeline/s2_calendar.py --refresh  # 重新下載每一年（官方更新日曆後用）
"""
import datetime as dt
import io
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA, RAW  # noqa: E402

API = "https://data.gov.tw/api/v2/rest/dataset/14718"
ROC_YEARS = range(110, 117)          # 2021～2027
UA = {"User-Agent": "Mozilla/5.0 (ds-final-v2 calendar fetch)"}
REF_PAD = 3                          # 連假前後各幾天算在「連假周邊」
CAL_DIR = RAW / "calendar"
SPECIAL = RAW / "special_days.csv"

# 備註裡的節日 → 連假名稱（依出現順序比對，第一個中的就用）
NAMES = [
    ("春節", "春節"), ("除夕", "春節"), ("小年夜", "春節"),
    ("開國紀念日", "元旦"),
    ("和平紀念日", "二二八"),
    ("兒童節", "清明"), ("民族掃墓節", "清明"), ("清明節", "清明"),
    ("勞動節", "勞動節"),
    ("端午節", "端午"),
    ("中秋節", "中秋"),
    ("孔子誕辰紀念日", "教師節"), ("教師節", "教師節"),
    ("國慶日", "國慶"),
    ("光復", "光復節"),
    ("行憲紀念日", "行憲紀念日"),
]

# 各連假的「節日當天」看哪個備註（春節取第一個「春節」＝初一）
FESTIVAL = {
    "春節": ["春節"], "元旦": ["開國紀念日"], "二二八": ["和平紀念日"],
    "清明": ["民族掃墓節", "清明節"], "勞動節": ["勞動節"], "端午": ["端午節"], "中秋": ["中秋節"],
    "教師節": ["孔子誕辰紀念日", "教師節"], "國慶": ["國慶日"], "光復節": ["光復"],
    "行憲紀念日": ["行憲紀念日"],
}

# 輸出前核對：這幾個連假的起訖是對過官方公告的，算出來不一樣就是輸入檔壞了或程式改壞了
EXPECT = {
    "2024春節": ("2024-02-08", "2024-02-14"),
    "2025光復節": ("2025-10-24", "2025-10-26"),
    "2026春節": ("2026-02-14", "2026-02-22"),
    "2027春節": ("2027-02-04", "2027-02-10"),
}


def fetch(url: str) -> bytes:
    # 有些下載網址的 name 參數是沒編碼的中文，先整理成合法 URL
    p = urllib.parse.urlsplit(url)
    q = urllib.parse.urlencode(urllib.parse.parse_qsl(p.query, keep_blank_values=True))
    url = urllib.parse.urlunsplit((p.scheme, p.netloc, p.path, q, p.fragment))
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return r.read()


def pick_resources() -> dict[int, tuple[str, str]]:
    """每一年取最新上架的那份：回傳 {民國年: (標題, 下載網址)}。"""
    meta = json.loads(fetch(API))["result"]["distribution"]
    best: dict[int, tuple[str, str, str]] = {}
    for r in meta:
        title = r["resourceDescription"]
        m = re.search(r"(\d{3})年中華民國政府行政機關辦公日曆表", title)
        if not m or "Google" in title:
            continue
        y = int(m.group(1))
        url = r["resourceDownloadUrl"]
        # 上架月份在路徑裡（dgpa/files/202510/...），越新越優先；同月份時取清單裡排後面的（後上架）
        s = re.search(r"files/(\d{6})/", url)
        stamp = s.group(1) if s else "000000"
        if y in ROC_YEARS and (y not in best or stamp >= best[y][0]):
            best[y] = (stamp, title, url)
    missing = [y for y in ROC_YEARS if y not in best]
    if missing:
        raise SystemExit(f"data.gov.tw 找不到這幾年的辦公日曆：{missing}")
    return {y: (t, u) for y, (_, t, u) in sorted(best.items())}


def decode(b: bytes) -> str:
    for enc in ("utf-8-sig", "cp950", "big5hkscs"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            pass
    raise ValueError("無法判斷編碼")


def parse_year(raw: bytes, roc_year: int) -> pl.DataFrame:
    """把一年的 CSV 轉成（date, is_off, note），並檢查它真的是完整的一年。"""
    what = f"{roc_year} 年辦公日曆"
    df = pl.read_csv(io.StringIO(decode(raw)), infer_schema=False)
    df = df.rename({c: c.strip() for c in df.columns})

    def col(key):
        hit = [c for c in df.columns if key in c]
        if not hit:
            raise ValueError(f"{what}：找不到含「{key}」的欄位（欄位是 {df.columns}），內容可能不是日曆 CSV")
        return hit[0]

    codes = set(df[col("放假")].str.strip_chars().unique().to_list())
    if not codes <= {"0", "2"}:
        raise ValueError(f"{what}：「是否放假」出現沒看過的代碼 {sorted(codes)}（原本只有 0＝上班、2＝放假）")
    out = df.select(
        pl.col(col("日期")).str.strip_chars().str.to_date("%Y%m%d").alias("date"),
        (pl.col(col("放假")).str.strip_chars() == "2").alias("is_off"),
        pl.col(col("備註")).fill_null("").str.strip_chars().alias("note"),
    ).sort("date")
    year = roc_year + 1911
    first, last = dt.date(year, 1, 1), dt.date(year, 12, 31)
    days = (last - first).days + 1
    if out.height != days or out["date"].n_unique() != days or out["date"][0] != first or out["date"][-1] != last:
        raise ValueError(f"{what}：應該是 {first}～{last} 共 {days} 天，實際 {out.height} 列"
                         f"（{out['date'].min()}～{out['date'].max()}）")
    n_off = int(out["is_off"].sum())
    if not 108 <= n_off <= 126:
        raise ValueError(f"{what}：放假 {n_off} 天，不在合理範圍 108～126")
    return out


def load_years(refresh: bool) -> pl.DataFrame:
    CAL_DIR.mkdir(parents=True, exist_ok=True)
    paths = {y: CAL_DIR / f"{y}.csv" for y in ROC_YEARS}
    need = [y for y in ROC_YEARS if refresh or not paths[y].exists()]
    if need:
        res = pick_resources()                       # 只有要下載時才連 API，raw 齊全就能離線重建
        for y in need:
            title, url = res[y]
            raw = fetch(url)
            new = parse_year(raw, y)                 # 先確認內容是完整的一年，才寫進 raw/
            if paths[y].exists():
                old = parse_year(paths[y].read_bytes(), y)
                if not old.equals(new):
                    diff = (old.join(new, on="date", suffix="_new")
                            .filter((pl.col("is_off") != pl.col("is_off_new")) | (pl.col("note") != pl.col("note_new"))))
                    print(f"  {y} 年有更新（{title}），{diff.height} 天不同：{[str(d) for d in diff['date'].to_list()]}")
            tmp = paths[y].with_suffix(".csv.tmp")
            tmp.write_bytes(raw)
            tmp.replace(paths[y])
            print(f"  已下載 {y} 年：{title}")
    cal = pl.concat([parse_year(paths[y].read_bytes(), y) for y in ROC_YEARS]).sort("date")
    gap = cal.filter(pl.col("date").diff().dt.total_days() != 1)
    if gap.height or cal["date"].n_unique() != cal.height:
        raise ValueError(f"日曆日期不連續或重複：{gap['date'].to_list()}")
    return cal


def festival_date(name: str, dates: list, notes: list[str]):
    for d, n in zip(dates, notes):
        if any(k in n for k in FESTIVAL[name]):
            return d
    raise ValueError(f"{name} 找不到節日當天：{notes}")


def holiday_label(dates: list, notes: list[str]) -> tuple[str, int]:
    """回傳（連假名稱, 年份）。年份取節日當天，跨年的元旦連假才會算在新的一年。"""
    for key, name in NAMES:
        for d, n in zip(dates, notes):
            if key in n:
                return name, d.year
    raise ValueError(f"認不得的連假備註：{notes}（請補進 NAMES）")


def worker_labor_days(years) -> list[dt.date]:
    """2025 年以前勞動節只有勞工放假：5/1 逢週六在前一個週五補、逢週日在後一個週一補。"""
    out = []
    for y in years:
        if y >= 2026:                                # 2026 起是全民放假的國定假日，日曆本身就有
            continue
        d = dt.date(y, 5, 1)
        d += dt.timedelta(days={5: -1, 6: 1}.get(d.weekday(), 0))
        out.append(d)
    return out


def find_blocks(cal: pl.DataFrame) -> pl.DataFrame:
    """連續放假 3 天以上、且含國定假日／補假的區塊。"""
    cal = cal.with_columns((pl.col("is_off") != pl.col("is_off").shift(1)).fill_null(True).cum_sum().alias("block"))
    blocks = (cal.filter("is_off")
              .group_by("block", maintain_order=True)
              .agg(pl.col("date").min().alias("start"), pl.col("date").max().alias("end"),
                   pl.len().alias("n_days"),
                   pl.col("date").filter(pl.col("note") != "").alias("note_dates"),
                   pl.col("note").filter(pl.col("note") != "")))
    blocks = blocks.filter((pl.col("n_days") >= 3) & (pl.col("note").list.len() > 0))
    labels = [holiday_label(d, n) for d, n in zip(blocks["note_dates"], blocks["note"])]
    blocks = blocks.with_columns(
        pl.Series("name", [n for n, _ in labels]),
        pl.Series("holiday", [f"{y}{n}" for n, y in labels]),
        pl.Series("festival", [festival_date(n, d, t)
                               for (n, _), d, t in zip(labels, blocks["note_dates"], blocks["note"])]))
    dup = blocks.filter(pl.col("holiday").is_duplicated())
    if dup.height:
        raise ValueError(f"連假代號重複：{dup['holiday'].to_list()}")
    bad = blocks.filter((pl.col("end") - pl.col("start")).dt.total_days() + 1 != pl.col("n_days"))
    if bad.height:
        raise ValueError(f"連假天數和起訖對不上：{bad['holiday'].to_list()}")
    return blocks.select(
        "holiday", "name", "start", "end", pl.col("n_days").cast(pl.Int8), "festival",
        pl.col("start").dt.weekday().alias("start_weekday"), pl.col("end").dt.weekday().alias("end_weekday"),
        ((pl.col("festival") - pl.col("start")).dt.total_days() + 1).cast(pl.Int8).alias("festival_day"),
    ).sort("start")


def main():
    cal = load_years("--refresh" in sys.argv)
    hol = find_blocks(cal)
    for h, (a, b) in EXPECT.items():
        got = hol.filter(pl.col("holiday") == h).select("start", "end").rows()
        if got != [(dt.date.fromisoformat(a), dt.date.fromisoformat(b))]:
            raise ValueError(f"{h} 應該是 {a}～{b}，算出來是 {got}")

    cal = cal.with_columns(pl.col("date").dt.weekday().alias("weekday"))
    hrows = hol.rows(named=True)
    by_date = {}                                     # 連假當天 → 那個連假
    for h in hrows:
        for k in range(h["n_days"]):
            by_date[h["start"] + dt.timedelta(days=k)] = h

    rec = []
    for d in cal["date"].to_list():
        cur = by_date.get(d)
        nxt = cur or next((h for h in hrows if h["start"] > d), None)             # 下一個（連假中＝自己）
        prv = cur or next((h for h in reversed(hrows) if h["end"] < d), None)     # 上一個（連假中＝自己）
        to_next = 0 if cur else ((nxt["start"] - d).days if nxt else None)
        from_prev = 0 if cur else ((d - prv["end"]).days if prv else None)
        # 連假周邊：前後各 REF_PAD 天，一樣近取後面那個連假（出城車潮比回程尾巴明顯）
        ref = cur
        if ref is None:
            cand = []
            if to_next is not None and to_next <= REF_PAD:
                cand.append((to_next, 0, nxt))
            if from_prev is not None and from_prev <= REF_PAD:
                cand.append((from_prev, 1, prv))
            ref = min(cand, key=lambda x: x[:2])[2] if cand else None
        g = lambda h, k: h[k] if h else None         # noqa: E731
        rec.append({
            "date": d,
            "holiday": g(cur, "holiday"), "holiday_name": g(cur, "name"), "holiday_len": g(cur, "n_days"),
            "holiday_day": (d - cur["start"]).days + 1 if cur else None,
            "days_to_end": (cur["end"] - d).days if cur else None,
            "pre_holiday": nxt["holiday"] if (not cur and to_next == 1) else None,
            "post_holiday": prv["holiday"] if (not cur and from_prev == 1) else None,
            "hol_ref": g(ref, "holiday"), "ref_name": g(ref, "name"), "ref_len": g(ref, "n_days"),
            "ref_start_wd": g(ref, "start_weekday"), "ref_fest_day": g(ref, "festival_day"),
            "rel_start": (d - ref["start"]).days if ref else None,
            "rel_end": (d - ref["end"]).days if ref else None,
            "festival_offset": (d - ref["festival"]).days if ref else None,
            "to_next_hol": to_next, "next_len": g(nxt, "n_days"), "next_name": g(nxt, "name"),
            "from_prev_hol": from_prev, "prev_len": g(prv, "n_days"), "prev_name": g(prv, "name"),
        })
    i8 = ["holiday_len", "holiday_day", "days_to_end", "ref_len", "ref_start_wd", "ref_fest_day",
          "rel_start", "rel_end", "festival_offset", "next_len", "prev_len"]
    strs = ["holiday", "holiday_name", "pre_holiday", "post_holiday", "hol_ref", "ref_name", "next_name", "prev_name"]
    extra = pl.DataFrame(rec, schema_overrides={**{c: pl.Int8 for c in i8}, **{c: pl.String for c in strs},
                                                "to_next_hol": pl.Int16, "from_prev_hol": pl.Int16},
                         infer_schema_length=None)
    cal = cal.join(extra, on="date", how="left")

    labor = worker_labor_days(range(cal["date"].min().year, cal["date"].max().year + 1))
    cal = cal.with_columns(
        (pl.col("note") == "補行上班").alias("makeup_workday"),
        (pl.col("is_off") & (pl.col("weekday") <= 5) & pl.col("holiday").is_null()).alias("single_holiday"),
        pl.col("date").is_in(labor).alias("worker_off"),
    ).with_columns(
        pl.when(pl.col("holiday").is_not_null()).then(pl.lit("long_holiday"))
        .when(pl.col("single_holiday")).then(pl.lit("single_holiday"))
        .when(pl.col("makeup_workday")).then(pl.lit("makeup_workday"))
        .when(pl.col("is_off")).then(pl.lit("weekend"))
        .otherwise(pl.lit("workday")).alias("day_type"))
    wrong = cal.filter(pl.col("worker_off") & pl.col("is_off") & (pl.col("weekday") <= 5))
    if wrong.height:
        raise ValueError(f"worker_off 標到公務日曆本來就放假的日子：{wrong['date'].to_list()}")

    # 手工整理的特殊日（颱風、豪雨停班停課）
    if SPECIAL.exists():
        sp = (pl.read_csv(SPECIAL, comment_prefix="#", infer_schema=False)
              .select(pl.col("date").str.to_date("%Y-%m-%d"), pl.col("kind").alias("special_kind"),
                      pl.col("name").alias("special_name")))
        if sp["date"].is_duplicated().any():
            raise ValueError("raw/special_days.csv 有重複的日期")
        cal = cal.join(sp, on="date", how="left")
    else:
        print("  沒有 raw/special_days.csv，special_kind／special_name 全部留空")
        cal = cal.with_columns(pl.lit(None, dtype=pl.String).alias("special_kind"),
                               pl.lit(None, dtype=pl.String).alias("special_name"))

    # 自我檢查：幾種座標互相對得起來
    inside = cal.filter(pl.col("holiday").is_not_null())
    assert inside.height == int(hol["n_days"].sum())
    assert (inside["rel_start"] + 1 == inside["holiday_day"]).all()
    assert (inside["rel_end"] == -inside["days_to_end"]).all()
    assert (inside["hol_ref"] == inside["holiday"]).all()
    assert (cal.filter(pl.col("pre_holiday").is_not_null())["rel_start"] == -1).all()
    assert cal.filter(pl.col("hol_ref").is_not_null() & (pl.col("rel_start") < -REF_PAD)).height == 0
    assert cal.filter(pl.col("hol_ref").is_not_null() & (pl.col("rel_end") > REF_PAD)).height == 0

    DATA.mkdir(exist_ok=True)
    cal.write_parquet(DATA / "calendar.parquet")
    hol.write_csv(DATA / "holidays.csv")

    print(f"日曆 {cal['date'].min()} ～ {cal['date'].max()}，共 {cal.height} 天，放假 {cal['is_off'].sum()} 天")
    print(f"連假 {hol.height} 個；單日國定假日 {cal['single_holiday'].sum()} 天、補班 {cal['makeup_workday'].sum()} 天、"
          f"勞工勞動節 {cal['worker_off'].sum()} 天、特殊日 {cal['special_kind'].is_not_null().sum()} 天")
    with pl.Config(tbl_rows=100, tbl_hide_dataframe_shape=True, tbl_hide_column_data_types=True, tbl_width_chars=160):
        print(hol)


if __name__ == "__main__":
    main()
