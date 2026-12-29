"""隔离测试。仅抽取交接事实，左右手为试排设定。不是正式场稿。"""
import contextlib
import io
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from check_director_plan import ASSET, check_scene, compare
from continuity import audit

LOCKS = """### 接戏硬约束
|镜段|核对处|必须满足|来源与解除条件|
|---|---|---|---|
|01|切出|夏宁手机.位置=温禾手袋|看见危险后收起，到后段没有再取出|
|02-04|两端|池屿手机.通话=报警中|报警尚未结束|
|05|起幅|池屿手机.通话=报警中|纪寒接手机后才挂断|
|05|切出|池屿手机.通话=已挂断|沿过道跑向电梯前挂断|
|03-04|两端|温禾.左手=扶夏宁肩|试排左手扶肩，右手交机|
|03|切出|温禾手机.持有=双方共持|纪寒托到时切|
|04|起幅|温禾手机.持有=双方共持|握稳前不松手|
|04|切出|温禾手机.持有=纪寒右手|纪寒接稳本人转述|
|03-04|须见|R01、R02、D02|清楚交接的是温禾本人的手机|
|02-05|禁见|D01|夏宁手机已收起|
|02|发声|A01画内|池屿本人对着电话喊|
"""
TABLE = """### 连续性设计
|镜号|时空|可见主体|起幅核对|变化依据|切出保留|发声顺序|
|---|---|---|---|---|---|---|
|01|前厅/起场|R01、D01|夏宁手机.位置=温禾右手|温禾把夏宁手机塞回手袋|夏宁手机.位置=温禾手袋|无|
|02|前厅/省略|R03、D03|池屿手机.通话=报警中|略去中间段，池屿向仍接通的电话喊|池屿手机.通话=报警中|A01画内|
|03|前厅/省略|R01、R02、R04、D02|温禾.左手=扶夏宁肩、温禾手机.持有=温禾右手、池屿手机.通话=报警中|略去抵达过程，温禾交出自己的免提手机，纪寒托底|温禾.左手=扶夏宁肩、温禾手机.持有=双方共持、池屿手机.通话=报警中|无|
|04|前厅/连续|R01、R02、R04、D02|温禾.左手=扶夏宁肩、温禾手机.持有=双方共持、池屿手机.通话=报警中、夏宁手机.位置=温禾手袋|纪寒握稳后温禾撤右手。纪寒听经理，向急救接线员转述|温禾.左手=扶夏宁肩、温禾手机.持有=纪寒右手、池屿手机.通话=报警中、夏宁手机.位置=温禾手袋|无|
|05|前厅/连续|R03、D03|池屿手机.通话=报警中|池屿挂断，沿过道跑向电梯|池屿手机.通话=已挂断|无|
"""
LIST = """### 本场已看图锁定资产白名单
|编号|对象|相对路径或无图描述|用途与适用范围|
|---|---|---|---|
|R01|温禾|无图，文字排练|扶肩者|
|R02|纪寒|无图，文字排练|接手机者|
|R03|池屿|无图，文字排练|报警者|
|R04|夏宁|无图，文字排练|被扶肩|
|D01|夏宁手机|无图，文字排练|收起|
|D02|温禾手机|无图，文字排练|呼叫急救|
|D03|池屿手机|无图，文字排练|报警|
|A01|池屿|无图，无声音样本|本人喊话|
"""


def shots():
    result = []
    for i, codes in enumerate(("R01、D01", "R03、D03、A01", "R01、R02、R04、D02",
                               "R01、R02、R04、D02", "R03、D03"), 1):
        result.append({"编号": f"{i:02d}", "使用素材": codes,
                       "画面演变": "> 池屿：有人受伤了！" if i == 2 else "无引文"})
    return result


