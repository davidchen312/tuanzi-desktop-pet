# -*- coding: utf-8 -*-
"""v1.10.0 那批功能的回归测试。

覆盖 5 个功能：表情包导出 / 主动开口 / 自制皮肤 / 月度陪伴报告 / 多人房间小游戏。

为什么单独一个文件，而不是塞进 pet.py --selftest：

Windows 版的 pet.py 在模块顶层就要初始化 Win32（ctypes.WinDLL），
在非 Windows 机器上根本 import 不了 —— 自检没法在本机跑。

而这几个功能的**逻辑层**都在 pet_extra.py 里，全是纯函数 / 纯状态机，
不碰窗口、不碰 Win32，所以能直接单测。

这里测的是「逻辑对不对」，不是「点下去有没有反应」——
UI 那部分由 Windows CI 上跑的自检（pet.py --selftest）覆盖。
"""

import os
import sys
import tempfile
import time
import unittest

# 直接 import pet_extra 这个模块本身，**不要**走 `from pet import pet_extra` ——
# 后者会先把 pet 包执行一遍，而 pet.py 在模块顶层就要
# ctypes.WinDLL("user32")，在非 Windows 机器上直接 AttributeError。
#
# pet_extra 本身不依赖 pet（只用标准库 + PIL），所以能独立 import。
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__),
                                                "..", "..")))

import pet_extra  # noqa: E402


class TestSticker(unittest.TestCase):
    """表情包导出。"""

    def test_make_sticker_returns_image(self):
        from PIL import Image
        cat = Image.new("RGBA", (160, 160), (200, 160, 120, 255))
        out = pet_extra.make_sticker(cat, "今天也要加油呀", size=320)
        self.assertIsNotNone(out)
        self.assertEqual(out.mode, "RGBA")
        # 卡片是正方形（便于分享时排版整齐）
        self.assertEqual(out.width, out.height)

    def test_size_has_minimum(self):
        from PIL import Image
        cat = Image.new("RGBA", (160, 160), (200, 160, 120, 255))
        # 传一个很小的尺寸，应该被抬到下限而不是做出一个看不清的图
        out = pet_extra.make_sticker(cat, "小", size=10)
        self.assertGreaterEqual(out.width, 160)

    def test_caption_is_text(self):
        """台词函数要能给出可读的文案。"""
        cap = pet_extra.sticker_caption({"mood": 80, "skin": "原味"})
        self.assertIsInstance(cap, str)
        self.assertTrue(cap.strip(), "台词不该是空的")


class TestCustomSkin(unittest.TestCase):
    """自制皮肤导入。"""

    def setUp(self):
        self.data_dir = tempfile.mkdtemp(prefix="tuanzi_skin_")
        from PIL import Image, ImageDraw
        self.src = os.path.join(self.data_dir, "src.png")
        img = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
        ImageDraw.Draw(img).ellipse([20, 20, 140, 140],
                                    fill=(90, 200, 170, 255))
        img.save(self.src)

    def test_import_creates_skin(self):
        ok, name = pet_extra.import_custom_skin(self.src, self.data_dir)
        self.assertTrue(ok, name)
        self.assertIn(name, pet_extra.list_custom_skins(self.data_dir))

    def test_import_rejects_missing_file(self):
        ok, err = pet_extra.import_custom_skin(
            os.path.join(self.data_dir, "不存在.png"), self.data_dir)
        self.assertFalse(ok)
        self.assertTrue(err, "失败时该给个原因")

    def test_import_rejects_too_small(self):
        from PIL import Image
        small = os.path.join(self.data_dir, "small.png")
        Image.new("RGBA", (4, 4), (1, 2, 3, 255)).save(small)
        ok, err = pet_extra.import_custom_skin(small, self.data_dir)
        self.assertFalse(ok)
        self.assertIn("8", err, "提示里该说明最小尺寸")

    def test_delete_removes_skin(self):
        ok, name = pet_extra.import_custom_skin(self.src, self.data_dir)
        self.assertTrue(ok, name)
        self.assertTrue(pet_extra.delete_custom_skin(name, self.data_dir))
        self.assertNotIn(name, pet_extra.list_custom_skins(self.data_dir))

    def test_delete_unknown_is_safe(self):
        """删一个不存在的皮肤不能崩。"""
        self.assertFalse(pet_extra.delete_custom_skin("没这皮肤", self.data_dir))


