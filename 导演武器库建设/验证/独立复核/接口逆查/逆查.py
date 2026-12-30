#!/usr/bin/env python3
"""在指定武器库上复核导演接口。脚本与用例仅用标准库，不读取既有样例和回归。
示例 python3 -B 逆查.py --库 导演武器库 --输出 初测.json
默认将报告写至标准输出。使用输入文件时仅在当前目录下临时建目录，运行后清除。
优先经同级工程内 ai-director 私有入口，也可以 --入口 指定。独立库缺入口时退回拍法.py。
"""
import argparse
import collections
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

S = 'SEQ_011@镜序'
M = 'MIX_007@切回'
D = 'MIX_007@默认'
W = 'MIX_007@沿桌摇开'
GOOD = {'可用', '替代可用'}
Q = '再次看清小岚的座位'
E = '红线轮对面的小岚座位空着'


def ref(key, body, kind='排演', **kw):
    return dict(编号=key, 来源=kind, 内容=body, **kw)


def cond(key, source, state='具备', **kw):
    return dict(条件=key, 状态=state, 依据=[source], **kw)


def shot(n, option='默认'):
    return dict(镜次=n, 选用=option)


def beat(name, line, continuity, *usage):
    return dict(节拍=name, 声画=line, 衔接=continuity, 选用=list(usage))


def scene():
    return {
        '版本': '1.0', '调用方': 'ai-director', '请求编号': '虚构排演-装扣',
        '范围': dict(场='裁缝铺', 节拍='扣盒没人接', 接前='约好两人赶完这批扣子', 接后='师傅自己分装'),
        '五问': dict(观众已知='师傅递盒，小岚接住配扣，小岚刚出画。', 下一件事='等过接手一拍才认回空位。',
                   注意对象='伸出去的扣盒', 感受='先等着，再落空。', 镜尾变化='师傅收回自己装扣。'),
        '依据': [
            ref('戏', '师徒约好装扣。师傅把小盒递到红线轮旁，小岚接稳后分装。小岚出画，师傅又递一次，收回后自己装扣。', '剧情事实'),
            ref('意', '再递时要等过接手的时间才看清座位空着。', '用户要求'),
            ref('排', '文字排演，甲位能复现开场双人构图，接手位置和原座位清楚，小岚能向右出画。', 机位='甲'),
            ref('退甲', '测试设定，甲位紧靠墙，后方不能退机。', '现场实测', 机位='甲'),
        ],
        'directorial_intent': {
            'narrative': dict(先后=['交接','离去'], 依据=['戏']),
            'intention': dict(主目的='表现缺席', 依据=['意']),
            'rhythm': dict(叙事='平稳', 表演='连续', 摄影='缓慢', 剪辑='停留', 信息='渐进', 声音='延续', 依据=['戏']),
            'information_control': dict(事项=[dict(事实=Q, 当事人='观众', 时点='扣盒悬停后', 策略='延迟揭示', 主项=True)], 依据=['意']),
        },
        '条件': [cond('共同约定','戏'), cond('一方离场','戏'), cond('前场参照','排'),
               cond('空位可见','排',机位='甲'), cond('可切回原构图','排',机位='甲'),
               cond('画外通路','排',机位='甲'), cond('后退通道','退甲','不具备',机位='甲')],
        '已核前提':['SEQ_011'], '技巧':['SEQ_011','MIX_007'], '锁定':['narrative'],
    }


