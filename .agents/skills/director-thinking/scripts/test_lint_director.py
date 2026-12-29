"""用虚构场景做正例、破坏性反例及命令行退出码测试。"""
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from lint_director import VERSION, lint, require_ready

sample = (HERE.parent / "references/多人接戏实写.md").read_text(encoding="utf-8")
plan = sample.split("```markdown\n")[1].split("```")[0]
script = sample.split("```text\n")[1].split("```")[0]


class DirectorLint(unittest.TestCase):
    def codes(self, text=plan, reference=script):
        issues, _ = lint(text, HERE, 1, reference, release=True)
        return {i["rule"] for i in issues if i["severity"] == "error"}

    def test_valid(self):
        self.assertFalse(self.codes())
        self.assertEqual(require_ready(plan, HERE, 1, script)[0]["shots"], 3)

    def test_missing(self):
        for item in (None, "", "   "):
            self.assertIn("DT002", self.codes(reference=item))
        self.assertIn("DT003", self.codes(plan.replace(VERSION, "")))
        self.assertIn("DT301", self.codes(re.sub(r"(?m)^\|02\|门外.*\n", "", plan)))
        self.assertIn("DT302", self.codes(plan.replace("→递给陈岳", "→。")))

    def test_first_frame(self):
        for phrase, rule in [("交接", "DT201"), ("斜俯特写，随后", "DT202"), ("TODO", "DT204")]:
            self.assertIn(rule,self.codes(plan.replace("斜俯的交接特写", phrase)))

    def test_view(self):
        self.assertIn("DT205", self.codes(plan.replace("齐把手高平拍近景", "齐把手高向西平拍近景")))

    def test_order_and_unchanged_dialogue(self):
        # 保持原话、人物、动作原字不变，只把对白挪到托稳前。
        q = "> 陈岳：听着呢。"
        bad = plan.replace(q, "").replace("陈岳左手四指", q+"\n\n陈岳左手四指")
        result = self.codes(bad)
        self.assertIn("DT303", result)
        self.assertNotIn("DT306", result)
        self.assertIn("DT307", self.codes(plan.replace("→听着呢。→嘴唇","→嘴唇")))
        self.assertIn("DT306", self.codes(reference=script.replace("别挂。","别挂！")))
        self.assertIn("DT302", self.codes(reference=script.replace("握稳才松右手","松右手才握稳")))

    def test_witnesses(self):
        self.assertIn("DT304", self.codes(plan.replace("首=半掌空当","首=已经接住")))
        self.assertIn("DT101", self.codes(plan.replace("右手=握西端","右手=空手收至身前",2)))
        self.assertIn("DT101", self.codes(plan.replace("无图，白纸文件一份","`不存在的文件.png`")))
        self.assertIn("DT305", self.codes(plan.replace("尾字收住，","说完后开始下摇，尾字收住，")
                                             .replace("门外人声隔着木板","说话时下摇，门外人声隔着木板")))

    def test_capacity(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for prefix, limit in [("D",9),("A",3)]:
                codes = [prefix+str(20+i) for i in range(limit+1)]
                for code in codes:
                    (root/code).write_bytes(b"test")
                entries = "".join(f"|{c}|参考{c}|`{c}`|实物|\n" for c in codes)
                text = plan.replace("|C01|窗口内景",entries+"|C01|窗口内景").replace(
                    "**使用素材**　C01","**使用素材**　"+"、".join(codes)+"、C01",1)
                issues, _ = lint(text, root, 1, script)
                self.assertIn("DT401", {i["rule"] for i in issues})

    def test_exit_status(self):
        with TemporaryDirectory() as temp:
            p = Path(temp)/"场.md"
            cmd = [sys.executable, "-B", str(HERE/"lint_director.py"),str(p),
                   "--json","--release","--script","-"]
            for body, options, n in [(plan, [],0), (plan, ["--warnings-as-errors"],1),
                                     (plan.replace("首=半掌空当","首=缺"), [],1)]:
                p.write_text(body,encoding="utf-8")
                done = subprocess.run(cmd+options,input=script,capture_output=True,text=True)
                self.assertEqual(done.returncode,n,done.stderr)
                self.assertEqual(json.loads(done.stdout)["ok"],n==0)
            self.assertEqual(subprocess.run(cmd+["--reserve-images","10"],capture_output=True).returncode,2)
