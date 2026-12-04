# 团子 · 桌面猫猫桌宠（Tuanzi Desktop Pet）

一只住在你桌面上的糯米团子小猫：会饿、会跳、会闹脾气，会陪你聊天、做心理辅导、
去邻居电脑串门，还会收下你亲手画的礼物。

v1.7 起是一个**桌宠家族**：团子可以随时把伙伴叫到桌面上——**小绿**（绿色小恐龙）、
**大虎**（虎式坦克）都是独立窗口，三只同屏共存；另有 macOS 专用的 **绵绵羊** 收纳在仓库里。

Windows 与 macOS 双平台，共用同一套 AI / 网络 / 礼物识别模块。

## 功能

- **桌宠本体**：点击弹跳、连击彩蛋、拖动、饱食度、心情系统、随机小动作、小账本
- **伙伴（v1.7）**：右键「伙伴」叫小绿 / 大虎 / 小耄出来陪玩；「伙伴小屋.bat」可全家齐出、
  伙伴们都回家；伙伴程序是一套换肤代码（`--skin xiaolv|dahu|xiaomao`），互不串档
- **AI 聊天**：右键「和团子聊天」，接 DeepSeek API（OpenAI 兼容），按角色人设回复
- **心理辅导（v1.7.4 全面版）**：五步结构化陪伴、九种小练习、情绪打分与
  「本周心情报告」、本地危机安全网（12356）
- **学习模式（v1.7.4）**：讲概念 / 讲题 / 出题批改 / 学习计划；学习番茄钟
  （25+5 分钟）；问答自动存入「我的学习笔记」
- **社交模式（v1.7.5）**：教你和同学/人相处、看懂复杂人性——五字心法
  「不着急 · 不害怕 · 大胆 · 心细 · 脸皮厚」+ 场景话术库 + 社交小练习 + 社交笔记
- **换皮肤（v1.7.6）**：右键「皮肤」7 款颜色任选（色调倍率渲染，与心情色叠加，跨重启记住）
- **联网搜索（v1.7.1）**：搜索模式下气泡变淡蓝，API 声明 DeepSeek 联网工具
- **心情日记**：辅导模式自动记录（含情绪分与标签），本地存储
- **局域网串门**：同一 WiFi 下自动发现邻居（UDP 45678），客猫到访陪玩（TCP 45679）
- **跨城市串门**：双方填同一个「串门暗号」，经公共 MQTT broker 互访
- **画礼物**：24 色画板，本地识别形状（圆/方/三角/星/爱心…）+ AI 起名，存入礼物舱

## 目录结构

| 文件 | 说明 |
|---|---|
| `pet.py` | Windows 版主程序（纯 Win32 + Pillow，单文件可跑），v1.7 起含「伙伴」菜单 |
| `pet_mac.py` | macOS 版主程序（PyQt6 + Pillow），打包用；v1.7.5 起与 Windows 版功能一致（辅导/学习/社交/搜索/番茄钟/笔记/心情报告） |
| `pet_gift.py` | 礼物共享模块（调色板 / 画布 / 形状识别 / 礼物舱 / AI 起名） |
| `pet_net.py` | 串门共享模块（UDP 发现 + TCP 会话 + MQTT 暗号房间） |
| `partners/` | 伙伴们：小绿 + 大虎（一套换肤 tkinter 程序）+ 绵绵羊（macOS 项目），详见 `partners/README.md` |
| `伙伴小屋.bat` | 家族总启动器（单开 / 全家都出来 / 伙伴们都回家） |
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

带伙伴的安装包：先用 `伙伴桌宠.spec` 构建出 `小绿.exe` / `大虎.exe`
（PyInstaller onedir，tkinter + Pillow），放进团子 exe 同目录（或 `_internal`），
打包后的团子右键「伙伴」即可召唤它们；不打包伙伴时菜单会给出提示。

### MSIX（TuanziPet-1.7.0-x64.msix，含证书安装）

```powershell
python tools\msix\build_msix.py     # makeappx pack + jsign 签名，无需管理员
```

工具链与安装/升级说明见 `tools/msix/README.md`。用户侧流程：
双击「安装证书.bat」（装 TuanziPet-Cert.cer 到受信任人）→ 双击 msix 安装。
`install_cert.ps1` / `安装证书.bat` / 证书 / msix 随发布目录分发。

### macOS（需在 macOS 上执行）

```bash
bash build_mac.sh            # 临时签名，自用
# 正式签名+公证见 tuanzi_mac.zip 内 macOS打包说明.md
```

绵绵羊（`partners/mianmianyang/`）是独立的 macOS Swift + Web 项目，
构建方式见其 `run.sh` / `build.sh`，与团子 macOS 版互不依赖。

## 依赖

- Pillow（必需）
- 伙伴（小绿 / 大虎）：Python 3.10+ 带 tkinter + Pillow（源码运行时）
- paho-mqtt（跨城市串门用，可选；Windows exe 已内置）
- PyQt6（仅 macOS 版）
- DeepSeek API Key（AI 聊天/辅导/礼物起名；首次使用在聊天框粘贴保存）

## 隐私与安全

- 聊天记录仅存本次运行内存；心情日记、礼物、AI Key 只存本机
- 伙伴存档独立存放在 `%APPDATA%\DeskCatPet\partners\`，互不串档
- 串门协议无鉴权、仅限可信局域网；跨城市串门只传「来玩啦/回家」控制消息
- AI 辅导不能替代专业心理咨询；严重困扰请拨打全国心理援助热线 12356
