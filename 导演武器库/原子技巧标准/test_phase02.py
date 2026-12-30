"""Phase 02 的来源、聚合、结构、调用与反例测试。运行时只改临时副本。"""

from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
from unittest import TestCase, main
import csv
import json
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
CLI = ROOT.parent / "导演意图索引" / "检索.py"
P = run_path(str(ROOT / "原子技巧.py"))
R = run_path(str(CLI))


class Phase02(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = R["load"]()
        R["validate"](*cls.db)
        cls.out, cls.classes = P["build"](cls.db)

    def find(self, word=None, **kwargs):
        return P["lookup"](self.out, self.classes, self.db, word, **kwargs)

    def bad(self, k, path, value, message):
        obj = deepcopy(self.out[k])
        node = obj
        for key in path[:-1]:
            node = node[key]
        if value is None:
            del node[path[-1]]
        else:
            node[path[-1]] = value
        with self.assertRaisesRegex(ValueError, message):
            P["validate"]({**self.out, k: obj}, self.classes, self.db)

    def test_full_coverage(self):
        c, paths, levels, _ = self.db
        self.assertEqual(set(self.out), {k for k in c if levels[k] == 1})
        self.assertEqual({x["category"] for x in self.out.values()}, set(self.classes))
        self.assertEqual(len(self.classes), 16)
        self.assertTrue(all(x["directorial_intent"] is None for x in self.out.values()))
        self.assertEqual(len(P["INTENT"]), 12)
        for k, x in self.out.items():
            self.assertEqual(x["name"], paths[k].stem)
            self.assertEqual(
                x["combination_ids"], sorted(i for i in c if levels[i] == 2 and k in c[i]["components"])
            )

    def test_aliases_and_ids(self):
        for k, x in self.out.items():
            for name in [
                k,
                x["name"],
                x["english_name"].lower(),
                *x["aliases"],
                *x["legacy"],
                *x["legacy"].values(),
            ]:
                self.assertEqual(P["resolve"](self.out, name), k)
        with self.assertRaises(ValueError):
            self.find("不存在的卡片")

    def test_category(self):
        self.assertEqual(self.find(category="03"), self.find(category="运镜库"))
        self.assertTrue(any(x["id"] == "CAM_MOV_028" for x in self.find(category="跟随类")))
        with self.assertRaisesRegex(ValueError, "分类不存在"):
            self.find(category="17")

    def test_associations(self):
        x = self.find("缓推", part="关联")
        self.assertEqual(x["base"]["id"], "CAM_MOV_008")
        self.assertEqual(
            [i["id"] for i in x["alternatives"] if i["type"] == "TechniqueCombination"],
            ["MIX_055", "MIX_056"],
        )
        self.assertIn("MIX_002", [i["id"] for i in x["combination_ids"]])
        self.assertIn("CAM_MOV_001", [i["id"] for i in self.find("纵向移动", part="关联")["presets"]])
        self.assertEqual(len(self.find("螺旋环绕", part="关联")["components"]), 2)

    def test_parameters_prompts(self):
        self.assertEqual(set(self.find("移焦", part="参数")["controls"]), {"焦点目标", "清晰范围"})
        for k in self.out:
            prompts = self.find(k, part="描述")
            self.assertEqual(set(prompts), {"image_zh", "zh", "en", "sound_zh"})
            self.assertEqual(prompts["sound_zh"], self.find(k, part="声音"))

    def test_legacy_format_and_template(self):
        rows = re.findall(
            r"```(?:yaml|json)\n(.*?)\n```", (ROOT / "标准模板.md").read_text(encoding="utf-8"), re.S
        )
        self.assertEqual(len(rows), 4)
        k = "CAM_MOV_028"
        card = R["atomic"](self.db[1][k], rows[0])
        self.assertEqual(card["id"], k)
        self.assertEqual(json.loads(rows[1])[k], self.db[3][k])
        self.assertEqual(json.loads(rows[2])[k], P["read_json"](ROOT / "补充卡" / "03.json")[k])
        self.assertIn("CAM_MOV_013", json.loads(rows[3]))
        self.assertEqual(self.out[k]["tags"]["emotion"], [])

    def test_duplicate_yaml_id(self):
        with TemporaryDirectory() as d:
            b = Path(d)
            shutil.copytree(ROOT.parent / "导演意图索引", b / "导演意图索引")
            f = self.db[1]["CAM_MOV_001"]
            (b / f).parent.mkdir(parents=True)
            shutil.copyfile(ROOT.parent / f, b / f)
            shutil.copyfile(ROOT.parent / f, (b / f).with_name("重复卡.yaml"))
            with self.assertRaisesRegex(ValueError, "重复"):
                R["load"](b)

    def test_duplicate_keys(self):
        with self.assertRaisesRegex(ValueError, "重复"):
            json.loads('{"A":1,"A":2}', object_pairs_hook=P["unique"])
        with self.assertRaisesRegex(ValueError, "重复"):
            R["unique_json"]([("A", 1), ("A", 2)])

    def test_missing_and_extra_fields(self):
        self.bad("SOUND_002", ["prompt", "sound_zh"], None, "字段缺失")
        self.bad("SOUND_002", ["parameters", "controls", "无关控制"], "有", "专属参数")
        self.bad("SOUND_002", ["review", "check"], None, "复核")
        self.bad("SOUND_002", ["prompt", "image_zh"], "", "为空")

    def test_invalid_types_categories_and_aliases(self):
        self.bad("BLOCK_001", ["parameters", "duration_reference"], 5, "参数类型")
        self.bad("CAM_MOV_001", ["category"], "伪分类", "非法分类")
        self.bad("CAM_MOV_001", ["subcategory"], "伪子类", "分类与目录")
        self.bad("CAM_MOV_001", ["aliases"], ["移焦"], "冲突")
        self.bad("CAM_MOV_001", ["principle", "visual"], "非列表", "类型")

    def test_duplicate_content(self):
        self.bad("CAM_MOV_002", ["definition"], self.out["CAM_MOV_001"]["definition"] + "。", "定义重复")
        self.bad("CAM_MOV_002", ["id"], "CAM_MOV_001", "编号重复")
        self.bad(
            "CAM_MOV_002",
            ["granularity", "preset"],
            self.out["CAM_MOV_001"]["granularity"]["preset"],
            "参数重复",
        )

    def test_missing_reference_and_self_reference(self):
        self.bad("CAM_MOV_001", ["relations", "compatible"], ["CAM_MOV_001"], "自指")
        self.bad("CAM_MOV_001", ["relations", "alternatives"], ["MISSING_404"], "目标不存在")
        self.bad("CAM_MOV_001", ["granularity", "base_id"], "CAM_MOV_002", "基卡非法")
        self.bad("CAM_MOV_019", ["granularity", "components"], ["CAM_MOV_019", "CAM_MOV_018"], "组合组件")

    def test_parameter_conflicts(self):
        for k, f, v, msg in [
            ("CAM_MOV_003", "direction", "向前推进", "位移冲突"),
            ("CAM_MOV_025", "direction", "垂直升高", "升降方向"),
            ("CAM_MOV_011", "direction", "从背后跟随", "跟拍方位"),
            ("CAM_ANG_004", "direction", "向上仰拍", "顶拍方向"),
            ("TRANS_001", "duration_reference", "转场2秒画面叠化", "硬切"),
            ("CAM_MOV_001", "direction", "向后", "推拉方向"),
            ("CAM_MOV_001", "duration_reference", "8-2秒", "反向"),
            ("CAM_MOV_001", "duration_reference", "0秒", "非正"),
            ("CAM_MOV_001", "focal_length", "固定焦距并连续变焦", "变焦冲突"),
            ("SPECIAL_001", "direction", "后退同时向短焦端变焦", "方向冲突"),
            ("TIME_001", "speed", "两倍速回放", "播放倍率"),
        ]:
            with self.subTest(k=k, value=v):
                self.bad(k, ["parameters", f], v, msg)
        x = self.out["TRANS_001"]
        P["check_parameters"](x["id"], x["parameters"], x["granularity"])

    def test_professional_review(self):
        self.bad("CAM_MOV_001", ["review", "status"], "已专业复核", "复核")
        self.bad("CAM_MOV_001", ["review", "status"], "任意状态", "状态无效")
        with TemporaryDirectory() as d, redirect_stdout(StringIO()):
            out = deepcopy(self.out)
            out["CAM_MOV_001"]["review"] = {"status": "待专业复核", "check": "检查焦点"}
            with self.assertRaisesRegex(ValueError, "未完成专业复核"):
                P["check_outputs"](out, self.classes, self.db, update=True, strict=True, root=Path(d))

    def test_generated_files_and_handoffs(self):
        docs = P["artifacts"](self.out, self.classes, self.db)
        for file, body in docs.items():
            self.assertEqual((ROOT / file).read_text(encoding="utf-8"), body)
        ids = list(csv.DictReader(StringIO(docs["第四阶段技巧ID.tsv"]), delimiter="\t"))
        self.assertEqual({row["技巧ID"] for row in ids}, set(self.out))
        terms = csv.DictReader(StringIO(docs["第三阶段标签清单.tsv"]), delimiter="\t")
        pairs = {(row["维度字段"], row["标准词"], k) for row in terms for k in row["引用ID"].split("、")}
        self.assertEqual(
            pairs, {(d, t, k) for k, x in self.out.items() for d, v in x["tags"].items() for t in v}
        )
        with TemporaryDirectory() as d, redirect_stdout(StringIO()):
            root = Path(d)
            P["check_outputs"](self.out, self.classes, self.db, update=True, root=root)
            (root / "基础索引.md").write_text("改动", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "过期"):
                P["check_outputs"](self.out, self.classes, self.db, root=root)

    def test_export_schema(self):
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest("可选交叉检查需要 jsonschema")
        schema = json.loads((ROOT / "AtomicTechnique.schema.json").read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        for x in self.out.values():
            validator.validate(x)
        obj = deepcopy(self.out["SOUND_001"])
        obj["parameters"]["controls"] = self.out["LENS_001"]["parameters"]["controls"]
        self.assertFalse(validator.is_valid(obj))

    def test_cli(self):
        def call(*args):
            return subprocess.run([sys.executable, "-B", str(CLI), *args], capture_output=True, text=True)

        result = call("--原子", "跟拍")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), self.out["CAM_MOV_028"])
        self.assertEqual(
            call("--读取", "声音桥", "--声音").stdout.strip(), self.out["SOUND_001"]["prompt"]["sound_zh"]
        )
        self.assertNotEqual(call("--参数").returncode, 0)


if __name__ == "__main__":
    main()
