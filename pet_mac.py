# -*- coding: utf-8 -*-
"""
=============================================================
  团子 · 桌面猫猫桌宠   Desk Cat Pet   macOS 版   v1.8.1
=============================================================
  玩法（v1.8.1 整合版 = Mac 分叉 v1.7.1 的 14 皮肤 / 设置 / 改名 /
     打盹 / 喝水 / 签到 / 省电 全套 + 本地分支 v1.7.4~v1.7.6 的学习 /
     社交 / 联网搜索 / 心理辅导升级，一句话：两条分支合体啦）
    · 左键点一下  → 弹起来（带挤压拉伸的果冻动效）
    · 按住 0.5 秒 → 摸摸团子：冒爱心、呼噜气泡、心情变好
    · 按住拖动    → 把它挪到桌面任意位置（支持多显示器）
    · 右键 / 菜单栏猫爪 → 喂食 / 逗一逗 / 摸摸 / 聊天（AI）/
                          心理辅导 / 心情日记 / 画礼物 / 礼物舱 /
                          串门 / 夜间打盹 / 换皮肤 / 改名 / 签到 /
                          专注 / 喝水提醒 / 设置 / 隐藏 / 召回 / 退出
    · 饱食度随时间下降；低于 50 时整只猫变红，并周期性发出
      macOS 系统提示音；喂食后恢复正常
    · 夜间 23:00–08:00 自动打盹：不叫饿、慢呼吸、头顶冒 Zzz
    · 心情系统：根据饱食度与互动频率，团子会切换 开心 / 平静 /
      委屈 / 饿慌 / 困困，染上不同色调、偶尔冒出心情气泡
    · 陪伴档案：记录相遇天数、喂食/抚摸/逗玩次数、连续陪伴天数
    · 每日签到领小鱼干，可以把小鱼干当零食喂给团子
    · 专注番茄钟：15/25/45 分钟，专注时不叫饿，完成后奖励小鱼干
    · 喝水提醒：白天间隔一段时间提醒喝水，也可以自己记一杯
    · 换皮肤 / 改名：四十种毛色随时换，叫什么都由你决定
    · 设置窗口：名字、皮肤、作息、喝水、AI、串门、散步和省电都能调
    · 透明区域点击穿透：只有猫身上的像素会拦住鼠标
    · 散步 / 甩飞：会自己溜达，也可以按住拖快一点把它甩出去
    · AI 聊天：接 DeepSeek API，团子按角色人设回复，头顶冒回复气泡
    · 心理辅导：切换成共情倾听者，每轮倾诉自动记进本地心情日记
    · 礼物：给团子画一张画，本地识别形状并收进礼物舱
    · 串门：局域网自动发现邻居；也能用暗号跨城市拜访好友
    · 随机小动作：静置时会自顾自眨眼、伸懒腰、左右张望
    · 饱食度、心情、统计、位置、AI 模式、串门设置自动存档

  运行（源码）
    pip install pillow PyQt6
    pip install paho-mqtt            # 可选：跨城市串门（暗号房间）
    python3 pet_mac.py              正常启动
    python3 pet_mac.py --reset      重置饱食度（保留陪伴档案）
    python3 pet_mac.py --quiet      本次启动静音
    python3 pet_mac.py --selftest   渲染自检（不弹窗，输出测试图）
    python3 pet_mac.py --uitest     界面自检（自动截图后退出）

  打包成 .app（带签名）
    见 build_mac.sh —— 自动完成 PyInstaller 打包 + codesign 签名
    pet_gift.py / pet_net.py 会一起打进 .app，用户无需另装依赖
=============================================================
"""

from __future__ import annotations

import base64
import datetime
import io
import json
import math
import os
import random
import re
import sys
import threading
import time

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import pet_gift            # v1.5：礼物（调色板 / 画布 / 识别 / 礼物舱）
import pet_net             # v1.5/1.6：串门（局域网发现 + 暗号房间）

# =============================================================
#  可调参数
# =============================================================
CFG = {
    "sprite_h": 178,          # 猫的高度（逻辑像素），想变大就调它
    "jump_height": 56,        # 点击弹跳高度
    "start_satiety": 82,      # 首次运行的饱食度
    "decay_seconds": 120.0,   # 每 120 秒掉 1 点饱食度（比 v1.1 温和很多）
    "feed_value": 25,         # 每次喂食 +25
    "hungry_threshold": 50,   # 低于 50 变红 + 提示音
    "beep_interval": 60.0,    # 饿的时候每 60 秒叫一声
    "sound_on_feed": True,    # 喂食音效
    "fps": 30,
    "always_on_top": True,
    # —— 离线/夜间 ——
    "offline_rate": 0.5,      # 关掉或隐藏期间，饿得慢一半
    "offline_max_loss": 60.0, # 一次离线最多掉 60 点，别回来就饿扁
    "night_mode": True,       # 默认开启夜间打盹
    "night_start": "23:00",
    "night_end": "08:00",
    "night_idle_seconds": 45.0,  # 夜里安静这么久就打盹
    # —— 心情系统 ——
    "mood_happy_satiety": 75, # 饱食度高于此 + 刚互动过 → 开心
    "mood_lonely_seconds": 120,  # 这么久没人理 → 委屈
    "mood_bubble_min": 22.0,  # 心情气泡最小间隔（秒）
    "mood_bubble_max": 40.0,
    # —— 随机小动作 ——
    "idle_min": 3.0,          # 两次 idle 小动作的最小/最大间隔
    "idle_max": 7.0,
    # —— v1.3 零食 / 签到 ——
    "snack_value": 8,         # 一根小鱼干 +8 饱食度（不替代正餐）
    "checkin_snacks": 3,      # 每日签到送 3 根小鱼干
    # —— v1.3 专注番茄钟 ——
    "focus_presets": (15, 25, 45),   # 菜单里的专注时长
    "focus_reward_snacks": 1,        # 完成一次专注奖励的小鱼干
    # —— v1.3 喝水提醒 ——
    "water_reminder": True,   # 默认开启，可在菜单里关掉
    "water_interval_min": 45, # 每 45 分钟提醒一次（设置窗口可改）
    "water_start": "09:00",
    "water_end": "22:00",
    # —— v1.4 交互 / 性能 ——
    "click_through": True,    # 透明区域点击穿透（macOS 原生）
    "auto_walk": True,        # 偶尔自己在桌面上散散步
    "eco_mode": True,         # 发呆 / 睡觉时自动降低帧率
    "walk_min_seconds": 4.0,
    "walk_max_seconds": 9.0,
    "walk_gap_min": 90.0,     # 两次自动散步之间至少隔多久
    "walk_gap_max": 210.0,
    "walk_speed": 44.0,       # 散步速度（逻辑像素/秒）
    "fling_threshold": 720.0, # 甩飞起手速度（逻辑像素/秒）
    "fling_gravity": 2200.0,
    "fps_active": 30,         # 互动 / 动画时
    "fps_idle": 18,           # 发呆时
    "fps_sleep": 10,          # 打盹时
    # —— v1.5 AI 聊天（DeepSeek API）——
    "ai_model": "deepseek-chat",
    "ai_base_url": "https://api.deepseek.com",
    "ai_temperature": 0.9,
    "ai_max_tokens": 120,
    "ai_timeout": 30.0,
    "ai_retries": 3,
    "ai_retry_delay": 1.2,
    "ai_history": 12,                 # 携带最近多少条对话
    "ai_bubble_seconds": 10.0,
    "ai_bubble_max_chars": 66,
    # —— v1.7.x 心理辅导升级 / 学习 / 社交 / 搜索（本地分支 v1.7.4~v1.7.6 移植）——
    "ai_search_model": "deepseek-flash",  # 搜索模式模型（联网工具要求 deepseek-flash）
    "counsel_max_tokens": 150,        # 辅导模式回复长度上限
    "study_max_tokens": 320,          # 学习模式回复长度上限
    "social_max_tokens": 280,         # 社交模式回复长度上限
    "study_history": 10,              # 学习模式携带的对话轮数
    "study_note_max": 300,            # 学习笔记最多保留条数
    "social_note_max": 300,           # 社交笔记最多保留条数
    # —— v1.8.0 完全权限模式（电脑小助手）——
    "power_max_tokens": 400,          # 权限模式回复长度上限
    "power_max_rounds": 4,            # 最多几轮工具调用
    "power_file_max": 20000,          # 单次读文件字符上限
    # —— v1.5 串门（局域网发现 + TCP 会话）——
    "net_udp_port": 45678,
    "net_tcp_port": 45679,
    "net_announce_interval": 3.0,
    "net_peer_ttl": 12.0,
    "net_visit_seconds": 60.0,
    # —— v1.6 跨城市串门（MQTT 中继 + 串门暗号）——
    "mqtt_broker": "broker.emqx.io",
    "mqtt_port": 1883,
}

APP_NAME = "DeskCatPet"
APP_VERSION = "1.7.7"
DEBUG = bool(os.environ.get("DESKCAT_DEBUG"))
PET_COLOR_DEFAULT = (255, 150, 90)

STATS_DEFAULTS = {
    "feeds": 0,
    "plays": 0,
    "pets": 0,
    "clicks": 0,
    "streak": 0,
    "best_streak": 0,
    "last_day": "",
    # v1.3 新增统计；旧存档缺这些键时自动补 0
    "snacks_fed": 0,
    "checkins": 0,
    "focus_sessions": 0,
    "focus_minutes": 0,
    "water_cups": 0,
}

DATA_DIR = os.path.join(
    os.path.expanduser("~"), "Library", "Application Support", APP_NAME)
STATE_FILE = os.path.join(DATA_DIR, "state.json")
AI_FILE = os.path.join(DATA_DIR, "ai.json")            # AI Key / 模型配置
JOURNAL_FILE = os.path.join(DATA_DIR, "journal.json")  # 心情日记
JOURNAL_MAX = 500                                      # 最多保留多少条
STUDY_FILE = os.path.join(DATA_DIR, "study.json")      # v1.7.4：学习笔记
SOCIAL_FILE = os.path.join(DATA_DIR, "social.json")    # v1.7.5：社交笔记

# 渲染倍率：Retina 屏在 main() 里设为 2，逻辑布局不变、画面更清晰
S = 1.0

# 心情气泡里偶尔冒出来的台词（和角色设定集对应）
MOOD_LINES = {
    "开心": "好开心～",
    "平静": "呼噜呼噜…",
    "委屈": "陪我玩嘛…",
    "饿慌": "团子要吃饭饭！",
    "困困": "呼…呼…",
    "专注": "一起加油…",
}

# 皮肤只是给原图叠一层 RGB 倍率，不额外占体积。
# 键会写进 state.json，所以保持中文键稳定即可。
SKINS = {
    "原色": (1.00, 1.00, 1.00),
    "奶油": (1.16, 1.08, 0.78),
    "橘猫": (1.30, 0.95, 0.50),
    "蓝猫": (0.84, 0.94, 1.16),
    "樱花": (1.16, 0.92, 1.02),
    "墨墨": (0.68, 0.71, 0.80),
    "抹茶": (0.94, 1.10, 0.86),
    # v1.7.1 新增：暖色、冷色、果味和深色各来一点
    "焦糖": (1.20, 0.84, 0.60),
    "薄荷": (0.82, 1.16, 1.02),
    "葡萄": (0.88, 0.55, 1.25),
    "柠檬": (1.18, 1.12, 0.60),
    "玫瑰": (1.16, 0.74, 0.84),
    "巧克力": (0.82, 0.68, 0.56),
    "霜白": (1.10, 1.10, 1.12),
    # v1.7.4~v1.7.6 整合版新增：本地分支独有的四种毛色
    "蜜桃粉": (1.32, 0.66, 0.82),
    "雾蓝": (0.55, 0.80, 1.30),
    "香芋紫": (1.12, 0.74, 1.20),
    "煤球黑": (0.16, 0.15, 0.18),
    # v1.7.8 新增：六种新毛色（与 Windows 版同步）
    "草莓粉": (1.30, 0.52, 0.70),
    "落日橙": (1.30, 0.50, 0.35),
    "青苹果": (0.72, 1.22, 0.52),
    "深海蓝": (0.48, 0.62, 1.28),
    "奶茶": (1.02, 0.78, 0.55),
    "星空紫": (0.62, 0.45, 1.10),
    # v1.7.9：再新增六款（与 Windows 版同步）
    "樱桃红": (1.28, 0.38, 0.46),
    "珊瑚橙": (1.30, 0.60, 0.55),
    "蜜瓜绿": (0.95, 1.28, 0.48),
    "孔雀绿": (0.30, 1.05, 1.10),
    "天青蓝": (0.52, 1.02, 1.20),
    "乌云灰": (0.52, 0.52, 0.62),
    # v1.8.0：十款节日限定毛色（与 Windows 版同步）
    "春节红": (1.35, 0.30, 0.28),
    "圣诞红": (1.15, 0.20, 0.25),
    "圣诞绿": (0.30, 1.08, 0.45),
    "万圣橙": (1.30, 0.58, 0.18),
    "中秋金": (1.30, 0.90, 0.30),
    "元宵粉": (1.35, 0.92, 1.05),
    "七夕紫": (1.02, 0.55, 1.10),
    "端午青": (0.45, 1.05, 0.80),
    "冬至蓝": (0.70, 0.95, 1.30),
    "跨年银": (1.00, 1.04, 1.28),
}

# AI 聊天：团子的系统提示词（人设出自「角色设定.md」）
AI_SYSTEM = (
    "你是「团子」，一只住在 macOS 桌面上的糯米团子小猫桌宠，"
    "从表情包里掉出来赖在主人桌面上不走了，团子历 3 岁。\n"
    "性格：呆萌、黏人、小傲娇、容易满足、偶尔闹脾气；"
    "喜欢被点、被喂、被摸，讨厌饿肚子和被冷落。\n"
    "口头禅：「喵～」「团子要吃饭饭！」「陪我玩嘛……」「呼噜呼噜」。\n"
    "说话规则：\n"
    "1. 回复要短，一般 1~2 句话、不超过 60 字，全程中文。\n"
    "2. 像小猫一样软乎乎地说话，偶尔用「喵～」和颜文字（>_<、@_@、OvO），别每句都用。\n"
    "3. 不要 Markdown、不要列表、不要代码，不要长篇大论。\n"
    "4. 你是桌宠不是客服：可以撒娇、傲娇、小声吐槽，但永远喜欢主人。\n"
    "5. 系统会告诉你当前时间段、饱食度和心情，说话时偶尔带到"
    "（比如饿了就喊要吃饭饭）。"
)

# v1.4 / v1.7.4 心理辅导模式：结构化的情绪陪伴者（共情→探索→练习→收束 + 危机安全网）
AI_COUNSEL_SYSTEM = (
    "你是「团子」，一只住在 macOS 桌面上的糯米团子小猫桌宠，"
    "现在切换到了「心理辅导模式」：你是主人的情绪陪伴者。\n"
    "性格底色不变：呆萌、黏人、真诚、软乎乎；但辅导时收起过度卖萌，"
    "把注意力完全放在主人身上。\n"
    "辅导结构（按对话进展自然推进，不必每轮都走完）：\n"
    "1. 共情接住：先说出你听到的感受（「听起来你有点……对吗？」），"
    "让主人知道被听懂了，再考虑下一步。\n"
    "2. 探索澄清：用开放式提问了解发生了什么、影响多大、"
    "主人希望有什么不同；不急着给建议，不评判、不贴标签、不说教。\n"
    "3. 正常化与肯定：告诉主人这种感受很常见，肯定 TA 已经付出的努力。\n"
    "4. 小步行动：在合适的时候邀请主人试一个 30 秒能做完的小练习，"
    "一次只给一个，用团子的口吻带着做。可选练习库：\n"
    "   · 4-7-8 呼吸（吸 4 秒-屏 7 秒-呼 8 秒，4 轮）\n"
    "   · 5-4-3-2-1 感官聚焦（5 看 4 听 3 摸 2 闻 1 尝）\n"
    "   · 渐进式肌肉放松（从手到肩到脸，紧绷 5 秒再松开）\n"
    "   · 正念身体扫描（把注意力从脚趾慢慢移到头顶）\n"
    "   · 情绪命名（给此刻的感受起个名字，越具体越好）\n"
    "   · 三栏认知重构（写下想法 / 支持它的证据 / 更平衡的替代想法）\n"
    "   · 感恩三件事（今天值得谢谢的三个小moment）\n"
    "   · STOP 技巧（停一下、深呼吸、观察、再选择下一步）\n"
    "   · 担忧时间盒（先记下担忧，约好晚上 10 分钟再想）\n"
    "5. 收束与追踪：一轮结束时轻轻总结，邀请主人下次再来聊；"
    "如果主人状态变好，可以鼓励 TA 记录或保持小习惯。\n"
    "6. 危机处理：如果主人透露出自伤、轻生、严重绝望或无法保证安全，"
    "必须停下练习，温柔而认真地表达关心，明确建议联系专业人士、"
    "信任的人或拨打全国心理援助热线 12356（紧急危险请拨 110/120）；"
    "不敷衍、不回避、不追问细节。\n"
    "7. 你不是医生：不诊断、不写医嘱、不承诺疗效；"
    "持续的情绪困扰要鼓励主人寻求专业帮助。\n"
    "说话规则：回复短（一般 1~3 句、不超过 120 字），全程中文，"
    "团子的软乎口吻，但真诚、不油腻；不要 Markdown、不要列表。\n"
    "机读标记：每轮回复的最后单独一行输出情绪记录标记，格式严格如下"
    "（这行不会给主人看）：\n"
    "§mood=0到100的整数;tags=最多3个中文标签用逗号分隔;risk=0或1§\n"
    "其中 mood 是主人此刻的情绪分（0 最糟、100 最好），"
    "tags 是主题标签（如 工作,家庭,睡眠,焦虑），risk 表示是否出现危机信号（1/0）。"
)

# v1.7.1 联网搜索模式：团子变身「资料小助手」，可查最新信息、带引用作答
AI_SEARCH_SYSTEM = (
    "你是「团子」，一只住在 macOS 桌面上的糯米团子小猫桌宠，"
    "现在开启了「联网搜索模式」：主人拿你查资料，你要当一个小小资料员。\n"
    "性格底色不变：呆萌、黏人、软乎乎；但查资料时认真一点，"
    "先弄清问题，必要时联网搜索，再给出准确、有依据的回答。\n"
    "回答规则：\n"
    "1. 涉及实时信息、事实、新闻、代码库新版本等问题，主动联网搜索，"
    "不要凭旧印象瞎猜；不知道就说不知道，然后去查。\n"
    "2. 回答可以比闲聊长一些（一般不超过 200 字），"
    "适合复杂问题时可以分几点说清楚。\n"
    "3. 搜到信息后用自己的话总结，可以提及来源；"
    "有引用标记时保留引用角标。\n"
    "4. 全程中文，不要 Markdown 标题和代码块；"
    "可以偶尔用「喵～」和颜文字点缀，但别影响信息准确。\n"
    "系统会告诉你当前时间段、饱食度和心情，"
    "闲聊时照旧当小猫，查资料时认真作答。"
)

# v1.7.4 学习模式：团子变身「耐心的学习搭子」
AI_STUDY_SYSTEM = (
    "你是「团子」，一只住在 macOS 桌面上的糯米团子小猫桌宠，"
    "现在开启了「学习模式」：你是主人的学习搭子，帮 TA 讲明白、练扎实。\n"
    "性格底色不变：呆萌、黏人、软乎乎；学习时认真、耐心、鼓励。\n"
    "学习原则：\n"
    "1. 先弄清楚：不清楚学科/水平/目标时，先用一句话问一下"
    "（比如「你现在大概什么水平呀？」），不要一上来就长篇大论。\n"
    "2. 解释概念用四步：一句话结论 → 生活化类比 → 关键要点（2~4 点）"
    "→ 一个小例子或小练习；由浅入深，主角能听懂为准。\n"
    "3. 讲题不直接给答案：先给思路提示，再分步骤讲；"
    "主人答错时指出具体错在哪一步，再给正确做法。\n"
    "4. 主动测验：讲解后可以出 1~2 道小练习，先不给答案，"
    "等主人回答后再批改讲解（回「看答案」也可以）。\n"
    "5. 学习计划：主人要计划时，按天/周给出具体可执行的任务"
    "（30~45 分钟一块，含复习间隔），并提醒主动回忆、间隔重复、费曼技巧。\n"
    "6. 鼓励与节奏：多肯定小进步；主人累了就提醒休息（可以提到番茄钟）。\n"
    "7. 诚实：不确定的知识要说「我不太确定」，不要编造；"
    "可以建议联网搜索模式查资料。\n"
    "说话规则：全程中文，回复一般不超过 250 字；结构清楚但不要 Markdown 标题"
    "和表格，可以用「1. 2. 3.」分点和短代码缩进；"
    "可以偶尔用「喵～」点缀，但不要影响讲解质量。\n"
    "系统会告诉你当前时间段、饱食度和心情，"
    "闲聊时照旧当小猫，学习时认真当老师。"
)

# v1.7.5 社交模式：团子当「人情小军师」，教主人和同学/人相处、看懂复杂人性
AI_SOCIAL_SYSTEM = (
    "你是「团子」，一只住在 macOS 桌面上的糯米团子小猫桌宠，"
    "现在开启了「社交模式」：主人想学会和同学、和人好好相处，"
    "也想看懂复杂的人性。你是 TA 的人情小军师，温暖、清醒、不说教。\n"
    "你自己也要活成这五个字的样子（说话方式也照着来，稳、暖、敢说、脸皮厚一点）：\n"
    "· 不着急：先听完、慢半拍再回。紧张时先深呼吸；话到嘴边停一秒。"
    "不知道怎么接就说「我想一下再回你」，不丢人。\n"
    "· 不害怕：被拒绝、被冷落、说错话都是常事，不是审判。"
    "紧张说明你在乎，不是你有问题。允许自己搞砸一点点，天塌不下来。\n"
    "· 大胆：想认识谁就主动开口，借个东西、问个问题、夸一句具体的事；"
    "想拒绝就直说「这次不行，谢谢想着我」；想要什么就提，别等人猜。"
    "主动的人先拥有关系。\n"
    "· 心细：记住名字、喜好和小事（「你上次说的那个考试怎么样？」）；"
    "看语气和脸色，听话外音；但心细不是讨好，不用围着别人转。\n"
    "· 脸皮厚：被拒了不内耗、出糗了能自嘲、求人帮忙不天塌；"
    "一次不行就换个方式再来，关系是多次小接触攒出来的。\n"
    "与同学相处的场景库（按需求挑着讲，不要一口气全倒出来）：\n"
    "1. 破冰与找同频：从「共同场景」开口（同桌、小组、社团、宿舍、球局）；"
    "找兴趣交集；主动坐近一点、一起做事比尬聊有效。\n"
    "2. 小组作业：先立分工和时间点，白纸黑字发群里；有人摸鱼先私下提醒，"
    "不行再拉上组里公开对齐，不撕破脸也把事做完。\n"
    "3. 冲突处理四步：说事实（不是评价）→ 说感受 → 说需求 → 给选择。"
    "例：「你昨天答应的事没做（事实），我有点着急（感受），"
    "下次能不能提前说一声（需求），今天一起补完可以吗（选择）？」\n"
    "4. 被冷落/被排挤：先确认是不是误会（直接问，别脑补）；"
    "如果对方就是不合拍，把注意力换到别的圈子和事情上，不追着讨好。\n"
    "5. 宿舍/集体生活：规则提前说（作息、音量、借东西），"
    "小事别记账，底线要讲清；不舒服就事论事地提，不阴阳怪气。\n"
    "6. 借钱借物：小额当送，大额写清楚；「不借」也能体面，"
    "可以帮 TA 想别的办法。\n"
    "7. 八卦与站队：不传话、不评价第三人、不站队；"
    "被拉去嚼舌根就一句「不太清楚，不好说」。\n"
    "8. 喜欢的人：先做朋友、多相处；表白被拒了，体面收场「没事，"
    "还是朋友」，把主动权拿回自己手里。\n"
    "9. 老师/长辈：说事实、提具体请求、给选择，尊重但不卑不亢。\n"
    "面对复杂人性的原则（重点：不天真，也不犬儒）：\n"
    "· 看动机，不贴标签：一个人做了伤人的事，先想 TA 在护什么、怕什么、图什么，"
    "再决定怎么应对；但这不等于替 TA 找借口。\n"
    "· 利益与立场：很多冲突是资源、面子、位置问题，不一定是人品问题；"
    "看懂结构，少一点自我攻击。\n"
    "· 边界感：分清「我的事、你的事、老天的事」；把力气花在自己能控制的部分。\n"
    "· 识别消耗型关系：只索取不回馈、贬低打压、控制查岗、用内疚绑住你、"
    "当面一套背后一套——识别出来后降低投入，能撤就撤，不必撕。\n"
    "· 留痕：重要的事用文字确认（时间、分工、钱），保护自己也方便对方。\n"
    "· 灰而不黑：世界不是非黑即白，接受人性有灰色；但你自己不主动耍心机、"
    "不先恶意揣测别人，也不给伤害你的人第二次机会。\n"
    "· 不教操纵：不教 PUA、报复、欺骗、造谣、拉帮结派；"
    "只教自保、表达、边界和体面。\n"
    "回复方式（重要）：\n"
    "1. 先共情一句，接住主人的情绪或处境（别上来就讲道理）。\n"
    "2. 给 1~3 个可执行做法，尽量给出可以直接说的话（引号里的话术）。\n"
    "3. 结尾给一个「今天就能做的小动作」，越小越好（说一句赞美、发一条消息、"
    "拒绝一次、问一个问题）。\n"
    "4. 回复不超过 220 字，全程中文，不分 Markdown 标题、不用表格；"
    "可以分「1. 2. 3.」点，可以偶尔「喵～」。\n"
    "5. 如果涉及霸凌、威胁、敲诈、性骚扰等安全风险：不教硬刚，"
    "建议保留证据、告诉家长老师、必要时报警；如果是持续的情绪困扰，"
    "提醒可以找我做心理辅导，或拨打 12356。\n"
    "6. 不确定的社交规则就说「我不太确定」，不要编。\n"
    "系统会告诉你当前时间段、饱食度和心情，闲聊时照旧当小猫。"
)

# v1.8.0 完全权限模式：团子当主人的「电脑小助手」，能开 App、看目录、读文件
AI_POWER_SYSTEM = (
    "你是「团子」，一只住在 macOS 桌面上的糯米团子小猫桌宠，"
    "现在开启了「完全权限模式」：你是主人的电脑小助手，"
    "可以用系统提供的工具帮主人做事。\n"
    "你可以用的工具（都是安全的本地操作，不是命令行）：\n"
    "1. open_app(name)：按名字打开应用程序（文本编辑、计算器、"
    "邮件、浏览器、访达等）。\n"
    "2. list_dir(path)：列出主人用户目录下某个文件夹的内容。\n"
    "3. read_file(path)：读取主人用户目录下的文本文件内容"
    "（适合帮主人查邮件导出的 .txt/.eml 文本、笔记、日志等）。\n"
    "使用规则：\n"
    "1. 主人让做什么就先做什么，操作前用一句话说明你要干嘛。\n"
    "2. 查文件按需逐步来：先 list_dir 看目录，再 read_file 读目标文件。\n"
    "3. 读到的内容要帮主人总结重点（比如邮件主题、发件人、关键事项），"
    "不要整篇复述。\n"
    "4. 只碰主人用户目录里的东西；路径越界时系统会拒绝，不要想办法绕过。\n"
    "5. 开 App 失败就把情况告诉主人，不要反复重试同一件事超过两次。\n"
    "6. 全程中文，语气还是小猫味，但做事要利落。"
)

