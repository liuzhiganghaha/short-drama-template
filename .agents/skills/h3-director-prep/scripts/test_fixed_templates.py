"""从实际协议抽取样例，检查固定文本与动态字段。"""
import sys
import re
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
import check_h3_prompt as check

templates = (BASE.parent / "references/分镜与交接模板.md").read_text()
text = templates.split("### 1. 片尾 3 秒", 1)[1]
blocks = re.findall(r"```text\n(.*?)\n```", text, re.S)
pic = [("Picture 2", "")]
def verify(d, **kwargs):
    return check.check_fixed_templates(d, kwargs.get("duration", 12), kwargs.get("scope", ""),
                                       kwargs.get("story", []), kwargs.get("pano", []), kwargs.get("sketches", []))


class FixedTemplates(unittest.TestCase):
    def test_staging(self):
        tail = blocks[0]
        for key, val in zip(re.findall(r"<[^>]+>", tail), [
                "<Picture 1>", "门口", "3", "柜台", "<Subject 2>", "桌前", "窗", "门", "门把", "右脚承重", "贴裤缝", "握门把",
                "<Subject 3>", "门旁", "桌前", "窗", "窗框", "坐姿", "扶膝", "握杯", "走道空置"]):
            tail = tail.replace(key, val, 1)
        tail = tail.replace("Shot N","Shot 2").replace("00:XX.000","00:09.000").replace("00:XX","00:07").replace("XX.0","9.0").replace("YY.0","12.0")
        def run(t):
            return verify({"subject_definitions":"<Subject 1> 来自 <Picture 1>",
                           "detailed_description":"[Shot 1] 走近。\n"+t},scope="出向挂 3 秒尾镜")
        self.assertEqual(run(tail), [])
        for angle in ("35°", "45°", "55°", "90°"):
            self.assertTrue(run(tail.replace("60°",angle)))
        self.assertTrue(run(re.sub("正戏最后一帧的同一瞬间.*", "", tail.replace("固定 60°","约 35°"))))
        for src, dst in [("固定 60°","约 60°"),("桌前","画面左侧"),("握杯","继续举杯"),("胸口朝","朝"),("左手","右手"),("静态照片","照片"),("（严格","，严格"),("F5.6","F8"),("面朝","看向"),("静止","停住"),
                         ("00:07","00:09"),("9.0 至","8.0 至"),("。\n<Subject 3>","。<Subject 3>")]:
            self.assertTrue(run(tail.replace(src,dst)),src)
        self.assertTrue(run(""))
        self.assertFalse(verify({"detailed_description":"[Shot 1] 一片湖。"}))

    def test_panorama(self):
        d = {"subject_definitions":blocks[1].replace("<Picture N>","<Picture 2>").replace("<Subject A>","<Subject 2>").replace("<Subject B>","<Subject 3>"),
             "retention_analysis":blocks[2].replace("<Picture N>","<Picture 2>"),
             "detailed_description":"自然的中等反差，无过度锐化。[Shot 1] 窗边。"}
        self.assertEqual(verify(d,pano=pic),[])
        current = "正戏机位和景别按各镜描述执行，不因站位图改成高位俯拍或大全景"
        self.assertIn(current, d["subject_definitions"])
        legacy = dict(d, subject_definitions=d["subject_definitions"].replace(current, "本片正戏没有高位俯拍和大全景"))
        self.assertEqual(verify(legacy,pano=pic), [])
        for key, word in [("subject_definitions","仅作为"),("retention_analysis","仅取"),("detailed_description","自然的")]:
            self.assertTrue(verify(dict(d,**{key:d[key].replace(word,"")}),pano=pic))

    def test_plot(self):
        keys = ["subject_definitions","summary","retention_analysis","detailed_description"]
        d = {key:b.replace("<Picture M>","<Picture 2>").replace("N seconds","12 seconds").replace("M 个","1 个")
             for key,b in zip(keys,blocks[3:7])}
        self.assertEqual(verify(d,story=pic),[])
        for key,word in zip(keys,["只提供","直接接着演","照原样","开场不重切"]):
            self.assertTrue(verify(dict(d,**{key:d[key].replace(word,"")}),story=pic))

    def test_sketch(self):
        protocol = (BASE.parent / "references/镜头与跨组衔接.md").read_text()
        line = protocol.split("保留项写「")[1].split("」")[0].replace("<Picture M>","<Picture 2>")
        self.assertEqual(verify({"retention_analysis":line}, sketches=pic),[])
        self.assertTrue(verify({"retention_analysis":line.replace("不继承","参考")}, sketches=pic))
