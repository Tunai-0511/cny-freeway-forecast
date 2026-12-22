"""量原始資料有多大：對高公局每天的 M06A 壓縮檔送 HEAD，只讀檔案大小、不下載（簡報「資料怎麼抓下來」那頁用）。

s1_etl.py 每天下載一個 tar.gz、處理完就刪，所以本機沒有原始檔可量；這支直接問伺服器。
輸出 results/download_size.json；r0_numbers.py 讀進 numbers.json 的 download。要連網，不在 run_all.sh 裡。
用法：.venv/bin/python -I pipeline/s1_size.py [起日 迄日，預設 20210622 20261005]
"""
import datetime as dt
import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import M06A_URL  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results" / "download_size.json"


def size(day: str) -> int | None:
    req = urllib.request.Request(M06A_URL.format(d=day), method="HEAD", headers={"User-Agent": "ds-final-size-check"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                n = r.headers.get("Content-Length")
                return int(n) if n else None
        except Exception:
            time.sleep(3 * (attempt + 1))
    return None


def main():
    a, b = (sys.argv[1:3] if len(sys.argv) >= 3 else ("20210622", "20261005"))
    d0, d1 = dt.datetime.strptime(a, "%Y%m%d").date(), dt.datetime.strptime(b, "%Y%m%d").date()
    days = [(d0 + dt.timedelta(n)).strftime("%Y%m%d") for n in range((d1 - d0).days + 1)]
    with ThreadPoolExecutor(6) as ex:   # 6 條就好，別給伺服器太大壓力
        sizes = dict(zip(days, ex.map(size, days)))
    got = sorted(v for v in sizes.values() if v)
    out = {"first_day": a, "last_day": b, "days": len(days), "days_measured": len(got),
           "missing": [d for d, v in sizes.items() if not v],
           "bytes_total": sum(got), "bytes_median": got[len(got) // 2], "bytes_min": got[0], "bytes_max": got[-1],
           "checked": dt.date.today().isoformat(), "url": M06A_URL}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(f"{len(got)}/{len(days)} 天量到，共 {out['bytes_total'] / 1e9:.1f} GB，中位數 {out['bytes_median'] / 1e6:.0f} MB／天；缺 {len(out['missing'])} 天")


if __name__ == "__main__":
    main()
