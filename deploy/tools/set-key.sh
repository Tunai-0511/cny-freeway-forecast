#!/usr/bin/env bash
# 把 Anthropic API 金鑰存進 deploy/.dev.vars（本機預覽 npm run preview 用）：bash deploy/tools/set-key.sh
# 存之前先問 Anthropic 這把能不能用（列模型清單，不花錢）；不能用就不存，原本的不會被蓋掉。
# 金鑰不會顯示在畫面上，也不會出現在指令列或 ps 裡。正式站另外跑 npx wrangler secret put ANTHROPIC_API_KEY。
set -u
cd "$(dirname "$0")/.." || exit 1
read -rsp '貼上 Anthropic API 金鑰，按 Enter：' K; echo
K=$(printf '%s' "$K" | tr -d '[:space:]')
if [ -z "$K" ]; then echo '沒有貼到東西，什麼都沒存。'; exit 1; fi
# 跟 SDK 一樣用 Authorization: Bearer 送；標頭從 stdin 給 curl，金鑰才不會出現在指令列
code=$(printf 'Authorization: Bearer %s\n' "$K" | curl -s -o /dev/null -w '%{http_code}' --max-time 15 \
  -H @- -H 'anthropic-version: 2023-06-01' https://api.anthropic.com/v1/models)
case "$code" in
  200)
    printf 'ANTHROPIC_API_KEY=%s\n' "$K" > .dev.vars && chmod 600 .dev.vars
    echo "可以用，已經存進 .dev.vars（${#K} 個字）。" ;;
  401|403)
    echo "Anthropic 回 $code：這把金鑰不能用，沒有存（${#K} 個字）。"
    case "$K" in sk-ant-api*) ;; *) echo '一般 API 金鑰開頭是 sk-ant-api03-，這把不是；請到 console.anthropic.com 的 API Keys 頁按 Create Key 建一把。' ;; esac ;;
  *)
    echo "問 Anthropic 時出錯（HTTP $code），沒有存。網路通了再試一次。" ;;
esac
unset K
