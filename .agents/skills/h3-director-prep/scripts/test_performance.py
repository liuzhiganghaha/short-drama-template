"""用虚构交接检查三层表演绑定。"""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from check_handoff import timeline
from performance import director, prep, prompt

SOURCE = """<!-- performance-lint: 1 -->
|复演号|依据|相位|接戏事实|手位分工|原镜证据|
|---|---|---|---|---|---|
|02.1|试排=开门|首|林.视线=门|林右手=托杯|看门|
|02.2|剧本=放杯|动|无|林右手=放杯|放下|
|02.3|剧本=抬头|落|林.视线=人|林右手=空|抬头|

### 连续性设计

|镜号|时空|可见主体|起幅核对|变化依据|切出保留|发声顺序|
|---|---|---|---|---|---|---|
|02|店/连续|R01|林.视线=门|听声|林.视线=人|无|
"""
GROUP = """- 切点试偏移 0.1
- 出向挂 3 秒站位尾镜
- 参考排除 Picture 3｜纸｜hands free
- 尾镜复核 空手
|复演时段|执行镜|可见秒|动作秒|最短秒|前置|
|---|---|---|---|---|---|
|02.1|02|1–3|1–1.4|0.2|无|
|02.2|02|1–3|1.4–2|0.4|02.1|
|02.3|02|1–3|2–3|0.5|02.2|

|执行镜号|组内正戏时间|执行说明|
|---|---|---|
|01|0–1秒|开场|
|02|1–3秒|放杯再抬头|
"""
HEADER = """纸
<!-- 复演 02.1 watches the door -->
<!-- 复演 02.2 sets it down -->
<!-- 复演 02.3 raises her head -->
<!-- 尾镜 空手｜her hand is free｜empty right hand -->"""
BODY = "00:01.000 watches the door, at 00:01.400 sets it down, at 00:02.000 raises her head, her hand is free"
RETENTION = "<Picture 3> partially_preserved hands free"


class Performance(unittest.TestCase):
    def dt(self,src=SOURCE):
        codes=[]
        director(src,[{"编号":"02","第一帧画面":"看门","画面演变":"放下抬头"}],
                 "放杯抬头",lambda rule,*a:codes.append(rule))
        return codes

    def hp(self,g=GROUP):
        errors,review=[],[]
        prep(SOURCE,[("01A",g,timeline(g))],errors,review)
        return errors,review

    def hm(self,body=BODY,header=HEADER,ret=RETENTION,tail="empty right hand"):
        return prompt(SOURCE,GROUP,timeline(GROUP),{2:body,3:tail},header,{"retention_analysis":ret})

    def test_control(self):
        self.assertEqual(self.dt(),[])
        self.assertEqual(self.hp(),([],[]))
        self.assertEqual(self.hm(),[])

    def test_conflicting_hand(self):
        self.assertIn("DT501",self.dt(SOURCE.replace("林右手=托杯","林右手=托杯、林右手=拉门")))
    def test_inheritance(self):
        self.assertIn("DT502",self.dt(SOURCE.replace("看门","回头")))
        self.assertIn("DT502",self.dt(SOURCE.replace("林.视线=门","林.视线=人",1)))
    def test_source(self):
        self.assertIn("DT503",self.dt(SOURCE.replace("剧本=放杯","剧本=摔杯")))
    def test_action_order(self):
        self.assertIn("DT504",self.dt(SOURCE.replace("放下|","放下→抬头|")))
    def test_windows(self):
        for key,bad in [("1.4–2","1.2–2"),("1.4–2","1.9–2"),("1–3|2–3","2.1–3|2–3"),("02.2|02","02.2|01")]:
            self.assertIn("HP502",self.hp(GROUP.replace(key,bad))[0][0])
    def test_warnings(self):
        notes=self.hp(GROUP.replace("0.1\n","0.32\n").replace("放杯再抬头","下摇降机移焦"))[1]
        self.assertEqual({n.split()[0] for n in notes},{"HP501","HP503"})
    def test_start_and_timing(self):
        for key,bad in [("watches the door","sees her friend"),("00:02.000","00:01.900"),("00:01.000","00:01.300")]:
            self.assertIn("HM501",self.hm(BODY.replace(key,bad))[0])
    def test_risk(self):
        self.assertIn("HM502",self.hm(ret=RETENTION.replace("hands free","bag"))[0])
    def test_tail(self):
        self.assertIn("HM503",self.hm(tail="holds a bag")[0])
        self.assertIn("HM503",self.hm(header=HEADER.split("<!-- 尾镜")[0])[0])

if __name__=="__main__":
    unittest.main()