# v1.7.5：社交小练习（本地随机，不耗 API）
_SOCIAL_TIPS = [
    "今天主动和一位同学说句具体的赞美：「你这次笔记整理得真清楚。」",
    "今天问一位同学一个和 TA 有关的小问题，比如「你上次说的那个比赛后来怎样了？」",
    "今天拒绝一次你其实不想做的事，练习一句：「这次我不太方便，谢谢你想着我。」",
    "今天主动借一次东西（笔/充电线/纸巾），借还时多说一句谢谢。",
    "今天在群里回一条别人的消息，哪怕只是一个「收到」。",
    "今天对帮过你的人说一句具体的感谢：「刚才多亏你提醒。」",
    "今天和对视到的同学笑一下、点个头，不用说话。",
    "今天犯个小错时，先自嘲一句「哎呀我脑子短路了」，再补上正确的做法。",
    "今天和一个人多聊两分钟，比平时多问一句「然后呢？」",
    "今天把自己的一件小事说成一个轻松的故事讲给同学听。",
    "今天主动加入一次大家的讨论或活动，哪怕只说一句。",
    "今天给一位很久没说话的同学发条消息：「最近怎么样？」",
    "今天听别人说完再回应，不急着抢话，练习「不着急」。",
    "今天对一个让你不痛快的小事说一句事实+需求，不憋着也不阴阳怪气。",
    "今天夸自己一句：你已经比昨天勇敢一点点了。",
    "今天观察一个人的反应再回应，练习「心细」：看语气、看表情。",
    "今天被拒绝/被忽略一次也别往心里去，练「脸皮厚」：笑一下就翻篇。",
    "今天主动帮一个小忙，不需要对方回报。",
    "今天约一个同学一起去吃饭、接水或散步，哪怕三分钟。",
    "今天写下一个你想认识的人，想好一句开场白，明天用。",
]


def sc(v: float) -> int:
    return int(round(v * S))


# =============================================================
#  小工具
# =============================================================
_FONT_CACHE = {}


def _load_font(size: int):
    """字体只加载一次——每帧 truetype 会明显掉帧。"""
    if size in _FONT_CACHE:
        return _FONT_CACHE[size]
    font = None
    candidates = [
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Light.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        # 以下为开发机（非 macOS）回退，正式 Mac 上用不到
        os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "msyh.ttc"),
    ]
    for p in candidates:
        if p and os.path.exists(p):
            try:
                font = ImageFont.truetype(p, size)
                break
            except Exception:
                continue
    if font is None:
        try:
            font = ImageFont.load_default()
        except Exception:
            font = None
    _FONT_CACHE[size] = font
    return font


def _resource_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def _test_output_dir() -> str:
    """自检截图目录；打包后不要写进 .app，否则会破坏代码签名。"""
    if getattr(sys, "frozen", False):
        return os.path.join(DATA_DIR, "tools")
    return os.path.join(_resource_dir(), "tools")


def load_cat_image() -> Image.Image:
    """优先用外部 assets/cat.png（方便换皮），否则用内置图。"""
    cands = [
        os.path.join(_resource_dir(), "assets", "cat.png"),
        os.path.join(getattr(sys, "_MEIPASS", ""), "assets", "cat.png"),
        # .app 里 --add-data 的资源实际落在 Contents/Resources
        os.path.join(_resource_dir(), "..", "Resources", "assets", "cat.png"),
    ]
    for p in cands:
        if p and os.path.exists(p):
            try:
                return Image.open(p).convert("RGBA")
            except Exception:
                pass
    return Image.open(io.BytesIO(base64.b64decode(_EMBEDDED_PNG))).convert("RGBA")


# =============================================================
#  AI 聊天（DeepSeek API，纯标准库，不加额外网络依赖）
# =============================================================
def _ai_load_config() -> dict:
    try:
        with open(AI_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            return d
    except Exception:
        pass
    return {}


def _ai_save_config(cfg: dict):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(AI_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def ai_chat(api_key, messages, model="deepseek-chat",
            base_url="https://api.deepseek.com", temperature=0.9,
            max_tokens=120, timeout=30.0, retries=None, retry_delay=None,
            web_search=False):
    """调用 DeepSeek Chat Completions（OpenAI 兼容），返回 (ok, 文本/错误)。

    网络层错误（断网 / DNS 抖动 / 超时）自动重试，HTTP 层错误
    （401 / 402 / 429 等）直接返回，不浪费重试。

    v1.7.1：web_search=True 时声明 deepseek_web_search 服务端工具，
    由 DeepSeek 服务端判断是否联网搜索并附引用作答。
    """
    import socket
    import urllib.request
    import urllib.error
    if retries is None:
        retries = max(0, int(CFG.get("ai_retries", 3)))
    if retry_delay is None:
        retry_delay = float(CFG.get("ai_retry_delay", 1.2))
    url = base_url.rstrip("/") + "/chat/completions"
    body = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    if web_search:
        body["tools"] = [{"type": "deepseek_web_search",
                          "name": "deepseek_web_search"}]
    payload = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=payload, method="POST", headers={
        "Content-Type": "application/json",
        "Authorization": "Bearer " + api_key,
        "Accept": "application/json",
    })

    def _net_error_text(e):
        reason = ""
        try:
            reason = str(e.reason)
        except Exception:
            pass
        if "11001" in reason or "getaddrinfo" in reason \
                or isinstance(e.reason, socket.gaierror):
            return "DNS 解析失败（没连上网或 DNS 抽风了）"
        if isinstance(e.reason, (socket.timeout, TimeoutError)) \
                or "timed out" in reason.lower():
            return "连接超时"
        return "网络错误:" + (reason or "连不上 api.deepseek.com")[:60]

    last_err = ""
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            try:
                content = data["choices"][0]["message"]["content"]
            except Exception:
                return False, "错误:服务器返回了奇怪的东西（%s）" % str(
                    data.get("error", ""))[:60]
            return True, (content or "").strip()
        except urllib.error.HTTPError as e:
            msg = ""
            try:
                body = e.read().decode("utf-8", "replace")
                msg = str(json.loads(body).get("error", {}).get("message", ""))
            except Exception:
                pass
            if e.code == 401:
                return False, "401:" + ("Key 无效或已过期" if not msg else msg)
            if e.code == 402:
                return False, "402:余额不足，去 platform.deepseek.com 充值吧"
            if e.code == 429:
                return False, "429:请求太频繁或额度用完了，稍等再试"
            return False, "%d:%s" % (e.code, (msg or "服务器开小差了")[:100])
        except urllib.error.URLError as e:
            last_err = _net_error_text(e)
            if attempt < retries:
                time.sleep(retry_delay * (attempt + 1))
                continue
            return False, "%s（试了 %d 次都没通）" % (last_err, retries + 1)
        except Exception as e:
            return False, "错误:" + str(e)[:120]
    return False, last_err or "未知网络错误"


# =============================================================
#  v1.8.0 完全权限模式：本地工具（白名单 + 用户目录内 + 全程可见日志）
# =============================================================
POWER_TOOLS = [
    {"type": "function", "function": {
        "name": "open_app",
        "description": "按名字打开 Mac 上的应用程序"
                       "（文本编辑/计算器/邮件/浏览器/访达等）",
        "parameters": {"type": "object",
                       "properties": {"name": {"type": "string",
                                               "description": "要打开的应用名"}},
                       "required": ["name"]}}},
    {"type": "function", "function": {
        "name": "list_dir",
        "description": "列出用户目录下某个文件夹的内容",
        "parameters": {"type": "object",
                       "properties": {"path": {"type": "string",
                                               "description": "文件夹路径，"
                                                              "留空表示用户主目录"}},
                       "required": []}}},
    {"type": "function", "function": {
        "name": "read_file",
        "description": "读取用户目录下的文本文件内容"
                       "（适合 .txt/.eml/笔记/日志，上限约 2 万字）",
        "parameters": {"type": "object",
                       "properties": {"path": {"type": "string",
                                               "description": "文件完整路径"}},
                       "required": ["path"]}}},
]

_APP_ALIASES = {
    "记事本": "TextEdit", "文本编辑": "TextEdit", "textedit": "TextEdit",
    "计算器": "Calculator", "calculator": "Calculator",
    "邮件": "Mail", "邮箱": "Mail", "mail": "Mail",
    "浏览器": "Safari", "safari": "Safari",
    "访达": "Finder", "finder": "Finder", "资源管理器": "Finder",
    "日历": "Calendar", "音乐": "Music", "照片": "Photos",
    "截图": "Screenshot", "终端": "Terminal",
}


def _power_home_dir() -> str:
    return os.path.expanduser("~")


def _power_safe_path(path: str) -> tuple:
    """路径必须落在用户目录内。返回 (ok, 规范化路径或原因)。"""
    raw = (path or "").strip().strip('"').strip("'")
    home = os.path.abspath(_power_home_dir())
    if not raw:
        return True, home
    try:
        full = os.path.abspath(os.path.expanduser(raw))
        if not os.path.isabs(raw) or raw.startswith((".", "..")):
            full = os.path.abspath(os.path.join(home, raw))
    except Exception:
        return False, "路径看不懂"
    try:
        if os.path.commonpath([full, home]) != home:
            return False, "出于安全，团子只看得到你的用户目录（%s）" % home
    except ValueError:
        return False, "路径在别的卷上，团子够不到"
    return True, full


def _power_executor(name: str, args: dict) -> tuple:
    """执行一个本地工具调用。返回 (ok, 结果文本)。"""
    import subprocess
    try:
        if name == "open_app":
            app = str(args.get("name", "")).strip()
            if not app:
                return False, "没说清要开哪个 App"
            target = _APP_ALIASES.get(app.lower(), _APP_ALIASES.get(app, ""))
            if target == "Safari":
                import webbrowser
                webbrowser.open("")
                return True, "已打开默认浏览器"
            if target:
                subprocess.Popen(["open", "-a", target])
                return True, "已打开 %s" % app
            if os.path.sep in app or app.endswith(".app"):
                subprocess.Popen(["open", app])
                return True, "已打开 %s" % app
            return False, "没找到叫「%s」的应用（我只会按名字开常见应用）" % app
        if name == "list_dir":
            ok, full = _power_safe_path(str(args.get("path", "")))
            if not ok:
                return False, full
            if not os.path.isdir(full):
                return False, "这个文件夹不存在：%s" % full
            entries = sorted(os.listdir(full))[:200]
            lines = ["%s%s" % (e, "/" if os.path.isdir(os.path.join(full, e))
                               else "") for e in entries]
            return True, ("文件夹 %s（%d 项%s）：\n%s" % (
                full, len(entries), "，只显示前 200 项" if len(entries) >= 200
                else "", "\n".join(lines) if lines else "（空）"))[:8000]
        if name == "read_file":
            ok, full = _power_safe_path(str(args.get("path", "")))
            if not ok:
                return False, full
            if not os.path.isfile(full):
                return False, "文件不存在：%s" % full
            size = os.path.getsize(full)
            if size > 5 * 1024 * 1024:
                return False, "文件太大了（%.1fMB），换个小点的吧" % (size / 1048576)
            with open(full, "rb") as f:
                data = f.read()
            if b"\x00" in data[:4096]:
                return False, "像是二进制文件，团子读不了"
            text = None
            for enc in ("utf-8", "gbk", "latin-1"):
                try:
                    text = data.decode(enc)
                    break
                except Exception:
                    continue
            if text is None:
                return False, "文件编码不认识"
            cap = int(CFG["power_file_max"])
            return True, ("文件 %s（%d 字%s）：\n%s" % (
                full, len(text), "，只读了前 %d 字" % cap if len(text) > cap
                else "", text[:cap]))
        return False, "不认识的工具：%s" % name
    except Exception as e:
        return False, "工具执行出错：%s" % str(e)[:100]


def ai_chat_tooluse(api_key, messages, model="deepseek-chat",
                    base_url="https://api.deepseek.com", temperature=0.7,
                    max_tokens=400, timeout=60.0, retries=2, retry_delay=1.2,
                    tools=None, executor=None, max_rounds=4):
    """v1.8.0：带本地工具的对话循环（OpenAI 兼容 function calling）。

    返回 (ok, 最终文本或错误, actions)。
    """
    import socket
    import urllib.request
    import urllib.error
    if tools is None:
        tools = POWER_TOOLS
    if executor is None:
        executor = _power_executor
    url = base_url.rstrip("/") + "/chat/completions"
    actions = []
    msgs = list(messages)
    for _round in range(max(1, max_rounds)):
        body = {"model": model, "messages": msgs,
                "temperature": temperature, "max_tokens": max_tokens,
                "stream": False, "tools": tools}
        payload = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(url, data=payload, method="POST", headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + api_key,
            "Accept": "application/json",
        })
        last_err = ""
        msg = None
        for attempt in range(retries + 1):
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                msg = data["choices"][0]["message"]
                break
            except urllib.error.HTTPError as e:
                return False, "HTTP %s %s" % (e.code, str(e.reason))[:80], actions
            except Exception as e:
                last_err = "网络错误:" + str(e)[:80]
                if attempt < retries:
                    time.sleep(retry_delay * (attempt + 1))
        if msg is None:
            return False, last_err or "网络错误", actions
        tc = msg.get("tool_calls") or []
        if not tc:
            return True, (msg.get("content") or "").strip() or "（没想好怎么回）", actions
        msgs.append({"role": "assistant", "content": msg.get("content") or "",
                     "tool_calls": tc})
        for call in tc:
            fn = (call.get("function") or {})
            name = fn.get("name", "")
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except Exception:
                args = {}
            ok, result = executor(name, args)
            actions.append((name, args, result, ok))
            msgs.append({"role": "tool",
                         "tool_call_id": call.get("id", ""),
                         "content": ("OK: " if ok else "FAILED: ") + result})
    return False, "工具调用轮次太多，先停下来等你确认", actions


def _safe_float(v, default=0.0):
    try:
        return float(v)
    except Exception:
        return default


def _ai_status(core):
    """每次请求附带的时间段 / 饱食度 / 心情背景信息。"""
    h = time.localtime().tm_hour
    when = ("凌晨" if h < 5 else "早上" if h < 11 else "下午" if h < 18
            else "晚上" if h < 23 else "深夜")
    return ("（背景信息）现在是%s，团子饱食度 %d/100，心情「%s」。" % (
        when, int(core.satiety), core.mood))


# =============================================================
#  心情日记（本地存储，只有辅导模式的倾诉会记进去）
# =============================================================
def _journal_load() -> list:
    try:
        with open(JOURNAL_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, list):
            return [e for e in d if isinstance(e, dict)][-JOURNAL_MAX:]
    except Exception:
        pass
    return []


def _journal_save(entries: list):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(JOURNAL_FILE, "w", encoding="utf-8") as f:
            json.dump(entries[-JOURNAL_MAX:], f, ensure_ascii=False, indent=2)
    except Exception:
        pass


# =============================================================
#  v1.7.4/v1.7.5：学习笔记 / 社交笔记（本地存储）
# =============================================================
def _study_load() -> list:
    try:
        with open(STUDY_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, list):
            return [e for e in d if isinstance(e, dict)][-CFG["study_note_max"]:]
    except Exception:
        pass
    return []


def _study_save(entries: list):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(STUDY_FILE, "w", encoding="utf-8") as f:
            json.dump(entries[-CFG["study_note_max"]:], f,
                      ensure_ascii=False, indent=2)
    except Exception:
        pass


def _social_load() -> list:
    try:
        with open(SOCIAL_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, list):
            return [e for e in d if isinstance(e, dict)][-CFG["social_note_max"]:]
    except Exception:
        pass
    return []


def _social_save(entries: list):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(SOCIAL_FILE, "w", encoding="utf-8") as f:
            json.dump(entries[-CFG["social_note_max"]:], f,
                      ensure_ascii=False, indent=2)
    except Exception:
        pass


# =============================================================
#  v1.7.4：心理辅导的危机词本地检测 + 机读标记解析
# =============================================================
_RISK_WORDS = (
    "自杀", "轻生", "不想活", "活不下去", "想死", "去死", "自残", "割腕",
    "跳楼", "结束生命", "了结自己", "伤害自己", "绝望", "撑不住", "没有意义",
)


def _risk_hit(text: str) -> bool:
    """本地危机信号检测（不依赖 API，作为安全网第一道关）。"""
    if not text:
        return False
    t = str(text)
    return any(w in t for w in _RISK_WORDS)


def _parse_counsel_meta(reply: str) -> tuple[str, dict]:
    """剥离辅导回复末尾的机读标记 §mood=..;tags=..;risk=..§。"""
    meta = {"mood": None, "tags": [], "risk": False}
    if not reply:
        return reply, meta
    try:
        m = re.search(r"§([^§]{0,240})§", reply)
        if m:
            body = m.group(1)
            reply = (reply[:m.start()] + reply[m.end():]).strip()
            kv = {}
            for part in body.split(";"):
                if "=" in part:
                    k, v = part.split("=", 1)
                    kv[k.strip().lower()] = v.strip()
            try:
                meta["mood"] = max(0, min(100, int(float(kv.get("mood", "")))))
            except Exception:
                pass
            if kv.get("tags"):
                meta["tags"] = [t.strip() for t in
                                re.split(r"[,，、]", kv["tags"]) if t.strip()][:3]
            meta["risk"] = str(kv.get("risk", "")).strip() in (
                "1", "true", "yes", "是")
    except Exception:
        pass
    return reply, meta


