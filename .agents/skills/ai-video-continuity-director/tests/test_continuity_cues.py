"""组内动作、下一段起态、情绪和提示词必须在同一时间点上。"""
from pathlib import Path
import tempfile
import unittest

from test_group_story import group
from scene_state import ShotState
from continuity_cues import source_checks, check_groups, prompt_proofs


ORIGINAL = """## 场九 前厅

### 第01组
她偏头，眼角湿了。

### 第02组
夏宁脸偏向右肩。她蹭了两下。

### 第03组
她的脸还偏着，睫毛上挂着泪。夏宁把脸转回来。

### 第04组
两个人已经对视。
"""
NOTES = """- 现场站位｜父亲在她身后托着背。
- 表演承接｜脸还偏向右肩，气息不稳。"""
PLAN = group("09A", "夏宁脸偏向右肩。", ["01"], NOTES) + group("09B", "她蹭了两下。", ["02"], NOTES)
SOURCE = """- 对照原稿：剧情.md
- 剧情核对｜09A/01｜起态｜R02｜视线与表演｜前文｜她偏头｜偏向右肩
- 剧情核对｜09A/01｜起态｜R02｜视线与表演｜本段｜夏宁脸偏向右肩｜偏向右肩
- 剧情核对｜09B/02｜落态｜R02｜视线与表演｜后文｜脸还偏着｜睫毛上挂着泪
- 留给后文｜夏宁把脸转回来｜脸还偏着
"""


class ContinuityCuesTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "人物状态表.md"
        self.story = self.path.with_name("剧情.md")
        self.story.write_text(ORIGINAL)
        self.actor = ("R02 夏宁", "视线与表演")
        start = {self.actor: ("脸偏向右肩", "", "")}
        end = {self.actor: ("脸还偏着，睫毛上挂着泪", "", "")}
        self.states = {"09A/01": ShotState(start, [], start), "09B/02": ShotState(start, [], end)}
        self.cards = {"02": {"剪辑切点": "脸还偏着。", "画面演变": "她蹭了两下。"}}

    def check(self, source=SOURCE):
        source_checks(source, self.path, PLAN, self.states, self.cards)

    def test_partial_story_split_independent_of_video_groups(self):
        self.check()
        # 后一组也出现相似动作，不能借更远的证据覆盖紧邻段落。
        for bad in [SOURCE.replace("｜后文｜脸还偏着", "｜后文｜两个人已经对视"),
                    SOURCE.replace("｜后文｜脸还偏着", "｜本段｜脸还偏着"),
                    SOURCE.replace("｜落态｜R02", "｜落态｜R07"),
                    SOURCE.replace("｜视线与表演｜后文", "｜双手｜后文"),
                    SOURCE.split("- 留给后文")[0], SOURCE.replace("前文", "本段")]:
            with self.assertRaises(ValueError):
                self.check(bad)

    def test_next_action_cannot_be_performed_early(self):
        self.cards["02"]["画面演变"] += "夏宁把脸转回来。"
        with self.assertRaisesRegex(ValueError, "提前"):
            self.check()

    def test_outgoing_pose_and_cut_both_checked(self):
        self.cards["02"]["剪辑切点"] = "两人重新对视。"
        with self.assertRaisesRegex(ValueError, "剪点"):
            self.check()
        self.cards["02"]["剪辑切点"] = "脸还偏着。"
        self.states["09B/02"].final[self.actor] = ("已经转脸", "", "")
        with self.assertRaisesRegex(ValueError, "不衔接"):
            self.check()

    def test_whole_story_without_external_context(self):
        self.story.write_text("夏宁脸偏向右肩。她蹭了两下。")
        self.check(SOURCE.splitlines()[0] + "\n" + SOURCE.splitlines()[2] +
                   "\n- 剧情核对｜09B/02｜落态｜R02｜视线与表演｜本段｜蹭了两下｜睫毛上挂着泪")

    def test_no_missing_group_context(self):
        for key in ("现场站位", "表演承接"):
            with self.assertRaisesRegex(ValueError, key):
                check_groups(PLAN.replace(key, "略", 1), {})

    def test_only_own_shot_can_satisfy_prompt_evidence(self):
        header = "- 接戏核对 01｜门框反光｜还偏着脸"
        shots = {1: "门框反光，她还偏着脸。", 2: "海面反光。"}
        prompt_proofs(header, shots, PLAN, "09A")
        for bad in ["", header.replace("01", "02"), header.replace("门框", "海面"),
                    header.replace("还偏着脸", "已经转脸")]:
            with self.assertRaises(ValueError):
                prompt_proofs(bad, shots, PLAN, "09A")
        shots[1] = "门框反光。<d>还偏着脸</d>"
        with self.assertRaises(ValueError):
            prompt_proofs(header, shots, PLAN, "09A")
