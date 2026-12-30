"""以用法和镜次为最小筛选单位。资料中列出的条件是必要项，不能代替导演核剧情。"""
from collections import defaultdict
from functools import lru_cache
from hashlib import sha256
from copy import deepcopy
import re
from 编目 import CACHE, DATA, ROOT, DIMS, REL, digest, loads, need, read, technique_deps
from 检索单 import Request, DIRECTIONS
from 段内用法 import describe,filter_tags,guard_route

WEIGHT = dict(intention=30, information_control=22, emotional_arc=13, perspective=11,
              spatial_relationship=12, relationship=10, narrative=9, psychology=7, scene=6,
              rhythm=5, emotion=4, style=3)


class Library:
    def __init__(self):
        self.index=loads(CACHE.read_text(encoding='utf8'))
        self.cards=self.index['卡']
        self.data={}
        for n,signature in self.index['资料'].items():
            need(digest(DATA/(n+'.json'))==signature,n+' 已变，请核对资料后重建索引')
            self.data[n]=read(n)
        self.shared_conflicts=[[rule['起点'],'conflicts_with',target,
                                 *[rule[k] for k in ('范围','成立','反例','代价','依据')]]
                                for rule in self.data['边界']['同机限制'] for target in rule['其他']]
        self.conflicts=[x for x in self.data['关系'] if x[1]=='conflicts_with']+self.shared_conflicts
        self.lookup={}
        self.groups=defaultdict(set)
        self.vocab={**self.index['旧词'],**self.data['坐标']}
        self.names={}
        self.retreat=set()
        self.labels=defaultdict(set)
        for k,c in self.cards.items():
            for n in [k,c['名'],*c['别称'],*c['旧号']]:
                self.names[n]=k
            if '后退通道' in c['依赖']:
                self.retreat.add(k)
            for dim,tags in c['标签'].items():
                self.labels[k].update((dim,t) for t in tags)
        for dim,terms in self.vocab.items():
            for tag,t in terms.items():
                for name in [tag]+t['别称']:
                    self.lookup[dim,name]=tag
                if '组' in t:
                    self.groups[dim,t['组']].add((dim,tag))
                for key in t.get('指向',[]):
                    self.labels[key].add((dim,tag))

        self.by_intent=defaultdict(set)
        self.effective={}
        self.context_only={}
        for card in self.cards:
            for branch in self.usages(card):
                name=card+'@'+branch['键']
                tags=self.labels[card] | self.labels.get(name,set())
                self.effective[name]=tags
                changes=self.data['用法校正'].get(name,{})
                self.context_only[name]={tuple(token.split('=',1)) for token in changes.get('仅辅助',[])}
                for action,op in [('撤',tags.discard),('补',tags.add)]:
                    for token in changes.get(action,[]):
                        op(tuple(token.split('=',1)))
                for dim,tag in tags:
                    if dim=='intention':
                        self.by_intent[tag].add(card)

    def resolve(self,name):
        need(name in self.names,'找不到卡号或主名 '+name)
        return self.names[name]

    def word(self,dim,tag):
        need(dim in DIMS,'未知维度 '+dim)
        if (dim,tag) in self.groups:
            return dict(上位=tag,下位=sorted(v for d,v in self.groups[dim,tag]))
        t=self.lookup.get((dim,tag))
        need(t,'词典未收录 '+dim+'='+tag)
        out=dict(维度=dim,标准词=t,**self.vocab[dim][t])
        if t in self.data['同形词']:
            out['跨维辨析']=self.data['同形词'][t]
        if t in self.data['边界']['新增同形']:
            out['跨维辨析']=self.data['边界']['新增同形'][t]
        out['按用法']=[k for k,x in self.effective.items() if (dim,t) in x]
        out['仅辅助']=[k for k in out['按用法'] if (dim,t) in self.auxiliary(k)]
        out['有条件直达']={k:self.data['适用边界'][k]['转为直达'][dim+'='+t] for k in out['仅辅助']
                          if dim+'='+t in self.data['适用边界'].get(k,{}).get('转为直达',{})}
        out['直接用法']=[k for k in out['按用法'] if k not in out['仅辅助']]
        if dim=='narrative' and t in self.data['旧词分流']:
            out['分流']=self.data['旧词分流'][t]
        token=dim+'='+t
        out['最少镜组']={k:entry['词位'][token] for k,entry in self.data['段内用法'].items() if token in entry['词位']}
        out['标引']=[k for k,x in self.labels.items() if (dim,t) in x]
        return out

    def auxiliary(self,name,req=None):
        row=self.data['适用边界'].get(name,{})
        conditional=row.get('转为直达',{})
        return self.context_only.get(name,set())|{tuple(token.split('=',1)) for token in row.get('仅辅助',[])
                if not (req and token in conditional and all(
                    req.conditions.get(t,{}).get('状态')=='具备' for t in conditional[token]))}

    def labels_for(self,req,k,key):
        labels=self.effective[k+'@'+key].copy()
        take=req.raw.get('取段',{}).get(k)
        if take:
            labels=filter_tags(self.data,k,labels,take)
        return labels

    def match(self,req,k,key,omitted=()):
        labels=self.labels_for(req,k,key)
        labels.difference_update(omitted)
        lower=self.auxiliary(k+'@'+key,req)
        score=0
        matched=[]
        for (d,word),meta in req.terms.items():
            if (d,word) in omitted:
                continue
            weight=WEIGHT[d]
            if '次目的' in meta.get('位置',[]) and '主目的' not in meta['位置']:
                weight=weight//2
            if d=='emotion' and '人物' in meta.get('位置',[]) and '观众' not in meta['位置']:
                weight=2
            if meta['来源']=='偏好':
                weight=min(weight,2)
            if (d,word) in lower and (d,word) in labels:
                if req.raw.get('全匹配'):
                    continue
                how='仅辅助'
                weight=max(1,weight//4)
            elif (d,word) in labels:
                how=meta['匹配']
            elif word.startswith('#') and self.groups[d,word[1:]] & (labels-lower):
                how='上位'
                weight=max(1,weight//2)
            elif req.expand and not req.raw.get('全匹配') and not word.startswith('#'):
                near={tuple(x.split('=',1)) if '=' in x else (d,x) for x in self.vocab[d][word]['关联']}
                near={p for p in near if p[0]==d}
                if not near & (labels-lower):
                    continue
                how='关联至'+','.join(y+'='+t for y,t in sorted(near & (labels-lower)))
                weight=max(1,weight//4)
            else:
                continue
            matched.append(dict(维度=d,词=word.lstrip('#'),方式=how,分值=weight))
            score+=weight
        if not req.pins and not any((r['维度'],r['词']) in req.intent_terms or
                                    (r['维度'],'#'+r['词']) in req.intent_terms for r in matched):
            return 0,[],labels
        if k in req.pins:
            score+=50
        required={(d,t.lstrip('#')) for (d,t),m in req.terms.items() if m['来源']!='偏好'}
        if req.raw.get('全匹配') and (required-{(r['维度'],r['词']) for r in matched} or
                                       any(m['来源'] in ('显式','事实') for m in req.unmapped)):
            return 0,[],labels
        if score:
            for item in req.preferred:
                if k in item['采用']:
                    score+=2
                    matched.append(dict(维度='技巧',词=k,方式='偏好',分值=2))
                    break
        return score,matched,labels

    def source(self,k,case=False):
        c=self.cards[k]
        name='案例' if case else '路径'
        need(name in c,k+' 无独立案例，请用关联案例')
        p=(ROOT/c[name]).resolve()
        need(ROOT in p.parents,k+' 与原件不一致，需先复核')
        raw=p.read_bytes()
        need(sha256(raw).hexdigest()==c['案例摘要' if case else '摘要'],k+' 与原件不一致，需先复核')
        return raw.decode('utf-8').replace('\r\n','\n').replace('\r','\n')

    def parts(self,k):
        """只提取当前命中的原文段落。"""
        return self.parse_parts(self.cards[k]['层'],self.source(k))

    @staticmethod
    @lru_cache(maxsize=100)
    def parse_parts(layer,text):
        # 每次实读并验摘要。只复用同样正文的解析结果，不持有旧库实例。
        if layer=='L1':
            import yaml
            return yaml.safe_load(text)
        a=re.split(r'^## ([^\n]+)\n',text,flags=re.M)
        parts={title:value.strip() for title,value in zip(a[1::2],a[2::2])}
        if '镜头顺序' in parts:
            parts['镜']= [dict(zip(('镜次','任务','声画','切点'),[c.strip() for c in line.strip('|').split('|')]))
                         for line in parts['镜头顺序'].splitlines()[2:]]
        return parts

    def links(self,k):
        c=self.cards[k]
        edges=[dict(zip(('起点','关系','目标','范围','成立','反例','代价','依据'),row))
               for row in self.data['关系']+self.shared_conflicts if k in (row[0],row[2])]
        for name,kind in [('搭配','compatible_with'),('替代','alternative_to'),('依赖','requires'),('组件','contains')]:
            for target in c.get(name,[]):
                matches=[e for e in edges if (e['起点'],e['关系'],e['目标'])==(k,kind,target)]
                e=dict(起点=k,关系=kind,目标=target,依据=c['路径'] if name!='依赖' else '现场资料或原卡拍前核对')
                if name=='组件':
                    e['角色与移除']=self.data['组合'].get(k,{}).get('组件',{}).get(target)
                elif name=='依赖':
                    if c['层']!='L1':
                        e['范围']='旧卡列明的整卡参考。决策只按当前用法、镜次及实际选择的手段核验。'
                    e['成立']=self.data['条件'][target]['取证']
                    if k in self.data['边界']['条件辨析']:
                        e['决策辨析']=self.data['边界']['条件辨析'][k]
                else:
                    e.update(范围='原卡候选，须比较本次目标和目标卡前提',所需=self.deps(target),
                             目标名=self.cards[target]['名'])
                if not matches:
                    edges.append(e)
                for item in matches:
                    for field,value in e.items():
                        item.setdefault(field,value)
        for e in edges:
            target=e['目标']
            if target in self.cards and e['关系'] in ('compatible_with','alternative_to'):
                e.setdefault('目标名',self.cards[target]['名'])
                if self.cards[target]['层']=='L2':
                    e.pop('所需',None)
                    e['分支核对']={v['键']:sorted(set(v['条件']).union(*(self.deps(t) for t in v['手段'])))
                                   for v in self.usages(target)}
        return edges

    def deps(self,k):
        c=self.cards[k]
        basic=technique_deps(k,self.cards,self.data['边界'])
        return sorted(basic.union(*(self.deps(t) for t in c.get('组件',[]))))

    def collisions(self,tools):
        """只在声明同一时段或同时要求同机的场合核互斥，分段执行另单判断。"""
        if len(tools)<2:
            return []
        return [f'{a} 与 {b} 冲突，{scope}。{when}{unless}'
                for a,_,b,scope,when,unless,_,_ in self.conflicts if a in tools and b in tools]

    def usages(self,k):
        c=self.cards[k]
        if c['层']=='L1':
            u=self.data['单项'].get(k,{})
            yield dict(u,键='单项',名称=u.get('目标',c['名']),手段=[k],条件=u.get('条件',[]),可选=[])
            for r in self.data['附加用法'].get(k,[]):
                yield dict(r,手段=[k],可选=[])
        elif c['层']=='L2':
            if k in self.data['组合']:
                yield from self.data['组合'][k]['用法']
            else:
                yield dict(键='默认',名称=c['名'],手段=c['组件'],条件=c['依赖'],可选=[])
        else:
            yield dict(键='镜序',名称=c['名'],手段=[],条件=[],可选=[])

    def conditions(self,req,tools,extra):
        needs={*extra}
        conflict=[]
        wait=[]
        simultaneous=getattr(req,'concurrent',set())
        conflict.extend(self.collisions(set(tools)|simultaneous))
        for k in set(tools)|simultaneous:
            needs.update(self.deps(k))
            if k in req.banned:
                conflict.append('禁用 '+k)
        for a,b in (('一端仍托住','原支撑脱离'),('原支撑脱离','一端仍托住')):
            if a in needs and req.conditions.get(b,{}).get('状态')=='具备':
                conflict.append(a+' 与 '+b+' 在同一交接时刻相斥')
        for cond in sorted(needs):
            state=req.conditions.get(cond,{}).get('状态','未提供')
            if state in ('不具备','冲突'):
                conflict.append(cond+' '+state)
            elif state!='具备':
                wait.append(cond)
        result=dict(依赖=sorted(needs),冲突=sorted(set(conflict)),待核=wait)
        # 只核本拍共用的视点与物理条件。前景成立不等于别处的摇摄也能看见。
        cameras={name:req.conditions[name]['已证机位'] for name in sorted(needs)
                 if req.conditions.get(name,{}).get('已证机位') and (
                     self.data['条件'][name]['分组'] in ('画面与位置','机位与路径','视线与遮挡','光色与材质')
                     or name in ('可切回原构图','近摄条件','镜头倾角可调','稳定支撑','空中视野'))}
        if cameras:
            common=set.intersection(*(set(x) for x in cameras.values()))
            result['机位核对']=dict(分项=cameras,共同机位=sorted(common))
            if not common:
                wait.append('须补同一机位的证据，不能跨机位拼用 '+ '、'.join(
                    name+'（'+'／'.join(cams)+'）' for name,cams in cameras.items()))
        return result

    def exclusion(self,req,b,status):
        for key,reason in b.get('相斥条件',{}).items():
            status.setdefault('相斥条件',{})[key]=reason
            st=req.conditions.get(key,{}).get('状态')
            if st in ('具备','冲突'):
                status['冲突'].append(key+' '+st+'，'+reason)
            elif st=='待核':
                status['待核'].append('核实是否存在相斥条件 '+key)
            if key=='原支撑脱离':
                # 这里借手的连续性，不强迫每个场景都持有道具。有物件且明确不能续托时也要退出。
                grip=req.conditions.get('一端仍托住',{}).get('状态')
                if grip in ('不具备','冲突'):
                    status['冲突'].append('一端仍托住 '+grip+'，'+reason)
                elif grip=='待核':
                    status['待核'].append('核实一端是否仍托住')

    def in_shot(self,k,n,req,refs,extra,route='原镜'):
        binding=self.data['镜内取用'][k].get(str(n),{}).get(route)
        singles=[t for t in refs if self.cards[t]['层']=='L1']
        deps=set(extra)
        if binding:
            mix,branch=binding['分支'].split('@')
            need(mix in refs,'镜内引用和组合不符 '+k)
            b=next(x for x in self.usages(mix) if x['键']==branch)
            singles.extend(b['手段']+binding.get('本镜必用',[]))
            deps.update(set(b['条件'])-set(binding.get('免核',[])))
        state=self.conditions(req,singles,deps)
        state['实际单项']=list(dict.fromkeys(singles))
        if binding:
            self.exclusion(req,b,state)
            state['取用']=binding
            if {k,k+'@镜序'} & getattr(req,'confirmed',set(getattr(req,'raw',{}).get('已核前提',[]))):
                for key,basis in binding.get('剧情前提可证',{}).items():
                    if key not in req.conditions and key in state['待核']:
                        state['待核'].remove(key)
                        state.setdefault('来自已核序列前提',{})[key]=basis
            if mix in req.banned:
                state['冲突'].append('禁用 '+mix)
        return state

    def scene(self,k,req):
        card=self.cards[k]
        layer=self.data['序列'][k]
        using=req.raw.get('取段',{}).get(k)
        steps=[]
        conflicts=set()
        waiting=set()
        requirements=set()
        for n,refs in enumerate(card['镜序'],1):
            if using and n not in using:
                continue
            here=getattr(req,'shots',{}).get((k,n),req)
            local=layer['步骤'][n-1]
            extra=self.data['边界']['逐镜'].get(k,{}).get(str(n),[])+local.get('另需',[])
            checks=self.in_shot(k,n,here,refs,extra+local.get('默认另需',[]))
            variants=[dict(键='默认',手段=refs,**checks)]
            for variant in layer['替换']:
                if variant['镜次']!=n:
                    continue
                checks=self.conditions(here,variant['手段'],extra+variant['条件'])
                self.exclusion(here,variant,checks)
                guard_route(here,self.data['段内用法'][k],variant,checks)
                variants.append(dict(键=variant['键'],手段=variant['手段'],实际单项=variant['手段'],**checks))
            # 换镜头可以改变执行手段，不能让本已脱手的物件重新悬在原手上。
            for path in variants:
                self.exclusion(here,local,path)
            def cost(v):
                return (bool(v['冲突']),len(v['待核']),v['键']!='默认')
            best=min(variants,key=cost)
            step=dict(镜次=n,选用=best['键'],路径=variants)
            if here is not req:
                step['本镜限制']=dict(禁用=sorted(here.banned-req.banned),同镜=sorted(here.concurrent-req.concurrent),
                                   条件={t:v for t,v in here.conditions.items() if req.conditions.get(t)!=v})
                conflicts.update('第%d镜 '%n+s for s in set(here.block)-set(req.block))
                waiting.update('第%d镜 '%n+s for s in set(here.pending)-set(req.pending))
            if '只取' in local:
                step['只取']=local['只取']
            if card['可选镜']==n:
                option=card['可选号']
                opt=self.in_shot(k,n,here,[option],extra+local.get('可选另需',[]),'另选')
                self.exclusion(here,local,opt)
                step['原可选']=dict(编号=option,**opt)
                if '可选牵连' in local:
                    step['原可选']['待核'].append(local['可选牵连'])
            requirements.update(best['依赖'])
            conflicts.update('第%d镜 '%n+s for s in best['冲突'])
            waiting.update(best['待核'])
            steps.append(step)
        return dict(依赖=sorted(requirements),冲突=sorted(conflicts),待核=sorted(waiting),逐镜=steps)

    def assess(self,k,b,req,labels):
        c=self.cards[k]
        key=b['键']
        constraints=self.data['适用边界'].get(k+'@'+key,{})
        extra=set()
        for field,needs in constraints.get('转为直达',{}).items():
            pair=tuple(field.split('=',1))
            if pair in req.intent_terms and pair in labels:
                extra.update(needs)
        if c['层']=='L3':
            status=self.scene(k,req)
        else:
            status=self.conditions(req,b['手段'],set(b['条件'])|extra)
            self.exclusion(req,b,status)
            if c['层']=='L1' and '替代' in b:
                alt=b['替代']
                # 替代只借该技术，不能把对方另一条情境示范的专有条件借来。
                status['替代核对']=dict(编号=alt,取用='只核基础操作，按代价栏复查本场新前提',
                                         另需=b.get('替代另需',[]),**self.conditions(req,[alt],b.get('替代另需',[])))
            if b['可选']:
                status['附加']={t:self.conditions(req,[t],[]) for t in b['可选']}
        conflict=status['冲突']
        wait=status['待核']
        if b.get('须分清知情人') and not req.leader_proven:
            wait.append('需分别指定已知情的视点人物和仍未察觉的人，并给前情依据')
        for term in b.get('须明示',[]):
            if tuple(term.split('=',1)) not in req.intent_terms:
                wait.append('必须先明确 '+term)
        # 权限来自所依附人物，切到独立近景也不能穿越其视听条件。
        checks=set()
        if '主观视线' in req.views:
            checks.add('视线通路')
            if ('perspective','主观视线') not in labels:
                wait.append('须证明这一机位确为所依附人物眼中所见')
        if '主观听点' in req.views and (('perspective','主观听点') in labels
              or '声音通路' in status['依赖'] or '画外声源' in status['依赖']):
            checks.add('声音通路')
        if '限知' in req.views and ('information_control','确认位置') in labels:
            checks.add('视线通路')
        if checks:
            # 只核这拍许可。取段时逐镜证据优先，不能用别镜的可见状态。
            local=[req.shots.get((k,x['镜次']),req) for x in status.get('逐镜',[])] or [req]
            for point in local:
                for name in sorted(checks):
                    st=point.conditions.get(name,{}).get('状态','待核')
                    if st in ('不具备','冲突'):
                        conflict.append('依附人物的'+name+' '+st)
                    elif st!='具备':
                        wait.append('依附人物的'+name)
            status['依赖']=sorted(checks.union(status['依赖']))
        if k in req.banned and k not in b['手段']:
            conflict.append('禁用 '+k)
        lower=self.auxiliary(k+'@'+key,req)
        direct=labels-lower
        info={v for d,v in direct if d=='information_control'}
        purpose={v for d,v in req.intent_terms if d=='intention'}
        secondary=lower & req.intent_terms & labels
        if secondary or extra:
            notes=[]
            if extra or any(d in self.data['坐标'] for d,t in secondary):
                notes.append(constraints['辨析'])
            dims=self.data['用法校正'].get(k+'@'+key,{}).get('分维判断',{})
            notes.extend(DIMS[d]+' · '+dims[d] for d in sorted({d for d,t in secondary if d in dims}))
            status['辅助辨析']=' '.join(notes)
            if extra:
                status['直达前提']=sorted(extra)
            if not purpose and secondary:
                # 不让只相容的气氛、场所压过所问的动作或变化。
                core={'narrative','relationship','emotional_arc','psychology',*self.data['坐标']}
                targets={p for p in req.intent_terms if p[0] in core} or req.intent_terms
                if not targets & direct:
                    wait.append('仅辅助，不能单独完成所问的效果')
        ask={v for (d,v),m in req.terms.items() if d=='information_control' and m['来源']!='偏好'}
        take=req.raw.get('取段',{}).get(k)
        conflict.extend('禁用效果 '+d+'='+t for d,t in sorted(req.effects&labels))
        for a,z in self.data['边界']['相反变化']:
            for wanted,other in ((a,z),(z,a)):
                if (('emotional_arc',wanted) in req.intent_terms and ('emotional_arc',other) in direct
                        and ('emotional_arc',wanted) not in labels):
                    conflict.append('变化方向相反 '+other+'，要求 '+wanted)
        if take:
            for t,n in self.data['边界']['段内'].get(k,{}).items():
                if n not in take and t in ask:
                    conflict.append('选段不含第%d镜，不能完成%s'%(n,t))
        if '确认位置' in ask and '持续未知' in info:
            conflict.append('停在猜测，未确认方位')
        if k=='SEQ_003' and ('intention','隐藏来源') in req.intent_terms and (not take or max(take)>=4):
            conflict.append('第4镜会证实位置，若须保持未知只取前段')
        for t in sorted(ask-req.direction-req.times-{'身份保留','知情差'}-info):
            wait.append('须另证实信息要求 '+t)
        if '身份揭示' in ask and '身份揭示' not in info and k=='MIX_015':
            conflict.append('交付镜头只能确认两手易主，不能认出身份')
        if ('intention','同步惊吓') in req.intent_terms and '预告' in info:
            conflict.append('惊吓前不预告')
        if req.direction:
            if info & DIRECTIONS and req.direction.isdisjoint(info):
                conflict.append('知情次序不符 '+','.join(sorted(info & DIRECTIONS)))
            elif not info & req.direction:
                if k in ('MIX_013','SEQ_003') and '持续未知' in req.direction and '确认位置' in info:
                    conflict.append('末段会证实声源或方位')
                else:
                    wait.append('仅可借局部，未证明指定知情次序')
        if req.times:
            if info & {'起幅可见','延迟揭示'} and req.times.isdisjoint(info):
                conflict.append('首次可辨窗口不符')
            elif not info & req.times:
                wait.append('复核首次可辨窗口')
        if '身份保留' in ask and '身份揭示' in info:
            conflict.append('身份必须保留')
        elif '身份保留' in ask and '身份保留' not in info:
            wait.append('复核脸、倒影、声音和唯一标记能否识别身份')
        if '身份揭示' in ask and '身份保留' in info:
            conflict.append('该用法保留身份，不能完成辨认')
        if '持续未知' in req.direction and '确认位置' in info:
            conflict.append('会确认异常来源，不能保持未知')
        if req.views & {'限知','主观视线'} and '观众领先' in info and not req.leading_allowed:
            conflict.append('不得越过所跟随人物的知情范围')
        for d,t,ids,why in self.data['边界']['互斥']:
            if take and d=='information_control' and ((k=='SEQ_003' and max(take)<4)
                    or (k=='SEQ_034' and max(take)<4) or (k=='SEQ_002' and max(take)<3)):
                continue
            if (d,t) in req.intent_terms and {k,k+'@'+key}.intersection(ids.split()) and why not in conflict:
                conflict.append(why)
        goals={v for (d,v),m in req.terms.items() if d=='intention' and '主目的' in m.get('位置',[])}
        goals=goals or {v for d,v in req.intent_terms if d=='intention'}
        if goals and not any(('intention',v) in direct for v in goals):
            wait.append('仅辅助，未命中本次目的')
        if c['层']=='L3' and not {k,k+'@镜序'} & req.confirmed:
            wait.append('须核原序列剧情前提，允许只取局部')
        wait.extend(req.pending)
        status['冲突']=list(dict.fromkeys(conflict+req.block))
        status['待核']=list(dict.fromkeys(wait))
        conflict=status['冲突']
        status['状态']='排除' if conflict else '待核' if wait else '可用' if key in ('默认','单项','镜序') else '替代可用'
        if status['状态']=='可用' and any(x['选用']!='默认' for x in status.get('逐镜',[])):
            status['状态']='替代可用'
        return status

    def explain(self,row):
        k=row['编号']
        c=self.cards[k]
        key=row['用法']
        b=next(x for x in self.usages(k) if x['键']==key)
        change=self.data['用法校正'].get(k+'@'+key)
        if change:
            scoped={m['维度']:change['分维判断'][m['维度']] for m in row['命中']
                    if m['维度'] in change.get('分维判断',{})}
            row['用法辨析']=' '.join(DIMS[d]+' · '+t for d,t in scoped.items()) or change['判断']
        if '声画' in b:
            row.update({f:b[f] for f in ('手段','前提','触发','声画','揭示','失效','替代','代价','须明示','原卡辨析','替代另需') if f in b})
            if c['层']=='L2':
                x=self.data['组合'][k]
                row.update(定位=x['定位'],原理=x['判断'],必要功能=x['保住'])
        elif c['层']=='L3':
            parts=self.parts(k)
            seq=self.data['序列'].get(k,{})
            row.update(前提=parts['剧情前提'],原理=seq.get('核心',parts['叙事目的']),
                       退出=seq.get('退出',parts['现场调整']))
            replacements=[]
            for step in row['逐镜']:
                n=step['镜次']
                step['任务']=parts['镜'][n-1]['任务']
                if step['选用']!='默认':
                    replacements.append(next(x for x in seq['替换'] if x['镜次']==n and x['键']==step['选用']))
            row['现场替换']=replacements
        else:
            p=self.parts(k)
            if c['层']=='L1':
                row.update(原理=p['principle']['visual'][0],前提=p['conditions']['recommended'][0],
                           声画=p['parameters']['start_shot']+' → '+p['parameters']['end_shot'],
                           失效=p['conditions']['avoid'][0],替代=c['替代'])
            else:
                row.update(原理=p['组合原理'],前提=p['适用条件'],声画=p['执行顺序'],失效=p['禁忌与替代'])
        row['来源']='导演武器库/'+c['路径']
        if '案例' in c:
            row['案例']='导演武器库/'+c['案例']
        return row

    def lookup_request(self,raw,limit=3,layers=(),strict=False,debug=False,previous=None,keep=False):
        req=Request(raw,self)
        groups={'L3':[],'L2':[],'L1':[]}
        levels=set(layers or req.layers or groups)
        need(levels<=groups.keys(),'层应为 L1、L2 或 L3')
        strategies={}
        for d,t in sorted(req.intent_terms):
            if d=='intention' and not t.startswith('#'):
                v=self.vocab[d][t]
                strategies[t]={f:v[f] for f in ('判据','策略','反例')}
        goals={v for (d,v),m in req.terms.items() if d=='intention' and '主目的' in m.get('位置',[])}
        old,changed={},set()
        if previous is not None:
            before,old=previous
            changed={t for t in before.conditions.keys()|req.conditions.keys()
                     if before.conditions.get(t)!=req.conditions.get(t)}
            if changed & {'原支撑脱离','一端仍托住'}:
                changed.update(['原支撑脱离','一端仍托住'])
            hard_dims=set(self.data['坐标'])|{'emotional_arc'}|{d for d,*_ in self.data['边界']['互斥']}
            important=lambda r:(r.direction,r.times,r.leading_allowed,r.leader_proven,r.focus_person,r.banned,r.pending,r.block,r.concurrent,r.effects,
                                {a:meta for a,meta in r.terms.items() if a[0] in hard_dims},
                                r.raw.get('取段'),r.raw.get('已核前提'),r.raw.get('锁定'))
            if important(before)!=important(req):
                old={}
            elif before.terms!=req.terms or before.raw.get('全匹配')!=req.raw.get('全匹配'):
                # 旧八维只在本用法的辅助词或其可独立承接的依据受到影响时重新筛选。
                old={pair:state for pair,state in old.items()
                     if not (self.auxiliary('@'.join(pair)) & (before.intent_terms|req.intent_terms))
                     and not self.data['段内用法'].get(pair[0],{}).get('替换失效')}
            if old and (before.raw.get('逐镜',[])!=req.raw.get('逐镜',[]) or before.refs!=req.refs):
                def local(r,k):
                    return [(n,item.conditions,item.pending,item.block,item.banned,item.concurrent)
                            for (code,n),item in r.shots.items() if k==code]
                old={pair:state for pair,state in old.items() if local(before,pair[0])==local(req,pair[0])}
        # 有明确目的时，后面的主目的检查要求至少一个叙事目的命中。
        # 关联、片段和指定编号允许额外入口，仍走完整匹配。
        candidates=req.pins or self.cards
        if strategies and not (req.expand or req.pins or req.raw.get('取段')):
            candidates=set().union(*(self.by_intent.get(t,()) for t in strategies))
        used=[]
        cache={}
        for k,c in self.cards.items():
            if k not in candidates or c['层'] not in levels:
                continue
            for b in self.usages(k):
                key=b['键']
                score,reasons,labels=self.match(req,k,key)
                if not score:
                    continue
                # 主目的已有明确入口时，不以同题材、同节奏的弱相关结果填满各层。
                if strategies and not req.pins and not any(m['维度']=='intention' and ('intention',m['词']) in req.intent_terms for m in reasons):
                    continue
                record=old.get((k,key))
                if record and changed.isdisjoint(record[0]):
                    state=deepcopy(record[1])
                    used.append(k+'@'+key)
                else:
                    state=self.assess(k,b,req,labels)
                if keep:
                    deps=set(state['依赖'])|set(state.get('相斥条件',{}))
                    for names in self.data['适用边界'].get(k+'@'+key,{}).get('转为直达',{}).values():
                        deps.update(names)
                    for step in state.get('逐镜',[]):
                        for v in [*step['路径'],step.get('原可选',{})]:
                            deps.update(v.get('依赖',[]))
                            deps.update(v.get('相斥条件',{}))
                    for v in [*state.get('附加',{}).values(),state.get('替代核对',{})]:
                        deps.update(v.get('依赖',[]))
                    cache[k,key]=(deps,deepcopy(state))
                losses={}
                for step in state.get('逐镜',[]):
                    chosen=next(path for path in step['路径'] if path['键']==step['选用'])
                    if chosen['冲突'] or '改法舍去' not in chosen:
                        continue
                    for token in chosen['改法舍去']['词']:
                        losses[token]=dict(镜次=step['镜次'],选用=step['选用'],原因=chosen['改法舍去']['原因'])
                if losses:
                    # 对最终取用的直接词重算。上位组可能还有第二个依据，关联边也可能只剩一条。
                    removed={tuple(t.split('=',1)) for t in losses}
                    previous_matches=reasons
                    score,reasons,labels=self.match(req,k,key,removed)
                    if not score:
                        continue
                    if strategies and not req.pins and not any(m['维度']=='intention' and
                            ('intention',m['词']) in req.intent_terms for m in reasons):
                        continue
                    sacrificed={}
                    for note in previous_matches:
                        d,t=note['维度'],note['词']
                        if note in reasons:
                            continue
                        if note['方式']=='上位':
                            supporting=self.groups[d,t]
                        elif note['方式'].startswith('关联至'):
                            supporting={tuple(x.split('=',1)) for x in note['方式'][3:].split(',')}
                        else:
                            supporting={(d,t)}
                        for source in sorted(supporting & removed):
                            token='='.join(source)
                            record=sacrificed.setdefault(token,dict(losses[token],涉及=[]))
                            record['涉及'].append(d+'='+t)
                    if sacrificed:
                        state=dict(state,替换后不计分=sacrificed)
                entry=dict(编号=k,名称=c['名'],用法=key,做法=b['名称'],得分=score,命中=reasons,**state)
                if goals:
                    direct=labels-self.auxiliary(k+'@'+key,req)
                    entry['主目的命中']=sorted(v for v in goals if ('intention',v) in direct)
                groups[c['层']].append(entry)
        output={}
        def rank(x):
            return (bool(x['冲突']),bool(goals and not x.get('主目的命中')),-x['得分'],bool(x['待核']),len(x['待核']),x['编号'],x['用法']!='默认',x['用法'])
        for level,items in groups.items():
            if level not in levels:
                continue
            items.sort(key=rank)
            table={}
            for label in ('可用','替代可用','待核','排除'):
                subset=[x for x in items if x['状态']==label]
                if label=='待核' and (strict or raw.get('仅已核实')):
                    table['未核数']=len(subset)
                    continue
                if subset:
                    table[label]=[self.explain(e) for e in subset[:limit or None]]
            output[level]=table
        out=dict(版本='1.0',请求编号=raw.get('请求编号',''),范围=raw.get('范围',{}),
                 词义=[dict(维度=d,标准词=t,**m) for (d,t),m in req.terms.items()],未映射=req.unmapped,
                 策略=strategies,信息事项=req.facts,依据=req.refs,条件=req.conditions,
                 必守=raw.get('必守',[]),待导演核对=req.pending,冲突=req.block,分层=output)
        wanted={d+'='+t for d,t in req.intent_terms}
        out['取段辨析']={}
        for code,shots in req.raw.get('取段',{}).items():
            entry=self.data['段内用法'][code]
            local=describe(entry,shots,wanted or None)
            added=self.labels_for(req,code,'镜序')-self.effective[code+'@镜序']
            if added:
                local['此段另可承接']=sorted('='.join(t) for t in added)
            out['取段辨析'][code]=local
        out['主体取词']=req.subjects
        out['视角核对']=dict(依附人物=req.focus_person,权限=sorted(req.views),跨人物比较=req.leading_allowed,已核视点人物知情=req.leader_proven)
        out['偏好处理']=deepcopy(req.preferred)
        for item in out['偏好处理']:
            if not item['采用']:
                continue
            ranked=[]
            for items in groups.values():
                for entry in items:
                    if any((reason['维度']+'='+reason['词'] in item['采用']
                            or reason['维度']=='技巧' and reason['词'] in item['采用']) for reason in entry['命中']):
                        ranked.append(entry)
            if not ranked:
                item['说明']='本次目的与范围下无直接命中，不为偏好另选拍法'
            elif all(x['冲突'] for x in ranked):
                item['说明']='所偏好的项均与硬约束冲突'
            else:
                item['说明']='匹配仅影响排序，不能抵消冲突或未知'
                item['候选']=[x['编号']+'@'+x['用法'] for x in ranked if not x['冲突']][:3]
        out['禁用效果']=[d+'='+t for d,t in sorted(req.effects)]
        out['逐镜限制']=req.raw.get('逐镜',[])
        out['现场提示']={name:v for name,v in self.data['边界']['提示'].items()
                     if name in req.conditions and req.conditions[name]['状态'] not in ('无关','具备')}
        out['检索依据']=raw.get('directorial_intent',{})
        out['五问']=raw.get('五问',{})
        out['核实范围']='可用只表示已编码的依赖和权限通过。按当前故事核实每条前提，待核与排除不进入采用稿。'
        if not any(a.get('可用') or a.get('替代可用') for a in output.values()):
            out['提示']='无可直接采用项。只核待定前提或改用局部直拍，不放宽禁项与信息时点。'
        if keep:
            self.previous=req,cache
        if previous is not None:
            out['复用条件核对']=used
        if debug:
            out['核对']={level:[{k:x[k] for k in ('编号','用法','得分','状态','冲突','待核','依赖','机位核对','附加','替代核对','逐镜','替换后不计分','主目的命中','辅助辨析','直达前提','命中') if k in x} for x in entries]
                       for level,entries in groups.items() if level in levels}
        return out

    def detail(self,name,case=False,body=False,step=None):
        raw,_,variant=name.partition('@')
        k=self.resolve(raw)
        c=self.cards[k]
        item=dict(编号=k,**c)
        need(not case or step is None,'案例是整组材料。单镜详情请单独用 --镜次。')
        if variant:
            item['选定用法']=next((b for b in self.usages(k) if b['键']==variant),None)
            need(item['选定用法'],'不存在该用法 '+variant)
        if case:
            if body:
                item['原文']=self.source(k)
            if c['层']=='L1':
                item['关联案例']=[dict(编号=q,路径=v['案例']) for q,v in self.cards.items()
                              if k in v.get('组件',[]) or any(k in row for row in v.get('镜序',[]))]
            else:
                item['案例正文']=self.source(k,True)
            return item
        supplement=self.data[{'L1':'单项','L2':'组合','L3':'序列'}[c['层']]].get(k,{})
        item['增补']=supplement
        item['适用边界']={name.split('@')[1]:v for name,v in self.data['适用边界'].items() if name.startswith(k+'@')}
        item['用法校正']={name.split('@')[1]:v for name,v in self.data['用法校正'].items() if name.startswith(k+'@')}
        if c['层']=='L3':
            item['段内']=self.data['边界']['段内'].get(k,{})
            entry=self.data['段内用法'][k]
            if step is None:
                item['段内用法']=entry
        if step is not None:
            need(c['层']=='L3' and 1<=step<=len(c['镜序']),'镜次越界或不是序列')
            item['本镜']=dict(self.parts(k)['镜'][step-1],技法=c['镜序'][step-1],
                              复核=supplement.get('步骤',[{}]*len(c['镜序']))[step-1],
                              替换=[a for a in supplement.get('替换',[]) if a['镜次']==step])
            item['本镜']['镜内取用']=self.data['镜内取用'][k].get(str(step),{})
            positions=entry['词位']
            item['本镜']['可独立承接']=sorted(t for t,a in positions.items() if [step] in a)
            item['本镜']['要合看']={t:[g for g in a if step in g] for t,a in positions.items()
                                   if [step] not in a and any(step in g for g in a)}
            item['本镜']['换法限制']={t:v for t,v in entry.get('替换失效',{}).items() if t.startswith(str(step)+'@')}
            item['本镜']['段内边界']=entry['理由']
            item['本镜']['局限']=entry['局限']
            if c['可选镜']==step:
                item['本镜']['原可选']=self.parts(k)['可选拍法']
            item.pop('增补')
        if body:
            item['原文']=self.source(k)
        if c['层']=='L1':
            item['附加用法']=self.data['附加用法'].get(k,[])
            path=next((ROOT/'原子技巧标准/补充卡').glob(c['库']+'*.json'))
            item['专业参数']=loads(path.read_text(encoding='utf-8'))[k]
        return item
