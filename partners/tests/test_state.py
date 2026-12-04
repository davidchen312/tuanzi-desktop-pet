from __future__ import annotations

import shutil
import sys
import time
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pet import config  # noqa: E402
from pet.state import PetState, Stats, now_local  # noqa: E402

TEST_TMP = Path(__file__).resolve().parent / ".tmp"
TEST_TMP.mkdir(exist_ok=True)


@contextmanager
def test_dir():
    """不用 tempfile：沙箱下 Python 创建的临时目录 ACL 会挡住自己。"""
    path = TEST_TMP / f"case_{time.time_ns()}"
    path.mkdir()
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


class StatsTests(unittest.TestCase):
    def test_defaults_and_clamp(self):
        s = Stats(hunger=140, mood=-10, energy=50)
        s.clamp()
        self.assertEqual(s.hunger, 100)
        self.assertEqual(s.mood, 0)
        self.assertEqual(s.energy, 50)

    def test_decay_rates(self):
        s = Stats()
        s.apply_decay(1.0)
        self.assertAlmostEqual(s.hunger, 80 - config.STAT_DECAY_PER_HOUR["hunger"])
        self.assertAlmostEqual(s.mood, 80 - config.STAT_DECAY_PER_HOUR["mood"])
        self.assertAlmostEqual(s.energy, 80 - config.STAT_DECAY_PER_HOUR["energy"])

    def test_actions(self):
        s = Stats(hunger=50, mood=50, energy=50)
        s.feed()
        self.assertAlmostEqual(s.hunger, 50 + config.FEED_HUNGER)
        self.assertAlmostEqual(s.mood, 50 + config.FEED_MOOD)
        s.pet()
        self.assertAlmostEqual(s.mood, 50 + config.FEED_MOOD + config.PET_MOOD)
        s.play()
        self.assertAlmostEqual(s.energy, 50 + config.PLAY_ENERGY)


class StateTests(unittest.TestCase):
    def test_offline_decay_is_capped(self):
        state = PetState()
        state.last_seen = now_local() - timedelta(hours=48)
        state._apply_offline_decay(now_local())
        self.assertEqual(state.stats.hunger, 0)
        self.assertEqual(state.stats.mood, 0)
        self.assertEqual(state.stats.energy, 0)

    def test_future_timestamp_does_not_gain(self):
        state = PetState()
        state.last_seen = now_local() + timedelta(hours=3)
        state._apply_offline_decay(now_local())
        self.assertEqual(state.stats.hunger, 80)

    def test_roundtrip(self):
        with test_dir() as tmp:
            path = Path(tmp) / "state.json"
            state = PetState()
            state.stats.hunger = 41.5
            state.window_x = 123
            state.window_y = 456
            state.scale = 1.25
            state.counters.pets = 7
            state.pickups_eaten = 2
            state.sleeping = True
            self.assertEqual(state.save(path), path)
            loaded = PetState.load([path])
            self.assertEqual(loaded.path, path)
            self.assertAlmostEqual(loaded.stats.hunger, 41.5, places=1)
            self.assertEqual((loaded.window_x, loaded.window_y), (123, 456))
            self.assertAlmostEqual(loaded.scale, 1.25)
            self.assertEqual(loaded.counters.pets, 7)
            self.assertEqual(loaded.pickups_eaten, 2)
            self.assertTrue(loaded.sleeping)
            self.assertFalse(path.with_name("state.json.tmp").exists())

    def test_pickup_count_is_clamped(self):
        state = PetState.from_dict({"pickups_eaten": 99})
        self.assertEqual(state.pickups_eaten, config.PICKUP_TOTAL)
        state = PetState.from_dict({"pickups_eaten": -5})
        self.assertEqual(state.pickups_eaten, 0)

    def test_legacy_fields_are_imported(self):
        """旧存档的 coins_eaten / stars_collected 可以无缝读入。"""
        state = PetState.from_dict({"coins_eaten": 2})
        self.assertEqual(state.pickups_eaten, 2)
        state = PetState.from_dict({"stars_collected": 3})
        self.assertEqual(state.pickups_eaten, 3)
        # 新字段优先于旧字段
        state = PetState.from_dict({"pickups_eaten": 1, "coins_eaten": 2})
        self.assertEqual(state.pickups_eaten, 1)

    def test_corrupt_file_is_quarantined(self):
        with test_dir() as tmp:
            path = Path(tmp) / "state.json"
            path.write_text("{not json", encoding="utf-8")
            loaded = PetState.load([path])
            self.assertEqual(loaded.stats.hunger, 80)
            self.assertTrue(path.with_name("state.json.bad").exists())

    def test_status_text(self):
        state = PetState()
        text = state.status_text()
        lb = config.STATUS_LABELS
        self.assertIn(lb["hunger"], text)
        self.assertIn(lb["energy"], text)
        self.assertIn(f"{lb['pickup']} 0/{config.PICKUP_TOTAL}", text)


if __name__ == "__main__":
    unittest.main()
