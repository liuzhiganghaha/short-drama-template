"""验证独立导演稿换目录及 Prep 写入前拦截，所有素材均为临时夹具。"""
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from copy_scene import prepare_source

example = (HERE.parents[1]/"director-thinking/references/导演思考正式稿模板.md").read_text()
original = example.split("```markdown\n")[1].split("```")[0]
add = """上传表版本：1

|组号|源镜及区间|正戏秒数|生成秒数|
|---|---|---|---|
|01A|01、02|8|8|

### 生成组 01A｜修表｜生成总秒数 8秒
- 生成模式：Ref2VA
- 入向尾帧开关：不用尾帧
- 出向不挂尾镜

#### 本组完整上传素材表

|上传编号|素材编号|文件（相对场稿）|用途|来源|
|---|---|---|---|---|
|Picture 1|C01|`../../资产/场景/修表铺.png`|木柜|导演指定|

|执行镜号|组内正戏时间|执行说明|
|---|---|---|
|01|0–5秒|悬住|
|02|5–8秒|余响|
"""


class ImportTest(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root=Path(folder.name)
        self.source=root/"独立/导演.md"
        self.source.parent.mkdir()
        self.source.write_text(original)
        self.picture=root/"资产/场景/修表铺.png"
        self.picture.parent.mkdir(parents=True)
        self.picture.write_bytes(b"fixture")
        self.plan=root/"项目/docs/场01_H3最终导演思考.md"
        self.plan.parent.mkdir(parents=True)
        self.add=root/"分组.md"
        self.add.write_text(add)

    def copy(self):
        return subprocess.run([sys.executable,"-B",str(HERE/"copy_scene.py"),str(self.source),
                               "01",str(self.add),str(self.plan)],capture_output=True,text=True)

    def test_copy_and_audit(self):
        new=prepare_source(self.source,1,self.plan)
        self.assertEqual(new,original.replace("`../资产","`../../资产"))
        done=self.copy()
        self.assertEqual(done.returncode,0,done.stderr)
        check=subprocess.run([sys.executable,"-B",str(HERE/"check_handoff.py"),str(self.plan),
                              "--source",str(self.source)],capture_output=True,text=True)
        self.assertEqual(check.returncode,0,check.stderr)
        self.assertEqual(self.source.read_text(),original)

    def test_blocked_before_write(self):
        self.source.write_text(original.replace("首=隔一条亮缝","首=已经拿走"))
        done=self.copy()
        self.assertNotEqual(done.returncode,0)
        self.assertIn("DT304",done.stderr)
        self.assertFalse(self.plan.exists())

    def test_missing_binding(self):
        self.add.write_text(add.replace("Picture 1|C01","Picture 1|C02"))
        done=self.copy()
        self.assertNotEqual(done.returncode,0)
        self.assertIn("漏挂素材 C01",done.stderr)
        self.assertFalse(self.plan.exists())
