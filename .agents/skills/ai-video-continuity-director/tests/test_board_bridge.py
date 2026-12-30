"""在临时目录复演选表、补全、切镜和同镜续拍，保留真实的五节稿回归。"""
import re
import tempfile
import unittest
from pathlib import Path

from test_director import PLAN, SOURCE, SKILL
from test_group_story import group
from method_fixture import complete, prepare_shots, STORY
from method_review import run_stages, STAGES
from board_bridge import check_edges, check_board, review_board
from storyboard import parse, preamble
from group_story import context
from director_cards import read_cards

BOARD = ("## 场01 工作室\n\n" + SOURCE.split("<!-- director-plan: v5 -->")[1].split(
    "### 场内资产白名单")[0].strip().replace("**空间与声音**", "**场面调度**") + """

### 导演分镜表

|镜号|自然秒数|取景与运动|起幅主体|动作与表演|声音与对白|落幅与剪点|
|---|---|---|---|---|---|---|
|01|5|中全景收至三人中景，小幅横摇，焦点移到自由端近侧，柔和半影，筒口留一道窄亮边|高个姑娘、工作室朋友、池屿|身影被板沿短暂遮住|听到脚步|朋友抬眼|
|02|5|三人中近景|高个姑娘、工作室朋友、池屿|〔朋友眉心拢起〕|工作室朋友「夏宁一答应，我们就出去？」，池屿「再等等。」|疑惑刚起|
|03|5|两人背后固定距离，肩线之间，肤色与前镜一致|工作室朋友、高个姑娘、池屿|脚没换位|池屿「咱们还得等顾渺答应呢。」|第一次转眼留给下一镜|
|04|6|后移|高个姑娘、工作室朋友、池屿|左臂一直夹着筒，朋友手仍轻覆|闷笑，笑气闷在掌心|捂嘴后切|
""")
RAW = preamble(BOARD) + SOURCE.split("### 场内资产白名单\n", 1)[1]
EDGE = "〔同镜，两手仍握着；声音，呼吸未收；动势，镜头向右缓移〕"


def pair(edge=EDGE, second="01b"):
    return (group("01A", "起。", ["01a" if second=="01b" else "01"],
                  f"- 正戏出点 01A → 01B｜{edge}手指已合拢。") +
            group("01B", "落。", [second], f"- 入点 01A → 01B｜{edge}两手在画左。首变：两手向上抬。"))


class BoardTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.work = Path(d.name)
        self.board = self.work / "场01_导演分镜表.md"
        self.board.write_text(BOARD)
        self.plan = self.work / "场01_H3最终导演思考.md"

    def test_storyboard_example(self):
        md = (SKILL.parent / "10-ai-video-director/references/分镜与验收.md").read_text()
        sample = md.split("```markdown\n")[1].split("```")[0]
        self.assertEqual(parse(sample)[1]["入画主体"], "顾渺、顾渺爸爸")
        self.assertEqual(parse(sample.replace("|01|4|","|01|20.5|"))[0]["自然秒数"], "20.5")
        for bad in ("0", "-1", "3秒"):
            with self.assertRaises(ValueError):
                parse(sample.replace("|01|4|",f"|01|{bad}|"))

    def test_actor_missing_even_with_other_mentions(self):
        check_board(RAW, self.plan)
        bad = re.sub(r"\*\*高个姑娘（画左前景）\*\*.*?(?=\*\*工作室朋友（画左后景）)", "", RAW, flags=re.S)
        self.assertEqual(len(list(read_cards(bad))), 4)
        with self.assertRaisesRegex(ValueError,"02 起幅主体.*高个姑娘"):
            check_board(bad, self.plan)

    def test_stale_board_and_protected_decisions(self):
        for old, new, error in [("5 秒","4 秒","时长"),("再等等。","等。","原话"),
                                ("朋友眉心拢起","朋友笑了","指定")]:
            with self.subTest(old=old), self.assertRaisesRegex(ValueError,error):
                check_board(RAW.replace(old,new),self.plan)
        self.board.write_text(BOARD.replace("疑惑刚起","收起笑意"))
        with self.assertRaisesRegex(ValueError,"分镜依据"):
            check_board(RAW,self.plan)
        self.board.unlink()
        with self.assertRaisesRegex(ValueError,"缺导演分镜表"):
            check_board(RAW,self.plan)

    def test_cut_and_continuation(self):
        check_edges(pair())
        check_edges(pair("〔切镜，站位不动；声音，呼吸未收〕","02"))
        for bad in (pair().replace("右缓移","左缓移",1), pair().replace("首变","落幅"),
                    pair().replace("动势","别的"), pair().replace("同镜","切镜"), pair().replace("声音","环境")):
            with self.assertRaisesRegex(ValueError, "01A → 01B"):
                check_edges(bad)

    def test_context_rechecks_board(self):
        story = self.work/"剧情.md"
        story.write_text("起。落。")
        self.plan.write_text(RAW + "\n" + pair())
        self.assertIn("### 镜头 01", context(self.plan,"01B",story))
        self.plan.write_text(self.plan.read_text().replace("右缓移","左缓移",1))
        with self.assertRaisesRegex(ValueError,"交接事实"):
            context(self.plan,"01B",story)

    def test_four_stages_reattach_and_verify(self):
        for stage in STAGES:
            self.assertEqual(run_stages(BOARD,1,self.work,stage,init=True),[])
            prefix = "分镜表-" if stage in ("分镜","复看") else ""
            path = self.work/f"场01-{prefix}{stage}.md"
            complete(path,stage)
            if stage == "分镜":
                text = path.read_text()
                for row in ("01｜先拍池屿正脸等她回答｜视线被展板压住｜少了听脚步猜来人的过程",
                            "04｜捂住以后只听到衣料摩擦｜掌心截断了笑声｜听不见险些露馅的紧张"):
                    text = text.replace("镜号｜替代拍法｜实际效果｜具体损失",row,1)
                path.write_text(text)
            self.assertEqual(run_stages(BOARD,1,self.work,stage,seal=True,story=STORY),[])
        review_board(RAW,self.plan,self.work,STORY)
        for stage in ("分镜","复看"):
            self.assertEqual(run_stages(RAW,1,self.work,stage,init=True),[])
            complete(self.work/f"场01-{stage}.md",stage)
            if stage=="分镜":
                prepare_shots(RAW,self.work)
            self.assertEqual(run_stages(RAW,1,self.work,stage,seal=True,story=STORY),[])
        review_board(RAW,self.plan,self.work,STORY)
        self.assertEqual(run_stages(RAW,1,self.work,story=STORY),[])

    def test_take_review_requires_frames_on_both_sides(self):
        from take_review import add_cuts, samples
        self.plan.write_text(RAW + "\n" + group("01A","起。",["01","02","03"]))
        info = {"总帧数": 300, "站位起帧": 240, "来源组": "01A"}
        for bad in ([], [10], [10,10], [101,90], [12,240]):
            with self.assertRaises(ValueError):
                add_cuts(info,bad,self.plan)
        add_cuts(info,[23,108],self.plan)
        self.assertEqual(samples(info)["正戏"],[0,22,23,107,108,119,239])

    def test_prompt_view_and_full_view(self):
        story = self.work/"剧情.md"
        story.write_text("起。落。")
        self.plan.write_text(RAW + "\n" + pair())
        output = context(self.plan,"01B",story)
        self.assertNotIn("第一帧画面",output)
        self.assertIn("以本组入点",output)
        self.assertIn("两手在画左",output)
        self.plan.write_text(RAW + "\n" + group("01A","起。落。",["01","02"]))
        output = context(self.plan,"01A",story)
        self.assertEqual(output.count("一、第一帧画面"),1)
        self.assertIn("切镜构图", output)
        self.assertIn("高个姑娘（画左前景）",output)
        self.assertIn("夏宁一答应",output)
        self.assertEqual(context(self.plan,"01A",story,full=True).count("一、第一帧画面"),2)

    def test_twenty_second_take_to_h3_cli(self):
        import subprocess
        import sys
        from copy_scene import compose
        from check_handoff import audit
        board = BOARD.split("|02|5|")[0].replace("|01|5|","|01|20|")
        self.board.write_text(board)
        raw = preamble(board) + SOURCE.split("### 场内资产白名单\n",1)[1].split("### 镜头 02")[0].replace("5 秒　　","20 秒　　")
        extra = """上传表版本：1
|组号|源镜及区间|正戏秒数|生成秒数|
|---|---|---|---|
|01A|01a|11|11|
|01B|01b|9|9|

"""
        edge = "〔同镜，池屿绕出板沿；声音，脚步在近处继续；动势，镜头仍在横摇〕"
        a = group("01A","起。",["01a"],f"- 正戏出点 01A → 01B｜{edge}池屿在画右露出半张脸。")
        b = group("01B","落。",["01b"],f"- 入点 01A → 01B｜{edge}池屿在画右露出半张脸，两个姑娘在画左前景仍抱筒。首变：池屿继续绕出。")
        from copy_scene import BLOCK
        extra += BLOCK.findall(a)[0].replace("0–1秒|等待","0–11秒|原镜0–11秒") + "\n\n"
        extra += BLOCK.findall(b)[0].replace("0–1秒|等待","0–9秒|原镜11–20秒")
        plan = compose(raw,1,extra)
        errors, _, counts = audit(raw,plan,1)
        self.assertEqual(errors,[])
        self.assertIn("正戏 20 秒",counts)
        self.plan.write_text(plan)
        story = self.work/"剧情.md"
        story.write_text("起。落。")
        command = [sys.executable,"-B",SKILL.parent/"h3-prompt-md/scripts/select_group.py",
                   self.plan,"--context","01B","--story",story]
        result = subprocess.run(command,capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn("池屿在画右露出半张脸",result.stdout)
        self.assertIn("原镜11–20秒",result.stdout)
        self.assertNotIn("第一帧画面",result.stdout)
        self.assertIn("第一帧画面",subprocess.check_output(command+["--full"],text=True))
