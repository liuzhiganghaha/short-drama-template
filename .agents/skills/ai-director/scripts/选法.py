"""同场多角度检索。原句只触发查找，联想结果不改变已填事实或采用权限。"""
from collections import Counter, defaultdict
from copy import deepcopy
import re

# 顺序与 01–16 分库一致。问题给导演，短词只用于发现可能值得追问的地方。
DIRECTIONS = (
    ('景别','此时必须看清哪一处变化？','引导注意',r'细看|看清|瞥见|眼眶|指尖|举起'),
    ('机位','从哪一侧能读到双方的关系？','交谈站位',r'面对面|背对|侧身|对坐'),
    ('运镜','跟随谁，在哪个动作停下？','随人穿行',r'穿过|追上|追着|跟着|跑进'),
    ('镜头光学','远近关系会不会误导观众？','对照远近',r'远处|近处|远近|尽头'),
    ('焦点景深','焦点交给谁，何时才允许看清？','延后看清',r'模糊|看不清|逐渐清晰|才看清'),
    ('构图','同框的分界在哪里？','守住分界',r'门框|玻璃门|隔着|分隔|两侧'),
    ('视角','谁能亲眼看到这件事？','重排观看位置',r'望向|看向|回头|视线|目光'),
    ('场面调度','走位或交接怎样保持因果？','保持动作连续',r'递给|递出|接过|放下|转过|折回'),
    ('光影','光线何时让人或物显露？','明暗刻画',r'灯光|关灯|开灯|逆光|光线|影子|阴影|明暗'),
    ('色彩','颜色在前后是否有辨认价值？','色彩关联',r'灰蓝|鲜红|色彩|色调|[红蓝白黑金绿黄]色'),
    ('时间表现','哪个瞬间值得保留或压缩？','感受时间',r'片刻|良久|许久|半晌|久久|停顿'),
    ('剪辑','切在动作、声音还是反应上？','看清反应',r'愣住|低头|突然|一怔|笑了|停住'),
    ('转场','上一场留下的动作或声音能否接入下一场？','形声联想',r'转场|切到|下一场|画面转|门关上|关上门'),
    ('声音设计','谁听到什么，距离与方位怎么变？','改变听距',r'鞋跟声|脚步声|电话铃|响起|声音|听见|耳边|声响|敲门|耳语'),
    ('特殊摄影','常规拍法能否表达感知变化？','主观失衡',r'眩晕|天旋地转|失重|恍惚'),
    ('视觉叙事','哪个动作或物件可以代替解释？','视觉呼应',r'再次|又一次|照旧|仍然|继续|依然|又把'),
)
NAMES = [x[0] for x in DIRECTIONS]
GROUPS = NAMES + ['组合技巧','镜头序列']
BUDGET = {'一般':(2,4),'情绪':(4,6),'揭示':(5,8),'高潮':(6,10),'整场':(1,3)}
LEVELS = {'L2':'组合技巧','L3':'镜头序列'}


def direction(level, row):
    if level in LEVELS:
        return LEVELS[level]
    match = re.search(r'(?:^|/)(0[1-9]|1[0-6]) ',row.get('来源',''))
    return NAMES[int(match[1])-1] if match else '其他'


def hits(result):
    for level,group in result['分层'].items():
        for state,rows in group.items():
            if isinstance(rows,list):
                for row in rows:
                    if isinstance(row,dict) and '用法' in row:
                        yield row['编号']+'@'+row['用法'],state,level,row


