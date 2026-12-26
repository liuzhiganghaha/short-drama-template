import unittest
from director_cards import read_cards, dialogue_errors, spoken
from check_director_plan import parse_scene_beats_and_shots

CARD = """## 场01 门口
<!-- director-plan: v4 -->
### 资产白名单
- **R01**　人物
- **A01**　音色
### 镜头 01　门外
**自然预估时长**　4.5 秒　　**使用素材**　R01、A01
#### 一、第一帧画面
画左林秋握住门把。
#### 二、画面演变
林秋低声叫她。
> 林秋：等等，
她回过头。
> 林秋（画外）：别走。
#### 三、摄影与灯光
- **景别**　中景
- **机位与角度**　门外平拍
- **构图与焦点**　手实
- **光影**　窗光
- **运镜**　固定
#### 四、声音
风声
#### 五、剪辑切点
人回头。
"""


class CardTest(unittest.TestCase):
    def test_no_duration(self):
        card = CARD.replace("**自然预估时长**　4.5 秒　　", "")
        _, shots, errors = parse_scene_beats_and_shots(card, "01", False)
        self.assertEqual(errors, [])
        self.assertIsNone(shots[0]["duration_seconds"])

    def test_read(self):
        _, shots, errors = parse_scene_beats_and_shots(CARD, "01", False)
        self.assertEqual(errors, [])
        self.assertEqual(shots[0]["duration_seconds"], 4.5)
        self.assertEqual(spoken(shots[0]["evolution"]), [("林秋","等等，"),("林秋","别走。")])
        self.assertEqual(dialogue_errors([CARD], "人物：林秋\n林秋：（低声）等等，别走。"), [])

    def test_wrong_or_missing(self):
        for bad in ("林秋：等等，","王红：等等，别走。","林秋：别走。等等，","林秋：等等，别走。别走。"):
            self.assertTrue(dialogue_errors([CARD],bad))

    def test_invalid_cards(self):
        for src,target in [("01　门外","02　门外"),("4.5 秒","0 秒"),("R01、A01","R01、A02"),
                           ("四、声音","四、表演与台词"),("窗光",""),("风声","> 林秋：别走。"),
                           ("林秋：等等，","等等，"),("固定","同上")]:
            with self.subTest(src=src), self.assertRaises(ValueError):
                list(read_cards(CARD.replace(src,target)))


class FrameTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from pathlib import Path
        template = (Path(__file__).resolve().parents[1] / "references/导演思考正式稿模板.md").read_text()
        import re
        cls.example, closeup = re.findall(r"```markdown\n(.*?)```", template, re.S)
        cls.notes = template.split("## 首帧按可见内容选字段", 1)[1]
        cls.closeup_scene = CARD.split("### 镜头")[0].replace("v4", "v5") + "- C01 景\n" + closeup
        cls.scene = CARD.split("### 镜头")[0].replace("v4", "v5") + "- C01 景\n- R02 人\n- D01 物\n" + cls.example

    def test_waist_frame_with_foot_cut(self):
        import re
        from director_cards import read_cards
        from director_quality import review
        scene = re.sub(r"(?m)^- \*\*运镜.*", "- **运镜**　齐肩平视守住腰上双人，摄影机不动，衣摆和地面始终在画外。", self.scene)
        scene = scene.split("#### 五、剪辑切点")[0] + "#### 五、剪辑切点\n鞋尖离地清晰可见时，切她跨过门槛的近景。\n"
        self.assertTrue(any("取景与切点" in msg for msg in review(read_cards(scene))))
        self.assertFalse(list(review(read_cards(self.scene))))

    def test_template(self):
        _, shots, errors = parse_scene_beats_and_shots(self.scene, "01", False)
        self.assertEqual(errors, [])
        self.assertEqual(len(shots), 1)
        self.assertEqual(dialogue_errors([self.scene], "林秋：你还回来吗？"), [])

    def test_closeup_template(self):
        _, shots, errors = parse_scene_beats_and_shots(self.closeup_scene, "01", False)
        self.assertEqual(errors, [])
        self.assertEqual(len(shots), 1)
        row = next(read_cards(self.closeup_scene))
        self.assertEqual(spoken(row["画面演变"]), [])
        self.assertNotIn("**动作与持物：**", row["第一帧画面"])

    def test_variants(self):
        import re
        for title in ("林秋", "夏宁", "戒盒", "来宾", "空镜"):
            block = ""
            if title != "空镜":
                start = self.notes.index("**" + title + "（")
                heading, fields, _ = self.notes[start:].split("\n\n", 2)
                block = heading + "\n\n" + fields
            frame = "**整体画面：** " + title + "近景，侧看过道。\n" + block + "\n**环境与光影：** 窗光照亮花瓣。"
            scene = re.sub(r"(?s)\*\*整体画面.*?(?=#### 二)", frame+"\n", self.scene)
            with self.subTest(title=title):
                self.assertEqual(next(read_cards(scene))["第一帧画面"], frame)

    def test_missing(self):
        for label in ("整体画面", "（画右）", "造型与站位", "动作与持物", "情绪与表情", "环境与光影"):
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, "镜头 01 第一帧"):
                list(read_cards(self.scene.replace(label, "", 1)))
        with self.assertRaises(ValueError):
            list(read_cards(CARD.replace("v4", "v5")))

    def test_wrong_fields_and_placeholders(self):
        for old, new in [("（画左）", "（画左，局部）"), (self.example.split("- **动作与持物：** ", 1)[1].splitlines()[0], "待填")]:
            with self.subTest(new=new), self.assertRaises(ValueError):
                list(read_cards(self.scene.replace(old, new)))

    def test_first_frames_do_not_borrow_from_other_fields(self):
        from director import isolated_frames
        second = self.closeup_scene.replace("## 场01", "## 场02")
        both = self.scene + "\n" + second
        self.assertEqual(isolated_frames(both).count("**整体画面：**"), 2)
        only = isolated_frames(both, 1, 1)
        self.assertEqual(only, "场01 镜头01\n\n" + next(read_cards(self.scene))["第一帧画面"])
        for hidden in ["钥匙还差两指", "使用素材", "你还回来吗", "顾渺", "剪辑切点", "资产白名单"]:
            self.assertNotIn(hidden, only)

    def test_missing_ambiguous_or_legacy_frame(self):
        from director import isolated_frames
        for args in [(self.scene, None, 1), (self.scene, 1, 2), (CARD, 1),
                     (self.scene + "\n" + self.scene, 1)]:
            with self.assertRaises(ValueError):
                isolated_frames(*args)
