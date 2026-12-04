#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

APP="$ROOT/绵绵羊.app"
BUILD="$ROOT/.build"
SWIFTC="${SWIFTC:-/usr/bin/swiftc}"

CACHE="${TMPDIR:-/tmp}/mianmian-swift-cache"
mkdir -p "$BUILD" "$CACHE"

echo "🔨 编译原生外壳…"
"$SWIFTC" -O -swift-version 5 \
  -module-cache-path "$CACHE" \
  -framework AppKit -framework WebKit -framework Network \
  native/main.swift native/SyncServer.swift native/Visit.swift \
  -o "$BUILD/MianmianSheep"

echo "📦 组装 App Bundle…"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp native/Info.plist "$APP/Contents/Info.plist"
cp "$BUILD/MianmianSheep" "$APP/Contents/MacOS/MianmianSheep"
cp -R web "$APP/Contents/Resources/web"
if [ -f native/AppIcon.icns ]; then
  cp native/AppIcon.icns "$APP/Contents/Resources/AppIcon.icns"
fi

echo "✍️  签名（ad-hoc）…"
codesign --force --deep --sign - "$APP" >/dev/null 2>&1 || codesign --force --deep --sign - "$APP"

echo "✅ 完成：$APP"
