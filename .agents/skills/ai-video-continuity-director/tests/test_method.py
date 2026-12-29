"""逐步添加场头、勘景和实际分镜，验证阶段检查与改稿后的失效范围。"""

import subprocess
import sys
import tempfile
import unittest

from pathlib import Path
from test_director import PLAN, SOURCE, SKILL
from method_fixture import complete, prepare, prepare_shots
from method_review import STAGES, run_stages, scope, check_rows


class MethodTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src = self.root / "原镜.md"

    def run_stage(self, stage, *args):
        r = subprocess.run(
            [
                sys.executable,
                "-B",
                SKILL / "scripts/method_review.py",
                self.src,
                "--work",
                self.root,
                "--scene",
                "01",
                "--stage",
                stage,
                *args,
            ],
            text=True,
            capture_output=True,
        )
        self.assertNotIn("Traceback", r.stderr)
        return r.returncode

    def test_progressive_assembly(self):
        self.assertEqual(set().union(*STAGES.values()), set(range(1, 19)))
        self.assertEqual(sum(map(len, STAGES.values())), 30)
        self.src.write_text(SOURCE.split("**空间与声音**")[0])
        self.assertEqual(self.run_stage("勘景", "--init"), 2)
        self.assertFalse((self.root / "场01-勘景.md").exists())
        for stage in STAGES:
            if stage == "勘景":
                self.src.write_text(SOURCE.split("### 镜头 01")[0])
            if stage == "分镜":
                self.src.write_text(SOURCE)
                prepare_shots(SOURCE, self.root)
            self.assertEqual(self.run_stage(stage, "--init"), 0)
            self.assertEqual(self.run_stage(stage), 2)
            complete(self.root / f"场01-{stage}.md", stage)
            self.assertEqual(self.run_stage(stage), 0)
        self.assertFalse(run_stages(SOURCE, 1, self.root))
        self.assertEqual(self.run_stage("构思", "--init"), 2)
        self.src.write_text(PLAN)
        self.assertEqual(self.run_stage("复看"), 2)

    def test_missing_blank_copied_and_false_quotes(self):
        prepare(SOURCE, self.root)
        stage = "分镜"
        note = (self.root / "场01-分镜.md").read_text()
        from method_review import dimensions
        from director_lint import scene_text

        anchors, _ = scope(scene_text(SOURCE, "01"), stage)
        for bad in [
            note.replace("[x] 03", "[ ] 03"),
            note.replace("05 机位与拍摄角度", "06 景深与焦点控制"),
            note.replace("真人俯身", "人物俯身").replace("固定距离", "找不到的证据"),
            note.replace("｜01｜小幅横摇", "｜04｜小幅横摇"),
            note.replace("｜已采用｜", "｜看过了｜", 1),
            note.replace("走近后可同时读到三人距离", "检查通过"),
            note.replace("走近后可同时读到三人距离", "等她绕出板沿再停住"),
            note.replace("已采用", "本场不适用").replace(
                "已考虑，选择克制", "本场不适用"
            ),
            "\n".join(
                line for line in note.splitlines() if not line.startswith("- [x] 08")
            ),
        ]:
            with self.subTest(
                change=[
                    line for line in bad.splitlines() if line not in note.splitlines()
                ]
            ):
                self.assertNotEqual(note, bad)
                self.assertTrue(list(check_rows(stage, bad, dimensions(), anchors)))
        # 允许克制和有具体依据的不适用，绝不强制上器材或换焦。
        valid = note.replace(
            "已采用｜03｜固定距离", "本场不适用｜03｜固定距离"
        ).replace(
            "保留机位，靠真人俯身改变面部占比", "本次只校准已有取景，焦段由采用机位锁定"
        )
        self.assertFalse(list(check_rows(stage, valid, dimensions(), anchors)))

    def test_dependencies(self):
        prepare(SOURCE, self.root)
        for old, new, stage in [
            ("展板藏人", "板后藏人", "构思"),
            ("肩距约一掌", "肩距约半掌", "勘景"),
            ("笑气闷在掌心", "笑声闷在掌心", "分镜"),
        ]:
            errors = run_stages(SOURCE.replace(old, new), 1, self.root)
            self.assertTrue(errors and stage in errors[0])
        self.assertFalse(run_stages(SOURCE + "\n## 场02 其他场次\n", 1, self.root))
        sheet = self.root / "场01-分镜.md"
        sheet.write_text(sheet.read_text().replace("再停住", "再停稳"))
        self.assertIn("分镜", run_stages(SOURCE, 1, self.root)[0])
        self.assertFalse(run_stages(SOURCE, 1, self.root, "分镜", seal=True))
        self.assertIn("复看", run_stages(SOURCE, 1, self.root)[0])
        self.assertFalse(run_stages(SOURCE, 1, self.root, "复看", seal=True))
