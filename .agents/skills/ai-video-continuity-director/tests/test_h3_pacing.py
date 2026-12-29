"""逐句语速与镜头预算回归。"""
import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_h3_prompt import dialogue_pace, check_shot_pacing_and_action_budget


class PacingTests(unittest.TestCase):
    def warnings(self, text, seconds):
        return '\n'.join(check_shot_pacing_and_action_budget('[Shot 1] '+text, seconds))

    def test_rates(self):
        for cue, expected in [('慢说', 2.8), ('自然对话', 3.5), ('急促追问', 4.5),
                              ('角色旁白', 4.5), ('内心独白', 4.5), ('短促抢答', 5.0),
                              ('VO放慢', 2.8), ('OS平速', 3.5), ('narrator', 4.5),
                              ('镜头慢速横移', 3.5), ('off-screen voiceover', 3.5)]:
            with self.subTest(cue=cue):
                self.assertEqual(dialogue_pace(cue), expected)

    def test_switch(self):
        text = '(S1) 慢说：<d>一二三四五六七</d>(S2) 说：<d>一二三四五六七</d>'
        self.assertIn('综合约 3.1 字/秒估 5.9s', self.warnings(text, 4))

    def test_boundary(self):
        # 10 次换话共预留 7 秒，9 秒镜头剩 2 秒，13 字恰好达到 6.5 字/秒。
        text = ''.join(f'(S{1+i%2}) 说：<d>好</d>' for i in range(9))
        high = text + '(S2) 说：<d>一二三四</d>'
        self.assertIn('快读复核：扣除估算气口后约需 6.5 字/秒', self.warnings(high, 9))
        self.assertNotIn('快读复核', self.warnings(text + '(S2) 说：<d>一二三</d>', 9))
        self.assertIn('无可用发声时间', self.warnings(high, 7))

    def test_line_break(self):
        text = '(S1) 旁白：\n<d>一二三四五六七八九</d>(S1) 旁白：\n<d>一二三四五六七八九</d>'
        self.assertIn('综合约 4.5 字/秒估 5.0s', self.warnings(text, 4))

    def test_voiceover(self):
        self.assertNotIn('节奏偏紧', self.warnings('角色旁白：<d>一二三四五六七八九十</d>', 4))
        self.assertIn('节奏偏紧', self.warnings('说：<d>一二三四五六七八九十</d>', 4))
