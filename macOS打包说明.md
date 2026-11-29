# 团子桌宠 · macOS 版打包说明（v1.6.0）

> v1.6.0 新增跨城市串门：两个平台的团子加入同一个「串门暗号」房间后，
> 通过公共 MQTT 服务器互相发现、互访（只传来访/回家状态，动画本地渲染）。
> 局域网串门（v1.5）保持不变。

## 为什么不能直接给你一个 .app

`.app` 本质上是 Apple 的 bundle 格式，**打包和签名工具（`codesign` / `notarytool` / `iconutil`）只存在于 macOS**，
在 Windows 上无法生成可在 Mac 上运行的签名应用。同时原 `pet.py` 用的是 Win32 API（`user32` / `gdi32` / `winsound`），
在 Mac 上根本跑不起来。

所以这里的做法是：

- `pet_mac.py` —— 重写的 macOS 版（PIL 合成画面 + PyQt6 透明窗口，玩法与 Windows 版完全一致）
- `build_mac.sh` —— 一键完成「打 icns 图标 → PyInstaller 打包 .app → codesign 签名 → 生成 dmg → 可选公证」
- `.github/workflows/build-macos.yml` —— 没有 Mac 时，用云端 Mac 构建

---

## 方式 A：身边有 Mac，自己用（免费，最快）

把整个 `desktop-pet` 文件夹拷到 Mac 上，然后：

```bash
cd desktop-pet
bash build_mac.sh
```

产物：

- `dist/团子桌宠.app`
- `dist/团子桌宠.dmg`

默认使用 **临时签名（ad-hoc）**：免费、无需开发者账号，**在你自己的 Mac 上双击就能运行**。

> 首次打开如果被拦，右键 App → 「打开」，或执行
> `xattr -dr com.apple.quarantine /Applications/团子桌宠.app`

**把 App 拷给别人的 Mac** 时，对方会看到「无法验证开发者」，同样右键→打开即可。想彻底消除提示，需要方式 B。

---

## 方式 B：有 Apple Developer 账号，正式签名 + 公证

99 美元/年，签名后在**任何 Mac 上双击即开，无任何提示**。

```bash
# 1. 先把公证凭据存进钥匙串（只需做一次）
xcrun notarytool store-credentials "deskcat" \
  --apple-id "你的AppleID" \
  --team-id "你的TEAMID" \
  --password "App专用密码"      # appleid.apple.com 里生成

# 2. 正式签名 + 自动公证
SIGN_IDENTITY="Developer ID Application: 你的名字 (TEAMID)" \
NOTARY_PROFILE=deskcat \
bash build_mac.sh
```

脚本会由内到外签名（动态库 → Frameworks → 主程序 → App 包），
再提交公证、装订票据（stapler），最后校验。首次公证一般 1~5 分钟。

---

## 方式 C：没有 Mac —— 用 GitHub Actions 云端构建

1. 把 `desktop-pet` 目录推到 GitHub 仓库（`.github/workflows/build-macos.yml` 要一起推）
2. 打开仓库的 **Actions** → 选 `Build macOS App` → **Run workflow**
3. 等 5~10 分钟，在运行记录的 **Artifacts** 里下载 `TuanziPet-macOS.zip`

云端用的是 `macos-14`（Apple Silicon），产出 arm64 版本，临时签名。
想让它帮你做正式签名+公证，按 workflow 文件里注释的说明配上 5 个 Secrets 即可。

---

## 三种签名档位对比

| 方式 | 费用 | 自己的 Mac | 别人的 Mac | 能不能公证 |
|---|---|---|---|---|
| 临时签名 ad-hoc | 免费 | 双击可用 | 需右键→打开 | 不行 |
| Apple 开发（免费账号） | 免费 | 双击可用 | 需右键→打开 | 不行 |
| Developer ID + 公证 | $99/年 | 双击可用 | 双击直接用 | 可以 |

---

## 在 Mac 上直接跑源码（不打包）

```bash
pip3 install pillow PyQt6 paho-mqtt
python3 pet_mac.py            # 启动
python3 pet_mac.py --reset    # 饱食度回满
python3 pet_mac.py --quiet    # 本次静音
python3 pet_mac.py --selftest # 无界面自检，输出 5 张测试图到 tools/
```

---

## AI 聊天 / 心理辅导 / 心情日记（v1.4）

- 右键「和团子聊天（AI）」打开聊天窗口，团子按猫设回复，回复冒在头顶气泡里
- 第一次聊天把 DeepSeek 的 API Key 粘贴进输入框发送即可保存
  （Key 申请：platform.deepseek.com → API keys；按量计费）
