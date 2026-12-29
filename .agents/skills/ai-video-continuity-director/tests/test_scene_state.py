"""用三组状态表示例检查画外继承、叙事分支、校准和分镜改版。"""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "h3-prompt-md/scripts"))
from scene_state import check_plan, read_scene, render

EXAMPLE = (ROOT / "references/全场人物状态表示例.md").read_text()
HAND = ("R01 顾渺", "双手")
FACE = ("R01 顾渺", "视线与表演")
DOOR = ("C01 套房", "房门")


class StateTest(unittest.TestCase):
    def test_offscreen_changes(self):
        groups = read_scene(EXAMPLE)
        a, b, c = groups.values()
        self.assertEqual(a[2][HAND], c[2][HAND])
        self.assertIn("咬住", b[2][FACE][0])
        self.assertIn("蓄泪", c[2][FACE][0])
        self.assertIn("半开", b[2][DOOR][0])
        self.assertIn("关严", c[2][DOOR][0])
        self.assertIn("温禾", "\n".join(render(c)))
        self.assertIn("留下一道泪痕", c[3][0][3])
        self.assertNotIn("留下一道泪痕", str(c[2]))

    def test_prior_line_and_entry(self):
        text = EXAMPLE.replace("承接：01B", "承接：01A").replace(
            "|眨眼后|", "|入点|D01 手机|屏幕|点亮|采用片第2版，剪点前亮起|\n|眨眼后|")
        groups = read_scene(text)
        c = groups["01C"][2]
        self.assertEqual(c[DOOR], groups["01B"][2][DOOR])
        self.assertEqual(c["D01 手机", "屏幕"][0], "点亮")
        self.assertEqual(groups["01A"][2]["D01 手机", "屏幕"][0], "熄灭")

    def test_invalid_state(self):
        for old, new in [("承接：01A", "承接：01C"), ("## 01C", "## 01B"),
                         ("|眨眼后|R01 顾渺", "|眨眼后|R01 夏宁")]:
            with self.subTest(new=new), self.assertRaises(ValueError):
                read_scene(EXAMPLE.replace(old, new))

    def test_plan(self):
        groups = read_scene(EXAMPLE)
        plan = "".join(
            f"### 生成组 {key}｜试排\n|执行镜号|组内正戏时间|执行说明|\n"
            f"|---|---|---|\n|0{i}|0–5秒|无|\n\n" for i, key in enumerate(groups, 1))
        check_plan(groups, plan)
        for old, new in [("01B", "01D"), ("|03|", "|02b|")]:
            with self.subTest(new=new), self.assertRaises(ValueError):
                check_plan(groups, plan.replace(old, new))

class ShotStateTest(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / "references/场01_展板后状态表示例.md").read_text()
        self.groups = read_scene(self.text)

    def test_later_shot_and_reentry(self):
        first = self.groups["01A"]
        second = self.groups["01B"]
        self.assertIn("脚步未停", "\n".join(render(first, "01", "板沿遮住时")))
        self.assertIn("尚未站定", "\n".join(render(first, "01", "绕出时")))
        frame = "\n".join(render(first, "02")).split("### 镜内")[0]
        self.assertIn("距两人半米", frame)
        self.assertNotIn("重心送向前脚", frame)
        self.assertNotIn("朋友画中", frame)
        opening = "\n".join(render(second, "04")).split("### 镜内")[0]
        self.assertIn("仍然俯身", opening)
        self.assertIn("右手搭在筒口", opening)
        self.assertNotIn("右手掌轻覆", opening)
        revealed = "\n".join(render(second, "04", "捂住后")).split("### 镜内")[0]
        self.assertIn("左臂仍夹 D02，右手掌轻覆", revealed)
        self.assertIn("双手抱 D01", revealed)
        self.assertNotIn("门边亮区", revealed)
        self.assertIn("停在亮区", "\n".join(render(second, "04", "门边停下")))

    def test_bad_timing(self):
        for bad in ("门边停下", "03·门边停下", "06·门边停下"):
            g = read_scene(self.text.replace("04·门边停下", bad))
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                list(render(g["01B"], "04"))
        with self.assertRaises(ValueError):
            list(render(self.groups["01B"], "04", "不存在的事件"))

    def test_split(self):
        g = read_scene(self.text.replace("03、04", "05b、06")
                       .replace("03·", "05b·").replace("04·", "06·"))
        self.assertIn("仍然俯身", "\n".join(render(g["01B"], "06")))
        with self.assertRaises(ValueError):
            list(render(g["01B"], "05"))
