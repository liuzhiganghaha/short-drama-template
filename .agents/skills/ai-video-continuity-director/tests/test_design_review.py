"""三案在写分镜前验收，定案与反事实证据随原镜复核。"""

import tempfile
import unittest
from pathlib import Path

from test_director import SOURCE, SKILL
from design_review import (exploration_sheet, read_choices, read_beats, leaked_records,
                           counterfactual_errors)
from method_fixture import STORY, prepare
from method_review import run_stages
from director_lint import scene_text
from shot_review import inspect_shots
from validate_delivery import inspect


class DesignReviewTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        prepare(SOURCE, self.work)
        self.beats = read_beats((self.work / "场01-构思.md").read_text())
        self.location = self.work / "场01-勘景.md"
        self.options = self.location.read_text()
        self.review = self.work / "场01-逐镜核验.md"
        self.report = self.review.read_text()

    def test_three_options_per_turn_before_shots(self):
        blank = list(exploration_sheet(self.beats))
        self.assertEqual(sum(line.startswith("试拍｜") for line in blank), 6)
        self.assertTrue(read_choices("\n".join(blank), self.beats)[0])
        self.location.write_text(self.options.replace("试拍｜02B", "缺案｜02B"))
        path = self.work / "场01-分镜.md"
        path.unlink()
        self.assertIn("三案", str(run_stages(SOURCE, 1, self.work, "分镜", init=True)))
        self.assertFalse(path.exists())

    def test_reject_same_shot_with_changed_lens_and_identical_comparisons(self):
        a, b = [s.split("｜") for s in self.options.splitlines() if s.startswith(("试拍｜01A", "试拍｜01B"))]
        for swap in [
            ["纸筒的影子", "只拍灯下的侧脸"],
            ["板沿短暂遮住", "让身影被板沿短暂遮住，脚步继续靠近。"],
            ["身影被板沿", "85毫米特写让身影被板沿短暂遮住，脚步继续靠近"],
            b[2:4] + a[4:],
        ]:
            other = b.copy()
            other[2:2+len(swap)] = swap
            bad = self.options.replace("｜".join(b), "｜".join(other))
            self.assertTrue(read_choices(bad, self.beats)[0], swap)

    def test_reject_missing_axes_invalid_decision_or_unrelated_beat(self):
        for old, new in [
            ("试拍｜01B", "试拍｜01A"), ("听见来人却还认不清", ""),
            ("等候的笑意分两次收住", "增强情绪"), ("绕出板沿才确认来者", "同上"),
            ("板沿先藏人再接掌心藏笑", "绕出板沿才确认来者"),
            ("定案｜02C", "定案｜01C"), ("定案｜02C", "定案｜02D"),
            ("比选｜01｜两人抱筒", "比选｜01｜池屿俯身"),
            ("比先认人多一拍跟姑娘们等的时间", "比看影子更能听出距离在缩短"),
        ]:
            self.assertIn(old, self.options)
            self.assertTrue(read_choices(self.options.replace(old, new), self.beats)[0], old)

    def test_same_three_choices_cannot_be_reused_for_new_beat(self):
        rows = self.options.splitlines()
        first = [line for line in rows if line.startswith("试拍｜01")]
        second = [line for line in rows if line.startswith("试拍｜02")]
        bad = self.options
        for src, dest in zip(first, second):
            bad = bad.replace(dest, src.replace("试拍｜01", "试拍｜02"))
        self.assertIn("照搬", str(read_choices(bad, self.beats)[0]))

    def test_documented_example(self):
        doc = (SKILL / "references/导演任务与阶段验收.md").read_text()
        rows = doc.splitlines()
        beat = next(s.split("｜")[2:] for s in rows if s.startswith("比选｜01｜"))
        errors, choices = read_choices(doc, [beat])
        self.assertFalse(errors)
        row = next(s for s in rows if s.startswith("- [x] 导演选择｜20｜"))
        _, _, fact, _, _, effect, winner, evidence, alternative, loss = row.split("｜")
        self.assertEqual(fact, beat[0])
        self.assertIn(choices[winner], evidence)
        self.assertFalse(list(counterfactual_errors(choices[winner], alternative, effect, loss)))

    def test_changed_winner_invalidates_downstream_even_after_reseal(self):
        self.location.write_text(self.options.replace("定案｜01A", "定案｜01B"))
        self.assertIn("勘景", str(run_stages(SOURCE, 1, self.work)))
        self.assertFalse(run_stages(SOURCE, 1, self.work, "勘景", seal=True))
        self.assertIn("未采用", str(run_stages(SOURCE, 1, self.work, "分镜", seal=True)))

    def test_counterfactual_and_evidence_rejections(self):
        for old, new in [
            ("01A｜01·身影被板沿短暂遮住", "01A｜04·笑气闷在掌心"),
            ("01A｜01·身影被板沿短暂遮住", "01A｜01·镜头小幅横摇"),
            ("01A｜01·身影被板沿短暂遮住", "01C｜01·身影被板沿短暂遮住"),
            ("直接切到说话人的正脸", ""),
            ("直接切到说话人的正脸", "板沿短暂遮住"),
            ("看不到两人笑意收住的时差", "对观众没有任何影响"),
            ("看不到两人笑意收住的时差", "电影感和张力下降"),
            ("看不到两人笑意收住的时差", "直接切到说话人的正脸"),
            ("看不到两人笑意收住的时差", "让来人从脚步变成两人等待的回答"),
        ]:
            self.assertIn(old, self.report)
            self.review.write_text(self.report.replace(old, new))
            errors, _ = inspect_shots(scene_text(SOURCE, 1), "01", self.work, STORY)
            self.assertTrue(errors, new)
            self.assertTrue(run_stages(SOURCE, 1, self.work, "分镜", seal=True), new)

    def test_private_records_cannot_ship(self):
        self.assertFalse(leaked_records(SOURCE))
        for row in ["试拍｜01C｜声画", "定案｜01A", "- [x] 导演选择｜01-02｜依据"]:
            self.assertTrue(leaked_records(row))
            draft = self.work / "原镜.md"
            draft.write_text(SOURCE.replace("**空间与声音**", row + "\n\n**空间与声音**", 1))
            issues = inspect(draft, scene="01", draft=True)[2]
            self.assertTrue(any("内部清单" in str(issue) for issue in issues))
