"""只读的日常探索。沿用正式请求、条件核对和整数评分，不改签收重放。"""
from collections import Counter, defaultdict
from copy import deepcopy
from functools import lru_cache
import json
import math
import re
import shlex

from 编目 import LABELS,need
from 检索单 import Request
from 填单 import suggest


def normalize(text):
    for word in re.findall(r'[\u3400-\u9fff]+|[a-zA-Z0-9]+',text.casefold()):
        if word.isascii():
            yield word
        else:
            for n in (2,3):
                for i in range(len(word)-n+1):
                    yield word[i:i+n]


def flat(value):
    if isinstance(value,dict):
        return flat(list(value.values()))
    if isinstance(value,(tuple,list)):
        return ' '.join(map(flat,value))
    return str(value)


class TextIndex:
    """按用法建内存倒排表，仅自由检索时读取原文。禁忌、反例、失效和代价不作正向命中。"""
    def __init__(self,lib):
        self.postings=defaultdict(dict)
        self.length={}
        self.titles={}
        self.films=defaultdict(set)
        self.references={}
        for code,card in lib.cards.items():
            part=lib.parts(code)
            shared=[part.get(k,'') for k in ('definition','intentions','principle','导演意图','组合原理',
                                            '适用条件','叙事目的','剧情前提','镜头顺序')]
            shared.append(part.get('conditions',{}).get('recommended',[]))
            for branch in lib.usages(code):
                key=code,branch['键']
                title=card['名']+' '+branch['名称']
                self.titles[key]=title
                # 片名只索引到具体用法。普通描述不因片名中的“英雄”等词获得额外权重。
                reference=branch.get('片例') or lib.data['段内用法'].get(code,{}).get('片例')
                if reference:
                    self.references[key]=reference
                    for film,scene in re.findall(r'《([^》]+)》([^、]+)',reference):
                        self.films[film,scene].add(key)
                fields=[title,*shared,*(branch.get(f,'') for f in ('前提','触发','声画','揭示'))]
                terms=Counter(normalize(flat(fields)))
                self.length[key]=sum(terms.values())
                for token,freq in terms.items():
                    self.postings[token][key]=freq
        self.mean=sum(self.length.values())/len(self.length)

    def query(self,text):
        # 仅处理明确紧邻的否定。主体、知情差和许可仍须由导演核实。
        negative=set(re.findall(r'(?:没有|不要|不许|禁止|未|没|不|别)(?:再|曾)?(回头|发现|看到|看见|转身|后退|脚步声|回应|说话|听见)',text))
        for item in negative:
            text=text.replace(item,' ')
        scores=Counter()
        for term in sorted(set(normalize(text))):
            posting=self.postings.get(term)
            if not posting:
                continue
            idf=math.log((len(self.length)+1)/(len(posting)+.5))
            for key,tf in posting.items():
                scores[key]+=idf*tf*2.2/(tf+1.2*(.25+.75*self.length[key]/self.mean))
        blocked={k for k,title in self.titles.items() if any(
            re.search(r'(?<!不)(?<!没)(?<!未)'+re.escape(t),title) for t in negative)}
        return scores,blocked,sorted(negative)


@lru_cache(maxsize=1)
def text_index(lib):
    return TextIndex(lib)


def parse(lib,expr,raw):
    dims=dict(LABELS,目的='intention',信息='information_control',视角='perspective',空间='spatial_relationship')
    choices=[]
    unknown=[]
    avoid=[]
    lexer=shlex.shlex(expr,posix=True)
    lexer.whitespace+=',，'
    lexer.whitespace_split=True
    lexer.commenters=''
    for clause in lexer:
        match=re.fullmatch(r'(!?)([^=!~]+)(!=|=~|!~|=)(.+)',clause)
        if not match:
            need(not re.search('[=!~]',clause),'查询须写 维度=词 或单个待辨词')
            found=[(d,t) for (d,v),t in lib.lookup.items() if v==clause]
            if len(found)!=1:
                unknown.append(clause)
                continue
            dim,term=found[0]
            choices.append([dim+'='+term])
            continue
        prefix,label,op,value=match.groups()
        negative=prefix or op.startswith('!')
        if label=='条件' and negative:
            avoid.extend(value.split('|'))
            continue
        if label=='效果' and negative:
            label='信息控制'
        need(label in dims,'未知维度 '+label)
        dim=dims[label]
        terms=value.split('|')
        need(len(terms)<=8 and all(terms) and not re.search(r'[.*?()\[\]{}^$\\]',value),
             '只支持明确的词或用 | 并列，不执行任意正则')
        verified=[]
        for term in terms:
            word=lib.lookup.get((dim,term))
            if not word:
                need(not negative,'不能忽略未知禁项 '+term)
                unknown.append(term)
            else:
                verified.append(dim+'='+word)
        if negative:
            raw.setdefault('禁止效果',[]).extend(verified)
        elif verified:
            choices.append(list(dict.fromkeys(verified)))
    return choices,unknown,avoid


