"""一组一份原文。只用合成剧情，不读任何项目资产。"""
from pathlib import Path
import tempfile
import unittest

from test_director import SKILL
from group_story import check_project, context, execution_only, verify
from check_h3_prompt import extract_group_block, check_fixed_dialogue_blocks

STORY = '## 场八　车站\n\n风起。她停下。\n\n甲：“等我。”\n\n车门合上。'


def group(key, excerpt, ids, line=""):
    rows = "\n".join(f"|{n}|{i}–{i+1}秒|等待|" for i,n in enumerate(ids))
    return f"""<!-- H3执行开始 -->
### 生成组 {key}｜车站

#### 最终原文

{excerpt}

#### 本组执行信息

- 生成模式：Ref2VA
- 音色核对｜甲｜S1｜A01｜音色
{line}
|执行镜号|组内正戏时间|执行说明|
|---|---|---|
{rows}
<!-- H3执行结束 -->

"""


A = group("08A", "风起。", ["01","02a"])
B = group("08B", '她停下。\n\n甲：“等我。”\n\n车门合上。', ["02b"], "- 对白核对 [Shot 1]：(S1)「等我。」")
PLAN = "## 场08 车站\n" + A + "### 镜头 01\n起风\n### 镜头 02\n停步\n" + B


class GroupStory(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.plan = base / "docs/场08_H3最终导演思考.md"
        self.story = base / "可拍剧情/最终稿/08场-最终可拍剧情.md"
        for path, value in ((self.plan, PLAN), (self.story, STORY)):
            path.parent.mkdir(parents=True)
            path.write_text(value)

    def test_group_only_once_and_continuation(self):
        self.assertEqual(list(check_project(PLAN, self.plan)), ["08A","08B"])
        a = context(self.plan, "08A")
        b = context(self.plan, "08B")
        self.assertEqual(a.count("#### 最终原文"), 1)
        self.assertEqual(a.count("### 镜头"), 2)
        self.assertNotIn("她停下。", a)
        self.assertIn("车门合上。", b)
        self.assertNotIn("### 镜头 01", b)
        self.assertEqual(b.count("### 镜头 02"), 1)

    def test_exact_coverage_and_no_per_shot_copy(self):
        for bad in [PLAN.replace("她停下。",""), PLAN.replace("风起。","风起。她停下。"),
                    PLAN.replace("风起。","风停。"), PLAN.replace("车门合上。",""),
                    PLAN.replace("#### 最终原文", "#### 摘要",1), PLAN + "#### 最终原文\n风起。",
                    PLAN.replace("### 镜头 02","### 镜头 02\n#### 最终原文"),
                    PLAN.replace("#### 最终原文","#### 最终原文\n#### 最终原文",1)]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                verify(bad, STORY)

    def test_new_draft_invalidates_selector_and_checker(self):
        self.story.write_text(STORY.replace("车门","门窗"))
        with self.assertRaises(ValueError):
            context(self.plan, "08B")
        self.story.unlink()
        with self.assertRaises(ValueError):
            check_project(PLAN,self.plan)
        self.assertFalse(check_project(execution_only(PLAN),self.plan))

    def test_dialogue_once_wrong_group_and_speaker(self):
        data, found, _ = extract_group_block(PLAN, "08B")
        self.assertTrue(found)
        self.assertNotIn("甲：“等我。”", data)
        utterance = '<Subject 1> (S1) says, <d>[Chinese] 等我。</d>'
        self.assertFalse(check_fixed_dialogue_blocks("[Shot 1] "+utterance, self.plan, "08B"))
        self.assertTrue(check_fixed_dialogue_blocks("[Shot 1] "+utterance*2, self.plan, "08B"))
        for bad in [PLAN.replace("甲｜S1", "乙｜S1"), PLAN.replace("「等我。」", "「等我！」"),
                    PLAN.replace("风起。", "风起。她停下。\n\n甲：“等我。”").replace(
                        "她停下。\n\n甲：“等我。”\n\n车门合上。", "车门合上。")]:
            with self.assertRaises(ValueError):
                verify(bad, STORY)

    def test_split_dialogue(self):
        a = group("08A", "甲：“等", ["01a"], "- 对白核对 [Shot 1]：(S1)「等」")
        b = group("08B", "我。”", ["01b"], "- 对白核对 [Shot 1]：(S1)「我。」")
        self.assertEqual(len(verify(a+b, '甲：“等我。”')), 2)
        with self.assertRaises(ValueError):
            verify(a+b.replace("「我。」","「等我。」"), '甲：“等我。”')