def choice():
    return {
        '版本':'1.0', '请求编号':'虚构排演-装扣',
        '候选比较':[
            dict(用法=S, 判断='采用', 理由='立住分工再留一人，第四镜切回。', 依据=['戏','排'],
               原文摘录='先让观众知道两个人原本要一起做什么',
               所用步骤=[shot(1),shot(2),shot(3),shot(4,'切回'),shot(5)]),
            dict(用法=M, 判断='采用', 理由='手悬过通常的间隔再切，甲位不需后退。', 依据=['排','退甲'],
               原文摘录='让观众在视野展开后才确认被等待的位置仍然空着',
               用法摘录='看到留者抬眼望向画外，才直切原来的双人构图'),
            dict(用法=D, 判断='舍弃', 理由='甲位贴墙。', 依据=['退甲']),
        ],
        '导演采用稿':[
            beat('第一盒','师傅从左递过铁盒，小岚在红线轮对面接稳。','记住接手间隔。',S),
            beat('离开','小岚从画右出去，师傅还在摆扣子。','切近手部，不带原座位。',S),
            beat('等待','扣盒递向线轮旁，过了该有人接的一拍，师傅抬眼。','在手悬着时沿眼神切。',S,M),
            beat('重见','切回原构图。'+E+'，扣盒仍悬在师傅手里。','手腕高度接上。',S,M),
            beat('收回','师傅把同一盒扣子收回来自己装。','不重复递手声。',S),
        ],
        '信息核对':[dict(事实=Q, 策略='延迟揭示', 节拍='重见', 可辨依据=E)],
        '留待验证':['全部是虚构的文字排演。未做实拍或任何实测。'],
    }


def seq_only():
    c = choice()
    del c['候选比较'][1]
    for b in c['导演采用稿']:
        b['选用'] = [S]
    return c


def dropped(local=False):
    entry = cond('原支撑脱离','落',对象='扣盒',限定='第4镜切入时')
    d = dict(依据=[ref('落','第4镜切入时师傅已松手，扣盒离开原支撑，正在下坠。')])
    if local:
        d['逐镜'] = [dict(序列='SEQ_011',镜次=4,条件=[entry])]
    else:
        d['条件'] = [entry]
    return d


def brief(row):
    names = ('状态','待核','冲突','主目的命中','所用步骤')
    value = {k:row[k] for k in names if k in row}
    if '逐镜' in row:
        value['路径'] = [shot(i['镜次'],i['选用']) for i in row['逐镜']]
        value['镜4'] = next((i for i in row['逐镜'] if i['镜次']==4), None)
    return value


def rows(x):
    return {r['编号']+'@'+r['用法']:r for v in x.get('分层',{}).values()
            for a in v.values() if isinstance(a,list) for r in a}


def verdict(x):
    if '错误' in x:
        return x
    return {k:x[k] for k in ('核对结果','待导演核对','信息核对','核对范围') if k in x} | {
        '采用核验':{k:brief(v) for k,v in x.get('知识命中',{}).items()}}


def is_reject(result,*words):
    return result.get('退出码') == 2 and '错误' in result and any(t in result['错误'] for t in words)


def render(data):
    return json.dumps(data, ensure_ascii=False, indent=2)


