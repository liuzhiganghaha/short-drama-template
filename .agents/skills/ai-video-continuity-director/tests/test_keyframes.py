import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_h3_prompt import generation_mode, check_keyframes


def sample(two):
    d = dict(summary="[keyframe completion] Start at <Picture 1>.",
             subject_definitions="<Picture 1> is the first frame of the target video, showing a hall.",
             retention_analysis="<Picture 1> ([Shot 1] first frame): fully_preserved - hall.",
             detailed_description="[Shot 1] The shot begins from <Picture 1>.")
    rows = [("Picture 1", "start.png", "首帧")]
    if two:
        d["subject_definitions"] += "\n<Picture 2> is the last frame of the target video, showing dusk."
        d["summary"] += " Reach <Picture 2>."
        d["retention_analysis"] += "\n<Picture 2> (final frame): fully_preserved - dusk."
        d["detailed_description"] += "\n[Shot 2] At 00:04.000, the shot ends on <Picture 2>."
        rows.append(("Picture 2","end.png","尾帧"))
    return {k:d[k] for k in ("subject_definitions","summary","retention_analysis","detailed_description")}, rows


class Keyframes(unittest.TestCase):
    def test_modes(self):
        for two, kind in enumerate(("I2VA","FL2VA")):
            d, rows = sample(two)
            self.assertEqual(generation_mode("", d),kind)
            self.assertEqual(check_keyframes(kind,d,rows),[])
            self.assertTrue(check_keyframes(kind,d,rows+[("Audio 1","x","")]))
            for key in d:
                self.assertTrue(check_keyframes(kind,dict(d,**{key:""}),rows))
            d["summary"]="[keyframe completion + reference generation] Continue."
            self.assertEqual(generation_mode("",d),"Ref2VA")

    def test_wrong_end(self):
        d, rows = sample(True)
        d["detailed_description"]+="\n[Shot 3] At 00:08.000, a still portrait."
        self.assertTrue(check_keyframes("FL2VA",d,rows))
        self.assertTrue(check_keyframes("I2VA",d,rows[:1]))
