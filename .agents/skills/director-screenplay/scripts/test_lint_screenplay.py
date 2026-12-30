"""用临时输入验证交付、返工和文件保护。"""

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from lint_screenplay import validate

SCRIPT = Path(__file__).with_name("lint_screenplay.py")


class ScreenplayLint(unittest.TestCase):
    def setUp(self):
        self.raw = (
            '## 场一　商店　日　｜约 16 秒\n店员（轻声）："还留吗？"\n阿琴走开。\n阿琴："不留了。"'
        )
        example = (SCRIPT.parents[1] / "references" / "交付校验.md").read_text(encoding="utf-8")
        self.story = "## 场一　商店　日\n" + re.search(r"```markdown\n([\s\S]+?)```", example)[1]
        self.review = json.loads(re.search(r"```json\n([\s\S]+?)```", example)[1])

    def errors(self):
        return "\n".join(validate(self.raw, self.story, self.review))

    def test_example(self):
        self.assertEqual(self.errors(), "")

    def test_step_count_by_itself_does_not_locate_an_actor(self):
        for place in ("门旁", "仍在原处", "她身边", "往前挪了半步", "两步外"):
            with self.subTest(place=place):
                story = self.story.replace("一号柜台外角", place)
                self.review["人物"]["阿琴"][0] = place
                self.assertIn("地标含混", "\n".join(validate(self.raw, story, self.review)))

    def test_broken_drafts(self):
        for original, bad in [
            ("商店　日", "商店　日｜约 16 秒"),
            ("还留吗？", "还留吗。"),
            ("店员：“还留吗？”", ""),
            ("阿琴：“", "店员：“"),
            ("不留了。”", "不留了。”\n阿琴：“不留了。”"),
            ("轻声问", "开口"),
            ("手指从盒子上松开", "转身"),
            ("二号柜台前", "一号柜台前"),
            ("翻包的手停住了", "她还在翻包"),
            ("店员低下头", "**结束画面**\n店员低下头"),
            ("店员低下头", "合计：约十秒\n店员低下头"),
        ]:
            with self.subTest(bad=bad):
                self.assertTrue(validate(self.raw, self.story.replace(original, bad), self.review))

    def test_source_identity_and_pause(self):
        self.raw = '顾客（画外，气声，复用原声）："还有两秒。"\n灯亮了两秒。'
        self.story = "灯亮了两秒。\n顾客（画外，复用原声）：“还有两秒。”"
        self.review = {"开头到": "灯亮了两秒", "人物": {}, "空景": "灯亮了", "画外": {"顾客": "画外"}, "语气": ["复用原声"]}
        self.assertEqual(self.errors(), "")
        self.assertTrue(validate(self.raw, self.story.replace("灯亮了两秒", "灯亮了"), self.review))
        self.story = self.story.replace("（画外，复用原声）", "")
        self.assertIn("声源不符", self.errors())

    def test_hand_change(self):
        self.raw = self.raw.replace("阿琴走开", "店员右手压着盒子，阿琴走开")
        self.story = self.story.replace("手压着包好的盒子", "右手压着包好的盒子")
        self.review["手物"] = ["右手压着包好的盒子"]
        self.assertEqual(self.errors(), "")
        self.story = self.story.replace("右手压着", "左手压着")
        self.assertIn("手物", self.errors())
        self.review["手物"] = ["左手压着包好的盒子"]
        self.assertIn("缺少原稿指定", self.errors())

    def test_no_production_groups(self):
        for label in ("### 第01组", "第02组", "**第03组甲**", "### 第四组｜约 8 秒"):
            with self.subTest(label=label):
                story = self.story.replace("店员站在", label + "\n店员站在")
                self.assertIn("去掉组号", "\n".join(validate(self.raw, story, self.review)))
        self.assertIn("一个复核对象", "\n".join(validate(self.raw, self.story, [self.review])))

    def test_grouped_source_becomes_continuous(self):
        self.raw = '### 第01组\n店员："还留吗？"\n### 第02组｜约 8 秒\n阿琴："不留了。"'
        self.story = self.story.split("\n", 1)[1]
        self.assertEqual(self.errors(), "")

    def test_no_duration_limit(self):
        self.raw += "\n两人等了四十秒。"
        self.story += "\n两人等了四十秒。"
        self.assertEqual(self.errors(), "")
        self.story = self.story.replace("四十秒", "五秒")
        self.assertIn("等待", self.errors())

    def test_lost_actor(self):
        del self.review["人物"]["店员"]
        self.assertIn("缺站位和表演", self.errors())

    def test_no_clues(self):
        self.review["人物"]["阿琴"] = ["一号柜台外角", "不存在的神情"]
        self.review["语气"] = []
        for value in ("表演", "语气"):
            self.assertIn(value, self.errors())

    def test_vague_location(self):
        self.story = self.story.replace("一号柜台外角", "展板旁")
        self.review["人物"]["阿琴"][0] = "展板旁"
        self.assertIn("地标含混", self.errors())

    def test_distance_is_not_a_mark_even_if_review_omits_it(self):
        for phrase in ("天台玻璃门内几步", "离门几步远", "在门外几步的地方", "身后几步外", "站在几步之外"):
            with self.subTest(phrase=phrase):
                story = self.story.replace("店员站在", phrase + "，店员站在", 1)
                errors = validate(self.raw, story, self.review)
                self.assertTrue(any("用模糊步数定位" in error for error in errors))

    def test_position_in_late_entry_and_destination(self):
        self.raw = "门开了。阿琴走到柜台。"
        self.story = "门开了。阿琴在门内几步远的地方低着头，沿墙走了几步，停在桌边。"
        self.review = {"开头到": "门开了", "语气": [],
                        "后入": {"阿琴": "阿琴在门内"},
                        "人物": {"阿琴": ["门内", "低着头", "沿墙走", "桌边"]}}
        self.assertIn("用模糊步数定位", self.errors())
        self.assertIn("具体落点", self.errors())
        self.review["人物"]["阿琴"][3] = "走了几步"
        self.assertIn("具体落点", self.errors())

    def test_steps_in_movement_and_speech_are_preserved(self):
        self.raw = '阿琴走了两步，又往前挪了半步，追出几步。\n阿琴："离门几步远？"'
        self.story = ('阿琴背对门洞中央，与柜台靠窗的短边齐平，抬头看他。'
                      '她沿桌边走了两步，又往前挪了半步，追出几步，停在东门右侧门框下，轻声问。\n'
                      '阿琴：“离门几步远？”')
        self.review = {"开头到": "抬头看他", "语气": ["轻声问"],
                        "人物": {"阿琴": ["背对门洞中央，与柜台靠窗的短边齐平", "抬头看他",
                                           "沿桌边走了两步", "东门右侧门框下"]}}
        self.assertEqual(self.errors(), "")

    def test_opening_must_include_silent_person_before_new_action(self):
        self.review["开头到"] = "包好的盒子"
        self.assertIn("阿琴须在开场", self.errors())
        self.review["后入"] = {"店员": "店员抬眼看她"}
        self.assertIn("开场已经在场", self.errors())

    def test_opening_cannot_extend_past_dialogue(self):
        self.review["开头到"] = "背对店员站定"
        self.assertIn("首次对白前", self.errors())

    def test_reveal_after_voice(self):
        self.raw = '铃响了。\n小林："别走。"'
        self.story = '东门外铃响了。一个声音急急地喊。\n小林：“别走。”\n东门门槛上，小林喘着气。'
        self.review = {"开头到": "铃响了", "语气": ["急急地喊"],
                        "人物": {"小林": ["东门门槛上", "喘着气"]}}
        self.assertIn("小林须在开场", self.errors())
        self.review["后入"] = {"小林": "东门门槛上，小林喘着气"}
        self.assertEqual(self.errors(), "")

    def test_motion_can_continue_without_pause(self):
        self.raw = "她沿过道快步往东门走。"
        self.story = ("阿青站在西门内，沿过道快走，刚经过一号桌角。\n"
                      "她绕过纸箱，穿出东门。")
        self.review = {"开头到": "西门内",
                       "人物": {"阿青": ["西门内", "快走", "沿过道快走", "一号桌角", "绕过纸箱", "东门"]}}
        self.assertEqual(self.errors(), "")
        self.review["人物"]["阿青"][-1] = "西门内"
        self.assertIn("具体落点", self.errors())

    def test_source_transition(self):
        self.raw = "天亮。\n三年后。"
        self.story = "窗外天亮。\n三年后。窗外落雪。"
        self.review = {"空景": "窗外天亮", "开头到": "窗外天亮", "人物": {}, "转场": ["三年后"]}
        self.assertEqual(self.errors(), "")
        self.review["转场"] = ["窗外落雪"]
        self.assertIn("原稿转场", self.errors())

    def test_return_after_exit(self):
        self.raw = "小林出门，等灯亮了才回来。"
        self.story = ("小林在东门内，低头走出东门，消失在门外。\n"
                      "灯亮了，小林从西门进来，抬起头。")
        self.review = {"开头到": "在东门内",
                       "人物": {"小林": ["东门内", "低头", "走出东门", "门外", "从西门进来", "西门进来"]},
                       "再入": [["消失在门外", "小林从西门进来"]]}
        self.assertEqual(self.errors(), "")
        self.review["再入"][0].reverse()
        self.assertIn("顺序不符", self.errors())

    def test_publish(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, draft, review, output = [
                Path(tmp) / name for name in ("原始.md", "候选.md", "证据.json", "最终.md")
            ]
            source.write_text(self.raw, encoding="utf-8")
            review.write_text(json.dumps(self.review), encoding="utf-8")

            def run(story):
                draft.write_text(story, encoding="utf-8")
                return subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        SCRIPT,
                        source,
                        draft,
                        "--review",
                        review,
                        "--output",
                        output,
                    ],
                    capture_output=True,
                )

            self.assertEqual(run(self.story.replace("阿琴：“", "店员：“")).returncode, 1)
            self.assertFalse(output.exists())
            self.assertEqual(run(self.story).returncode, 0)
            self.assertEqual(run(self.story + "\n").returncode, 2)
            self.assertEqual(output.read_text(encoding="utf-8"), self.story)


if __name__ == "__main__":
    unittest.main()
