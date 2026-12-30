"""创意筛板与正式检索的边界及日常命令入口。"""
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
import unittest

import 拍法
from 筛板 import BUCKETS,LIMITS,similarity
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'.agents/skills/ai-director/scripts'))
import 武器库
import 选法


def site(source='现场实测',state='具备'):
    return {'依据':[{'编号':'实','来源':source,'内容':'指定机位可见玻璃反射面'}],
            '条件':[{'条件':'反射面','状态':state,'依据':['实']}]}


class TestSlate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib=拍法.Library()

    def search(self,*args,base=None,depth='核心'):
        cmd=['--深度',depth,*args]
        if base is not None:
            cmd+=['--查询','-']
        return 拍法.run(cmd,lib=self.lib,stdin=json.dumps(base))

    def board(self,*args,**kw):
        return self.search(*args,**kw)['创意筛板']

    def test_三档上限与去重(self):
        args=['--查','目的=引导注意|守住分界|改变听距|听辨来源']
        for depth,total in [('常规',3),('重点',8),('核心',16)]:
            rows=self.board(*args,depth=depth)
            self.assertEqual(rows,self.board(*args,depth=depth))
            self.assertLessEqual(len(rows),total)
            self.assertEqual(len({r['用法'].split('@')[0] for r in rows}),len(rows))
            counts=Counter(r['桶'] for r in rows)
            for bucket,limit in zip(BUCKETS,LIMITS[depth]):
                self.assertLessEqual(counts[bucket],limit)
            if depth=='常规':
                self.assertEqual(set(counts),{'稳妥贴合'})
            else:
                self.assertGreater(counts['跨维破局'],0)
                self.assertGreater(counts['潜力待核'],0)
            self.assertTrue(all(r['状态']!='排除' and bool(r['待核'])==(r['状态']=='待核') for r in rows))
        self.assertEqual(len(self.board('--查','目的=听辨来源')),1)
        self.assertEqual(len(self.board(*args,'--数量','2')),2)
        self.assertEqual(self.board(*args,'--数量','0'),self.board(*args))

    def test_实景单独召回与证据(self):
        args=['--查','目的=引导注意']
        def mirrors(**kw):
            return [r for r in self.board(*args,**kw) if r['用法']=='SPECIAL_007@单项']
        self.assertFalse(mirrors())
        hit,=mirrors(base=site())
        self.assertEqual((hit['桶'],hit['状态'],hit['现场命中']),('现场机会','待核',['反射面']))
        self.assertIn('反射通路',hit['待核'])
        self.assertIn('倒影',hit['制作提醒'])
        for src in ('导演推断','剧情事实','用户要求','排演'):
            self.assertFalse(mirrors(base=site(src)))
        for status in ('冲突','不具备','待核'):
            self.assertFalse(mirrors(base=site(state=status)))
        self.assertFalse(mirrors(base=site(),depth='常规'))
        common=site()
        common['条件'][0]['条件']='声音通路'
        common['依据'][0]['内容']='监听证实声音通路'
        self.assertFalse(any(r['桶']=='现场机会' for r in self.board(*args,base=common)))

    def test_硬约束(self):
        args=['--查','目的=引导注意']
        for extra in (['--仅已核实'],['--全匹配'],['--层','L2'],['--避开依赖','反射面'],
                      ['--禁止效果','叙事目的=窥看']):
            rows=self.board(*args,*extra,base=site())
            self.assertFalse(any(r['用法'].startswith('SPECIAL_007') for r in rows))
            if '--仅已核实' in extra:
                self.assertTrue(all(r['状态']!='待核' for r in rows))
        for field in ({'技巧':['COMP_002']},{'禁用':['SPECIAL_007']},{'取段':{'SEQ_003':[1]}}):
            self.assertNotIn('SPECIAL_007',str(self.board(*args,base={**site(),**field})))
        blocked=self.search(*args,'--禁止效果','叙事目的=引导注意',base=site())
        self.assertTrue(blocked['冲突'])
        self.assertFalse(blocked['创意筛板'])

    def test_信息权限和片例(self):
        rows=self.board('--查','目的=引导注意 信息=观众领先')
        self.assertTrue(rows)
        self.assertTrue(all(v['待核类型']=='信息权限' for v in rows))
        film=self.board('--自由描述','《教父》 书房关门',base=site())
        self.assertTrue(film)
        self.assertTrue(all('F10 ' in v['片例'] and v['状态']=='待核' for v in film))
        self.assertFalse(self.board('--自由描述','《未登记片名》',base=site()))

    def test_普通交接不引入脱手(self):
        text='温禾把灰蓝戒盒放到夏宁左手掌心，替她把蹭到唇角的一缕头发理好。'
        ideas=选法.opportunities(text,slate=True)
        self.assertEqual(ideas[0]['目的'],'交代交接')
        rows=self.board('--自由描述',text,'--联想',json.dumps(ideas))
        self.assertTrue(any(v['用法'].startswith(('BLOCK_013','MIX_015','COMP_009')) for v in rows))
        self.assertNotIn('稳住交接',str(ideas))
        self.assertNotIn('交代交接',str(选法.opportunities('她没有把戒盒放到对方掌心。',slate=True)))
        self.assertIn('稳住交接',str(选法.opportunities('手中戒盒递给她，险些脱手。',slate=True)))
        self.assertNotIn('交代交接',str(选法.opportunities(text)))

    def test_冷却与呼应(self):
        args=['--查','目的=引导注意']
        order=lambda rows:[v['用法'] for v in rows]
        base=self.board(*args)
        code=base[1]['用法'].partition('@')[0]
        recent=self.board(*args,'--近场',code)
        echo=self.board(*args,'--近场',code,'--呼应',code)
        self.assertNotEqual(order(base),order(recent))
        self.assertEqual(order(base),order(echo))
        self.assertEqual(echo[1]['近场'],'有意呼应')
        self.assertNotIn('近场',base[1])
        with self.assertRaises(ValueError):
            self.board(*args,'--近场','不存在')

    def test_相似度(self):
        v=({'声音设计'},{'SOUND_009'},{'听点'},{'折返'})
        self.assertAlmostEqual(similarity(v,v),1)
        self.assertLess(similarity(v,({'声音设计'},{'SOUND_008'},{'先听'},{'画外'})),.3)

    def test_批量精读(self):
        first='MIX_014@默认'
        result=拍法.run(['--展开',first,'MIX_014@插镜','SOUND_009@单项',first,'--正文'],lib=self.lib)
        武器库.compact(result)
        a,b,c=result['批量展开']
        self.assertEqual(a['原文'],拍法.run(['--展开',first,'--正文'],lib=self.lib)['原文'])
        self.assertNotIn('原文',b)
        self.assertEqual(b['原文见'],a['编号'])
        self.assertEqual(b['选定用法']['键'],'插镜')
        self.assertTrue(c['原文'])
        with self.assertRaises(ValueError):
            拍法.run(['--展开',first,'SOUND_009@错误'],lib=self.lib)

    def test_单行摘要(self):
        result=self.search('--查','目的=引导注意',base=site())
        out=StringIO()
        with redirect_stdout(out):
            武器库.show_slate(result)
        lines=out.getvalue().splitlines()
        self.assertEqual(len(lines),1+len(result['创意筛板']))
        self.assertTrue(any('SPECIAL_007' in s and '待核' in s and '反射通路' in s for s in lines))

    def test_检索单回放(self):
        for path in sorted((ROOT/'导演武器库建设/验证/检索单').glob('*.json')):
            args=['--查询',str(path)]
            before=拍法.run(args+['--数量','0'],lib=self.lib)
            states={v['编号']+'@'+v['用法']:st for tbl in before['分层'].values()
                    for st,items in tbl.items() if isinstance(items,list) for v in items}
            for item in self.board(*args):
                self.assertEqual(item['状态'],states.get(item['用法'],'待核'),path.name)
                self.assertNotEqual(item['状态'],'排除')
            self.assertEqual(before,拍法.run(args+['--数量','0'],lib=self.lib))


if __name__=='__main__':
    unittest.main()
