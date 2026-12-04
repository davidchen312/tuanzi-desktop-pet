from __future__ import annotations

import sys
import unittest
from pathlib import Path

# 保证无论从哪个目录跑 unittest discover 都能找到 pet 包
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pet import config  # noqa: E402
from pet.sprites import (  # noqa: E402
    Bubble,
    Pose,
    SpriteRenderer,
    pickup_image,
    pickup_rgba,
    to_display,
)


class RenderTests(unittest.TestCase):
    def test_all_states_render_at_base_scale(self):
        renderer = SpriteRenderer()
        states = [
            "idle",
            "walk",
            "drag",
            "fall",
            "land",
            "happy",
            "eat",
            "play",
            "sleep",
        ]
        if config.HAS_CANNON:
            states.append("fire")
        for state in states:
            with self.subTest(state=state):
                image = renderer.render(
                    Pose(
                        state=state,
                        t=0.4,
                        recoil=1.0 if state == "fire" else 0.0,
                    ),
                    None,
                    1.0,
                )
                self.assertEqual(image.size, (config.BASE_W, config.BASE_H))
                display = to_display(image)
                self.assertEqual(display.mode, "RGB")
                self.assertEqual(display.size, (config.BASE_W, config.BASE_H))
                self.assertEqual(display.getpixel((0, 0)), (255, 0, 254))

    def test_scaled_render(self):
        renderer = SpriteRenderer()
        image = renderer.render(Pose(state="idle", t=0.2), None, 1.25)
        self.assertEqual(
            image.size,
            (int(round(config.BASE_W * 1.25)), int(round(config.BASE_H * 1.25))),
        )

    def test_bubble_renders_and_is_composited(self):
        renderer = SpriteRenderer()
        image = renderer.render(
            Pose(state="happy", t=0.3),
            Bubble(config.LINES["boot"][0]),
            1.0,
        )
        self.assertEqual(image.size, (config.BASE_W, config.BASE_H))
        cx, cy = config.BUBBLE["text_cx"], 60
        self.assertGreater(image.getpixel((cx, cy))[3], 0)

    def test_pickup_image(self):
        image = pickup_image(64)
        self.assertEqual(image.size, (64, 64))
        self.assertEqual(image.getpixel((0, 0)), (255, 0, 254))
        rgba = pickup_rgba(64)
        self.assertEqual(rgba.size, (64, 64))
        self.assertGreater(rgba.getpixel((32, 32))[3], 200)

    def test_corrupt_size_is_not_produced(self):
        renderer = SpriteRenderer()
        for scale in (0.75, 1.0, 1.25):
            image = renderer.render(Pose(state="sleep", t=0.3), None, scale)
            self.assertGreater(image.width, 0)
            self.assertGreater(image.height, 0)

    def test_pose_key_is_stable_and_quantized(self):
        from pet.sprites import pose_key

        a = Pose(state="idle", t=0.1, bob=0.4)
        b = Pose(state="idle", t=0.8, bob=0.4)
        c = Pose(state="idle", t=0.1, bob=5.0)
        self.assertEqual(pose_key(a), pose_key(b))
        self.assertNotEqual(pose_key(a), pose_key(c))


if __name__ == "__main__":
    unittest.main()
