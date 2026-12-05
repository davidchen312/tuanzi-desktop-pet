#!/bin/bash
# =============================================================
#  团子桌宠 · macOS 打包 + 签名脚本
#  必须在 macOS 上运行（Apple 的打包和签名工具只存在于 macOS）
#
#  用法：
#    bash build_mac.sh                      # 临时签名（ad-hoc），免费，自己用
#    SIGN_IDENTITY="Developer ID Application: 你的名字 (TEAMID)" \
#      bash build_mac.sh                    # 用开发者证书签名（可分发给别人）
#
#  可选环境变量：
#    SIGN_IDENTITY   签名身份，默认 "-"（ad-hoc）
#    NOTARY_PROFILE  notarytool 的钥匙串配置名；设置后会自动公证+装订
#    MAKE_DMG        默认 1，生成 .dmg；设为 0 跳过
#    PYTHON          指定 python3 路径
#
#  公证前先准备一次（只需做一次）：
#    xcrun notarytool store-credentials "deskcat" \
#      --apple-id "你的AppleID" --team-id "TEAMID" \
#      --password "App专用密码"
#  然后：NOTARY_PROFILE=deskcat SIGN_IDENTITY="Developer ID Application: ..." bash build_mac.sh
# =============================================================
set -euo pipefail

APP_NAME="团子桌宠"
BUNDLE_ID="com.deskcat.pet"
APP_VERSION="1.7.8"

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

SIGN_IDENTITY="${SIGN_IDENTITY:--}"
ENTITLEMENTS="$ROOT/entitlements.plist"
MAKE_DMG="${MAKE_DMG:-1}"
PYTHON="${PYTHON:-python3}"
APP="dist/$APP_NAME.app"

info() { printf "\033[1;36m==> %s\033[0m\n" "$*"; }
ok()   { printf "\033[1;32m    [OK] %s\033[0m\n" "$*"; }
warn() { printf "\033[1;33m    [!] %s\033[0m\n" "$*"; }
die()  { printf "\033[1;31m[x] %s\033[0m\n" "$*"; exit 1; }

# -------------------------------------------------------------
info "1/6 检查环境"
# -------------------------------------------------------------
if [ "$(uname -s)" != "Darwin" ]; then
    die "这个脚本必须在 macOS 上运行（当前系统：$(uname -s)）。
    macOS 的 .app 打包和 codesign 签名无法在 Windows/Linux 上完成。
    如果身边没有 Mac，可以用本目录的 GitHub Actions 配置在云端 Mac 上构建：
    见 .github/workflows/build-macos.yml"
fi
command -v "$PYTHON" >/dev/null 2>&1 || die "找不到 $PYTHON，请先安装 Python 3.9+"
ok "$(sw_vers -productVersion) / $($PYTHON -V 2>&1)"
case "$(uname -m)" in
    arm64) ok "架构：Apple Silicon（打包产物为 arm64）" ;;
    x86_64) ok "架构：Intel（打包产物为 x86_64）" ;;
esac

# -------------------------------------------------------------
info "2/6 创建虚拟环境并安装依赖"
# -------------------------------------------------------------
if [ ! -d .venv ]; then
    "$PYTHON" -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install -q --upgrade pip
python -m pip install -q pillow PyQt6 paho-mqtt pyinstaller
ok "Pillow / PyQt6 / paho-mqtt / PyInstaller 就绪"

# -------------------------------------------------------------
info "3/6 生成 .icns 图标"
# -------------------------------------------------------------
ICONSET="build/icon.iconset"
SRC_ICON="assets/icon_1024.png"
if [ ! -f "$SRC_ICON" ]; then
    python tools/make_mac_icon.py
fi
rm -rf "$ICONSET" build/app.icns
mkdir -p "$ICONSET"
for s in 16 32 128 256 512; do
    sips -z "$s" "$s" "$SRC_ICON" --out "$ICONSET/icon_${s}x${s}.png" >/dev/null
    d=$((s * 2))
    sips -z "$d" "$d" "$SRC_ICON" --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null
done
cp "$SRC_ICON" "$ICONSET/icon_512x512@2x.png"
iconutil -c icns "$ICONSET" -o build/app.icns
ok "build/app.icns"

# -------------------------------------------------------------
info "4/6 PyInstaller 打包 .app"
# -------------------------------------------------------------
rm -rf build/pyi dist
python -m PyInstaller \
    --noconfirm --clean --windowed \
    --name "$APP_NAME" \
    --icon build/app.icns \
    --osx-bundle-identifier "$BUNDLE_ID" \
    --add-data "assets:assets" \
    --distpath dist \
    --workpath build/pyi \
    --specpath build \
    pet_mac.py

[ -d "$APP" ] || die "打包失败：没有生成 $APP"
ok "$APP"

