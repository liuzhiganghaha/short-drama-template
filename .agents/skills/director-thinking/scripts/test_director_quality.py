import unittest
from director_quality import review, FIELDS


def card(number):
    row = {k: "从柜台向窗边看去，台灯照亮钥匙边缘。" + str(number) for k in FIELDS}
    row["编号"] = str(number)
    return row


class ReviewTests(unittest.TestCase):
    def test_short_single_field(self):
        row = card(1)
        row["运镜"] = "固定守住门把。"
        self.assertFalse(list(review([row])))

    def test_name_and_dialogue(self):
        row = card(1)
        row["画面演变"] += "\n> 林秋：林右肩。"
        self.assertFalse(list(review([row])))
        row["机位与角度"] = "林右肩外侧平看。"
        self.assertIn("机位与角度", next(review([row])))

    def test_many_fragments(self):
        row = card(2)
        for key in FIELDS[2:]:
            row[key] = "固定。"
        self.assertTrue(any("多栏" in s for s in review([row])))

    def test_late_drop_and_repeat(self):
        rows = [card(i) for i in range(12)]
        for row in rows[-4:]:
            for field in FIELDS[:3]:
                row[field] = "略写。"
        result = list(review(rows))
        self.assertTrue(any("后段" in s for s in result))
        self.assertTrue(any("重复" in s for s in result))

    def test_evolution_reference(self):
        row = card(1)
        for value in ("表情与走位详见运镜栏。", "同上。", "见「构图与焦点」。"):
            row["画面演变"] = value
            self.assertTrue(any("省略过程" in warning for warning in review([row])))
        for value in ("她站着没动，仍盯着门。", "空镜，江面微动。", "她没回头。\n> 林秋：见运镜栏。"):
            row["画面演变"] = value
            self.assertFalse(list(review([row])))
