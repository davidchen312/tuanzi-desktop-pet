# -*- coding: utf-8 -*-
"""
=============================================================
  团子 · 桌面猫猫桌宠   Desk Cat Pet   macOS 版   v1.7.6
=============================================================
  玩法
    · 左键点一下  → 弹起来（带挤压拉伸的果冻动效）
    · 按住拖动    → 把它挪到桌面任意位置
    · 右键        → 菜单：喂食 / 逗一逗 / 摸一摸 / 聊天（AI）/
                    心理辅导 / 学习 / 社交 / 搜索模式 / 番茄钟 /
                     心情日记 / 心情报告 / 学习笔记 / 社交笔记 /
                     小账本 / 关于团子 / 提示音 / 置顶 / 重置 / 退出
    · 饱食度随时间下降；低于 50 时整只猫变红，并周期性发出
      macOS 系统提示音；喂食后恢复正常
    · 心情系统：根据饱食度与互动频率，团子会切换 开心 / 平静 /
      委屈 / 饿慌 四种心情，染上不同色调、偶尔冒出心情气泡
    · 随机小动作：静置时会自顾自眨眼、伸懒腰、左右张望
    · 换皮肤（v1.7.6）：右键「皮肤」选色，色调渲染换肤（浓很多）
    · 摸一摸（v1.2）：眯眼、冒爱心、打呼噜；悬停久了也会轻轻冒爱心
    · 猛拽惊吓（v1.2）：拖得太快会吓一跳，冒「！！」+ 发抖 + 惊吓音
    · 连击彩蛋（v1.2）：1.1 秒内连点越弹越高，10 连击星星庆祝
    · AI 聊天（v1.4）：右键「和团子聊天（AI）」，接 DeepSeek API，
      团子按角色人设回复，头顶冒回复气泡；网络错误自动重试
    · 心理辅导（v1.7.4）：五步结构化陪伴 + 九种小练习 + 情绪打分
      与「本周心情报告」+ 危机安全网（12356）
    · 学习模式（v1.7.4）：讲概念 / 讲题 / 出题批改 / 学习计划；
      学习番茄钟（25+5 分钟）；问答自动存入「我的学习笔记」
    · 社交模式（v1.7.5）：教主人和同学/人相处、看懂复杂人性；
      五字心法「不着急 · 不害怕 · 大胆 · 心细 · 脸皮厚」+ 社交小练习
    · 联网搜索（v1.7.1）：搜索模式下气泡变淡蓝，API 声明联网工具
    · 饱食度和位置自动存档，关掉再开会接着"饿"

  运行（源码）
    pip install pillow PyQt6
    python3 pet_mac.py             正常启动
    python3 pet_mac.py --reset     重置饱食度
    python3 pet_mac.py --quiet     本次启动静音
    python3 pet_mac.py --selftest  渲染自检（不弹窗，输出测试图）

  打包成 .app（带签名）
    见 build_mac.sh —— 自动完成 PyInstaller 打包 + codesign 签名
=============================================================
"""

from __future__ import annotations

import base64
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

import pet_gift   # v1.5：礼物（调色板 / 画布 / 识别 / 礼物舱）
import pet_net    # v1.5：串门（局域网发现 + 拜访协议）

# =============================================================
#  可调参数
# =============================================================
CFG = {
    "sprite_h": 178,          # 猫的高度（逻辑像素），想变大就调它
    "jump_height": 56,        # 点击弹跳高度
    "start_satiety": 82,      # 首次运行的饱食度
    "decay_seconds": 15.0,    # 每 15 秒掉 1 点饱食度
    "feed_value": 25,         # 每次喂食 +25
    "hungry_threshold": 50,   # 低于 50 变红 + 提示音
    "beep_interval": 5.0,     # 饿的时候每 5 秒叫一声
    "sound_on_feed": True,    # 喂食音效
    "fps": 30,
    "always_on_top": True,
    # —— 心情系统 ——
    "mood_happy_satiety": 75, # 饱食度高于此 + 刚互动过 → 开心
    "mood_lonely_seconds": 120,  # 这么久没人理 → 委屈
    "mood_bubble_min": 22.0,  # 心情气泡最小间隔（秒）
    "mood_bubble_max": 40.0,
    # —— 随机小动作 ——
    "idle_min": 3.0,          # 两次 idle 小动作的最小/最大间隔
    "idle_max": 7.0,
    # —— v1.4 AI 聊天（DeepSeek API）——
    "ai_model": "deepseek-chat",      # 对话模型
    "ai_base_url": "https://api.deepseek.com",  # API 地址
    "ai_temperature": 0.9,            # 越高回复越俏皮（0~2）
    "ai_max_tokens": 120,             # 回复长度上限
    "ai_timeout": 30.0,               # 请求超时（秒）
    "ai_retries": 3,                  # 网络错误自动重试次数（HTTP 错误不重试）
    "ai_retry_delay": 1.2,            # 重试间隔基数（秒，逐次加长）
    "ai_history": 12,                 # 携带最近多少条对话作为上下文
    "ai_bubble_seconds": 10.0,        # 回复气泡在头顶停留秒数
    "ai_bubble_max_chars": 66,        # 头顶气泡最多显示字数（聊天窗里是全文）
    # —— v1.7.x 心理辅导 / 学习 / 社交（与 Windows 版对齐）——
    "ai_search_model": "deepseek-flash",  # 搜索模式模型（联网工具要求 deepseek-flash）
    "counsel_max_tokens": 150,        # 辅导模式回复长度上限
    "study_max_tokens": 320,          # 学习模式回复长度上限
    "social_max_tokens": 280,         # 社交模式回复长度上限
    "study_history": 10,              # 学习模式携带的对话轮数
    "pomodoro_minutes": 25,           # 番茄钟专注分钟数
    "pomodoro_break_minutes": 5,      # 番茄钟休息分钟数
    "study_note_max": 300,            # 学习笔记最多保留条数
    "social_note_max": 300,           # 社交笔记最多保留条数
    # —— v1.2 玩法（与 Windows 版对齐）——
    "pet_duration": 3.0,      # 「摸一摸」持续秒数
    "scare_speed": 2200.0,    # 拖拽速度超过此值（像素/秒）算“猛拽”
    "scare_cooldown": 2.0,    # 两次惊吓的最短间隔
    "combo_window": 1.1,      # 这个秒数以内的点击算连击
    "combo_step": 0.10,       # 每多一次连击，弹跳高度 +10%
    "combo_boost_max": 0.65,  # 连击弹跳加成上限
    # —— v1.5 串门 ——
    "net_udp_port": 45678,            # 局域网发现端口（所有电脑一致）
    "net_tcp_port": 45679,            # 串门会话端口
    "net_announce_interval": 3.0,     # 广播自我介绍间隔（秒）
    "net_peer_ttl": 12.0,             # 邻居多久没消息算离线
    "net_visit_seconds": 60.0,        # 一次串门玩多久自动回家
    # —— v1.6 跨城市串门（MQTT 中继 + 串门暗号）——
    "mqtt_broker": "broker.emqx.io",  # 公共消息服务器
    "mqtt_port": 1883,
}

APP_NAME = "DeskCatPet"
DEBUG = bool(os.environ.get("DESKCAT_DEBUG"))

DATA_DIR = os.environ.get("DESKCAT_DATA") or os.path.join(
    os.path.expanduser("~"), "Library", "Application Support", APP_NAME)
STATE_FILE = os.path.join(DATA_DIR, "state.json")
AI_FILE = os.path.join(DATA_DIR, "ai.json")          # v1.4：AI Key / 模型配置
JOURNAL_FILE = os.path.join(DATA_DIR, "journal.json")  # v1.4：心情日记
JOURNAL_MAX = 500      # 心情日记最多保留多少条（超出裁掉最旧的）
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
}

# v1.4 AI 聊天：团子的系统提示词（人设出自「角色设定.md」）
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

