"""导演镜头表十五列映射与正式稿校验。"""
import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'director-thinking' / 'scripts'))
from check_director_plan import parse_scene_beats_and_shots

NEW = """|编号|自然预估时长|使用素材|第一帧画面|画面演变|景别|机位与角度|构图与焦点|光影|运镜|声音|表演与台词|人物站位与调度|情绪与表情|剪辑切点|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|01|约20秒|C01、R02（开门后）、A01|杯沿|露出双手|特写|侧面|杯沿清晰|窗光|后拉|雨声|抬眼|桌边坐定|指尖绷紧|双手露全时切|"""


class DirectorColumns(unittest.TestCase):
    def test_required(self):
        for value in NEW.splitlines()[2].strip("|").split("|")[2:]:
            with self.subTest(value=value):
                self.assertTrue(parse_scene_beats_and_shots(NEW.replace("|"+value+"|","||"),"01",False)[2])

    def test_layouts(self):
        _, rows, errors = parse_scene_beats_and_shots(NEW,"01",False)
        self.assertFalse(errors)
        keys = "shot_size camera_angle composition_focus lighting movement sound acting blocking emotion cut".split()
        self.assertEqual([rows[0][k] for k in keys],"特写 侧面 杯沿清晰 窗光 后拉 雨声 抬眼 桌边坐定 指尖绷紧 双手露全时切".split())
        self.assertTrue(parse_scene_beats_and_shots(NEW.replace("景别|机位与角度|构图与焦点|光影","机位与构图"),"01",False)[2])

    def test_missing(self):
        for value in ('||', '|'):
            self.assertTrue(parse_scene_beats_and_shots(NEW.replace('|露出双手|', value), '01', False)[2])

    def test_static(self):
        _, rows, errors = parse_scene_beats_and_shots(NEW.replace('露出双手','保持原状').replace('后拉','固定'), '01', False)
        self.assertFalse(errors)
        self.assertEqual(rows[0]['evolution'], '保持原状')

    def test_natural_duration(self):
        table = NEW.replace("约20秒","约20.5秒")
        _, rows, errors = parse_scene_beats_and_shots(table, '01', False)
        self.assertFalse(errors)
        self.assertEqual(rows[0]['duration_seconds'], 20.5)
        self.assertEqual(rows[0]['visual'], '杯沿')
        self.assertEqual(rows[0]['evolution'], '露出双手')
        for bad in ('', '0秒', '-1秒'):
            self.assertTrue(parse_scene_beats_and_shots(table.replace('约20.5秒', bad), '01', False)[2])

    def test_final_plan_groups(self):
        from check_h3_prompt import extract_group_block, parse_inbound_tail_switches
        plan = """## 生成组总览
|01A|01B|
### 生成组 01A｜起镜｜11秒
- 入向尾帧开关：不用尾帧
#### 分镜
02a
### 生成组 01B｜续拍｜9秒
- 入向尾帧开关：仅用剧情尾帧｜A链=0→1
#### 分镜
02b
"""
        for group, shot, inbound in [('01A','02a',False), ('01B','02b',True)]:
            scope, found, duplicate = extract_group_block(plan, group)
            self.assertTrue(found and not duplicate)
            self.assertIn(shot, scope)
            self.assertEqual(scope.count('#### 分镜'), 1)
            self.assertEqual(parse_inbound_tail_switches(scope)[:2], (inbound, False))

    def test_materials_and_duration(self):
        table = NEW
        _, rows, errors = parse_scene_beats_and_shots(table, '01', False)
        self.assertFalse(errors)
        self.assertEqual(rows[0]['duration_seconds'], 20)
        self.assertEqual(rows[0]['materials'], 'C01、R02（开门后）、A01')
        self.assertEqual(rows[0]['visual'], '杯沿')
        self.assertEqual(rows[0]['evolution'], '露出双手')
        self.assertTrue(parse_scene_beats_and_shots(table.replace(rows[0]['materials'], ''), '01', False)[2])
