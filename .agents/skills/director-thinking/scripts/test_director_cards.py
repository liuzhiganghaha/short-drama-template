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