# Info.plist：桌面宠物不该在 Dock 和 Cmd-Tab 里出现
PLIST="$APP/Contents/Info.plist"
/usr/libexec/PlistBuddy -c "Delete :LSUIElement" "$PLIST" >/dev/null 2>&1 || true
/usr/libexec/PlistBuddy -c "Add :LSUIElement bool true" "$PLIST"
/usr/libexec/PlistBuddy -c "Delete :CFBundleShortVersionString" "$PLIST" >/dev/null 2>&1 || true
/usr/libexec/PlistBuddy -c "Add :CFBundleShortVersionString string $APP_VERSION" "$PLIST"
/usr/libexec/PlistBuddy -c "Delete :CFBundleVersion" "$PLIST" >/dev/null 2>&1 || true
/usr/libexec/PlistBuddy -c "Add :CFBundleVersion string $APP_VERSION" "$PLIST"
/usr/libexec/PlistBuddy -c "Delete :NSHighResolutionCapable" "$PLIST" >/dev/null 2>&1 || true
/usr/libexec/PlistBuddy -c "Add :NSHighResolutionCapable bool true" "$PLIST"
ok "Info.plist 已配置（无 Dock 图标、支持 Retina）"

# -------------------------------------------------------------
info "5/6 代码签名（$SIGN_IDENTITY）"
# -------------------------------------------------------------
if [ "$SIGN_IDENTITY" = "-" ]; then
    # 临时签名：免费、可自用；别人下载后首次要右键→打开
    codesign --force --deep --sign - "$APP"
    ok "已临时签名（ad-hoc）"
else
    # 正式签名：由内到外，否则公证会失败
    echo "    签名内置动态库..."
    while IFS= read -r -d '' f; do
        codesign --force --timestamp --options runtime \
                 --sign "$SIGN_IDENTITY" "$f" >/dev/null 2>&1 || \
            warn "跳过：$(basename "$f")"
    done < <(find "$APP/Contents" -type f \( -name "*.so" -o -name "*.dylib" \) -print0)

    if [ -d "$APP/Contents/Frameworks" ]; then
        echo "    签名 Frameworks..."
        while IFS= read -r -d '' fw; do
            codesign --force --timestamp --options runtime \
                     --sign "$SIGN_IDENTITY" "$fw" >/dev/null 2>&1 || \
                warn "跳过：$(basename "$fw")"
        done < <(find "$APP/Contents/Frameworks" -maxdepth 1 \
                      \( -name "*.framework" -o -name "*.dylib" \) -print0)
    fi

    echo "    签名主程序与 App 包..."
    codesign --force --timestamp --options runtime \
             --entitlements "$ENTITLEMENTS" \
             --sign "$SIGN_IDENTITY" "$APP/Contents/MacOS/$APP_NAME"
    codesign --force --timestamp --options runtime \
             --entitlements "$ENTITLEMENTS" \
             --sign "$SIGN_IDENTITY" "$APP"
    ok "已用开发者证书签名"
fi

echo "    校验签名..."
codesign --verify --deep --strict --verbose=2 "$APP" 2>&1 | sed 's/^/    /'
ok "签名校验通过"

# -------------------------------------------------------------
info "6/6 生成 DMG"
# -------------------------------------------------------------
if [ "$MAKE_DMG" = "1" ]; then
    rm -f "dist/$APP_NAME.dmg"
    hdiutil create -volname "$APP_NAME" -srcfolder "$APP" \
                   -ov -format UDZO "dist/$APP_NAME.dmg" >/dev/null
    ok "dist/$APP_NAME.dmg"
else
    warn "已跳过 DMG"
fi

# -------------------------------------------------------------
#  可选：公证（notarization）——只有正式签名才有意义
# -------------------------------------------------------------
if [ -n "${NOTARY_PROFILE:-}" ]; then
    if [ "$SIGN_IDENTITY" = "-" ]; then
        warn "临时签名无法公证，已跳过（公证需要 Developer ID 证书）"
    else
        info "公证中（首次通常 1~5 分钟）..."
        rm -f "dist/${APP_NAME}-notarize.zip"
        ditto -c -k --keepParent "$APP" "dist/${APP_NAME}-notarize.zip"
        xcrun notarytool submit "dist/${APP_NAME}-notarize.zip" \
              --keychain-profile "$NOTARY_PROFILE" --wait
        xcrun stapler staple "$APP"
        ok "已公证并装订票据（app）"

        if [ -f "dist/$APP_NAME.dmg" ]; then
            xcrun notarytool submit "dist/$APP_NAME.dmg" \
                  --keychain-profile "$NOTARY_PROFILE" --wait || \
                warn "DMG 公证失败，但 .app 已公证可用"
            xcrun stapler staple "dist/$APP_NAME.dmg" || true
            ok "已公证并装订票据（dmg）"
        fi
        rm -f "dist/${APP_NAME}-notarize.zip"
    fi
fi

# -------------------------------------------------------------
echo
info "完成"
echo "    产物："
ls -lh dist/ | tail -n +2 | sed 's/^/      /'
echo
if [ "$SIGN_IDENTITY" = "-" ]; then
    cat <<'TIP'
    临时签名说明：
      · 本机直接双击即可运行（首次可能需「右键 → 打开」）
      · 拷给别人时，对方 Mac 会提示"无法验证开发者"，
        让对方右键 → 打开，或执行：
          xattr -dr com.apple.quarantine /Applications/团子桌宠.app
      · 想彻底消除提示，需要 99 美元/年的 Apple Developer 账号做正式签名+公证
TIP
else
    echo "    正式签名 + 公证已完成，任何 Mac 上双击即可运行。"
fi
