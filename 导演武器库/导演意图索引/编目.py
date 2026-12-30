"""只在维护时读全部原件。日常按编号取正文，用轻量目录查依赖。"""
import json
import math
import hashlib
from collections import Counter
from pathlib import Path
from runpy import run_path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = HERE / '决策资料'
CACHE = HERE / '决策索引.json'
DIMS = dict(emotion='情绪', narrative='剧情事件', psychology='心理状态', relationship='人物关系',
            intention='叙事目的', rhythm='节奏', style='视觉风格', scene='场景类型',
            emotional_arc='情绪变化', information_control='信息控制', perspective='叙事视角',
            spatial_relationship='空间关系')
LABELS = {v:k for k,v in DIMS.items()}
LABELS.update(导演意图='intention',导演目的='intention',叙事='narrative', 心理='psychology', 关系='relationship', 风格='style', 场景='scene',
              情绪曲线='emotional_arc', **{k:k for k in DIMS})
REL = dict(compatible_with='推荐组合', enhances='增强', alternative_to='替代', requires='依赖',
           conflicts_with='冲突', precedes='先后', contains='包含', caution_with='慎用')
FILES = ('坐标','条件','旧词分流','同形词','关系','边界','附加用法','单项','组合','序列','镜内取用','用法校正','适用边界','段内用法')


def need(ok, why):
    if not ok:
        raise ValueError(why)


def technique_deps(card_id,cards,rules):
    required=set(cards[card_id]['依赖'])
    if card_id in rules['条件辨析']:
        v=rules['条件辨析'][card_id]
        required.discard(v['原'])
        required.add(v['现'])
    if card_id=='TIME_001':
        required.add('慢放素材')
    return required


def unique(pairs):
    result = {}
    for k,v in pairs:
        need(k not in result, '重复键 '+k)
        result[k] = v
    return result


def loads(raw):
    def invalid(value):
        raise ValueError('非法数值 '+value)
    def finite(text):
        result=float(text)
        if not math.isfinite(result):
            invalid(text)
        return result
    try:
        parsed=json.loads(raw,object_pairs_hook=unique,parse_constant=invalid,parse_float=finite)
        # 即使 JSON 解析器能读，后面的证据与限制还需按层遍历。仅接受可安全处理的结构。
        def walk(node,depth=0):
            need(depth<=64,'JSON 嵌套过深，拆成较小的检索单')
            if isinstance(node,(list,dict)):
                for child in node.values() if isinstance(node,dict) else node:
                    walk(child,depth+1)
        walk(parsed)
        return parsed
    except RecursionError:
        raise ValueError('JSON 嵌套过深，请拆分检索单') from None


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read(name):
    return loads((DATA / (name+'.json')).read_text(encoding='utf-8'))


def words(xs, label):
    need(isinstance(xs,list) and all(isinstance(v,str) and v.strip() for v in xs)
         and len(xs)==len(set(xs)),label+' 应为不重复的文本数组')
    return xs


def filled(x, keys, label):
    for k in keys.split():
        need(isinstance(x.get(k),str) and x[k].strip(), label+' 缺少 '+k)


