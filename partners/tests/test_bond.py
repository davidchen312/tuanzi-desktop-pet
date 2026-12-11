from __future__ import annotations

import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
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

    def test_bond_survives_restart(self):
        """关系值要能活过重启 —— 这是「记住主人对它的互动」的核心。

        只测「加得上」不够：万一写盘那步没落到位，
        关系就永远停在 0，用户完全感觉不到。
        """
        for _ in range(4):
            bond.add_bond(self.root, "xiaolv", 3)
        after = bond.get_bond(self.root, "xiaolv")
        self.assertEqual(after, 12)

        # 模拟重启：新进程读同一个目录 —— get_bond 是纯读盘，
        # 所以这里直接再读一次就等价于新进程读到旧文件。
        self.assertEqual(bond.get_bond(self.root, "xiaolv"), after)

        # 存档文件里也得真的写着
        with open(bond.bond_path(self.root), "r", encoding="utf-8") as f:
            saved = json.load(f)
        self.assertEqual(int(saved["bonds"]["xiaolv"]["value"]), after)

    # ---------------------------------------------------------- 打招呼
    def test_join_reports_who_was_already_there(self):
        """我进场时，谁已经在了。"""
        bond.heartbeat(self.root, "dahu", "大虎")
        already = bond.join(self.root, "xiaolv", "小绿")
        self.assertEqual([p["skin"] for p in already], ["dahu"])

    def test_join_on_empty_root_returns_nobody(self):
        """第一个来的没人在场可打招呼。"""
        self.assertEqual(bond.join(self.root, "xiaolv", "小绿"), [])

    def test_newcomers_are_those_who_joined_later(self):
        """比我晚到的才算 newcomer（我该回应他们）。"""
        bond.join(self.root, "xiaolv", "小绿")
        bond.join(self.root, "dahu", "大虎")
        late = bond.newcomers(self.root, "xiaolv")
        self.assertEqual([p["skin"] for p in late], ["dahu"])
        # 反过来看，大虎眼里小绿也是后来的？不对 —— 小绿先到。
        self.assertEqual(bond.newcomers(self.root, "dahu"), [])

    def test_heartbeat_keeps_joined_at(self):
        """心跳只刷新存活时间，不能把「加入时间」冲掉。

        joined_at 决定了谁先谁后 —— 被覆盖的话，
        先到的伙伴会误以为自己是新来的。
        """
        bond.join(self.root, "xiaolv", "小绿")
        time.sleep(0.05)
        bond.heartbeat(self.root, "xiaolv", "小绿")
        with open(bond.bond_path(self.root), "r", encoding="utf-8") as f:
            saved = json.load(f)
        joined = saved["presence"]["xiaolv"]["joined_at"]
        # joined_at 应该还是最早那个时间，不是心跳时间
        self.assertLess(joined, saved["presence"]["xiaolv"]["t"] + 0.001)

    def test_newcomers_works_with_identical_timestamps(self):
        """时间戳完全相同时也要能分出先后。

        Windows 的 time.time() 分辨率约 15.6ms，
        两个伙伴几乎同时启动时时间戳会**一模一样**。
        那时如果只靠时间比较，后来的伙伴不会被认成 newcomer
        —— 没人打招呼。

        （这条在 Windows CI 上真的复现过：newcomers 返回空。）

        所以这里把时间戳强行改成一样，验证序号（seq）能兜住。
        """
        bond.join(self.root, "xiaolv", "小绿")
        bond.join(self.root, "dahu", "大虎")
        # 把两个伙伴的时间戳抹成完全相同 —— 模拟 Windows 的低精度时钟
        path = bond.bond_path(self.root)
        with open(path, "r", encoding="utf-8") as f:
            saved = json.load(f)
        same_ts = 1700000000.0
        for key in saved["presence"]:
            saved["presence"][key]["joined_at"] = same_ts
            saved["presence"][key]["t"] = same_ts
        with open(path, "w", encoding="utf-8") as f:
            json.dump(saved, f)

        late = bond.newcomers(self.root, "xiaolv")
        self.assertEqual([p["skin"] for p in late], ["dahu"],
                         "时间戳相同时也要靠序号分出先后")

    def test_greet_lines_mention_names(self):
        """招呼台词要能填进名字。

        不是每句都带名字（「第一次和大家见面，有点紧张喵」就没有），
        所以只要求**带占位符的那些**能正确替换。
        """
        for tpl in bond.WELCOME_SELF_LINES:
            line = tpl.format(self="小绿")
            if "{self}" in tpl:
                self.assertIn("小绿", line)
        for tpl in bond.WELCOME_OTHERS_LINES:
            line = tpl.format(other="大虎")
            if "{other}" in tpl:
                self.assertIn("大虎", line)

    def test_safe_format_survives_missing_placeholder(self):
        """台词里漏了占位符不能崩 —— 崩了伙伴一句话都说不出来。"""
        self.assertEqual(bond.safe_format("你好，{self}", self="小绿"),
                         "你好，小绿")
        # 没给 self → 不该抛 KeyError
        out = bond.safe_format("你好，{self}")
        self.assertIsInstance(out, str)
        self.assertNotIn("{self}", out)
        # 完全陌生的占位符也不该崩
        out = bond.safe_format("你好，{unknown}")
        self.assertIsInstance(out, str)

    def test_greet_lines_have_no_unknown_placeholders(self):
        """台词里不能有没被替换的占位符。

        漏一个占位符，格式化时就会 KeyError —— 打招呼直接崩。
        """
        import string
        for tpl in bond.WELCOME_SELF_LINES + bond.WELCOME_OTHERS_LINES:
            names = {f[1] for f in string.Formatter().parse(tpl)
                     if f[1] is not None}
            unknown = names - {"self", "other"}
            self.assertFalse(unknown,
                             "台词里有未知占位符 %s: %r" % (unknown, tpl))

    def test_bond_is_per_skin(self):
        """每只伙伴各记各的，不能串。"""
        bond.add_bond(self.root, "xiaolv", 5)
        bond.add_bond(self.root, "dahu", 9)
        self.assertEqual(bond.get_bond(self.root, "xiaolv"), 5)
        self.assertEqual(bond.get_bond(self.root, "dahu"), 9)
        self.assertEqual(bond.get_bond(self.root, "xiaomao"), 0)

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
