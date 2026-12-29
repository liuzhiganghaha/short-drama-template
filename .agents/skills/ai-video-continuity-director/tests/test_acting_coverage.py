"""逐项核对原剧情中的无声反应及项目提示词的原文边界。"""
import unittest

from test_group_story import group
from group_story import check_prompt_story
from check_h3_prompt import extract_prompt_body
from shot_review import acting_cues, acting_errors


STORY = "夏宁脸上的笑收了，下意识握紧顾渺的手。"
FACE = "- [x] 表演｜收笑｜夏宁脸上的笑收了｜夏宁｜话落｜01｜1-2｜嘴角仍翘着｜夏宁嘴角落下，双唇合拢｜焦点守住嘴角｜双唇合拢"
HAND = "- [x] 表演｜手劲｜下意识握紧顾渺的手｜夏宁｜肩头绷紧｜02｜0-1｜指腹松搭｜夏宁指节扣紧，指腹压进手背｜焦点不离指节｜指腹压进手背"


def card(framing, initial, action, focus):
    return {"第一帧画面": f"**整体画面：** {framing}\n**夏宁（画左）**\n- **动作与接触：** {initial}\n**环境与光影：** 暖光。",
            "画面演变": action, "自然预估时长": "2秒", "景别": framing, "构图与焦点": focus}


class PerformanceTest(unittest.TestCase):
    def setUp(self):
        self.cards = {"01": card("脸部近景", "嘴角仍翘着", "话落，夏宁嘴角落下，双唇合拢。", "焦点守住嘴角"),
                      "02": card("手部特写", "指腹松搭", "肩头绷紧，夏宁指节扣紧，指腹压进手背。", "焦点不离指节")}

    def errors(self, report):
        return " ".join(acting_errors(self.cards, STORY, report))

    def test_source_drives_independent_checks(self):
        self.assertEqual(len(list(acting_cues(STORY))), 2)
        self.assertFalse(list(acting_cues('夏宁：“我摇头了吗？”')))
        self.assertFalse(self.errors(FACE + "\n" + HAND))
        self.assertIn("收笑", self.errors(HAND))
        self.assertIn("手劲", self.errors(FACE))
        self.assertIn("先后", self.errors(HAND + "\n" + FACE))

    def test_wrong_person_offscreen_result_only_or_too_late(self):
        for old, new in [("｜夏宁｜", "｜顾渺｜"), ("1-2", "1-3"), ("｜话落｜", "｜合拢｜"),
                         ("焦点守住嘴角", "指节"), ("双唇合拢", "笑已收")]:
            with self.subTest(new=new):
                self.assertTrue(self.errors(FACE.replace(old, new) + "\n" + HAND))
        self.cards["01"]["景别"] = "手部特写"
        self.assertIn("不可辨", self.errors(FACE + "\n" + HAND))

    def test_offscreen_text_does_not_restore_the_beat(self):
        for change in ("夏宁在画外收笑", "夏宁笑已经收了"):
            self.cards["01"]["画面演变"] = "话落，" + change
            row = FACE.replace("夏宁嘴角落下，双唇合拢", change).replace("双唇合拢", change[-2:])
            self.assertIn("不可辨", self.errors(row + "\n" + HAND))

    def test_deliberate_substitution_needs_a_comparison(self):
        row = FACE.replace("｜双唇合拢", "｜替代·通过·通过·通过")
        self.assertIn("留白", self.errors(row + "\n" + HAND))


class PromptExcerptTest(unittest.TestCase):
    def test_once_after_copy_block(self):
        src = group("08A", STORY, ["01"]).split("<!-- H3执行开始 -->")[1].strip()
        header = "## 提示词\n```text\ndetailed_description:\nA smile fades.\n```\n\n"
        footer = "## 最终原文\n\n" + STORY
        body, _, _, remarks, *_ = extract_prompt_body(header + footer)
        self.assertNotIn(STORY, body)
        check_prompt_story(header + footer, remarks, src)
        for bad in ("", footer + "\n" + footer, footer[:-1], footer.replace("夏宁", "顾渺")):
            with self.assertRaises(ValueError):
                check_prompt_story(header + bad, bad, src)
