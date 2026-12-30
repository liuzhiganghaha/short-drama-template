"""可选的局部采用稿审核。核引用、当前状态和时点，不替代导演初看。"""
import hashlib
import json
from 编目 import need, filled, words


def fields(item,allow,label):
    need(isinstance(item,dict) and not set(item)-set(allow.split()),label+' 缺少对象或含未知字段')


def audit(lib,raw,choice):
    fields(choice,'版本 请求编号 候选比较 导演采用稿 信息核对 留待验证','采用单')
    need(isinstance(choice,dict) and choice.get('版本')=='1.0','采用单应为 1.0 对象')
    filled(choice,'请求编号','采用')
    need(raw.get('请求编号')==choice['请求编号'],'采用单与检索单的请求编号不同')
    out=lib.lookup_request(raw,limit=0,debug=True)
    candidates={r['编号']+'@'+r['用法']:r for layer in out['核对'].values() for r in layer}
    comparisons=choice.get('候选比较')
    steps=choice.get('导演采用稿')
    need(isinstance(comparisons,list) and comparisons and isinstance(steps,list) and steps,
         '缺候选比较或导演采用稿')
    checked={}
    selected=set()
    warnings=[]
    if out['冲突']:
        warnings+=out['冲突']
    if out['待导演核对']:
        warnings+=out['待导演核对']
    for row in comparisons:
        fields(row,'用法 判断 理由 原文摘录 用法摘录 所用步骤 依据','候选')
        filled(row,'用法 判断 理由','候选')
        key=row['用法']
        need(key not in checked and row['判断'] in ('采用','舍弃'),'候选重复或未写明采用或舍弃 '+key)
        need(set(words(row.get('依据',[]),key))<=out['依据'].keys(),'候选援引不存在的依据 '+key)
        if '所用步骤' in row:
            seq=row['所用步骤']
            need(key.startswith('SEQ_') and isinstance(seq,list) and seq and row['判断']=='采用','所用步骤只适用于已采用的序列')
            for step in seq:
                fields(step,'镜次 选用','所用步骤')
                need(type(step.get('镜次')) is int and step['镜次']>=1,'镜次应为正整数')
                filled(step,'选用','所用步骤')
        if key=='直拍':
            need(not {'原文摘录','用法摘录'}&row.keys(),'直拍不能声称援引原卡')
            checked[key]=dict(状态='导演自拟',说明='须人工核对，程序不能从自由文字识别隐含手法')
        else:
            need(key in candidates,'未命中指定用法，请按本次底单和范围重查 '+key)
            item=candidates[key]
            code=item['编号']
            record=lib.cards[code]
            checked[key]={k:item[k] for k in ('状态','得分','命中','主目的命中','依赖','冲突','待核','机位核对','替换后不计分') if k in item}
            checked[key].update(路径=record['路径'],原件摘要=record['摘要'])
            if record['层']=='L1':
                source='单项' if item['用法']=='单项' else '附加用法'
            else:
                source='序列' if record['层']=='L3' else '组合'
            checked[key]['用法定位']=dict(资料='导演意图索引/决策资料/'+source+'.json',编号=code,键=item['用法'],
                                        摘要=lib.index['资料'][source])
            if row['判断']=='采用' and item['用法'] not in ('默认','单项','镜序'):
                need('用法摘录' in row,'采用分支须摘录该具体用法，只有原卡不足以核对 '+key)
            if '用法摘录' in row:
                filled(row,'用法摘录',key)
                node=lib.data[source][code]
                if source in ('组合','附加用法'):
                    items=node['用法'] if source=='组合' else node
                    node=next(x for x in items if x['键']==item['用法'])
                hit=[k for k,x in node.items() if k not in ('键','名称','替代') and isinstance(x,str)
                     and row['用法摘录'].strip() in x]
                need(hit,'摘录未见于该具体用法 '+key)
                checked[key]['用法定位']['摘录字段']=hit
            if row['判断']=='采用' or '原文摘录' in row:
                filled(row,'原文摘录',key)
                quote=row['原文摘录']
                original=lib.source(code)
                point=original.find(quote.strip())
                need(point!=-1,'摘录未见于原件 '+key)
                checked[key]['首次出处行']=original[:point].count('\n')+1
                checked[key]['摘录核对']='原件一致'
            if row['判断']=='采用':
                need(item['状态'] in ('可用','替代可用'),key+' 当前为'+item['状态']+'，'+
                     '、'.join(item['冲突']+item['待核'])+'。局部借用需按实际条件另查。')
                if '逐镜' in item:
                    resolved=[dict(镜次=r['镜次'],选用=r['选用']) for r in item['逐镜']]
                    need(row.get('所用步骤')==resolved,key+' 所用步骤与本次取段或现场替换不一致')
                    checked[key]['所用步骤']=resolved
        if row['判断']=='采用':
            selected.add(key)
    need(selected,'未写采用哪种做法')
    used=set()
    evidence={}
    for i,shot in enumerate(steps,1):
        fields(shot,'节拍 声画 衔接 选用','导演采用稿')
        filled(shot,'节拍 声画 衔接',str(i))
        key=shot['节拍']
        need(key not in evidence,'节拍名重复 '+key)
        applied=words(shot.get('选用',[]),key)
        need(set(applied)<=selected,'节拍指向未采用的用法 '+key)
        evidence[key]=shot['声画']
        used.update(applied)
    need(used==selected,'采用的用法未落到声画 '+str(sorted(selected-used)))
    checks=choice.get('信息核对',[])
    need(isinstance(checks,list),'信息核对应为数组')
    required={(x['事实'],x['策略']) for x in out['信息事项'] if x.get('策略')}
    included=set()
    early=[]
    for item in checks:
        fields(item,'事实 节拍 可辨依据 策略 此前逐拍','信息核对')
        filled(item,'事实 节拍 可辨依据','核对')
        key=item['节拍']
        fact=item['事实']
        need(fact in {x['事实'] for x in out['信息事项']},'未登记的事实 '+fact)
        need(key in evidence and item['可辨依据'] in evidence[key],'可辨依据必须是该节拍的实际声画 '+fact)
        pair=(fact,item.get('策略'))
        if any(t==fact for t,v in required) or '策略' in item:
            filled(item,'策略','信息核对')
            need(pair in required,'知情策略与底单不同 '+fact)
            need(pair not in included,'同一事实与策略应只登记一次首个时点 '+fact)
            included.add(pair)
        # 不从文字臆判观众已经看见什么。列出所有在先画面和当拍前缀，使人可以按原顺序初看。
        if item.get('策略')=='延迟揭示' or '此前逐拍' in item:
            prior={}
            for label,text in evidence.items():
                if label==key:
                    prefix=text.partition(item['可辨依据'])[0].strip()
                    if prefix:
                        prior[label]=prefix
                    break
                prior[label]=text
            rows=item.get('此前逐拍')
            if rows is not None:
                need(isinstance(rows,list) and len(rows)==len(prior),'须核完揭示前每一拍及本拍前段 '+fact)
                for (beat,text),row in zip(prior.items(),rows):
                    fields(row,'节拍 原句 状态 说明','此前逐拍')
                    filled(row,'节拍 原句 状态 说明',beat)
                    need(row['节拍']==beat and row['原句']==text,'先前声画或次序已变，请重新看 '+beat)
                    need(row['状态'] in ('未发生','不可辨','只有线索','已可辨','待核'),'未知可辨状态 '+beat)
                    need(row['状态']!='已可辨','该事实提前可辨，请复核时点 '+beat+' '+fact)
                    if row['状态']=='待核':
                        warnings.append(beat+' 尚不能排除提前泄露 '+fact)
            early.append(dict(事实=fact,登记节拍=key,早于所引原句=[dict(节拍=n,原句=t) for n,t in prior.items()],
                              逐拍记录='已与声画逐项核对' if rows is not None else '未逐拍填写，须由导演初看',
                              观察='检查倒影、景深、画外声和人物反应是否使答案提前出现。原句位置不能证明这就是第一处。'))
    need(required<=included,'未说明信息事项如何落入声画 '+str(sorted(required-included)))
    if len(checked)==1:
        warnings.append('仅有一种拍法，关键取舍可再比直拍')
    if '直拍' in selected:
        warnings.append('直拍由导演核对全部机位、动作与权限')
    return dict(版本='1.0',请求编号=choice['请求编号'],核对结果='须导演核实' if warnings else '引用和可用性相符',
                检索单摘要=hashlib.sha256(json.dumps(raw,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf8')).hexdigest(),
                检索依据=out['检索依据'],五问=out['五问'],依据=out['依据'],信息事项=out['信息事项'],
                条件={k:x['状态'] for k,x in out['条件'].items()},逐镜限制=out['逐镜限制'],知识命中=checked,候选比较=comparisons,导演采用稿=steps,
                信息核对=checks,首见复核=early,待导演核对=warnings,留待验证=words(choice.get('留待验证',[]),'留待验证'),
                核对范围='机器核对出处、可用性、引用和逐镜替换。首个可辨时刻、表演与声音仍由导演逐拍初看。')
