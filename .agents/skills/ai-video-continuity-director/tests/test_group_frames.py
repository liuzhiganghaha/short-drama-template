"""用两个原镜回归先分组、组内反打和跨视频续拍。"""
import tempfile
import unittest
from pathlib import Path

from test_group_story import group
from board_bridge import check_board
from director_cards import read_cards
from group_story import context
from storyboard import preamble
from validate_delivery import questions

BOARD = """## 场01 大堂
**导演意图** 留住父亲的反应。

**场面调度** 父亲站在顾渺身后，夏宁在对面。

### 导演分镜表

|镜号|自然秒数|取景与运动|入画主体|动作与表演|声音与对白|落幅与剪点|
|---|---|---|---|---|---|---|
|01|1|近景|夏宁|抬眼|风声|抬眼后切|
|02|1|反打|顾渺、顾渺爸爸|父亲探头|风声|停在顾渺脸上|
"""
CARD = """
### 镜头 {n}　反应

**自然预估时长**　1 秒　　**使用素材**　无　　**入画主体**　{names}

#### 一、画面演变

{action}机位固定，焦点不动。

#### 二、摄影与灯光

- **景别** 近景
- **机位与角度** 视线轴门侧
- **构图与焦点** 眼睛清晰
- **光影** 窗边柔光
- **运镜** 固定机位守住眼睛

#### 三、声音

风声不断

#### 四、剪辑切点

目光停住
"""
BODY = (CARD.format(n="01", names="夏宁", action="夏宁抬眼。") +
        CARD.format(n="02", names="顾渺、顾渺爸爸", action="顾渺偏头，顾渺爸爸在她身后探头。"))
FRAME = """
##### 第一帧画面 01A/01

**整体画面：** 夏宁站在画左，低头看手，眼睛清晰。
**夏宁（画左）**
- **造型与站位：** 白裙，站在窗边。
- **动作与持物：** 手指拢在身前。
- **情绪与表情：** 紧抿嘴唇。
**环境与光影：** 窗边柔光。

#### 本组完整上传素材表
"""


class GroupFrames(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        directory = Path(root.name)
        (directory/"场01_导演分镜表.md").write_text(BOARD)
        self.path = directory/"场01_H3最终导演思考.md"
        self.story = directory/"剧情.md"
        self.story.write_text("抬眼。")
        self.raw = preamble(BOARD, ["01A=01,02"]) + BODY
        self.plan = self.raw + group("01A", "抬眼。", ["01","02"], FRAME)

    def test_only_one_frame_in_source_and_both_views(self):
        check_board(self.plan, self.path)
        self.assertFalse(any("第一帧画面" in c for c in read_cards(self.raw)))
        self.path.write_text(self.plan)
        for full in (True, False):
            text = context(self.path, "01A", self.story, full=full)
            self.assertEqual(text.count("第一帧画面"), 1)
            self.assertIn("顾渺爸爸在她身后探头", text)
            self.assertNotIn("切镜构图", text)
        self.assertEqual([k for k in questions(self.plan, []) if "首帧" in k], ["组首帧01A/01"])

    def test_reject_misplaced_duplicate_missing_and_hidden_frame(self):
        for bad in (self.plan.replace(FRAME, ""), self.plan.replace(FRAME, FRAME+FRAME),
                    self.plan.replace("01A/01","01A/02"),
                    self.plan.replace("顾渺偏头","**整体画面：** 顾渺偏头"),
                    self.plan.replace("01A=01,02","01A=01 01B=02"),
                    self.plan.replace("顾渺爸爸在她身后探头","她身后有人"),
                    self.plan.replace("顾渺偏头，",""),
                    self.plan.replace("**入画主体**　顾渺、顾渺爸爸","**入画主体**　顾渺")):
            with self.subTest(bad=bad[-500:]), self.assertRaises(ValueError):
                check_board(bad, self.path)

    def test_partition_and_continuation(self):
        for invalid in (None, [], ["01A=01"], ["01A=02,01"], ["01A=01,01,02"],
                        ["01A=01a,01b,02"], ["01A=01a","01B=01c,02"]):
            with self.assertRaises(ValueError):
                preamble(BOARD, invalid)
        raw = preamble(BOARD, ["01A=01a","01B=01b,02"]) + BODY
        edge = "〔同镜，夏宁眼睛抬到一半；声音，风声不断；动势，镜头保持不动〕"
        a = group("01A", "抬", ["01a"], "- 正戏出点 01A → 01B｜"+edge+"视线离开手背。"+FRAME.replace("01A/01","01A/01a"))
        b = group("01B", "眼。", ["01b","02"], "- 入点 01A → 01B｜"+edge+"首变：继续抬眼。"+FRAME.replace("01A/01","01B/01b").replace("低头看手","视线刚离开手背"))
        check_board(raw+a+b, self.path)
        with self.assertRaises(ValueError):
            check_board(raw+a+b.replace("01B/01b","01B/01a"), self.path)
