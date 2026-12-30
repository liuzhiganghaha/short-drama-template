"""日常探索对照。保留生产 JSON，不需改变库文件。"""
import json
from pathlib import Path
import sys
import unittest

import 拍法
from 探索 import text_index
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'.agents/skills/ai-director/scripts'))
import 选法


def rows(result):
    for group in result['分层'].values():
        for state,items in group.items():
            if isinstance(items,list):
                yield from ((state,row) for row in items)


class TestSearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib=拍法.Library()

    def search(self,*args):
        return 拍法.run(list(args),lib=self.lib)

    def inspire(self,text):
        return self.search('--自由描述',text,'--联想',json.dumps(选法.opportunities(text)))

    def test_电影出处限定到分支(self):
        for title in ('十二怒汉','《十二怒汉》 压低天花板'):
            result=list(rows(self.search('--自由描述',title,'--数量','10')))
            self.assertEqual({r['编号'] for _,r in result},
                             {'CAM_ANG_005','LENS_003','LENS_001','MIX_062','SEQ_043'})
            self.assertTrue(all(s=='待核' and '《十二怒汉》' in r['片例'] for s,r in result))
            self.assertNotIn('单项',{r['用法'] for _,r in result})
        absent=self.search('--自由描述','《尚未登记的片例》 关门')
        self.assertFalse(absent['首读'])
        self.assertIn('尚未收录',str(absent['待导演核对']))
        self.assertFalse(self.search('--自由描述','《教父》','--仅已核实')['首读'])
        door=self.search('--自由描述','《教父》 书房关门')
        self.assertIn('MIX_065',{r['编号'] for _,r in rows(door)})
        self.assertTrue(all('F10 ' in r['片例'] for _,r in rows(door)))
        self.assertNotIn('未给可检索',str(door))
        limited=self.search('--自由描述','《教父》','--避开依赖','出口可闭合')
        self.assertTrue(all('出口可闭合' not in r['待核'] for _,r in rows(limited)))

    def test_same_word(self):
        r=self.search('--查','试探')
        self.assertEqual({v['维度'] for v in r['待辨'][0]['候选'] if v['标准词']=='试探'},
                         {'narrative','relationship','psychology'})
        self.assertFalse(any(state=='可用' for state,_ in rows(r)))
        with self.assertRaises(ValueError):
            self.search('--查','试探','--全匹配')

    def test_shortcut(self):
        query='目的="引导注意", 信息="观众领先", 情绪=~"紧张|心虚", !效果="预告", !条件="后退通道"'
        result=self.search('--查',query)
        self.assertEqual(result['避开依赖'],['后退通道'])
        self.assertTrue(any('当事人' in v for v in result['待导演核对']))
        self.assertTrue(all(st in ('待核','排除') for st,_ in rows(result)))
        self.assertLessEqual(len(result['首读']),3)
        with self.assertRaises(ValueError):
            self.search('--查','目的=引导注意 !条件=不存在')
        with self.assertRaises(ValueError):
            self.search('--查','情绪=~".*"')

    def test_known_problem(self):
        t='有人隔着玻璃门给自己人发信号，旁人没看见'
        self.assertIn('守住分界',[x['目的'] for x in self.inspire(t)['联想']])
        self.assertFalse(选法.opportunities('没有玻璃门，旁人没看见。'))
        self.assertFalse(选法.opportunities('他没回头，也没有脚步声。'))
        self.assertFalse(选法.opportunities('切到接收者，还没看见。'))
        self.assertEqual(len(选法.IDEAS),18)
        for features,goal,_ in 选法.IDEAS:
            self.assertIn(goal,self.lib.vocab['intention'])
            self.assertIn(goal,[v['目的'] for v in 选法.opportunities('',features.split())])

    def test_audio(self):
        r=self.inspire('顾渺没回头，只凭鞋跟声听出夏宁走了两步又折回来')
        self.assertIn('听辨来源',[v['目的'] for v in r['联想']])
        self.assertTrue(any(v['用法'].startswith('SOUND_') for v in r['首读']))
        self.assertFalse(any(v['编号']=='MIX_019' for _,v in rows(r)))
        self.assertTrue(all(st=='待核' for st,v in rows(r) if not v['得分']))
        self.assertEqual(len(text_index(self.lib).length),len(self.lib.effective))

    def test_protected(self):
        r=self.search('--查','目的=引导注意','--禁止效果','叙事目的=引导注意','--自由描述','玻璃门')
        self.assertTrue(r['冲突'])
        self.assertFalse(r['首读'])
        r=self.search('--查','目的=引导注意','--全匹配','--自由描述','听见鞋跟声')
        self.assertTrue(all(v['得分']>0 for _,v in rows(r)))
        r=self.search('--自由描述','鞋跟声','--仅已核实')
        self.assertFalse(r['首读'])

    def test_idf(self):
        for path in sorted((ROOT/'导演武器库建设/验证/检索单').glob('*.json')):
            plain=self.search('--查询',str(path),'--数量','0')
            new=self.search('--查询',str(path),'--数量','0','--稀缺度')
            def values(result):
                return {(v['编号'],v['用法']):(st,v['得分']) for st,v in rows(result)}
            self.assertEqual(values(plain),values(new),path.name)
            self.assertEqual(plain,self.search('--查询',str(path),'--数量','0'))


if __name__=='__main__':
    unittest.main()
