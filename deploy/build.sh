#!/usr/bin/env bash
# 把 web/ 裡上線需要的檔案複製到 dist/，字型只留頁面用得到的字。
set -euo pipefail
cd "$(dirname "$0")"
WEB=../web
OUT=dist
rm -rf "$OUT"   # dist/ 是產生出來的，可以整個重做
mkdir -p "$OUT/fonts"
cp "$WEB/index.html" "$WEB/style.css" "$WEB/app.js" "$WEB/plan.js" "$WEB/data.js" "$WEB/map.js" "$OUT/"
cp _headers 404.html "$OUT/"
# 頁面上所有的字都來自這幾個檔案（日子、路線名稱在 data.js，地名在 map.js），再加上 ASCII 和常用標點
../.venv/bin/python -I - "$WEB" > chars.txt <<'PY'
import sys, pathlib
web = pathlib.Path(sys.argv[1])
s = set()
for f in ['index.html', 'app.js', 'plan.js', 'data.js', 'map.js', '../deploy/404.html']:
    s |= set((web / f).read_text(encoding='utf-8'))
s |= set(chr(c) for c in range(0x20, 0x7f))
s |= set('，。、：；？！（）「」『』…⋯–—～・％')
print(''.join(sorted(c for c in s if c.isprintable())))
PY
../.venv/bin/pyftsubset "$WEB/fonts/Huninn-Regular.ttf" --text-file=chars.txt \
  --output-file="$OUT/fonts/Huninn-Regular.ttf" --name-IDs='*' --layout-features='*' --no-hinting
rm chars.txt
# 字型檔名帶內容雜湊：換了字就是新網址，瀏覽器不會拿到快取裡缺字的舊檔
H=$(sha256sum "$OUT/fonts/Huninn-Regular.ttf" | cut -c1-10)
mv "$OUT/fonts/Huninn-Regular.ttf" "$OUT/fonts/Huninn-$H.ttf"
sed -i "s#fonts/Huninn-Regular.ttf#fonts/Huninn-$H.ttf#" "$OUT/style.css"
grep -q "fonts/Huninn-$H.ttf" "$OUT/style.css" || { echo "style.css 裡找不到字型網址" >&2; exit 1; }
du -sh "$OUT" "$OUT/fonts/Huninn-$H.ttf"
