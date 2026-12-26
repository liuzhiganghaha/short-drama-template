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

    def test_closeup_and_wide_are_not_length_peers(self):
        rows = [card(i) for i in range(6)]
        for row in rows[3:]:
            row["第一帧画面"] = "**林秋（画左，面部特写）**\n看门。"
            row["声音"] = "风。"
        self.assertFalse(any("后段" in msg for msg in review(rows)))

    def test_foot_in_next_shot_or_offscreen(self):
        row = card(1)
        row["运镜"] = "齐肩平视守住腰上双人，摄影机不动。"
        for cut in ["提醒落下，切到鞋尖离地。", "听见画外鞋跟落地时切。", "下一镜从右脚抬起接入。"]:
            row["剪辑切点"] = cut
            self.assertFalse(list(review([row])))
        row["剪辑切点"] = "鞋尖离地清晰可见时，切她跨过门槛的近景。"
        self.assertTrue(any("取景与切点" in msg for msg in review([row])))
        row["运镜"] += "随后下摇到地面。"
        self.assertFalse(list(review([row])))

    def test_height_only_in_camera_section(self):
        row = card(4)
        row["机位与角度"] = "从门边齐胸斜拍。"
        row["第一帧画面"] = "**整体画面：** 从门边看向远窗，裁到胸口。"
        self.assertTrue(any("观察高度" in m for m in review([row])))
        for phrase in ["与坐着的人眼睛同高", "低机位", "微距特写", "齐胸平拍"]:
            row["第一帧画面"] = "**整体画面：** 从门边看向远窗，" + phrase
            self.assertFalse(list(review([row])))
        row["第一帧画面"] = "**整体画面：** 从戒指侧面看过去。"
        row["机位与角度"] = "沿盒面取景，避开正俯。"
        self.assertFalse(list(review([row])))
