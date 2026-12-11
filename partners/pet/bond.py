"""v1.12.0：伙伴之间的关系（跨进程共享）。

## 为什么需要单独一个模块

macOS 版的伙伴和主团子在**同一个进程**里，伙伴之间搭话就是
两个对象互相调方法，很直接。

Windows 版不一样：每只伙伴是**独立的 exe 进程**
（主程序 subprocess 拉起 partners/main.pyw），
跨进程没法直接调对方的方法。

所以这里用**共享文件**做通道 —— 伙伴之间不直接通信，
而是都读写同一个 bond.json：

    每个伙伴定期把自己的心跳写进去（在场登记）
    想搭话时读这个文件，看还有谁在场
    关系值也一起放进去，谁跟主团子互动就加一点

这是这份实现里最关键的一点：文件是**共享状态**，
不是消息队列。伙伴不需要知道对方在不在，
读一下文件就知道 —— 也就不会有「消息发出去没人收」的问题。

## 并发安全

多个伙伴进程会同时读写同一个文件。做法：

- 读：整个读出来，失败就当空（旧文件被覆盖时的中间态）
- 写：**先写临时文件再原子替换**（os.replace），
  这样别的进程读到的永远是完整的一份，不会读到写了一半的

写入时会把「文件里的内容」和「我这次要加的增量」合并后再落盘，
避免两个伙伴同时加关系值时后写的把先写的覆盖掉。
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------- 路径

BOND_FILE_NAME = "bond.json"

# 伙伴多久没心跳就认为「不在场」（秒）。
# 比心跳间隔大得多，防止关掉伙伴后名字还赖在场。
PRESENCE_TTL = 30.0

# 心跳间隔（秒）。不用太长 —— 在场名单要尽快反映「谁来了」。
HEARTBEAT_INTERVAL = 5.0

# 关系值上限，避免文件无限涨。
BOND_MAX = 999999


def bond_path(root: Path) -> Path:
    """关系共享文件的位置。

    root 一般是 config.PARTNERS_DATA_ROOT —— 所有伙伴共用一个根目录，
    这样它们看的是同一个文件（这正是能互相发现的原因）。
    """
    return Path(root) / BOND_FILE_NAME


# 皮肤 → 伙伴之间互相称呼的名字。
# config.APP_NAME 是「小绿桌面宠物」这种全称，
# 搭话时得用简称才像说话 —— 「小绿桌面宠物，我们要不要一起去晒太阳」
# 读起来太怪了。
SKIN_NAMES = {
    "xiaolv": "小绿",
    "dahu": "大虎",
    "xiaomao": "小耄",
}


def skin_name(skin: str, fallback: str = "") -> str:
    """皮肤 → 简称。"""
    key = str(skin or "").strip().lower()
    if key in SKIN_NAMES:
        return SKIN_NAMES[key]
    return str(fallback or skin or "伙伴")


# ---------------------------------------------------------------- 数据结构


def _empty_state() -> dict[str, Any]:
    return {"bonds": {}, "presence": {}, "version": 1}


def _read_state(path: Path) -> dict[str, Any]:
    """读共享状态。文件不存在 / 损坏 / 正在被写（读到半截）都当空。"""
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
    except Exception:
        return _empty_state()
    if not isinstance(raw, dict):
        return _empty_state()
    state = _empty_state()
    bonds = raw.get("bonds")
    presence = raw.get("presence")
    if isinstance(bonds, dict):
        state["bonds"] = bonds
    if isinstance(presence, dict):
        state["presence"] = presence
    return state


# ---------------------------------------------------------------- 文件锁
#
# 为什么需要锁：多个伙伴是**独立进程**，会同时读写同一个 bond.json。
# 没有锁的话是典型的 read-modify-write 竞争 ——
# A 读到 {小绿在场}，B 读到 {小绿在场}，
# A 写回 {小绿,大虎}，B 写回 {小绿,小耄}，
# 大虎就这么被覆盖没了（实测并发写完之后在场名单是空的）。
#
# 用一个同目录的 .lock 文件做排他锁：
# Windows 和 macOS 都有 msvcrt / fcntl，但 API 不同，这里分开处理。
#
# 锁超时很短（默认 2 秒）：拿不到锁就放弃这次写入，
# 反正下一次心跳马上会重来 —— 宁可少写一次，不要卡住界面。


class _FileLock:
    """跨进程排他锁（Windows 用 msvcrt，POSIX 用 fcntl）。"""

    def __init__(self, path: Path, timeout: float = 2.0):
        self._lock_path = Path(str(path) + ".lock")
        self._timeout = timeout
        self._fh = None

    def __enter__(self) -> "_FileLock":
        deadline = time.time() + self._timeout
        try:
            self._lock_path.parent.mkdir(parents=True, exist_ok=True)
            self._fh = open(self._lock_path, "a+b")
        except Exception:
            self._fh = None
            return self
        while True:
            try:
                if os.name == "nt":
                    import msvcrt

                    msvcrt.locking(self._fh.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(self._fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                return self
            except Exception:
                if time.time() >= deadline:
                    # 拿不到锁就放弃 —— 调用方会按「没写成」处理
                    try:
                        self._fh.close()
                    except Exception:
                        pass
                    self._fh = None
                    return self
                time.sleep(0.02)

    def __exit__(self, *exc) -> None:
        if self._fh is None:
            return
        try:
            if os.name == "nt":
                import msvcrt

                self._fh.seek(0)
                msvcrt.locking(self._fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
        except Exception:
            pass
        try:
            self._fh.close()
        except Exception:
            pass
        self._fh = None


def _write_state(path: Path, state: dict[str, Any]) -> bool:
    """原子写：先写临时文件，再 os.replace 换过去。

    不这样做的话，别的伙伴进程可能读到写了一半的 JSON，
    json.load 直接抛异常 —— 表现就是「伙伴偶尔不说话」。
    """
    tmp = Path(str(path) + ".tmp.%d" % os.getpid())
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
        return True
    except Exception:
        try:
            tmp.unlink()
        except Exception:
            pass
        return False


def _clamp(value: Any, low: int, high: int) -> int:
    try:
        n = int(value)
    except Exception:
        n = low
    return max(low, min(high, n))


# ---------------------------------------------------------------- 在场登记


def heartbeat(root: Path, skin: str, name: str = "") -> None:
    """登记「我在场」，顺便返回当前在场名单。

    每个伙伴每隔几秒调一次。别人靠这个知道自己不是一个人。
    """
    path = bond_path(root)
    # 整个「读 → 改 → 写」必须在同一个锁里：
    # 只锁写是不够的 —— 锁外读到旧数据、锁内写进去，
    # 还是会把别人刚写的内容覆盖掉。
    with _FileLock(path):
        state = _read_state(path)
        now = time.time()
        presence = state["presence"]
        # joined_at 是「加入时间」，心跳只该刷新 t，不能覆盖它 ——
        # 别的伙伴靠它判断「谁比谁先到」。
        _prev = presence.get(str(skin)) or {}
        presence[str(skin)] = {"t": now, "name": str(name or skin),
                               "joined_at": float(_prev.get("joined_at") or now),
                               "seq": int(_prev.get("seq") or 0)}
        # 顺手清掉过期的在场记录（别的伙伴早就退出了）
        for key in list(presence.keys()):
            try:
                last = float((presence.get(key) or {}).get("t", 0))
            except Exception:
                last = 0.0
            if now - last > PRESENCE_TTL:
                presence.pop(key, None)
        _write_state(path, state)


def join(root: Path, skin: str, name: str = "") -> list[dict[str, Any]]:
    """登记「我在场」，并返回**我进来时已经在场**的伙伴。

    与 heartbeat 的区别：heartbeat 只是刷新自己的心跳，
    每次心跳都调；join 只在伙伴刚启动时调一次，
    用来判断「是不是有人先到了」—— 先到的那个该跟我打招呼。

    返回 [{"skin": "dahu", "name": "大虎"}, ...]
    """
    path = bond_path(root)
    with _FileLock(path):
        state = _read_state(path)
        now = time.time()
        presence = state["presence"]
        # 先清掉过期的（别的伙伴早就退出了）
        for key in list(presence.keys()):
            try:
                last = float((presence.get(key) or {}).get("t", 0))
            except Exception:
                last = 0.0
            if now - last > PRESENCE_TTL:
                presence.pop(key, None)
        # 我进来之前就有的那些
        already = [{"skin": k, "name": str((v or {}).get("name", k))}
                   for k, v in presence.items() if k != str(skin)]
        # 序号：全局递增，用来定「谁先谁后」。
        #
        # 为什么不用时间戳：Windows 的 time.time() 分辨率约 15.6ms，
        # 两个伙伴几乎同时启动时时间戳会**完全相同** ——
        # 那时 their_join > my_join 就不成立，
        # 后来的伙伴不会被认成 newcomer，也就不会有人打招呼。
        # （实测在 Windows CI 上就复现了：newcomers 返回空。）
        #
        # 序号是整数，严格递增，没有精度问题。
        seq = 0
        for _k, _v in presence.items():
            try:
                seq = max(seq, int((_v or {}).get("seq", 0)))
            except Exception:
                pass
        presence[str(skin)] = {"t": now, "name": str(name or skin),
                               "joined_at": now, "seq": seq + 1}
        _write_state(path, state)
    return already


def newcomers(root: Path, self_skin: str) -> list[dict[str, Any]]:
    """比我晚到的在场伙伴（我该跟他们打个招呼）。

    与 peers 的区别：peers 不分先后，newcomers 只给「后来者」。
    先到的那个负责打招呼 —— 与 macOS 版的 greet_others 对齐。

    返回 [{"skin": "dahu", "name": "大虎", "joined_at": 123.0}, ...]
    """
    path = bond_path(root)
    try:
        with _FileLock(path):
            state = _read_state(path)
    except Exception:
        return []
    presence = state["presence"]
    mine = presence.get(str(self_skin)) or {}
    my_seq = int(mine.get("seq") or 0)
    my_join = float(mine.get("joined_at") or mine.get("t") or 0)
    out = []
    for key, val in presence.items():
        if key == str(self_skin):
            continue
        val = val or {}
        # 优先用序号（严格递增，不受时间精度影响）；
        # 没有序号的（老存档）退回时间戳比较。
        their_seq = int(val.get("seq") or 0)
        if their_seq:
            later = their_seq > my_seq
        else:
            try:
                later = float(val.get("joined_at") or val.get("t") or 0) > my_join
            except Exception:
                later = False
        if later:
            out.append({"skin": key, "name": str(val.get("name", key)),
                        "joined_at": float(val.get("joined_at") or 0),
                        "seq": their_seq})
    out.sort(key=lambda x: (x["seq"], x["joined_at"]))
    return out


def leave(root: Path, skin: str) -> None:
    """退出时把自己从在场名单里摘掉。"""
    path = bond_path(root)
    with _FileLock(path):
        state = _read_state(path)
        state["presence"].pop(str(skin), None)
        _write_state(path, state)


def peers(root: Path, self_skin: str) -> list[dict[str, Any]]:
    """现在还在场的其他伙伴。

    返回 [{"skin": "dahu", "name": "大虎"}, ...]
    """
    path = bond_path(root)
    state = _read_state(path)
    now = time.time()
    out: list[dict[str, Any]] = []
    for skin, info in (state["presence"] or {}).items():
        if str(skin) == str(self_skin):
            continue
        if not isinstance(info, dict):
            continue
        try:
            last = float(info.get("t", 0))
        except Exception:
            continue
        if now - last > PRESENCE_TTL:
            continue
        out.append({"skin": str(skin), "name": str(info.get("name") or skin)})
    return out


# ---------------------------------------------------------------- 关系值


def add_bond(root: Path, skin: str, delta: int) -> int:
    """给某个皮肤的关系值加一点，返回加完后的值。

    读 → 合并 → 原子写。多个伙伴同时调用时，
    后写的会基于「自己读到的最新内容」再写，
    只有极端并发下可能丢一点增量 —— 对一个陪伴向的小数值来说完全够用。
    """
    path = bond_path(root)
    with _FileLock(path):
        state = _read_state(path)
        bonds = state["bonds"]
        cur = _clamp((bonds.get(str(skin)) or {}).get("value", 0)
                     if isinstance(bonds.get(str(skin)), dict)
                     else bonds.get(str(skin), 0), 0, BOND_MAX)
        nxt = _clamp(cur + int(delta), 0, BOND_MAX)
        bonds[str(skin)] = {"value": nxt, "t": time.time()}
        state["bonds"] = bonds
        _write_state(path, state)
        return nxt


def get_bond(root: Path, skin: str) -> int:
    """读某个皮肤当前的关系值。"""
    state = _read_state(bond_path(root))
    entry = (state["bonds"] or {}).get(str(skin))
    if isinstance(entry, dict):
        return _clamp(entry.get("value", 0), 0, BOND_MAX)
    return _clamp(entry, 0, BOND_MAX)


def max_bond(root: Path, self_skin: str) -> int:
    """在场伙伴里最高的关系值（用来决定该不该说「老朋友」这种话）。"""
    best = 0
    for p in peers(root, self_skin):
        b = get_bond(root, p["skin"])
        if b > best:
            best = b
    return best


# ---------------------------------------------------------------- 档位与台词

# 关系进展到一定程度后，伙伴会说的话（bond 越高越容易说）
BOND_LINES = [
    "我们已经是老朋友啦～",
    "主人最疼我了，不信你问他喵",
    "陪你的时间越来越多了呢",
    "我最喜欢主团子啦！你们也是吧？",
]

CHITCHAT_LINES = [
    "{a}，你说今天主人会不会来摸我们？",
    "{a}，我们挤一挤好不好～",
    "{a}，我刚才看见主团子打哈欠了",
    "{a}，你比上次好像胖了一点点喵",
    "{a}，我们要不要一起去晒太阳",
    "喂喂，{a}，你在发什么呆呀",
]

# 新来的伙伴跟「已经在场的」打招呼
# （与 macOS 版的 PARTNER_WELCOME_SELF / PARTNER_WELCOME_OTHERS 对齐）
WELCOME_SELF_LINES = [
    "你们好呀，我是{self}",
    "喵！我叫{self}，请多关照～",
    "我是{self}，新来的～",
    "第一次和大家见面，有点紧张喵",
]

WELCOME_OTHERS_LINES = [
    "哇，{other}也来啦～",
    "{other}，我们一起玩吧！",
    "喵～{other}你好呀",
    "嘿嘿，又多了一个伙伴",
    "{other}来啦？我等你好久了",
]


def safe_format(template: str, **kw) -> str:
    """填台词里的占位符，缺的不报错。

    为什么不用 str.format 直接填：
    台词是给用户看的文案，偶尔有一句忘了占位符很正常
    （macOS 版的「第一次和大家见面，有点紧张喵」就没有名字）。
    用 format 的话，多一个 {xxx} 就直接 KeyError ——
    打招呼整个崩掉，伙伴一句话都说不出来。

    缺哪个占位符就留空（或者去掉花括号），
    宁可话说得不完整，也不能崩。
    """
    import string

    try:
        return template.format(**kw)
    except (KeyError, IndexError, ValueError):
        pass
    # 有未知占位符时，逐个替换，只填认识的
    out = template
    for key, val in kw.items():
        out = out.replace("{%s}" % key, str(val))
    # 剩下的 {xxx} 是没填的，去掉花括号留着内容
    try:
        return string.Formatter().vformat(template, (), SafeDict(kw))
    except Exception:
        return out


class SafeDict(dict):
    """缺键时返回空串，而不是抛 KeyError。"""

    def __missing__(self, key):
        return ""


def bond_tier(bond: int) -> int:
    """关系值 → 档位。0 生疏 / 1 熟悉 / 2 亲近 / 3 老朋友。"""
    b = _clamp(bond, 0, BOND_MAX)
    if b >= 120:
        return 3
    if b >= 50:
        return 2
    if b >= 15:
        return 1
    return 0


def bond_line(bond: int) -> str:
    """按关系值给一句应景的话；关系还浅就返回空串。"""
    import random

    tier = bond_tier(bond)
    if tier < 2:
        return ""
    if tier >= 3:
        return random.choice(BOND_LINES)
    return random.choice([
        "主人今天有摸我哦～",
        "我们相处得越来越好了喵",
        "你最近常来呢，我记得的",
    ])


def chitchat_line(speaker_name: str, listener_name: str) -> str:
    """生成一句「speaker 对 listener 说的话」。

    模板里的 {a} 是**被称呼的那只**（句首的名字），说话的是另一只。
    搞反了就会出现「小绿，你比上次好像胖了」由小绿自己说 ——
    所以这个绑定关系必须集中在这里，别散在调用处。
    """
    import random

    return safe_format(random.choice(CHITCHAT_LINES),
                       a=str(listener_name or "伙伴"),
                       b=str(speaker_name or "伙伴"))
