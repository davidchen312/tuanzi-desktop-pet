"""伙伴桌宠：集中配置（小绿 / 大虎 双皮肤）。

由「团子桌宠」家族的小绿（恐龙）与大虎（坦克）两个项目合并而来：
两套代码同源，这里把皮肤相关的差异（名字、配色、台词、数值、拾取物、
菜单文案、动画节奏、开炮开关）收进 SKINS 注册表，窗口与渲染逻辑共用。

启动时通过 --skin xiaolv|dahu（或环境变量 PARTNER_SKIN）选择皮肤，
本模块按皮肤把 APP_NAME / PALETTE / LINES 等展开成可直接引用的常量。
一个进程只对应一个皮肤；要同时养小绿和大虎就各开一个进程。
"""

from __future__ import annotations

import os
from pathlib import Path

# ---------------------------------------------------------------- 共享常量
CHROMA = "#FF00FE"          # 色键颜色：不能出现在造型或气泡里
OPAQUE_BG = "#FFF8EC"

FPS = 30
FRAME_MS = 33
MAX_FRAME_CACHE = 8

FONT_REGULAR = r"C:\Windows\Fonts\msyh.ttc"
FONT_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"
FONT_FALLBACK = r"C:\Windows\Fonts\simhei.ttf"
TK_FONT_FAMILY = "Microsoft YaHei UI"

# ---------------------------------------------------------------- 行为节奏（共享）
BLINK_DURATION = 0.16
IDLE_MIN = 8.0
IDLE_MAX = 20.0
CHAT_MIN = 45.0
CHAT_MAX = 90.0
# v1.12.0：伙伴之间自己搭话的频率（秒）。
# 太密会吵，太疏就没存在感 —— 和 CHAT_MIN/MAX 是同一档节奏，
# 但那是伙伴对主人说话，这是伙伴对伙伴说话。
PARTNER_CHITCHAT_MIN = 60.0
PARTNER_CHITCHAT_MAX = 180.0
BUBBLE_SECONDS = 4.0
TUTORIAL_SECONDS = 7.0
DRAG_THRESHOLD = 4.0
GRAVITY = 2200.0
BOUNCE = 0.35
WALL_BOUNCE = 0.5
MAX_THROW_SPEED = 1800.0
SLEEP_AFTER_IDLE_NIGHT = 180.0

# ---------------------------------------------------------------- 数值（共享）
STAT_DECAY_PER_HOUR = {"hunger": 12.0, "mood": 8.0, "energy": 10.0}
OFFLINE_DECAY_CAP_HOURS = 12.0
FEED_HUNGER = 30.0
FEED_MOOD = 5.0
PET_MOOD = 5.0
PLAY_MOOD = 15.0
PLAY_ENERGY = -10.0
SLEEP_ENERGY_PER_MINUTE = 20.0
LOW_STAT = 20.0
NIGHT_START_HOUR = 23
NIGHT_END_HOUR = 7

SCALE_LABELS: dict[str, float] = {"小": 0.75, "中": 1.0, "大": 1.25}
DEFAULT_SCALE = 1.0

STATE_NAME = "state.json"
LOG_NAME = "pet.log"