# 日常探索只提出问题，不从自由文本推断现场已经核实。旧签收的 signals 保持可重放。
FEATURES = {
    '隔层':'玻璃门|玻璃窗|隔着玻璃|透明隔层',
    '局部可见':'看见|看到|睁着眼|晃了晃|可见细节|发信号|打手势|示意',
    '未觉察':'没发现|看不到|没(?:有)?看[见到]|没有发现|不知情|背对|未察觉|不知晓|没注意|没察觉',
    '不回头':'没回头|不回头|未回头|没有回头',
    '听见':'鞋跟声|脚步声|听出|听到|听见|听辨|画外声源',
    '距离变化':'折回|折返|走远|渐渐远|靠近|两步|远去',
    '等待':'等待|等了|等她|等他|停顿|停住|沉默',
    '应答':'应答|应我|回应|回答|叫你|嗯[。！]',
    '再次':'再次|第二次|又一次|再一次|两次|又叫|第三次',
    '落空':'落空|没有回应|没再|没应|没回答|无人回应|没有回答|没响',
    '递物':'递给|交给|递出|交接|接过|递到|递戒盒',
    '手部':'手指|手中|掌心|拇指|左手|右手|攥住|松开手',
    '遮挡':'挡住|遮住|人群|遮挡|挡在',
    '移动':'转身|转过|走进|穿过|追上|奔向|冲过|退后',
    '方向':'左侧|右侧|拐角|岔路|朝向|转向|身后|门口',
    '原声':'复听|原声|重放|回放|先前那句',
    '切换':'切回|切到|转场|另一边|画外|接回',
    '先听':'声先入|先听见|先听到|声音先到',
    '屏显':'海报|手机屏幕|屏幕亮|消息|屏显',
    '隐藏':'翻扣|翻过|藏起|掩住|藏住|遮住',
    '颜色':'灰蓝|黑色|白色|同色|颜色|鲜红',
    '信物':'戒盒|戒指|照片|手帕|钥匙|信物',
    '群体':'人群|众人|大家|几个人|多人在场',
    '反应':'看向|望向|愣住|停下|反应|抬头',
    '克制':'强忍|忍住|压住|若无其事|假装',
    '反光':'反光|倒影|反射面',
    '对话':'问道|说着|对话|叫道|低声',
}
NEGATIVE = {'未觉察','不回头','落空','先听'}
# 每行的事实同时成立才触发。相同目的只问一次。
IDEAS = (
    ('隔层 未觉察','守住分界','隔层两侧谁能看到信号，谁暂时看不到？'),
    ('隔层 局部可见','引导注意','同框时哪一处先能看清，是否需要切近？'),
    ('听见 不回头','听辨来源','不让人物转头，靠哪一次声响辨出来源？'),
    ('听见 距离变化','改变听距','哪两步建立距离，何时听出折返或真正走远？'),
    ('等待 应答 再次','让出回答时间','前几次回答如何建立最后一次等待的长度？'),
    ('等待 落空','表现无人回应','保留多长空白观众才知道这次没等到？'),
    ('递物 手部','稳住交接','谁先承重，哪一刻原持有人才能松手？'),
    ('递物 遮挡','交代交接','遮挡前后观众能确定物件到了谁手里吗？'),
    ('移动 方向','重新定位','转向后要保留哪一个固定地标？'),
    ('原声 切换','保持声场连续','哪段用原轨回贴，声音的距离跟随哪一场？'),
    ('先听 切换','先声后画','先给哪种声音，何时才允许确认来源？'),
    ('屏显 隐藏','隐藏内容','翻扣前哪些字该让观众辨认？'),
    ('颜色 信物','色彩关联','前后物件能否靠颜色辨别，是否提前泄露？'),
    ('群体 反应','反应扩散','谁先收到刺激，谁要晚半拍？'),
    ('克制 手部','看清克制变化','手上哪一个微小动作会泄露表情遮住的事？'),
    ('反光 隔层','辨认偏差','倒影会不会被误认成门后实物？'),
    ('对话 反应','观察倾听','听者听到哪个字才允许改变动作？'),
    ('再次 信物','视觉呼应','重见同一物件时，画面要保留哪个参照？'),
)


def opportunities(text, facts=(), *, slate=False):
    """按短段评估，不跨段拼凑事实。输入的已知线索只影响候选。"""
    found={}
    for key,pattern in FEATURES.items():
        for m in re.finditer(pattern,text):
            prefix=text[max(0,m.start()-6):m.start()]
            if key not in NEGATIVE and re.search(r'(?:没有|没|未|不|禁止|别|不要|不能|无需|并非)(?:再|曾|让|能|有|听到|听见|任何){0,2}$',prefix):
                continue
            found[key]=m[0]
            break
    for term in facts:
        if term in FEATURES:
            found[term]=term
    if '应答' in found and len(re.findall('嗯[。！]',text))>=2:
        found['再次']='多次应答'
    if slate and '递物' not in found:
        handoff=re.search(r'(?:放|交|递|塞)(?:到|进|在)[^，。！？\n]{0,10}(手心|掌心|手里|手中)',text)
        if handoff and not re.search(r'(没|未|不|别|禁止)[^，。！？\n]{0,12}$',text[:handoff.start()]):
            found['递物']=handoff[0]
            found['手部']=handoff[1]
    questions=[]
    for required,goal,question in IDEAS:
        keys=required.split()
        if all(k in found for k in keys):
            # 稳住交接的原卡含险些脱手。普通递物不能因为出现手部就新增险情。
            if slate and goal=='稳住交接' and not re.search('擦空|脱手|没接住|险些|滑落',text):
                goal='交代交接'
            if any(q['目的']==goal for q in questions):
                continue
            questions.append(dict(目的=goal,依据=[found[k] for k in keys],问题=question))
    return questions[:3]