class Continuity(unittest.TestCase):
    def verify(self, data=TABLE, rows=None, locks=LOCKS):
        with contextlib.redirect_stdout(io.StringIO()):
            audit(locks + data + LIST, shots() if rows is None else rows, ASSET)

    def invalid(self, old, new, error, locks=LOCKS, replace_all=False):
        self.assertIn(old, TABLE)
        with self.assertRaisesRegex(ValueError, error):
            self.verify(TABLE.replace(old, new, -1 if replace_all else 1), locks=locks)

    def test_three_phones(self):
        self.verify()

    def test_unmarked_jump_over_insert(self):
        self.invalid("夏宁手机.位置=温禾手袋|纪寒", "夏宁手机.位置=温禾右手|纪寒", "从镜01", locks="")

    def test_early_disconnect_consistently_wrong(self):
        self.invalid("报警中", "已挂断", "镜头 02 违反两端约束", replace_all=True)

    def test_joint_handoff_skipped_on_both_sides(self):
        self.invalid("双方共持", "纪寒右手", "违反切出约束", replace_all=True)

    def test_support_hand_swapped_throughout(self):
        self.invalid("温禾.左手", "温禾.右手", "违反两端约束", replace_all=True)

    def test_unmotivated_change(self):
        self.invalid("温禾把夏宁手机塞回手袋", "保持", "变化依据")

    def test_wrong_phone_even_if_bound(self):
        r = shots()
        r[2]["使用素材"] = "R01、R02、R04、D01"
        with self.assertRaisesRegex(ValueError, "违反须见约束"):
            self.verify(TABLE.replace("R04、D02", "R04、D01", 1), r)

    def test_premature_reappearance(self):
        r = shots()
        r[3]["使用素材"] += "、D01"
        with self.assertRaisesRegex(ValueError, "违反禁见约束"):
            self.verify(TABLE.replace("D02|温禾.左手=扶夏宁肩、温禾手机.持有=双方共持",
                                      "D02、D01|温禾.左手=扶夏宁肩、温禾手机.持有=双方共持"), r)

    def test_voice_mode_changed_in_both(self):
        r = shots()
        r[1]["画面演变"] = "> 池屿（画外）：有人受伤了！"
        with self.assertRaisesRegex(ValueError, "违反发声约束"):
            self.verify(TABLE.replace("A01画内", "A01画外"), r)

    def test_omitted_binding(self):
        for index, code in [(1, "A01"), (2, "D02"), (2, "R04")]:
            r = shots()
            r[index]["使用素材"] = r[index]["使用素材"].replace(code, "")
            with self.assertRaisesRegex(ValueError, "可见主体|音色"):
                self.verify(rows=r)

    def test_parallel_return(self):
        rows = shots()[:3]
        data = """### 连续性设计
|镜号|时空|可见主体|起幅核对|变化依据|切出保留|发声顺序|
|---|---|---|---|---|---|---|
|01|现场/起场|R01、D01|门.状态=关|推至半开|门.状态=半开|无|
|02|大厅/平行|R03、D03|门.状态=关|另一扇门仍关着，听到同一声响|门.状态=关|A01画内|
|03|现场/接回|R01、R02、R04、D02|门.状态=半开|接着推开|门.状态=全开|无|
"""
        self.verify(data, rows, "")
        for bad in (data.replace("半开|接着", "关|接着"), data.replace("现场/接回", "新线/接回"),
                    data.replace("现场/接回", "现场/连续")):
            with self.assertRaises(ValueError):
                self.verify(bad, rows, "")

    def test_malformed_state_or_lock(self):
        for old, new in (("夏宁手机.位置", "夏宁手机"), ("前厅/连续", "前厅/起场"),
                         ("温禾右手", "同上"), ("|03|", "|04|")):
            with self.assertRaises(ValueError):
                self.verify(TABLE.replace(old, new, 1))
        for lock in (LOCKS.replace("02-05", "02-06"), LOCKS.replace("禁见", "消失")):
            with self.assertRaises(ValueError):
                self.verify(locks=lock)

    def test_strict_template_mutations(self):
        raw = (ROOT / "references/导演思考正式稿模板.md").read_text()
        body = raw.split("```markdown\n")[1].split("```")[0].replace(
            "`../资产/场景/修表铺.png`", "无图，木柜台灯")
        with contextlib.redirect_stdout(io.StringIO()):
            check_scene(body, ROOT, True)
            for old, new in [("**节拍与镜头**", ""), ("林秋（画外）", "林秋"),
                             ("C01、R02、D01、A01", "C01、R02、A01"),
                             ("### 连续性设计", ""), ("无图，黑色外套", "无图，待核")]:
                self.assertIn(old, body)
                with self.assertRaises(ValueError):
                    check_scene(body.replace(old, new, 1), ROOT, True)

    def test_full_example(self):
        from tempfile import TemporaryDirectory
        from check_director_plan import run
        raw = (ROOT / "references/多人接戏实写.md").read_text(encoding="utf-8")
        def block(language):
            return raw.split("```" + language + "\n", 1)[1].split("```", 1)[0]
        with TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            original = Path(folder) / "原文.md"
            plan = Path(folder) / "导演稿.md"
            original.write_text(block("text"), encoding="utf-8")
            plan.write_text(block("markdown"), encoding="utf-8")
            run(plan, 1, True, original)
            for old, new in (("A01画外", "A01电话"), ("D02、A02", "D02"),
                             ("门.开度=关闭|门外", "门.开度=半开|门外"),
                             ("别挂。", "别挂！")):
                self.assertIn(old, block("markdown"))
                plan.write_text(block("markdown").replace(old, new, 1), encoding="utf-8")
                with self.assertRaises(ValueError):
                    run(plan, 1, True, original)

    def test_verbatim(self):
        for name, word in [("池屿", "有人受伤！"), ("温禾", "有人受伤了！")]:
            with self.assertRaises(ValueError):
                compare([(name, word)], "池屿：有人受伤了！")


if __name__ == "__main__":
    unittest.main()
