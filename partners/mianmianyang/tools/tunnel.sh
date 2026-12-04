#!/usr/bin/env bash
# 手机和 Mac 不在同一 Wi-Fi 时，用 serveo.net 做临时公网隧道。
# 需要：Mac 能上外网、已打开绵绵 App（同步服务在 8765）。
set -euo pipefail

PORT="${1:-8765}"
URL_FILE="/tmp/mianmian-tunnel-url"

if ! curl -sS -m 4 "http://127.0.0.1:${PORT}/health" | grep -q '"ok":true'; then
  echo "先打开绵绵 App（同步服务应在 127.0.0.1:${PORT}）。" >&2
  exit 1
fi

cleanup() { rm -f "$URL_FILE"; }
trap cleanup EXIT INT TERM

cat <<MSG
正在建立临时公网隧道（serveo.net）…
手机切到任意网络，打开下面出现的 https 地址即可（根路径就是同步页）。
建立后也可以点菜单栏 🐑 → 手机同步… 扫公网二维码。
这个地址是公开的，演示结束按 Ctrl+C 关闭。
MSG

ssh -o StrictHostKeyChecking=no \
    -o UserKnownHostsFile=/dev/null \
    -o ServerAliveInterval=20 \
    -o ExitOnForwardFailure=yes \
    -T -R 80:127.0.0.1:"${PORT}" serveo.net 2>&1 | while IFS= read -r line; do
  printf '%s\n' "$line"
  if [[ "$line" =~ (https://[a-zA-Z0-9.-]+\.serveousercontent\.com) ]]; then
    URL="${BASH_REMATCH[1]}"
    printf '%s' "$URL" > "$URL_FILE"
    printf '\n>>> 手机公网地址（任意网络打开）：%s\n' "$URL"
    printf '>>> 菜单栏 🐑 → 手机同步… 里也能看到这个地址的二维码。\n\n'
  fi
done
