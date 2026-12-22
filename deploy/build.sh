#!/usr/bin/env bash
# 把 web-next/ 裡上線需要的檔案複製到 dist/（測試、工具、產生資料的程式不放），再檢查有沒有漏。
# 只覆蓋、不刪東西：dist/ 裡有這次用不到的舊檔就停下來列出檔名，由人決定要不要刪。
set -euo pipefail
cd "$(dirname "$0")"
WEB=../web-next
OUT=dist
mkdir -p "$OUT/fonts" "$OUT/data"
cp "$WEB/index.html" "$WEB/style.css" "$WEB"/*.js "$OUT/"
cp -r "$WEB/data/." "$OUT/data/"
cp "$WEB/fonts/OFL.txt" "$OUT/fonts/"   # 字型的授權文字要跟著字型走
cp _headers 404.html "$OUT/"
# 字型檔名帶內容雜湊：換了字就是新網址，瀏覽器不會拿到快取裡缺字的舊檔
for F in Big Text; do
  H=$(sha256sum "$WEB/fonts/$F.woff" | cut -c1-10)
  cp "$WEB/fonts/$F.woff" "$OUT/fonts/$F-$H.woff"
  sed -i "s#fonts/$F.woff#fonts/$F-$H.woff#g" "$OUT/style.css"
done
../.venv/bin/python -I - "$OUT" "$WEB" <<'PY'
import json, pathlib, re, sys
from fontTools.ttLib import TTFont
out, web = map(pathlib.Path, sys.argv[1:]); bad = []
js = {f: f.read_text(encoding='utf-8') for f in out.rglob('*.js')}; html = (out / 'index.html').read_text(encoding='utf-8'); css = (out / 'style.css').read_text(encoding='utf-8')
need = {(f.parent / m) for f, t in js.items() for m in re.findall(r"from '(\.[^']+)'", t)}                     # 每個 import
need |= {out / m for m in re.findall(r'(?:src|href)="(?!data:|https?:|#)([^"]+)"', html)} | {out / m for m in re.findall(r'url\((?!data:)([^)]+)\)', css)}
need |= {out / m for t in js.values() for m in re.findall(r"'\./(data/[\w.-]+\.webp)'", t)}
net = json.loads((out / 'data/net.js').read_text(encoding='utf-8').split('export default ')[1].rstrip().rstrip(';'))
need |= {out / f'data/packs/{k}.bin' for k in net['packs']}
bad += [f'少了檔案 {p}' for p in need if not p.is_file()]
used = {c for t in (html, *(t for f, t in js.items())) for c in re.sub(r'(?m)^\s*//.*$|/\*.*?\*/', '', t) if '\u4e00' <= c <= '\u9fff'}
fonts = [out / m for m in re.findall(r'url\((fonts/[^)]+)\)', css)]
if len(fonts) != 2: bad.append('字型應該有兩個')
for f in fonts:
    miss = used - {chr(c) for c in TTFont(f).getBestCmap()}
    if miss: bad.append(f'{f.name} 缺字 {"".join(sorted(miss))}（重跑 web-next/build_fonts.py）')
keep = {out / n for n in ('index.html', 'style.css', '_headers', '404.html', 'fonts/OFL.txt')} | {out / f.name for f in web.glob('*.js')} | {out / f.relative_to(web) for f in (web / 'data').rglob('*')} | set(fonts)
bad += [f'有這次用不到的舊檔 {f}（看過內容、確定不要再刪）' for f in sorted(out.rglob('*')) if f.is_file() and f not in keep]
print(f'用到的檔案 {len(need)} 個，頁面用字 {len(used)} 個')
if bad: sys.exit('\n'.join(bad[:10]))
PY
du -sh "$OUT"
