# -*- coding: utf-8 -*-
"""生成启动脚本 / 安装包 / 说明文档。
   bat、vbs 用 GBK 写，才能在中文 Windows 的 cmd 里正确显示中文。
"""
import os
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
EXE_NAME = "团子桌宠.exe"


def w(name, text, enc="gbk", folder=ROOT, newline="\r\n"):
    path = os.path.join(folder, name)
    data = text.replace("\r\n", "\n").replace("\n", newline)
    with open(path, "w", encoding=enc, newline="") as f:
        f.write(data)
    print("  ->", name, os.path.getsize(path), "bytes")


# ---------------------------------------------------------------
# 1. 启动脚本（开发目录用：优先 exe，其次 python）
# ---------------------------------------------------------------
LAUNCH_BAT = '@echo off\ntitle 团子桌宠 - 启动器\ncd /d "%~dp0"\n\nrem ---------- 1. 优先启动目录版 exe（_internal 必须和它在一起） ----------\nif exist "%~dp0团子桌宠.exe" (\n    start "" "%~dp0团子桌宠.exe"\n    exit /b 0\n)\nif exist "%~dp0dist\\团子桌宠\\团子桌宠.exe" (\n    start "" "%~dp0dist\\团子桌宠\\团子桌宠.exe"\n    exit /b 0\n)\n\nrem ---------- 2. 用 Python 直接运行 pet.py ----------\nrem 找一个装了 Pillow 的 Python，并拿到它同目录下的 pythonw.exe（无控制台窗口）\nset "RUN="\nfor %%V in (3.15 3.14 3.13 3.12 3.11 3.10 3.9 3.8) do (\n    if not defined RUN (\n        py -%%V -c "import PIL" >nul 2>nul\n        if not errorlevel 1 (\n            for /f "delims=" %%P in (\'py -%%V -c "import sys,os;print(os.path.join(os.path.dirname(sys.executable),\'pythonw.exe\'))" 2^>nul\') do (\n                if exist "%%P" set "RUN=%%P"\n            )\n        )\n    )\n)\nif not defined RUN (\n    python -c "import PIL" >nul 2>nul\n    if not errorlevel 1 (\n        for /f "delims=" %%P in (\'python -c "import sys,os;print(os.path.join(os.path.dirname(sys.executable),\'pythonw.exe\'))" 2^>nul\') do (\n            if exist "%%P" set "RUN=%%P"\n        )\n    )\n)\nif not defined RUN (\n    python -c "import PIL" >nul 2>nul\n    if not errorlevel 1 set "RUN=python"\n)\n\nif not defined RUN (\n    echo.\n    echo  [x] 没有找到装了 Pillow 的 Python。\n    echo      解决办法：安装 Python 3.8 以上版本，然后执行\n    echo          pip install pillow\n    echo.\n    pause\n    exit /b 1\n)\n\nstart "" "%RUN%" "%~dp0pet.py"\nexit /b 0\n'

