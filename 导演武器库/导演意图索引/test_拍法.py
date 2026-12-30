"""在实际资料上做结构、语义、权限、增量和反向回归。"""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import json
import subprocess
import sys
from unittest import TestCase, main
from 编目 import HERE, ROOT, DIMS, DATA, FILES, REL, loads, validate, read
from 检索单 import Request, revise
from 拍法库 import Library

BASE=ROOT.parent/'导演武器库建设'
INPUT=BASE/'验证/检索单'


def case(i):
    return loads((INPUT/f'T{i:02}.json').read_text(encoding='utf8'))


def door(strategy):
    base=loads((INPUT/'同门四问.json').read_text())
    base['directorial_intent']['information_control']['事项'][0]['策略']=strategy
    return base


def group(out,layer='L2',states=('可用','替代可用')):
    return [x for t in states for x in out['分层'][layer].get(t,[])]


def invoke(raw,*args):
    return subprocess.run([sys.executable,'-B',str(HERE/'拍法.py'),'--查询','-',*args],
                          input=raw,text=True,capture_output=True)


class Queries(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib=Library()
        cls.search=cls.lib.lookup_request

    def test_兼容未标版本的原示例(self):
        src=next((BASE/'示例').glob('01*.json'))
        out=self.search(loads(src.read_text()))
        self.assertEqual(out['条件']['后退通道']['状态'],'不具备')
        self.assertEqual(out['依据']['图1']['类别'],'模拟证据')
        self.assertEqual(out['分层']['L2']['待核'][0]['用法'],'切回')
        self.assertEqual(out['分层']['L3']['待核'][0]['现场替换'][0]['镜次'],4)
        self.assertEqual({r['用法'] for r in out['分层']['L2']['排除'] if r['编号']=='MIX_007'},{'默认','留空'})

    def test_十二维逐项(self):
        d=case(2)
        for key in DIMS:
            tag=next(iter(self.lib.vocab[key]))
            req=Request({'directorial_intent':{key:tag}},self.lib)
            self.assertIn((key,tag),req.terms)
        self.assertEqual(len(DIMS),12)
        for key in ('剧情事件=离去','叙事=离去','narrative=离去'):
            self.assertIn(('narrative','离去'),Request(dict(检索词=[key]),self.lib).terms)

    def test_人物观众分开(self):
        out=self.search(dict(directorial_intent=dict(emotion=dict(人物=[dict(主体='她',感受='平静')],观众=dict(目标='紧张')))))
        self.assertEqual({x['标准词']:x['位置'] for x in out['词义']},{'平静':['人物'],'紧张':['观众']})
        self.assertFalse(group(out))

    def test_旧词同义和跨维(self):
        index=self.lib.index['旧词']
        seen=Counter()
        total=0
        for d,table in index.items():
            for k,row in table.items():
                seen[k]+=1
                for s in row['别称']:
                    self.assertEqual(self.lib.lookup[d,s],k)
                    total+=1
        self.assertEqual((sum(seen.values()),total,sum(v>1 for v in seen.values())),(401,735,26))
        self.assertNotEqual(self.lib.word('relationship','疏离')['判据'],self.lib.word('emotion','疏离')['判据'])
        self.assertEqual(len(self.lib.data['旧词分流']),75)

    def test_上位与只扩一次(self):
        self.assertIn('孤立',self.lib.word('relationship','个人与集体')['下位'])
        a=self.search(dict(检索词='关系=隔阂',扩展=True),limit=0,debug=True)
        s=str(a['分层'])
        self.assertIn('关联至relationship=疏离',s)
        self.assertNotIn('关联至relationship=主动疏远',s)

    def test_未知维度拒收而未知词原样留存(self):
        with self.assertRaisesRegex(ValueError,'未知维度'):
            self.search(dict(directorial_intent={'镜头偏好':'写实'}))
        out=self.search(dict(检索词='情绪=留住下雪的下午'))
        self.assertEqual(out['未映射'][0]['原词'],'留住下雪的下午')
        self.assertFalse(any(out['分层'].values()))

    def test_拒收坏输入(self):
        for s in ('{','[]','{"版本":"2"}','{"条件":[],"条件":[]}','{"条件":NaN}',
                  '{"未知字段":"必守"}','{"条件":[{"条件":"不存在","状态":"具备"}]}',
                  '{"directorial_intent":{"emotion":[{"强度":true}]}}','{"技巧":["MIX_999"]}',
                  '{"条件":[{"条件":"前场参照","状态":"具备","依据":["不存在"]}]}'):
            r=invoke(s)
            self.assertEqual(r.returncode,2,s)
            self.assertIn('错误',json.loads(r.stderr))

    def test_双图异议和静帧音轨(self):
        for i,t in zip((18,19,20),('待核','具备','冲突')):
            out=self.search(case(i))
            self.assertEqual(out['条件']['后退通道']['状态'],t)
            self.assertEqual(out['条件']['环境底声']['状态'],'待核')
        self.assertEqual(len(out['条件']['后退通道']['记录']),3)
        self.assertFalse(any('后退通道' in r['依赖'] for r in group(out)))

    def test_实图证据字段与尺度(self):
        d=case(18)
        item=d['依据'][-1]
        item.update(来源='图片证据')
        self.assertEqual(self.search(d)['条件']['后退通道']['状态'],'待核')
        del item['可见区域']
        with self.assertRaises(ValueError):
            self.search(d)

    def test_不从推断确证(self):
        d=case(2)
        d['依据'][-1]['来源']='导演推断'
        out=self.search(d)
        self.assertEqual(out['条件']['后退通道']['状态'],'待核')
        self.assertFalse(group(out))

    def test_未知禁项保留(self):
        d=case(2)
        d['必守']=['不要使观众误会她收到了原谅']
        out=self.search(d)
        self.assertIn('原谅',str(out['待导演核对']))
        self.assertFalse(group(out))

    def test_原子预设与冲突(self):
        d=case(2)
        d['禁用']=['纵向移动']
        self.assertFalse(any('CAM_MOV_002' in r.get('手段',[]) for r in group(self.search(d))))
        d=case(2)
        d['同镜']=['固定镜头','缓慢推镜']
        self.assertIn('冲突',str(self.search(d)['冲突']))
        self.assertFalse(group(self.search(d)))

    def test_可选底声不升级为必须(self):
        d=case(2)
        for r in d['条件']:
            if r['条件']=='环境底声':
                r['状态']='不具备'
        item=next(x for x in group(self.search(d)) if x['用法']=='默认')
        self.assertTrue(item['附加']['SOUND_006']['冲突'])
        self.assertNotIn('环境底声',item['依赖'])

    def test_更正保留旧记录(self):
        d=case(2)
        change=dict(依据=[dict(编号='更正',来源='现场实测',内容='墙紧贴原机位')],
                    条件=[dict(条件='后退通道',状态='不具备',更正依据=['条件具备'],更正理由='同机位实测',依据=['更正'])])
        out=self.search(revise(d,change))
        self.assertEqual(out['条件']['后退通道']['状态'],'不具备')
        self.assertEqual(out['条件']['后退通道']['记录'][0]['被更正'],['更正'])
        self.assertEqual(d,case(2))

    def test_场底锁定(self):
        for key in ('relationship','narrative','information_control'):
            d=case(7)
            d['锁定']=['information_control']
            d['directorial_intent'].setdefault(key,'既定')
            with self.assertRaisesRegex(ValueError,'锁定'):
                revise(d,dict(directorial_intent={key:'改写'}))

    def test_增量须等价于独立计算(self):
        for d,patch in [(case(4),dict(directorial_intent=dict(rhythm='快速'))),
                        (case(18),dict(依据=[case(19)['依据'][-1]],条件=[case(19)['条件'][-1]])),
                        (door('观众领先'),dict(directorial_intent=dict(information_control=door('同步发现')['directorial_intent']['information_control'])))]:
            self.search(d,keep=True)
            new=revise(d,patch)
            a=self.search(new,previous=self.lib.previous,debug=True)
            reuse=a.pop('复用条件核对')
            self.assertEqual(a,self.search(new,debug=True))
            if '条件' in patch:
                self.assertTrue(reuse)
                self.assertNotIn('MIX_007@默认',reuse)

    def test_互斥信息(self):
        d=case(7)
        d['directorial_intent']['perspective']='限知'
        self.assertTrue(self.search(d)['冲突'])
        d=case(8)
        x=d['directorial_intent']['information_control']['事项']
        x.append(dict(x[0],策略='人物领先'))
        self.assertTrue(self.search(d)['冲突'])

    def test_身份与危险分开(self):
        d=case(7)
        x=d['directorial_intent']['information_control']['事项']
        x[0]['主项']=True
        x.append(dict(事实='来者身份',策略='身份保留'))
        out=self.search(d)
        self.assertEqual(len(out['信息事项']),2)
        self.assertFalse(out['冲突'])
        self.assertNotIn('身份揭示',[r['标准词'] for r in out['词义']])

    def test_仅已核实不漏待核(self):
        out=self.search(case(5),strict=True)
        self.assertTrue(all('待核' not in g for g in out['分层'].values()))
        self.assertNotIn('后退通道',[t for r in group(out) for t in r['依赖']])

    def test_同情绪不同场景(self):
        for intent,place,id_ in [('人群中的孤独','人群','MIX_003'),('表现缺席','等候','MIX_007'),('表现无人回应','旷野','MIX_001')]:
            out=self.search(dict(directorial_intent=dict(emotion='孤独',scene=place,intention=intent)))
            self.assertIn(id_,[r['编号'] for r in group(out,states=['可用','待核'])])
        out=self.search(dict(directorial_intent=dict(emotion='平静',scene='独处',intention='主动独处')))
        self.assertNotIn('MIX_007',str(out['分层']))
        self.assertTrue(any(x['用法']=='自处' for x in group(out,'L1')))

    def test_同一门后只改权限(self):
        prev=door('观众领先')
        for strategy,variant in [('人物领先','反应先行'),('观众领先','插镜'),('同步发现','同步'),('持续未知','止于反应')]:
            d=door(strategy)
            self.assertEqual(revise(prev,dict(directorial_intent={'information_control':d['directorial_intent']['information_control']})),d)
            out=self.search(d,limit=0)
            rows=group(out)
            self.assertIn(variant,[r['用法'] for r in rows[:3]])
            allowed={'止于反应','仅闻动静','隔门听声'} if strategy=='持续未知' else {variant}
            self.assertLessEqual({r['用法'] for r in rows},allowed)
            for row in rows:
                self.assertTrue(any(m['维度']=='information_control' and m['词']==strategy for m in row['命中']))
            for row in group(out,states=['排除']):
                self.assertTrue(row['冲突'])
            if strategy=='持续未知':
                self.assertTrue(all('画外声源' in r['依赖'] for r in rows))
                self.assertFalse(any(r['编号']=='MIX_014' for r in rows))

    def test_只读本镜与原文(self):
        row=self.lib.detail('SEQ_011',step=4)
        self.assertNotIn('原可选',row['本镜'])
        self.assertIn('切回',[r['键'] for r in row['本镜']['替换']])
        self.assertIn('MIX_034',self.lib.detail('SEQ_011')['可选号'])
        self.assertEqual(self.lib.resolve('C3-09'),'MIX_003')
        self.assertIn('固定镜头',self.lib.detail('固定镜头',body=True)['原文'])

    def test_案例与引用(self):
        for k,v in self.lib.cards.items():
            if v['层']!='L1':
                self.assertTrue(self.lib.source(k,True))
            for a in ('搭配','替代','组件'):
                self.assertLessEqual(set(v.get(a,[])),self.lib.cards.keys())
        self.assertEqual(set(REL),{r[1] for r in self.lib.data['关系']})
        cases={k:v['案例'] for k,v in self.lib.cards.items() if '案例' in v}
        self.assertEqual(set(cases),set(self.lib.data['组合']) | set(self.lib.data['序列']))
        self.assertEqual(len(set(cases.values())),len(cases))
        self.assertTrue({f'MIX_{i:03}' for i in range(1,68)} | {f'SEQ_{i:03}' for i in range(1,44)} <= cases.keys())

    def test_拒绝篡改引用和步骤(self):
        for field,mutate in [('单项',lambda a:a['CAM_MOV_003'].update(替代='NO_111')),
                             ('组合',lambda a:a['MIX_007']['组件'].pop('SOUND_006')),
                             ('组合',lambda a:a['MIX_014']['用法'][0]['条件'].append('图外已知')),
                             ('序列',lambda a:a['SEQ_003']['步骤'].pop())]:
            data=deepcopy(self.lib.data)
            mutate(data[field])
            with self.assertRaises(ValueError):
                validate(data,self.lib.cards,True)

    def test_结构互操作(self):
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest('可选交叉验证需要 jsonschema')
        vin,vout=[Draft202012Validator(loads((HERE/(n+'.schema.json')).read_text())) for n in ('检索单','检索结果')]
        for v in (vin,vout):
            v.check_schema(v.schema)
        for p in list(INPUT.glob('T*.json'))+list((BASE/'示例').glob('01*.json')):
            d=loads(p.read_text())
            vin.validate(d)
            vout.validate(self.search(d))
        self.assertFalse(vin.is_valid({'directorial_intent':{'未知':[]}}))


if __name__=='__main__':
    main()
