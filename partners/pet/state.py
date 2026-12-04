"""数值、离线衰减和存档（小绿 / 大虎 共用）。

与原版差异：
- 「金币 / 能量星」统一为 pickups_eaten（按皮肤显示不同名字）；
- 兼容读取旧存档的 coins_eaten / stars_collected 字段；
- 存档优先写 %APPDATA%\\DeskCatPet\\partners\\{APP_ID}，两个皮肤互不串档。
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from . import config

log = logging.getLogger(__name__)


def now_local() -> datetime:
    return datetime.now().astimezone()


def _as_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _as_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.astimezone()
    return parsed


@dataclass
class Stats:
    hunger: float = 80.0
    mood: float = 80.0
    energy: float = 80.0

    def clamp(self) -> None:
        self.hunger = _clamp(self.hunger)
        self.mood = _clamp(self.mood)
        self.energy = _clamp(self.energy)

    def apply_decay(self, hours: float) -> None:
        if hours <= 0:
            return
        self.hunger -= config.STAT_DECAY_PER_HOUR["hunger"] * hours
        self.mood -= config.STAT_DECAY_PER_HOUR["mood"] * hours
        self.energy -= config.STAT_DECAY_PER_HOUR["energy"] * hours
        self.clamp()

    def feed(self) -> None:
        self.hunger += config.FEED_HUNGER
        self.mood += config.FEED_MOOD
        self.clamp()

    def pet(self) -> None:
        self.mood += config.PET_MOOD
        self.clamp()

    def play(self) -> None:
        self.mood += config.PLAY_MOOD
        self.energy += config.PLAY_ENERGY
        self.hunger -= 2.0
        self.clamp()

    def rest(self, minutes: float) -> None:
        self.energy += config.SLEEP_ENERGY_PER_MINUTE * minutes
        self.clamp()

    def to_dict(self) -> dict[str, float]:
        return {
            "hunger": round(self.hunger, 1),
            "mood": round(self.mood, 1),
            "energy": round(self.energy, 1),
        }

    @classmethod
    def from_dict(cls, data: Any) -> "Stats":
        if not isinstance(data, dict):
            return cls()
        stats = cls(
            hunger=_as_float(data.get("hunger"), 80.0),
            mood=_as_float(data.get("mood"), 80.0),
            energy=_as_float(data.get("energy"), 80.0),
        )
        stats.clamp()
        return stats

    def lowest(self) -> tuple[str, float]:
        values = {
            "hunger": self.hunger,
            "mood": self.mood,
            "energy": self.energy,
        }
        name = min(values, key=values.get)
        return name, values[name]

    def is_low(self, name: str) -> bool:
        return getattr(self, name) < config.LOW_STAT


@dataclass
class Counters:
    pets: int = 0
    feeds: int = 0
    plays: int = 0

    def to_dict(self) -> dict[str, int]:
        return {"pets": self.pets, "feeds": self.feeds, "plays": self.plays}

    @classmethod
    def from_dict(cls, data: Any) -> "Counters":
        if not isinstance(data, dict):
            return cls()
        return cls(
            pets=max(0, _as_int(data.get("pets"), 0)),
            feeds=max(0, _as_int(data.get("feeds"), 0)),
            plays=max(0, _as_int(data.get("plays"), 0)),
        )


@dataclass
class PetState:
    stats: Stats = field(default_factory=Stats)
    last_seen: datetime = field(default_factory=now_local)
    window_x: int | None = None
    window_y: int | None = None
    scale: float = config.DEFAULT_SCALE
    sleeping: bool = False
    counters: Counters = field(default_factory=Counters)
    pickups_eaten: int = 0
    path: Path | None = field(default=None, repr=False, compare=False)

    # ------------------------------------------------------------ 读档
    @classmethod
    def load(cls, paths: list[Path] | None = None) -> "PetState":
        candidates = list(paths or config.state_candidates())
        for path in candidates:
            if not path.exists():
                continue
            try:
                raw = path.read_text(encoding="utf-8")
                data = json.loads(raw)
                if not isinstance(data, dict):
                    raise ValueError("state root is not an object")
                state = cls.from_dict(data)
                state.path = path
                state._apply_offline_decay(now_local())
                return state
            except (OSError, ValueError, TypeError) as exc:
                log.warning("读取存档失败 %s: %s", path, exc)
                _quarantine(path)
        state = cls()
        state.path = candidates[0] if candidates else None
        return state

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PetState":
        scale = _as_float(data.get("scale"), config.DEFAULT_SCALE)
        scale = max(0.6, min(1.5, scale))
        window = data.get("window") if isinstance(data.get("window"), dict) else {}
        window_x = window.get("x")
        window_y = window.get("y")
        # 兼容旧字段：coins_eaten（小绿）与 stars_collected（大虎）
        raw_pickups = data.get("pickups_eaten", None)
        if raw_pickups is None:
            raw_pickups = data.get("coins_eaten", data.get("stars_collected", 0))
        state = cls(
            stats=Stats.from_dict(data.get("stats")),
            last_seen=_parse_time(data.get("last_seen")) or now_local(),
            window_x=_as_int(window_x, 0) if isinstance(window_x, (int, float)) else None,
            window_y=_as_int(window_y, 0) if isinstance(window_y, (int, float)) else None,
            scale=scale,
            sleeping=bool(data.get("sleeping", False)),
            counters=Counters.from_dict(data.get("counters")),
            pickups_eaten=max(
                0, min(config.PICKUP_TOTAL, _as_int(raw_pickups, 0))
            ),
        )
        return state

    def to_dict(self) -> dict[str, Any]:
        window: dict[str, int] = {}
        if self.window_x is not None and self.window_y is not None:
            window = {"x": int(self.window_x), "y": int(self.window_y)}
        return {
            "version": 2,
            "skin": config.SKIN,
            "stats": self.stats.to_dict(),
            "last_seen": self.last_seen.isoformat(timespec="seconds"),
            "window": window,
            "scale": round(self.scale, 3),
            "sleeping": bool(self.sleeping),
            "counters": self.counters.to_dict(),
            "pickups_eaten": int(self.pickups_eaten),
        }

    # ------------------------------------------------------------ 衰减
    def _apply_offline_decay(self, now: datetime) -> None:
        seconds = (now - self.last_seen).total_seconds()
        if seconds <= 0:
            self.last_seen = now
            return
        hours = min(seconds / 3600.0, config.OFFLINE_DECAY_CAP_HOURS)
        if hours > 0:
            self.stats.apply_decay(hours)
        self.last_seen = now

    def advance(self, seconds: float) -> None:
        if seconds <= 0:
            return
        self.stats.apply_decay(seconds / 3600.0)
        self.last_seen = now_local()

    def rest(self, seconds: float) -> None:
        if seconds <= 0:
            return
        self.stats.rest(seconds / 60.0)
        self.last_seen = now_local()

    # ------------------------------------------------------------ 交互
    def feed(self) -> None:
        self.stats.feed()
        self.counters.feeds += 1
        self.sleeping = False

    def pet(self) -> None:
        self.stats.pet()
        self.counters.pets += 1
        self.sleeping = False

    def play(self) -> None:
        self.stats.play()
        self.counters.plays += 1
        self.sleeping = False

    def sleep(self) -> None:
        self.sleeping = True

    def wake(self) -> None:
        self.sleeping = False

    # ------------------------------------------------------------ 展示
    def status_text(self) -> str:
        s = self.stats
        lb = config.STATUS_LABELS
        return (
            f"{lb['hunger']} {s.hunger:.0f} · 心情 {s.mood:.0f}\n"
            f"{lb['energy']} {s.energy:.0f} · {lb['pickup']} "
            f"{self.pickups_eaten}/{config.PICKUP_TOTAL}\n"
            f"被摸 {self.counters.pets} 次 · {lb['feed']} {self.counters.feeds} 次\n"
            f"{lb['play']} {self.counters.plays} 次"
        )

    # ------------------------------------------------------------ 存档
    def save(self, path: Path | None = None) -> Path | None:
        target = path or self.path
        candidates = [target] if target else []
        candidates.extend(p for p in config.state_candidates() if p not in candidates)
        seen: set[Path] = set()
        for candidate in candidates:
            if candidate is None or candidate in seen:
                continue
            seen.add(candidate)
            try:
                self.path = candidate
                self._write_atomic(candidate)
                return candidate
            except OSError as exc:
                log.warning("保存存档失败 %s: %s", candidate, exc)
        return None

    def _write_atomic(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        data = json.dumps(self.to_dict(), ensure_ascii=False, indent=2)
        with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(data + "\n")
        os.replace(tmp, path)


def _quarantine(path: Path) -> None:
    bad = path.with_name(path.name + ".bad")
    try:
        os.replace(path, bad)
        log.warning("损坏存档已移到 %s", bad)
    except OSError:
        pass