def signals(text):
    found = {}
    cues=[(name,goal,pattern) for name,_,goal,pattern in DIRECTIONS]
    cues.extend([('声音设计','保持声场连续',r'切菜|砧板|电视|水龙头|风扇|雨声|钟摆'),
                 ('声音设计','听辨来源',r'电话|铃声|门铃|对讲机'),
                 ('光影','明暗刻画',r'窗边|门缝|窗帘|背光|路灯|烛光'),
                 ('场面调度','看清克制变化',r'强忍|忍住|攥紧|松开手'),
                 ('转场','先声后画',r'声先入|先听见|声音先到')])
    for name,goal,pattern in cues:
        if name in found:
            continue
        for match in re.finditer(pattern,text):
            # 仅抑制紧邻的常见否定，不推断主语、意图或实景条件。
            if not re.search(r'没有|没|不曾|不|未|禁止|不要|不能|并非|别|无需',text[max(0,match.start()-3):match.start()]):
                found[name]=(goal,match[0])
                break
    return found


def explore(q,beat,focus,info,call):
    # 不改主查询，不越过指定卡、指定片段、全匹配及层级限制。
    if q.get('技巧') or q.get('取段') or q.get('全匹配'):
        return []
    clues=signals(beat['原戏'])
    known=set(info['维度']['intention']['命中词'])
    result=[]
    for name in sorted(clues,key=lambda x:x not in focus):
        goal,phrase=clues[name]
        if goal in known:
            continue
        known.add(goal)
        probe=deepcopy(q)
        probe['请求编号']+='-联想-'+name
        slot=probe['directorial_intent']['intention']
        prior=slot.get('次目的',[])
        slot['次目的']=(prior if isinstance(prior,list) else [prior])+[goal]
        response=call(['--查询','-','--精简','--数量','0'],probe)
        ideas=[]
        for key,state,level,row in hits(response):
            if state=='排除' or not any(m['维度']=='intention' and m['词']==goal
                                        and m['方式'] not in ('仅辅助','上位')
                                        and not m['方式'].startswith('关联至') for m in row['命中']):
                continue
            ideas.append(dict(用法=key,方向=direction(level,row),做法=row['做法'],状态=state))
        ideas.sort(key=lambda v:(v['方向']!=name,v['状态']=='待核'))
        result.append(dict(方向=name,触发原句=phrase,试查目的=goal,
                           冲突=response.get('冲突',[]),线索=ideas))
    return result


def select(found,grade,focus):
    """先保可用性与直接性，在同档内覆盖不同方向和卡号，保持确定次序。"""
    lower,upper=BUDGET[grade]
    pool=[k for k,v in found.items() if v['状态']!='排除']
    # 全部排除时保留最相关的一个反例，绝不作为可用方案。
    if not pool:
        return sorted(found,key=lambda k:(not found[k]['主目的命中'],-(found[k]['得分'] or 0),k))[:1]
    directions={found[k]['方向'] for k in pool}
    target=min(upper,max(lower,len(directions)))
    chosen=[]
    seen=set()
    cards=set()
    layers=set()
    def rank(k):
        v=found[k]
        group=v['方向']
        return (v['状态']=='待核',not v['主目的命中'],v['层'] in layers,group in seen,
                group not in focus,k.partition('@')[0] in cards,-(v['得分'] or 0),k)
    while pool and len(chosen)<target:
        key=min(pool,key=rank)
        pool.remove(key)
        chosen.append(key)
        layers.add(found[key]['层'])
        seen.add(found[key]['方向'])
        cards.add(key.partition('@')[0])
    return chosen


def discover(q,beat,focus,info,call,found):
    seen=set(found)
    rows=explore(q,beat,focus,info,call)
    for row in rows:
        if row['冲突']:
            row['线索']=[]
            continue
        unique=[]
        for idea in row['线索']:
            if idea['用法'] not in seen:
                unique.append(idea)
        row['线索']=unique[:2]
        seen.update(x['用法'] for x in row['线索'])
    return rows


def overview(source,focus,records):
    counts=Counter()
    ideas=Counter()
    for record in records:
        counts.update(v['方向'] for v in record['候选'].values() if v['状态']!='排除')
        for item in record.get('联想',[]):
            ideas.update(x['方向'] for x in item['线索'])
    cues=signals(source)
    return [dict(方向=name,问题=question,原文线索=cues.get(name,(None,None))[1],
                 建议='重点检索' if name in focus else '辅助检索' if name in cues or counts[name] or ideas[name] else '无需展开',
                 未排除用法次数=counts[name],联想线索数=ideas[name])
            for name,question,_,_ in DIRECTIONS]


