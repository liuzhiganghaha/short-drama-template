"""状态表必须与当前原镜和每个执行区间一致。"""
import tempfile
import unittest
from pathlib import Path

from test_director import PLAN, SKILL
from scene_state import ShotState, shot_states
from state_gate import validate_state, transfers, paired_evidence

TABLE = (SKILL / "references/场01_展板后状态表示例.md").read_text()


class StateGateTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "场01_人物状态表.md"

    def test_missing_or_bad_rows(self):
        with self.assertRaisesRegex(ValueError, "缺人物状态表"):
            validate_state(PLAN, self.path)
        for old, new, error in [
            ("场01｜展板后", "场02｜展板后", "表头场号"),
            ("10–21 秒", "13–24 秒", "正戏时段"),
            ("- 承接：01A", "- 承接：初始", "跳过"),
            ("- 首个变化：池屿向板沿走近。", "- 首个变化：同上", "空泛"),
            ("R02 高个姑娘|造型与知情", "R02 高个姑娘|别项", "缺造型与知情"),
            ("R02 高个姑娘", "R02 其他人", "初始漏掉"),
            ("「池屿闭唇」", "「指向错镜」", "缺对应原镜短引"),
            ("抬眼对上池屿，嘴唇微张", "同上", "缺可继承"),
        ]:
            with self.subTest(old=old):
                bad = TABLE.replace(old, new)
                self.assertNotEqual(TABLE, bad)
                self.path.write_text(bad)
                with self.assertRaisesRegex(ValueError, error):
                    validate_state(PLAN, self.path)

    def test_duplicated_and_missing_events(self):
        lines = TABLE.splitlines()
        i = next(i for i, v in enumerate(lines) if v.startswith("|01·板沿"))
        self.path.write_text("\n".join(lines[:i] + [lines[i]] + lines[i:]))
        with self.assertRaisesRegex(ValueError, "重复覆盖"):
            validate_state(PLAN, self.path)
        self.path.write_text("\n".join(v for v in lines if not v.startswith("|03·")))
        with self.assertRaisesRegex(ValueError, "未记变化"):
            validate_state(PLAN, self.path)

    def test_matching_object_and_field(self):
        self.path.write_text(TABLE)
        _, groups = validate_state(PLAN, self.path)
        state = shot_states(groups["01B"])["04"]
        self.assertTrue(paired_evidence(state, "R03＝右手搭在筒口→右手掌轻覆"))
        for pair in ["R02＝右手搭在筒口→右手掌轻覆", "R03＝右手掌轻覆→右手搭在筒口",
                     "R03＝右手搭在筒口→抿嘴忍笑", "R01＝仍然俯身→不存在"]:
            self.assertFalse(paired_evidence(state, pair))

    def test_transfer_requires_three_sides(self):
        opening = {("D03 手机", "状态"): ("甲右手持机", "", "")}
        registry = {"D03 手机": set()}
        rows = [("递机", "R01 甲", "双手", "右手交出D03", ""),
                ("递机", "R02 乙", "双手", "左手接稳D03", ""),
                ("递机", "D03 手机", "状态", "乙左手持机", "")]
        def errors(events):
            return list(transfers("01B/04", ShotState(opening, events, {}),
                                  {"画面演变": "甲递出手机，乙接稳。"}, registry))
        self.assertFalse(errors(rows))
        for i in range(3):
            self.assertTrue(errors(rows[:i] + rows[i+1:]))
        self.assertTrue(errors([]))
        self.assertTrue(errors(rows[:2] + [("递机", "D03 手机", "状态", "甲仍拿着", "")]))
