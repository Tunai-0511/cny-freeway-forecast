#!/usr/bin/env bash
# 把 .dev.vars 裡驗證過的金鑰設成正式站（Worker tun9i-freeway）的 secret：bash deploy/tools/push-key.sh
# 金鑰從檔案直接交給 wrangler，不會顯示在畫面上，也不用再貼一次。先用 tools/set-key.sh 放好、驗證過。
# 設好之後正式站的 /api/plan 才會問 Claude；沒設的話網頁照樣用關鍵字比對。
set -eu
cd "$(dirname "$0")/.."
K=$(sed -n 's/^ANTHROPIC_API_KEY=//p' .dev.vars 2>/dev/null | head -n 1)
if [ -z "$K" ]; then echo '.dev.vars 裡沒有金鑰，先跑 bash tools/set-key.sh'; exit 1; fi
printf '%s' "$K" | npx wrangler secret put ANTHROPIC_API_KEY
unset K
