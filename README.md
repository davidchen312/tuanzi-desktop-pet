# 团子 · 桌面猫猫桌宠（Tuanzi Desktop Pet）

一只住在你桌面上的糯米团子小猫：会饿、会跳、会闹脾气，会陪你聊天、做心理辅导、
去邻居电脑串门，还会收下你亲手画的礼物。

v1.7 起是一个**桌宠家族**：团子可以随时把伙伴叫到桌面上——**小绿**（绿色小恐龙）、
**大虎**（虎式坦克）都是独立窗口，三只同屏共存；另有 macOS 专用的 **绵绵羊** 收纳在仓库里。

Windows 与 macOS 双平台，共用同一套 AI / 网络 / 礼物识别模块。

当前版本：**v1.10.0** · 许可证：[Apache-2.0](LICENSE)

## 🖥️ Windows 版使用说明

支持 Windows 10 / 11（x64）。**推荐用 MSIX 方式**（更新最方便）。

### 方式一：MSIX 安装包（推荐）

仓库根目录提供已签名的 `TuanziPet-1.8.1-x64.msix`（自签名，有效期到 2036 年）：

1. 下载 [TuanziPet-1.8.1-x64.msix](https://github.com/davidchen312/tuanzi-desktop-pet/raw/main/TuanziPet-1.8.1-x64.msix)
   和 [TuanziPet-Cert.cer](https://github.com/davidchen312/tuanzi-desktop-pet/raw/main/TuanziPet-Cert.cer)
2. 把两者放到同一目录，右键 `安装证书.bat` → **以管理员身份运行**
   （或运行 `install_cert.ps1`，脚本会自动弹 UAC 提权，把证书装进「受信任人」）
3. 双击 `TuanziPet-1.8.1-x64.msix`，点「安装」即可

> **为什么装证书？** MSIX 必须带签名。本包用的是自签名证书 `CN=TuanziPet`，
> 先把它的**公钥证书**导入「受信任人」商店，系统才会信任这个包。
> 仓库里的 `.cer` 只有公钥，**不含私钥**——签名私钥留在打包机上，从未入库。

- 更新版本：直接安装新 msix，自动原地升级
- 卸载：Windows 设置 → 应用 → 已安装的应用 → 「团子桌宠」→ 卸载

### 方式二：MSI 安装包

`TuanziDeskPet-Setup-1.8.1.msi`：每用户安装，**无需管理员权限**。

双击一路下一步即可；卸载在控制面板「程序和功能」或 设置 → 应用 里进行。
安装失败时可运行 `诊断安装.bat` 生成日志用于排查。

### 方式三：绿色版（免安装）

下载 [团子桌宠_安装包.zip](https://github.com/davidchen312/tuanzi-desktop-pet/raw/main/%E5%9B%A2%E5%AD%90%E6%A1%8C%E5%AE%A0_%E5%AE%89%E8%A3%85%E5%8C%85.zip)
解压后：

- 双击 `安装.bat` —— 解压到 `%LOCALAPPDATA%` 并创建桌面快捷方式
- 或直接双击 `启动桌宠.bat` —— 原地启动
- 卸载运行 `卸载.bat`

### 源码运行（Python 3.9+）

```powershell
python -m pip install pillow
python -m pip install paho-mqtt   # 可选：跨城市串门需要
python pet.py                     # 无控制台窗口可用 pythonw pet.py
```

`启动桌宠.bat` 会自动在 3.8–3.15 里找装了 Pillow 的 Python 并用 `pythonw` 静默启动。

### 本地模式（免 Key、不联网）

不想申请 DeepSeek Key、也不想联网？用本机 Ollama 跑本地模型即可：

1. 安装 Ollama：https://ollama.com/download/windows
2. 终端运行 `ollama pull qwen2.5:0.5b` 下载模型（约 397MB）
3. Ollama 启动后，团子右键 → **本地模式（Ollama·免Key）**，气泡变淡青色即可聊天
4. 默认地址 `http://127.0.0.1:11434/v1`、模型 `qwen2.5:0.5b`；如需更换可在 `%APPDATA%\DeskCatPet\ai.json` 里改 `local_base_url` / `local_model`

> 本地模式完全在本机运行，聊天内容不离开电脑；首次下载模型需要联网，之后可离线使用。

### 伙伴家族

双击 `伙伴小屋.bat`：可只放团子、全家齐出（团子 + 小绿 + 大虎），或让伙伴们回家。
伙伴存档在 `%APPDATA%\DeskCatPet\partners\`，互不串档。

### 常见问题

- **AI 聊天要 Key 吗？** 要。首次打开聊天框粘贴你自己的 DeepSeek API Key
  （[platform.deepseek.com](https://platform.deepseek.com) 申请），只存本机。
- **SmartScreen / Defender 误报**：自签名 + 未过微软审核，大概率弹「未知发布者」，
  点「仍要运行」即可；介意误报请用 MSI 或绿色版。
- **装不上？** 运行 `诊断安装.bat` 按提示截图，便于排查。

## 功能

- **桌宠本体**：点击弹跳、连击彩蛋、拖动、饱食度、心情系统、随机小动作、小账本
- **伙伴（v1.7）**：右键「伙伴」叫小绿 / 大虎 / 小耄出来陪玩；「伙伴小屋.bat」可全家齐出、
  伙伴们都回家；伙伴程序是一套换肤代码（`--skin xiaolv|dahu|xiaomao`），互不串档
- **AI 聊天**：右键「和团子聊天」，接 DeepSeek API（OpenAI 兼容），按角色人设回复
- **完全权限模式（v1.8）**：团子变身「电脑小助手」，可用本地工具开 App、列目录、读文件
  （白名单 + 仅限用户目录，操作全程可见）
- **心理辅导（v1.7.4 全面版）**：五步结构化陪伴、九种小练习、情绪打分与
  「本周心情报告」、本地危机安全网（12356）
- **学习模式（v1.7.4）**：讲概念 / 讲题 / 出题批改 / 学习计划；学习番茄钟
  （25+5 分钟）；问答自动存入「我的学习笔记」
- **社交模式（v1.7.5）**：教你和同学/人相处、看懂复杂人性——五字心法
  「不着急 · 不害怕 · 大胆 · 心细 · 脸皮厚」+ 场景话术库 + 社交小练习 + 社交笔记
- **换皮肤（v1.9.1）**：118 款毛色任选（含春节红、圣诞红绿、万圣橙等节日限定，
  以及四批扩展共 58 款——奶咖、薰衣草、芋泥波波、珍珠粉、孔雀蓝、藏鸦蓝、桃夭粉、素瓷青等；色调倍率渲染，
  与心情色叠加，跨重启记住）
- **重叠模式（v1.8.3）**：右键「重叠模式」可选两个聊天模式一起生效（如学习 + 联网搜索），气泡变紫色
- **本地模式（v1.9.0）**：右键「本地模式（Ollama·免Key）」接本机 Ollama，免 API Key、
  不联网、聊天内容只留本机，气泡变淡青色（需先安装 Ollama 并下载模型）
- **联网搜索（v1.7.1）**：搜索模式下气泡变淡蓝，API 声明 DeepSeek 联网工具
- **表情包导出（v1.10.0）**：右键「导出表情包…」一键把当前状态存成带白边和台词的 PNG
- **主动开口（v1.10.0）**：不用点它也主动说话——早安问候、久坐催动、周五夜里的关心；
  睡觉和专注时不会打扰你
- **自制皮肤（v1.10.0）**：把任意图片拖到团子身上就能变成新皮肤，跨重启保留
- **月度陪伴报告（v1.10.0）**：一个月的陪伴数据画成一张可分享的卡片（对话次数、心情分、摸摸头次数…）
- **房间小游戏（v1.10.0）**：和暗号房间里的好友实时联机，玩赛跑或接鱼干，30 秒一局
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
| `TuanziPet-1.8.1-x64.msix` | Windows MSIX 安装包（x64，自签名，需先装信任证书） |
| `TuanziDeskPet-Setup-1.8.1.msi` | Windows MSI 安装包（每用户，无需管理员） |
| `TuanziPet-Cert.cer` | 自签名公钥证书（装到「受信任人」用于信任 msix） |
| `安装证书.bat` / `install_cert.ps1` | 证书一键安装脚本（ps1 自动 UAC 提权） |
| `团子桌宠_安装包.zip` | Windows 绿色版（exe + `_internal` + 安装/卸载脚本） |
| `安装.bat` / `卸载.bat` / `启动桌宠.bat` / `诊断安装.bat` | 绿色版安装 / 卸载 / 启动 / 诊断 |
| `伙伴小屋.bat` | 家族总启动器（单开 / 全家都出来 / 伙伴们都回家） |
| `partners/` | 伙伴们：小绿 + 大虎（一套换肤 tkinter 程序）+ 绵绵羊（macOS 项目），详见 `partners/README.md` |
| `tools/make_dist.py` | Windows 打包脚本（生成 bat/vbs/说明 + 展平 PyInstaller 产物） |
| `tools/msi/main.wxs` | MSI 构建源文件（WiX） |
| `tools/msix/AppxManifest.xml` | MSIX 应用清单源文件 |
| `tuanzi_mac.zip` | macOS 源码包（含 build_mac.sh / 共享模块 / GitHub Actions 工作流） |
| `角色设定.md` / `使用说明.txt` | 角色设定集 / 用户说明（随 Windows 安装包分发） |

## 构建

### Windows exe（绿色版）

```powershell
python -m pip install pillow paho-mqtt pyinstaller
python -m PyInstaller --noconfirm --clean --onedir --windowed --name 团子桌宠 --icon app.ico pet.py
python tools\make_dist.py
```

带伙伴的安装包：先用 PyInstaller 构建出 `小绿.exe` / `大虎.exe`
（tkinter + Pillow，`--skin xiaolv|dahu`），放进团子 exe 同目录（或 `_internal`），
打包后的团子右键「伙伴」即可召唤它们；不打包伙伴时菜单会给出提示。

> 懒人方案：仓库 Actions 里的 **build-windows** 工作流可云端一键完成
> exe → MSI → MSIX → 签名 → 发布 Release。需要先在 Settings → Secrets 配置
> `WIN_CERT_P12_BASE64`（签名证书 .pfx 的 base64）和 `WIN_CERT_PASSWORD`（证书密码）。

### MSI

用 [WiX Toolset](https://wixtoolset.org/) 的 `candle` / `light` 编译 `tools/msi/main.wxs`，
把 PyInstaller 产物打进 per-user 安装包，无需管理员权限。

### MSIX

用 Windows SDK 的 `makeappx pack`（清单源文件 `tools/msix/AppxManifest.xml`），
再用 `signtool` 等工具以发布证书签名。发布目录需同时分发：
`TuanziPet-1.8.1-x64.msix` + `TuanziPet-Cert.cer` + `install_cert.ps1` + `安装证书.bat`。

> 签名私钥（.pfx）**严禁入库**，仓库 .gitignore 已屏蔽常见私钥扩展名。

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

## 📄 许可证

[Apache License 2.0](LICENSE) © 2026 Tuanzi Desk Pet Authors
