"""项目口述转写的无网络回归测试。"""
import unittest
from render_narration import expand

STORY = "{{story|<Picture 2>|50 mm|close-up|door|A in profile|Warm lamp|window}}"
PANO = "{{pano|<Picture 3>|A beside B|door|nothing}}"
FIRST = "{{first|<Picture 2>|50 mm|door|a slow push}}"


def sample(uses_story=False, uses_pano=False, sound=False, tail=False):
    tags = [STORY] if uses_story else []
    if uses_pano:
        tags.append(PANO)
    if sound:
        tags.append("<Audio 1> is the voice-timbre reference for <Subject 1> (S1).")
    return "\n".join([
        "总时长：15 秒", "```text", "subject_definitions:", *tags,
        "summary:", "Action.", "retention_analysis:", "Keep.",
        "<Audio 1>: reference - voice." if sound else "",
        "detailed_description:", FIRST if uses_story else "[Shot 1] Action.",
        "{{tail|2|12|<Subject 4>|table|door|3}}" if tail else "",
        "overall_soundscape:", "Quiet.", "non_diegetic_music:", "N/A", "```"])


class Narration(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(expand(sample()), sample())

    def test_story(self):
        out = expand(sample(True))
        self.assertIn("[keyframe completion + reference generation] 15 seconds, 1 shot.", out)
        self.assertNotIn("weak_reference", out)

    def test_pano_only(self):
        out = expand(sample(False, True))
        self.assertNotIn("keyframe completion", out)
        self.assertEqual(out.count("weak_reference"), 1)
        self.assertNotIn("<Picture 3>", out.split("detailed_description:")[1])

    def test_combined(self):
        out = expand(sample(True, True, True, True))
        self.assertIn("+ audio reference] 15 seconds, 2 shots.", out)
        self.assertIn("[Shot 2] At 00:12.000", out)
        self.assertLess(out.index("weak_reference"), out.index("<Audio 1>:"))
        self.assertNotIn("{{", out)

    def test_explicit(self):
        draft = sample(True, True).replace("Action.", "{{goal|15|1 shot|<Picture 2>}} Action.")
        draft = draft.replace("Keep.", "{{pano_keep|<Picture 3>}}").replace(FIRST, "{{contrast}}\n"+FIRST)
        out = expand(draft)
        for key in ("keyframe completion", "weak_reference", "medium contrast"):
            self.assertEqual(out.count(key), 1)

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            expand(sample(True, True).replace("Picture 3", "Picture 2"))


if __name__ == "__main__":
    unittest.main()