- 右键「心理辅导模式」切换：团子变成共情倾听者（不评判、不急着给建议，
  合适时带你做 4-7-8 呼吸、5-4-3-2-1 感官聚焦等小练习）
- 辅导模式每轮倾诉自动记入心情日记，右键「看心情日记」回看
- 配置与数据都只存在本机 `~/Library/Application Support/DeskCatPet/`：
  `ai.json`（Key）、`journal.json`（心情日记，最多 500 条）、`state.json`（存档）
- 网络错误自动重试；聊天需要联网，首次运行若防火墙弹窗请允许
- **重要提醒**：AI 辅导不能替代专业心理咨询；情绪困扰持续很久或出现
  伤害自己/轻生的念头时，请拨打全国心理援助热线 12356 或联系专业机构

---

## 串门 / 礼物（v1.5）

- 右键「串门」：同一个 WiFi 下装团子的电脑互相自动发现（UDP 45678），
  选邻居即可让团子去对方桌面上以客猫身份陪玩（默认 60 秒自动回家；
  出门时原位置留小门牌，右键可提前回家）
- 来客时右键「送客」可提前送走；「串门 → 允许串门」控制自己家是否接待
- 需要两台电脑的防火墙放行 UDP 45678 / TCP 45679（首次运行如弹窗请允许）
- 右键「给团子画礼物」：24 色画板（撤销/清除），送出后团子本地识别形状
  （圆/方/三角/星星/爱心/长条/糖果/涂鸦），再用 AI 起名收下
- 右键「团子的礼物舱」回看收藏（3×4 网格翻页；底部「关闭」按钮、
  Esc 或右键点窗口关闭）
- 礼物存于 `~/Library/Application Support/DeskCatPet/gifts/`
- 串门协议无鉴权、只限局域网，勿在不信任的网络里使用

### 跨城市串门（v1.6）

- 右键「串门 → 设置串门暗号」：和好友约定同一个暗号（如 `MIAO88`），
  双方填入后通过公共 MQTT 服务器（broker.emqx.io）互相发现
- 发现后好友出现在「串门」列表里（标注「暗号好友」），
  选中即可去对方家玩，流程与局域网串门完全一致
- 只传「来玩啦/回家」这类控制消息（不含聊天、日记等任何隐私内容）；
  若公共服务器不可用，可稍后重试
- 暗号跨重启记住；「退出暗号房间」可随时退出
- 需要联网；防火墙弹窗请允许出站连接

---

## 和 Windows 版的差异

| | Windows 版 `pet.py` | macOS 版 `pet_mac.py` |
|---|---|---|
| 窗口层 | 纯 Win32 + `UpdateLayeredWindow` | PyQt6 透明无边框窗口 |
| 依赖 | 只需 Pillow | Pillow + PyQt6 |
| 提示音 | `winsound.MessageBeep` | `QApplication.beep()`（系统提示音） |
| 存档位置 | `%APPDATA%\DeskCatPet` | `~/Library/Application Support/DeskCatPet` |
| Dock 图标 | — | 隐藏（`LSUIElement`），不占 Dock 和 Cmd-Tab |
| 玩法 | 喂食 / 弹跳 / 拖动 / 变红 / 存档 / AI 聊天 / 心理辅导 / 心情日记 | 完全一致 |

**已知限制（macOS 平台特性）**

- 窗口是矩形判定：猫周围的透明区域也能点中（Win32 版做到了逐像素穿透）。想做成穿透需要写 Objective-C 的 `setIgnoresMouseEvents`，可以后续加
- 全屏应用、Mission Control 的其他桌面里不一定可见（Qt 的 `WindowStaysOnTopHint` 只保证在普通窗口之上）
- 换皮肤：把新图存成 `assets/cat.png`（透明 PNG），重新打包即可

---

## 文件清单

```
desktop-pet/
├── pet_mac.py                      macOS 版主程序（图片已内嵌）
├── pet_gift.py                     礼物共享模块（24 色 / 识别 / 礼物舱）
├── pet_net.py                      串门共享模块（局域网发现 / 拜访协议）
├── build_mac.sh                    一键打包 + 签名脚本
├── entitlements.plist              正式签名用的权限声明
├── assets/
│   ├── cat.png                     猫的透明贴图（换皮改这个）
│   └── icon_1024.png               macOS 图标
├── tools/make_mac_icon.py          重新生成图标
└── .github/workflows/build-macos.yml   云端构建配置
```
