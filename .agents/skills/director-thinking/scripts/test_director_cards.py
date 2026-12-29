"""从可拍剧情、五节稿到 Prep 的本地回归，不写入项目。"""
import contextlib
import io
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from director_cards import read_cards, sequence, spoken
from check_director_plan import run

# Prep 的拆镜测试使用此单镜样例，同时覆盖旧稿可选估时。
CARD = """## 场01　门口
<!-- director-plan: v5 -->
### 镜头 01　留人
**自然预估时长**　4.5 秒　**使用素材**　R01
#### 一、第一帧画面
林秋站在窗边，望向门口。
#### 二、画面演变
她回头，手还在窗台上。
> 林秋：等等，别走。
#### 三、摄影与灯光
- **景别**　近景
- **机位与角度**　侧面平视
- **构图与焦点**　侧脸
- **光影**　窗光
- **运镜**　固定
#### 四、声音
风声里她急着开口。
#### 五、剪辑切点
她把手收回来时切。
"""


class Cards(unittest.TestCase):
    def test_split(self):
        row, = read_cards(CARD)
        self.assertEqual(row["自然预估时长"], "4.5 秒")
        self.assertEqual(row["使用素材"], "R01")
        original = sequence(spoken(row["画面演变"]))
        self.assertEqual(original, sequence(spoken("> 林秋：等等，\n> 林秋（画外）：别走。")))
        self.assertNotEqual(original, sequence(spoken("> 林秋：等等，\n> 王红：别走。")))

    def test_bad_card(self):
        for bad in [CARD.replace("固定", ""), CARD.replace("#### 四、声音", ""),
                    CARD.replace("林秋：", ""), CARD.replace("风声里", "> 林秋：")]:
            with self.assertRaises(ValueError):
                list(read_cards(bad))

    def test_template(self):
        raw = (ROOT / "references/导演思考正式稿模板.md").read_text(encoding="utf-8")
        source = raw.split("```markdown\n")[1].split("```")[0]
        with TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            root = Path(folder)
            file = root / "资产/场景/修表铺.png"
            file.parent.mkdir(parents=True)
            file.write_bytes(b"fixture")
            plan = root / "docs/H3导演思考.md"
            plan.parent.mkdir()
            script = root / "可拍剧情.md"
            script.write_text("人物：林秋、周屿\n周屿伸手拿柜上的表。\n林秋：（抢着说）等等，别走。\n他松开表带。她没再说话。\n")
            plan.write_text(source)
            run(plan, 1, True, script)
            for bad in [source.replace("D01、", "D99、"), source.replace("别走。", "走。"),
                        source.replace("镜头 02", "镜头 01"), source.replace("**光色变化**", ""),
                        source.replace("林秋（画外）：", "周屿："), source.replace("修表铺.png", "缺图.png")]:
                self.assertNotEqual(source, bad)
                plan.write_text(bad)
                with self.assertRaises(ValueError):
                    run(plan, 1, True, script)


if __name__ == "__main__":
    unittest.main()