# ---------------------------------------------------------------- 皮肤注册表
SKINS: dict[str, dict] = {
    # ================================================================ 小绿
    "xiaolv": {
        "app_name": "小绿桌面宠物",
        "app_id": "XiaoLvDesktopPet",
        "version": "1.1.0",
        "base_w": 240,
        "base_h": 300,
        "center_x": 120.0,
        "foot_y": 294.0,
        "blink_min": 3.0,
        "blink_max": 6.5,
        "walk_speed": 55.0,
        "palette": {
            "skin": (126, 200, 148),
            "skin_dark": (96, 170, 120),
            "skin_shadow": (78, 148, 104),
            "belly": (228, 245, 208),
            "belly_line": (192, 221, 170),
            "spike": (246, 213, 122),
            "spike_dark": (210, 168, 72),
            "outline": (45, 66, 52),
            "cheek": (242, 150, 140),
            "scarf": (214, 80, 76),
            "scarf_dark": (168, 54, 52),
            "eye_white": (255, 252, 240),
            "iris": (226, 158, 58),
            "iris_dark": (176, 112, 30),
            "pupil": (40, 34, 28),
            "highlight": (255, 255, 255),
            "nose": (55, 84, 62),
            "bubble": (255, 248, 236),
            "bubble_line": (45, 66, 52),
            "bubble_shadow": (226, 206, 184),
            "heart": (238, 104, 136),
            "heart_light": (252, 158, 178),
            "star": (250, 198, 74),
            "leaf": (112, 186, 96),
            "leaf_dark": (70, 140, 66),
            "leaf_light": (176, 220, 140),
            "berry": (226, 120, 140),
            "berry_dark": (172, 76, 102),
            "dust": (205, 184, 164),
            "zzz": (110, 140, 190),
            "sweat": (150, 205, 235),
            "coin": (244, 197, 66),
            "coin_dark": (192, 144, 30),
            "coin_light": (255, 231, 145),
            "coin_star": (255, 250, 214),
        },
        "lines": {
            "greet_morning": ["早上好呀～", "新的一天，嗷呜！", "早安，今天也要加油～"],
            "greet_noon": ["中午好，吃饭了吗？", "有点晒，躲一躲～", "嗷～休息一下？"],
            "greet_evening": ["今天辛苦啦～", "晚上好，陪我玩会儿？", "夕阳真好看。"],
            "greet_night": ["这么晚还不睡呀…", "该睡觉啦，嗷呜。", "熬夜会变丑的哦。"],
            "tutorial": ["你好呀，我是小绿！右键可以打开菜单～", "嗷呜～桌上有三个金币，碰到就吃掉！"],
            "idle": [
                "嗷呜～",
                "今天也要开心呀。",
                "摸摸头？",
                "我是小恐龙！",
                "吼～（超凶）",
                "晒太阳好舒服。",
                "尾巴摇摇～",
                "你在忙什么呀？",
                "金币在哪里呢…",
            ],
            "pet": ["嗷～", "再摸摸～", "好舒服…", "呼噜？恐龙不打呼噜。"],
            "pet_double": ["最喜欢你啦！", "嘿嘿，好开心～", "再摸一下嘛。"],
            "feed": ["小叶子！", "嗷呜嗷呜！", "还有吗？", "好吃！"],
            "play": ["接住！", "再来一次！", "看我扑！", "球球球～"],
            "pickup": ["金币！", "嗷呜，金币！", "变大一点点！", "好吃！", "金币归我啦～"],
            "pickup_all": ["三个金币都吃完啦，我变大啦！", "金币吃完啦，看我多大！"],
            "sleep": ["晚安…", "Zzz…", "让我睡一会儿…"],
            "wake": ["唔…醒了。", "睡得好香～", "早…早上好？"],
            "hungry": ["肚子饿了…", "有小叶子吗？", "嗷…想吃东西。"],
            "tired": ["好困…", "眼皮好重…", "想睡觉了…"],
            "sad": ["陪我玩一会儿嘛…", "有点寂寞。", "你是不是忘了我？"],
            "drop": ["哇！", "放我下来～", "飞起来啦！"],
            "land": ["稳稳落地！", "疼…", "哎哟。"],
            "home": ["我回来啦～"],
            "boot": ["嗷呜～"],
            "status": ["嗷～"],
            "autostart_ok": ["以后开机就能见到我啦～"],
            "autostart_off": ["好吧，下次见～"],
            "autostart_fail": ["设置开机启动失败了…"],
            "error": ["呜…出了点问题，看看 pet.log。"],
        },
        "status_labels": {
            "hunger": "饱食", "energy": "精力", "pickup": "金币",
            "feed": "吃叶", "play": "玩耍",
        },
        "menu": {
            "pet": "摸摸它", "feed": "喂小叶子", "play": "陪它玩",
            "sleep": "睡觉 / 叫醒", "say": "说句话", "status": "查看状态",
            "size": "大小", "autostart": "开机启动", "center": "回到屏幕中央",
            "about": "关于", "quit": "退出",
        },
        "menu_active_color": "scarf",
        "has_cannon": False,
        "about_body": (
            "左键：摸摸它 / 按两下更开心\n"
            "拖动：把它拎起来，松手会掉下去\n"
            "金币：桌上有 3 个，走过去吃掉会变大\n"
            "右键：打开菜单"
        ),
        "pickup": {
            "name": "金币", "kind": "coin",
            "total": 3, "growth": 0.10, "base": 38,
            "spawn_margin": 70, "seek_delay_min": 2.5, "seek_delay_max": 5.0,
        },
        "demo": {
            "sequence": ["idle", "walk", "happy", "eat", "play", "sleep", "land", "fall", "drag"],
            "labels": {
                "idle": ("嗷呜～", None),
                "walk": (None, None),
                "happy": ("最喜欢你啦！", "hearts"),
                "eat": ("小叶子！", "leaves"),
                "play": ("接住！", "stars"),
                "sleep": ("晚安…", None),
                "land": ("稳稳落地！", "dust"),
                "fall": ("哇！", None),
                "drag": ("放我下来～", None),
            },
        },
        "hit_body_point": (120, 240),
        "zzz": {"x": 164.0, "y": 143.0, "color": "zzz"},
        "bubble": {"max_text_w": 188.0, "text_cx": 120.0, "left": 12.0, "right": 228.0,
                   "tail": (105.0, 120.0, 135.0)},
        "hearts": {"x": 120.0, "dx": 45.0, "y": 130.0, "dy": 10.0},
        "stars": {"x0": 40.0, "x1": 200.0, "y0": 130.0, "y1": 240.0},
        "dust": {"x0": 80.0, "x1": 160.0, "y": 286.0},
    },
    # ================================================================ 大虎
    "dahu": {
        "app_name": "大虎桌面宠物",
        "app_id": "DaHuDesktopPet",
        "version": "1.0.0",
        "base_w": 300,
        "base_h": 300,
        "center_x": 150.0,
        "foot_y": 294.0,
        "blink_min": 3.5,
        "blink_max": 7.0,
        "walk_speed": 56.0,
        "palette": {
            "hull": (111, 139, 164),
            "hull_dark": (78, 102, 125),
            "hull_shadow": (92, 116, 138),
            "hull_light": (162, 184, 204),
            "track": (45, 52, 62),
            "track_dark": (30, 36, 44),
            "track_light": (92, 102, 116),
            "metal": (150, 162, 174),
            "gun": (62, 70, 80),
            "outline": (30, 38, 48),
            "stripe": (58, 79, 100),
            "star": (247, 205, 86),
            "star_dark": (198, 150, 32),
            "eye_white": (255, 250, 238),
            "iris": (222, 154, 58),
            "iris_dark": (176, 112, 30),
            "pupil": (38, 34, 30),
            "highlight": (255, 255, 255),
            "cheek": (235, 143, 130),
            "energy": (108, 220, 230),
            "energy_dark": (48, 160, 180),
            "flash": (255, 212, 92),
            "smoke": (190, 196, 202),
            "dust": (200, 190, 175),
            "red": (196, 68, 72),
            "bubble": (255, 248, 236),
            "bubble_line": (30, 38, 48),
            "bubble_shadow": (226, 206, 184),
            "heart": (238, 104, 136),
            "heart_light": (252, 158, 178),
        },
        "lines": {
            "greet_morning": ["早上好。发动机预热完毕。", "新的一天，准备出发。", "早安，指挥官。"],
            "greet_noon": ["午饭时间，能量补充吗？", "天气不错，适合巡逻。", "中午好。"],
            "greet_evening": ["今天辛苦了。", "傍晚适合保养履带。", "晚上好。"],
            "greet_night": ["夜间警戒模式。", "该休息了，指挥官。", "熬夜不利于维护。"],
            "tutorial": [
                "我是大虎，虎式坦克。右键可以打开菜单。",
                "桌上有三颗能量星，碰到就能吸收。",
            ],
            "idle": [
                "我是大虎。",
                "虎式坦克，随时待命。",
                "装甲厚度 100 毫米。",
                "正能量充足。",
                "需要我开一炮吗？",
                "看到便便就想开炮……",
                "履带保养完毕。",
                "今天的战术是：晒太阳。",
            ],
            "pet": ["嗯，收到。", "炮塔保养得不错。", "舒服。", "别敲炮塔……"],
            "pet_double": ["指挥官，我在。", "装甲温度上升。", "再来一次也可以。"],
            "feed": ["能量补充完毕。", "燃料满格。", "味道不错。", "核心温度正常。"],
            "play": ["机动演练！", "履带转起来！", "目标锁定！", "看我漂移！"],
            "fire": ["砰！", "主炮开火！", "一发入魂。", "别怕，是空包弹。"],
            "pickup": ["能量星！", "正能量 +1。", "进化进度提升。", "吸收完毕。"],
            "pickup_all": ["三颗能量星都吸收了。我变大了！", "进化完成，装甲扩张！"],
            "sleep": ["待机模式……", "关闭发动机……", "Zzz……"],
            "wake": ["系统重启。", "发动机点火。", "早上好，指挥官。"],
            "hungry": ["能量不足……", "需要补给。", "燃料见底了。"],
            "tired": ["电量过低……", "需要待机……", "发动机过热……"],
            "sad": ["有点无聊。", "指挥官，在吗？", "需要任务。"],
            "drop": ["哇！", "别拎炮塔！", "履带离地了！"],
            "land": ["平稳着陆。", "悬挂正常。", "装甲无损伤。"],
            "home": ["回到阵地。"],
            "boot": ["大虎，待命。"],
            "status": ["收到。"],
            "autostart_ok": ["开机后我会自动待命。"],
            "autostart_off": ["收到，下次见。"],
            "autostart_fail": ["开机启动设置失败……"],
            "error": ["系统异常，请检查 pet.log。"],
        },
        "status_labels": {
            "hunger": "能量", "energy": "电量", "pickup": "能量星",
            "feed": "补给", "play": "演练",
        },
        "menu": {
            "pet": "摸摸炮塔", "feed": "补充能量", "play": "机动演练",
            "fire": "主炮开火", "sleep": "睡觉 / 叫醒", "say": "说句话",
            "status": "查看状态", "size": "大小", "autostart": "开机启动",
            "center": "回到屏幕中央", "about": "关于", "quit": "退出",
        },
        "menu_active_color": "red",
        "has_cannon": True,
        "about_body": (
            "左键：摸摸炮塔 / 按两下更开心\n"
            "拖动：把它拎起来，松手会掉下去\n"
            "主炮开火：右键菜单里发射一发炮弹\n"
            "能量星：桌上有 3 颗，吸收后会变大\n"
            "右键：打开菜单\n\n"
            "非官方同人桌面宠物，角色原型来自《口袋里的超级坦克》。"
        ),
        "pickup": {
            "name": "能量星", "kind": "star",
            "total": 3, "growth": 0.10, "base": 40,
            "spawn_margin": 72, "seek_delay_min": 2.5, "seek_delay_max": 5.0,
        },
        "demo": {
            "sequence": ["idle", "walk", "happy", "eat", "play", "fire", "sleep", "land", "fall", "drag"],
            "labels": {
                "idle": ("大虎，待命。", None),
                "walk": (None, None),
                "happy": ("装甲保养得不错。", "hearts"),
                "eat": ("能量补充完毕。", "energy"),
                "play": ("机动演练！", "stars"),
                "fire": ("砰！主炮开火！", "fire"),
                "sleep": ("待机模式……", None),
                "land": ("悬挂正常。", "dust"),
                "fall": ("别拎炮塔！", None),
                "drag": ("履带离地了！", None),
            },
        },
        "hit_body_point": (150, 240),
        "zzz": {"x": 222.0, "y": 126.0, "color": "energy_dark"},
        "bubble": {"max_text_w": 246.0, "text_cx": 150.0, "left": 12.0, "right": 288.0,
                   "tail": (136.0, 150.0, 164.0)},
        "hearts": {"x": 150.0, "dx": 52.0, "y": 140.0, "dy": 12.0},
        "stars": {"x0": 60.0, "x1": 240.0, "y0": 120.0, "y1": 250.0},
        "dust": {"x0": 70.0, "x1": 230.0, "y": 286.0},
    },
    # ================================================================ 小耄
    "xiaomao": {
        "app_name": "小耄桌面宠物",
        "app_id": "XiaoMaoDesktopPet",
        "version": "1.0.1",
        "base_w": 264,
        "base_h": 300,
        "center_x": 132.0,
        "foot_y": 294.0,
        "blink_min": 3.0,
        "blink_max": 6.5,
        "walk_speed": 50.0,
        "sprite_image": "assets/xiaomao.png",   # 真实照片贴图（已抠图）
        "palette": {
            "orange": (232, 140, 80),
            "outline": (74, 52, 38),
            "fur": (216, 160, 120),
            "bubble": (255, 250, 240),
            "bubble_line": (74, 52, 38),
            "bubble_shadow": (226, 206, 184),
            "heart": (238, 104, 136),
            "heart_light": (252, 158, 178),
            "star": (250, 198, 74),
            "dust": (205, 184, 164),
            "zzz": (110, 140, 190),
            "coin": (244, 197, 66),
            "coin_dark": (192, 144, 30),
            "coin_light": (255, 231, 145),
            "coin_star": (255, 250, 214),
            "berry": (226, 120, 140),
            "berry_dark": (172, 76, 102),
            "highlight": (255, 255, 255),
            "fish": (198, 214, 228),
            "fish_dark": (138, 158, 178),
        },
        "lines": {
            "greet_morning": ["早上好喵～", "新的一天，喵！", "早安，今天也要贴贴。"],
            "greet_noon": ["中午好呀，吃饭了吗喵？", "太阳晒得暖暖的～", "午安喵。"],
            "greet_evening": ["今天辛苦啦喵。", "晚上好，陪我玩嘛～", "夕阳好暖喵。"],
            "greet_night": ["这么晚还不睡喵……", "熬夜会变丑的喵。", "该睡觉啦！"],
            "tutorial": ["你好呀，我是小耄！右键可以打开菜单喵～", "桌上有三个金币，碰到就吃掉喵！"],
            "idle": [
                "喵～",
                "摸摸头？",
                "呼噜呼噜……",
                "我是小耄！",
                "今天也要开心喵。",
                "晒太阳好舒服～",
                "你在忙什么呀？",
                "金币在哪里喵…",
            ],
            "pet": ["喵～", "再摸摸～", "呼噜呼噜…", "好舒服喵。"],
            "pet_double": ["最喜欢你啦！", "嘿嘿，好开心喵～", "再摸一下嘛。"],
            "feed": ["小鱼干！", "喵呜喵呜！", "还有吗？", "好吃喵！"],
            "play": ["接住！", "再来一次喵！", "看我扑！", "喵喵喵～"],
            "pickup": ["金币！", "喵呜，金币！", "变大一点点喵！", "亮闪闪的！", "金币归我啦～"],
            "pickup_all": ["三个金币都吃完啦，我变大啦喵！", "金币吃完啦，看我多大喵！"],
            "sleep": ["晚安喵…", "Zzz…", "让我睡一会儿…"],
            "wake": ["唔…醒了喵。", "睡得好香～", "早…早上好？"],
            "hungry": ["肚子饿了喵…", "有小鱼干吗？", "喵…想吃东西。"],
            "tired": ["好困喵…", "眼皮好重…", "想睡觉了喵…"],
            "sad": ["陪我玩一会儿嘛喵…", "有点寂寞。", "你是不是忘了我喵？"],
            "drop": ["哇！", "放我下来喵～", "飞起来啦！"],
            "land": ["稳稳落地喵！", "疼…", "哎哟。"],
            "home": ["我回来啦喵～"],
            "boot": ["喵～"],
            "status": ["喵～"],
            "autostart_ok": ["以后开机就能见到我啦喵～"],
            "autostart_off": ["好吧，下次见喵～"],
            "autostart_fail": ["设置开机启动失败了喵…"],
            "error": ["呜…出了点问题，看看 pet.log。"],
        },
        "status_labels": {
            "hunger": "饱食", "energy": "精力", "pickup": "金币",
            "feed": "吃鱼", "play": "玩耍",
        },
        "menu": {
            "pet": "摸摸小耄", "feed": "喂小鱼干", "play": "陪它玩",
            "sleep": "睡觉 / 叫醒", "say": "说句话", "status": "查看状态",
            "size": "大小", "autostart": "开机启动", "center": "回到屏幕中央",
            "about": "关于", "quit": "退出",
        },
        "menu_active_color": "orange",
        "has_cannon": False,
        "about_body": (
            "左键：摸摸小耄 / 按两下更开心\n"
            "拖动：把它拎起来，松手会掉下去\n"
            "金币：桌上有 3 个，走过去吃掉会变大\n"
            "右键：打开菜单"
        ),
        "pickup": {
            "name": "金币", "kind": "coin",
            "total": 3, "growth": 0.10, "base": 38,
            "spawn_margin": 70, "seek_delay_min": 2.5, "seek_delay_max": 5.0,
        },
        "demo": {
            "sequence": ["idle", "walk", "happy", "eat", "play", "sleep", "land", "fall", "drag"],
            "labels": {
                "idle": ("喵～", None),
                "walk": (None, None),
                "happy": ("最喜欢你啦！", "hearts"),
                "eat": ("小鱼干！", "fish"),
                "play": ("接住！", "stars"),
                "sleep": ("晚安喵…", None),
                "land": ("稳稳落地喵！", "dust"),
                "fall": ("哇！", None),
                "drag": ("放我下来喵～", None),
            },
        },
        "hit_body_point": (132, 210),
        "zzz": {"x": 205.0, "y": 66.0, "color": "zzz"},
        "bubble": {"max_text_w": 220.0, "text_cx": 132.0, "left": 12.0, "right": 256.0,
                   "tail": (118.0, 132.0, 146.0)},
        "hearts": {"x": 132.0, "dx": 50.0, "y": 120.0, "dy": 12.0},
        "stars": {"x0": 30.0, "x1": 240.0, "y0": 100.0, "y1": 250.0},
        "dust": {"x0": 60.0, "x1": 210.0, "y": 286.0},
    },
}


