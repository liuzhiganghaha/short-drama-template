"""按已选镜次核对能否表达某个词。组合内须同时保留，组合间可择一。"""
from 编目 import filled,need,words


def active(token,shots,slots):
    return any(set(group)<=shots for group in slots.get(token,[]))


def direct(data,cards,code):
    key=code+'@镜序'
    values={d+'='+t for d,v in cards[code]['标签'].items() for t in v}
    correction=data['用法校正'].get(key,{})
    values-=set(correction.get('撤',[]))
    values.update(correction.get('补',[]))
    for d,table in data['坐标'].items():
        for term,row in table.items():
            if code in row['指向'] or key in row['指向']:
                values.add(d+'='+term)
    values-=set(correction.get('仅辅助',[]))
    values-=set(data['适用边界'].get(key,{}).get('仅辅助',[]))
    return values


def validate_slots(data,cards):
    slots=data['段内用法']
    need(set(slots)==set(data['序列']),'段内用法须覆盖现有序列')
    for code,entry in slots.items():
        filled(entry,'理由',code)
        words(entry['局限'],code)
        positions=entry['词位']
        n=len(cards[code]['镜序'])
        expected=direct(data,cards,code)
        need(isinstance(positions,dict) and positions.keys()==expected,
             code+' 段内用法与直达标引不一致 '+str(sorted(set(positions)^expected)))
        for token,groups in positions.items():
            need(isinstance(groups,list) and groups,code+' 未标取段 '+token)
            for group in groups:
                need(isinstance(group,list) and group and all(type(i) is int and 1<=i<=n for i in group)
                     and group==sorted(set(group)),code+' 最小镜次组有误 '+token)
                need(sum(set(a)<=set(group) for a in groups)==1,code+' 最小镜次组重复或有冗余 '+token)
                d,term=token.split('=',1)
                if d=='information_control':
                    point=data['边界']['段内'].get(code,{}).get(term)
                    need(not point or point in group,code+' 取段错开原揭示时点 '+term)
        paths={str(v['镜次'])+'@'+v['键'] for v in data['序列'][code]['替换']}
        for path,item in entry.get('替换失效',{}).items():
            need(path in paths,code+' 替换路径未登记 '+path)
            filled(item,'原因',code)
            lost=words(item.get('词',[]),code)
            need(lost and set(lost)<=positions.keys(),code+' 替换限制用词错误 '+path)


def filter_tags(data,code,labels,take):
    """完整序列保留原辅助词。截取时只保留可在段内落实的直接词和片段特有的任务。"""
    shots=set(take)
    v=data['段内用法'][code]
    if len(shots)<len(data['序列'][code]['步骤']):
        labels={pair for pair in labels if active('='.join(pair),shots,v['词位'])}
    for t,n in data['边界']['段内'].get(code,{}).items():
        if n not in shots:
            for d in ('information_control','narrative'):
                labels.discard((d,t))
    for rule in data['边界']['片段'].get(code,[]):
        if set(rule.get('须含',[]))<=shots and (not rule.get('截止') or max(shots)<=rule['截止']):
            for token in rule.get('增加',[]):
                labels.add(tuple(token.split('=',1)))
    return labels


def describe(entry,shots,wanted=None):
    slots=entry['词位']
    seen=set(shots)
    potential=sorted(slots) if wanted is None else sorted(wanted&slots.keys())
    keep={}
    missing={}
    for t in potential:
        groups=[group for group in slots[t] if set(group)<=seen]
        if groups:
            keep[t]=groups
        else:
            missing[t]=slots[t]
    return dict(取段=sorted(shots),所取可承接=keep,当前不足及可选的完整镜组=missing,
                说明=entry['理由'],局限=entry['局限'])


def guard_route(form,entry,variant,checks):
    key=str(variant['镜次'])+'@'+variant['键']
    lost=entry.get('替换失效',{}).get(key)
    if not lost:
        return
    checks['改法舍去']=lost
    asked=set(lost['词'])&{'='.join(p) for p in getattr(form,'intent_terms',set())}
    for token in sorted(asked):
        d,t=token.split('=',1)
        meta=form.terms[d,t]
        # 多路节奏描述可相互独立。保留叙事任务，不能继续给已经取消的执行方式计分。
        if (d!='rhythm' or meta['来源'] in ('显式','事实') or form.raw.get('全匹配')
                or d in form.raw.get('锁定',[])):
            checks['冲突'].append('替换后不能保证 '+token+'。'+lost['原因'])
        else:
            checks.setdefault('取舍',[]).append(token+' 为节奏描述。'+lost['原因']+'若必须保留，请在检索词中明示。')

