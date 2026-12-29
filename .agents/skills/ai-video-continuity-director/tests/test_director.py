"""使用正式示例的临时副本，不写项目场稿或调用生成服务。"""

import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
from validate_delivery import inspect, questions, checklist, verify_review  # noqa: E402
from copy_scene import BLOCK, compose  # noqa: E402
from method_fixture import prepare  # noqa: E402
from validate_delivery import state_checks
from continuity_check import state_risks  # noqa: E402

PLAN = (SKILL / "references/场01_展板后交接示例.md").read_text(encoding="utf-8")
SOURCE = BLOCK.sub("", PLAN)


class DirectorTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.plan = self.root / "场01_H3最终导演思考.md"
        self.source = self.root / "H3导演思考.md"
        self.source.write_text(SOURCE, encoding="utf-8")
        self.plan.write_text(PLAN, encoding="utf-8")

    def codes(self, text, level="ERROR"):
        self.plan.write_text(text, encoding="utf-8")
        return {x.code for x in inspect(self.plan, preview=True)[2] if x.level == level}

    def run_cli(self, *args):
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                SKILL / "scripts/validate_delivery.py",
                self.plan,
                *args,
            ],
            text=True,
            capture_output=True,
        )
        self.assertNotIn("Traceback", result.stderr)
        return result.returncode

    def test_reference(self):
        (self.root / "场01_人物状态表.md").write_text((SKILL / "references/场01_展板后状态表示例.md").read_text())
        self.assertEqual(self.run_cli(), 0)
        self.assertEqual(self.codes(PLAN), set())
        self.assertEqual(self.codes(PLAN, "WARNING"), set())
        self.assertEqual(len(inspect(self.source, draft=True)[1]), 4)
        self.assertEqual(self.source.read_text(), SOURCE)
        self.assertEqual(self.plan.read_text(), PLAN)

    def test_relative_input_from_docs(self):
        (self.root / "场01_人物状态表.md").write_text((SKILL / "references/场01_展板后状态表示例.md").read_text())
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                SKILL / "scripts/validate_delivery.py",
                "./" + self.plan.name,
            ],
            cwd=self.root,
            text=True,
            capture_output=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)

    def test_bad_inputs(self):
        for text in (
            PLAN.replace("04|5–11秒", "04|6–11秒"),
            PLAN.replace("- **构图与焦点**", "- **构图**", 1),
            PLAN.replace("<!-- director-plan: v5 -->", ""),
            PLAN.replace("C01、R01", "Z88、R01", 1),
        ):
            with self.subTest():
                self.plan.write_text(text)
                self.assertEqual(self.run_cli("--preview"), 1)
        self.plan.write_text(PLAN.replace("靠近才说的名字", "改了原镜"))
        self.assertEqual(self.run_cli(), 1)
        self.assertEqual(self.run_cli("--preview"), 0)

    def test_dialogue(self):
        for bad, code in [
            (PLAN.replace("？」(S2)", "？」\n- 对白核对 [Shot 2]：(S2)"), "DIALOGUE"),
            (PLAN.replace("(S2)「再等等。」", ""), "WORDS"),
            (PLAN.replace("(S1)「咱们", "(S2)「咱们"), "SPEAKER"),
            (PLAN.replace("｜池屿｜S2", "｜高个姑娘｜S2"), "SPEAKER"),
            (PLAN.replace("夏宁一答应，我们就出去？", "夏宁答应再出去？", 1), "WORDS"),
        ]:
            with self.subTest(code=code):
                self.assertIn(code, self.codes(bad))
        self.assertIn(
            "TEXT",
            {
                x.code
                for x in inspect(self.source, draft=True, script="池屿：等等。")[2]
            },
        )

    def test_soft_warnings(self):
        for bad, code in [
            (
                PLAN.replace("上身直，", "上身已经俯到两人肩膀之间，", 1),
                "PHASE",
            ),
            (
                PLAN.replace(
                    "池屿看住她，嘴角仍平，轻声把第二个“等”字放慢。", "池屿说。"
                ),
                "ACT",
            ),
            (
                re.sub(r"(?m)^- \*\*运镜\*\*.*", "- **运镜**　固定等待人物。", PLAN),
                "PROSE",
            ),
            (PLAN.replace("入点 01A → 01B", "入点 01B → 01A"), "EDGE"),
            (
                re.sub(
                    r"(?m)^- \*\*构图与焦点\*\*.*",
                    "- **构图与焦点**　电影感构图。",
                    PLAN,
                    count=1,
                ),
                "VAGUE",
            ),
        ]:
            with self.subTest(code=code):
                self.assertNotEqual(PLAN, bad, f"{code} 未构造出异常样稿")
                self.assertIn(code, self.codes(bad, "WARNING"))
                self.assertFalse(self.codes(bad))

    def test_focus_handoff(self):
        # 同样的运动和表演，删去移焦触发时机后仍需提醒。
        missing = PLAN.replace("趁她被挡的半拍，焦点从门边移到板沿近侧，门框退虚。", "").replace(
            "脸一露出就清楚，焦点随她走，", "")
        self.assertIn("FOCUS_CUE", self.codes(missing, "WARNING"))
        self.assertFalse(self.codes(missing))
        missing = PLAN.replace("焦点在她身上", "她站稳等候")
        self.assertIn("FOCUS_START", self.codes(missing, "WARNING"))
        fixed = PLAN.replace("焦点从朋友交给池屿，答完回到两人", "两人眼睛都在清晰范围内")
        fixed = fixed.replace("焦点从朋友的眼睛平缓移到画右，池屿眼神清楚后才开口", "池屿等她说完才开口")
        fixed = fixed.replace("焦点随收音移回画左，两张脸都清楚，池屿退到轻虚。", "")
        self.assertNotIn("FOCUS_CUE", self.codes(fixed, "WARNING"))

    def test_hand_and_jump(self):
        left = {"编号": "01", "剪辑切点": "抬头时切", "画面演变": "阿茶右手握着钥匙。"}
        right = {
            "编号": "02",
            "第一帧画面": "**阿茶（画左）**\n- **动作与持物：** 左手握着钥匙。",
        }
        self.assertEqual([i.code for i in state_risks(left, right)], ["HAND"])
        left["剪辑切点"] = "跳时到第二天"
        self.assertFalse(list(state_risks(left, right)))

    def test_frames(self):
        self.assertIn("FRAME", self.codes(PLAN.replace("01A_全景尾帧", "01B_全景尾帧")))
        self.assertIn("SWITCH", self.codes(PLAN.replace("01A 全景待截待核", "无")))
        self.assertIn("READY", self.codes(PLAN.replace("等待 01A 站位及素材", "就绪")))
        self.assertIn("H3", self.codes(PLAN.replace("Picture 6", "Picture 7")))

    def test_assets(self):
        self.assertIn(
            "ASSET", self.codes(PLAN.replace("|Picture 5|D01|", "|Picture 5|D28|"))
        )
        missing = re.sub(r"(?m)^\|Picture 5\|D01\|.*\n", "", PLAN, count=1).replace(
            "静图 5，动态帧 0，图片 5/9", "静图 4，动态帧 0，图片 4/9"
        )
        self.assertIn("ASSET", self.codes(missing, "WARNING"))

    def test_review_warning_requires_correct_shot(self):
        self.plan.write_text(
            PLAN.replace("池屿看住她，嘴角仍平，轻声把第二个“等”字放慢。", "池屿说。")
        )
        text, cards, issues = inspect(self.plan, preview=True)
        items = questions(text, issues)
        key = next(k for k, v in items.items() if v.startswith("WARNING ACT"))
        bad = checklist(text, items).replace(
            f"- [ ] {key}｜｜｜",
            f"- [x] {key}｜04｜捂嘴前守住构图｜保留两张脸和右手同框的时机",
        )
        self.assertTrue(
            any("警告所指镜头" in msg for msg in verify_review(text, cards, items, bad))
        )

    def test_split(self):
        src = SOURCE.split("### 镜头 02")[0].replace("5 秒　　", "24 秒　　")
        intro, first, _ = BLOCK.findall(PLAN)
        intro = (
            intro.split("|01A|")[0]
            + """|01A|01a|12|12|无|无|无|素材待核|等待素材|未写|
|01B|01b|12|12|01A 剧情待截|无|无|素材待核|等待剧情帧|未写|"""
        )
        upload = first[first.index("#### 本组完整上传素材表") : first.index("|Audio 1")]

        def part(group, frame, span):
            return f"""### 生成组 {group}｜续拍｜生成总秒数 12秒

- 生成模式：Ref2VA `h3_提示词/{group}.md`
- 入向尾帧开关：{frame}
- 出向不挂尾镜

{upload}{span}"""

        head = "\n|执行镜号|组内正戏时间|执行说明|\n|---|---|---|\n"
        a = part("01A", "不用尾帧", head + "|01a|0–12秒|原镜0–12秒，横摇未停|")
        b = part(
            "01B",
            "仅用剧情尾帧｜A链=0→1",
            "|Picture 6|动态帧A|`../参考帧/01A_剧情尾帧.png`|第一镜首帧|01A 待截|\n"
            + head
            + "|01b|0–12秒|原镜12–24秒，继续横摇|",
        )
        plan = compose(src, 1, "\n\n".join((intro, a, b)))
        self.assertFalse(self.codes(plan))
        self.assertEqual([k for k in questions(plan, []) if k.startswith("首帧")], ["首帧01"])
        self.assertIn("SPAN", self.codes(plan.replace("原镜12–24秒", "原镜11–24秒")))
        self.assertIn("FRAME", self.codes(plan.replace("01A_剧情尾帧", "01B_剧情尾帧")))

    def test_minimal_empty_frame(self):
        empty = re.sub(
            r"(?s)\*\*整体画面：.*?(?=#### 二、画面演变)",
            "**整体画面：** 空镜。低看门槛，半幅留黑。\n\n"
            "**环境与光影：** 门缝漏出一线白光。\n\n",
            SOURCE.split("### 镜头 02")[0],
        )
        self.source.write_text(empty)
        text, cards, issues = inspect(self.source, draft=True)
        self.assertFalse([i for i in issues if i.level == "ERROR"])
        items = {"首帧01": questions(text, issues)["首帧01"]}
        report = checklist(text, items).replace(
            "- [ ] 首帧01｜｜｜", "- [x] 首帧01｜01｜一线白光｜黑暗中只辨出门底的位置"
        )
        self.assertFalse(list(verify_review(text, cards, items, report)))

    def test_review(self):
        self.review_scenario(False)

    def test_review_with_state(self):
        self.review_scenario(True)

    def review_scenario(self, with_state):
        state = self.root / "场01_人物状态表.md"
        if with_state:
            state.write_text((SKILL / "references/场01_展板后状态表示例.md").read_text())
        report = self.root / "复核.md"
        if not with_state:
            self.assertEqual(self.run_cli("--checklist", report), 1)
            self.assertFalse(report.exists())
        preview = [] if with_state else ["--preview"]
        self.assertEqual(self.run_cli(*preview, "--checklist", report), 0)
        self.assertEqual(self.run_cli("--checklist", report), 1)
        self.assertEqual(self.run_cli(*preview, "--review", report), 2)
        text, cards, issues = inspect(self.plan)
        items = questions(text, issues)
        checks, version = state_checks(text, state, items) if with_state else ({}, "")
        self.assertEqual(report.read_text(), checklist(text, items, version))
        rows = [
            ("04", "笑气闷在掌心", "观众和两人同时意识到笑差点漏出"),
            ("01", "脚步仍在靠近", "展板挡人时用脚步交代距离"),
            ("03", "脸降到两人肩线之间", "用俯身填满空隙，保住三人关系"),
            ("03", "两侧肩缘不遮嘴", "要保留关键名字的口型"),
            ("02", "轻声把第二个", "放慢字尾后两人才疑惑"),
            ("03", "尾音收住", "对视留给下一镜，避免提前反应"),
            ("04", "捂嘴前守住构图", "保留两张脸和右手同框的时机"),
            ("02", "仍然直立", "反打后还没俯身，眼尾先弯，答句不重放"),
            ("01", "落在门框内", "门框在暗板旁限定来路，近处的肩膀不盖住人"),
            ("02", "朋友眼睛最清楚", "从眼睛看到抬起的眉，先读问话人的期待"),
            ("03", "肩缝里只见一小片衣襟", "池屿的脸还没俯到两人中间"),
            ("04", "两者之间无遮挡", "手还在右下方，横向捂嘴的路径没有被挡"),
        ]
        if with_state:
            rows.extend([
                ("01", "从自由端绕进来", "R01＝玻璃门框内→距两人半米", "绕出板沿时仍走动，随后在两人面前停稳"),
                ("02", "指尖虚搭筒口", "R03＝嘴唇微张→眉心拢起", "站定后才问话，答完两人仍看着池屿"),
                ("03", "脚没换位", "R01＝直立闭唇→闭口含笑", "两肩之间的空隙在俯身时才被填满"),
                ("04", "板沿重新进入构图", "R03＝右手搭在筒口→右手掌轻覆", "拉远时右手已捂嘴，池屿回门边"),
            ])
        self.assertEqual(len(rows), len(items))
        body = report.read_text()
        for key, row in zip(items, rows):
            body = body.replace(f"- [ ] {key}" + "｜" * len(row), f"- [x] {key}｜" + "｜".join(row))
        report.write_text(body)
        self.assertEqual(self.run_cli("--review", report), 2 if with_state else 1)
        self.assertEqual(self.run_cli("--preview", "--review", report), 0)
        prepare(SOURCE, self.root)
        self.assertEqual(self.run_cli("--review", report), 0 if with_state else 1)
        if with_state:
            for bad in (
                body.replace("右手搭在筒口", "右手掌轻覆"),
                body.replace("接戏01B/04｜04", "接戏01B/04｜03"),
                body.replace("[x] 接戏01A/02", "[ ] 接戏01A/02"),
            ):
                self.assertTrue(list(verify_review(text, cards, items, bad, checks, version)))
            state.write_text(state.read_text().replace("白玫瑰", "红玫瑰"))
            self.assertEqual(self.run_cli("--review", report), 2)
            return
        for bad in (
            body.replace("首帧03｜03｜肩缝里只见一小片衣襟", "首帧03｜01｜落在门框内"),
            body.replace("肩缝里只见一小片衣襟", "第一次转眼留给下一镜"),
            body.replace("肩缝里只见一小片衣襟", "两侧肩缘不遮嘴"),
            body.replace("肩缝里只见一小片衣襟", "整体画面"),
            body.replace("- [x] 首帧04", "- [ ] 首帧04"),
            body.replace("笑气闷在掌心", "根本不存在"),
            body.replace("脚步仍在靠近", "无"),
            body.replace("02｜仍然直立", "04｜仍然直立"),
            body.replace("放慢字尾后两人才疑惑", "检查通过"),
        ):
            self.assertTrue(list(verify_review(text, cards, items, bad)))
        self.assertTrue(list(verify_review(text + "修改", cards, items, body)))
        self.assertTrue(
            list(verify_review(text, cards, {**items, "新增警告": "复核"}, body))
        )