def explore(lib,args,base):
    need(isinstance(base,dict),'检索单应为对象')
    raw=deepcopy(base)
    raw.setdefault('禁止效果',[]).extend(args.禁止效果)
    if args.扩展:
        raw['扩展']=True
    if args.全匹配:
        raw['全匹配']=True
    need(not args.层 or not raw.get('检索范围') or set(args.层)<={v.split()[0] for v in raw['检索范围']},
         '探索不可扩大底单限定的层级')
    choices,unknown,avoid=parse(lib,' '.join([args.查 or '',*args.词]),raw)
    avoid=set(avoid+args.避开依赖)
    need(avoid<=lib.data['条件'].keys(),'未知依赖 '+str(sorted(avoid-lib.data['条件'].keys())))
    for effect in raw['禁止效果']:
        title,sep,value=effect.partition('=')
        need((LABELS.get(title),value) in lib.lookup if sep else ('information_control',title) in lib.lookup,
             '禁止效果未编码 '+effect)
    # 任选分支分别检索。同一维度的二选一不会被加成两个同时命中。
    inputs=[raw]
    for terms in choices:
        need(len(inputs)*len(terms)<=24,'任选组合超过 24，按节拍缩小范围')
        inputs=[dict(row,检索词=[*row.get('检索词',[]),v]) for row in inputs for v in terms]
    ideas=json.loads(args.联想 or '[]')
    need(isinstance(ideas,list) and len(ideas)<=3,'联想最多三项')
    goals=[item['目的'] for item in ideas]
    req=Request(inputs[0],lib)
    directed=bool(req.intent_terms or req.pins)
    if goals and not directed and not (req.raw.get('全匹配') or req.raw.get('取段')):
        inputs=[dict(raw,检索词=['叙事目的='+goal]) for goal in goals]
    need(not (unknown and raw.get('全匹配')),'全匹配须先辨清全部检索词 '+str(unknown))
    text=' '.join([args.自由描述 or '',*unknown]).strip()
    need(text or directed or goals,'请提供检索方向或自由描述')
    need(len(text)<=4000,'请限定到一段原戏')
    index=text_index(lib) if text else None
    # 明确以书名号开头或只输入已登记片名时，在该片的用法中按余下文字排序。
    title=re.match(r'^《([^》]+)》',text)
    film=title[1] if title else (text if index and any(f==text for f,_ in index.films) else None)
    description=text[title.end():] if title else ('' if film else text)
    scores,blocked,negated=index.query(description) if description else ({},set(),[])
    if film:
        # 片中有多处参照时，明确点出段落就只看这一处。其余描述沿用全文排序。
        words=set(normalize(description))
        scenes={scene:keys for (f,scene),keys in index.films.items() if f==film}
        named=[v for s,v in scenes.items() if words.intersection(normalize(s))]
        keys=set().union(*(named or scenes.values()))
        scores={k:scores.get(k,0) for k in keys}
    results={}
    for row in inputs:
        intent=row.get('directorial_intent',{})
        if isinstance(intent,dict) and 'intention' not in intent:
            main=next((v.partition('=')[2] for v in row.get('检索词',[]) if v.startswith('intention=')),None)
            if main:
                row['directorial_intent']=dict(intent,intention={'主目的':main})
        if unknown:
            row['必守']=[*row.get('必守',[]),'待辨检索词 '+'、'.join(unknown)]
    if args.深度:
        # 现场与全文补召回也按最终检索单检查主目的及适用边界。
        req=Request(inputs[0],lib)
    pending=[]
    if film and not scores:
        pending.append('电影场景库尚未收录《'+film+'》')
    conflict=[]
    df=Counter(t for labels in lib.effective.values() for t in labels) if args.稀缺度 or args.深度 else {}
    def allowed(key,row):
        if film and key not in scores:
            return False
        if key in blocked or avoid.intersection(row.get('依赖',())):
            return False
        for step in row.get('逐镜',[]):
            for route in step['路径']:
                if route['键']==step['选用'] and avoid.intersection(route.get('依赖',())):
                    return False
        return True

    strict=args.仅已核实 or raw.get('仅已核实',False)
    for item in inputs:
        data=lib.lookup_request(item,0,args.层,strict)
        pending.extend(data['待导演核对'])
        conflict.extend(data['冲突'])
        for level,table in data['分层'].items():
            for state,rows in table.items():
                if not isinstance(rows,list):
                    continue
                for row in rows:
                    key=row['编号'],row['用法']
                    if not allowed(key,row):
                        continue
                    prev=results.get(key)
                    if prev is None or (row['状态']!='排除',not row['待核'],row['得分'])>(
                            prev['状态']!='排除',not prev['待核'],prev['得分']):
                        results[key]=row
    # 指定卡、取段、全匹配和明确主目的不能从全文旁路扩大权限。
    fixed=req.pins or req.raw.get('全匹配') or req.raw.get('取段')
    layers=set(args.层 or req.layers or ['L1','L2','L3'])
    expand_clues=not fixed and not conflict and not strict
    if expand_clues:
        for key in sorted(scores,key=lambda k:(-scores[k],k)):
            code,branch=key
            if key in results or key in blocked or lib.cards[code]['层'] not in layers:
                continue
            option=next(b for b in lib.usages(code) if b['键']==branch)
            status=lib.assess(code,option,req,lib.labels_for(req,code,branch))
            if not allowed(key,status) or status['冲突']:
                continue
            status['状态']='待核'
            status['待核']=['仅全文线索，核主目的、肯否与适用前提',*status['待核']]
            results[key]=dict(编号=code,用法=branch,做法=option['名称'],得分=0,命中=[],**status)
    def rarity(row):
        return sum(math.log((len(lib.effective)+1)/(df[m['维度'],m['词']]+.5))
                   for m in row['命中'] if m['方式'] in ('标准','同义') and (m['维度'],m['词']) in df) if df else 0
    if args.深度:
        from 筛板 import distinctive,site_index,site_matches,slate,verified
        site={}
        known=verified(req)
        if known and not conflict and args.深度!='常规':
            deps=site_index(lib)
            for key in sorted(set().union(*(deps[c] for c in known))):
                code,branch=key
                if lib.cards[code]['层'] not in layers:
                    continue
                if key not in results:
                    if not expand_clues or film:
                        continue
                    if not distinctive(lib,(c for c in known if key in deps[c])):
                        continue
                    option=next(b for b in lib.usages(code) if b['键']==branch)
                    status=lib.assess(code,option,req,lib.labels_for(req,code,branch))
                    if not allowed(key,status) or status['冲突']:
                        continue
                    hits=site_matches(req,key,status,known,deps)
                    if not distinctive(lib,hits):
                        continue
                    status['状态']='待核'
                    status['待核']=['仅现场线索，核本拍目的与适用前提',*status['待核']]
                    results[key]=dict(编号=code,用法=branch,做法=option['名称'],得分=0,命中=[],**status)
                    site[key]=hits
                else:
                    site[key]=site_matches(req,key,results[key],known,deps)
        if film:
            for key,row in results.items():
                row['片例']=index.references[key]
                row['待核']=['请核对本场导演目的和片例的适用条件' if t=='未给可检索的意图或技术问题' else t for t in row['待核']]
        picks=[] if conflict else slate(lib,args,req,results,scores,site,rarity,normalize,film)
        return dict(深度=args.深度,创意筛板=picks,范围='探索建议，不能代替采用核对',联想=ideas,
                    待辨=[suggest(lib,v,limit=6) for v in unknown],否定线索=negated,避开依赖=sorted(avoid),
                    冲突=list(dict.fromkeys(conflict)),待导演核对=list(dict.fromkeys(pending)))
    def priority(key):
        row=results[key]
        return (not bool(row.get('主目的命中')),-row['得分'],-rarity(row),len(row['待核']),key)
    output={}
    recommended=[]
    for level in ('L3','L2','L1'):
        for state in ('可用','替代可用','待核','排除'):
            if state=='待核' and strict:
                continue
            pool=[k for k,v in results.items() if lib.cards[k[0]]['层']==level and v['状态']==state]
            if not pool:
                continue
            rank_a=sorted([k for k in pool if results[k]['得分']],key=priority)
            rank_b=sorted([k for k in pool if k in scores],key=lambda k:(-scores[k],k))
            fusion=Counter()
            for ordering in (rank_a,rank_b):
                for i,key in enumerate(ordering,1):
                    fusion[key]+=1/(60+i)
            def rank(key):
                row=results[key]
                return (not bool(row.get('主目的命中')),not bool(row['得分']),-fusion[key],priority(key))
            ordered=sorted(pool,key=rank)
            seen=set()
            unique=[]
            for key in ordered:
                if key[0] not in seen:
                    unique.append(key)
                    seen.add(key[0])
            rows=[]
            for key in (unique+[k for k in ordered if k not in unique])[:args.数量 or None]:
                row=results[key]
                info={name:row[name] for name in ('编号','用法','做法','得分','主目的命中','冲突','待核') if name in row}
                info['命中途径']=(['结构'] if row['得分'] else [])+(['全文'] if key in scores else [])
                if film:
                    info['片例']=index.references[key]
                if state!='排除' and not conflict:
                    recommended.append(((not bool(row['得分']),state=='待核',not bool(row.get('主目的命中')),
                                         -fusion[key],-row['得分'],key),key,state))
                rows.append(info)
            output.setdefault(level,{})[state]=rows
    picks=[]
    used=set()
    for _,key,state in sorted(recommended):
        if key[0] not in used:
            picks.append(dict(用法='@'.join(key),做法=results[key]['做法'],状态=state))
            used.add(key[0])
            if len(picks)==3:
                break
    if film:
        for notes in [pending,*(v['待核'] for v in results.values())]:
            notes[:]=['请核对本场导演目的和片例的适用条件' if t=='未给可检索的意图或技术问题' else t for t in notes]
    return dict(首读=picks,范围='探索建议，不能代替采用核对',联想=ideas,待辨=[suggest(lib,v,limit=6) for v in unknown],
                否定线索=negated,避开依赖=sorted(avoid),冲突=list(dict.fromkeys(conflict)),
                待导演核对=list(dict.fromkeys(pending)),分层=output)
