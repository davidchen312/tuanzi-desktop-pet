from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pet import bond


class BondTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="tuanzi_bond_test_"))

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    # ---------------------------------------------------------- 在场
    def test_peers_see_each_other(self):
        bond.heartbeat(self.root, "xiaolv", "小绿")
        bond.heartbeat(self.root, "dahu", "大虎")
        peers = bond.peers(self.root, "xiaolv")
        self.assertEqual(len(peers), 1)
        self.assertEqual(peers[0]["skin"], "dahu")

    def test_leave_removes_from_roster(self):
        bond.heartbeat(self.root, "xiaolv", "小绿")
        bond.heartbeat(self.root, "dahu", "大虎")
        bond.leave(self.root, "dahu")
        self.assertEqual(bond.peers(self.root, "xiaolv"), [])

    def test_stale_presence_expires(self):
        bond.heartbeat(self.root, "xiaolv", "小绿")
        bond.heartbeat(self.root, "dahu", "大虎")
        # 把大虎的心跳改到很久以前 —— 相当于它崩了没退出
        path = bond.bond_path(self.root)
        state = bond._read_state(path)
        state["presence"]["dahu"]["t"] = 1.0
        bond._write_state(path, state)
        self.assertEqual(bond.peers(self.root, "xiaolv"), [])

    # ---------------------------------------------------------- 关系值
    def test_bond_accumulates(self):
        for _ in range(5):
            bond.add_bond(self.root, "xiaolv", 3)
        self.assertEqual(bond.get_bond(self.root, "xiaolv"), 15)

    def test_bond_tiers(self):
        self.assertEqual(bond.bond_tier(0), 0)
        self.assertEqual(bond.bond_tier(15), 1)
        self.assertEqual(bond.bond_tier(50), 2)
        self.assertEqual(bond.bond_tier(120), 3)

    def test_bond_line_only_when_close(self):
        self.assertEqual(bond.bond_line(5), "")
        self.assertNotEqual(bond.bond_line(120), "")

    # ---------------------------------------------------------- 台词
    def test_chitchat_addresses_the_other_one(self):
        """搭话要称呼对方 —— 反了就成了「小绿，你比上次胖了」由小绿自己说。"""
        line = bond.chitchat_line("小绿", "大虎")
        self.assertIn("大虎", line)

    # ---------------------------------------------------------- 健壮性
    def test_broken_file_is_ignored(self):
        with open(bond.bond_path(self.root), "w", encoding="utf-8") as f:
            f.write("{ 这不是 json")
        self.assertEqual(bond.peers(self.root, "xiaolv"), [])
        self.assertEqual(bond.get_bond(self.root, "xiaolv"), 0)

    def test_concurrent_processes_do_not_overwrite_each_other(self):
        """多进程并发写不能互相覆盖。

        没有文件锁时，实测三个进程各写 30 次之后在场名单是**空的** ——
        后写的把先写的整个覆盖掉了。
        """
        code = (
            "import sys\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "from pet import bond\n"
            "root, skin = sys.argv[2], sys.argv[3]\n"
            "for _ in range(20):\n"
            "    bond.heartbeat(root, skin, skin)\n"
            "    bond.add_bond(root, skin, 1)\n"
        )
        procs = [
            subprocess.Popen([sys.executable, "-c", code, str(ROOT), str(self.root), s])
            for s in ("xiaolv", "dahu", "xiaomao")
        ]
        for p in procs:
            p.wait()

        skins = sorted(p["skin"] for p in bond.peers(self.root, "xiaolv"))
        self.assertEqual(skins, ["dahu", "xiaomao"])
        for s in ("xiaolv", "dahu", "xiaomao"):
            self.assertEqual(bond.get_bond(self.root, s), 20)

        # 文件必须始终是合法 JSON
        with open(bond.bond_path(self.root), "r", encoding="utf-8") as f:
            json.load(f)


if __name__ == "__main__":
    unittest.main()