# v1.7.6：皮肤 = 一组强色调倍率（和心情色调同一渲染机制，但浓很多）
SKIN_OPTIONS = [
    ("原味",   (1.00, 1.00, 1.00)),
    ("蜜桃粉", (1.32, 0.66, 0.82)),
    ("抹茶绿", (0.55, 1.25, 0.60)),
    ("雾蓝",   (0.55, 0.80, 1.30)),
    ("香芋紫", (1.12, 0.74, 1.20)),
    ("焦糖棕", (1.30, 0.72, 0.42)),
    ("煤球黑", (0.16, 0.15, 0.18)),
]
_SKIN_BY_NAME = {name: rgb for name, rgb in SKIN_OPTIONS}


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
#  v1.4：AI 聊天（DeepSeek API，纯标准库，不加第三方依赖）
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
                # v1.6.4：HTTP 200 但响应不是 choices 结构（网关异常）→ 可读报错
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
#  v1.4：心情日记（本地存储，只有辅导模式的倾诉会记进去）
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
    def __init__(self, quiet: bool = False):
        self._last_t = time.time()
        self._t0 = time.time()

        self.state = self._load_state()
        self.first_run = not os.path.exists(STATE_FILE)
        self.muted = bool(self.state.get("muted", False)) or quiet
        self.topmost = bool(self.state.get("topmost", CFG["always_on_top"]))
        self.satiety = float(self.state.get("satiety", CFG["start_satiety"]))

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
        self.last_interact = time.time()   # 最近一次被互动（点/喂/逗）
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

        # 由窗口层注入的回调：beep(kind) / save_pos() / apply_topmost()
        self.on_beep = None
        self.on_quit = None
        self.on_chat_log = None        # v1.4：把一行文本写进聊天窗（Qt 层注入）

        # —— v1.4：AI 聊天 + 心理辅导 ——
        _cfg = _ai_load_config()
        self.ai_key = str(_cfg.get("api_key", "") or "").strip()
        self.ai_model = str(_cfg.get("model", "") or CFG["ai_model"])
        self.ai_base_url = str(_cfg.get("base_url", "") or CFG["ai_base_url"])
        self.ai_history = []               # 聊天模式的对话上下文（本次运行）
        self.ai_counsel_history = []       # 辅导模式的对话上下文（本次运行）
        self.ai_study_history = []         # v1.7.4：学习模式的对话上下文（本次运行）
        self.ai_social_history = []        # v1.7.5：社交模式的对话上下文（本次运行）
        self.ai_busy = False
        self.ai_pending = []               # 后台线程回传 [(ok, reply, user_text, mode)]
        self.ai_mode = self.state.get("ai_mode", "chat")
        if self.ai_mode not in ("chat", "counsel", "study", "social"):
            self.ai_mode = "chat"
        # v1.7.1：联网搜索模式开关（跨重启保留；只作用于聊天模式）
        self.search_mode = bool(self.state.get("search_mode", False))
        # v1.7.6：皮肤（强色调倍率，跨重启记住）
        self.skin = str(self.state.get("skin", "原味"))
        if self.skin not in _SKIN_BY_NAME:
            self.skin = "原味"
        self.journal = _journal_load()     # 心情日记
        self.study_notes = _study_load()   # v1.7.4：学习笔记
        self.social_notes = _social_load()  # v1.7.5：社交笔记
        # v1.7.4：学习番茄钟（focus/break 倒计时）
        self.pomo_kind = None              # None / "focus" / "break"
        self.pomo_end = 0.0
        self.pomo_minutes = int(CFG["pomodoro_minutes"])
        # v1.7.5：小账本（与 Windows 版对齐的核心统计）
        raw_stats = self.state.get("stats") if isinstance(
            self.state.get("stats"), dict) else {}
        self.stats = {}
        for k, v in (("clicks", 0), ("feeds", 0), ("plays", 0), ("pets", 0),
                     ("scares", 0), ("max_combo", 0),
                     ("chats", 0), ("launches", 0), ("online_sec", 0.0),
                     ("pomodoros", 0), ("study_sec", 0.0)):
            try:
                self.stats[k] = max(0.0, float(raw_stats.get(k, v)))
            except Exception:
                self.stats[k] = float(v)
        for k in ("clicks", "feeds", "plays", "pets", "scares", "max_combo",
                  "chats", "launches", "pomodoros"):
            self.stats[k] = int(self.stats[k])
        self.stats["launches"] += 1
        self._online_base = time.time()
        # —— v1.2 玩法状态：摸摸 / 惊吓 / 连击 ——
        self.pet_until = 0.0            # 「摸一摸」眯眼结束时间
        self.hearts = []                # 爱心粒子 [x, y, vx, vy, age, life, size]
        self.scared_until = 0.0         # 惊吓发白结束时间
        self._scare_last = 0.0          # 上次惊吓时间（冷却）
        self._drag_hist = []            # 拖拽速度采样 [(t, x, y)]
        self.combo = 0                  # 连击计数
        self._combo_last = 0.0          # 上次点击时间
        self.celebrate_until = 0.0      # 十连击庆祝（左右翻转）
        self.stars = []                 # 庆祝星星 [x, y]
        self._hover_heart_at = 0.0      # 悬停冒爱心计时
        self.chat_key_mode = not self.ai_key   # 还没 Key → 输入框先收 Key
        self.chat_bubble_text = ""
        self.chat_bubble_until = 0.0

        # —— v1.5：串门 + 礼物 ——
        self.allow_visit = bool(self.state.get("allow_visit", True))
        try:
            self.pet_color = tuple(int(v) for v in (self.state.get("pet_color")
                                                    or (255, 150, 90)))
        except Exception:
            self.pet_color = (255, 150, 90)
        self.gift_cabin = pet_gift.GiftCabin(DATA_DIR)
        self.net_peers = []
        self.guest = None              # 客猫状态
        self.away = None               # 出门状态
        self._visit_target = "邻居家"
        self.net_pending = []
        self._logmark_done = False
        self._visit_test_done = False
        self._drawtest_done = False
        self._netdump_done = False
        self._roomtest_done = False
        self._roomvisit_done = False
        self._visit_pending = False      # v1.6.4：串门在途互斥（防连点两家）
        self.gift_busy = False           # v1.6.4：礼物送出中互斥（防并发送）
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
        self.nm.on_peers_changed = lambda lst: self.net_pending.append(("peers", lst))
        self.nm.on_guest_in = lambda n, c, ip: self.net_pending.append(("guest_in", n, c))
        self.nm.on_guest_left = lambda: self.net_pending.append(("guest_out",))
        self.nm.on_travel_result = lambda ok, why: self.net_pending.append(("travel", ok, why))
        self.nm.on_host_bye = lambda: self.net_pending.append(("bye",))
        self.nm.on_status_changed = lambda s: self.net_pending.append(("mqtt_status", s))
        self.nm.on_net_error = lambda m: self.net_pending.append(("net_error", m))
        self.nm.start()
        # v1.6：串门暗号（跨城市串门）
        self.net_room = str(self.state.get("net_room", "") or "").strip().upper()[:12]
        if self.net_room:
            self.nm.start_mqtt(self.net_room, CFG["mqtt_broker"], CFG["mqtt_port"])

        self._prepare_sprite()

        if self.first_run:
            self.hint("右键点我，可以喂食哦")
        elif self.satiety < CFG["hungry_threshold"]:
            self.hint("我饿了…")

    # ---------------- 存档 ----------------
    def _load_state(self) -> dict:
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                st = json.load(f)
        except Exception:
            return {}
        try:                                   # 关掉期间也在变饿
            gap = time.time() - float(st.get("saved_at", time.time()))
            gap = max(0.0, min(gap, 6 * 3600))
            st["satiety"] = max(
                0.0, float(st.get("satiety", CFG["start_satiety"]))
                - gap / CFG["decay_seconds"])
        except Exception:
            pass
        return st

    def save_state(self, x: int | None = None, y: int | None = None):
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
            now = time.time()
            self.stats["online_sec"] += max(0.0, now - self._online_base)
            self._online_base = now
            data = {
                "satiety": round(self.satiety, 2),
                "muted": self.muted,
                "topmost": self.topmost,
                "saved_at": time.time(),
                "ai_mode": self.ai_mode,
                "search_mode": self.search_mode,
                "skin": self.skin,
                "allow_visit": self.allow_visit,
                "pet_color": list(self.pet_color),
                "net_room": self.net_room,
                "stats": self.stats,
            }
            if x is not None:
                data["x"], data["y"] = x, y
            else:
                data["x"] = self.state.get("x")
                data["y"] = self.state.get("y")
            with open(STATE_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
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
        # v1.4：多留 sc(120) 透明头顶，给 AI 回复气泡腾地方
        self.win_w = self.sw + sc(96)
        self.win_h = self.sh + self.jump_h + sc(34) + sc(120)
        self.floor_y = self.win_h - sc(34)

        self._tint_cache = {}
        self._sprite_cache = {}

    # ---------------- 动作 ----------------
    def jump(self, boost: int = 1):
        """弹跳：连击数越高弹得越高（最多 +65%）。"""
        self.stats["clicks"] += 1
        if self.hop <= 0.5:
            g = 2600.0
            mult = 1.0 + min(CFG["combo_boost_max"],
                             CFG["combo_step"] * max(0, boost - 1))
            self.hop_vel = math.sqrt(2 * g * self.jump_h) * mult
            self.hop = 0.01
            self.squash = -0.30 - 0.06 * min(1.0, max(0, boost - 1) / 8.0)

    def clicked(self):
        """左键单击：连击判定 + 弹跳 + 十连击庆祝。"""
        now = time.time()
        if now - self._combo_last <= CFG["combo_window"]:
            self.combo += 1
        else:
            self.combo = 1
        self._combo_last = now
        self.stats["max_combo"] = max(self.stats["max_combo"], self.combo)
        self.jump(self.combo)
        if self.combo in (3, 5, 8):
            self.floats.append(["连击 ×%d" % self.combo, 0.0])
        if self.combo % 10 == 0:
            self._celebrate()

    def _celebrate(self):
        """十连击庆祝：星星 + 左右快速翻转 + 上行音效。"""
        self.celebrate_until = time.time() + 1.6
        self.stars = [[random.uniform(-self.sw * 0.45, self.sw * 0.45),
                       random.uniform(0.0, 0.25)]
                      for _ in range(random.randint(8, 12))]
        self.floats.append(["十连击！", 0.0])
        if not self.muted and self.on_beep:
            self.on_beep("fanfare")

    def _spawn_heart(self):
        """在头顶冒一颗爱心。"""
        self.hearts.append([
            self.sw * 0.5 + random.uniform(-0.35, 0.35) * self.sw,
            self.sh * 0.30 + random.uniform(-0.04, 0.04) * self.sh,
            random.uniform(-16, 16),      # vx
            random.uniform(-42, -22),     # vy
            0.0,                          # age
            random.uniform(1.0, 1.5),     # life
            random.uniform(0.8, 1.2),     # size
        ])

    def pet(self):
        """摸一摸：眯眼、冒爱心、打呼噜，心情秒变开心。"""
        self.pet_until = time.time() + CFG["pet_duration"]
        self.stats["pets"] += 1
        self.last_interact = time.time()
        for _ in range(5):
            self._spawn_heart()
        if not self.muted and self.on_beep:
            self.on_beep("purr")

    def drag_start(self, x: float, y: float):
        self._drag_hist = [(time.time(), x, y)]

    def drag_sample(self, x: float, y: float):
        now = time.time()
        self._drag_hist.append((now, x, y))
        if len(self._drag_hist) > 24:
            self._drag_hist.pop(0)

    def drag_end(self):
        """松手时按拖拽速度判定是否「猛拽惊吓」。"""
        now = time.time()
        if (len(self._drag_hist) >= 2
                and now - self._scare_last > CFG["scare_cooldown"]):
            t0, x0, y0 = self._drag_hist[0]
            t1, x1, y1 = self._drag_hist[-1]
            dt = max(0.02, t1 - t0)
            speed = math.hypot(x1 - x0, y1 - y0) / dt
            if speed >= CFG["scare_speed"]:
                self.scare()
        self._drag_hist = []

    def scare(self):
        """猛拽惊吓：冒「！！」、吓得发白 + 高频发抖 + 短促惊吓音。"""
        self.scared_until = time.time() + 0.6
        self._scare_last = time.time()
        self.stats["scares"] += 1
        self.floats.append(["！！", 0.0])
        if not self.muted and self.on_beep:
            self.on_beep("scare")

    def feed(self):
        before = self.satiety
        self.satiety = min(100.0, self.satiety + CFG["feed_value"])
        self.last_interact = time.time()
        gained = int(round(self.satiety - before))
        self.stats["feeds"] += 1
        self.nom = 1.0
        self.floats.append([("+%d" % gained) if gained > 0 else "吃不下啦", 0.0])
        if CFG["sound_on_feed"] and not self.muted and self.on_beep:
            self.on_beep("feed")
        self.was_hungry = False
        self.last_beep = time.time()
        self.save_state()

    def play(self):
        self.stats["plays"] += 1
        self.jump()
        self.nom = 0.7
        self.last_interact = time.time()

    def hint(self, text):
        self.hint_text = text
        self.hint_until = time.time() + 4.0

    def reset_satiety(self):
        self.satiety = 100.0
        self.was_hungry = False
        self.hint("满血复活！")
        self.save_state()

    # ---------------- v1.4/v1.7.x：AI 聊天 + 辅导/学习/社交 ----------------
    def chat_title(self):
        """标题随模式切换（与 Windows 版一致）。"""
        if self.ai_mode == "counsel":
            return "和团子说说话 · 心理辅导"
        if self.ai_mode == "study":
            return "和团子一起学习"
        if self.ai_mode == "social":
            return "和团子聊聊人际"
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
        if self.ai_key:
            if self.search_mode:
                return ["团子：喵～ 搜索模式开啦，查资料尽管问我！",
                        "（联网搜索模式：复杂问题我会联网查证、带引用作答）"]
            return ["团子：喵～ 来找我玩啦，想聊什么？"]
        return ["团子：喵……我还没有 API Key，说话没力气。",
                "把 platform.deepseek.com 申请的 Key 粘贴到下面发送，我就记住啦！"]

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
        self.stats["chats"] += 1
        self.last_interact = time.time()
        self.ai_busy = True
        self._chat_bubble("……", 1.2)
        threading.Thread(target=self._ai_worker, args=(text, self.ai_mode),
                         daemon=True).start()

    def _set_api_key(self, raw):
        key = raw.strip().strip('"').strip("'").strip()
        if not (key.startswith("sk-") and len(key) >= 16):
            self._chat_log("团子：这看起来不像 Key 呀……DeepSeek 的 Key 以 sk- 开头，复制完整再发一次？")
            return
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

    def forget_key(self):
        cfg = _ai_load_config()
        cfg.pop("api_key", None)
        _ai_save_config(cfg)
        self.ai_key = ""
        self.chat_key_mode = True
        self.hint("AI Key 忘记啦")

    def toggle_counsel(self):
        self.ai_mode = "counsel" if self.ai_mode != "counsel" else "chat"
        self.save_state()
        if self.ai_mode == "counsel":
            self.hint("心理辅导模式开啦")
            self._chat_bubble("我在认真听哦…", 4.0)
        else:
            self.hint("切回聊天模式")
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
        self.ai_mode = "study" if self.ai_mode != "study" else "chat"
        self.save_state()
        if self.ai_mode == "study":
            self.hint("学习模式开啦")
            self._chat_bubble("一起学习吧喵～", 4.0)
        else:
            self.hint("切回聊天模式")
        if not self.muted and self.on_beep:
            self.on_beep("reply")

    def toggle_social(self):
        """v1.7.5：社交模式开关（气泡变暖橘色）。"""
        self.ai_mode = "social" if self.ai_mode != "social" else "chat"
        self.save_state()
        if self.ai_mode == "social":
            self.hint("社交模式开啦，人情世故都能聊")
            self._chat_bubble("不着急、不害怕、脸皮厚一点～", 4.5)
        else:
            self.hint("切回聊天模式")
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

    # ---------------- v1.7.4：番茄钟 ----------------
    def toggle_pomodoro(self):
        """25 分钟专注 + 5 分钟休息，再点一次可提前结束。"""
        now = time.time()
        if self.pomo_kind:
            self.pomo_kind = None
            self.pomo_end = 0.0
            self.hint("番茄钟先停啦")
            self.save_state()
            return
        self.pomo_kind = "focus"
        self.pomo_end = now + self.pomo_minutes * 60
        self.hint("番茄钟开始，专注 %d 分钟！" % self.pomo_minutes)
        self._chat_bubble("专注模式，喵！", 3.0)
        if not self.muted and self.on_beep:
            self.on_beep("reply")
        self.save_state()

    def pomo_text(self) -> str:
        if not self.pomo_kind:
            return ""
        left = max(0, int(self.pomo_end - time.time()))
        icon = "专注" if self.pomo_kind == "focus" else "休息"
        return "%s %d:%02d" % (icon, left // 60, left % 60)

    def _pomo_tick(self, dt: float):
        if not self.pomo_kind:
            return
        now = time.time()
        left = self.pomo_end - now
        if left > 0:
            if self.pomo_kind == "focus":
                self.stats["study_sec"] += max(0.0, dt)
            return
        if self.pomo_kind == "focus":
            self.stats["pomodoros"] += 1
            self.pomo_kind = "break"
            self.pomo_end = now + int(CFG["pomodoro_break_minutes"]) * 60
            self.hint("番茄完成！休息 %d 分钟～" % int(CFG["pomodoro_break_minutes"]))
            self._chat_bubble("专心这么久，喝口水喵～", 4.0)
            self.jump()
            if not self.muted and self.on_beep:
                self.on_beep("fanfare")
            self.save_state()
        else:
            self.pomo_kind = None
            self.pomo_end = 0.0
            self.hint("休息结束，继续加油喵！")
            self._chat_bubble("休息好啦，继续加油！", 3.0)
            if not self.muted and self.on_beep:
                self.on_beep("reply")
            self.save_state()

    # ---------------- v1.7.4：学习笔记 / 心情报告 ----------------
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

    def ledger_lines(self):
        """小账本（与 Windows 版一致的核心统计）。"""
        s = self.stats
        h = int(s["online_sec"] // 3600)
        m = int((s["online_sec"] % 3600) // 60)
        study_min = int(s["study_sec"] // 60)
        return [
            "—— 团子的小账本 ——",
            "被你点过      %d 次" % s["clicks"],
            "喂过饭        %d 次" % s["feeds"],
            "被逗过        %d 次" % s["plays"],
            "被摸摸        %d 次" % s["pets"],
            "被吓到        %d 次" % s["scares"],
            "最高连击      %d 下" % s["max_combo"],
            "陪聊过        %d 次" % s["chats"],
            "见过你        %d 次" % s["launches"],
            "陪你在线      %d 小时 %d 分钟" % (h, m),
            "番茄钟完成    %d 个" % s["pomodoros"],
            "专注学习      %d 分钟" % study_min,
            "心情日记      %d 条" % len(self.journal),
            "学习笔记      %d 条" % len(self.study_notes),
            "社交笔记      %d 条" % len(self.social_notes),
            "—— 团子都有好好记住哦。",
        ]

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

    def set_skin(self, name: str):
        """v1.7.6：换皮肤（强色调倍率渲染）。"""
        if name not in _SKIN_BY_NAME:
            return
        self.skin = name
        self.save_state()
        self.hint("新皮肤「%s」穿上啦" % name)
        if not self.muted and self.on_beep:
            self.on_beep("reply")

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
            elif mode == "study":
                system = AI_STUDY_SYSTEM
                max_tokens = int(CFG["study_max_tokens"])
            elif mode == "social":
                system = AI_SOCIAL_SYSTEM
                max_tokens = int(CFG["social_max_tokens"])
            else:
                system = AI_SEARCH_SYSTEM if searching else AI_SYSTEM
                max_tokens = (220 if searching else CFG["ai_max_tokens"])
            if mode == "counsel":
                hist = self.ai_counsel_history
            elif mode == "study":
                hist = self.ai_study_history
            elif mode == "social":
                hist = self.ai_social_history
            else:
                hist = self.ai_history
            messages = [{"role": "system", "content": system},
                        {"role": "system", "content": _ai_status(self)}]
            messages += list(hist[-CFG["ai_history"]:])
            messages.append({"role": "user", "content": user_text})
            ok, reply = ai_chat(self.ai_key, messages,
                                model=(CFG["ai_search_model"] if searching
                                       else self.ai_model),
                                base_url=self.ai_base_url,
                                temperature=CFG["ai_temperature"],
                                max_tokens=max_tokens,
                                timeout=CFG["ai_timeout"],
                                web_search=searching)
        except Exception as e:
            ok, reply = False, "错误:" + str(e)[:120]
        self.ai_pending.append((ok, reply, user_text, mode))

    def _ai_drain(self):
        """主线程消化后台线程返回的回复（不能跨线程碰 Qt 控件）。"""
        if not self.ai_pending:
            return
        items, self.ai_pending = self.ai_pending, []
        for ok, reply, user_text, mode in items:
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
                else:
                    hist = self.ai_history
                hist.append({"role": "user", "content": user_text})
                hist.append({"role": "assistant", "content": reply})
                limit = CFG["ai_history"] * 2 + 2
                if len(hist) > limit:
                    hist[:] = hist[-limit:]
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
                self._chat_log("团子：%s 这把 Key 我先忘掉了，再发我一把新的吧～" % reply[4:])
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
                # v1.6.4：老客猫还在离场动画时直接换新客
                if self.guest and self.guest.get("phase") == "leave":
                    self.guest = None
                if self.guest is None:
                    self.guest = {"name": ev[1], "color": ev[2], "phase": "enter",
                                  "x": -self.sw, "hop": 0.0, "hop_vel": 0.0,
                                  "nx": 0.0, "bump": 0.0, "_bump_at": 0.0}
                    self.hint("%s 家的团子来玩啦！" % ev[1])
                    if not self.muted and self.on_beep:
                        self.on_beep("feed")
            elif ev[0] == "guest_out":
                if self.guest and self.guest.get("phase") != "leave":
                    self.guest["phase"] = "leave"
            elif ev[0] == "travel":
                ok, why = ev[1], ev[2]
                self._visit_pending = False       # v1.6.4：在途标记复位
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
                self.gift_busy = False           # v1.6.4：送出完成才允许再送
                self._chat_bubble(label, 8.0)
                self._chat_log("团子：谢谢主人的礼物！%s 收进礼物舱啦～" % label)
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

    # ---------------- v1.6：串门暗号 ----------------
    def join_room(self, code):
        code = (code or "").strip().upper()[:12]
        if not code:
            self.hint("没有填暗号哦")
            return
        ok = self.nm.start_mqtt(code, CFG["mqtt_broker"], CFG["mqtt_port"])
        if ok:
            self.net_room = code
            self.save_state()
            self.hint("已加入暗号房间 %s" % code)
        else:
            self.hint("暗号房间连不上…稍后再试")

    def leave_room(self):
        self.nm.stop_mqtt()
        self.net_room = ""
        self.save_state()
        self.hint("已退出暗号房间")

    def _visit_peer(self, peer):
        if self.away:
            return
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
                g["nx"] = max(sc(10), min(self.win_w - self.sw - sc(10),
                                          cx - self.sw // 2 - sc(44)
                                          + random.uniform(-self.sw * 0.75,
                                                           self.sw * 0.6)))
                if g["hop"] <= 0:
                    g["hop"] = 0.01
                    g["hop_vel"] = math.sqrt(2 * 2600.0 * (self.jump_h * 0.55))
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
            # v1.6.4：访客端自持截止时间——主人家掉线/崩溃也能自动回家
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
        label = label or pet_gift.local_name(res["category_cn"], res["dominant"])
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

    # ---------------- 心情 ----------------
    def _update_mood(self):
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

    # ---------------- 每帧 ----------------
    def tick(self):
        now = time.time()
        dt = min(0.15, max(0.001, now - self._last_t))
        self._last_t = now

        # —— v1.4：消化后台 AI 回复；等待时头顶保持「……」——
        self._ai_drain()
        self._pomo_tick(dt)
        if self.ai_busy and now > self.chat_bubble_until:
            self.chat_bubble_text = "……"
            self.chat_bubble_until = now + 0.8

        # —— v1.5：串门事件 + 客猫/出门动画 + 调试钩子 ——
        self._net_drain()
        self._update_guest(dt, now)
        self._update_away(dt, now)
        if (os.environ.get("DESKCAT_VISIT") and not self._visit_test_done
                and now - self._t0 > 2.0):
            self._visit_test_done = True
            port = os.environ.get("DESKCAT_VISIT_PORT")
            try:
                port = int(port) if port else None
            except Exception:
                port = None
            self.nm.visit(os.environ["DESKCAT_VISIT"], port=port)
        if (os.environ.get("DESKCAT_DRAWTEST") and not self._drawtest_done
                and now - self._t0 > 2.0):
            self._drawtest_done = True
            self._drawtest_mac()
        if (os.environ.get("DESKCAT_ROOM") and not self._roomtest_done
                and now - self._t0 > 1.0):
            self._roomtest_done = True
            self.net_room = os.environ["DESKCAT_ROOM"].strip().upper()[:12]
            self.nm.start_mqtt(self.net_room, CFG["mqtt_broker"], CFG["mqtt_port"])
        if (os.environ.get("DESKCAT_ROOMVISIT") and not self._roomvisit_done
                and 6.0 < now - self._t0 < 16.0):
            p = self.nm.mqtt_peer()
            if p:
                self._roomvisit_done = True
                self._visit_target = p.get("host", "暗号好友")
                self.nm.visit_mqtt(p.get("mqtt_id"))
        if (os.environ.get("DESKCAT_NETDUMP") and not self._netdump_done
                and now - self._t0 > 12.0):
            self._netdump_done = True
            try:
                dump = {
                    "peers": [p["host"] for p in self.net_peers],
                    "guest": (self.guest or {}).get("phase"),
                    "away": (self.away or {}).get("phase"),
                    "gifts": [it.get("label") for it in self.gift_cabin.items],
                    "mqtt": self.nm.mqtt_status,
                    "room": self.net_room,
                    "mqtt_peer": (self.nm.mqtt_peer() or {}).get("host"),
                }
                with open(os.environ["DESKCAT_NETDUMP"], "w",
                          encoding="utf-8") as f:
                    json.dump(dump, f, ensure_ascii=False, indent=2)
            except Exception:
                pass
        if (os.environ.get("DESKCAT_TESTQUIT") and now - self._t0
                > _safe_float(os.environ["DESKCAT_TESTQUIT"], 0.0)):
            if self.on_quit:
                self.on_quit()

        self.satiety = max(0.0, self.satiety - dt / CFG["decay_seconds"])
        hungry = self.satiety < CFG["hungry_threshold"]

        if hungry and not self.muted:
            if not self.was_hungry or now - self.last_beep > CFG["beep_interval"]:
                if self.on_beep:
                    self.on_beep("alarm")
                self.last_beep = now
        self.was_hungry = hungry

        # —— 心情系统：由饱食度 + 互动频率推导 ——
        self._update_mood()

        # —— 随机小动作：静置时自顾自做点微动画 ——
        self._update_idle(dt, now)

        # —— 心情气泡：偶尔冒一句心情台词（AI 气泡在时不抢戏）——
        if (now >= self.mood_bubble_at and self.hop <= 0
                and time.time() >= self.hint_until
                and time.time() >= self.chat_bubble_until):
            self.mood_bubble_text = MOOD_LINES.get(self.mood, "")
            if self.mood_bubble_text:
                self.mood_bubble_until = time.time() + 3.4
            self.mood_bubble_at = time.time() + random.uniform(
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

        # —— v1.2：爱心粒子 + 悬停冒爱心 ——
        alive = []
        for h in self.hearts:
            h[4] += dt
            if h[4] < h[5]:
                h[0] += h[2] * dt
                h[1] += h[3] * dt
                h[3] -= 40.0 * dt
                alive.append(h)
        self.hearts = alive
        if self.hover:
            if (now - self.last_interact > 4.0
                    and now >= self._hover_heart_at):
                self._spawn_heart()
                self._hover_heart_at = now + random.uniform(3.0, 5.0)
        else:
            self._hover_heart_at = now + random.uniform(3.0, 5.0)

    # ---------------- 绘制 ----------------
    def _tinted(self, rm: float, gm: float, bm: float) -> Image.Image:
        """按 RGB 倍率给猫上色；1.0 表示不变。支持红(饿)/粉(开心)/蓝(委屈)。"""
        if rm == 1.0 and gm == 1.0 and bm == 1.0:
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
        key = (round(tint[0], 3), round(tint[1], 3), round(tint[2], 3),
               round(sx, 3), round(sy, 3))
        img = self._sprite_cache.get(key)
        if img is None:
            b = self._tinted(tint[0], tint[1], tint[2])
            w = max(8, int(round(b.width * sx)))
            h = max(8, int(round(b.height * sy)))
            img = b if (w, h) == b.size else b.resize((w, h), Image.LANCZOS)
            if len(self._sprite_cache) > 48:
                self._sprite_cache.clear()
            self._sprite_cache[key] = img
        return img

    def render(self) -> Image.Image:
        now = time.time() - self._t0
        hungry = self.satiety < CFG["hungry_threshold"]

        breath = 1 + 0.014 * math.sin(now * 1.9)
        stretch = 0.0
        if self.hop > 0:
            stretch = min(0.10, abs(self.hop_vel) / 5200.0)
        sy = breath * (1 + stretch) * (1 - 0.30 * self.squash)
        sx = (1 / breath) * (1 - 0.55 * stretch) * (1 + 0.26 * self.squash)
        if self.nom > 0.02:
            wob = math.sin(now * 24) * 0.05 * self.nom
            sx *= 1 + wob
            sy *= 1 - wob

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

        # —— v1.2：摸头眯眼（持续轻微挤压，像闭眼享受）——
        if time.time() < self.pet_until:
            pb = 0.55 + 0.15 * math.sin(now * 6)
            sy *= (1 - 0.30 * pb)
            sx *= (1 + 0.08 * pb)

        # —— v1.2：惊吓发抖（高频横向抖动，随时间衰减）——
        scared_s = 0.0
        if time.time() < self.scared_until:
            scared_s = max(0.0, (self.scared_until - time.time()) / 0.6)
            idle_dx += int(math.sin(now * 55) * sc(6) * scared_s)

        # —— 心情色调：红=饿慌 / 粉=开心 / 蓝=委屈 / 无=平静 ——
        if self.mood == "饿慌":
            s = 0.5 + 0.5 * math.sin(now * 3.4)
            tint = (1 + 0.30 * s, 1 - 0.55 * s, 1 - 0.58 * s)
        elif self.mood == "开心":
            s = 0.5 + 0.5 * math.sin(now * 1.6)
            tint = (1 + 0.10 * (0.6 + 0.4 * s), 1 + 0.02 * s, 1 - 0.06 * (0.6 + 0.4 * s))
        elif self.mood == "委屈":
            s = 0.5 + 0.5 * math.sin(now * 1.2)
            tint = (1 - 0.05 * s, 1 - 0.02 * s, 1 + 0.12 * (0.6 + 0.4 * s))
        else:
            tint = (1.0, 1.0, 1.0)
        # —— v1.2：惊吓时短暂发白 ——
        if scared_s > 0:
            add = 0.08 * scared_s
            tint = (tint[0] + add, tint[1] + add, tint[2] + add)
        # —— v1.7.6：皮肤色调（强倍率，乘在心情色之上，浓很多）——
        sk = _SKIN_BY_NAME.get(self.skin, (1.0, 1.0, 1.0))
        tint = (tint[0] * sk[0], tint[1] * sk[1], tint[2] * sk[2])
        # 量化到 0.02，避免色调缓存无限增长
        tint = (round(tint[0], 2), round(tint[1], 2), round(tint[2], 2))
        sprite = self._sprite(sx, sy, tint)

        # —— v1.2：十连击庆祝 = 左右快速翻转（形似转圈）——
        if time.time() < self.celebrate_until and int(now * 11) % 2:
            sprite = sprite.transpose(Image.FLIP_LEFT_RIGHT)

        canvas = Image.new("RGBA", (self.win_w, self.win_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(canvas)
        cx = self.win_w // 2
        sw, sh = sprite.size
        px = cx - sw // 2 + idle_dx
        py = self.floor_y - sh - int(self.hop)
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

        if self.hover or hungry or self.nom > 0.05:
            self._draw_bar(draw, cx)
        for text, age in self.floats:
            self._draw_float(canvas, text, age, cx, py)
        if self.hearts:
            self._draw_hearts(canvas, cx, py)
        if self.stars:
            self._draw_stars(canvas, cx, py)
        if time.time() < self.hint_until:
            self._draw_hint(canvas, cx, py)
        if time.time() < self.mood_bubble_until and self.mood_bubble_text:
            self._draw_thought(canvas, self.mood_bubble_text, cx, py)
        if time.time() < self.chat_bubble_until and self.chat_bubble_text:
            self._draw_chat_bubble(canvas, cx, py)
        if self.pomo_kind:
            self._draw_pomo(canvas)

        return canvas

    def _draw_pomo(self, canvas):
        """v1.7.4：番茄钟倒计时小牌子（窗口右上角）。"""
        text = self.pomo_text()
        if not text:
            return
        font = _load_font(sc(12))
        if not font:
            return
        layer = Image.new("RGBA", (self.win_w, self.win_h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        try:
            bbox = d.textbbox((0, 0), text, font=font)
        except Exception:
            bbox = (0, 0, len(text) * 12, 16)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        pad = sc(5)
        x = self.win_w - tw - pad * 2 - sc(8)
        y = sc(6)
        is_break = self.pomo_kind == "break"
        fill = (232, 246, 232, 232) if is_break else (255, 236, 220, 232)
        d.rounded_rectangle([x - pad, y - pad, x + tw + pad, y + th + pad],
                            radius=sc(6), fill=fill,
                            outline=(0, 0, 0, 26))
        d.text((x - bbox[0], y - bbox[1]), text, font=font,
               fill=(70, 56, 46, 232))
        canvas.alpha_composite(layer)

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

    def _draw_hearts(self, canvas, cx, cat_top):
        """v1.2：爱心粒子（摸摸/悬停时冒出）。"""
        layer = Image.new("RGBA", (self.win_w, self.win_h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for h in self.hearts:
            k = h[4] / max(0.01, h[5])
            alpha = int(255 * (1 - k) ** 1.2)
            if alpha <= 6:
                continue
            size = max(5, int(sc(9) * h[6]))
            x = cx + int(h[0]) - self.sw // 2
            y = cat_top + int(h[1]) + sc(24)
            pts = []
            for i in range(28):
                a = math.tau * i / 28
                hx = 16 * math.sin(a) ** 3
                hy = (13 * math.cos(a) - 5 * math.cos(2 * a)
                      - 2 * math.cos(3 * a) - math.cos(4 * a))
                pts.append((x + hx * size / 16, y - hy * size / 16))
            d.polygon(pts, fill=(238, 104, 136, alpha),
                      outline=(172, 76, 102, alpha))
        canvas.alpha_composite(layer)

    def _draw_stars(self, canvas, cx, cat_top):
        """v1.2：十连击庆祝星星。"""
        layer = Image.new("RGBA", (self.win_w, self.win_h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for sx_, sy_ in self.stars:
            x = cx + int(sx_)
            y = cat_top + int(sy_ * self.sh) + sc(24)
            r = sc(7)
            pts = []
            for i in range(10):
                a = -math.pi / 2 + math.tau * i / 10
                rr = r if i % 2 == 0 else r * 0.45
                pts.append((x + rr * math.cos(a), y + rr * math.sin(a)))
            d.polygon(pts, fill=(250, 198, 74, 230))
        canvas.alpha_composite(layer)

    def _draw_hint(self, canvas, cx, cat_top):
        left = max(0.0, self.hint_until - time.time())
        if left <= 0:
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
        """v1.4：AI 回复气泡（自动折行、带小尾巴，最多 5 行）。"""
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
        # 辅导粉 / 搜索蓝 / 学习绿 / 社交橘 气泡（与 Windows 版一致）
        if self.ai_mode == "counsel":
            bubble_rgb = (255, 240, 248)
        elif self.ai_mode == "study":
            bubble_rgb = (226, 246, 226)
        elif self.ai_mode == "social":
            bubble_rgb = (255, 240, 220)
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

    # ---------------- v1.5：客猫与门牌绘制 ----------------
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
                   font=f2, fill=(130, 98, 62, 255), anchor="mm")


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


def run_qt(quiet: bool = False, uitest: bool = False):
    from PyQt6.QtCore import Qt, QTimer
    from PyQt6.QtGui import QImage, QPixmap, QPainter, QAction, QCursor, QTextCursor
    from PyQt6.QtWidgets import (QApplication, QWidget, QMenu, QMessageBox,
                                 QVBoxLayout, QHBoxLayout, QLineEdit,
                                 QPushButton, QTextEdit, QInputDialog, QLabel)

    app = QApplication(sys.argv)
    app.setApplicationName("团子桌宠")

    lock = _acquire_lock()
    if lock is None:
        return 0

    global S
    screen = app.primaryScreen()
    dpr = screen.devicePixelRatio() if screen else 1.0
    S = max(1.0, min(2.5, dpr))

    core = PetCore(quiet=quiet)

    # =============================================================
    #  v1.4：AI 聊天窗口（PyQt6 原生控件）
    # =============================================================
    chat = None

    class ChatWindow(QWidget):
        def __init__(self):
            super().__init__()
            self.setWindowFlags(Qt.WindowType.Window
                                | Qt.WindowType.Tool
                                | Qt.WindowType.WindowStaysOnTopHint)
            # v1.6.4：应用失活时 Tool 窗口默认会集体隐藏——桌宠类应用必须常显
            self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, True)
            self.setWindowTitle(core.chat_title())
            self.resize(348, 384)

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
            # v1.6.4：关窗改为隐藏，聊天记录不丢；随应用退出才真正销毁
            self.hide()
            e.ignore()

    def open_chat(welcome=True):
        nonlocal chat
        if chat is not None and chat.isVisible():
            chat.raise_()
            chat.activateWindow()
            chat.input.setFocus()
            return
        chat = ChatWindow()
        if welcome:
            for line in core.welcome_lines():
                chat.append(line)
        # 位置：优先放在猫的正上方，越界就往屏幕里收
        geo = screen.availableGeometry()
        x = win.x() + win.width() // 2 - chat.width() // 2
        y = win.y() - chat.height() - 12
        x = max(geo.x() + 8, min(x, geo.x() + geo.width() - chat.width() - 8))
        y = max(geo.y() + 8, min(y, geo.y() + geo.height() - chat.height() - 8))
        chat.move(x, y)
        chat.show()
        chat.raise_()
        chat.activateWindow()
        chat.input.setFocus()

    core.on_chat_log = lambda text: (chat.append(text)
                                     if chat is not None and chat.isVisible()
                                     else None)

    def toggle_counsel():
        core.toggle_counsel()
        if chat is not None and chat.isVisible():
            chat.setWindowTitle(core.chat_title())

    def toggle_search():
        core.toggle_search()
        if chat is not None and chat.isVisible():
            chat.setWindowTitle(core.chat_title())

    def toggle_study():
        core.toggle_study()
        if chat is not None and chat.isVisible():
            chat.setWindowTitle(core.chat_title())

    def toggle_social():
        core.toggle_social()
        if chat is not None and chat.isVisible():
            chat.setWindowTitle(core.chat_title())

    def append_lines(lines):
        open_chat(welcome=False)
        if chat is not None:
            for line in lines:
                chat.append(line)

    # =============================================================
    #  v1.5：画礼物 / 礼物舱 / 串门（Qt 窗口）
    # =============================================================
    draw_win = None
    gallery_win = None

    class DrawWindow(QWidget):
        def __init__(self):
            super().__init__()
            self.setWindowFlags(Qt.WindowType.Window
                                | Qt.WindowType.Tool
                                | Qt.WindowType.WindowStaysOnTopHint)
            self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, True)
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
                self._sending = False       # v1.6.4：送出完成，复位按钮
            img = pet_gift.compose_ui(self._canvas, self._sel, self._sending)
            qimg = QImage(img.tobytes("raw", "RGBA"), img.width, img.height,
                          img.width * 4, QImage.Format.Format_RGBA8888).copy()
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
                # v1.6.4：gift_busy 由 drain 在送出完成后复位，防并发送
                core.gift_busy = True
                self._sending = True
                self._redraw()
                res = pet_gift.classify(self._canvas)
                snap = self._canvas.img.copy()
                threading.Thread(target=core._gift_worker, args=(snap, res),
                                 daemon=True).start()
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
            self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, True)
            self.setWindowTitle("团子的礼物舱")
            self.setFixedSize(pet_gift.GAL_W, pet_gift.GAL_H)
            self._page = 0
            self._pix = None
            self._redraw()

        def _redraw(self):
            img, page, _pages = pet_gift.compose_gallery(core.gift_cabin,
                                                         self._page)
            self._page = page
            qimg = QImage(img.tobytes("raw", "RGBA"), img.width, img.height,
                          img.width * 4, QImage.Format.Format_RGBA8888).copy()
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
                                           e.position().y(), pet_gift.GAL_H)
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
            # v1.6.3：Esc 也能关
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

    def visit_peer(peer):
        # v1.6.2：全包异常——PyQt6 槽内异常会中止进程；
        # 并补上暗号好友分支（走 MQTT 而不是 TCP）。
        try:
            if core.away or core._visit_pending:
                return                      # v1.6.4：在途互斥
            core._visit_pending = True
            core._visit_target = str(peer.get("host", "邻居家"))
            if peer.get("mqtt"):
                core.nm.visit_mqtt(peer.get("mqtt_id"))
            else:
                core.nm.visit(str(peer.get("ip", "")))
            core.hint("去 %s 家啦！" % core._visit_target)
        except Exception:
            core._visit_pending = False
            try:
                core.hint("串门没走成…")
            except Exception:
                pass

    def go_home():
        core.nm.return_home()
        if core.away:
            core.away["phase"] = "back"

    # =============================================================
    #  v1.6.2：串门暗号输入窗（自制 QWidget，不用系统原生对话框）
    #  macOS 上给无边框 Tool 窗口挂原生 sheet 会崩溃；LSUIElement
    #  后台应用的原生对话框也可能拿不到键盘焦点。自制普通窗口
    #  彻底绕开这两条崩溃路径。
    # =============================================================
    room_dialog = None
    about_win = None          # v1.6.4：自制「关于」窗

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
            # v1.6.4：LSUIElement 下显示过程中请求焦点常被丢弃，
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
                room_dialog.edit.setText(core.net_room or "")  # v1.6.4：刷新内容
                room_dialog.raise_()
                room_dialog.activateWindow()
                room_dialog.edit.setFocus()
        except Exception:
            try:
                core.hint("暗号输入框没打开…")
            except Exception:
                pass

    class PetWindow(QWidget):
        def __init__(self):
            super().__init__()
            flags = (Qt.WindowType.FramelessWindowHint
                     | Qt.WindowType.Tool
                     | Qt.WindowType.WindowStaysOnTopHint)
            self.setWindowFlags(flags)
            # v1.6.4：应用失活时保持可见（桌宠本体切应用也不能消失）
            self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, True)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            self.setMouseTracking(True)

            self.logical_w = int(round(core.win_w / S))
            self.logical_h = int(round(core.win_h / S))
            self.setFixedSize(self.logical_w, self.logical_h)

            # 初始位置：右下角（或上次存档位置）
            geo = screen.availableGeometry()
            def_x = geo.x() + geo.width() - self.logical_w - 40
            def_y = geo.y() + geo.height() - self.logical_h - 6
            try:
                x = int(core.state.get("x", def_x))
                y = int(core.state.get("y", def_y))
            except Exception:
                x, y = def_x, def_y
            x = max(geo.x() - self.logical_w // 3,
                    min(x, geo.x() + geo.width() - self.logical_w // 2))
            y = max(geo.y() - self.logical_h // 3,
                    min(y, geo.y() + geo.height() - self.logical_h // 3))
            self.move(x, y)

            self._press = None
            self._win0 = None
            self._moved = False
            self._pixmap = None

            self._timer = QTimer(self)
            self._timer.timeout.connect(self._on_tick)
            self._timer.start(max(15, int(1000 / CFG["fps"])))

        # ---------- 帧 ----------
        def _on_tick(self):
            # v1.6.4：槽内全包异常——PyQt6 槽内异常会 qFatal 中止进程
            try:
                core.tick()
                img = core.render()                       # PIL RGBA（物理像素）
            except Exception:
                if os.environ.get("DESKCAT_LOGFILE"):
                    try:
                        import traceback
                        with open(os.environ["DESKCAT_LOGFILE"], "a",
                                  encoding="utf-8") as f:
                            f.write("\n=== tick %s ===\n"
                                    % time.strftime("%H:%M:%S"))
                            traceback.print_exc(file=f)
                    except Exception:
                        pass
                return
            try:
                qimg = QImage(img.tobytes("raw", "RGBA"),
                              img.width, img.height, img.width * 4,
                              QImage.Format.Format_RGBA8888).copy()
                pm = QPixmap.fromImage(qimg)
                pm.setDevicePixelRatio(S)
                self._pixmap = pm
                self.update()
            except Exception:
                pass

        def paintEvent(self, event):
            if self._pixmap is not None:
                p = QPainter(self)
                p.drawPixmap(0, 0, self._pixmap)
                p.end()

        # ---------- 鼠标 ----------
        def mousePressEvent(self, e):
            if e.button() == Qt.MouseButton.LeftButton:
                self._press = e.globalPosition().toPoint()
                self._win0 = self.pos()
                self._moved = False
                core.drag_start(self._press.x(), self._press.y())

        def mouseMoveEvent(self, e):
            if self._press is not None:
                gp = e.globalPosition().toPoint()
                dx, dy = gp.x() - self._press.x(), gp.y() - self._press.y()
                if not self._moved and abs(dx) + abs(dy) > 4:
                    self._moved = True
                if self._moved:
                    self.move(self._win0.x() + dx, self._win0.y() + dy)
                    core.drag_sample(gp.x(), gp.y())

        def mouseReleaseEvent(self, e):
            if e.button() == Qt.MouseButton.LeftButton and self._press is not None:
                moved = self._moved
                self._press = None
                self._moved = False
                core.last_interact = time.time()
                if moved:
                    core.save_state(self.x(), self.y())
                    core.drag_end()
                else:
                    core.clicked()

        def enterEvent(self, e):
            core.hover = True

        def leaveEvent(self, e):
            core.hover = False

        # ---------- 右键菜单 ----------
        def _build_menu(self):
            m = QMenu(self)
            if core.away:
                # —— v1.5：出门在外时的精简菜单 ——
                act_home = QAction("回家", m)
                act_home.triggered.connect(go_home)
                m.addAction(act_home)
                m.addSeparator()

                act_sound = QAction("提示音", m)
                act_sound.setCheckable(True)
                act_sound.setChecked(not core.muted)

                def toggle_sound_away():
                    core.muted = not core.muted
                    core.save_state()
                    if not core.muted:
                        QApplication.beep()

                act_sound.triggered.connect(toggle_sound_away)
                m.addAction(act_sound)

                act_quit = QAction("退出", m)
                act_quit.triggered.connect(app.quit)
                m.addAction(act_quit)
                return m

            hungry = core.satiety < CFG["hungry_threshold"]

            act_feed = QAction("喂食  (+%d 饱食度)" % CFG["feed_value"], m)
            act_feed.triggered.connect(core.feed)
            m.addAction(act_feed)

            act_play = QAction("逗一逗", m)
            act_play.triggered.connect(core.play)
            m.addAction(act_play)

            act_pet = QAction("摸一摸", m)
            act_pet.triggered.connect(core.pet)
            m.addAction(act_pet)

            # —— v1.4：AI 聊天 / 心理辅导 / 心情日记 ——
            act_chat = QAction("和团子聊天（AI）", m)
            act_chat.triggered.connect(lambda: open_chat())
            m.addAction(act_chat)

            act_counsel = QAction("心理辅导模式", m)
            act_counsel.setCheckable(True)
            act_counsel.setChecked(core.ai_mode == "counsel")
            act_counsel.triggered.connect(toggle_counsel)
            m.addAction(act_counsel)

            # —— v1.7.x：学习 / 社交 / 搜索模式 ——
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

            act_search = QAction("搜索模式", m)
            act_search.setCheckable(True)
            act_search.setChecked(core.search_mode)
            act_search.triggered.connect(toggle_search)
            m.addAction(act_search)

            pomo_label = "学习番茄钟：开"
            if core.pomo_kind == "focus":
                left = max(0, int(core.pomo_end - time.time()))
                pomo_label = "学习番茄钟：专注 %d:%02d" % (left // 60, left % 60)
            elif core.pomo_kind == "break":
                left = max(0, int(core.pomo_end - time.time()))
                pomo_label = "学习番茄钟：休息 %d:%02d" % (left // 60, left % 60)
            act_pomo = QAction(pomo_label, m)
            act_pomo.setCheckable(True)
            act_pomo.setChecked(bool(core.pomo_kind))
            act_pomo.triggered.connect(core.toggle_pomodoro)
            m.addAction(act_pomo)

            act_social_tip = QAction("社交小练习", m)
            act_social_tip.triggered.connect(core.social_tip)
            m.addAction(act_social_tip)

            act_journal = QAction("看心情日记", m)

            def show_journal():
                open_chat()
                if chat is not None:
                    for line in core.journal_lines(20):
                        chat.append(line)

            act_journal.triggered.connect(show_journal)
            m.addAction(act_journal)

            act_mood_report = QAction("本周心情报告", m)

            def show_mood_report():
                append_lines(core.mood_report_lines())

            act_mood_report.triggered.connect(show_mood_report)
            m.addAction(act_mood_report)

            act_study_note = QAction("我的学习笔记", m)

            def show_study_notes():
                append_lines(core.study_note_lines(12))

            act_study_note.triggered.connect(show_study_notes)
            m.addAction(act_study_note)

            if core.study_notes:
                act_study_clear = QAction("清空学习笔记", m)
                act_study_clear.triggered.connect(core.clear_study_notes)
                m.addAction(act_study_clear)

            act_social_note = QAction("我的社交笔记", m)

            def show_social_notes():
                append_lines(core.social_note_lines(12))

            act_social_note.triggered.connect(show_social_notes)
            m.addAction(act_social_note)

            if core.social_notes:
                act_social_clear = QAction("清空社交笔记", m)
                act_social_clear.triggered.connect(core.clear_social_notes)
                m.addAction(act_social_clear)

            if core.ai_key:
                act_fkey = QAction("忘记 AI Key", m)
                act_fkey.triggered.connect(core.forget_key)
                m.addAction(act_fkey)
            m.addSeparator()

            # —— v1.5：礼物 + 串门 ——
            act_draw = QAction("给团子画礼物", m)
            act_draw.triggered.connect(open_draw)
            m.addAction(act_draw)

            act_gallery = QAction("团子的礼物舱", m)
            act_gallery.triggered.connect(open_gallery)
            m.addAction(act_gallery)

            sub = QMenu("串门", m)
            for p in core.net_peers[:12]:
                label = "%s（%s）" % (p.get("host", ""),
                                     "暗号好友" if p.get("mqtt")
                                     else p.get("ip", ""))
                act_p = QAction(label, sub)
                act_p.triggered.connect(
                    lambda checked=False, pp=p: visit_peer(pp))
                sub.addAction(act_p)
            if not core.net_peers:
                act_none = QAction("（还没发现邻居…）", sub)
                act_none.setEnabled(False)
                sub.addAction(act_none)
            sub.addSeparator()

            # —— v1.6：跨城市串门暗号 ——
            room_label = ("串门暗号：%s" % core.net_room) if core.net_room \
                else "设置串门暗号…（跨城市串门）"
            act_room = QAction(room_label, sub)

            def set_room():
                # v1.6.2：改用自制输入窗，绕开 macOS 原生对话框的崩溃路径
                try:
                    open_room_dialog()
                except Exception:
                    try:
                        core.hint("暗号输入框没打开…")
                    except Exception:
                        pass

            act_room.triggered.connect(set_room)
            sub.addAction(act_room)
            if core.net_room:
                act_room_off = QAction("退出暗号房间", sub)

                def leave_room_safe():
                    try:
                        core.leave_room()
                    except Exception:
                        pass

                act_room_off.triggered.connect(leave_room_safe)
                sub.addAction(act_room_off)
            sub.addSeparator()
            act_refresh = QAction("刷新邻居列表", sub)
            act_refresh.triggered.connect(lambda: core.hint("正在找邻居…"))
            sub.addAction(act_refresh)
            act_allow = QAction("允许串门", sub)
            act_allow.setCheckable(True)
            act_allow.setChecked(core.allow_visit)

            def toggle_allow():
                try:
                    core.allow_visit = not core.allow_visit
                    core.nm.set_allow(core.allow_visit)
                    core.save_state()
                    core.hint("串门：开" if core.allow_visit else "串门：关")
                except Exception:
                    pass

            act_allow.triggered.connect(toggle_allow)
            sub.addAction(act_allow)
            m.addMenu(sub)

            if core.guest:
                act_send = QAction("送客", m)
                act_send.triggered.connect(core.nm.send_guest_away)
                m.addAction(act_send)
            m.addSeparator()

            info = QAction("饱食度：%d / 100%s" % (
                int(core.satiety), "（饿坏了）" if hungry else ""), m)
            info.setEnabled(False)
            m.addAction(info)

            mood_info = QAction("心情：%s" % core.mood, m)
            mood_info.setEnabled(False)
            m.addAction(mood_info)

            # —— v1.7.6：皮肤子菜单 ——
            skin_menu = QMenu("皮肤", m)
            for name, _rgb in SKIN_OPTIONS:
                act_skin = QAction(name, skin_menu)
                act_skin.setCheckable(True)
                act_skin.setChecked(core.skin == name)

                def apply_skin(checked=False, n=name):
                    core.set_skin(n)

                act_skin.triggered.connect(apply_skin)
                skin_menu.addAction(act_skin)
            m.addMenu(skin_menu)
            m.addSeparator()

            act_sound = QAction("提示音", m)
            act_sound.setCheckable(True)
            act_sound.setChecked(not core.muted)

            def toggle_sound():
                core.muted = not core.muted
                core.save_state()
                if not core.muted:
                    QApplication.beep()

            act_sound.triggered.connect(toggle_sound)
            m.addAction(act_sound)

            act_top = QAction("总在最前", m)
            act_top.setCheckable(True)
            act_top.setChecked(core.topmost)

            def toggle_top():
                # v1.6.4：改 flags 会重建原生窗口，记录位置并在 show 后恢复
                pos = self.pos()
                core.topmost = not core.topmost
                flags = self.windowFlags()
                if core.topmost:
                    flags |= Qt.WindowType.WindowStaysOnTopHint
                else:
                    flags &= ~Qt.WindowType.WindowStaysOnTopHint
                self.setWindowFlags(flags)
                self.show()
                self.move(pos)
                core.save_state()

            act_top.triggered.connect(toggle_top)
            m.addAction(act_top)
            m.addSeparator()

            act_ledger = QAction("团子的小账本", m)

            def show_ledger():
                append_lines(core.ledger_lines())

            act_ledger.triggered.connect(show_ledger)
            m.addAction(act_ledger)

            act_reset = QAction("重置饱食度", m)
            act_reset.triggered.connect(core.reset_satiety)
            m.addAction(act_reset)

            def show_about():
                # v1.6.4：自制置顶非模态「关于」窗——QMessageBox 会被
                # 置顶桌宠压在下面且阻塞全应用输入，表现为假死
                nonlocal about_win
                try:
                    if about_win is None or not about_win.isVisible():
                        about_win = QWidget()
                        about_win.setWindowFlags(
                            Qt.WindowType.Window
                            | Qt.WindowType.WindowStaysOnTopHint)
                        about_win.setWindowTitle("关于团子")
                        layout = QVBoxLayout(about_win)
                        layout.setContentsMargins(14, 12, 14, 12)
                        label = QLabel(
                            "团子 · 桌面小猫  v1.7.6\n\n"
                            "一只从表情包里掉出来、赖在你桌面上不走的糯米团子小猫。\n\n"
                            "性格：呆萌 · 黏人 · 小傲娇 · 容易满足\n"
                            "喜欢：被点、被喂、被溜达、陪你聊天\n"
                            "讨厌：饿肚子、被冷落\n\n"
                            "当前心情：%s\n"
                            "饱食度：%d / 100\n\n"
                            "「和团子聊天」接的是 DeepSeek API\n"
                            "「心理辅导模式」可让我当你的情绪陪伴者\n"
                            "「学习模式」讲概念 / 出题 / 做计划 + 番茄钟\n"
                            "「社交模式」陪你和同学/人相处、看懂人性\n"
                            "「搜索模式」让我联网查资料\n\n"
                            "AI 辅导不能替代专业心理咨询；\n"
                            "遇到严重困扰请拨打全国心理援助热线 12356"
                            % (core.mood, int(core.satiety)), about_win)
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
                            geo.y() + (geo.height() - about_win.height()) // 2
                            - 40)
                        about_win.show()
                        about_win.raise_()
                        about_win.activateWindow()
                    else:
                        about_win.raise_()
                        about_win.activateWindow()
                except Exception:
                    pass

            act_about = QAction("关于团子", m)
            act_about.triggered.connect(show_about)
            m.addAction(act_about)

            act_quit = QAction("退出", m)
            act_quit.triggered.connect(app.quit)
            m.addAction(act_quit)
            return m

        def contextMenuEvent(self, e):
            self._build_menu().exec(QCursor.pos())

        def closeEvent(self, e):
            core.save_state(self.x(), self.y())
            super().closeEvent(e)

    # ---------- 提示音 ----------
    def beep(kind: str):
        # macOS 系统提示音；用节奏区分种类
        if kind == "fanfare":
            QApplication.beep()
            QTimer.singleShot(120, QApplication.beep)
            QTimer.singleShot(260, QApplication.beep)
        elif kind in ("feed", "scare"):
            QApplication.beep()
            QTimer.singleShot(140, QApplication.beep)
        else:
            QApplication.beep()

    core.on_beep = beep
    core.on_quit = app.quit

    # v1.6.4：退出前停止网络层（发 gone 道别 + 关端口），别让好友干等 TTL
    app.aboutToQuit.connect(lambda: core.nm.stop())

    win = PetWindow()
    app.aboutToQuit.connect(lambda: core.save_state(win.x(), win.y()))
    win.show()

    if uitest:
        out = os.path.join(_resource_dir(), "tools")
        os.makedirs(out, exist_ok=True)

        def shot(name):
            win.grab().save(os.path.join(out, name))

        def set_hover(v):
            core.hover = v

        def set_hungry(v):
            core.satiety = v

        def test_menu():
            """把菜单建出来并逐个触发，确认每个菜单项都不会抛异常。"""
            m = win._build_menu()
            triggered = 0
            for a in m.actions():
                t = a.text()
                if not t or t == "退出":
                    continue
                if t.startswith("饱食度："):
                    print("  menu info: %s (enabled=%s)" % (t, a.isEnabled()))
                    continue
                a.trigger()
                triggered += 1
            m.deleteLater()
            print("  menu items triggered:", triggered)

        QTimer.singleShot(500, test_menu)
        QTimer.singleShot(700, lambda: set_hungry(60.0))
        QTimer.singleShot(900, lambda: set_hover(True))
        QTimer.singleShot(1060, lambda: shot("uitest_hover.png"))
        QTimer.singleShot(1100, lambda: set_hover(False))
        QTimer.singleShot(1300, core.jump)
        QTimer.singleShot(1450, lambda: shot("uitest_jump.png"))
        QTimer.singleShot(2100, lambda: set_hungry(18.0))
        QTimer.singleShot(2400, lambda: shot("uitest_hungry.png"))
        QTimer.singleShot(2900, app.quit)

    # v1.4 调试钩子：DESKCAT_CHATTEST=1 时自动开聊天窗并试发一条消息，
    # 最后把聊天窗内容写到 tools/uitest_chat.txt 供检查。
    if os.environ.get("DESKCAT_CHATTEST"):
        out = os.path.join(_resource_dir(), "tools")
        os.makedirs(out, exist_ok=True)

        QTimer.singleShot(1000, lambda: open_chat())
        QTimer.singleShot(2500, lambda: core.send_chat("喵～ 在吗"))

        def _dump_chat():
            if chat is not None:
                try:
                    with open(os.path.join(out, "uitest_chat.txt"),
                              "w", encoding="utf-8") as f:
                        f.write(chat.log.toPlainText())
                except Exception:
                    pass

        QTimer.singleShot(9000, _dump_chat)
        QTimer.singleShot(9500, app.quit)

    # v1.6.2 调试钩子：DESKCAT_ROOMDLG=1 时自动打开暗号输入窗并提交
    if os.environ.get("DESKCAT_ROOMDLG"):
        def _roomdlg_test():
            try:
                open_room_dialog()
                if room_dialog is not None:
                    room_dialog.edit.setText(
                        os.environ.get("DESKCAT_ROOM", "TZTEST8899"))
                    room_dialog._submit()
            except Exception:
                pass

        QTimer.singleShot(1500, _roomdlg_test)
        QTimer.singleShot(5000, app.quit)

    code = app.exec()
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
    core = PetCore(quiet=True)
    out = os.path.join(_resource_dir(), "tools")
    os.makedirs(out, exist_ok=True)

    f1 = core.render()
    f1.save(os.path.join(out, "mac_test_normal.png"))

    core.satiety = 20.0                      # 饥饿 → 应变红
    f2 = core.render()
    f2.save(os.path.join(out, "mac_test_hungry.png"))

    core.satiety = 90.0
    core.jump()
    for _ in range(8):                       # 模拟物理推进到半空
        core.tick()
        core._last_t -= 0.03
    f3 = core.render()
    f3.save(os.path.join(out, "mac_test_jump.png"))

    core.hint("右键点我，可以喂食哦")
    f4 = core.render()
    f4.save(os.path.join(out, "mac_test_hint.png"))

    core._chat_bubble("喵～ 这是 AI 回复气泡测试", 10.0)   # v1.4：气泡渲染
    f5 = core.render()
    f5.save(os.path.join(out, "mac_test_bubble.png"))

    print("selftest OK ->",
          f1.size, "hungry/jump/hint/bubble frames saved to", out)


def main():
    logfile = os.environ.get("DESKCAT_LOGFILE")
    if logfile:
        def _hook(t, v, tb):
            import traceback as _tb
            try:
                with open(logfile, "a", encoding="utf-8") as f:
                    f.write("\n=== uncaught %s ===\n" % time.strftime("%H:%M:%S"))
                    f.write("".join(_tb.format_exception(t, v, tb)))
            except Exception:
                pass
        sys.excepthook = _hook

    if "--reset" in sys.argv:
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
            with open(STATE_FILE, "w", encoding="utf-8") as f:
                json.dump({"satiety": 100, "saved_at": time.time()}, f)
            if len(sys.argv) == 2:
                return
        except Exception:
            pass

    if "--selftest" in sys.argv:
        selftest()
        return

    sys.exit(run_qt(quiet="--quiet" in sys.argv, uitest="--uitest" in sys.argv))


# =============================================================
#  内置图片（base64，单文件也能跑）
# =============================================================
_EMBEDDED_PNG = "iVBORw0KGgoAAAANSUhEUgAAAMgAAADICAYAAACtWK6eAABcgklEQVR4nO29aXMcV3I2emrtFWiAIAAuoiRq4QWl8Xg4tiPeiLH9yfLfuD/RXxyOa5HyvKPZPNKIFCmJAEGKK0ASILYGeu9abjyZJ6tOFRogKUpiN6dS09NEL9XV1SdPbk8+qVQhhRRSSCGFFFJIIYUUUkghhRRSSCGFFFJIIYUUUkghhRRSSCGFFFJIIYUUUkghhRRSSCGFFFJIIYUUUkghhRRSSCGFFFJIIYUUUkghhRRSSCGFFFJIIYVMoNj6NlkyeWdcyNiKZStlO2/WMrNe9wkUMsFi5f60lHJdvh/0+THPLakwipVSkbKgQfhXFKo4DtUkSKEghfz4qyfO/uk4Pt2H4UBZlqMsaJCKVBzHdBtncV/3CRQywRKPUBQ8ZkEplLIti6zH1HSZntrfH6g4gmLgL1gTS1lWxG8bU0UpFKSQV5eY7+BBeZ6rXM9WpbKnPNdTb507szQ/Pz+rYls9e/bszxtPt9XBQVu1Wh16T0Tu1/jKxCvIq4Z/0Sse/3nvV6/5+M5LeNGWjR3dUlEYqTDnJ9lYLC67R4ghhiE/X6t4qlQqkQWYmZnBv5dmZhsLp07Nz8zM1qtzc7OLjUbjjOuW4l6v//fLN+/c/OMf/vfzYW+ohsPhK3+/n1omXkEK+fE2DCx+23b4RoF0TI9HUUQLeRCEqlr2yUrUXFfZtlJzJxtLZ86eXjhz+vRMqVSqTk9PL1ZrlfMzM1OL1ZpfrVTLM+VyedZz/TiOnAeDQTj78MHjwcH+6v/2JZIfY3En5yePfqIl9LLHHY+UJQe66flbNi9mfZfIy/j2sAxhGFIWynGgKDZZDSiM49jKtlx18uTJpRNzcwtnz56dmZurV0/MVxanG9XzUAylVNVz3RnbUQue5yw5rq2iaKjCqKXsqKYq5cYv5+fnnszPn5jG45MgY6cg+OF/2oAt+gmU7ueS9HzlEtXr1czzg352Vw6Dl7uWcydnlOe6yi+5FEPUp6aWarXqwszMzEy9Xq++d/69xWqtfL7RaCzW6qWq4/VnYtVfiON4KYwiFQy7qj8IVLcXqCgKlFdyVbfTU75XV43paLnf73Zsx+oGYahsy1ZRPN6/gTtuioEb7462VpT0B0YQ6FriK+O19GjyfgSClg768BpIFLKrIDtuRHey+1pK6lqjlBIP4Zb9CY/+QaF2sf6cF1XyyIgVHLgt+m04zziOlI1rEsV83tjZlVLlcpkUA/cLCwtL09PTC+VyeTpWodrb3dvv9Xqb7c7BSq/XU/V6XQVBoIZBQNeCr1VqBcMwoONUq7WlcqW8MNOYalQqFXdqasouV3zkZxcWFk6eP3N2YdHz3arnuTNxHC4oFS8Ng6Ya9gcqCIcqGMJSRCoMAhWG+PeQXLPS0FPVWl2VvJLq9Tqbzf2de4/X15/ZdqxCZLDGO0YfHwUxFxT+bdsW7WC1ek2VSp6q1fi+UnKU0qlBLj45CgsBWZFup6v29w7o/dg5JUECXUn8abpjNwIiigM34vA5ca7eesEfkRVq9IuxJvFRtCZECQSAobM/cGtOL55KnoPMNBr8NylItFQtlRfqU7XGiROzXr1eLZ06dWqhXq+fr9Xq83CRNjefPhsMB/f6/e6l4TAYDAeDOAgDNRxi4QaZ84MLVSqVrHK54pdKpQXf986fODGz4JdKfqXs247ruFEUNKAQXkktOXagwqivBgMoxUCFQahwbAT1URyQIodRSJaD4pY4UF7kKMd26O9Wq/vswf1Hj7d3tlfUhMjYKIgpU1NT6tSpU2pubu7/LC4uzpVKJb9Wq1hQkHKiILyE4CMfHByonZ1m3G61gt2t3eYwCDZ7vd4KsiRPHj+l12FhRHGsnNiie1koYuGhDCyp+8UWLV3QzxPTtvgl+O+u8jxP+b5PmR7cn2jMmG9Zclx3wXWchuf7rus41rtvv8PH0go8O0OvtyIrot28Xi2fL5crC1PT1VK5XPZq1VrD9byFUslbgpKdnJ9eieN4M4yCZhgGwWAwiKEc2OHxvfEaczOI49iyLMt1HBuauKBUtIRNA/GDY6OOgayVRZYhiEM1GPbUMOiTUuD60L+ptqGvZxyS2wRlgckLgkjZlq+iUC039/bX7917sLm9vUfHjOVLjrGMpYIsLCyoX/3qV//ngw8++Jdzb5/9GK62ZcWWY4XKdmBd4iQohavV7/ZUp92Le73uoNXqbg66vXutVutSr9cb3L17H79DHMdxEIWqGYXxZhBHWET0/v1mK/fpqYKwIoXKiiLDaqWLd5TAffHLvqrV6kvlcnnh5MmTjXK57NZqNataKlMqVPt4vmVbC57rnccC933P92zXOnFidtTnWEpFWNkNz3FoEcOd4WcCZcUhLWAV2WqqXsYCX8J1gcBqkIIEQxUECMKD5KAh0rkhngtVnLEukQolhrbYRcV1gCuFTQcVcbLS2HQiPBeR5TBdZCghbUqhrWzbVcOBWmu3uqs723uf0w8SQUnFhR7fOGQsFQSm/8yZM3O/+tUvLzpW/P/SBcQCpcWAHxW72IB2r2DYV44dq6kpR01N1dXJuamVKAg3h8Mh7aBvnZ2PY4t+hYFS9ubBQftepNSlOI4HegOlz8SPzEUriX1kV4w4rhmhIGZ843qethae5XgeuSye553H/dT0tD89PW2hsuzx7m3pa9+I43gBlsRG6RlPJG6hldQiUH2OyBXEgsz6/K5lq9ixlBd5yvI8yjTBp+SFi9djN2cFiEhJhnp350yV7zrKc2y98HFt2UUaBkNyoegaWGwRIqXdKcQaUagCbTkEV8WfFyrP81XJL6lyqaoq1apyrZLa2H62+s3X393e3t5Vg0FEihMrR9kqi8kaN1UZOwXBj4YL3el0rH6/71fLbqIcrChB+jcURgUqtvRFjm0s76XICpboOTtUJ+enKGDn3S5amZmtbsZx3AxVHFiWFdsI7FH8QnyAnc9yMj+VLQG9oSD0URbvwFAeckl8T7mOo2ZmZyzHcV2/XGo4rrMQR/ESLTraTXGeOZCeXqwwCFjwOJ7sxnwCOrkgL0emCLv+MFAxjqtsFXmu9vsRI7js8+v4SeIEvF7iheQ7IBZj85ooRLL49evjZPHzOYUhKx0+ixQC8Z1sILiWCjGHq1y3pBzXV2EQqY3dZ5/euXP35pMnm5fbLcQu9tgpwsQoCPz2/f199fTp4/2NjSdb5989uwKXgpeIvomyqIBcLPzUtJPRnosfHPdDrUg6/WORW7akrHiJ9mJxBaRABuW0beW4/LiA6pCK5L/F39GIVDg9WGxRRBbPoSAbl1PcMU4guKgfqEj1en01RHAbZBXE0oogx2+12OVLPtPWn2/DLYkTlwkLGp/vIyUb+ir0PBXF/iEFoYAaWSzEINotSxITIR8br8NrcKPFH0Z0/CBI3S5REDLHZE1EcfQXifm6uF6Jbp7rU7q41w2ur69vLN9avrP64P4anX8Uu2NTT5o4Ben3+2p7e1utr69vPnn65O75d89uIHtDLk8UKMsRJcHeiYXKqUL5AbG187+RtQlpYeQzZLAm9G8oFGVbdJGNXKUSKQp8aCxwLH5YlTSwTX9YuBN4L97nhB6laT2/zsrBezst1H6/p9qdtur1uqrX7SlLLyZxXeifcIt04MtZPK0YLu5xPnay4MMhXCxYi1ANbUcFQUnDPUKtIF6iDO12O1n8+CyHCn92Yq1FQUSB2MWKUmWJNJgQSqGVTp88/w7awsm1cR2XbrgWjuPf3N7eunZrZfXL77+/f6XThXIkV09NgoydgtCOHsdq8+nGysP7D36xON949uGF8/R4Pxgqh34XFCfYemCHD60hPQ/kKJl+HTfA7yZjjt2enuMfmBY2/fCpcpDi4JEgpAWEjBOCy9hyVaiC1HLAxaC0Jj4lu/tDwkFItYcoVCr0I+U5rup3B6rb6qput0sLHG4dHQsKol0YxjjBInHQK3FOvQaFC+nc2GVCAI0blAELVKnQCtUgHpLi4RZEnFmCpWk29xSKcohZYL2QIUTdA5VxWfw4Dr5X6grG7AnGlrIircxQ2lipIIZlNGtP0BFYXoeUdHZuPsmU7e0eXPvu21u/u/v9w2utVlfhsFmHcfxl7BREdqtW60Ctra1tvvf+2fUzncXlmenqRWvIgSqEklj6d4RINoUVgFO6aepWYgjcYlIaLO9RQosFx+j1lON4yraRpnQoU4TVCOsj9QQp4KVuCM6vSf9GfZsWlBqqbge1A/j/SgX9IPt5ylQQZKJ0JshhC4IUNqwL3CZ8GOIYFP0kbYu4J1HQ2CbXBooBS4zzhFJCMTiLFVBanG9lWsRQWNkw8DpuZsJ3zF4fKd6aNSX87TgWB/u+r8plruojDhkOwyu7u/tfLi/fuvbs2c7NAVIiiaRp+nGX8VQQBQVpQUE+f3D/zC8++OC9j+ZPzFwcuvCzeYFFgCmQ64Efy2MrQb4W/4DsbpFdOfazOFvM7gsrFAebsc4EWTZ2c3Gr4J5BCbnPAR+B3LF8ngSx9LlIGNRtCqRJKZBTiJEtMhcGjiVxAXZ041h6gQoaN4HgUF2C4wQ6I6pVIGHA3Xz9PscmwZAVCYpJCkJBd0h/d7sDCqLLZQT3qGkoFYRws4zkgL4mlmEdqWNQu2fJ9XNs5XtQjjLdkMJFRi4ahKsry8vLz55tX0fWit6fA/pMgoylgkDwO7UODtTjx49v72zvrM6dmP4E6cMhUo+ZSwy3Ijq06EPx83GvMyzkUum4QXx/3vVT68OvQ/UcOCHZLYcalKJdEkq3In7gIB2KyQEtdnil2qqtz4y76cSN47Qwxx2JEuvsGBqHoFz8eECWib5H5pvy9zFjJrI4SUoXMVVMioAgm4J5XSSEZRRlxN9AHyDWYqvBEJHRcJs4SRjg81B/glKKAO1QrpTJvUJ77SAYqn5v+PnW1tbqnTt3Hw0HuWB+wmRsFQQC8//o0aPL9x/cv3Du7bOXSyXvE04jYof36DVxgIqWg6VPSxiLCzEML3NXRfFQY7RQB9D+O1ax8eNnFkYC8Q74fch+6UwWPQ0oONQFhTAUKaOBipGZwv+QLYqGatgPVNBnywGoCIJWLORgMFCu5ajIQuqVFUzSy/yZXFOQ04E7B+WX86TdV5QDO7kE9GIJKTaLVdAfqM5Bm9wzWBS4YYTOdTzl2b5ybQ/1P4qNyGCGvCGItconNSwF2A8nC6AcuP6e79O95fKxXXJHbTU11VCtVrt58+bK5tbW1jLql0NddGQnbbSMq8M1tgpC7ksY0o/88MHa6tr5tVXn3XOfAItlxZ6KCBd0+H1YKPmHpXaAPL9ktZJFaVgfZK04xmH14pUq7XJq9OLRx5GqtMYDKvG5y75kmDgukmzU81y/518f4zyM+AuBNjYWynYZVXOGrjP0hZUliz3LulIpcNSmjJ6t3wPaEq6SCwwesRKBLKEsuuHKtu1AF2ZJOahMoiZTxlZBIAAcNptdsiJra48vLCyevFzxpz+hADZ2lQOrYLPbAvOPajOheMPRykE/OLI3Op3Kku5pGRcrKRgKjiu3u9qHF5YsUBEoSafDraXcT5FWx/n1yLAd3lMzi/UllxYjd9Oax3HHPup5U/FdWB/UWnxWAlIQx6EaB+5JQWBBKK0LnBw7gnw54olWDjXu8RJbEUVW5MGDh6vrj9ZWkZ0RrA8HkvyDCgCRF7+GRqAByAhoJY/PcccIIjOJW5LHX5zsTLJnFAMM2f/HDo7ax2CI3fzncSKQrZLvy7UcbBqpi5gteo6WJOawbVICVhJWAoLUGPemcuA+f/xJVo6xtCCjltH6+paabdy/fP7dsxdOL85f9r3GJ4SPwmIkAB5gEhKUAlMUqlAvSqrcaiYNhB6kHFqp6PNsgfNmLUfSM0G7qdnZLY/zMVDTMG9xiN0b2KdIRUFAPn8wjJTrcKYpVIC98D2VOqG08llwvwgOz8E7QAJ4Dlk9ioXob23J9NlQ6gCxOn8tFdMu71CshHvbtZQNd8hzVaVSUZbj0ntDqojrTJh8Ppc1kl/C1i6U5QHuw8d06Zgu3/AZKNiKC2YjE5e+PzK4r/IxevSKVEI/l4y1BYGgMIj1sr29o+7dvb+6u7O7ur/fomoyskLYreFvi3IAziE+OP4NZTFhFBram1oHnZJlyd3HL2NB0iq4CadPnx/NAXWcXcmjhrWXd/T7KakgEBneyeHaAQLDu/3hHX6UyGssHVNkP0Ie5+uSf54tz6TbjTG2IHnBhghjsbvbVHfu3Ll85uzpC77vXrZOND5BsY8wQ2QxGKlK/0ZXGyyLweCXX5ySKk13rFQ5aHFgb9bdh+zGJe/MvD6T4SIleXlXylxkAgPB58IlRNIhiy5+seOZNygJgnMkC9gtPfoc88G69RxlyoupHDhfxPVsVfKKlL5mnGWsLQj/OBYVwBDwrj16qu7dvbu6vbu3CkAjCltcFNNulQ6+qfUzgZbwAhdrwc+bgbI8n11YLKkFoeq63NBARNAMtkTYtfGY3BLLk1imw0I1DLo/ao/Kv/dwHJF2Q8IyHD4ONz5xfMDZKLEgh89LqueyYEcd70XE4Q1DI0RTRZhUGVsLkqRPqWjHLijS9vfvP7p86vTihXLJu2zZtU+QXaLONFr8KNSliNN8xxrFIXEKa2eYuxTq+G+CdEg5BIpD6BQn8YF5ARm7JNUxHFWt1DVU3k5g4+iX4PhF33S/rW17dI5A+gJqIgsW5yxI47S4Sc9o1LKjXM/h1+mdeqoxS7EVfRdgp+h8oAj4vJgKeajD4DHEY7zwOf5IExx0Bbh7MtJBPbJVlqnoDGUXi5m4cICf0H8O/Ye45PTCKXd2dob4RqlcEwH1oL/JoW4zHaeMqSKNrYKYEkQci0D29vbU2trj1YW5E6soHJZ93sHpNz5mx4bQD5rsvPqHpkxP6k/TsXT9I1s/zFbeRaAIeJ/ve+n5AvSnM0lYoADv4cZvQHYr0vFACi15EWHOKtQduPaA5QlISeISGtcgtTJa+WLGWqGNNu3PT4Gaco/HGIL/w1YsoZLjqDEzM7swPT291NydnP7ziXOxDglikZ2BWnv0+PLW1s5yv9+/zKB3wA9t3vCl20//O8nwYGFg13WQgfGVg4KZzxB1gBIZmOgmN96B+f7YUzIWOJQEFWZgk/Bv3GSR0k0X2RATpI8b8YIOgPPxiFm4A94JsYSr06qkNCOKfgSRzwfY6PtA0kLfBM5+lJJaCZHc6OMdc00W5ufn3zs5d3KRqu2ERuDvGBNURdpsNVz+RYL6xGn7eWVyFETgF6FSe7st9XDt6erO9v4qjCB3XohVwN+Hvxq1xTo+uRtQAOC6AI/AjTrgHEAndCMPGnpGNvWMvlxp3BMlLpoI12K4mInkAccCqZLIudFxdB0Fwbn0Zpi7O30H7rOgmyiVvNf8rpmzRqQs50IJDL4hC0j4MMGV/QCJRmXmomgJdKPT09PzRi/kGANKJlhBOC2r2xMipSpVX+3sddT3d9cuP1rbXt7aPrhMmCvu/NBxhKssqvK6yY2thq/cUlm5flkpYLlsL1lsbDk89qN1TQMfyj5zmj7l+/Qm/yXvkaAdiF+KDdzkGLXaNGWTiODZ9VS1WlH12jQpJ1sqW7e56jiKYirQ5bTpWIhxEGN56NjzAF8BRsrVSQqGlWC3BwwE1gvFvXptitwvxClAEgPhy8DFFDBpWg9YCVgkuoaKz8l0XbH54yYbet6qiGtZLVUXPv7447Nvv/PORdvT0B3EUnbuhmMJoudFbj+zjL2CkOgsE9YZIV4jpQ72u2rt8cZqc6+92u+jyQlkBY6ysNApa5Pm/KEAZCn0PRYQ1wck8JSdHMH4q10SHIuUwPW4jwPQb928BIvAixcuGJSSG43S1C7HNObCNeOEhBxP3JUIrbw93VYLpkJ8npvQDFUqVXpOXCuxGkfVaszvIBX4lxWh/HE971/PnDp14fSZxbdmZuuMQKHLPN5p3clUEIgu6CG1ix8PGKe1tbXLa2try4N+cNnRFoD9eFgNwNxx73El2fU5RpE0rL7pwnoSu0hc8ENo+QV2bioJXCK4NoDI4MYNSjEpCrGgeH7iAskxqGMxTOEyx/n+7U6HjovX8ee6iXJAUUg5dYMVlOS4hIDASzhu0JuLBisy7CQFJEomK/P9DWVGjHTmzJkPP/744oWZ2Wn8FGkmC6yY+rqnJmQ8ZXIURAt+cCgCFvrW1pZaX3+62mw2CaNFVkTvsIgFsDtjB0ePNoR6zEcuNjvTNJW9N6ruZoVdWxqJG9IeD+45ESWR7Baq/OgP7/eGtKBhUSB8fpJazro9FLto90zS2HQNDEAketxxLFZMfF+umIuiEPQGCgKyB7T7EpxFd15qtC6hcZ0sbovdLPtwofB5mUKjd911vU/efvvsxTNnTn1yojHFsfiYpnMnLs2bFqxyFVhUmKmfI1L9XqwePnhwefHU3IVqrXJ5Znb6EygDuv6QmXfp68GVShVENqtsJZd7KyL4/+QOhUb1PM8AyAuWkb/pLy71EeoNwdyM6Zo6MTdHlgxu0N4uesMD1Wq3KROFeALuHiAwIlhYZhEzAUfp2AZ6gdgGt36npw4OOpRsgHuVpqdtVa1UyFp0Ozvk1qE7E+eA2AMWp1atqunpaVWj3vnwkAXJVOEtzmBxpOVyExhiroitCWG2JC6hS6AxaVr5ZmZmL3x88aMLmxtblzc2DhR+CsoHSF1JjbdMnAUh+hvDTeh0u2pzY2u12Ty4DbdEagIcW6SxCGepTHYSEcnwcBYKyiHQeCk2Zt2SbDejGStwlf0wJAQLBV13BH/R7g7t7GaaVSyQYZHEzRIRiMih4xubCFMXuQlMXXo/KA5JrAmjnPFveo2+idWgGO4VSuAxrKiGx6BWdfbs6Y/e/+D8vy8uNgxWk8mQiVGQxPXIuDOKCBG2trbW9vf3V6Mo/lyoekxfWehtREyYBuIBISuQCjh93g/8JU24BoRqFi67O9SXQv0p0i8+OPp7Goon3+VFCoqowwgc3de8wNRaqxupCNBJtEF8j9fKTQggTCIIK1eryZyrJs3Ln78p+N5vvfXWhfffex+u1i9d53DsMs4yMQpylGDxdLv95c2NrfVmswnWRLIacLU4dcuZqqOE6w1MbACewnymfhRaVYRrFnnUbvYIAhKUTBX3rKT1iEi3AEsvy4u7nml8IOeQBNWGJYCiyOsoWNefTcqq3Ss7aYry6V7Ezm0szzsv0xLCH2Sm91BVqqV/e+fdc//44Ycf/t3siQb18CcuLhA1Y1weGdsY5HmxiKzLTj8mJsaDg4Nn/X7/cRzHKzaRN2vLkSiH5OLT48Kdkhbc5HPgwul7+hvYJCPtCf+biRECZlEJQ7VHwMlAp2+9DL8uc+fqVlcbOC3mriLyuMiiBWuFlgLoGDeTNUTOifstuMBIfRz4Lo5FNZ1Bu62SDB5qLjkYCWINUP80m83kGuIzO23udGw0GolLRhV5MyaJNSmlMfMk4SWzmTCPGF4Y56MxYojjNHoB/LtIvQ+HamZ29u/e/+D803v3Hjzc2tj7PUI1F5dAjbeMvYK8iKB4NgyGG91u765SapPZzaEYWHXp67h2wLu1MJ2PKpQRb4ogZbU/nrhrKLppZvlAoWNQWx/syrrv20R+ZF07CWzTz5LXSMaI6UtZ5LworgBjIbJyOsbAR8BNQsBPSmYsfmJ61+2yse78IwgMzcPJClw+pDBI+anhiTNxoxC/eaFaCggf6JrpSrnQEcnXRIOWXcY5/P38/Pzq4qlTi/Pza+rJ092JYDqZGAVJcuzJA4ZdiGPV6w5WOp3eJRXbTaH4GZWSNJVDGNBNoYyNk7owxGEi2R1tQWwjPkn8+QBk2dhRS4ePOSpdqgWLl/x+dB9iYRsk2akFQc2E07fS6kqf7Xn0t1D4wHVDChlKA+WAQjCQ0k9uON+jri1/f0YLZP+2NB6Le1QAZjQRxbGhKGI+o4QRhb8PetoXFk4u/D8XPjhz/96DpWebuyuFgvwMgp+IZ+MNURNA1JuhLkzrGBrjRPT9+YKZ1DfyefpUORgYqF0sE/2qs18UV4RcNadFlbNcRwnFCXq3x2eYIi2r0hVIjIhGXIB/w3VjIrk0M4V/27pSj+dFqXB7noK8rMR5lhdtXSk7DVc0GionxI2Ue/HU6dPvLS4uLjzb3F7Z2WmqeAhXdXxlYizIi4lk5LPKQdQ+SaGNi25IBttYxVQ4kzI6noOOaNZzBOEuNxo5wD8ZixNvGYSYtcF1EupLoZJ8TK+rlMuqVq5kKs6YX7LXbDL5gU6tYrfmol6Fzhdpa/om9J506YgFSxC+mj8YSkGMhsTby3sDai2wJHi+WqvRlKp2q0U1kIqRkiaK14MDGuqD+o/lcr96/opaRsE70zGY9K+k6eckBrK5vRnPg6fLJVSDu3RqfuHa22ffavzp93/ONzjz+9R4yZuhIId6x6XSzezqnLI1A3Ge+kGLAgtb3AKiUUkOyv+P95LLZTGBATVcccAsaU5uLkqhGYCYSG0hb0GEAYTJ1nRMAUClZneHYgljPL9Xj2kYAWkn+IdhPTBAxxSz1gElEuiJ0hk0uIWvbkGiQxZV7umXAMAyAEcAKEqJsbg+PV2vTzfqaneHeYzHWd4MBUkk31ygY5GcJDl+BLHaelBgih/a1d2IeWK3hPw6G9fQTmmBIZGfpx4T6gUBcthnJTRqCESeoAncXLnhPLDY3Ug5BLNPz1Eaxcw6iAlNx/tCQ1HywhAcGtZJGTa8pqvTvXBL6TvkYpDM11YpSQMr7WhlysJjMD0k5JiMDDq6GYcq9gBvVo25+RMLcyfmlnZ3mmPfTDXxCsILKLEgPgZScoCt21SfszkKUFAq5rQIKWSBrvGMP3kNZXaS1lujfmFMgxLrgOYsLPyBXrSyoyYpVVgxTSZHXY3IeeqUtKlQtlEkkL4TUP8kATzer2srQY70jVLZ2kqwFamQlRpAMfRQnRetc5jCymoyUjKhNtEsYYinVhD8z3Vi5fg2jYUeYlyeV0Gn4fnpRh2j5woF+amFagNBgHz/0vz8/ILjOA3u4TaakEwKUYovsilW/TDP2yAWEbhmOm0adBNmFGJlJLcNE1/5Jn6/FNugJIRUjcEK2SQrAkAhYa4ch+aF0+c63MMCRbI9MBV6dHzUM1jEr9euSs7PT4nyuDtQLJW8Bo/BqojAlavXalRNn6rXuS9EE1YL0tfT+KnM9bVSC8vXBI39WasoA3doYFE40EiBPiETgOKtVmuqXK2pyAmUb8VLcTC89tZbbzW+vvYtWML4+MmvY3771y8Tb0FgxkteRdXrUwvlcvm84zgLMiLhpY4jwTSlankkG4qB5AppPikIU5eOTo9iEYqIu0McubA0ltJ1CA3dEMpOPZEJrhZDy92RMxFNBRHMlyxwKEIyJ8Vws/Av6emQNlsBMnoaC4bzE/cN7hgSC6a4mp2R08gRZanouEa/O7KCMkm3D8WgyV58D9eTeuh9bm3Gebuu61cqFdfzHNXX7O/jKhOvILAQyA7Nzs406rUaTYylx43KOJVEkrUsCy+pZCXH4t3TKOSRa+Xqhctj3gTX5SK7hbcicJd+DihPrhdeGpZg6XxfuhP5PZR+1X3sXgnQGAZXmucpOTlRPWGLpAQEJRcM9kLDpRJJYCa6XpO5djQejrl8kT3D9zxAo5fhdpX17A/EMJwsMI+dVRCcV7srI9/6PI/RAezd4m5Ox1eDQU+Vyp5Vr1etUtlTrfZhPNo4yeQrSBypcqWkpqZqXrlSKVEWhYepvdD7TVBeniiB/8HUmqwgWOjwt8VicC9HMvOP/hb2dhZyMxLgJAfk2LmFAJqHXfrKRUuwxk+lwlByOg1NIGcyoZhYrCRI1lbF7Hc33SiyaDqDJd2FZnwj/Rwivu2q+tSUqtdrWlG84xWk3TYsCGiGEP+gjgSiCXxPFDFLqlZhEOe4y/if4XMEeX5YEMdxS5VKyYujPmVe+HcH67t2NXQq1/Sd84hVCE21pQUNVkC08IoPznAOqcJjl0RW6OTJOTUMGglSVlK7qC8AA1XBjEFKB6N7MVatTo/bbZM+dw3L19B8fH5aa2B+Xj5Jna7GBCcseJyP46igz8zzwvlL2KgwVgMs0CCgzkLGnfEcQiQj8O9ut0cuFWaumwqDczVrHfVKTXV7PdXptCmWgItWqer6DpFPSHqXg/Nhr0/XzEdM5fkUrGNOSrvdIsxYpVTFe60oCKxhn2s+4ywTryCQUqm0VCqV4F415LFMdiZDwpYdnENt3rRjpuOWIcIqkr6HmUnEzYG/bXYFchqVoR2mBUmY5Y2YAjGJq9O5xwtn4/QXIj8LdRsTyp8E7AZsJmPBNN5MEMvS+iu3YZBaFOo0zCGKg0FAtRl0I7bbHbIkM9EsKQpS3L5f0ZaCzwfXgK3RUAUa1Ajy7qjD07ZmKFnhuuWy7zfqU2pvb/t18TG8+QpCOXrLwi65UK1VzyulFjLP6/iDF5I8qINd+j+Tp5YzM5hCxanQXuKWZGDqOR6ptI+bB8zk06bw7/noLNL++9JCbb6SY2Z6o0PdsCMKftyOi0Yw5i7udrmHHdZNLAhNutLDS1MuYP1+PeQTVgSKAjcQVgkKApcLaGGe3c54NLhgsKb9QZcwYr1hLwVS6tFvtVq5gd9s9kRj6cFaSiw3jvMLJ1pB2P+grrVGqeQtRFG4ZJlFvWO2JVgB7M4Ym2AOrIyGnM3pdhmugQUufQ7Y+cWqyI7JGSjupUDGq1rlSa8Qdm10tVrDxl9UQfJuIMkI7qpRNQnJyMnwUbYgYcaCyL+TjSEZQppazQiuIdLRw0DZFvd2zJ6Y5Z57ZA9LJVWrVTNTdKNKiZTAavPFR1YL51LSWDYoT7k8WChX/PO1qamFSKkV1LLGtdNwohUEa2d2dgY/mlspl33shp6jF7POxXO/By8y6hgMBF3K0G9yu/WigG+OILXT7VCPCY1Q1jsjsZGECNi550LmkFRrZdpNEQuhllGt1uk1+BggWZMZhxrRy12FRHJFMUS5WqV7GXbDsQhuOdZ3KLymEKKaCywZ8FierwGYmEHiqtjjIZs8KwRzzqHw7F4hjui0DnRfh6Xm507Qv3d2t1Q45IXMNZV0tQaa7A7Kj/hle2dLVSqArbhqbm5WVUtl5dTQL8+Uqog10NgShGU6p5LLGwLcK7hvNBo7COESX3v//fcbd75/oDae7fGeNmJ83uuWiVYQCKFcHddyXBehn+agxZzwHpl5SbPydFj8QIyjsixUkXlgjeCHaBDPIMr46DxTJC2gSbMUZ2qGan9f5pEMKXjd2d5RtXpNlSplOje4JWQ5AEHRDCtwxbxyiZ4T3l7cOOjleggyP2Y8w7R4nK5F3UPAixT3wJXsKDW0huzuhTq7FtgEFMTCxaQrENDR7m5Z5B5BghAuFNDQHEdk0bnRIZZ3fH+gi2E9cIxqjesmgwGye0hU8EbCbQMcm5FCusyBTNAaQhF4vqcJi2HoNFxu7GSiFYT7JJhahzBOnlKDXosWNsa29fod1e3pTAkUw7JViZgNMVcdOy7vihC4GHhfr8P+OdKV3U6HFqpMUEIqFgwhNAxUzwHEMeGnH+jRy+ggwSJuWDNqqj7FNQ4UAcUNc0u0WPwyLzAsHnbPwPBoG5SiOsbRdRlmbYTlw87co0wT3B5SNrQ8VZVyBmxhyOVxhsoJHLXX5ljj4KClms09mryVEGlTXCDxA8NOaCLvc6+7TQsfWS2aRB2FHG+AxA4KEqUEeUHAY7BRB4GFkr4Uy3Zt3yd8zVjLRCsIJIGNo2fDsVSXcv09Ug6huyHRC8ybmWEOXVgChRHJAPDxCGe8ltyQTke125ymrdfryed4HlwJVKA5z0/Un+DoQvxCrkxf7TV3eMf0uRedrAR6vfG3X2FlhpJiB66UCYYC5cBjUqhk12r0dgo3bmAPlI0KNc6d4qMBQ1VsKEioBv2AvpfqdehvxAdiQco+iOwMF0oPOBVGmGPa90lkpB2oU6Hgrf09sqBwSXG9yQLh3DQHcblcZQyWLkDS94Re2JbrogCEUXMWt98Ox82/mmQFEfeceivINx+q5n6bfGlhMIT7ILkRxANYrNT8RN12nqpUqyochGoQD9QgClSMQlfngPq14Z6hAox0ZaVSp8r5YMBB7RAZLh3cU0U7spXUqG17igL8ZpOLgvXpGTU/X1Uz07OqNt3gxisJwIGPqvujWUO0QicMIDJLEVawUlHK7qt4iDjGUnY1hYd0DlqqUvYoFsCC7bR7ar+Jf7fJcsClHA4CIt1LXcsUxwXlNwm4Y4KzcyIgRtZP97/gb2worVaHek1QiUf9hTpyAEshW+ooy7P0bESwWzqqWq9QrGfbdgPYuYWFhaXd3f0Vqf8XWKwfXVG4sUimyCb5fcwwTLI+EbO5a/dKuGvJLVPsCmBRdNrtlJAhCqiZKggGav9gh1wQnn+ItKh8th6IiQo0DY+xdGYIkBP+qU8unuIdWv/NY9AOkz6/KA8ulh6yZvLdwTBp9o8TqbW2EEMo/2CQNFBxfSJlgJSsFXcCpvWfDMZMIY2dfj7DY7jWASUU5Ug6KTWhhvzN8RWsBnrTAVUBNJ9KIYSdq9WrC7atVsYx/phoCwKhoJIq5cz1CukNB6o74PSsSaMD3xqLM3+LnJB2OOTvm80dWijCj4UMFBQCNRFqZU0gHhwE43kUAGmyFPWEWCrAwhv0iXkE4Q1cj8XFU0kcQ7PEjfRtygn8PNi5wDoC4slBTONSkRP1EG1tYgTLHFNguhVV96NQtTpt1e33lO+6aqDT1jLzUCAsROIIqHqGadGluMgUCswr3P24s7NDMZ7UipAZowwa0Y46yiUaId227HqcWYuYfb/kV5Zq1dq12ZmZBhF8D8cTtDjRCgIxWcqhDpzjzykHFpMeO4DdD/+2pZ/bgpsDqApzSFHGijoImZgOqWJGscI9FxpS2e4iGcRM9+k0p5iUFC9FcAz/Pw8U/KFC1EHkNUZkAdOeez4f4t7V0I9+OKR4SnZz7OKBbumVhCqN0yZlYci8ieuyaeBPdongGlKKPLbpu5kSIDjX6WooB2WsXNRj2Cdm68K8ZXi8XPH9Wr3qIiGBOBC6OG4cWROnIMmMWeqR4t0KLk6rjYWIDBPn47GTg2uXsi2lCuG1qC/B85nfdxio/X5TLS4ukqJMTU3R4sKOD4vR78OnHtDCzsz71jMJkVLOzk9n3xt+Nhas73K2Bjv2wAAQ0pQrw2IkM21zFmWUsOtEBRKOq2QQr+67BySe5qBbNjVqUbYNw0axKD2HLArqJqxAbEmoI1K7ROijlGp9CsWxmDq1VKNr+f4HF4jKZ6e5rxyHuXvll6H6UBgwq4rekCj2IMyxtPfiWjoUH9brVcpk1Wpl1TzoEG5u3DytiVOQvPB0JDMrw6BC6tpzy2q6VtcuFIbOpFBuiU+ww4oFwvMgONje2lL7+3sM4HuJ0csJ2HHE2Dapbh+KPV6ZhtPoQbG4LgK3EATVjdkZ7SIhFY0xCH1GB+uWYmndpX9rom6B74g4jk2Dfk7MnSBYCb0+uSZZMj6hJ0LnIno9qHApsY1JwURVeRQ8lTszO+NzuhiWTo2dTLyC0FAdgzKUGpEoleoo37PVbGOW/GEhsc7v0Hu7uwnsG0p0+swZtba+RrFIoKvuoxFC2p3SfR9JC60D1K6unOdqCqP4sczzoefg3hz1ZWlAJrFGpLCsBGMGVnVFlXlYz2pYV7PDgZqenVXN1oHqDroq7kZJj7tA2qURS84NNpHudexRr0+RYpw8mSqIKQlBHBMrqQoQBeDw8rgNQFw2Hm8nL5RpXVZjcWFhodFoLLnusxXkN8atMDLxCpJhWUdPONUrHOWBmtNz1FRjmpK8CF7FtxaLg8UMKhyBqOO5Wq0Gyn717NkWQdYzOx+9iBcldl20x9r4HF3cQ5Wc+8y5BnCYSX4EoDA/p/AVrgKUDVSnXOWuqkqtr+bnT1KmCRXuDuKs3NdhByiVqVot8/fJkyf1QB5A3NM5JthU2A2DMsno6TgluHMwzIipWUkFdRsyv19Gb1sLMzOz79Xr9UXXVaQgx9Nt/PwycQpi9l2DfIB4eff343BxIcZCrZZryvFi5VKAaVOWBQvW0ZAJ/GZUbUZBsYuCmqPrBW1VBqaqWlfvvHOeOZ0siyry8N2R8+fZ57wwmNMKvzsIFzh1THM/lEf8UpVyVVVrVXXunXfV/OIpVZue4s5DQF4MvtsEzi7f75iJr5RA0MDC1BKl14PvMbewpE7Meqpeq2NWIMVXjYdTatDrE3Yqc0yTdpXmyPNnCNWQZYAfwYJF0BP0nGD1Bkg5w+Zoni/UZIg0nC02ZdzQ+UJWVqeVNUwGyABQxPq+9+2Z06fnffeGGtq4vvyNONoSgI16beoycQqSF+CuOp1u0O/3B9ONqvJczr6UaHAkUrCa31Yh4xMRWheLQNK2IlA2KA0KX4CIoBFqd2+XqtWoqGPRiZWioFhQvcR2KBNzfdWYPUHvIaRrlYfowDWB8iBThpQ0N3SZPSmvGodkReD94jLi/sMPLyjHilV7/8B4HVsEbAAJ/L0/4J533do71PUkgb5IWsIciwBLLHxf7J4x+ySRvEucYzEDpdm3ggD/5Im5+dNnzpyZmZlZ2mvurJjwzHGQiVcQ/LjtdqvZ7/c3S6XZFcdylxjqgGfhc8sPy4shcFC7AKwhVBFSr0aAz6BDQC8AoS+pU4tn1Pz8ohoOGLkLnNEQbCF61BmEXCqXi2eo1Ffr04S1KvlVgoLPzs5qBamQX8/jqo9Z2Mc4WcQzpa2IiBwvUTL9fWTx0iI8eZItFeDrc4s6LkiBiCiAAsFMmK29Jvdz6GaqdquVsXQycSpVDk5uMM6M4zyKPTQmjGleUSMyBpFKX75FCYDFc+fOvf/2uXOLmxs7K12NDBoXmXgFwQ7X6XQ3h8Hwnuc4m7ZjLbFi4FkQ68g9K4hjA6SIAB6kbrAm6ZwM/HCwFMgC4ceVuR5xldG8MP+osVSrU0TXWZ2qU1pThnHC70dRzhEXS/eGsPX4+XdE6Yqk2R8YYmoz3Bw4NEiyk5fLCXASdRHgw6im02PKHrPRLJvYRsaXZ7fL0B7EI/K57MqiU5E3JXp97joEwXBpdmbm29NnzszPza2ptXXuMByX9qmJUxBiP4Tou/Z+SwWDwYqjrEu27TbJs7KY9cNC0Yo4etILLXQ1PA2XaX6oEo6F7JcSDBSyOtxpx8U5KEHZ9WnRQ0HQh1Kt15OgFLQ28MV5iCfvmJBKpcbYJlCVEtt5/gs5ic2QVOux318/nRLHqUNDdFjwnTCOmb8PMaEAS8Wv4tfp6rkc1I4tVZua4gq4X1Klfll12wcJTIWPLxOvdNZLU6PSZ9B8Ri6cpu6ZpmdN8DlsyWRwTqnsq8b09PylS5fOrN66vbS1tbPS7fN1olqXdtFeV8A+cQqSF/jRve5AHRy0+71eb+jVyoZCHHZXaN6HEyon5HkYGPBCx6EqFdcwJEgVWAn1aQDLReyEVXKl/HKV/g2ELyDqDmos2gWiT9aBOBExCHsjT5r52SSDCn6B+e9QauIUhtVxAool0AgGMZVk5Hv1cB1hmod79iKcv3if53rI9r7/7rvnF+/cvr8CgmTCJozBqLY3QEEsAuPt7uwOO+1Ov14Ff9Po1yVBdcwwcXTlZVtbudfbfD2CbxqrjM45sLZXqtQYRewelQopDe/GOqXrSFDKf5sz0KlGkustfRmVMRuazGweHTs1LepVBK4SsTV6QEh7jEPXAiWB52XGINmpXSB94FFv2cYr7qrMj9CW9zius3RqcfHb9957b77RuKb2O1v8nQDfx8zH11hfn3gFQcYKjU2tdqvZ7fUwoxCZkCXjFSnuSAJXTGqKHOq8S4LaxIKkMHOqyNNsDU0yTXP8dECam9iUzlzQP/5PtPmZipHhBTZI5n5IZizZKAhxyzPm3cijEXSHXmcwtNhxlsdLZqXwi+W6511cPY9d48YQ3/mOC+z7mfn5+aXNje2V4Zg0qU+8gnT7AAFSb8Jmvz+8F4WxDtQ1awn1UbCfT4tev09oejDvWxYZF8CyPwzg42h0KqONFghgv0JEb3AlUDtB1goiXFLJwtQYcTkctffC6dYEdCL5Okhe8ssc8QwNx9R96ElF3OKaAY9n4Io8H0C7d+qIWY9GOQXvDeSYeiTbAKELKhJIY/vlJCuYnJ+hlIyzClTsaDLraKjnGKYGFhYcNybj44FEQBnHkbU422i8t3Dy5MLViDY5DaR8vTLxCgLBhjUcRiu9bu9SFMdNQBl4ZR2+wLK7Jjc9VV0EP14qnNVK4PE+XKsaWyBtUQ7t1i/g67/Sd9XKIZ2ApstFFo9RnM+1IElhUeagCCJaI3r5q1iJi8jxV1lZBnCTPte4xNxfMlC2HehORqR7mXaIyR/0TBOtfNJ1CBc2suKl2enGtUZjplFzbdUJ+Du+bnkjFIS627pdtMsO4jgOuJ5wWCju0MogXXNAm0JktjoKiql/bdNkKS76VZVXqigfsYimCKWK+JEnJRSm6UNiRbKL9+V2SSgFFg56ybHo8oGwDybH50iSSMCCJhRuSoydFwuwGb1nULyVS72m87xk8+F4A4ps20j1yiRf/u6+V1a+x9abGtWIjpTntMzMzNZPnVqsY/LucGdXBeR+vV4I/MQrCGcCmbS51+vFEHmOcVdp/AFByCcgOhqtbEyexQ9bybCbpwoCFpKSn/LJHgdL/yHyInED1ROI1R27M9dvkp0fwS4gHsfNdTcZH6lzECDPlOuXLMeIITyxYNeYoDh7/NyxKYYRK4ppEGjBxWai2eXTZjVGWHMDmUMtBbZjN2ZmZhZq9frS7v7BygBMK6/Zy5p8BdG/GeIBopgRvJLm581CswVoSPBbdq50Th8iDUhsgRiZC6GxBsTCqN0z5Prjw7gpqbHQ58in6n+knYPZgFVaXGV8s2Ucl0GPXJUWyAf6WFDRF6ohNGMJrEXpmkfmnHLzBOkYIMDTsI8QZNikeFpRQs3CqKE3Ec5JnzPOjyh7MiOiDbQUHVOygfI7cBeltBqDlcX30XpQTgi7CVumHDU9XVp4//33z7/11lsLtx88SmAnr2BwX1kmXkEgmRAALkwy8oALUpxNSRUk+95UCQC0S9O9TIFDRUBqldVTrLA7/kjWQ3ZuGYdGratGUwQF3noyL1qImfgOJHZDZmnXnLgQATAK9sn4hsZncXwhAT7FBnGQ4ffF8YmFUStsRMW/dJIWFEjAi3RcgxQ8m3xgcmuq21JvOlOzmu3OcK3odZq3TCl7qV6vX5udnW6UXbQb4DNzCvIzyxuhIFkxdji66GGWg1cqwBRHwMVCvl/aQB1yD3ixYderMISeSN94ehT1fphxRYKhenmhBaqVQ7htYSGy5NPsTjG1Z0gLlJjUdUsxEgam5Ft70SdPn5WQNTCFqhDiBbGmVhU3C7GNobCRUKfKaxCF0BwUnQgwKukCVNSfnDyWVxAiy9ABOqfWRY9t4NZKc3MnvenputrbRbuBeq3yBiqIWYzK76byuGENND5IejdoR0tm+pUJawVloZGFxlaWLTCOGH6Zd79GnCaOC988IYMADkp4vJKBOGB7RFDOE6EEgJgt0aVylAUhpUrGtqWz4mmmYMIOzzUMUY5QM76b58OpZO5j5/Zfo5tSZ6j4b7ivMVlhnjOfzpw3rw0VTxP4EDE+evV6rYRrH6kUefy6ZOIVRK6tzMkjs46uQvrx4L+bPj+sAEjLsOCBj0p/NCgJuw7MmYXgnI4HAjatVOJGmDC6UBcSeLA0u3NE4SOZIjnPERqCBQmSA7IK1K9uq4pfUv1BHwBMZnpEHwosCO3s7FKB75YAkJp8QqbDEzO7EWRTDUJnlIQNklPD5igGdqlM5nq6ngZJt4gopynM8AIyDB5VlyIHImMSF7jI+B6QHbq+aKpynQROykIUTI13zp/HoM+lxxvPVnKT6H52mXgFgRAzH8CE1AsNZCliCczuM/ziJO2aoVlIHjNjj5SPlhUjbUYSBhBjkJt+rdQOqBhpQFgkOB+lIPLZtHAiTMY9bBMoJtCpXZpWBaYVTKvWbOmg/TFdJCiSeWyZvw7lIMtg1E7o+BFbJna5Dqd7LaPCzlfEHsluj3uiWNVxxSgFocE69BsxqR63QJscxDYYJxfeeuut8+99+MHCw/W1lU4bGDD12mTiFQQXD34vdtRarWr5vm9hh7Ip3sXiMdOc7HfLzG/OSKXuFme0xIdOKXzS93OraQbeYQSpeSgFvUe/blRamN254399sRyyuLGDU1+J3u0p6E6I4JCBMhRED9rJKEiOvV3IG8Q1y6eJjxN8vlgOUQ7KppFwsgRweCHjJkvtSXCuFU1nCzmmAgVTbencuXPXLnz4YeOPf/yDsh0M+CmwWD9YyCe2gQglpK3vuiUX8/DwA2B3pPHLsrhpZMjxBGX4MQ/BMaRGQL56dh5HAjM36AczWR4Z4WYG9vr3JgtwTOGdieCYDDoJ0LHbGl15eaPDAz7lDz4XLH5YH8ZJpYVB/m4vT9hmGW24NJcRyAKXR1lLOneUgqC5jCmT9JeGAmNiVmLBMXPEB2dx6cTcnHf61GnVat19rbTvE2dBRrmk+KHq9fpStVpbWDx9qgGCaRXEKg4sVa5aeiY45v2hn5y7CxkF5BjoVJ4VKAQOCdxdf0aQG1eczC6UIDZH2UmzOQyrgpRt8l59j/l9kWLXSeaNhMMh9Y5j1h9iEPwtATwdXadiwUQYuaHy6h4CCdVtd+iWLjazT535d4Vu1HxOslzJWR2K8S39hXQPiI7VEEP4aK1FYRDuHm5AABsbgYesIBSD+MJ4HgpfZzOu4T4Z9NNgtwDJteu4HrJZBDXRmcPXpSMTpyB5cXT8UalUFur12nnXdReIBjQG0ha7r/zAGATCUBPOqvi6viF/pz3V+U42tiBZFwQKl3fFTB9eLIeIKEjegQkNBUHNAQqRmU9iMETSZ2viA7hMXuASaYWpFCnObLRpMgd00rnmQZYjxNLHw3vNpAb6mkdl9rLnIfPnU4g8vU5/LjYphqUw4R495joNzJysVKpLlmUlI9peh0y+goDCslyGBWnMzMwuuK6Hi0rP4YdBlob/HvLlh5KQQgBsyJOcZPYHQzU0ulf7Plj0gteiIFgqzokfnyqIiQqmcH4ExumQS4T/9DAeCsgHQWaGYF4k6KbaiesRCQQ9bgIwaXhNNimRWpUUVpOR5M/R6AD7GLaVUUKJB2LeZ/g8LAilgYkeKGWYJGuO+E8zvhArpecv1GrV89PT0wu2bRcK8qqC+KNSqbi1at2nuRjatyaXQOPNJctDCmJxipGr5DwDHYEmBbUAPRg/IC10BLbJOGjN+JHUB9hyyPHFNSNCbbO+cETMgFfSwBsKoFMFoREOvayCmLs1Z55CchVNC2KOLDhK+Bx5ClSivKDb0VSu8horqW+8fG9JkgQRV1PXpmTQKRdcOQahWAz1FF049DxvqVwuX63VqoeZ6n5mmXgLgk26Vp1S58+/b01NTVlwt4iiBqzrYUgtsYRlGmBITUgLlCh6kHWhHY2zWsQjq4d40sK20jrHqCGZiSLQ4jcm3+J/Rpao1+nweSZVbE6npnBzVKu5RpEUAyPwetnKrVZUP0fzQZ8NTlydFEDAz2N3VALGpPsEYHgYsJgqMnN8cVZPM6Lk4heIOXCHSb2Nynvyb7kGPMcx+UxtFSTrBkudnq12tbCRaXePJlwNuXBLo1hfMx/pxCsIuRNkDfjGs/70IkFfAi0GBLR6N6RAkIfuUOccwBP6h6GAUcO/E3BhzIBCNBKln2eDjoNTpjkUrhkzvND55ywKFfsEuUv92lznMAnd6HXU9ZcO4zlORtU1ss8LS72Byv0RAVAxrKidZt5GibQOaETDSn84eNbr9fZ5jLV6bTLxCiIDWvgGnA+neLFzhRGI2rAjc+qTF5PMG2QLknDS0mKzVaR/SEd+NPj7dqi8GLQ/XFAjFwIWB8qld84k62UQN7yKcG8KKuEMKyErgYxR0s/Ck7JkHsePtZ6PUgz7Jd2so45NdSjEJfmJWloI3RtFm/1+/16r3dp83YTWE68gaVYFcQXP+XMV5nxodwSxAFHu4McYkOJQxgpwB01/w9Vs7cubDgC1nlrKi2wihPYQpCPFKkU1jTHimMSAZlCTz9FKQr3Y0ssh7knu9Ulwrdmm5W9XFzLFt/8hqpiPWfIQ/FH/FhnlriU3AxB51K4vMRzcqiwJnfmaqDkcDjd73d7K67Qeb4SCiNnmzBSnCqEslN0J8cMDcGerKo0tq2beh904gYoQSZQuqhv93FASwLngjMG/d7AwNSka0pxOgI9Bx5zeHXXmC1y0ELdeJ6UCtSmCfXwmLRL6HA72GT/Gsw5huhghnMYYkHSuYaowQmOaX/D0+vwcEolZcilbswXZfH16byevlcdlpvvxoucZ2tq6USwCXmGQ+qUI5PyoCBp/h9SjUgOTFON1ycQriDlTL/3B5QdB6RxuVJT2LSQkCmjmMaDrI7aqJBbBRk8+Ms8dAaiQIB74bMJ8sVVCupYKermAnDFJLlsfPd5NICsoWQI1CxFiavl3/nyPk3za9nkLXhQmvZcYRMPoE9i6OqQconyptWALmKCCMTHqCAuaJAlGpZrTDS+2BMPzmmXiFeSQaPI3y2KYuvhMyfLKrbOE5yQJyvVhtJJRR4nNDLiUmtSsIaR+WNBkUXTKlVjLdQpWxgPQyLRUUeDu0RQs3SmYzvmQNPDoIPko1ndJGx+2IGIxUki/vE4WOr8ua2EkWD9c9LMzr/8hQbxp/V4G8/U65c1TkBGCcJfrGICb5J/L/VA5S0KQETRRaR0yf1dyGpDHp53fZpoaNF9BQbRi5BUF1oxiJsJHBUQLlLhTOWK4TPA/Iv1KrztCQY5a0KYVGLXIU0U5/jivKpRdpFrMcwazv2Zx35zmKN2zIT+kAOHwny4A0riY3A+dSWuSeyCQEHav0roHf1xGwWAFNESL5gOi5iDECogtyAVjS8FFPe7PQBoaf9N8d+LzjVUpLIn/TYBDFA9HY79ezPNILE4SuxgWRabRajLqkdkkw8UapTijRFxEeSdfW44LOQEi3Z4YBZ12frJF4ffg+2OoEWbVY+7k65bJV5CckA+s20AzWKDcmIDDOy4WDRa4DqJ1zCGugNRF7BFpS97h2R0jr04KidScxcoQggsYoxe0VQkZNaliTQYR2WBhZ+AeLAvy/9L1l8kc5UrxR+3o5uKj89YuVlLhzicB8tixQ5bEyl7nnCt43OAfM9smmDTJegGCIgLl8j0PCOZ4e3u7iEF+KmFog/wgaUA6SpDeTX8h7gY06wrJwhAFMZhSpO4hMA1YD1pwmhSNwItaWcVqIFMF94usCzNK6ICeeXup2qxHUqOyfkhBXnKoaOIiGTGIWYNIXbQc39WIBR9p2Ez+nBJlI6Z8iXGOUlzuWxeFkrpSqC0j4P3bW1uD27dvBwBivm558yyIMTf951TEkc8TlIUXm4wBMBWFQY3cwITHZfGRm0KKgjFm7GodNW33qO+aWI4RWSzBSNHfxsCdUe+3DFcUMBPuxM1mDke9Xx5LUsiEKDnszmWVX6l262Dl6cbG5p07d5o723u5L6t+dpl4BQEattluqp3mjmr32qpSq5AZJ18deCyeis7Xlmab576y0bFE4D0yB5r7KtMJmIOda3eOWH91TYOLIFwroXdoTBdx01JlHP3nwIMxazm5XtQ7zwVDYS0EKQLVaVy4Y4CDAw0wurHJfc6QmbyLJZJguTR7e/K63PujXMyDto3k0iXIAs1OQsBJfUv+jTfYNFyUmPJxjfXGAjQCHYcPRmPa2r3+xp279+42mweb6GF53YPTJ19B0G03DGhYJ8aFzZ2Y0zBzWdA6//QjdP9Tilf/W4Llo7JLRwkg9UI/SgyEVFTM9oljkbK7xdAXm2h+OAt26JyO2ZHN54/Kcr1qVsrKJQGy35XbbMnNBXZMU7ZyITU5QU6O0GyRGHPrnz19+vRxq9Vaed0wkzdDQYKYoOGtg1a8u7cXv/32OznUqiZge8F1cLjglv13EiPT5ARuYc3UHYwtL+X3MEQH9ECQMNs7An1dKzE7EvVUWLhAlB3SipKX/Bjno+onRylCEk+9BH7MkmNpyIxYIx5OlCoCnZ9RkExcLoL18AXFpxJ+LaBi4/LTp0/X79y5s7m7s0tI5JfEfv7oMvEKIoFdp9sJ2i0ir6bHyEXhGV76VT8u67o0Q73KDiwwcyhDHuQY6myaKApbFaN/Q45x6JijLcphS2Mn1+5VxDbIv497jfn5ZC0kMa8LpuxlWmtff/316pMnTz7v9noERBWUweuSiVeQcsUnrtqNpxvNbq+7eXBwsNxoNC6Sz4+eAgoC0onbWR6mUWwjI/f9QyLpyojmj7z4DpxvxRWLQm65dgMZTazTvzGnfuXUTCI3kpzrmLeAAh1JaYqybCuZIUBw/TJ8xoqGcqbPx+QWUmwghVPCWhkNUrnORv5MbpCiDGFSW9Lfk2IXS1meo7779trqrZu3bu9u7Sq0o79u5XgjFATzCfE77O3tfb6zvfOLVrv1UaVauViplJJdfhJF0sdYPua3kPZfkcNcw3mNP94Fe9VmC/uYLNaLiCjbs+2ty6urq8t37ty53G5zk9k4yI/rd7wmgR48e/ZMPXz44Pbuzu5txAXYGWl+BtaZcYPk/86KGeC/uMjU3Ni4Ae1LUBW0meobGTTjljmGseNKKlZ25/wtfU921z50Xs95/qW+o2UluC65mY+bRUg5f5qPbnysXBs5H8yrh5+5u7t7+8qVK6u37txWrW4nmUnyumXiFaRSLRFxAyg67969t7a/v7/a6/U+B+kB/Ou8z/6qcz1+7Lkgf6s/oSMj6oJAbWxsfL68vLz64MGDtYODg2RgDpTkCHKWn00m3sVCihcFNeCYdnZ3lh89evTx+ffOb8558+rEVEN1OgcjYw8RiU3UoSGc0YspST7rZRyPWRyzYwHykq+So26QxBkjOgWFjCENZbhd9qhC4vMlzYxxJ2Y2c2eKZAUPJQpGBega6yXC0B3g0/SMQtdTFcxzUTSHfeMPf/zj+qNHj5YlUSfX7XV7yZO5/eTqIILrabfa6v6D+5sPHz5c77Tby6MsSCGvTyydbif6pAC1qx5c4+t/+ctfHtxaWdlotRicKO7VOPx0E68g2HFECdqdtrq1cuvztbW11Xans0bEa0asMYoJRyKOJPKA5XiFoiIRLkiWCLsoPpPwJrnBIvJ6Mx5JkMhpr/zzbiL52CT/+FHPv4xYRkB+HOhTYidKNBC9qs5yaaI51Hz6gwEVdje3t775/Z/++PXK7dXfd2hi8fhYjzdCQSDmQJjdvV319MnT2w8fPljd3d3JvG50j9pPdwnMmgy5JyM+3+zpJmso3Ya6rVdu+f7vFxUht8ZNipHJ8UfMI/ypJNJ6BKAizgHWvdfrXfn222//+tVXX33T3GsSg8s4WY+JjkFSlC0TBCClCwrPvd09df3G9cuLp09dWFhYuNxr9z+p192kzyNP3Ma946aSvIL1GDE+ADAK2WOhAFJnkPpEUpegGkRWAfgehbQRlKHJ2Obc48ec/6jzA6+XKckAzqOOYRl/UCWcTB+NMaA4T1vKlIwha+1gGYFW7oahWllZWf2///fz5adPN2+kPSOAomjuo9cNxHpTLIj5oyNY39zcVKu3b6/ev/9gVYZdHiqw/YzndNyuL2MLDrOC6J1fP4Z783bs5wk5nWmNNIvKKGt0iJnEuL2MHNcTIiJWa3tn59Ovvvrquzu373yKjKNJvvdzIrL/ZhTExGZtbmypW7dWLt+/f+/m3t7ep68Kp/gpxVyY8veLiChKfkEdtxHkFfa424uKlesv4XbedGJX+jx3eyIuXF9fv/7XL79c/vTTT1fv3LlDxd6X+e4/p7xxCiKyvv5YrazcWn38+DGyWddBu/M6rMjPKeK2Hbfof8pFaI0I2DMw+9jGKIqbd+7cufqXL7748quvvroC6yHnlWQkx0hRJjYGSRp2kjHH/Dh8dTzXa/fUzW9uXqnXphdPzJ6cvjhzwhsOBh9ZFAga2Z/8b/GSiZ78kEsKxFOqEs5omYuTYhADuZv4/GkgL89ptJc+p9ELPIHfI4bRliXzFYyX0/Fzx5BXy+JOQ5osTZJIfkahvDfFgDGrDGZAWo6XTBH2HEeFw+DmwwePvrx8+X9+99mV/7kKbyscUkdMUo7RU1DGRiZWQZ6XgoSv/fTpU3X79urVv3zxF7dUKtnnzp0Dn+5HrkF78yaJxCYZBciztPykFsQ+9Bh66wH7GQ6HN+/fv//lf/zHf/z2008//XJ9fX1ZTYC8MQqSFyFqe/L06fJfv/zSgtL8829+oxZPLahy2f8Ig6TGQUnyrs+LLmCTcf4o5XjeZx0nL4rbsnS2SmosSbxhvL/X6968d+/+l1euXPntf/7nf3754MH9m5g/VPLQUvz6Ebt/kwoiSrK3u6tuD4c3wcQO+ad/+rV6++1zGLpzpJIcF6uMhFXIc89Zdz81V+AoBfixLUhsjkIwZ6YccdzBYHDz3r17X3722We//e///u8v799/QMoxKfLGKUhaH5A+jUi1D1rq4b37N9EXHQ776JaOzr/3XqAs95dhjNnq5kTb7K+XJycw55DzB2UXY571JB885/st5OOSWOLHuxRGgJ7Fh71IivaoltzY/Bvdjrgn1nmMiAiVXynzPJbhQLVaBze+vvbNV3/44x9+96c//enLe3fv3oRVlxAQ/F+aXlyNq7xxCpIXyf2DQubu3bs32+2DeHdnd/gP//AP+x//4uPNar36b/CR02xLlHJhGRmVI/mncgrChO3ZgpyZws0rSH4SVN51ystRrtSoTJXJmWu+buT3yJ1HMt7aztIHHdowpGajU857e3tULd/f37+ysrL83X//f5e/uHbt2rXHT54sd4epcvB7xy8o/5tSEEafWhkl2T/YW97f319uNpub+/v79z5c+mDzzJkzlzzfv8gjoDGCKjuYJoGKjFIScxITpiuZFiS3mGkIziEFycHxn1OcOyqOyCpI2uVoKvmo96UmLPvdOCemCH2r/zG6Y1Fj3QRPNgyD5fsPH0Anvrjy2Wffrd66fWV3t3lkfX/cva03WkFMMavI29vb6urVq1ceP368+Zu93+z/4z/94/DM6TOx73sfJSlgPdkpf4zDx826L3HeYhxJliALTlPfZGaXv3ygbbpS8vnpeLTjFCQevVLtLBRFLIw0NB7BqXtz9fbtL3//+edwqb569uzZje3dpvJdh+and/Q4ukmSN0ZBRpl+kQwLoK1oVsfO7i7QvzcGYT+4d/9edOnSJfXrX/9anTx54iO8dzgYjO7Qi4/PPuUNgG08wIzwsltr3q20ZMKLmRoyjlGSo+Ibw5V6IYtxxPVL/tbDT5V+fVIn0UNDpeEJBHd6KhQpx+XP/ue3V69e/fLh2uOb+/stut7oGhx2O5o3LH9NCxdrbKXfH6jbq3dvbm1tE30Pxkl/9NGSmp2Z+ShDSWqIFBaTEc85NypfeMxDzPPrA0Nmkn8brtgoSZMA6USqzOjpkQqSTzocj+A92uIpvtdk1/FwSPfleh0o4Rtra2tfffXXv/6OlOPBQ1KON0HeGAvygyVSanerefPbb79Rvo/Z6bZ6/733VGNm5iNiX88tVlGAw5ZD82PlK8/PYVHJx+THpZH5835srz2vQPnn7WSAKD0PN5UAAFzr2Gs2rzx69Og7xBzXb1y/9vDBw+VEOUYxs06WAXnzFORl8/xuiWlsnj3bunn9xg1VrpSowPjee++xJdHNS1IbyS9P04JAOfLPU9B/rILkyBRkmu4LjBt4noyafShjos3XiLskQlSnyTnFjJMSF1ZeG0UrsVJXv/7mxhdf/fWr7258c+MKiDO6HW56YndKH2Ls+vj/RhXEzFodJXkPQmhn8JYnj5/evPrV17Sru46vPNdXU1NTH0W6siVZqIzoJmpKAoywIJm6gUypynTjjR6Qc6jekhwga7loFqO4WKP6UcT1Es6tBAEsLO2x6stAUX1OsJzp9XKznYuYUOs46uHDh1f//Kc/ffb5H//w1cHBwXUgcqn2lNfrCZkk9TehID9Gpfjxk8c3MQwUY6Uxr+P8u+etUql0UeokvBD12AN+IJeByh8xlxY9xPWYnSL13PPPB+miIAZ1aeZeK4R8qskgL4/nM13DIC2e2lZIQ1FNQY3jmxs3vrhx48ZXW1tb1wcDDP5JWUiSyzHZuvFmKsiryrAfqsePoSQeFoZdKZfdxcXFi+VyhWIUHsAKy6PHPuugN12U2YxafhalTK2i1+aH3BhDPI8SKUwmjIkjgnTzMUu3IosFSVK/ojigNs0NQk0+y9JcX7Ccur8DVqLZbK5+9913y7fv3LmO2fF4i+ex1QmekwSYNCkU5Ijs1hO2JF6j0Zienp5eLJVK/5Z/3Uj4eO7fie8uSpE5gqb31wHvi4gMEtXvfq6kxcKjXaxMIXPEMSyj8ak3GH7e7/dXd3Z3HwVDjMLmTQEwE5oA8YZ1GLl/ay7VoaxR7nkikw6VOmi21e3O6vV6pbY4Mz194eLS0r+pqSnN92s2JqW9EIz/Sq2AxAX5gqGQOVPlHROooogmStEi1EEyCNWO2tWjjMXS9QmmZOHedT2Yh4aERukoN35h2pRElsEGD5eBBlAxzZtH8sCmufP6nGm+o4P66ebG06frlnKWqfdG+sfl7pDWjnma6k1XkB9bZB1hTQ6HEVhSPn3w4MEHs7Ozn57z/X+v1Wo8CAcLQw/tFMnHEAkziZEmFfdMxgHIejLbgilQBtQYLouhKBQ76CJi8jmhBPdwdTCvnRf1cNinWEKwZeJaWREfL3Xlsiuain56/HWeVtWyrJWDg4PH33///bO9vV0eOPSGuVR5KRTkCJH18+TJE2RsVk+fPr28sLBwqlqp/hKwCbSHkmAqrSZHyAspgFD65DFXugINARQf8wihDEqpz5VSzSiKgjiOY9sYOoPjBBJky+CMhISRrZTjuJbv+67rWjOu4/xLFvoCly6l/+EHjfPV8Ub2O9jJvW3bm0EY3r17794GiquvyvU7CVIoyHMEi3Z9ff3K999/f+rsmbNzU1NTv6w4FQpaGRrCc9AxtVbcIiFHg9C/DVfLlEhbCryv0+1e6ff7t548fnyn1Wpt7O3tDVqtVpzA9vXCHmJUNCnkYQXRYr377nn/woX3z05PTz+q1sqXlFIXk7SwTulKSjjjvo1IO1nZacFNgDx7vd7KIAip4elNlzf/G76iIBBdW3uspqYaN/7+l5fmbNs9FYWKAnbHdZXlWrLzq1jXD2RyKwXfERfiQl3byKdUO53Oyvr6+tWHDx9+8eTJk5ubm5tre3t7QBvTMZBCFSELAiWBIhqekR59TtJoNNS3yzfV2Runf3Xx4sXtX378i+HsiRM4lYvkaiUYq8NjEXCeSOnSvesQ5zFilMZ0g8jB95rN1rWr11vPNrcVRhvy96B/GKboxearTIoUCvIcoTFrUQxCuhu379w+de7cuQvnzp37t1q9RhQ2iInJgmilCLBSg4BI4PCYTFBC8c20MiL7+/vXbt++/dnVq1e/Ah1Ovx/QYpcFj41+RH/VIcUQaR201HAYql6v8/X+/v5g0Ourf/j1r925kycuwvp4dvYnF9cM05yg8B7S21o5HNSDXI8C/36/v7yhp8/2el0db+n5j2+wFArygoJektVbq5++8/Y7H9TqtU9LpdK/Y8qU7zEsnjJPyE4FASkJuVjGhCS8hmanayujLcnvb3z37dXr33xz9dHj9evEDins6jz4dmQSaJRi0OP0uRwL9bpwDZ/c9F3PmztxYnpquk6patB7ilDshPMC2zoUwvMoc4V/495xPeUh3gJLzKD/6M9/+d/V77///nNYE2S0aJw1kAB6ku+bKIWCvIDoHRRVdrVya2W1Vq8t9/v9xbfeeuvvHddPYN+hDqhhLYbDoRrCdw8CijUkkDdxT1EY7rVarcd7zb2ve71ATU1VlG0zlilJxQaSktXvSQv4JFkYFxM+o6KNUdRY/M1m8/qjR4/mT86fOH/q1On56szM3yffK6Ip7XROSDOLi4VMGBVKbZv4clvt9vW7d+8u33/wYNW0HnQOb7YBKRTkeSIuyDAYEqXpX/7ylytxFC/6vj998uRJr+Q6H3m+zwsfnYiIN/T4Y7TySuoXcQMUZL91oIb9QKEyv72zPfQ8r4dGIt8HaDJUcLFMobqGidPSwz3TF2TPVzgoQp252tttqjt37lxpNBqLs7MnpwfD0LMdh5DKbslVTsyfJ3FHpVZP3CvLslRteur6zZWVr/73iy++eLS2dmVACq/PxTazBOqNij1ECgvyAmIuyI2NTZBjX0UqFX//46VfBaVS6Zf0OsQhWGgGizlEGFXgejUaMzR0FAq0u7fbQ8kCrwVoctDneYtHfbYJY0kek47ZIyrYwFkCZfvNN99cxe/9i7/7O3Xu3LmgXC7/ErWX+lSdrQbGNxPNC3f/ua6L1uS1P//5zzd/+9vffvH19a+vgjlf2A//VqRQkJcULMjH64+Xv1Rforg3dFS8/8EHH2w0ZmY+8T0vTZ/Couh/i3XBwiqVfGX3baRpv2632o93m809tLVidgZWc37pvaoHgw7ifn+IVPUy3D7f94f1Wm3fse0Ny7Le6g0HF90IjCSO8lS8EgT9jTCOn/V63fWVW7du/89nn9369ttvr+zu7RF7Pp2fuHlC+vgGS6Egz5FRmyWyRA8fPkIcsvxs8+nmv/zzP9++dOnS6pkzZy7Ytv0JvShX90CKFTs06heWZV3v9/vYka9ubDz9PXZymgkeDg5BNTLI9R/gvfDINKW63aFaW1tfvnzlyvLde/c2Ly4t3T537twHJ+ZPfu06ru967sCxnc17D+/f6/f763fv3n22vLzyu/XH66p10EngJNKKPg7DbX4OedM3gOfKceA6Ad+NAuFJcFzxS2p+fl796le/+uQ3v/nNhUuXLl2cnT1xod1uveU47kWwnHc6XQpqS6XS8n6rtdbutG9+9+13X/zXf/3X1dt3v1+R0WPDwTB3Aly8exmXJn+e+f4URt56amZmRr3zzrv/antOQ2+UQRzFzSebG2B7AaREUd3FqMNkvrgcX89neXGFyV/w8da0QkGeoyCHLpjM+JQ6RahUvVpGY5WaOzGnTp8588kvfvGLC++///4HCwsLi/1+369WK1hsqIxvrH5/587qrVVyWx4/fqwG4ZD4a+G+HD6Bl8f6PU9BzHOHomCgZr4QKRm0SCN0M+dQKMjflvxQBTEXIBfNHSJ9gMXA7ry4eOpfT51abPT7fbdSIQUJWq12c/3J48+RDdvZ3aFsEbz6kcrxEypI8pyeIWh2M3KGymi+io5XEJllW1iQN1ReVUGcJLvEzkK17KtOb6A8x6I0LxSn2+3Q81iQXHfgFCpBRo6rJfyECiLrHAM26XUYoQbFSOoshYIU8gqSnzL7psmLNj5Zb/A1gLxh/V+FFFJIIYUUUkghhRRSSCGFFFJIIYUUUkghhRRSSCGFFFJIIYUUUkghhRRSSCGFFFJIIYUUUkghhRRSSCGFFFJIIYUUUkghhRRSSCGFFFJIIYUUUkghhRSixlj+f+BR+V+5MT/gAAAAAElFTkSuQmCC"

if __name__ == "__main__":
    main()