# ---------------------------------------------------------------
# 2. 快捷方式创建（VBS，避开 PowerShell 执行策略）
# ---------------------------------------------------------------
SHORTCUT_VBS = '\' 团子桌宠 - 创建 / 删除快捷方式\n\' 参数：1=exe 路径  2=是否开机自启(1/0)  3=模式 install/remove\nOption Explicit\nDim ws, fso, exePath, autoRun, mode\nIf WScript.Arguments.Count < 1 Then WScript.Quit 1\nexePath = WScript.Arguments(0)\nautoRun = "0"\nmode = "install"\nIf WScript.Arguments.Count > 1 Then autoRun = WScript.Arguments(1)\nIf WScript.Arguments.Count > 2 Then mode = LCase(WScript.Arguments(2))\n\nSet ws = CreateObject("WScript.Shell")\nSet fso = CreateObject("Scripting.FileSystemObject")\n\nIf mode = "remove" Then\n    KillLink ws.SpecialFolders("Desktop") & "\\团子桌宠.lnk"\n    KillLink ws.SpecialFolders("Programs") & "\\团子桌宠.lnk"\n    KillLink ws.SpecialFolders("Startup") & "\\团子桌宠.lnk"\n    WScript.Echo "  [OK] 快捷方式已删除"\n    WScript.Quit 0\nEnd If\n\nMakeLink ws.SpecialFolders("Desktop") & "\\团子桌宠.lnk"\nMakeLink ws.SpecialFolders("Programs") & "\\团子桌宠.lnk"\n\nIf autoRun = "1" Then\n    MakeLink ws.SpecialFolders("Startup") & "\\团子桌宠.lnk"\n    WScript.Echo "  [OK] 已加入开机启动"\nElse\n    KillLink ws.SpecialFolders("Startup") & "\\团子桌宠.lnk"\n    WScript.Echo "  [OK] 未开启开机启动"\nEnd If\n\nSub MakeLink(path)\n    Dim l\n    Set l = ws.CreateShortcut(path)\n    l.TargetPath = exePath\n    l.WorkingDirectory = fso.GetParentFolderName(exePath)\n    l.IconLocation = exePath & ",0"\n    l.Description = "桌面猫猫桌宠"\n    l.WindowStyle = 1\n    l.Save\nEnd Sub\n\nSub KillLink(path)\n    On Error Resume Next\n    If fso.FileExists(path) Then fso.DeleteFile path, True\n    On Error Goto 0\nEnd Sub\n'

# ---------------------------------------------------------------
# 3. 安装程序
# ---------------------------------------------------------------
INSTALL_BAT = '@echo off\ntitle 团子桌宠 - 安装\nsetlocal\ncd /d "%~dp0"\n\necho.\necho  ================================================\necho      团子桌宠 . 桌面猫猫     安装程序\necho  ================================================\necho.\n\nif not exist "%~dp0团子桌宠.exe" (\n    echo  [x] 找不到 团子桌宠.exe\n    echo      请把 安装.bat 和 团子桌宠.exe、_internal 文件夹放在一起。\n    echo.\n    pause\n    exit /b 1\n)\nif not exist "%~dp0_internal" (\n    echo  [x] 找不到 _internal 文件夹\n    echo      _internal 是程序的一部分，请把它和 团子桌宠.exe 放在一起。\n    echo.\n    pause\n    exit /b 1\n)\n\nset "DEST=%LOCALAPPDATA%\\DeskCatPet"\nif not exist "%DEST%" mkdir "%DEST%" >nul 2>nul\n\necho  正在关闭旧版本...\ntaskkill /f /im "团子桌宠.exe" >nul 2>nul\ntimeout /t 1 >nul 2>nul\n\necho  正在复制文件...\ncopy /y "%~dp0团子桌宠.exe" "%DEST%\\团子桌宠.exe" >nul\nrd /s /q "%DEST%\\_internal" >nul 2>nul\nxcopy /e /i /y /q "%~dp0_internal" "%DEST%\\_internal" >nul\nif exist "%~dp0小绿.exe" copy /y "%~dp0小绿.exe" "%DEST%\\小绿.exe" >nul\nif exist "%~dp0大虎.exe" copy /y "%~dp0大虎.exe" "%DEST%\\大虎.exe" >nul\nif exist "%~dp0伙伴_internal" (\n    rd /s /q "%DEST%\\伙伴_internal" >nul 2>nul\n    xcopy /e /i /y /q "%~dp0伙伴_internal" "%DEST%\\伙伴_internal" >nul\n)\nif not exist "%DEST%\\团子桌宠.exe" (\n    echo  [x] 复制失败，请检查磁盘权限。\n    echo.\n    pause\n    exit /b 1\n)\necho  [OK] 安装目录：%DEST%\necho.\n\nset "AUTO=1"\nset /p ANS=  要开机自动启动吗？[Y/n]（回车=是）:\nif /i "%ANS%"=="n" set "AUTO=0"\nif /i "%ANS%"=="no" set "AUTO=0"\n\necho.\ncscript //nologo "%~dp0create_shortcut.vbs" "%DEST%\\团子桌宠.exe" "%AUTO%"\necho  [OK] 桌面 / 开始菜单 快捷方式已创建\necho.\n\necho  安装完成，马上带你去见它 ~\nstart "" "%DEST%\\团子桌宠.exe"\ntimeout /t 2 >nul 2>nul\necho.\necho  小提示：右键点猫可以喂食、和它聊天，左键点它会开心地跳一下。\necho.\npause\nexit /b 0\n'

