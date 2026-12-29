"""按场交付与旧版执行记录共用同一个校验入口。"""
from pathlib import Path
import unittest

from check_director_plan import check_execution
from test_director_cards import CARD

REFS = Path(__file__).resolve().parents[1] / "references"
RECORD = """记录：按场
导演取舍｜场01拍01｜留在门外，等她回头。
剧情补充｜场01拍01｜未新增｜原话已足以让她停下。"""


class ExecutionTest(unittest.TestCase):
    def validate(self, record=RECORD, mode="完整创作", scenes=CARD, scope="场01"):
        text = f"""# 导演思考
## 本次导演执行记录
模式：{mode}
范围：{scope}
{record}
主控二次验收｜通过｜核对门口的回头。
## 导演总纲
{scenes}"""
        return check_execution(text, REFS, check_story=True)

    def test_optional_reference(self):
        self.assertEqual(self.validate(), [])
        cite = RECORD + "\n手法参考｜场01拍01｜取景与运动案例.md｜保留等待"
        self.assertEqual(self.validate(cite), [])
        for bad in [cite.replace("取景与运动案例", "不存在"),
                    cite.replace("手法参考｜场01拍01", "手法参考｜场01拍08"),
                    cite.replace("手法参考｜场01拍01", "手法参考｜场02拍01")]:
            self.assertTrue(self.validate(bad))

    def test_coverage(self):
        for bad in [RECORD.splitlines()[0], RECORD.replace("拍01", "拍02"),
                    RECORD.replace("未新增", "随意"), RECORD.replace("导演取舍", "备注"),
                    RECORD + "\n剧情补充｜场01拍01｜新增｜回头"]:
            self.assertTrue(self.validate(bad))
        scenes = CARD + CARD.replace("场01", "场02")
        self.assertTrue(self.validate(scenes=scenes, scope="场01、场02"))
        both = RECORD + "\n" + RECORD.split("\n", 1)[1].replace("场01", "场02")
        self.assertEqual(self.validate(both, scenes=scenes, scope="场01、场02"), [])

    def test_local(self):
        local = RECORD.rsplit("\n", 1)[0]
        self.assertEqual(self.validate(local, "局部调整"), [])
        self.assertTrue(self.validate(local))

    def test_legacy(self):
        old = "\n".join(f"{n:02} 专业｜已执行｜实际结果" for n in range(1, 9))
        old += "\n二度创作｜场01拍01｜留在门外\n增镜取舍｜场01｜不切"
        old += "\n" + RECORD.splitlines()[-1]
        self.assertEqual(self.validate(old), [])
        self.assertTrue(self.validate(old.replace("08 专业", "09 专业")))
        self.assertTrue(self.validate(RECORD + "\n" + old))