def validate(data, cards, pilot):
    ids = {n:{k for k,v in cards.items() if v['层']==n} for n in ['L1','L2','L3']}
    atoms, mixes, seq = (data[k] for k in ('单项','组合','序列'))
    cond = data['条件']
    old = {k for k,v in cond.items() if v['来源']=='原库'}
    need({w for v in cards.values() for w in v['依赖']}==old,'原库条件覆盖不一致')
    for k,v in cond.items():
        filled(v,'分组 取证 来源',k)
    for src,layer in zip([atoms,mixes,seq],ids):
        need(set(src)<=ids[layer] and (pilot or set(src)==ids[layer]), layer+' 增补不完整或有未知号')
    def uses(x,k):
        need(set(words(x.get('替代另需',[]),k))<=cond.keys(),k+' 替代另需未登记')
        clash=x.get('相斥条件',{})
        need(isinstance(clash,dict) and clash.keys()<=cond.keys() and all(
            isinstance(reason,str) and reason.strip() for reason in clash.values()),k+' 相斥条件不完整')
        req = words(x['条件'],k)
        need(not set(req)&clash.keys(),k+' 必须与相斥条件重复')
        need(set(req)<=cond.keys(),k+' 条件未登记 '+str(set(req)-cond.keys()))
        if '手段' in x:
            a,b = (words(x.get(h,[]),k) for h in ('手段','可选'))
            need(a and set(a+b)<=ids['L1'] and set(a).isdisjoint(b),k+' 手段引用错误')
            filled(x,'键 前提 触发 声画 代价',k)
    for k,x in atoms.items():
        filled(x,'目标 前提 触发 声画 失效 代价',k)
        need(x['替代'] in ids['L1']-{k},k+' 替代错误')
        uses(x,k)
    for k,x in mixes.items():
        filled(x,'定位 判断 保住',k)
        need(x['定位'] in '独立协同 情境分支 搭配关系 参数预设 序列片段 案例'.split(),k+' 定位错误')
        need(set(x['组件'])==set(cards[k]['组件']),k+' 原组件丢失')
        for role,why in x['组件'].values():
            need(role in ('必选','推荐','可选') and why.strip(), k+' 未做移除判断')
        keys = words([r['键'] for r in x['用法']],k)
        need(keys and keys[0]=='默认',k+' 首项应对应默认')
        for r in x['用法']:
            uses(r,k)
            filled(r,'名称 揭示 失效',k)
            for token in words(r.get('须明示',[]),k):
                d,_,t=token.partition('=')
                need(t in data['坐标'].get(d,{}),k+' 须明示的目的或权限不存在 '+token)
            need('可选' in r,k+' 可选须显式声明')
    for k,x in seq.items():
        filled(x,'核心 退出 选项边界',k)
        n = len(cards[k]['镜序'])
        need(len(x['步骤'])==n,k+' 镜次数不符')
        for row in x['步骤']:
            filled(row,'状态 信息 表演与声音',k)
            uses(dict(相斥条件=row.get('相斥条件',{}),条件=row.get('另需',[])),k)
            for field in ('另需','可选另需','默认另需'):
                need(set(words(row.get(field,[]),k))<=cond.keys(),k+' 未注册条件')
            for field in ('只取','可选牵连'):
                if field in row:
                    filled(row,field,k)
        words([str(r['镜次'])+'@'+r['键'] for r in x['替换']],k)
        for r in x['替换']:
            need(type(r['镜次']) is int and 1<=r['镜次']<=n,k+' 镜次越界')
            uses(r,k)
            filled(r,'衔接',k)
    for k,branches in data['附加用法'].items():
        need(k in ids['L1'],k+' 附加用法指向无效卡')
        words(['单项']+[x['键'] for x in branches],k)
        for row in branches:
            filled(row,'名称 键 前提 触发 声画 揭示 失效 替代 代价',k)
            need(row['替代'] in ids['L1']-{k},k+' 附加替代无效')
            uses(row,k)
    def real(target):
        k,sep,name=target.partition('@')
        if not sep:
            return k in cards
        if k in ids['L1']:
            return name in ['单项']+[b['键'] for b in data['附加用法'].get(k,[])]
        return k in mixes and name in [b['键'] for b in mixes[k]['用法']] or k in seq and name=='镜序'
    need(set(data['镜内取用'])==set(seq),'逐镜组合绑定缺失')
    for k,links in data['镜内取用'].items():
        expected={(str(i),'原镜'):code for i,row in enumerate(cards[k]['镜序'],1) for code in row if code in mixes}
        expected[str(cards[k]['可选镜']),'另选']=cards[k]['可选号']
        need({(n,kind) for n,r in links.items() for kind in r}==expected.keys(),k+' 未逐镜逐项绑定')
        for n,r in links.items():
            for kind,ref in r.items():
                m,sep,u=ref['分支'].partition('@')
                need(m==expected[n,kind] and sep and real(ref['分支']),k+' 绑定用法错误 '+n)
                b=next(t for t in mixes[m]['用法'] if t['键']==u)
                need(set(words(ref.get('本镜必用',[]),k))<=set(b['可选']),k+' 组合中没有此可选项')
                for fact,basis in ref.get('剧情前提可证',{}).items():
                    need(fact in b['条件'] and cond[fact]['分组']=='剧情与前后镜' and basis and
                         basis in (ROOT/cards[k]['路径']).read_text(encoding='utf8'),k+' 不能从本序列已核剧情前提确认 '+fact)
                if '免核' in ref:
                    filled(ref,'仅借',k)
                    need(set(words(ref['免核'],k))<=set(b['条件']),k+' 不能免除原技术硬条件')
    for k,overrides in data['用法校正'].items():
        need('@' in k and real(k),k+' 词义调整键未指向用法')
        filled(overrides,'判断',k)
        for d,reason in overrides.get('分维判断',{}).items():
            need(d in cards[k.split('@')[0]]['标签'] and isinstance(reason,str) and reason.strip(),
                 k+' 分维判断需用原八维及具体理由')
        for token in words(overrides.get('仅辅助',[]),k):
            dim,term=token.split('=',1)
            in_source=term in cards[k.split('@')[0]]['标签'][dim]
            need((in_source and token not in overrides['撤'] or token in overrides['补']) and
                 dim in overrides.get('分维判断',{}),k+' 辅助词必须有命中与本维判据 '+token)
        for action in ('撤','补'):
            for token in words(overrides[action],k):
                dim,word=token.split('=',1)
                existed=word in cards[k.split('@')[0]]['标签'][dim]
                need(existed==(action=='撤'),k+' 词义调整前提错误 '+token)
    for k,v in data['边界']['条件辨析'].items():
        filled(v,'原 现 依据',k)
        need(v['原'] in cards[k]['依赖'] and v['现'] in cond,k+' 条件辨析失效')
    for k,steps in data['边界']['逐镜'].items():
        for n,cs in steps.items():
            need(1<=int(n)<=len(cards[k]['镜序']) and set(cs)<=cond.keys(),k+' 逐镜约束错误')
    for d,t,keys,why in data['边界']['互斥']:
        need(d in DIMS and t and why and all(real(k) for k in keys.split()),t+' 互斥键错误')
    need(set(data['坐标'])==set(list(DIMS)[-3:]+['intention']),'新增维度不全')
    for dim,entries in data['坐标'].items():
        seen=set()
        for tag,x in entries.items():
            filled(x,'判据 策略 反例',tag)
            names=words([tag]+x['别称'],tag)
            need(seen.isdisjoint(names),dim+' 同名碰撞 '+tag)
            seen.update(names)
            need(set(words(x['关联'],tag))<=entries.keys()-{tag},tag+' 错误关联')
            for target in words(x['指向'],tag):
                k,sep,variant=target.partition('@')
                need(real(target),tag+' 无效指向 '+target)
    for key,row in data['适用边界'].items():
        need('@' in key and real(key),key+' 适用边界未绑定')
        filled(row,'辨析',key)
        for field in words(row['仅辅助'],key):
            d,t=field.split('=',1)
            if d in data['坐标']:
                need(key in data['坐标'][d][t]['指向'],key+' 仅辅助缺指向 '+field)
            else:
                code=key.split('@')[0]
                adj=data['用法校正'].get(key,{})
                need((field in adj.get('补',[]) or t in cards[code]['标签'].get(d,[]) and field not in adj.get('撤',[]))
                     and field not in adj.get('仅辅助',[]) and field in row.get('转为直达',{}),
                     key+' 原词须有标引且只能在一个位置标为条件直达 '+field)
        for field,required in row.get('转为直达',{}).items():
            need(field in row['仅辅助'] and set(words(required,key))<=cond.keys(),key+' 直达前提错误')
    clashes={frozenset((a,b)) for a,rel,b,*_ in data['关系'] if rel=='conflicts_with'}
    for x in data['边界']['同机限制']:
        filled(x,'起点 范围 成立 反例 代价 依据','同机限制')
        a=x['起点']
        need(a in ids['L1'],'只可限定单项 '+a)
        for b in words(x['其他'],'同机限制'):
            need(b in ids['L1']-{a} and frozenset((a,b)) not in clashes,'同机限制重复或越级 '+a+' '+b)
            clashes.add(frozenset((a,b)))
    need(set(row[1] for row in data['关系'])==REL.keys(),'关系类型不全')
    for a,r,b,*context in data['关系']:
        need(a in cards and b in (cond if r=='requires' else cards) and a!=b,'关系错误 '+a+' '+b)
        if r=='contains':
            need(b in cards[a].get('组件',[]),a+' 误录组件 '+b)
        need(len(context)==5 and all(s.strip() for s in context),a+' 缺少范围、条件、反例、代价或依据')


