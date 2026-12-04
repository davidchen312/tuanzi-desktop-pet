#!/usr/bin/env bash
# 绵绵羊 · 一键验收
# 需要：macOS、Microsoft Edge（只用于无头截图，不参与运行）
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP="$ROOT/绵绵羊.app"
BIN="$APP/Contents/MacOS/MianmianSheep"
EDGE="/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"
SHOTS="$ROOT/docs/screenshots"
PROFILE="${TMPDIR:-/tmp}/sheep-edge-verify"
TMP="${TMPDIR:-/tmp}"
LOG="$TMP/mianmian-verify.log"
FAIL=0

step() { printf "\n== %s ==\n" "$1"; }
ok()   { printf "✅ %s\n" "$1"; }
bad()  { printf "❌ %s\n" "$1"; FAIL=1; }

mkdir -p "$SHOTS"

step "0. 环境"
[ -x "$EDGE" ] && ok "找到 Microsoft Edge（仅截图用）" || bad "需要 Microsoft Edge 做无头截图"
command -v sips >/dev/null && ok "找到 sips" || bad "缺少 sips"
command -v python3 >/dev/null && ok "找到 python3" || bad "缺少 python3"
[ -d "$ROOT/web" ] && ok "网页资源存在" || bad "缺少 web/"

step "1. 构建 App"
if bash "$ROOT/build.sh" >"$TMP/mianmian-build.log" 2>&1; then
  ok "构建完成"
else
  bad "构建失败："
  tail -20 "$TMP/mianmian-build.log"
  exit 1
fi

if codesign --verify --deep --strict "$APP" >/dev/null 2>&1; then
  ok "ad-hoc 签名校验通过"
else
  bad "签名校验失败"
fi
if plutil -extract LSUIElement raw "$APP/Contents/Info.plist" 2>/dev/null | grep -qi true; then
  ok "LSUIElement=true（不占 Dock）"
else
  bad "LSUIElement 配置异常"
fi

shoot() { # name query width,height bgcolor
  local name="$1" query="$2" size="$3" bg="$4"
  "$EDGE" --headless=new --no-sandbox --disable-gpu --no-first-run \
    --user-data-dir="$PROFILE" --virtual-time-budget=1500 \
    --screenshot="$SHOTS/$name.png" --window-size="$size" \
    --force-device-scale-factor=2 --default-background-color="$bg" \
    "file://$ROOT/web/index.html?$query&sleep=0" >/dev/null 2>&1
}

step "2. 无头截图（待机 / 伸懒腰 / 网页兜底 / 透明通道）"
shoot idle "t=0.3&bg=0" "520,600" "fff7fb"
shoot stretch "t=2.9&bg=0" "520,600" "fff7fb"
shoot browser "t=0.6&bg=1" "900,700" "fff7fb"
shoot alpha "t=0.3&bg=0" "520,600" "00000000"
shoot hungry "pose=hungry&bg=0" "520,600" "fff7fb"
shoot dirty "pose=dirty&bg=0" "520,600" "fff7fb"
shoot clean2 "pose=clean2&bg=0" "520,600" "fff7fb"
shoot play "pose=play&bg=0" "520,600" "fff7fb"
shoot gifts "pose=gift&bg=0" "520,600" "fff7fb"
shoot toys "pose=toys&bg=0" "520,600" "fff7fb"
shoot dance "pose=dance&bg=0" "520,600" "fff7fb"
shoot disco "pose=disco&bg=0" "520,600" "fff7fb"
shoot mango "pose=mango&bg=0" "520,600" "fff7fb"
shoot clone "pose=clone&bg=0" "520,600" "fff7fb"
shoot visit "pose=visit&bg=0" "520,600" "fff7fb"
shoot sleep "pose=sleep&bg=0" "520,600" "fff7fb"
shoot talent "pose=talent&bg=0" "520,600" "fff7fb"

for shot in idle stretch browser hungry dirty clean2 play gifts toys dance disco mango clone visit sleep talent; do
  [ -s "$SHOTS/$shot.png" ] && ok "截图 $shot.png" || bad "缺少 $shot.png"
