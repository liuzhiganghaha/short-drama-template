"""在真实卡片上验证八维检索、旧词兼容与现场筛选。"""

from copy import deepcopy
from pathlib import Path
from runpy import run_path
from unittest import TestCase, main


class TagTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = run_path(str(Path(__file__).with_name("检索.py")))
        cls.db = cls.lib["load"]()
        cls.lib["validate"](*cls.db)
        cls.cards, _, cls.levels, _ = cls.db
        cls.vocab = cls.cards.vocab

    def find(self, *words, no=(), **options):
        rows = self.lib["search"](self.db, words, set(), set(no), match_all=True, **options)
        return [k for k, *_ in rows]

    def test_three_layers(self):
        found = self.find("关系=疏离")
        self.assertEqual({self.levels[k] for k in found}, {1, 2, 3})
        self.assertIn("MIX_006", found)
        self.assertIn("SEQ_017", found)
        for k, x in self.cards.items():
            self.assertEqual(k in found, "疏离" in x["tags"]["relationship"])

    def test_aliases(self):
        for (dim, word), canonical in self.vocab.names.items():
            self.assertEqual(self.vocab.resolve(dim + "=" + word), ({canonical}, set()))
        self.assertEqual(self.find("关系=渐行渐远"), self.find("relationship=疏离"))
        self.assertEqual(self.find("心理=迟疑"), self.find("心理=犹豫"))
        self.assertIn("SEQ_036", self.find("关系=陌生感"))

    def test_same_word_in_different_dimensions(self):
        self.assertEqual(self.vocab.resolve("疏离")[0], {("emotion", "疏离"), ("relationship", "疏离")})
        self.assertNotEqual(self.find("情绪=疏离"), self.find("关系=疏离"))
        for word in ("关系=孤独", "情绪=孤立", "气氛=孤独", "心理=犹豫不觉"):
            with self.assertRaises(ValueError, msg=word):
                self.find(word)

    def test_parent(self):
        children = self.vocab.groups["relationship", "个人与集体"]
        expected = set().union(*(self.find(self.vocab.label(t)) for t in children))
        self.assertEqual(set(self.find("关系=个人与集体")), expected)

    def test_only_one_step(self):
        direct, related = self.vocab.resolve("关系=隔阂", True)
        self.assertEqual(direct, {("relationship", "隔阂")})
        self.assertIn(("relationship", "疏离"), related)
        self.assertNotIn(("relationship", "主动疏远"), related)
        exact = self.find("关系=隔阂")
        expanded = self.find("关系=隔阂", expand=True)
        self.assertEqual(expanded[: len(exact)], exact)
        self.assertGreater(len(expanded), len(exact))

    def test_joint_query(self):
        found = self.find("情绪=孤独", "关系=孤立", layer=3)
        self.assertIn("SEQ_011", found)
        self.assertNotIn("SEQ_039", found)
        self.assertIn("MIX_001", self.find("情绪=孤独", "关系=孤立", layer=2))

    def test_bad_tags(self):
        for k in ("CAM_MOV_001", "MIX_006", "SEQ_017"):
            for words, error in [
                (["孤独", "孤独"], "重复"),
                (["孤单"], "同义表达"),
                (["孤立"], "关系=孤立"),
                (["孤犊"], "未登记"),
                ([], "非空"),
                (None, "八维"),
            ]:
                tags = deepcopy(self.cards[k]["tags"])
                if words is None:
                    del tags["emotion"]
                else:
                    tags["emotion"] = words
                with self.assertRaisesRegex(ValueError, error):
                    self.vocab.validate(tags, k)

    def test_existing_keywords_and_conditions(self):
        self.assertIn("MIX_016", self.find("签名"))
        self.assertIn("SEQ_001", self.find("认知冲击", layer=3))
        self.assertIn("SEQ_032", self.find("缓慢推镜", layer=3))
        remaining = self.find(no={"后退通道"})
        self.assertTrue({"CAM_MOV_002", "MIX_007", "SEQ_011"}.isdisjoint(remaining))
        self.assertIn("SEQ_001", remaining)


if __name__ == "__main__":
    main()