# ---------------------------------------------------------------- v2.7.12：新增三只伙伴
# 复用三套原有造型，只换配色 / 名字 / 台词，伙伴程序仍是同一个 exe。
import copy as _copy


def _derive_partner_skin(base, key, name, app_id, palette, about=""):
    cfg = _copy.deepcopy(SKINS[base])
    cfg["app_name"] = "%s桌面宠物" % name
    cfg["app_id"] = app_id
    cfg["version"] = "2.7.12"
    cfg["base_skin"] = base   # v2.8.18：换色伙伴沿用原造型分派
    for _k, _v in palette.items():
        if _k in cfg["palette"]:
            cfg["palette"][_k] = _v
    cfg["lines"] = dict(cfg["lines"])
    cfg["lines"]["tutorial"] = [
        "你好呀，我是%s！右键可以打开菜单～" % name,
        "我今天也在你家桌面上，一起待着吧。",
    ]
    cfg["about_body"] = about or ("我是%s，陪你写东西、发呆和散步。\n右键打开菜单。" % name)
    return cfg


SKINS["xiaoxue"] = _derive_partner_skin(
    "xiaolv", "xiaoxue", "小雪", "XiaoXueDesktopPet",
    {"skin": (244, 248, 255), "skin_dark": (206, 216, 234),
     "skin_shadow": (172, 186, 210), "belly": (255, 255, 255),
     "belly_line": (218, 226, 240), "spike": (250, 190, 208),
     "spike_dark": (226, 142, 168), "scarf": (238, 122, 158),
     "scarf_dark": (192, 78, 116), "cheek": (252, 176, 190),
     "nose": (190, 132, 150), "outline": (78, 86, 106)})