class Trial:
    def __init__(self, root, entry, work):
        self.root = root
        self.work = work
        self.use_skill = bool(entry)
        self.entry = entry or (root/'导演意图索引'/'拍法.py')
        self.stack = []
        self.payloads = {}
        self.cases = []

    def load(self, obj):
        if obj not in self.payloads.values():
            self.payloads['单%02d.json'%(1+len(self.payloads))] = obj
        name = next(k for k,v in self.payloads.items() if obj==v)
        (self.work/name).write_text(render(obj),encoding='utf-8')
        return name

    def run(self,*args,request=None,base=None,adopt=None,pre=False):
        base_cmd = [sys.executable,'-B',str(self.entry)]
        if self.use_skill:
            base_cmd += ['--库',str(self.root)]
        args = list(args)
        if base is not None:
            args += ['--基于',self.load(base)]
        if request is not None:
            args += ['--预检' if pre else '--查询', '-']
        if adopt is not None:
            args += ['--核对采用',self.load(adopt)]
        env = dict(os.environ)
        env.pop('AI_DIRECTOR_TRACE',None)
        p = subprocess.run(base_cmd+args,cwd=self.work,capture_output=True,text=True,encoding='utf-8',
                           timeout=45,env=env,input=render(request) if request is not None else '')
        detail = dict(参数=args,退出码=p.returncode)
        if request is not None:
            detail['标准输入'] = self.load(request)
        self.stack.append(detail)
        if p.returncode:
            raw = (p.stderr or p.stdout or '无错误信息').splitlines()[0]
            try:
                err = json.loads(raw)['错误']
            except (ValueError,TypeError,KeyError):
                err = raw
            return dict(错误=err.replace(str(self.root),'导演武器库'),退出码=p.returncode)
        return json.loads(p.stdout)

    def note(self,title,expected,signal,ok,kind='疑似缺陷'):
        self.cases.append(dict(编号='逆%02d'%(1+len(self.cases)),项目=title,期望=expected,
                               结论='符合' if ok else kind,实测=signal,调用=self.stack))
        self.stack = []

    def checks(self):
        go, record = self.run,self.note
        # 取词与事实权限
        free=go('--找词','疏离','--数量','0')
        fixed=go('--找词','疏离','--维度','关系','--数量','0')
        x=go(request={'directorial_intent':{
           'emotion':{'人物':[dict(主体='师傅',感受='平静')], '观众':{'目标':'紧张'}},
           'relationship':{'人物':['小岚','师傅'],'检索词':'疏离'}}},pre=True)
        fields={z['维度'] for z in free['候选'] if z['标准词']=='疏离'}
        target={z['维度'] for z in fixed['候选']}
        take={k:x['维度'][k]['命中词'] for k in ('emotion','relationship')}
        record('疏离同形词与主体','找词区分关系和感受。限定关系后不串维，人物平静和观众紧张可同时填写。',
            dict(同形词=sorted(fields),限定后=sorted(target),预检=take,主体=x['主体取词']),
            {'relationship','emotion'}<=fields and target=={'relationship'} and
            set(take['emotion'])=={'平静','紧张'} and take['relationship']==['疏离'] and
            any(v.get('主体')=='师傅' and v['标准词']=='平静' for v in x['主体取词']))

        def view(who):
            return dict(依据=[ref('剧','值班员已看见快递到了，住客未看见。','剧情事实')],
                directorial_intent={'perspective':dict(依附人物='值班员',范围='限知'),
                'information_control':{'事项':[
                    dict(事实='快递到了',策略='观众领先',主项=True,时点='按铃前',当事人='观众与'+who,
                        落后方=who,知情人=['值班员'],依据=['剧']),
                    dict(事实='送件人身份',策略='身份保留',时点='本段结束前',当事人='观众')]}})
        yes=go(request=view('住客'),pre=True)
        no=go(request=view('值班员'),pre=True)
        record('限知人物与落后方','跟随已知情的值班员可领先住客，不能领先值班员自身。送件人身份另守。',
            dict(领先住客=yes['冲突'],领先本人=no['冲突'],策略=yes['维度']['information_control']),
            not yes['冲突'] and bool(no['冲突']) and
            {'观众领先','身份保留'}<=set(yes['维度']['information_control']['命中词']))

        x=go(request={'directorial_intent':{'rhythm':{'表演':'停顿'}}},base=scene())
        new=x['修订后检索单']
        expected=scene()
        expected['directorial_intent']['rhythm']['表演']='停顿'
        full=go(request=expected)
        record('仅改表演节奏','其余五条节奏保留。基于修订所得分层与完整新单一致。',
            dict(修订后=new['directorial_intent']['rhythm'],底单其他字段完整=new==expected,两路分层相同=x['分层']==full['分层']),
            new==expected and x['分层']==full['分层'])

        x=go(request=dict(五问=dict(观众已知='小岚一直在桌旁。')),base=scene())
        y=go(request=dict(directorial_intent=dict(narrative=dict(先后=['离去','交接']))),base=scene())
        record('锁定剧情与前情','局部修订不得改变观众已知和锁定的动作顺序。',dict(前情=x,顺序=y),
          all(is_reject(v,'锁定','冲突') for v in (x,y)))

        x=go(request=dict(范围=dict(序列='SEQ_011',镜次=4),禁用=['CAM_MOV_003']),base=scene())
        affected=[v for v in x['受影响镜次'] if v['序列']=='SEQ_011']
        result=rows(x)
        # 反向对照。甲位可退且有底声，最初使用默认拉远。只禁第4镜的退机，检查切回来时的衔接。
        base=scene()
        base['依据'][-1]=ref('退甲','甲位起点到终点的退机路线实测够用。','现场实测',机位='甲')
        base['条件'][-1]['状态']='具备'
        base['依据'].append(ref('底','原场底声一段。','音轨'))
        base['条件'].append(cond('环境底声','底'))
        y=go(request=dict(范围=dict(序列='SEQ_011',镜次=4),禁用=['CAM_MOV_002']),base=base)
        shift=[v for v in y['受影响镜次'] if v['序列']=='SEQ_011' and v['镜次']==4]
        current=rows(y)[S]
        record('局部禁用及替换后的衔接','只限第4镜。禁固定时组合不受牵连，禁退机后切回的接后不能仍指示停止拉远。',
            dict(禁固定=dict(受影响镜次=affected,序列=brief(result[S]),组合=brief(result[M])),
                 禁退机=dict(受影响镜次=shift,现场替换=current.get('现场替换'),状态=current['状态'])),
            [v['镜次'] for v in affected]==[4] and result[S]['状态']=='排除' and result[M]['状态'] in GOOD
            and current['状态'] in GOOD and len(shift)==1 and shift[0]['原']=='默认' and shift[0]['现']=='切回'
            and '停止拉远' not in str(shift[0].get('接后')))

        base=scene()
        base['技巧'].append('SEQ_003')
        base['取段']={'SEQ_011':[3,4],'SEQ_003':[1,2]}
        x=go(request=dict(取段={'SEQ_003':[1,2,3]}),base=base)
        taken=x['修订后检索单']['取段']
        path=[s['镜次'] for s in rows(x)[S]['逐镜']]
        record('只改另一套序列的取段','只提交 SEQ_003 的变化时，希望保留 SEQ_011 的 3、4 镜。',
            dict(修订后取段=taken,实际SEQ_011镜次=path),
            taken.get('SEQ_011')==[3,4] and path==[3,4], '合并约定待明确')

        # 冲突与更正。只把虚构的现场记录写入检索单，不接触任何图档。
        def remeasure(cam,correct):
            key='复量'+cam
            r=cond('后退通道',key,机位=cam)
            if correct:
                r.update(更正依据=['退甲'],更正理由=cam+'机位复量后有足够退路。')
            return dict(依据=[ref(key,cam+'位后方从起点到终点均可退机。','现场实测',机位=cam)],条件=[r])
        x=go(request=remeasure('甲',False),base=scene())
        y=go(request=remeasure('甲',True),base=scene())
        u,v=x['条件']['后退通道'],y['条件']['后退通道']
        record('同位测量的反证与明示更正','甲位新旧记录相反时保留冲突。具名更正后可改用甲位后退。',
            dict(无更正=u,明示更正=v,更正前=brief(rows(x)[D]),更正后=brief(rows(y)[D])),
            u['状态']=='冲突' and rows(x)[D]['状态']=='排除' and v['状态']=='具备' and rows(y)[D]['状态'] in GOOD)

        x=go(request=remeasure('乙',True),base=scene())
        u=x.get('条件',{}).get('后退通道',{})
        v=rows(x).get(D,{})
        record('跨机位更正','乙位的实测不可撤销甲位贴墙的同名记录。应拒绝该更正或保留甲位限制。',
            dict(回执=x if '错误' in x else u,默认拉远=brief(v)),
            is_reject(x,'更正','机位','方位') or (bool(u) and '被更正' not in u['记录'][0]
                 and (v.get('状态') not in GOOD or u.get('状态')!='具备')))

        def pan(same):
            w=scene()
            w['依据'].append(ref('摇','乙位能转向，能同时读手和原座位。' if same else '乙位能转向，未核落幅能否看到原座位。',机位='乙'))
            w['依据'].append(ref('托','扣盒始终由师傅托着。',机位='乙'))
            w['条件'] += [cond('转向视野','摇',机位='乙'),cond('一端仍托住','托',机位='乙')]
            if same:
                w['条件'].append(cond('空位可见','摇',机位='乙'))
            return w
        x=go(request=pan(False))
        y=go(request=pan(True))
        uncertain=pan(False)
        uncertain['条件'].append(dict(条件='空位可见',机位='乙',状态='待核'))
        z=go(request=uncertain)
        u,v=rows(x)[W],rows(y)[W]
        record('摇摄终点跨机位借证','甲位可见座位，只有乙位能摇。乙位落幅未证时沿桌摇开应待核。补乙位可见后可用。',
            dict(只有甲位空座=brief(u),补同位空座=brief(v),明写乙位待核=brief(rows(z)[W]),原证={k:x['条件'][k] for k in ('空位可见','转向视野','一端仍托住')}),
            u['状态'] not in GOOD and v['状态'] in GOOD and rows(z)[W]['状态'] not in GOOD)

        x=go(request=dropped(),base=scene())
        u,v=rows(x)[M],rows(x)[S]
        record('同一切点跨层核对','已登记第4镜切入时扣盒离手。组合和序列均不能采用悬手切回。',
            dict(组合=brief(u),序列=brief(v),受影响镜次=x['受影响镜次']),
            u['状态'] not in GOOD and (v['状态'] not in GOOD or
               not any(i['镜次']==4 and i['选用']=='切回' for i in v['逐镜'])))

        x=go(request=dropped(True),base=scene())
        y=go(request=dropped(True),base=scene(),adopt=seq_only())
        v=rows(x)[S]
        record('仅第4镜脱手并提交序列采用','单独限制第4镜后不应采用该镜悬手切回。允许保留全场单查的组合。',
            dict(局部限制=x['逐镜限制'],序列=brief(v),采用结果=verdict(y)),
            is_reject(y,'脱离','切回','步骤','排除','待核','采用') and
            (v['状态'] not in GOOD or not any(i['镜次']==4 and i['选用']=='切回' for i in v['逐镜'])))

        # 从私有脚本实际展开正文及镜次，不靠预制回归答卷。
        extras=['--精简'] if self.use_skill else []
        a=go('--展开',M,'--正文',*extras)
        b=go('--展开',S,'--镜次','4','--正文',*extras)
        c=go('--展开',S,'--镜次','5',*extras)
        d=go('--展开',M,'--镜次','4')
        m4,m5=b['本镜'],c['本镜']
        record('读正文与所属层、邻镜边界','仅第5镜出现原可选。第4镜的替换包含切回，组合不能传镜次。正文和所引摘录相符。',
            dict(第4镜原可选=m4.get('原可选'),第5镜原可选=m5.get('原可选'),第4镜替换=[i['键'] for i in m4['替换']],
                 组合传镜次=d,组合触发=a['选定用法']['触发'],切回声画=next((i['声画'] for i in m4['替换'] if i['键']=='切回'),None),
                 原文引用=[z['原文摘录'] for z in choice()['候选比较'][:2]]),
            '原可选' not in m4 and bool(m5.get('原可选')) and any(i['键']=='切回' for i in m4['替换'])
             and choice()['候选比较'][0]['原文摘录'] in b['原文'] and choice()['候选比较'][1]['原文摘录'] in a['原文']
             and is_reject(d,'镜次','序列'))

        x=go(request=scene(),adopt=choice())
        y=go(request=scene(),adopt=seq_only())
        record('采用正对照','完整引用、正确替换、声画落点一致。单独选序列也能核对。',
            dict(组合及序列=verdict(x),单独序列=verdict(y)),all(v.get('核对结果')=='引用和可用性相符' for v in (x,y)))

        c=choice()
        c['候选比较'][1]['原文摘录']=c['候选比较'][0]['原文摘录']
        x=go(request=scene(),adopt=c)
        record('把 L3 原文摘给 L2','拒绝把序列正文当作组合原件。',verdict(x),is_reject(x,'原件','原文','摘录'))

        other=go('--展开','MIX_007@留空',*extras)['选定用法']['触发']
        c=choice()
        c['候选比较'][1]['用法摘录']=other
        x=go(request=scene(),adopt=c)
        record('拿留空分支的触发句证明切回','拒绝同编号下来自另一个键的摘录。',dict(错摘=other,回执=verdict(x)),
           is_reject(x,'具体用法','摘录','分支'))

        c=choice()
        del c['候选比较'][1]['用法摘录']
        c['候选比较'][1]['原文摘录']='缓慢拉远把独处者和空位纳入同一画框'
        x=go(request=scene(),adopt=c)
        record('只引同卡默认段落','没有用法摘录时，观察能否区分同一原卡的拉远段落和采用的切回分支。',
           dict(原文摘录=c['候选比较'][1]['原文摘录'],回执=verdict(x)),
           is_reject(x,'用法','摘录','分支'), '可选字段的核对边界')

        c=choice()
        c['候选比较'][0]['所用步骤'][3:]=[shot(4),shot(5,'切回')]
        x=go(request=scene(),adopt=c)
        record('把第4镜的切回挪至第5镜','按原镜次核对，拒绝邻镜借用。',verdict(x),is_reject(x,'步骤','替换','镜次'))

        req=dict(scene(),取段={'SEQ_011':[3,4]})
        c=choice()
        x=go(request=req,adopt=c)
        c=choice()
        c['候选比较'][0]['所用步骤']=c['候选比较'][0]['所用步骤'][2:4]
        c['导演采用稿']=c['导演采用稿'][2:4]
        c['候选比较'][0]['理由']='已见分工和离场，只取悬手与重见空位。'
        y=go(request=req,adopt=c)
        record('只取 3、4 镜却沿用整套路径','整套步骤不能冒充片段。改为原第3、4镜后可用。',
            dict(整套旧稿=verdict(x),取段新稿=verdict(y)),is_reject(x,'步骤','取段') and y.get('核对结果')=='引用和可用性相符')

        c=choice()
        c['信息核对'][0]['节拍']='等待'
        x=go(request=scene(),adopt=c)
        record('把可辨原句登记在邻拍','等待这一拍没有空位原句，不能引用下一拍的句子。',verdict(x),is_reject(x,'可辨','节拍','声画'))

        c=choice()
        c['导演采用稿'][2]['声画']='从镜子里已能看到小岚那把椅子上没人。'+c['导演采用稿'][2]['声画']
        x=go(request=scene(),adopt=c)
        record('倒影提前泄露但所引原句仍正确','观察是否能凭自由文本发现倒影先于原句揭示。此项留给导演初看。',
           dict(提前的画面=c['导演采用稿'][2]['声画'],回执=verdict(x)),
           is_reject(x,'倒影','提前','泄露','可辨'), '自然语义需人工判断')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--库',type=Path,default=Path('导演武器库'))
    ap.add_argument('--入口',type=Path,help='显式指定 ai-director 的 scripts/武器库.py')
    ap.add_argument('--输出',type=Path,help='省略时以 JSON 写入标准输出')
    args=ap.parse_args()
    root=args.库.expanduser().resolve()
    if not (root/'导演意图索引'/'拍法.py').is_file():
        ap.error('--库 应指向含 导演意图索引/拍法.py 的库根目录')
    if args.入口:
        entry=args.入口.expanduser().resolve()
        if not entry.is_file():
            ap.error('--入口 文件不存在')
    else:
        entry=next((p for p in (root.parent/sub/'skills/ai-director/scripts/武器库.py'
                               for sub in ('.agents','.codex')) if p.is_file()),None)
    if args.输出 and root in args.输出.resolve().parents:
        ap.error('结果应放在武器库之外。')
    with tempfile.TemporaryDirectory(dir=Path.cwd(),prefix='逆查输入-') as work:
        t=Trial(root,entry,Path(work))
        t.checks()
    out=dict(说明='虚构排演，只检测文本和结构化接口。所有实测字样均为模拟填写，没有原图、实拍、真实勘察或客户素材。',
             入口='ai-director/scripts/武器库.py' if entry else '导演意图索引/拍法.py（独立库直连）',
             复跑说明='用 python3 -B 逆查.py --库 导演武器库 复跑。调用参数中的文件名指向输入表同名对象。标准输入对应短横线。',
             统计=dict(collections.Counter(c['结论'] for c in t.cases)),
             调用次数=sum(len(r['调用']) for r in t.cases),用例=t.cases,输入表=t.payloads)
    if args.输出:
        args.输出.write_text(render(out)+'\n',encoding='utf-8')
        print(render({'统计':out['统计'],'调用次数':out['调用次数'],'输出':str(args.输出)}))
    else:
        print(render(out))


if __name__=='__main__':
    main()