def present(row,record,book):
    """每卡正文只向本轮阅读者输出一次。每拍的证据文件仍保存全部实读内容。"""
    if '建议精读' in record:
        row['建议精读']=record['建议精读']
    row['联想']=record.get('联想',[])
    row['候选索引']={k:[v['方向'],v['状态'],v['做法']] for k,v in record['候选'].items()}
    for key,detail in row['正文'].items():
        code=key.partition('@')[0]
        if code in book and book[code]!=detail['原文']:
            raise ValueError(code+' 正文在检索期间变化，须重查')
        book[code]=detail['原文']
        row['正文'][key]={k:v for k,v in detail.items() if k!='原文'}
        row['正文'][key]['原文见']=code
    row.pop('可选用法',None)


def statistics(records):
    totals={name:dict(命中=0,排除=0,精读=0,采用=0,舍弃=0) for name in GROUPS}
    cards=defaultdict(Counter)
    for record,choices in records:
        for key,v in record['候选'].items():
            bucket=totals.setdefault(v['方向'],dict(命中=0,排除=0,精读=0,采用=0,舍弃=0))
            actions={'命中'}
            if v['状态']=='排除':
                actions.add('排除')
            if key in record['正文']:
                actions.add('精读')
            actions.update(x['判断'] for x in choices if x['用法']==key)
            for action in sorted(actions):
                bucket[action]+=1
                cards[key.partition('@')[0]][action]+=1
    return dict(分库=totals,卡片=dict(cards))


def history(scenes):
    """从逐场核对结果累计。重复只提醒复核，允许刻意呼应。"""
    past=defaultdict(list)
    totals=defaultdict(Counter)
    cards=defaultdict(Counter)
    repeats=[]
    for scene in scenes:
        if scene.get('错误'):
            continue
        for key,count in scene.get('统计',{}).get('分库',{}).items():
            totals[key].update(count)
        for key,count in scene.get('统计',{}).get('卡片',{}).items():
            cards[key].update(count)
        for beat in scene['节拍']:
            keys={x['用法'].partition('@')[0] for x in beat.get('比较',[]) if x['判断']=='采用'}
            keys-={'直拍','专业资料'}
            keys.update(group+'·'+label.strip() for group,label in beat.get('拍法记录',{}).items())
            for key in sorted(keys):
                if past[key]:
                    repeats.append(dict(技巧=key,上次=past[key][-1],本次=[scene['场'],beat['编号']],
                                        呼应理由=beat.get('呼应理由') or '请检查重复是否有必要'))
                past[key].append([scene['场'],beat['编号']])
    return dict(分库=dict(totals),卡片=dict(cards),已用拍法=dict(past),重复提醒=repeats,
                未命中方向=[k for k,v in totals.items() if not v['命中']])


def inventory(reports):
    """以签收报告为统计范围，未命中只供检查标引和题材。"""
    import json
    import os
    from 武器库 import locate
    data=history(reports)
    data['场次']=[x['场'] for x in reports]
    root=locate(os.environ.get('AI_DIRECTOR_LIBRARY'))
    index=root/'导演意图索引/决策索引.json' if root else None
    if index and index.is_file():
        cards=json.loads(index.read_text(encoding='utf8'))['卡']
        data['未命中卡']=[code for code in cards if code not in data['卡片']]
        data['出现但未精读']=[k for k,v in data['卡片'].items() if not v.get('精读')]
    else:
        data['说明']='缺少现行索引，未计算未命中卡。'
    return data


def check_reports(reports):
    seen=set()
    for item in reports:
        if not (isinstance(item,dict) and item.get('动作')=='签收'
                and item.get('结论') in ('通过','降级交付') and item.get('错误')==[]
                and isinstance(item.get('场'),str) and isinstance(item.get('节拍'),list)
                and item.get('节拍')):
            raise ValueError('前场须使用已签收报告')
        if item['场'] in seen:
            raise ValueError('前场不可重复')
        seen.add(item['场'])
    return seen


if __name__=='__main__':
    import argparse
    import json
    from pathlib import Path
    cli=argparse.ArgumentParser(description='按播放顺序汇总已签收的场次，仅作拍法复查，不代签。')
    cli.add_argument('报告',nargs='+',type=Path)
    args=cli.parse_args()
    try:
        reports=[json.loads(p.read_text(encoding='utf-8-sig')) for p in args.报告]
        check_reports(reports)
        if not all('统计' in r for r in reports):
            raise ValueError('盘点须使用含统计的新版签收报告')
        print(json.dumps(inventory(reports),ensure_ascii=False,indent=2))
    except (OSError,KeyError,TypeError,AttributeError,ValueError) as exc:
        cli.error(str(exc))
