"""多人换话、音色绑定和拆句合并的离线回归测试。"""

import tempfile
import unittest
from pathlib import Path

import check_h3_prompt as checker


class DialogueTests(unittest.TestCase):
    # 三种编号故意不同，校验器必须从声明取映射。
    definitions = {
        "subject_definitions": (
            "<Audio 2> 是林青 <Subject 3> (S1) 的音色参考。\n"
            "<Audio 1> 是沈舟 <Subject 5> (S2) 的音色参考。"
        )
    }
    ask = "林青 <Subject 3> (S1) 用 <Audio 2> 的音色问：<d>[Chinese] 走吗？</d>"
    reply = "沈舟 <Subject 5> (S2) 用 <Audio 1> 的音色说：<d>[Chinese] 行。</d>"
    rethink = "沈舟 <Subject 5> (S2) 用 <Audio 1> 的音色说：<d>[Chinese] 等等。</d>"
    scene = "[Shot 1] " + ask + "她闭唇等着。" + reply + "他看钟。" + rethink
    row = "- 对白核对 [Shot 1]：(S1)「走吗？」(S2)「行。等等。」"

    def inspect(self, text):
        return checker.check_speakers_and_dialogue(text, self.definitions, "Ref2VA")

    def test_split_turns(self):
        self.assertEqual(self.inspect(self.scene), ([], []))
        self.assertEqual(checker.check_card_dialogue(self.row, {1: self.scene}), [])

    def test_wrong_voice_subject_and_name(self):
        for bad in [self.reply.replace("Audio 1", "Audio 2"),
                    self.reply.replace("Subject 5", "Subject 3"),
                    self.reply.replace("沈舟", "林青")]:
            with self.subTest(bad=bad):
                self.assertTrue(self.inspect(self.scene.replace(self.reply, bad))[0])

    def test_turn_boundary(self):
        errors, warnings = self.inspect(self.scene.replace("她闭唇等着。", ""))
        self.assertFalse(errors)
        self.assertTrue(any("换到" in w for w in warnings))

    def test_changed_words_order_and_speaker(self):
        for bad in [self.scene.replace("走吗？", "走吗！"),
                    self.scene.replace(self.reply, ""),
                    self.scene.replace("等等。", "等等。等等。"),
                    self.scene.replace("(S2)", "(S1)"),
                    self.scene.replace(self.rethink, "<d>[Chinese] 等等。</d>"),
                    self.reply + self.rethink + self.ask]:
            with self.subTest(bad=bad):
                self.assertTrue(checker.check_card_dialogue(self.row, {1: bad}))

    def test_unmarked_continuation(self):
        old = self.scene.replace(self.rethink, "他接着说：<d>[Chinese] 等等。</d>")
        errors, warnings = self.inspect(old)
        self.assertFalse(errors)
        self.assertTrue(any("未单独标" in w for w in warnings))
        self.assertTrue(self.inspect("[Shot 1] <d>[Chinese] 等等。</d>")[0])

    def test_card_scope_and_verbatim(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "接戏卡.md"
            path.write_text(
                "### 生成组 `01A`\n" + self.row + "\n"
                "**成稿固定台词块（指定镜号：[Shot 1]）**\n```text\n" + self.reply +
                "\n```\n### 生成组 `01B`\n" + self.row.replace("走吗？", "回家？"),
                encoding="utf-8",
            )
            verify = checker.check_fixed_dialogue_blocks
            self.assertFalse(verify(self.scene, path, "01A"))
            self.assertTrue(verify(self.scene, path, "01B"))
            self.assertTrue(verify(self.scene.replace("等等。", "等等！"), path, "01A"))
            self.assertTrue(verify(self.scene.replace("音色说", "音色低语"), path, "01A"))

    def test_audio_reuse_and_chorus(self):
        self.assertEqual(checker.check_turn_bindings(
            "[Shot 1] <Audio 1> <d>[Chinese] 出发。</d>",
            {"retention_analysis": "<Audio 1>: fully_copy"},
        ), ([], []))
        self.assertEqual(checker.check_turn_bindings(
            "[Shot 1] (S1, S2) <d>[Chinese] 出发。</d>", self.definitions,
        ), ([], []))

    def test_personal_voice_files(self):
        rows = [
            ("Picture 1", "../资产/人物/林青/服装1/角色.png", ""),
            ("Picture 2", "../资产/人物/沈舟/服装1/角色.png", ""),
            ("Audio 1", "../资产/人物/沈舟/音色/声.mp3", "沈舟音色"),
            ("Audio 2", "../资产/人物/林青/音色/声.mp3", "林青音色"),
        ]
        defs = ("<Subject 3> 是 <Picture 1> 中的人。\n<Subject 5> 是 <Picture 2> 中的人。\n"
                + self.definitions["subject_definitions"])
        def verify(files, declarations):
            return checker.check_voice_files(files, {
                "subject_definitions": declarations,
                "retention_analysis": "<Audio 1>: reference\n<Audio 2>: reference",
            })[0]
        self.assertFalse(verify(rows, defs))  # 首位说话人使用 Audio 2
        swapped = rows[:2] + [(rows[2][0], rows[3][1], ""), (rows[3][0], rows[2][1], "")]
        self.assertTrue(verify(swapped, defs))
        self.assertTrue(verify(rows, defs.replace("Audio 2", "Audio 1")))
        self.assertTrue(verify(swapped, defs.replace("林青 ", "").replace("沈舟 ", "")))
        self.assertFalse(verify(rows, "<Audio 2> 是林青 (S1) 的音色参考。"))
        self.assertTrue(verify(swapped, "<Audio 2> 是林青 (S1) 的音色参考。"))
        self.assertEqual(checker.check_voice_files(swapped, {
            "subject_definitions": defs, "retention_analysis": "<Audio 1>: fully_copy"
        }), ([], []))

    def test_offscreen_voice(self):
        cue = ("[Shot 1] An off-screen woman (S1), using the voice timbre referenced "
               "from <Audio 2>, says in an off-screen voiceover: <d>[Chinese] 走吗？</d> "
               "while <Subject 5>'s lips remain completely closed.")
        self.assertEqual(checker.check_turn_bindings(cue, self.definitions), ([], []))
        self.assertTrue(checker.check_turn_bindings(cue.replace("Audio 2", "Audio 1"), self.definitions)[0])


if __name__ == "__main__":
    unittest.main()
