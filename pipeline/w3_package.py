"""原始程式碼壓縮檔（交件用）：程式、套件版本、說明、手動整理的颱風日清單、報告用的數字。

用 Python zipfile 壓縮，中文檔名存成 UTF-8（Windows 解壓縮不會亂碼）。不含資料（2 GB 以上，可用 s1_etl.py 重新下載）。
用法：python -I pipeline/w3_package.py   → report/連假返鄉幾點出門最不塞_原始程式碼.zip
"""
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402

TOP = "連假返鄉幾點出門最不塞"


def files():
    yield from sorted((ROOT / "pipeline").glob("*.py"))
    yield ROOT / "pipeline" / "run_all.sh"
    for name in ("README.md", "requirements.txt", "raw/special_days.csv", "results/numbers.json"):
        yield ROOT / name
    # 混合系統的設計實驗（報告 5.9 節的揭露數字）：四類方法的程式、執行紀錄與 summary.json
    yield from sorted(p for p in (ROOT / "experiments" / "hybrid_design").rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    # 簡報（deck/）：原始檔、工具、產生好的 data.js 與講稿；不含 node_modules（npm install 會裝）；字型只附 5 分鐘版那一套（子集，OFL）
    d = ROOT / "deck"
    for name in ("README.md", "index.html", "author.js", "build_data.py", "build_trip.py", "build_font.py", "package.json", "package-lock.json", "講稿.md", "講稿_5分鐘.md"):
        yield d / name
    yield from sorted((d / "fonts").glob("*ChironGoRoundTC*"))
    yield from sorted((d / "src").rglob("*.js"))
    yield from sorted((d / "src").rglob("*.css"))
    yield from sorted((d / "tools").glob("*.mjs"))
    yield d / "tools" / "play.html"
    yield from sorted((d / "vendor").glob("*.js"))


def main():
    out = ROOT / "report" / f"{TOP}_原始程式碼.zip"
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files():
            if not f.exists():
                raise FileNotFoundError(f)
            z.write(f, f"{TOP}/{f.relative_to(ROOT).as_posix()}")
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
        bad = z.testzip()
    print(f"寫入 {out}（{len(names)} 個檔案，{out.stat().st_size / 1024:.0f} KB，檢查 {'通過' if bad is None else '失敗：' + bad}）")


if __name__ == "__main__":
    main()
