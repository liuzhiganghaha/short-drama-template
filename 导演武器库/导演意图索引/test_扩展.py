"""面向现场和使用者的回归。所有证据均为内存里的测试假设，不作现场实测。"""
from copy import deepcopy
from itertools import product
import json
from pathlib import Path
import subprocess
import tempfile
import sys
from unittest import TestCase, main
from unittest.mock import patch

from test_拍法 import HERE, BASE, ROOT, Library, case, door, Request, revise, loads, DIMS
from 填单 import vocabulary, blank, suggest, review
from 采用核对 import audit

EX=BASE/'实用样例'
TOOL=ROOT.parent/'.agents/skills/ai-director/scripts/武器库.py'


def example(name):
    return loads((EX/(name+'.json')).read_text(encoding='utf8'))


def trial(on=(),off=(),unsure=(),source='现场实测',**other):
    assert set(on).isdisjoint(off) and set(unsure).isdisjoint(set(on)|set(off))
    return dict(示例性质='程序测试假设。无实际现场、实拍和素材',
                依据=[dict(编号='甲',来源=source,内容='假设下列条件按测试值成立，仅供程序对照')],
                条件=[dict(条件=t,状态=s,依据=['甲']) for s,lst in [('具备',on),('不具备',off),('待核',unsure)] for t in sorted(lst)],**other)