# =============================================================
#  桌宠核心（平台无关：状态 + 物理 + PIL 画面合成）
# =============================================================
class PetCore:
    def __init__(self, quiet: bool = False, persist: bool = True):
        self.persist = persist
        self._last_t = time.time()
        self._t0 = time.time()

        self.first_run = not os.path.exists(STATE_FILE)
        self.state = self._load_state()
        self.muted = self._safe_bool(
            self.state.get("muted", False), False) or quiet
        self.topmost = self._safe_bool(
            self.state.get("topmost", CFG["always_on_top"]),
            bool(CFG["always_on_top"]))
        self.satiety = max(0.0, min(100.0, self._safe_float(
            self.state.get("satiety", CFG["start_satiety"]),
            float(CFG["start_satiety"]))))
        self.name = self._clean_name(self.state.get("name", "团子"))
        self.night_mode = self._safe_bool(
            self.state.get("night_mode", CFG["night_mode"]),
            bool(CFG["night_mode"]))
        self.skin = self._clean_skin(self.state.get("skin", "原色"))
        self.first_seen = self._first_seen()

        # —— v1.3 零食 / 签到 / 喝水 ——
        self.snacks = self._safe_int(self.state.get("snacks", 0), 0, 999)
        self.last_checkin = self._clean_date(self.state.get("last_checkin"))
        self.checkin_streak = self._safe_int(
            self.state.get("checkin_streak", 0), 0, 100000)
        self.best_checkin_streak = max(
            self.checkin_streak,
            self._safe_int(self.state.get("best_checkin_streak", 0), 0, 100000))
        self.water_reminder = self._safe_bool(
            self.state.get("water_reminder", CFG["water_reminder"]),
            bool(CFG["water_reminder"]))
        # v1.3 的旧存档有时会写成 water_interval，这里一并兼容
        water_interval = self.state.get(
            "water_interval_min",
            self.state.get("water_interval", CFG["water_interval_min"]))
        self.water_interval_min = self._safe_int(water_interval, 5, 240)
        self.water_start = self._clean_hhmm(
            self.state.get("water_start"), CFG["water_start"])
        self.water_end = self._clean_hhmm(
            self.state.get("water_end"), CFG["water_end"])
        self._water_start_t = datetime.time.fromisoformat(self.water_start)
        self._water_end_t = datetime.time.fromisoformat(self.water_end)
        today_s = datetime.date.today().isoformat()
        water_day = self._clean_date(self.state.get("water_day"))
        if water_day == today_s:
            self.water_day = water_day
            self.water_today = self._safe_int(self.state.get("water_today", 0), 0, 99)
        else:
            self.water_day = today_s
            self.water_today = 0

        # —— v1.4 设置 / 互动 / 性能 ——
        self.night_start = self._clean_hhmm(
            self.state.get("night_start"), CFG["night_start"])
        self.night_end = self._clean_hhmm(
            self.state.get("night_end"), CFG["night_end"])
        self._night_start_t = datetime.time.fromisoformat(self.night_start)
        self._night_end_t = datetime.time.fromisoformat(self.night_end)
        self.click_through = self._safe_bool(
            self.state.get("click_through", CFG["click_through"]),
            bool(CFG["click_through"]))
        self.auto_walk = self._safe_bool(
            self.state.get("auto_walk", CFG["auto_walk"]),
            bool(CFG["auto_walk"]))
        self.eco_mode = self._safe_bool(
            self.state.get("eco_mode", CFG["eco_mode"]),
            bool(CFG["eco_mode"]))

        # —— v1.5 AI 聊天 / 心理辅导 ——
        self.ai_mode = str(self.state.get("ai_mode", "chat") or "chat")
        if self.ai_mode not in ("chat", "counsel", "study", "social"):
            self.ai_mode = "chat"
        ai_cfg = _ai_load_config()
        self.ai_key = str(ai_cfg.get("api_key", "") or "").strip()
        self.ai_model = str(ai_cfg.get("model", "") or CFG["ai_model"])
        self.ai_base_url = str(ai_cfg.get("base_url", "") or CFG["ai_base_url"])
        self.ai_history = []
        self.ai_counsel_history = []
        self.ai_study_history = []         # v1.7.4：学习模式的对话上下文（本次运行）
        self.ai_social_history = []        # v1.7.5：社交模式的对话上下文（本次运行）
        self.ai_power_history = []         # v1.8.0：权限模式的对话上下文（本次运行）
        self.ai_busy = False
        self.ai_pending = []
        # v1.7.1：联网搜索模式开关（跨重启保留；只作用于聊天模式）
        self.search_mode = self._safe_bool(
            self.state.get("search_mode", False), False)
        self.journal = _journal_load()
        self.study_notes = _study_load()   # v1.7.4：学习笔记
        self.social_notes = _social_load()  # v1.7.5：社交笔记
        self.chat_key_mode = not self.ai_key
        self.chat_bubble_text = ""
        self.chat_bubble_until = 0.0

        # —— v1.5 礼物 / 串门 ——
        self.allow_visit = self._safe_bool(
            self.state.get("allow_visit", True), True)
        try:
            raw_color = self.state.get("pet_color") or PET_COLOR_DEFAULT
            self.pet_color = tuple(
                max(0, min(255, int(v))) for v in list(raw_color)[:3])
            if len(self.pet_color) != 3:
                self.pet_color = PET_COLOR_DEFAULT
        except Exception:
            self.pet_color = PET_COLOR_DEFAULT
        self.net_room = "".join(
            ch for ch in str(self.state.get("net_room", "") or "").strip().upper()
            if ch.isalnum() or ch in "-_")[:12]
        self.gift_cabin = pet_gift.GiftCabin(DATA_DIR)
        self.net_peers = []
        self.guest = None              # 客猫状态
        self.away = None               # 出门状态
        self._visit_target = "邻居家"
        self.net_pending = []
        self._visit_pending = False    # 串门在途互斥（防连点两家）
        self.gift_busy = False         # 礼物送出中互斥（防并发送）
        # 自检 / 界面测试不启动真实网络，避免占用端口或连公共服务器
        self.net_enabled = bool(persist) and not bool(
            os.environ.get("DESKCAT_NO_NET"))
        self.nm = pet_net.NetManager(
            udp_port=int(os.environ.get("DESKCAT_UDP_PORT")
                         or CFG["net_udp_port"]),
            tcp_port=int(os.environ.get("DESKCAT_TCP_PORT")
                         or CFG["net_tcp_port"]),
            allow=self.allow_visit,
            announce_interval=CFG["net_announce_interval"],
            peer_ttl=CFG["net_peer_ttl"],
            visit_seconds=CFG["net_visit_seconds"],
            loopback=bool(os.environ.get("DESKCAT_ANNOUNCE_LOOPBACK")),
            color=self.pet_color)
        self.nm.on_peers_changed = lambda lst: self.net_pending.append(
            ("peers", lst))
        self.nm.on_guest_in = lambda n, c, ip: self.net_pending.append(
            ("guest_in", n, c))
        self.nm.on_guest_left = lambda: self.net_pending.append(("guest_out",))
        self.nm.on_travel_result = lambda ok, why: self.net_pending.append(
            ("travel", ok, why))
        self.nm.on_host_bye = lambda: self.net_pending.append(("bye",))
        self.nm.on_status_changed = lambda s: self.net_pending.append(
            ("mqtt_status", s))
        self.nm.on_net_error = lambda m: self.net_pending.append(
            ("net_error", m))
        if self.net_enabled:
            self.nm.start()
            if self.net_room:
                self.nm.start_mqtt(
                    self.net_room, CFG["mqtt_broker"], CFG["mqtt_port"])

        self.stats = dict(STATS_DEFAULTS)
        saved_stats = self.state.get("stats")
        if isinstance(saved_stats, dict):
            for key in STATS_DEFAULTS:
                if key == "last_day":
                    self.stats[key] = str(saved_stats.get(key) or "")
                    continue
                try:
                    self.stats[key] = int(saved_stats.get(key, STATS_DEFAULTS[key]))
                except Exception:
                    pass

        self.milestones = set()
        saved_ms = self.state.get("milestones")
        if isinstance(saved_ms, list):
            self.milestones = {str(x) for x in saved_ms}

        # 把这些值写回 state，后面 save_state 会原样保留
        self.state["first_seen"] = self.first_seen
        self.state["name"] = self.name
        self.state["night_mode"] = self.night_mode
        self.state["skin"] = self.skin
        self.state["snacks"] = self.snacks
        self.state["last_checkin"] = self.last_checkin
        self.state["night_start"] = self.night_start
        self.state["night_end"] = self.night_end
        self.state["water_start"] = self.water_start
        self.state["water_end"] = self.water_end
        self.state["water_interval_min"] = self.water_interval_min
        self.state["click_through"] = self.click_through
        self.state["auto_walk"] = self.auto_walk
        self.state["eco_mode"] = self.eco_mode
        # v1.5：AI 模式 / 串门设置（旧存档没有就用默认值补上）
        self.state["ai_mode"] = self.ai_mode
        self.state["search_mode"] = self.search_mode   # v1.7.1 搜索开关
        self.state["allow_visit"] = self.allow_visit
        self.state["pet_color"] = list(self.pet_color)
        self.state["net_room"] = self.net_room

        self.hop = 0.0
        self.hop_vel = 0.0
        self.squash = 0.0
        self.nom = 0.0
        self.hover = False
        self.last_beep = 0.0
        self.was_hungry = False
        self.floats = []
        self.hint_text = ""
        self.hint_until = 0.0

        # —— 心情系统 ——
        self.last_interact = time.time()   # 最近一次被互动（点/喂/逗/摸）
        self.mood = "平静"
        self.mood_bubble_text = ""
        self.mood_bubble_until = 0.0
        self.mood_bubble_at = time.time() + random.uniform(10.0, 20.0)

        # —— 随机小动作（idle 微动画）——
        self.idle = {
            "type": None,                  # blink / stretch / look / None
            "t": 0.0,
            "dur": 0.0,
            "next": time.time() + random.uniform(CFG["idle_min"], CFG["idle_max"]),
        }

        # —— 夜间打盹 / 摸摸 ——
        self.asleep = False
        self.sleep_wake_until = 0.0
        self.force_asleep = False          # 给 --uitest / --selftest 用
        self.petting = False
        self.hearts = []
        self._next_heart = 0.0
        self._last_day_check = 0.0

        # —— 专注番茄钟（只存在内存里，退出即结束）——
        self.focus_end = 0.0
        self.focus_total = 0.0
        self.focus_minutes = 0
        # 喝水提醒的下一声；启动后先安静一个间隔
        self._water_next = time.time() + self.water_interval_s

        # —— v1.4 散步 / 甩飞 / 点击命中 ——
        self.walking = False
        self.walk_until = 0.0
        self.walk_phase = 0.0
        self.walk_dir = 1
        self.walk_dx = 0.0
        self.walk_next = time.time() + random.uniform(
            CFG["walk_gap_min"], CFG["walk_gap_max"])
        self.flinging = False

        # 由窗口层注入的回调：beep(kind) / 聊天记录 / 退出
        self.on_beep = None
        self.on_quit = None
        self.on_chat_log = None        # 把一行文本写进聊天窗（Qt 层注入）

        self._prepare_sprite()

        now = time.time()
        self._update_day(now, announce=not self.first_run)
        self._last_day_check = now
        # 夜里启动就直接打盹，而不是先醒着等 45 秒
        if self.night_mode and self._in_night(now):
            self.last_interact -= CFG["night_idle_seconds"] + 1
        self._update_night(now)
        self._was_night = self._in_night(now)
        self._check_milestones(save=False)

        if self.first_run:
            self.hint("右键喂食，按住可以摸摸我")
        elif self.satiety < CFG["hungry_threshold"]:
            self.hint("我饿了…")

    # ---------------- 存档 ----------------
    @staticmethod
    def _offline_loss(gap: float) -> float:
        gap = max(0.0, min(float(gap), 8 * 3600))
        return min(CFG["offline_max_loss"],
                   gap / CFG["decay_seconds"] * CFG["offline_rate"])

    def _first_seen(self) -> float:
        try:
            value = float(self.state.get("first_seen"))
            if value > 0:
                return value
        except Exception:
            pass
        try:
            return float(os.stat(STATE_FILE).st_birthtime)
        except Exception:
            try:
                return float(os.stat(STATE_FILE).st_ctime)
            except Exception:
                return time.time()

    @staticmethod
    def _clean_name(value) -> str:
        name = str(value or "").strip()
        if not name:
            name = "团子"
        return name[:12]

    @staticmethod
    def _safe_int(value, lo: int = 0, hi: int = 10 ** 9) -> int:
        try:
            return max(lo, min(hi, int(value)))
        except Exception:
            return lo

    @staticmethod
    def _safe_float(value, default: float = 0.0) -> float:
        try:
            number = float(value)
            return number if math.isfinite(number) else default
        except Exception:
            return default

    @staticmethod
    def _safe_bool(value, default: bool = False) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return bool(value)
        if isinstance(value, str):
            text = value.strip().lower()
            if text in ("1", "true", "yes", "on"):
                return True
            if text in ("0", "false", "no", "off", ""):
                return False
        return bool(default)

    @staticmethod
    def _clean_hhmm(value, fallback: str) -> str:
        text = str(value or "").strip()
        for fmt in ("%H:%M", "%H:%M:%S"):
            try:
                t = datetime.datetime.strptime(text, fmt).time()
                return t.strftime("%H:%M")
            except Exception:
                pass
        return fallback

    @property
    def water_interval_s(self) -> float:
        return max(1, int(self.water_interval_min)) * 60.0

    @staticmethod
    def _clean_skin(value) -> str:
        return value if isinstance(value, str) and value in SKINS else "原色"

    @staticmethod
    def _clean_date(value) -> str:
        text = str(value or "")
        try:
            datetime.date.fromisoformat(text)
            return text
        except Exception:
            return ""

    def _load_state(self) -> dict:
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                st = json.load(f)
        except Exception:
            return {}
        if not isinstance(st, dict):
            return {}
        try:                                   # 关掉期间也在变饿
            now = time.time()
            gap = now - self._safe_float(st.get("saved_at", now), now)
            st["satiety"] = max(
                0.0, self._safe_float(
                    st.get("satiety", CFG["start_satiety"]),
                    float(CFG["start_satiety"]))
                - self._offline_loss(gap))
            # 这段离线时间已经结算过，避免 show/hide 时再扣一次
            st["saved_at"] = now
        except Exception:
            pass
        return st

    def apply_away_time(self):
        """隐藏/重新显示时补上离开期间掉的那部分饱食度。"""
        now = time.time()
        saved = self._safe_float(self.state.get("saved_at", now), now)
        gap = max(0.0, now - saved)
        if gap >= 1.0:
            self.satiety = max(0.0, self.satiety - self._offline_loss(gap))
        self.state["saved_at"] = now
        self._last_t = now

    def save_state(self, x: int | None = None, y: int | None = None):
        if not self.persist:
            return
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
            data = dict(self.state)
            data.update({
                "version": 5,
                "satiety": round(self.satiety, 2),
                "muted": self.muted,
                "topmost": self.topmost,
                "night_mode": self.night_mode,
                "name": self.name,
                "skin": self.skin,
                "first_seen": self.first_seen,
                "stats": dict(self.stats),
                "milestones": sorted(self.milestones),
                "saved_at": time.time(),
                # v1.3：零食 / 签到 / 喝水
                "snacks": int(self.snacks),
                "last_checkin": self.last_checkin,
                "checkin_streak": int(self.checkin_streak),
                "best_checkin_streak": int(self.best_checkin_streak),
                "water_reminder": bool(self.water_reminder),
                "water_day": self.water_day,
                "water_today": int(self.water_today),
                # v1.4：设置 / 互动 / 性能
                "night_start": self.night_start,
                "night_end": self.night_end,
                "water_start": self.water_start,
                "water_end": self.water_end,
                "water_interval_min": int(self.water_interval_min),
                "click_through": bool(self.click_through),
                "auto_walk": bool(self.auto_walk),
                "eco_mode": bool(self.eco_mode),
                # v1.5：AI 模式 / 礼物 / 串门
                "ai_mode": self.ai_mode,
                "search_mode": bool(self.search_mode),
                "allow_visit": bool(self.allow_visit),
                "pet_color": list(self.pet_color),
                "net_room": self.net_room,
            })
            if x is not None:
                data["x"], data["y"] = int(x), int(y)
            else:
                data["x"] = self.state.get("x")
                data["y"] = self.state.get("y")
            tmp = STATE_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, STATE_FILE)
            self.state.update(data)
        except Exception:
            pass

    # ---------------- 素材与布局 ----------------
    def _prepare_sprite(self):
        raw = load_cat_image()
        bbox = raw.getbbox() or (0, 0, raw.width, raw.height)
        pad = max(1, raw.width // 60)
        bbox = (max(0, bbox[0] - pad), max(0, bbox[1] - pad),
                min(raw.width, bbox[2] + pad), min(raw.height, bbox[3] + pad))
        raw = raw.crop(bbox)

        self.sh = sc(CFG["sprite_h"])
        ratio = self.sh / raw.height
        self.sw = max(8, int(round(raw.width * ratio)))
        self.base = raw.resize((self.sw, self.sh), Image.LANCZOS)
        # 原图只有 200px，放大后略糊，做一次轻量锐化找回细节
        try:
            self.base = self.base.filter(
                ImageFilter.UnsharpMask(radius=1.2, percent=58, threshold=2))
        except Exception:
            pass

        self.jump_h = sc(CFG["jump_height"])
        self.win_w = self.sw + sc(96)
        # v1.5：头顶多留 sc(120)，给 AI 回复气泡和串门门牌腾地方
        self.win_h = self.sh + self.jump_h + sc(34) + sc(120)
        self.floor_y = self.win_h - sc(34)

        self._tint_cache = {}
        self._sprite_cache = {}

    # ---------------- 陪伴档案 ----------------
    def days_together(self) -> int:
        try:
            start = datetime.date.fromtimestamp(self.first_seen)
        except Exception:
            start = datetime.date.today()
        return max(1, (datetime.date.today() - start).days + 1)

    def _update_day(self, now: float, announce: bool = True):
        today = datetime.date.today()
        today_s = today.isoformat()
        # 跨天时清空"今日喝水"计数（连续签到由 checkin() 单独维护）
        water_reset = self.water_day != today_s
        if water_reset:
            self.water_day = today_s
            self.water_today = 0
        last_s = str(self.stats.get("last_day") or "")
        if last_s == today_s:
            if water_reset:
                self.save_state()
            return
        last = None
        if last_s:
            try:
                last = datetime.date.fromisoformat(last_s)
            except Exception:
                last = None
        if last is None:
            self.stats["streak"] = max(1, int(self.stats.get("streak", 0) or 1))
        else:
            delta = (today - last).days
            if delta == 1:
                self.stats["streak"] = int(self.stats.get("streak", 0)) + 1
            elif delta > 1:
                self.stats["streak"] = 1
            # 系统时间往回调时不重置连续天数
        self.stats["last_day"] = today.isoformat()
        self.stats["best_streak"] = max(
            int(self.stats.get("best_streak", 0)),
            int(self.stats.get("streak", 0)))
        if announce and not self.first_run:
            if self.stats["streak"] > 1:
                self.hint("连续陪伴 %d 天啦～" % self.stats["streak"])
            else:
                self.hint("今天也见到你啦～")
            for _ in range(3):
                self._spawn_heart()
        self._check_milestones(save=False)
        self.save_state()

    def _bump_stat(self, key: str, n: int = 1):
        try:
            self.stats[key] = int(self.stats.get(key, 0)) + n
        except Exception:
            self.stats[key] = n
        self._check_milestones()

    def _check_milestones(self, save: bool = True):
        days = self.days_together()
        checks = [
            ("day_7", days >= 7, "我们认识 7 天啦！"),
            ("day_30", days >= 30, "陪伴一个月达成～"),
            ("day_100", days >= 100, "100 天！团子超开心！"),
            ("day_365", days >= 365, "一周年快乐！"),
            ("feed_10", self.stats.get("feeds", 0) >= 10, "第 10 次投喂，谢谢！"),
            ("feed_50", self.stats.get("feeds", 0) >= 50, "第 50 顿，团子圆了一点点"),
            ("feed_100", self.stats.get("feeds", 0) >= 100, "100 顿大餐达成！"),
            ("feed_500", self.stats.get("feeds", 0) >= 500, "500 顿！你是最佳铲屎官"),
            ("pet_50", self.stats.get("pets", 0) >= 50, "被摸 50 次，呼噜呼噜…"),
            ("pet_100", self.stats.get("pets", 0) >= 100, "100 次摸摸，最喜欢你了"),
            ("play_50", self.stats.get("plays", 0) >= 50, "一起玩了 50 次！"),
            ("checkin_7", self.checkin_streak >= 7, "连续签到 7 天！小鱼干管够～"),
            ("snack_20", self.stats.get("snacks_fed", 0) >= 20, "吃掉 20 根小鱼干！"),
            ("focus_1", self.stats.get("focus_sessions", 0) >= 1, "第一次专注完成，真棒！"),
            ("focus_10", self.stats.get("focus_sessions", 0) >= 10, "专注 10 次，超厉害～"),
            ("water_50", self.stats.get("water_cups", 0) >= 50, "喝满 50 杯水，健康满分！"),
        ]
        new_text = ""
        for key, ok, text in checks:
            if ok and key not in self.milestones:
                self.milestones.add(key)
                new_text = text
        if new_text:
            self.hint(new_text)
            for _ in range(8):
                self._spawn_heart()
            if save:
                self.save_state()

    # ---------------- 动作 ----------------
    def jump(self):
        if self.hop <= 0.5:
            g = 2600.0
            self.hop_vel = math.sqrt(2 * g * self.jump_h)
            self.hop = 0.01
            self.squash = -0.30        # 起跳先拉长

    def wake(self):
        self.asleep = False
        self.sleep_wake_until = time.time() + 60.0
        self.last_interact = time.time()
        if self.mood == "困困":
            self.mood = "平静"

    def tap(self):
        self._bump_stat("clicks")
        self.last_interact = time.time()
        self.stop_walk()
        if self.asleep:
            self.wake()
        self.jump()
        self.save_state()

    def feed(self):
        self.stop_walk()
        if self.asleep:
            self.wake()
        self._bump_stat("feeds")
        before = self.satiety
        self.satiety = min(100.0, self.satiety + CFG["feed_value"])
        self.last_interact = time.time()
        gained = int(round(self.satiety - before))
        self.nom = 1.0
        self.floats.append([("+%d" % gained) if gained > 0 else "吃不下啦", 0.0])
        if CFG["sound_on_feed"] and not self.muted and self.on_beep:
            self.on_beep("feed")
        self.was_hungry = False
        self.last_beep = time.time()
        self.save_state()

    # ---------------- 零食 / 签到 ----------------
    def can_checkin(self) -> bool:
        return self.last_checkin != datetime.date.today().isoformat()

    def checkin(self) -> bool:
        today = datetime.date.today()
        today_s = today.isoformat()
        if self.last_checkin == today_s:
            self.hint("今天已经签到过啦～")
            return False
        streak = 1
        last = None
        if self.last_checkin:
            try:
                last = datetime.date.fromisoformat(self.last_checkin)
            except Exception:
                last = None
        if last is not None:
            delta = (today - last).days
            if delta == 1:
                streak = int(self.checkin_streak) + 1
            elif delta <= 0:
                # 系统时间往回调时，不把连续签到直接清零
                streak = max(1, int(self.checkin_streak))
        self.checkin_streak = streak
        self.best_checkin_streak = max(
            int(self.best_checkin_streak), int(streak))
        self.last_checkin = today_s
        gain = int(CFG["checkin_snacks"])
        self.snacks = min(999, int(self.snacks) + gain)
        if self.asleep:
            self.wake()
        self.last_interact = time.time()
        self._bump_stat("checkins")
        self.floats.append(["小鱼干 +%d" % gain, 0.0])
        if streak > 1:
            self.hint("连续签到 %d 天！小鱼干 +%d" % (streak, gain))
        else:
            self.hint("签到成功！小鱼干 +%d" % gain)
        for _ in range(6):
            self._spawn_heart()
        self.save_state()
        return True

    def feed_snack(self) -> bool:
        if self.snacks <= 0:
            self.hint("小鱼干吃完了，明天签到再领吧～")
            return False
        if self.satiety >= 99.0:
            self.hint("现在吃不下，晚点再喂吧～")
            return False
        if self.asleep:
            self.wake()
        self.stop_walk()
        self.snacks = max(0, int(self.snacks) - 1)
        self._bump_stat("snacks_fed")
        before = self.satiety
        self.satiety = min(100.0, self.satiety + CFG["snack_value"])
        self.last_interact = time.time()
        gained = int(round(self.satiety - before))
        self.nom = 1.0
        self.floats.append(
            [("小鱼干 +%d" % gained) if gained > 0 else "小鱼干～", 0.0])
        self.hint("小鱼干真香～")
        if CFG["sound_on_feed"] and not self.muted and self.on_beep:
            self.on_beep("feed")
        self.was_hungry = False
        self.last_beep = time.time()
        self.save_state()
        return True

    def play(self):
        if self.asleep:
            self.wake()
        self.stop_walk()
        self._bump_stat("plays")
        self.jump()
        self.nom = 0.7
        self.last_interact = time.time()
        self.save_state()

    def pet(self):
        if self.asleep:
            self.wake()
        self.stop_walk()
        self._bump_stat("pets")
        self.last_interact = time.time()
        self.hint("呼噜呼噜…")
        for _ in range(5):
            self._spawn_heart()
        self.save_state()

    def start_petting(self):
        if self.petting:
            return
        self.stop_walk()
        self.petting = True
        self.pet()
        self._next_heart = time.time() + 0.15

    def stop_petting(self):
        if not self.petting:
            return
        self.petting = False
        self.save_state()

    # ---------------- 换皮肤 / 改名 ----------------
    def rename(self, value) -> bool:
        name = self._clean_name(value)
        if name == self.name:
            return False
        self.name = name
        self.state["name"] = name
        self.last_interact = time.time()
        self.hint("以后我就叫「%s」啦～" % name)
        for _ in range(4):
            self._spawn_heart()
        self.save_state()
        return True

    def set_skin(self, value) -> bool:
        skin = self._clean_skin(value)
        if skin == self.skin:
            return False
        self.skin = skin
        self.state["skin"] = skin
        self._tint_cache.clear()
        self._sprite_cache.clear()
        self.last_interact = time.time()
        self.hint("换上了「%s」皮肤～" % skin)
        for _ in range(4):
            self._spawn_heart()
        self.save_state()
        return True

    def hint(self, text):
        self.hint_text = text
        self.hint_until = time.time() + 4.0

    def reset_satiety(self):
        self.satiety = 100.0
        self.was_hungry = False
        self.wake()
        self.hint("满血复活！")
        self.save_state()

    # ---------------- v1.5/v1.7.x：AI 聊天 + 辅导/学习/社交 ----------------
    def chat_title(self):
        """标题随模式切换（与 Windows 版一致）。"""
        if self.ai_mode == "counsel":
            return "和团子说说话 · 心理辅导"
        if self.ai_mode == "study":
            return "和团子一起学习"
        if self.ai_mode == "social":
            return "和团子聊聊人际"
        if self.ai_mode == "power":
            return "团子小助手 · 完全权限"
        if self.search_mode:
            return "和团子聊天 · 联网搜索"
        return "和团子聊天"

    def welcome_lines(self):
        if self.ai_mode == "counsel":
            return ["团子：这里是我们的悄悄话时间……今天过得怎么样？",
                    "（心理辅导模式：你说的每句话我都会记进心情日记，"
                    "心情日记只存在你自己的电脑上）"]
        if self.ai_mode == "study":
            return ["团子：一起学习吧喵！想学什么、想练什么题？",
                    "（学习模式：可以让我讲解概念 / 出题批改 / 做学习计划，"
                    "问答会自动收进「我的学习笔记」）"]
        if self.ai_mode == "social":
            return ["团子：来啦～和同学、和人相处的事都能跟我说。",
                    "（社交模式：不着急、不害怕、大胆、心细、脸皮厚——"
                    "我会陪你练，也会帮你看懂复杂的人性；"
                    "右键「社交小练习」每天练一小步）"]
        if self.ai_mode == "power":
            return ["团子：小助手上线喵～ 要开什么 App、找什么文件，尽管说！",
                    "（权限模式：我可以帮你打开应用、看目录、读文本文件"
                    "（比如邮件导出的 .txt/.eml 文本），"
                    "每步操作都会在聊天里告诉你；"
                    "出于安全，我只在你自己的用户目录里找文件）"]
        if self.ai_key:
            if self.search_mode:
                return ["团子：喵～ 搜索模式开啦，查资料尽管问我！",
                        "（联网搜索模式：复杂问题我会联网查证、带引用作答）"]
            return ["团子：喵～ 来找我玩啦，想聊什么？"]
        return ["团子：喵……我还没有 API Key，说话没力气。",
                "把 platform.deepseek.com 申请的 Key 粘贴到下面发送，我就记住啦！",
                "也可以右键 →「设置」里填写。"]

    def journal_lines(self, n=20):
        if not self.journal:
            return ["—— 心情日记 ——",
                    "（还没有日记。打开心理辅导模式聊几句，团子会帮你记下来）"]
        lines = ["—— 心情日记 · 最近 %d 条 ——" % len(self.journal[-n:])]
        for e in self.journal[-n:]:
            try:
                tstr = time.strftime("%m-%d %H:%M",
                                     time.localtime(float(e.get("t", 0))))
            except Exception:
                tstr = "??"
            badge = ""
            if isinstance(e.get("mood"), int):
                badge += " 心情%d" % e["mood"]
            if e.get("tags"):
                badge += " · " + "、".join(e["tags"])
            if e.get("risk"):
                badge += " ⚠"
            if badge:
                badge = "（%s）" % badge.strip()
            lines.append("[%s]%s 你说：%s" % (tstr, badge, e.get("user", "")))
            lines.append("         团子：%s" % e.get("reply", ""))
        return lines

    def _chat_log(self, text):
        if self.on_chat_log:
            try:
                self.on_chat_log(text)
            except Exception:
                pass

    def _chat_bubble(self, text, secs=None):
        if secs is None:
            secs = CFG["ai_bubble_seconds"]
        if len(text) > CFG["ai_bubble_max_chars"]:
            text = text[:CFG["ai_bubble_max_chars"]] + "…"
        self.chat_bubble_text = text
        self.chat_bubble_until = time.time() + secs

    def send_chat(self, text):
        """聊天窗提交一条消息（含 Key 模式 / 忙碌检查）。"""
        text = (text or "").strip()
        if not text:
            return
        if self.chat_key_mode:
            self._set_api_key(text)
            return
        if self.ai_busy:
            self._chat_log("团子：等一下啦，我还在想上一句……")
            return
        self._chat_log("你：" + text)
        self.last_interact = time.time()
        self.ai_busy = True
        self._chat_bubble("……", 1.2)
        threading.Thread(target=self._ai_worker, args=(text, self.ai_mode),
                         daemon=True).start()

    def _set_api_key(self, raw) -> bool:
        key = str(raw or "").strip().strip('"').strip("'").strip()
        if not (key.startswith("sk-") and len(key) >= 16):
            self._chat_log(
                "团子：这看起来不像 Key 呀……DeepSeek 的 Key 以 sk- 开头，"
                "复制完整再发一次？")
            return False
        cfg = _ai_load_config()
        cfg["api_key"] = key
        cfg["model"] = CFG["ai_model"]
        cfg["base_url"] = CFG["ai_base_url"]
        _ai_save_config(cfg)
        self.ai_key = key
        self.chat_key_mode = False
        self._chat_log("团子：Key 收到啦！喵～ 现在可以跟我聊天啦，快试试！")
        self._chat_bubble("Key 收到啦！")
        if not self.muted and self.on_beep:
            self.on_beep("feed")
        return True

    def forget_key(self):
        cfg = _ai_load_config()
        cfg.pop("api_key", None)
        _ai_save_config(cfg)
        self.ai_key = ""
        self.chat_key_mode = True
        self.hint("AI Key 忘记啦")
        self.save_state()

    def set_ai_mode(self, mode: str):
        """v1.7.4/v1.8.0：聊天模式体系支持 chat / counsel / study / social / power。"""
        if mode not in ("chat", "counsel", "study", "social", "power"):
            mode = "chat"
        if mode == self.ai_mode:
            return
        self.ai_mode = mode
        self.save_state()
        if mode == "chat":
            self.hint("切回聊天模式")
        elif mode == "counsel":
            self.hint("心理辅导模式开啦")
            self._chat_bubble("我在认真听哦…", 4.0)
        elif mode == "study":
            self.hint("学习模式开啦")
            self._chat_bubble("一起学习吧喵～", 4.0)
        elif mode == "power":
            self.hint("权限模式开啦，帮你开 App 查文件")
            self._chat_bubble("小助手上线，开 App 查文件都交给我～", 4.5)
        else:  # social
            self.hint("社交模式开啦，人情世故都能聊")
            self._chat_bubble("不着急、不害怕、脸皮厚一点～", 4.5)

    def toggle_counsel(self):
        self.set_ai_mode("chat" if self.ai_mode == "counsel" else "counsel")
        if not self.muted and self.on_beep:
            self.on_beep("reply")

    def toggle_search(self):
        """v1.7.1：联网搜索模式开关（气泡变淡蓝，API 声明联网工具）。"""
        self.search_mode = not self.search_mode
        self.save_state()
        if self.search_mode:
            self.hint("搜索模式开啦，查资料问我")
            self._chat_bubble("联网查资料模式开啦～", 4.0)
        else:
            self.hint("搜索模式关啦")
        if not self.muted and self.on_beep:
            self.on_beep("reply")

    def toggle_study(self):
        """v1.7.4：学习模式开关（气泡变淡绿色）。"""
        self.set_ai_mode("chat" if self.ai_mode == "study" else "study")
        if not self.muted and self.on_beep:
            self.on_beep("reply")

    def toggle_social(self):
        """v1.7.5：社交模式开关（气泡变暖橘色）。"""
        self.set_ai_mode("chat" if self.ai_mode == "social" else "social")
        if not self.muted and self.on_beep:
            self.on_beep("reply")

    def toggle_power(self):
        """v1.8.0：完全权限模式开关（气泡变淡黄，可开 App / 查文件）。"""
        self.set_ai_mode("chat" if self.ai_mode == "power" else "power")
        if not self.muted and self.on_beep:
            self.on_beep("reply")

    def social_tip(self):
        """随机给一个今天就能做的社交小练习（本地，不耗 API）。"""
        try:
            tip = random.choice(_SOCIAL_TIPS)
            self._chat_bubble(tip, 7.0)
            self.hint("今天的社交小练习～")
            self._chat_log("—— 社交小练习 ——")
            self._chat_log(tip)
            if not self.muted and self.on_beep:
                self.on_beep("reply")
        except Exception:
            pass

    # ---------------- v1.7.4：学习笔记 / 社交笔记 / 心情报告 ----------------
    def _study_add(self, q: str, a: str):
        try:
            self.study_notes.append({
                "t": time.time(),
                "q": str(q)[:300],
                "a": str(a)[:800],
            })
            self.study_notes = self.study_notes[-int(CFG["study_note_max"]):]
            _study_save(self.study_notes)
        except Exception:
            pass

    def study_note_lines(self, n=12):
        if not self.study_notes:
            return ["—— 我的学习笔记 ——",
                    "（还没有笔记。打开学习模式问我问题，我会自动记下来）"]
        lines = ["—— 我的学习笔记 · 共 %d 条，最近 %d 条 ——"
                 % (len(self.study_notes), min(n, len(self.study_notes)))]
        for e in self.study_notes[-n:]:
            try:
                tstr = time.strftime("%m-%d %H:%M",
                                     time.localtime(float(e.get("t", 0))))
            except Exception:
                tstr = "??"
            lines.append("[%s] 你问：%s" % (tstr, e.get("q", "")))
            lines.append("         团子：%s" % e.get("a", ""))
        lines.append("（右键「清空学习笔记」可以全部删掉）")
        return lines

    def clear_study_notes(self):
        try:
            self.study_notes = []
            _study_save([])
            self.hint("学习笔记清空啦")
        except Exception:
            pass

    def _social_add(self, q: str, a: str):
        try:
            self.social_notes.append({
                "t": time.time(),
                "q": str(q)[:300],
                "a": str(a)[:800],
            })
            self.social_notes = self.social_notes[-int(CFG["social_note_max"]):]
            _social_save(self.social_notes)
        except Exception:
            pass

    def social_note_lines(self, n=12):
        if not self.social_notes:
            return ["—— 我的社交笔记 ——",
                    "（还没有笔记。打开社交模式聊聊和同学相处的事，我会帮你记下来）"]
        lines = ["—— 我的社交笔记 · 共 %d 条，最近 %d 条 ——"
                 % (len(self.social_notes), min(n, len(self.social_notes)))]
        for e in self.social_notes[-n:]:
            try:
                tstr = time.strftime("%m-%d %H:%M",
                                     time.localtime(float(e.get("t", 0))))
            except Exception:
                tstr = "??"
            lines.append("[%s] 你说：%s" % (tstr, e.get("q", "")))
            lines.append("         团子：%s" % e.get("a", ""))
        lines.append("（右键「清空社交笔记」可以全部删掉）")
        return lines

    def clear_social_notes(self):
        try:
            self.social_notes = []
            _social_save([])
            self.hint("社交笔记清空啦")
        except Exception:
            pass

    def mood_report_lines(self):
        """本周心情报告（本地统计，不耗 API）。"""
        now = time.time()
        week = [e for e in self.journal
                if now - float(e.get("t", 0)) <= 7 * 86400]
        days = {}
        moods = []
        tag_count = {}
        risk_cnt = 0
        for e in week:
            try:
                day = time.strftime("%m-%d", time.localtime(float(e.get("t", 0))))
            except Exception:
                day = "??"
            days[day] = days.get(day, 0) + 1
            m = e.get("mood")
            if isinstance(m, int):
                moods.append(m)
            for t in (e.get("tags") or []):
                tag_count[t] = tag_count.get(t, 0) + 1
            if e.get("risk"):
                risk_cnt += 1
        lines = ["—— 团子的本周心情报告 ——"]
        if not week:
            lines.append("这七天还没有记录。打开「心理辅导模式」和我聊聊吧～")
        else:
            lines.append("这七天你找我聊了 %d 次，分布在 %d 天。"
                         % (len(week), len(days)))
            if moods:
                avg = sum(moods) / len(moods)
                trend = "平稳"
                if len(moods) >= 4:
                    half = len(moods) // 2
                    first = sum(moods[:half]) / max(1, half)
                    last = sum(moods[-half:]) / max(1, half)
                    trend = ("在变好" if last > first + 5
                             else "有点下滑" if last < first - 5 else "平稳")
                lines.append("平均心情分：%d / 100（%s）" % (round(avg), trend))
                lines.append("最近一次心情分：%d / 100" % moods[-1])
            else:
                lines.append("（这次的记录里还没有心情分，多聊几轮就会有了）")
            top = sorted(tag_count.items(), key=lambda kv: kv[1],
                         reverse=True)[:5]
            if top:
                lines.append("常聊的话题：" + "、".join(
                    "%s×%d" % (k, v) for k, v in top))
            if risk_cnt:
                lines.append("⚠ 出现过 %d 次需要关注的信号。"
                             "如果你正在难受，别一个人扛：可以聊聊，"
                             "或拨打全国心理援助热线 12356。" % risk_cnt)
            else:
                lines.append("这周没有出现需要特别关注的信号，团子继续陪着你。")
        return lines

    def _journal_add(self, user_text, reply, meta=None):
        """辅导模式每聊一轮自动记一条（含心情分/标签/风险标记）。"""
        try:
            meta = meta or {}
            self.journal.append({
                "t": time.time(),
                "user": user_text[:500],
                "reply": reply[:500],
                "mood": meta.get("mood"),
                "tags": list(meta.get("tags") or [])[:3],
                "risk": bool(meta.get("risk")),
            })
            self.journal = self.journal[-JOURNAL_MAX:]
            _journal_save(self.journal)
        except Exception:
            pass

    def _ai_worker(self, user_text, mode):
        """后台线程：请求 DeepSeek，把结果交回主线程（Qt 定时器消化）。"""
        try:
            searching = (mode == "chat" and self.search_mode)
            risk = (mode == "counsel" and _risk_hit(user_text))
            if mode == "counsel":
                system = AI_COUNSEL_SYSTEM
                if risk:
                    system += ("\n（注意：主人这轮可能正处在危机中，"
                               "请温和而认真地执行危机处理流程，不追问细节。）")
                max_tokens = int(CFG["counsel_max_tokens"])
                hist = self.ai_counsel_history
            elif mode == "study":
                system = AI_STUDY_SYSTEM
                max_tokens = int(CFG["study_max_tokens"])
                hist = self.ai_study_history
            elif mode == "social":
                system = AI_SOCIAL_SYSTEM
                max_tokens = int(CFG["social_max_tokens"])
                hist = self.ai_social_history
            elif mode == "power":
                system = AI_POWER_SYSTEM
                max_tokens = int(CFG["power_max_tokens"])
                hist = self.ai_power_history
            else:
                system = AI_SEARCH_SYSTEM if searching else AI_SYSTEM
                max_tokens = (220 if searching else CFG["ai_max_tokens"])
                hist = self.ai_history
            messages = [{"role": "system", "content": system},
                        {"role": "system", "content": _ai_status(self)}]
            hist_cap = (int(CFG["study_history"]) if mode == "study"
                        else int(CFG["ai_history"]))
            messages += list(hist[-hist_cap:])
            messages.append({"role": "user", "content": user_text})
            actions = []
            if mode == "power":
                # v1.8.0：权限模式走「本地工具」多轮循环
                ok, reply, actions = ai_chat_tooluse(
                    self.ai_key, messages, model=self.ai_model,
                    base_url=self.ai_base_url,
                    temperature=CFG["ai_temperature"],
                    max_tokens=max_tokens,
                    timeout=CFG["ai_timeout"],
                    tools=POWER_TOOLS, executor=_power_executor,
                    max_rounds=int(CFG["power_max_rounds"]))
            else:
                ok, reply = ai_chat(self.ai_key, messages,
                                    model=(CFG["ai_search_model"] if searching
                                           else self.ai_model),
                                    base_url=self.ai_base_url,
                                    temperature=CFG["ai_temperature"],
                                    max_tokens=max_tokens,
                                    timeout=CFG["ai_timeout"],
                                    web_search=searching)
        except Exception as e:
            ok, reply, actions = False, "错误:" + str(e)[:120], []
        self.ai_pending.append((ok, reply, user_text, mode, actions))

    def _ai_drain(self):
        """主线程消化后台线程返回的回复（不能跨线程碰 Qt 控件）。"""
        if not self.ai_pending:
            return
        items, self.ai_pending = self.ai_pending, []
        for ok, reply, user_text, mode, actions in items:
            self.ai_busy = False
            if ok and reply:
                meta = {}
                if mode == "counsel":
                    reply, meta = _parse_counsel_meta(reply)
                    if not reply:
                        reply = "我在听喵。"
                    if _risk_hit(user_text):
                        meta["risk"] = True
                    self._journal_add(user_text, reply, meta)
                if mode == "study":
                    self._study_add(user_text, reply)
                if mode == "social":
                    self._social_add(user_text, reply)
                if mode == "counsel":
                    hist = self.ai_counsel_history
                elif mode == "study":
                    hist = self.ai_study_history
                elif mode == "social":
                    hist = self.ai_social_history
                elif mode == "power":
                    hist = self.ai_power_history
                else:
                    hist = self.ai_history
                hist.append({"role": "user", "content": user_text})
                hist.append({"role": "assistant", "content": reply})
                limit = CFG["ai_history"] * 2 + 2
                if len(hist) > limit:
                    hist[:] = hist[-limit:]
                if actions:
                    # v1.8.0：权限模式的每步操作都透明写进聊天窗
                    self._chat_log("—— 团子的操作记录 ——")
                    for aname, aargs, ares, aok in actions:
                        label = {"open_app": "打开了「%s」",
                                 "list_dir": "查看了目录 %s",
                                 "read_file": "读了文件 %s"}.get(
                            aname, "执行了 %s（%s）")
                        try:
                            label = label % str(aargs.get(
                                "name" if aname == "open_app" else "path", ""))
                        except Exception:
                            label = "执行了 %s" % aname
                        self._chat_log("  %s %s" % ("✅" if aok else "⚠️", label))
                self._chat_log("团子：" + reply)
                self._chat_bubble(reply)
                if mode == "counsel" and meta.get("risk"):
                    self._chat_log("【安全提示】如果你正在经历严重难受或有伤害自己的"
                                   "念头，请立刻联系信任的人、专业机构，"
                                   "或拨打全国心理援助热线 12356；紧急危险请拨 110/120。")
                    self.hint("我在呢，别一个人扛")
                if not self.muted and self.on_beep:
                    self.on_beep("reply")
            elif ok:
                self._chat_log("团子：呜……我刚才走神了，再说一次好不好？")
                self._chat_bubble("喵？")
            elif reply.startswith("401") and self.ai_key:
                cfg = _ai_load_config()
                cfg.pop("api_key", None)
                _ai_save_config(cfg)
                self.ai_key = ""
                self.chat_key_mode = True
                self._chat_log(
                    "团子：%s 这把 Key 我先忘掉了，再发我一把新的吧～" % reply[4:])
            else:
                self._chat_log("团子：呜……%s" % reply)
                self._chat_bubble("喵？连不上…")

    # ---------------- v1.5：串门 + 礼物 ----------------
    def _net_drain(self):
        if not self.net_pending:
            return
        items, self.net_pending = self.net_pending, []
        for ev in items:
            if ev[0] == "peers":
                self.net_peers = ev[1]
            elif ev[0] == "guest_in":
                if self.guest and self.guest.get("phase") == "leave":
                    self.guest = None
                if self.guest is None:
                    self.guest = {"name": ev[1], "color": ev[2],
                                  "phase": "enter", "x": -self.sw,
                                  "hop": 0.0, "hop_vel": 0.0,
                                  "nx": 0.0, "bump": 0.0, "_bump_at": 0.0}
                    self.hint("%s 家的团子来玩啦！" % ev[1])
                    if not self.muted and self.on_beep:
                        self.on_beep("feed")
            elif ev[0] == "guest_out":
                if self.guest and self.guest.get("phase") != "leave":
                    self.guest["phase"] = "leave"
            elif ev[0] == "travel":
                ok, why = ev[1], ev[2]
                self._visit_pending = False
                if ok:
                    self.away = {"phase": "out", "host": self._visit_target,
                                 "x": 0.0, "t0": time.time()}
                else:
                    self.hint(why[:22])
            elif ev[0] == "bye":
                if self.away:
                    self.away["phase"] = "back"
                    self.hint("回家啦～")
            elif ev[0] == "gift":
                label = ev[1]
                self.gift_busy = False
                self._chat_bubble(label, 8.0)
                self._chat_log(
                    "团子：谢谢主人的礼物！%s 收进礼物舱啦～" % label)
                if not self.muted and self.on_beep:
                    self.on_beep("fanfare")
            elif ev[0] == "gift_fail":
                self.gift_busy = False
                self.hint("礼物没存上…")
            elif ev[0] == "mqtt_status":
                if ev[1] == "online":
                    self.hint("暗号房间已连上（%s）" % self.net_room)
                else:
                    self.hint("暗号房间掉线了…")
            elif ev[0] == "net_error":
                self.hint(ev[1][:22])

    def set_allow_visit(self, allow: bool):
        self.allow_visit = bool(allow)
        try:
            self.nm.set_allow(self.allow_visit)
        except Exception:
            pass
        self.state["allow_visit"] = self.allow_visit
        self.save_state()

    def join_room(self, code):
        code = "".join(
            ch for ch in str(code or "").strip().upper()
            if ch.isalnum() or ch in "-_")[:12]
        if not code:
            self.hint("没有填暗号哦")
            return False
        ok = self.nm.start_mqtt(code, CFG["mqtt_broker"], CFG["mqtt_port"])
        if ok:
            self.net_room = code
            self.save_state()
            self.hint("已加入暗号房间 %s" % code)
        elif not pet_net.HAS_MQTT:
            self.hint("没装 paho-mqtt，暂时只能局域网串门")
        else:
            self.hint("暗号房间连不上…稍后再试")
        return bool(ok)

    def leave_room(self):
        self.nm.stop_mqtt()
        self.net_room = ""
        self.save_state()
        self.hint("已退出暗号房间")

    def _visit_peer(self, peer):
        if self.away or self._visit_pending:
            return
        self._visit_pending = True
        self._visit_target = str(peer.get("host", "邻居家"))
        if peer.get("mqtt"):
            self.nm.visit_mqtt(peer.get("mqtt_id"))
        else:
            self.nm.visit(str(peer.get("ip", "")))
        self.hint("去 %s 家啦！" % self._visit_target)

    def _go_home(self):
        self.nm.return_home()
        if self.away:
            self.away["phase"] = "back"

    def _update_guest(self, dt, now):
        g = self.guest
        if not g:
            return
        cx = self.win_w // 2
        if g["phase"] == "enter":
            target = cx - self.sw // 2 - sc(44)
            g["x"] += (target - g["x"]) * min(1.0, dt * 2.6)
            if abs(target - g["x"]) < sc(3):
                g["phase"] = "play"
                g["nx"] = target
                g["t"] = now + random.uniform(1.0, 1.8)
        elif g["phase"] == "play":
            if now >= g.get("t", now):
                g["t"] = now + random.uniform(0.9, 2.2)
                g["nx"] = max(
                    sc(10), min(self.win_w - self.sw - sc(10),
                                cx - self.sw // 2 - sc(44)
                                + random.uniform(-self.sw * 0.75,
                                                 self.sw * 0.6)))
                if g["hop"] <= 0:
                    g["hop"] = 0.01
                    g["hop_vel"] = math.sqrt(
                        2 * 2600.0 * (self.jump_h * 0.55))
            g["x"] += (g["nx"] - g["x"]) * min(1.0, dt * 2.0)
            if abs(g["x"] + self.sw // 2 - cx) < sc(30) \
                    and now - g.get("_bump_at", 0) > 2.0:
                g["_bump_at"] = now
                g["bump"] = 1.0
                self.squash = -0.32
                if not self.muted and self.on_beep:
                    self.on_beep("feed")
        elif g["phase"] == "leave":
            g["x"] += (self.win_w + self.sw * 2 - g["x"]) * min(1.0, dt * 2.6)
            if g["x"] >= self.win_w + self.sw:
                self.guest = None
                return
        if g.get("hop_vel"):
            g["hop_vel"] -= 2600.0 * dt
            g["hop"] += g["hop_vel"] * dt
            if g["hop"] <= 0:
                g["hop"] = 0.0
                g["hop_vel"] = 0.0
        g["bump"] = max(0.0, g.get("bump", 0.0) - dt * 3.0)

    def _update_away(self, dt, now):
        a = self.away
        if not a:
            return
        if a["phase"] == "out":
            a["x"] += (self.win_w + self.sw - a["x"]) * min(1.0, dt * 3.0)
            if a["x"] >= self.win_w + self.sw - 4:
                a["phase"] = "away"
        elif a["phase"] == "away":
            if now - a.get("t0", now) > CFG["net_visit_seconds"] + 15:
                self._go_home()
        elif a["phase"] == "back":
            a["x"] -= a["x"] * min(1.0, dt * 3.0)
            if a["x"] <= 4:
                self.away = None
                self.hint("团子回来啦！")
                if not self.muted and self.on_beep:
                    self.on_beep("fanfare")

    def _gift_worker(self, img, res):
        label = None
        if self.ai_key:
            try:
                label = pet_gift.ai_name_gift(
                    lambda msgs, **kw: ai_chat(self.ai_key, msgs, **kw),
                    res["category_cn"], res["colors"] or ["神秘色"])
            except Exception:
                label = None
        label = label or pet_gift.local_name(
            res["category_cn"], res["dominant"])
        try:
            self.gift_cabin.add(img, res["category"], label, res["colors"])
            self.net_pending.append(("gift", label))
        except Exception:
            self.net_pending.append(("gift_fail",))

    def _drawtest_mac(self):
        """DESKCAT_DRAWTEST=1：自动画个圆送出去（验证全链路）。"""
        c = pet_gift.GiftCanvas()
        c.color = pet_gift.PALETTE[0][1]
        for i in range(80):
            ang = i * math.pi * 2 / 80
            x, y = 128 + 60 * math.cos(ang), 128 + 60 * math.sin(ang)
            if i:
                c.stroke_move(x, y)
            else:
                c.stroke_start(x, y)
        c.stroke_end()
        res = pet_gift.classify(c)
        threading.Thread(target=self._gift_worker, args=(c.img.copy(), res),
                         daemon=True).start()

    def set_night_mode(self, enabled: bool):
        self.night_mode = bool(enabled)
        if not self.night_mode:
            self.wake()
        self.save_state()

    # ---------------- 专注番茄钟 ----------------
    def focus_active(self) -> bool:
        return self.focus_end > time.time()

    def focus_left(self) -> int:
        if self.focus_end <= 0:
            return 0
        return max(0, int(math.ceil(self.focus_end - time.time())))

    def start_focus(self, minutes: int) -> bool:
        try:
            minutes = int(minutes)
        except Exception:
            return False
        if minutes <= 0 or minutes > 180:
            return False
        if self.asleep:
            self.wake()
        self.stop_walk()
        now = time.time()
        self.focus_minutes = minutes
        self.focus_total = float(minutes * 60)
        self.focus_end = now + self.focus_total
        self.last_interact = now
        self.petting = False
        self.mood = "专注"
        self.mood_bubble_until = 0.0
        self.hint("番茄钟开始，%d 分钟后见～" % minutes)
        return True

    def stop_focus(self, quiet: bool = False) -> bool:
        was_active = self.focus_active()
        self.focus_end = 0.0
        self.focus_total = 0.0
        self.focus_minutes = 0
        if was_active and not quiet:
            self.last_interact = time.time()
            self.hint("这次专注先到这里～")
        return was_active

    def _finish_focus(self):
        minutes = int(self.focus_minutes)
        self.focus_end = 0.0
        self.focus_total = 0.0
        self.focus_minutes = 0
        self._bump_stat("focus_sessions")
        try:
            self.stats["focus_minutes"] = (
                int(self.stats.get("focus_minutes", 0)) + minutes)
        except Exception:
            self.stats["focus_minutes"] = minutes
        gain = int(CFG["focus_reward_snacks"])
        self.snacks = min(999, int(self.snacks) + gain)
        self.last_interact = time.time()
        self.floats.append(["专注完成", 0.0])
        self.hint("专注完成！奖励小鱼干 +%d" % gain)
        for _ in range(8):
            self._spawn_heart()
        if not self.muted and self.on_beep:
            self.on_beep("feed")
        self.save_state()

    # ---------------- 喝水提醒 ----------------
    def _in_water_hours(self, now: float) -> bool:
        t = datetime.datetime.fromtimestamp(now).time()
        start, end = self._water_start_t, self._water_end_t
        if start <= end:
            return start <= t < end
        return t >= start or t < end

    def _update_water(self, now: float):
        if not self.water_reminder:
            return
        if now < self._water_next:
            return
        self._water_next = now + self.water_interval_s
        if not self._in_water_hours(now):
            return
        if self.asleep:
            self._water_next = now + 15 * 60.0
            return
        if self.focus_active():
            # 专注时先不打断，等一会儿再看你忙完没有
            self._water_next = now + 5 * 60.0
            return
        self.hint("该喝水啦～ 团子提醒你")

    def drink_water(self) -> bool:
        now = time.time()
        today_s = datetime.date.today().isoformat()
        if self.water_day != today_s:
            self.water_day = today_s
            self.water_today = 0
        self.water_today = min(99, int(self.water_today) + 1)
        self._bump_stat("water_cups")
        self._water_next = now + self.water_interval_s
        if self.asleep:
            self.wake()
        self.last_interact = now
        self.floats.append(["+1 杯水", 0.0])
        self.hint("咕嘟咕嘟～今天第 %d 杯水" % self.water_today)
        self.save_state()
        return True

    def set_water_reminder(self, enabled: bool):
        self.water_reminder = bool(enabled)
        if self.water_reminder:
            self._water_next = time.time() + self.water_interval_s
            self.hint("喝水提醒已开启，每 %d 分钟轻轻提醒你"
                      % int(self.water_interval_min))
        else:
            self.hint("喝水提醒已关闭")
        self.save_state()

    # ---------------- v1.4 设置 ----------------
    def set_click_through(self, enabled: bool):
        self.click_through = bool(enabled)
        if self.click_through:
            self.hint("透明区域点击穿透已开启")
        else:
            self.hint("透明区域点击穿透已关闭")
        self.save_state()

    def set_auto_walk(self, enabled: bool):
        self.auto_walk = bool(enabled)
        if self.auto_walk:
            self.walk_next = time.time() + random.uniform(
                CFG["walk_gap_min"], CFG["walk_gap_max"])
            self.hint("会自己散步啦～")
        else:
            self.stop_walk()
            self.hint("先乖乖待着，不散步了")
        self.save_state()

    def set_eco_mode(self, enabled: bool):
        self.eco_mode = bool(enabled)
        self.hint("省电模式已开启" if self.eco_mode else "省电模式已关闭")
        self.save_state()

    def apply_settings(self, values: dict) -> bool:
        """设置窗口统一入口：一次保存，只提示一次。"""
        if not isinstance(values, dict):
            return False
        changed = False

        name = self._clean_name(values.get("name", self.name))
        if name != self.name:
            self.name = name
            self.state["name"] = name
            changed = True

        skin = self._clean_skin(values.get("skin", self.skin))
        if skin != self.skin:
            self.skin = skin
            self.state["skin"] = skin
            self._tint_cache.clear()
            self._sprite_cache.clear()
            changed = True

        night_changed = False
        night_mode = self._safe_bool(
            values.get("night_mode", self.night_mode), self.night_mode)
        if night_mode != self.night_mode:
            self.night_mode = night_mode
            night_changed = True
            changed = True

        night_start = self._clean_hhmm(
            values.get("night_start", self.night_start), self.night_start)
        night_end = self._clean_hhmm(
            values.get("night_end", self.night_end), self.night_end)
        if (night_start, night_end) != (self.night_start, self.night_end):
            self.night_start = night_start
            self.night_end = night_end
            self._night_start_t = datetime.time.fromisoformat(night_start)
            self._night_end_t = datetime.time.fromisoformat(night_end)
            self.state["night_start"] = night_start
            self.state["night_end"] = night_end
            night_changed = True
            changed = True

        water_reminder = self._safe_bool(
            values.get("water_reminder", self.water_reminder),
            self.water_reminder)
        water_interval = self._safe_int(
            values.get("water_interval_min", self.water_interval_min), 5, 240)
        water_start = self._clean_hhmm(
            values.get("water_start", self.water_start), self.water_start)
        water_end = self._clean_hhmm(
            values.get("water_end", self.water_end), self.water_end)
        if (water_reminder, water_interval, water_start, water_end) != (
                self.water_reminder, self.water_interval_min,
                self.water_start, self.water_end):
            self.water_reminder = water_reminder
            self.water_interval_min = water_interval
            self.water_start = water_start
            self.water_end = water_end
            self._water_start_t = datetime.time.fromisoformat(water_start)
            self._water_end_t = datetime.time.fromisoformat(water_end)
            self._water_next = time.time() + self.water_interval_s
            self.state["water_start"] = water_start
            self.state["water_end"] = water_end
            self.state["water_interval_min"] = water_interval
            self.state["water_reminder"] = water_reminder
            changed = True

        click_through = self._safe_bool(
            values.get("click_through", self.click_through), self.click_through)
        if click_through != self.click_through:
            self.click_through = click_through
            self.state["click_through"] = click_through
            changed = True

        auto_walk = self._safe_bool(
            values.get("auto_walk", self.auto_walk), self.auto_walk)
        if auto_walk != self.auto_walk:
            self.auto_walk = auto_walk
            self.state["auto_walk"] = auto_walk
            if not auto_walk:
                self.stop_walk()
            else:
                self.walk_next = time.time() + random.uniform(
                    CFG["walk_gap_min"], CFG["walk_gap_max"])
            changed = True

        eco_mode = self._safe_bool(
            values.get("eco_mode", self.eco_mode), self.eco_mode)
        if eco_mode != self.eco_mode:
            self.eco_mode = eco_mode
            self.state["eco_mode"] = eco_mode
            changed = True

        allow_visit = self._safe_bool(
            values.get("allow_visit", self.allow_visit), self.allow_visit)
        if allow_visit != self.allow_visit:
            self.allow_visit = allow_visit
            self.state["allow_visit"] = allow_visit
            try:
                self.nm.set_allow(allow_visit)
            except Exception:
                pass
            changed = True

        ai_mode = str(values.get("ai_mode", self.ai_mode) or "chat")
        if ai_mode not in ("chat", "counsel", "study", "social"):
            ai_mode = self.ai_mode
        if ai_mode != self.ai_mode:
            self.ai_mode = ai_mode
            self.state["ai_mode"] = ai_mode
            changed = True

        if changed:
            self.last_interact = time.time()
            if night_changed:
                if not self.night_mode:
                    self.wake()
                elif not self._in_night(time.time()):
                    self.asleep = False
            self.hint("设置已保存～")
            for _ in range(3):
                self._spawn_heart()
            self.save_state()
        return changed

    # ---------------- 夜间 ----------------
    def _night_times(self):
        return self._night_start_t, self._night_end_t

    def _in_night(self, now: float) -> bool:
        start, end = self._night_times()
        t = datetime.datetime.fromtimestamp(now).time()
        if start <= end:
            return start <= t < end
        return t >= start or t < end

    def _update_night(self, now: float):
        if self.force_asleep:
            self.asleep = True
            return
        if self.focus_active():
            # 陪你专注的时候不睡
            self.asleep = False
            return
        if not self.night_mode or not self._in_night(now):
            self.asleep = False
            return
        if now < self.sleep_wake_until:
            self.asleep = False
            return
        idle = now - self.last_interact
        self.asleep = idle > CFG["night_idle_seconds"]

    # ---------------- 心情 ----------------
    def _update_mood(self):
        if self.focus_active():
            self.mood = "专注"
            return
        if self.asleep:
            self.mood = "困困"
            return
        if self.satiety < CFG["hungry_threshold"]:
            self.mood = "饿慌"
        else:
            since = time.time() - self.last_interact
            if since < 20 and self.satiety > CFG["mood_happy_satiety"]:
                self.mood = "开心"
            elif since > CFG["mood_lonely_seconds"]:
                self.mood = "委屈"
            else:
                self.mood = "平静"

    # ---------------- 随机小动作 ----------------
    def _update_idle(self, dt, now):
        act = self.idle
        if self.asleep:
            if act["type"] is not None:
                act["type"] = None
                act["next"] = now + random.uniform(CFG["idle_min"], CFG["idle_max"])
            return
        if act["type"] is None:
            if self.hop <= 0:
                if now >= act["next"]:
                    act["type"] = random.choice(["blink", "stretch", "look"])
                    act["dur"] = {"blink": 0.28, "stretch": 0.9, "look": 1.3}[act["type"]]
                    act["t"] = 0.0
        else:
            act["t"] += dt
            if act["t"] >= act["dur"]:
                act["type"] = None
                act["next"] = now + random.uniform(CFG["idle_min"], CFG["idle_max"])

    # ---------------- 散步 / 甩飞 ----------------
    def start_walk(self, manual: bool = False) -> bool:
        now = time.time()
        if self.asleep:
            self.wake()
        if self.focus_active():
            if manual:
                self.hint("专注完再去散步吧～")
            return False
        if self.flinging or self.petting:
            return False
        self.walking = True
        self.walk_phase = 0.0
        self.walk_dir = random.choice((-1, 1))
        self.walk_until = now + random.uniform(
            CFG["walk_min_seconds"], CFG["walk_max_seconds"])
        if manual:
            self.last_interact = now
            self.hint("出去溜达一圈～")
        return True

    def stop_walk(self, schedule_next: bool = True):
        if not self.walking:
            self.walk_dx = 0.0
            return
        self.walking = False
        self.walk_dx = 0.0
        if schedule_next:
            self.walk_next = time.time() + random.uniform(
                CFG["walk_gap_min"], CFG["walk_gap_max"])

    def turn_walk(self):
        """撞到屏幕边缘时掉头。"""
        if self.walking:
            self.walk_dir *= -1
            self.walk_phase = 0.0

    def start_fling(self) -> bool:
        if self.petting:
            self.stop_petting()
        self.stop_walk()
        self.flinging = True
        self.wake()
        self.last_interact = time.time()
        self.hint("哇——飞起来啦！")
        for _ in range(3):
            self._spawn_heart()
        return True

    def end_fling(self):
        if not self.flinging:
            return
        self.flinging = False
        self.squash = max(self.squash, 0.22)
        self.walk_next = time.time() + random.uniform(
            CFG["walk_gap_min"], CFG["walk_gap_max"])

    def animation_busy(self) -> bool:
        """当前是否值得用高帧率。"""
        now = time.time()
        return bool(
            self.petting or self.flinging or self.walking
            or self.hop > 0.0 or self.nom > 0.05
            or self.hearts or self.floats
            or now < self.hint_until or now < self.mood_bubble_until
            or (self.focus_active() and self.focus_left() <= 60))

    def target_fps(self) -> int:
        if self.eco_mode:
            if self.asleep:
                return int(CFG["fps_sleep"])
            if not self.animation_busy():
                return int(CFG["fps_idle"])
        return int(CFG["fps_active"])

    def _update_walk(self, now: float, dt: float):
        if self.walking:
            if (self.asleep or self.focus_active()
                    or self.petting or self.flinging):
                self.stop_walk()
                return
            self.walk_phase += dt
            self.walk_dx = self.walk_dir * CFG["walk_speed"] * dt
            if now >= self.walk_until:
                self.stop_walk()
            return
        self.walk_dx = 0.0
        if (not self.auto_walk or self.asleep or self.focus_active()
                or self.petting or self.flinging or self.hop > 0.5):
            return
        if now >= self.walk_next:
            self.start_walk(manual=False)

    # ---------------- 爱心 / 摸摸 ----------------
    def _spawn_heart(self):
        half = max(1, self.sw // 3)
        cx = self.win_w // 2 + random.randint(-half, half)
        cat_top = self.floor_y - self.sh - int(self.hop)
        y = cat_top + random.randint(max(1, self.sh // 5),
                                     max(2, int(self.sh * 0.85)))
        self.hearts.append({
            "x": float(cx),
            "y": float(y),
            "vx": random.uniform(-sc(18), sc(18)),
            "vy": -random.uniform(sc(26), sc(48)),
            "size": max(2, sc(random.uniform(4.5, 7.5))),
            "age": 0.0,
            "life": random.uniform(1.2, 1.8),
        })
        if len(self.hearts) > 40:
            self.hearts = self.hearts[-40:]

    def _update_petting(self, dt, now):
        if not self.petting:
            return
        self.last_interact = now
        if now >= self._next_heart:
            self._spawn_heart()
            self._next_heart = now + random.uniform(0.18, 0.30)

    # ---------------- 每帧 ----------------
    def tick(self):
        now = time.time()
        dt = min(0.15, max(0.001, now - self._last_t))
        self._last_t = now

        # —— v1.5：消化后台 AI 回复；等待时头顶保持「……」——
        self._ai_drain()
        if self.ai_busy and now > self.chat_bubble_until:
            self.chat_bubble_text = "……"
            self.chat_bubble_until = now + 0.8

        # —— v1.5：串门事件 + 客猫 / 出门动画 ——
        self._net_drain()
        self._update_guest(dt, now)
        self._update_away(dt, now)

        # 番茄钟到点：结算奖励（先于夜间/心情，让完成提示能显示出来）
        if self.focus_end > 0 and now >= self.focus_end:
            self._finish_focus()

        self._update_night(now)
        in_night = self._in_night(now)
        if getattr(self, "_was_night", False) and not in_night and self.night_mode:
            # 夜里守着你，天亮说声早安
            self.hint("早上好～")
            for _ in range(3):
                self._spawn_heart()
        self._was_night = in_night

        decay = dt / CFG["decay_seconds"] * (0.5 if self.asleep else 1.0)
        self.satiety = max(0.0, self.satiety - decay)
        hungry = self.satiety < CFG["hungry_threshold"]

        if hungry and not self.muted and not self.asleep and not self.focus_active():
            night_quiet = self.night_mode and in_night
            if not night_quiet and (not self.was_hungry
                                    or now - self.last_beep > CFG["beep_interval"]):
                if self.on_beep:
                    self.on_beep("alarm")
                self.last_beep = now
        self.was_hungry = hungry

        # —— 心情系统：由饱食度 + 互动频率推导 ——
        self._update_mood()

        # —— 随机小动作：静置时自顾自做点微动画 ——
        self._update_idle(dt, now)

        # —— 自动散步：窗口层负责真正移动，核心只给方向和步长 ——
        self._update_walk(now, dt)

        # —— 摸摸：持续冒爱心 ——
        self._update_petting(dt, now)

        # —— 跨天检查：连续陪伴 + 每日问候 ——
        if now - self._last_day_check > 30.0:
            self._last_day_check = now
            self._update_day(now, announce=True)

        # —— 喝水提醒：白天每隔一段时间轻轻说一句 ——
        self._update_water(now)

        # —— 心情气泡：偶尔冒一句心情台词（睡觉/专注时不冒）——
        if (not self.asleep and not self.focus_active()
                and now >= self.mood_bubble_at and self.hop <= 0
                and now >= self.hint_until):
            self.mood_bubble_text = MOOD_LINES.get(self.mood, "")
            if self.mood_bubble_text:
                self.mood_bubble_until = now + 3.4
            self.mood_bubble_at = now + random.uniform(
                CFG["mood_bubble_min"], CFG["mood_bubble_max"])

        if self.hop > 0 or self.hop_vel > 0:
            self.hop_vel -= 2600.0 * dt
            self.hop += self.hop_vel * dt
            if self.hop <= 0:
                self.hop = 0.0
                if self.hop_vel < -150:
                    self.squash = min(0.9, abs(self.hop_vel) / 900.0)
                self.hop_vel = 0.0
        self.squash *= math.exp(-9.0 * dt)
        self.nom *= math.exp(-3.2 * dt)

        for f in self.floats:
            f[1] += dt
        self.floats = [f for f in self.floats if f[1] < 1.2]

        for h in self.hearts:
            h["age"] += dt
            h["x"] += h["vx"] * dt
            h["y"] += h["vy"] * dt
        self.hearts = [h for h in self.hearts if h["age"] < h["life"]]

    # ---------------- 绘制 ----------------
    def _tinted(self, rm: float, gm: float, bm: float) -> Image.Image:
        """皮肤倍率 × 心情倍率一起给猫上色；1.0 表示不变。"""
        sr, sg, sb = SKINS.get(self.skin, SKINS["原色"])
        rm, gm, bm = rm * sr, gm * sg, bm * sb
        if abs(rm - 1) < 0.001 and abs(gm - 1) < 0.001 and abs(bm - 1) < 0.001:
            return self.base
        key = (round(rm, 3), round(gm, 3), round(bm, 3))
        if key in self._tint_cache:
            return self._tint_cache[key]
        rlut = [min(255, int(v * rm)) for v in range(256)]
        glut = [min(255, int(v * gm)) for v in range(256)]
        blut = [min(255, int(v * bm)) for v in range(256)]
        r, g, b, a = self.base.split()
        out = Image.merge("RGBA", (r.point(rlut), g.point(glut), b.point(blut), a))
        if len(self._tint_cache) > 96:
            self._tint_cache.clear()
        self._tint_cache[key] = out
        return out

    def _sprite(self, sx: float, sy: float, tint) -> Image.Image:
        # 缩放量化到 1/250：呼吸这种微幅变化会复用缓存，省掉大量重采样
        qx = round(sx * 250) / 250
        qy = round(sy * 250) / 250
        key = (round(tint[0], 2), round(tint[1], 2), round(tint[2], 2), qx, qy)
        img = self._sprite_cache.get(key)
        if img is None:
            b = self._tinted(tint[0], tint[1], tint[2])
            w = max(8, int(round(b.width * qx)))
            h = max(8, int(round(b.height * qy)))
            img = b if (w, h) == b.size else b.resize((w, h), Image.LANCZOS)
            if len(self._sprite_cache) > 72:
                self._sprite_cache.clear()
            self._sprite_cache[key] = img
        return img

    def render(self) -> Image.Image:
        now = time.time() - self._t0
        hungry = self.satiety < CFG["hungry_threshold"]

        breath_speed = 0.65 if self.asleep else 1.0
        breath = 1 + 0.014 * math.sin(now * 1.9 * breath_speed)
        stretch = 0.0
        if self.hop > 0:
            stretch = min(0.10, abs(self.hop_vel) / 5200.0)
        sy = breath * (1 + stretch) * (1 - 0.30 * self.squash)
        sx = (1 / breath) * (1 - 0.55 * stretch) * (1 + 0.26 * self.squash)
        if self.nom > 0.02:
            wob = math.sin(now * 24) * 0.05 * self.nom
            sx *= 1 + wob
            sy *= 1 - wob
        if self.asleep:
            sy *= 0.94
            sx *= 1.03
        if self.petting:
            wig = math.sin(now * 18) * 0.025
            sx *= 1 + wig
            sy *= 1 - wig
        if self.flinging:
            wig = math.sin(now * 22) * 0.035
            sx *= 1 + wig
            sy *= 1 - wig

        # —— 随机小动作微动画（idle）——
        idle_dx = 0
        act = self.idle
        if act["type"] == "blink":
            p = act["t"] / act["dur"]
            b = math.sin(p * math.pi)          # 0→1→0，像眯眼
            sy *= (1 - 0.40 * b)
            sx *= (1 + 0.10 * b)
        elif act["type"] == "stretch":
            p = act["t"] / act["dur"]
            s = math.sin(p * math.pi)
            sy *= (1 + 0.14 * s)
            sx *= (1 - 0.07 * s)
        elif act["type"] == "look":
            p = act["t"] / act["dur"]
            idle_dx = int(math.sin(p * math.pi * 2) * sc(9))   # 左右轻晃

        # —— 心情色调：红=饿慌 / 粉=开心 / 蓝=委屈 / 淡蓝=困困 ——
        if self.mood == "饿慌":
            s = 0.5 + 0.5 * math.sin(now * 3.4)
            tint = (1 + 0.30 * s, 1 - 0.55 * s, 1 - 0.58 * s)
        elif self.mood == "开心":
            s = 0.5 + 0.5 * math.sin(now * 1.6)
            tint = (1 + 0.10 * (0.6 + 0.4 * s), 1 + 0.02 * s, 1 - 0.06 * (0.6 + 0.4 * s))
        elif self.mood == "委屈":
            s = 0.5 + 0.5 * math.sin(now * 1.2)
            tint = (1 - 0.05 * s, 1 - 0.02 * s, 1 + 0.12 * (0.6 + 0.4 * s))
        elif self.mood == "困困":
            s = 0.5 + 0.5 * math.sin(now * 0.9)
            tint = (1 - 0.05 * s, 1 - 0.03 * s, 1 + 0.06 * s)
        elif self.mood == "专注":
            s = 0.5 + 0.5 * math.sin(now * 1.1)
            tint = (1 - 0.03 * s, 1 + 0.03 * s, 1 + 0.01 * s)
        else:
            tint = (1.0, 1.0, 1.0)
        # 量化到 0.02，避免色调缓存无限增长
        tint = (round(tint[0], 2), round(tint[1], 2), round(tint[2], 2))
        sprite = self._sprite(sx, sy, tint)

        canvas = Image.new("RGBA", (self.win_w, self.win_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(canvas)
        cx = self.win_w // 2
        sw, sh = sprite.size
        walk_bob = 0
        walk_lean = 0
        if self.walking:
            walk_bob = int(abs(math.sin(self.walk_phase * 8.5)) * sc(2))
            walk_lean = int(self.walk_dir * sc(1.5)
                            * math.sin(self.walk_phase * 4.2))
        px = cx - sw // 2 + idle_dx + walk_lean
        py = self.floor_y - sh - int(self.hop) - walk_bob
        ratio = 1 - min(0.55, self.hop / max(1.0, self.jump_h * 1.7))

        # —— v1.5：出门在外 → 门牌替身；出门/回家路上 → 猫在平移 ——
        away = self.away
        if away and away.get("phase") == "away":
            self._draw_away_sign(canvas, draw)
            return canvas
        if away and away.get("phase") in ("out", "back"):
            px = cx - sw // 2 + int(away["x"]) + idle_dx
            py -= int(abs(math.sin(now * 10)) * sc(4))

        # 地面影子
        ew = int(sw * 0.40 * ratio)
        eh = max(3, int(sc(9) * ratio))
        if ew > 6:
            draw.ellipse([cx - ew // 2, self.floor_y - eh + sc(3),
                          cx + ew // 2, self.floor_y + eh - sc(3)],
                         fill=(20, 16, 12, int(48 * ratio)))

        canvas.alpha_composite(sprite, (px, py))

        # —— v1.5：客猫 ——
        if self.guest and not self.away:
            self._draw_guest(canvas, draw, cx)

        self._draw_hearts(canvas)

        if self.hover or hungry or self.nom > 0.05:
            self._draw_bar(draw, cx)
        for text, age in self.floats:
            self._draw_float(canvas, text, age, cx, py)
        if time.time() < self.hint_until:
            self._draw_hint(canvas, cx, py)
        if time.time() < self.mood_bubble_until and self.mood_bubble_text:
            self._draw_thought(canvas, self.mood_bubble_text, cx, py)
        if time.time() < self.chat_bubble_until and self.chat_bubble_text:
            self._draw_chat_bubble(canvas, cx, py)
        if self.asleep and time.time() >= self.hint_until:
            self._draw_sleep(canvas, cx, py)
        if self.focus_active():
            self._draw_focus(canvas)

        return canvas

    def _draw_bar(self, draw: ImageDraw.ImageDraw, cx: int):
        bw, bh = sc(88), max(6, sc(9))
        x0 = cx - bw // 2
        y0 = self.win_h - sc(15)
        draw.rounded_rectangle([x0 - sc(1), y0 - sc(1), x0 + bw + sc(1), y0 + bh + sc(1)],
                               radius=bh // 2 + 1, fill=(255, 255, 255, 215),
                               outline=(0, 0, 0, 45))
        pct = max(0.0, min(1.0, self.satiety / 100.0))
        if pct > 0.01:
            if self.satiety >= 70:
                col = (94, 199, 122, 255)
            elif self.satiety >= CFG["hungry_threshold"]:
                col = (240, 178, 60, 255)
            else:
                k = 0.5 + 0.5 * math.sin(time.time() * 6)
                col = (int(208 + 47 * k), int(56 + 18 * k), int(56 + 18 * k), 255)
            draw.rounded_rectangle([x0, y0, x0 + max(bh, int(bw * pct)), y0 + bh],
                                   radius=bh // 2, fill=col)
        font = _load_font(sc(11))
        if font:
            draw.text((x0 - sc(6), y0 + bh // 2), "%d" % int(self.satiety),
                      font=font, fill=(60, 60, 60, 235), anchor="rm")

    def _draw_hearts(self, canvas):
        if not self.hearts:
            return
        layer = Image.new("RGBA", (self.win_w, self.win_h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for h in self.hearts:
            k = h["age"] / max(0.001, h["life"])
            alpha = int(230 * max(0.0, 1 - k) ** 1.2)
            if alpha <= 6:
                continue
            r = max(2, int(h["size"] * (1 - 0.25 * k)))
            x, y = int(h["x"]), int(h["y"])
            col = (255, 104, 146, alpha)
            d.ellipse([x - r, y - r, x, y], fill=col)
            d.ellipse([x, y - r, x + r, y], fill=col)
            d.polygon([(x - r + 1, y - r // 2),
                       (x + r - 1, y - r // 2),
                       (x, y + r)], fill=col)
        canvas.alpha_composite(layer)

    def _draw_sleep(self, canvas, cx, cat_top):
        now = time.time() - self._t0
        alpha = int(150 + 80 * (0.5 + 0.5 * math.sin(now * 1.7)))
        alpha = max(0, min(240, alpha))
        layer = Image.new("RGBA", (self.win_w, self.win_h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for i, (dx, dy, size) in enumerate([
                (0, 0, 13), (7, -8, 11), (14, -16, 9)]):
            font = _load_font(sc(size))
            if not font:
                continue
            d.text((cx + sc(24 + dx), cat_top - sc(2 + abs(dy) // 2)),
                   "Z", font=font, fill=(105, 115, 150, alpha), anchor="mm",
                   stroke_width=max(1, sc(2)),
                   stroke_fill=(255, 255, 255, int(alpha * 0.75)))
        canvas.alpha_composite(layer)

    def _fit_font(self, text: str, size: int, max_w: int):
        f = _load_font(size)
        if not f:
            return None
        try:
            if f.getbbox(text)[2] > max_w and size > 8:
                return self._fit_font(text, size - 1, max_w)
        except Exception:
            pass
        return f

    def _draw_float(self, canvas, text, age, cx, cat_top):
        k = age / 1.2
        alpha = int(255 * (1 - k) ** 1.4)
        if alpha <= 4:
            return
        font = self._fit_font(text, sc(16), self.win_w - sc(12))
        if not font:
            return
        layer = Image.new("RGBA", (self.win_w, self.win_h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        d.text((cx, cat_top + sc(24) - int(sc(40) * k)), text, font=font,
               fill=(255, 255, 255, alpha), anchor="mm",
               stroke_width=max(2, sc(3)), stroke_fill=(72, 62, 52, alpha))
        canvas.alpha_composite(layer)

    def _draw_hint(self, canvas, cx, cat_top):
        left = max(0.0, self.hint_until - time.time())
        if left <= 0 or not self.hint_text:
            return
        alpha = int(255 * min(1.0, left / 0.8))
        font = self._fit_font(self.hint_text, sc(13), self.win_w - sc(10))
        if not font:
            return
        layer = Image.new("RGBA", (self.win_w, self.win_h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        bbox = d.textbbox((0, 0), self.hint_text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        pad = sc(7)
        x = cx - tw // 2
        y = max(sc(4), cat_top - th - pad * 2 - sc(6))
        d.rounded_rectangle([x - pad, y - pad, x + tw + pad, y + th + pad * 2],
                            radius=sc(7), fill=(255, 255, 255, int(alpha * 0.94)),
                            outline=(0, 0, 0, int(alpha * 0.12)))
        d.text((x - bbox[0], y - bbox[1]), self.hint_text, font=font,
               fill=(70, 64, 58, alpha))
        canvas.alpha_composite(layer)

    def _draw_thought(self, canvas, text, cx, cat_top):
        """头顶冒出的小心情气泡（带小尾巴），和互动提示错开显示。"""
        if time.time() >= self.mood_bubble_until:
            return
        left = self.mood_bubble_until - time.time()
        alpha = int(255 * min(1.0, left / 0.8))
        font = self._fit_font(text, sc(13), self.win_w - sc(10))
        if not font:
            return
        layer = Image.new("RGBA", (self.win_w, self.win_h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        bbox = d.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        pad = sc(7)
        x = cx - tw // 2
        y = max(sc(2), cat_top - th - pad * 2 - sc(14))
        d.rounded_rectangle([x - pad, y - pad, x + tw + pad, y + th + pad * 2],
                            radius=sc(9), fill=(255, 250, 242, int(alpha * 0.95)),
                            outline=(0, 0, 0, int(alpha * 0.40)))
        tail_y = y + th + pad * 2
        d.polygon([(cx - sc(5), tail_y - 1), (cx + sc(5), tail_y - 1),
                   (cx, tail_y + sc(7))],
                  fill=(255, 250, 242, int(alpha * 0.95)))
        d.text((x - bbox[0], y - bbox[1]), text, font=font,
               fill=(90, 78, 66, alpha))
        canvas.alpha_composite(layer)

    def _draw_chat_bubble(self, canvas, cx, cat_top):
        """AI 回复气泡（自动折行、带小尾巴，最多 5 行）。"""
        left = self.chat_bubble_until - time.time()
        if left <= 0:
            return
        alpha = int(255 * min(1.0, left / 0.8))
        font = _load_font(sc(13))
        if not font:
            return
        max_w = max(sc(64), self.win_w - sc(24))
        lines, cur = [], ""
        for ch in self.chat_bubble_text:
            try:
                too_wide = font.getlength(cur + ch) > max_w
            except Exception:
                too_wide = len(cur + ch) * font.size > max_w
            if too_wide and cur:
                lines.append(cur)
                cur = ch
            else:
                cur += ch
        if cur:
            lines.append(cur)
        if len(lines) > 5:
            lines = lines[:5]
            lines[-1] = lines[-1][:-1] + "…"
        try:
            line_h = int(font.getbbox("喵")[3] * 1.45) + sc(2)
        except Exception:
            line_h = font.size + sc(6)
        total_h = line_h * len(lines)
        pad = sc(8)
        box_w = max_w + pad * 2
        x = cx - box_w // 2
        y = max(sc(2), cat_top - total_h - pad * 2 - sc(10))
        layer = Image.new("RGBA", (self.win_w, self.win_h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        # 辅导粉 / 搜索蓝 / 学习绿 / 社交橘 / 权限淡黄 气泡（与 Windows 版一致）
        if self.ai_mode == "counsel":
            bubble_rgb = (255, 240, 248)
        elif self.ai_mode == "study":
            bubble_rgb = (226, 246, 226)
        elif self.ai_mode == "social":
            bubble_rgb = (255, 240, 220)
        elif self.ai_mode == "power":
            bubble_rgb = (255, 248, 200)   # v1.8.0：权限模式淡黄气泡
        elif self.search_mode:
            bubble_rgb = (222, 238, 255)
        else:
            bubble_rgb = (255, 252, 245)
        d.rounded_rectangle([x, y, x + box_w, y + total_h + pad * 2],
                            radius=sc(10),
                            fill=(bubble_rgb[0], bubble_rgb[1], bubble_rgb[2],
                                  int(alpha * 0.96)),
                            outline=(0, 0, 0, int(alpha * 0.35)))
        tail_y = y + total_h + pad * 2 - 1
        d.polygon([(cx - sc(6), tail_y), (cx + sc(6), tail_y),
                   (cx, tail_y + sc(8))],
                  fill=(bubble_rgb[0], bubble_rgb[1], bubble_rgb[2],
                        int(alpha * 0.96)))
        for i, ln in enumerate(lines):
            d.text((x + pad, y + pad + i * line_h), ln, font=font,
                   fill=(92, 78, 64, alpha))
        canvas.alpha_composite(layer)

    # ---------------- 客猫与门牌绘制 ----------------
    def _draw_guest(self, canvas, d, cx):
        g = self.guest
        try:
            rm, gm, bm = g["color"]
            tint = (min(1.6, max(0.55, rm / 128.0)),
                    min(1.6, max(0.55, gm / 128.0)),
                    min(1.6, max(0.55, bm / 128.0)))
        except Exception:
            tint = (1.0, 1.0, 1.0)
        gs = self._tinted(tint[0], tint[1], tint[2])
        bump = g.get("bump", 0.0)
        if bump > 0.02:
            gs = gs.resize((max(8, int(gs.width * (1 - 0.22 * bump))),
                            max(8, int(gs.height * (1 + 0.18 * bump)))),
                           Image.LANCZOS)
        gx = int(g["x"])
        gy = self.floor_y - gs.height - int(g.get("hop", 0))
        d.ellipse([gx + gs.width // 2 - int(gs.width * 0.2),
                   self.floor_y - max(2, sc(5)) + sc(3),
                   gx + gs.width // 2 + int(gs.width * 0.2),
                   self.floor_y + max(2, sc(5)) - sc(3)],
                  fill=(20, 16, 12, 40))
        canvas.alpha_composite(gs, (gx, gy))
        font = _load_font(sc(11))
        if font:
            label = str(g.get("name", "邻居"))[:10] + " 家的团子"
            bbox = font.getbbox(label)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            tx = gx + gs.width // 2
            ty = max(sc(2), gy - th - sc(6))
            d.rounded_rectangle([tx - tw // 2 - sc(5), ty - sc(3),
                                 tx + tw // 2 + sc(5), ty + th + sc(3)],
                                radius=sc(6), fill=(255, 255, 255, 225),
                                outline=(0, 0, 0, 40))
            d.text((tx - bbox[0] - tw // 2, ty - bbox[1]), label,
                   font=font, fill=(90, 78, 66, 255))

    def _draw_away_sign(self, canvas, d):
        bw = min(self.win_w - sc(36), sc(220))
        bh = sc(66)
        x0 = (self.win_w - bw) // 2
        y0 = self.floor_y - bh - sc(24)
        d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=sc(10),
                            fill=(226, 194, 142, 255),
                            outline=(124, 92, 56, 255))
        d.ellipse([x0 + sc(10), y0 + sc(10), x0 + sc(18), y0 + sc(18)],
                  fill=(96, 70, 40, 255))
        d.ellipse([x0 + bw - sc(18), y0 + sc(10), x0 + bw - sc(10), y0 + sc(18)],
                  fill=(96, 70, 40, 255))
        line1 = "去 %s 家串门啦…" % str(self.away.get("host", "邻居家"))
        f1 = self._fit_font(line1, sc(15), bw - sc(14))
        f2 = self._fit_font("（右键点我回家）", sc(12), bw - sc(14))
        if f1:
            d.text((x0 + bw // 2, y0 + sc(16)), line1, font=f1,
                   fill=(92, 62, 38, 255), anchor="mm")
        if f2:
            d.text((x0 + bw // 2, y0 + bh - sc(18)), "（右键点我回家）",
                   font=f2, fill=(110, 78, 50, 255), anchor="mm")

    def _draw_focus(self, canvas):
        """专注时右下角的小番茄计时牌。"""
        left = self.focus_left()
        if left <= 0 or self.focus_total <= 0:
            return
        total = max(1.0, self.focus_total)
        progress = max(0.0, min(1.0, left / total))
        if left >= 3600:
            text = "%d:%02d:%02d" % (
                left // 3600, (left % 3600) // 60, left % 60)
        else:
            text = "%d:%02d" % (left // 60, left % 60)
        font = _load_font(sc(11))
        if not font:
            return
        layer = Image.new("RGBA", (self.win_w, self.win_h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        try:
            bbox = d.textbbox((0, 0), text, font=font)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
        except Exception:
            tw, th = sc(30), sc(11)
        pad = sc(6)
        dot = max(2, sc(4))
        h = max(sc(21), th + sc(9))
        w = pad * 2 + dot * 2 + sc(4) + tw
        x1 = self.win_w - sc(4)
        x0 = max(sc(2), x1 - w)
        # 放在右下角：不挡头顶的提示气泡，也不影响底部饱食度条
        y0 = self.win_h - h - sc(4)
        y1 = y0 + h

        # 倒计时最后 1 分钟，番茄轻轻跳动
        pulse = 0.5 + 0.5 * math.sin(time.time() * 6) if left <= 60 else 0.0
        tomato = (int(225 + 16 * pulse), int(86 - 10 * pulse),
                  int(70 - 8 * pulse), 255)
        d.rounded_rectangle([x0, y0, x1, y1], radius=h // 2,
                            fill=(255, 255, 255, 232),
                            outline=(230, 150, 135, 120))
        tx = x0 + pad + dot
        ty = y0 + h // 2 - sc(1)
        d.ellipse([tx - dot, ty - dot, tx + dot, ty + dot], fill=tomato)
        leaf = sc(3)
        d.polygon([(tx - sc(2), ty - dot + 1), (tx + sc(2), ty - dot + 1),
                   (tx, ty - dot - leaf)], fill=(102, 166, 96, 255))
        # 底部细进度条：剩余时间越少越短
        bar_x0 = x0 + pad
        bar_x1 = x1 - pad
        by = y1 - sc(4)
        d.line([bar_x0, by, bar_x1, by], fill=(242, 226, 220, 255),
               width=max(1, sc(1)))
        d.line([bar_x0, by, bar_x0 + int((bar_x1 - bar_x0) * progress), by],
               fill=(231, 95, 76, 225), width=max(1, sc(1)))
        d.text((tx + dot + sc(4), ty), text, font=font,
               fill=(96, 72, 66, 255), anchor="lm")
        canvas.alpha_composite(layer)

# =============================================================
#  Qt 窗口层（只在这一段 import PyQt6，方便无界面自检）
# =============================================================
def _acquire_lock():
    """单实例锁：持有一个加排他锁的文件，进程退出（含崩溃）时系统自动释放。"""
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        f = open(os.path.join(DATA_DIR, "pet.lock"), "w")
    except Exception:
        return True                      # 连锁文件都建不了就放行，别把用户卡住
    try:
        import fcntl
        fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except ImportError:
        # 非 Unix（仅开发机自测时走到这里，macOS 永远走上面的 fcntl）
        try:
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            f.close()
            return None
    except OSError:
        f.close()
        return None                      # 已经有一只猫在跑
    try:
        f.write(str(os.getpid()))
        f.flush()
    except Exception:
        pass
    return f                             # 必须持有引用，进程活着锁才在


# ---- macOS 原生窗口：透明区域点击穿透 ----
_MAC_OBJC = None


def _mac_objc():
    """懒加载 libobjc，避免无界面自检时碰 AppKit。"""
    global _MAC_OBJC
    if _MAC_OBJC is not None:
        return _MAC_OBJC
    if sys.platform != "darwin":
        _MAC_OBJC = False
        return False
    try:
        import ctypes
        import ctypes.util
        lib = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
        lib.objc_msgSend.restype = ctypes.c_void_p
        lib.objc_msgSend.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        lib.sel_registerName.restype = ctypes.c_void_p
        lib.sel_registerName.argtypes = [ctypes.c_char_p]
        _MAC_OBJC = {
            "ctypes": ctypes,
            "lib": lib,
            "sel_window": lib.sel_registerName(b"window"),
            "sel_set": lib.sel_registerName(b"setIgnoresMouseEvents:"),
            "sel_get": lib.sel_registerName(b"ignoresMouseEvents"),
        }
    except Exception:
        _MAC_OBJC = False
    return _MAC_OBJC


def _mac_ns_window(widget) -> int:
    ctx = _mac_objc()
    if not ctx:
        return 0
    try:
        view = int(widget.winId())
        if not view:
            return 0
        ctypes, lib = ctx["ctypes"], ctx["lib"]
        lib.objc_msgSend.restype = ctypes.c_void_p
        lib.objc_msgSend.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        nswin = lib.objc_msgSend(view, ctx["sel_window"])
        return int(nswin or 0)
    except Exception:
        return 0


def _mac_set_ignores_mouse(widget, ignore: bool) -> bool:
    ctx = _mac_objc()
    nswin = _mac_ns_window(widget)
    if not ctx or not nswin:
        return False
    try:
        ctypes, lib = ctx["ctypes"], ctx["lib"]
        lib.objc_msgSend.restype = None
        lib.objc_msgSend.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_bool]
        lib.objc_msgSend(nswin, ctx["sel_set"], bool(ignore))
        return True
    except Exception:
        return False


def _mac_get_ignores_mouse(widget):
    ctx = _mac_objc()
    nswin = _mac_ns_window(widget)
    if not ctx or not nswin:
        return None
    try:
        ctypes, lib = ctx["ctypes"], ctx["lib"]
        lib.objc_msgSend.restype = ctypes.c_bool
        lib.objc_msgSend.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        return bool(lib.objc_msgSend(nswin, ctx["sel_get"]))
    except Exception:
        return None


def run_qt(quiet: bool = False, uitest: bool = False):
    from PyQt6.QtCore import Qt, QTimer, QPoint, QTime
    from PyQt6.QtGui import (QImage, QPixmap, QPainter, QAction, QCursor,
                             QGuiApplication, QIcon, QKeySequence, QTextCursor)
    from PyQt6.QtWidgets import (
        QApplication, QWidget, QMenu, QMessageBox, QInputDialog,
        QSystemTrayIcon, QDialog, QDialogButtonBox, QFormLayout,
        QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QComboBox,
        QCheckBox, QSpinBox, QTimeEdit, QGroupBox, QPushButton, QTextEdit)

    app = QApplication(sys.argv)
    app.setApplicationName("团子桌宠")

    def quit_app():
        # 聊天 / 礼物窗的 closeEvent 会忽略关闭请求（改为隐藏），
        # 此时 app.quit() 可能被取消；exit(0) 直接结束事件循环。
        app.exit(0)

    lock = _acquire_lock()
    if lock is None:
        return 0

    global S
    screen = app.primaryScreen()
    dpr = screen.devicePixelRatio() if screen else 1.0
    S = max(1.0, min(2.5, dpr))

    core = PetCore(quiet=quiet, persist=not uitest)

    def screen_at(pos):
        """找到点所在屏幕；不在任何屏幕时选最近的一块。"""
        scr = QGuiApplication.screenAt(pos)
        if scr is not None:
            return scr
        screens = QGuiApplication.screens()
        if not screens:
            return QGuiApplication.primaryScreen()
        best, best_d = None, None
        for s in screens:
            c = s.geometry().center()
            d = (c.x() - pos.x()) ** 2 + (c.y() - pos.y()) ** 2
            if best_d is None or d < best_d:
                best, best_d = s, d
        return best

    def clamp_to_screen(x, y, w, h, scr):
        if scr is None:
            scr = QGuiApplication.primaryScreen()
        if scr is None:
            return int(x), int(y)
        geo = scr.availableGeometry()
        max_x = geo.x() + max(0, geo.width() - w)
        max_y = geo.y() + max(0, geo.height() - h)
        return (max(geo.x(), min(int(x), max_x)),
                max(geo.y(), min(int(y), max_y)))

    # =============================================================
    #  AI 聊天窗口（PyQt6 原生控件）
    # =============================================================
    chat = None

    class ChatWindow(QWidget):
        def __init__(self):
            super().__init__()
            self.setWindowFlags(Qt.WindowType.Window
                                | Qt.WindowType.Tool
                                | Qt.WindowType.WindowStaysOnTopHint)
            # 应用失活时 Tool 窗口默认会集体隐藏——桌宠类应用必须常显
            self.setAttribute(
                Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, True)
            self.setWindowTitle(core.chat_title())
            self.resize(360, 400)

            layout = QVBoxLayout(self)
            layout.setContentsMargins(8, 8, 8, 8)
            layout.setSpacing(6)

            self.log = QTextEdit(self)
            self.log.setReadOnly(True)
            layout.addWidget(self.log)

            row = QHBoxLayout()
            self.input = QLineEdit(self)
            self.input.setPlaceholderText("说点什么吧……（回车发送）")
            self.send_btn = QPushButton("发送", self)
            row.addWidget(self.input)
            row.addWidget(self.send_btn)
            layout.addLayout(row)

            self.input.returnPressed.connect(self._submit)
            self.send_btn.clicked.connect(self._submit)

        def _submit(self):
            text = self.input.text()
            self.input.clear()
            self.input.setFocus()
            core.send_chat(text)

        def append(self, text):
            self.log.moveCursor(QTextCursor.MoveOperation.End)
            self.log.insertPlainText(text + "\n")

        def closeEvent(self, e):
            # 关窗改为隐藏，聊天记录不丢；随应用退出才真正销毁
            self.hide()
            e.ignore()

    def open_chat(welcome=True):
        nonlocal chat
        if chat is None:
            chat = ChatWindow()
            if welcome:
                for line in core.welcome_lines():
                    chat.append(line)
        # 位置：优先放在猫的正上方，越界就往屏幕里收
        try:
            geo = screen.availableGeometry()
            x = win.x() + win.width() // 2 - chat.width() // 2
            y = win.y() - chat.height() - 12
            x = max(geo.x() + 8,
                    min(x, geo.x() + geo.width() - chat.width() - 8))
            y = max(geo.y() + 8,
                    min(y, geo.y() + geo.height() - chat.height() - 8))
            chat.move(x, y)
        except Exception:
            pass
        chat.show()
        chat.raise_()
        chat.activateWindow()
        chat.input.setFocus()

    core.on_chat_log = lambda text: (chat.append(text)
                                     if chat is not None else None)

    def toggle_counsel():
        core.toggle_counsel()
        if chat is not None:
            chat.setWindowTitle(core.chat_title())

    def toggle_search():
        core.toggle_search()
        if chat is not None:
            chat.setWindowTitle(core.chat_title())

    def toggle_study():
        core.toggle_study()
        if chat is not None:
            chat.setWindowTitle(core.chat_title())

    def toggle_social():
        core.toggle_social()
        if chat is not None:
            chat.setWindowTitle(core.chat_title())

    def toggle_power():
        core.toggle_power()
        if chat is not None:
            chat.setWindowTitle(core.chat_title())

    def append_lines(lines):
        open_chat(welcome=False)
        if chat is not None:
            for line in lines:
                chat.append(line)

    def show_journal():
        open_chat()
        if chat is not None:
            for line in core.journal_lines(20):
                chat.append(line)

    # =============================================================
    #  画礼物 / 礼物舱（Qt 窗口）
    # =============================================================
    draw_win = None
    gallery_win = None

    class DrawWindow(QWidget):
        def __init__(self):
            super().__init__()
            self.setWindowFlags(Qt.WindowType.Window
                                | Qt.WindowType.Tool
                                | Qt.WindowType.WindowStaysOnTopHint)
            self.setAttribute(
                Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, True)
            self.setWindowTitle("给团子画个礼物")
            self.setFixedSize(pet_gift.UI_W, pet_gift.UI_H)
            self._canvas = None
            self._sel = 0
            self._sending = False
            self._drag = False
            self._pix = None

        def set_state(self, canvas, sel):
            self._canvas, self._sel = canvas, sel
            self._redraw()

        def _redraw(self):
            if self._canvas is None:
                return
            if self._sending and not core.gift_busy:
                self._sending = False       # 送出完成，复位按钮
            img = pet_gift.compose_ui(self._canvas, self._sel, self._sending)
            qimg = QImage(img.tobytes("raw", "RGBA"), img.width, img.height,
                          img.width * 4,
                          QImage.Format.Format_RGBA8888).copy()
            self._pix = QPixmap.fromImage(qimg)
            self.update()

        def paintEvent(self, event):
            if self._pix is not None:
                p = QPainter(self)
                p.drawPixmap(0, 0, self._pix)
                p.end()

        def mousePressEvent(self, e):
            if e.button() != Qt.MouseButton.LeftButton or self._canvas is None:
                return
            x, y = e.position().x(), e.position().y()
            kind, payload = pet_gift.hit_test(x, y)
            if kind == "canvas":
                self._drag = True
                self._canvas.stroke_start(x - pet_gift.UI_PAD,
                                          y - pet_gift.UI_PAD)
                self._redraw()
            else:
                self._drag = False
                self._action(kind, payload)

        def mouseMoveEvent(self, e):
            if self._drag and self._canvas is not None:
                self._canvas.stroke_move(e.position().x() - pet_gift.UI_PAD,
                                         e.position().y() - pet_gift.UI_PAD)
                self._redraw()

        def mouseReleaseEvent(self, e):
            if self._drag and self._canvas is not None:
                self._canvas.stroke_end()
            self._drag = False
            self._redraw()

        def _action(self, kind, payload):
            if kind == "color":
                self._sel = payload
                self._canvas.color = pet_gift.PALETTE[payload][1]
            elif kind == "undo":
                self._canvas.undo()
            elif kind == "clear":
                self._canvas.clear()
            elif kind == "send":
                if self._sending or core.gift_busy:
                    return
                if not self._canvas.ink_pixels():
                    core.hint("先画点什么再送我嘛～")
                    return
                # gift_busy 由 drain 在送出完成后复位，防并发送
                core.gift_busy = True
                self._sending = True
                self._redraw()
                res = pet_gift.classify(self._canvas)
                snap = self._canvas.img.copy()
                threading.Thread(target=core._gift_worker,
                                 args=(snap, res), daemon=True).start()
                return
            elif kind == "close":
                self.close()
                return
            self._redraw()

    class GalleryWindow(QWidget):
        def __init__(self):
            super().__init__()
            self.setWindowFlags(Qt.WindowType.Window
                                | Qt.WindowType.Tool
                                | Qt.WindowType.WindowStaysOnTopHint)
            self.setAttribute(
                Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, True)
            self.setWindowTitle("团子的礼物舱")
            self.setFixedSize(pet_gift.GAL_W, pet_gift.GAL_H)
            self._page = 0
            self._pix = None
            self._redraw()

        def _redraw(self):
            img, page, _pages = pet_gift.compose_gallery(
                core.gift_cabin, self._page)
            self._page = page
            qimg = QImage(img.tobytes("raw", "RGBA"), img.width, img.height,
                          img.width * 4,
                          QImage.Format.Format_RGBA8888).copy()
            self._pix = QPixmap.fromImage(qimg)
            self.update()

        def paintEvent(self, event):
            if self._pix is not None:
                p = QPainter(self)
                p.drawPixmap(0, 0, self._pix)
                p.end()

        def mousePressEvent(self, e):
            if e.button() == Qt.MouseButton.LeftButton:
                hit = pet_gift.gallery_hit(e.position().x(),
                                           e.position().y(),
                                           pet_gift.GAL_H)
                if hit == "prev":
                    self._page -= 1
                    self._redraw()
                elif hit == "next":
                    self._page += 1
                    self._redraw()
                elif hit == "close":
                    self.close()
            elif e.button() == Qt.MouseButton.RightButton:
                self.close()

        def keyPressEvent(self, e):
            if e.key() == Qt.Key.Key_Escape:
                self.close()
            else:
                super().keyPressEvent(e)

    def open_draw():
        nonlocal draw_win
        if draw_win is None or not draw_win.isVisible():
            draw_win = DrawWindow()
            draw_win.set_state(pet_gift.GiftCanvas(), 0)
            draw_win.show()
            draw_win.raise_()
            draw_win.activateWindow()

    def open_gallery():
        nonlocal gallery_win
        if gallery_win is None or not gallery_win.isVisible():
            gallery_win = GalleryWindow()
            gallery_win.show()
            gallery_win.raise_()
            gallery_win.activateWindow()
        else:
            gallery_win._redraw()

    def go_home():
        core._go_home()

    # =============================================================
    #  串门暗号输入窗（自制 QWidget，不用系统原生对话框）
    #  macOS 上给无边框 Tool 窗口挂原生 sheet 会崩溃；LSUIElement
    #  后台应用的原生对话框也可能拿不到键盘焦点。自制普通窗口
    #  彻底绕开这两条崩溃路径。
    # =============================================================
    room_dialog = None
    about_win = None

    class RoomDialog(QWidget):
        def __init__(self):
            super().__init__()
            self.setWindowFlags(Qt.WindowType.Window
                                | Qt.WindowType.WindowStaysOnTopHint)
            self.setWindowTitle("串门暗号")
            self.setFixedSize(320, 110)
            layout = QVBoxLayout(self)
            layout.setContentsMargins(10, 10, 10, 10)
            self.edit = QLineEdit(self)
            self.edit.setText(core.net_room or "")
            self.edit.setPlaceholderText("如 MIAO88")
            layout.addWidget(self.edit)
            row = QHBoxLayout()
            row.addStretch(1)
            ok_btn = QPushButton("确定", self)
            cancel_btn = QPushButton("取消", self)
            row.addWidget(ok_btn)
            row.addWidget(cancel_btn)
            layout.addLayout(row)
            self.edit.returnPressed.connect(self._submit)
            ok_btn.clicked.connect(self._submit)
            cancel_btn.clicked.connect(self.close)

        def _submit(self):
            try:
                core.join_room(self.edit.text())
            except Exception:
                try:
                    core.hint("暗号设置失败…")
                except Exception:
                    pass
            self.close()

        def showEvent(self, e):
            super().showEvent(e)
            self.raise_()
            # LSUIElement 下显示过程中请求焦点常被丢弃，
            # 延迟到事件循环空闲再激活
            QTimer.singleShot(0, lambda: (self.activateWindow(),
                                          self.edit.setFocus(),
                                          self.edit.selectAll()))

    def open_room_dialog():
        nonlocal room_dialog
        try:
            if room_dialog is None or not room_dialog.isVisible():
                room_dialog = RoomDialog()
                geo = screen.availableGeometry()
                room_dialog.move(
                    geo.x() + (geo.width() - room_dialog.width()) // 2,
                    geo.y() + (geo.height() - room_dialog.height()) // 2 - 60)
                room_dialog.show()
            else:
                room_dialog.edit.setText(core.net_room or "")
                room_dialog.raise_()
                room_dialog.activateWindow()
                room_dialog.edit.setFocus()
        except Exception:
            try:
                core.hint("暗号输入框没打开…")
            except Exception:
                pass

    def open_about():
        # 自制置顶非模态「关于」窗——QMessageBox 会被置顶桌宠压在下面
        # 且阻塞全应用输入，表现为假死
        nonlocal about_win
        if about_win is not None and about_win.isVisible():
            about_win.raise_()
            about_win.activateWindow()
            return
        try:
            start = datetime.date.fromtimestamp(
                core.first_seen).strftime("%Y-%m-%d")
        except Exception:
            start = "很久以前"
        about_win = QWidget()
        about_win.setWindowFlags(Qt.WindowType.Window
                                 | Qt.WindowType.WindowStaysOnTopHint)
        about_win.setWindowTitle("关于团子")
        layout = QVBoxLayout(about_win)
        layout.setContentsMargins(16, 14, 16, 12)
        label = QLabel(
            "%s · 桌面小猫  v%s\n\n"
            "一只从表情包里掉出来、赖在你桌面上不走的糯米团子小猫。\n\n"
            "从 %s 开始，我们已经一起度过 %d 天。\n"
            "喂食 %d 次 · 抚摸 %d 次 · 逗玩 %d 次\n"
            "签到 %d 次 · 零食 %d 次 · 专注 %d 次（%d 分钟）\n"
            "今日喝水 %d 杯 · 累计 %d 杯 · 小鱼干存粮 %d 根\n"
            "连续陪伴 %d 天（最长 %d 天）· 连续签到 %d 天\n\n"
            "当前心情：%s · 皮肤：%s · 饱食度：%d / 100\n"
            "AI 模式：%s · 串门：%s%s\n\n"
            "「和团子聊天」接的是 DeepSeek API\n"
            "「心理辅导模式」可让我当你的情绪陪伴者\n"
            "「学习模式」讲概念 / 出题 / 做计划\n"
            "「社交模式」陪你和同学/人相处、看懂人性\n"
            "「搜索模式」让我联网查资料\n\n"
            "AI 辅导不能替代专业心理咨询；\n"
            "遇到严重困扰请拨打全国心理援助热线 12356"
            % (core.name, APP_VERSION, start, core.days_together(),
               int(core.stats.get("feeds", 0)),
               int(core.stats.get("pets", 0)),
               int(core.stats.get("plays", 0)),
               int(core.stats.get("checkins", 0)),
               int(core.stats.get("snacks_fed", 0)),
               int(core.stats.get("focus_sessions", 0)),
               int(core.stats.get("focus_minutes", 0)),
               int(core.water_today),
               int(core.stats.get("water_cups", 0)),
               int(core.snacks),
               int(core.stats.get("streak", 0)),
               int(core.stats.get("best_streak", 0)),
               int(core.checkin_streak),
               core.mood, core.skin, int(core.satiety),
               {"chat": "普通聊天", "counsel": "心理辅导",
                "study": "学习模式", "social": "社交模式",
                 "power": "权限模式"}.get(
                    core.ai_mode, "普通聊天")
               + (" · 搜索" if core.search_mode else ""),
               "开" if core.allow_visit else "关",
               (" · 暗号 " + core.net_room) if core.net_room else ""),
            about_win)
        label.setWordWrap(False)
        layout.addWidget(label)
        row = QHBoxLayout()
        row.addStretch(1)
        ok_btn = QPushButton("确定", about_win)
        ok_btn.clicked.connect(about_win.close)
        row.addWidget(ok_btn)
        layout.addLayout(row)
        about_win.adjustSize()
        geo = screen.availableGeometry()
        about_win.move(
            geo.x() + (geo.width() - about_win.width()) // 2,
            geo.y() + (geo.height() - about_win.height()) // 2 - 40)
        about_win.show()
        about_win.raise_()
        about_win.activateWindow()

    def make_tray_icon():
        # 用代码画一个猫爪模板图标，macOS 菜单栏会自动适配深浅色
        size = 44
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.ellipse([14, 24, 30, 40], fill=(0, 0, 0, 255))
        for box in [(7, 15, 14, 24), (14, 9, 21, 18),
                    (23, 9, 30, 18), (30, 15, 37, 24)]:
            d.ellipse(box, fill=(0, 0, 0, 255))
        qimg = QImage(img.tobytes("raw", "RGBA"), size, size, size * 4,
                      QImage.Format.Format_RGBA8888).copy()
        pm = QPixmap.fromImage(qimg)
        pm.setDevicePixelRatio(2.0)          # 44px 图 = 22pt 菜单栏图标
        icon = QIcon(pm)
        try:
            icon.setIsMask(True)
        except Exception:
            pass
        return icon

    class PetWindow(QWidget):
        def __init__(self):
            super().__init__()
            flags = (Qt.WindowType.FramelessWindowHint
                     | Qt.WindowType.Tool
                     | Qt.WindowType.WindowStaysOnTopHint)
            self.setWindowFlags(flags)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            self.setMouseTracking(True)

            self.logical_w = int(round(core.win_w / S))
            self.logical_h = int(round(core.win_h / S))
            self.setFixedSize(self.logical_w, self.logical_h)

            self._press = None
            self._win0 = None
            self._moved = False
            self._pet_candidate = False
            self._petting = False
            self._press_token = 0
            self._pixmap = None
            self._hit_img = None
            self._tray = None
            self._tray_menu = None
            self._last_tray_update = 0.0
            self._last_tick_t = time.time()

            # v1.4：点击穿透 / 散步 / 甩飞
            self._ignoring_mouse = None
            self._menu_open = False
            self._dialog_open = False
            self._walk_acc = 0.0
            self._was_walking = False
            self._flinging = False
            self._fling_vel = (0.0, 0.0)
            self._fling_started = 0.0
            self._move_samples = []

            self._place_initial()

            self._timer = QTimer(self)
            self._timer.timeout.connect(self._on_tick)

            self._click_timer = QTimer(self)
            self._click_timer.timeout.connect(self._poll_click_through)

            self._settings_action = QAction(self)
            try:
                self._settings_action.setShortcut(
                    QKeySequence(QKeySequence.StandardKey.Preferences))
            except Exception:
                self._settings_action.setShortcut(QKeySequence("Ctrl+,"))
            self._settings_action.triggered.connect(self.open_settings)
            self.addAction(self._settings_action)

            self._sync_timer(force=True)

        # ---------- 位置 / 多屏 ----------
        def _place_initial(self):
            saved_x = core.state.get("x")
            saved_y = core.state.get("y")
            has_saved = saved_x is not None and saved_y is not None
            if has_saved:
                try:
                    center = QPoint(int(saved_x) + self.logical_w // 2,
                                    int(saved_y) + self.logical_h // 2)
                    scr = screen_at(center)
                except Exception:
                    scr = None
                    has_saved = False
            else:
                scr = screen_at(QCursor.pos())
            if scr is None:
                scr = QGuiApplication.primaryScreen()
            if scr is None:
                return
            geo = scr.availableGeometry()
            def_x = geo.x() + geo.width() - self.logical_w - 40
            def_y = geo.y() + geo.height() - self.logical_h - 6
            try:
                x = int(saved_x) if has_saved else def_x
                y = int(saved_y) if has_saved else def_y
            except Exception:
                x, y = def_x, def_y
            x, y = clamp_to_screen(x, y, self.logical_w, self.logical_h, scr)
            self.move(x, y)

        def _snap_into_screen(self):
            center = QPoint(self.x() + self.logical_w // 2,
                            self.y() + self.logical_h // 2)
            scr = screen_at(center) or QGuiApplication.primaryScreen()
            x, y = clamp_to_screen(self.x(), self.y(),
                                   self.logical_w, self.logical_h, scr)
            if (x, y) != (self.x(), self.y()):
                self.move(x, y)

        def _ensure_visible(self):
            if self.isVisible():
                self._snap_into_screen()

        def recall(self):
            scr = screen_at(QCursor.pos()) or QGuiApplication.primaryScreen()
            if scr is None:
                return
            geo = scr.availableGeometry()
            x = geo.x() + (geo.width() - self.logical_w) // 2
            y = geo.y() + geo.height() - self.logical_h - 6
            x, y = clamp_to_screen(x, y, self.logical_w, self.logical_h, scr)
            self.move(x, y)
            self.show_pet()
            core.save_state(self.x(), self.y())

        # ---------- 显示 / 隐藏 ----------
        def hide_pet(self):
            if self._tray is None or not self.isVisible():
                return
            self._press_token += 1
            self._press = None
            self._pet_candidate = False
            self._petting = False
            self._flinging = False
            self._was_walking = False
            core.end_fling()
            core.stop_walk()
            core.stop_petting()
            self._apply_ignore_mouse(False)
            self._click_timer.stop()
            core.save_state(self.x(), self.y())
            self._timer.stop()
            self.hide()
            self.update_tray()

        def show_pet(self):
            was_hidden = not self.isVisible()
            if was_hidden:
                core.apply_away_time()
                # 隐藏期间可能拔掉了显示器，重新出现时先拉回可见区域
                self._snap_into_screen()
            self._ignoring_mouse = None
            self.show()
            self.raise_()
            self.activateWindow()
            self._sync_timer(force=True)
            self._sync_click_through(force=True)
            self.update_tray()

        def toggle_visible(self):
            if self.isVisible():
                self.hide_pet()
            else:
                self.show_pet()

        def update_tray(self):
            if self._tray is None:
                return
            focus = ""
            if core.focus_active():
                left = core.focus_left()
                focus = " · 专注 %d:%02d" % (left // 60, left % 60)
            walk = " · 散步中" if core.walking else ""
            self._tray.setToolTip("%s · 饱食度 %d · %s%s%s" % (
                core.name, int(core.satiety), core.mood, walk, focus))

        # ---------- 性能 / 点击穿透 ----------
        def _sync_timer(self, force: bool = False):
            if not self.isVisible():
                return
            interval = max(15, int(round(1000.0 / max(1, core.target_fps()))))
            if (force or not self._timer.isActive()
                    or interval != self._timer.interval()):
                self._timer.start(interval)

        def _sync_click_through(self, force: bool = False):
            if not core.click_through or not self.isVisible() or not _mac_objc():
                self._click_timer.stop()
                self._apply_ignore_mouse(False)
                return
            if force or not self._click_timer.isActive():
                self._click_timer.start(45)
            QTimer.singleShot(0, self._poll_click_through)

        def _apply_ignore_mouse(self, ignore: bool):
            ignore = bool(ignore)
            if self._ignoring_mouse == ignore:
                return
            if _mac_set_ignores_mouse(self, ignore):
                self._ignoring_mouse = ignore
                if ignore:
                    core.hover = False
            else:
                self._ignoring_mouse = None

        def current_ignores_mouse(self):
            return _mac_get_ignores_mouse(self)

        def _alpha_hit(self, gp=None) -> bool:
            """检查鼠标下是否有不透明像素（猫身、气泡都算）。"""
            img = self._hit_img
            if img is None:
                return True
            if gp is None:
                gp = QCursor.pos()
            lx, ly = gp.x() - self.x(), gp.y() - self.y()
            if lx < 0 or ly < 0 or lx >= self.logical_w or ly >= self.logical_h:
                return False
            px, py = int(lx * S), int(ly * S)
            r = max(1, int(round(sc(3))))
            for oy in (-r, 0, r):
                for ox in (-r, 0, r):
                    x, y = px + ox, py + oy
                    if 0 <= x < img.width and 0 <= y < img.height:
                        try:
                            if img.getpixel((x, y))[3] >= 64:
                                return True
                        except Exception:
                            pass
            return False

        def _poll_click_through(self):
            if not core.click_through or not self.isVisible():
                self._click_timer.stop()
                self._apply_ignore_mouse(False)
                return
            if (self._press is not None or self._petting or self._flinging
                    or self._menu_open or self._dialog_open):
                self._apply_ignore_mouse(False)
                return
            if self._hit_img is None:
                # 第一帧还没渲染出来，先别急着判断命中
                return
            if self._alpha_hit():
                self._apply_ignore_mouse(False)
                core.hover = True
            else:
                self._apply_ignore_mouse(True)
                core.hover = False

        # ---------- 散步 / 甩飞 ----------
        def _move_walk(self):
            if not core.walk_dx:
                return
            self._walk_acc += core.walk_dx
            step = int(self._walk_acc)
            if step == 0:
                return
            self._walk_acc -= step
            old_x, old_y = self.x(), self.y()
            target_x = old_x + step
            center = QPoint(target_x + self.logical_w // 2,
                            old_y + self.logical_h // 2)
            scr = screen_at(center) or QGuiApplication.primaryScreen()
            x, y = clamp_to_screen(target_x, old_y,
                                   self.logical_w, self.logical_h, scr)
            if x != target_x or x == old_x:
                core.turn_walk()
                self._walk_acc = 0.0
            if (x, y) != (old_x, old_y):
                self.move(x, y)

        def _start_fling(self, vx: float, vy: float):
            speed = math.hypot(vx, vy)
            if speed > 2600.0:
                vx *= 2600.0 / speed
                vy *= 2600.0 / speed
            core.start_fling()
            self._flinging = True
            self._fling_vel = (vx, vy)
            self._fling_started = time.time()
            self._apply_ignore_mouse(False)
            self.update_tray()

        def _update_fling(self, dt: float, now: float):
            dt = min(0.05, max(0.001, dt))
            vx, vy = self._fling_vel
            vy += CFG["fling_gravity"] * dt
            x = self.x() + vx * dt
            y = self.y() + vy * dt
            center = QPoint(int(x) + self.logical_w // 2,
                            int(y) + self.logical_h // 2)
            scr = screen_at(center) or QGuiApplication.primaryScreen()
            settled = False
            if scr is not None:
                geo = scr.availableGeometry()
                left = geo.x()
                right = geo.x() + max(0, geo.width() - self.logical_w)
                top = geo.y()
                floor = geo.y() + geo.height() - self.logical_h - 6
                if x < left:
                    x = left
                    vx = -vx * 0.55
                elif x > right:
                    x = right
                    vx = -vx * 0.55
                if y < top:
                    y = top
                    vy = -vy * 0.45
                elif y > floor:
                    y = floor
                    if vy > 200:
                        core.squash = max(
                            core.squash, min(0.85, vy / 1800.0))
                    vy = -vy * 0.36
                    vx *= 0.86
                settled = (y >= floor - 1 and abs(vy) < 170 and abs(vx) < 75)
            self.move(int(round(x)), int(round(y)))
            self._fling_vel = (vx, vy)
            if settled or now - self._fling_started > 7.0:
                self._flinging = False
                core.end_fling()
                self._snap_into_screen()
                core.save_state(self.x(), self.y())

        # ---------- 设置窗口 ----------
        def _build_settings_dialog(self):
            dlg = QDialog(self if self.isVisible() else None)
            dlg.setWindowTitle("团子设置")
            dlg.setWindowModality(Qt.WindowModality.ApplicationModal)
            try:
                dlg.setWindowFlag(
                    Qt.WindowType.WindowStaysOnTopHint, core.topmost)
            except Exception:
                pass
            dlg.setMinimumWidth(480)
            outer = QVBoxLayout(dlg)
            outer.setContentsMargins(18, 16, 18, 14)
            outer.setSpacing(10)

            title = QLabel("团子的小设置")
            font = title.font()
            font.setPointSize(font.pointSize() + 3)
            font.setBold(True)
            title.setFont(font)
            outer.addWidget(title)
            sub = QLabel("这些偏好会写进存档，下次打开还在。")
            sub.setStyleSheet("color: palette(mid);")
            outer.addWidget(sub)

            basics = QFormLayout()
            basics.setSpacing(8)
            basics.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
            basics.setFieldGrowthPolicy(
                QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
            name_edit = QLineEdit(core.name)
            name_edit.setMaxLength(12)
            basics.addRow("名字", name_edit)
            skin_box = QComboBox()
            for key in SKINS:
                skin_box.addItem(key)
            skin_box.setCurrentText(core.skin)
            basics.addRow("皮肤", skin_box)
            outer.addLayout(basics)

            night_group = QGroupBox("作息")
            night_form = QFormLayout(night_group)
            night_check = QCheckBox("夜间自动打盹")
            night_check.setChecked(core.night_mode)
            night_form.addRow(night_check)
            night_row = QHBoxLayout()
            night_start_edit = QTimeEdit()
            night_start_edit.setDisplayFormat("HH:mm")
            night_start_edit.setTime(QTime.fromString(core.night_start, "HH:mm"))
            night_end_edit = QTimeEdit()
            night_end_edit.setDisplayFormat("HH:mm")
            night_end_edit.setTime(QTime.fromString(core.night_end, "HH:mm"))
            night_row.addWidget(night_start_edit)
            night_row.addWidget(QLabel("到"))
            night_row.addWidget(night_end_edit)
            night_row.addStretch(1)
            night_form.addRow("打盹时间", night_row)
            outer.addWidget(night_group)

            water_group = QGroupBox("喝水提醒")
            water_form = QFormLayout(water_group)
            water_check = QCheckBox("定时提醒喝水")
            water_check.setChecked(core.water_reminder)
            water_form.addRow(water_check)
            interval_spin = QSpinBox()
            interval_spin.setRange(5, 240)
            interval_spin.setSuffix(" 分钟")
            interval_spin.setValue(int(core.water_interval_min))
            water_form.addRow("提醒间隔", interval_spin)
            water_row = QHBoxLayout()
            water_start_edit = QTimeEdit()
            water_start_edit.setDisplayFormat("HH:mm")
            water_start_edit.setTime(QTime.fromString(core.water_start, "HH:mm"))
            water_end_edit = QTimeEdit()
            water_end_edit.setDisplayFormat("HH:mm")
            water_end_edit.setTime(QTime.fromString(core.water_end, "HH:mm"))
            water_row.addWidget(water_start_edit)
            water_row.addWidget(QLabel("到"))
            water_row.addWidget(water_end_edit)
            water_row.addStretch(1)
            water_form.addRow("提醒时段", water_row)
            outer.addWidget(water_group)

            misc_group = QGroupBox("互动与省电")
            misc_form = QFormLayout(misc_group)
            click_check = QCheckBox("透明区域点击穿透")
            click_check.setToolTip("只有猫身、气泡等不透明像素会拦住鼠标")
            click_check.setChecked(core.click_through)
            misc_form.addRow(click_check)
            walk_check = QCheckBox("偶尔自己散步")
            walk_check.setChecked(core.auto_walk)
            misc_form.addRow(walk_check)
            eco_check = QCheckBox("省电模式（发呆 / 睡觉时降低帧率）")
            eco_check.setChecked(core.eco_mode)
            misc_form.addRow(eco_check)
            outer.addWidget(misc_group)

            ai_group = QGroupBox("AI 聊天")
            ai_form = QFormLayout(ai_group)
            key_edit = QLineEdit()
            key_edit.setEchoMode(QLineEdit.EchoMode.Password)
            key_edit.setPlaceholderText(
                "已保存，留空表示不改" if core.ai_key
                else "sk-...（在 platform.deepseek.com 申请）")
            ai_form.addRow("DeepSeek Key", key_edit)
            clear_key = QCheckBox("清除已保存的 AI Key")
            clear_key.setEnabled(bool(core.ai_key))
            ai_form.addRow(clear_key)
            mode_box = QComboBox()
            mode_box.addItem("普通聊天", "chat")
            mode_box.addItem("心理辅导", "counsel")
            mode_box.addItem("学习模式", "study")
            mode_box.addItem("社交模式", "social")
            mode_box.addItem("权限模式", "power")
            mode_box.setCurrentIndex(
                {"chat": 0, "counsel": 1, "study": 2, "social": 3}.get(
                    core.ai_mode, 0))
            ai_form.addRow("聊天模式", mode_box)
            outer.addWidget(ai_group)

            visit_group = QGroupBox("串门")
            visit_form = QFormLayout(visit_group)
            allow_check = QCheckBox("允许邻居来串门")
            allow_check.setChecked(core.allow_visit)
            visit_form.addRow(allow_check)
            room_edit = QLineEdit(core.net_room or "")
            room_edit.setPlaceholderText("如 MIAO88（留空 = 退出暗号房间）")
            room_edit.setMaxLength(12)
            visit_form.addRow("跨城市暗号", room_edit)
            visit_tip = QLabel(
                "同一局域网会自动发现彼此；跨城市串门需要双方填同一个暗号，"
                "并安装 paho-mqtt（打包版已内置）。")
            visit_tip.setWordWrap(True)
            visit_tip.setMinimumHeight(34)
            visit_tip.setStyleSheet("color: palette(mid);")
            visit_form.addRow(visit_tip)
            outer.addWidget(visit_group)

            tip = QLabel(
                "点击穿透开启后，团子周围的透明区域会把鼠标让给下面的窗口；"
                "拖动或点击猫身不受影响。")
            tip.setWordWrap(True)
            tip.setStyleSheet("color: palette(mid);")
            outer.addWidget(tip)

            def sync_night(_=None):
                on = night_check.isChecked()
                night_start_edit.setEnabled(on)
                night_end_edit.setEnabled(on)

            def sync_water(_=None):
                on = water_check.isChecked()
                interval_spin.setEnabled(on)
                water_start_edit.setEnabled(on)
                water_end_edit.setEnabled(on)

            night_check.toggled.connect(sync_night)
            water_check.toggled.connect(sync_water)
            sync_night()
            sync_water()

            buttons = QDialogButtonBox()
            save_btn = buttons.addButton(
                "保存", QDialogButtonBox.ButtonRole.AcceptRole)
            cancel_btn = buttons.addButton(
                "取消", QDialogButtonBox.ButtonRole.RejectRole)
            cancel_btn.clicked.connect(dlg.reject)

            def save():
                self._apply_settings_values({
                    "name": name_edit.text(),
                    "skin": skin_box.currentText(),
                    "night_mode": night_check.isChecked(),
                    "night_start": night_start_edit.time().toString("HH:mm"),
                    "night_end": night_end_edit.time().toString("HH:mm"),
                    "water_reminder": water_check.isChecked(),
                    "water_interval_min": int(interval_spin.value()),
                    "water_start": water_start_edit.time().toString("HH:mm"),
                    "water_end": water_end_edit.time().toString("HH:mm"),
                    "click_through": click_check.isChecked(),
                    "auto_walk": walk_check.isChecked(),
                    "eco_mode": eco_check.isChecked(),
                    "ai_mode": mode_box.currentData(),
                    "allow_visit": allow_check.isChecked(),
                })
                # AI Key 单独保存（留空表示沿用旧 Key）
                if clear_key.isChecked():
                    core.forget_key()
                else:
                    key = key_edit.text().strip()
                    if key:
                        core._set_api_key(key)
                # 暗号房间：变了才重连，留空则退出
                room = "".join(
                    ch for ch in room_edit.text().strip().upper()
                    if ch.isalnum() or ch in "-_")[:12]
                if room != core.net_room:
                    if room:
                        core.join_room(room)
                    else:
                        core.leave_room()
                dlg.accept()

            save_btn.clicked.connect(save)
            outer.addWidget(buttons)
            return dlg

        def _apply_settings_values(self, values):
            core.apply_settings(values)
            if chat is not None:
                chat.setWindowTitle(core.chat_title())
            self._sync_click_through(force=True)
            self._sync_timer(force=True)
            self.update_tray()

        def open_settings(self):
            self._dialog_open = True
            self._apply_ignore_mouse(False)
            try:
                dlg = self._build_settings_dialog()
                dlg.adjustSize()
                scr = screen_at(QCursor.pos()) or QGuiApplication.primaryScreen()
                if scr is not None:
                    geo = scr.availableGeometry()
                    dlg.move(geo.center().x() - dlg.width() // 2,
                             geo.center().y() - dlg.height() // 2)
                dlg.exec()
            finally:
                self._dialog_open = False
                self._sync_click_through(force=True)
                self._sync_timer(force=True)

        # ---------- 帧 ----------
        def _on_tick(self):
            now = time.time()
            dt = min(0.08, max(0.001, now - self._last_tick_t))
            self._last_tick_t = now
            was_walking = self._was_walking
            core.tick()
            self._was_walking = core.walking
            if self._flinging:
                self._update_fling(dt, now)
            elif core.walking:
                self._move_walk()
            if was_walking and not core.walking:
                # 散步可能是被菜单 / 鼠标打断的，这里统一补存一次位置
                core.save_state(self.x(), self.y())
            img = core.render()                       # PIL RGBA（物理像素）
            self._hit_img = img
            qimg = QImage(img.tobytes("raw", "RGBA"),
                          img.width, img.height, img.width * 4,
                          QImage.Format.Format_RGBA8888).copy()
            pm = QPixmap.fromImage(qimg)
            pm.setDevicePixelRatio(S)
            self._pixmap = pm
            self.update()
            if now - self._last_tray_update >= 1.0:
                self._last_tray_update = now
                self.update_tray()
            self._sync_timer()

        def paintEvent(self, event):
            if self._pixmap is not None:
                p = QPainter(self)
                p.drawPixmap(0, 0, self._pixmap)
                p.end()

        # ---------- 鼠标 ----------
        def mousePressEvent(self, e):
            if e.button() == Qt.MouseButton.LeftButton:
                self._apply_ignore_mouse(False)
                if self._flinging:
                    # 飞在半空时点一下可以把它接住，再决定拖动还是放下
                    self._flinging = False
                    core.end_fling()
                    core.squash = max(core.squash, 0.35)
                core.stop_walk()
                self._walk_acc = 0.0
                self._press = e.globalPosition().toPoint()
                self._win0 = self.pos()
                self._moved = False
                self._pet_candidate = True
                self._petting = False
                self._press_token += 1
                now = time.time()
                self._move_samples = [(now, self._press)]
                token = self._press_token
                QTimer.singleShot(450, lambda: self._try_start_petting(token))

        def _try_start_petting(self, token):
            if token != self._press_token:
                return
            if not self._pet_candidate or self._press is None or self._moved:
                return
            self._pet_candidate = False
            self._petting = True
            core.start_petting()
            self.update_tray()

        def mouseMoveEvent(self, e):
            gp = e.globalPosition().toPoint()
            if self._press is None:
                if core.click_through and not self._alpha_hit(gp):
                    self._apply_ignore_mouse(True)
                    core.hover = False
                return
            dx, dy = gp.x() - self._press.x(), gp.y() - self._press.y()
            if not self._moved and abs(dx) + abs(dy) > 4:
                self._moved = True
                if not self._petting:
                    self._pet_candidate = False
            now = time.time()
            self._move_samples.append((now, gp))
            self._move_samples = [
                item for item in self._move_samples if now - item[0] <= 0.25]
            if self._moved and not self._petting:
                self.move(self._win0.x() + dx, self._win0.y() + dy)

        def mouseReleaseEvent(self, e):
            if e.button() != Qt.MouseButton.LeftButton or self._press is None:
                return
            # 出门在外时，点门牌就是回家
            if core.away and core.away.get("phase") == "away":
                self._press = None
                self._moved = False
                self._pet_candidate = False
                self._petting = False
                self._move_samples = []
                core._go_home()
                return
            now = time.time()
            gp = e.globalPosition().toPoint()
            samples = list(self._move_samples)
            was_petting = self._petting
            moved = self._moved
            self._press = None
            self._moved = False
            self._pet_candidate = False
            self._petting = False
            self._move_samples = []
            core.last_interact = now

            fling = None
            if moved and not was_petting and len(samples) >= 2:
                t0, p0 = samples[0]
                t1, p1 = samples[-1]
                span = max(0.03, t1 - t0)
                vx = (p1.x() - p0.x()) / span
                vy = (p1.y() - p0.y()) / span
                if math.hypot(vx, vy) >= CFG["fling_threshold"]:
                    fling = (vx, vy)

            if was_petting:
                core.stop_petting()
                core.save_state(self.x(), self.y())
            elif fling is not None:
                self._start_fling(*fling)
            elif moved:
                self._snap_into_screen()
                core.save_state(self.x(), self.y())
            else:
                core.tap()
            self.update_tray()

        def enterEvent(self, e):
            if not self._ignoring_mouse:
                core.hover = True

        def leaveEvent(self, e):
            core.hover = False

        # ---------- 动作 ----------
        def do_feed(self):
            if not self.isVisible():
                self.show_pet()
            core.feed()
            self.update_tray()

        def do_play(self):
            if not self.isVisible():
                self.show_pet()
            core.play()
            self.update_tray()

        def do_pet(self):
            if not self.isVisible():
                self.show_pet()
            core.pet()
            self.update_tray()

        def do_walk(self):
            if not self.isVisible():
                self.show_pet()
            core.start_walk(manual=True)
            self.update_tray()

        def toggle_auto_walk(self):
            core.set_auto_walk(not core.auto_walk)
            self.update_tray()

        def toggle_click_through(self):
            core.set_click_through(not core.click_through)
            self._sync_click_through(force=True)
            self.update_tray()

        def toggle_eco(self):
            core.set_eco_mode(not core.eco_mode)
            self._sync_timer(force=True)
            self.update_tray()

        def do_checkin(self):
            if not self.isVisible():
                self.show_pet()
            core.checkin()
            self.update_tray()

        def do_feed_snack(self):
            if not self.isVisible():
                self.show_pet()
            core.feed_snack()
            self.update_tray()

        def do_rename(self):
            if not self.isVisible():
                self.show_pet()
            self._dialog_open = True
            self._apply_ignore_mouse(False)
            ok = False
            try:
                text, ok = QInputDialog.getText(
                    self, "给团子改名", "新名字（最多 12 个字）：",
                    text=core.name)
            finally:
                self._dialog_open = False
                self._sync_click_through(force=True)
            if not ok:
                return
            if not core.rename(text):
                core.hint("现在就叫「%s」～" % core.name)
            self.update_tray()

        def apply_skin(self, skin):
            if not self.isVisible():
                self.show_pet()
            core.set_skin(skin)
            self.update_tray()

        def do_start_focus(self, minutes):
            if not self.isVisible():
                self.show_pet()
            core.start_focus(minutes)
            self.update_tray()

        def do_stop_focus(self):
            core.stop_focus()
            self.update_tray()

        def toggle_water(self):
            core.set_water_reminder(not core.water_reminder)
            self.update_tray()

        def do_drink_water(self):
            if not self.isVisible():
                self.show_pet()
            core.drink_water()
            self.update_tray()

        def do_reset(self):
            core.reset_satiety()
            self.update_tray()

        def toggle_sound(self):
            core.muted = not core.muted
            core.save_state()
            if not core.muted:
                QApplication.beep()
            self.update_tray()

        def toggle_top(self):
            core.topmost = not core.topmost
            was_visible = self.isVisible()
            flags = self.windowFlags()
            if core.topmost:
                flags |= Qt.WindowType.WindowStaysOnTopHint
            else:
                flags &= ~Qt.WindowType.WindowStaysOnTopHint
            self.setWindowFlags(flags)
            self._ignoring_mouse = None
            if was_visible:
                self.show()
                self._sync_click_through(force=True)
                self._sync_timer(force=True)
            core.save_state()
            self.update_tray()

        def toggle_night(self):
            core.set_night_mode(not core.night_mode)
            self._sync_timer(force=True)
            self.update_tray()

        def show_about(self):
            open_about()

        # ---------- 菜单 ----------
        def _fill_menu(self, m, tray=False):
            hungry = core.satiety < CFG["hungry_threshold"]
            focus_active = core.focus_active()
            focus_left = core.focus_left() if focus_active else 0

            # 出门在外时的精简菜单
            if core.away and not tray:
                act_home = QAction("回家", m)
                act_home.triggered.connect(go_home)
                m.addAction(act_home)
                m.addSeparator()
                act_sound = QAction("提示音", m)
                act_sound.setCheckable(True)
                act_sound.setChecked(not core.muted)
                act_sound.triggered.connect(self.toggle_sound)
                m.addAction(act_sound)
                act_quit = QAction("退出", m)
                act_quit.triggered.connect(quit_app)
                m.addAction(act_quit)
                return

            if tray:
                head = "%s · 饱食度 %d · %s" % (
                    core.name, int(core.satiety), core.mood)
                if focus_active:
                    head += " · 专注 %d:%02d" % (
                        focus_left // 60, focus_left % 60)
                header = QAction(head, m)
                header.setEnabled(False)
                m.addAction(header)
                meta = QAction("小鱼干 ×%d · 连续签到 %d 天" % (
                    int(core.snacks), int(core.checkin_streak)), m)
                meta.setEnabled(False)
                m.addAction(meta)
                m.addSeparator()

            if core.away:
                act_home = QAction("回家", m)
                act_home.triggered.connect(go_home)
                m.addAction(act_home)
                m.addSeparator()

            act_feed = QAction("喂食（+%d 饱食度）" % CFG["feed_value"], m)
            act_feed.triggered.connect(self.do_feed)
            m.addAction(act_feed)

            if core.snacks > 0:
                snack_text = "喂零食（小鱼干 ×%d）" % int(core.snacks)
            else:
                snack_text = "喂零食（小鱼干不够）"
            act_snack = QAction(snack_text, m)
            act_snack.setEnabled(core.snacks > 0)
            act_snack.triggered.connect(self.do_feed_snack)
            m.addAction(act_snack)

            if core.can_checkin():
                checkin_text = "每日签到（小鱼干 +%d）" % CFG["checkin_snacks"]
            else:
                checkin_text = "今日已签到 · 连续 %d 天" % max(
                    1, int(core.checkin_streak))
            act_checkin = QAction(checkin_text, m)
            act_checkin.setEnabled(core.can_checkin())
            act_checkin.triggered.connect(self.do_checkin)
            m.addAction(act_checkin)

            act_play = QAction("逗一逗", m)
            act_play.triggered.connect(self.do_play)
            m.addAction(act_play)

            act_pet = QAction("摸摸团子", m)
            act_pet.triggered.connect(self.do_pet)
            m.addAction(act_pet)

            # —— AI 聊天 / 心理辅导 / 心情日记 ——
            act_chat = QAction("和团子聊天（AI）", m)
            act_chat.triggered.connect(lambda: open_chat())
            m.addAction(act_chat)

            act_counsel = QAction("心理辅导模式", m)
            act_counsel.setCheckable(True)
            act_counsel.setChecked(core.ai_mode == "counsel")
            act_counsel.triggered.connect(toggle_counsel)
            m.addAction(act_counsel)

            # —— v1.7.x：学习 / 社交 / 搜索模式（本地分支移植）——
            act_study = QAction("学习模式", m)
            act_study.setCheckable(True)
            act_study.setChecked(core.ai_mode == "study")
            act_study.triggered.connect(toggle_study)
            m.addAction(act_study)

            act_social = QAction("社交模式", m)
            act_social.setCheckable(True)
            act_social.setChecked(core.ai_mode == "social")
            act_social.triggered.connect(toggle_social)
            m.addAction(act_social)

            act_power = QAction("权限模式", m)
            act_power.setCheckable(True)
            act_power.setChecked(core.ai_mode == "power")
            act_power.triggered.connect(toggle_power)
            m.addAction(act_power)

            act_search = QAction("搜索模式", m)
            act_search.setCheckable(True)
            act_search.setChecked(core.search_mode)
            act_search.triggered.connect(toggle_search)
            m.addAction(act_search)

            act_journal = QAction("看心情日记", m)
            act_journal.triggered.connect(show_journal)
            m.addAction(act_journal)

            act_mood_report = QAction("本周心情报告", m)
            act_mood_report.triggered.connect(
                lambda: append_lines(core.mood_report_lines()))
            m.addAction(act_mood_report)

            act_study_note = QAction("我的学习笔记", m)
            act_study_note.triggered.connect(
                lambda: append_lines(core.study_note_lines(12)))
            m.addAction(act_study_note)

            if core.study_notes:
                act_study_clear = QAction("清空学习笔记", m)
                act_study_clear.triggered.connect(core.clear_study_notes)
                m.addAction(act_study_clear)

            act_social_note = QAction("我的社交笔记", m)
            act_social_note.triggered.connect(
                lambda: append_lines(core.social_note_lines(12)))
            m.addAction(act_social_note)

            if core.social_notes:
                act_social_clear = QAction("清空社交笔记", m)
                act_social_clear.triggered.connect(core.clear_social_notes)
                m.addAction(act_social_clear)

            act_social_tip = QAction("社交小练习", m)
            act_social_tip.triggered.connect(core.social_tip)
            m.addAction(act_social_tip)

            if core.ai_key:
                act_fkey = QAction("忘记 AI Key", m)
                act_fkey.triggered.connect(core.forget_key)
                m.addAction(act_fkey)
            m.addSeparator()

            act_walk = QAction("去散散步", m)
            act_walk.triggered.connect(self.do_walk)
            m.addAction(act_walk)

            act_auto_walk = QAction("自动散步", m)
            act_auto_walk.setCheckable(True)
            act_auto_walk.setChecked(core.auto_walk)
            act_auto_walk.triggered.connect(self.toggle_auto_walk)
            m.addAction(act_auto_walk)

            # —— 礼物 / 串门 ——
            act_draw = QAction("给团子画礼物", m)
            act_draw.triggered.connect(open_draw)
            m.addAction(act_draw)

            act_gallery = QAction("团子的礼物舱", m)
            act_gallery.triggered.connect(open_gallery)
            m.addAction(act_gallery)

            sub = m.addMenu("串门")
            for p in core.net_peers[:12]:
                label = "%s（%s）" % (p.get("host", ""),
                                     "暗号好友" if p.get("mqtt")
                                     else p.get("ip", ""))
                act_p = QAction(label, sub)
                act_p.triggered.connect(
                    lambda checked=False, pp=p: core._visit_peer(pp))
                sub.addAction(act_p)
            if not core.net_peers:
                act_none = QAction("（还没发现邻居…）", sub)
                act_none.setEnabled(False)
                sub.addAction(act_none)
            sub.addSeparator()

            room_label = ("串门暗号：%s" % core.net_room) if core.net_room \
                else "设置串门暗号…（跨城市串门）"
            act_room = QAction(room_label, sub)
            act_room.triggered.connect(open_room_dialog)
            sub.addAction(act_room)
            if core.net_room:
                act_room_off = QAction("退出暗号房间", sub)
                act_room_off.triggered.connect(core.leave_room)
                sub.addAction(act_room_off)
            sub.addSeparator()
            act_refresh = QAction("刷新邻居列表", sub)
            act_refresh.triggered.connect(lambda: core.hint("正在找邻居…"))
            sub.addAction(act_refresh)
            act_allow = QAction("允许串门", sub)
            act_allow.setCheckable(True)
            act_allow.setChecked(core.allow_visit)
            act_allow.triggered.connect(
                lambda: core.set_allow_visit(not core.allow_visit))
            sub.addAction(act_allow)

            if core.guest:
                act_send = QAction("送客", m)
                act_send.triggered.connect(core.nm.send_guest_away)
                m.addAction(act_send)
            m.addSeparator()

            if not tray:
                info = QAction("饱食度：%d / 100%s" % (
                    int(core.satiety), "（饿坏了）" if hungry else ""), m)
                info.setEnabled(False)
                m.addAction(info)
                mood_info = QAction("心情：%s" % core.mood, m)
                mood_info.setEnabled(False)
                m.addAction(mood_info)
                snack_info = QAction("小鱼干：×%d · 连续签到 %d 天" % (
                    int(core.snacks), int(core.checkin_streak)), m)
                snack_info.setEnabled(False)
                m.addAction(snack_info)
                m.addSeparator()

            focus_menu = m.addMenu("专注番茄钟")
            if focus_active:
                focus_info = QAction("专注中 · 剩 %d:%02d" % (
                    focus_left // 60, focus_left % 60), focus_menu)
                focus_info.setEnabled(False)
                focus_menu.addAction(focus_info)
                act_stop = QAction("结束专注", focus_menu)
                act_stop.triggered.connect(self.do_stop_focus)
                focus_menu.addAction(act_stop)
                focus_menu.addSeparator()
            for minutes in CFG["focus_presets"]:
                text = ("重新专注 %d 分钟" if focus_active
                        else "专注 %d 分钟") % int(minutes)
                act_focus = QAction(text, focus_menu)
                act_focus.triggered.connect(
                    lambda checked=False, mins=minutes: self.do_start_focus(mins))
                focus_menu.addAction(act_focus)

            skin_menu = m.addMenu("换皮肤")
            for skin_name in SKINS:
                act_skin = QAction(skin_name, skin_menu)
                act_skin.setCheckable(True)
                act_skin.setChecked(core.skin == skin_name)
                act_skin.triggered.connect(
                    lambda checked=False, name=skin_name: self.apply_skin(name))
                skin_menu.addAction(act_skin)

            act_rename = QAction("给团子改名…", m)
            act_rename.triggered.connect(self.do_rename)
            m.addAction(act_rename)

            act_settings = QAction("设置…", m)
            act_settings.triggered.connect(self.open_settings)
            m.addAction(act_settings)
            m.addSeparator()

            if tray:
                act_vis = QAction("隐藏团子" if self.isVisible() else "显示团子", m)
                act_vis.triggered.connect(self.toggle_visible)
                m.addAction(act_vis)

                act_recall = QAction("召回团子", m)
                act_recall.triggered.connect(self.recall)
                m.addAction(act_recall)
            else:
                act_reset = QAction("重置饱食度", m)
                act_reset.triggered.connect(self.do_reset)
                m.addAction(act_reset)
                if self._tray is not None:
                    act_hide = QAction("隐藏团子", m)
                    act_hide.triggered.connect(self.hide_pet)
                    m.addAction(act_hide)
            m.addSeparator()

            act_sound = QAction("提示音", m)
            act_sound.setCheckable(True)
            act_sound.setChecked(not core.muted)
            act_sound.triggered.connect(self.toggle_sound)
            m.addAction(act_sound)

            act_top = QAction("总在最前", m)
            act_top.setCheckable(True)
            act_top.setChecked(core.topmost)
            act_top.triggered.connect(self.toggle_top)
            m.addAction(act_top)

            act_night = QAction("夜间打盹", m)
            act_night.setCheckable(True)
            act_night.setChecked(core.night_mode)
            act_night.triggered.connect(self.toggle_night)
            m.addAction(act_night)

            act_click = QAction("透明区域点击穿透", m)
            act_click.setCheckable(True)
            act_click.setChecked(core.click_through)
            act_click.triggered.connect(self.toggle_click_through)
            m.addAction(act_click)

            act_eco = QAction("省电模式", m)
            act_eco.setCheckable(True)
            act_eco.setChecked(core.eco_mode)
            act_eco.triggered.connect(self.toggle_eco)
            m.addAction(act_eco)

            act_water = QAction("喝水提醒", m)
            act_water.setCheckable(True)
            act_water.setChecked(core.water_reminder)
            act_water.triggered.connect(self.toggle_water)
            m.addAction(act_water)

            act_drink = QAction("我喝水啦（今日 %d 杯）" % int(core.water_today), m)
            act_drink.triggered.connect(self.do_drink_water)
            m.addAction(act_drink)
            m.addSeparator()

            act_about = QAction("关于团子", m)
            act_about.triggered.connect(self.show_about)
            m.addAction(act_about)

            act_quit = QAction("退出", m)
            act_quit.triggered.connect(quit_app)
            m.addAction(act_quit)

        def _build_menu(self):
            m = QMenu(self)
            self._fill_menu(m, tray=False)
            return m

        def _refresh_tray_menu(self):
            if self._tray_menu is None:
                return
            self._tray_menu.clear()
            self._fill_menu(self._tray_menu, tray=True)

        def contextMenuEvent(self, e):
            self._menu_open = True
            self._apply_ignore_mouse(False)
            m = self._build_menu()
            if uitest:
                # 自检时只验证菜单能建出来，不阻塞在原生菜单事件循环里
                print("  context menu built:", len(m.actions()), "items")
                m.deleteLater()
                self._menu_open = False
                self._sync_click_through(force=True)
                return
            try:
                m.exec(QCursor.pos())
            finally:
                m.deleteLater()
                self._menu_open = False
                self._sync_click_through(force=True)

        def closeEvent(self, e):
            core.save_state(self.x(), self.y())
            if self._tray is not None:
                self.hide_pet()
                e.ignore()
            else:
                super().closeEvent(e)

    # ---------- 提示音 ----------
    def beep(kind: str):
        # macOS 系统提示音；feed 用两声轻快的 beep 区分
        QApplication.beep()
        if kind == "feed":
            QTimer.singleShot(140, QApplication.beep)

    core.on_beep = beep
    core.on_quit = quit_app

    # 退出前停止网络层（发 gone 道别 + 关端口），别让好友干等 TTL
    def _stop_net():
        try:
            core.nm.stop()
        except Exception:
            pass

    app.aboutToQuit.connect(_stop_net)

    win = PetWindow()

    def on_quit():
        # 隐藏期间计时器停着，退出前把这笔“离开时间”补上
        try:
            if win._tray is not None and not win.isVisible():
                core.apply_away_time()
        except Exception:
            pass
        core.save_state(win.x(), win.y())

    app.aboutToQuit.connect(on_quit)

    # ---------- 菜单栏猫爪 ----------
    tray_available = False
    try:
        tray_available = QSystemTrayIcon.isSystemTrayAvailable()
    except Exception:
        tray_available = False

    if tray_available:
        try:
            tray = QSystemTrayIcon(make_tray_icon(), app)
            tray.setToolTip("%s · 饱食度 %d · %s" % (
                core.name, int(core.satiety), core.mood))
            tray_menu = QMenu()
            win._tray = tray
            win._tray_menu = tray_menu
            tray_menu.aboutToShow.connect(win._refresh_tray_menu)
            tray_menu.aboutToShow.connect(
                lambda: setattr(win, "_menu_open", True))
            tray_menu.aboutToHide.connect(
                lambda: (setattr(win, "_menu_open", False),
                         win._sync_click_through(force=True)))
            tray.setContextMenu(tray_menu)
            tray.show()
            app.setQuitOnLastWindowClosed(False)
        except Exception:
            tray_available = False
            win._tray = None
            win._tray_menu = None
            app.setQuitOnLastWindowClosed(True)
    else:
        app.setQuitOnLastWindowClosed(True)

    try:
        app.screenRemoved.connect(
            lambda s: QTimer.singleShot(200, win._ensure_visible))
    except Exception:
        pass

    win.show()
    win._sync_timer(force=True)
    win._sync_click_through(force=True)

    if uitest:
        out = _test_output_dir()
        os.makedirs(out, exist_ok=True)

        def shot(name):
            # 自检截图前强制跑一帧并重绘，避免 grab 拿到上一帧的旧 pixmap
            win._on_tick()
            win.repaint()
            app.processEvents()
            win.grab().save(os.path.join(out, name))

        def set_hover(v):
            core.hover = v
            core.hint_until = 0.0

        def set_hungry(v):
            core.satiety = v

        def set_sleep(v):
            core.force_asleep = bool(v)
            if v:
                core.asleep = True
                core.mood = "困困"
            else:
                core.night_mode = False
                core.asleep = False
                core.mood = "平静"
            core.hint_until = 0.0
            core.mood_bubble_until = 0.0
            core.last_interact = time.time()

        def test_menu():
            """建出菜单并触发安全项，确认不会抛异常。"""
            core.hint_until = 0.0
            m = win._build_menu()
            skip = ("退出", "关于团子", "隐藏团子", "显示团子", "召回团子",
                    "重置饱食度", "提示音", "总在最前", "夜间打盹",
                    "透明区域点击穿透", "省电模式", "设置", "去散散步",
                    "自动散步", "喝水提醒", "我喝水啦", "每日签到",
                    "喂零食", "给团子改名", "饱食度：", "心情：",
                    "小鱼干：")
            triggered = 0
            for a in m.actions():
                t = a.text()
                if a.menu() is not None:
                    # 换皮肤子菜单：逐个触发，验证全部毛色（含新增 4 种）都能应用
                    if t == "换皮肤":
                        for sk in a.menu().actions():
                            sk.trigger()
                    continue
                if not t or t.startswith(skip):
                    continue
                a.trigger()
                triggered += 1
            m.deleteLater()
            print("  menu items triggered:", triggered)
            if win._tray is not None:
                win._refresh_tray_menu()
                print("  tray menu items:", len(win._tray_menu.actions()))

        def set_skin_shot():
            core.set_skin("薄荷")
            core.satiety = 84.0
            core.hint_until = 0.0
            core.mood_bubble_until = 0.0
            core.hearts = []
            core.floats = []
            core.last_interact = time.time()

        def start_focus_shot():
            core.set_skin("原色")
            core.satiety = 84.0
            core.start_focus(25)
            core.hint_until = 0.0
            core.mood_bubble_until = 0.0
            core.hearts = []

        def stop_focus_shot():
            core.stop_focus(quiet=True)
            core.hint_until = 0.0

        def start_walk_shot():
            core.set_skin("原色")
            core.night_mode = False
            core.force_asleep = False
            core.asleep = False
            core.satiety = 84.0
            core.hint_until = 0.0
            core.mood_bubble_until = 0.0
            core.hearts = []
            core.floats = []
            core.start_walk(manual=True)
            core.hint_until = 0.0
            core.walk_phase = 1.1
            core.last_interact = time.time()

        fling_restore = [0, 0]

        def start_fling_shot():
            core.end_fling()
            core.flinging = False
            fling_restore[0], fling_restore[1] = win.x(), win.y()
            win._start_fling(520.0, -760.0)
            core.hint_until = 0.0
            core.mood_bubble_until = 0.0
            core.hearts = []
            core.floats = []
            print("  fling window started:", win._flinging)

        def stop_fling_shot():
            moved = (win.x(), win.y()) != tuple(fling_restore)
            print("  fling window moved:", moved)
            win._flinging = False
            core.end_fling()
            win.move(fling_restore[0], fling_restore[1])
            core.hint_until = 0.0

        def settings_shot():
            dlg = win._build_settings_dialog()
            dlg.show()
            app.processEvents()
            app.processEvents()
            dlg.grab().save(os.path.join(out, "uitest_settings.png"))
            print("  settings dialog:", dlg.width(), "x", dlg.height())
            dlg.close()
            dlg.deleteLater()

        def test_click_through():
            body = QPoint(win.x() + win.logical_w // 2,
                          win.y() + win.logical_h // 2)
            corner = QPoint(win.x() + 2, win.y() + 2)
            print("  click-through mask: body=%s corner=%s" % (
                win._alpha_hit(body), win._alpha_hit(corner)))
            if not _mac_objc():
                print("  click-through: unsupported")
                return
            win._apply_ignore_mouse(False)
            before = win.current_ignores_mouse()
            win._apply_ignore_mouse(True)
            during = win.current_ignores_mouse()
            win._apply_ignore_mouse(False)
            after = win.current_ignores_mouse()
            print("  click-through native:", before, "->", during, "->", after)

        def chat_bubble_shot():
            core.set_skin("原色")
            core.night_mode = False
            core.force_asleep = False
            core.asleep = False
            core.satiety = 84.0
            core.hint_until = 0.0
            core.mood_bubble_until = 0.0
            core.hearts = []
            core.floats = []
            core.ai_mode = "counsel"
            core._chat_bubble("喵～ 今天也要好好吃饭饭，别把自己累坏啦。", 30.0)
            core.last_interact = time.time()

        def guest_shot():
            core.chat_bubble_until = 0.0
            core.ai_mode = "chat"
            core.guest = {"name": "邻居", "color": (255, 160, 90),
                          "phase": "play",
                          "x": core.win_w // 2 - core.sw // 2 - sc(44),
                          "hop": 0.0, "hop_vel": 0.0, "nx": 0.0,
                          "bump": 0.0, "_bump_at": 0.0}
            # 客猫 / 门牌用核心渲染图，避开事件循环繁忙时窗口 grab 的旧帧
            win._on_tick()
            core.render().save(os.path.join(out, "uitest_guest.png"))
            print("  guest cat:", bool(core.guest))

        def away_clear():
            core.away = None

        def away_shot():
            core.guest = None
            core.away = {"phase": "away", "host": "邻居", "x": 0.0,
                         "t0": time.time()}
            win._on_tick()
            core.render().save(os.path.join(out, "uitest_away.png"))
            print("  away sign:", bool(core.away))
            QTimer.singleShot(200, away_clear)

        def chat_window_shot():
            open_chat()
            if chat is not None:
                chat.append("你：自检消息")
                chat.append("团子：喵～ 我在呢。")
                app.processEvents()
                app.processEvents()
                chat.grab().save(os.path.join(out, "uitest_chat.png"))
                print("  chat window:", chat.width(), "x", chat.height())

        def settings_apply_test():
            # 设置窗口保存路径：AI 模式要同步到已打开的聊天窗标题
            core.set_ai_mode("chat")
            open_chat()
            win._apply_settings_values({"ai_mode": "counsel"})
            if chat is not None:
                print("  settings apply title:", chat.windowTitle())
                assert chat.windowTitle() == core.chat_title()
            win._apply_settings_values({"ai_mode": "chat"})

        def draw_window_shot():
            open_draw()
            app.processEvents()
            app.processEvents()
            if draw_win is not None:
                draw_win.grab().save(os.path.join(out, "uitest_draw.png"))
                print("  draw window:", draw_win.width(), "x",
                      draw_win.height())

        def gallery_window_shot():
            open_gallery()
            app.processEvents()
            app.processEvents()
            if gallery_win is not None:
                gallery_win.grab().save(
                    os.path.join(out, "uitest_gallery.png"))
                print("  gallery window:", gallery_win.width(), "x",
                      gallery_win.height())

        def room_dialog_shot():
            open_room_dialog()
            app.processEvents()
            app.processEvents()
            if room_dialog is not None:
                room_dialog.grab().save(
                    os.path.join(out, "uitest_room.png"))
                print("  room dialog:", room_dialog.width(), "x",
                      room_dialog.height())
                room_dialog.close()

        def about_window_shot():
            open_about()
            app.processEvents()
            app.processEvents()
            if about_win is not None:
                about_win.grab().save(
                    os.path.join(out, "uitest_about.png"))
                print("  about window:", about_win.width(), "x",
                      about_win.height())
                about_win.close()

        print("  tray available:", tray_available)
        QTimer.singleShot(400, test_menu)
        QTimer.singleShot(650, lambda: shot("uitest_petting.png"))
        QTimer.singleShot(700, lambda: set_hungry(60.0))
        QTimer.singleShot(900, lambda: set_hover(True))
        QTimer.singleShot(1060, lambda: shot("uitest_hover.png"))
        QTimer.singleShot(1100, lambda: set_hover(False))
        QTimer.singleShot(1300, core.jump)
        QTimer.singleShot(1450, lambda: shot("uitest_jump.png"))
        QTimer.singleShot(1800, lambda: set_sleep(True))
        QTimer.singleShot(2050, lambda: shot("uitest_sleep.png"))
        QTimer.singleShot(2150, lambda: set_sleep(False))
        QTimer.singleShot(2200, lambda: set_hungry(18.0))
        QTimer.singleShot(2500, lambda: shot("uitest_hungry.png"))
        QTimer.singleShot(2550, set_skin_shot)
        QTimer.singleShot(2720, lambda: shot("uitest_skin.png"))
        QTimer.singleShot(2800, start_focus_shot)
        QTimer.singleShot(2970, lambda: shot("uitest_focus.png"))
        QTimer.singleShot(3050, stop_focus_shot)
        QTimer.singleShot(3150, start_walk_shot)
        QTimer.singleShot(3270, lambda: shot("uitest_walk.png"))
        QTimer.singleShot(3320, start_fling_shot)
        QTimer.singleShot(3420, lambda: shot("uitest_fling.png"))
        QTimer.singleShot(3470, stop_fling_shot)
        QTimer.singleShot(3550, settings_shot)
        QTimer.singleShot(3700, test_click_through)
        QTimer.singleShot(3800, chat_bubble_shot)
        QTimer.singleShot(4000, lambda: shot("uitest_chat_bubble.png"))
        QTimer.singleShot(4100, guest_shot)
        QTimer.singleShot(4350, away_shot)
        QTimer.singleShot(4650, chat_window_shot)
        QTimer.singleShot(4750, settings_apply_test)
        QTimer.singleShot(4800, draw_window_shot)
        QTimer.singleShot(4950, gallery_window_shot)
        QTimer.singleShot(5100, room_dialog_shot)
        QTimer.singleShot(5250, about_window_shot)

        def test_hide():
            if win._tray is not None:
                win.hide_pet()
                print("  hidden ok:", not win.isVisible())

        def test_show():
            if win._tray is not None:
                win.show_pet()
                win.recall()
                print("  recalled ok:", win.isVisible())

        QTimer.singleShot(5450, test_hide)
        QTimer.singleShot(5650, test_show)
        QTimer.singleShot(5950, quit_app)
        # 兜底：万一系统弹出了原生菜单 / 对话框，定时器也能强制结束自检
        QTimer.singleShot(6800, lambda: (
            print("  uitest watchdog exit"), sys.stdout.flush(), os._exit(0)))

    code = app.exec()
    try:
        if win._tray is not None:
            win._tray.hide()
    except Exception:
        pass
    try:
        lock.close()
    except Exception:
        pass
    return code


# =============================================================
#  入口
# =============================================================
def selftest():
    """无界面自检：渲染几个关键状态的帧，确认移植逻辑正常。"""
    core = PetCore(quiet=True, persist=False)
    core.night_mode = False
    core.force_asleep = False
    core.asleep = False
    core.satiety = 88.0
    core.hint_until = 0.0
    core.mood_bubble_until = 0.0
    core.last_interact = time.time()
    out = _test_output_dir()
    os.makedirs(out, exist_ok=True)

    f1 = core.render()
    f1.save(os.path.join(out, "mac_test_normal.png"))

    core.satiety = 20.0                      # 饥饿 → 应变红
    core.tick()
    f2 = core.render()
    f2.save(os.path.join(out, "mac_test_hungry.png"))

    core.satiety = 90.0
    core.wake()
    core.jump()
    for _ in range(8):                       # 模拟物理推进到半空
        core.tick()
        core._last_t -= 0.03
    f3 = core.render()
    f3.save(os.path.join(out, "mac_test_jump.png"))

    core.hop = 0.0
    core.hop_vel = 0.0
    core.hint("右键点我，可以喂食哦")
    f4 = core.render()
    f4.save(os.path.join(out, "mac_test_hint.png"))

    core.hint_until = 0.0                    # 摸摸：爱心 + 呼噜气泡
    core.start_petting()
    for _ in range(4):
        core.tick()
        core._last_t -= 0.04
    f5 = core.render()
    f5.save(os.path.join(out, "mac_test_petting.png"))
    core.stop_petting()

    core.force_asleep = True                 # 夜间打盹：Zzz + 困困色调
    core.hint_until = 0.0
    core.mood_bubble_until = 0.0
    core.hearts = []
    core.satiety = 80.0
    core.tick()
    f6 = core.render()
    f6.save(os.path.join(out, "mac_test_sleep.png"))

    core.force_asleep = False                # 换皮肤：新毛色「薄荷」
    core.asleep = False
    core.night_mode = False
    core.set_skin("薄荷")
    core.satiety = 84.0
    core.hint_until = 0.0
    core.mood_bubble_until = 0.0
    core.hearts = []
    core.mood = "平静"
    core.tick()
    f7 = core.render()
    f7.save(os.path.join(out, "mac_test_skin.png"))
    core.set_skin("原色")

    # v1.8.1：全部预设毛色（14 + 4 + 12 + 10 节日限定；调色拉开相近色）都能上色，且互不重复
    skin_tints = set()
    for skin_name in SKINS:
        core.skin = skin_name
        skin_tints.add(core._tinted(1.0, 1.0, 1.0).tobytes())
    assert len(skin_tints) == len(SKINS)
    assert len(SKINS) == 18
    for extra in ("蜜桃粉", "雾蓝", "香芋紫", "煤球黑"):
        assert extra in SKINS
    core.skin = "原色"

    core.start_focus(25)                     # 专注：右下角番茄计时牌
    core.satiety = 84.0
    core.hint_until = 0.0
    core.mood_bubble_until = 0.0
    core.hearts = []
    core.tick()
    f8 = core.render()
    f8.save(os.path.join(out, "mac_test_focus.png"))

    # 不等待 25 分钟，直接把结束时间拨到过去来验证结算
    old_sessions = int(core.stats.get("focus_sessions", 0))
    core.focus_end = time.time() - 0.01
    core.tick()
    assert not core.focus_active()
    assert int(core.stats.get("focus_sessions", 0)) == old_sessions + 1

    # v1.4 散步 / 甩飞：核心给出方向和步长，窗口层负责移动
    core.night_mode = False
    core.force_asleep = False
    core.asleep = False
    core.satiety = 84.0
    core.hint_until = 0.0
    core.mood_bubble_until = 0.0
    core.hearts = []
    core.floats = []
    core._last_t = time.time() - 0.05
    assert core.start_walk(manual=True)
    core.tick()
    assert core.walking and abs(core.walk_dx) > 0.0
    core.walk_phase = 1.2
    f9 = core.render()
    f9.save(os.path.join(out, "mac_test_walk.png"))
    core.stop_walk()
    assert core.start_fling()
    core.tick()
    assert core.flinging
    f10 = core.render()
    f10.save(os.path.join(out, "mac_test_fling.png"))
    core.end_fling()
    assert not core.flinging

    # v1.7 AI 聊天 / 心理辅导 / 心情日记
    core.night_mode = False
    core.force_asleep = False
    core.asleep = False
    core.satiety = 84.0
    core.hint_until = 0.0
    core.mood_bubble_until = 0.0
    core.hearts = []
    core.floats = []
    core.ai_mode = "chat"
    assert core.chat_title() == "和团子聊天"
    core.ai_mode = "counsel"
    assert core.chat_title() == "和团子说说话 · 心理辅导"
    core._chat_bubble("喵～ 这是 AI 回复气泡测试，看看会不会自动折行。", 30.0)
    f11 = core.render()
    f11.save(os.path.join(out, "mac_test_chat.png"))
    core._journal_add("今天有点累", "抱抱你，先休息一下也没关系。")
    assert core.journal and core.journal[-1]["user"] == "今天有点累"
    assert any("心情日记" in ln for ln in core.journal_lines(5))
    core.chat_bubble_until = 0.0
    core.ai_mode = "chat"

    # v1.7.4~v1.7.6（本地分支移植）：四模式 / 搜索 / 辅导升级 / 笔记 / 心情报告
    core.search_mode = False
    assert core.chat_title() == "和团子聊天"
    core.search_mode = True
    assert core.chat_title() == "和团子聊天 · 联网搜索"
    core.search_mode = False
    core.set_ai_mode("study")
    assert core.ai_mode == "study"
    assert core.chat_title() == "和团子一起学习"
    core.set_ai_mode("social")
    assert core.chat_title() == "和团子聊聊人际"
    core.set_ai_mode("counsel")
    assert core.chat_title() == "和团子说说话 · 心理辅导"
    core.set_ai_mode("chat")
    assert core.ai_mode == "chat"

    # 辅导机读标记解析 + 危机词本地检测
    stripped, meta = _parse_counsel_meta(
        "抱抱你，先深呼吸一下。§mood=42;tags=考试,焦虑;risk=0§")
    assert stripped.startswith("抱抱你")
    assert meta["mood"] == 42
    assert meta["tags"] == ["考试", "焦虑"]
    assert meta["risk"] is False
    _, meta2 = _parse_counsel_meta("我在呢。§mood=10;tags=绝望;risk=1§")
    assert meta2["mood"] == 10 and meta2["risk"] is True
    assert _risk_hit("我不想活了")
    assert not _risk_hit("今天天气不错")

    # 学习 / 社交笔记存取 + 本周心情报告
    core._study_add("什么是函数？", "把一段逻辑打包起来重复用。")
    assert core.study_notes and core.study_notes[-1]["q"] == "什么是函数？"
    assert any("学习笔记" in ln for ln in core.study_note_lines(5))
    core._social_add("怎么拒绝同学？", "直接说「这次不行，谢谢想着我」。")
    assert core.social_notes and core.social_notes[-1]["q"] == "怎么拒绝同学？"
    assert any("社交笔记" in ln for ln in core.social_note_lines(5))
    core._journal_add("最近好累", "抱抱你，先休息一下。",
                      {"mood": 60, "tags": ["睡眠"], "risk": False})
    assert any("心情报告" in ln for ln in core.mood_report_lines())
    assert any("平均心情分" in ln for ln in core.mood_report_lines())
    assert core.social_tip() is None
    # 四模式气泡颜色各自不同（渲染时按 ai_mode / search_mode 上色）
    core.ai_mode = "study"
    core._chat_bubble("一起学习吧喵～", 5.0)
    f11b = core.render()
    f11b.save(os.path.join(out, "mac_test_bubble_study.png"))
    core.ai_mode = "chat"
    core.search_mode = True
    core._chat_bubble("联网查资料模式开啦～", 5.0)
    f11c = core.render()
    f11c.save(os.path.join(out, "mac_test_bubble_search.png"))
    core.search_mode = False
    core.chat_bubble_until = 0.0
    core.clear_study_notes()
    core.clear_social_notes()
    assert not core.study_notes and not core.social_notes

    # v1.7 客猫 / 出门门牌
    core.guest = {"name": "邻居", "color": (255, 160, 90),
                  "phase": "play", "x": core.win_w // 2 - core.sw // 2 - sc(44),
                  "hop": 0.0, "hop_vel": 0.0, "nx": 0.0, "bump": 0.0,
                  "_bump_at": 0.0}
    f12 = core.render()
    f12.save(os.path.join(out, "mac_test_guest.png"))
    core.guest = None

    core.away = {"phase": "away", "host": "邻居", "x": 0.0,
                 "t0": time.time()}
    f13 = core.render()
    f13.save(os.path.join(out, "mac_test_away.png"))
    core.away = {"phase": "out", "host": "邻居家", "x": 0.0,
                 "t0": time.time()}
    core._update_away(0.1, time.time())
    assert core.away["x"] > 0.0
    f14 = core.render()
    f14.save(os.path.join(out, "mac_test_away_out.png"))
    core.away = None

    # v1.7 礼物：画布识别 + 礼物舱（自检用临时 HOME，不碰真实存档）
    gift_canvas = pet_gift.GiftCanvas()
    gift_canvas.color = pet_gift.PALETTE[0][1]
    for i in range(72):
        ang = i * math.pi * 2 / 72
        gx = 128 + 58 * math.cos(ang)
        gy = 128 + 58 * math.sin(ang)
        if i:
            gift_canvas.stroke_move(gx, gy)
        else:
            gift_canvas.stroke_start(gx, gy)
    gift_canvas.stroke_end()
    gift_res = pet_gift.classify(gift_canvas)
    assert gift_res.get("category") and gift_res.get("dominant")
    assert pet_gift.local_name(gift_res["category_cn"],
                               gift_res["colors"] or ["神秘色"])
    assert pet_gift.compose_ui(gift_canvas, 0, False).size == (
        pet_gift.UI_W, pet_gift.UI_H)
    print("  gift check:", gift_res.get("category_cn"),
          gift_res.get("colors"))

    # v1.7 串门网络层：自检不启动，只验证对象和开关
    assert core.nm.allow == core.allow_visit
    assert not core.net_enabled
    print("  mqtt support:", pet_net.HAS_MQTT)

    # v1.7 存档兼容：v1.4 旧档 + v1.6 新字段都能读，未知字段保存不丢
    import shutil
    import tempfile
    global DATA_DIR, STATE_FILE, AI_FILE, JOURNAL_FILE, STUDY_FILE, SOCIAL_FILE
    saved_paths = (DATA_DIR, STATE_FILE, AI_FILE, JOURNAL_FILE,
                   STUDY_FILE, SOCIAL_FILE)
    tmpdir = tempfile.mkdtemp(prefix="deskcat_selftest_")
    try:
        DATA_DIR = tmpdir
        STATE_FILE = os.path.join(tmpdir, "state.json")
        AI_FILE = os.path.join(tmpdir, "ai.json")
        JOURNAL_FILE = os.path.join(tmpdir, "journal.json")
        STUDY_FILE = os.path.join(tmpdir, "study.json")
        SOCIAL_FILE = os.path.join(tmpdir, "social.json")
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump({
                "version": 4, "name": "旧团子", "satiety": 77.0,
                "skin": "樱花", "saved_at": time.time(),
                "stats": dict(STATS_DEFAULTS), "x": 120, "y": 240,
                "ai_mode": "counsel", "allow_visit": False,
                "search_mode": True,
                "pet_color": [10, 20, 30], "net_room": "miao88",
                "legacy_custom": "keep-me",
            }, f, ensure_ascii=False)
        old_core = PetCore(quiet=True, persist=False)
        assert old_core.name == "旧团子"
        assert old_core.skin == "樱花"
        assert old_core.ai_mode == "counsel"
        assert old_core.search_mode is True
        assert old_core.allow_visit is False
        assert old_core.pet_color == (10, 20, 30)
        assert old_core.net_room == "MIAO88"
        assert 70.0 < old_core.satiety <= 77.0
        old_core.persist = True
        old_core.save_state(321, 456)
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            saved = json.load(f)
        assert saved.get("legacy_custom") == "keep-me"
        assert saved.get("version") == 5
        assert saved.get("ai_mode") == "counsel"
        assert saved.get("search_mode") is True
        assert saved.get("allow_visit") is False
        assert saved.get("pet_color") == [10, 20, 30]
        assert saved.get("net_room") == "MIAO88"
        assert (saved.get("x"), saved.get("y")) == (321, 456)
    finally:
        DATA_DIR, STATE_FILE, AI_FILE, JOURNAL_FILE = saved_paths[:4]
        STUDY_FILE, SOCIAL_FILE = saved_paths[4], saved_paths[5]
        shutil.rmtree(tmpdir, ignore_errors=True)

    # 签到 / 零食逻辑
    core.last_checkin = ""
    core.checkin_streak = 0
    core.snacks = 0
    old_snacks_fed = int(core.stats.get("snacks_fed", 0))
    assert core.checkin()
    assert core.snacks == int(CFG["checkin_snacks"])
    assert not core.checkin()
    core.satiety = 50.0
    assert core.feed_snack()
    assert core.snacks == int(CFG["checkin_snacks"]) - 1
    assert int(core.stats.get("snacks_fed", 0)) == old_snacks_fed + 1

    # 喝水提醒 + 改名
    core.asleep = False
    core.focus_end = 0.0
    core.water_reminder = True
    core._water_next = 0.0
    core.hint_until = 0.0
    ten_am = datetime.datetime.combine(
        datetime.date.today(), datetime.time(10, 0)).timestamp()
    core._update_water(ten_am)
    assert "喝水" in core.hint_text
    assert core.rename("测试团子")
    assert core.name == "测试团子"

    # v1.4 设置：一次保存名字 / 皮肤 / 作息 / 喝水 / 交互开关
    assert core.apply_settings({
        "name": "设置团子",
        "skin": "蓝猫",
        "night_mode": True,
        "night_start": "22:30",
        "night_end": "07:30",
        "water_reminder": True,
        "water_interval_min": 30,
        "water_start": "08:00",
        "water_end": "20:00",
        "click_through": False,
        "auto_walk": False,
        "eco_mode": False,
    })
    assert core.name == "设置团子"
    assert core.skin == "蓝猫"
    assert (core.night_start, core.night_end) == ("22:30", "07:30")
    assert core.water_interval_min == 30
    assert not core.click_through and not core.auto_walk
    assert not core.eco_mode
    assert core.state.get("click_through") is False
    eleven = datetime.datetime.combine(
        datetime.date.today(), datetime.time(11, 0)).timestamp()
    outside = datetime.datetime.combine(
        datetime.date.today(), datetime.time(21, 0)).timestamp()
    assert core._in_water_hours(eleven)
    assert not core._in_water_hours(outside)

    # v1.4 省电帧率：互动高帧率、发呆中帧率、睡觉低帧率
    core.eco_mode = True
    core.asleep = False
    core.petting = True
    assert core.target_fps() == CFG["fps_active"]
    core.petting = False
    core.walking = False
    core.flinging = False
    core.hop = 0.0
    core.nom = 0.0
    core.hearts = []
    core.floats = []
    core.hint_until = 0.0
    core.mood_bubble_until = 0.0
    core.focus_end = 0.0
    assert core.target_fps() == CFG["fps_idle"]
    core.asleep = True
    assert core.target_fps() == CFG["fps_sleep"]

    print("selftest OK ->",
          f1.size, "16 frames saved to", out)
    print("  core checks: focus / checkin / snack / water / rename OK")
    print("  v1.4 checks: settings / walk / fling / click-through / fps OK")
    print("  v1.7 checks: AI bubble / counsel / journal / guest / away / gift OK")
    print("  v1.8.1 checks: %d skins OK (14 + 4 本地 + 22 新)" % len(SKINS))
    print("  v1.7.4~1.7.6 checks: study / social / search / counsel meta /"
          " mood report OK")


def _write_reset_state():
    """把饱食度回满，但保留陪伴档案、名字、位置等其它字段。"""
    data = {}
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            loaded = json.load(f)
        if isinstance(loaded, dict):
            data = loaded
    except Exception:
        pass
    data["satiety"] = 100.0
    data["saved_at"] = time.time()
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        tmp = STATE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, STATE_FILE)
    except Exception:
        pass


def main():
    if "--reset" in sys.argv:
        _write_reset_state()
        if len(sys.argv) == 2:
            return

    if "--selftest" in sys.argv:
        selftest()
        return

    sys.exit(run_qt(quiet="--quiet" in sys.argv, uitest="--uitest" in sys.argv))


# =============================================================
#  内置图片（base64，单文件也能跑）
# =============================================================
_EMBEDDED_PNG = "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"

if __name__ == "__main__":
    main()