SKINS["xiaoju"] = _derive_partner_skin(
    "xiaomao", "xiaoju", "小橘", "XiaoJuDesktopPet",
    {"fur": (246, 168, 74), "orange": (232, 132, 48),
     "fish": (250, 204, 128), "fish_dark": (206, 142, 66),
     "outline": (96, 58, 34)})
SKINS["xiaozi"] = _derive_partner_skin(
    "dahu", "xiaozi", "小紫", "XiaoZiDesktopPet",
    {"hull": (174, 138, 226), "hull_dark": (128, 92, 182),
     "hull_light": (214, 188, 248), "hull_shadow": (96, 66, 144),
     "stripe": (232, 196, 122), "track": (128, 104, 164),
     "track_dark": (88, 68, 124), "metal": (196, 182, 220),
     "outline": (58, 42, 84)})


# ---------------------------------------------------------------- 皮肤展开
SKIN = ""
BASE_SKIN = ""   # v2.8.18：渲染造型的基底皮肤（换色伙伴指向被派生的原版）
APP_NAME = ""
APP_ID = ""
VERSION = ""
BASE_W = 0
BASE_H = 0
CENTER_X = 0.0
FOOT_Y = 0.0
BLINK_MIN = 0.0
BLINK_MAX = 0.0
WALK_SPEED = 0.0
PALETTE: dict[str, tuple[int, int, int]] = {}
LINES: dict[str, list[str]] = {}
STATUS_LABELS: dict[str, str] = {}
MENU: dict[str, str] = {}
MENU_ACTIVE_COLOR = ""
HAS_CANNON = False
ABOUT_BODY = ""
PICKUP_NAME = ""
PICKUP_KIND = ""
PICKUP_TOTAL = 0
PICKUP_GROWTH = 0.0
PICKUP_BASE = 0
PICKUP_SPAWN_MARGIN = 0
PICKUP_SEEK_DELAY_MIN = 0.0
PICKUP_SEEK_DELAY_MAX = 0.0
DEMO: dict = {}
HIT_BODY_POINT = (0, 0)
ZZZ: dict = {}
BUBBLE: dict = {}
HEARTS: dict = {}
STARS: dict = {}
DUST: dict = {}
SPRITE_IMAGE = ""   # 照片型皮肤用的贴图路径（相对 partners/）；程序化皮肤为空


