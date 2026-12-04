#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

bash build.sh
open "$ROOT/绵绵羊.app"
echo "🐑 绵绵已经站在你的桌面右下角啦（右上角菜单栏 🐑 可以摸摸/静音/退出）"
