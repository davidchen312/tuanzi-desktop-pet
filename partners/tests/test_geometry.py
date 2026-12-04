from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pet import config
from pet.geometry import (
    Rect,
    clamp_window,
    default_position,
    floor_y,
    physics_step,
    velocity_from_samples,
)


class GeometryTests(unittest.TestCase):
    def setUp(self):
        self.area = Rect(0, 0, 1280, 752)
        self.w = 240
        self.h = 300

    def test_floor(self):
        self.assertEqual(floor_y(self.area, self.h), 452)

    def test_default_position(self):
        x, y = default_position(self.area, self.w, self.h)
        self.assertEqual(x, 1280 - 240 - 28)
        self.assertEqual(y, 452)

    def test_clamp_window(self):
        x, y = clamp_window(-100, -100, self.w, self.h, self.area)
        self.assertEqual((x, y), (0, 0))
        x, y = clamp_window(5000, 5000, self.w, self.h, self.area)
        self.assertEqual((x, y), (1280 - 240, 752 - 300))

    def test_drop_lands_on_floor_and_settles(self):
        x, y = 500.0, 0.0
        vx = vy = 0.0
        settled = False
        for _ in range(600):
            x, y, vx, vy, settled = physics_step(
                x, y, vx, vy, self.w, self.h, self.area, 1 / 60
            )
            if settled:
                break
        self.assertTrue(settled)
        self.assertAlmostEqual(y, 452, places=1)
        self.assertEqual(vy, 0)

    def test_throw_stays_inside_screen(self):
        x, y = 600.0, 200.0
        vx, vy = 1500.0, -900.0
        for _ in range(600):
            x, y, vx, vy, _ = physics_step(
                x, y, vx, vy, self.w, self.h, self.area, 1 / 60
            )
            self.assertGreaterEqual(x, self.area.left - 0.01)
            self.assertLessEqual(x + self.w, self.area.right + 0.01)
            self.assertGreaterEqual(y, self.area.top - 0.01)
            self.assertLessEqual(y + self.h, self.area.bottom + 0.01)

    def test_zero_dt_is_noop(self):
        args = (10.0, 20.0, 3.0, 4.0, self.w, self.h, self.area, 0.0)
        self.assertEqual(physics_step(*args), (10.0, 20.0, 3.0, 4.0, False))

    def test_velocity_from_samples(self):
        now = 10.0
        samples = [(9.95, 100.0, 100.0), (10.0, 112.0, 106.0)]
        vx, vy = velocity_from_samples(samples, now)
        self.assertAlmostEqual(vx, 240.0, places=1)
        self.assertAlmostEqual(vy, 120.0, places=1)

    def test_velocity_is_clamped(self):
        samples = [(0.0, 0.0, 0.0), (0.01, 100000.0, 0.0)]
        vx, vy = velocity_from_samples(samples, 0.01)
        speed = (vx * vx + vy * vy) ** 0.5
        self.assertLessEqual(speed, config.MAX_THROW_SPEED + 0.1)


if __name__ == "__main__":
    unittest.main()
