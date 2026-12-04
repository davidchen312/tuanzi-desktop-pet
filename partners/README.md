# 伙伴（Partners）· 团子桌宠家族

团子的伙伴们，和团子一起住在你的桌面上。可以由**团子右键菜单 → 伙伴**召唤，
也可以双击 **根目录的「伙伴小屋.bat」** 直接叫出来。伙伴是独立进程 / 独立窗口，
可以三只同屏共存；退出团子不会影响伙伴，用「伙伴们都回家」单独送走。

| 伙伴 | 皮肤 | 样子 | 特色玩法 |
|------|------|------|----------|
| 小绿 | `xiaolv` | 绿色小恐龙（圆脑袋、红围巾、三块尾板） | 走动、拎起下落、吃桌面 3 个金币长大 10%/个 |
| 大虎 | `dahu` | 蓝灰虎式坦克（《口袋里的超级坦克》非官方同人） | 主炮开火（独立炮弹窗口）、吸收 3 颗能量星长大 |
| 小耄 | `xiaomao` | 橘猫团子（真实照片贴图，黄纸板耳朵） | 呼吸挤压、眨眼、走路摇摆、吃小鱼干、逗猫球、金币长大 |
| 绵绵羊 | — | macOS 专用（Swift + Web），见 `mianmianyang/` | 仅在 macOS 构建运行，不参与 Windows 召唤 |

小绿与大虎原本是两套几乎同源的代码，这里合并成了**一套换肤程序**；
小耄是照片型皮肤：`partners/assets/xiaomao.png` 是抠好的透明贴图，
`pet/sprites.py` 的 `_draw_xiaomao()` 负责呼吸/挤压/摆动/粒子动画。
造型、台词、数值、菜单、拾取物全部由 `pet/config.py` 里的皮肤注册表切换，
开炮系统由 `HAS_CANNON` 开关。

## 运行

- 双击 `start_小绿.bat` / `start_大虎.bat` / `start_小耄.bat`（或 `start.bat xiaolv|dahu|xiaomao`）
- 命令行：`pythonw main.pyw --skin xiaolv` / `--skin dahu` / `--skin xiaomao`
- 团子右键 → 伙伴 → 叫小绿出来 / 叫大虎出来 / 叫小耄出来
- 根目录 `伙伴小屋.bat`：单开 / 全家都出来 / 伙伴们都回家

要求：Windows 10/11 + Python 3.10+（带 tkinter）+ Pillow。
启动器会自动寻找 Python（便携 runtime → DSH 自带 Python → PATH → 常见安装目录）。

命令行选项：

```bat
python main.pyw --skin dahu --debug        :: 调试日志
python main.pyw --skin xiaolv --reset      :: 清空存档重新开始
python main.pyw --skin xiaolv --scale 1.25 :: 大号启动（0.75 / 1.0 / 1.25）
python main.pyw --skin dahu  --opaque      :: 透明失效时的卡片后备模式
python main.pyw --skin dahu  --demo        :: 循环展示动作，方便截图
python main.pyw --skin xiaolv --preview out.png :: 生成造型预览图
```

## 目录结构

```text
partners/
  main.pyw              入口（--skin 选择皮肤）
  start.bat             启动器（自动找 Python）
  start_小绿.bat / start_大虎.bat / start_小耄.bat
  assets/xiaomao.png    小耄的抠图贴图（make_xiaomao_assets.py 生成）
  pet/
    config.py           三皮肤注册表（名字/配色/台词/数值/拾取物/菜单/动画）
    state.py            数值、离线衰减、存档（pickups_eaten 兼容旧字段）
    geometry.py         工作区、夹取、抛掷物理（各皮肤通用）
    win32.py            DPI、点击穿透、单实例（按皮肤互斥）、开机启动、PID 管家
    sprites.py          程序化造型：小恐龙 + 虎式坦克 + 小耄照片贴图 + 气泡粒子
    app.py              Tk 窗口、动画循环、行为状态机、菜单、开炮
  tools/
    preview.py          生成造型预览图（--skin）
    integration_probe.py 交互冒烟测试（--skin）
    close_partners.py   伙伴们都回家（供团子/伙伴小屋调用）
    make_xiaomao_assets.py 小耄源图抠图 + 预览
  tests/                多皮肤共用测试套件（按 PARTNER_SKIN 跑）
  mianmianyang/         绵绵羊（macOS Swift + Web 项目，原样收纳）
```

## 数据目录

- 存档：`%APPDATA%\DeskCatPet\partners\{APP_ID}\state.json`
  （小绿 = `XiaoLvDesktopPet`，大虎 = `DaHuDesktopPet`，互不串档；
  项目目录不可用时回退到 `partners\state_{skin}.json`）
- 日志：同目录 `pet.log`
- PID 管家：同目录 `pid`（团子「伙伴们都回家」靠它优雅关闭伙伴）
- 开机启动：HKCU Run 键，按皮肤分开；从 `5\lesson2` 旧版迁移不自动带存档，
  想继续养就把旧 `state.json` 手动复制到上面目录（字段兼容，直接可用）。

## 测试

```bat
set PARTNER_SKIN=xiaolv
python -m unittest discover -s partners/tests -v
set PARTNER_SKIN=dahu
python -m unittest discover -s partners/tests -v

:: 可选：交互冒烟测试（会短暂打开窗口并保存截图）
python partners/tools/integration_probe.py --skin xiaolv
python partners/tools/integration_probe.py --skin dahu
```

## 打包说明

- 团子安装包若带伙伴，需把 `小绿.exe` / `大虎.exe` 放进团子 exe 同目录
  （或 `_internal`）：团子右键「伙伴」在打包环境优先找这两个 exe，
  找不到时会提示「这个安装包没带伙伴」。
- 源码运行时，团子会自动找带 tkinter + Pillow 的 pythonw 来启动 `main.pyw`。