def compile_catalog(pilot=False):
    import 检索 as original
    db=original.load()
    original.validate(*db)
    src,paths,levels,sup=db
    atomic=run_path(str(ROOT/'原子技巧标准/原子技巧.py'))
    need(list(DIMS)==atomic['INTENT'],'与 Phase02 预留键不一致')
    rows=atomic['build'](db)[0]
    data={n:read(n) for n in FILES}
    cards={}
    for k,x in sorted(src.items()):
        v=sup[k]
        p=paths[k]
        item=cards[k]=dict(名=x['name'],层='L'+str(levels[k]),路径=p.as_posix(),摘要=digest(ROOT/p),
                           别称=v['aliases'],旧号=v['legacy'],标签=x['tags'],依赖=v['requires'])
        if levels[k]==1:
            item.update(粒度=rows[k]['granularity'],搭配=x['relations']['compatible'],
                        替代=x['relations']['alternatives'],库=p.parts[0][:2])
        else:
            item.update(案例=x['case'].as_posix(),案例摘要=digest(ROOT/x['case']))
            if levels[k]==2:
                item.update(组件=x['components'])
            else:
                item.update(镜序=[r['techniques'] for r in x['shots']],可选镜=x['swap'],可选号=x['option'])
    validate(data,cards,pilot)
    vocab={d:{} for d in original.DIMS}
    for (d,tag),(group,meaning,syn,links) in src.vocab.entries.items():
        vocab[d][tag]=dict(组=group,判据=meaning,别称=syn,关联=[a+'='+b for a,b in links])
    need(set(vocab['narrative'])==set(data['旧词分流']),'叙事词分流不完整')
    need(all(len(words(v,k))==3 for k,v in data['旧词分流'].items()),'分流缺去向、判据或反例')
    for d,t,keys,why in data['边界']['互斥']:
        need(t in {**vocab,**data['坐标']}[d],t+' 未登记互斥词')
    for name,rule in data['用法校正'].items():
        for token in rule['补']:
            dim,value=token.split('=',1)
            need(value in vocab[dim],name+' 补词未登记 '+token)
    from 段内用法 import validate_slots
    validate_slots(data,cards)
    for k,items in data['边界']['段内'].items():
        for tag,step in items.items():
            need(tag in data['坐标']['information_control'] and 1<=step<=len(cards[k]['镜序']),k+' 信息时点错误')
    all_words={**vocab,**data['坐标']}
    # 早期粗落点仅作历史资料。现行取段以 validate_slots 核对的最少镜组为准。
    past=data['边界'].get('落点',{})
    need(set(past)|set(data['边界']['片段'])<=data['序列'].keys(),'历史落点或片段指向未知序列')
    for k in data['序列']:
        markers=past.get(k,{})
        n=len(cards[k]['镜序'])
        for token,steps in markers.items():
            d,t=token.split('=',1)
            need(t in all_words[d] and steps and steps==sorted(set(steps)) and 1<=steps[0]<=steps[-1]<=n,k+' 目的落点错误 '+token)
        for rule in data['边界']['片段'].get(k,[]):
            need(1<=rule.get('截止',n)<=n and all(1<=i<=n for i in rule.get('须含',[])),k+' 片段越界')
            for token in rule['增加']:
                d,t=token.split('=',1)
                need(t in all_words[d],k+' 片段词未登记 '+token)
    duplicates=Counter(t for table in all_words.values() for t in table)
    need({t for t,n in duplicates.items() if n>1}==set(data['同形词'])|set(data['边界']['新增同形']),'十二维同形词辨析不完整')
    for a,b in data['边界']['相反变化']:
        need(a!=b and {a,b}<=vocab['emotional_arc'].keys(),a+' 变化未登记')
    repeated=Counter(t for table in vocab.values() for t in table)
    need({t for t,n in repeated.items() if n>1}==data['同形词'].keys(),'同名词辨析缺失或过期')
    counts=Counter(item['层'] for item in cards.values())
    counts.update(词条=len(src.vocab.entries),同义表达=sum(len(x[2]) for x in src.vocab.entries.values()),
                  新增词=sum(map(len,data['坐标'].values())),条件=len(data['条件']),
                  步骤=sum(len(v.get('镜序',[])) for v in cards.values()),
                  组件=sum(len(v.get('组件',[])) for v in cards.values()),
                  搭配=sum(len(v.get('搭配',[])) for v in cards.values()),
                  替代=sum(len(v.get('替代',[])) for v in cards.values()),
                  案例=sum('案例' in v for v in cards.values()),单项用法=len(data['单项'])+sum(map(len,data['附加用法'].values())),
                  组合分支=sum(len(v['用法']) for v in data['组合'].values()),
                  序列替换=sum(len(v['替换']) for v in data['序列'].values()),
                  新增同义表达=sum(len(row['别称']) for table in data['坐标'].values() for row in table.values()),
                  具体关系=len(data['关系']),同机规则涉及配对=sum(len(q['其他']) for q in data['边界']['同机限制']),镜序词位=sum(len(s['词位']) for s in data['段内用法'].values()),
                  替换失效规则=sum(len(s.get('替换失效',{})) for s in data['段内用法'].values()),分支校正=len(data['用法校正']),
                  仅辅助=sum(len(row['仅辅助']) for row in data['适用边界'].values()),
                  八维辅助=sum(len(row.get('仅辅助',[])) for row in data['用法校正'].values()),
                  分维判断=sum(len(row.get('分维判断',{})) for row in data['用法校正'].values()))
    return dict(版本=1,统计=dict(counts),资料={n:digest(DATA/(n+'.json')) for n in FILES},旧词=vocab,卡=cards)


def maintain(write=False,pilot=False):
    index=compile_catalog(pilot)
    if write:
        CACHE.write_text(json.dumps(index,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
    need(loads(CACHE.read_text(encoding='utf-8'))==index,'索引过期，请核实源资料后 --重建')
    from 速查 import check
    check(index,write)
    return index['统计']
