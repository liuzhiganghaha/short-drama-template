"""依据正式词典和用法派生可离线浏览的入口，不在这里维护第二份知识。"""
from urllib.parse import quote

from 编目 import DIMS, HERE, read, technique_deps


def render(index):
    cards=index['卡']
    rules=read('边界')
    mixes,seq,atom,extra,vocab=map(read,['组合','序列','单项','附加用法','坐标'])
    scope=read('适用边界')
    def annotated(dim,tag,code):
        key=dim+'='+tag
        rule=scope.get(code,{})
        need=rule.get('转为直达',{}).get(key,[])
        note='（仅辅助）' if key in rule.get('仅辅助',[]) else ''
        if need:
            note='（仅辅助，具备'+'、'.join(need)+'才直达）'
        if dim=='information_control':
            point=rules['段内'].get(code.split('@')[0],{}).get(tag)
            if point:
                note+=f'（第 {point} 镜）'
        return link(code)+note
    def url(path):
        return '../'+quote(path,safe='/')
    def link(target):
        k,_,variant=target.partition('@')
        v=cards[k]
        return f"[{target} {v['名']}]({url(v['路径'])})"
    lines=['# 导演决策速查','',
           '从观众要弄明白的事进入。按知情时点、人物与现场排除不成立的用法，再打开原卡。只读部分组合时，以本节拍的退出点为准。此页由正式资料生成。',
           '', '[十二维调用与维护](使用决策检索.md) · [原八维词典](统一标签词典.md) · [原三层索引](三层调用.md) · [现场判据](决策资料/条件.json)','']
    for dim,table in vocab.items():
        lines.extend(['## '+DIMS[dim],''])
        for tag,x in table.items():
            lines.extend(['### '+tag,'',x['判据']+x['策略']+'  '+x['反例'],'',
                          ' · '.join(annotated(dim,tag,code) for code in x['指向']),''])
    lines+=['## 组合分支','','同一编号的做法可以具有相反的信息次序。条件包含实际手段依赖。可选项另核，缺少时先删掉它再比较。','']
    for k,x in sorted(mixes.items()):
        lines+=['### '+link(k)+'　'+x['定位'],'',x['保住']+' '+x['判断'],'',
                '| 用法 | 触发及揭示 | 必核 | 替代或代价 |','|---|---|---|---|']
        for b in x['用法']:
            req=set(b['条件'])
            req.update('须明示 '+q for q in b.get('须明示',[]))
            req.update('不可同有 '+q for q in b.get('相斥条件',{}))
            if b.get('须分清知情人'):
                req.add('列明已知者和落后者的不同依据')
            for t in b['手段']:
                req.update(technique_deps(t,cards,rules))
            lines.append('| '+' | '.join((b['键']+' · '+b['名称'],b['触发']+b['揭示'],
                                            '、'.join(sorted(req)) or '按剧情前提',b['代价']))+' |')
        lines.extend(['',f"[案例]({url(cards[k]['案例'])})",''])
    lines+=['## 序列与局部','']
    index_slots=read('段内用法')
    for k,x in sorted(seq.items()):
        lines.extend(['### '+link(k),'',x['核心']+' '+x['退出'],''])
        slot=index_slots[k]
        lines.extend([slot['理由'],''])
        for note in slot['局限']:
            lines.append('- '+note)
        for n,step in enumerate(x['步骤'],1):
            for name,reason in step.get('相斥条件',{}).items():
                lines.append(f"- 第 {n} 镜 · 反证 {name}　{reason}")
        for alt in x['替换']:
            required=set(alt['条件'])|set(rules['逐镜'].get(k,{}).get(str(alt['镜次']),[]))
            required.update(x['步骤'][alt['镜次']-1].get('另需',[]))
            for tool in alt['手段']:
                required.update(technique_deps(tool,cards,rules))
            note=' 另核'+'、'.join(sorted(required))+'。' if required else ''
            lost=slot.get('替换失效',{}).get(str(alt['镜次'])+'@'+alt['键'])
            if lost:
                note+=' '+lost['原因']
            lines.append(f"- 第 {alt['镜次']} 镜 · {alt['键']}　{alt['触发']}{alt['声画']}{alt['衔接']}{alt['代价']}{note}")
        lines.extend(['',f"原可选只换第 {cards[k]['可选镜']} 镜。{x['选项边界']} [案例]({url(cards[k]['案例'])})",''])
    lines.extend(['## 单项入口','','表内必核只针对该用法。替代还应读自己的技术前提，查看原卡与实际代价。','',
                  '| 原卡及用法 | 用途与触发 | 本用法必核 | 失效与改查 |','|---|---|---|---|'])
    for k,x in sorted(atom.items()):
        for b in [x]+extra.get(k,[]):
            ref=k+'@'+b.get('键','单项')
            base=set(technique_deps(k,cards,rules))|set(b['条件'])
            needed=sorted(base)+['不可同有 '+n for n in b.get('相斥条件',{})]
            alt=b['替代']
            altneeds=set(technique_deps(alt,cards,rules))|set(b.get('替代另需',[]))
            note='（另核'+'、'.join(sorted(altneeds))+'）' if altneeds else ''
            use=b.get('目标',b.get('名称'))+'。'+b['触发']+b.get('原卡辨析','')
            cols=[link(ref),use,'、'.join(needed) or '按剧情前提',b['失效']+link(alt)+note+b['代价']]
            lines.append('| '+' | '.join(cols)+' |')
    return '\n'.join(lines)+'\n'


def check(index,write):
    path=HERE/'决策速查.md'
    text=render(index)
    if write:
        path.write_text(text,encoding='utf8')
    if not path.exists() or path.read_text(encoding='utf8')!=text:
        raise ValueError('静态决策速查缺失或过期，请核实变更后重建')