def select_skin(name: str) -> str:
    """按名字展开皮肤常量（返回实际生效的皮肤名）。"""
    global SKIN, BASE_SKIN, APP_NAME, APP_ID, VERSION, BASE_W, BASE_H, CENTER_X, FOOT_Y
    global BLINK_MIN, BLINK_MAX, WALK_SPEED, PALETTE, LINES, STATUS_LABELS
    global MENU, MENU_ACTIVE_COLOR, HAS_CANNON, ABOUT_BODY
    global PICKUP_NAME, PICKUP_KIND, PICKUP_TOTAL, PICKUP_GROWTH, PICKUP_BASE
    global PICKUP_SPAWN_MARGIN, PICKUP_SEEK_DELAY_MIN, PICKUP_SEEK_DELAY_MAX
    global DEMO, HIT_BODY_POINT, ZZZ, BUBBLE, HEARTS, STARS, DUST
    global SPRITE_IMAGE

    name = (name or "xiaolv").strip().lower()
    if name not in SKINS:
        name = "xiaolv"
    cfg = SKINS[name]

    SKIN = name
    BASE_SKIN = cfg.get("base_skin", name)
    APP_NAME = cfg["app_name"]
    APP_ID = cfg["app_id"]
    VERSION = cfg["version"]
    BASE_W = cfg["base_w"]
    BASE_H = cfg["base_h"]
    CENTER_X = cfg["center_x"]
    FOOT_Y = cfg["foot_y"]
    BLINK_MIN = cfg["blink_min"]
    BLINK_MAX = cfg["blink_max"]
    WALK_SPEED = cfg["walk_speed"]
    PALETTE = cfg["palette"]
    LINES = cfg["lines"]
    STATUS_LABELS = cfg["status_labels"]
    MENU = cfg["menu"]
    MENU_ACTIVE_COLOR = cfg["menu_active_color"]
    HAS_CANNON = cfg["has_cannon"]
    ABOUT_BODY = cfg["about_body"]
    PICKUP_NAME = cfg["pickup"]["name"]
    PICKUP_KIND = cfg["pickup"]["kind"]
    PICKUP_TOTAL = cfg["pickup"]["total"]
    PICKUP_GROWTH = cfg["pickup"]["growth"]
    PICKUP_BASE = cfg["pickup"]["base"]
    PICKUP_SPAWN_MARGIN = cfg["pickup"]["spawn_margin"]
    PICKUP_SEEK_DELAY_MIN = cfg["pickup"]["seek_delay_min"]
    PICKUP_SEEK_DELAY_MAX = cfg["pickup"]["seek_delay_max"]
    DEMO = cfg["demo"]
    HIT_BODY_POINT = cfg["hit_body_point"]
    ZZZ = cfg["zzz"]
    BUBBLE = cfg["bubble"]
    HEARTS = cfg["hearts"]
    STARS = cfg["stars"]
    DUST = cfg["dust"]
    SPRITE_IMAGE = cfg.get("sprite_image", "")
    return name


