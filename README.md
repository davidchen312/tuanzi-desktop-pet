# 团子 · 桌面猫猫桌宠（Tuanzi Desktop Pet）

一只住在你桌面上的糯米团子小猫：会饿、会跳、会闹脾气，会陪你聊天、做心理辅导、
去邻居电脑串门，还会收下你亲手画的礼物。

Windows 与 macOS 双平台，共用同一套 AI / 网络 / 礼物识别模块。

## 功能

- **桌宠本体**：点击弹跳、连击彩蛋、拖动、饱食度、心情系统、随机小动作、小账本
- **AI 聊天**：右键「和团子聊天」，接 DeepSeek API（OpenAI 兼容），按角色人设回复
- **心理辅导模式**：共情倾听、开放式提问、呼吸/感官小练习、危机安全网（12356）
- **心情日记**：辅导模式自动记录，本地存储
- **局域网串门**：同一 WiFi 下自动发现邻居（UDP 45678），客猫到访陪玩（TCP 45679）
- **跨城市串门**：双方填同一个「串门暗号」，经公共 MQTT broker 互访
- **画礼物**：24 色画板，本地识别形状（圆/方/三角/星/爱心…）+ AI 起名，存入礼物舱

## 目录结构

| 文件 | 说明 |
|---|---|
| `pet.py` | Windows 版主程序（纯 Win32 + Pillow，单文件可跑） |
| `pet_mac.py` | macOS 版主程序（PyQt6 + Pillow），打包用 |
| `pet_gift.py` | 礼物共享模块（调色板 / 画布 / 形状识别 / 礼物舱 / AI 起名） |
| `pet_net.py` | 串门共享模块（UDP 发现 + TCP 会话 + MQTT 暗号房间） |
| `tools/make_dist.py` | Windows 打包脚本（生成 bat/vbs/说明 + 展平 PyInstaller 产物） |
| `tools/make_mac_icon.py` | macOS 图标生成 |
| `角色设定.md` | 团子角色设定集（人设 / 玩法 / 代码对应关系） |
| `使用说明.txt` | 用户说明（随 Windows 安装包分发） |
| `团子桌宠_安装包.zip` | Windows 安装包（exe + _internal + 安装/卸载脚本） |
| `tuanzi_mac.zip` | macOS 源码包（含 build_mac.sh / 共享模块 / GitHub Actions 工作流） |

## 构建

### Windows

```powershell
python -m pip install pillow paho-mqtt pyinstaller
python -m PyInstaller --noconfirm --clean --onedir --windowed --name 团子桌宠 --icon app.ico pet.py
python tools\make_dist.py
```

### macOS（需在 macOS 上执行）

```bash
bash build_mac.sh            # 临时签名，自用
# 正式签名+公证见 tuanzi_mac.zip 内 macOS打包说明.md
```

## 依赖

- Pillow（必需）
- paho-mqtt（跨城市串门用，可选；Windows exe 已内置）
- PyQt6（仅 macOS 版）
- DeepSeek API Key（AI 聊天/辅导/礼物起名；首次使用在聊天框粘贴保存）

## 隐私与安全

- 聊天记录仅存本次运行内存；心情日记、礼物、AI Key 只存本机
- 串门协议无鉴权、仅限可信局域网；跨城市串门只传「来玩啦/回家」控制消息
- AI 辅导不能替代专业心理咨询；严重困扰请拨打全国心理援助热线 12356
