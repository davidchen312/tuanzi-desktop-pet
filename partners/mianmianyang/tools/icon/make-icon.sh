#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
EDGE="/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"
HERE="$ROOT/tools/icon"
ICONSET="$HERE/AppIcon.iconset"

if [ ! -x "$EDGE" ]; then
  echo "需要 Microsoft Edge 来渲染图标源文件" >&2
  exit 1
fi

"$EDGE" --headless=new --no-sandbox --disable-gpu --no-first-run \
  --user-data-dir="${TMPDIR:-/tmp}/sheep-edge" \
  --screenshot="$HERE/icon-1024.png" \
  --window-size=1024,1024 --force-device-scale-factor=1 \
  --default-background-color=00000000 \
  "file://$HERE/icon.html" >/dev/null 2>&1

rm -rf "$ICONSET"
mkdir -p "$ICONSET"
for size in 16 32 128 256 512; do
  sips -z "$size" "$size" "$HERE/icon-1024.png" --out "$ICONSET/icon_${size}x${size}.png" >/dev/null
  sips -z "$((size * 2))" "$((size * 2))" "$HERE/icon-1024.png" --out "$ICONSET/icon_${size}x${size}@2x.png" >/dev/null
done

iconutil -c icns "$ICONSET" -o "$ROOT/native/AppIcon.icns"
echo "✅ 图标已生成：native/AppIcon.icns"
