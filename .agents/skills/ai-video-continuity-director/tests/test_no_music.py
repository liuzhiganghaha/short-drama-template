import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_h3_prompt import check_no_music


class NoMusic(unittest.TestCase):
    def setUp(self):
        self.s = dict(overall_soundscape="全程禁止任何背景音乐。风声。",
                      non_diegetic_music="N/A")

    def test_allowed(self):
        self.s["detailed_description"] = "<d>我听见音乐了。</d>"
        self.assertFalse(check_no_music(self.s))
        self.s["overall_soundscape"] = "No background music throughout. Wind."
        self.assertFalse(check_no_music(self.s))

    def test_block(self):
        for section, text in [("overall_soundscape", "风声"),
                              ("non_diegetic_music", "N/A 钢琴"),
                              ("detailed_description", "远处响起婚礼进行曲"),
                              ("integrated_multimodal_description", "Soft background music"),
                              ("overall_soundscape", "全程禁止任何背景音乐。弦乐渐起")]:
            with self.subTest(text=text):
                self.assertTrue(check_no_music({**self.s, section: text}))
