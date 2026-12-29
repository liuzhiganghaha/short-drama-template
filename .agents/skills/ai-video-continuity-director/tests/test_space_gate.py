"""用独立小场景试错，既不读真实素材，也不改变项目。"""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import state_gate  # 加载导演脚本使用的相邻技能路径
import space_gate
import take_review
import upload_manifest


class SpaceTest(unittest.TestCase):
    plan = """## 场08
|C01|场景图|
|C02|反打图|
### 生成组 08E
- 出向挂 3 秒站位尾镜，底图 C01，签到桌靠梯端上方朝玻璃门
"""
    cards = {"12": {"机位与角度": "桌侧横看展板", "使用素材": "C02、R03"}}
    sheet = (ROOT/"references/场景空间与成片验收.md").read_text().split("~~~markdown\n")[1].split("~~~")[0]
    opening = {("R03 甲", "双手"): ("左手持刀", "", ""), ("R02 乙", "双手"): ("左手垂下", "", "")}
    changes = [("扣住", "R03 甲", "双手", "右手扣夏宁右上臂，左手持刀", ""),
               ("扣住", "R02 乙", "双手", "右上臂被宋栖攥住", ""),
               ("挣开", "R03 甲", "双手", "右手失去接触", ""),
               ("挣开", "R02 乙", "双手", "右臂挣脱", "")]

    def issues(self, sheet, changes=None):
        scene = {"08E": ("08E｜演示", {"原镜": "12"}, self.opening, changes or self.changes)}
        text = sheet.replace("09·拽开","12·扣住").replace("19·挣开","12·挣开")
        return list(space_gate.validate(text, self.plan, self.cards, scene))

    def test_missing_sheet(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, "缺场景空间表"):
            space_gate.sheet(self.plan + "\n#### 最终原文", Path(tmp)/"状态.md")

    def test_projection(self):
        self.assertFalse(self.issues(self.sheet))
        for old, new, reason in [
            ("|限用|", "|同向|", "异向图"), ("|限用|", "|无支撑|", "补图"),
            ("L01、L03、L04", "L01、L02", "机后"),
            ("|L03|L04|限用", "|L02|L04|限用", "纵深"),
            ("|08E站位|", "|08F站位|", "漏镜"),
            ("|桌侧横看展板|", "|门内看电梯|", "机位短引"),
            ("|L04|L02|L03|L01|", "|L03|L02|L04|L01|", "反打左右")]:
            with self.subTest(old=old):
                self.assertIn(reason, str(self.issues(self.sheet.replace(old, new))))

    def test_temporary_break_and_missing_release(self):
        bad = self.changes[:2] + [("转头", "R03 甲", "双手", "双臂交叠", "")] + self.changes[2:]
        self.assertIn("转头", str(self.issues(self.sheet, bad)))
        self.assertIn("解除", str(self.issues(self.sheet, self.changes[:-1])))

    def test_stale_pose(self):
        data = {("R01 甲", "姿态"): ("左手仍牵着", "", ""), ("R01 甲", "双手"): ("左手落空", "", "")}
        scene = {"08E": ("08E｜试排", {"原镜":"12"}, data, [])}
        self.assertIn("矛盾", str(list(space_gate.continuity(scene, []))))


class ReviewTest(unittest.TestCase):
    def test_evidence(self):
        info = {"总帧数": 243, "帧率": 24, "站位起帧": 170, "站位最大平均差": 13.6}
        report = take_review.template(info)
        self.assertEqual(take_review.samples(info)["站位"], [170,206,242])
        self.assertIn("缺具体画面证据", str(take_review.problems(info, report)))
        self.assertIn("明显变化", str(take_review.problems(info, report)))
        self.assertIn("不一致", str(take_review.problems(dict(info, 源片="换片"), report)))

    def test_upload_requires_review_and_matches_pixels(self):
        import cv2
        import numpy as np
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            plan = root/"docs/场08_H3最终导演思考.md"
            video = root/"视频/08E_试片.avi"
            image = root/"参考帧/v1/08E_全景尾帧.png"
            for p in (plan, video, image):
                p.parent.mkdir(parents=True)
            plan.write_text("上传表版本：1")
            scope = f"""### 生成组 08F
{upload_manifest.TITLE}
{upload_manifest.HEADER}
|---|---|---|---|---|
|Picture 1|站位图|`../参考帧/v1/08E_全景尾帧.png`|站位弱参考|08E v1 已核|
"""
            def check():
                return str(upload_manifest.check(scope, plan))
            array = np.zeros((48,64,3), np.uint8)
            writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"MJPG"), 10, (64,48))
            self.assertTrue(writer.isOpened())
            for _ in range(40):
                writer.write(array)
            writer.release()
            cv2.imwrite(str(image), array)
            log = {"视频":video.name, "来源组":"08E", "源片路径":str(video), "总帧数":40,
                   "fps":10, "尾镜切入秒":1, "全景尾帧":{"文件":image.name,"帧":39}}
            (image.parent/"尾帧记录.jsonl").write_text(json.dumps(log))
            self.assertIn("没有成片验收记录", check())
            report = take_review.template(take_review.inspect(video, 10, "08E"))
            path = take_review.record_path(video)
            path.parent.mkdir()
            for section in ("正戏", "站位"):
                report[section]["结论"] = "通过"
                for num, entry in report[section]["帧证"].items():
                    entry.update({"机位与地标": num+"帧朝门未见双梯", "人物与接触": "空景中看不到人物",
                                  "道具与归属": "画面内没有道具"})
            path.write_text(json.dumps(report))
            self.assertEqual(check(), "[]")
            report["正戏"]["结论"] = "退回"
            path.write_text(json.dumps(report))
            self.assertIn("正戏未通过", check())
            cv2.imwrite(str(image), array + 70)
            self.assertIn("与源片末帧不一致", check())
