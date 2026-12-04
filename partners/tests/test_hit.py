from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pet import config  # noqa: E402
from pet.sprites import (  # noqa: E402
    Pose,
    SpriteRenderer,
    alpha_bytes,
    is_opaque_alpha,
    is_opaque_pixel,
)


class HitTest(unittest.TestCase):
    def setUp(self):
        renderer = SpriteRenderer()
        self.image = renderer.render(Pose(state="idle", t=0.2), None, 1.0)
        self.alpha = alpha_bytes(self.image)
        self.width, self.height = self.image.size
        self.body = config.HIT_BODY_POINT

    def test_alpha_length(self):
        self.assertEqual(len(self.alpha), self.width * self.height)

    def test_body_is_opaque(self):
        x, y = self.body
        self.assertTrue(is_opaque_alpha(self.alpha, self.width, self.height, x, y))
        self.assertTrue(is_opaque_pixel(self.image, x, y))

    def test_corner_is_transparent(self):
        self.assertFalse(is_opaque_alpha(self.alpha, self.width, self.height, 4, 4))
        self.assertFalse(is_opaque_pixel(self.image, 4, 4))

    def test_outside_is_transparent(self):
        self.assertFalse(is_opaque_alpha(self.alpha, self.width, self.height, -1, 10))
        self.assertFalse(is_opaque_alpha(self.alpha, self.width, self.height, 10, 999))

    def test_threshold(self):
        self.assertFalse(
            is_opaque_alpha(self.alpha, self.width, self.height, 4, 4, threshold=1)
        )


if __name__ == "__main__":
    unittest.main()
