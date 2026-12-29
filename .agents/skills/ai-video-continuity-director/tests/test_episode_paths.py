"""按集存放、按组等帧、换版和旧目录兼容的离线回归。"""
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import unittest

SKILLS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SKILLS / "h3-prompt-md/scripts"))
sys.path.insert(0, str(SKILLS / "ai-video-continuity-director/scripts"))
from select_group import groups, select
from check_h3_prompt import check_handoff


def load(name, path):
    sys.path.insert(0, str((SKILLS / path).parent))
    spec = importlib.util.spec_from_file_location(name, SKILLS / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


init = load("init_episode", "00-初始化/scripts/init_episode.py")
video = load("u08", "05-scsp/scripts/u08.py")


class EpisodePaths(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ep = self.root / "第034集_婚礼"
        self.ep.mkdir()
        init.initialize_new(self.root, 34, "婚礼")
        self.plan = self.ep / "docs/场07_H3最终导演思考.md"
        self.frames = self.ep / "参考帧/v2"
        self.frames.mkdir()
        self.story = self.frames / "07A_剧情尾帧.png"
        self.wide = self.frames / "07A_全景尾帧.png"
        self.prompts = self.ep / "h3_提示词"

    def test_init(self):
        for part in ("可拍剧情/分场原稿", "可拍剧情/最终稿", "可拍剧情/分组稿", "后期增强/预览", "后期增强/正式"):
            self.assertTrue((self.ep / part).is_dir())
        self.assertEqual(init.initialize_new(self.root, 34)["新建"], [])
        self.assertFalse((self.root / "第34集").exists())

    def test_relative_inputs(self):
        prompt = self.prompts / "07B_门口.md"
        self.story.write_bytes(b"adopted")
        other = self.root / "另一个项目"
        other.mkdir()
        duplicate = self.root / "参考帧/v2/07A_剧情尾帧.png"
        duplicate.parent.mkdir(parents=True)
        duplicate.write_bytes(b"wrong")
        old = Path.cwd()
        try:
            os.chdir(other)
            rel = "../参考帧/v2/07A_剧情尾帧.png"
            self.assertEqual(Path(video.resolve_path(rel, prompt)), self.story)
            self.story.unlink()
            with self.assertRaises(SystemExit):
                video.resolve_path(rel, prompt)
        finally:
            os.chdir(old)

    def test_partial_delivery(self):
        self.plan.write_text("""|组号|入向 A 来源及版本|入向 B 来源及版本|出词状态|交付状态|
|---|---|---|---|---|
|07A|无|无|就绪|已复核|
|07B|07A 原图 v2 已核|07A 全景 v2 已核|就绪|未写|
|07C|无|07A 全景 v2 已核|就绪|未写|
|07D|无|无|就绪|未写|
### 生成组 07A
`h3_提示词/07A_前.md`
- 出向挂 3 秒站位尾镜
### 生成组 07B
`h3_提示词/07B_续.md`
- 生成模式：Ref2VA
- 入向尾帧开关：双帧并存｜A链=0→1
- `../参考帧/v2/07A_剧情尾帧.png`
- `../参考帧/v2/07A_全景尾帧.png`
- 出向不挂尾镜
#### 本组完整上传素材表

|上传编号|素材编号|文件（相对场稿）|用途|来源|
|---|---|---|---|---|
|Picture 1|动态帧A|`../参考帧/v2/07A_剧情尾帧.png`|首帧|07A v2 已核|
|Picture 2|动态帧B|`../参考帧/v2/07A_全景尾帧.png`|站位|07A v2 已核|
### 生成组 07C
`h3_提示词/07C_反打.md`
- 入向尾帧开关：仅用全景尾帧
- `../参考帧/v2/07A_全景尾帧.png`
- 出向不挂尾镜
### 生成组 07D
`h3_提示词/07D_独立.md`
- 入向尾帧开关：不用尾帧
- 出向挂 3 秒站位尾镜
""")
        def ready():
            return [item[0] for item in select(groups(self.plan), ready=True)]
        (self.prompts / "07A_前.md").write_text("已写")
        self.assertEqual(ready(), ["07D"])
        self.assertEqual(select(groups(self.plan), "07A")[0][0], "07B")
        self.wide.write_bytes(b"wide")
        self.story.touch()
        self.assertEqual(ready(), ["07C", "07D"])
        self.story.write_bytes(b"story")
        self.assertEqual(ready(), ["07B", "07C", "07D"])
        source = self.plan.read_text()
        for before, after in [("原图 v2 已核","原图 v2 待核"), ("原图 v2 已核","原图 v3 已核"), ("07A v2 已核","07A v2 待截"),
                              ("动态帧A|`../参考帧/v2", "动态帧A|`../参考帧/v1")]:
            self.plan.write_text(source.replace(before, after))
            self.assertEqual(ready(), ["07C", "07D"])
        self.assertEqual([p.name for p in self.prompts.iterdir()], ["07A_前.md"])

    def test_frame_versions(self):
        scope = "- `../参考帧/v2/07A_全景尾帧.png`"
        for version in ("v1", "v2"):
            rows = [("Picture 1", f"../参考帧/{version}/07A_全景尾帧.png", "站位")]
            errors = check_handoff(scope, "Ref2VA", rows, 10, "[Shot 1] A", "07B")
            self.assertEqual(bool(errors), version == "v1")