def hex_color(name: str) -> str:
    """把调色板中的颜色转成 tkinter 需要的 #RRGGBB。"""
    r, g, b = PALETTE[name]
    return f"#{r:02x}{g:02x}{b:02x}"


# ---------------------------------------------------------------- 路径
BASE_DIR = Path(__file__).resolve().parent.parent

# 家族数据目录：与团子桌宠的 %APPDATA%\DeskCatPet 同根，伙伴各自再分一层，
# 两个皮肤互不串档；不可写时回退到项目目录（文件名带皮肤后缀防冲突）。
PARTNERS_DATA_ROOT = (
    Path(os.environ.get("APPDATA", str(Path.home()))) / "DeskCatPet" / "partners"
)


def state_candidates() -> list[Path]:
    appdata = PARTNERS_DATA_ROOT / APP_ID / STATE_NAME
    return [appdata, BASE_DIR / ("state_%s.json" % SKIN)]


def log_candidates() -> list[Path]:
    appdata = PARTNERS_DATA_ROOT / APP_ID / LOG_NAME
    return [appdata, BASE_DIR / ("pet_%s.log" % SKIN)]


def pid_file() -> Path:
    return PARTNERS_DATA_ROOT / APP_ID / "pid"


# 模块导入时即按环境变量（或默认小绿）选定皮肤；main.pyw / 工具入口
# 会先解析 --skin 并写入 PARTNER_SKIN 再导入本模块。
select_skin(os.environ.get("PARTNER_SKIN", "xiaolv"))
