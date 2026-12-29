"""回归顾渺、夏宁、顾渺的反打和隔组重现。全部使用内存中的试排稿。"""
import sys
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
from validate_delivery import checklist, questions, verify_review
from continuity_check import reentry_risks
from copy_scene import BLOCK, compose
from trace_reentry import returns, trace


def shot(n, name, state, action="闭口听。", cut="反打"):
    return {"编号": f"{n:02}", "第一帧画面": f"**{name}（画左）**\n- **动作与持物：** {state}",
            "画面演变": action, "剪辑切点": cut}


class ReentryTest(unittest.TestCase):
    def setUp(self):
        self.a = shot(1, "顾渺", "右手握着手机。")
        self.b = shot(2, "夏宁", "双手空。", "> 夏宁：顾渺左手拿着手机。")
        self.c = shot(3, "顾渺", "左手握着手机。")
        self.cards = [self.a, self.b, self.c]

    def test_reentry(self):
        self.assertEqual(list(returns(self.cards)), [("顾渺", 0, 2)])
        risk, = reentry_risks(self.cards)
        self.assertEqual((risk.level, risk.code, risk.where), ("WARNING", "RETURN_HAND", "镜头01→03"))
        self.assertIn("顾渺的手机", risk.message)
        self.c["第一帧画面"] = self.a["第一帧画面"]
        self.assertFalse(list(reentry_risks(self.cards)))

    def test_evidence(self):
        self.b["画面演变"] = "顾渺在画外把手机换到左手。"
        self.assertFalse(list(reentry_risks(self.cards)))
        self.b["画面演变"] = "顾渺放下手机。"
        self.assertFalse(list(reentry_risks(self.cards)))
        self.b["画面演变"] = "夏宁左手握着手机。"
        self.assertTrue(list(reentry_risks(self.cards)))
        self.b["剪辑切点"] = "闪回"
        self.assertFalse(list(reentry_risks(self.cards)))

    def test_no_lookback_limit_or_loss_in_closeup(self):
        middle = [shot(n, "夏宁", "双手空。") for n in range(2, 13)]
        cards = [self.a, *middle, shot(13, "顾渺", "脸部特写。"), shot(14, "顾渺", "左手拿着手机。")]
        self.assertEqual(list(returns(cards)), [("顾渺", 0, 12)])
        risk, = reentry_risks(cards)
        self.assertEqual(risk.where, "镜头01→14")
        cards[5] = shot(6, "顾渺", "左手握着手机。")
        self.assertEqual([r.where for r in reentry_risks(cards)], ["镜头01→06"])

    def test_checklist_needs_return_shot(self):
        items = {k: v for k, v in questions("", [], self.cards).items() if k.startswith("重现")}
        key, = items
        report = checklist("", items)
        self.assertTrue(list(verify_review("", self.cards, items, report)))
        done = report.replace(f"- [ ] {key}｜｜｜", f"- [x] {key}｜03｜左手握着手机｜核查夏宁回答期间的换手过程")
        self.assertFalse(list(verify_review("", self.cards, items, done)))
        self.assertTrue(list(verify_review("", self.cards, items, done.replace("｜03｜左", "｜01｜右"))))

    def test_real_group_lookup(self):
        source = BLOCK.sub("", (SKILL / "references/场01_展板后交接示例.md").read_text())
        first, second = source.index("### 镜头 02"), source.index("### 镜头 03")
        source = source[:first] + source[first:second].replace("**池屿（", "**夏宁（") + source[second:]
        source = source.replace("两人背后略偏原轴侧，视线高于肩线，留出池屿俯身的空间。",
                                "板后贴两人侧面，胸口高度，斜对门边通路。")
        parts = ["上传表版本：1"]
        for group, num in zip(("01A", "01B", "01C", "01D"), ("01", "02", "03", "04")):
            parts.append(f"### 生成组 {group}｜试排\n\n|执行镜号|组内正戏时间|执行说明|\n|---|---|---|\n|{num}|0–5秒|无|")
        plan = compose(source, 1, "\n\n".join(parts))
        output = "\n".join(trace(plan, "01C"))
        self.assertIn("池屿 历次首帧（近到远）　01A/01", output)
        self.assertIn("中间镜组　01B/02", output)
        self.assertIn("机位文字相同 01A/01", output)
        self.assertNotIn("01D", output)
        with self.assertRaises(ValueError):
            list(trace(plan, "01E"))
