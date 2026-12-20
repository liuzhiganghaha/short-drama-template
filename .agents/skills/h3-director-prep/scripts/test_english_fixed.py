import unittest
from render_fixed import render
from test_fixed_templates import verify, pic


class English(unittest.TestCase):
    def setUp(self):
        self.d = dict(subject_definitions=render("<Subject 1> in <Picture 1>.\n{{story|<Picture 2>|35 mm|medium|door|A faces left|Table at left|right}}\n{{texture|<Picture 2>|<Subject 1>}}"),
                      summary=render("{{goal|12|1 shot|<Picture 2>}} A walks."),
                      retention_analysis=render("{{story_keep|<Picture 2>|bag|table}}"),
                      detailed_description=render("Realistic.\n{{first|<Picture 2>|35 mm|door|a Static Shot}} A walks."))

    def test_story(self):
        self.assertEqual(verify(self.d,story=pic),[])
        for k in self.d:
            self.assertTrue(verify(dict(self.d, **{k:self.d[k].replace("Picture 2","Picture 4")}),story=pic))
        self.d["subject_definitions"] = self.d["subject_definitions"].split(" supplies")[0]
        self.assertTrue(verify(self.d,story=pic))

    def test_both(self):
        d = self.d
        d["subject_definitions"] += render("\n{{pano|<Picture 3>|A at left|door|extras}}\n<Audio 1> is the voice-timbre reference for <Subject 1> (S1).")
        d["summary"] = render("{{goal_audio|12|1 shot|<Picture 2>}} A walks.")
        d["retention_analysis"] += render("\n{{pano_keep|<Picture 3>}}")
        d["detailed_description"] = render("{{contrast}}\n")+d["detailed_description"]
        current = "Follow each shot’s camera angle and shot size. Do not switch to a high angle or extreme wide shot because of the reference."
        self.assertIn(current, d["subject_definitions"])
        legacy = dict(d, subject_definitions=d["subject_definitions"].replace(current, "No high-angle or extreme wide shots in the dramatic footage."))
        self.assertEqual(verify(legacy,story=pic,pano=[("Picture 3","")]), [])
        for expected in [False,True]:
            self.assertEqual(bool(verify(d,story=pic,pano=[("Picture 3","")])),expected)
            d["detailed_description"] += " <Picture 3>"

    def test_sketch(self):
        d = dict(summary="A short film.", retention_analysis=render("{{sketch|<Picture 2>}}"))
        self.assertEqual(verify(d,sketches=pic),[])

    def test_tail(self):
        raw = "[Shot 1] A walks.\n{{tail|2|09|<Picture 1>|door|table|3}} {{full}}\n{{person|<Subject 1>|door|table|window|tree|standing|on hip|on door}}\n{{end|07|9|12}}"
        def check(s):
            return verify(dict(summary="A short film.",subject_definitions="<Picture 1>",detailed_description=render(s)),scope="出向挂 3 秒尾镜")
        self.assertEqual(check(raw),[])
        self.assertEqual(check(raw.replace("{{full}}","{{blocked|the desk}}")),[])
        for a,b in [("60 degrees","45 degrees"),("60 degrees","90 degrees"),("on hip","slowly moving"),("high-angle","wide"),("remain","stay"),("|09","|08")]:
            self.assertTrue(check(raw.replace(a,b) if "|" in a else render(raw).replace(a,b)))
