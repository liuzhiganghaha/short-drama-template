"""用导演样稿检验逐镜退回、复查和正式组装。"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_director import SKILL, SOURCE, PLAN
from director_lint import scene_text
from director_cards import read_cards
from method_fixture import STORY, prepare
from method_review import run_stages
from shot_review import blockers, files, group_blockers, inspect_shots, placement_errors, source_errors, verify


class ShotReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.body = scene_text(SOURCE, 1)
        self.cards = list(read_cards(self.body))
        prepare(SOURCE, self.work)
        self.story, self.review, *_ = files(self.work, "01")
        self.report = self.review.read_text()

    def problems(self, **fields):
        return " ".join(msg for _, msg in blockers([dict(self.cards[1], **fields)]))

    def test_missing_camera_focus_and_acting(self):
        self.assertFalse(list(blockers(self.cards)))
        for body, issue in [
            ("朋友抿唇。焦点留在嘴角。", "镜头如何"),
            ("镜头固定，朋友抿唇。", "焦点保持"),
            ("机位固定，焦点留在眼睛。\n> 池屿：再等等。", "表演"),
            ("机位固定，焦点留在眼睛。表演照剧本。", "引用其他章节"),
            ("镜头自然，焦点留在眼睛。朋友抿唇。", "镜头如何"),
        ]:
            with self.subTest(body=body):
                self.assertIn(issue, self.problems(画面演变=body))
        self.assertIn("冲突", self.problems(画面演变="镜头横移，焦点移到筒口。朋友抬眼。", 运镜="机位固定"))

    def test_still_camera_and_empty_scene(self):
        self.assertFalse(self.problems(画面演变="镜头固定。笑僵在嘴边，焦点移到筒口。", 运镜="固定"))
        self.assertFalse(self.problems(第一帧画面="**整体画面：** 空镜，门上半幅清晰。\n**环境与光影：** 窗光。",
                                     画面演变="机位固定，门缝一直清楚。暗处只有风声。", 运镜="固定", 构图与焦点="门缝清楚"))

    def test_no_empty_opening_and_no_camera_only(self):
        self.assertTrue(list(placement_errors("空镜，玻璃门外灯亮。", [], True)))
        self.assertFalse(list(placement_errors("用户指定空镜，玻璃门外灯亮。", [], True)))
        self.assertFalse(list(placement_errors("空镜，天台无人。", [], False)))
        self.assertTrue(list(placement_errors("近景，桌侧肩高横看两人，75毫米。框下沿截到锁骨，左前的甲下颌略虚，右后乙眼角清楚。",
                                              [("甲", ""), ("乙", "")], True)))
        self.assertTrue(list(placement_errors("画左前景甲靠着门站立。", [("甲", ""), ("车", "，道具")])))

    def test_groups_must_locate_every_principal(self):
        self.assertFalse(list(group_blockers(PLAN, self.cards)))
        for wrong in [PLAN.replace("- 场首｜", "- 备注｜"),
                      PLAN.replace("入点 01A → 01B｜", "入点 01A → 01B｜同上。\n"),
                      PLAN.replace("画左前景高个姑娘和工作室朋友", "画左前景高个姑娘和同伴")]:
            self.assertNotEqual(wrong, PLAN)
            self.assertTrue(list(group_blockers(wrong, self.cards)))

    def test_incompatible_frame_side(self):
        frame = self.cards[1]["第一帧画面"].replace("高个姑娘在画左前景", "高个姑娘在画右前景")
        self.assertIn("站位矛盾", self.problems(第一帧画面=frame))

    def test_missing_dialogue_and_placeholder_filmcraft(self):
        self.assertTrue(list(source_errors(self.cards, "池屿：“明天见。”")))
        self.assertIn("超过本镜", self.problems(画面演变="机位固定，焦点留在眼里。朋友等足20秒。"))
        self.assertIn("空泛说明", self.problems(剪辑切点="自然切换"))
        self.assertIn("空泛说明", self.problems(光影="电影感"))
        self.assertIn("缺本句开口演法", self.problems(画面演变="机位固定，焦点留在眼里。朋友抬眼。\n> 朋友：啊？\n> 池屿：好。"))

    def test_missing_beats_even_if_span_covers_scene(self):
        lines = self.report.splitlines()
        choices = [s for s in lines if s.startswith("- [x] 导演选择")]
        first, second = [row.split("｜") for row in choices]
        first[1], first[4] = "01-04", second[4]
        combined = self.report.replace(choices[0], "｜".join(first)).replace(choices[1], "")
        self.review.write_text(combined)
        errors = run_stages(SOURCE, 1, self.work, "分镜", seal=True)
        self.assertTrue(any("未按构思逐段兑现" in problem for problem in errors), errors)

    def test_missing_dialogue_receipt_and_missing_beat_at_conception(self):
        bad = "\n".join(x for x in self.report.splitlines() if not x.startswith("- [x] 说听02.1"))
        self.assertIn("缺逐句", str(list(verify(self.body, STORY, "01", bad))))
        plan = self.work / "场01-构思.md"
        plan.write_text(plan.read_text().split("戏段｜")[0])
        self.assertIn("缺戏段", str(run_stages(SOURCE, 1, self.work, "构思", seal=True)))

    def test_first_frame_crop(self):
        frame = self.cards[1]["第一帧画面"]
        self.assertIn("脚在裁切外", self.problems(第一帧画面=frame.replace("整体画面：**", "整体画面：** 下沿到大腿，").replace("造型与站位：**", "造型与站位：** 双脚朝门，")))
        frame = "**整体画面：** 中景，裁至肘，双人同清。\n**甲（画左，面部特写）**\n**乙（画右，面部特写）**\n**环境与光影：** 天光。"
        self.assertIn("裁切冲突", self.problems(第一帧画面=frame))

    def test_evidence_must_match_correct_field(self):
        for old, new in [
            ("／池屿＝玻璃门边＋双手空＋嘴角平放", ""),
            ("高个姑娘＝板后靠里＋下端贴腹＋抿着笑", "高个姑娘＝板后靠里＋下端贴腹"),
            ("＋抿着笑", "＋眉梢扬起"),
            ("＋抿着笑", "＋下端贴腹"),
            ("机位固定", "焦点"),
            ("朋友眉心拢起", "再等等"),
            ("朋友眉心拢起", "机位固定"),
            ("焦点随收音移回画左", "焦点"),
            ("朋友低声问", "根本没有这句话"),
            ("肩缝里只见一小片衣襟", "朋友眼睛最清楚"),
            ("板沿掩掉来人，先用脚步给出距离", "检查通过"),
            ("板沿掩掉来人，先用脚步给出距离", "问题说完等清楚看见池屿才开口"),
            ("｜小幅下摇｜笑气", "｜池屿俯身｜笑气"),
            ("｜小幅下摇｜笑气", "｜机位固定｜笑气"),
            ("以肩线间隙容下低语者的脸", "增强电影感"),
            ("03-04｜池屿俯身", "04-04｜池屿俯身"),
            ("朋友眉心拢起\n- [x] 说听", "原剧没有反应\n- [x] 说听"),
        ]:
            with self.subTest(old=old, new=new):
                bad = self.report.replace(old, new)
                self.assertNotEqual(self.report, bad)
                self.assertTrue(list(verify(self.body, STORY, "01", bad)))
        self.assertTrue(list(verify(self.body, STORY, "01", self.report.split("- [x] 导演选择")[0])))

    def test_changed_story_or_shot(self):
        self.assertFalse(inspect_shots(self.body, "01", self.work, STORY)[0])
        self.assertTrue(inspect_shots(self.body, "01", self.work, STORY + "改")[0])
        self.assertTrue(inspect_shots(self.body + "改", "01", self.work)[0])
        self.review.write_text(self.report.replace("先用脚步给出距离", "根据脚步听见距离"))
        self.assertTrue(run_stages(SOURCE, 1, self.work))

    def test_assembly_and_seal_refuse_missing_sheet(self):
        src = self.work / "原镜.md"
        dest = self.work / "场01.md"
        src.write_text(SOURCE)
        self.review.unlink()
        self.assertTrue(run_stages(SOURCE, 1, self.work, "分镜", seal=True))
        r = subprocess.run([sys.executable, "-B", SKILL / "scripts/copy_scene.py",
                            src, "01", self.work / "增补.md", dest], text=True, capture_output=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("缺逐镜核验", r.stderr)
        self.assertFalse(dest.exists())

    def test_check_live_source_at_seal(self):
        src = self.work / "原镜.md"
        live = self.work / "最终可拍剧情.md"
        src.write_text(SOURCE)
        live.write_text(STORY + "另一版本")
        r = subprocess.run([sys.executable, "-B", SKILL / "scripts/method_review.py", src,
                            "--stage", "分镜", "--work", self.work, "--scene", "01",
                            "--story", live], text=True, capture_output=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("采用剧情已经更改", r.stdout)