# ---------------------------------------------------------------
# 4. 卸载程序
# ---------------------------------------------------------------
UNINSTALL_BAT = '@echo off\ntitle 团子桌宠 - 卸载\nsetlocal\nset "DEST=%LOCALAPPDATA%\\DeskCatPet"\n\necho.\necho  ================================================\necho      团子桌宠 . 卸载\necho  ================================================\necho.\n\ntaskkill /f /im "团子桌宠.exe" >nul 2>nul\ntimeout /t 1 >nul 2>nul\n\nrem 桌面可能被重定向到 OneDrive，交给 VBS 用系统 API 取真实路径\nif exist "%~dp0create_shortcut.vbs" (\n    cscript //nologo "%~dp0create_shortcut.vbs" "" 0 remove\n) else (\n    del /f /q "%USERPROFILE%\\Desktop\\团子桌宠.lnk" >nul 2>nul\n    del /f /q "%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\团子桌宠.lnk" >nul 2>nul\n    del /f /q "%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Startup\\团子桌宠.lnk" >nul 2>nul\n    echo  [OK] 快捷方式已删除\n)\n\nif exist "%DEST%\\团子桌宠.exe" (\n    del /f /q "%DEST%\\团子桌宠.exe" >nul 2>nul\n    rd /s /q "%DEST%\\_internal" >nul 2>nul\n    echo  [OK] 程序已删除\n)\nif exist "%DEST%\\小绿.exe" del /f /q "%DEST%\\小绿.exe" >nul 2>nul\nif exist "%DEST%\\大虎.exe" del /f /q "%DEST%\\大虎.exe" >nul 2>nul\nif exist "%DEST%\\伙伴_internal" rd /s /q "%DEST%\\伙伴_internal" >nul 2>nul\n\necho.\nset /p ANS=  连存档（饱食度记录）一起删掉吗？[y/N]:\nif /i "%ANS%"=="y" (\n    if exist "%APPDATA%\\DeskCatPet\\state.json" del /f /q "%APPDATA%\\DeskCatPet\\state.json" >nul 2>nul\n    if exist "%APPDATA%\\DeskCatPet\\ai.json" del /f /q "%APPDATA%\\DeskCatPet\\ai.json" >nul 2>nul\n    if exist "%APPDATA%\\DeskCatPet\\journal.json" del /f /q "%APPDATA%\\DeskCatPet\\journal.json" >nul 2>nul\n    if exist "%APPDATA%\\DeskCatPet\\gifts" rd /s /q "%APPDATA%\\DeskCatPet\\gifts" >nul 2>nul\n    rmdir "%APPDATA%\\DeskCatPet" >nul 2>nul\n    echo  [OK] 存档已清除（含 AI Key、心情日记和礼物舱）\n) else (\n    echo  [OK] 存档保留，下次装回来它还记得你\n)\nif exist "%DEST%" rmdir "%DEST%" >nul 2>nul\n\necho.\necho  卸载完成，再见啦 ~\necho.\npause\nexit /b 0\n'