class Boundaries(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db=Library()

    def result(self,code,name='单项',**q):
        out=self.db.lookup_request(dict(q,技巧=[code]),limit=0,debug=True)
        return next(r for r in out['核对'][self.db.cards[code]['层']] if r['编号']==code and r['用法']==name)

    def command(self,*args,d=None,exitcode=0):
        p=subprocess.run([sys.executable,'-B',str(TOOL),*map(str,args)],text=True,capture_output=True,
                         input=json.dumps(d,ensure_ascii=False) if d is not None else '',cwd=EX)
        self.assertEqual(p.returncode,exitcode,p.stderr)
        return loads(p.stdout) if not exitcode else p.stderr

    def test_延迟揭示的全文初看和遗漏(self):
        d,c=example('递面皮'),example('采用单')
        x=audit(self.db,d,c)
        rows=x['首见复核'][0]
        self.assertEqual(len(rows['早于所引原句']),4)
        self.assertIn('指腹',rows['早于所引原句'][-1]['原句'])
        wrong=deepcopy(c)
        wrong['导演采用稿'][1]['声画']+='但玻璃里能看清空座。'
        with self.assertRaisesRegex(ValueError,'重新看'):
            audit(self.db,d,wrong)
        for state in ('已可辨','待核'):
            wrong=deepcopy(c)
            wrong['信息核对'][0]['此前逐拍'][1]['状态']=state
            if state=='待核':
                self.assertEqual(audit(self.db,d,wrong)['核对结果'],'须导演核实')
            else:
                with self.assertRaisesRegex(ValueError,'提前可辨'):
                    audit(self.db,d,wrong)
        del c['候选比较'][1]['用法摘录']
        with self.assertRaisesRegex(ValueError,'摘录'):
            audit(self.db,d,c)

    def test_同一机位证据和更正须指向同一对象(self):
        code='MIX_007'
        name='沿桌摇开'
        q=trial(self.result(code,name)['依赖'])
        for row in q['条件']:
            if row['条件']=='空位可见':
                row.update(机位='甲位',对象='女儿的椅子')
                old=row
            if row['条件']=='转向视野':
                row.update(机位='乙位')
        bad=self.result(code,name,**q)
        self.assertEqual(bad['状态'],'待核')
        self.assertFalse(bad['机位核对']['共同机位'])
        same=deepcopy(q)
        same['条件'].append(dict(old,机位='乙位'))
        good=self.result(code,name,**same)
        self.assertEqual(good['状态'],'替代可用')
        self.assertEqual(good['机位核对']['共同机位'],['乙位'])
        for edit in (dict(机位='乙位'),dict(对象='旁边的椅子')):
            corrected=dict(old,更正依据=['甲'],依据=['复测'],更正理由='换过机位后重新确认',状态='不具备')
            corrected.update(edit)
            with self.assertRaisesRegex(ValueError,'同一机位、同一对象'):
                Request(revise(q,dict(依据=[dict(编号='复测',来源='现场实测',内容='试件，待复现')],
                                      条件=[corrected])),self.db)

    def drive(self,**updates):
        observed=dict(编号='测',来源='现场实测',内容='纸面试验，假定以下净空已量',机位='甲点')
        spec=dict(编号='意',来源='用户要求',内容='直退至少需要一米半，现有车宽六十，长四十',场地说明='只述需求')
        box=dict(需求=dict(依据=['意'],行程厘米=150,机身宽厘米=60,机身长厘米=40),
                 净空=dict(依据=['测'],左厘米=50,右厘米=50,前厘米=20,后厘米=200))
        box['净空'].update(updates)
        record=dict(条件='后退通道',机位='甲点',状态='具备',依据=['测'],直线复核=box)
        return dict(技巧=['CAM_MOV_002'],依据=[spec,observed],条件=[record],示例性质='纸面试验，无现场素材')

    def test_车尾不能越过可用段末端(self):
        for cm,status in [(200,'具备'),(170,'具备'),(169.9,'冲突'),(150,'冲突'),(None,'待核')]:
            q=self.drive(后厘米=cm)
            a=Request(q,self.db).conditions['后退通道']
            self.assertEqual(a['状态'],status)
            check=a['记录'][0]['净空复核']
            self.assertEqual(check['所需']['后厘米'],170)
            if cm is not None:
                self.assertAlmostEqual(check['余量']['后厘米'],cm-170)
            if status=='冲突':
                self.assertTrue(all(r['状态']=='排除' for r in self.db.lookup_request(q,debug=True)['核对']['L1']))

    def test_左右最窄处和前移方向(self):
        q=self.drive(左厘米=29,右厘米=96)
        row=Request(q,self.db).conditions['后退通道']
        self.assertEqual(row['状态'],'冲突')
        self.assertEqual(row['记录'][0]['净空复核']['不足方向'],['左厘米'])
        q=self.drive(左厘米=30,右厘米=30,前厘米=170,后厘米=20)
        q['条件'][0]['条件']='前移通道'
        q['依据'][0]['内容']='向前直推一米半，设备尺寸不变。'
        row=Request(q,self.db).conditions['前移通道']
        self.assertEqual(row['状态'],'具备')
        self.assertTrue(all(m==0 for m in row['记录'][0]['净空复核']['余量'].values()))
        q['条件'][0]['状态']='待核'
        self.assertEqual(Request(q,self.db).conditions['前移通道']['状态'],'待核')

    def test_只述需求和错位实测不能证明通道(self):
        q=self.drive()
        q['依据'][1]['机位']='乙点'
        self.assertEqual(Request(q,self.db).conditions['后退通道']['状态'],'待核')
        q=self.drive()
        demand=q['依据'][0]
        q['条件'][0].update(依据=['意'])
        del q['条件'][0]['直线复核']
        for t in ['车心需要后退一米半','希望机后够退一米半','只知道能不能退还得看','空位可见，车长四十厘米','机后不够退']:
            demand['内容']=t
            demand.pop('场地说明',None)
            self.assertEqual(Request(q,self.db).conditions['后退通道']['状态'],'待核',t)
        demand['内容']='甲位实测，机后有足够空间后退。'
        self.assertEqual(Request(q,self.db).conditions['后退通道']['状态'],'具备')
        demand['场地说明']='只述需求'
        self.assertEqual(Request(q,self.db).conditions['后退通道']['状态'],'待核')

    def test_净空独立取证且不许冒填(self):
        for value in [-1,False,'两米',float('inf')]:
            with self.assertRaisesRegex(ValueError,'厘米'):
                Request(self.drive(后厘米=value),self.db)
        with self.assertRaisesRegex(ValueError,'分开列'):
            Request(self.drive(依据=['意']),self.db)
        q=self.drive()
        q['条件'][0]['条件']='转向视野'
        with self.assertRaisesRegex(ValueError,'直线复核'):
            Request(q,self.db)
        q=self.drive()
        q['条件'][0]['净空复核']={'结果':'覆盖'}
        with self.assertRaisesRegex(ValueError,'派生'):
            Request(q,self.db)
        q=self.drive()
        q['依据'][1].update(来源='图片证据',图号='图',可见区域='反向图',覆盖='局部',尺度='每格半米')
        self.assertEqual(Request(q,self.db).conditions['后退通道']['状态'],'待核')
        q['依据'][1]['覆盖']='完整'
        self.assertEqual(Request(q,self.db).conditions['后退通道']['状态'],'具备')

    def test_中段阻断与视线遮挡分开(self):
        pic=dict(编号='反',来源='图片证据',图号='反',机位='甲',内容='金属栏杆封住整条通道，穿过场记刻度第一格。',
                 可见区域='机后必经处',覆盖='必经处横断',尺度='每格四十厘米',可见性={'后退通道':'可见'})
        row=dict(条件='后退通道',机位='甲',状态='不具备',依据=['反'])
        def state(**edit):
            q=dict(依据=[dict(pic,**edit)],条件=[row])
            return Request(q,self.db).conditions['后退通道']['状态']
        self.assertEqual(state(),'不具备')
        self.assertEqual(state(尺度='待量'),'待核')
        self.assertEqual(state(机位='乙'),'待核')
        self.assertEqual(state(内容='右侧障碍疑似挡住中线'),'待核')
        self.assertEqual(state(内容='前景挡住视野，未确定机后状态'),'待核')
        self.assertEqual(state(内容='近处的布帘挡住镜头，地面看不清。'),'待核')
        self.assertEqual(state(可见性={'后退通道':'遮挡'}),'待核')
        self.assertEqual(state(覆盖='局部'),'待核')
        row['状态']='具备'
        self.assertEqual(state(),'冲突')

    def test_新增适用条件不能拿来覆盖原图(self):
        q=self.drive()
        q['条件'][0]['直线复核']['净空']['依据']=['测']
        q['依据'][1]=dict(编号='测',来源='图片证据',图号='正',机位='甲点',覆盖='局部',
                        内容='看清桌面，机后在画外。',可见区域='前方')
        initial=Request(q,self.db).conditions['后退通道']
        self.assertEqual(initial['状态'],'待核')
        self.assertFalse(initial['记录'][0]['有效依据'])
        patch=dict(依据=[dict(编号='新',机位='甲点',来源='现场实测',内容='试验假设已核全程')],
                   条件=[dict(条件='后退通道',机位='甲点',状态='具备',依据=['新'],
                            更正依据=['测'],更正理由='甲点有新资料')])
        with self.assertRaisesRegex(ValueError,'直接追加条件'):
            Request(revise(q,patch),self.db)
        for k in ('更正依据','更正理由'):
            patch['条件'][0].pop(k)
        updated=Request(revise(q,patch),self.db).conditions['后退通道']
        self.assertEqual(updated['状态'],'具备')
        self.assertEqual(len(updated['记录']),2)

    def test_中文帮助和精简模式(self):
        for script in (TOOL,HERE/'拍法.py'):
            for args in ([],['--精简']) if script==TOOL else ([],):
                runs=[subprocess.run([sys.executable,'-B',str(script),*args,flag],text=True,capture_output=True)
                      for flag in ('-h','--help','--帮助')]
                self.assertTrue(all(r.returncode==0 and '--查询' in r.stdout for r in runs))
                self.assertEqual(len({r.stdout for r in runs}),1)

    def test_单镜承接与呼应须合看(self):
        q=dict(技巧=['SEQ_032'],检索词=['rhythm=紧逼'],全匹配=True,已核前提=['SEQ_032'])
        def slice_rows(n):
            res=self.db.lookup_request(dict(q,取段={'SEQ_032':[n]}),debug=True)
            return res['核对']['L3']
        self.assertFalse(slice_rows(6))
        self.assertEqual(slice_rows(1)[0]['状态'],'可用')
        self.assertEqual(self.command('--查词','节奏=紧逼')['最少镜组']['SEQ_032'],[[1]])
        one=self.db.detail('SEQ_011',step=4)['本镜']
        self.assertEqual(one['要合看']['intention=视觉呼应'],[[1,4]])
        self.assertIn('intention=表现缺席',one['可独立承接'])
        self.assertIn('narrative=追赶',self.db.detail('SEQ_023',step=5)['本镜']['可独立承接'])

    def test_墙前切回不得借相关词补回拉远(self):
        q=dict(example('递面皮'),扩展=True)
        for term in ('缓慢','舒缓','速度与间隔'):
            q['directorial_intent']['rhythm']={'摄影':term}
            first=self.db.lookup_request(q,debug=True,keep=True)
            row=next(r for r in first['核对']['L3'] if r['编号']=='SEQ_011')
            self.assertEqual(row['状态'],'替代可用')
            self.assertFalse([x for x in row['命中'] if x['维度']=='rhythm'])
            loss=row['替换后不计分']['rhythm=缓慢']
            self.assertEqual(loss['涉及'],['rhythm='+term])
            self.assertEqual((loss['镜次'],loss['选用']),(4,'切回'))

    def test_节奏要求不随键的顺序降低或复用(self):
        q=example('递面皮')
        q['directorial_intent']['rhythm']={'摄影':'缓慢'}
        self.db.lookup_request(q,debug=True,keep=True)
        saved=self.db.previous
        for rhythm in [dict(检索词=['缓慢'],摄影='缓慢'),dict(摄影='缓慢',检索词=['缓慢'])]:
            after=deepcopy(q)
            after['directorial_intent']['rhythm']=rhythm
            result=self.db.lookup_request(after,debug=True,previous=saved)
            self.assertNotIn('SEQ_011@镜序',result.pop('复用条件核对'))
            self.assertEqual(result,self.db.lookup_request(after,debug=True))
            row=next(r for r in result['核对']['L3'] if r['编号']=='SEQ_011')
            self.assertEqual(row['状态'],'排除')

    def test_案例不能掩盖误指镜号或用法(self):
        self.assertIn('案例是整组',self.command('--展开','SEQ_011','--案例','--镜次',4,exitcode=2))
        self.assertIn('不存在该用法',self.command('--展开','SEQ_011@新','--案例',exitcode=2))
        self.assertIn('标准输入只能用一次',self.command('--基于','-','--预检','-',d={},exitcode=2))
        pair=self.command('--展开','SEQ_011@镜序','--案例','--正文')
        self.assertEqual(pair['原文'],self.db.source('SEQ_011'))
        self.assertEqual(pair['案例正文'],self.db.source('SEQ_011',True))

    def test_无手托住不能用替换镜接回(self):
        q=example('递面皮')
        local=dict(序列='SEQ_011',镜次=4)
        for term,status in [('原支撑脱离','具备'),('一端仍托住','不具备')]:
            cond=dict(条件=term,状态=status,依据=['剧1'])
            for piece in [dict(条件=[cond]),dict(逐镜=[dict(local,条件=[cond])])]:
                self.db.lookup_request(q,keep=True)
                fresh=revise(q,piece)
                after=self.db.lookup_request(fresh,previous=self.db.previous,debug=True)
                self.assertNotIn('SEQ_011@镜序',after.pop('复用条件核对'))
                self.assertEqual(after,self.db.lookup_request(fresh,debug=True))
                row=next(x for x in after['核对']['L3'] if x['编号']=='SEQ_011')
                self.assertEqual(row['状态'],'排除')
                self.assertTrue(all(v['冲突'] for v in row['逐镜'][3]['路径']))
                if '逐镜' in piece:
                    self.assertFalse(any(x.startswith('第3镜') or x.startswith('第5镜') for x in row['冲突']))
                with self.assertRaisesRegex(ValueError,'当前为排除'):
                    audit(self.db,fresh,example('采用单'))

    def test_按序列改取段和替换衔接(self):
        d=example('递面皮')
        d['取段']={'SEQ_011':[3,4,5],'SEQ_003':[1,2]}
        patch=dict(取段={'SEQ_003':[1,2,3]})
        self.assertEqual(revise(d,patch)['取段']['SEQ_011'],[3,4,5])
        q=trial(['后退通道','前场参照','空位可见','一方离场','环境底声','可切回原构图'],
                技巧=['SEQ_011'],取段={'SEQ_011':[4]},已核前提=['SEQ_011'])
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'底单.json'
            p.write_text(json.dumps(q),encoding='utf-8')
            x=self.command('--基于',p,'--查询','-',d=dict(禁用=['CAM_MOV_002']))
        seam=x['受影响镜次'][0]
        self.assertEqual(seam['现'],'切回')
        self.assertNotIn('停止拉远',seam['接后'])
        self.assertIsNone(seam['接前'])
        self.assertEqual(seam['接后'],next(r for r in self.db.data['序列']['SEQ_011']['替换'] if r['键']=='切回')['衔接'])

    def test_六张新增的放行与逐项反证(self):
        fields={'SHOT_SIZE_009':'可交接道具 多人在场','CAM_ANG_009':'声音通路 画外声源 视线通路',
                'CAM_MOV_029':'可交接道具 连续动作','COMP_018':'声音通路 对话轴线 画外声源 视线通路',
                'LIGHT_013':'主光方向 声音通路 补光条件 视线通路','SOUND_013':'环境底声'}
        for k,terms in fields.items():
            with self.subTest(卡=k):
                needed=set(terms.split())
                v=self.result(k,**trial(needed))
                self.assertEqual(set(v['依赖']),needed)
                self.assertEqual(v['状态'],'可用')
                for t in needed:
                    self.assertEqual(self.result(k,**trial(needed-{t},[t]))['状态'],'排除')
                    self.assertEqual(self.result(k,**trial(needed-{t}))['状态'],'待核')
                self.assertIn(k,self.db.source(k))

    def test_信任不能从普通换手推出(self):
        word=self.db.word('psychology','信任')
        self.assertNotIn('SEQ_036@镜序',word['直接用法'])
        self.assertIn('SEQ_014@镜序',word['直接用法'])
        for code in ['CAM_MOV_029','BLOCK_013','COMP_009','SHOT_SIZE_009']:
            self.assertEqual(word['有条件直达'][code+'@单项'],['结果已交托'])
            query=dict(全匹配=True,检索词=['心理=信任','叙事目的=交代交接'])
            def contains(tr):
                q=Request(tr,self.db)
                return self.db.match(q,code,'单项')[0]>0
            self.assertFalse(contains(query))
            self.assertFalse(contains(trial(['结果已交托'],source='导演推断',**query)))
            probe=trial(['结果已交托'],source='剧情事实',**query)
            self.assertTrue(contains(probe))
            self.assertIn('结果已交托',self.result(code,**probe)['依赖'])

    def test_常速侧跟可随人物真实提速(self):
        q=trial(['横移通道','途中改步','平行参照','行走通路'],['慢放素材'],
                检索词=['rhythm=先慢后快','intention=随人穿行'],全匹配=True)
        x=self.db.lookup_request(q,layers=['L1'])['分层']['L1']['替代可用'][0]
        self.assertEqual((x['编号'],x['用法']),('CAM_MOV_013','脚步带快机位'))
        self.assertNotIn('慢放素材',x['依赖'])
        self.assertIn('人先换步',x['声画'])

    def test_维内风格偏好不得变成全匹配硬条件(self):
        src=example('柜台回答')
        src['directorial_intent']['style']={'偏好':['黑色喜剧','克制的日光质感']}
        req=Request(src,self.db)
        self.assertNotIn(('style','黑色喜剧'),req.intent_terms)
        self.assertEqual(req.preferred[1]['采用'],[])
        choices=self.db.lookup_request(src,limit=0)['分层']['L1']['替代可用']
        self.assertEqual(choices[0]['用法'],'说不回原句')
        self.assertTrue(any(m['方式']=='同义' and m['词']=='失控' for m in choices[0]['命中']))
        src['条件'][0]['依据']=['推1']
        unknown=self.db.lookup_request(src,limit=0)['分层']['L1']['待核']
        self.assertIn('已在掩饰',unknown[0]['待核'])

    def test_维度和单据可以从入口发现(self):
        index=vocabulary(self.db,None)
        self.assertEqual(set(index['维度索引']),set(DIMS))
        self.assertEqual(sum(x['词条'] for x in index['维度索引'].values()),sum(map(len,self.db.vocab.values())))
        self.assertEqual(self.command('--词表','--维度','导演意图'),vocabulary(self.db,'intention'))
        self.assertEqual(self.command('--词表','--维度','导演目的')['维度'],'intention')
        self.assertEqual(self.command('--空单'),blank())
        self.assertEqual(set(self.command('--预检','-',d=blank())['维度']),set(DIMS))
        for d,name in DIMS.items():
            self.assertEqual(vocabulary(self.db,name)['建议填写'],blank()['directorial_intent'][d])
        self.assertEqual({x['维度'] for x in suggest(self.db,'疏离')['候选'] if x['命中']=='疏离'}&{'emotion','relationship'},{'emotion','relationship'})

    def test_逐镜预检显示实际证据与镜次(self):
        d=trial(['后退通道'],技巧=['SEQ_011'],范围=dict(镜次=4))
        result=review(Request(d,self.db))
        self.assertNotIn('后退通道',result['条件'])
        self.assertEqual(result['逐镜核查'][0]['镜次'],4)
        self.assertEqual(result['逐镜核查'][0]['条件']['后退通道']['状态'],'具备')
        self.assertEqual(self.command('--预检','-',d=d),result)

    def test_查词与组合摘要不读全库原文(self):
        with patch.object(Library,'source',side_effect=AssertionError('此处不需原文')):
            self.assertTrue(self.db.word('intention','表现缺席')['直接用法'])
            d=case(4)
            out=self.db.lookup_request(d,layers=['L2'])
            self.assertTrue(out['分层']['L2']['替代可用'])
        self.assertTrue(self.db.detail('MIX_007@切回',body=True)['原文'])

    def test_无道具仍可在两双眼睛间转焦(self):
        positive={'声音通路','多人在场','视线通路','前后层次'}
        q=trial(positive,['可交接道具'])
        self.assertEqual(self.result('FOCUS_003',**q)['状态'],'排除')
        self.assertEqual(self.result('FOCUS_003','双眼交焦',**q)['状态'],'替代可用')
        self.assertEqual(self.result('FOCUS_003','双眼交焦',**trial(positive-{'前后层次'}))['待核'],['前后层次'])

    def test_看清外形与听辨类别各自要有证据(self):
        for code,name,key in [('VIS_008','轮廓纠错','可辨外形'),('SOUND_008','辨音','可辨音型')]:
            needs=set(self.result(code,name)['依赖'])
            self.assertIn(key,needs)
            self.assertEqual(self.result(code,name,**trial(needs))['状态'],'替代可用')
            self.assertEqual(self.result(code,name,**trial(needs-{key},[key]))['状态'],'排除')

    def test_回忆者与观众谁知道(self):
        self.assertEqual(self.result('TIME_008',**trial(['连续动作','已知前情']))['待核'],['回忆者知情'])
        self.assertEqual(self.result('TIME_008',**trial(['连续动作','回忆者知情'],['已知前情']))['状态'],'可用')
        self.assertEqual(self.result('TIME_008',**trial(['连续动作','已知前情'],['回忆者知情']))['状态'],'排除')

    def test_原声回返还要同一动作(self):
        for kind in ('剧情事实','用户要求','排演','导演推断'):
            self.assertIn('前场原声',self.result('SOUND_011',**trial(['连续动作','前场原声'],source=kind))['待核'])
        for kind in ('音轨','现场实测','素材实查'):
            q=trial(['前场原声'],source=kind)
            self.assertEqual(self.result('SOUND_011',**q)['待核'],['连续动作'])
            q['依据'].append(dict(编号='乙',来源='排演',内容='假设手势同向且触点相同'))
            q['条件'].append(dict(条件='连续动作',状态='具备',依据=['乙']))
            self.assertEqual(self.result('SOUND_011',**q)['状态'],'可用')
        self.assertEqual(self.result('SOUND_011',**trial(['前场原声'],['连续动作']))['状态'],'排除')

    def test_画内滚轮声不需要从画外起音(self):
        q=trial(['前镜有声','连续动作'],['画外声源'])
        self.assertEqual(self.result('SOUND_001',**q)['状态'],'排除')
        self.assertEqual(self.result('SOUND_001','画内延续',**q)['状态'],'替代可用')
        self.assertEqual(self.result('SOUND_001','画内延续',**trial(['连续动作'],['前镜有声']))['状态'],'排除')
        self.assertNotIn(('intention','先声后画'),self.db.effective['SOUND_001@画内延续'])

    def test_器材不能只靠要求(self):
        for t in ['身体固定条件','慢放素材','过程素材','镜头倾角可调','整段同期','变形还原条件']:
            for kind in ['剧情事实','排演','用户要求','音轨','导演推断']:
                self.assertEqual(Request(trial([t],source=kind),self.db).conditions[t]['状态'],'待核',t)
            self.assertEqual(Request(trial([t],source='素材实查'),self.db).conditions[t]['状态'],'具备',t)

    def test_同机同刻与分时使用(self):
        for forward,backward in product(['CAM_MOV_001','CAM_MOV_023'],['CAM_MOV_002','CAM_MOV_024']):
            self.assertTrue(self.db.collisions({forward,backward}))
            self.assertFalse(self.db.collisions({forward}))
        for a,b in [('TIME_001','TIME_002'),('TIME_007','TIME_010'),('LENS_007','CAM_MOV_003'),
                    ('LENS_007','CAM_MOV_023'),('LENS_007','CAM_MOV_019'),('CAM_MOV_003','CAM_MOV_029')]:
            self.assertTrue(Request(dict(同镜=[a,b]),self.db).block,(a,b))
            self.assertEqual(self.result(a,同镜=[b])['状态'],'排除')
            for k in (a,b):
                self.assertTrue(any({e['起点'],e['目标']}=={a,b} and e['关系']=='conflicts_with'
                                    and e['反例'] for e in self.db.links(k)))
        self.assertFalse(Request(dict(同镜=['LENS_007','CAM_MOV_022']),self.db).block)
        self.assertFalse(Request(dict(逐镜=[dict(序列='SEQ_011',镜次=3,同镜=['CAM_MOV_001']),
                                          dict(序列='SEQ_011',镜次=4,同镜=['CAM_MOV_002'])]),self.db).block)

    def test_替代也要核条件(self):
        for code,dep in [('CAM_MOV_002','可切回原构图'),('TIME_010','慢放素材'),('SOUND_013','整段同期')]:
            v=self.result(code,**trial(off=[dep]))
            self.assertIn(dep+' 不具备',v['替代核对']['冲突'])
        current=self.result('CAM_MOV_003',**trial(['前场参照','空位可见'],['可切回原构图']))
        self.assertEqual(current['状态'],'可用')
        self.assertTrue(current['替代核对']['冲突'])

    def test_限定视角的第三人也要证知情(self):
        d=door('观众领先')
        intent=d['directorial_intent']
        intent['perspective']=dict(范围='限知',依附人物='保安')
        item=intent['information_control']['事项'][0]
        item['落后方']='住客'
        self.assertFalse(Request(d,self.db).leader_proven)
        item['知情人']=['保安']
        self.assertTrue(Request(d,self.db).leader_proven)
        item['知情']={'保安':'未知'}
        self.assertTrue(Request(d,self.db).block)
        item['知情']={'保安':'已知'}
        item['落后方']='保安'
        self.assertTrue(Request(d,self.db).block)

    def test_辅助转直达必须核本场证据(self):
        for key,label,needs in [('VIS_010','制造悬念',{'威胁可辨'}),('COMP_003','表现缺席',{'前场参照','空位可见'})]:
            d=dict(技巧=[key],全匹配=True,检索词='叙事目的='+label)
            out=self.db.lookup_request(d,debug=True)
            self.assertFalse(any(r['用法']=='单项' for r in out['核对']['L1']))
            given=set(self.result(key)['依赖'])|needs
            q=trial(given,directorial_intent=dict(intention=dict(主目的=label)),全匹配=True)
            r=self.result(key,**q)
            self.assertEqual(r['主目的命中'],[label])
            self.assertEqual(set(r['直达前提']),needs)
            self.assertEqual(r['状态'],'可用')
            q['全匹配']=False
            q['技巧']=[key]
            bad=next(iter(needs))
            self.db.lookup_request(q,keep=True)
            corrected=revise(q,dict(依据=[dict(编号='反',来源='素材实查',内容='假设明确缺少 '+bad)],
                                   条件=[dict(条件=bad,状态='不具备',依据=['反'])]))
            fresh=self.db.lookup_request(corrected,debug=True)
            diff=self.db.lookup_request(corrected,previous=self.db.previous,debug=True)
            self.assertNotIn(key+'@单项',diff.pop('复用条件核对'))
            self.assertEqual(diff,fresh)
            self.assertEqual(self.result(key,**corrected)['状态'],'排除')

    def test_相斥证据随修订重核(self):
        code='VIS_004'
        q=trial(self.result(code,'切回')['依赖'],技巧=[code])
        self.assertEqual(self.result(code,'切回',**q)['状态'],'替代可用')
        self.db.lookup_request(q,keep=True)
        new=revise(q,dict(条件=[dict(条件='原支撑脱离',状态='具备',依据=['甲'])]))
        out=self.db.lookup_request(new,previous=self.db.previous,debug=True)
        self.assertNotIn(code+'@切回',out.pop('复用条件核对'))
        self.assertEqual(out,self.db.lookup_request(new,debug=True))
        self.assertEqual(self.result(code,'切回',**new)['状态'],'排除')

    def test_偏好的信息次序不能制造冲突(self):
        q=door('观众领先')
        before=self.db.lookup_request(q,debug=True)
        after=self.db.lookup_request(dict(q,偏好=['信息控制=同步发现','CAM_MOV_002']),debug=True)
        def status(x):
            return {(r['编号'],r['用法']):(r['状态'],r['冲突']) for group in x['核对'].values() for r in group}
        self.assertEqual(status(before),status(after))
        self.assertTrue(after['偏好处理'][0]['采用'])

    def test_第四镜须核序列前提与反证(self):
        seq='SEQ_034'
        d=dict(取段={seq:[4]})
        def primary(q):
            return self.result(seq,'镜序',**q)['逐镜'][0]['路径'][0]
        fact='认当前持有人'
        self.assertIn(fact,primary(d)['待核'])
        d['已核前提']=[seq]
        path=primary(d)
        self.assertIn('途中没有再次转手',path['来自已核序列前提'][fact])
        self.assertNotIn(fact,path['待核'])
        self.assertIn(fact,primary(trial(unsure=[fact],**d))['待核'])
        self.assertIn(fact+' 不具备',primary(trial(off=[fact],**d))['冲突'])

    def test_精简保留条件与引用(self):
        v=self.command('--查询','-','--精简',d=dict(技巧=['VIS_004']))
        rows=[r for a in v['分层']['L1'].values() for r in a]
        self.assertIn('原支撑脱离',next(r for r in rows if r['用法']=='切回')['相斥条件'])
        self.assertTrue(all('来源' in r and '替代核对' in r for r in rows))
        v=self.command('--展开','MIX_007@切回','--精简','--正文')
        self.assertEqual(v['选定用法']['键'],'切回')
        self.assertEqual(v['组合判断']['组件'],self.db.data['组合']['MIX_007']['组件'])
        self.assertIn('原文',v)
        self.assertNotIn('增补',v)

    def test_采用原文和路径重查(self):
        d,c=example('递面皮'),example('采用单')
        checked=audit(self.db,d,c)
        self.assertEqual(checked['核对结果'],'引用和可用性相符')
        self.assertEqual(checked,self.command('--查询','递面皮.json','--核对采用','采用单.json'))
        item=checked['知识命中']['SEQ_011@镜序']
        self.assertGreater(item['首次出处行'],1)
        self.assertEqual(item['所用步骤'][3],dict(镜次=4,选用='切回'))
        self.assertEqual(checked['条件']['后退通道'],'不具备')
        self.assertEqual(checked['信息核对'][0]['节拍'],'原来接手的位置')

    def test_不能采用已排除或待核分支(self):
        d,c=example('递面皮'),example('采用单')
        for k in ('允许早见','原角度不可复现'):
            changed=revise(d,example(k))
            s=dict(c,请求编号=changed['请求编号'])
            with self.assertRaisesRegex(ValueError,'当前为|不一致|未命中'):
                audit(self.db,changed,s)
        c['候选比较'][2].update(判断='采用',原文摘录=c['候选比较'][1]['原文摘录'])
        with self.assertRaisesRegex(ValueError,'当前为排除'):
            audit(self.db,d,c)

    def test_拒绝错误出处与没有落实的选择(self):
        d,c=example('递面皮'),example('采用单')
        def error(q,msg):
            with self.assertRaisesRegex(ValueError,msg):
                audit(self.db,d,q)
        error(dict(c,请求编号='别的场次'),'请求编号')
        error(dict(c,信息核对=[]),'信息事项')
        error(dict(c,导演采用稿=[]),'导演采用稿')
        for field,value,msg in [('原文摘录','原件里绝对没有的字句','摘录'),('依据',['虚构的图'],'援引'),
                                ('用法','SEQ_999@镜序','未命中')]:
            s=deepcopy(c)
            s['候选比较'][0][field]=value
            error(s,msg)
        for change in [dict(镜次=3),dict(选用='默认'),dict(镜次=True)]:
            s=deepcopy(c)
            s['候选比较'][0]['所用步骤'][3].update(change)
            error(s,'所用步骤|镜次应为')
        for field,value,msg in [('可辨依据','并不存在的镜头','节拍'),('策略','起幅可见','知情策略')]:
            s=deepcopy(c)
            s['信息核对'][0][field]=value
            error(s,msg)
        s=deepcopy(c)
        for beat in s['导演采用稿']:
            beat['选用']=['SEQ_011@镜序']
        error(s,'未落到声画')

    def test_只能修订五问的创作判断(self):
        q=example('递面皮')
        p=example('允许早见')
        revised=revise(q,p)
        self.assertEqual(revised['五问']['观众已知'],q['五问']['观众已知'])
        self.assertEqual(revised['五问']['感受'],p['五问']['感受'])
        out=self.command('--基于','递面皮.json','--查询','允许早见.json')
        self.assertEqual(out['修订后检索单'],revised)
        self.assertEqual(set(out['五问修订']),set(p['五问']))
        with self.assertRaisesRegex(ValueError,'锁定'):
            revise(q,dict(五问=dict(观众已知='从未交接')))
        with self.assertRaisesRegex(ValueError,'锁定'):
            revise(dict(q,锁定=['五问']),p)

    def test_三条成稿与原证据复算(self):
        q=example('递面皮')
        early=revise(q,example('允许早见'))
        absent=revise(q,example('原角度不可复现'))
        self.assertEqual(absent,example('复查后底单'))
        pending=self.result('MIX_007','沿桌摇开',**absent)
        self.assertEqual(pending['状态'],'待核')
        self.assertTrue({'一端仍托住','转向视野'}<=set(pending['待核']))
        pan=revise(absent,example('同侧可摇'))
        for d,c,label,branch in [(q,'采用单','知识命中与采用','切回'),(early,'早见采用单','早见核对','留空'),
                                 (pan,'试摇采用单','试摇核对','沿桌摇开')]:
            selection=example(c)
            report=audit(self.db,d,selection)
            self.assertEqual(report,example(label))
            selected=next(r for r in selection['候选比较'] if r['用法']=='MIX_007@'+branch)
            self.assertEqual(selected['判断'],'采用')
            selected['用法摘录']='分支里没有的声画'
            with self.assertRaisesRegex(ValueError,'具体用法'):
                audit(self.db,d,selection)
        self.assertTrue(self.result('MIX_007','切回',**pan)['冲突'])
        self.assertTrue(self.result('MIX_007','留空',**pan)['冲突'])

    def test_直拍可比较但须人工复核(self):
        c=example('采用单')
        for v in c['候选比较']:
            v['判断']='采用' if v['用法']=='直拍' else '舍弃'
            v.pop('所用步骤',None)
        for beat in c['导演采用稿']:
            beat['选用']=['直拍']
        self.assertEqual(audit(self.db,example('递面皮'),c)['核对结果'],'须导演核实')

    def test_图档登记与比对限定范围(self):
        try:
            import PIL
        except ImportError:
            self.skipTest('图档核对需 Pillow')
        from tempfile import TemporaryDirectory
        import base64
        # 嵌入单像素 PNG 仅为解码器试件，不能用作任何场景判读的证据。
        pixel=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=')
        with TemporaryDirectory() as folder:
            p=Path(folder)/'试件.png'
            p.write_bytes(pixel)
            q=self.command('--登记图片',p,p)
            self.assertTrue(all(x['内容'] is None and x['可见区域'] is None for x in q['依据']))
            self.assertIn('内容',self.command('--预检','-',exitcode=2,d=q))
            for v in q['依据']:
                v.update(内容='解码测试的一个像素，非场景',可见区域='试件单个像素')
                self.assertEqual(v['原图像素'],[1,1])
                self.assertNotIn(folder,str(v))
            q['条件']=[dict(条件='后退通道',状态='具备',依据=['图1'])]
            out=self.command('--预检','-','--比对图片',p,d=q)
            self.assertEqual(out['图档比对']['同一文件多图号'],[['图1','图2']])
            self.assertEqual(out['图档比对']['不同图档'],1)
            self.assertEqual(out['条件']['后退通道']['状态'],'待核')
            q['依据'][0]['文件摘要']='0'*64
            self.assertIn('不符',self.command('--预检','-','--比对图片',p,d=q,exitcode=2))
            self.assertIn('模拟记录',self.command('--预检','-','--比对图片',p,d=case(18),exitcode=2))
            p.write_bytes(b'not an image')
            self.assertIn('解码',self.command('--登记图片',p,exitcode=2))

    def test_采用单与实用样例的结构(self):
        try:
            from jsonschema import Draft202012Validator as Schema
        except ImportError:
            self.skipTest('外部格式交叉验证需 jsonschema')
        def schema(k):
            body=loads((HERE/(k+'.schema.json')).read_text(encoding='utf8'))
            Schema.check_schema(body)
            return Schema(body)
        form,decision,result=map(schema,['检索单','采用单','检索结果'])
        d=example('递面皮')
        form.validate(d)
        form.validate(blank())
        for name in ('允许早见','原角度不可复现'):
            revised=revise(d,example(name))
            form.validate(revised)
            result.validate(self.db.lookup_request(revised))
        c=example('采用单')
        decision.validate(c)
        for wrong in [dict(c,版本='2'),dict(c,候选比较=[]),dict(c,导演采用稿=[{}])]:
            self.assertFalse(decision.is_valid(wrong))


if __name__=='__main__':
    main()