done
if sips -g hasAlpha "$SHOTS/alpha.png" 2>/dev/null | grep -qi "yes"; then
  ok "页面透明底（alpha 通道存在）"
else
  bad "透明底检查失败"
fi

step "3. 咩声离线渲染"
"$EDGE" --headless=new --no-sandbox --disable-gpu --no-first-run \
  --user-data-dir="$PROFILE" --virtual-time-budget=5000 \
  --autoplay-policy=no-user-gesture-required \
  --dump-dom "file://$ROOT/tools/bleat-check.html" >"$TMP/mianmian-bleat.html" 2>/dev/null
if grep -q '"ok":true' "$TMP/mianmian-bleat.html"; then
  BLEAT=$(grep -o '{"ok":true[^<]*}' "$TMP/mianmian-bleat.html" | head -1)
  ok "咩声通过：$BLEAT"
else
  bad "咩声渲染失败"
fi

step "3a. 滴滴滴离线渲染"
"$EDGE" --headless=new --no-sandbox --disable-gpu --no-first-run \
  --user-data-dir="$PROFILE" --virtual-time-budget=3000 \
  --autoplay-policy=no-user-gesture-required \
  --dump-dom "file://$ROOT/tools/beep-check.html" >"$TMP/mianmian-beep.html" 2>/dev/null
if grep -q '"ok":true' "$TMP/mianmian-beep.html"; then
  BEEP=$(grep -o '{"ok":true[^<]*}' "$TMP/mianmian-beep.html" | head -1)
  ok "滴滴滴通过：$BEEP"
else
  bad "滴滴滴渲染失败"
fi

step "3b. 需求节奏（10 分钟饿 / 30 分钟脏 / 5 分钟想玩）"
"$EDGE" --headless=new --no-sandbox --disable-gpu --no-first-run \
  --user-data-dir="$PROFILE" --virtual-time-budget=2000 \
  --dump-dom "file://$ROOT/tools/needs-check.html" >"$TMP/mianmian-needs.html" 2>/dev/null
if grep -q '"ok":true' "$TMP/mianmian-needs.html"; then
  ok "需求状态机通过（喂食 / 连点 4 下 / 5 分钟提醒）"
else
  bad "需求状态机测试失败"
fi

step "3c. 交互集成（拖食物 / 擦肥皂 / 礼物盒 / 开心跳舞 / 想玩气泡）"
"$EDGE" --headless=new --no-sandbox --disable-gpu --no-first-run \
  --user-data-dir="$PROFILE" --allow-file-access-from-files \
  --virtual-time-budget=66000 \
  --dump-dom "file://$ROOT/tools/integration-check.html" >"$TMP/mianmian-integration.html" 2>/dev/null
if grep -q '"ok":true' "$TMP/mianmian-integration.html"; then
  ok "拖食物、擦肥皂、礼物盒、跳舞与点击联动通过"
else
  bad "点击集成测试失败"
  grep -o '{"ok":false[^<]*' "$TMP/mianmian-integration.html" | head -1
fi

step "4. 原生桌宠：启动、透明、声音、8 秒节奏"
pkill -f "MianmianSheep" >/dev/null 2>&1 || true
sleep 0.5
rm -f "$LOG"
SNAPSHOT="$TMP/mianmian-wk-snapshot.png"
rm -f "$SNAPSHOT"
MIANMIAN_LOG="$LOG" SHEEP_WEB_DIR="$ROOT/web" MIANMIAN_SNAPSHOT="$SNAPSHOT" MIANMIAN_VISIT=1 MIANMIAN_TEST=1 "$BIN" >/dev/null 2>&1 &
PID=$!
disown "$PID" 2>/dev/null || true
cleanup() { kill "$PID" >/dev/null 2>&1 || true; }
trap cleanup EXIT

READY=0
for _ in $(seq 1 60); do
  if grep -q "ready web=" "$LOG" 2>/dev/null; then READY=1; break; fi
  sleep 0.2