README = '团子 · 桌面猫猫桌宠  v1.10.0\n==================================================\n\n一只住在你桌面上的小猫，会饿、会跳、会闹脾气，\n被摸会打呼噜，被猛甩会吓一跳，连点还会有彩蛋，\n会用 AI 陪你聊天、切换心理辅导模式当你的情绪陪伴者，\n还会去邻居电脑上串门，收下你亲手画的礼物。\n\nv1.2.1 起改用「目录版」打包：程序由 团子桌宠.exe 和\n旁边的 _internal 文件夹两部分组成，两者必须放在一起。\n它不会再解压到系统临时目录，所以在开启了安全软件的\n电脑上也能正常启动。\n\n\n【v1.10.0 新功能】
  · 表情包导出    右键「导出表情包…」把当前状态存成带白边和台词的 PNG，
                  直接发群里、发微博
  · 主动开口      不用点它也会说话：早上问好、久坐催你起来、
                  周五晚上关心一句；睡觉和专注时不会打扰你
  · 自制皮肤      把任意图片拖到团子身上就变成新皮肤，跨重启保留
  · 月度陪伴报告  一个月的陪伴数据画成一张可分享的卡片
  · 房间小游戏    暗号房间内实时联机，玩赛跑或接鱼干，30 秒一局


【怎么玩】\n  · 左键点一下      它会开心地弹起来\n  · 快速连点        1.1 秒内的连续点击算连击，越弹越高；\n                    3/5/8 连击有提示，10 连击触发星星庆祝\n  · 按住拖动        把它拖到桌面任意角落\n  · 猛拽            甩太快它会吓得冒「！！」并发抖\n  · 右键            喂食 / 逗一逗 / 摸一摸 / 聊天（AI）/\n                    心理辅导模式 / 看心情日记 / 画礼物 /\n                    礼物舱 / 串门 / 小账本 / 提示音 / 置顶 /\n                    重置 / 关于 / 退出\n  · 摸一摸          团子眯起眼睛、冒爱心、打呼噜，\n                    心情立刻变开心；鼠标悬停在它身上也会轻轻冒爱心\n  · 和团子聊天      右键「和团子聊天（AI）」打开聊天窗口，\n                    团子按自己的猫设回你，回复会冒在头顶气泡里\n\n\n【AI 聊天（v1.3 新增）】\n  · 右键菜单「和团子聊天（AI）」打开聊天窗口；\n    团子知道自己的饱食度、心情和时间，饿的时候真的会喊要吃饭饭\n  · 第一次聊天：把 DeepSeek 的 API Key 粘贴到输入框发送，\n    团子会记住它（存在 %APPDATA%\\DeskCatPet\\ai.json），\n    之后就能直接聊\n  · Key 申请：登录 platform.deepseek.com -> API keys -> 创建，\n    复制以 sk- 开头的 Key；按用量计费，聊一天也就几厘钱\n  · 想换 Key：右键「忘记 AI Key」，再重新发送新 Key\n  · 聊天记录只保留在本次运行期间，关掉程序团子就忘掉\n  · 聊天需要联网；首次运行如果 Windows 防火墙弹窗，请允许\n\n\n【心理辅导（v1.4 新增）】\n  · 右键「心理辅导模式：开」切换，团子会变成温柔的倾听者：\n    先共情、不评判、不急着给建议，用开放式提问陪你梳理情绪\n  · 合适的时候会带你做小练习：4-7-8 呼吸、5-4-3-2-1 感官聚焦、\n    渐进式肌肉放松（一次只做一个，30 秒就能上手）\n  · 辅导模式下每一轮倾诉都会自动记进「心情日记」\n    （%APPDATA%\\DeskCatPet\\journal.json，最多保留 500 条）；\n    右键「看心情日记」随时回看\n  · 模式开关跨重启保留；辅导记录只存在你自己的电脑上\n  · 重要提醒：团子的辅导不能替代专业心理咨询。\n    如果情绪困扰持续很久，或出现伤害自己/轻生的念头，\n    请拨打全国心理援助热线 12356，或联系信任的人与专业机构\n\n\n【串门（v1.5 新增）】\n  · 同一个 WiFi 下、都装着团子的电脑，会通过局域网广播\n    自动互相发现（每 3 秒自我介绍一次，离线 12 秒消失）\n  · 右键「串门」→ 选邻居电脑 → 团子会走出屏幕去串门，\n    在对方桌面上以客猫身份出现，和那家的团子追逐打闹\n  · 出门期间屏幕上留一块小门牌「去 xxx 家串门啦」，\n    右键点它可随时回家；默认玩 60 秒自动回来\n  · 别人来你家串门时，你桌面上会出现一只带名牌的客猫，\n    右键「送客」可以提前请它回家\n  · 「串门 → 允许串门」可开关自己家是否接待（默认开）\n  · 需要两台电脑的防火墙允许程序联网（UDP 45678 / TCP 45679）\n  · 串门是局域网玩具协议，没有鉴权，只在可信的家庭/办公网络里玩\n\n【跨城市串门（v1.6 新增）】\n  · 右键「串门 → 设置串门暗号」：和好友约定同一个暗号\n    （字母数字，如 MIAO88），双方填入后通过公共 MQTT 服务器\n    （broker.emqx.io）互相发现，不同城市也能串门\n  · 发现后好友出现在「串门」列表里（标注「暗号好友」），\n    选中即可去对方家玩，流程与局域网串门完全一致\n  · 只传「来玩啦/回家」这类控制消息，不含聊天、日记等隐私内容\n  · 暗号跨重启记住；「退出暗号房间」可随时退出\n  · 需要联网；源码运行需额外安装 paho-mqtt（pip install paho-mqtt）\n\n\n【礼物（v1.5 新增）】\n  · 右键「给团子画礼物」打开画板：24 种基础颜色、\n    撤销 / 清除 / 送出，画完点「送出」\n  · 团子会先识别形状（圆 / 方 / 三角 / 星星 / 爱心 /\n    长条 / 好多颗糖果 / 神秘涂鸦）和用的颜色，\n    再用 AI 给礼物起个名字、开心地收下（没联网也能本地起名）\n  · 礼物存进「礼物舱」（%APPDATA%\\DeskCatPet\\gifts\\），\n    右键「团子的礼物舱」翻页回看；点底部「关闭」按钮、\n    按 Esc（Mac）或右键点窗口即可关闭\n\n\n【伙伴（v1.7/v1.7.2 新增）】\n  · 右键「伙伴 → 叫小绿出来 / 叫大虎出来」，把伙伴请到桌面上：\n    小绿是绿色小恐龙，大虎是蓝灰虎式坦克，小耄是橘猫团子，都是独立窗口，\n    可以和团子同屏住在一起（小绿、大虎、小耄各一只）\n  · 也可以双击「伙伴小屋.bat」：单开某一只、全家都出来，\n    或「伙伴们都回家」把伙伴一起送走\n  · 伙伴各有各的玩法：小绿会自己走去吃掉桌面上的 3 个金币，\n    每吃一个长大 10%；大虎右键可以「主炮开火」，还会吸收\n    3 颗能量星变大；摸摸 / 喂食 / 睡觉 / 开机启动和团子类似\n  · 伙伴的存档在 %APPDATA%\\DeskCatPet\\partners\\ 下，互不串档；\n    退出团子不影响伙伴，用「伙伴们都回家」单独送走\n  · 源码运行伙伴需要 Python 3.10+ 带 tkinter（伙伴小屋.bat\n    会自动找 Python；打包安装则需安装包内带 小绿.exe / 大虎.exe）\n\n\n【搜索模式（v1.7.1 新增）】\n  · 右键「搜索模式：开」切换：打开后团子的聊天气泡会变成淡蓝色，\n    聊天窗口标题变为「和团子聊天 · 联网搜索」\n  · API 同步开启 DeepSeek 联网工具：涉及实时信息、新闻、查资料\n    等复杂问题，团子会自己判断是否联网搜索，并带引用作答\n    （搜索与抓取不额外计费，只算模型 Token）\n  · 心理辅导模式下不联网（悄悄话保持专注）\n  · 开关跨重启记住；再次右键「搜索模式：关」即可切回普通聊天\n\n\n【心理辅导 · 全面版（v1.7.4 升级）】\n  · 右键「心理辅导模式：开」→ 聊天窗口标题变「心理辅导」，气泡变淡粉色\n  · 团子按五个步骤陪你聊：先共情接住情绪 → 开放式提问探索 → 正常化感受\n    → 一次只给一个小练习 → 收束并邀请下次再聊\n  · 九种小练习，按情况选一个带着做：\n      4-7-8 呼吸 / 5-4-3-2-1 感官聚焦 / 渐进式肌肉放松 / 正念身体扫描 /\n      情绪命名 / 三栏认知重构 / 感恩三件事 / STOP 技巧 / 担忧时间盒\n  · 每轮对话团子会默默记下情绪分（0~100）和话题标签，存进心情日记；\n    右键「本周心情报告」可以看这七天的心情曲线、常聊话题和风险提示\n  · 危机安全网：本地关键词检测 + 提示词双保险，出现自伤/轻生等信号时\n    会温柔而明确地建议联系专业帮助，并提示全国心理援助热线 12356\n    （紧急危险请拨 110/120）；不追问细节、不敷衍\n  · 团子不是医生：不诊断、不开药、不承诺疗效；长期困扰请寻求专业帮助\n\n【学习模式（v1.7.4 新增）】\n  · 右键「学习模式：开」→ 聊天窗口变「和团子一起学习」，气泡变淡绿色\n  · 可以做什么：\n      - 讲概念：一句话结论 → 生活化类比 → 关键要点 → 例子/练习\n      - 讲题：先给思路提示，再分步骤讲，不直接甩答案\n      - 出题：讲完主动出 1~2 道小练习，你答完团子批改讲解\n      - 做计划：按天/周给可执行任务（含间隔复习），教主动回忆/费曼技巧\n      - 累了提醒你休息（配合番茄钟）\n  · 学习模式的问答会自动存进「我的学习笔记」（%APPDATA%\\DeskCatPet\\study.json，\n    最多 300 条），右键「我的学习笔记」随时翻看，可一键清空\n  · 学习模式与心理辅导模式互斥，切换时会自动关掉另一个\n\n【学习番茄钟（v1.7.4 新增）】\n  · 右键「学习番茄钟」开始：25 分钟专注 → 自动进入 5 分钟休息 → 结束\n  · 计时牌子会显示在团子窗口右上角（专注橙色 / 休息绿色），\n    聊天窗和菜单里也能看到剩余时间；再点一次可提前结束\n  · 每完成一个番茄，小账本 +1，并累计专注学习时长（精确到分钟）\n  · 番茄钟不依赖 API，没网也能用\n\n【本周心情报告（v1.7.4 新增）】\n  · 右键「本周心情报告」：基于最近 7 天的心情日记做本地统计，\n    不消耗 API：聊过几次、平均心情分、趋势（变好/平稳/下滑）、\n    常聊话题 Top5、风险信号提醒\n  · 报告只在本机生成，绝不上传\n\n\n【社交模式（v1.7.5 新增）】\n  · 右键「社交模式：开」→ 聊天窗口变「和团子聊聊人际」，气泡变暖橘色\n  · 五字心法：不着急（先听完、慢半拍）/ 不害怕（被拒不崩、紧张正常）/\n    大胆（主动开口、拒绝、提要求）/ 心细（记细节、听语气但不讨好）/\n    脸皮厚（被拒不自责、出糗能自嘲、一次不行再来）\n  · 场景库：破冰找同频 / 小组作业 / 冲突四步 / 被冷落 / 宿舍规则 /\n    借钱借物 / 八卦站队 / 表白被拒 / 老师长辈\n  · 看懂复杂人性：看动机不贴标签、利益与立场、边界感、\n    识别消耗型关系、重要的事留文字证据、接受灰色但不主动耍心机\n  · 右键「社交小练习」：随机一条今天就能做的社交小任务（不耗 API）\n  · 问答自动存进「我的社交笔记」，可回看、可一键清空\n  · 底线：不教操纵/报复/欺骗；霸凌威胁等建议留证据、告诉家长老师、必要时报警\n【权限模式（v1.8.0 新增）】\n· 右键「权限模式：开」后，聊天气泡变淡黄色，团子当你的电脑小助手：\n· 能按名字打开 App（记事本 / 计算器 / 画图 / 浏览器 / 邮件等）、\n· 查看用户目录下的文件夹、读文本文件（适合查邮件导出的 .txt/.eml）；\n· 每步操作都会在聊天窗里透明报备；出于安全，文件范围限于你自己的用户目录。\n\n【本地模式（v1.9.0 新增）】\n  · 右键「本地模式（Ollama·免Key）」：接本机 Ollama 跑本地模型，\n    免 API Key、不联网，聊天内容只留本机，气泡变淡青色\n  · 用法：安装 Ollama（ollama.com/download/windows）后运行\n    ollama pull qwen2.5:0.5b 下载模型，启动 Ollama 即可切换\n  · 默认地址 http://127.0.0.1:11434/v1，模型 qwen2.5:0.5b\n\n【换皮肤（v1.7.6~v1.9.1 新增）】\n  · 右键「皮肤」：118 款颜色任选——原味 / 蜜桃粉 / 抹茶绿 / 雾蓝 /\n    香芋紫 / 焦糖棕 / 煤球黑 / 草莓粉 / 落日橙 / 青苹果 /\n深海蓝 / 奶茶 / 星空紫 / 樱花 / 葡萄 / 薄荷 / 霜白 / 奶油 /\n橘猫 / 蓝猫 / 巧克力 / 玫瑰 / 柠檬 / 樱桃红 / 珊瑚橙 /\n蜜瓜绿 / 孔雀绿 / 天青蓝 / 乌云灰 /\n春节红 / 圣诞红 / 圣诞绿 / 万圣橙 / 中秋金 / 元宵粉 /\n七夕紫 / 端午青 / 冬至蓝 / 跨年银（10 款节日限定色）\n    以及奶咖、薰衣草、芋泥波波、珍珠粉、孔雀蓝、藏鸦蓝、\n    桃夭粉、素瓷青等 58 款扩展色\n  · 皮肤用和心情色调一样的渲染方式实现（RGB 倍率），但浓度高很多；\n    心情变化（饿红/开心粉/委屈蓝）仍会在皮肤色之上叠加显示\n  · 选完立刻生效，跨重启记住；对串门客猫和伙伴无影响\n\n【饱食度】\n  · 会随时间慢慢下降（每 15 秒 -1）\n  · 右键菜单「喂食」+25，最多 100\n  · 低于 50 时：整只猫会泛红并一明一暗地"呼吸"，\n    同时每隔几秒响一次 Windows 系统提示音\n  · 喂饱之后立刻恢复正常\n  · 饱食度和位置都会自动存档，下次打开接着算\n\n\n【小账本】\n  · 团子会悄悄记账：点过多少次、喂过几顿、被逗/被摸/被吓\n    各几次、陪聊过几次、最高连击、见过你几次、陪你在线多久\n  · 右键菜单「团子的小账本」随时查看\n  · 统计数据存在存档里（%APPDATA%\\DeskCatPet\\state.json），\n    每隔 5 分钟自动入账，退出时也会保存\n\n\n【三种安装方式，任选其一】\n\n  A. 最省事：双击「安装.bat」\n     会把程序装到 %LOCALAPPDATA%\\DeskCatPet，\n     并在桌面和开始菜单创建快捷方式，可选开机自启。\n\n  B. 免安装：解压安装包，保持 团子桌宠.exe 和 _internal\n     文件夹在一起，直接双击 团子桌宠.exe 即可，\n     不需要 Python。\n\n  C. 用源码：双击「启动桌宠.bat」\n     需要本机有 Python 3.8+ 和 Pillow（pip install pillow）。\n\n\n【重要：目录版结构】\n  团子桌宠.exe 不能单独拿走运行，必须和 _internal 文件夹\n  保持在同一个文件夹里（移动时一起移动）。安装.bat 会\n  自动处理，免安装使用时注意别只复制 exe。\n\n\n【卸载】\n  双击「卸载.bat」，会删掉快捷方式和程序，\n  并询问是否清除存档（含 AI Key）。\n\n\n【想换一只宠物？】\n  保留 pet.py，把新的图片保存为 assets/cat.png（建议正方形、\n  背景为纯黑或透明），重新运行即可。内置图片是 base64 存在\n  pet.py 末尾的，删掉 assets/cat.png 就会退回内置那只猫。\n\n\n【自定义参数】\n  用记事本打开 pet.py，顶部 CFG 里可以改：\n    sprite_h          猫的大小\n    jump_height       弹跳高度\n    decay_seconds     多久掉 1 点饱食度\n    feed_value        每次喂食加多少\n    hungry_threshold  低于多少算饿（默认 50）\n    beep_interval     饿了多久叫一次\n    pet_duration      摸一摸持续多久\n    scare_speed       拖多快算"猛拽"（像素/秒）\n    scare_cooldown    两次惊吓的最短间隔\n    combo_window      多少秒内的点击算连击\n    combo_step        每连击一次弹跳加成\n    combo_boost_max   连击弹跳加成上限\n    autosave_seconds  自动存档间隔\n    ai_model          AI 模型（默认 deepseek-chat）\n    ai_base_url       AI 接口地址\n    ai_temperature    AI 回复的俏皮程度（0~2）\n    ai_max_tokens     AI 回复长度上限\n    ai_timeout        AI 请求超时（秒）\n    ai_history        携带多少条上下文\n    ai_bubble_seconds 头顶回复气泡停留秒数\n\n  改完保存，重新运行即可（exe 版本需要重新打包）。'
if __name__ == "__main__":
    print("生成脚本：")
    w("启动桌宠.bat", LAUNCH_BAT)
    w("create_shortcut.vbs", SHORTCUT_VBS)
    w("安装.bat", INSTALL_BAT)
    w("卸载.bat", UNINSTALL_BAT)
    w("使用说明.txt", README)

    print("\n整理目录版（onedir）产物并打包：")
    # PyInstaller --onedir 的输出是 dist\团子桌宠\团子桌宠.exe + dist\团子桌宠\_internal\
    src_dir = os.path.join(DIST, "团子桌宠")
    exe_src = os.path.join(src_dir, EXE_NAME)
    if not os.path.exists(exe_src):
        raise SystemExit("  缺少 %s，请先用 --onedir 打包" % exe_src)

    import shutil
    # 把 exe + _internal 展平复制到根目录，保证「安装.bat」解压后能直接找到它们
    shutil.copy2(exe_src, os.path.join(ROOT, EXE_NAME))
    dst_internal = os.path.join(ROOT, "_internal")
    if os.path.isdir(dst_internal):
        shutil.rmtree(dst_internal)
    shutil.copytree(os.path.join(src_dir, "_internal"), dst_internal)

    zip_path = os.path.join(ROOT, "团子桌宠_安装包.zip")
    members = [EXE_NAME, "安装.bat", "卸载.bat", "create_shortcut.vbs", "使用说明.txt",
               "小绿.exe", "大虎.exe", "小耄.exe", "伙伴小屋.bat"]
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for m in members:
            z.write(os.path.join(ROOT, m), m)
        for base, _dirs, files in os.walk(dst_internal):
            for fn in files:
                full = os.path.join(base, fn)
                z.write(full, os.path.join("_internal", os.path.relpath(full, dst_internal)))
        dst_partner = os.path.join(ROOT, "伙伴_internal")
        if os.path.isdir(dst_partner):
            for base, _dirs, files in os.walk(dst_partner):
                for fn in files:
                    full = os.path.join(base, fn)
                    z.write(full, os.path.join("伙伴_internal",
                                               os.path.relpath(full, dst_partner)))
    print("  ->", os.path.basename(zip_path), os.path.getsize(zip_path), "bytes")
