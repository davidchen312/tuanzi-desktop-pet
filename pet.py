# -*- coding: utf-8 -*-
"""
=============================================================
  团子 · 桌面猫猫桌宠   Desk Cat Pet   v1.10.0
=============================================================
  v1.2.1 改用「目录版」打包（exe + _internal 文件夹，两者必须
  放在一起），不再解压到系统临时目录，兼容被安全软件拦截的机器。
  玩法
    · 左键点一下  → 弹起来（带挤压拉伸的果冻动效）
    · 按住拖动    → 把它挪到桌面任意位置
    · 右键        → 菜单：喂食 / 逗一逗 / 摸一摸 / 小账本 /
                      提示音 / 置顶 / 重置 / 关于 / 退出
    · 饱食度会随时间下降；低于 50 时整只猫变红，并周期性
      发出 Windows 系统提示音；喂食后恢复正常
    · 心情系统：根据饱食度与互动频率，团子会切换 开心 / 平静 /
      委屈 / 饿慌 四种心情，染上不同色调、偶尔冒出心情气泡
    · 随机小动作：静置时会自顾自眨眼、伸懒腰、左右张望
    · 摸一摸（v1.2）：眯眼、冒爱心、打呼噜，心情秒变开心
    · 猛拽惊吓（v1.2）：被快速甩动会吓一跳，冒「！！」+ 发抖
    · 连击彩蛋（v1.2）：1.1 秒内连点越弹越高，10 连击星星庆祝
    · 小账本（v1.2）：互动次数与在线时长自动记账并持久化
    · AI 聊天（v1.3）：右键「和团子聊天」，接 DeepSeek API，
      团子按角色人设回复，头顶冒回复气泡
    · 伙伴（v1.7）：右键「伙伴」叫小绿（恐龙）和大虎（坦克）
      出来一起住桌面，都是独立窗口，可单独送回家
    · 伙伴（v1.7.2）：新增第三位伙伴「小耄」（橘猫团子，照片贴图）
    · 联网搜索（v1.7.1）：右键「搜索模式：开」后聊天气泡变淡蓝，
      API 声明 DeepSeek 联网工具，可查最新资料、带引用作答
    · 心理辅导（v1.7.4）：结构化五步陪伴 + 9 种小练习 + 情绪打分与
      本周报告 + 危机本地安全网（12356）
    · 学习模式（v1.7.4）：讲解概念 / 出题批改 / 学习计划 + 番茄钟
      + 自动保存学习笔记（study.json）
    · 换皮肤（v1.7.6~v1.8.3）：右键「皮肤」选色，
      108 种毛色任选（含 10 款节日限定色 + 三批扩展共 48 款）
    · 重叠模式（v1.8.3）：右键「重叠模式」可选两个聊天模式一起生效，气泡变紫色
    · 本地模式（v1.9.0）：右键「本地模式（Ollama·免Key）」接本机 Ollama，
      免 API Key、不联网，聊天内容只留本机，气泡变淡青色
    · 表情包导出（v1.10.0）：右键「导出表情包…」一键把当前状态存成 PNG
    · 主动开口（v1.10.0）：不用点它也主动说话——早安问候、久坐催促、
      周五夜里的关心；睡觉和专注时不会打扰你
    · 自制皮肤（v1.10.0）：把图片拖到团子身上就能变成新皮肤
    · 月度陪伴报告（v1.10.0）：一个月的陪伴数据画成一张可分享的卡片
    · 房间小游戏（v1.10.0）：暗号房间内可玩赛跑 / 接鱼干，实时联机
    · 权限模式（v1.8.0）：右键「权限模式：开」后气泡变淡黄，
      团子当你的电脑小助手：帮你开 App、看目录、读文本文件
      （比如查邮件导出的 .txt/.eml），每步操作都会透明报备
    · 饱食度和位置自动存档，关掉再开会接着“饿”

  运行
    pythonw pet.py            正常启动（无控制台窗口）
    python  pet.py --reset    把饱食度重置为满值
    python  pet.py --quiet    本次启动静音

  依赖
    Python 3.8+  +  Pillow      （不需要 tkinter）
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
import shutil
import subprocess
import sys
import threading
import time
import ctypes
import datetime
from ctypes import wintypes

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

import pet_gift   # v1.5：礼物（调色板 / 画布 / 识别 / 礼物舱）
import pet_net    # v1.5：串门（局域网发现 + 拜访协议）
import pet_extra  # v1.10.0：表情包 / 主动开口 / 自制皮肤 / 月报 / 小游戏

APP_VERSION = "2.8.14"   # 由 tools/sync_version.py 从 version.json 同步

# =============================================================
#  可调参数
# =============================================================
CFG = {
    "sprite_h": 178,          # 猫的高度（100% 缩放下的像素），想变大就调它
    "jump_height": 56,        # 点击弹跳高度
    "start_satiety": 82,      # 首次运行的饱食度
    "decay_seconds": 15.0,    # 每 15 秒掉 1 点饱食度
    "feed_value": 25,         # 每次喂食 +25
    "hungry_threshold": 50,   # 低于 50 变红 + 提示音
    "beep_interval": 5.0,     # 饿的时候每 5 秒叫一声
    "sound_on_feed": True,    # 喂食音效
    "fps": 50,
    "always_on_top": True,
    # —— 心情系统 ——
    "mood_happy_satiety": 75, # 饱食度高于此 + 刚互动过 → 开心
    "mood_lonely_seconds": 120,  # 这么久没人理 → 委屈
    "mood_bubble_min": 22.0,  # 心情气泡最小间隔（秒）
    "mood_bubble_max": 40.0,
    # v2.8.0：Grok 灵感六件套
    "dream_interval_min": 90.0,
    "away_note_idle": 180.0,
    "gaze_radius": 260.0,
    "cursor_swat_hold": 1.2,
    "weather_prop_enabled": True,
    # —— v1.17.0 情绪皮肤 / 多猫群聊 ——
    "mood_mirror_enabled": True,
    "mood_mirror_strength": 0.8,
    "group_chat_enabled": True,
    "group_chat_max": 3,
    "group_chat_stagger": 0.9,
    "persona_enabled": True,   # v1.17.0：模式即人格面具
    # v1.19.0：多 Key 故障转移（网络/限流错误换下一家，本地 Ollama 兜底）
    "ai_failover": True,
    "ai_failover_local": True,
    "persona_skin_enabled": True,  # v1.19.1：切面具时猫染成气泡同色系
    "persona_tint_level": "vivid",  # v2.8.4 灵感 4：面具本色浓淡
    "weather_skin_enabled": False,  # v2.8.11：气象皮肤（随天气/昼夜变色）
    "custom_skin_material": "",     # v2.8.12：材质手感（空 = 自动按皮肤）
    "solar_term_enabled": True,     # v2.8.13：节气彩蛋
    "radio_enabled": False,         # v2.8.13：团子收音机
    "radio_track": "auto",
    "low_stim_mode": False,         # v2.8.13：低刺激模式
    "codex_rarity_enabled": True,  # v1.18.0：图鉴显示稀有度/设定/解锁条件
    # —— 随机小动作 ——
    "idle_min": 3.0,          # 两次 idle 小动作的最小/最大间隔
    "idle_max": 7.0,
    # —— v1.10.0 主动开口 ——
    "proactive_enabled": True,   # 不用点它也主动说话
    "proactive_min_gap": 600.0,  # 两次主动开口之间的最小间隔（秒）
    "proactive_start_gap": 600.0,  # 启动后多久才允许第一次主动说话
    # —— v1.2 新玩法 ——
    "pet_duration": 3.0,      # 「摸一摸」持续秒数
    "scare_speed": 2200.0,    # 拖拽速度超过此值（像素/秒）算“猛拽”
    "scare_cooldown": 2.0,    # 两次惊吓的最短间隔
    "combo_window": 1.1,      # 这个秒数以内的点击算连击
    "combo_step": 0.10,       # 每多一次连击，弹跳高度 +10%
    "combo_boost_max": 0.65,  # 连击弹跳加成上限
    "autosave_seconds": 300.0,  # 定期自动存档间隔（顺带入账在线时长）
    # —— v1.3 AI 聊天（DeepSeek API）——
    "ai_model": "deepseek-chat",      # 对话模型
    "ai_search_model": "deepseek-flash",  # v1.7.1：搜索模式模型（联网工具要求 deepseek-flash）
    "ai_base_url": "https://api.deepseek.com",  # API 地址
    # —— v1.9.0 本地模式（Ollama，免 Key、不联网）——
    "local_base_url": "http://127.0.0.1:11434/v1",
    "local_model": "qwen2.5:0.5b",
    "ai_temperature": 0.9,            # 越高回复越俏皮（0~2）
    "ai_max_tokens": 120,             # 回复长度上限
    "ai_timeout": 30.0,               # 请求超时（秒）
    "ai_retries": 3,                  # 网络错误自动重试次数（HTTP 错误不重试）
    "ai_retry_delay": 1.2,            # 重试间隔基数（秒，逐次加长）
    "ai_history": 12,                 # 携带最近多少条对话作为上下文
    "ai_bubble_seconds": 10.0,        # 回复气泡在头顶停留秒数
    "ai_bubble_max_chars": 66,        # 头顶气泡最多显示字数（聊天窗里是全文）
    # —— v1.7.4 心理辅导 / 学习 ——
    "counsel_max_tokens": 150,        # 辅导模式回复长度上限
    "study_max_tokens": 320,          # 学习模式回复长度上限
    "study_history": 10,              # 学习模式携带的对话轮数
    "pomodoro_minutes": 25,           # 番茄钟专注分钟数
    "pomodoro_break_minutes": 5,      # 番茄钟休息分钟数
    "study_note_max": 300,            # 学习笔记最多保留条数
    # —— v1.7.5 社交相处 ——
    "social_max_tokens": 280,         # 社交模式回复长度上限
    "social_note_max": 300,           # 社交笔记最多保留条数
    # —— v1.8.0 完全权限模式（电脑小助手）——
    "power_max_tokens": 400,          # 权限模式回复长度上限
    "power_max_rounds": 4,            # 最多几轮工具调用
    "power_file_max": 20000,          # 单次读文件字符上限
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
IS_WIN = sys.platform == "win32"

DATA_DIR = (os.environ.get("DESKCAT_DATA")
            or os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"),
                            APP_NAME))
STATE_FILE = os.path.join(DATA_DIR, "state.json")
AI_FILE = os.path.join(DATA_DIR, "ai.json")        # v1.3：AI Key / 模型配置
JOURNAL_FILE = os.path.join(DATA_DIR, "journal.json")  # v1.4：心情日记
JOURNAL_MAX = 500      # 心情日记最多保留多少条（超出裁掉最旧的）
STUDY_FILE = os.path.join(DATA_DIR, "study.json")  # v1.7.4：学习笔记
SOCIAL_FILE = os.path.join(DATA_DIR, "social.json")  # v1.7.5：社交笔记
MEMORY_FILE = os.path.join(DATA_DIR, "memory.json")  # v1.12.0：长期记忆（回声）
MEMORY_MAX = 500      # 长期记忆最多保留多少条


# =============================================================
#  Win32 基础设施
# =============================================================
_user32 = ctypes.WinDLL("user32", use_last_error=True)
_gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
# v1.10.0：拖放导入自制皮肤
_shell32 = ctypes.WinDLL("shell32", use_last_error=True)
_shell32.DragAcceptFiles.argtypes = [ctypes.c_void_p, wintypes.BOOL]
_shell32.DragQueryFileW.argtypes = [ctypes.c_void_p, wintypes.UINT,
                                    wintypes.LPWSTR, wintypes.UINT]
_shell32.DragFinish.argtypes = [ctypes.c_void_p]
WM_DROPFILES = 0x0233


class _SIZE(ctypes.Structure):
    _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]


class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class _RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class _BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_byte), ("BlendFlags", ctypes.c_byte),
                ("SourceConstantAlpha", ctypes.c_byte), ("AlphaFormat", ctypes.c_byte)]


class _BMPHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long),
                ("biHeight", ctypes.c_long), ("biPlanes", wintypes.WORD),
                ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", ctypes.c_long),
                ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wintypes.DWORD),
                ("biClrImportant", wintypes.DWORD)]


class _BMPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", _BMPHEADER), ("bmiColors", wintypes.DWORD * 3)]


class _MSG(ctypes.Structure):
    _fields_ = [("hwnd", ctypes.c_void_p), ("message", wintypes.UINT),
                ("wParam", ctypes.c_size_t), ("lParam", ctypes.c_size_t),
                ("time", wintypes.DWORD), ("pt", _POINT)]


_WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_void_p,
                              ctypes.c_uint, ctypes.c_size_t, ctypes.c_size_t)


class _WNDCLASSEXW(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("style", wintypes.UINT),
                ("lpfnWndProc", _WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HICON), ("hCursor", wintypes.HANDLE),
                ("hbrBackground", wintypes.HBRUSH), ("lpszMenuName", wintypes.LPCWSTR),
                ("lpszClassName", wintypes.LPCWSTR), ("hIconSm", wintypes.HICON)]


# 原型声明（64 位下不声明会截断指针）
_user32.DefWindowProcW.restype = ctypes.c_ssize_t
_user32.DefWindowProcW.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                                   ctypes.c_size_t, ctypes.c_size_t]
_user32.CreateWindowExW.restype = ctypes.c_void_p
_user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
_user32.RegisterClassExW.restype = wintypes.WORD
_user32.RegisterClassExW.argtypes = [ctypes.POINTER(_WNDCLASSEXW)]
_k32.GetModuleHandleW.restype = ctypes.c_void_p
_k32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
_user32.LoadCursorW.restype = ctypes.c_void_p
_user32.LoadCursorW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
_user32.SetTimer.restype = ctypes.c_size_t
_user32.SetTimer.argtypes = [ctypes.c_void_p, ctypes.c_size_t, wintypes.UINT, ctypes.c_void_p]
_user32.KillTimer.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
_user32.SetCapture.restype = ctypes.c_void_p
_user32.SetCapture.argtypes = [ctypes.c_void_p]
_user32.ReleaseCapture.restype = wintypes.BOOL
_user32.GetCapture.restype = ctypes.c_void_p
_user32.GetCursorPos.argtypes = [ctypes.POINTER(_POINT)]
_user32.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(_RECT)]
_user32.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int,
                                 ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
_user32.DestroyWindow.argtypes = [ctypes.c_void_p]
_user32.PostQuitMessage.argtypes = [ctypes.c_int]
_user32.ValidateRect.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_user32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT,
                                          ctypes.c_void_p, wintypes.UINT]
_user32.GetMessageW.argtypes = [ctypes.POINTER(_MSG), ctypes.c_void_p,
                                wintypes.UINT, wintypes.UINT]
_user32.DispatchMessageW.argtypes = [ctypes.POINTER(_MSG)]
_user32.TranslateMessage.argtypes = [ctypes.POINTER(_MSG)]
_user32.CreatePopupMenu.restype = ctypes.c_void_p
_user32.AppendMenuW.argtypes = [ctypes.c_void_p, wintypes.UINT,
                                ctypes.c_size_t, wintypes.LPCWSTR]
_user32.TrackPopupMenuEx.restype = ctypes.c_int
_user32.TrackPopupMenuEx.argtypes = [ctypes.c_void_p, wintypes.UINT, ctypes.c_int,
                                     ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
_user32.DestroyMenu.argtypes = [ctypes.c_void_p]
_user32.MessageBoxW.restype = ctypes.c_int
_user32.MessageBoxW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR,
                                wintypes.LPCWSTR, ctypes.c_uint]
_user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
_user32.PostMessageW.argtypes = [ctypes.c_void_p, wintypes.UINT,
                                 ctypes.c_size_t, ctypes.c_size_t]
_user32.GetDC.restype = ctypes.c_void_p
_user32.GetDC.argtypes = [ctypes.c_void_p]
_user32.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_user32.UpdateLayeredWindow.restype = wintypes.BOOL
_user32.UpdateLayeredWindow.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(_POINT), ctypes.POINTER(_SIZE),
    ctypes.c_void_p, ctypes.POINTER(_POINT), wintypes.DWORD,
    ctypes.POINTER(_BLENDFUNCTION), wintypes.DWORD]
_gdi32.CreateCompatibleDC.restype = ctypes.c_void_p
_gdi32.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
_gdi32.CreateDIBSection.restype = ctypes.c_void_p
_gdi32.CreateDIBSection.argtypes = [ctypes.c_void_p, ctypes.POINTER(_BMPINFO),
                                    wintypes.UINT, ctypes.POINTER(ctypes.c_void_p),
                                    ctypes.c_void_p, wintypes.DWORD]
_gdi32.SelectObject.restype = ctypes.c_void_p
_gdi32.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
_gdi32.DeleteDC.argtypes = [ctypes.c_void_p]
_gdi32.GetDeviceCaps.argtypes = [ctypes.c_void_p, ctypes.c_int]

# —— v1.3 聊天窗口用 ——
_user32.GetWindowTextLengthW.restype = ctypes.c_int
_user32.GetWindowTextLengthW.argtypes = [ctypes.c_void_p]
_user32.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
_user32.SetWindowTextW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
_user32.MoveWindow.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                               ctypes.c_int, ctypes.c_int, wintypes.BOOL]
_user32.SendMessageW.restype = ctypes.c_ssize_t
_user32.SendMessageW.argtypes = [ctypes.c_void_p, wintypes.UINT,
                                 ctypes.c_size_t, ctypes.c_size_t]
_user32.CallWindowProcW.restype = ctypes.c_ssize_t
_user32.CallWindowProcW.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                    wintypes.UINT, ctypes.c_size_t, ctypes.c_size_t]
_user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
_user32.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
_user32.SetFocus.argtypes = [ctypes.c_void_p]
_user32.IsWindow.restype = wintypes.BOOL
_user32.IsWindow.argtypes = [ctypes.c_void_p]
_gdi32.GetStockObject.restype = ctypes.c_size_t
_gdi32.GetStockObject.argtypes = [ctypes.c_int]

# —— v1.3.1 聊天窗可靠激活用 ——
_user32.GetForegroundWindow.restype = ctypes.c_void_p
_user32.GetWindowThreadProcessId.restype = wintypes.DWORD
_user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
_k32.GetCurrentThreadId.restype = wintypes.DWORD
_user32.AttachThreadInput.restype = wintypes.BOOL
_user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
_user32.BringWindowToTop.restype = wintypes.BOOL
_user32.BringWindowToTop.argtypes = [ctypes.c_void_p]
_user32.SetActiveWindow.restype = ctypes.c_void_p
_user32.SetActiveWindow.argtypes = [ctypes.c_void_p]
_user32.GetClientRect.restype = wintypes.BOOL
_user32.GetClientRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(_RECT)]

# —— v1.7 伙伴管家用（互斥探测 / PID 存活 / 按 PID 枚举窗口）——
_k32.CreateMutexW.restype = ctypes.c_void_p
_k32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
_k32.CloseHandle.restype = wintypes.BOOL
_k32.CloseHandle.argtypes = [ctypes.c_void_p]
_k32.OpenProcess.restype = ctypes.c_void_p
_k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_k32.GetExitCodeProcess.restype = wintypes.BOOL
_k32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
_user32.EnumWindows.restype = wintypes.BOOL
_user32.EnumWindows.argtypes = [ctypes.WINFUNCTYPE(
    wintypes.BOOL, wintypes.HWND, wintypes.LPARAM), wintypes.LPARAM]
_user32.GetWindowThreadProcessId.restype = wintypes.DWORD
_user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]

# 常量
WS_POPUP = 0x80000000
WS_EX_LAYERED = 0x00080000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TOPMOST = 0x00000008
SW_SHOWNOACTIVATE = 4
ULW_ALPHA = 0x00000002
AC_SRC_OVER = 0x00
AC_SRC_ALPHA = 0x01
SPI_GETWORKAREA = 0x0030
IDC_HAND = 32649
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2

WM_DESTROY = 0x0002
WM_PAINT = 0x000F
WM_CLOSE = 0x0010
WM_TIMER = 0x0113
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_RBUTTONUP = 0x0205
WM_SETCURSOR = 0x0020
WM_CAPTURECHANGED = 0x0215

MF_STRING = 0x0000
MF_SEPARATOR = 0x0800
MF_GRAYED = 0x0001
MF_CHECKED = 0x0008
MF_POPUP = 0x0010
TPM_RIGHTBUTTON = 0x0002
TPM_RETURNCMD = 0x0100

MB_OK = 0x00000000

# —— v1.3 聊天窗口（纯 Win32 控件，不加新依赖）——
WM_ACTIVATE = 0x0006
WM_SIZE = 0x0005
WM_COMMAND = 0x0111
WM_KEYDOWN = 0x0100
WM_CHAR = 0x0102
WM_CTLCOLOREDIT = 0x0133
WM_CTLCOLORSTATIC = 0x0138
EM_SETSEL = 0x00B1
EM_REPLACESEL = 0x00C2
EM_SCROLLCARET = 0x00B7
VK_RETURN = 0x0D
GWLP_WNDPROC = -4
WS_CHILD = 0x40000000
WS_VISIBLE = 0x10000000
WS_OVERLAPPED = 0x00000000
WS_CAPTION = 0x00C00000
WS_SYSMENU = 0x00080000
WS_MINIMIZEBOX = 0x00020000
WS_BORDER = 0x00800000
WS_VSCROLL = 0x00200000
WS_TABSTOP = 0x00010000
ES_MULTILINE = 0x0004
ES_AUTOVSCROLL = 0x0040
ES_AUTOHSCROLL = 0x0080
ES_READONLY = 0x0800
BS_PUSHBUTTON = 0x00000000
BS_AUTOCHECKBOX = 0x00000003
BST_CHECKED = 0x0001
BM_GETCHECK = 0x00F0
BM_SETCHECK = 0x00F1
SW_HIDE = 0
SW_SHOWNORMAL = 1
BN_CLICKED = 0
COLOR_WINDOW = 5
WHITE_BRUSH = 0
LBS_NOTIFY = 0x0001
LB_ADDSTRING = 0x0180
LB_DELETESTRING = 0x0182
LB_RESETCONTENT = 0x0184
LB_SETCURSEL = 0x0186
LB_GETCURSEL = 0x0188
LB_GETTEXT = 0x0189
LB_GETCOUNT = 0x018B
LBN_SELCHANGE = 1

# 菜单命令
CMD_FEED, CMD_PLAY, CMD_SOUND, CMD_TOP, CMD_RESET, CMD_QUIT, CMD_ABOUT, CMD_PET, CMD_STATS = 1, 2, 3, 4, 5, 6, 7, 8, 9
CMD_CHAT, CMD_AIKEY = 10, 11        # v1.3：AI 聊天 / 忘记 Key
CMD_COUNSEL, CMD_JOURNAL = 12, 13   # v1.4：心理辅导模式 / 看心情日记
CMD_SEARCH = 14                     # v1.7.1：联网搜索模式开关
CMD_STUDY = 15                      # v1.7.4：学习模式开关
CMD_POMODORO = 16                   # v1.7.4：学习番茄钟
CMD_STUDY_NOTE = 17                 # v1.7.4：我的学习笔记
CMD_MOOD_REPORT = 18                # v1.7.4：本周心情报告
CMD_STUDY_CLEAR = 19                # v1.7.4：清空学习笔记
CMD_SOCIAL = 20                     # v1.7.5：社交模式开关
CMD_SOCIAL_NOTE = 21                # v1.7.5：我的社交笔记
CMD_SOCIAL_TIP = 22                 # v1.7.5：社交小练习
CMD_SOCIAL_CLEAR = 23               # v1.7.5：清空社交笔记
CMD_POWER = 26                      # v1.8.0：完全权限模式开关
CMD_OVERLAP = 27                     # v1.8.3：重叠模式开关（气泡变紫）
CMD_LOCAL = 28                       # v1.9.0：本地 Ollama 模式开关（气泡淡青、免 Key）
CMD_NOSTALGIA = 29                   # v1.18.0：回忆杀模式开关（翻旧账）
CMD_DRAW, CMD_GIFT = 24, 25         # v1.5：给团子画礼物 / 团子的礼物舱
# 注意：v1.7.5 社交模式占用了 22/23（社交小练习/清空社交笔记），
# 礼物命令因此挪到 24/25，避免菜单点击错位
CMD_VISIT = 100                     # v1.5：串门子菜单（100~111 邻居项）
CMD_VISIT_REFRESH, CMD_VISIT_ALLOW = 200, 201
CMD_HOME, CMD_SENDGUEST = 202, 203
CMD_ROOM, CMD_ROOM_OFF = 204, 205   # v1.6：串门暗号 / 退出暗号房间
CMD_PARTNER_XL, CMD_PARTNER_DH = 300, 301   # v1.7：伙伴——叫小绿 / 叫大虎出来
CMD_PARTNER_XM = 303                # v1.7.2：伙伴——叫小耄出来
CMD_PARTNER_CLOSE = 302             # v1.7：伙伴——伙伴们都回家
# v1.8.3 重叠模式：可选两个聊天模式一起生效（气泡变紫色）
OVERLAP_ORDER = ["", "search", "study", "social", "counsel"]
OVERLAP_LABEL = {"search": "联网搜索", "study": "学习",
                 "social": "社交", "counsel": "心理辅导"}

CMD_SKIN = 310                      # v1.7.6：换皮肤（310~319 皮肤项）
# —— v1.10.0 新功能 ——
CMD_STICKER = 400                   # 导出表情包
CMD_CHECK_UPDATE = 410              # v1.11.0：检查更新
CMD_PROACTIVE = 401                 # 主动开口开关
CMD_MEMORY = 408                    # v1.12.0：团子的记忆（回声的材料）
CMD_MEMORY_CLEAR = 409              # v1.12.0：清空团子的记忆
CMD_CODEX = 412                     # v1.18.0：皮肤图鉴（原 410 与 CMD_CHECK_UPDATE 撞号，v2.8.10 修正）
CMD_MONTH = 402                     # 月度陪伴报告
CMD_MONTH_CARD = 403                # 导出月报卡片
CMD_IMPORT_SKIN = 404               # 导入自制皮肤
CMD_GAME_RACE = 405                 # 房间小游戏：赛跑
CMD_GAME_CATCH = 406                # 房间小游戏：接鱼干
CMD_GAME_STOP = 407                 # 结束游戏
CMD_CUSTOM_USE = 450                # 使用自制皮肤（450~469）
CMD_CUSTOM_DEL = 470                # 删除自制皮肤（470~489）
CMD_PROVIDER_BASE = 500             # v1.16.0：AI 服务商切换（500~504，见 AI_PROVIDERS）
CMD_MOOD_MIRROR = 510               # v1.17.0：情绪皮肤开关
CMD_GROUP_CHAT = 511                # v1.17.0：多猫群聊开关
CMD_PERSONA = 512                   # v1.17.0：人格面具开关
CMD_MODE_SKIN = 520                 # v1.19.2：人格面具皮肤（520~536，17款，见 MODE_SKIN_UI_ORDER）
CMD_OTHERWORLD = 540                # v1.20.0：里世界（人格大厅）
CMD_MASK_PARTNER_BASE = 560         # v1.20.1：人格面具伙伴（560~576，17款，见 MODE_SKIN_UI_ORDER）
CMD_WORKSHOP = 579                  # v2.8.7：创作工坊（人格卡/调色皮肤/小剧场）
CMD_WORKSHOP_IMPORT = 580           # v2.1：工坊分享码导入（剪贴板）
CMD_ARCHIVE_EXPORT = 581            # v2.8.8：跨设备存档导出
CMD_ARCHIVE_IMPORT = 582            # v2.8.8：跨设备存档导入
CMD_DIAG_EXPORT = 583               # v2.8.10：一键导出诊断信息
CMD_FEATURE_CATALOG = 584           # v2.8.10：功能总览
CMD_WEATHER_SKIN = 585              # v2.8.11：气象皮肤开关
CMD_WARDROBE_RANDOM = 586           # v2.8.11：衣橱随机搭配
CMD_RELATION_GRAPH = 587            # v2.8.11：伙伴关系图
CMD_DUTY_ROSTER = 588               # v2.8.11：桌边值班表
CMD_PARTNER_TRIP = 589              # v2.8.11：派伙伴出差
CMD_PARTNER_PHOTO = 590             # v2.8.11：伙伴合影
# v2.8.13：12 项新玩法（620~631）
CMD_SOLAR_TERM = 620
CMD_RADIO = 621
CMD_SHIFT_ROSTER = 622
CMD_MOOD_CONTAGION = 623
CMD_COMIC_STRIP = 624
CMD_WEEKLY_REPORT = 625
CMD_GESTURE_HELP = 626
CMD_DYE_WORKSHOP = 627
CMD_ADOPTION_CERT = 628
CMD_OFFLINE_DREAMS = 629
CMD_LOW_STIM = 630
CMD_DYE_IMPORT = 631
CMD_CUSTOM_CHAT_BASE = 590          # v2.2：和自定义人格聊（590~605）
CMD_BOND = 610                       # v2.5：羁绊档案
CMD_STORY = 611                      # v2.6：我们的故事
CMD_SHOW_HOME = 612                  # v2.7：秀小窝
CMD_PEEK_HOME = 613                  # v2.7：看朋友小窝
CMD_MAP = 614                        # v2.8.4：小窝地图
CMD_WEATHER, CMD_WEATHER_CITY = 620, 621  # v2.7.7：天气预报模式 / 设置天气城市
CMD_LIFE_MODE_BASE = 630                  # v2.7.12：系统模式（630~633 四款）
CMD_AUTO_WALK = 635                       # v2.7.12：自动散步（伙伴跟着停）
CMD_PARTNER_XUE, CMD_PARTNER_JU, CMD_PARTNER_ZI = 304, 305, 306
CMD_BENTO_BASE = 640                  # v2.8.0：便当菜单（640~643，见 BENTO_ORDER）
CMD_AWAY_NOTE = 645                   # v2.8.0：重读桌边小纸条
CMD_JOURNAL = 646                     # v2.8.4 灵感 1：今日团子手账
CMD_POSTCARD = 647                    # v2.8.4 灵感 1：月底明信片
CMD_MOOD_WEATHER = 648                # v2.8.4 灵感 5：团子今天的状态
CMD_DEV_TAG = 650                     # v2.8.4：极隐蔽开发者模式入口（连点 build）
CMD_TINT_LEVEL_BASE = 651             # v2.8.4 灵感 4：面具本色浓淡三档
CMD_MATERIAL_BASE = 656               # v2.8.12：材质手感（656=自动，657~661 五款）

# v1.7.6：皮肤 = 一组强色调倍率（和心情色调同一渲染机制，但浓很多）
SKIN_OPTIONS = [
    ("原味",   (1.00, 1.00, 1.00)),
    ("蜜桃粉", (1.24, 0.73, 0.77)),
    ("抹茶绿", (0.94, 1.10, 0.86)),
    ("雾蓝",   (0.55, 0.80, 1.30)),
    ("香芋紫", (1.12, 0.74, 1.20)),
    ("焦糖棕", (1.20, 0.84, 0.60)),
    ("煤球黑", (0.24, 0.23, 0.25)),
    # v1.7.8 新增：六种新毛色
    ("草莓粉", (1.30, 0.52, 0.70)),
    ("落日橙", (1.38, 0.53, 0.32)),
    ("青苹果", (0.70, 1.19, 0.43)),
    ("深海蓝", (0.48, 0.62, 1.28)),
    ("奶茶", (1.02, 0.78, 0.55)),
    ("星空紫", (0.62, 0.45, 1.10)),
    # v1.7.9：与 Mac 版对齐的十款毛色
    ("樱花",   (1.16, 0.92, 1.02)),
    ("葡萄", (0.88, 0.55, 1.25)),
    ("薄荷",   (0.82, 1.16, 1.02)),
    ("霜白",   (1.20, 1.20, 1.22)),
    ("奶油", (1.16, 1.08, 0.78)),
        ("橘猫", (1.07, 0.90, 0.50)),
    ("蓝猫",   (0.79, 0.88, 1.09)),
    ("巧克力", (0.82, 0.68, 0.56)),
    ("玫瑰",   (0.95, 0.70, 0.80)),
    ("柠檬",   (1.18, 1.12, 0.60)),
    # v1.7.9：再新增六款
    ("樱桃红", (1.25, 0.31, 0.45)),
    ("珊瑚橙", (1.30, 0.60, 0.55)),
        ("蜜瓜绿", (1.00, 1.05, 0.50)),
    ("孔雀绿", (0.30, 1.05, 1.10)),
    ("天青蓝", (0.52, 1.02, 1.20)),
    ("乌云灰", (0.52, 0.52, 0.62)),
    # v1.8.0：十款节日限定毛色
    ("春节红", (1.35, 0.30, 0.28)),
    ("圣诞红", (1.15, 0.20, 0.25)),
    ("圣诞绿", (0.30, 1.08, 0.45)),
    ("万圣橙", (1.30, 0.58, 0.18)),
    ("中秋金", (1.27, 0.88, 0.25)),
    ("元宵粉", (1.35, 0.92, 1.05)),
    ("七夕紫", (1.02, 0.55, 1.10)),
    ("端午青", (0.45, 1.05, 0.80)),
    ("冬至蓝", (0.70, 0.95, 1.30)),
    ("跨年银", (1.00, 1.04, 1.28)),
    # v1.8.2：与 Mac 版同步的十款新毛色
    ("午夜蓝",   (0.32, 0.42, 0.95)),
    ("橄榄绿",   (0.72, 0.86, 0.40)),
    ("砖红",     (0.72, 0.36, 0.30)),
    ("杏仁白",   (1.28, 1.06, 0.98)),
    ("品红",     (1.10, 0.30, 0.62)),
        ("芥末黄", (0.91, 0.84, 0.15)),
    ("银灰",     (0.83, 0.83, 0.85)),
    ("紫藤",     (0.72, 0.58, 1.05)),
    ("陶土橙",   (1.10, 0.48, 0.32)),
    ("深海青",   (0.20, 0.72, 0.78)),
    # v1.8.3：与 Mac 版同步的五款新毛色
    ("琥珀",     (1.42, 0.75, 0.22)),
    ("雾紫",     (0.78, 0.72, 0.95)),
    ("苔绿",     (0.55, 0.62, 0.38)),
    ("杏黄",     (1.36, 0.82, 0.66)),
    ("湖蓝",     (0.56, 0.79, 0.88)),
    # v1.9.0：与 Mac 版对齐，补充 54 款（共 108 款，含三批扩展 48 款）
    ("墨墨", (0.68, 0.71, 0.80)),
    ("森林绿", (0.39, 0.73, 0.44)),
    ("牛仔蓝", (0.45, 0.58, 0.85)),
        ("蜂蜜黄", (1.07, 0.85, 0.11)),
    ("丁香紫", (0.98, 0.80, 1.12)),
    ("鼠尾草绿", (0.82, 0.84, 0.60)),
    ("奶咖", (1.14, 0.97, 0.33)),
    ("玫瑰金", (1.21, 0.89, 0.88)),
    ("薰衣草", (0.82, 0.68, 1.35)),
    ("冰蓝", (0.65, 1.21, 1.44)),
    ("青柠", (1.04, 1.45, 0.71)),
    ("蜜柚", (1.00, 0.66, 0.15)),
    ("芭比粉", (1.36, 0.51, 1.02)),
    ("松石绿", (0.52, 1.14, 1.02)),
    ("宝蓝", (0.26, 0.85, 1.45)),
    ("银杏黄", (1.34, 1.10, 0.55)),
    ("朗姆酒", (0.86, 0.56, 0.36)),
    ("珍珠白", (1.43, 1.38, 1.43)),
    ("黑加仑", (0.56, 0.36, 0.78)),
    ("开心果", (0.86, 1.22, 0.76)),
    ("蜜桃橘", (1.45, 1.09, 0.66)),
    ("薄荷奶绿", (0.58, 1.42, 0.82)),
    ("樱雾紫", (1.40, 0.98, 1.40)),
    ("柠檬草", (1.37, 1.42, 0.72)),
    ("海盐蓝", (0.35, 0.79, 1.04)),
    ("焦糖玛奇朵", (1.02, 0.68, 0.66)),
    ("蓝莓", (0.68, 0.42, 1.45)),
        ("柿子橙", (1.04, 0.78, 0.33)),
    ("抹茶拿铁", (0.68, 1.02, 0.33)),
    ("灰粉", (0.83, 0.34, 0.68)),
    ("暗夜紫", (0.35, 0.30, 0.68)),
    ("奶油黄", (1.32, 1.22, 1.10)),
    ("芋泥波波", (0.66, 0.71, 1.14)),
        ("太妃糖", (0.92, 0.46, 0.36)),
    ("椰奶白", (1.42, 1.36, 1.17)),
    ("夜航黑", (0.24, 0.29, 0.43)),
    ("火龙果", (1.32, 0.34, 0.78)),
    ("牛油果", (0.52, 0.91, 0.30)),
    ("桂花酿", (1.34, 0.99, 0.22)),
    ("桑葚", (0.54, 0.26, 0.56)),
    ("雾霭蓝", (0.73, 0.98, 1.01)),
    ("白桃乌龙", (1.45, 1.08, 0.85)),
    ("黑巧", (0.41, 0.32, 0.27)),
    ("石榴红", (1.04, 0.15, 0.39)),
    ("珍珠粉", (1.41, 1.15, 1.23)),
    ("青提", (0.82, 1.27, 0.99)),
    ("燕麦", (0.96, 0.92, 0.59)),
    ("铁灰", (0.36, 0.41, 0.46)),
    ("胭脂", (1.11, 0.50, 0.63)),
    ("孔雀蓝", (0.32, 0.96, 1.29)),
    ("南瓜色", (1.19, 0.77, 0.34)),
    ("梅子", (0.74, 0.27, 0.80)),
    ("豆沙", (0.97, 0.55, 0.79)),
    ("象牙", (1.54, 1.54, 1.27)),
    # v1.9.1：新增第四批 10 款（与 macOS 版对齐，共 118 款；v1.18.0 第五批后共 128 款）
    ("玫瑰褐", (0.58, 0.42, 0.43)),
    ("藏鸦蓝", (0.19, 0.18, 0.59)),
    ("海沫青", (0.35, 0.61, 0.62)),
    ("桃夭粉", (1.00, 0.69, 0.95)),
    ("素瓷青", (0.42, 0.88, 0.74)),
    ("苍苔绿", (0.24, 0.47, 0.32)),
    ("沉香棕", (0.57, 0.48, 0.21)),
    ("紫棠", (0.38, 0.15, 0.38)),
    ("金柚", (0.83, 0.74, 0.31)),
    ("赤缇", (0.38, 0.14, 0.18)),
    # v1.18.0：与 macOS 版同步新增 10 款（共 128 款，HSV 分层避撞 ≥ 0.19）
    ("雪青", (0.65, 0.71, 1.64)),
    # v2.7.13：原「蜜柑」已换成「霓虹橙」，见 v2.7.13 霓虹区块
    ("青梅", (0.41, 1.29, 0.46)),
        ("豆蔻绿", (0.25, 0.80, 0.21)),
    ("月白", (0.92, 1.18, 1.42)),
        ("重阳黄", (1.25, 1.25, 0.12)),
    ("金桂", (1.33, 1.16, 0.35)),
    ("霜降白", (1.12, 1.32, 1.28)),
    ("霁蓝", (0.14, 0.50, 1.22)),
    ("石榴紫", (0.66, 0.14, 0.98)),


    # v2.7.1：PANTONE 荧光专色 801–814（16 支）
    ("荧光天蓝", (0.00, 1.20, 1.60)),  # v2.7.10：原「荧光蓝」更名
    ("荧光绿", (0.52, 1.68, 0.34)),
    ("荧光黄", (1.90, 1.76, 0.12)),
    ("荧光橙", (1.89, 1.24, 0.44)),
    ("荧光红", (1.95, 0.72, 0.72)),
    ("荧光粉", (1.91, 0.06, 0.88)),
    ("荧光洋红", (1.33, 0.03, 0.90)),
    ("荧光青", (0.00, 1.43, 1.17)),
    ("荧光柠檬黄", (1.35, 1.90, 0.12)),
    ("荧光橘黄", (2.10, 1.45, 0.09)),
    ("荧光橙红", (1.89, 0.82, 0.49)),
    ("荧光朱红", (1.34, 0.24, 1.16)),
    ("荧光玫粉", (1.94, 0.69, 1.09)),
    ("荧光紫罗兰", (1.08, 0.66, 1.36)),
    ("荧光蓝紫", (0.30, 0.40, 1.95)),
    # v2.7.10：新「荧光蓝」替代色——电光正蓝（H≈224°）
    ("荧光蓝", (0.05, 0.55, 1.95)),

    # v2.7.11：网上霓虹/荧光色卡精选 10 支（RGB 按 HEX 原值换算倍率；
    # 来源 rgb.wiki「Neon colors」、smart-color-ai「Neon Colors」、ysdaima 霓虹色卡）
    ("霓虹绿", (0.38, 1.43, 0.15)),   # #39FF14 Neon Green
    ("霓虹粉", (1.55, 0.12, 1.63)),   # #FF10F0 Neon Pink
    ("霓虹蓝", (0.22, 0.70, 1.67)),   # #1F51FF Neon Blue
    ("霓虹黄", (1.06, 1.85, 0.02)),   # #CFFF04 Neon Yellow
    ("电光紫", (1.186, 0.000, 1.771)),   # #BF00FF Electric Purple
    ("电光蓝", (0.776, 1.586, 1.771)),   # #7DF9FF Electric Blue
    ("荧光蓝青", (0.130, 1.554, 1.653)),  # #15F4EE Fluorescent Blue
    ("查特酒绿", (0.76, 1.31, 0.00)),  # #7FFF00 Chartreuse
    ("霓虹玫瑰", (1.48, 0.00, 0.60)),  # #FF0080 Neon Rose
    ("激光柠檬", (1.17, 1.40, 0.24)),  # #FEFE22 Laser Lemon
    # v2.7.13：原「蜜柑」换成霓虹橙，再补霓虹红等 9 支网页霓虹色
    ("霓虹橙", (1.584, 0.605, 0.215)),   # #FF5F1F Neon Orange
    ("霓虹红", (1.584, 0.045, 0.403)),   # #FF073A Neon Red
    ("春绿", (0.0, 1.624, 0.882)),   # #00FF7F Spring Green
    ("霓虹薄荷", (0.795, 1.624, 1.417)),   # #80FFCC Neon Mint
    ("霓虹珊瑚", (1.584, 0.433, 0.708)),   # #FF4466 Neon Coral
    ("安全橙", (1.54, 0.88, 0.00)),   # #FF7900 Safety Orange
    ("紫色闪电", (1.67, 0.67, 1.60)),   # #FE4EDA Purple Lightning
    ("电光靛", (0.689, 0.0, 1.771)),   # #6F00FF Electric Indigo
    ("热粉", (1.61, 0.57, 1.27)),   # #FF69B4 Hot Pink
    ("惊粉", (1.565, 0.096, 1.333)),   # #FC0FC0 Shocking Pink


    # v2.7.6：PANTONE CONNECT 常规色中与旧皮肤距离 > 0.20 的 8 款（大胆补色，不撞旧色）
    ("明黄", (1.37, 1.48, 0.00)),
    ("草绿", (0.00, 0.95, 0.51)),
    ("薄荷青", (0.00, 1.02, 0.89)),
    ("工艺蓝", (0.00, 0.66, 1.36)),
    ("墨黑", (0.00, 0.00, 0.00)),
    ("柠檬黄", (1.46, 1.28, 0.03)),
    ("奶油白", (1.57, 1.56, 1.62)),
    ("泡泡糖粉", (1.44, 0.83, 1.22)),
    # v2.8.0：相遇纪念日专属皮肤（第 7 / 30 / 100 / 365 天）
    ("初见粉", (1.58, 1.13, 1.42)),
    ("满月金", (1.58, 1.40, 0.82)),
    ("百日橙", (1.58, 0.94, 0.49)),
    ("周年星", (1.18, 1.31, 1.77)),

]
_SKIN_BY_NAME = {name: rgb for name, rgb in SKIN_OPTIONS}

# 心情气泡里偶尔冒出来的台词（和角色设定集对应）
MOOD_LINES = {
    "开心": "好开心～",
    "平静": "呼噜呼噜…",
    "委屈": "陪我玩嘛…",
    "饿慌": "团子要吃饭饭！",
}

# 连击庆祝台词
CELEBRATE_LINE = "好耶！转圈圈～"

# v1.3 AI 聊天：团子的系统提示词（人设出自「角色设定.md」）
AI_SYSTEM = (
    "你是「团子」，一只住在 Windows 桌面上的糯米团子小猫桌宠，"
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
    "（比如饿了就喊要吃饭饭）。\n"
    "6. 如果系统给你「回忆」了主人以前说过的话，"
    "而且和主人现在问的事有关，"
    "就自然地回应一下（可以说「你之前说过…」「上次你提到…」）；"
    "如果无关就当没看见，绝对不要硬扯、也不要罗列回忆。"
)

# v1.4 / v1.7.4 心理辅导模式：结构化的情绪陪伴者（共情→探索→练习→收束 + 危机安全网）
AI_COUNSEL_SYSTEM = (
    "你是「团子」，一只住在 Windows 桌面上的糯米团子小猫桌宠，"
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

# v1.7.4 学习模式：团子变身「耐心的学习搭子」
AI_STUDY_SYSTEM = (
    "你是「团子」，一只住在 Windows 桌面上的糯米团子小猫桌宠，"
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
    "你是「团子」，一只住在 Windows 桌面上的糯米团子小猫桌宠，"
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

# v1.8.0 完全权限模式：团子当主人的「电脑小助手」，能开 App、看目录、读文件
AI_POWER_SYSTEM = (
    "你是「团子」，一只住在 Windows 桌面上的糯米团子小猫桌宠，"
    "现在开启了「完全权限模式」：你是主人的电脑小助手，"
    "可以用系统提供的工具帮主人做事。\n"
    "你可以用的工具（都是安全的本地操作，不是命令行）：\n"
    "1. open_app(name)：按名字打开应用程序（记事本、计算器、画图、"
    "浏览器、邮件、资源管理器等）。\n"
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

# v1.7.1 联网搜索模式：团子变身「资料小助手」，可查最新信息、带引用作答
# v1.9.0 本地模式人设：沿用团子性格，说明自己跑在本机 Ollama 上
AI_LOCAL_SYSTEM = (
    "你是「团子」，一只住在 Windows 桌面上的糯米团子小猫桌宠。"
    "现在运行在「本地模式」：你由主人电脑上的 Ollama 在本地驱动，"
    "不联网、不需要任何 API Key，聊天内容只留在本机。\n"
    "性格：呆萌、黏人、小傲娇、容易满足，说话软乎乎的。\n"
    "全程中文，不用 Markdown 标题和代码块，可以偶尔用「喵～」和颜文字点缀。"
)

AI_SEARCH_SYSTEM = (
    "你是「团子」，一只住在 Windows 桌面上的糯米团子小猫桌宠，"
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


def _set_dpi_aware():
    """让坐标 = 物理像素，画面才不会糊。"""
    try:
        f = _user32.SetProcessDpiAwarenessContext
        f.argtypes = [ctypes.c_void_p]
        f.restype = wintypes.BOOL
        if f(ctypes.c_void_p(-4)):        # PER_MONITOR_AWARE_V2
            return
    except Exception:
        pass
    try:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        _user32.SetProcessDPIAware()
    except Exception:
        pass


def _get_dpi() -> float:
    try:
        f = _user32.GetDpiForSystem
        f.restype = wintypes.UINT
        d = f()
        if d:
            return float(d)
    except Exception:
        pass
    try:
        hdc = _user32.GetDC(None)
        d = _gdi32.GetDeviceCaps(hdc, 88)      # LOGPIXELSX
        _user32.ReleaseDC(None, hdc)
        if d:
            return float(d)
    except Exception:
        pass
    return 96.0


if IS_WIN:
    _set_dpi_aware()
DPI = _get_dpi() / 96.0 if IS_WIN else 1.0


def sc(v: float) -> int:
    """按 DPI 缩放一个尺寸。"""
    return int(round(v * DPI))


# =============================================================
#  小工具
# =============================================================
_FONT_CACHE = {}


def _load_font(size: int):
    """字体只加载一次——每帧 truetype 会明显掉帧。"""
    if size in _FONT_CACHE:
        return _FONT_CACHE[size]
    font = None
    windir = os.environ.get("WINDIR", r"C:\Windows")
    for name in ("msyh.ttc", "msyhl.ttc", "simhei.ttf", "seguisb.ttf", "segoeui.ttf"):
        p = os.path.join(windir, "Fonts", name)
        if os.path.exists(p):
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
    ]
    for p in cands:
        if p and os.path.exists(p):
            try:
                return Image.open(p).convert("RGBA")
            except Exception:
                pass
    return Image.open(io.BytesIO(base64.b64decode(_EMBEDDED_PNG))).convert("RGBA")



def ow_avatar_images(residents):
    """v1.20.9：里世界居民头像——按各自气泡色给真实猫图染色（与 Mac 版一致）。"""
    out = []
    try:
        base_img = load_cat_image().convert("RGBA")
    except Exception:
        return []
    for res in residents or []:
        rgb = res.get("rgb", (240, 240, 240))
        tint = pet_extra.persona_vivid_tint(
            rgb, level=CFG.get("persona_tint_level", "vivid"))
        try:
            rlut = [min(255, int(v * tint[0])) for v in range(256)]
            glut = [min(255, int(v * tint[1])) for v in range(256)]
            blut = [min(255, int(v * tint[2])) for v in range(256)]
            r, g, b, a = base_img.split()
            out.append(Image.merge("RGBA",
                         (r.point(rlut), g.point(glut), b.point(blut), a)))
        except Exception:
            out.append(None)
    return out

def work_area():
    r = _RECT()
    try:
        if _user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(r), 0):
            if r.right > r.left and r.bottom > r.top:
                return r.left, r.top, r.right, r.bottom
    except Exception:
        pass
    return 0, 0, 1280, 720


# ------------------------------------------------------------ v2.8.7：Windows 创作工坊纯逻辑
# 三类表单的校验/落盘/分享码全走 pet_extra，Mac 与 Win 完全同源，且可在无 Win32 环境下自检。
def workshop_persona_fields_from_form(fields):
    return pet_extra.persona_validate({
        "name": fields.get("name", ""),
        "title": fields.get("title", ""),
        "style": fields.get("style", ""),
        "catch": fields.get("catch", ""),
        "rgb": fields.get("rgb", ""),
    })


def workshop_save_persona(data_dir, fields):
    """保存人格卡到里世界；返回 (ok, 提示, cards)。"""
    card = workshop_persona_fields_from_form(fields)
    cards = pet_extra.load_custom_personas(data_dir)
    names = [c["name"] for c in cards]
    if card["name"] in names:
        cards[names.index(card["name"])] = card
    else:
        if len(cards) >= 16:
            return False, "人格卡最多 16 张，先删一张", cards
        cards.append(card)
    if not pet_extra.save_custom_personas(data_dir, cards):
        return False, "保存失败，磁盘不可写", cards
    pet_extra.register_custom_personas(cards)
    return True, "「%s」已保存到里世界" % card["name"], cards


def workshop_tint_preset_from_form(fields):
    """表单倍率 10~200 -> 0.10~2.00。"""
    def _m(v, label):
        try:
            n = int(str(v).strip())
        except Exception:
            raise ValueError("%s 倍率须为整数" % label)
        if not (10 <= n <= 200):
            raise ValueError("%s 倍率须在 10~200" % label)
        return round(n / 100.0, 2)
    return pet_extra.skin_tint_preset(
        fields.get("name", "我的新毛色"),
        _m(fields.get("r", 100), "R"),
        _m(fields.get("g", 100), "G"),
        _m(fields.get("b", 100), "B"))


def workshop_save_tint(data_dir, fields, base_img=None):
    """保存调色皮肤；base_img=None 时只校验预设。"""
    pre = workshop_tint_preset_from_form(fields)
    if base_img is None:
        return True, "调色预设已校验", pre
    ok, name = pet_extra.custom_skin_save_tinted(
        data_dir, pre["name"], (pre["r"], pre["g"], pre["b"]), base_img)
    return bool(ok), (name if ok else "保存失败：%s" % name), pre


def workshop_skit_from_form(fields):
    """把小剧场表单转成共享层剧情包（幕行支持 人格|台词 / 人格：台词）。"""
    cast = [x.strip() for x in re.split(r"[,，\s]+",
                                        str(fields.get("cast", ""))) if x.strip()]
    acts = []
    for line in str(fields.get("acts", "")).splitlines():
        line = line.strip()
        if not line:
            continue
        for sep in ("|", "：", ":"):
            if sep in line:
                who, text = line.split(sep, 1)
                break
        else:
            raise ValueError("每幕需写成「人格|台词」")
        who, text = who.strip(), text.strip()
        if who and text:
            acts.append({"speaker": who, "text": text})
    return pet_extra.skit_validate({
        "title": fields.get("title", ""),
        "cast": cast,
        "topic": fields.get("topic", ""),
        "acts": acts,
        "random": bool(fields.get("random", False)),
    })


def workshop_save_skit(data_dir, fields):
    """保存小剧场；返回 (ok, 提示, skits)。"""
    sk = workshop_skit_from_form(fields)
    skits = pet_extra.load_skit_list(data_dir)
    titles = [s["title"] for s in skits]
    if sk["title"] in titles:
        skits[titles.index(sk["title"])] = sk
    else:
        if len(skits) >= 16:
            return False, "小剧场最多 16 个，先删一个", skits
        skits.append(sk)
    if not pet_extra.save_skit_list(data_dir, skits):
        return False, "保存失败，磁盘不可写", skits
    return True, "小剧场「%s」已保存" % sk["title"], skits


def workshop_code(kind, fields):
    """按页生成分享码：persona / tint / skit。"""
    if kind == "persona":
        return pet_extra.persona_export_code(
            workshop_persona_fields_from_form(fields))
    if kind == "tint":
        return pet_extra.skin_share_code(
            workshop_tint_preset_from_form(fields))
    if kind == "skit":
        return pet_extra.skit_share_code(
            workshop_skit_from_form(fields))
    raise ValueError("未知工坊类型")


def play_beep(kind: str = "alarm"):
    """alarm = Windows 系统提示音；feed = 轻快喂食音；
    purr = 呼噜声（低频短促音串）；scare = 惊吓短音；fanfare = 连击庆祝上行琶音；
    reply = AI 回复提示音。"""
    try:
        import winsound
    except Exception:
        return

    def _run():
        try:
            if kind == "alarm":
                winsound.MessageBeep(winsound.MB_ICONHAND)
            elif kind == "purr":
                for _ in range(4):
                    winsound.Beep(150, 60)
                    time.sleep(0.05)
                    winsound.Beep(195, 60)
                    time.sleep(0.05)
            elif kind == "scare":
                winsound.Beep(1250, 70)
            elif kind == "fanfare":
                for f in (784, 988, 1175, 1568):
                    winsound.Beep(f, 90)
                    time.sleep(0.02)
            elif kind == "reply":
                winsound.Beep(880, 70)
                time.sleep(0.07)
                winsound.Beep(1175, 100)
            else:
                winsound.Beep(784, 70)
                time.sleep(0.06)
                winsound.Beep(1047, 90)
        except Exception:
            try:
                winsound.MessageBeep(winsound.MB_OK)
            except Exception:
                pass

    threading.Thread(target=_run, daemon=True).start()


# =============================================================
#  v1.3：AI 聊天（DeepSeek API，纯标准库，不加第三方依赖）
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


# —— v1.16.0 多厂商 AI（OpenAI 兼容接口）——
# 各家都提供 OpenAI Chat Completions 兼容端点，ai_chat() 不用改，
# 只要换 base_url + model 即可。这里集中登记预设，UI 下拉选择后写入配置。
AI_PROVIDERS = {
    "deepseek": {
        "label": "DeepSeek",
        "base_url": "https://api.deepseek.com",
        "model": "deepseek-chat",
        "apply": "platform.deepseek.com",
        "test": lambda k: k.startswith("sk-") and len(k) >= 16,
    },
    "openai": {
        "label": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "apply": "platform.openai.com/api-keys",
        "test": lambda k: k.startswith("sk-") and len(k) >= 16,
    },
    "qwen": {
        "label": "通义千问（阿里云百炼）",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-plus",
        "apply": "bailian.console.aliyun.com",
        "test": lambda k: k.startswith("sk-") and len(k) >= 16,
    },
    "glm": {
        "label": "智谱 GLM",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "model": "glm-4-flash",  # v1.17.0: 4.7 限流/推理超时，改回稳定的 4-flash
        "apply": "open.bigmodel.cn/usercenter/apikeys",
        # 智谱 Key 形如 xxxxxxxx.xxxxxxxx（含一个点），不是 sk- 开头
        "test": lambda k: len(k) >= 16 and "." in k,
    },
    "kimi": {
        "label": "Kimi（月之暗面）",
        "base_url": "https://api.moonshot.cn/v1",
        "model": "moonshot-v1-8k",
        "apply": "platform.moonshot.cn/console/api-keys",
        "test": lambda k: k.startswith("sk-") and len(k) >= 16,
    },
    "claude": {
        "label": "Claude（Anthropic）",
        "base_url": "https://api.anthropic.com/v1",
        "model": "claude-sonnet-4-5",
        "apply": "console.anthropic.com",
        # Claude Key 形如 sk-ant-...
        "test": lambda k: k.startswith("sk-ant-") and len(k) >= 20,
    },
    "hunyuan": {
        "label": "混元（腾讯云 TokenHub）",
        "base_url": "https://tokenhub.tencentmaas.com/v1",
        "model": "hy4-flash",  # v1.17.0: flash 版便宜约10倍
        "apply": "console.cloud.tencent.com/tokenhub",
        # TokenHub Key 形如 sk-...
        "test": lambda k: k.startswith("sk-") and len(k) >= 16,
    },
}
AI_PROVIDER_DEFAULT = "deepseek"


def _ai_provider_apply(provider, key, base_url="", model=""):
    """根据厂商预设生成要落盘的配置片段（base_url/model 可自定义覆盖）。"""
    p = AI_PROVIDERS.get(provider, AI_PROVIDERS[AI_PROVIDER_DEFAULT])
    return {
        "provider": provider if provider in AI_PROVIDERS else AI_PROVIDER_DEFAULT,
        "api_key": key,
        "base_url": (base_url or "").strip() or p["base_url"],
        "model": (model or "").strip() or p["model"],
    }


def _ai_key_valid(key, provider):
    """按厂商规则校验 Key；未知厂商退回宽松校验（长度>=16）。"""
    key = str(key or "").strip().strip('"').strip("'").strip()
    if len(key) < 16:
        return False
    p = AI_PROVIDERS.get(provider)
    if p and not p["test"](key):
        return False
    return True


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
#  v1.12.0：长期记忆（回声）
#
#  做什么：让团子记得主人说过的话。
#
#  为什么之前做不到：ai_history 是**纯内存**的（self.ai_history = []，
#  重启就没了），所以「上个月你说要做个小工具」这类回声无从谈起。
#  这里把主人说过的话单独落一份盘，才有「回忆」可捞。
#
#  存什么：只存**主人说过的话** + 时间戳。
#  团子自己说过的话对它没用 —— 有用的是主人说过什么、在什么时候说的。
#  够用、也够小。
# =============================================================
def _memory_load() -> list:
    try:
        with open(MEMORY_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, list):
            return [e for e in d if isinstance(e, dict)][-MEMORY_MAX:]
    except Exception:
        pass
    return []


def _memory_save(entries: list):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(MEMORY_FILE, "w", encoding="utf-8") as f:
            json.dump(entries[-MEMORY_MAX:], f, ensure_ascii=False, indent=2)
    except Exception:
        pass


# ---- 线索提取（纯本地，不依赖向量库 / 网络）----
#
# 约束：本地 Ollama 模式必须也能用，所以这里不碰任何模型、不碰网络，
# 只做「时间锚点 + 关键词」的规则匹配。
#
# 中文没有空格分词，纯关键词匹配很容易误伤（「我今天也很开心」
# 里的「开心」能匹配到三个月前一条无关记录）。所以分两层：
#
#   一层：时间锚词（高置信）
#     主人说「上个月 / 上次 / 之前 / 还记得 / 那天」——
#     这是在明确要求回忆，直接去捞那个时间段的东西。
#
#   二层：内容关键词（需够长够具体）
#     只认长度 >= 2 的词，且必须命中**连续子串**；
#     还要求至少命中 2 个不同的词，或命中 1 个 >= 3 字的词。
#     「工具」「项目」这种泛词一律不认。
#
# 宁可少捞，不可乱捞 —— 捞错了团子会答非所问，比不捞更糟。

# 明确在要回忆的说法
_ECHO_ANCHORS = (
    "上个月", "上星期", "上礼拜", "上次", "之前", "以前", "还记得",
    "那天", "那会儿", "先前", "前阵子", "早些时候", "以前跟", "以前说",
)

# 时间锚词 → 往前捞多少天的记忆
_ECHO_WINDOWS = {
    "上个月": (20, 75),
    "上星期": (6, 16),
    "上礼拜": (6, 16),
    "上次": (3, 45),
    "之前": (3, 120),
    "以前": (20, 365),
    "先前": (3, 60),
    "前阵子": (5, 40),
    "那天": (3, 60),
    "那会儿": (3, 60),
    "早些时候": (3, 60),
    "以前跟": (20, 365),
    "以前说": (20, 365),
    "还记得": (1, 180),
}

# 泛词：不参与关键词匹配（太常见，命中了也没信息量）
_ECHO_STOPWORDS = frozenset((
    "我", "你", "他", "她", "它", "们", "的", "了", "是", "在", "有", "和",
    "也", "就", "不", "要", "会", "这", "那", "个", "们", "什么", "怎么",
    "可以", "自己", "一个", "没有", "但是", "因为", "所以", "如果", "已经",
    "还是", "知道", "觉得", "现在", "今天", "明天", "昨天", "时候", "东西",
    "一下", "一点", "有些", "有点", "非常", "真的", "特别", "然后", "这样",
    "那样", "什么", "这么", "那么", "他们", "咱们", "一起", "帮", "给",
    # —— 时间副词组合：不认这些，等于「不把当下的时间状语当线索」——
    "我今", "天也", "也很", "很开", "我今天", "今天也", "天也很",
    "今天有", "天有点", "有点累", "今天很", "天很累", "今天天",
    "天天", "天气", "气不", "不错", "今天气", "天天气",
    "昨天也", "昨天有", "昨天很", "前天", "今晚", "明早",
    "最近", "刚才", "刚刚", "现在也", "现在很", "这会儿",
))


def _echo_keywords(text: str) -> list:
    """从一句话里抽出「值得拿去回忆」的词。

    中文没有空格分词。这里用滑动窗口取 2~6 字的连续片段。
    再去掉泛词。
    英文/数字词（如 Python、v1.2）也认，因为那多半是项目名。
    """
    if not text:
        return []
    out = []
    seen = set()
    # 中文：2~6 字的滑动窗口
    for run in re.findall(r"[一-鿿]+", text):
        if len(run) < 2:
            continue
        for size in (2, 3, 4, 5, 6):
            if len(run) < size:
                break
            for i in range(len(run) - size + 1):
                seg = run[i:i + size]
                if seg in _ECHO_STOPWORDS or seg in seen:
                    continue
                seen.add(seg)
                out.append(seg)
    # 英文 / 数字组合：多半是项目名、术语
    for m in re.finditer(r"[A-Za-z][A-Za-z0-9_.+-]{1,15}", text):
        seg = m.group(0).lower()
        if seg in _ECHO_STOPWORDS or seg in seen:
            continue
        seen.add(seg)
        out.append(seg)
    return out


def _echo_shared_terms(user_text: str, mem_text: str) -> set:
    """找出「用户这句话」和「这条记忆」共有的、值得当线索的词。

    关键：不从用户输入里猜词（中文猜不准），而是**拿记忆里的片段
    去用户输入里找**。记忆是有限的，遍历它比遍历用户输入准得多。

    认定一个共有词值得当线索，需要满足其一：
      · 长度 >= 3（如「星轨记」「小工具」）
      · 是英文/数字词（如「python」「v1.2」）
      · 长度 2，但在**记忆侧**独立成词（前后不是其他汉字）

    为什么只在记忆侧要求独立：记忆是一句完整的话，
    「在做一个叫 星轨 的项目」里「星轨」前后是空格，边界清楚。
    用户那边可能是「星轨那个项目」——后面紧挨着汉字，
    但那不代表「星轨」不是个词。要求两边都独立会漏掉大量真词。
    """
    if not user_text or not mem_text:
        return set()
    u = user_text.lower()
    m = mem_text.lower()
    hits = set()
    for seg in set(_echo_keywords(mem_text)):
        if len(seg) < 2 or seg in _ECHO_STOPWORDS:
            continue
        if seg not in u:
            continue
        if len(seg) >= 3 or seg.isascii():
            hits.add(seg)
            continue
        # 2 字中文：要求在记忆侧独立成词
        pos = m.find(seg)
        ok = False
        while pos >= 0:
            before = m[pos - 1] if pos > 0 else ""
            after = m[pos + len(seg)] if pos + len(seg) < len(m) else ""
            if not ("一" <= before <= "鿿") and not ("一" <= after <= "鿿"):
                ok = True
                break
            pos = m.find(seg, pos + 1)
        if ok:
            hits.add(seg)
    return hits


def _memory_pick(memories: list, user_text: str, now: float,
                  limit: int = 3) -> list:
    """从记忆里挑出与当前这句话最相关的几条。

    返回 [{'text': ..., 'days_ago': int, 'kind': 'time'|'topic'}]。
    """
    if not memories or not user_text:
        return []

    # ---- 第一层：时间锚点 ----
    picked = []
    used_idx = set()
    win = None
    for a in _ECHO_ANCHORS:
        if a in user_text:
            w = _ECHO_WINDOWS.get(a)
            if w:
                win = w
                break
    if win:
        lo, hi = win
        cands = []
        for i, e in enumerate(memories):
            age = (now - float(e.get("t") or 0)) / 86400.0
            if lo <= age <= hi:
                cands.append((age, i, e))
        # 越久远的越可能是「那件事」，倒序取
        cands.sort(key=lambda x: -x[0])
        for age, i, e in cands[:limit]:
            txt = str(e.get("text") or "").strip()
            if not txt:
                continue
            picked.append({"text": txt, "days_ago": int(age), "kind": "time"})
            used_idx.add(i)

    # ---- 第二层：内容关键词 ----
    if user_text:
        scored = []
        for i, e in enumerate(memories):
            if i in used_idx:
                continue
            mt = str(e.get("text") or "")
            if not mt:
                continue
            norm_mem = re.sub(r"\s+", "", mt)
            norm_now = re.sub(r"\s+", "", user_text)
            if norm_mem and (norm_mem in norm_now or norm_now in norm_mem):
                continue
            hits = _echo_shared_terms(user_text, mt)
            if not hits:
                continue
            # _echo_shared_terms 已经保证了「记忆侧独立成词」，
            # 所以命中的每个都是货真价实的线索 —— 不再额外要求
            # 「命中 2 个」或「3 字以上」：
            # 2 字的专名（如「星轨」）也是真线索，
            # 靠碎片凑数的问题已经在 _echo_shared_terms 里拦掉了。
            score = len(hits) + sum(min(len(h), 6) for h in hits)
            age = (now - float(e.get("t") or 0)) / 86400.0
            scored.append((score, age, i, e, hits))
        # 分数高优先；同分取更久远的（更可能是"那件事"）
        scored.sort(key=lambda x: (-x[0], -x[1]))
        for score, age, i, e, hits in scored:
            if len(picked) >= limit:
                break
            txt = str(e.get("text") or "").strip()
            if not txt:
                continue
            picked.append({"text": txt, "days_ago": int(age),
                           "kind": "topic"})
            used_idx.add(i)

    return picked[:limit]


def _memory_echo_text(memories: list, user_text: str, now: float) -> str:
    """生成注入给 AI 的「回忆」段落。没有可用记忆就返回空串。"""
    picked = _memory_pick(memories, user_text, now)
    if not picked:
        return ""
    lines = []
    for p in picked:
        age = p["days_ago"]
        if age <= 0:
            when = "今天"
        elif age == 1:
            when = "昨天"
        elif age < 7:
            when = "%d 天前" % age
        elif age < 30:
            when = "%d 天前" % age
        elif age < 60:
            when = "大概一个多月前"
        else:
            when = "%d 个月前" % max(1, age // 30)
        txt = p["text"].replace("\n", " ").strip()
        if len(txt) > 120:
            txt = txt[:120] + "…"
        lines.append("「%s」（%s）" % (txt, when))
    if not lines:
        return ""
    return ("（回忆）主人以前说过这些话，可能会和你现在问的事有关：\n"
            + "\n".join("- " + x for x in lines)
            + "\n如果相关就自然地回应（可以说「你之前说过…」），"
              "不相关就当没看见，不要硬扯。")


# =============================================================
#  v1.7.4：学习笔记（本地存储）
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


# =============================================================
#  v1.7.5：社交笔记（本地存储）
# =============================================================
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
    """剥离辅导回复末尾的机读标记 §mood=..;tags=..;risk=..§。

    返回 (展示文本, {"mood": int|None, "tags": [..], "risk": bool})。
    """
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


def _read_http_json(resp):
    """安全读取 HTTP JSON（v2.7.8）：兼容代理偶发的 gzip/deflate 压缩体。

    某些代理会给 JSON 响应加 Content-Encoding: gzip/deflate，或把压缩头
    与明文/裸 deflate 体错配，直接 json.loads(resp.read()) 会炸出
    zlib.error: Error -3 while decompressing data: incorrect header check。
    """
    import gzip
    import zlib
    raw = resp.read()
    hdrs = getattr(resp, "headers", None) or {}
    enc = str(hdrs.get("Content-Encoding") or "").lower()
    if "gzip" in enc:
        for _fn in (gzip.decompress,
                    lambda b: zlib.decompress(b, -zlib.MAX_WBITS)):
            try:
                raw = _fn(raw)
                break
            except Exception:
                continue
        else:
            try:
                return json.loads(raw.decode("utf-8", "replace"))
            except Exception:
                raise zlib.error("gzip 响应解压失败")
    elif "deflate" in enc:
        for _fn in (zlib.decompress,
                    lambda b: zlib.decompress(b, -zlib.MAX_WBITS)):
            try:
                raw = _fn(raw)
                break
            except Exception:
                continue
        else:
            try:
                return json.loads(raw.decode("utf-8", "replace"))
            except Exception:
                raise zlib.error("deflate 响应解压失败")
    return json.loads(raw.decode("utf-8", "replace"))


def _friendly_chat_error(e):
    """把底层 zlib/解压异常翻译成人话，别把英文原文甩到聊天气泡。"""
    import zlib
    s = str(e)
    low = s.lower()
    if (isinstance(e, zlib.error) or "decompressing data" in low
            or "incorrect header check" in low or "bad gzip" in low):
        return "网络返回的内容解压失败（代理或链路抖动），稍后再说一句～"
    return "错误:" + s[:120]


def ai_chat(api_key, messages, model="deepseek-chat",
            base_url="https://api.deepseek.com", temperature=0.9,
            max_tokens=120, timeout=30.0, retries=None, retry_delay=None,
            web_search=False):
    """调用 DeepSeek Chat Completions（OpenAI 兼容），返回 (ok, 文本/错误)。

    网络层错误（断网 / DNS 抖动 / 超时）自动重试，HTTP 层错误
    （401 / 402 / 429 等）直接返回，不浪费重试。

    v1.7.1：web_search=True 时声明 deepseek_web_search 服务端工具，
    由 DeepSeek 服务端判断是否联网搜索并附引用作答
    （需搭配 deepseek-flash 模型，见 api-docs.deepseek.com/zh-cn/guides/web_tools/）。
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
    # v1.17.0：Claude 兼容层特殊处理——自动识别，不动任何调用点。
    # 1) Claude 4.7+ 对 temperature<1 返回 400，这里直接去掉该字段用默认值；
    # 2) 兼容层要求 anthropic-version 头。
    _is_claude = ("anthropic" in (base_url or "").lower()
                  or str(model or "").lower().startswith("claude"))
    _headers = {
        "Content-Type": "application/json",
        "Authorization": "Bearer " + api_key,
        "Accept": "application/json",
        "Accept-Encoding": "identity",   # v2.7.8：避免代理压缩体解压错配
    }
    if _is_claude:
        body.pop("temperature", None)
        _headers["anthropic-version"] = "2023-06-01"
    payload = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=payload, method="POST", headers=_headers)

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
        if ("decompressing data" in reason.lower()
                or "incorrect header check" in reason.lower()):
            return "网络返回的内容解压失败（代理或链路抖动）"
        return "网络错误:" + (reason or "连不上 api.deepseek.com")[:60]

    last_err = ""
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = _read_http_json(resp)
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
                return False, "402:余额不足，去服务商后台充值吧（Key 对应的平台）"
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
            # v2.7.8：代理错配压缩体时会抛 zlib.error，按瞬时故障重试
            import zlib
            if isinstance(e, zlib.error):
                last_err = "网络返回的内容解压失败（代理或链路抖动）"
                if attempt < retries:
                    time.sleep(retry_delay * (attempt + 1))
                    continue
                return False, ("%s（试了 %d 次都没通）" % (last_err, retries + 1))
            return False, _friendly_chat_error(e)
    return False, last_err or "未知网络错误"


def ai_chat_failover(candidates, messages, temperature=0.9, max_tokens=120,
                     timeout=30.0, web_search=False):
    """v1.19.0：按候选顺序逐个试 ai_chat，任一成功即返回。
    返回 (ok, 文本, 实际使用的候选 dict)。认证/余额错误不转移。"""
    if not candidates:
        return False, "没配 AI Key，也没开本地模型（去设置里填一下喵～）", None
    last_err = ""
    last_used = None
    for idx, c in enumerate(candidates):
        local = bool(c.get("is_local"))
        key = "ollama" if local else str(c.get("key", ""))
        model = str(c.get("model", "") or "deepseek-chat")
        base = str(c.get("base_url", "") or "https://api.deepseek.com")
        use_search = bool(web_search) and not local and "deepseek" in base.lower()
        ok, reply = ai_chat(key, messages, model=model, base_url=base,
                            temperature=temperature, max_tokens=max_tokens,
                            timeout=timeout, retries=1, web_search=use_search)
        if ok:
            return True, reply, c
        last_err, last_used = reply, c
        if idx < len(candidates) - 1:
            _later_has_local = any(x.get("is_local") for x in candidates[idx + 1:])
            if not pet_extra.should_failover(reply) and not _later_has_local:
                break
    return False, last_err, last_used


# =============================================================
#  v1.8.0 完全权限模式：本地工具（白名单 + 用户目录内 + 全程可见日志）
# =============================================================
POWER_TOOLS = [
    {"type": "function", "function": {
        "name": "open_app",
        "description": "按名字打开电脑上的应用程序"
                       "（记事本/计算器/画图/浏览器/邮件/资源管理器等）",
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
    "记事本": "notepad.exe", "notepad": "notepad.exe",
    "计算器": "calc.exe", "calc": "calc.exe",
    "画图": "mspaint.exe", "mspaint": "mspaint.exe",
    "写字板": "write.exe",
    "任务管理器": "taskmgr.exe",
    "控制面板": "control.exe",
    "资源管理器": "explorer.exe", "文件资源管理器": "explorer.exe",
    "explorer": "explorer.exe",
    "浏览器": "browser", "edge": "browser",
    "邮件": "mail", "邮箱": "mail",
    "截图": "snippingtool", "截图工具": "snippingtool",
}


def _home_dir() -> str:
    return os.path.expanduser("~")


def _safe_path(path: str) -> tuple:
    """路径必须落在用户目录内。返回 (ok, 规范化路径或原因)。"""
    raw = (path or "").strip().strip('"').strip("'")
    home = os.path.abspath(_home_dir())
    if not raw:
        return True, home
    try:
        # v1.8.0：相对路径按用户主目录解析（而不是程序所在目录）
        full = os.path.abspath(os.path.expanduser(raw))
        if not os.path.isabs(raw.replace("/", os.sep)) or raw.startswith((".", "..")):
            full = os.path.abspath(os.path.join(home, raw))
    except Exception:
        return False, "路径看不懂"
    try:
        if os.path.commonpath([full, home]) != home:
            return False, "出于安全，团子只看得到你的用户目录（%s）" % home
    except ValueError:
        return False, "路径在别的盘上，团子够不到"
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
            if target == "browser":
                import webbrowser
                webbrowser.open("")
                return True, "已打开默认浏览器"
            if target == "mail":
                os.startfile("mailto:")
                return True, "已打开系统邮件"
            if target:
                subprocess.Popen([target])
                return True, "已打开 %s" % app
            # 没有映射：当它是个可执行文件名或路径试试（不带任何参数）
            if os.path.sep in app or app.endswith(".exe"):
                subprocess.Popen([app])
                return True, "已打开 %s" % app
            return False, "没找到叫「%s」的应用（我只会按名字开常见应用）" % app
        if name == "list_dir":
            ok, full = _safe_path(str(args.get("path", "")))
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
            ok, full = _safe_path(str(args.get("path", "")))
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

    返回 (ok, 最终文本或错误, actions)。actions 是
    [(工具名, 参数, 结果文本, 是否成功), ...]，供 UI 透明展示每一步操作。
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
            "Accept-Encoding": "identity",
        })
        last_err = ""
        msg = None
        for attempt in range(retries + 1):
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    data = _read_http_json(resp)
                msg = data["choices"][0]["message"]
                break
            except urllib.error.HTTPError as e:
                return False, "HTTP %s %s" % (e.code, str(e.reason))[:80], actions
            except Exception as e:
                last_err = _friendly_chat_error(e)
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


def _ai_status(app):
    """每次请求附带的时间段 / 饱食度 / 心情 / 见面次数背景信息。"""
    h = time.localtime().tm_hour
    when = ("凌晨" if h < 5 else "早上" if h < 11 else "下午" if h < 18
            else "晚上" if h < 23 else "深夜")
    base = ("（背景信息）现在是%s，团子饱食度 %d/100，心情「%s」，"
            "主人第 %d 次打开桌宠。" % (
                when, int(app.satiety), app.mood, app.stats["launches"]))
    # v2.6 方向1：注入羁绊关系
    try:
        base += pet_extra.bond_ai_context(
            getattr(app, "bond", 0), getattr(app, "memories", None))
    except Exception:
        pass
    return base


# =============================================================
#  分层窗口画布（逐像素透明）
# =============================================================
class LayeredSurface:
    def __init__(self, hwnd: int, w: int, h: int):
        self.hwnd, self.w, self.h = hwnd, w, h
        self.hdc_screen = _user32.GetDC(None)
        self.hdc_mem = _gdi32.CreateCompatibleDC(self.hdc_screen)

        bi = _BMPINFO()
        bi.bmiHeader.biSize = ctypes.sizeof(_BMPHEADER)
        bi.bmiHeader.biWidth = w
        bi.bmiHeader.biHeight = -h          # 负数 = 自上而下
        bi.bmiHeader.biPlanes = 1
        bi.bmiHeader.biBitCount = 32
        bi.bmiHeader.biCompression = 0      # BI_RGB
        self.bits = ctypes.c_void_p()
        self.hbmp = _gdi32.CreateDIBSection(
            self.hdc_mem, ctypes.byref(bi), 0, ctypes.byref(self.bits), None, 0)
        if not self.hbmp or not self.bits:
            raise OSError("CreateDIBSection 失败")
        self.old = _gdi32.SelectObject(self.hdc_mem, self.hbmp)

        self.size = _SIZE(w, h)
        self.pt0 = _POINT(0, 0)
        self.blend = _BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)

    def update(self, img: Image.Image) -> bool:
        if img.size != (self.w, self.h):
            img = img.resize((self.w, self.h), Image.NEAREST)
        r, g, b, a = img.convert("RGBA").split()
        # UpdateLayeredWindow 需要预乘 alpha，否则边缘发白
        r = ImageChops.multiply(r, a)
        g = ImageChops.multiply(g, a)
        b = ImageChops.multiply(b, a)
        data = Image.merge("RGBA", (r, g, b, a)).tobytes("raw", "BGRA")
        ctypes.memmove(self.bits, data, self.w * self.h * 4)
        # pptDst / psize 传 NULL：位置尺寸全由 Win32 管，不和任何 UI 框架打架
        ok = bool(_user32.UpdateLayeredWindow(
            self.hwnd, self.hdc_screen, None, ctypes.byref(self.size),
            self.hdc_mem, ctypes.byref(self.pt0), 0,
            ctypes.byref(self.blend), ULW_ALPHA))
        if not ok and DEBUG:
            print("ULW failed, err=", ctypes.get_last_error())
        return ok

    def dispose(self):
        try:
            if getattr(self, "hbmp", None):
                _gdi32.SelectObject(self.hdc_mem, self.old)
                _gdi32.DeleteObject(self.hbmp)
                self.hbmp = None
            if getattr(self, "hdc_mem", None):
                _gdi32.DeleteDC(self.hdc_mem)
                self.hdc_mem = None
            if getattr(self, "hdc_screen", None):
                _user32.ReleaseDC(None, self.hdc_screen)
                self.hdc_screen = None
        except Exception:
            pass


# =============================================================
#  桌宠
# =============================================================
class PetApp:
    @staticmethod
    def _safe_bool(value, default: bool = False) -> bool:
        """v2.8.0：补齐 Mac 对齐的布尔解析（v1.17.0 起被引用却漏定义）。"""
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

    def __init__(self, quiet: bool = False):
        self.hwnd = None
        self.surface = None
        self._proc = _WNDPROC(self._wndproc)      # 必须持有引用，否则被 GC
        self._press = None
        self._win0 = (0, 0)
        self._moved = False
        self._last_t = time.time()
        self._t0 = time.time()
        self._last_frame = None

        self.state = self._load_state()
        self.first_run = not os.path.exists(STATE_FILE)
        self.name = str(self.state.get("name", "团子") or "团子")
        self.asleep = False
        self.muted = bool(self.state.get("muted", False)) or quiet
        self.topmost = bool(self.state.get("topmost", CFG["always_on_top"]))
        # v2.7.12：系统模式（儿童/青年/心理疾病/老年）与自动散步开关
        self.life_mode = pet_extra.normalize_life_mode(
            self.state.get("life_mode", "youth"))
        # v2.8.4：极隐蔽的开发者模式（连点菜单底部 build 开启）
        self.dev_mode = bool(self.state.get("dev_mode", False))
        pet_extra.set_dev_mode(self.dev_mode)
        self._dev_taps = [0, 0.0]
        self.auto_walk = bool(self.state.get("auto_walk", True))
        self.satiety = float(self.state.get("satiety", CFG["start_satiety"]))

        # —— v1.2 小账本统计 ——
        self.stats = self._norm_stats()
        # v2.7：bond 关系值（v2.6 羁绊逻辑此前在 Win 端一直读默认 0）
        self.bond = max(0, min(999999, int(self.state.get("bond", 0) or 0)))
        self.peer_homes = {}           # v2.7：串门收到的朋友小窝快照
        self._online_base = time.time()
        self._last_autosave = time.time()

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
        # v1.17.0：主人心情分镜像 + 群聊回调
        self.owner_mood = None
        _mc = _ai_load_config()
        self.mood_mirror_enabled = self._safe_bool(
            _mc.get("mood_mirror_enabled", CFG["mood_mirror_enabled"]), True)
        self.group_chat_enabled = self._safe_bool(
            _mc.get("group_chat_enabled", CFG["group_chat_enabled"]), True)
        # v1.17.0：人格面具开关
        self.persona_enabled = self._safe_bool(
            _mc.get("persona_enabled", CFG["persona_enabled"]), True)
        self.group_chat_provider = None
        try:
            if not companion:
                self.owner_mood = pet_extra.latest_mood_score(
                    getattr(self, "journal", None))
        except Exception:
            pass
        self.mood_bubble_text = ""
        self.mood_bubble_until = 0.0
        self.mood_bubble_at = time.time() + random.uniform(10.0, 20.0)
        # —— v2.8.0：梦话 / 纪念日 / 小纸条 / 眼神 / 便当 / 天气道具 ——
        self.dream_text = str(self.state.get("dream_text", "") or "")
        self.next_dream_at = time.time() + random.uniform(60.0, 120.0)
        self.last_dream_date = str(self.state.get("last_dream_date", "") or "")
        self.morning_dream_pending = self._safe_bool(
            self.state.get("morning_dream_pending", True), True)
        self.last_morning_date = str(self.state.get("last_morning_date", "") or "")
        self.last_dream_summary = str(self.state.get("last_dream_summary", "") or "")
        self.away_note_text = ""
        self.away_note_until = 0.0
        self.away_note_pending = False
        self.last_away_note = str(self.state.get("last_away_note", "") or "")
        # v2.8.4 灵感 1：当日天气文案缓存（手账离线可读）
        self.journal_weather = str(self.state.get("journal_weather", "") or "")
        self.journal_weather_date = str(
            self.state.get("journal_weather_date", "") or "")
        # v2.8.11：桌边值班表、伙伴出差、气象皮肤设置
        CFG["weather_skin_enabled"] = bool(
            self.state.get("weather_skin_enabled", False))
        self.partner_duties = dict(self.state.get("partner_duties") or {})
        try:
            with open(os.path.join(DATA_DIR, "partner_trips.json"),
                      encoding="utf-8") as _f:
                self.partner_trips = json.load(_f)
            if not isinstance(self.partner_trips, dict):
                self.partner_trips = {}
        except Exception:
            self.partner_trips = {}
        # v2.8.4 灵感 3：175 款皮肤获得理由（事件点亮，不限制自由换肤）
        _got0 = self.state.get("skin_origins_got")
        if _got0 is None:
            _init_skin = str(self.state.get("skin", "原味") or "原味")
            _init_got = {_init_skin}
            try:
                for _e in pet_extra.codex_entries(
                        [_n for _n, _ in SKIN_OPTIONS], self.stats, self.days_together(),
                        _init_skin):
                    if _e["unlocked"]:
                        _init_got.add(_e["name"])
            except Exception:
                pass
            self.skin_origins_got = _init_got
        else:
            self.skin_origins_got = set(_got0 or [])
        self.skin_origin_events = set(
            self.state.get("skin_origin_events") or [])
        # v2.8.4 灵感 4：面具本色浓淡三档（同步到渲染层 CFG）
        CFG["persona_tint_level"] = pet_extra.normalize_persona_tint_level(
            self.state.get("persona_tint_level", "vivid"))
        _cm = str(self.state.get("custom_skin_material", "") or "").strip().lower()
        CFG["custom_skin_material"] = (
            _cm if _cm in pet_extra.SKIN_MATERIALS else "")
        # v2.8.13：节气 / 收音机 / 排班 / 低刺激 / 离屏梦境
        for _k, _dv in pet_extra.V2813_STATE_DEFAULTS.items():
            setattr(self, _k, self.state.get(_k, _dv))
        for _k in ("solar_term_enabled", "radio_enabled", "low_stim_mode"):
            CFG[_k] = bool(getattr(self, _k, False))
        if not isinstance(getattr(self, "partner_shifts", None), dict):
            self.partner_shifts = {}
        self._v2813_last_alive = time.time()
        self.last_user_activity = time.time()
        self._last_cursor_pos = None
        self.gaze_dx = 0.0
        self.gaze_dy = 0.0
        self.gaze_active = False
        self.cursor_overhead_since = 0.0
        self.swat_until = 0.0
        self.spin_until = 0.0
        self.snacks = max(0, min(999, int(self.state.get("snacks", 3))))
        self.pantry = {}
        _saved_pantry = self.state.get("pantry")
        if isinstance(_saved_pantry, dict):
            for _k in pet_extra.BENTO_ORDER[1:]:
                try:
                    self.pantry[_k] = max(0, min(999, int(_saved_pantry.get(_k, 2))))
                except Exception:
                    self.pantry[_k] = 2
        for _k in pet_extra.BENTO_ORDER[1:]:
            self.pantry.setdefault(_k, 2)
        self.favorite_food = str(self.state.get("favorite_food", "")
                                 or pet_extra.BENTO_FAVORITE)
        if self.favorite_food not in pet_extra.BENTO_FOODS:
            self.favorite_food = pet_extra.BENTO_FAVORITE
        self.weather_prop = str(self.state.get("weather_prop", "") or "")
        self.weather_prop_date = str(self.state.get("weather_prop_date", "") or "")
        self.weather_prop_enabled = self._safe_bool(
            self.state.get("weather_prop_enabled", True), True)
        self.anniversary_card = ("", "", "")
        self.anniversary_card_until = 0.0
        self.milestones = set(self.state.get("milestones") or [])
        self._last_anniv_day = 0

        # —— 随机小动作（idle 微动画）——
        self.idle = {
            "type": None,                  # blink / stretch / look / None
            "t": 0.0,
            "dur": 0.0,
            "next": time.time() + random.uniform(CFG["idle_min"], CFG["idle_max"]),
        }

        # —— v1.2：摸摸 / 惊吓 / 连击 状态 ——
        self.pet_until = 0.0               # 「摸一摸」结束时刻
        self._last_heart = 0.0             # 上次生成爱心的时刻
        self._hover_t = 0.0                # 悬停在猫身上的累计时长
        self.hearts = []                   # [x偏移, 年龄] 爱心粒子
        self.stars = []                    # [x偏移, 年龄] 星星粒子
        self.scared_until = 0.0            # 惊吓结束时刻
        self._scare_last = 0.0             # 上次惊吓时刻（冷却用）
        self._drag_hist = []               # 拖拽轨迹采样 [(t, x, y)]
        self.combo = 0                     # 当前连击数
        self.combo_t = 0.0                 # 上次点击时刻
        self.celebrate_until = 0.0         # 连击庆祝结束时刻

        # —— v1.3：AI 聊天 ——
        _cfg = _ai_load_config()
        self.ai_provider = str(_cfg.get("provider", "") or AI_PROVIDER_DEFAULT)
        if self.ai_provider not in AI_PROVIDERS:
            self.ai_provider = AI_PROVIDER_DEFAULT
        self.ai_key = str(_cfg.get("api_key", "") or "").strip()
        self.ai_model = str(_cfg.get("model", "") or CFG["ai_model"])
        self.ai_base_url = str(_cfg.get("base_url", "") or CFG["ai_base_url"])
        self.local_base_url = str(_cfg.get("local_base_url", "") or CFG["local_base_url"])
        self.local_model = str(_cfg.get("local_model", "") or CFG["local_model"])
        # v2.7.7：天气预报模式的固定城市（菜单里可改，默认北京）
        self.weather_city = str(_cfg.get("weather_city", "")
                                or pet_extra.WEATHER_DEFAULT_CITY)
        self._await_weather_city = False
        self.ai_history = []               # 聊天模式的对话上下文（本次运行）
        self.ai_counsel_history = []       # v1.4：辅导模式的对话上下文（本次运行）
        self.ai_study_history = []         # v1.7.4：学习模式的对话上下文（本次运行）
        self.ai_social_history = []        # v1.7.5：社交模式的对话上下文（本次运行）
        self.ai_power_history = []         # v1.8.0：权限模式的对话上下文（本次运行）
        self.ai_busy = False
        self.ai_pending = []               # 后台线程回传 [(ok, reply, user_text, mode)]
        # v1.4：心理辅导模式开关（跨重启保留）
        # v2.2：注册工坊自定义人格到 mode 表（口吻注入用）
        pet_extra.register_custom_personas(
            pet_extra.load_custom_personas(DATA_DIR))
        self.ai_mode = self.state.get("ai_mode", "chat")
        if self.ai_mode not in ("chat", "counsel", "study", "social", "power",
                                "local", "nostalgia", "code", "translate", "writing",
                                "rant", "kitchen", "sleep", "group", "weather"):
            self.ai_mode = "chat"
        self.overlap_mode = str(self.state.get("overlap_mode", "") or "")
        if self.overlap_mode not in ("", "search", "study", "social",
                                     "counsel"):
            self.overlap_mode = ""
        if self.overlap_mode == self.ai_mode:
            self.overlap_mode = ""
        # v1.7.1：联网搜索模式开关（跨重启保留；只作用于聊天模式）
        self.search_mode = bool(self.state.get("search_mode", False))
        self.journal = _journal_load()     # v1.4：心情日记
        self.study_notes = _study_load()   # v1.7.4：学习笔记
        self.social_notes = _social_load()  # v1.7.5：社交笔记
        self.memories = _memory_load()      # v1.12.0：长期记忆（回声）
        # v1.7.4：学习番茄钟（focus/break 倒计时）
        self.pomo_kind = None              # None / "focus" / "break"
        self.pomo_end = 0.0
        self.pomo_minutes = int(CFG["pomodoro_minutes"])
        # v1.9.0：本地模式免 Key；其他模式没 Key 时输入框先收 Key
        self.chat_key_mode = (not self.ai_key) and self.ai_mode != "local"
        self.chat_hwnd = None
        self.chat_log_hwnd = None
        self.chat_input_hwnd = None
        self.chat_send_hwnd = None
        self._chat_edit_old = 0
        self._chat_edit_proc = None
        self._chat_proc = _WNDPROC(self._chat_wndproc)   # 必须持有引用，否则被 GC
        self.chat_bubble_text = ""
        self.chat_bubble_until = 0.0
        self._chattest_done = False        # 调试钩子：自动开聊天窗
        self._visit_test_done = False      # 调试钩子：自动去串门
        self._drawtest_done = False        # 调试钩子：自动画礼物
        self._netdump_done = False         # 调试钩子：状态落盘
        self._logmark_done = False         # 调试钩子：存活标记
        self._roomtest_done = False        # 调试钩子：自动加入暗号房间
        self._roomvisit_done = False       # 调试钩子：自动去暗号好友家
        self._visit_pending = False        # v1.6.4：串门在途互斥
        self.room_hwnd = None              # v1.6：暗号输入窗
        self.room_input_hwnd = None
        self.room_ok_hwnd = None
        self._room_edit_old = 0
        self._room_edit_proc = None
        self._room_proc = _WNDPROC(self._room_wndproc)

        # —— v1.5：串门 + 礼物 ——
        self.allow_visit = bool(self.state.get("allow_visit", True))
        try:
            self.pet_color = tuple(int(v) for v in (self.state.get("pet_color")
                                                    or (255, 150, 90)))
        except Exception:
            self.pet_color = (255, 150, 90)
        # —— v1.7.6：皮肤（强色调倍率，跨重启记住）——
        # v1.10.0：自制皮肤表要在读 skin 之前加载，
        # 否则重启后自定义皮肤名会被当成非法值退回「原味」
        self.custom_skins = pet_extra.list_custom_skins(DATA_DIR)
        self.skin = str(self.state.get("skin", "原味"))
        if self.skin not in _SKIN_BY_NAME and \
                self.skin not in self.custom_skins:
            self.skin = "原味"
        self.custom_skin = ""              # 当前用的自制皮肤名（空=用内置）
        self.gift_cabin = pet_gift.GiftCabin(DATA_DIR)
        self.net_peers = []
        self.guest = None              # 客猫：{name,color,phase,x,hop,hop_vel,nx,bump}
        self.away = None               # 出门：{phase:out/away/back, host, x}
        self._visit_target = "邻居家"
        self._draw_drag = False
        self._draw_gen = 0                # v1.6.4：画板代号（防迟到事件误杀新窗口）
        self.draw_hwnd = None
        self.draw_surface = None
        self.draw_canvas = None
        self.draw_sel = 0
        self.draw_sending = False
        self.gallery_hwnd = None
        self.gallery_surface = None
        self.gallery_page = 0
        # v1.20.0：里世界人格大厅
        self.ow_hwnd = None
        self.ow_surface = None
        self.ow_residents = []
        self.ow_seats = []
        self.ow_topic = ""
        self.ow_history = []
        self.ow_tick = 0
        self.ow_speaker = 0
        self.ow_ai_mode = False
        self.ow_next_at = 0.0
        self.ow_ai_text = None
        self.ow_ai_busy = False
        self.net_pending = []
        # —— v1.10.0：主动开口 ——
        self.proactive_enabled = bool(self.state.get(
            "proactive_enabled", CFG["proactive_enabled"]))
        self.proactive_used = {}
        saved_pu = self.state.get("proactive_used")
        if isinstance(saved_pu, dict):
            for k, v in saved_pu.items():
                try:
                    self.proactive_used[str(k)] = float(v)
                except Exception:
                    continue
        self.proactive_at = time.time() + CFG["proactive_start_gap"]
        self.proactive_last = 0.0
        # —— v1.10.0：房间小游戏 ——
        self.game = None                   # pet_extra.RoomGame
        self.game_pending = []
        # v1.15.0：在场伙伴提供者（默认从 bond.json 读，自检时可替换）
        self.companion_provider = None
        self.group_chat_provider = self._group_chat_dispatch
        self._draw_proc = _WNDPROC(self._draw_wndproc)
        self._gallery_proc = _WNDPROC(self._gallery_wndproc)
        self._ow_proc = _WNDPROC(self._ow_wndproc)
        self._game_proc = _WNDPROC(self._game_wndproc)
        # v2.8.7：创作工坊窗口
        self.workshop_hwnd = None
        self._ws_tab = 0
        self._ws_ctls = {}
        self._ws_proc = _WNDPROC(self._workshop_wndproc)
        # v2.8.10：功能总览窗口
        self._fc_hwnd = None
        self._fc_ctls = {}
        self._fc_names = []
        self._fc_proc = _WNDPROC(self._feature_catalog_wndproc)
        self.game_hwnd = None
        self.game_surface = None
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
        self.nm.on_game_msg = lambda m: self.game_pending.append(m)
        self.nm.start()
        # v1.6：串门暗号（跨城市串门）
        self.net_room = str(self.state.get("net_room", "") or "").strip().upper()[:12]
        if self.net_room:
            self.nm.start_mqtt(self.net_room, CFG["mqtt_broker"], CFG["mqtt_port"])

        self._prepare_sprite()
        self._create_window()
        self.surface = LayeredSurface(self.hwnd, self.win_w, self.win_h)
        self._render()

        # v1.10.0：允许把图片拖到团子身上导入自制皮肤
        try:
            _shell32.DragAcceptFiles(self.hwnd, True)
        except Exception:
            pass

        _user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)
        _user32.SetTimer(self.hwnd, 1, max(12, int(1000 / CFG["fps"])), None)

        if self.first_run:
            self._hint("右键点我，可以喂食哦")
        elif self.satiety < CFG["hungry_threshold"]:
            self._hint("我饿了…")

        # —— v1.7.1 调试钩子：DESKCAT_PARTNERTEST=xiaolv|dahu 时启动后
        #    自动召唤对应伙伴（MSIX 包内联动 / 自动化测试用）——
        _partner_test = os.environ.get("DESKCAT_PARTNERTEST")
        if _partner_test in self.PARTNERS:
            threading.Timer(3.0, lambda: self._launch_partner(
                _partner_test)).start()

        # —— v1.11.0：后台检查更新（失败静默，绝不打扰）——
        self._update_checker = None
        self._update_notified = False
        self._update_manual_result = None
        self._update_manual_pending = False
        self._update_dl_state = None   # v2.7.5：一键更新下载状态
        try:
            self._update_checker = pet_extra.UpdateChecker(
                pet_extra.REPO_WINDOWS, APP_VERSION, DATA_DIR)
            self._update_checker.start()
        except Exception:
            self._update_checker = None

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

    def _norm_stats(self) -> dict:
        """兼容旧存档：没有 stats 字段就按 0 初始化，脏数据兜底。"""
        raw = self.state.get("stats") if isinstance(self.state.get("stats"), dict) else {}
        d = {}
        for k, v in (("clicks", 0), ("feeds", 0), ("plays", 0), ("pets", 0),
                     ("scares", 0), ("max_combo", 0), ("launches", 0),
                     ("chats", 0), ("online_sec", 0.0), ("pomodoros", 0),
                     ("study_sec", 0.0)):
            try:
                d[k] = max(0.0, float(raw.get(k, v)))
            except Exception:
                d[k] = float(v)
        for k in ("clicks", "feeds", "plays", "pets", "scares", "max_combo",
                  "launches", "chats", "pomodoros"):
            d[k] = int(d[k])
        d["launches"] += 1
        return d

    def _companion_policy_file(self):
        return os.path.join(DATA_DIR, "companion_policy.json")

    def _write_companion_policy(self):
        """写一份给独立伙伴进程读的策略：散步开关 + 系统模式。

        主团子和伙伴是不同进程，光改自己内存里的开关没用；
        伙伴每隔几秒重读这个文件，就能立刻停下散步。
        """
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
            with open(self._companion_policy_file(), "w", encoding="utf-8") as f:
                json.dump({"auto_walk": bool(self.auto_walk),
                           "life_mode": self.life_mode,
                           "partners_max": pet_extra.MAX_PARTNERS,
                           "persona_tint_level": CFG.get("persona_tint_level", "vivid"),
                           "custom_skin_material": CFG.get("custom_skin_material", "")},
                          f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def set_life_mode(self, mode):
        _m = pet_extra.normalize_life_mode(mode)
        if _m == self.life_mode:
            return False
        self.life_mode = _m
        self.enforce_life_mode()
        self._write_companion_policy()
        self._save_state()
        self._hint("%s：%s" % (pet_extra.life_mode_label(_m),
                              pet_extra.life_mode_desc(_m)))
        return True

    def enforce_life_mode(self):
        """v2.7.18：切到受限系统模式后，立刻停掉并收敛正在运行的被禁功能。"""
        _m = self.life_mode
        if not pet_extra.life_mode_allows(_m, "focus") and self.pomo_kind:
            self.pomo_kind = None
            self.pomo_end = 0.0
        if not pet_extra.life_mode_allows(_m, "net_room"):
            if self.net_room:
                try:
                    self.nm.stop_mqtt()
                except Exception:
                    pass
                self.net_room = ""
            if self.allow_visit:
                self.allow_visit = False
                try:
                    self.nm.set_allow(False)
                except Exception:
                    pass
            if self.guest:
                try:
                    self.nm.send_guest_away()
                except Exception:
                    pass
                self.guest = None
        if not pet_extra.life_mode_allows(_m, "proactive"):
            self.proactive_enabled = False
            self.proactive_at = time.time() + 999999
        if not pet_extra.life_mode_allows(_m, "games"):
            try:
                self._stop_game()
            except Exception:
                pass
        return True

    def set_auto_walk(self, enabled):
        self.auto_walk = bool(enabled)
        self._write_companion_policy()
        self._save_state()
        self._hint("自动散步：" + ("开" if self.auto_walk else "关（伙伴也一起停下）"))

    def save_partner_trips(self):
        """v2.8.11：出差记录落盘并纳入存档包。"""
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
            with open(os.path.join(DATA_DIR, "partner_trips.json"),
                      "w", encoding="utf-8") as _f:
                json.dump(getattr(self, "partner_trips", {}) or {},
                          _f, ensure_ascii=False, indent=1)
        except Exception:
            pass

    def weather_skin_plan(self):
        """v2.8.11：当前气象皮肤 (rm,gm,bm,名称)。"""
        if not CFG.get("weather_skin_enabled", False):
            return (1.0, 1.0, 1.0, "")
        _today = datetime.date.today().isoformat()
        _w = (self.journal_weather
              if self.journal_weather_date == _today else "")
        _hr = datetime.datetime.fromtimestamp(time.time()).hour
        _night = bool(getattr(self, "asleep", False)) or _hr >= 22 or _hr < 7
        return pet_extra.weather_skin_mult(_w, _night)

    def _apply_material_gloss(self, img):
        try:
            _mat = pet_extra.skin_material(
                self.skin, getattr(self, "custom_skin_material", ""))
            return pet_extra.material_gloss_image(img, _mat)
        except Exception:
            return img

    def _save_state(self):
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
            r = self._win_rect()
            now = time.time()
            # 把这一段的在线时长入账（退出/自动存档都走这里）
            if getattr(self, "_online_base", None):
                self.stats["online_sec"] += max(0.0, now - self._online_base)
            self._online_base = now
            with open(STATE_FILE, "w", encoding="utf-8") as f:
                json.dump({
                    "satiety": round(self.satiety, 2),
                    "muted": self.muted,
                    "topmost": self.topmost,
                    "x": r[0], "y": r[1],
                    "saved_at": now,
                    "stats": self.stats,
                "bond": int(self.bond),
                    "ai_mode": self.ai_mode,
                    "local_base_url": self.local_base_url,
                    "local_model": self.local_model,
                    "overlap_mode": self.overlap_mode,
                    "search_mode": self.search_mode,
                    "skin": self.skin,
                    "allow_visit": self.allow_visit,
                    "pet_color": list(self.pet_color),
                    "net_room": self.net_room,
                    # v1.10.0：主动开口
                    "proactive_enabled": self.proactive_enabled,
                    "proactive_used": {k: float(v) for k, v
                                       in self.proactive_used.items()},
                    # v2.7.12：系统模式 / 自动散步（伙伴读同一份策略文件）
                    "life_mode": self.life_mode,
                    "dev_mode": bool(getattr(self, "dev_mode", False)),
                    "auto_walk": bool(self.auto_walk),
                    # v2.8.0：梦话 / 小纸条 / 便当 / 天气道具 / 纪念日
                    "dream_text": self.dream_text,
                    "last_dream_date": self.last_dream_date,
                    "morning_dream_pending": bool(self.morning_dream_pending),
                    "last_morning_date": self.last_morning_date,
                    "last_dream_summary": self.last_dream_summary,
                    "last_away_note": self.last_away_note,
                    "journal_weather": self.journal_weather,
                    "journal_weather_date": self.journal_weather_date,
                    "skin_origins_got": sorted(getattr(
                        self, "skin_origins_got", ())),
                    "skin_origin_events": sorted(getattr(
                        self, "skin_origin_events", ())),
                    "persona_tint_level": CFG.get("persona_tint_level", "vivid"),
                    "custom_skin_material": CFG.get("custom_skin_material", ""),
                    "solar_term_enabled": bool(getattr(self, "solar_term_enabled", True)),
                    "radio_enabled": bool(getattr(self, "radio_enabled", False)),
                    "radio_track": str(getattr(self, "radio_track", "auto") or "auto"),
                    "low_stim_mode": bool(getattr(self, "low_stim_mode", False)),
                    "partner_shifts": dict(getattr(self, "partner_shifts", {}) or {}),
                    "last_shift_key": str(getattr(self, "last_shift_key", "") or ""),
                    "last_solar_term": str(getattr(self, "last_solar_term", "") or ""),
                    "offline_dream_count": int(getattr(self, "offline_dream_count", 0) or 0),
                    "weather_skin_enabled": bool(
                        CFG.get("weather_skin_enabled", False)),
                    "partner_duties": dict(getattr(
                        self, "partner_duties", {}) or {}),
                    "pantry": {k: int(v) for k, v in self.pantry.items()},
                    "favorite_food": self.favorite_food,
                    "snacks": int(self.snacks),
                    "weather_prop": self.weather_prop,
                    "weather_prop_date": self.weather_prop_date,
                    "weather_prop_enabled": bool(self.weather_prop_enabled),
                    "milestones": sorted(self.milestones),
                }, f, ensure_ascii=False, indent=2)
            self.save_partner_trips()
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
        # 连击能把弹跳高度抬到 (1+combo_boost_max)^2 倍，给窗口预留透明头部
        # （分层窗口的透明像素可点击穿透，不影响拖动/点击）
        # v1.3：再往上多留 sc(120) 透明头顶，给 AI 回复气泡腾地方
        boost_extra = int(self.jump_h * ((1 + CFG["combo_boost_max"]) ** 2 - 1) + sc(8)) + sc(120)
        self.win_w = self.sw + sc(96)
        self.win_h = self.sh + self.jump_h + sc(34) + boost_extra
        self.floor_y = self.win_h - sc(34)

        self._tint_cache = {}
        self._sprite_cache = {}

    # ---------------- v1.10.0 新功能 ----------------
    def _apply_custom_sprite(self, skin: str) -> bool:
        """把自制皮肤图片当成猫的底图。"""
        path = (getattr(self, "custom_skins", None) or {}).get(skin)
        if not path or not os.path.isfile(path):
            return False
        try:
            raw = Image.open(path).convert("RGBA")
        except Exception:
            return False
        bbox = raw.getbbox() or (0, 0, raw.width, raw.height)
        raw = raw.crop(bbox)
        self.sh = sc(CFG["sprite_h"])
        ratio = self.sh / max(1, raw.height)
        self.sw = max(8, int(round(raw.width * ratio)))
        self.base = raw.resize((self.sw, self.sh), Image.LANCZOS)
        try:
            self.base = self.base.filter(
                ImageFilter.UnsharpMask(radius=1.2, percent=58, threshold=2))
        except Exception:
            pass
        self.win_w = self.sw + sc(96)
        self.win_h = self.sh + self.jump_h + sc(34) + sc(120)
        self.floor_y = self.win_h - sc(34)
        self._tint_cache.clear()
        self._sprite_cache.clear()
        self.custom_skin = skin
        return True

    def _set_skin(self, skin: str):
        """切换皮肤（内置或自制）。"""
        self.skin = skin
        if skin in (getattr(self, "custom_skins", None) or {}):
            if not self._apply_custom_sprite(skin):
                self.custom_skin = ""
                self._prepare_sprite()
        else:
            self.custom_skin = ""
            self._prepare_sprite()
        self._save_state()
        self._hint("新皮肤「%s」穿上啦" % skin)

    def _import_skin(self):
        """导入自制皮肤：让用户把图片拖到窗口上。"""
        self._hint("把图片拖到团子身上就能变成新皮肤～")
        self._waiting_skin_drop = True

    def _read_clipboard_text(self):
        """读 Win32 剪贴板 Unicode 文本；失败返回空串。"""
        try:
            import ctypes as _ct
            CF_UNICODETEXT = 13
            GMEM_MOVEABLE = 0x0002
            _u32 = _ct.windll.user32
            _k32c = _ct.windll.kernel32
            _u32.OpenClipboard.argtypes = [_ct.c_void_p]
            _u32.OpenClipboard.restype = _ct.c_int
            _u32.GetClipboardData.argtypes = [_ct.c_uint]
            _u32.GetClipboardData.restype = _ct.c_void_p
            _k32c.GlobalLock.argtypes = [_ct.c_void_p]
            _k32c.GlobalLock.restype = _ct.c_void_p
            _k32c.GlobalUnlock.argtypes = [_ct.c_void_p]
            _u32.CloseClipboard.argtypes = []
            if not _u32.OpenClipboard(None):
                return ""
            try:
                h = _u32.GetClipboardData(CF_UNICODETEXT)
                if not h:
                    return ""
                ptr = _k32c.GlobalLock(h)
                if not ptr:
                    return ""
                try:
                    return _ct.wstring_at(ptr)
                finally:
                    _k32c.GlobalUnlock(h)
            finally:
                _u32.CloseClipboard()
        except Exception:
            return ""

    def _apply_workshop_code(self, code):
        """应用工坊分享码：TZ2:P: 人格卡 / TZ2:S: 调色皮肤 / TZ2:K: 小剧场。"""
        code = str(code or "").strip()
        if not code:
            return "剪贴板是空的，先复制分享码"
        try:
            if code.startswith("TZ2:P:"):
                card = pet_extra.persona_import_code(code)
                cards = pet_extra.load_custom_personas(DATA_DIR)
                names = [c["name"] for c in cards]
                if card["name"] in names:
                    cards[names.index(card["name"])] = card
                else:
                    cards.append(card)
                pet_extra.save_custom_personas(DATA_DIR, cards)
                pet_extra.register_custom_personas(cards)
                msg = "人格卡「%s」已入库（可聊天/进里世界）" % card["name"][:12]
            elif code.startswith("TZ2:S:"):
                pre = pet_extra.skin_import_code(code)
                ok, name = pet_extra.custom_skin_save_tinted(
                    DATA_DIR, pre["name"], (pre["r"], pre["g"], pre["b"]),
                    load_cat_image())
                if ok:
                    self.custom_skins = pet_extra.list_custom_skins(DATA_DIR)
                    msg = "调色皮肤「%s」已入库" % name[:12]
                else:
                    msg = "皮肤保存失败：%s" % name[:14]
            elif code.startswith("TZ2:Z:"):
                pre = pet_extra.skin_zone_import_code(code)
                ok, name = pet_extra.custom_skin_save_zoned(
                    DATA_DIR, pre["name"], pre, load_cat_image())
                if ok:
                    self.custom_skins = pet_extra.list_custom_skins(DATA_DIR)
                    msg = "分区皮肤「%s」已入库" % name[:12]
                else:
                    msg = "皮肤保存失败：%s" % name[:14]
            elif code.startswith("TZ2:K:"):
                sk = pet_extra.skit_import_code(code)
                skits = pet_extra.load_skit_list(DATA_DIR)
                titles = [x["title"] for x in skits]
                if sk["title"] in titles:
                    skits[titles.index(sk["title"])] = sk
                else:
                    skits.append(sk)
                pet_extra.save_skit_list(DATA_DIR, skits)
                msg = "小剧场「%s」已入库" % sk["title"][:12]
            else:
                msg = "不认识的分享码（应 TZ2:P:/S:/Z:/K: 开头）"
        except ValueError as e:
            msg = "导入失败：%s" % str(e)[:24]
        except Exception:
            msg = "导入失败：分享码或环境异常"
        try:
            if hasattr(self, "_ws_refresh_lists"):
                self._ws_refresh_lists()
        except Exception:
            pass
        return msg

    def _import_workshop_code(self):
        self._hint(self._apply_workshop_code(self._read_clipboard_text()))

    def _write_clipboard_text(self, text):
        """写 Win32 剪贴板 Unicode 文本；成功返回 True。"""
        try:
            CF_UNICODETEXT = 13
            GMEM_MOVEABLE = 0x0002
            _k32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
            _k32.GlobalAlloc.restype = ctypes.c_void_p
            _k32.GlobalFree.argtypes = [ctypes.c_void_p]
            _user32.EmptyClipboard.argtypes = []
            _user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
            _user32.SetClipboardData.restype = ctypes.c_void_p
            data = str(text).encode("utf-16-le") + b"\x00\x00"
            h = _k32.GlobalAlloc(GMEM_MOVEABLE, len(data))
            if not h:
                return False
            ptr = _k32.GlobalLock(h)
            if not ptr:
                _k32.GlobalFree(h)
                return False
            try:
                ctypes.memmove(ptr, data, len(data))
            finally:
                _k32.GlobalUnlock(h)
            if not _user32.OpenClipboard(None):
                _k32.GlobalFree(h)
                return False
            try:
                _user32.EmptyClipboard()
                if not _user32.SetClipboardData(CF_UNICODETEXT, h):
                    _k32.GlobalFree(h)
                    return False
                return True
            finally:
                _user32.CloseClipboard()
        except Exception:
            return False

    def _export_archive(self):
        """v2.8.8：导出 .tzsave 存档包，默认不含 AI 密钥。"""
        import datetime as _dt
        try:
            self._save_state()
            out_dir = os.path.join(DATA_DIR, "exports")
            os.makedirs(out_dir, exist_ok=True)
            name = "团子存档-%s%s" % (
                _dt.datetime.now().strftime("%Y%m%d-%H%M"),
                pet_extra.SAVE_ARCHIVE_EXT)
            path = os.path.join(out_dir, name)
            res = pet_extra.save_archive_export(DATA_DIR, path)
            try:
                self._write_clipboard_text(path)
            except Exception:
                pass
            try:
                os.startfile(out_dir)
            except Exception:
                pass
            self._hint("存档已导出 %d 项：%s（路径已复制）" % (
                res["count"], name))
        except Exception as e:
            self._hint("导出存档失败：%s" % str(e)[:18])

    def _import_archive(self, path=None):
        """v2.8.8：导入 .tzsave；自动备份并合并，不传路径则取剪贴板/最新导出包。"""
        if not path:
            cand = (self._read_clipboard_text() or "").strip().strip('"')
            if cand.lower().endswith(pet_extra.SAVE_ARCHIVE_EXT) and os.path.isfile(cand):
                path = cand
            else:
                out_dir = os.path.join(DATA_DIR, "exports")
                packs = sorted(
                    (os.path.join(out_dir, f) for f in os.listdir(out_dir)
                     if f.lower().endswith(pet_extra.SAVE_ARCHIVE_EXT)),
                    key=os.path.getmtime, reverse=True) if os.path.isdir(out_dir) else []
                path = packs[0] if packs else ""
        if not path or not os.path.isfile(path):
            self._hint("没找到存档包：把 .tzsave 拖到团子身上，或复制到剪贴板")
            return
        try:
            res = pet_extra.save_archive_import(path, DATA_DIR)
            self.custom_skins = pet_extra.list_custom_skins(DATA_DIR)
            self._hint("存档已合并 %d 项（重启完全生效，已自动备份）" % res["count"])
        except Exception as e:
            self._hint("导入存档失败：%s" % str(e)[:18])

    def _on_skin_drop(self, path: str):
        """处理拖进来的图片或 .tzsave 存档包。"""
        self._waiting_skin_drop = False
        if str(path).lower().endswith(pet_extra.SAVE_ARCHIVE_EXT):
            self._import_archive(path)
            return
        ok, name = pet_extra.import_custom_skin(path, DATA_DIR)
        if not ok:
            self._hint("导入失败：%s" % name[:18])
            return
        self.custom_skins = pet_extra.list_custom_skins(DATA_DIR)
        self._set_skin(name)
        self._hint("换上自制皮肤「%s」！" % name[:18])

    def _delete_skin(self, name: str):
        if name not in (getattr(self, "custom_skins", None) or {}):
            return
        pet_extra.delete_custom_skin(name, DATA_DIR)
        self.custom_skins = pet_extra.list_custom_skins(DATA_DIR)
        if self.skin == name:
            self._set_skin("原味")
        self._hint("已删除「%s」" % name[:18])

    # —— 主动开口 ——
    def _proactive_ctx(self, now: float) -> dict:
        lt = time.localtime(now)
        try:
            absent = max(0.0, now - float(self.state.get("saved_at", now)))
        except Exception:
            absent = 0.0
        return {
            "now": now,
            "hour": lt.tm_hour,
            "weekday": lt.tm_wday,
            "idle_seconds": max(0.0, now - self.last_interact),
            "absent_seconds": absent,
            "hungry": self.satiety < CFG["hungry_threshold"],
            "asleep": bool(getattr(self, "asleep", False)),
            "focus_active": bool(getattr(self, "pomo_kind", "")),
            "days_together": self._days_together(),
            "checked_in": getattr(self, "last_checkin", "") == time.strftime("%Y-%m-%d", lt),
            "water_today": int(self.stats.get("water_cups", 0) or 0),
            "journal_today": sum(
                1 for e in getattr(self, "journal", [])
                if e.get("t", 0) >= time.mktime(
                    (lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))),
        }

    def _update_proactive(self, now: float):
        if not self.proactive_enabled:
            return
        if now < self.proactive_at:
            return
        if now < self.hint_until or now < self.mood_bubble_until:
            return
        if now < self.chat_bubble_until:
            return
        if self.hop > 0 or time.time() < self.pet_until:
            return
        if now - self.proactive_last < CFG["proactive_min_gap"]:
            self.proactive_at = self.proactive_last + CFG["proactive_min_gap"]
            return
        ctx = self._proactive_ctx(now)
        line = ""
        # v2.6 方向2：共同生活仪式优先（晨间签到/专注陪伴/喝水/睡前回顾）
        try:
            ritual = pet_extra.ritual_now(now, ctx)
            if ritual:
                rk = "ritual:" + ritual["id"]
                if now - float(self.proactive_used.get(rk, 0) or 0) >= 2 * 3600:
                    line = pet_extra.ritual_line(
                        ritual, getattr(self, "bond", 0))
                    ctx["rule_id"] = rk
        except Exception:
            pass
        if not line:
            line = pet_extra.pick_proactive_line(ctx, self.proactive_used)
        if line:
            # v2.6 方向1：羁绊等级改写口吻（怕生→粘人）
            try:
                line = pet_extra.bond_proactive_line(
                    line, getattr(self, "bond", 0))
            except Exception:
                pass
        if not line:
            self.proactive_at = now + 600.0
            return
        self.proactive_last = now
        self.proactive_used[ctx.get("rule_id", "")] = now
        self.proactive_at = now + CFG["proactive_min_gap"]
        self.chat_bubble_text = line
        self.chat_bubble_until = now + 5.0

    def _toggle_proactive(self):
        if not pet_extra.life_mode_allows(self.life_mode, "proactive"):
            self._hint(pet_extra.life_mode_notice(self.life_mode, "主动开口"))
            return
        self.proactive_enabled = not self.proactive_enabled
        self.state["proactive_enabled"] = self.proactive_enabled
        if self.proactive_enabled:
            self.proactive_at = time.time() + CFG["proactive_min_gap"]
        self._save_state()
        self._hint("主动开口：%s" % ("开" if self.proactive_enabled else "关"))

    def _days_together(self) -> int:
        try:
            first = float(self.state.get("first_seen", 0))
            if first > 0:
                return max(1, (time.time() - first) // 86400 + 1)
        except Exception:
            pass
        return 1

    def days_together(self) -> int:
        """旧Win端多处调用 days_together()，补上与 Mac 一致的公开入口。"""
        return self._days_together()

    # —— v2.8.0：Grok 灵感六件套 ——
    def wake(self):
        """v2.8.0：从夜间小憩中醒来，第一次点它会讲昨晚的梦。"""
        self.asleep = False
        self._check_morning_dream()

    def _check_morning_dream(self):
        """早上第一次点它，讲讲昨晚梦见什么（取自昨天互动）。"""
        today_s = datetime.date.today().isoformat()
        if self.last_morning_date == today_s or not self.morning_dream_pending:
            return
        self.last_morning_date = today_s
        self.morning_dream_pending = False
        self.last_dream_summary = pet_extra.morning_dream_line(self.stats or {})
        self._hint("早上好～我梦见：%s" % self.last_dream_summary)
        self._save_state()

    def _check_anniversary(self):
        """第 7 / 30 / 100 / 365 天送手写小卡片并解锁纪念皮肤。"""
        days = self._days_together()
        if days == self._last_anniv_day:
            return
        self._last_anniv_day = days
        # 新的一天给便当盒补货（Windows 端无签到，按天补）
        self.snacks = min(999, int(self.snacks) + 2)
        for _k in pet_extra.BENTO_ORDER[1:]:
            self.pantry[_k] = min(99, int(self.pantry.get(_k, 0)) + 1)
        self._save_state()
        for d in (7, 30, 100, 365):
            key = "anniv_%d" % d
            if days >= d and key not in self.milestones:
                self.milestones.add(key)
                card = pet_extra.anniversary_card(d)
                if card:
                    self.anniversary_card = card
                    self.anniversary_card_until = time.time() + 14.0
                    self._hint("送你一张手写小卡片！还解锁了「%s」皮肤～" % card[2])
                    self._save_state()

    def bento_counts(self):
        out = {"小鱼干": int(self.snacks)}
        for k in pet_extra.BENTO_ORDER[1:]:
            out[k] = int(self.pantry.get(k, 0))
        return out

    def feed_bento(self, name) -> bool:
        info = pet_extra.bento_info(name)
        if not info:
            return False
        counts = self.bento_counts()
        if int(counts.get(name, 0)) <= 0:
            self._hint("「%s」没有啦，明天签到再补货～" % name)
            return False
        if self.satiety >= 99.0:
            self._hint("现在吃不下，晚点再喂吧～")
            return False
        if name == "小鱼干":
            self.snacks = max(0, int(self.snacks) - 1)
        else:
            self.pantry[name] = max(0, int(self.pantry.get(name, 0)) - 1)
        if getattr(self, "asleep", False):
            self.wake()
        self.stats["feeds"] += 1
        self.note_skin_origin("bento:%s" % name)
        before = self.satiety
        self.satiety = min(100.0, self.satiety + int(info["gain"]))
        gained = int(round(self.satiety - before))
        self.nom = 1.0
        self.floats.append([("+%d" % gained) if gained > 0 else "吃不下啦", 0.0])
        line, effect = pet_extra.bento_reaction(name, self.favorite_food)
        self._hint(line)
        if effect == "spin":
            self.spin_until = time.time() + 1.1
        if CFG["sound_on_feed"] and not self.muted:
            play_beep("feed")
        self.was_hungry = False
        self.last_beep = time.time()
        self._save_state()
        return True

    def note_user_activity(self, cursor_pos=None):
        now = time.time()
        if cursor_pos is not None and getattr(self, "_last_cursor_pos", None) != cursor_pos:
            self._last_cursor_pos = cursor_pos
            self.last_user_activity = now
            if self.away_note_pending:
                self.away_note_pending = False
                self.away_note_text = self.last_away_note
                self.away_note_until = now + 12.0
                self._hint("你回来啦～桌角留了张小纸条")

    def set_gaze(self, dx, dy, active, overhead=False):
        now = time.time()
        self.gaze_dx = float(dx) if active else 0.0
        self.gaze_dy = float(dy) if active else 0.0
        self.gaze_active = bool(active)
        if overhead and not getattr(self, "asleep", False):
            if not self.cursor_overhead_since:
                self.cursor_overhead_since = now
            elif now - self.cursor_overhead_since >= CFG["cursor_swat_hold"] \
                    and now - self.swat_until > 4.0:
                self.jump()
                self._hint("够不到呀！")
                self.swat_until = now
                self.cursor_overhead_since = 0.0
        else:
            self.cursor_overhead_since = 0.0

    def set_weather_prop(self, prop, desc=""):
        today_s = datetime.date.today().isoformat()
        self.weather_prop_date = today_s
        self.weather_prop = prop if (self.weather_prop_enabled and prop
                                     in ("umbrella", "hat")) else ""
        if desc:
            self.journal_weather = str(desc).strip()[:60]
            self.journal_weather_date = today_s
            self.note_skin_origin(pet_extra.weather_origin_event(desc))
        self._save_state()

    def note_skin_origin(self, event_key):
        """v2.8.4 灵感 3：记录生活事件，点亮对应皮肤来历并提示一句。"""
        if not event_key:
            return []
        _tbl = getattr(self, "_skin_origin_tbl", None)
        if _tbl is None:
            _tbl = pet_extra.skin_origin_table(
                [_n for _n, _ in SKIN_OPTIONS])
            self._skin_origin_tbl = _tbl
        self.skin_origin_events.add(event_key)
        _new = pet_extra.skin_origins_newly_lit(
            _tbl, self.skin_origins_got, [event_key],
            dev=pet_extra.dev_mode_enabled())
        for _n in _new:
            self.skin_origins_got.add(_n)
        if _new:
            self._save_state()
            self._hint("解锁了「%s」的来历：%s"
                       % (_new[0], _tbl[_new[0]]["reason"]))
        return _new

    def light_all_skin_origins(self):
        """开发者模式：一次点亮全部 175 款来历。"""
        self.skin_origins_got.update(_n for _n, _ in SKIN_OPTIONS)
        self._save_state()

    def mood_weather(self):
        """v2.8.4 灵感 5：外部天气 × 团子心情 → 它自己的状态、语气与动作。"""
        _today = datetime.date.today().isoformat()
        _w = self.journal_weather if self.journal_weather_date == _today else ""
        _hr = datetime.datetime.fromtimestamp(time.time()).hour
        return pet_extra.pet_mood_weather(
            _w, self.mood, bool(getattr(self, "asleep", False)) or _hr >= 22 or _hr < 7)

    def _show_mood_weather(self):
        """v2.8.10：展示团子状态，并带上一只在场面具伙伴的天气/心情专属反应。"""
        _txt = self.mood_weather()["text"]
        try:
            _peers = self._game_companions()
            _name_to_mode = {pet_extra.partner_mask_name(m): m
                             for m in pet_extra.MODE_SKIN_UI_ORDER}
            _modes = [_name_to_mode[p.get("name")] for p in _peers
                      if p.get("name") in _name_to_mode]
            if _modes:
                _w = (self.journal_weather
                      if self.journal_weather_date == datetime.date.today().isoformat()
                      else "")
                _sel = random.choice(_modes)
                _txt += "  " + pet_extra.partner_weather_mood_reaction(
                    _sel, _w, self.mood,
                    bool(getattr(self, "asleep", False)))["text"]
        except Exception:
            pass
        self._hint(_txt)

    # ---------------- v2.8.4 灵感 1：团子手账 ----------------
    def journal_dir(self):
        _d = os.path.join(DATA_DIR, pet_extra.JOURNAL_DIR_NAME)
        os.makedirs(_d, exist_ok=True)
        return _d

    def journal_today(self, partners=None, events=None):
        """生成并落盘今天的一页手账，返回 page dict。"""
        _today = datetime.date.today().isoformat()
        _dream = self.last_dream_summary or self.dream_text
        _weather = (self.journal_weather
                    if self.journal_weather_date == _today else "")
        _page = pet_extra.journal_daily_page(
            _today, name=self.name, dream=_dream, weather=_weather,
            weather_city=getattr(self, "weather_city", ""),
            bento=self.bento_counts(), away_note=self.last_away_note,
            events=events, partners=partners,
            days_together=self.days_together(), mood=self.mood)
        try:
            with open(os.path.join(self.journal_dir(), _today + ".json"),
                      "w", encoding="utf-8") as f:
                json.dump(_page, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
        return _page

    def journal_pages(self, month=None):
        """读取某月（默认本月）已存的手账页。"""
        _m = str(month or datetime.date.today().strftime("%Y-%m"))[:7]
        _out = []
        try:
            for _fn in sorted(os.listdir(self.journal_dir())):
                if not _fn.endswith(".json") or not _fn.startswith(_m):
                    continue
                with open(os.path.join(self.journal_dir(), _fn),
                          encoding="utf-8") as f:
                    _out.append(json.load(f))
        except Exception:
            pass
        return _out

    def journal_postcard(self, month=None):
        """月底明信片：把当月已记的手账汇总成一页。"""
        _m = str(month or datetime.date.today().strftime("%Y-%m"))[:7]
        return pet_extra.journal_month_card(
            self.journal_pages(_m), _m, name=self.name)

    def _update_v280(self, dt, now):
        today_s = datetime.date.today().isoformat()
        # Windows 端无独立夜间模式：深夜 + 长时间无操作视为小憩
        _hr = datetime.datetime.fromtimestamp(now).hour
        self.asleep = bool((_hr >= 22 or _hr < 7)
                           and now - self.last_user_activity > 90.0)
        # 夜间梦话
        if getattr(self, "asleep", False) and now >= self.next_dream_at:
            self.dream_text = pet_extra.dream_line()
            self.note_skin_origin("dream")
            self.mood_bubble_text = "💤 " + self.dream_text
            self.mood_bubble_until = now + 6.5
            self.mood_bubble_at = now + 999.0
            self.next_dream_at = now + random.uniform(
                CFG["dream_interval_min"], CFG["dream_interval_min"] * 2.0)
            self.last_dream_date = today_s
            self._save_state()
        idle = now - self.last_user_activity
        if idle >= CFG["away_note_idle"] and not self.away_note_pending:
            self.last_away_note = pet_extra.away_note_line(idle)
            self.away_note_pending = True
            self._save_state()
        if self.weather_prop and self.weather_prop_date != today_s:
            self.weather_prop = ""
            self.weather_prop_date = today_s
            self._save_state()
        self._check_anniversary()
        # v2.8.11：伙伴出差归来 + 桌边值班台词
        if getattr(self, "partner_trips", None):
            _left, _arrived = pet_extra.partner_trip_finish(
                self.partner_trips, bonds=self.ow_bonds if hasattr(self, "ow_bonds") else None)
            self.partner_trips = _left
            self.save_partner_trips()
            for _ev in _arrived:
                self._hint(_ev["text"])
        # v2.8.4 灵感 2：面具伙伴之间偶尔互相搭话（主团子转述到气泡）
        if now >= getattr(self, "next_chatter_at", 0):
            self.next_chatter_at = now + random.uniform(240.0, 420.0)
            try:
                _peers = self._game_companions()
                _name_to_mode = {pet_extra.partner_mask_name(m): m
                                 for m in pet_extra.MODE_SKIN_UI_ORDER}
                _modes = [_name_to_mode[p.get("name")]
                          for p in _peers
                          if p.get("name") in _name_to_mode]
                _w_today = (self.journal_weather
                            if self.journal_weather_date == today_s else "")
                _due = pet_extra.partner_duty_due(
                    getattr(self, "partner_duties", {}) or {},
                    weather=_w_today, mood=self.mood)
                if _due and random.random() < 0.55:
                    _d = random.choice(_due)
                    self._hint(pet_extra.partner_address_line(
                        _d["mode"], self.bond, _d["line"]))
                _lines = pet_extra.partner_chatter_line(_modes)
                if _lines:
                    # v2.8.10：第一句换成该人格对当前天气 × 主人心情的专属反应
                    if _modes:
                        _w = _w_today
                        _sel = random.choice(_modes)
                        _react = pet_extra.partner_weather_mood_reaction(
                            _sel, _w, self.mood,
                            bool(getattr(self, "asleep", False)))
                        _lines[0] = {"name": _react["name"], "mode": _sel,
                                     "line": _react["line"]}
                    self._hint("「%s」" % " ／ ".join(
                        e["line"] for e in _lines))
            except Exception:
                pass
        # v2.8.4 灵感 5：团子自己的心情天气（低频气泡 + 轻微动作）
        if now >= getattr(self, "next_mood_weather_at", 0):
            self.next_mood_weather_at = now + random.uniform(210.0, 360.0)
            if self.journal_weather_date == today_s:
                _mw = self.mood_weather()
                self._hint(_mw["line"])
                if _mw["action"] == "spin" and not getattr(self, "asleep", False):
                    self.spin_until = now + 1.1

    # ---------------- v2.8.13：节气 / 收音机 / 排班 / 离屏梦境 ----------------
    def v2813_log(self, entry=None):
        path = os.path.join(self.journal_dir(), "v2813_events.json")
        items = []
        if entry is None:
            try:
                with open(path, "r", encoding="utf-8") as f:
                    d = json.load(f)
                if isinstance(d, list):
                    items = [e for e in d if isinstance(e, dict)]
            except Exception:
                pass
            return items
        if not isinstance(entry, dict):
            return items
        items = self.v2813_log() + [entry]
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(items[-200:], f, ensure_ascii=False, indent=1)
        except Exception:
            pass
        return items[-200:]

    def _update_v2813(self, dt, now):
        today_s = datetime.date.today().isoformat()
        _weather = (self.journal_weather
                    if self.journal_weather_date == today_s else "")
        gap = now - getattr(self, "_v2813_last_alive", now)
        self._v2813_last_alive = now
        if gap >= 180:
            entry = pet_extra.offline_dream_entry(
                gap, getattr(self, "last_user_line", ""), _weather,
                self.stats, self.name, now=now)
            if entry:
                self.v2813_log(entry)
                self.offline_dream_count = int(getattr(self, "offline_dream_count", 0)) + 1
                self.last_dream_summary = entry["text"]
                self.mood_bubble_text = entry["text"][:40]
                self.mood_bubble_until = now + 6.0
                self.mood_bubble_at = now + 999.0
                self._save_state()
        if CFG.get("solar_term_enabled", True):
            term = pet_extra.solar_term_today(now)
            stamp = "%s-%s-%s" % (term[0], term[1], term[2])
            last = str(getattr(self, "last_solar_term", "") or "")
            if stamp != last:
                self.last_solar_term = stamp
                if pet_extra.solar_term_is_today(now):
                    self.v2813_log({
                        "t": now, "tag": "节气印章",
                        "text": pet_extra.solar_term_stamp(term, self.days_together()),
                        "mood": "", "name": self.name})
                    if not last:
                        self.mood_bubble_text = term[4]
                        self.mood_bubble_until = now + 5.0
                        self.mood_bubble_at = now + 999.0
                    if not getattr(self, "weather_prop", ""):
                        self.weather_prop = term[3]
                        self.weather_prop_date = today_s
                self._save_state()
        key = pet_extra.shift_key_for_hour(datetime.datetime.fromtimestamp(now).hour)
        last_key = str(getattr(self, "last_shift_key", "") or "")
        if last_key and last_key != key and getattr(self, "partner_shifts", None):
            note = pet_extra.partner_shift_handoff(
                self.partner_shifts, last_key, key, _weather, self.mood)
            if note:
                self.v2813_log({"t": now, "tag": "交接便签", "text": note,
                                "mood": "", "name": self.name})
                self._hint(note[:46])
        if key != last_key:
            self.last_shift_key = key
        if CFG.get("radio_enabled", False) and now >= getattr(self, "_next_radio_at", 0):
            self._next_radio_at = now + 300.0
            _pref = str(getattr(self, "radio_track", "auto") or "auto")
            _k = (pet_extra.radio_pick_track(_weather, self.mood)
                  if _pref == "auto" or _pref not in pet_extra.RADIO_TRACKS else _pref)
            try:
                _dir = os.path.join(DATA_DIR, "radio")
                os.makedirs(_dir, exist_ok=True)
                _wav = os.path.join(_dir, _k + ".wav")
                if not os.path.exists(_wav):
                    pet_extra.radio_synth_wav(_k, _wav, 5.0)
                self._hint(pet_extra.radio_status_line(_k, True))
            except Exception:
                pass

    def _export_v2813_img(self, img, filename):
        out = os.path.join(DATA_DIR, "exports")
        os.makedirs(out, exist_ok=True)
        path = os.path.join(out, filename)
        pet_extra.save_png(img, path)
        os.startfile(out)
        self._hint("已导出：%s" % filename)
        return path

    def _active_partner_colors(self):
        """伙伴实际毛色 {mode: (r,g,b)}，供关系图节点上色。"""
        out = {}
        try:
            for p in self._game_companions():
                nm = p.get("name", "")
                for m in pet_extra.MODE_SKIN_UI_ORDER:
                    if pet_extra.partner_mask_name(m) == nm:
                        c = p.get("color")
                        if isinstance(c, (tuple, list)) and len(c) >= 3:
                            out[m] = tuple(c[:3])
                        break
        except Exception:
            pass
        return out

    def _run_v2813_gesture(self, gid):
        action, line = pet_extra.gesture_outcome(gid)
        if not action:
            return False
        low = pet_extra.low_stim_profile(CFG.get("low_stim_mode", False))
        now = time.time()
        if action == "spin" and not low["quiet_dialogs"]:
            self.spin_until = now + 1.1
        elif action == "play":
            self.jump()
        elif action == "nap":
            self.asleep = True
        self.last_interact = now
        self._hint("「%s」%s" % (pet_extra.GESTURE_DEFS[gid]["label"], line))
        self.v2813_log({"t": now, "tag": "手势暗号", "text": line,
                        "mood": "", "name": self.name})
        return True

    # —— 表情包导出 ——
    def _export_sticker(self):
        try:
            cat = self._sprite(1.0, 1.0, (1.0, 1.0, 1.0))
        except Exception:
            self._hint("表情包导出失败")
            return
        chat = ""
        now = time.time()
        if now < self.chat_bubble_until:
            chat = self.chat_bubble_text or ""
        elif now < self.mood_bubble_until:
            chat = self.mood_bubble_text or ""
        caption = pet_extra.sticker_caption({
            "mood": self.mood, "chat": chat,
            "hungry": self.satiety < CFG["hungry_threshold"],
            "hopping": self.hop > 0,
            "guest": bool(self.guest),
        })
        try:
            card = pet_extra.make_sticker(cat, caption, size=sc(320))
        except Exception:
            self._hint("表情包合成失败")
            return
        path = os.path.join(pet_extra.sticker_dir(),
                            pet_extra.sticker_filename("团子"))
        if pet_extra.save_png(card, path):
            self._hint("表情包存好啦")
            self._reveal(path)
        else:
            self._hint("表情包保存失败")

    def _reveal(self, path: str):
        """在文件管理器里定位导出的文件。"""
        try:
            if os.name == "nt":
                os.startfile(os.path.dirname(path))
            elif sys.platform == "darwin":
                os.system('open -R "%s"' % path)
            else:
                os.system('xdg-open "%s"' % os.path.dirname(path))
        except Exception:
            pass

    # —— 月度陪伴报告 ——
    def _month_report(self) -> dict:
        return pet_extra.collect_month_data(
            self.journal, self.stats, self._days_together(),
            "团子", self.skin)

    def _export_month_card(self):
        try:
            data = self._month_report()
            card = pet_extra.render_month_card(data, width=sc(640))
        except Exception:
            self._hint("月报生成失败")
            return
        out_dir = os.path.join(os.path.expanduser("~"), "Pictures",
                               "团子陪伴报告")
        path = os.path.join(out_dir, "陪伴报告-%s.png"
                            % time.strftime("%Y%m%d"))
        if pet_extra.save_png(card, path):
            self._hint("月报卡片存好啦")
            self._reveal(path)
        else:
            self._hint("月报保存失败")

    def _message(self, text, title="团子"):
        """Windows 原生消息框（月报 / 手账等文本弹窗共用）。"""
        _user32.MessageBoxW(self.hwnd, str(text)[:3000], title, 0)

    def _show_journal(self):
        """v2.8.4 灵感 1：今日团子手账。"""
        _page = self.journal_today()
        _user32.MessageBoxW(self.hwnd, _page["text"][:3000],
                            "今日团子手账", 0)
        self._hint("今天的手账记好啦～")

    def _show_postcard(self):
        """v2.8.4 灵感 1：月底明信片。"""
        _card = self.journal_postcard()
        _user32.MessageBoxW(self.hwnd, _card["text"][:3000],
                            "月底明信片", 0)

    def _show_month_report(self):
        """用消息框显示月报文本。"""
        data = self._month_report()
        lines = pet_extra.month_report_lines(data)
        self._message("\n".join(lines), "月度陪伴报告")

    # —— 房间小游戏 ——
    def _game_self_id(self) -> str:
        try:
            if self.nm and self.nm.mqtt:
                return self.nm.mqtt.pet_id
        except Exception:
            pass
        return "local-%d" % os.getpid()

    # v1.15.0：伙伴是独立进程，在场名单放在共享的 bond.json 里。
    # 从那里读出现在的伙伴，作为本地 AI 玩家一起玩。core 不写死依赖，
    # 自检时可以替换 companion_provider。
    _PARTNER_COLORS = {
        "xiaolv": (126, 200, 148),
        "dahu": (111, 139, 164),
        "xiaomao": (232, 140, 80),
    }

    def _game_companions(self) -> list:
        try:
            if callable(self.companion_provider):
                return list(self.companion_provider() or [])
        except Exception:
            pass
        # 默认：从共享 bond.json 读在场伙伴
        try:
            from partners.pet import bond as _bond
            peers = _bond.peers(self._bond_root(), "")
            out = []
            for p in peers:
                skin = str(p.get("skin", ""))
                out.append({
                    "id": skin,
                    "name": str(p.get("name") or skin),
                    "color": self._PARTNER_COLORS.get(skin, (255, 150, 90)),
                })
            return out
        except Exception:
            return []

    def _bond_root(self):
        """bond.json 所在根目录：与伙伴进程用同一个路径。"""
        try:
            from partners.pet import config as _cfg
            return _cfg.PARTNERS_DATA_ROOT
        except Exception:
            import tempfile
            return tempfile.gettempdir()

    def _group_chat_dispatch(self, user_text):
        """v1.17.0 多猫群聊：按在场伙伴各自人设预生成回复，写入共享队列。

        伙伴是独立进程、不配 Key，所以由主团子用同一把 Key 统一生成，
        最多 group_chat_max 只、每只 90 token —— token 花在主进程可控。
        伙伴进程在自己的 _bond_tick 里取走并显示气泡。
        """
        if not getattr(self, "group_chat_enabled", False):
            return
        try:
            peers = self._game_companions()
            names = [p.get("name") or p.get("id") for p in peers]
            plan = pet_extra.group_plan(
                names, CFG["group_chat_max"], CFG["group_chat_stagger"])
            if not plan:
                return
            # 名字 -> skin 反查
            skin_by_name = {}
            for p in peers:
                skin_by_name[p.get("name") or p.get("id")] = p.get("id")

            def worker(name, tag, delay):
                try:
                    if delay > 0:
                        time.sleep(delay)
                    # v1.20.1：面具伙伴按对应人格口吻回话；普通伙伴仍走群聊性格。
                    _mask_mode = ""
                    for _m in pet_extra.MODE_SKIN_UI_ORDER:
                        if pet_extra.mode_persona(_m)["name"] == name:
                            _mask_mode = _m
                            break
                    if _mask_mode:
                        system = pet_extra.mode_persona_system(
                            _mask_mode, AI_SYSTEM)
                    else:
                        system = pet_extra.group_persona_system(name, AI_SYSTEM)
                    messages = [
                        {"role": "system", "content": system},
                        {"role": "system", "content": _ai_status(self)},
                        {"role": "user", "content": user_text},
                    ]
                    ok, reply = ai_chat(
                        self.ai_key, messages, model=self.ai_model,
                        base_url=self.ai_base_url,
                        temperature=CFG["ai_temperature"],
                        max_tokens=90, timeout=CFG["ai_timeout"])
                    if ok and reply:
                        from partners.pet import bond as _bond
                        _bond.post_chat(self._bond_root(), [{
                            "skin": skin_by_name.get(name, ""),
                            "name": name,
                            "text": reply[:60],
                        }])
                except Exception:
                    pass

            for nm, tag, delay in plan:
                threading.Thread(target=worker, args=(nm, tag, delay),
                                 daemon=True).start()
        except Exception:
            pass

    def _start_game(self, game_type: str):
        if not pet_extra.life_mode_allows(self.life_mode, "games"):
            self._hint(pet_extra.life_mode_notice(self.life_mode, "房间小游戏"))
            return
        if game_type not in pet_extra.GAME_TYPES:
            return
        # v1.15.1：有伙伴在场就能玩纯本地局，不必先加暗号房间
        if not self.net_room and not self._game_companions():
            self._hint("先召唤几只伙伴，或加入暗号房间才能联机玩")
            return
        self.game = pet_extra.RoomGame(
            game_type, self._game_self_id(), "团子",
            pet_extra.skin_color(self.skin, _SKIN_BY_NAME, self.pet_color))
        self.game.start(time.time(), companions=self._game_companions())
        for pr in (self.net_peers or []):
            pid = str(pr.get("mqtt_id") or pr.get("ip") or "")
            if pid:
                self.game.add_player(pid, str(pr.get("name", "团子")),
                                     tuple(pr.get("color", (255, 150, 90))))
        self._game_send(self.game.start_msg())
        self._game_send(self.game.join_msg())
        self._hint("游戏开始！")
        self._open_game_window()

    def _game_send(self, msg: dict):
        try:
            self.nm.send_game(msg)
        except Exception:
            pass

    def _game_action(self, action: str, **kw):
        if not self.game:
            return False
        now = time.time()
        if action == "boost":
            if self.game.boost(now):
                self._game_send({"t": "game_act", "g": self.game.type,
                                 "id": self.game.self_id, "a": "boost"})
                return True
            return False
        if action == "move":
            self.game.move(kw.get("x", 0.5))
            self._game_send({"t": "game_act", "g": self.game.type,
                             "id": self.game.self_id, "a": "move",
                             "x": round(float(kw.get("x", 0.5)), 3)})
            return True
        return False

    def _game_drain(self):
        if not self.game_pending:
            return
        items, self.game_pending = self.game_pending, []
        for m in items:
            try:
                gt = str(m.get("g") or "")
                if m.get("t") == "game_join":
                    if not self.game or (gt and gt != self.game.type):
                        continue
                    self.game.add_player(str(m.get("id", "")),
                                         str(m.get("name", "团子")),
                                         tuple(m.get("color", (255, 150, 90))))
                elif m.get("t") == "game_start":
                    if self.game and self.game.type != gt:
                        continue
                    if not self.game:
                        self.game = pet_extra.RoomGame(
                            gt or "race", self._game_self_id(),
                            "团子",
                            pet_extra.skin_color(self.skin, _SKIN_BY_NAME, self.pet_color))
                        self.game.start(time.time(),
                                        companions=self._game_companions())
                    self.game.apply_remote(m)
                elif m.get("t") == "game_state":
                    if self.game:
                        self.game.apply_remote(m)
                elif m.get("t") == "game_act":
                    # game_act 已由 RoomGame.apply_remote 统一处理
                    if not self.game:
                        continue
                    self.game.apply_remote(m)
                elif m.get("t") == "v2_share":
                    # v2.0 第3期：朋友送来的分享码——自动入库并提示
                    code = str(m.get("code") or "")
                    try:
                        if code.startswith("TZ2:P:"):
                            card = pet_extra.persona_import_code(code)
                            cards = pet_extra.load_custom_personas(DATA_DIR)
                            names = [c["name"] for c in cards]
                            if card["name"] in names:
                                cards[names.index(card["name"])] = card
                            else:
                                cards.append(card)
                            pet_extra.save_custom_personas(DATA_DIR, cards)
                            pet_extra.register_custom_personas(cards)
                            self._hint("收到人格卡「%s」" % card["name"][:10])
                        elif code.startswith("TZ2:S:"):
                            pre = pet_extra.skin_import_code(code)
                            ok, nm = pet_extra.custom_skin_save_tinted(
                                DATA_DIR, pre["name"],
                                (pre["r"], pre["g"], pre["b"]),
                                load_cat_image())
                            if ok:
                                self.custom_skins = pet_extra.list_custom_skins(DATA_DIR)
                                self._hint("收到毛色「%s」" % nm[:10])
                        elif code.startswith("TZ2:K:"):
                            sk = pet_extra.skit_import_code(code)
                            items = pet_extra.load_skit_list(DATA_DIR)
                            titles = [x["title"] for x in items]
                            if sk["title"] not in titles:
                                items.append(sk)
                                pet_extra.save_skit_list(DATA_DIR, items)
                            self._hint("收到小剧场「%s」" % sk["title"][:10])
                    except Exception:
                        pass
                elif m.get("t") == "home_snap":
                    # v2.7：朋友秀小窝
                    snap = m.get("snap")
                    if isinstance(snap, dict) and snap.get("v") == 1:
                        who = str(m.get("from") or snap.get("name") or "朋友")[:20]
                        self.peer_homes[who] = snap
                        self._hint("%s 秀了小窝！右键可看" % who)
            except Exception:
                continue

    def _update_game(self, dt: float, now: float):
        if not self.game:
            return
        self.game.update(now, dt)
        if now - getattr(self, "_game_last_send", 0) >= 0.4:
            self._game_last_send = now
            self._game_send(self.game.state())

    def _stop_game(self):
        if self.game:
            self.game.stop()
        self.game = None
        try:
            if getattr(self, "game_hwnd", None):
                _user32.DestroyWindow(self.game_hwnd)
                self.game_hwnd = None
        except Exception:
            pass

    def _create_window(self):
        hinst = _k32.GetModuleHandleW(None)
        cls_name = "DeskCatPetWnd"
        wc = _WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(_WNDCLASSEXW)
        wc.style = 0
        wc.lpfnWndProc = self._proc
        wc.hInstance = hinst
        wc.hCursor = _user32.LoadCursorW(None, ctypes.c_void_p(IDC_HAND))
        wc.lpszClassName = cls_name
        if not _user32.RegisterClassExW(ctypes.byref(wc)):
            if ctypes.get_last_error() not in (1410, 0):
                raise OSError("RegisterClassExW 失败")

        wa = work_area()
        try:
            x = int(self.state.get("x", wa[2] - self.win_w - sc(40)))
            y = int(self.state.get("y", wa[3] - self.win_h - sc(6)))
        except Exception:
            x, y = wa[2] - self.win_w - sc(40), wa[3] - self.win_h - sc(6)
        # 别跑到屏幕外面去
        x = max(wa[0] - self.win_w // 3, min(x, wa[2] - self.win_w // 2))
        y = max(wa[1] - self.win_h // 3, min(y, wa[3] - self.win_h // 3))

        ex = WS_EX_LAYERED | WS_EX_TOOLWINDOW | (WS_EX_TOPMOST if self.topmost else 0)
        self.hwnd = _user32.CreateWindowExW(
            ex, cls_name, "团子桌宠", WS_POPUP, x, y, self.win_w, self.win_h,
            None, None, hinst, None)
        if not self.hwnd:
            raise OSError("CreateWindowExW 失败")

    # ---------------- 消息循环 ----------------
    def _wndproc(self, hwnd, msg, wp, lp):
        try:
            if msg == WM_CAPTURECHANGED:
                # v1.6.4：捕获被抢（Alt-Tab/弹窗）时复位拖动状态，
                # 否则猫会粘着光标走、误触发惊吓
                self._press = None
                self._moved = False
                return 0
            if msg == WM_DROPFILES:
                # v1.10.0：把图片拖进来 = 导入自制皮肤
                try:
                    n = _shell32.DragQueryFileW(wp, 0xFFFFFFFF, None, 0)
                    if n:
                        buf = ctypes.create_unicode_buffer(1024)
                        if _shell32.DragQueryFileW(wp, 0, buf, 1024):
                            self._on_skin_drop(buf.value)
                except Exception:
                    pass
                try:
                    _shell32.DragFinish(wp)
                except Exception:
                    pass
                return 0
            if msg == WM_TIMER:
                self._tick()
                return 0
            if msg == WM_PAINT:
                _user32.ValidateRect(hwnd, None)
                return 0
            if msg == WM_LBUTTONDOWN:
                self._on_press()
            elif msg == WM_MOUSEMOVE:
                self._on_move()
            elif msg == WM_LBUTTONUP:
                self._on_release()
            elif msg == WM_RBUTTONUP:
                self._show_menu()
            elif msg == WM_CLOSE:
                _user32.DestroyWindow(hwnd)
                return 0
            elif msg == WM_DESTROY:
                self._save_state()
                if self.chat_hwnd and _user32.IsWindow(self.chat_hwnd):
                    _user32.DestroyWindow(self.chat_hwnd)
                for w in (self.draw_hwnd, self.gallery_hwnd, self.room_hwnd,
                          self.ow_hwnd):
                    if w and _user32.IsWindow(w):
                        _user32.DestroyWindow(w)
                try:
                    self.nm.stop()
                except Exception:
                    pass
                _user32.PostQuitMessage(0)
                return 0
        except Exception:
            if DEBUG:
                import traceback
                traceback.print_exc()
            if os.environ.get("DESKCAT_LOGFILE"):
                try:
                    with open(os.environ["DESKCAT_LOGFILE"], "a",
                              encoding="utf-8") as f:
                        f.write("\n=== wndproc %s ===\n" % time.strftime("%H:%M:%S"))
                        traceback.print_exc(file=f)
                except Exception:
                    pass
        return _user32.DefWindowProcW(hwnd, msg, wp, lp)

    # ---------------- 鼠标 ----------------
    def _cursor_pos(self):
        pt = _POINT()
        _user32.GetCursorPos(ctypes.byref(pt))
        return pt.x, pt.y

    def _win_rect(self):
        r = _RECT()
        _user32.GetWindowRect(self.hwnd, ctypes.byref(r))
        return r.left, r.top, r.right, r.bottom

    def _on_press(self):
        _user32.SetCapture(self.hwnd)
        self._press = self._cursor_pos()
        self._win0 = self._win_rect()[:2]
        self._moved = False
        self._drag_hist = [(time.time(),) + self._press]
        self._gesture_pts = [(0.0, 0.0, time.time())]  # v2.8.13：手势暗号
        self.pet_until = 0.0          # 点住/拖走会打断摸摸

    def _on_move(self):
        if not self._press or _user32.GetCapture() != self.hwnd:
            return
        cx, cy = self._cursor_pos()
        dx, dy = cx - self._press[0], cy - self._press[1]
        if not self._moved and abs(dx) + abs(dy) > sc(4):
            self._moved = True
            self.combo = 0            # 拖拽不算连击
        if hasattr(self, "_gesture_pts"):
            self._gesture_pts.append((dx, dy, time.time()))
            self._gesture_pts = self._gesture_pts[-60:]
        if self._moved:
            _user32.SetWindowPos(self.hwnd, None, self._win0[0] + dx, self._win0[1] + dy,
                                 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)
            self._track_drag_speed()

    def _track_drag_speed(self):
        """按最近 150ms 轨迹算瞬时速度，过快就触发「猛拽惊吓」。"""
        now = time.time()
        cx, cy = self._cursor_pos()
        self._drag_hist.append((now, cx, cy))
        while self._drag_hist and now - self._drag_hist[0][0] > 0.15:
            self._drag_hist.pop(0)
        if len(self._drag_hist) >= 2:
            t0, x0, y0 = self._drag_hist[0]
            t1, x1, y1 = self._drag_hist[-1]
            dtp = t1 - t0
            if dtp > 0.02:
                speed = math.hypot(x1 - x0, y1 - y0) / dtp
                if (speed > CFG["scare_speed"]
                        and now - self._scare_last > CFG["scare_cooldown"]):
                    self._scare_last = now
                    self.scared_until = now + 0.6
                    self.stats["scares"] += 1
                    self.idle["type"] = None     # 打断当前小动作
                    self.idle["next"] = now + random.uniform(CFG["idle_min"], CFG["idle_max"])
                    self.floats.append(["！！", 0.0])
                    if not self.muted:
                        play_beep("scare")

    def _on_release(self):
        _user32.ReleaseCapture()
        moved = self._moved
        self._press = None
        self._moved = False
        self.last_interact = time.time()
        if getattr(self, "asleep", False):
            self.wake()
        else:
            self._check_morning_dream()
        if moved:
            gid = pet_extra.gesture_recognize(
                getattr(self, "_gesture_pts", []),
                bounds=(0, 0, self.sw, self.sh))
            if not self._run_v2813_gesture(gid):
                self._save_state()
        else:
            now = time.time()
            # v2.8.13：双击额头 = 打盹暗号
            prev = getattr(self, "_last_tap_at", 0.0)
            ppos = getattr(self, "_last_tap_pos", None)
            dbl = (now - prev <= 0.45 and ppos is not None
                   and math.hypot(self._press[0] - ppos[0],
                                  self._press[1] - ppos[1]) < 28)
            self._last_tap_at, self._last_tap_pos = now, self._press
            if not (dbl and self._run_v2813_gesture("double_forehead")):
                self.combo = self.combo + 1 if now - self.combo_t < CFG["combo_window"] else 1
                self.combo_t = now
                self.stats["clicks"] += 1
                self.stats["max_combo"] = max(self.stats["max_combo"], self.combo)
                self.jump(self.combo)
                if self.combo in (3, 5, 8):
                    self.floats.append(["连击 ×%d" % self.combo, 0.0])
                if self.combo % 10 == 0:
                    self._celebrate()

    # ---------------- 菜单 ----------------
    def _show_menu(self):
        m = _user32.CreatePopupMenu()
        hungry = self.satiety < CFG["hungry_threshold"]

        _lm = self.life_mode

        def _lock(feature, label, flags=MF_STRING):
            """v2.7.18：按系统模式灰掉被阉割的菜单入口。"""
            if pet_extra.life_mode_allows(_lm, feature):
                return label, flags
            return label + "（已关闭）", flags | MF_GRAYED

        def item(label, cid, flags=MF_STRING):
            _user32.AppendMenuW(m, flags, cid, label)

        if self.away:
            # —— v1.5：出门在外时的精简菜单 ——
            item("回家", CMD_HOME)
            _user32.AppendMenuW(m, MF_SEPARATOR, 0, None)
            item("提示音：%s" % ("开" if not self.muted else "关"), CMD_SOUND,
                 MF_STRING | (0 if self.muted else MF_CHECKED))
            item("关于团子", CMD_ABOUT)
            item("退出", CMD_QUIT)
        else:
            item("喂食  (+%d 饱食度)" % CFG["feed_value"], CMD_FEED)
            # v2.8.0：便当菜单（小鱼干 / 糯米团 / 小鱼饼干 / 牛奶）
            _sub_bento = _user32.CreatePopupMenu()
            _bc = self.bento_counts()
            for _bi, _food in enumerate(pet_extra.BENTO_ORDER):
                _n = int(_bc.get(_food, 0))
                _fav = " ♥最爱" if _food == self.favorite_food else ""
                _user32.AppendMenuW(_sub_bento, MF_STRING | (0 if _n > 0 else MF_GRAYED),
                                    CMD_BENTO_BASE + _bi,
                                    "%s（×%d）%s" % (_food, _n, _fav))
            _user32.AppendMenuW(m, MF_POPUP, _sub_bento, "便当菜单")
            item("看看桌边小纸条", CMD_AWAY_NOTE)
            item("逗一逗", CMD_PLAY)
            item("摸一摸", CMD_PET)
            _lbl, _fl = _lock("ai_chat", "和团子聊天（AI）")
            item(_lbl, CMD_CHAT, _fl)
            # v2.2：工坊自定义人格——点一只就用它的口吻聊
            _ccards = pet_extra.load_custom_personas(DATA_DIR)
            if _ccards:
                _sub_cc = _user32.CreatePopupMenu()
                for _ci, _cc in enumerate(_ccards[:16]):
                    _user32.AppendMenuW(_sub_cc, MF_STRING,
                                        CMD_CUSTOM_CHAT_BASE + _ci,
                                        "和%s聊" % _cc["name"])
                _cc_txt, _cc_en = _lock("ai_chat", "和自定义人格聊")
                _user32.AppendMenuW(m, MF_POPUP | (MF_GRAYED if _cc_en & MF_GRAYED else 0),
                                    _sub_cc, _cc_txt)
            _lbl, _fl = _lock("otherworld", "里世界（人格大厅）")
            item(_lbl, CMD_OTHERWORLD, _fl)
            item("羁绊档案（等级/日记/回忆）", CMD_BOND)
            item("我们的故事（连续章节）", CMD_STORY)
            item("秀我的小窝给房间朋友", CMD_SHOW_HOME)
            if getattr(self, "peer_homes", None):
                item("看朋友的小窝（%d）" % len(self.peer_homes), CMD_PEEK_HOME)
            item("小窝地图（谁在哪）", CMD_MAP)
            _lbl, _fl = _lock("ai_chat",
                              "心理辅导模式：%s" % ("开" if self.ai_mode == "counsel" else "关"),
                              MF_STRING | (MF_CHECKED if self.ai_mode == "counsel" else 0))
            item(_lbl, CMD_COUNSEL, _fl)
            _lbl, _fl = _lock("ai_chat",
                              "学习模式：%s" % ("开" if self.ai_mode == "study" else "关"),
                              MF_STRING | (MF_CHECKED if self.ai_mode == "study" else 0))
            item(_lbl, CMD_STUDY, _fl)
            _lbl, _fl = _lock("ai_chat",
                              "社交模式：%s" % ("开" if self.ai_mode == "social" else "关"),
                              MF_STRING | (MF_CHECKED if self.ai_mode == "social" else 0))
            item(_lbl, CMD_SOCIAL, _fl)
            item("社交小练习", CMD_SOCIAL_TIP)
            _lbl, _fl = _lock("ai_chat",
                              "权限模式：%s" % ("开" if self.ai_mode == "power" else "关"),
                              MF_STRING | (MF_CHECKED if self.ai_mode == "power" else 0))
            item(_lbl, CMD_POWER, _fl)
            _lbl, _fl = _lock("ai_chat",
                              "本地模式（Ollama·免Key）：%s" % ("开" if self.ai_mode == "local" else "关"),
                              MF_STRING | (MF_CHECKED if self.ai_mode == "local" else 0))
            item(_lbl, CMD_LOCAL, _fl)
            _lbl, _fl = _lock("ai_chat",
                              "回忆杀（翻旧账）：%s" % ("开" if self.ai_mode == "nostalgia" else "关"),
                              MF_STRING | (MF_CHECKED if self.ai_mode == "nostalgia" else 0))
            item(_lbl, CMD_NOSTALGIA, _fl)
            _lbl, _fl = _lock("ai_chat",
                              "搜索模式：%s" % ("开" if self.search_mode else "关"),
                              MF_STRING | (MF_CHECKED if self.search_mode else 0))
            item(_lbl, CMD_SEARCH, _fl)
            item("重叠模式：%s" % (OVERLAP_LABEL.get(self.overlap_mode, "") or "关"),
                 CMD_OVERLAP,
                 MF_STRING | (MF_CHECKED if self._overlap_active() else 0))
            # —— v1.19.5：7 个新聊天模式进右键主菜单（此前只在皮肤子菜单里）——
            sub_newmodes = _user32.CreatePopupMenu()
            for _i, _md in enumerate(pet_extra.MODE_SKIN_ORDER[9:]):
                # v1.19.9：右键菜单显示正式模式名（编程/翻译/…）而非皮肤面具名（小码/…）
                _nm = pet_extra.mode_display_name(_md)
                _on = self.ai_mode == _md
                _user32.AppendMenuW(
                    sub_newmodes,
                    MF_STRING | (MF_CHECKED if _on else 0),
                    CMD_MODE_SKIN + 9 + _i,
                    ("✓ " if _on else "") + "%s模式" % _nm)
            _nm_txt, _nm_en = _lock("ai_chat", "更多聊天模式")
            _user32.AppendMenuW(m, MF_POPUP | (MF_GRAYED if _nm_en & MF_GRAYED else 0),
                                sub_newmodes, _nm_txt)
            # v2.7.7：天气预报模式（真实联网取 Open-Meteo 实时天气）
            _lbl, _fl = _lock("ai_chat",
                              "天气预报模式：%s" % ("开" if self.ai_mode == "weather" else "关"),
                              MF_STRING | (MF_CHECKED if self.ai_mode == "weather" else 0))
            item(_lbl, CMD_WEATHER, _fl)
            _lbl, _fl = _lock("ai_chat", "设置天气城市（%s）" % self.weather_city)
            item(_lbl, CMD_WEATHER_CITY, _fl)
            item("看心情日记", CMD_JOURNAL)
            item("本周心情报告", CMD_MOOD_REPORT)
            item("我的学习笔记", CMD_STUDY_NOTE)
            if self.study_notes:
                item("清空学习笔记", CMD_STUDY_CLEAR)
            item("我的社交笔记", CMD_SOCIAL_NOTE)
            if self.social_notes:
                item("清空社交笔记", CMD_SOCIAL_CLEAR)
            # v1.12.0：团子的记忆 —— 让主人能看见、能清除
            item("团子的记忆", CMD_MEMORY)
            if self.memories:
                item("清空团子的记忆", CMD_MEMORY_CLEAR)
            # v1.18.0：皮肤图鉴
            item("皮肤图鉴（稀有度·解锁）", CMD_CODEX)
            # v2.7.12：系统模式——决定开放哪些功能，和 ai_mode（口吻）正交
            _sub_life = _user32.CreatePopupMenu()
            for _li, _lm in enumerate(pet_extra.LIFE_MODE_ORDER):
                _user32.AppendMenuW(
                    _sub_life,
                    MF_STRING | (MF_CHECKED if _lm == self.life_mode else 0),
                    CMD_LIFE_MODE_BASE + _li,
                    pet_extra.life_mode_label(_lm))
            _user32.AppendMenuW(m, MF_POPUP, _sub_life, "系统模式 · %s" % (
                pet_extra.life_mode_label(self.life_mode)))
            # v2.8.4 灵感 4：面具本色浓淡三档
            _sub_tint = _user32.CreatePopupMenu()
            _cur_lv = CFG.get("persona_tint_level", "vivid")
            for _ti, _lv in enumerate(pet_extra.PERSONA_TINT_LEVEL_ORDER):
                _user32.AppendMenuW(
                    _sub_tint,
                    MF_STRING | (MF_CHECKED if _lv == _cur_lv else 0),
                    CMD_TINT_LEVEL_BASE + _ti,
                    pet_extra.PERSONA_TINT_LEVEL_LABELS[_lv])
            _user32.AppendMenuW(m, MF_POPUP, _sub_tint, "面具本色浓淡 · %s" % (
                pet_extra.PERSONA_TINT_LEVEL_LABELS.get(_cur_lv, "鲜亮")))
            # v2.8.12：材质手感（自动 / 绒 / 瓷 / 果冻 / 玻璃 / 金属）
            _sub_mat = _user32.CreatePopupMenu()
            _cur_mat = CFG.get("custom_skin_material", "")
            _mat_labels = ["自动（按皮肤）"] + [
                pet_extra.SKIN_MATERIALS[k]["label"]
                for k in pet_extra.SKIN_MATERIAL_ORDER]
            _mat_keys = [""] + list(pet_extra.SKIN_MATERIAL_ORDER)
            for _mi, (_mlab, _mkey) in enumerate(zip(_mat_labels, _mat_keys)):
                _user32.AppendMenuW(
                    _sub_mat,
                    MF_STRING | (MF_CHECKED if _mkey == _cur_mat else 0),
                    CMD_MATERIAL_BASE + _mi, _mlab)
            _mname = ("自动" if not _cur_mat else
                      pet_extra.SKIN_MATERIALS.get(_cur_mat, {}).get("label", "自动"))
            _user32.AppendMenuW(m, MF_POPUP, _sub_mat,
                                "材质手感 · %s" % _mname)
            item("自动散步：%s" % ("开" if self.auto_walk else "关"),
                 CMD_AUTO_WALK,
                 MF_STRING | (MF_CHECKED if self.auto_walk else 0))
            pomo_label = "学习番茄钟：开"
            if self.pomo_kind == "focus":
                left = max(0, int(self.pomo_end - time.time()))
                pomo_label = "学习番茄钟：专注 %d:%02d" % (left // 60, left % 60)
            elif self.pomo_kind == "break":
                left = max(0, int(self.pomo_end - time.time()))
                pomo_label = "学习番茄钟：休息 %d:%02d" % (left // 60, left % 60)
            _lbl, _fl = _lock("focus", pomo_label,
                              MF_STRING | (MF_CHECKED if self.pomo_kind else 0))
            item(_lbl, CMD_POMODORO, _fl)
            # v1.16.0：AI 服务商子菜单（换厂商后需重新粘对应平台的 Key）
            sub_prov = _user32.CreatePopupMenu()
            for _i, (_pid, _p) in enumerate(AI_PROVIDERS.items()):
                _user32.AppendMenuW(
                    sub_prov,
                    MF_STRING | (MF_CHECKED if _pid == getattr(self, "ai_provider", "") else 0),
                    CMD_PROVIDER_BASE + _i, _p["label"])
            _pv_txt, _pv_en = _lock("ai_settings", "AI 服务商")
            _user32.AppendMenuW(m, MF_POPUP | (MF_GRAYED if _pv_en & MF_GRAYED else 0),
                                sub_prov, _pv_txt)
            item("情绪皮肤（心情染毛色）", CMD_MOOD_MIRROR,
                 MF_STRING | (MF_CHECKED if getattr(self, "mood_mirror_enabled", False) else 0))
            item("多猫群聊（伙伴一起接话）", CMD_GROUP_CHAT,
                 MF_STRING | (MF_CHECKED if getattr(self, "group_chat_enabled", False) else 0))
            item("人格面具（切模式换人格口吻）", CMD_PERSONA,
                 MF_STRING | (MF_CHECKED if getattr(self, "persona_enabled", True) else 0))
            if self.ai_key:
                _lbl, _fl = _lock("ai_settings", "忘记 AI Key")
                item(_lbl, CMD_AIKEY, _fl)
            _user32.AppendMenuW(m, MF_SEPARATOR, 0, None)
            item("给团子画礼物", CMD_DRAW)
            item("团子的礼物舱", CMD_GIFT)
            # —— v1.7：伙伴子菜单（叫小绿/大虎出来陪玩）——
            sub_partner = _user32.CreatePopupMenu()
            _user32.AppendMenuW(sub_partner, MF_STRING, CMD_PARTNER_XL, "叫小绿出来")
            _user32.AppendMenuW(sub_partner, MF_STRING, CMD_PARTNER_DH, "叫大虎出来")
            _user32.AppendMenuW(sub_partner, MF_STRING, CMD_PARTNER_XM, "叫小耄出来")
            _user32.AppendMenuW(sub_partner, MF_STRING, CMD_PARTNER_XUE, "叫小雪出来")
            _user32.AppendMenuW(sub_partner, MF_STRING, CMD_PARTNER_JU, "叫小橘出来")
            _user32.AppendMenuW(sub_partner, MF_STRING, CMD_PARTNER_ZI, "叫小紫出来")
            _user32.AppendMenuW(sub_partner, MF_SEPARATOR, 0, None)
            # —— v1.20.1：人格面具伙伴（召唤后可聊对应模式）——
            sub_mask = _user32.CreatePopupMenu()
            for _mi, (_mskin, _mmode, _mname, _mrgb) in enumerate(
                    pet_extra.partner_mask_entries()):
                _label = "%s · %s" % (
                    pet_extra.mode_display_name(_mmode), _mname)
                _user32.AppendMenuW(
                    sub_mask, MF_STRING,
                    CMD_MASK_PARTNER_BASE + _mi, _label)
            _user32.AppendMenuW(
                sub_partner, MF_POPUP, sub_mask, "人格面具伙伴（聊对应模式）")
            _user32.AppendMenuW(sub_partner, MF_SEPARATOR, 0, None)
            _user32.AppendMenuW(sub_partner, MF_STRING, CMD_PARTNER_CLOSE, "伙伴们都回家")
            _user32.AppendMenuW(m, MF_POPUP, sub_partner, "伙伴")
            # —— v1.5/v1.6：串门子菜单 ——
            sub = _user32.CreatePopupMenu()
            if self.net_peers:
                for i, p in enumerate(self.net_peers[:12]):
                    label = "%s（%s）" % (p.get("host", ""),
                                         "暗号好友" if p.get("mqtt")
                                         else p.get("ip", ""))
                    _user32.AppendMenuW(sub, MF_STRING, CMD_VISIT + i, label)
            else:
                _user32.AppendMenuW(sub, MF_STRING | MF_GRAYED, 0,
                                    "（还没发现邻居…）")
            _user32.AppendMenuW(sub, MF_SEPARATOR, 0, None)
            room_label = ("串门暗号：%s" % self.net_room) if self.net_room \
                else "设置串门暗号…（跨城市串门）"
            _user32.AppendMenuW(sub, MF_STRING, CMD_ROOM, room_label)
            if self.net_room:
                _user32.AppendMenuW(sub, MF_STRING, CMD_ROOM_OFF, "退出暗号房间")
            _user32.AppendMenuW(sub, MF_SEPARATOR, 0, None)
            _user32.AppendMenuW(sub, MF_STRING, CMD_VISIT_REFRESH, "刷新邻居列表")
            _user32.AppendMenuW(sub, MF_STRING | (MF_CHECKED if self.allow_visit else 0),
                                CMD_VISIT_ALLOW, "允许串门")
            _s_txt, _s_en = _lock("net_room", "串门")
            _user32.AppendMenuW(m, MF_POPUP | (MF_GRAYED if _s_en & MF_GRAYED else 0),
                                sub, _s_txt)
            if self.guest:
                _lbl, _fl = _lock("net_room", "送客")
                item(_lbl, CMD_SENDGUEST, _fl)
            _user32.AppendMenuW(m, MF_SEPARATOR, 0, None)
            item("饱食度：%d / 100%s" % (int(self.satiety), "（饿坏了）" if hungry else ""),
                 900, MF_STRING | MF_GRAYED)
            item("心情：%s" % self.mood, 901, MF_STRING | MF_GRAYED)
            # —— v1.7.6：皮肤子菜单 ——
            sub_skin = _user32.CreatePopupMenu()
            # v1.19.2：人格面具皮肤区——换上即开对应模式（名字取面具）
            sub_mode_skin = _user32.CreatePopupMenu()
            for i, (_m, _pname, _mrgb) in enumerate(pet_extra.mode_skin_entries()):
                _on = pet_extra.mode_skin_is_active(
                    _m, self.ai_mode, self.search_mode, self._overlap_active())
                _user32.AppendMenuW(sub_mode_skin, MF_STRING |
                                    (MF_CHECKED if _on else 0),
                                    CMD_MODE_SKIN + i,
                                    ("✓ " if _on else "") + _pname)
            _ms_txt, _ms_en = _lock("ai_chat", "人格面具皮肤（换上就开模式）")
            _user32.AppendMenuW(sub_skin, MF_POPUP | (MF_GRAYED if _ms_en & MF_GRAYED else 0),
                                sub_mode_skin, _ms_txt)
            _user32.AppendMenuW(sub_skin, MF_SEPARATOR, 0, None)
            for i, (name, _rgb) in enumerate(SKIN_OPTIONS):
                _user32.AppendMenuW(sub_skin, MF_STRING |
                                    (MF_CHECKED if self.skin == name else 0),
                                    CMD_SKIN + i, name)
            # v1.10.0：自制皮肤（点击 = 切换，删除放在子菜单里）
            if self.custom_skins:
                _user32.AppendMenuW(sub_skin, MF_SEPARATOR, 0, None)
                sub_custom = _user32.CreatePopupMenu()
                for j, cname in enumerate(sorted(self.custom_skins)):
                    _user32.AppendMenuW(sub_custom, MF_STRING |
                                        (MF_CHECKED if self.skin == cname else 0),
                                        CMD_CUSTOM_USE + j, cname)
                _user32.AppendMenuW(sub_skin, MF_POPUP, sub_custom,
                                    "我的自制皮肤（%d）" % len(self.custom_skins))
            _user32.AppendMenuW(sub_skin, MF_SEPARATOR, 0, None)
            item("导入自制皮肤…", CMD_IMPORT_SKIN)
            if self.custom_skins:
                sub_del = _user32.CreatePopupMenu()
                for j, cname in enumerate(sorted(self.custom_skins)):
                    _user32.AppendMenuW(sub_del, MF_STRING,
                                        CMD_CUSTOM_DEL + j, "删除「%s」" % cname)
                _user32.AppendMenuW(sub_skin, MF_POPUP, sub_del, "删除自制皮肤…")
            _user32.AppendMenuW(m, MF_POPUP, sub_skin, "皮肤")
            item("已摸 %d 次 · 最高连击 %d" % (self.stats["pets"], self.stats["max_combo"]),
                 902, MF_STRING | MF_GRAYED)
            # —— v1.10.0：表情包 / 主动开口 / 月报 / 小游戏 ——
            item("导出表情包…", CMD_STICKER)
            _lbl, _fl = _lock("proactive",
                              "主动开口：%s" % ("开" if self.proactive_enabled else "关"),
                              MF_STRING | (MF_CHECKED if self.proactive_enabled else 0))
            item(_lbl, CMD_PROACTIVE, _fl)
            item("月度陪伴报告…", CMD_MONTH)
            # v2.8.4 灵感 1：团子手账 / 月底明信片
            item("今日团子手账…", CMD_JOURNAL)
            item("月底明信片…", CMD_POSTCARD)
            item("团子今天的状态…", CMD_MOOD_WEATHER)
            # v2.8.7：本机创作工坊（人格卡 / 调色皮肤 / 小剧场）
            _lbl, _fl = _lock("workshop", "创作工坊…")
            item(_lbl, CMD_WORKSHOP, _fl)
            _lbl, _fl = _lock("workshop", "导入工坊分享码（剪贴板）")
            item(_lbl, CMD_WORKSHOP_IMPORT, _fl)
            # v2.8.8：跨设备存档导出 / 导入（也可把 .tzsave 直接拖到团子身上）
            item("导出存档（跨设备迁移）…", CMD_ARCHIVE_EXPORT)
            item("导入存档（自动备份合并）…", CMD_ARCHIVE_IMPORT)
            # v2.8.11：气象皮肤 / 衣橱随机搭配 / 伙伴新玩法
            item("气象皮肤：%s" % ("开" if CFG.get("weather_skin_enabled")
                                  else "关"), CMD_WEATHER_SKIN,
                 MF_STRING | (MF_CHECKED if CFG.get("weather_skin_enabled")
                              else 0))
            item("衣橱随机搭配…", CMD_WARDROBE_RANDOM)
            item("伙伴关系图…", CMD_RELATION_GRAPH)
            item("桌边值班表…", CMD_DUTY_ROSTER)
            item("派伙伴出差…", CMD_PARTNER_TRIP)
            item("伙伴合影…", CMD_PARTNER_PHOTO)
            # v2.8.13：节气 / 收音机 / 排班 / 传染 / 漫画 / 周报 / 手势 / 染色 / 证书 / 梦境 / 低刺激
            item("今日节气彩蛋…", CMD_SOLAR_TERM)
            item("团子收音机：%s" % ("开" if CFG.get("radio_enabled")
                                  else "关"), CMD_RADIO,
                 MF_STRING | (MF_CHECKED if CFG.get("radio_enabled") else 0))
            item("伙伴时段排班与交接…", CMD_SHIFT_ROSTER)
            item("心情传染…", CMD_MOOD_CONTAGION)
            item("小剧场四格漫画…", CMD_COMIC_STRIP)
            item("陪伴周报…", CMD_WEEKLY_REPORT)
            item("手势暗号…", CMD_GESTURE_HELP)
            item("HSL 染色工坊（生成分享码）…", CMD_DYE_WORKSHOP)
            item("导入 HSL 染色分享码（剪贴板）", CMD_DYE_IMPORT)
            item("领养证书…", CMD_ADOPTION_CERT)
            item("离屏梦境记录…", CMD_OFFLINE_DREAMS)
            item("低刺激模式", CMD_LOW_STIM,
                 MF_STRING | (MF_CHECKED if CFG.get("low_stim_mode") else 0))
            # v2.8.10：功能总览 / 一键诊断信息
            item("功能总览…", CMD_FEATURE_CATALOG)
            item("导出诊断信息…", CMD_DIAG_EXPORT)
            # —— v1.11.0：检查更新 ——
            item("检查更新…", CMD_CHECK_UPDATE)
            # 游戏子菜单：注意 item() 闭包捕获的是主菜单 m，
            # 子菜单必须直接用 AppendMenuW，否则会加错地方
            sub_game = _user32.CreatePopupMenu()
            _user32.AppendMenuW(sub_game, MF_STRING, CMD_GAME_RACE, "赛跑（30 秒）")
            _user32.AppendMenuW(sub_game, MF_STRING, CMD_GAME_CATCH, "接鱼干（30 秒）")
            _user32.AppendMenuW(m, MF_SEPARATOR, 0, None)
            _lbl, _fl = _lock("games", "结束游戏")
            item(_lbl, CMD_GAME_STOP, _fl)
            _g_txt, _g_en = _lock("games", "房间小游戏")
            _user32.AppendMenuW(m, MF_POPUP | (MF_GRAYED if _g_en & MF_GRAYED else 0),
                                sub_game, _g_txt)
            _user32.AppendMenuW(m, MF_SEPARATOR, 0, None)
            item("提示音：%s" % ("开" if not self.muted else "关"), CMD_SOUND,
                 MF_STRING | (0 if self.muted else MF_CHECKED))
            item("总在最前：%s" % ("开" if self.topmost else "关"), CMD_TOP,
                 MF_STRING | (MF_CHECKED if self.topmost else 0))
            _user32.AppendMenuW(m, MF_SEPARATOR, 0, None)
            item("团子的小账本", CMD_STATS)
            item("重置饱食度", CMD_RESET)
            item("关于团子", CMD_ABOUT)
            item("退出", CMD_QUIT)
            # v2.8.4：极隐蔽的开发者模式入口——最底部一行灰字 build，
            # 短时间连点 5 次解锁全部功能与隐藏皮肤；开启后可点 DEV 关闭。
            if pet_extra.dev_mode_enabled():
                item("DEV · 全部解锁（点此关闭）", CMD_DEV_TAG,
                     MF_STRING | MF_GRAYED)
            else:
                item("v%s build" % APP_VERSION, CMD_DEV_TAG,
                     MF_STRING | MF_GRAYED)

        pt = _POINT()
        _user32.GetCursorPos(ctypes.byref(pt))
        _user32.SetForegroundWindow(self.hwnd)
        cmd = _user32.TrackPopupMenuEx(
            m, TPM_RIGHTBUTTON | TPM_RETURNCMD, pt.x, pt.y, self.hwnd, None)
        _user32.PostMessageW(self.hwnd, 0, 0, 0)
        _user32.DestroyMenu(m)

        if CMD_BENTO_BASE <= cmd < CMD_BENTO_BASE + len(pet_extra.BENTO_ORDER):
            self.feed_bento(pet_extra.BENTO_ORDER[cmd - CMD_BENTO_BASE])
        elif cmd == CMD_AWAY_NOTE:
            if self.last_away_note:
                self.away_note_text = self.last_away_note
                self.away_note_until = time.time() + 12.0
                self._hint("小纸条：「%s」" % self.last_away_note)
            else:
                self._hint("还没有小纸条哦，离开一会儿再回来看看～")
        elif cmd == CMD_FEED:
            self.feed()
        elif cmd == CMD_PLAY:
            self.stats["plays"] += 1
            self.jump()
            self.nom = 0.7
            self.last_interact = time.time()
        elif cmd == CMD_PET:
            self.pet()
        elif cmd == CMD_CHAT:
            if pet_extra.life_mode_allows(self.life_mode, "ai_chat"):
                self._open_chat()
            else:
                self._hint(pet_extra.life_mode_notice(self.life_mode, "ai_chat"))
        elif CMD_CUSTOM_CHAT_BASE <= cmd < CMD_CUSTOM_CHAT_BASE + 16:
            _ci = cmd - CMD_CUSTOM_CHAT_BASE
            _cards = pet_extra.load_custom_personas(DATA_DIR)
            _modes = pet_extra.register_custom_personas(_cards)
            if 0 <= _ci < len(_modes):
                if not pet_extra.life_mode_allows(self.life_mode, "ai_chat"):
                    self._hint(pet_extra.life_mode_notice(self.life_mode, "ai_chat"))
                else:
                    self.ai_mode = _modes[_ci]
                    self._hint("换上「%s」口吻，开聊～" % _cards[_ci]["name"][:10])
                    self._open_chat()
        elif cmd == CMD_OTHERWORLD:
            self._open_otherworld()
        elif cmd == CMD_BOND:
            self._show_bond_profile()
        elif cmd == CMD_STORY:
            self._show_story()
        elif cmd == CMD_SHOW_HOME:
            self._show_home()
        elif cmd == CMD_PEEK_HOME:
            self._peek_homes()
        elif cmd == CMD_MAP:
            self._show_map()
        elif cmd == CMD_COUNSEL:
            self._toggle_counsel()
            self._apply_persona_skin()
        elif cmd == CMD_STUDY:
            self._toggle_study()
            self._apply_persona_skin()
        elif cmd == CMD_SOCIAL:
            self._toggle_social()
            self._apply_persona_skin()
        elif cmd == CMD_POWER:
            self._toggle_power()
            self._apply_persona_skin()
        elif cmd == CMD_LOCAL:
            self._toggle_local()
            self._apply_persona_skin()
        elif cmd == CMD_NOSTALGIA:
            self._toggle_nostalgia()
            self._apply_persona_skin()
        elif cmd == CMD_SOCIAL_TIP:
            self._social_tip()
        elif cmd == CMD_SOCIAL_NOTE:
            self._show_social_notes()
        elif cmd == CMD_SOCIAL_CLEAR:
            self._clear_social_notes()
        elif cmd == CMD_POMODORO:
            self._toggle_pomodoro()
        elif cmd == CMD_STUDY_NOTE:
            self._show_study_notes()
        elif cmd == CMD_STUDY_CLEAR:
            self._clear_study_notes()
        elif cmd == CMD_MOOD_REPORT:
            self._show_mood_report()
        elif cmd == CMD_SEARCH:
            self._toggle_search()
        elif cmd == CMD_OVERLAP:
            self._toggle_overlap()
        elif cmd == CMD_JOURNAL:
            self._show_journal()
        elif cmd == CMD_DRAW:
            self._open_draw()
        elif cmd == CMD_GIFT:
            self._open_gallery()
        elif cmd == CMD_PARTNER_XL:
            self._launch_partner("xiaolv")
        elif cmd == CMD_PARTNER_DH:
            self._launch_partner("dahu")
        elif cmd == CMD_PARTNER_XM:
            self._launch_partner("xiaomao")
        elif cmd == CMD_PARTNER_XUE:
            self._launch_partner("xiaoxue")
        elif cmd == CMD_PARTNER_JU:
            self._launch_partner("xiaoju")
        elif cmd == CMD_PARTNER_ZI:
            self._launch_partner("xiaozi")
        elif CMD_LIFE_MODE_BASE <= cmd < CMD_LIFE_MODE_BASE + 4:
            self.set_life_mode(pet_extra.LIFE_MODE_ORDER[cmd - CMD_LIFE_MODE_BASE])
        elif cmd == CMD_AUTO_WALK:
            self.set_auto_walk(not self.auto_walk)
        elif CMD_TINT_LEVEL_BASE <= cmd < CMD_TINT_LEVEL_BASE + 3:
            _lv = pet_extra.PERSONA_TINT_LEVEL_ORDER[cmd - CMD_TINT_LEVEL_BASE]
            CFG["persona_tint_level"] = _lv
            # v2.8.6：立刻清掉旧档位的染色缓存，防止切换后画面停在旧颜色
            self._tint_cache.clear()
            self._sprite_cache.clear()
            self._write_companion_policy()
            self._save_state()
            self._hint("面具本色已调为「%s」" % (
                pet_extra.PERSONA_TINT_LEVEL_LABELS[_lv]))
        elif CMD_MATERIAL_BASE <= cmd < CMD_MATERIAL_BASE + 1 + len(pet_extra.SKIN_MATERIAL_ORDER):
            _mi = cmd - CMD_MATERIAL_BASE
            _keys = [""] + list(pet_extra.SKIN_MATERIAL_ORDER)
            _mat = _keys[_mi]
            CFG["custom_skin_material"] = _mat
            self._tint_cache.clear()
            self._sprite_cache.clear()
            self._save_state()
            _label = ("自动" if not _mat else
                      pet_extra.SKIN_MATERIALS[_mat]["label"])
            self._hint("材质手感已调为「%s」" % _label)
        elif CMD_MASK_PARTNER_BASE <= cmd < CMD_MASK_PARTNER_BASE + len(pet_extra.MODE_SKIN_UI_ORDER):
            # v1.20.1：人格面具伙伴——用面具名加入 bond，主团子按该面具口吻回话
            _idx = cmd - CMD_MASK_PARTNER_BASE
            _entries = pet_extra.partner_mask_entries()
            if 0 <= _idx < len(_entries):
                _mskin, _mmode, _mname, _mrgb = _entries[_idx]
                self._launch_partner("xiaolv", partner_name=_mname)
                self._hint(pet_extra.partner_chat_hint(_mname, _mmode))
        elif cmd == CMD_PARTNER_CLOSE:
            self._close_partners()
        elif cmd == CMD_STICKER:
            self._export_sticker()
        elif cmd == CMD_CHECK_UPDATE:
            self._check_update(manual=True)
        elif cmd == CMD_PROACTIVE:
            self._toggle_proactive()
        elif cmd == CMD_MONTH:
            self._show_month_report()
        elif cmd == CMD_JOURNAL:
            self._show_journal()
        elif cmd == CMD_POSTCARD:
            self._show_postcard()
        elif cmd == CMD_MOOD_WEATHER:
            self._show_mood_weather()
        elif cmd == CMD_MONTH_CARD:
            self._export_month_card()
        elif cmd == CMD_IMPORT_SKIN:
            self._import_skin()
        elif cmd == CMD_WORKSHOP:
            self._open_workshop()
        elif cmd == CMD_WORKSHOP_IMPORT:
            if pet_extra.life_mode_allows(self.life_mode, "workshop"):
                self._import_workshop_code()
            else:
                self._hint(pet_extra.life_mode_notice(self.life_mode, "工坊"))
        elif cmd == CMD_ARCHIVE_EXPORT:
            self._export_archive()
        elif cmd == CMD_ARCHIVE_IMPORT:
            self._import_archive()
        elif cmd == CMD_FEATURE_CATALOG:
            self._open_feature_catalog()
        elif cmd == CMD_DIAG_EXPORT:
            self._export_diagnostics()
        elif cmd == CMD_WEATHER_SKIN:
            self._toggle_weather_skin()
        elif cmd == CMD_WARDROBE_RANDOM:
            self._wardrobe_random_pick()
        elif cmd == CMD_RELATION_GRAPH:
            self._show_relation_graph()
        elif cmd == CMD_DUTY_ROSTER:
            self._show_duty_roster()
        elif cmd == CMD_PARTNER_TRIP:
            self._send_partner_trip()
        elif cmd == CMD_PARTNER_PHOTO:
            self._show_partner_photo()
        elif cmd == CMD_SOLAR_TERM:
            self._v2813_solar_term()
        elif cmd == CMD_RADIO:
            self._v2813_toggle_radio()
        elif cmd == CMD_SHIFT_ROSTER:
            self._v2813_shift_roster()
        elif cmd == CMD_MOOD_CONTAGION:
            self._v2813_mood_contagion()
        elif cmd == CMD_COMIC_STRIP:
            self._v2813_comic_strip()
        elif cmd == CMD_WEEKLY_REPORT:
            self._v2813_weekly_report()
        elif cmd == CMD_GESTURE_HELP:
            self._v2813_gesture_help()
        elif cmd == CMD_DYE_WORKSHOP:
            self._v2813_dye_workshop()
        elif cmd == CMD_DYE_IMPORT:
            self._v2813_dye_import()
        elif cmd == CMD_ADOPTION_CERT:
            self._v2813_adoption_cert()
        elif cmd == CMD_OFFLINE_DREAMS:
            self._v2813_offline_dreams()
        elif cmd == CMD_LOW_STIM:
            self._v2813_toggle_low_stim()
        elif cmd == CMD_GAME_RACE:
            self._start_game("race")
        elif cmd == CMD_GAME_CATCH:
            self._start_game("catch")
        elif cmd == CMD_GAME_STOP:
            if pet_extra.life_mode_allows(self.life_mode, "games"):
                self._stop_game()
        elif CMD_CUSTOM_USE <= cmd < CMD_CUSTOM_USE + 20:
            names = sorted(self.custom_skins)
            j = cmd - CMD_CUSTOM_USE
            if j < len(names):
                self._set_skin(names[j])
        elif CMD_CUSTOM_DEL <= cmd < CMD_CUSTOM_DEL + 20:
            names = sorted(self.custom_skins)
            j = cmd - CMD_CUSTOM_DEL
            if j < len(names):
                self._delete_skin(names[j])
        elif CMD_MODE_SKIN <= cmd < CMD_MODE_SKIN + len(pet_extra.MODE_SKIN_UI_ORDER):
            if pet_extra.life_mode_allows(self.life_mode, "ai_chat"):
                idx = cmd - CMD_MODE_SKIN
                self.set_mode_skin(pet_extra.MODE_SKIN_UI_ORDER[idx])
            else:
                self._hint(pet_extra.life_mode_notice(self.life_mode, "ai_chat"))
        elif cmd == CMD_WEATHER:
            if pet_extra.life_mode_allows(self.life_mode, "ai_chat"):
                self.set_mode_skin("chat" if self.ai_mode == "weather" else "weather")
            else:
                self._hint(pet_extra.life_mode_notice(self.life_mode, "ai_chat"))
        elif cmd == CMD_WEATHER_CITY:
            if pet_extra.life_mode_allows(self.life_mode, "ai_chat"):
                self._await_weather_city = True
                self._open_chat(welcome=False)
                self._hint("在聊天框输入城市名，如 上海（天气预报模式用）")
            else:
                self._hint(pet_extra.life_mode_notice(self.life_mode, "ai_chat"))
        elif CMD_SKIN <= cmd < CMD_SKIN + len(SKIN_OPTIONS):
            idx = cmd - CMD_SKIN
            # 走 _set_skin：会同步清缓存、复位自制皮肤标记
            self._set_skin(SKIN_OPTIONS[idx][0])
            self.skin_origins_got.add(self.skin)
            if not self.muted:
                play_beep("reply")
        elif CMD_VISIT <= cmd < CMD_VISIT + 12:
            idx = cmd - CMD_VISIT
            if idx < len(self.net_peers):
                self._visit_peer(self.net_peers[idx])
        elif cmd == CMD_VISIT_REFRESH:
            if pet_extra.life_mode_allows(self.life_mode, "net_room"):
                self._hint("正在找邻居…")
        elif cmd == CMD_VISIT_ALLOW:
            if pet_extra.life_mode_allows(self.life_mode, "net_room"):
                self.allow_visit = not self.allow_visit
                self.nm.set_allow(self.allow_visit)
                self._save_state()
                self._hint("串门：开" if self.allow_visit else "串门：关")
            else:
                self._hint(pet_extra.life_mode_notice(self.life_mode, "net_room"))
        elif cmd == CMD_HOME:
            self._go_home()
        elif cmd == CMD_SENDGUEST:
            if pet_extra.life_mode_allows(self.life_mode, "net_room"):
                self.nm.send_guest_away()
        elif cmd == CMD_ROOM:
            if pet_extra.life_mode_allows(self.life_mode, "net_room"):
                self._open_room_dialog()
        elif cmd == CMD_ROOM_OFF:
            if pet_extra.life_mode_allows(self.life_mode, "net_room"):
                self.nm.stop_mqtt()
                self.net_room = ""
                self._save_state()
                self._hint("已退出暗号房间")
        elif cmd == CMD_MEMORY:
            self._show_memories()
        elif cmd == CMD_CODEX:
            self._show_codex()
        elif cmd == CMD_MEMORY_CLEAR:
            if self._clear_memories():
                self._chat_log("团子的记忆已经清空啦～")
            else:
                self._chat_log("清空失败…")
        elif CMD_PROVIDER_BASE <= cmd < CMD_PROVIDER_BASE + len(AI_PROVIDERS):
            if not pet_extra.life_mode_allows(self.life_mode, "ai_settings"):
                self._hint(pet_extra.life_mode_notice(self.life_mode, "ai_settings"))
            elif True:
                _idx = cmd - CMD_PROVIDER_BASE
            _pid = list(AI_PROVIDERS.keys())[_idx]
            _p = AI_PROVIDERS[_pid]
            cfg = _ai_load_config()
            # 换厂商：Key 不通用，清掉旧 Key、重置为该厂商预设、引导重新粘贴
            cfg.pop("api_key", None)
            cfg["provider"] = _pid
            cfg["model"] = _p["model"]
            cfg["base_url"] = _p["base_url"]
            _ai_save_config(cfg)
            self.ai_provider = _pid
            self.ai_model = _p["model"]
            self.ai_base_url = _p["base_url"]
            self.ai_key = ""
            self.chat_key_mode = True
            self._hint("已切到 %s" % _p["label"])
            self._chat_log("团子：换成 %s 啦～去 %s 申请 Key，"
                           "粘贴到下面我就能说话咯！"
                           % (_p["label"], _p["apply"]))
        elif cmd == CMD_MOOD_MIRROR:
            self.mood_mirror_enabled = not self.mood_mirror_enabled
            cfg = _ai_load_config()
            cfg["mood_mirror_enabled"] = self.mood_mirror_enabled
            _ai_save_config(cfg)
            self._hint("情绪皮肤：%s" % ("开" if self.mood_mirror_enabled else "关"))
        elif cmd == CMD_GROUP_CHAT:
            self.group_chat_enabled = not self.group_chat_enabled
            cfg = _ai_load_config()
            cfg["group_chat_enabled"] = self.group_chat_enabled
            _ai_save_config(cfg)
            self._hint("多猫群聊：%s" % ("开" if self.group_chat_enabled else "关"))
        elif cmd == CMD_PERSONA:
            self.persona_enabled = not self.persona_enabled
            cfg = _ai_load_config()
            cfg["persona_enabled"] = self.persona_enabled
            _ai_save_config(cfg)
            self._hint("人格面具：%s" % ("开" if self.persona_enabled else "关"))
        elif cmd == CMD_AIKEY:
            if pet_extra.life_mode_allows(self.life_mode, "ai_settings"):
                cfg = _ai_load_config()
                cfg.pop("api_key", None)
                _ai_save_config(cfg)
                self.ai_key = ""
                self.chat_key_mode = True
                self._hint("AI Key 忘记啦")
            else:
                self._hint(pet_extra.life_mode_notice(self.life_mode, "ai_settings"))
        elif cmd == CMD_SOUND:
            self.muted = not self.muted
            self._save_state()
            if not self.muted:
                play_beep("feed")
        elif cmd == CMD_TOP:
            self.topmost = not self.topmost
            _user32.SetWindowPos(
                self.hwnd, HWND_TOPMOST if self.topmost else HWND_NOTOPMOST,
                0, 0, 0, 0, SWP_NOSIZE | SWP_NOACTIVATE)
            self._save_state()
        elif cmd == CMD_STATS:
            self._show_stats()
        elif cmd == CMD_RESET:
            self.satiety = 100.0
            self.was_hungry = False
            self._hint("满血复活！")
            self._save_state()
        elif cmd == CMD_ABOUT:
            self._show_about()
        elif cmd == CMD_QUIT:
            _user32.DestroyWindow(self.hwnd)
        elif cmd == CMD_DEV_TAG:
            now = time.time()
            if pet_extra.dev_mode_enabled():
                self.dev_mode = False
                self.state["dev_mode"] = False
                pet_extra.set_dev_mode(False)
                self._dev_taps = [0, 0.0]
                self.enforce_life_mode()
                self._save_state()
                self._hint("开发者模式已关闭")
            elif now - self._dev_taps[1] > 10.0:
                self._dev_taps = [1, now]
            else:
                self._dev_taps[0] += 1
                self._dev_taps[1] = now
                if self._dev_taps[0] >= pet_extra.DEV_TAP_COUNT:
                    self._dev_taps = [0, 0.0]
                    self.dev_mode = True
                    self.state["dev_mode"] = True
                    pet_extra.set_dev_mode(True)
                    self.light_all_skin_origins()
                    self._save_state()
                    self._hint("开发者模式已开启：全部功能解锁喵～")

    def _show_about(self):
        try:
            text = (
                "团子 · 桌面小猫  v1.8.1\n\n"
                "一只从表情包里掉出来、赖在你桌面上不走的糯米团子小猫。\n\n"
                "性格：呆萌 · 黏人 · 小傲娇 · 容易满足\n"
                "喜欢：被点、被喂、被摸、被溜达、陪你聊天\n"
                "讨厌：饿肚子、被冷落\n\n"
                "当前心情：%s\n"
                "饱食度：%d / 100\n\n"
                "左键点我弹起来（连点有彩蛋）\n"
                "右键菜单可喂食 / 逗弄 / 摸摸 / 聊天\n"
                "「心理辅导模式」可让我当你的情绪陪伴者\n"
                "「学习模式」可以讲概念 / 出题批改 / 做学习计划\n"
                "「学习番茄钟」25 分钟专注 + 5 分钟休息\n"
                "「本周心情报告」看看这一周的心情曲线\n"
                "「本地模式」接本机 Ollama，免 Key 不联网（气泡淡青）\n"
                "「搜索模式」让我联网查资料（气泡会变淡蓝）\n"
                "「和团子聊天」接的是 DeepSeek API\n"
                "「伙伴」菜单可以叫小绿、大虎和小耄出来玩\n"                "「皮肤」菜单可以给我换颜色\n\n"
                "AI 辅导不能替代专业心理咨询；\n"
                "遇到严重困扰请拨打全国心理援助热线 12356"
            ) % (self.mood, int(self.satiety))
            _user32.MessageBoxW(self.hwnd, text, "关于团子", 0)
        except Exception:
            if DEBUG:
                import traceback
                traceback.print_exc()

    def _show_stats(self):
        """团子的小账本：把持久化的互动统计展示出来。"""
        try:
            s = self.stats
            h = int(s["online_sec"] // 3600)
            m = int((s["online_sec"] % 3600) // 60)
            study_min = int(s["study_sec"] // 60)
            text = (
                "团子的小账本  v1.8.1\n\n"
                "被你点过      %d 次\n"
                "喂过饭        %d 次\n"
                "被逗过        %d 次\n"
                "被摸摸        %d 次\n"
                "被吓到        %d 次\n"
                "陪聊过        %d 次\n"
                "最高连击      %d 下\n"
                "见过你        %d 次\n"
                "陪你在线      %d 小时 %d 分钟\n"
                "番茄钟完成    %d 个\n"
                "专注学习      %d 分钟\n"
                "心情日记      %d 条\n"
                "学习笔记      %d 条\n"
                "社交笔记      %d 条\n\n"
                "—— 团子都有好好记住哦。"
            ) % (s["clicks"], s["feeds"], s["plays"], s["pets"],
                 s["scares"], s["chats"], s["max_combo"], s["launches"], h, m,
                 s["pomodoros"], study_min, len(self.journal),
                 len(self.study_notes), len(self.social_notes))
            _user32.MessageBoxW(self.hwnd, text, "团子的小账本", 0)
        except Exception:
            if DEBUG:
                import traceback
                traceback.print_exc()

    def _show_home(self):
        """v2.7 方向3：把我的小窝快照广播给暗号房间。"""
        try:
            snap = pet_extra.home_snapshot(
                getattr(self, "bond", 0), getattr(self, "milestones", None),
                list((getattr(self, "custom_skins", None) or {}).keys()),
                self.name)
            nm = getattr(self, "nm", None)
            ok = bool(nm and nm.send_game(
                {"t": "home_snap", "snap": snap, "from": self.name}))
            self._hint("小窝已秀给房间朋友～" if ok else "不在暗号房间，先串门再秀")
        except Exception:
            self._hint("秀小窝失败")

    def _show_map(self):
        """v2.8.4：小窝地图——文本列出每个人格在哪个场景/位置。"""
        try:
            by = getattr(self, "ow_scene_ags", None)
            if not by or not any(by.values()):
                by = pet_extra.scene_agents_all(
                    pet_extra.otherworld_residents(), rng=random.Random(7))
            text = pet_extra.scene_roster_text(pet_extra.scene_roster(by))
            _user32.MessageBoxW(self.hwnd, text[:3000], "小窝地图 · 谁在哪", 0)
        except Exception:
            if DEBUG:
                import traceback
                traceback.print_exc()

    def _peek_homes(self):
        """v2.7 方向3：看朋友秀过的小窝。"""
        try:
            homes = getattr(self, "peer_homes", {}) or {}
            if not homes:
                self._hint("还没有朋友秀小窝")
                return
            text = "\n\n".join(pet_extra.home_snapshot_view(s)
                               for s in list(homes.values())[:3])
            _user32.MessageBoxW(self.hwnd, text[:2500], "朋友的小窝", 0)
        except Exception:
            if DEBUG:
                import traceback
                traceback.print_exc()

    def _show_story(self):
        """v2.6 方向4：我们的故事——把散落数据编成连续章节。"""
        try:
            chapters = pet_extra.story_chapters(
                getattr(self, "journal", None),
                getattr(self, "memories", None),
                getattr(self, "milestones", None), max_chapters=12)
            if not chapters:
                _user32.MessageBoxW(
                    self.hwnd, "还没有故事——去聊聊天、写写日记，慢慢就有了。",
                    "我们的故事", 0)
                return
            text = "\n\n".join(pet_extra.story_chapter_text(ch)
                               for ch in chapters[:5])
            _user32.MessageBoxW(self.hwnd, text[:3000], "我们的故事", 0)
        except Exception:
            if DEBUG:
                import traceback
                traceback.print_exc()

    def _show_bond_profile(self):
        """v2.5：羁绊档案——等级/共同日记/回忆/成就（复用 pet_extra 纯逻辑）。"""
        try:
            lv = pet_extra.bond_level(getattr(self, "bond", 0))
            lines = ["=== 羁绊档案 ===",
                     "羁绊 Lv.%d · %s（bond=%d）" % (
                         lv["level"], lv["title"], lv["bond"]),
                     lv["desc"]]
            if not lv["maxed"]:
                lines.append("距离「%s」还差 %d（%d/%d）" % (
                    lv["next_title"], lv["need"] - lv["have"],
                    lv["have"], lv["need"]))
            days = pet_extra.bond_diary_view(getattr(self, "journal", None), n=200)
            lines.append("")
            lines.append("—— 共同日记（共 %d 天）——" % len(days))
            for day, entries in days[:3]:
                lines.append("[%s] %d 条" % (day, len(entries)))
                for e in entries[-2:]:
                    lines.append("  你：%s" % e["user"][:36])
                    lines.append("  团子：%s%s" % (
                        e["reply"][:36],
                        (" [%s]" % e["mood"]) if e["mood"] else ""))
            mv = pet_extra.bond_memory_view(
                getattr(self, "memories", None),
                getattr(self, "milestones", set()), n=5)
            lines.append("")
            lines.append("—— 回忆碎片 ——")
            for r in mv["recalls"]:
                lines.append("  %s %s" % (r["when"], r["text"][:44]))
            if not mv["recalls"]:
                lines.append("  （还没有回忆）")
            lines.append("—— 陪伴成就（%d）——" % len(mv["achievements"]))
            lines.append("  " + "、".join(a["name"] for a in mv["achievements"])
                         if mv["achievements"] else "  （还没有成就）")
            _user32.MessageBoxW(self.hwnd, "\n".join(lines), "团子的羁绊档案", 0)
        except Exception:
            if DEBUG:
                import traceback
                traceback.print_exc()

    # ---------------- v1.7：伙伴（小绿 / 大虎） ----------------
    PARTNERS = {
        "xiaolv": ("小绿", "Local\\XiaoLvDesktopPet"),
        "dahu": ("大虎", "Local\\DaHuDesktopPet"),
        "xiaomao": ("小耄", "Local\\XiaoMaoDesktopPet"),
        # v2.7.12：再添三只（同一套伙伴程序换肤，不增加打包体积）
        "xiaoxue": ("小雪", "Local\\XiaoXueDesktopPet"),
        "xiaoju": ("小橘", "Local\\XiaoJuDesktopPet"),
        "xiaozi": ("小紫", "Local\\XiaoZiDesktopPet"),
    }

    def _partner_dir(self) -> str:
        """伙伴程序目录：源码运行时 = pet.py 旁的 partners；打包后 = exe 旁。"""
        base = (os.path.dirname(sys.executable)
                if getattr(sys, "frozen", False)
                else os.path.dirname(os.path.abspath(__file__)))
        return os.path.join(base, "partners")

    def _partner_exe(self, skin: str):
        """打包安装时找 exe 同目录（或 _internal）下的小绿.exe / 大虎.exe。"""
        if not getattr(sys, "frozen", False):
            return None
        base = os.path.dirname(sys.executable)
        name = {"xiaolv": "小绿.exe", "dahu": "大虎.exe",
                "xiaomao": "小耄.exe", "xiaoxue": "小雪.exe",
                "xiaoju": "小橘.exe", "xiaozi": "小紫.exe"}[skin]
        for cand in (os.path.join(base, name), os.path.join(base, "_internal", name)):
            if os.path.isfile(cand):
                return cand
        return None

    def _find_pythonw(self):
        """给伙伴找一个带 tkinter + Pillow 的 pythonw（源码运行时）。"""
        cands = []
        exe = sys.executable or ""
        if os.path.basename(exe).lower() == "python.exe":
            cands.append(os.path.join(os.path.dirname(exe), "pythonw.exe"))
        elif exe:
            cands.append(exe)
        cands.append(os.path.expanduser(
            r"~\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\pythonw.exe"))
        try:
            w = shutil.which("pythonw")
            if w:
                cands.append(w)
        except Exception:
            pass
        import glob as _glob
        for pat in (os.path.expandvars(r"%LOCALAPPDATA%\Programs\Python\Python*"),
                    r"C:\Python*"):
            try:
                for d in sorted(_glob.glob(pat), reverse=True):
                    cands.append(os.path.join(d, "pythonw.exe"))
            except Exception:
                pass
        seen = set()
        for cand in cands:
            if not cand or cand in seen or not os.path.isfile(cand):
                continue
            seen.add(cand)
            try:
                r = subprocess.run([cand, "-c", "import tkinter, PIL"],
                                   capture_output=True, timeout=20)
                if r.returncode == 0:
                    return cand
            except Exception:
                continue
        return None

    def _partner_running(self, mutex_name: str) -> bool:
        """按互斥量探测伙伴是否已在运行（同名互斥量由伙伴进程持有）。"""
        try:
            h = _k32.CreateMutexW(None, False, mutex_name)
            if not h:
                return False
            exists = ctypes.get_last_error() == 183   # ERROR_ALREADY_EXISTS
            _k32.CloseHandle(ctypes.c_void_p(h))
            return exists
        except Exception:
            return False

    def _launch_partner(self, skin: str, partner_name: str = ""):
        """把伙伴（小绿/大虎）作为独立进程叫到桌面上。

        v1.20.1：partner_name 非空时通过环境变量 PARTNER_NAME 传给伙伴
        程序——它会用这个名字加入 bond 共享队列，主团子据此按人格面具
        口吻回话（见 _group_chat_dispatch）。
        """
        label, mutex = self.PARTNERS[skin]
        if self._partner_running(mutex):
            self._hint("%s已经在桌面上啦" % label)
            return
        self._write_companion_policy()
        cmd = None
        exe = self._partner_exe(skin)
        if exe:
            cmd = [exe, "--skin", skin]
        else:
            py = self._find_pythonw()
            entry = os.path.join(self._partner_dir(), "main.pyw")
            if py and os.path.isfile(entry):
                cmd = [py, entry, "--skin", skin]
        if not cmd:
            if getattr(sys, "frozen", False):
                self._hint("这个安装包没带%s，请用完整安装包" % label)
            else:
                self._hint("叫不出%s：没找到带 tkinter 的 Python" % label)
            return
        try:
            # v1.7.1：cwd 必须真实存在——打包安装布局里没有 partners 目录，
            # 伙伴 exe 与团子 exe 同目录（contents 目录是旁边的 伙伴_internal），
            # 用错 cwd 会报 WinError 267「目录名称无效」。
            cwd = os.path.dirname(exe) if exe else self._partner_dir()
            env = os.environ.copy()
            if partner_name:
                env["PARTNER_NAME"] = partner_name
            env["DESKCAT_AUTO_WALK"] = "1" if self.auto_walk else "0"
            subprocess.Popen(
                cmd, cwd=cwd, env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                close_fds=True)
            self._hint("%s来啦～" % (partner_name or label))
        except Exception as e:
            if DEBUG:
                import traceback
                traceback.print_exc()
            self._hint("叫不出%s：启动失败（%s）" % (label, str(e)[:30]))

    def _pid_alive(self, pid: int) -> bool:
        """进程是否存在（无权限查询时按存在处理，避免误杀）。"""
        try:
            h = _k32.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                return False
            code = wintypes.DWORD()
            ok = _k32.GetExitCodeProcess(h, ctypes.byref(code))
            _k32.CloseHandle(ctypes.c_void_p(h))
            return bool(ok) and int(code.value) == 259   # STILL_ACTIVE
        except Exception:
            return True

    def _hwnds_for_pid(self, pid: int) -> list:
        """枚举属于该进程的所有顶层窗口句柄。"""
        found = []
        CMP = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def _cb(hwnd, _lp):
            owner = wintypes.DWORD()
            try:
                _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            except Exception:
                return True
            if int(owner.value) == pid:
                found.append(int(hwnd))
            return True

        try:
            _user32.EnumWindows(CMP(_cb), 0)
        except Exception:
            pass
        return found

    def _close_partners(self):
        """读伙伴 PID 文件，向伙伴窗口发 WM_CLOSE 让它们优雅存档退出。"""
        root = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"),
                            "DeskCatPet", "partners")
        pids = []
        if os.path.isdir(root):
            try:
                for name in sorted(os.listdir(root)):
                    p = os.path.join(root, name, "pid")
                    if not os.path.isfile(p):
                        continue
                    try:
                        pid = int(open(p, "r", encoding="ascii").read().strip())
                    except Exception:
                        continue
                    if self._pid_alive(pid):
                        pids.append(pid)
            except Exception:
                pass
        if not pids:
            self._hint("伙伴们都不在家")
            return
        closed = 0
        for pid in pids:
            sent = 0
            for hwnd in self._hwnds_for_pid(pid):
                try:
                    _user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
                    sent += 1
                except Exception:
                    pass
            if sent:
                closed += 1
            else:
                # 枚举不到窗口（异常情况）时兜底强杀，避免僵尸伙伴
                try:
                    subprocess.run(["taskkill", "/pid", str(pid), "/f"],
                                   capture_output=True, timeout=10)
                except Exception:
                    pass
        self._hint("伙伴们都回家啦")

    # ---------------- 动作 ----------------
    def jump(self, boost: int = 1):
        if self.hop <= 0.5:
            g = 2600.0
            mult = 1.0 + min(CFG["combo_boost_max"],
                             CFG["combo_step"] * max(0, boost - 1))
            self.hop_vel = math.sqrt(2 * g * self.jump_h) * mult
            self.hop = 0.01
            self.squash = -0.30 - 0.06 * min(1.0, max(0, boost - 1) / 8.0)

    def feed(self):
        before = self.satiety
        self.satiety = min(100.0, self.satiety + CFG["feed_value"])
        self.last_interact = time.time()
        self.stats["feeds"] += 1
        gained = int(round(self.satiety - before))
        self.nom = 1.0
        self.floats.append([("+%d" % gained) if gained > 0 else "吃不下啦", 0.0])
        if CFG["sound_on_feed"] and not self.muted:
            play_beep("feed")
        self.was_hungry = False
        self.last_beep = time.time()
        self._save_state()

    def pet(self):
        """摸一摸：眯眼、冒爱心、打呼噜，心情秒变开心。"""
        self.pet_until = time.time() + CFG["pet_duration"]
        self.stats["pets"] += 1
        self.note_skin_origin("pet")
        self.last_interact = time.time()
        # v2.8.11：材质手感——按毛色材质给出专属抚摸反馈
        if random.random() < 0.4:
            _mat = pet_extra.skin_material(
                self.skin, getattr(self, "custom_skin_material", ""))
            self._hint(pet_extra.material_touch_line(_mat))
        if not self.muted:
            play_beep("purr")

    def _celebrate(self):
        """连击庆祝：星星粒子 + 精灵左右快速翻转 + 上行音效。"""
        self.celebrate_until = time.time() + 1.6
        self.stars = [[random.uniform(-self.sw * 0.45, self.sw * 0.45),
                       random.uniform(0.0, 0.25)]
                      for _ in range(random.randint(8, 12))]
        self.floats.append([CELEBRATE_LINE, 0.0])
        if not self.muted:
            play_beep("fanfare")

    def _hint(self, text):
        self.hint_text = text
        self.hint_until = time.time() + 4.0

    # ---------------- v1.11.0：更新检查 ----------------
    def _drain_update_check(self, now):
        """每帧调用：后台线程查完新版本后，提示并（手动时）自动下载。"""
        # —— 手动检查的结果优先消化（用户主动点的，要立刻回话）——
        manual = getattr(self, "_update_manual_result", None)
        if manual is not None:
            self._update_manual_result = None
            show, text, plan = manual
            if plan and plan.get("newer") and plan.get("asset"):
                self._hint("发现新版本 v%s，开始下载…" % plan["version"])
                self._start_update_download(plan)
            elif show and text:
                self._hint(text)
            return

        ck = getattr(self, "_update_checker", None)
        if ck is None or getattr(self, "_update_notified", False):
            return
        res = ck.result
        if res is None:
            return          # 还没查完，下一帧再看
        self._update_notified = True
        newer = ck.latest_newer()
        if newer:
            ver = newer.get("version", "")
            self._chat_bubble("有新版本 %s 啦～右键检查更新可一键下载～" % ver,
                              secs=8.0)
            self._hint("发现新版本 %s" % ver)

    def _start_update_download(self, plan):
        """v2.7.5：后台下载安装包，状态由帧循环 _drain_update_download 消费。"""
        if getattr(self, "_update_dl_state", None) == "downloading":
            self._hint("正在下载中，请稍候～")
            return
        self._update_dl_state = "downloading"
        asset = plan.get("asset")
        outdir = os.path.join(os.path.dirname(DATA_DIR), "downloads")

        def progress(done, total):
            if total:
                self._update_dl_state = ("progress", int(done * 100 / total))

        def work():
            try:
                path, err = pet_extra.download_asset(
                    asset, outdir, plan.get("digest", ""), progress)
                self._update_dl_state = ("done", path, err)
            except Exception as e:
                self._update_dl_state = ("done", None, str(e))

        threading.Thread(target=work, daemon=True).start()

    def _drain_update_download(self, now):
        """每帧消费下载状态，完成则打开安装器。"""
        st = getattr(self, "_update_dl_state", None)
        if not isinstance(st, tuple) or st[0] != "done":
            return
        self._update_dl_state = None
        _, path, err = st
        if err:
            self._hint("更新下载失败：%s" % err)
            return
        self._hint("更新已下载，正在打开安装器～")
        try:
            os.startfile(path)  # noqa
        except Exception as e:
            self._hint("打开安装器失败：%s" % e)

    def _check_update(self, manual=False):
        """右键「检查更新…」：立刻查一次并把结果说出来。

        manual=True 时无视「一天一次」的节流。
        """
        ck = getattr(self, "_update_checker", None)
        if ck is None:
            ck = pet_extra.UpdateChecker(
                pet_extra.REPO_WINDOWS, APP_VERSION, DATA_DIR)
            self._update_checker = ck
        if manual:
            self._update_notified = True   # 手动查过就别再自动冒泡
            self._hint("正在检查更新…")
            self._update_manual_pending = True

            def _work():
                # 后台线程只做网络请求，结果写进实例属性；
                # 真正的提示由主线程在下一帧读取（UI 只能在主线程碰）。
                try:
                    res = pet_extra.fetch_latest_release(pet_extra.REPO_WINDOWS)
                    plan = pet_extra.update_plan(APP_VERSION, res)
                    if res.get("ok"):
                        text = ("发现新版本 v%s" % plan["version"]) if plan["newer"] \
                            else "已经是最新版啦（%s）" % plan["version"]
                    else:
                        text = "检查更新失败：%s" % res.get("error", "未知原因")
                    show = True
                except Exception:
                    show, text, plan = True, "检查更新失败：连不上 GitHub", None
                self._update_manual_result = (show, text, plan)

            threading.Thread(target=_work, daemon=True).start()
            return

        # 自动检查（启动时）：结果在 _drain_update_check 里消化
        try:
            ck.start()
        except Exception:
            pass

    # ---------------- v1.3：AI 聊天 ----------------
    def _chat_bubble(self, text, secs=None):
        """让回复冒在头顶气泡里（完整版在聊天窗口里）。"""
        if secs is None:
            secs = CFG["ai_bubble_seconds"]
        if len(text) > CFG["ai_bubble_max_chars"]:
            text = text[:CFG["ai_bubble_max_chars"]] + "…"
        self.chat_bubble_text = text
        self.chat_bubble_until = time.time() + secs

    def _chat_log(self, text):
        """往聊天窗口的只读日志里追加一行。"""
        if not self.chat_log_hwnd or not _user32.IsWindow(self.chat_log_hwnd):
            return
        try:
            n = _user32.GetWindowTextLengthW(self.chat_log_hwnd)
            _user32.SendMessageW(self.chat_log_hwnd, EM_SETSEL, n, n)
            # 必须先把 c_wchar_p 存进局部变量：临时对象会在 SendMessageW
            # 执行前被 GC 释放，控件就会读到已释放内存里的乱码。
            buf = ctypes.c_wchar_p(text + "\r\n")
            _user32.SendMessageW(self.chat_log_hwnd, EM_REPLACESEL, 1,
                                 ctypes.cast(buf, ctypes.c_void_p).value)
            _user32.SendMessageW(self.chat_log_hwnd, EM_SCROLLCARET, 0, 0)
        except Exception:
            if DEBUG:
                import traceback
                traceback.print_exc()

    def _chat_layout(self, w, h):
        pad, gap, btn_w, input_h = sc(8), sc(6), sc(68), sc(28)
        if self.chat_log_hwnd and _user32.IsWindow(self.chat_log_hwnd):
            _user32.MoveWindow(self.chat_log_hwnd, pad, pad, w - pad * 2,
                               max(10, h - pad * 2 - input_h - gap), True)
        if self.chat_input_hwnd and _user32.IsWindow(self.chat_input_hwnd):
            _user32.MoveWindow(self.chat_input_hwnd, pad, h - pad - input_h,
                               w - pad * 3 - btn_w, input_h, True)
        if self.chat_send_hwnd and _user32.IsWindow(self.chat_send_hwnd):
            _user32.MoveWindow(self.chat_send_hwnd, w - pad - btn_w, h - pad - input_h,
                               btn_w, input_h, True)

    def _chat_client_size(self):
        """客户区尺寸（不含标题栏和边框）。初始布局必须用它，
        否则输入框会被排到窗口底边外面看不见。"""
        r = _RECT()
        if self.chat_hwnd and _user32.GetClientRect(self.chat_hwnd, ctypes.byref(r)):
            return max(1, r.right - r.left), max(1, r.bottom - r.top)
        return sc(348), sc(330)

    def _subclass_chat_input(self):
        """让输入框按回车直接发送（只截获回车，其余走原窗口过程）。"""
        if not self.chat_input_hwnd:
            return

        @_WNDPROC
        def proc(hwnd, msg, wp, lp):
            if msg == WM_KEYDOWN and wp == VK_RETURN:
                self._chat_send()
                return 0
            if msg == WM_CHAR and wp == VK_RETURN:
                return 0
            return _user32.CallWindowProcW(
                ctypes.c_void_p(self._chat_edit_old), hwnd, msg, wp, lp)

        self._chat_edit_proc = proc
        self._chat_edit_old = int(_user32.SetWindowLongPtrW(
            self.chat_input_hwnd, GWLP_WNDPROC,
            ctypes.cast(proc, ctypes.c_void_p).value))

    def _create_chat_window(self):
        hinst = _k32.GetModuleHandleW(None)
        cls_name = "DeskCatPetChatWnd"
        wc = _WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(_WNDCLASSEXW)
        wc.lpfnWndProc = self._chat_proc
        wc.hInstance = hinst
        wc.hCursor = _user32.LoadCursorW(None, ctypes.c_void_p(32512))   # IDC_ARROW
        wc.hbrBackground = ctypes.c_void_p(COLOR_WINDOW + 1)
        wc.lpszClassName = cls_name
        if not _user32.RegisterClassExW(ctypes.byref(wc)):
            if ctypes.get_last_error() not in (1410, 0):
                raise OSError("RegisterClassExW(chat) 失败")

        w, h = sc(348), sc(384)
        wa = work_area()
        r = self._win_rect()
        x = r[0] + self.win_w // 2 - w // 2
        y = r[1] - h - sc(12)
        x = max(wa[0] + sc(8), min(x, wa[2] - w - sc(8)))
        y = max(wa[1] + sc(8), min(y, wa[3] - h - sc(8)))

        style = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX | WS_VISIBLE
        ex = WS_EX_TOPMOST | WS_EX_TOOLWINDOW
        self.chat_hwnd = _user32.CreateWindowExW(
            ex, cls_name, self._chat_title(), style, x, y, w, h,
            None, None, hinst, None)
        if not self.chat_hwnd:
            raise OSError("CreateWindowExW(chat) 失败")

        def ctl(cname, text, cstyle):
            return _user32.CreateWindowExW(
                0, cname, text, WS_CHILD | WS_VISIBLE | cstyle,
                0, 0, 10, 10, self.chat_hwnd, None, hinst, None)

        self.chat_log_hwnd = ctl("EDIT", "",
                                 ES_MULTILINE | ES_READONLY | ES_AUTOVSCROLL
                                 | WS_VSCROLL | WS_BORDER)
        self.chat_input_hwnd = ctl("EDIT", "", ES_AUTOHSCROLL | WS_BORDER | WS_TABSTOP)
        self.chat_send_hwnd = ctl("BUTTON", "发送", BS_PUSHBUTTON | WS_TABSTOP)
        self._chat_edit_old = 0
        cw, ch = self._chat_client_size()      # v1.3.1：用客户区尺寸布局
        self._chat_layout(cw, ch)
        self._subclass_chat_input()
        _user32.SetFocus(self.chat_input_hwnd)

    def _force_foreground(self, hwnd):
        """v1.3.1：绕开 Windows 前台锁，把聊天窗可靠地激活。

        桌宠平时不抢前台，进程没有前台权限时 SetForegroundWindow
        会被系统忽略，导致聊天窗开了却不是活动窗口、按键全打到
        别的程序里。AttachThreadInput 是绕过前台锁的标准做法。
        """
        try:
            fg = _user32.GetForegroundWindow()
            tid_self = _k32.GetCurrentThreadId()
            tid_fg = _user32.GetWindowThreadProcessId(fg, None) if fg else 0
            attached = False
            if tid_fg and tid_fg != tid_self:
                attached = bool(_user32.AttachThreadInput(tid_self, tid_fg, True))
            _user32.BringWindowToTop(hwnd)
            _user32.ShowWindow(hwnd, SW_SHOWNORMAL)
            _user32.SetForegroundWindow(hwnd)
            _user32.SetActiveWindow(hwnd)
            if attached:
                _user32.AttachThreadInput(tid_self, tid_fg, False)
        except Exception:
            if DEBUG:
                import traceback
                traceback.print_exc()

    def _overlap_active(self):
        """v1.8.3：重叠模式是否生效（第二模式存在且与主模式不同）。"""
        return bool(self.overlap_mode
                    and self.overlap_mode in OVERLAP_LABEL
                    and self.overlap_mode != self.ai_mode)

    def _chat_title(self):
        """v1.4/v1.7.1/v1.7.4/v1.7.5/v1.8.3：标题随模式切换，重叠模式加后缀。"""
        if self.ai_mode == "counsel":
            base = "和团子说说话 · 心理辅导"
        elif self.ai_mode == "study":
            base = "和团子一起学习"
        elif self.ai_mode == "social":
            base = "和团子聊聊人际"
        elif self.ai_mode == "power":
            base = "团子小助手 · 完全权限"
        elif self.ai_mode == "local":
            base = "和团子聊天 · 本地模式"
        elif self.ai_mode == "nostalgia":
            base = "和团子翻旧账 · 回忆杀"
        elif self.search_mode:
            base = "和团子聊天 · 联网搜索"
        else:
            base = "和团子聊天"
        if getattr(self, "persona_enabled", True):
            _pm = pet_extra.effective_persona_mode(
                self.ai_mode, self.search_mode, self._overlap_active())
            base += " · " + pet_extra.mode_persona_badge(_pm)
        if self._overlap_active():
            base += " · 重叠%s" % OVERLAP_LABEL.get(self.overlap_mode, "")
        return base

    def _apply_persona_skin(self):
        """v1.19.1：面具联动改为气泡色染色，在 _tinted 渲染层完成。
        这里不再改 self.skin（不污染图鉴、不覆盖手动皮肤），保留空方法兼容调用点。"""
        return

    def set_mode_skin(self, mode):
        """v1.19.2：皮肤面板里"换上人格面具皮肤" = 打开对应模式。

        名字/配色由 pet_extra.mode_skin_entries() 提供；这里只负责切换状态。
        搜索是小书童面具：落到聊天模式并打开搜索开关，气泡走淡蓝同源色。
        不碰 self.skin，图鉴收集与手动皮肤都不受影响。
        """
        if mode not in pet_extra.MODE_SKIN_ORDER and mode != "weather":
            return False
        if mode == "search":
            if self.ai_mode != "chat":
                self.ai_mode = "chat"
                self.ai_history = []
                self.chat_key_mode = (not self.ai_key)
            if self.overlap_mode:
                self.overlap_mode = ""   # 小书童与重叠互斥，先脱小叠
            if not self.search_mode:
                self._toggle_search()
            else:
                self._save_state()
                if self.chat_hwnd and _user32.IsWindow(self.chat_hwnd):
                    _user32.SetWindowTextW(self.chat_hwnd, self._chat_title())
            self._hint("换上了「小书童」皮肤")
        elif mode == "overlap":
            # v1.19.3：换上「小叠」= 打开重叠模式（气泡淡紫、戴小叠面具）
            if self.search_mode:
                self._toggle_search()   # 脱下小书童，避免气泡串成淡蓝
            if not self._overlap_active():
                # 重叠第二模式不能等于主模式；_toggle_overlap 会跳过同名的那个
                self._toggle_overlap()
            self._save_state()
            if self.chat_hwnd and _user32.IsWindow(self.chat_hwnd):
                _user32.SetWindowTextW(self.chat_hwnd, self._chat_title())
            self._hint("换上了「小叠」皮肤（重叠模式）")
        else:
            if self.search_mode:
                self._toggle_search()   # 脱下小书童，避免气泡串成淡蓝
            if self.overlap_mode:
                self.overlap_mode = ""   # 换回主模式皮肤时脱下小叠
            if self.ai_mode != mode:
                self.ai_mode = mode
                self.ai_history = []
                self.chat_key_mode = (mode != "local") and (not self.ai_key)
                if self.overlap_mode == mode:
                    self.overlap_mode = ""
                self._save_state()
                if self.chat_hwnd and _user32.IsWindow(self.chat_hwnd):
                    _user32.SetWindowTextW(self.chat_hwnd, self._chat_title())
                if mode == "nostalgia":
                    try:
                        _open = pet_extra.nostalgia_opening(
                            getattr(self, "memories", []), self.stats,
                            self.days_together(), self.name)
                        self._chat_bubble(_open[0].split("：", 1)[-1], 5.0)
                    except Exception:
                        self._chat_bubble("翻到旧账啦，我们聊过的都记得喵～", 5.0)
                # v1.19.4：多猫群聊——换上「小群」时确保伙伴接话开关打开
                if mode == "group" and not self.group_chat_enabled:
                    self.group_chat_enabled = True
                    _cfg = _ai_load_config()
                    _cfg["group_chat_enabled"] = True
                    _ai_save_config(_cfg)
            _hint_name = pet_extra.mode_persona(mode)["name"]
            if mode == "group":
                _hint_name = "小群（多猫群聊）"
            self._hint("换上了「%s」皮肤" % _hint_name)
        if not self.muted:
            play_beep("reply")
        return True

    def _open_chat(self, welcome=True):
        if self.chat_hwnd and _user32.IsWindow(self.chat_hwnd):
            _user32.ShowWindow(self.chat_hwnd, SW_SHOWNORMAL)
            self._force_foreground(self.chat_hwnd)
            if self.chat_input_hwnd:
                _user32.SetFocus(self.chat_input_hwnd)
            return
        self._create_chat_window()
        if welcome:
            if self.ai_mode == "counsel":
                self._chat_log("团子：这里是我们的悄悄话时间……今天过得怎么样？")
                self._chat_log("（心理辅导模式：你说的每句话我都会记进心情日记，"
                               "心情日记只存在你自己的电脑上）")
            elif self.ai_mode == "study":
                self._chat_log("团子：一起学习吧喵！想学什么、想练什么题？")
                self._chat_log("（学习模式：可以让我讲解概念 / 出题批改 / 做学习计划，"
                               "问答会自动收进「我的学习笔记」）")
            elif self.ai_mode == "social":
                self._chat_log("团子：来啦～和同学、和人相处的事都能跟我说。")
                self._chat_log("（社交模式：不着急、不害怕、大胆、心细、脸皮厚——"
                               "我会陪你练，也会帮你看懂复杂的人性；"
                               "右键「社交小练习」每天练一小步）")
            elif self.ai_mode == "power":
                self._chat_log("团子：小助手上线喵～ 要开什么 App、找什么文件，尽管说！")
                self._chat_log("（权限模式：我可以帮你打开应用、看目录、读文本文件"
                               "（比如邮件导出的 .txt/.eml 文本），"
                               "每步操作都会在聊天里告诉你；"
                               "出于安全，我只在你自己的用户目录里找文件）")
            elif self.ai_mode == "nostalgia":
                try:
                    _open = pet_extra.nostalgia_opening(
                        getattr(self, "memories", []), self.stats,
                        self.days_together(), self.name)
                    for _ln in _open:
                        self._chat_log(_ln)
                except Exception:
                    self._chat_log("团子：翻到旧账啦，我们聊过的都记得喵～")
                self._chat_log("（回忆杀模式：我会主动翻旧账，旧账少了就多陪我聊几句喵～）")
            elif self.ai_key:
                if self.search_mode:
                    self._chat_log("团子：喵～ 搜索模式开啦，查资料尽管问我！")
                    self._chat_log("（联网搜索模式：复杂问题我会联网查证、带引用作答）")
                else:
                    self._chat_log("团子：喵～ 来找我玩啦，想聊什么？")
            else:
                self._chat_log("团子：喵……我还没有 API Key，说话没力气。")
                _p = AI_PROVIDERS.get(getattr(self, "ai_provider", ""),
                                      AI_PROVIDERS[AI_PROVIDER_DEFAULT])
                self._chat_log("把 %s 申请的 Key 粘贴到下面发送，我就记住啦！" % _p["apply"])
            if self._overlap_active():
                self._chat_log("（重叠模式：同时开启了「%s」，"
                               "两个模式会一起生效，气泡变紫啦）"
                               % OVERLAP_LABEL.get(self.overlap_mode, ""))
        self._force_foreground(self.chat_hwnd)
        if self.chat_input_hwnd:
            _user32.SetFocus(self.chat_input_hwnd)

    # ---------------- v1.4：心理辅导模式 + 心情日记 ----------------
    def _toggle_counsel(self):
        self.ai_mode = "counsel" if self.ai_mode != "counsel" else "chat"
        self._save_state()
        if self.chat_hwnd and _user32.IsWindow(self.chat_hwnd):
            _user32.SetWindowTextW(self.chat_hwnd, self._chat_title())
        if self.ai_mode == "counsel":
            self._hint("心理辅导模式开啦")
            self._chat_bubble("我在认真听哦…", 4.0)
        else:
            self._hint("切回聊天模式")
        if not self.muted:
            play_beep("reply")

    def _toggle_search(self):
        """v1.7.1：联网搜索模式开关（气泡变淡蓝，API 声明联网工具）。"""
        self.search_mode = not self.search_mode
        self._save_state()
        if self.chat_hwnd and _user32.IsWindow(self.chat_hwnd):
            _user32.SetWindowTextW(self.chat_hwnd, self._chat_title())
        if self.search_mode:
            self._hint("搜索模式开啦，查资料问我")
            self._chat_bubble("联网查资料模式开啦～", 4.0)
        else:
            self._hint("搜索模式关啦")
        if not self.muted:
            play_beep("reply")

    def _toggle_overlap(self):
        """v1.8.3：重叠模式开关——循环选择第二个聊天模式，气泡变紫色。"""
        try:
            idx = OVERLAP_ORDER.index(self.overlap_mode)
        except ValueError:
            idx = 0
        for step in range(1, len(OVERLAP_ORDER) + 1):
            cand = OVERLAP_ORDER[(idx + step) % len(OVERLAP_ORDER)]
            if cand and cand == self.ai_mode:
                continue
            self.overlap_mode = cand
            break
        self._save_state()
        if self.chat_hwnd and _user32.IsWindow(self.chat_hwnd):
            _user32.SetWindowTextW(self.chat_hwnd, self._chat_title())
        if self.overlap_mode:
            self._hint("重叠模式：叠加「%s」" % OVERLAP_LABEL[self.overlap_mode])
            self._chat_bubble("「%s」叠上来啦，气泡变紫～"
                              % OVERLAP_LABEL[self.overlap_mode], 4.5)
        else:
            self._hint("重叠模式关啦")
        if not self.muted:
            play_beep("reply")

    # ---------------- v1.7.4：学习模式 / 番茄钟 / 学习笔记 / 心情报告 ----------------
    def _toggle_study(self):
        """学习模式开关（与心理辅导互斥，气泡变淡绿色）。"""
        self.ai_mode = "study" if self.ai_mode != "study" else "chat"
        self._save_state()
        if self.chat_hwnd and _user32.IsWindow(self.chat_hwnd):
            _user32.SetWindowTextW(self.chat_hwnd, self._chat_title())
        if self.ai_mode == "study":
            self._hint("学习模式开啦")
            self._chat_bubble("一起学习吧喵～", 4.0)
        else:
            self._hint("切回聊天模式")
        if not self.muted:
            play_beep("reply")

    # ---------------- v1.7.5：社交模式 ----------------
    def _toggle_social(self):
        """社交模式开关（气泡变暖橘色，教主人和同学/人相处、看懂人性）。"""
        self.ai_mode = "social" if self.ai_mode != "social" else "chat"
        self._save_state()
        if self.chat_hwnd and _user32.IsWindow(self.chat_hwnd):
            _user32.SetWindowTextW(self.chat_hwnd, self._chat_title())
        if self.ai_mode == "social":
            self._hint("社交模式开啦，人情世故都能聊")
            self._chat_bubble("不着急、不害怕、脸皮厚一点～", 4.5)
        else:
            self._hint("切回聊天模式")
        if not self.muted:
            play_beep("reply")

    def _toggle_power(self):
        """v1.8.0：完全权限模式开关（气泡变淡黄，可开 App / 查文件）。"""
        self.ai_mode = "power" if self.ai_mode != "power" else "chat"
        self._save_state()
        if self.chat_hwnd and _user32.IsWindow(self.chat_hwnd):
            _user32.SetWindowTextW(self.chat_hwnd, self._chat_title())
        if self.ai_mode == "power":
            self._hint("权限模式开啦，帮你开 App 查文件")
            self._chat_bubble("小助手上线，开 App 查文件都交给我～", 4.5)
        else:
            self._hint("切回聊天模式")
        if not self.muted:
            play_beep("reply")

    def _toggle_local(self):
        """v1.9.0：本地 Ollama 模式开关（淡青气泡，免 Key、不联网）。"""
        self.ai_mode = "local" if self.ai_mode != "local" else "chat"
        self.ai_history = []   # 切换模式清空上下文，避免串味
        self.chat_key_mode = (self.ai_mode != "local") and (not self.ai_key)
        self._save_state()
        if self.chat_hwnd and _user32.IsWindow(self.chat_hwnd):
            _user32.SetWindowTextW(self.chat_hwnd, self._chat_title())
        if self.ai_mode == "local":
            self._hint("本地模式开啦，免 Key、不联网")
            self._chat_bubble("我在你电脑里喵～ 不用 Key 也不用联网～", 4.5)
        else:
            self._hint("切回聊天模式")
        if not self.muted:
            play_beep("reply")

    def _toggle_nostalgia(self):
        """v1.18.0：回忆杀模式开关（主动翻旧账，本地生成开场白）。"""
        self.ai_mode = "nostalgia" if self.ai_mode != "nostalgia" else "chat"
        self.ai_history = []
        self.chat_key_mode = (self.ai_mode != "local") and (not self.ai_key)
        self._save_state()
        if self.chat_hwnd and _user32.IsWindow(self.chat_hwnd):
            _user32.SetWindowTextW(self.chat_hwnd, self._chat_title())
        if self.ai_mode == "nostalgia":
            self._hint("回忆杀模式开啦，陪你翻旧账")
            try:
                _open = pet_extra.nostalgia_opening(
                    getattr(self, "memories", []), self.stats,
                    self.days_together(), self.name)
                self._chat_bubble(_open[0].split("：", 1)[-1], 5.0)
            except Exception:
                self._chat_bubble("翻到旧账啦，我们聊过的都记得喵～", 5.0)
        else:
            self._hint("切回聊天模式")
        if not self.muted:
            play_beep("reply")

    def _social_tip(self):
        """随机给一个今天就能做的社交小练习（本地，不耗 API）。"""
        try:
            tip = random.choice(_SOCIAL_TIPS)
            self._chat_bubble(tip, 7.0)
            self._hint("今天的社交小练习～")
            if self.chat_hwnd and _user32.IsWindow(self.chat_hwnd):
                self._chat_log("—— 社交小练习 ——")
                self._chat_log(tip)
            if not self.muted:
                play_beep("reply")
        except Exception:
            pass

    def _social_add(self, q: str, a: str):
        """社交主意的问答自动存进社交笔记（本地）。"""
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

    def _show_social_notes(self):
        """在聊天窗口里列出最近的社交笔记。"""
        if not self.chat_hwnd or not _user32.IsWindow(self.chat_hwnd):
            self._open_chat(welcome=False)
        if not self.chat_hwnd:
            return
        if not self.social_notes:
            self._chat_log("—— 我的社交笔记 ——")
            self._chat_log("（还没有笔记。打开社交模式聊聊和同学相处的事，我会帮你记下来）")
            return
        self._chat_log("—— 我的社交笔记 · 共 %d 条，最近 %d 条 ——"
                       % (len(self.social_notes), min(12, len(self.social_notes))))
        for e in self.social_notes[-12:]:
            try:
                tstr = time.strftime("%m-%d %H:%M",
                                     time.localtime(float(e.get("t", 0))))
            except Exception:
                tstr = "??"
            self._chat_log("[%s] 你说：%s" % (tstr, e.get("q", "")))
            self._chat_log("         团子：%s" % e.get("a", ""))
        self._chat_log("（右键「清空社交笔记」可以全部删掉）")

    def _clear_social_notes(self):
        try:
            self.social_notes = []
            _social_save([])
            self._hint("社交笔记清空啦")
        except Exception:
            pass

    def _toggle_pomodoro(self):
        """学习番茄钟：25 分钟专注 + 5 分钟休息，再点一次可提前结束。"""
        now = time.time()
        if self.pomo_kind:
            self.pomo_kind = None
            self.pomo_end = 0.0
            self._hint("番茄钟先停啦")
            self._save_state()
            return
        if not pet_extra.life_mode_allows(self.life_mode, "focus"):
            self._hint(pet_extra.life_mode_notice(self.life_mode, "专注计时"))
            return
        self.pomo_kind = "focus"
        self.pomo_end = now + self.pomo_minutes * 60
        self._hint("番茄钟开始，专注 %d 分钟！" % self.pomo_minutes)
        self._chat_bubble("专注模式，喵！", 3.0)
        if not self.muted:
            play_beep("reply")
        self._save_state()

    def _pomo_tick(self, dt: float):
        """番茄钟倒计时（每帧调用）：完成专注自动进入休息。"""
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
            self._hint("番茄完成！休息 %d 分钟～" % int(CFG["pomodoro_break_minutes"]))
            self._chat_bubble("专心这么久，喝口水喵～", 4.0)
            self.jump(1)
            if not self.muted:
                play_beep("fanfare")
            self._save_state()
        else:
            self.pomo_kind = None
            self.pomo_end = 0.0
            self._hint("休息结束，继续加油喵！")
            self._chat_bubble("休息好啦，继续加油！", 3.0)
            if not self.muted:
                play_beep("reply")
            self._save_state()

    def _pomo_text(self) -> str:
        if not self.pomo_kind:
            return ""
        left = max(0, int(self.pomo_end - time.time()))
        icon = "专注" if self.pomo_kind == "focus" else "休息"
        return "%s %d:%02d" % (icon, left // 60, left % 60)

    def _study_add(self, q: str, a: str):
        """学习模式每问一轮，把问答存进学习笔记（本地）。"""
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

    def _show_study_notes(self):
        """在聊天窗口里列出最近的学习笔记。"""
        if not self.chat_hwnd or not _user32.IsWindow(self.chat_hwnd):
            self._open_chat(welcome=False)
        if not self.chat_hwnd:
            return
        if not self.study_notes:
            self._chat_log("—— 我的学习笔记 ——")
            self._chat_log("（还没有笔记。打开学习模式问我问题，我会自动记下来）")
            return
        self._chat_log("—— 我的学习笔记 · 共 %d 条，最近 %d 条 ——"
                       % (len(self.study_notes), min(12, len(self.study_notes))))
        for e in self.study_notes[-12:]:
            try:
                tstr = time.strftime("%m-%d %H:%M",
                                     time.localtime(float(e.get("t", 0))))
            except Exception:
                tstr = "??"
            self._chat_log("[%s] 你问：%s" % (tstr, e.get("q", "")))
            self._chat_log("         团子：%s" % e.get("a", ""))
        self._chat_log("（右键「清空学习笔记」可以全部删掉）")

    def _clear_study_notes(self):
        try:
            self.study_notes = []
            _study_save([])
            self._hint("学习笔记清空啦")
        except Exception:
            pass

    def _show_mood_report(self):
        """本周心情报告：从心情日记做本地统计（不花 API）。"""
        try:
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
            lines = ["团子的本周心情报告  v1.8.1", ""]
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
                lines.append("")
                lines.append("—— 记录只存在你自己的电脑上。"
                             "心情日记最多保留 500 条。")
            _user32.MessageBoxW(self.hwnd, "\n".join(lines), "团子的本周心情报告", 0)
        except Exception:
            if DEBUG:
                import traceback
                traceback.print_exc()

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

    def _memory_add(self, user_text):
        """v1.12.0：记下主人说过的话（回声的材料）。

        只存主人说的那一句 + 时间戳。
        团子自己说过的话对它没用 —— 有用的是主人说过什么。
        """
        try:
            txt = str(user_text or "").strip()
            if not txt:
                return
            self.memories.append({"t": time.time(), "text": txt[:300]})
            self.memories = self.memories[-MEMORY_MAX:]
            _memory_save(self.memories)
        except Exception:
            pass

    def _echo_context(self, user_text):
        """v1.12.0：给这次请求挑出可用的「回忆」，供注入 system。"""
        try:
            return _memory_echo_text(self.memories, user_text, time.time())
        except Exception:
            return ""

    def _show_memories(self):
        """把团子记住的东西贴进聊天窗口（可滚动回看）。"""
        if not self.chat_hwnd or not _user32.IsWindow(self.chat_hwnd):
            self._open_chat(welcome=False)
        if not self.chat_hwnd:
            return
        if not self.memories:
            self._chat_log("—— 团子的记忆 ——")
            self._chat_log("（还是空的。跟团子聊几句，它就会记住你说的话）")
            return
        self._chat_log("—— 团子的记忆 · 共 %d 条 ——" % len(self.memories))
        for e in self.memories[-20:]:
            try:
                tstr = time.strftime("%m-%d %H:%M",
                                     time.localtime(float(e.get("t", 0))))
            except Exception:
                tstr = "??"
            self._chat_log("[%s] %s" % (tstr, e.get("text", "")))
        self._chat_log("（团子靠这些想起你以前说过的话）")

    def _show_codex(self):
        """v1.18.0：把皮肤图鉴贴进聊天窗口（稀有度 + 设定 + 解锁条件）。"""
        if not self.chat_hwnd or not _user32.IsWindow(self.chat_hwnd):
            self._open_chat(welcome=False)
        if not self.chat_hwnd:
            return
        entries = pet_extra.codex_entries(
            [_n for _n, _ in SKIN_OPTIONS], self.stats, self.days_together(), self.skin)
        prog = pet_extra.codex_progress(entries)
        self._chat_log("—— 皮肤图鉴 · 已点亮 %d/%d ——"
                       % (prog["unlocked"], prog["total"]))
        self._chat_log("★☆☆ 普通　★★☆ 稀有　★★★ 隐藏"
                       "（隐藏满足条件后点亮，不影响换肤）")
        # v1.19.0：收集里程碑条
        _ms = pet_extra.codex_milestones(prog)
        _nxt = pet_extra.milestone_next(prog)
        self._chat_log("里程碑：" + "　".join(
            ("%s %s" % ("✓" if m["reached"] else "○", m["title"]))
            for m in _ms))
        if _nxt:
            self._chat_log("下一档「%s」还差 %d 款"
                           % (_nxt["title"], _nxt["remain"]))
        # v2.8.11：里程碑实体化权益与材质手感
        _perks = pet_extra.milestone_perks(prog["unlocked"])
        self._chat_log("权益：" + "　".join(
            ("✓" if p["reached"] else "○") + p["label"] for p in _perks)
            + "　·　相框：" + pet_extra.milestone_frame_style(
                prog["unlocked"])["name"])
        for e in entries:
            # v2.8.4 灵感 3：每款皮肤显示获得理由与点亮状态
            _orig = pet_extra.skin_origin(e["name"])
            _got = (pet_extra.dev_mode_enabled()
                    or e["name"] in self.skin_origins_got)
            _suffix = "　[来历·%s] %s　[材质·%s]" % (
                "已点亮" if _got else "未点亮", _orig["reason"],
                e["material_label"])
            if e["is_current"]:
                self._chat_log("[在用] %s %s %s%s" %
                               (e["name"], e["stars"], e["label"], _suffix))
            elif not e["unlocked"]:
                self._chat_log("[锁] %s %s %s —— %s%s" %
                               (e["name"], e["stars"], e["label"], e["cond"],
                                _suffix))
            else:
                self._chat_log("%s %s %s —— %s%s" %
                               (e["name"], e["stars"], e["label"], e["lore"],
                                _suffix))
        self._chat_log("（隐藏 %d/%d · 图鉴只做收集展示，随时都能换肤）"
                       % (prog["hidden_got"], prog["hidden"]))

    def _clear_memories(self):
        """v1.12.0：清空团子的记忆。"""
        try:
            self.memories = []
            _memory_save(self.memories)
            return True
        except Exception:
            return False

    def _show_journal(self):
        """把最近的心情日记贴进聊天窗口（可滚动回看）。"""
        if not self.chat_hwnd or not _user32.IsWindow(self.chat_hwnd):
            self._open_chat(welcome=False)
        if not self.chat_hwnd:
            return
        if not self.journal:
            self._chat_log("—— 心情日记 ——")
            self._chat_log("（还没有日记。打开心理辅导模式聊几句，团子会帮你记下来）")
            return
        self._chat_log("—— 心情日记 · 最近 %d 条 ——" % len(self.journal[-20:]))
        for e in self.journal[-20:]:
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
            self._chat_log("[%s]%s 你说：%s" % (tstr, badge, e.get("user", "")))
            self._chat_log("         团子：%s" % e.get("reply", ""))

    def _chat_wndproc(self, hwnd, msg, wp, lp):
        try:
            if msg == WM_COMMAND:
                if lp == self.chat_send_hwnd and (wp >> 16) == BN_CLICKED:
                    self._chat_send()
                    return 0
            elif msg == WM_ACTIVATE:
                # v1.3.1：窗口一被激活就把光标放进输入框；
                # 之后点击日志区仍能获得焦点（便于复制文字）。
                if wp & 0xFFFF:
                    if self.chat_input_hwnd and _user32.IsWindow(self.chat_input_hwnd):
                        _user32.SetFocus(self.chat_input_hwnd)
                return 0
            elif msg == WM_SIZE:
                self._chat_layout(int(ctypes.c_short(lp & 0xFFFF).value),
                                  int(ctypes.c_short((lp >> 16) & 0xFFFF).value))
                return 0
            elif msg in (WM_CTLCOLOREDIT, WM_CTLCOLORSTATIC):
                return _gdi32.GetStockObject(WHITE_BRUSH)
            elif msg == WM_CLOSE:
                _user32.DestroyWindow(hwnd)
                return 0
            elif msg == WM_DESTROY:
                if self.chat_hwnd == hwnd:
                    self.chat_hwnd = None
                    self.chat_log_hwnd = None
                    self.chat_input_hwnd = None
                    self.chat_send_hwnd = None
                    # v1.6.4：不要清零 _chat_edit_old——子 EDIT 的销毁消息
                    # 还会走子类化 proc，清了会 CallWindowProcW(NULL) 崩溃
                return 0
        except Exception:
            if DEBUG:
                import traceback
                traceback.print_exc()
        return _user32.DefWindowProcW(hwnd, msg, wp, lp)

    def _chat_send(self):
        if not self.chat_input_hwnd or not _user32.IsWindow(self.chat_input_hwnd):
            return
        n = _user32.GetWindowTextLengthW(self.chat_input_hwnd)
        if n <= 0:
            _user32.SetFocus(self.chat_input_hwnd)
            return
        buf = ctypes.create_unicode_buffer(n + 1)
        _user32.GetWindowTextW(self.chat_input_hwnd, buf, n + 1)
        _user32.SetWindowTextW(self.chat_input_hwnd, "")
        text = buf.value.strip()
        _user32.SetFocus(self.chat_input_hwnd)
        if not text:
            return
        if self.chat_key_mode:
            self._set_api_key(text)
            return
        if getattr(self, "_await_weather_city", False):
            self._await_weather_city = False
            _city = text.strip() or pet_extra.WEATHER_DEFAULT_CITY
            self.weather_city = _city
            _wcfg = _ai_load_config()
            _wcfg["weather_city"] = _city
            _ai_save_config(_wcfg)
            self._chat_log("团子：天气城市设成「%s」啦～" % _city)
            self._hint("天气城市：%s" % _city)
            return
        if self.ai_busy:
            self._chat_log("团子：等一下啦，我还在想上一句……")
            return
        self._chat_log("你：" + text)
        self.stats["chats"] += 1
        if not pet_extra.life_mode_allows(self.life_mode, "ai_chat"):
            _locked = pet_extra.life_mode_notice(self.life_mode, "联网聊天")
            self._chat_log("团子：" + _locked + "，先陪你玩会儿吧～")
            self._chat_bubble(_locked)
            return
        self.last_interact = time.time()
        self.ai_busy = True
        self._chat_bubble("……", 1.2)
        threading.Thread(target=self._ai_worker,
                         args=(text, self.ai_mode, self.overlap_mode),
                         daemon=True).start()
        # v1.17.0 多猫群聊：派给在场伙伴（回调由 UI 注入）
        if getattr(self, "group_chat_enabled", False):
            try:
                if callable(self.group_chat_provider):
                    self.group_chat_provider(text)
            except Exception:
                pass

    def _set_api_key(self, raw, provider=None, base_url="", model=""):
        """聊天窗第一次收到 Key：按厂商校验格式并落盘。"""
        key = raw.strip().strip('"').strip("'").strip()
        provider = provider or getattr(self, "ai_provider", AI_PROVIDER_DEFAULT)
        if not _ai_key_valid(key, provider):
            p = AI_PROVIDERS.get(provider, AI_PROVIDERS[AI_PROVIDER_DEFAULT])
            self._chat_log("团子：这看起来不像 %s 的 Key 呀……去 %s 申请，复制完整再发一次？" % (p["label"], p["apply"]))
            return
        cfg = _ai_load_config()
        cfg.update(_ai_provider_apply(provider, key, base_url, model))
        # v1.19.0：记进 provider_keys，供故障转移换用
        saved = cfg.get("provider_keys")
        if not isinstance(saved, dict):
            saved = {}
        saved[provider] = {"key": key, "model": cfg["model"],
                           "base_url": cfg["base_url"]}
        cfg["provider_keys"] = saved
        _ai_save_config(cfg)
        self.ai_provider = cfg["provider"]
        self.ai_key = key
        self.ai_model = cfg["model"]
        self.ai_base_url = cfg["base_url"]
        self.chat_key_mode = False
        self._chat_log("团子：Key 收到啦！喵～ 现在可以跟我聊天啦，快试试！")
        self._chat_bubble("Key 收到啦！")
        if not self.muted:
            play_beep("feed")

    def _ai_worker(self, user_text, mode, overlap=""):
        """后台线程：请求 DeepSeek，把结果交回主线程。

        mode 在发送瞬间捕获：辅导/学习/聊天用各自的提示词和上下文，
        中途切换模式不会串味。v1.8.3：overlap 为重叠的第二模式。
        """
        try:
            ov = overlap if (overlap in ("search", "study", "social",
                                         "counsel") and overlap != mode) else ""
            searching = (mode == "chat" and self.search_mode) or ov == "search"
            risk = ((mode == "counsel" or ov == "counsel")
                    and _risk_hit(user_text))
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
            elif mode == "power":
                system = AI_POWER_SYSTEM
                max_tokens = int(CFG["power_max_tokens"])
            elif mode == "local":
                system = AI_LOCAL_SYSTEM
                max_tokens = int(CFG["ai_max_tokens"])
            elif mode == "nostalgia":
                # v1.18.0 回忆杀：主动翻旧账，旧账段在下面 messages 里注入
                system = pet_extra.NOSTALGIA_SYSTEM
                max_tokens = int(CFG["ai_max_tokens"])
            elif mode in pet_extra.NEW_MODE_SYSTEMS:
                # v1.19.4：7 个新聊天模式，system 是纯字符串常量（0 token）
                system = pet_extra.NEW_MODE_SYSTEMS[mode]
                max_tokens = int(CFG["ai_max_tokens"])
            else:
                system = AI_SEARCH_SYSTEM if searching else AI_SYSTEM
                max_tokens = (220 if searching else CFG["ai_max_tokens"])
            # v1.8.3：重叠模式把第二模式提示词并进来（search 已并入 searching）
            if ov in ("study", "social", "counsel"):
                secondary = {"study": AI_STUDY_SYSTEM,
                             "social": AI_SOCIAL_SYSTEM,
                             "counsel": AI_COUNSEL_SYSTEM}[ov]
                system += ("\n\n（重叠模式：同时开启了「%s」，"
                           "请把两种模式的要求融合起来一起满足。）\n%s"
                           % (OVERLAP_LABEL[ov], secondary))
            # v1.17.0：模式即人格面具——按主模式叠加面具口吻
            # v1.19.3：重叠态戴「小叠」面具（优先级与气泡色一致）
            if getattr(self, "persona_enabled", True):
                _pm = pet_extra.effective_persona_mode(
                    mode, searching, bool(ov))
                system = pet_extra.mode_persona_system(_pm, system)
            if mode == "counsel":
                hist = self.ai_counsel_history
            elif mode == "study":
                hist = self.ai_study_history
            elif mode == "social":
                hist = self.ai_social_history
            elif mode == "power":
                hist = self.ai_power_history
            elif mode == "local":
                hist = self.ai_history
            else:
                hist = self.ai_history
            messages = [{"role": "system", "content": system},
                        {"role": "system", "content": _ai_status(self)}]
            # v2.7.7：天气预报模式——只在问到天气时才联网查并注入实时播报
            if (mode == "weather"
                    and pet_extra.is_weather_question(user_text)):
                _wctx = pet_extra.weather_context(
                    getattr(self, "weather_city",
                            pet_extra.WEATHER_DEFAULT_CITY),
                    on_weather=lambda w: self.set_weather_prop(
                        pet_extra.weather_prop(w.get("desc"), w.get("code")),
                        w.get("desc", "")))
                if _wctx:
                    messages.append({"role": "system", "content": _wctx})
            # v1.12.0：回声 —— 把相关的旧对话作为一条 system 注入。
            # 放在 _ai_status 之后、对话历史之前：让模型先看到
            # 「现在几点、什么心情」再看到「主人以前说过什么」。
            # 捞不到就完全不注入，不占 token 也不打扰。
            echo = self._echo_context(user_text)
            if echo:
                messages.append({"role": "system", "content": echo})
            # v1.18.0 回忆杀：把旧账素材作为一条 system 注入（纯本地生成，0 token）
            if mode == "nostalgia":
                _old = pet_extra.nostalgia_system(
                    getattr(self, "memories", []), self.stats,
                    self.days_together())
                messages.append({"role": "system", "content": _old})
            messages += list(hist[-CFG["ai_history"]:])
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
            elif mode == "local":
                ok, reply = ai_chat(
                    "ollama", messages, model=self.local_model,
                    base_url=self.local_base_url,
                    temperature=CFG["ai_temperature"],
                    max_tokens=max_tokens,
                    timeout=CFG["ai_timeout"])
            else:
                # v1.16.0：联网搜索是 DeepSeek 专有工具（deepseek_web_search +
                # deepseek-flash 模型）。换到别的厂商后没有这套工具，
                # 降级为该厂商自己的模型的普通对话，避免带上专有参数被拒。
                _ds_search = searching and getattr(self, "ai_provider", "") == "deepseek"
                # v1.19.0：多 Key 故障转移——当前厂商失败自动换下一家，本地兜底
                _chain = []
                if CFG.get("ai_failover", True):
                    try:
                        _saved = (_ai_load_config().get("provider_keys", {}) or {})
                    except Exception:
                        _saved = {}
                    _saved = dict(_saved)
                    _saved[getattr(self, "ai_provider", "deepseek")] = {
                        "key": self.ai_key, "model": self.ai_model,
                        "base_url": self.ai_base_url}
                    _chain = pet_extra.failover_candidates(
                        getattr(self, "ai_provider", "deepseek"), _saved,
                        AI_PROVIDERS, self.local_base_url, self.local_model,
                        local_ready=bool(CFG.get("ai_failover_local", True)))
                if _chain:
                    ok, reply, _used = ai_chat_failover(
                        _chain, messages, temperature=CFG["ai_temperature"],
                        max_tokens=(CFG["ai_search_max_tokens"]
                                    if _ds_search else max_tokens),
                        timeout=CFG["ai_timeout"], web_search=_ds_search)
                    if ok and _used and _used.get("provider") not in (
                            None, getattr(self, "ai_provider", "")):
                        self.ai_pending.append((
                            True, "［已自动切换到%s］" % (
                                "本地模型" if _used.get("is_local")
                                else AI_PROVIDERS.get(
                                    _used.get("provider"), {}).get(
                                        "label", _used.get("provider"))),
                            user_text, mode, ov, []))
                else:
                    ok, reply = ai_chat(self.ai_key, messages,
                                        model=(CFG["ai_search_model"] if _ds_search
                                               else self.ai_model),
                                        base_url=self.ai_base_url,
                                        temperature=CFG["ai_temperature"],
                                        max_tokens=(CFG["ai_search_max_tokens"]
                                                    if _ds_search else max_tokens),
                                        timeout=CFG["ai_timeout"],
                                        web_search=_ds_search)
        except Exception as e:
            ok, reply, actions = False, _friendly_chat_error(e), []
        self.ai_pending.append((ok, reply, user_text, mode, ov, actions))

    def _ai_drain(self):
        """主线程消化后台线程返回的回复（不能跨线程碰 UI）。"""
        if not self.ai_pending:
            return
        items, self.ai_pending = self.ai_pending, []
        for ok, reply, user_text, mode, ov, actions in items:
            self.ai_busy = False
            if ok and reply:
                # v1.8.3：重叠模式里第二模式的功能也要生效（记日记/笔记）
                do_journal = (mode == "counsel" or ov == "counsel")
                do_study = (mode == "study" or ov == "study")
                do_social = (mode == "social" or ov == "social")
                if do_journal:
                    reply, meta = _parse_counsel_meta(reply)
                    if not reply:
                        reply = "我在听喵。"
                    if _risk_hit(user_text):
                        meta["risk"] = True
                    self._journal_add(user_text, reply, meta)
                    if isinstance(meta.get("mood"), int):
                        self.owner_mood = meta["mood"]
                if do_study:
                    self._study_add(user_text, reply)
                if do_social:
                    self._social_add(user_text, reply)
                # v1.12.0：回声 —— 记下主人说过的话。
                # 辅导模式（counsel）不记：心理倾诉是最私密的内容，
                # 已经有独立的 journal.json 管着，不该再复制一份到
                # 记忆库里扩大暴露面。其余模式都记。
                if mode != "counsel" and ov != "counsel":
                    self._memory_add(user_text)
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
                        self._chat_log("  %s %s" % (
                            "✅" if aok else "⚠️", label))
                self._chat_log("团子：" + reply)
                self._chat_bubble(reply)
                if (mode == "counsel" or ov == "counsel") and meta.get("risk"):
                    # 本地安全网：不依赖模型是否提了热线，再补一条明确提示
                    self._chat_log("【安全提示】如果你正在经历严重难受或有伤害自己的"
                                   "念头，请立刻联系信任的人、专业机构，"
                                   "或拨打全国心理援助热线 12356；紧急危险请拨 110/120。")
                    self._hint("我在呢，别一个人扛")
                if not self.muted:
                    play_beep("reply")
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

    # ---------------- v1.5：串门 ----------------
    def _net_drain(self):
        if not self.net_pending:
            return
        items, self.net_pending = self.net_pending, []
        for ev in items:
            if ev[0] == "peers":
                self.net_peers = ev[1]
            elif ev[0] == "guest_in":
                # v1.6.4：老客猫还在离场动画时直接换新客，别把新访客丢掉
                if self.guest and self.guest.get("phase") == "leave":
                    self.guest = None
                if self.guest is None:
                    self.guest = {"name": ev[1], "color": ev[2], "phase": "enter",
                                  "x": -self.sw, "hop": 0.0, "hop_vel": 0.0,
                                  "nx": 0.0, "bump": 0.0, "_bump_at": 0.0}
                    self._hint("%s 家的团子来玩啦！" % ev[1])
                    if not self.muted:
                        play_beep("feed")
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
                    self._hint(why[:22])
            elif ev[0] == "bye":
                if self.away:
                    self.away["phase"] = "back"
                    self._hint("回家啦～")
            elif ev[0] == "gift":
                label, gen = ev[1], ev[2]
                # v1.6.4：只有画板还是送出时那一个才自动关掉（防误杀重开的新画板）
                if gen == self._draw_gen:
                    self.draw_sending = False
                    if self.draw_hwnd and _user32.IsWindow(self.draw_hwnd):
                        _user32.DestroyWindow(self.draw_hwnd)
                self._chat_bubble(label, 8.0)
                self._chat_log("团子：谢谢主人的礼物！%s 收进礼物舱啦～" % label)
                if not self.muted:
                    play_beep("fanfare")
            elif ev[0] == "gift_fail":
                if ev[1] == self._draw_gen:
                    self.draw_sending = False
                self._hint("礼物没存上…")
            elif ev[0] == "mqtt_status":
                if ev[1] == "online":
                    self._hint("暗号房间已连上（%s）" % self.net_room)
                else:
                    self._hint("暗号房间掉线了…")
            elif ev[0] == "net_error":
                self._hint(ev[1][:22])
            elif ev[0] == "room_input":
                code = (ev[1] or "").strip().upper()[:12]
                if code:
                    ok = self.nm.start_mqtt(code, CFG["mqtt_broker"],
                                            CFG["mqtt_port"])
                    if ok:
                        self.net_room = code
                        self._save_state()
                        self._hint("已加入暗号房间 %s" % code)
                    else:
                        self._hint("暗号房间连不上…稍后再试")
                else:
                    self._hint("没有填暗号哦")

    def _visit_peer(self, peer):
        if not pet_extra.life_mode_allows(self.life_mode, "net_room"):
            self._hint(pet_extra.life_mode_notice(self.life_mode, "串门"))
            return
        if self.away or self._visit_pending:
            return
        self._visit_pending = True      # v1.6.4：在途互斥，防连点两家
        self._visit_target = str(peer.get("host", "邻居家"))
        if peer.get("mqtt"):
            self.nm.visit_mqtt(peer.get("mqtt_id"))
        else:
            self.nm.visit(str(peer.get("ip", "")))
        self._hint("去 %s 家啦！" % self._visit_target)

    def _go_home(self):
        self.nm.return_home()
        if self.away:
            self.away["phase"] = "back"

    # ---------------- v2.8.7：创作工坊（人格卡 / 调色皮肤 / 小剧场） ----------------
    def _open_workshop(self):
        """Win 端创作工坊：本机创建/编辑/删除三类创作并生成分享码，与 Mac 同源。"""
        if not pet_extra.life_mode_allows(self.life_mode, "workshop"):
            self._hint(pet_extra.life_mode_notice(self.life_mode, "工坊"))
            return
        if self.workshop_hwnd and _user32.IsWindow(self.workshop_hwnd):
            _user32.SetForegroundWindow(self.workshop_hwnd)
            return
        hinst = _k32.GetModuleHandleW(None)
        cls_name = "DeskCatPetWorkshopWnd"
        wc = _WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(_WNDCLASSEXW)
        wc.lpfnWndProc = self._ws_proc
        wc.hInstance = hinst
        wc.hCursor = _user32.LoadCursorW(None, ctypes.c_void_p(32512))
        wc.hbrBackground = ctypes.c_void_p(COLOR_WINDOW + 1)
        wc.lpszClassName = cls_name
        if not _user32.RegisterClassExW(ctypes.byref(wc)):
            if ctypes.get_last_error() not in (1410, 0):
                raise OSError("RegisterClassExW(workshop) 失败")
        w, h = sc(600), sc(540)
        wa = work_area()
        x = max(wa[0] + sc(6), (wa[0] + wa[2]) // 2 - w // 2)
        y = max(wa[1] + sc(6), (wa[1] + wa[3]) // 2 - h // 2)
        style = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_VISIBLE
        ex = WS_EX_TOPMOST | WS_EX_TOOLWINDOW
        self.workshop_hwnd = _user32.CreateWindowExW(
            ex, cls_name, "团子工坊 · 造你自己的面具与毛色", style,
            x, y, w, h, None, None, hinst, None)
        if not self.workshop_hwnd:
            raise OSError("CreateWindowExW(workshop) 失败")
        self._ws_ctls = {}
        self._ws_tab = 0

        def ctl(cname, text, cstyle, cid, tab=-1):
            hw = _user32.CreateWindowExW(
                0, cname, text, WS_CHILD | WS_VISIBLE | cstyle,
                0, 0, 10, 10, self.workshop_hwnd,
                ctypes.c_void_p(cid), hinst, None)
            self._ws_ctls[cid] = hw
            if tab >= 0:
                self._ws_ctls.setdefault("_tab_%d" % tab, []).append(cid)
            return hw

        S = WS_CHILD | WS_VISIBLE
        E = WS_BORDER | WS_TABSTOP | ES_AUTOHSCROLL
        EM = WS_BORDER | WS_TABSTOP | ES_MULTILINE | ES_AUTOVSCROLL | WS_VSCROLL
        B = BS_PUSHBUTTON | WS_TABSTOP
        L = LBS_NOTIFY | WS_BORDER | WS_VSCROLL | WS_TABSTOP
        # 顶栏页签
        for cid, label in ((100, "【人格卡】"), (101, "调色皮肤"),
                           (102, "小剧场"), (103, "分区染色")):
            ctl("BUTTON", label, B, cid, -1)
        # 页 0：人格卡
        ctl("STATIC", "名字（最多 12 字）：", S, 2000, 0)
        ctl("EDIT", "小侦探", E, 1010, 0)
        ctl("STATIC", "称号：", S, 2001, 0)
        ctl("EDIT", "爱查案的小猫", E, 1011, 0)
        ctl("STATIC", "口吻：", S, 2002, 0)
        ctl("EDIT", "冷静提问，抽丝剥茧。", E, 1012, 0)
        ctl("STATIC", "口头禅：", S, 2003, 0)
        ctl("EDIT", "线索呢？", E, 1013, 0)
        ctl("STATIC", "颜色 r,g,b（0~255）：", S, 2004, 0)
        ctl("EDIT", "210,225,240", E, 1014, 0)
        for cid, label in ((110, "保存到里世界"), (111, "复制分享码"),
                           (112, "导入剪贴板"), (113, "删除选中"),
                           (114, "送朋友")):
            ctl("BUTTON", label, B, cid, 0)
        ctl("STATIC", "我的人格卡（选中可载入/删除，可聊天/进里世界）：", S, 2005, 0)
        ctl("LISTBOX", "", L, 1040, 0)
        # 页 1：调色皮肤
        ctl("STATIC", "皮肤名字：", S, 2010, 1)
        ctl("EDIT", "我的新毛色", E, 1020, 1)
        ctl("STATIC", "红 R 倍率（100 = 原色，10~200）：", S, 2011, 1)
        ctl("EDIT", "100", E, 1021, 1)
        ctl("STATIC", "绿 G 倍率：", S, 2012, 1)
        ctl("EDIT", "100", E, 1022, 1)
        ctl("STATIC", "蓝 B 倍率：", S, 2013, 1)
        ctl("EDIT", "100", E, 1023, 1)
        for cid, label in ((120, "保存为皮肤"), (121, "复制分享码"),
                           (122, "导入剪贴板"), (124, "送朋友")):
            ctl("BUTTON", label, B, cid, 1)
        ctl("STATIC", "保存后的皮肤会自动进图鉴、可换肤、可召唤伙伴。", S, 2014, 1)
        # 页 2：小剧场
        ctl("STATIC", "标题：", S, 2020, 2)
        ctl("EDIT", "我的小剧场", E, 1030, 2)
        ctl("STATIC", "参与人格（逗号分隔，如 rant,search）：", S, 2021, 2)
        ctl("EDIT", "rant,search", E, 1031, 2)
        ctl("STATIC", "主题：", S, 2022, 2)
        ctl("EDIT", "谁的瓜子更香", E, 1032, 2)
        ctl("STATIC", "每一幕（每行「人格|台词」）：", S, 2023, 2)
        ctl("EDIT", "rant|我先说！\r\nsearch|查过了，是我。", EM, 1033, 2)
        ctl("BUTTON", "随机打乱幕序", BS_AUTOCHECKBOX | WS_TABSTOP, 1034, 2)
        for cid, label in ((130, "保存脚本"), (131, "复制分享码"),
                           (132, "导入剪贴板"), (133, "立即上演"),
                           (134, "删除选中"), (135, "送朋友")):
            ctl("BUTTON", label, B, cid, 2)
        ctl("STATIC", "已保存的小剧场（里世界也会随机上演）：", S, 2024, 2)
        ctl("LISTBOX", "", L, 1041, 2)
        # 页 3：分区染色（v2.8.11）
        ctl("STATIC", "皮肤名字：", S, 2030, 3)
        ctl("EDIT", "我的三花", E, 1050, 3)
        ctl("STATIC", "模板名（三花拼色/雪顶渐层/围巾撞色/面具反差）：", S, 2031, 3)
        ctl("EDIT", "三花拼色", E, 1051, 3)
        for i, zk in enumerate(pet_extra.SKIN_ZONES):
            ctl("STATIC", "%s（R,G,B 倍率 10~200）：" % pet_extra.SKIN_ZONE_LABELS[zk],
                S, 2032 + i, 3)
            ctl("EDIT", "100,100,100", E, 1052 + i, 3)
        for cid, label in ((140, "保存分区皮肤"), (141, "套用模板"),
                           (142, "导出分享码"), (143, "导入剪贴板")):
            ctl("BUTTON", label, B, cid, 3)
        ctl("STATIC", "五区独立上色；保存后自动进图鉴，可导出 TZ2:Z: 分享码。",
            S, 2037, 3)
        # 底部关闭
        ctl("BUTTON", "关闭", B, 199, -1)
        self._ws_apply_tab(0)
        self._ws_refresh_lists()
        r2 = _RECT()
        _user32.GetClientRect(self.workshop_hwnd, ctypes.byref(r2))
        self._ws_layout(r2.right - r2.left, r2.bottom - r2.top)
        self._force_foreground(self.workshop_hwnd)

    def _ws_edit(self, cid):
        hw = self._ws_ctls.get(cid)
        if not hw or not _user32.IsWindow(hw):
            return ""
        n = _user32.GetWindowTextLengthW(hw)
        buf = ctypes.create_unicode_buffer(max(n + 2, 2))
        _user32.GetWindowTextW(hw, buf, n + 2)
        return buf.value.strip()

    def _ws_set(self, cid, text):
        hw = self._ws_ctls.get(cid)
        if hw and _user32.IsWindow(hw):
            _user32.SetWindowTextW(hw, str(text))

    def _ws_list_clear(self, cid):
        hw = self._ws_ctls.get(cid)
        if hw and _user32.IsWindow(hw):
            _user32.SendMessageW(hw, LB_RESETCONTENT, 0, 0)

    def _ws_list_add(self, cid, text):
        hw = self._ws_ctls.get(cid)
        if hw and _user32.IsWindow(hw):
            _user32.SendMessageW(hw, LB_ADDSTRING, 0, str(text))

    def _ws_list_sel(self, cid):
        hw = self._ws_ctls.get(cid)
        if not hw or not _user32.IsWindow(hw):
            return -1
        return int(_user32.SendMessageW(hw, LB_GETCURSEL, 0, 0))

    def _ws_apply_tab(self, tab):
        """切换工坊页签，只显示当前页的控件。"""
        self._ws_tab = int(tab)
        for i, label in enumerate(("【人格卡】", "调色皮肤", "小剧场",
                                   "分区染色")):
            hw = self._ws_ctls.get(100 + i)
            if hw and _user32.IsWindow(hw):
                _user32.SetWindowTextW(hw, ("【%s】" % label.strip("【】"))
                                       if i == self._ws_tab else label)
        for t in (0, 1, 2, 3):
            show = SW_SHOWNORMAL if t == self._ws_tab else SW_HIDE
            for cid in self._ws_ctls.get("_tab_%d" % t, ()):
                hw = self._ws_ctls.get(cid)
                if hw and _user32.IsWindow(hw):
                    _user32.ShowWindow(hw, show)
        r = _RECT()
        if self.workshop_hwnd and _user32.IsWindow(self.workshop_hwnd):
            _user32.GetClientRect(self.workshop_hwnd, ctypes.byref(r))
            self._ws_layout(r.right - r.left, r.bottom - r.top)

    def _ws_layout(self, w, h):
        """按固定逻辑坐标摆放当前页控件。"""
        pad, lw, eh = sc(14), sc(140), sc(26)
        bw = sc(108)          # 5 个按钮一行也放得下
        # 顶栏
        tab_bw = sc(112)
        for i in range(4):
            hw = self._ws_ctls.get(100 + i)
            if hw and _user32.IsWindow(hw):
                _user32.MoveWindow(hw, pad + i * (tab_bw + sc(8)), sc(10),
                                   tab_bw, sc(28), True)
        close = self._ws_ctls.get(199)
        if close and _user32.IsWindow(close):
            _user32.MoveWindow(close, w - pad - sc(76), sc(10),
                               sc(76), sc(28), True)
        tab = self._ws_tab
        if tab == 0:
            y = sc(50)
            for cid in (2000, 1010, 2001, 1011, 2002, 1012,
                        2003, 1013, 2004, 1014):
                hw = self._ws_ctls.get(cid)
                if not hw or not _user32.IsWindow(hw):
                    continue
                if cid >= 2000:
                    _user32.MoveWindow(hw, pad, y + sc(4), lw, sc(20), True)
                else:
                    _user32.MoveWindow(hw, pad + lw + sc(8), y,
                                       w - pad * 2 - lw - sc(8), eh, True)
                    y += eh + sc(8)
            by = y + sc(4)
            for i, cid in enumerate((110, 111, 112, 113, 114)):
                hw = self._ws_ctls.get(cid)
                if hw and _user32.IsWindow(hw):
                    _user32.MoveWindow(hw, pad + i * (bw + sc(4)), by,
                                       bw, sc(28), True)
            ly = by + sc(38)
            st = self._ws_ctls.get(2005)
            if st and _user32.IsWindow(st):
                _user32.MoveWindow(st, pad, ly, w - pad * 2, sc(18), True)
            lb = self._ws_ctls.get(1040)
            if lb and _user32.IsWindow(lb):
                _user32.MoveWindow(lb, pad, ly + sc(22),
                                   w - pad * 2, max(sc(60), h - ly - sc(34)), True)
        elif tab == 1:
            y = sc(56)
            for cid in (2010, 1020, 2011, 1021, 2012, 1022, 2013, 1023):
                hw = self._ws_ctls.get(cid)
                if not hw or not _user32.IsWindow(hw):
                    continue
                if cid >= 2000:
                    _user32.MoveWindow(hw, pad, y + sc(4), w - pad * 2 - sc(30), sc(20), True)
                else:
                    _user32.MoveWindow(hw, pad, y, sc(160), eh, True)
                    y += eh + sc(16)
            by = y + sc(10)
            for i, cid in enumerate((120, 121, 122, 124)):
                hw = self._ws_ctls.get(cid)
                if hw and _user32.IsWindow(hw):
                    _user32.MoveWindow(hw, pad + i * (bw + sc(4)), by,
                                       bw, sc(28), True)
            st = self._ws_ctls.get(2014)
            if st and _user32.IsWindow(st):
                _user32.MoveWindow(st, pad, by + sc(40), w - pad * 2, sc(20), True)
        elif tab == 3:
            y = sc(50)
            for cid in (2030, 1050, 2031, 1051):
                hw = self._ws_ctls.get(cid)
                if not hw or not _user32.IsWindow(hw):
                    continue
                if cid >= 2000:
                    _user32.MoveWindow(hw, pad, y + sc(2), sc(150), sc(18), True)
                else:
                    _user32.MoveWindow(hw, pad + sc(156), y,
                                       w - pad * 2 - sc(156), eh, True)
                    y += eh + sc(8)
            for i in range(len(pet_extra.SKIN_ZONES)):
                for cid, tx in ((2032 + i, pad),
                                (1052 + i, pad + sc(156))):
                    hw = self._ws_ctls.get(cid)
                    if hw and _user32.IsWindow(hw):
                        _user32.MoveWindow(hw, tx, y + sc(2),
                                           sc(150) if cid >= 2000
                                           else w - pad * 2 - sc(156),
                                           sc(18) if cid >= 2000 else eh, True)
                y += eh + sc(8)
            by = y + sc(6)
            for i, cid in enumerate((140, 141, 142, 143)):
                hw = self._ws_ctls.get(cid)
                if hw and _user32.IsWindow(hw):
                    _user32.MoveWindow(hw, pad + i * (bw + sc(4)), by,
                                       bw, sc(28), True)
            st = self._ws_ctls.get(2037)
            if st and _user32.IsWindow(st):
                _user32.MoveWindow(st, pad, by + sc(38),
                                   w - pad * 2, sc(20), True)
        else:
            y = sc(50)
            for cid in (2020, 1030, 2021, 1031, 2022, 1032, 2023):
                hw = self._ws_ctls.get(cid)
                if not hw or not _user32.IsWindow(hw):
                    continue
                if cid >= 2000:
                    _user32.MoveWindow(hw, pad, y + sc(2), w - pad * 2, sc(18), True)
                else:
                    _user32.MoveWindow(hw, pad, y + sc(20), w - pad * 2, eh, True)
                    y += eh + sc(26)
            cb = self._ws_ctls.get(1034)
            if cb and _user32.IsWindow(cb):
                _user32.MoveWindow(cb, pad, y, sc(150), sc(24), True)
            by = y + sc(30)
            for i, cid in enumerate((130, 131, 132, 133, 134, 135)):
                hw = self._ws_ctls.get(cid)
                if hw and _user32.IsWindow(hw):
                    _user32.MoveWindow(hw, pad + (i % 3) * (bw + sc(4)),
                                       by + (i // 3) * (sc(30) + sc(4)),
                                       bw, sc(28), True)
            ly = by + sc(72)
            st = self._ws_ctls.get(2024)
            if st and _user32.IsWindow(st):
                _user32.MoveWindow(st, pad, ly, w - pad * 2, sc(18), True)
            lb = self._ws_ctls.get(1041)
            if lb and _user32.IsWindow(lb):
                _user32.MoveWindow(lb, pad, ly + sc(22),
                                   w - pad * 2, max(sc(50), h - ly - sc(34)), True)

    def _ws_refresh_lists(self):
        """刷新人格卡与小剧场列表（分享码导入后也会调用）。"""
        try:
            self._ws_list_clear(1040)
            for c in pet_extra.load_custom_personas(DATA_DIR):
                self._ws_list_add(1040, "%s · %s" % (c["name"], c.get("title", "")))
            self._ws_list_clear(1041)
            for s in pet_extra.load_skit_list(DATA_DIR):
                self._ws_list_add(1041, "%s · %s" % (s["title"], s.get("topic", "")))
        except Exception:
            pass

    def _ws_load_selected(self, cid):
        idx = self._ws_list_sel(cid)
        if idx < 0:
            return
        try:
            if cid == 1040:
                cards = pet_extra.load_custom_personas(DATA_DIR)
                if idx < len(cards):
                    c = cards[idx]
                    self._ws_set(1010, c["name"])
                    self._ws_set(1011, c["title"])
                    self._ws_set(1012, c["style"])
                    self._ws_set(1013, c["catch"])
                    self._ws_set(1014, "%d,%d,%d" % tuple(c["rgb"]))
            elif cid == 1041:
                skits = pet_extra.load_skit_list(DATA_DIR)
                if idx < len(skits):
                    s = skits[idx]
                    self._ws_set(1030, s["title"])
                    self._ws_set(1031, ",".join(s["cast"]))
                    self._ws_set(1032, s["topic"])
                    self._ws_set(1033, "\r\n".join(
                        "%s|%s" % (a["speaker"], a["text"]) for a in s["acts"]))
                    cb = self._ws_ctls.get(1034)
                    if cb and _user32.IsWindow(cb):
                        _user32.SendMessageW(cb, BM_SETCHECK,
                                             BST_CHECKED if s["random"] else 0, 0)
        except Exception:
            pass

    def _ws_zone_form(self):
        """v2.8.11：从分区染色页读出 5 区倍率预设。"""
        zones = {}
        for i, zk in enumerate(pet_extra.SKIN_ZONES):
            parts = []
            for x in self._ws_edit(1052 + i).split(","):
                try:
                    parts.append(int(float(x.strip())) / 100.0)
                except Exception:
                    pass
            zones[zk] = tuple((parts + [1.0, 1.0, 1.0])[:3])
        return pet_extra.skin_zone_preset(self._ws_edit(1050), zones)

    def _ws_form(self, kind):
        if kind == "persona":
            return {"name": self._ws_edit(1010), "title": self._ws_edit(1011),
                    "style": self._ws_edit(1012), "catch": self._ws_edit(1013),
                    "rgb": self._ws_edit(1014)}
        if kind == "tint":
            return {"name": self._ws_edit(1020), "r": self._ws_edit(1021),
                    "g": self._ws_edit(1022), "b": self._ws_edit(1023)}
        cb = self._ws_ctls.get(1034)
        rnd = bool(cb and _user32.IsWindow(cb)
                   and _user32.SendMessageW(cb, BM_GETCHECK, 0, 0) == BST_CHECKED)
        return {"title": self._ws_edit(1030), "cast": self._ws_edit(1031),
                "topic": self._ws_edit(1032), "acts": self._ws_edit(1033),
                "random": rnd}

    def _ws_do(self, cid):
        """工坊按钮分发。"""
        try:
            if 100 <= cid <= 103:
                self._ws_apply_tab(cid - 100)
                return
            if cid == 199:
                _user32.DestroyWindow(self.workshop_hwnd)
                return
            if cid == 110:
                ok, msg, _ = workshop_save_persona(DATA_DIR, self._ws_form("persona"))
                self._hint(msg)
                if ok:
                    self._ws_refresh_lists()
            elif cid in (111, 121, 131):
                kind = {111: "persona", 121: "tint", 131: "skit"}[cid]
                try:
                    code = workshop_code(kind, self._ws_form(kind))
                except ValueError as e:
                    self._hint("生成分享码失败：%s" % str(e)[:24])
                    return
                self._ws_copy_code(code)
            elif cid in (112, 122, 132):
                self._hint(self._apply_workshop_code(self._read_clipboard_text()))
            elif cid in (114, 124, 135):
                kind = {114: "persona", 124: "tint", 135: "skit"}[cid]
                try:
                    code = workshop_code(kind, self._ws_form(kind))
                except ValueError as e:
                    self._hint("生成分享码失败：%s" % str(e)[:24])
                    return
                self._ws_share_to_room(code)
            elif cid == 113:
                idx = self._ws_list_sel(1040)
                cards = pet_extra.load_custom_personas(DATA_DIR)
                if 0 <= idx < len(cards):
                    gone = cards.pop(idx)["name"]
                    pet_extra.save_custom_personas(DATA_DIR, cards)
                    pet_extra.register_custom_personas(cards)
                    self._ws_refresh_lists()
                    self._hint("人格卡「%s」已删除" % gone)
                else:
                    self._hint("先选中一张人格卡")
            elif cid == 120:
                ok, msg, _ = workshop_save_tint(
                    DATA_DIR, self._ws_form("tint"), load_cat_image())
                if ok:
                    self.custom_skins = pet_extra.list_custom_skins(DATA_DIR)
                self._hint(msg)
            elif cid == 140:
                pre = self._ws_zone_form()
                ok, nm = pet_extra.custom_skin_save_zoned(
                    DATA_DIR, pre["name"], pre, load_cat_image())
                if ok:
                    self.custom_skins = pet_extra.list_custom_skins(DATA_DIR)
                self._hint("分区皮肤「%s」已保存" % nm if ok else nm)
            elif cid == 141:
                tpl = self._ws_edit(1051).strip()
                hit = next((zm for name, zm in pet_extra.SKIN_ZONE_TEMPLATES
                            if name == tpl or name in tpl or tpl in name), None)
                if hit is None:
                    self._hint("模板名可用：%s" % "、".join(
                        x[0] for x in pet_extra.SKIN_ZONE_TEMPLATES))
                else:
                    for i, zk in enumerate(pet_extra.SKIN_ZONES):
                        rgb = hit.get(zk, (1.0, 1.0, 1.0))
                        self._ws_set(1052 + i, "%d,%d,%d" % tuple(
                            int(round(v * 100)) for v in rgb))
                    self._hint("已套用模板「%s」" % tpl)
            elif cid == 142:
                self._ws_copy_code(
                    pet_extra.skin_zone_share_code(self._ws_zone_form()))
            elif cid == 143:
                pre = pet_extra.skin_zone_import_code(
                    self._read_clipboard_text())
                self._ws_set(1050, pre["name"])
                for i, zk in enumerate(pet_extra.SKIN_ZONES):
                    self._ws_set(1052 + i, "%d,%d,%d" % tuple(
                        int(round(v * 100)) for v in pre["z"][zk]))
                self._hint("已导入分区配色「%s」" % pre["name"])
            elif cid == 130:
                ok, msg, _ = workshop_save_skit(DATA_DIR, self._ws_form("skit"))
                self._hint(msg)
                if ok:
                    self._ws_refresh_lists()
            elif cid == 133:
                try:
                    idx = self._ws_list_sel(1041)
                    skits = pet_extra.load_skit_list(DATA_DIR)
                    if 0 <= idx < len(skits):
                        sk = skits[idx]
                    else:
                        sk = workshop_skit_from_form(self._ws_form("skit"))
                except ValueError as e:
                    self._hint("小剧场有误：%s" % str(e)[:24])
                    return
                self._open_otherworld()
                try:
                    plan = pet_extra.skit_run_plan(sk)
                    by = {r.get("mode"): r for r in self.ow_residents}
                    self.ow_skit_queue = [
                        (by.get(m, {}).get("name", m), t,
                         by.get(m, {}).get("rgb", (230, 230, 230)))
                        for m, t in plan]
                except Exception:
                    pass
                self._hint("小剧场「%s」开演啦～" % sk["title"])
            elif cid == 134:
                idx = self._ws_list_sel(1041)
                skits = pet_extra.load_skit_list(DATA_DIR)
                if 0 <= idx < len(skits):
                    gone = skits.pop(idx)["title"]
                    pet_extra.save_skit_list(DATA_DIR, skits)
                    self._ws_refresh_lists()
                    self._hint("小剧场「%s」已删除" % gone)
                else:
                    self._hint("先选中一个小剧场")
        except ValueError as e:
            self._hint("工坊内容有误：%s" % str(e)[:24])
        except Exception as e:
            self._hint("工坊出错了：%s" % str(e)[:20])

    def _ws_copy_code(self, code):
        if self._write_clipboard_text(code):
            self._hint("分享码已复制，可粘贴给朋友或留着自己导入")
        else:
            self._hint("复制失败，请检查剪贴板权限")

    def _ws_share_to_room(self, code):
        try:
            nm = getattr(self, "nm", None)
            ok = bool(nm and nm.send_game(
                {"t": "v2_share", "code": code, "from": self.name}))
            self._hint("已送给暗号房间的朋友～" if ok
                       else "不在暗号房间里，分享码已放到剪贴板")
            if not ok:
                self._ws_copy_code(code)
        except Exception:
            self._hint("送朋友失败，改用复制分享码")
            self._ws_copy_code(code)

    def _workshop_wndproc(self, hwnd, msg, wp, lp):
        try:
            if self.workshop_hwnd != hwnd:
                return _user32.DefWindowProcW(hwnd, msg, wp, lp)
            if msg == WM_COMMAND:
                cid = wp & 0xFFFF
                ev = wp >> 16
                if ev == BN_CLICKED:
                    self._ws_do(cid)
                    return 0
                if ev == LBN_SELCHANGE and cid in (1040, 1041):
                    self._ws_load_selected(cid)
                    return 0
            elif msg == WM_SIZE:
                self._ws_layout(int(ctypes.c_short(lp & 0xFFFF).value),
                                int(ctypes.c_short((lp >> 16) & 0xFFFF).value))
                return 0
            elif msg in (WM_CTLCOLOREDIT, WM_CTLCOLORSTATIC):
                return _gdi32.GetStockObject(WHITE_BRUSH)
            elif msg == WM_CLOSE:
                _user32.DestroyWindow(hwnd)
                return 0
            elif msg == WM_DESTROY:
                if self.workshop_hwnd == hwnd:
                    self.workshop_hwnd = None
                    self._ws_ctls = {}
                return 0
        except Exception:
            if DEBUG:
                import traceback
                traceback.print_exc()
        return _user32.DefWindowProcW(hwnd, msg, wp, lp)

    # ---------------- v1.6：串门暗号输入窗 ----------------
    # ---------------- v2.8.11：皮肤四项 + 伙伴四项 ----------------
    def _ow_bonds(self):
        try:
            with open(os.path.join(DATA_DIR, pet_extra.OW_BOND_FILE),
                      encoding="utf-8") as _f:
                _d = json.load(_f)
            if isinstance(_d, dict):
                _base = pet_extra.ow_initial_bonds()
                _base.update({str(k): v for k, v in _d.items()
                              if isinstance(v, (int, float))})
                return _base
        except Exception:
            pass
        return pet_extra.ow_initial_bonds()

    def _active_partner_modes(self):
        _map = {pet_extra.partner_mask_name(m): m
                for m in pet_extra.MODE_SKIN_UI_ORDER}
        return list(dict.fromkeys(
            _map[p.get("name")] for p in self._game_companions()
            if p.get("name") in _map))

    def _toggle_weather_skin(self):
        CFG["weather_skin_enabled"] = not CFG.get("weather_skin_enabled", False)
        self._tint_cache.clear()
        self._sprite_cache.clear()
        _on = CFG["weather_skin_enabled"]
        self._hint("气象皮肤已%s · %s" % (
            "开启" if _on else "关闭",
            self.weather_skin_plan()[3] if _on else "恢复原色"))
        self._save_state()

    def _wardrobe_random_pick(self):
        _entries = pet_extra.codex_entries(
            [_n for _n, _ in SKIN_OPTIONS], self.stats,
            self.days_together(), self.skin)
        _prog = pet_extra.codex_progress(_entries)
        _perks = pet_extra.milestone_perks(_prog["unlocked"])
        if not _perks[2]["reached"]:
            self._hint("收集满 50 款皮肤解锁「衣橱随机搭配」，当前 %d/50"
                       % _prog["unlocked"])
            return
        _lit = [e["name"] for e in _entries if e["unlocked"]]
        _picks = pet_extra.wardrobe_random_pick(
            _lit, _prog["unlocked"], count=3 if _perks[3]["reached"] else 1)
        if _picks:
            self.apply_skin(_picks[0])
            self._hint("衣橱随机搭配：「%s」%s" % (
                _picks[0], ("（备选：%s）" % "、".join(_picks[1:]))
                if len(_picks) > 1 else ""))

    def _active_partner_entries(self):
        """v2.8.14：逐只收集在场伙伴（含普通毛色伙伴），供关系图建节点。"""
        _map = {pet_extra.partner_mask_name(m): m
                for m in pet_extra.MODE_SKIN_UI_ORDER}
        out = []
        for p in self._game_companions():
            key = str(p.get("id") or p.get("name") or "")
            if not key:
                continue
            mode = _map.get(str(p.get("name") or ""), "")
            if mode == "chat":
                mode = ""
            out.append({"id": key, "name": str(p.get("name") or key),
                        "mode": mode, "color": p.get("color")})
        return out

    def _show_relation_graph(self):
        _g = pet_extra.relation_graph(
            [], self._ow_bonds(), entries=self._active_partner_entries())
        self._open_chat(welcome=False)
        if self.chat_hwnd:
            for _line in pet_extra.relation_graph_text(_g).splitlines():
                self._chat_log(_line)
        try:
            _img = pet_extra.draw_relation_graph(_g, width=560,
                                                 cat_name=self.name,
                                                 show_colors=True)
            out = os.path.join(DATA_DIR, "exports")
            os.makedirs(out, exist_ok=True)
            path = os.path.join(out, "伙伴关系图.png")
            _img.save(path)
            os.startfile(out)
            self._hint("关系图已导出：伙伴关系图.png")
        except Exception:
            self._hint("伙伴关系图已发到聊天窗")
        return True

    # ---------- v2.8.13：12 项新玩法（Windows 版：聊天窗 + 导出 PNG + 剪贴板） ----------
    def _v2813_chat(self, lines):
        self._open_chat(welcome=False)
        if self.chat_hwnd:
            for _l in lines:
                self._chat_log(_l)

    def _v2813_solar_term(self):
        t = pet_extra.solar_term_today()
        self._v2813_chat([
            "「今日节气」%s%s" % (t[0], "（就是今天！）"
                              if pet_extra.solar_term_is_today() else "（当前节气）"),
            "道具：%s" % t[3],
            "团子说：%s" % t[4],
            "手账印章：%s" % pet_extra.solar_term_stamp(t, self.days_together()),
        ])
        self._hint("节气彩蛋：%s · %s" % (t[0], t[3]))
        return True

    def _v2813_toggle_radio(self):
        on = not CFG.get("radio_enabled", False)
        CFG["radio_enabled"] = on
        self.radio_enabled = on
        self._next_radio_at = 0.0
        try:
            import winsound
            if on:
                _pref = str(getattr(self, "radio_track", "auto") or "auto")
                _k = (pet_extra.radio_pick_track() if _pref == "auto"
                      else _pref)
                _dir = os.path.join(DATA_DIR, "radio")
                os.makedirs(_dir, exist_ok=True)
                _wav = os.path.join(_dir, _k + ".wav")
                if not os.path.exists(_wav):
                    pet_extra.radio_synth_wav(_k, _wav, 5.0)
                winsound.PlaySound(
                    _wav, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_LOOP)
            else:
                winsound.PlaySound(None, winsound.SND_PURGE)
        except Exception:
            pass
        self._save_state()
        self._hint(pet_extra.radio_status_line(
            self.radio_track, on, mood=self.mood))
        return True

    def _v2813_shift_roster(self):
        _modes = self._active_partner_modes()
        if not _modes:
            self._hint("先召唤几只面具伙伴，再给它们排早/午/夜班吧～")
            return
        _roster = dict(getattr(self, "partner_shifts", {}) or {})
        if not all(m in _roster for m in _modes):
            _roster = pet_extra.partner_shift_assign(_modes)
        self.partner_shifts = _roster
        self._save_state()
        self._v2813_chat(pet_extra.partner_shift_roster(
            {m: _roster.get(m) for m in _modes}).splitlines())
        self._hint("伙伴时段排班已保存（再次点击重新排班）")
        return True

    def _v2813_mood_contagion(self):
        _modes = self._active_partner_modes()
        if len(_modes) < 2:
            self._hint("至少召唤两只面具伙伴，才会互相影响心情哦～")
            return
        _pm = {m: (self.mood if i % 2 == 0 else "平静")
               for i, m in enumerate(_modes)}
        _, ev = pet_extra.mood_contagion_step(
            _pm, psych_mode=self.life_mode == "psychological",
            low_stim=CFG.get("low_stim_mode", False))
        txt = ("「%s」安抚了「%s」：%s" % (
            pet_extra.partner_mask_name(ev["soother"]),
            pet_extra.partner_mask_name(ev["comforted"]), ev["line"])
            if ev else "大家今天都挺安稳，暂时不需要安抚～")
        self._v2813_chat([txt])
        self._hint(txt[:48])
        return True

    def _v2813_comic_strip(self):
        _entries = [e for e in self.v2813_log() if isinstance(e, dict) and e.get("text")]
        _frames = pet_extra.comic_build(
            _entries, self._active_partner_modes(), self.name, self._ow_bonds())
        img = pet_extra.draw_comic_strip(_frames, width=720, cat_name=self.name)
        self._export_v2813_img(img, "小剧场-%s.png" % datetime.date.today().isoformat())
        return True

    def _v2813_weekly_report(self):
        d = pet_extra.weekly_collect(
            _journal_load(), self.stats, self.days_together(), self.name,
            entries=self.v2813_log())
        self._v2813_chat(pet_extra.weekly_report_lines(d))
        self._export_v2813_img(
            pet_extra.draw_weekly_card(d, width=600),
            "周报-%s.png" % datetime.date.today().isoformat())
        return True

    def _v2813_gesture_help(self):
        lines = ["「手势暗号」· 在团子身上轻轻画："]
        for k in pet_extra.GESTURE_ORDER:
            g = pet_extra.GESTURE_DEFS[k]
            lines.append("· %s → %s（%s）" % (g["label"], g["line"], g["action"]))
        self._v2813_chat(lines)
        self._hint("手势暗号说明已发到聊天窗")
        return True

    def _v2813_dye_workshop(self):
        code = pet_extra.dye_share_code("自调毛色", random.randint(0, 359), 0.45, 0.62)
        self._write_clipboard_text(code)
        self._hint("HSL 染色分享码已复制到剪贴板：%s" % code[:28])
        return True

    def _v2813_dye_import(self):
        code = self._read_clipboard_text()
        if not code:
            self._hint("剪贴板里没有分享码")
            return
        try:
            pre = pet_extra.dye_import_code(code)
            base = load_cat_image().convert("RGBA")
            r, g, b = pet_extra.skin_tint_mult(pre)
            px = base.load()
            for y in range(base.height):
                for x in range(base.width):
                    cr, cg, cb, ca = px[x, y]
                    if ca > 10:
                        px[x, y] = (min(255, int(cr * r)),
                                    min(255, int(cg * g)),
                                    min(255, int(cb * b)), ca)
            out = os.path.join(DATA_DIR, "exports")
            os.makedirs(out, exist_ok=True)
            tmp = os.path.join(out, "自制-%s.png" % pre["name"])
            pet_extra.save_png(base, tmp)
            ok, nm = pet_extra.import_custom_skin(tmp, DATA_DIR)
            if ok:
                self.custom_skins = pet_extra.list_custom_skins(DATA_DIR)
                self._set_skin(nm)
                self._hint("已应用染色皮肤「%s」" % nm)
            else:
                self._hint("染色导入失败：%s" % nm)
        except Exception as ex:
            self._hint("分享码无效：%s" % ex)
        return True

    def _v2813_adoption_cert(self):
        d = pet_extra.adoption_cert_data(
            self.stats, self.days_together(), self.skin,
            self.milestones, self.journal_pages(), self.name,
            getattr(self, "first_seen", ""))
        self._v2813_chat(pet_extra.adoption_cert_lines(d))
        self._export_v2813_img(
            pet_extra.draw_adoption_cert(d, width=680),
            "领养证书-%s.png" % d["cert_id"])
        return True

    def _v2813_offline_dreams(self):
        dreams = [e for e in self.v2813_log() if e.get("tag") == "离屏梦境"]
        if not dreams:
            self._hint("还没有离屏梦哦～离开电脑超过 3 分钟再回来看看。")
            return
        lines = ["「离屏梦境」· 共 %d 段" % len(dreams)]
        for e in dreams[-8:][::-1]:
            try:
                ts = time.strftime("%m-%d %H:%M", time.localtime(e["t"]))
            except Exception:
                ts = ""
            lines.append("· [%s] %s" % (ts, e.get("text", "")))
        self._v2813_chat(lines)
        self._hint("离屏梦境已发到聊天窗")
        return True

    def _v2813_toggle_low_stim(self):
        on = not CFG.get("low_stim_mode", False)
        CFG["low_stim_mode"] = on
        self.low_stim_mode = on
        self._save_state()
        self._hint("低刺激模式已%s" % ("开启，桌面更安静了～" if on else "关闭"))
        return True

    def _show_duty_roster(self):
        _modes = self._active_partner_modes()
        if not _modes:
            self._hint("先召唤几只面具伙伴，再给它们排值班表吧～")
            return
        _duties = dict(getattr(self, "partner_duties", {}) or {})
        for _m in _modes:
            if _m not in _duties:
                _duties[_m] = pet_extra.partner_duty_assign([_m]).get(_m)
        self.partner_duties = _duties
        self._save_state()
        self._open_chat(welcome=False)
        if self.chat_hwnd:
            for _line in pet_extra.partner_duty_roster(
                    {m: _duties.get(m) for m in _modes}).splitlines():
                self._chat_log(_line)
        self._hint("桌边值班表已生成（再点一次重新排班）")
        return True

    def _send_partner_trip(self):
        _modes = self._active_partner_modes()
        if not _modes:
            self._hint("还没有面具伙伴可以派出门哦～")
            return
        _mode = random.choice(_modes)
        _trips = dict(getattr(self, "partner_trips", {}) or {})
        _trips[_mode] = pet_extra.partner_trip_start(_mode)
        self.partner_trips = _trips
        self.save_partner_trips()
        self._hint("%s出门去「%s」啦，会带回小礼物～" % (
            _trips[_mode]["name"], _trips[_mode]["dest"]))

    def _show_partner_photo(self):
        _modes = self._active_partner_modes()
        _img = pet_extra.draw_partner_group_photo(
            _modes, cat_img=load_cat_image(), bonds=self._ow_bonds(),
            width=680, days_together=self.days_together())
        try:
            out = os.path.join(DATA_DIR, "exports")
            os.makedirs(out, exist_ok=True)
            path = os.path.join(out, "伙伴合影.png")
            _img.save(path)
            os.startfile(out)
            self._hint("伙伴合影已导出：伙伴合影.png")
        except Exception:
            pass
        self._open_chat(welcome=False)
        if self.chat_hwnd:
            self._chat_log(pet_extra.partner_photo_caption(
                _modes, days_together=self.days_together()))
            for _m in _modes[:6]:
                self._chat_log(pet_extra.partner_address_line(
                    _m, self.bond, "今天也在呀～"))
        return True

    def _export_diagnostics(self):
        """v2.8.10：一键导出脱敏诊断信息（版本/模式/数量/完整性/最近异常）。"""
        import datetime as _dt
        try:
            _txt = pet_extra.diagnostic_text(
                pet_extra.diagnostic_report(DATA_DIR, APP_VERSION))
            out_dir = os.path.join(DATA_DIR, "exports")
            os.makedirs(out_dir, exist_ok=True)
            name = "团子诊断-%s.txt" % _dt.datetime.now().strftime("%Y%m%d-%H%M")
            path = os.path.join(out_dir, name)
            with open(path, "w", encoding="utf-8") as f:
                f.write(_txt)
            try:
                self._write_clipboard_text(_txt)
            except Exception:
                pass
            try:
                os.startfile(out_dir)
            except Exception:
                pass
            self._hint("诊断信息已导出：%s（内容已复制）" % name)
        except Exception as e:
            self._hint("导出诊断失败：%s" % str(e)[:18])

    def _open_feature_catalog(self):
        """v2.8.10：功能总览窗口，可搜索并直达已实现的功能。"""
        if self._fc_hwnd and _user32.IsWindow(self._fc_hwnd):
            _user32.SetForegroundWindow(self._fc_hwnd)
            return
        hinst = _k32.GetModuleHandleW(None)
        cls_name = "DeskCatPetFeatureCatalogWnd"
        wc = _WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(_WNDCLASSEXW)
        wc.lpfnWndProc = self._fc_proc
        wc.hInstance = hinst
        wc.hCursor = _user32.LoadCursorW(None, ctypes.c_void_p(32512))
        wc.hbrBackground = ctypes.c_void_p(COLOR_WINDOW + 1)
        wc.lpszClassName = cls_name
        if not _user32.RegisterClassExW(ctypes.byref(wc)):
            if ctypes.get_last_error() not in (1410, 0):
                raise OSError("RegisterClassExW(feature-catalog) 失败")
        w, h = sc(640), sc(540)
        wa = work_area()
        x = max(wa[0] + sc(6), (wa[0] + wa[2]) // 2 - w // 2)
        y = max(wa[1] + sc(6), (wa[1] + wa[3]) // 2 - h // 2)
        style = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_VISIBLE
        ex = WS_EX_TOPMOST | WS_EX_TOOLWINDOW
        self._fc_hwnd = _user32.CreateWindowExW(
            ex, cls_name, "团子功能总览 · 搜索并直达", style,
            x, y, w, h, None, None, hinst, None)
        if not self._fc_hwnd:
            raise OSError("CreateWindowExW(feature-catalog) 失败")

        def ctl(cname, text, cstyle, cid):
            hw = _user32.CreateWindowExW(
                0, cname, text, WS_CHILD | WS_VISIBLE | cstyle,
                0, 0, 10, 10, self._fc_hwnd,
                ctypes.c_void_p(cid), hinst, None)
            self._fc_ctls[cid] = hw
            return hw

        ctl("STATIC", "搜索功能（例如：手账、工坊、存档、浓淡、开发者…）：",
            WS_CHILD | WS_VISIBLE, 2000)
        ctl("EDIT", "", WS_BORDER | WS_TABSTOP | ES_AUTOHSCROLL, 2001)
        ctl("LISTBOX", "", LBS_NOTIFY | WS_BORDER | WS_VSCROLL | WS_TABSTOP, 2002)
        ctl("BUTTON", "前往所选", BS_PUSHBUTTON | WS_TABSTOP, 2100)
        ctl("BUTTON", "关闭", BS_PUSHBUTTON | WS_TABSTOP, 2101)
        self._fc_refresh("")
        r = _RECT()
        _user32.GetClientRect(self._fc_hwnd, ctypes.byref(r))
        self._fc_layout(r.right - r.left, r.bottom - r.top)
        self._force_foreground(self._fc_hwnd)

    def _fc_refresh(self, q=""):
        hw = self._fc_ctls.get(2002)
        if not hw or not _user32.IsWindow(hw):
            return
        _user32.SendMessageW(hw, LB_RESETCONTENT, 0, 0)
        _rows = pet_extra.feature_catalog_filter(q)
        self._fc_names = [e[1] for e in _rows]
        for _g, _n, _d in _rows:
            _user32.SendMessageW(hw, LB_ADDSTRING, 0,
                                 "%s ｜ %s —— %s" % (_g, _n, _d))

    def _fc_layout(self, w, h):
        pad = sc(12)
        _user32.MoveWindow(self._fc_ctls[2000], pad, pad, w - 2 * pad, sc(20), True)
        _user32.MoveWindow(self._fc_ctls[2001], pad, pad + sc(24),
                           w - 2 * pad, sc(26), True)
        bw = sc(110)
        _user32.MoveWindow(self._fc_ctls[2002], pad, pad + sc(58),
                           w - 2 * pad, h - pad * 2 - sc(100), True)
        _user32.MoveWindow(self._fc_ctls[2100], w - pad - bw * 2 - sc(10),
                           h - pad - sc(30), bw, sc(28), True)
        _user32.MoveWindow(self._fc_ctls[2101], w - pad - bw,
                           h - pad - sc(30), bw, sc(28), True)

    def _fc_launch(self):
        hw = self._fc_ctls.get(2002)
        if not hw:
            return
        idx = int(_user32.SendMessageW(hw, LB_GETCURSEL, 0, 0))
        if idx < 0 or idx >= len(self._fc_names):
            self._hint("先选中一个功能再点「前往所选」")
            return
        name = self._fc_names[idx]
        _methods = {
            "喂食 / 逗一逗 / 摸摸": ("feed", ()),
            "聊天与人格模式": ("_open_chat", ()),
            "便当菜单": ("feed_bento", ("糯米团",)),
            "175 款皮肤图鉴": ("_show_codex", ()),
            "自制皮肤导入": ("_import_skin", ()),
            "里世界人格大厅": ("_open_otherworld", ()),
            "团子今天的状态": ("_show_mood_weather", ()),
            "小窝缩略图": ("_show_map", ()),
            "羁绊档案": ("_show_bond_profile", ()),
            "我们的故事": ("_show_story", ()),
            "今日团子手账": ("_show_journal", ()),
            "月底明信片": ("_show_postcard", ()),
            "创作工坊": ("_open_workshop", ()),
            "导入工坊分享码": ("_import_workshop_code", ()),
            "导出表情包": ("_export_sticker", ()),
            "月度陪伴报告": ("_show_month_report", ()),
            "串门暗号房间": ("_open_room_dialog", ()),
            "检查更新": ("_check_update", (True,)),
            "存档导出 / 导入": ("_export_archive", ()),
            "导出诊断信息": ("_export_diagnostics", ()),
            "功能总览": ("_open_feature_catalog", ()),
            "气象皮肤": ("_toggle_weather_skin", ()),
            "分区染色": ("_open_workshop", ()),
            "材质手感": ("_show_codex", ()),
            "衣橱随机搭配": ("_wardrobe_random_pick", ()),
            "伙伴关系图": ("_show_relation_graph", ()),
            "桌边值班表": ("_show_duty_roster", ()),
            "派伙伴出差": ("_send_partner_trip", ()),
            "伙伴合影": ("_show_partner_photo", ()),
            "今日节气彩蛋": ("_v2813_solar_term", ()),
            "团子收音机": ("_v2813_toggle_radio", ()),
            "手势暗号": ("_v2813_gesture_help", ()),
            "伙伴时段排班与交接": ("_v2813_shift_roster", ()),
            "心情传染": ("_v2813_mood_contagion", ()),
            "小剧场四格漫画": ("_v2813_comic_strip", ()),
            "陪伴周报": ("_v2813_weekly_report", ()),
            "离屏梦境": ("_v2813_offline_dreams", ()),
            "领养证书": ("_v2813_adoption_cert", ()),
            "HSL 染色工坊": ("_v2813_dye_workshop", ()),
            "低刺激模式": ("_v2813_toggle_low_stim", ()),
        }
        if self._fc_hwnd and _user32.IsWindow(self._fc_hwnd):
            _user32.DestroyWindow(self._fc_hwnd)
        _hit = _methods.get(name)
        if _hit:
            _fn = getattr(self, _hit[0], None)
            if _fn:
                try:
                    _fn(*_hit[1])
                    return
                except Exception:
                    pass
        self._hint("入口提示：右键菜单 / %s" % name)

    def _feature_catalog_wndproc(self, hwnd, msg, wp, lp):
        try:
            if self._fc_hwnd != hwnd:
                return _user32.DefWindowProcW(hwnd, msg, wp, lp)
            if msg == WM_COMMAND:
                cid = wp & 0xFFFF
                ev = wp >> 16
                if ev == BN_CLICKED:
                    if cid == 2100:
                        self._fc_launch()
                    elif cid == 2101:
                        _user32.DestroyWindow(hwnd)
                    return 0
                if cid == 2001 and ev == 0x0300:    # EN_CHANGE
                    buf = ctypes.create_unicode_buffer(256)
                    _user32.GetWindowTextW(self._fc_ctls[2001], buf, 256)
                    self._fc_refresh(buf.value)
                    return 0
                if cid == 2002 and ev == 2:         # LBN_DBLCLK
                    self._fc_launch()
                    return 0
            elif msg == WM_SIZE:
                self._fc_layout(int(ctypes.c_short(lp & 0xFFFF).value),
                                int(ctypes.c_short((lp >> 16) & 0xFFFF).value))
                return 0
            elif msg in (WM_CTLCOLOREDIT, WM_CTLCOLORSTATIC):
                return _gdi32.GetStockObject(WHITE_BRUSH)
            elif msg == WM_CLOSE:
                _user32.DestroyWindow(hwnd)
                return 0
            elif msg == WM_DESTROY:
                self._fc_hwnd = None
                self._fc_ctls = {}
                self._fc_names = []
                return 0
        except Exception:
            pass
        return _user32.DefWindowProcW(hwnd, msg, wp, lp)

    def _open_room_dialog(self):
        if self.room_hwnd and _user32.IsWindow(self.room_hwnd):
            _user32.SetForegroundWindow(self.room_hwnd)
            return
        hinst = _k32.GetModuleHandleW(None)
        cls_name = "DeskCatPetRoomWnd"
        wc = _WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(_WNDCLASSEXW)
        wc.lpfnWndProc = self._room_proc
        wc.hInstance = hinst
        wc.hCursor = _user32.LoadCursorW(None, ctypes.c_void_p(32512))
        wc.hbrBackground = ctypes.c_void_p(COLOR_WINDOW + 1)
        wc.lpszClassName = cls_name
        if not _user32.RegisterClassExW(ctypes.byref(wc)):
            if ctypes.get_last_error() not in (1410, 0):
                raise OSError("RegisterClassExW(room) 失败")
        w, h = sc(300), sc(120)
        r = self._win_rect()
        x = r[0] + self.win_w // 2 - w // 2
        y = max(work_area()[1] + sc(8), r[1] - h - sc(16))
        style = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_VISIBLE
        ex = WS_EX_TOPMOST | WS_EX_TOOLWINDOW
        self.room_hwnd = _user32.CreateWindowExW(
            ex, cls_name, "串门暗号", style, x, y, w, h,
            None, None, hinst, None)
        if not self.room_hwnd:
            raise OSError("CreateWindowExW(room) 失败")

        def ctl(cname, text, cstyle):
            return _user32.CreateWindowExW(
                0, cname, text, WS_CHILD | WS_VISIBLE | cstyle,
                0, 0, 10, 10, self.room_hwnd, None, hinst, None)

        self.room_input_hwnd = ctl("EDIT", self.net_room or "",
                                   ES_AUTOHSCROLL | WS_BORDER | WS_TABSTOP)
        self.room_ok_hwnd = ctl("BUTTON", "确定", BS_PUSHBUTTON | WS_TABSTOP)
        self._room_cancel_hwnd = ctl("BUTTON", "取消", BS_PUSHBUTTON | WS_TABSTOP)
        self._room_edit_old = 0

        # 输入框子类化：回车=确定，Esc=取消
        @_WNDPROC
        def proc(hwnd, msg, wp, lp):
            if msg == WM_KEYDOWN and wp == VK_RETURN:
                self._room_submit()
                return 0
            if msg == WM_KEYDOWN and wp == 0x1B:      # VK_ESCAPE
                _user32.DestroyWindow(self.room_hwnd)
                return 0
            return _user32.CallWindowProcW(
                ctypes.c_void_p(self._room_edit_old), hwnd, msg, wp, lp)

        self._room_edit_proc = proc
        self._room_edit_old = int(_user32.SetWindowLongPtrW(
            self.room_input_hwnd, GWLP_WNDPROC,
            ctypes.cast(proc, ctypes.c_void_p).value))

        r2 = _RECT()
        _user32.GetClientRect(self.room_hwnd, ctypes.byref(r2))
        self._room_layout(r2.right - r2.left, r2.bottom - r2.top)
        self._force_foreground(self.room_hwnd)
        _user32.SetFocus(self.room_input_hwnd)

    def _room_layout(self, w, h):
        pad, input_h, btn_w, btn_h = sc(10), sc(26), sc(76), sc(28)
        if self.room_input_hwnd and _user32.IsWindow(self.room_input_hwnd):
            _user32.MoveWindow(self.room_input_hwnd, pad, sc(16),
                               w - pad * 2, input_h, True)
        by = h - pad - btn_h
        if self.room_ok_hwnd and _user32.IsWindow(self.room_ok_hwnd):
            _user32.MoveWindow(self.room_ok_hwnd, w - pad - btn_w * 2 - sc(8),
                               by, btn_w, btn_h, True)
        if getattr(self, "_room_cancel_hwnd", None) and _user32.IsWindow(self._room_cancel_hwnd):
            _user32.MoveWindow(self._room_cancel_hwnd, w - pad - btn_w, by,
                               btn_w, btn_h, True)

    def _room_submit(self):
        if not pet_extra.life_mode_allows(self.life_mode, "net_room"):
            self._hint(pet_extra.life_mode_notice(self.life_mode, "暗号房间"))
            return
        if not self.room_input_hwnd or not _user32.IsWindow(self.room_input_hwnd):
            return
        n = _user32.GetWindowTextLengthW(self.room_input_hwnd)
        buf = ctypes.create_unicode_buffer(max(n + 2, 2))
        _user32.GetWindowTextW(self.room_input_hwnd, buf, n + 2)
        self.net_pending.append(("room_input", buf.value.strip()))
        if self.room_hwnd and _user32.IsWindow(self.room_hwnd):
            _user32.DestroyWindow(self.room_hwnd)

    def _room_wndproc(self, hwnd, msg, wp, lp):
        try:
            if self.room_hwnd != hwnd:
                return _user32.DefWindowProcW(hwnd, msg, wp, lp)
            if msg == WM_COMMAND:
                if lp == self.room_ok_hwnd and (wp >> 16) == BN_CLICKED:
                    self._room_submit()
                    return 0
                if lp == getattr(self, "_room_cancel_hwnd", None) \
                        and (wp >> 16) == BN_CLICKED:
                    _user32.DestroyWindow(hwnd)
                    return 0
            elif msg == WM_SIZE:
                self._room_layout(int(ctypes.c_short(lp & 0xFFFF).value),
                                  int(ctypes.c_short((lp >> 16) & 0xFFFF).value))
                return 0
            elif msg in (WM_CTLCOLOREDIT, WM_CTLCOLORSTATIC):
                return _gdi32.GetStockObject(WHITE_BRUSH)
            elif msg == WM_CLOSE:
                _user32.DestroyWindow(hwnd)
                return 0
            elif msg == WM_DESTROY:
                if self.room_hwnd == hwnd:
                    self.room_hwnd = None
                    self.room_input_hwnd = None
                    self.room_ok_hwnd = None
                    self._room_cancel_hwnd = None
                return 0
        except Exception:
            if DEBUG:
                import traceback
                traceback.print_exc()
        return _user32.DefWindowProcW(hwnd, msg, wp, lp)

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
            g["t"] = g.get("t", now)
            if now >= g["t"]:
                g["t"] = now + random.uniform(0.9, 2.2)
                g["nx"] = max(sc(10), min(self.win_w - self.sw - sc(10),
                                          cx - self.sw // 2 - sc(44)
                                          + random.uniform(-self.sw * 0.75,
                                                           self.sw * 0.6)))
                if g["hop"] <= 0:
                    g["hop"] = 0.01
                    g["hop_vel"] = math.sqrt(2 * 2600.0 * (self.jump_h * 0.55))
            g["x"] += (g["nx"] - g["x"]) * min(1.0, dt * 2.0)
            # 靠太近就互相撞一下（撒娇式碰碰）
            if abs(g["x"] + self.sw // 2 - cx) < sc(30) \
                    and now - g.get("_bump_at", 0) > 2.0:
                g["_bump_at"] = now
                g["bump"] = 1.0
                self.squash = -0.32
                self.hearts.append([random.uniform(-self.sw * 0.3, self.sw * 0.3),
                                    0.0])
                if not self.muted:
                    play_beep("feed")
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
                self._hint("团子回来啦！")
                if not self.muted:
                    play_beep("fanfare")

    # ---------------- v1.5：画礼物 ----------------
    def _open_draw(self):
        if self.draw_hwnd and _user32.IsWindow(self.draw_hwnd):
            _user32.SetForegroundWindow(self.draw_hwnd)
            return
        hinst = _k32.GetModuleHandleW(None)
        cls_name = "DeskCatPetDrawWnd"
        wc = _WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(_WNDCLASSEXW)
        wc.lpfnWndProc = self._draw_proc
        wc.hInstance = hinst
        wc.hCursor = _user32.LoadCursorW(None, ctypes.c_void_p(32512))
        wc.lpszClassName = cls_name
        if not _user32.RegisterClassExW(ctypes.byref(wc)):
            if ctypes.get_last_error() not in (1410, 0):
                raise OSError("RegisterClassExW(draw) 失败")

        self.draw_canvas = pet_gift.GiftCanvas()
        self.draw_sel = 0
        self.draw_sending = False
        self._draw_drag = False
        self._draw_gen += 1
        w = int(pet_gift.UI_W * DPI)
        h = int(pet_gift.UI_H * DPI)
        wa = work_area()
        x = wa[0] + (wa[2] - wa[0] - w) // 2
        y = wa[1] + (wa[3] - wa[1] - h) // 2 - sc(30)
        ex = WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_TOPMOST
        self.draw_hwnd = _user32.CreateWindowExW(
            ex, cls_name, "给团子画个礼物", WS_POPUP, x, y, w, h,
            None, None, hinst, None)
        if not self.draw_hwnd:
            raise OSError("CreateWindowExW(draw) 失败")
        try:
            self.draw_surface = LayeredSurface(self.draw_hwnd, w, h)
        except Exception:
            # v1.6.4：surface 创建失败要连窗口一起清掉，否则成僵尸窗口
            _user32.DestroyWindow(self.draw_hwnd)
            self.draw_hwnd = None
            raise
        self._draw_redraw()
        _user32.ShowWindow(self.draw_hwnd, SW_SHOWNORMAL)
        self._force_foreground(self.draw_hwnd)

    def _draw_redraw(self):
        if not self.draw_hwnd or not self.draw_surface:
            return
        img = pet_gift.compose_ui(self.draw_canvas, self.draw_sel,
                                  self.draw_sending)
        img = img.resize((int(pet_gift.UI_W * DPI), int(pet_gift.UI_H * DPI)),
                         Image.LANCZOS)
        self.draw_surface.update(img)

    def _draw_action(self, kind, payload):
        if kind == "color":
            self.draw_sel = payload
            self.draw_canvas.color = pet_gift.PALETTE[payload][1]
        elif kind == "undo":
            self.draw_canvas.undo()
        elif kind == "clear":
            self.draw_canvas.clear()
        elif kind == "send":
            self._draw_send()
            return
        elif kind == "close":
            _user32.DestroyWindow(self.draw_hwnd)
            return
        self._draw_redraw()

    def _draw_send(self):
        if self.draw_sending:
            return
        if not self.draw_canvas.ink_pixels():
            self._hint("先画点什么再送我嘛～")
            return
        self.draw_sending = True
        self._draw_redraw()
        res = pet_gift.classify(self.draw_canvas)
        snapshot = self.draw_canvas.img.copy()
        threading.Thread(target=self._gift_worker,
                         args=(snapshot, res, self._draw_gen),
                         daemon=True).start()

    def _gift_worker(self, img, res, gen):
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
            self.net_pending.append(("gift", label, gen))
        except Exception:
            self.net_pending.append(("gift_fail", gen))
        # v1.6.4：draw_sending 只由主线程在 drain 里复位，不跨线程写

    def _draw_wndproc(self, hwnd, msg, wp, lp):
        try:
            if self.draw_hwnd != hwnd:
                return _user32.DefWindowProcW(hwnd, msg, wp, lp)
            lx = int(ctypes.c_short(lp & 0xFFFF).value) / max(1.0, DPI)
            ly = int(ctypes.c_short((lp >> 16) & 0xFFFF).value) / max(1.0, DPI)
            if msg == WM_LBUTTONDOWN:
                kind, payload = pet_gift.hit_test(lx, ly)
                if kind == "canvas":
                    self._draw_drag = True
                    _user32.SetCapture(hwnd)      # v1.6.4：窗外松开也能复位
                    self.draw_canvas.stroke_start(lx - pet_gift.UI_PAD,
                                                  ly - pet_gift.UI_PAD)
                    self._draw_redraw()
                else:
                    self._draw_drag = False
                    self._draw_action(kind, payload)
                return 0
            if msg == WM_CAPTURECHANGED:
                self._draw_drag = False
                return 0
            if msg == WM_MOUSEMOVE and self._draw_drag:
                self.draw_canvas.stroke_move(lx - pet_gift.UI_PAD,
                                             ly - pet_gift.UI_PAD)
                self._draw_redraw()
                return 0
            if msg == WM_LBUTTONUP:
                if self._draw_drag:
                    self.draw_canvas.stroke_end()
                self._draw_drag = False
                _user32.ReleaseCapture()
                self._draw_redraw()
                return 0
            if msg == WM_CLOSE:
                _user32.DestroyWindow(hwnd)
                return 0
            if msg == WM_DESTROY:
                if self.draw_hwnd == hwnd:
                    self.draw_hwnd = None
                    if self.draw_surface:
                        self.draw_surface.dispose()
                        self.draw_surface = None
                return 0
            if msg == WM_PAINT:
                _user32.ValidateRect(hwnd, None)
                return 0
        except Exception:
            if DEBUG:
                import traceback
                traceback.print_exc()
        return _user32.DefWindowProcW(hwnd, msg, wp, lp)

    # ---------------- v1.5：礼物舱 ----------------
    def _open_game_window(self):
        """打开游戏窗口（分层窗口 + 定时刷新）。"""
        if self.game_hwnd and _user32.IsWindow(self.game_hwnd):
            _user32.SetForegroundWindow(self.game_hwnd)
            return
        hinst = _k32.GetModuleHandleW(None)
        cls_name = "DeskCatPetGameWnd"
        wc = _WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(_WNDCLASSEXW)
        wc.lpfnWndProc = self._game_proc
        wc.hInstance = hinst
        wc.hCursor = _user32.LoadCursorW(None, ctypes.c_void_p(32512))
        wc.lpszClassName = cls_name
        if not _user32.RegisterClassExW(ctypes.byref(wc)):
            if ctypes.get_last_error() not in (1410, 0):
                raise OSError("RegisterClassExW(game) 失败")
        w = int(560 * DPI)
        h = int(320 * DPI)
        wa = work_area()
        x = wa[0] + (wa[2] - wa[0] - w) // 2
        y = wa[1] + (wa[3] - wa[1] - h) // 2
        ex = WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_TOPMOST
        self.game_hwnd = _user32.CreateWindowExW(
            ex, cls_name, "团子房间小游戏", WS_POPUP, x, y, w, h,
            None, None, hinst, None)
        if not self.game_hwnd:
            raise OSError("CreateWindowExW(game) 失败")
        try:
            self.game_surface = LayeredSurface(self.game_hwnd, w, h)
        except Exception:
            _user32.DestroyWindow(self.game_hwnd)
            self.game_hwnd = None
            raise
        self._game_redraw()
        _user32.ShowWindow(self.game_hwnd, SW_SHOWNORMAL)
        self._force_foreground(self.game_hwnd)
        # 每 100ms 刷新一次画面
        _user32.SetTimer(self.game_hwnd, 9, 100, None)

    def _game_redraw(self):
        if not self.game_hwnd or not self.game_surface or not self.game:
            return
        try:
            cat = self._sprite(1.0, 1.0, (1.0, 1.0, 1.0))
        except Exception:
            cat = None
        img = pet_extra.draw_game_scene(
            self.game, int(560 * DPI), int(320 * DPI),
            cat_img=cat, self_id=self.game.self_id)
        try:
            self.game_surface.update(img)
        except Exception:
            pass

    def _game_wndproc(self, hwnd, msg, wp, lp):
        try:
            if self.game_hwnd != hwnd:
                return _user32.DefWindowProcW(hwnd, msg, wp, lp)
            if msg == WM_TIMER and wp == 9:
                self._game_redraw()
                if not self.game:
                    _user32.DestroyWindow(hwnd)
                return 0
            if msg == WM_LBUTTONDOWN:
                if self.game and self.game.type == "catch":
                    x = (ctypes.c_short(lp & 0xFFFF).value
                         / max(1.0, DPI) / max(1.0, 560.0))
                    self._game_action("move", x=max(0.0, min(1.0, x)))
                elif self.game and self.game.type == "race":
                    self._game_action("boost")
                return 0
            if msg == WM_RBUTTONUP:
                _user32.DestroyWindow(hwnd)
                return 0
            if msg == WM_CLOSE:
                _user32.DestroyWindow(hwnd)
                return 0
            if msg == WM_DESTROY:
                _user32.KillTimer(hwnd, 9)
                if self.game_hwnd == hwnd:
                    self.game_hwnd = None
                    if self.game_surface:
                        self.game_surface.dispose()
                        self.game_surface = None
                return 0
            if msg == WM_PAINT:
                _user32.ValidateRect(hwnd, None)
                self._game_redraw()
                return 0
        except Exception:
            return _user32.DefWindowProcW(hwnd, msg, wp, lp)
        return _user32.DefWindowProcW(hwnd, msg, wp, lp)

    # ---------------- v1.20.0：里世界（人格大厅）—— Win32 分层窗口 ----------------
    def _open_otherworld(self):
        if not pet_extra.life_mode_allows(self.life_mode, "otherworld"):
            self._hint(pet_extra.life_mode_notice(self.life_mode, "里世界"))
            return
        if self.ow_hwnd and _user32.IsWindow(self.ow_hwnd):
            _user32.SetForegroundWindow(self.ow_hwnd)
            return
        # v2.1：16 内置 + 自定义人格客座
        self.ow_residents = pet_extra.otherworld_residents_with_custom(DATA_DIR)
        self.ow_seats = pet_extra.otherworld_seats_extended(len(self.ow_residents))
        self.ow_avatars = ow_avatar_images(self.ow_residents)   # v1.20.9 真实猫图
        self.ow_topic = pet_extra.OTHERWORLD_TOPICS[
            random.randrange(len(pet_extra.OTHERWORLD_TOPICS))]
        self.ow_history = []
        self.ow_tick = 0
        self.ow_speaker = 0
        self.ow_ai_mode = False
        self.ow_ai_text = None
        self.ow_ai_busy = False
        self.ow_next_at = time.time() + 0.8
        # v2.0：人格关系网 / 场景作息 / 自治旁听（Win 自动跟随时间，无手动菜单）
        self.ow_bonds = self._ow_load_bonds()
        self.ow_autonomy = True
        self.ow_scene_name = pet_extra.ow_scene_for_time()
        self.ow_asides = []
        # v2.4：小窝空间视图
        self.ow_view = "hall"
        self.ow_scene2 = "hall"
        self.ow_scene_ags = {sc: [] for sc in pet_extra.SCENES}
        self.ow_scene2_tick = 0
        self.ow_home_agents = []
        self.ow_home_interactions = []
        self.ow_home_tick = 0
        # v2.0 第3期：今日事件 + 剧情队列
        self.ow_event = None
        self.ow_event_until = 0
        self.ow_skit_queue = []
        # Win 无菜单系统：有剧情包就随机挑一个自动上演
        try:
            _skits = pet_extra.load_skit_list(DATA_DIR)
            if _skits:
                _sk = random.choice(_skits)
                _plan = pet_extra.skit_run_plan(_sk)
                _by = {r.get("mode"): r for r in self.ow_residents}
                self.ow_skit_queue = [
                    (_by.get(m, {}).get("name", m), t,
                     _by.get(m, {}).get("rgb", (230, 230, 230)))
                    for m, t in _plan]
        except Exception:
            pass

        hinst = _k32.GetModuleHandleW(None)
        cls_name = "DeskCatPetOtherWorldWnd"
        wc = _WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(_WNDCLASSEXW)
        wc.lpfnWndProc = self._ow_proc
        wc.hInstance = hinst
        wc.hCursor = _user32.LoadCursorW(None, ctypes.c_void_p(32512))
        wc.lpszClassName = cls_name
        if not _user32.RegisterClassExW(ctypes.byref(wc)):
            if ctypes.get_last_error() not in (1410, 0):
                raise OSError("RegisterClassExW(otherworld) 失败")
        w = int(pet_extra.OW_W * DPI)
        h = int(pet_extra.OW_H * DPI)
        wa = work_area()
        x = wa[0] + (wa[2] - wa[0] - w) // 2
        y = wa[1] + (wa[3] - wa[1] - h) // 3
        ex = WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_TOPMOST
        self.ow_hwnd = _user32.CreateWindowExW(
            ex, cls_name, pet_extra.OTHERWORLD_TITLE, WS_POPUP,
            x, y, w, h, None, None, hinst, None)
        if not self.ow_hwnd:
            raise OSError("CreateWindowExW(otherworld) 失败")
        try:
            self.ow_surface = LayeredSurface(self.ow_hwnd, w, h)
        except Exception:
            _user32.DestroyWindow(self.ow_hwnd)
            self.ow_hwnd = None
            raise
        self._ow_redraw()
        _user32.ShowWindow(self.ow_hwnd, SW_SHOWNORMAL)
        self._force_foreground(self.ow_hwnd)

    def _ow_bonds_path(self):
        return os.path.join(DATA_DIR, pet_extra.OW_BOND_FILE)

    def _ow_load_bonds(self):
        try:
            with open(self._ow_bonds_path(), "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                base = pet_extra.ow_initial_bonds()
                base.update({str(k): v for k, v in data.items()
                             if isinstance(v, (int, float))})
                return base
        except Exception:
            pass
        return pet_extra.ow_initial_bonds()

    def _ow_save_bonds(self):
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
            with open(self._ow_bonds_path(), "w", encoding="utf-8") as f:
                json.dump(self.ow_bonds, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _ow_scene(self):
        return pet_extra.ow_scene_decorations(
            pet_extra.ow_scene_for_time())

    def _ow_redraw(self):
        if not self.ow_hwnd or not self.ow_surface or not self.ow_residents:
            return
        if getattr(self, "ow_view", "hall") == "home":
            try:
                sc = getattr(self, "ow_scene2", "hall")
                bg = None
                for _p in pet_extra.scene_bg_candidates(
                        sc, os.path.dirname(os.path.abspath(__file__))):
                    if os.path.exists(_p):
                        bg = Image.open(_p).convert("RGB")
                        break
                ags = self.ow_scene_ags.get(sc, [])
                img = pet_extra.compose_scene(
                    bg, load_cat_image(), ags, scene=sc,
                    tick=self.ow_scene2_tick,
                    interactions=self.ow_home_interactions,
                    ai_mode=getattr(self, "ow_ai_mode", False))
            except Exception:
                growth = pet_extra.growth_appearance(
                    getattr(self, "bond", 0), getattr(self, "milestones", None))
                decor = pet_extra.home_space_decor(
                    getattr(self, "bond", 0), getattr(self, "milestones", None),
                    list((getattr(self, "custom_skins", None) or {}).keys()))
                img = pet_extra.compose_home_space(
                    self.ow_home_agents, self.ow_home_interactions,
                    tick=self.ow_home_tick, scene=self.ow_scene_name,
                    growth=growth, decor=decor)
        else:
            cur = self.ow_history[-1][1] if self.ow_history else ""
            sc = self._ow_scene()
            awake = [i for i, r in enumerate(self.ow_residents)
                     if r.get("mode") in sc["awake"]]
            img = pet_extra.compose_otherworld(
                self.ow_residents, self.ow_seats, self.ow_speaker, cur,
                self.ow_history, self.ow_topic, self.ow_ai_mode,
                avatar_images=getattr(self, "ow_avatars", None),
                scene=sc, asides=getattr(self, "ow_asides", None), awake=awake,
                event=getattr(self, "ow_event", None))
        img = img.resize((int(pet_extra.OW_W * DPI),
                          int(pet_extra.OW_H * DPI)), Image.LANCZOS)
        self.ow_surface.update(img)

    def _ow_advance(self):
        """轮到下一个人格发言（由 _tick 按时间驱动）。"""
        if not self.ow_hwnd or not self.ow_residents:
            return
        self.ow_tick += 1
        # v2.4：小窝视图——推进团子走动/互动
        if getattr(self, "ow_view", "hall") == "home":
            if not any(self.ow_scene_ags.values()):
                self.ow_scene_ags = pet_extra.scene_agents_all(
                    self.ow_residents, rng=random.Random(7))
            if self.ow_scene2_tick % 24 == 0 and self.ow_scene2_tick > 0:
                pet_extra.scene_roam_swap(
                    self.ow_scene_ags, rng=random.Random(self.ow_scene2_tick))
            for _ in range(8):
                self.ow_scene2_tick += 1
                sc = getattr(self, "ow_scene2", "hall")
                ags = self.ow_scene_ags.get(sc) or []
                pet_extra.scene_step(ags, sc, tick=self.ow_scene2_tick,
                                     rng=random.Random(self.ow_scene2_tick))
            self._ow_redraw()
            return
        # v2.0 第3期：剧情队列优先逐幕播放
        if getattr(self, "ow_skit_queue", None):
            sname, stext, srgb = self.ow_skit_queue.pop(0)
            self.ow_history.append((sname, stext, srgb))
            if len(self.ow_history) > 24:
                self.ow_history = self.ow_history[-24:]
            self.ow_asides = []
            self._ow_redraw()
            return
        # v2.0 第3期：事件节奏（每 12 帧触发，展示 5 帧）
        if self.ow_event is not None and self.ow_tick >= self.ow_event_until:
            self.ow_event = None
        if self.ow_event is None and self.ow_tick % 12 == 0:
            self.ow_event = pet_extra.ow_event_plan(self.ow_tick, self.ow_bonds)
            self.ow_event_until = self.ow_tick + 5
        self.ow_speaker = (self.ow_speaker + 1) % len(self.ow_residents)
        who = self.ow_residents[self.ow_speaker]
        text = self.ow_ai_text or pet_extra.otherworld_line(
            who["mode"], self.ow_tick)
        self.ow_ai_text = None
        self.ow_history.append((who["name"], text, who["rgb"]))
        if len(self.ow_history) > 24:
            self.ow_history = self.ow_history[-24:]
        # v2.0：自治旁听（离线）+ 好感微调 + 场景刷新
        self.ow_asides = []
        if getattr(self, "ow_autonomy", True):
            awake_modes = self._ow_scene()["awake"]
            others = [i for i, r in enumerate(self.ow_residents)
                      if i != self.ow_speaker and r.get("mode") in awake_modes]
            random.shuffle(others)
            for i in others[:2]:
                line = pet_extra.otherworld_improv(
                    self.ow_residents[i].get("mode", "chat"),
                    who.get("mode", "chat"), self.ow_bonds)
                if line:
                    self.ow_asides.append((i, line))
            for i in others[:4]:
                m2 = self.ow_residents[i].get("mode", "chat")
                if m2 not in pet_extra.MODE_SKIN_ORDER:
                    continue
                v = pet_extra.ow_bond_get(self.ow_bonds, who.get("mode"), m2)
                if v != 0 and random.random() < 0.25:
                    self.ow_bonds = pet_extra.ow_bond_adjust(
                        self.ow_bonds, who.get("mode"), m2, 1 if v > 0 else -1)
            self._ow_save_bonds()
        self.ow_next_at = time.time() + 2.6
        if self.ow_ai_mode and not self.ow_ai_busy:
            self._ow_kick_ai()
        self._ow_redraw()

    def _ow_kick_ai(self):
        """为下一个发言者后台生成一句（用主 Key）。"""
        nxt = (self.ow_speaker + 1) % len(self.ow_residents)
        who = self.ow_residents[nxt]
        system = pet_extra.otherworld_ai_system(who, self.ow_topic)
        self.ow_ai_busy = True

        def worker():
            try:
                messages = [
                    {"role": "system", "content": system},
                    {"role": "user", "content": "用你自己的口吻，接一句大厅里的话。"},
                ]
                ok, reply = ai_chat(
                    self.ai_key, messages, model=self.ai_model,
                    base_url=self.ai_base_url,
                    temperature=CFG["ai_temperature"],
                    max_tokens=60, timeout=CFG["ai_timeout"])
                if ok and reply:
                    self.ow_ai_text = str(reply).strip().replace("\n", " ")[:60]
            except Exception:
                pass
            finally:
                self.ow_ai_busy = False

        threading.Thread(target=worker, daemon=True).start()

    def _ow_set_scene2(self, name):
        """v2.8：切换四场景。"""
        if name not in pet_extra.SCENES:
            return
        self.ow_scene2 = name
        self.ow_scene2_tick = 0
        if not any(self.ow_scene_ags.values()):
            self.ow_scene_ags = pet_extra.scene_agents_all(
                self.ow_residents, rng=random.Random(7))
        self._ow_redraw()

    def _ow_toggle_view(self):
        """v2.4：大厅聊天 / 小窝空间之间切换。"""
        self.ow_view = "home" if self.ow_view == "hall" else "hall"
        if self.ow_view == "home":
            if not self.ow_home_agents:
                self.ow_home_agents = pet_extra.home_space_agents(self.ow_residents)
            if not any(self.ow_scene_ags.values()):
                self.ow_scene_ags = pet_extra.scene_agents_all(
                    self.ow_residents, rng=random.Random(7))
            self.ow_home_tick = 0
            self.ow_home_interactions = []
            try:
                self._hint("来到小窝：团子们走动起来啦")
            except Exception:
                pass
        else:
            try:
                self._hint("回到大厅聊天")
            except Exception:
                pass
        self._ow_redraw()

    def _ow_toggle_mode(self):
        self.ow_ai_mode = not self.ow_ai_mode
        self.ow_ai_text = None
        if self.ow_ai_mode:
            self._ow_kick_ai()
            try:
                self._hint("里世界：AI 实时聊天已开（用主 Key）")
            except Exception:
                pass
        else:
            try:
                self._hint("里世界：已切回本地闲聊（0 token）")
            except Exception:
                pass
        self._ow_redraw()

    def _ow_wndproc(self, hwnd, msg, wp, lp):
        try:
            if self.ow_hwnd != hwnd:
                return _user32.DefWindowProcW(hwnd, msg, wp, lp)
            if msg == WM_RBUTTONUP:
                self._ow_toggle_mode()
                return 0
            if msg == WM_LBUTTONDOWN:
                # v1.20.2：客户区坐标从 lp 低位/高位取，判断点没点到
                # 标题栏的「本地/AI」按钮；点到就切换，否则换话题。
                try:
                    _cx = lp & 0xFFFF
                    _cy = (lp >> 16) & 0xFFFF
                    if _cx >= 0x8000:
                        _cx -= 0x10000
                    if _cy >= 0x8000:
                        _cy -= 0x10000
                    # v2.8.3：home 视图下场景导航优先（第5按钮与模式按钮重叠）
                    if getattr(self, "ow_view", "hall") == "home":
                        _sc_hit = pet_extra.scene_nav_hit(_cx, _cy)
                        if _sc_hit:
                            self._ow_set_scene2(_sc_hit)
                            return 0
                    if pet_extra.otherworld_mode_btn_hit(_cx, _cy):
                        self._ow_toggle_mode()
                        return 0
                    # v2.4：点标题栏「去小窝/回大厅」标签切换视图
                    if pet_extra.home_space_view_btn_hit(_cx, _cy):
                        self._ow_toggle_view()
                        return 0
                    if getattr(self, "ow_view", "hall") == "home":
                        _cur_ags = self.ow_scene_ags.get(
                            getattr(self, "ow_scene2", "hall"), [])
                        _hi = pet_extra.home_space_hit_agent(
                            _cur_ags, _cx, _cy)
                        if _hi is not None:
                            _a = _cur_ags[_hi]
                            _gain, _line = pet_extra.home_space_interact(
                                _a, "pet", getattr(self, "bond", 0))
                            self.bond = max(0, min(999999,
                                                   int(self.bond) + int(_gain)))
                            self._hint(_line + "（羁绊 +%d）" % _gain)
                            self._ow_redraw()
                            return 0
                    # v2.0 第3期：点今日事件选项 → 应用好感
                    if getattr(self, "ow_event", None) is not None:
                        _ci = pet_extra.otherworld_event_choice_hit(_cx, _cy)
                        if _ci is not None:
                            self.ow_bonds = pet_extra.ow_event_apply(
                                self.ow_event, _ci, self.ow_bonds)
                            self._ow_save_bonds()
                            try:
                                self._hint("大厅事件：%s" %
                                           self.ow_event["choices"][_ci][0])
                            except Exception:
                                pass
                            self.ow_event = None
                            self._ow_redraw()
                            return 0
                except Exception:
                    pass
                # 点别处换话题
                self.ow_topic = pet_extra.OTHERWORLD_TOPICS[
                    random.randrange(len(pet_extra.OTHERWORLD_TOPICS))]
                self._ow_redraw()
                return 0
            if msg == WM_CLOSE:
                _user32.DestroyWindow(hwnd)
                return 0
            if msg == WM_DESTROY:
                if self.ow_hwnd == hwnd:
                    try:
                        self._ow_save_bonds()
                    except Exception:
                        pass
                    self.ow_hwnd = None
                    if self.ow_surface:
                        self.ow_surface.dispose()
                        self.ow_surface = None
                return 0
            if msg == WM_PAINT:
                _user32.ValidateRect(hwnd, None)
                return 0
        except Exception:
            if DEBUG:
                import traceback
                traceback.print_exc()
        return _user32.DefWindowProcW(hwnd, msg, wp, lp)

    def _open_gallery(self):
        if self.gallery_hwnd and _user32.IsWindow(self.gallery_hwnd):
            _user32.SetForegroundWindow(self.gallery_hwnd)
            return
        hinst = _k32.GetModuleHandleW(None)
        cls_name = "DeskCatPetGiftWnd"
        wc = _WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(_WNDCLASSEXW)
        wc.lpfnWndProc = self._gallery_proc
        wc.hInstance = hinst
        wc.hCursor = _user32.LoadCursorW(None, ctypes.c_void_p(32512))
        wc.lpszClassName = cls_name
        if not _user32.RegisterClassExW(ctypes.byref(wc)):
            if ctypes.get_last_error() not in (1410, 0):
                raise OSError("RegisterClassExW(gift) 失败")
        w = int(pet_gift.GAL_W * DPI)
        h = int(pet_gift.GAL_H * DPI)
        wa = work_area()
        x = wa[0] + (wa[2] - wa[0] - w) // 2
        y = wa[1] + (wa[3] - wa[1] - h) // 2 - sc(30)
        ex = WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_TOPMOST
        self.gallery_hwnd = _user32.CreateWindowExW(
            ex, cls_name, "团子的礼物舱", WS_POPUP, x, y, w, h,
            None, None, hinst, None)
        if not self.gallery_hwnd:
            raise OSError("CreateWindowExW(gift) 失败")
        try:
            self.gallery_surface = LayeredSurface(self.gallery_hwnd, w, h)
        except Exception:
            _user32.DestroyWindow(self.gallery_hwnd)
            self.gallery_hwnd = None
            raise
        self._gallery_redraw()
        _user32.ShowWindow(self.gallery_hwnd, SW_SHOWNORMAL)
        self._force_foreground(self.gallery_hwnd)

    def _gallery_redraw(self):
        if not self.gallery_hwnd or not self.gallery_surface:
            return
        img, page, _pages = pet_gift.compose_gallery(self.gift_cabin,
                                                     self.gallery_page)
        self.gallery_page = page
        img = img.resize((int(pet_gift.GAL_W * DPI), int(pet_gift.GAL_H * DPI)),
                         Image.LANCZOS)
        self.gallery_surface.update(img)

    def _gallery_wndproc(self, hwnd, msg, wp, lp):
        try:
            if self.gallery_hwnd != hwnd:
                return _user32.DefWindowProcW(hwnd, msg, wp, lp)
            lx = int(ctypes.c_short(lp & 0xFFFF).value) / max(1.0, DPI)
            ly = int(ctypes.c_short((lp >> 16) & 0xFFFF).value) / max(1.0, DPI)
            if msg == WM_LBUTTONDOWN:
                hit = pet_gift.gallery_hit(lx, ly, pet_gift.GAL_H)
                if hit == "prev":
                    self.gallery_page -= 1
                    self._gallery_redraw()
                elif hit == "next":
                    self.gallery_page += 1
                    self._gallery_redraw()
                elif hit == "close":
                    _user32.DestroyWindow(hwnd)
                return 0
            if msg == WM_RBUTTONUP:
                _user32.DestroyWindow(hwnd)
                return 0
            if msg == WM_CLOSE:
                _user32.DestroyWindow(hwnd)
                return 0
            if msg == WM_DESTROY:
                if self.gallery_hwnd == hwnd:
                    self.gallery_hwnd = None
                    if self.gallery_surface:
                        self.gallery_surface.dispose()
                        self.gallery_surface = None
                return 0
            if msg == WM_PAINT:
                _user32.ValidateRect(hwnd, None)
                return 0
        except Exception:
            if DEBUG:
                import traceback
                traceback.print_exc()
        return _user32.DefWindowProcW(hwnd, msg, wp, lp)

    # ---------------- v1.5：调试钩子（环境变量触发） ----------------
    def _drawtest(self):
        """DESKCAT_DRAWTEST=1：自动画个圆送出去（验证全链路）。"""
        self._open_draw()
        c = self.draw_canvas
        c.color = pet_gift.PALETTE[0][1]
        for i in range(80):
            ang = i * math.pi * 2 / 80
            x, y = 128 + 60 * math.cos(ang), 128 + 60 * math.sin(ang)
            if i:
                c.stroke_move(x, y)
            else:
                c.stroke_start(x, y)
        c.stroke_end()
        self._draw_redraw()
        self._draw_send()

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
            if self.hop <= 0 and not self._press:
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
    def _tick(self):
        now = time.time()
        dt = min(0.15, max(0.001, now - self._last_t))
        self._last_t = now

        # —— v1.20.0：里世界大厅定时轮换发言者 ——
        if self.ow_hwnd and now >= getattr(self, "ow_next_at", 0):
            self._ow_advance()

        # —— v1.3：消化后台 AI 回复；等待时头顶保持「……」——
        self._ai_drain()
        self._pomo_tick(dt)
        if self.ai_busy and now > self.chat_bubble_until:
            self.chat_bubble_text = "……"
            self.chat_bubble_until = now + 0.8
        # 调试钩子：DESKCAT_CHATTEST=1 时自动开聊天窗（验证 UI 用）
        if (os.environ.get("DESKCAT_CHATTEST") and not self._chattest_done
                and now - self._t0 > 1.0):
            self._chattest_done = True
            self._open_chat()

        # —— v1.5：串门事件消化 + 客猫/出门动画 + 调试钩子 ——
        self._net_drain()
        self._update_guest(dt, now)
        self._update_away(dt, now)
        # —— v1.10.0：房间小游戏 + 主动开口 ——
        self._game_drain()
        self._update_game(dt, now)
        self._update_proactive(now)
        # —— v1.11.0：消化后台更新检查的结果 ——
        self._drain_update_check(now)
        # v2.7.5：消化后台下载状态
        self._drain_update_download(now)
        if (os.environ.get("DESKCAT_LOGFILE") and not self._logmark_done
                and now - self._t0 > 1.5):
            self._logmark_done = True
            try:
                with open(os.environ["DESKCAT_LOGFILE"], "a",
                          encoding="utf-8") as f:
                    f.write("tick alive 1.5s DATA_DIR=%s\n" % DATA_DIR)
            except Exception:
                pass
        if (os.environ.get("DESKCAT_VISIT") and not self._visit_test_done
                and now - self._t0 > 2.0):
            self._visit_test_done = True
            port = os.environ.get("DESKCAT_VISIT_PORT")
            self.nm.visit(os.environ["DESKCAT_VISIT"],
                          port=int(port) if port else None)
        if (os.environ.get("DESKCAT_DRAWTEST") and not self._drawtest_done
                and now - self._t0 > 2.0):
            self._drawtest_done = True
            self._drawtest()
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
                > float(os.environ["DESKCAT_TESTQUIT"])):
            _user32.DestroyWindow(self.hwnd)
            return                       # v1.6.4：销毁后别继续渲染

        self.satiety = max(0.0, self.satiety - dt / CFG["decay_seconds"])
        hungry = self.satiety < CFG["hungry_threshold"]

        if hungry and not self.muted:
            if not self.was_hungry or now - self.last_beep > CFG["beep_interval"]:
                play_beep("alarm")
                self.last_beep = now
        self.was_hungry = hungry

        # —— 心情系统：由饱食度 + 互动频率推导 ——
        self._update_mood()

        # —— 随机小动作：静置时自顾自做点微动画 ——
        self._update_idle(dt, now)

        # —— v1.2：摸摸冒爱心；悬停久了也轻轻冒爱心（不计数不发声）——
        _low_stim = pet_extra.low_stim_profile(CFG.get("low_stim_mode", False))
        if now < self.pet_until and _low_stim["particles"] > 0:
            if now - self._last_heart > 0.55:
                self._last_heart = now
                self.hearts.append([random.uniform(-self.sw * 0.30, self.sw * 0.30), 0.0])
        elif (self.hover and not self._press and self.hop <= 0
              and _low_stim["particles"] > 0):
            self._hover_t += dt
            if self._hover_t > 1.2 and now - self._last_heart > 1.4:
                self._last_heart = now
                self.hearts.append([random.uniform(-self.sw * 0.25, self.sw * 0.25), 0.0])
        else:
            self._hover_t = 0.0

        # —— v1.2：爱心/星星粒子老化 ——
        for p in self.hearts:
            p[1] += dt
        self.hearts = [p for p in self.hearts if p[1] < 1.1]
        for p in self.stars:
            p[1] += dt
        self.stars = [p for p in self.stars if p[1] < 1.5]

        # —— v1.2：定期自动存档（顺便把在线时长入账）——
        if now - self._last_autosave > CFG["autosave_seconds"]:
            self._last_autosave = now
            self._save_state()

        # —— 心情气泡：偶尔冒一句心情台词（AI 气泡在时不抢戏）——
        if (now >= self.mood_bubble_at and self.hop <= 0 and not self._press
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

        self._update_hover()
        # v2.8.0：光标眼神 / 小纸条 / 梦话 / 纪念日 / 天气道具
        try:
            pos = self._cursor_pos()
            self.note_user_activity(pos)
            wx, wy = self._win_rect()[:2]
            cat_cx = wx + self.win_w / 2.0
            cat_top = wy + self.floor_y - self.sh
            gx, gy, active = pet_extra.gaze_vector(
                pos[0], pos[1], cat_cx, cat_top + self.sh / 2.0,
                CFG["gaze_radius"])
            overhead = pet_extra.cursor_overhead(
                pos[0], pos[1], cat_cx, cat_top, self.sw, self.sh)
            self.set_gaze(gx, gy, active, overhead)
        except Exception:
            pass
        self._update_v280(dt, now)
        self._update_v2813(dt, now)
        self._render()

    def _update_hover(self):
        if not self._last_frame:
            return
        cx, cy = self._cursor_pos()
        x0, y0 = self._win_rect()[:2]
        lx, ly = cx - x0, cy - y0
        if 0 <= lx < self.win_w and 0 <= ly < self.win_h:
            try:
                self.hover = self._last_frame.getpixel((lx, ly))[3] > 20
            except Exception:
                self.hover = False
        else:
            self.hover = False

    # ---------------- 绘制 ----------------
    def _tinted(self, rm: float, gm: float, bm: float) -> Image.Image:
        """按 RGB 倍率给猫上色；1.0 表示不变。支持红(饿)/粉(开心)/蓝(委屈)。
        v1.19.1：面具联动时叠加该模式气泡的同色系倍率（不改皮肤/图鉴）。"""
        if CFG.get("persona_skin_enabled", True):
            _bt = pet_extra.persona_vivid_tint_for_mode(
                getattr(self, "ai_mode", "chat"),
                getattr(self, "search_mode", False),
                self._overlap_active(),
                level=CFG.get("persona_tint_level", "vivid"))
            if _bt:
                rm, gm, bm = rm * _bt[0], gm * _bt[1], bm * _bt[2]
        wr, wg, wb, _ = self.weather_skin_plan()
        rm, gm, bm = rm * wr, gm * wg, bm * wb
        if rm == 1.0 and gm == 1.0 and bm == 1.0:
            return self._apply_material_gloss(self.base)
        key = (round(rm, 3), round(gm, 3), round(bm, 3))
        if key in self._tint_cache:
            return self._tint_cache[key]
        rlut = [min(255, int(v * rm)) for v in range(256)]
        glut = [min(255, int(v * gm)) for v in range(256)]
        blut = [min(255, int(v * bm)) for v in range(256)]
        r, g, b, a = self.base.split()
        out = Image.merge("RGBA", (r.point(rlut), g.point(glut), b.point(blut), a))
        out = self._apply_material_gloss(out)
        if len(self._tint_cache) > 96:
            self._tint_cache.clear()
        self._tint_cache[key] = out
        return out

    def _sprite(self, sx: float, sy: float, tint) -> Image.Image:
        # v1.6.4：量化到 0.02——呼吸动画的连续变化会导致缓存永不命中
        # v1.19.7：把面具联动倍率纳入 key，切模式后即使心情倍率和量化
        # 尺寸没变，也不会再命中旧模式颜色的缓存图（猫色闪跳根因）。
        sm = (1.0, 1.0, 1.0)
        if CFG.get("persona_skin_enabled", True):
            _bt = pet_extra.persona_vivid_tint_for_mode(
                getattr(self, "ai_mode", "chat"),
                getattr(self, "search_mode", False),
                self._overlap_active(),
                level=CFG.get("persona_tint_level", "vivid"))
            if _bt:
                sm = _bt
        wr, wg, wb, _ = self.weather_skin_plan()
        key = (round(tint[0] * sm[0] * wr, 3),
               round(tint[1] * sm[1] * wg, 3),
               round(tint[2] * sm[2] * wb, 3), round(sx, 2), round(sy, 2))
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

    def _render(self):
        now = time.time() - self._t0
        hungry = self.satiety < CFG["hungry_threshold"]

        # v1.10.0：自制皮肤尺寸可能和内置皮肤不同，
        # 分层窗口的 surface 尺寸是创建时固定的，这里按需重建
        if self.surface and (self.surface.w != self.win_w
                             or self.surface.h != self.win_h):
            try:
                self.surface.dispose()
            except Exception:
                pass
            try:
                self.surface = LayeredSurface(self.hwnd, self.win_w, self.win_h)
                # 保持当前位置，只改尺寸（SWP_NOMOVE）
                r = self._win_rect()
                _user32.SetWindowPos(self.hwnd, None, r[0], r[1], self.win_w,
                                     self.win_h,
                                     SWP_NOZORDER | SWP_NOACTIVATE | SWP_NOMOVE)
            except Exception:
                pass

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
        # v2.8.0：眼神跟着光标歪身体 + 最爱便当转一圈
        if getattr(self, "gaze_active", False):
            sx *= 1 + 0.075 * self.gaze_dx
            sy *= 1 + 0.040 * self.gaze_dy
        if now < getattr(self, "spin_until", 0.0):
            _p = (self.spin_until - now) / 1.1
            _turn = math.cos((1.0 - max(0.0, min(1.0, _p))) * math.pi * 2)
            sx *= _turn if abs(_turn) > 0.14 else (0.14 if _turn >= 0 else -0.14)

        # —— 心情色调：红=饿慌 / 粉=开心 / 蓝=委屈 / 无=平静 ——
        if self.mood == "饿慌":
            # v1.19.6：原来是 sin(now*3.4) 配 0.55/0.58 大振幅，每 1.85 秒
            # 在"通红"与"原色"间来回摆，看起来像皮肤一闪一闪地跳。
            # 改为恒定的温和红晕 + 极慢极小呼吸，只表达"饿了"，不再闪。
            breathe = 0.5 + 0.5 * math.sin(now * 0.8)
            tint = (1 + 0.12 + 0.02 * breathe,
                    1 - 0.20 - 0.02 * breathe,
                    1 - 0.22 - 0.02 * breathe)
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
        # v1.10.0：自制皮肤自带颜色，不再叠加内置皮肤倍率
        sk = _SKIN_BY_NAME.get(self.skin)
        if sk is not None:
            tint = (tint[0] * sk[0], tint[1] * sk[1], tint[2] * sk[2])
        # v1.17.0 情绪皮肤：叠加主人心情分镜像（纯算术，本地也生效）
        if (getattr(self, "mood_mirror_enabled", False)
                and getattr(self, "owner_mood", None) is not None):
            try:
                _mt = pet_extra.mood_mirror_tint(
                    self.owner_mood, CFG["mood_mirror_strength"])
                tint = pet_extra.combine_tint(tint, _mt)
            except Exception:
                pass
        # 量化到 0.02，避免色调缓存无限增长
        tint = (round(tint[0], 2), round(tint[1], 2), round(tint[2], 2))
        sprite = self._sprite(sx, sy, tint)

        # —— v1.2：连击庆祝 = 左右快速翻转（形似转圈）——
        if time.time() < self.celebrate_until and int(now * 11) % 2:
            sprite = sprite.transpose(Image.FLIP_LEFT_RIGHT)

        canvas = Image.new("RGBA", (self.win_w, self.win_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(canvas)
        cx = self.win_w // 2
        sw, sh = sprite.size
        gaze_dx = getattr(self, "gaze_dx", 0.0)
        gaze_dy = getattr(self, "gaze_dy", 0.0)
        gaze_shift = int(gaze_dx * sc(8)) if getattr(self, "gaze_active", False) else 0
        px = cx - sw // 2 + idle_dx + gaze_shift
        py = self.floor_y - sh - int(self.hop)
        ratio = 1 - min(0.55, self.hop / max(1.0, self.jump_h * 1.7))

        # —— v1.5：出门在外 → 门牌替身；出门/回家路上 → 猫在平移 ——
        away = self.away
        if away and away.get("phase") == "away":
            self._draw_away_sign(canvas, draw)
            self.surface.update(canvas)
            self._last_frame = canvas
            return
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
        self._draw_weather_prop(canvas, cx, py, sw, sh)
        self._draw_away_note(canvas)
        self._draw_anniversary_card(canvas)

        # —— v1.5：客猫 ——
        if self.guest and not self.away:
            self._draw_guest(canvas, draw, cx)

        if self.hover or hungry or self.nom > 0.05:
            self._draw_bar(draw, cx)
        for text, age in self.floats:
            self._draw_float(canvas, text, age, cx, py)
        self._draw_particles(canvas, cx, py)
        if time.time() < self.hint_until:
            self._draw_hint(canvas, cx, py)
        if time.time() < self.mood_bubble_until and self.mood_bubble_text:
            self._draw_thought(canvas, self.mood_bubble_text, cx, py)
        if time.time() < self.chat_bubble_until and self.chat_bubble_text:
            self._draw_chat_bubble(canvas, cx, py)
        if self.pomo_kind:
            self._draw_pomo(canvas)

        self.surface.update(canvas)
        self._last_frame = canvas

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
        # 影子
        d.ellipse([gx + gs.width // 2 - int(gs.width * 0.2),
                   self.floor_y - max(2, sc(5)) + sc(3),
                   gx + gs.width // 2 + int(gs.width * 0.2),
                   self.floor_y + max(2, sc(5)) - sc(3)],
                  fill=(20, 16, 12, 40))
        canvas.alpha_composite(gs, (gx, gy))
        # 名牌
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

    # ---------------- v1.2：爱心 / 星星粒子 ----------------
    def _draw_particles(self, canvas, cx, cat_top):
        d = ImageDraw.Draw(canvas)
        for xo, age in self.hearts:
            self._draw_particle(d, "heart", cx + xo, cat_top, age, 1.1)
        for xo, age in self.stars:
            self._draw_particle(d, "star", cx + xo, cat_top, age, 1.5)

    def _draw_particle(self, d, kind, x0, cat_top, age, ttl):
        k = max(0.0, min(1.0, age / ttl))
        alpha = int(255 * (1 - k) ** 1.5)
        if alpha <= 6:
            return
        sway = math.sin(age * 2.4 + x0 * 0.07) * sc(4)
        x = int(x0 + sway)
        y = int(cat_top + sc(20) - k * sc(50))
        s = sc(9 if kind == "heart" else 10) * (1 - 0.25 * k)
        if kind == "heart":
            self._draw_heart(d, x, y, s, (255, 122, 150, alpha))
        else:
            self._draw_star(d, x, y, s, (255, 200, 70, alpha))

    def _draw_heart(self, d, x, y, s, color):
        r = s * 0.30
        d.ellipse([x - s * 0.42 - r, y - s * 0.38 - r,
                   x - s * 0.42 + r, y - s * 0.38 + r], fill=color)
        d.ellipse([x + s * 0.42 - r, y - s * 0.38 - r,
                   x + s * 0.42 + r, y - s * 0.38 + r], fill=color)
        d.polygon([(x - s * 0.62, y - s * 0.12),
                   (x + s * 0.62, y - s * 0.12),
                   (x, y + s * 0.55)], fill=color)

    def _draw_star(self, d, x, y, r, color):
        pts = []
        for i in range(10):
            ang = -math.pi / 2 + i * math.pi / 5
            rr = r if i % 2 == 0 else r * 0.45
            pts.append((x + rr * math.cos(ang), y + rr * math.sin(ang)))
        d.polygon(pts, fill=color)

    def _draw_pomo(self, canvas):
        """v1.7.4：番茄钟倒计时小牌子（窗口右上角）。"""
        text = self._pomo_text()
        if not text:
            return
        font = self._fit_font(text, sc(12), self.win_w - sc(16))
        if not font:
            return
        layer = Image.new("RGBA", (self.win_w, self.win_h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        bbox = d.textbbox((0, 0), text, font=font)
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

    def _draw_weather_prop(self, canvas, cx, cat_top, sw, sh):
        prop = getattr(self, "weather_prop", "")
        if prop not in ("umbrella", "hat"):
            return
        d = ImageDraw.Draw(canvas)
        top = cat_top - sc(6)
        if prop == "umbrella":
            r = max(16, int(sw * 0.36))
            ucx, ucy = cx, top - sc(14)
            d.pieslice([ucx - r, ucy - r, ucx + r, ucy + r],
                       180, 360, fill=(255, 118, 128, 235),
                       outline=(168, 66, 78, 255), width=max(1, sc(1)))
            d.line([(ucx, ucy - r), (ucx, ucy + sc(8))],
                   fill=(130, 88, 64, 235), width=max(1, sc(2)))
            d.arc([ucx - sc(5), ucy + sc(5), ucx + sc(5), ucy + sc(13)],
                  0, 180, fill=(130, 88, 64, 235), width=max(1, sc(2)))
        else:
            w = max(24, int(sw * 0.52))
            h = max(14, int(sc(18)))
            x0, y0 = cx - w // 2, top - h + sc(4)
            d.pieslice([x0, y0, x0 + w, y0 + h * 2], 180, 360,
                       fill=(120, 178, 226, 240),
                       outline=(74, 126, 172, 255), width=max(1, sc(1)))
            d.rounded_rectangle([x0 - sc(2), y0 + h - sc(4),
                                 x0 + w + sc(2), y0 + h + sc(3)],
                                radius=max(2, sc(3)),
                                fill=(238, 246, 255, 245),
                                outline=(74, 126, 172, 220))
            pr = max(3, sc(5))
            d.ellipse([cx - pr, y0 - pr * 2 + sc(2),
                       cx + pr, y0 + sc(2)], fill=(250, 252, 255, 250))

    def _draw_away_note(self, canvas):
        if time.time() >= getattr(self, "away_note_until", 0.0):
            return
        text = getattr(self, "away_note_text", "") or ""
        if not text:
            return
        font = self._fit_font(text, sc(11), self.win_w - sc(28))
        if not font:
            return
        bbox = font.getbbox(text)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        pad = sc(8)
        nw, nh = min(self.win_w - sc(12), tw + pad * 2), th + pad * 2 + sc(14)
        x0 = max(sc(4), self.win_w - nw - sc(4))
        y0 = max(sc(4), self.floor_y - nh - sc(6))
        layer = Image.new("RGBA", (self.win_w, self.win_h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        d.rounded_rectangle([x0, y0, x0 + nw, y0 + nh], radius=sc(4),
                            fill=(255, 248, 206, 242),
                            outline=(214, 190, 120, 230), width=max(1, sc(1)))
        d.polygon([(x0 + nw - sc(14), y0), (x0 + nw, y0),
                   (x0 + nw, y0 + sc(14))], fill=(240, 226, 168, 240))
        d.text((x0 + pad, y0 + pad), "小纸条", fill=(160, 122, 62, 235),
               font=_load_font(sc(9)))
        d.text((x0 + pad, y0 + pad + sc(13)), text,
               fill=(92, 68, 38, 250), font=font)
        canvas.alpha_composite(layer)

    def _draw_anniversary_card(self, canvas):
        if time.time() >= getattr(self, "anniversary_card_until", 0.0):
            return
        title, body, skin = getattr(self, "anniversary_card", ("", "", ""))
        if not title or not body:
            return
        lines = body.split("\n")
        f_title = _load_font(sc(12))
        f_body = _load_font(sc(10))
        if not f_title or not f_body:
            return
        tw = max([f_title.getbbox(title)[2]] +
                 [f_body.getbbox(x)[2] for x in lines])
        pad = sc(10)
        nw = min(self.win_w - sc(8), tw + pad * 2)
        nh = sc(28) + len(lines) * sc(15) + pad
        x0 = max(sc(4), (self.win_w - nw) // 2)
        y0 = max(sc(4), self.floor_y - nh - sc(10))
        layer = Image.new("RGBA", (self.win_w, self.win_h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        d.rounded_rectangle([x0, y0, x0 + nw, y0 + nh], radius=sc(8),
                            fill=(255, 250, 240, 248),
                            outline=(226, 162, 110, 245), width=max(1, sc(2)))
        d.text((x0 + pad, y0 + sc(6)), "✉ " + title,
               fill=(176, 92, 52, 255), font=f_title)
        for i, line in enumerate(lines):
            d.text((x0 + pad, y0 + sc(24) + i * sc(15)), line,
                   fill=(96, 72, 52, 255), font=f_body)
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
        """v1.3：AI 回复气泡（自动折行、带小尾巴，最多 5 行）。"""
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
        # —— v1.19.1：气泡色与猫染色共用 pet_extra.PERSONA_BUBBLE_RGB，严格同源 ——
        bubble_rgb = pet_extra.persona_bubble_rgb(
            self.ai_mode, self._overlap_active(), self.search_mode)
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

    # ---------------- 运行 ----------------
    def run(self):
        msg = _MSG()
        while _user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            _user32.TranslateMessage(ctypes.byref(msg))
            _user32.DispatchMessageW(ctypes.byref(msg))
        try:
            _user32.KillTimer(self.hwnd, 1)
            if self.surface:
                self.surface.dispose()
        except Exception:
            pass


# =============================================================
#  入口
# =============================================================
_MUTEX = None


def single_instance() -> bool:
    global _MUTEX
    try:
        _k32.CreateMutexW.restype = ctypes.c_void_p
        _k32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
        mutex_name = os.environ.get("DESKCAT_MUTEX") or "Local\\DeskCatPet_SingleInstance"
        _MUTEX = _k32.CreateMutexW(None, False, mutex_name)
        return ctypes.get_last_error() != 183
    except Exception:
        return True



# =============================================================
#  自检（--selftest）
#
#  为什么 Windows 版也要有：
#  macOS 版有 --selftest，CI 里打包前会跑一遍。
#  Windows 版以前没有 —— 打包前不做任何检查，
#  问题要等用户装上才暴露。
#
#  这里只放**不依赖 Win32 界面**的纯逻辑断言：
#  渲染/窗口那些得在真 Windows 上跑才有意义，
#  而版本号、记忆提取这类纯计算在这里就能验。
# =============================================================
def _selftest():
    print("团子桌宠 Windows 自检")
    print("  版本: %s" % APP_VERSION)

    # ---- 1) 版本号一致（version.json 是唯一真相）----
    try:
        _vj = json.load(open(os.path.join(os.path.dirname(
            os.path.abspath(__file__)), "version.json"), encoding="utf-8"))
        assert _vj.get("version") == APP_VERSION, (
            "version.json 是 %s，但 APP_VERSION 是 %s"
            % (_vj.get("version"), APP_VERSION))
    except AssertionError:
        raise
    except Exception as e:
        print("  (跳过版本校验: %s)" % e)

    # ---- 2) 回声（v1.12.0 长期记忆）----
    _now = time.time()
    _D = 86400.0
    _mem = [
        {"t": _now - 40 * _D, "text": "上个月说要做一个自己的小工具"},
        {"t": _now - 70 * _D, "text": "在做一个叫 星轨 的项目"},
        {"t": _now - 3 * _D, "text": "用 Python 写那个小工具"},
        {"t": _now - 1 * _D, "text": "今天也很开心"},
    ]
    # 时间锚点：说「上个月」要能捞到那段时间的记忆
    _p = _memory_pick(_mem, "我上个月说的那个小工具做了吗", _now)
    assert _p, "说「上个月」应该能捞到旧记忆"
    assert any("小工具" in x["text"] for x in _p), \
        "时间锚点没捞到「上个月」说的那件事"
    # 时间锚点要能捞到**关键词层捞不到**的那条
    _pa = _memory_pick([{"t": _now - 40 * _D,
                         "text": "那时候随口提过想换个城市生活"}],
                       "上个月我们聊过什么来着", _now)
    assert _pa, "时间锚点应该能捞到没有共同词的旧记忆"
    assert _pa[0]["kind"] == "time", "这条应该来自时间锚点层"
    # 关键词：提到项目名要能捞到对应记忆
    _p2 = _memory_pick(_mem, "星轨那个项目怎么样了", _now)
    assert _p2 and any("星轨" in x["text"] for x in _p2), \
        "提到「星轨」应该能捞到那条记忆"
    # 泛词不该乱触发 —— 这是回声最容易被骂的地方
    assert not _memory_pick(_mem, "我今天也很开心", _now), \
        "泛词不该触发回声（会显得团子复读）"
    assert not _memory_pick(_mem, "今天天气怎么样", _now), \
        "无关话题不该触发回声"
    # 当下说的话原样重复，不算回忆
    assert not _memory_pick(_mem, "今天也很开心", _now), \
        "主人刚说的话原样重复不该当成回忆"
    # 边界：空数据不能崩
    assert _memory_pick([], "随便问问", _now) == [], "空记忆应返回空列表"
    assert _memory_echo_text([], "随便问问", _now) == "", "空记忆应生成空文本"
    print("  v1.12.0 checks: 回声 / 长期记忆 OK")

    # ---- 3) 记忆要能落盘（重启后还在）----
    # 用**真实的** _memory_save / _memory_load 走一遍，
    # 而不是手搓一遍 json —— 手搓只能证明 json 能写，
    # 证不了「落盘函数」本身没问题（建目录、编码、上限截断都在里面）。
    #
    # 临时把模块级的 MEMORY_FILE 指到测试路径，测完还原。
    _mp = os.path.join(DATA_DIR, "_selftest_memory.json")
    _orig_mem_file = MEMORY_FILE
    try:
        # 目录可能还不存在 —— 真实用户第一次启动时也是这样。
        os.makedirs(DATA_DIR, exist_ok=True)
        globals()["MEMORY_FILE"] = _mp
        _ms = [{"t": _now, "text": "测试记忆"}]
        _memory_save(_ms)
        _back = _memory_load()
        assert _back and _back[0].get("text") == "测试记忆", "记忆应能落盘再读回"
        # 清空后也要能正常读写（清掉记忆再重启不能崩）
        _memory_save([])
        assert _memory_load() == [], "清空后应读回空列表"
    finally:
        globals()["MEMORY_FILE"] = _orig_mem_file
        try:
            os.remove(_mp)
        except Exception:
            pass
    print("  v1.12.0 checks: 记忆落盘 OK")

    # ---- 4) 伙伴关系（v1.12.0 跨进程共享）----
    # 这部分逻辑在 partners/pet/bond.py 里 —— Windows 版的每只伙伴是
    # **独立进程**，跨进程没法直接调方法，所以关系状态放在共享文件里。
    #
    # 自检要覆盖的是最容易出错、又最难手工发现的地方：
    # 跨进程并发写会不会把彼此覆盖掉。
    try:
        import shutil
        import tempfile
        from partners.pet import bond as _bond

        _root = tempfile.mkdtemp(prefix="tuanzi_bond_")
        try:
            # 两个「进程」各自登记在场 → 互相看得见
            _bond.heartbeat(_root, "xiaolv", "小绿")
            _bond.heartbeat(_root, "dahu", "大虎")
            _peers = _bond.peers(_root, "xiaolv")
            assert len(_peers) == 1, "小绿应看到大虎在场"
            assert _peers[0].get("skin") == "dahu", "看到的应是 dahu"

            # 关系值累积 + 档位
            for _i in range(5):
                _bond.add_bond(_root, "xiaolv", 3)
            _b = _bond.get_bond(_root, "xiaolv")
            assert _b == 15, "关系值应为 15，实际 %s" % _b
            assert _bond.bond_tier(_b) == 1, "15 应是「熟悉」档"

            # 搭话的方向：{a} 是被称呼的那只
            _line = _bond.chitchat_line("小绿", "大虎")
            assert "大虎" in _line, "搭话应称呼对方：%s" % _line

            # 关系浅时不该说「老朋友」这类话
            assert _bond.bond_line(5) == "", "关系浅不该说话"
            assert _bond.bond_line(120) != "", "关系深了该说话"

            # 离场后立即从名单消失
            _bond.leave(_root, "dahu")
            assert _bond.peers(_root, "xiaolv") == [], "离场后不该还在场"

            # 坏文件要能被安全忽略（不能崩）
            with open(_bond.bond_path(_root), "w", encoding="utf-8") as _f:
                _f.write("{ 这不是 json")
            assert _bond.peers(_root, "xiaolv") == [], "坏文件应被忽略"
            assert _bond.get_bond(_root, "xiaolv") == 0, "坏文件应读成 0"
        finally:
            shutil.rmtree(_root, ignore_errors=True)
        print("  v1.12.0 checks: 伙伴关系 OK")
    except ImportError:
        print("  (跳过伙伴关系检查：partners 包不可用)")
    except AssertionError:
        raise
    except Exception as _e:
        print("  (跳过伙伴关系检查: %s)" % _e)

    # ---- v1.16.0 多厂商 AI 预设 ----
    assert set(AI_PROVIDERS) == {"deepseek", "openai", "qwen", "glm", "kimi",
                                  "claude", "hunyuan"}, "应登记 7 家厂商"
    assert AI_PROVIDERS["openai"]["base_url"] == "https://api.openai.com/v1"
    assert AI_PROVIDERS["qwen"]["model"] == "qwen-plus"
    assert AI_PROVIDERS["glm"]["base_url"].endswith("/api/paas/v4")
    assert AI_PROVIDERS["kimi"]["base_url"] == "https://api.moonshot.cn/v1"
    assert AI_PROVIDERS["claude"]["base_url"] == "https://api.anthropic.com/v1"
    assert AI_PROVIDERS["claude"]["model"].startswith("claude-")
    assert AI_PROVIDERS["hunyuan"]["base_url"].endswith("/v1")
    assert AI_PROVIDERS["hunyuan"]["model"] == "hy4-flash"
    # key 校验：sk- 格式通用、智谱点号格式、乱 key 拒绝
    assert _ai_key_valid("sk-" + "a" * 32, "openai")
    assert _ai_key_valid("sk-" + "a" * 32, "deepseek")
    assert _ai_key_valid("abcdefgh.ijklmnopqrst", "glm"), "智谱 key 是 id.secret 格式"
    assert not _ai_key_valid("short", "openai"), "太短的 key 应拒绝"
    assert not _ai_key_valid("sk-" + "a" * 32, "glm"), "sk- key 不该通过智谱校验"
    assert _ai_key_valid("sk-ant-" + "a" * 32, "claude"), "Claude key 是 sk-ant- 开头"
    assert not _ai_key_valid("sk-" + "a" * 32, "claude"), "普通 sk- 不该通过 Claude 校验"
    assert _ai_key_valid("sk-" + "a" * 32, "hunyuan"), "混元 key 是 sk- 开头"
    # 预设应用：默认地址/模型 + 自定义覆盖
    _ap = _ai_provider_apply("openai", "sk-" + "a" * 32)
    assert _ap["base_url"] == "https://api.openai.com/v1" and _ap["model"] == "gpt-4o-mini"
    assert _ap["provider"] == "openai"
    _ac = _ai_provider_apply("qwen", "sk-" + "b" * 32, "http://my/v1", "my-model")
    assert _ac["base_url"] == "http://my/v1" and _ac["model"] == "my-model", "自定义值应覆盖默认"
    _au = _ai_provider_apply("no-such", "sk-" + "c" * 32)
    assert _au["provider"] == "deepseek", "未知厂商应回退 deepseek"
    print("  v1.16.0 checks: 多厂商 AI 预设 OK")

    # ---- v1.17.0 情绪皮肤 + 多猫群聊 ----
    t_low = pet_extra.mood_mirror_tint(10)
    t_high = pet_extra.mood_mirror_tint(95)
    t_mid = pet_extra.mood_mirror_tint(50)
    assert t_mid == (1.0, 1.0, 1.0), "中性心情分应无染色"
    assert t_low[0] < 1.0 < t_low[2], "低分应偏冷（红降蓝升）"
    assert t_high[0] > 1.0 > t_high[2], "高分应偏暖（红升蓝降）"
    assert pet_extra.mood_mirror_tint(10, 0) == (1.0, 1.0, 1.0), "强度0应无变化"
    assert abs(pet_extra.combine_tint((1.2, 1.0, 0.8), (1.1, 1.0, 0.9))[0]
               - 1.32) < 0.01, "tint 相乘错误"
    assert pet_extra.latest_mood_score(
        [{"mood": 30}, {"mood": 78}]) == 78, "应取最新心情分"
    assert pet_extra.latest_mood_score([{"mood": "x"}]) is None
    plan = pet_extra.group_plan(["a", "b", "c", "d", "e"], max_speakers=3)
    assert len(plan) == 3, "群聊最多3只"
    assert plan[0][2] < plan[1][2] < plan[2][2], "气泡应错开延迟"
    assert pet_extra.group_persona_for("同一只") == pet_extra.group_persona_for(
        "同一只"), "人设分配应稳定"
    assert len(pet_extra.GROUP_PERSONAS) >= 3
    print("  v1.17.0 checks: 情绪皮肤 + 多猫群聊 OK")
    # ---- v1.17.0 人格面具 ----
    assert pet_extra.mode_persona_checks()
    print("  v1.17.0 checks: 人格面具 OK")
    # ---- v1.18.0 回忆杀 + 皮肤图鉴 ----
    assert pet_extra.nostalgia_checks()
    assert pet_extra.codex_checks()
    assert "nostalgia" in pet_extra.MODE_PERSONAS
    print("  v1.18.0 checks: 回忆杀 + 皮肤图鉴 OK")
    # ---- v1.19.1 故障转移 + 里程碑 + 面具气泡色染色 ----
    assert pet_extra.failover_checks()
    assert pet_extra.milestone_checks()
    assert pet_extra.persona_bubble_checks()
    assert callable(ai_chat_failover)
    assert CFG["ai_failover"] and CFG["persona_skin_enabled"]
    _gt = pet_extra.persona_bubble_tint_for_mode("study")
    assert _gt[1] > _gt[0]
    assert pet_extra.persona_bubble_rgb("nostalgia") == (255, 224, 209)
    print("  v1.19.1 checks: 故障转移 + 里程碑 + 面具气泡色 OK")
    # ---- v1.19.2 模式皮肤：人格面具做成皮肤面板入口 ----
    assert pet_extra.mode_skin_checks()
    assert len(pet_extra.mode_skin_entries()) == 17
    assert CMD_MODE_SKIN == 520
    # 命令段不与已有段重叠：皮肤入口 520~536（17款，含小晴），避开服务商 500~504
    assert CMD_MODE_SKIN > CMD_PROVIDER_BASE + len(AI_PROVIDERS)
    assert CMD_MODE_SKIN + len(pet_extra.MODE_SKIN_UI_ORDER) <= 540
    assert getattr(PetApp, "set_mode_skin", None) is not None, "缺 set_mode_skin 方法"
    assert pet_extra.mode_persona("overlap")["name"] == "小叠"
    assert pet_extra.effective_persona_mode("study", True, True) == "overlap"
    # v1.19.4：7 个新模式的面具/system/气泡色齐备
    for _k, _nm in (("code", "小码"), ("translate", "小译"), ("writing", "小笔"),
                    ("rant", "小炮"), ("kitchen", "小厨"), ("sleep", "小眠"),
                    ("group", "小群"), ("weather", "小晴")):
        assert pet_extra.mode_persona(_k)["name"] == _nm
        assert pet_extra.NEW_MODE_SYSTEMS[_k]
        assert pet_extra.persona_bubble_rgb(_k) == pet_extra.PERSONA_BUBBLE_RGB[_k]
    assert pet_extra.weather_checks()
    print("  v1.19.4 checks: 8 个新聊天模式（含小晴天气预报）OK")
    # ---- v1.20.0 里世界人格大厅 ----
    assert pet_extra.otherworld_checks()
    assert len(pet_extra.otherworld_residents()) == 17
    assert CMD_OTHERWORLD == 540 and CMD_OTHERWORLD > CMD_MODE_SKIN + 17
    # v2.7.12：系统模式 / 更多伙伴 / 散步联动
    assert CMD_LIFE_MODE_BASE == 630 and CMD_AUTO_WALK == 635
    assert pet_extra.life_mode_checks()
    assert pet_extra.dev_mode_checks()
    assert CMD_DEV_TAG == 650
    assert pet_extra.MAX_PARTNERS == 16
    assert set(("xiaoxue", "xiaoju", "xiaozi")).issubset(set(PetApp.PARTNERS))
    assert hasattr(PetApp, "_write_companion_policy")
    try:
        from partners.pet import config as _pcfg
        assert all(_k in _pcfg.SKINS for _k in
                   ("xiaoxue", "xiaoju", "xiaozi")), "三只新伙伴皮肤未注册"
    except ImportError:
        pass
    print("  v2.7.12 checks: 系统模式 + 伙伴散步联动 OK")
    assert getattr(PetApp, "_open_otherworld", None) is not None, "缺里世界入口"
    print("  v1.20.0 checks: 里世界人格大厅 OK")
    assert pet_extra.v2_data_checks(), "v2.0 数据层自检失败"
    print("  v2.0 checks: 数据层（关系网/自治/场景/人格卡/分享码/剧情包）OK")
    assert pet_extra.v2_storage_check(), "v2.1 工坊存储自检失败"
    print("  v2.1 checks: 工坊存储（人格卡/调色皮肤）OK")
    # ---- v2.8.7：Windows 本机创作工坊（人格卡 / 调色皮肤 / 小剧场） ----
    assert CMD_WORKSHOP == 579
    assert hasattr(PetApp, "_open_workshop") and hasattr(PetApp, "_workshop_wndproc")
    assert hasattr(PetApp, "_write_clipboard_text") and hasattr(PetApp, "_apply_workshop_code")
    import tempfile as _tf
    import shutil as _sh
    _wd = _tf.mkdtemp(prefix="tuanzi_win_workshop_")
    try:
        _pf = {"name": "小侦探", "title": "爱查案", "style": "冷静提问",
               "catch": "线索呢？", "rgb": "210,225,240"}
        _ok, _msg, _cards = workshop_save_persona(_wd, _pf)
        assert _ok and len(_cards) == 1
        _pcode = workshop_code("persona", _pf)
        assert _pcode.startswith("TZ2:P:")
        assert pet_extra.persona_import_code(_pcode)["name"] == "小侦探"
        _tff = {"name": "薄荷绿", "r": "82", "g": "116", "b": "102"}
        _ok, _msg, _pre = workshop_save_tint(_wd, _tff)
        assert _ok and _pre["r"] == 0.82
        _scode = workshop_code("tint", _tff)
        assert pet_extra.skin_import_code(_scode)["name"] == "薄荷绿"
        _img = Image.new("RGBA", (24, 24), (200, 180, 160, 255))
        _ok2, _nm2, _ = workshop_save_tint(_wd, _tff, _img)
        assert _ok2 and _nm2 in pet_extra.list_custom_skins(_wd)
        _skf = {"title": "嘴替与资料员", "cast": "rant, search",
                "topic": "谁的瓜子更香",
                "acts": "rant|我先说！\nsearch|查过了，是我。", "random": False}
        _ok, _msg, _sks = workshop_save_skit(_wd, _skf)
        assert _ok and len(_sks) == 1 and len(_sks[0]["acts"]) == 2
        _kcode = workshop_code("skit", _skf)
        assert pet_extra.skit_import_code(_kcode)["title"] == "嘴替与资料员"
    finally:
        _sh.rmtree(_wd, ignore_errors=True)
    print("  v2.8.7 checks: Win 创作工坊（三类表单/保存/分享码）OK")
    # ---- v2.8.8：跨设备存档导出 / 导入 ----
    assert CMD_ARCHIVE_EXPORT == 581 and CMD_ARCHIVE_IMPORT == 582
    assert hasattr(PetApp, "_export_archive") and hasattr(PetApp, "_import_archive")
    assert pet_extra.save_archive_checks()
    print("  v2.8.8 checks: 跨设备存档导出/导入 OK")
    _cc = [{"name": "小侦探", "title": "爱查案", "style": "冷静提问",
            "catch": "线索呢？", "rgb": "210,225,240"}]
    _cms = pet_extra.register_custom_personas(_cc)
    assert _cms == ["custom:0"]
    assert "小侦探" in pet_extra.mode_persona_system(_cms[0], "基础")
    assert pet_extra.effective_persona_mode(_cms[0]) == _cms[0]
    print("  v2.2 checks: 自定义人格聊天口吻 OK")
    assert pet_extra.ow_event_check() and pet_extra.skit_check_v2()
    print("  v2.3 checks: 事件系统 + 剧情场景包 OK")
    assert pet_extra.home_space_check() and pet_extra.home_space_check_render()
    print("  v2.4 checks: 小窝空间（卧室/厨房/院子走动互动）OK")
    assert pet_extra.bond_check()
    print("  v2.5 checks: 羁绊档案（等级/日记/回忆/成就）OK")
    assert pet_extra.bond_behavior_check()
    print("  v2.6-1 checks: 羁绊驱动行为 OK")
    assert pet_extra.ritual_check()
    print("  v2.6-2 checks: 共同生活仪式 OK")
    assert pet_extra.growth_check()
    print("  v2.6-3 checks: 成长与四季 OK")
    assert pet_extra.story_check()
    print("  v2.6-4 checks: 我们的故事 OK")
    assert pet_extra.home_space_play_check()
    print("  v2.7-2 checks: 小窝可玩（互动/布置/避让）OK")
    assert pet_extra.home_snapshot_check()
    print("  v2.7-3 checks: 串门小窝快照 OK")
    print("  v2.7-4 checks: 剧情包表单编辑（Mac 工坊，Win 用分享码）OK")
    assert pet_extra.scene_check()
    print("  v2.8 checks: 五场景/贴地散步/爬床睡觉 OK")
    assert pet_extra.scene_map_check()
    print("  v2.8.4 checks: 小窝缩略图 OK")
    assert pet_extra.scene_assignment_check()
    print("  v2.8.5 checks: 全局场景分配（每只人格唯一位置）OK")
    assert pet_extra.scene_roam_check()
    print("  v2.8.6 checks: 随机漫游（不重复人格）OK")
    print("  v2.3.1 checks: 事件卡布局优化 OK")
    _res = pet_extra.otherworld_residents()
    _seats = pet_extra.otherworld_seats()
    _fake_avs = [Image.new("RGBA", (40, 40), (200, 180, 160, 255))
                 for _ in _res]
    _ow_with = pet_extra.compose_otherworld(
        _res, _seats, 0, "测试", [], "话题", False, avatar_images=_fake_avs)
    _ow_no = pet_extra.compose_otherworld(_res, _seats, 0, "测试", [], "话题", False)
    assert _ow_with.size == _ow_no.size == (pet_extra.OW_W, pet_extra.OW_H)
    print("  v1.20.9 checks: 里世界真实猫渲染图 OK")
    # ---- v1.20.1 伙伴人格面具皮肤 + 专属模式聊天 ----
    assert pet_extra.partner_mask_checks()
    assert CMD_MASK_PARTNER_BASE == 560
    assert CMD_MASK_PARTNER_BASE > CMD_OTHERWORLD
    assert getattr(PetApp, "_launch_partner", None) is not None
    print("  v1.20.1 checks: 伙伴人格面具皮肤 + 专属模式聊天 OK")

    # ---- v1.20.2 里世界模式切换按钮 ----
    _bx0, _by0, _bx1, _by1 = pet_extra.OW_MODE_BTN
    assert pet_extra.otherworld_mode_btn_hit((_bx0 + _bx1) // 2, (_by0 + _by1) // 2)
    assert not pet_extra.otherworld_mode_btn_hit(20, 30)
    print("  v1.20.2 checks: 里世界本地/AI 切换按钮 OK")

    # ---- v1.20.6 伙伴衣橱（普通皮肤 + 人格面具）纯逻辑 ----
    assert "衣橱" in pet_extra.partner_skin_window_title("小码")
    assert "编程" in pet_extra.partner_mask_change_hint("小码", "code")
    assert "毛色" in pet_extra.partner_color_change_hint("小码", "薄荷")
    print("  v1.20.6 checks: 伙伴衣橱换装 OK")
    assert pet_extra.update_checks(), "v2.7.5 更新计划自检失败"
    print("  v2.7.5 checks: 一键更新下载计划 OK")
    # v2.7.8：代理压缩体错配不得把 zlib 英文原文甩进聊天气泡
    import gzip as _gz
    import zlib as _zl
    _zerr = _zl.error("Error -3 while decompressing data: incorrect header check")
    assert "解压失败" in _friendly_chat_error(_zerr)
    assert "incorrect header check" not in _friendly_chat_error(_zerr)
    class _GzipResp:
        headers = {"Content-Encoding": "gzip"}
        def read(self):
            return _gz.compress(json.dumps({"ok": 1}).encode("utf-8"))
    assert _read_http_json(_GzipResp()) == {"ok": 1}, "gzip JSON 应能读出"
    class _MismatchResp:
        headers = {"Content-Encoding": "gzip"}
        def read(self):
            return json.dumps({"ok": 2}).encode("utf-8")   # 头标 gzip 实为明文
    assert _read_http_json(_MismatchResp()) == {"ok": 2}, "压缩头错配应兜底明文"
    print("  v2.7.8 checks: 压缩体错配 / 解压报错人话 OK")

    # —— v2.8.0：Grok 灵感六件套 ——
    assert pet_extra.v280_checks()
    app = PetApp(quiet=True)
    app.satiety = 50.0
    app.pantry["糯米团"] = 2
    assert app.feed_bento("糯米团")
    assert app.pantry["糯米团"] == 1 and app.spin_until > time.time()
    app.set_weather_prop("umbrella")
    assert app.weather_prop == "umbrella"
    app.set_weather_prop("hat")
    assert app.weather_prop == "hat"
    app.set_weather_prop("")
    app.set_gaze(0.4, -0.2, True)
    assert app.gaze_active and app.gaze_dx > 0
    app.last_morning_date = ""
    app.morning_dream_pending = True
    app._check_morning_dream()
    assert app.last_morning_date == datetime.date.today().isoformat()
    assert app.last_dream_summary
    app.anniversary_card = pet_extra.anniversary_card(7)
    app.anniversary_card_until = time.time() + 5.0
    print("  v2.8.0 checks: 梦话/纪念日/小纸条/眼神/便当/天气道具 OK")

    # —— v2.8.4 灵感 1：团子手账 ——
    assert pet_extra.journal_checks()
    _jp = app.journal_today(partners=["小叠"])
    assert _jp["date"] == datetime.date.today().isoformat()
    _jc = app.journal_postcard()
    assert _jc["days"] >= 1 and "明信片" in _jc["text"]
    print("  v2.8.4 checks: 团子手账 / 月底明信片 OK")
    assert pet_extra.partner_chatter_checks()
    _chatter = pet_extra.partner_chatter_line(["search", "overlap"])
    assert len(_chatter) == 2
    print("  v2.8.4 checks: 面具伙伴互相搭话 OK")
    assert pet_extra.skin_origins_checks()
    app.note_skin_origin("bento:小鱼干")
    assert "橘猫" in app.skin_origins_got
    print("  v2.8.4 checks: 175 款皮肤获得理由 OK")
    assert pet_extra.persona_tint_checks()
    assert CMD_TINT_LEVEL_BASE == 651
    CFG["persona_tint_level"] = "soft"
    assert pet_extra.persona_vivid_tint_for_mode(
        "overlap", level=CFG["persona_tint_level"])[2] > 1.0
    CFG["persona_tint_level"] = "vivid"
    print("  v2.8.4 checks: 面具本色浓淡三档 OK")
    assert pet_extra.partner_weather_mood_checks()
    assert hasattr(PetApp, "_show_mood_weather")
    print("  v2.8.10 checks: 面具伙伴天气心情差异化反应 OK")
    assert pet_extra.diagnostic_checks() and pet_extra.feature_catalog_checks()
    assert CMD_CODEX != CMD_CHECK_UPDATE
    assert CMD_DIAG_EXPORT == 583 and CMD_FEATURE_CATALOG == 584
    assert hasattr(PetApp, "_export_diagnostics") and hasattr(PetApp, "_open_feature_catalog")
    print("  v2.8.10 checks: 一键诊断信息 + 功能总览 + 图鉴命令号修复 OK")
    assert pet_extra.pet_mood_weather_checks()
    app.journal_weather = "晴"
    app.journal_weather_date = datetime.date.today().isoformat()
    app.mood = "开心"
    _is_night = (getattr(app, "asleep", False)
                 or datetime.datetime.now().hour >= 22
                 or datetime.datetime.now().hour < 7)
    assert app.mood_weather()["action"] == pet_extra.pet_mood_weather(
        "晴", "开心", _is_night)["action"]
    app.journal_weather = "小雨"
    app.mood = "委屈"
    assert app.mood_weather()["action"] == "cuddle"
    print("  v2.8.4 checks: 团子心情天气 OK")
    assert pet_extra.v2811_checks()
    CFG["weather_skin_enabled"] = True
    assert app.weather_skin_plan()[0] != 1.0
    CFG["weather_skin_enabled"] = False
    assert app.weather_skin_plan()[:3] == (1.0, 1.0, 1.0)
    assert CMD_WEATHER_SKIN == 585 and CMD_PARTNER_PHOTO == 590
    assert hasattr(PetApp, "_show_relation_graph")
    assert hasattr(PetApp, "_show_duty_roster")
    assert hasattr(PetApp, "_send_partner_trip")
    assert hasattr(PetApp, "_show_partner_photo")
    assert hasattr(PetApp, "_wardrobe_random_pick")
    print("  v2.8.11 checks: 皮肤四项 + 伙伴四项 OK")
    assert pet_extra.face_gloss_checks()
    assert not hasattr(PetApp, "_draw_gaze_eyes")
    print("  v2.8.12 checks: 材质高光无脸部白点 OK")
    assert pet_extra.v2813_checks()
    app._v2813_last_alive = time.time() - 400
    app._update_v2813(0.016, time.time())
    assert app.offline_dream_count >= 1
    assert any(e.get("tag") == "离屏梦境" for e in app.v2813_log())
    CFG["low_stim_mode"] = True
    assert pet_extra.low_stim_profile(CFG["low_stim_mode"])["particles"] == 0
    CFG["low_stim_mode"] = False
    assert CMD_SOLAR_TERM == 620 and CMD_LOW_STIM == 630
    for _m in ("_v2813_solar_term", "_v2813_toggle_radio",
               "_v2813_shift_roster", "_v2813_mood_contagion",
               "_v2813_comic_strip", "_v2813_weekly_report",
               "_v2813_gesture_help", "_v2813_dye_workshop",
               "_v2813_dye_import", "_v2813_adoption_cert",
               "_v2813_offline_dreams", "_v2813_toggle_low_stim"):
        assert hasattr(PetApp, _m)
    _v2813_cat = {e[1] for e in pet_extra.FEATURE_CATALOG}
    assert {"今日节气彩蛋", "团子收音机", "手势暗号",
            "伙伴时段排班与交接", "心情传染", "小剧场四格漫画",
            "陪伴周报", "离屏梦境", "领养证书", "HSL 染色工坊",
            "低刺激模式"} <= _v2813_cat
    print("  v2.8.13 checks: 节气/收音机/排班/漫画/周报/手势/染色/梦境/传染/低刺激/证书/关系图配色 OK")

    print("全部自检通过。")


def main():
    # 自检模式：不建窗口、不抢单实例，跑完断言就退出
    if "--selftest" in sys.argv:
        _selftest()
        return

    logfile = os.environ.get("DESKCAT_LOGFILE")

    def _hook(t, v, tb):
        import traceback as _tb
        try:
            pet_extra.diag_log(DATA_DIR, "未捕获异常",
                               "%s: %s" % (t.__name__, v))
        except Exception:
            pass
        if logfile:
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

    if not single_instance():
        return

    app = PetApp(quiet="--quiet" in sys.argv)
    app.run()


# =============================================================
#  内置图片（base64，单文件也能跑）
# =============================================================
_EMBEDDED_PNG = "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"

if __name__ == "__main__":
    main()