done
if [ "$READY" = 1 ]; then
  ok "页面在 WKWebView 中就绪"
  grep -q "drawsBackground=0" "$LOG" && ok "WKWebView 关闭白底" || bad "WKWebView 仍是白底"
  grep -q "windowOpaque=false" "$LOG" && ok "窗口透明" || bad "窗口不透明"
  grep -q "visible=true" "$LOG" && ok "窗口已显示" || bad "窗口未显示"
else
  bad "App 未在 12 秒内就绪（日志：$LOG）"
fi

for _ in $(seq 1 40); do
  [ -s "$SNAPSHOT" ] && break
  sleep 0.25
done
if [ -s "$SNAPSHOT" ] && sips -g hasAlpha "$SNAPSHOT" 2>/dev/null | grep -qi "yes"; then
  ok "WKWebView 实际渲染快照（透明底）"
  cp "$SNAPSHOT" "$SHOTS/wkwebview.png"
else
  bad "WKWebView 渲染快照失败"
fi

step "4b. 手机同步"
SYNC_OK=0
for _ in $(seq 1 20); do
  if curl -sS -m 2 http://127.0.0.1:8765/api/state 2>/dev/null | grep -q '"danceSeq"'; then SYNC_OK=1; break; fi
  sleep 0.2
done
if [ "$SYNC_OK" = 1 ]; then
  ok "同步 API 正常（http://127.0.0.1:8765/api/state）"
else
  bad "同步 API 未就绪"
fi
if curl -sS -m 3 -X POST -H 'Content-Type: application/json' -d '{"action":"pat"}' http://127.0.0.1:8765/api/action 2>/dev/null | grep -q '"ok":true'; then
  ok "手机操作能传到电脑"
else
  bad "手机操作未送达"
fi
"$EDGE" --headless=new --no-sandbox --disable-gpu --no-first-run \
  --user-data-dir="$PROFILE" --virtual-time-budget=4000 \
  --screenshot="$SHOTS/phone.png" --window-size=390,844 \
  --force-device-scale-factor=2 --default-background-color=fdf0f5 \
  "http://127.0.0.1:8765/web/phone-preview.html" >/dev/null 2>&1
[ -s "$SHOTS/phone.png" ] && ok "手机同步页截图" || bad "手机同步页截图失败"

sleep 27
AUDIO=$(grep -o "audio state=[a-z]*" "$LOG" | tail -1 || true)
if [ "$AUDIO" = "audio state=running" ]; then
  ok "Web Audio 已运行"
else
  bad "音频状态异常：${AUDIO:-无}"
fi

if python3 - "$LOG" <<'PY'
import datetime, re, sys
lines = open(sys.argv[1], encoding="utf-8", errors="replace").read().splitlines()
times, ats = [], []
for line in lines:
    m = re.match(r"\[(.+?)\] stretch at=(\d+) manual=0", line)
    if m:
        times.append(datetime.datetime.strptime(m.group(1), "%Y-%m-%dT%H:%M:%SZ"))
        ats.append(int(m.group(2)))
if len(ats) < 3:
    print(f"只记录到 {len(ats)} 次伸懒腰，无法判断节奏")
    sys.exit(1)
real = [(b - a).total_seconds() for a, b in zip(times, times[1:])]
plan = [b - a for a, b in zip(ats, ats[1:])]
print(f"伸懒腰次数 {len(ats)}，计划间隔 {plan} ms，实际间隔 {[round(x, 2) for x in real]} s")
if any(abs(x - 8.0) > 0.35 for x in real) or any(x != 8000 for x in plan):
    print("节奏不达标")
    sys.exit(1)
print("节奏达标")
PY
then
  ok "每 8 秒咩 + 伸懒腰"
else
  bad "8 秒节奏不达标"
fi

if grep -q "js-error" "$LOG"; then
  bad "页面出现 JS 错误"
  grep "js-error" "$LOG" | head -3
else
  ok "没有 JS 错误"
fi

