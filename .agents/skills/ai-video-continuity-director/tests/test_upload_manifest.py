from pathlib import Path
import unittest
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import upload_manifest as m


class UploadManifest(unittest.TestCase):
    plan=Path("集/docs/场06_H3最终导演思考.md")
    prompt=Path("集/h3_提示词/测试/06U.md")
    scope=f"""- Ref2VA
- 入向尾帧开关：剧情尾帧 + 全景尾帧并存｜A链=0→1
- `参考帧/06T_剧情尾帧.png`
- `参考帧/06R_全景尾帧.png`
{m.TITLE}

{m.HEADER}
|---|---|---|---|---|
|Picture 1|C01|`../场景.png`|天台|导演指定|
|Picture 2|动态帧A|`../参考帧/06T_剧情尾帧.png`|第一镜首帧|06T|
|Picture 3|动态帧B|`../参考帧/06R_全景尾帧.png`|站位弱参考|06R|
|Audio 1|A01|`../夏宁.mp3`|音色|导演指定|
"""

    def test_transfer(self):
        rows=m.project(m.read(self.scope),self.plan,self.prompt)
        self.assertEqual(rows[1][1],"../../参考帧/06T_剧情尾帧.png")
        def check(actual):
            return m.check(self.scope,self.plan,self.prompt,actual)
        self.assertFalse(check(rows))
        for i in range(4):
            self.assertTrue(check(rows[:i]+rows[i+1:]))
        self.assertTrue(check(rows[::-1]))
        self.assertTrue(check(rows[:2]+[("Picture 3","../../参考帧/06T_全景尾帧.png","站位弱参考")]+rows[3:]))
        self.assertTrue(check([("Picture 1",rows[0][1],"首帧")]+rows[1:]))
        self.assertTrue(m.check(self.scope.replace("|06R|","|06R 待截|"),self.plan,self.prompt,rows))

    def test_limits(self):
        for count in (9,10):
            data="- Ref2VA\n"+m.TITLE+"\n"+m.HEADER+"\n|---|---|---|---|---|\n"
            data+="".join(f"|Picture {i}|C{i}|`../{i}.png`|图|导演指定|\n" for i in range(1,count+1))
            self.assertEqual(bool(m.check(data,self.plan)),count>9)
        self.assertTrue(m.check(self.scope.replace("06R_全景尾帧.png`|","06T_全景尾帧.png`|"),self.plan))
        self.assertFalse(m.check("- 旧稿",self.plan))
