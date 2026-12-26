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
        self.assertEqual((errors, warnings), ([], []))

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
        self.assertEqual((errors, warnings), ([], []))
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

    def test_inner_voice(self):
        defs = "\n".join(f"<Subject {n}> is in <Picture {n}>." for n in range(1, 10))
        defs += "\n<Subject 10> is the voice-only inner monologue of <Subject 1>."
        defs += "\n<Audio 1> is the voice-timbre reference for <Subject 1> (S1)."
        thought = ("[Shot 1] <Subject 10> (S1), using the voice timbre referenced from "
                   "<Audio 1>, says in an off-screen voiceover, <d>[Chinese] 真的吗？</d> "
                   "while <Subject 1>'s lips remain naturally closed.")
        speech = " <Subject 1> (S1) says, <d>[Chinese] 好。</d>"
        sections = {"subject_definitions": defs, "detailed_description": thought}
        self.assertFalse(checker.check_ref2va_labels(sections)[0])
        self.assertFalse(checker.check_voiceover_closed_lips(thought, sections)[0])
        for line, bad in [(speech, False), (speech.replace("Subject 1", "Subject 2"), True),
                          (speech.replace("Subject 1", "Subject 10"), True),
                          (speech.replace("S1", "S2"), True)]:
            errors, _ = checker.check_speakers_and_dialogue(thought + line, sections, "Ref2VA")
            self.assertEqual(bool(errors), bad, errors)
        sections["subject_definitions"] = defs.replace("monologue of <Subject 1>", "monologue of <Subject 10>")
        self.assertTrue(checker.check_ref2va_labels(sections)[0])

    def test_offscreen_voice(self):
        cue = ("[Shot 1] An off-screen woman (S1), using the voice timbre referenced "
               "from <Audio 2>, says in an off-screen voiceover: <d>[Chinese] 走吗？</d> "
               "while <Subject 5>'s lips remain completely closed.")
        self.assertEqual(checker.check_turn_bindings(cue, self.definitions), ([], []))
        self.assertTrue(checker.check_turn_bindings(cue.replace("Audio 2", "Audio 1"), self.definitions)[0])

    def test_english_empty_scene_voiceover(self):
        defs = "<Subject 1> is the coffee-shop environment in <Picture 1>, featuring a wooden table."
        shot = "[Shot 1] Wide shot of <Subject 1>. An off-screen narrator (S1) says in an off-screen voiceover: <d>[Chinese] 那天很安静。</d>"
        self.assertEqual(checker.check_voiceover_closed_lips(shot, {"subject_definitions": defs}), ([], []))


class VoiceFileTests(unittest.TestCase):
    def test_voice_only_sources(self):
        source = '<Subject 10> is a voice-only source named "林青". No visible body.'
        line = "[Shot 1] <Subject 10> (S1) says in an off-screen voiceover, <d>[Chinese] 到了。</d>"
        defs = "\n".join(f"<Subject {n}> is in <Picture {n}>." for n in range(1, 10))
        sec = {"subject_definitions": defs + "\n" + source, "detailed_description": line}
        self.assertFalse(checker.check_ref2va_labels(sec)[0])
        self.assertEqual(checker.check_voiceover_closed_lips(line, sec), ([], []))
        for cue in ("in an off-screen voiceover", "off-screen through the phone",
                    "off-screen on TV", "off-screen over the radio", "off-screen behind the door"):
            self.assertFalse(checker.check_speakers_and_dialogue(
                line.replace("in an off-screen voiceover", cue), sec, "Ref2VA")[0])
        self.assertTrue(checker.check_speakers_and_dialogue(
            line.replace(" in an off-screen voiceover", ""), sec, "Ref2VA")[0])
        self.assertTrue(checker.voice_only_sources(source + "\n" + source)[1])
        self.assertTrue(checker.check_ref2va_labels(dict(sec, subject_definitions=defs +
            "\n<Subject 10> is a visible woman."))[0])

    def test_phone_voice_asset(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            plan = folder / "场01_H3最终导演思考.md"
            plan.write_text("### 生成组 01A｜电话\n- 音色核对｜林青｜S1｜A01｜`甲.mp3`\n", encoding="utf8")
            defs = ('<Subject 2> is a voice-only source named "林青". No visible body.\n'
                    '<Audio 1> is the voice-timbre reference for <Subject 2> (S1).')
            line = ("[Shot 1] <Subject 2> (S1), using the voice timbre referenced from "
                    "<Audio 1>, says off-screen through the phone, <d>[Chinese] 好。</d>")
            for name, bad in [("林青", False), ("沈舟", True)]:
                sec = {"subject_definitions": defs.replace("林青", name), "detailed_description": line}
                errors, _ = checker.check_voice_files(folder/"01A.md", "| Audio 1 | `甲.mp3` |", sec, plan, "01A")
                self.assertEqual(bool(errors), bad, errors)

    def test_voice_swap(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            plan = folder / "场01_H3最终导演思考.md"
            plan.write_text("### 生成组 01A｜两人对白\n"
                            "- 音色核对｜林青｜S1｜A01｜`甲.mp3`\n"
                            "- 音色核对｜沈舟｜S2｜A02｜`乙.mp3`\n", encoding="utf8")
            header = "| Audio 1 | `乙.mp3` |\n| Audio 2 | `甲.mp3` |"
            def errors(head=header, scene=DialogueTests.scene, defs=DialogueTests.definitions):
                return checker.check_voice_files(folder/"01A.md", head,
                    dict(defs, detailed_description=scene), plan, "01A")[0]
            self.assertFalse(errors())
            self.assertTrue(errors(header.replace("乙", "丙").replace("甲", "乙").replace("丙", "甲")))
            self.assertTrue(errors(scene=DialogueTests.scene.replace("用 <Audio 2> 的音色", "")))
            self.assertTrue(errors(defs={"subject_definitions": DialogueTests.definitions["subject_definitions"].replace("林青", "沈舟")}))


if __name__ == "__main__":
    unittest.main()
