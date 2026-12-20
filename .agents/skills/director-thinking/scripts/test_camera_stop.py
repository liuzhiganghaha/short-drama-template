import unittest
from check_director_plan import shot_size_only_stop


class CameraStopTest(unittest.TestCase):
    def test_missing_stop(self):
        self.assertTrue(shot_size_only_stop("随夏宁前行，停在三人中景。", "厅内胸高全景，门框避开脸"))

    def test_exceptions(self):
        for move, comp in [
            ("跟拍到她右侧齐肩线，停在三人中景", ""),
            ("随她前行，停在中景", "终点在桌边朝门"),
            ("固定，焦点从手移到脸", ""),
            ("原地变焦，收至中景", ""),
            ("横移经过门框时带着向左的动势切出", ""),
        ]:
            with self.subTest(move=move):
                self.assertFalse(shot_size_only_stop(move, comp))
