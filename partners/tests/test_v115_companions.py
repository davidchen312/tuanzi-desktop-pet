"""v1.15.0：伙伴一起玩房间小游戏。

伙伴是本地 AI 玩家：开局时并入 RoomGame，由 update() 每帧替它们操作，
但不进网络快照（避免和另一台机器各自生成的 AI 玩家 id 撞车互相覆盖）。
"""

import time
import unittest

import pet_extra


class TestCompanionPlayers(unittest.TestCase):
    def _game(self, kind="race", now=None):
        g = pet_extra.RoomGame(kind, self_id="me")
        g.start(now or time.time(), companions=[
            {"id": "xiaolv", "name": "小绿", "color": (126, 200, 148)},
            {"id": "dahu", "name": "大虎", "color": (111, 139, 164)},
        ])
        return g

    def test_companions_joined_as_players(self):
        g = self._game()
        # 自己 + 2 只伙伴
        self.assertEqual(len(g.players), 3)
        self.assertIn("pet-xiaolv", g.players)
        self.assertIn("pet-dahu", g.players)
        self.assertIn("pet-xiaolv", g._ai_ids)

    def test_companion_name_and_color_kept(self):
        g = self._game()
        p = g.players["pet-dahu"]
        self.assertEqual(p["name"], "大虎")
        self.assertEqual(list(p["color"]), [111, 139, 164])

    def test_race_companion_auto_runs(self):
        """赛跑：AI 伙伴不用真人点也会自己冲刺、往前跑。"""
        g = self._game("race")
        t0 = time.time()
        for i in range(60):
            g.update(t0 + i * 0.05, 0.05)
        self.assertGreater(g.players["pet-xiaolv"]["dist"], 0,
                           "AI 伙伴应该自己往前跑")

    def test_catch_companion_chases_fish(self):
        """接鱼干：AI 伙伴会横向移动去追鱼。"""
        g = self._game("catch")
        g.fishes = [{"id": 1, "x": 0.92, "y": 0.2, "vy": 0.2, "alive": True}]
        # 别让新鱼干扰：只留这一条，看 AI 会不会追过去
        g._next_fish = 1e9
        t0 = time.time()
        for i in range(6):
            g.update(t0 + i * 0.05, 0.05)
        self.assertGreater(g.players["pet-xiaolv"]["x"], 0.5,
                           "AI 伙伴应朝鱼的方向移动")

    def test_companions_not_in_network_state(self):
        """AI 伙伴不上网，否则两端各自生成会撞车。"""
        g = self._game("race")
        ids = [p["id"] for p in g.state()["players"]]
        self.assertNotIn("pet-xiaolv", ids)
        self.assertNotIn("pet-dahu", ids)
        self.assertIn(g.self_id, ids)

    def test_companions_not_in_start_msg(self):
        """开局广播也不带 AI 伙伴，避免远端显示冻结的幽灵玩家。"""
        g = self._game("race")
        ids = [p["id"] for p in g.start_msg()["players"]]
        self.assertNotIn("pet-xiaolv", ids)

    def test_companions_join_ranking(self):
        """AI 伙伴能参与结算，出现在结果文案里。"""
        g = self._game("race")
        t0 = time.time()
        for i in range(int(g.duration / 0.05) + 2):
            g.update(t0 + i * 0.05, 0.05)
        self.assertTrue(g.ended)
        self.assertIn("小绿", g.result_text)

    def test_no_companions_still_works(self):
        """没伙伴时行为跟以前一样。"""
        g = pet_extra.RoomGame("race", self_id="me")
        g.start(time.time())
        self.assertEqual(len(g.players), 1)
        self.assertEqual(g._ai_ids, set())

    def test_remote_cannot_clobber_companion(self):
        """远端旧快照若含同名 id，也不能覆盖本地 AI 伙伴状态。"""
        g = self._game("race")
        g.players["pet-xiaolv"]["dist"] = 88.0
        g.apply_remote({"t": "game_state", "g": "race", "players": [
            {"id": "pet-xiaolv", "name": "冒牌", "dist": 0.0, "score": 0},
        ]})
        self.assertEqual(g.players["pet-xiaolv"]["dist"], 88.0)

    def test_race_companions_render_in_separate_lanes(self):
        """v1.15.1：赛跑色块必须分道画，不能被叠在第一道盖住。"""
        g = self._game("race")
        t0 = time.time()
        for i in range(60):
            g.update(t0 + i * 0.05, 0.05)
        img = pet_extra.draw_game_scene(
            g, 560, 320, self_id="__nobody__").convert("RGB")
        # 找到小绿(126,200,148)色块的横向范围
        xs = []
        for y in range(220, 260):
            for x in range(560):
                px = img.getpixel((x, y))
                if all(abs(px[i] - (126, 200, 148)[i]) < 12 for i in range(3)):
                    xs.append(x)
        self.assertTrue(xs, "应能看见伙伴的色块")
        # 第二只伙伴的色块应在更靠右的另一道，而不是和第一只重叠
        self.assertGreater(min(xs), 180, "伙伴色块不该挤在第一道（会盖住）")

    def test_skin_color_distinct(self):
        """v1.15.2：不同皮肤在游戏里必须是不同颜色，不能全是默认橙。"""
        table = {"薄荷": (0.82, 1.16, 1.02),
                 "樱桃红": (1.28, 0.38, 0.46),
                 "蓝猫": (0.84, 0.94, 1.16)}
        c1 = pet_extra.skin_color("薄荷", table)
        c2 = pet_extra.skin_color("樱桃红", table)
        c3 = pet_extra.skin_color("蓝猫", table)
        self.assertNotEqual(c1, c2)
        self.assertNotEqual(c2, c3)
        self.assertNotEqual(c1, (255, 150, 90), "不该再是默认橙色")
        self.assertNotEqual(c2, (255, 150, 90))
        # 薄荷偏绿：G 应明显高于 R
        self.assertGreater(c1[1], c1[0])
        # 樱桃红偏红：R 应明显高于 G
        self.assertGreater(c2[0], c2[1])

    def test_skin_color_unknown_falls_back(self):
        """未知/自制皮肤退回传入的 pet_color。"""
        self.assertEqual(pet_extra.skin_color("自制皮", {}, (20, 30, 40)),
                         (20, 30, 40))
        self.assertEqual(pet_extra.skin_color(None, {"x": (1, 1, 1)}, (7, 8, 9)),
                         (7, 8, 9))

    def test_bad_companion_ignored(self):
        g = pet_extra.RoomGame("race", self_id="me")
        g.start(time.time(), companions=[None, "x", {}, {"id": ""}])
        self.assertEqual(len(g.players), 1)


if __name__ == "__main__":
    unittest.main()