step "4c. 散步（两个来回）"
WALK_MARK=$(wc -l < "$LOG" | tr -d ' ')
WALK_STARTED=0
WALK_ENDED=0
for attempt in 1 2 3; do
  if ! curl -sS -m 3 -X POST -H 'Content-Type: application/json' -d '{"action":"walk"}' http://127.0.0.1:8765/api/action 2>/dev/null | grep -q '"ok":true'; then
    bad "散步触发失败"
    break
  fi
  for _ in $(seq 1 40); do
    if tail -n +$((WALK_MARK + 1)) "$LOG" 2>/dev/null | grep -q "walkStart x="; then
      WALK_STARTED=1
      break
    fi
    sleep 0.25
  done
  for _ in $(seq 1 100); do
    if tail -n +$((WALK_MARK + 1)) "$LOG" 2>/dev/null | grep -q "walkEnd canceled=false"; then
      WALK_ENDED=1
      break 2
    fi
    if tail -n +$((WALK_MARK + 1)) "$LOG" 2>/dev/null | grep -q "walkEnd canceled=true"; then
      break
    fi
    sleep 0.25
  done
  # 用户可能正好在拖动窗口，散步会被正常中止；稍等再试一次
  sleep 1
done
if [ "$WALK_STARTED" = 1 ]; then ok "开始走动"; else bad "散步没有开始"; fi
if [ "$WALK_ENDED" = 1 ]; then ok "走完回到原位"; else bad "散步没有结束（可能被外部拖动打断）"; fi
LEGS=$(tail -n +$((WALK_MARK + 1)) "$LOG" 2>/dev/null | grep -c "walkLeg " || true)
if [ "${LEGS:-0}" -ge 4 ]; then ok "两个来回（${LEGS} 段）"; else bad "散步段数不足：${LEGS:-0}"; fi

step "4d. 好朋友串门"
VISIT_CODE=$(grep -o 'visit test code=[A-Z0-9]*' "$LOG" 2>/dev/null | tail -1 | cut -d= -f2)
if [ -n "$VISIT_CODE" ]; then
  ok "朋友串门码已生成（${VISIT_CODE}）"
else
  bad "朋友串门码未生成"
fi
if [ -n "$VISIT_CODE" ] && curl -sS -m 3 "http://127.0.0.1:8765/api/visit/host?code=$VISIT_CODE" 2>/dev/null | grep -q '"hunger"'; then
  ok "朋友能取到串门主人的状态"
else
  bad "串门状态接口失败"
fi
if [ -n "$VISIT_CODE" ] && curl -sS -m 3 -X POST -H 'Content-Type: application/json'   -d '{"name":"朋友的绵绵","state":{"hunger":0.4,"clean":0.9,"hungry":true,"dirty":false,"playRemaining":0,"message":null,"danceRemaining":0,"gifts":0,"toys":0}}'   "http://127.0.0.1:8765/api/visit/guest?code=$VISIT_CODE" 2>/dev/null | grep -q '"ok":true'; then
  ok "朋友的状态能送到家里"
else
  bad "串门推送失败"
fi
VISIT_STARTED=0
for _ in $(seq 1 30); do
  if grep -q "needs event=visit-start" "$LOG" 2>/dev/null; then VISIT_STARTED=1; break; fi
  sleep 0.2
done
if [ "$VISIT_STARTED" = 1 ]; then ok "两只小羊在窗口里见面"; else bad "没有开始串门"; fi
VISIT_ENDED=0
for _ in $(seq 1 50); do
  if grep -q "needs event=visit-end" "$LOG" 2>/dev/null; then VISIT_ENDED=1; break; fi
  sleep 0.2
done
if [ "$VISIT_ENDED" = 1 ]; then ok "串门结束后客人离开"; else bad "串门没有结束"; fi

cleanup
trap - EXIT

step "汇总"
if [ -f "$ROOT/tools/icon/icon-1024.png" ]; then
  cp "$ROOT/tools/icon/icon-1024.png" "$SHOTS/icon.png"
fi
for f in "$SHOTS"/*.png; do
  [ -f "$f" ] && printf "  %-14s %s\n" "$(basename "$f")" "$(du -h "$f" | cut -f1)"
done

if [ "$FAIL" -eq 0 ]; then
  printf "\n🎉 全部验收通过。运行 bash run.sh 让绵绵站上桌面。\n"
  exit 0
else
  printf "\n⚠️  有检查未通过，请查看上面的 ❌。\n"
  exit 1
fi
