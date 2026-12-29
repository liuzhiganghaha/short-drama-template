import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_handoff import audit, FIELDS
from check_h3_prompt import check_handoff
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"h3-prompt-md/scripts"))
from select_group import groups, select

columns="|".join(FIELDS)
content="R01|窗边|转头|近景|侧面平视|侧脸|窗光|固定|风|轻笑|靠窗站定|嘴角上扬|笑意刚起时切"
source=f"## 场01 门口\n|编号|自然预估时长|{columns}|\n|01|约8秒|{content}|"
plan=f"""|组号|源镜及区间|正戏秒数|生成秒数|出词状态|交付状态|
|01Z|01a|4|4|就绪|已写待联核|
|01AA|01b|4|4|就绪|未写|
### 生成组 01Z｜门口｜生成总秒数4秒
- Ref2VA · `h3_提示词/01Z_前.md`
|源镜号|组内正戏时间|{columns}|
|01a|0–4秒|{content}|
### 生成组 01AA｜接｜生成总秒数4秒
- Ref2VA · `h3_提示词/01AA_后.md`
- `参考帧/01Z_剧情尾帧.png`
- 出向不挂尾镜
|源镜号|组内正戏时间|{columns}|
|01b|0–4秒|{content}|
"""


class HandoffTest(unittest.TestCase):
    def test_camera_columns(self):
        for name,value in zip(FIELDS[3:7]+FIELDS[-3:],content.split("|")[3:7]+content.split("|")[-3:]):
            with self.subTest(name=name):
                with self.assertRaisesRegex(ValueError,"01a.*"+name):
                    audit(source,plan.replace("|"+value+"|","||",1),"01")
                self.assertTrue(any(name in item for item in audit(source,plan.replace(value,"改动",1),"01")[1]))

    def test_split(self):
        self.assertEqual(audit(source,plan,"01")[:2],([],[]))
        for bad in (plan.replace("01b","01c"),plan.replace("01a","02a")):
            self.assertTrue(audit(source,bad,"01")[0])
        with self.assertRaisesRegex(ValueError,"跳空"):
            audit(source,plan.replace("0–4","1–4"),"01")
        self.assertTrue(audit(source,plan.replace("轻笑","沉默"),"01")[1])

    def test_group_progress(self):
        with TemporaryDirectory() as temp:
            root=Path(temp)
            path=root/"docs/场01_H3最终导演思考.md"
            path.parent.mkdir()
            path.write_text(plan)
            self.assertEqual(select(groups(path))[0][0],"01Z")
            (root/"h3_提示词").mkdir()
            (root/"h3_提示词/01Z_前.md").write_text("稿")
            self.assertEqual(select(groups(path),"01Z")[0][0],"01AA")
            self.assertFalse(select(groups(path),ready=True))
            self.assertFalse(select(groups(path),"01AA"))

    def test_prompt_timing_and_source(self):
        scope=plan.split("### 生成组 ")[-1]
        row=("Picture 2","../参考帧/01Z_剧情尾帧.png","首帧")
        def run(r=row,d=4,t="[Shot 1] A",k="Ref2VA"):
            return check_handoff(scope,k,[r],d,t,"01AA")
        self.assertFalse(run())
        self.assertTrue(run(d=5))
        self.assertTrue(run(k="I2VA"))
        self.assertTrue(run(t="[Shot 1] A [Shot 2] At 00:02.000, B"))
        self.assertTrue(run(("Picture 2","../参考帧/01A_剧情尾帧.png","首帧")))


class IntegratedActingTest(unittest.TestCase):
    def test_vertical_split(self):
        from test_director_cards import CARD
        src = CARD.replace("4.5 秒","8 秒")
        first = plan.replace("转头","她回头。<br>> 林秋：等等，",1)
        valid = first.replace("转头","回身。<br>> 林秋（画外）：别走。",1)
        self.assertFalse(audit(src,valid,"01")[0])
        for bad in (first,valid.replace("林秋：","王红："),valid.replace("别走。","别走。别走。")):
            self.assertTrue(any("对白" in x for x in audit(src,bad,"01")[0]))

    def test_copy_scene_split(self):
        from test_director_cards import CARD
        from copy_scene import compose, BLOCK
        src = "# 总纲\n\n" + CARD.replace("4.5 秒", "8 秒").rstrip()
        extra = "上传表版本：1\n" + plan.replace("源镜号", "执行镜号").replace(
            columns, "执行说明").replace(content, "0–4秒，停在逗号", 1).replace(
            content, "4–8秒，逗号后接话")
        output = compose(src, 1, extra)
        self.assertEqual(BLOCK.sub("", output), src)
        self.assertFalse(audit(src, output, 1)[0])
        self.assertTrue(audit(src, output.replace("# 总纲", "# 改动"), 1)[0])
        self.assertTrue(audit(src, output.replace("等等", "等"), 1)[0])
        with self.assertRaisesRegex(ValueError, "跳空"):
            compose(src, 1, extra.replace("0–4秒|", "1–4秒|"))