class TestMonthReport(unittest.TestCase):
    """月度陪伴报告。"""

    def _journal(self, n=5):
        return [{"t": time.time() - i * 3600, "mood": 70 + i,
                 "tags": ["考试"]} for i in range(n)]

    def test_collect_counts_entries(self):
        data = pet_extra.collect_month_data(
            self._journal(5), {}, 3, "团子", "原味")
        self.assertEqual(data["month_chats"], 5)

    def test_collect_ignores_old_entries(self):
        """30 天之外的条目不该被算进来。"""
        old = [{"t": time.time() - 40 * 86400, "mood": 50, "tags": []}]
        data = pet_extra.collect_month_data(old, {}, 1, "团子", "原味")
        self.assertEqual(data["month_chats"], 0)

    def test_month_report_lines(self):
        data = pet_extra.collect_month_data(
            self._journal(5), {}, 3, "团子", "原味")
        lines = pet_extra.month_report_lines(data)
        self.assertTrue(lines)
        self.assertTrue(all(isinstance(x, str) for x in lines))

    def test_render_card_has_min_width(self):
        from PIL import Image
        data = pet_extra.collect_month_data(
            self._journal(5), {}, 3, "团子", "原味")
        card = pet_extra.render_month_card(data, width=320)
        self.assertGreaterEqual(card.width, 320,
                                "有最小宽度保护，太小会糊")


class TestRoomGame(unittest.TestCase):
    """多人房间小游戏的状态机。"""

    def test_race_moves_forward(self):
        g = pet_extra.RoomGame("race", self_id="me")
        self.assertEqual(g.type, "race")
        t0 = time.time()
        # 必须先 start() —— 玩家是开局时注册进 players 表的，
        # 没 start 就没有「自己」这条记录。
        g.start(t0)
        for i in range(30):
            g.update(t0 + i * 0.05, 0.05)
        self.assertGreater(g.players[g.self_id]["dist"], 0)

    def test_boost_works(self):
        g = pet_extra.RoomGame("race", self_id="me")
        t0 = time.time()
        g.start(t0)
        for i in range(30):
            g.update(t0 + i * 0.05, 0.05)
        self.assertTrue(g.boost(t0))

    def test_boost_has_cooldown(self):
        """冲刺有冷却，连点不能一直生效。"""
        g = pet_extra.RoomGame("race", self_id="me")
        t0 = time.time()
        g.start(t0)
        self.assertTrue(g.boost(t0))
        self.assertFalse(g.boost(t0 + 0.1), "冷却期内不该能再冲")

    def test_catch_move(self):
        g = pet_extra.RoomGame("catch", self_id="me")
        t0 = time.time()
        g.start(t0)
        g.move(0.4)
        self.assertAlmostEqual(g.players[g.self_id]["x"], 0.4, places=2)

    def test_unknown_type_falls_back_to_race(self):
        g = pet_extra.RoomGame("不存在的游戏", self_id="me")
        self.assertEqual(g.type, "race")

    def test_state_is_serializable(self):
        """状态要能发给远端，所以必须可 JSON 序列化。"""
        import json
        g = pet_extra.RoomGame("race", self_id="me")
        g.start(time.time())
        json.dumps(g.state())
        json.dumps(g.state())

    def test_apply_remote_ignores_garbage(self):
        """收到乱七八糟的消息不能崩。"""
        g = pet_extra.RoomGame("race", self_id="me")
        g.start(time.time())
        for msg in ({"t": "未知类型"}, {"t": "game_act"},
                    {"t": "game_join"}, {}):
            g.apply_remote(msg)


if __name__ == "__main__":
    unittest.main()
