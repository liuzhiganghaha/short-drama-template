"""真实台账、冻结快照、原卡、编目与程序相互核对。使用扩充编号时，基线口径绝不随新增数移动。"""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile
import json
import re
import sys
from urllib.parse import unquote
from 底表 import ROOT,BASE,HERE,sheets

LIB=ROOT/'导演武器库'
I=LIB/'导演意图索引'
sys.path.insert(0,str(I))
from 编目 import LABELS, DIMS, REL, loads, validate, technique_deps
from 拍法库 import Library
from 检索单 import Request
from 填单 import blank
import 检索 as old

db=Library()
data=db.data
cards=db.cards
book=sheets()
rows=lambda n:book[n][3:]
byid={r[0]:r for r in rows('逐卡核对')}
frozen=set(byid)
new=set(cards)-frozen
old_ids={level:{k for k,v in byid.items() if v[2]==level} for level in ['L1','L2','L3']}
report={}
split=lambda x:set(filter(None,x.split('、')))-{'无已列条件','无'}
def check(test,*why):
    if not test:
        raise ValueError('核对失败 '+str(why)[:550])


def sources():
    manifest=(BASE/'基线/原卡176.sha256').read_text().splitlines()
    files=dict((name,h) for h,name in (x.split('  ',1) for x in manifest))
    check(set(files)=={byid[k][-1] for k in old_ids['L1']},'清单对应')
    snapshot=next((BASE/'基线').glob('原始知识库*.zip'))
    updated=[]
    supplements=[]
    unchanged=[]
    with ZipFile(snapshot) as z:
        check(len(z.namelist())==len(set(z.namelist()))==409,'快照')
        for name in z.namelist():
            path=ROOT/name
            raw=z.read(name)
            current=path.read_bytes()
            if name in files:
                check(sha256(raw).hexdigest()==files[name] and raw==current,name)
            if current==raw:
                unchanged.append(name)
                continue
            if path.name in ('README.md','统一标签词典.md'):
                # 两份入口文档允许插入新行，逐行比对原文。追逐词条另加三个同义词。
                lines=iter(current.decode().replace('追赶、追逐戏、追逃戏、追逃、追人','追赶、追逃').splitlines(True))
                check(all(line in lines for line in raw.decode().splitlines(True)),name,'原行或顺序改变')
                supplements.append(dict(路径=name,增补行数=len(current.splitlines())-len(raw.splitlines())))
                continue
            if path.suffix=='.json' and (path.parent.name=='补充卡' or path.name=='现场资料.json'):
                x,y=loads(raw),loads(current)
                check(set(x)<set(y) and set(y)-set(x)<=new,name,'新增键')
                check(all(x[k]==y[k] for k in x) and current.startswith(raw[:-3]),name,'仅尾部追加')
                supplements.append(dict(路径=name,增加=sorted(set(y)-set(x))))
            else:
                check(path.name in ['专业复核清单.md','基础索引.md','第三阶段标签清单.tsv','第四阶段技巧ID.tsv',
                                    '三层调用.md','八维标签.md','单帧与现场.md','技巧目录.md','旧编号.md'],name)
                updated.append(name)
    check(len(files)==176 and len(frozen)==271 and len(book)==11,'旧数')
    check(frozen<=cards.keys(),'缺少历史编号')
    for k in new:
        c=cards[k]
        check(c['层'] in old_ids and (c['层']=='L1' or c.get('案例')), k,'新增卡或案例')
        check(c['层']=='L1' or k in data[{'L2':'组合','L3':'序列'}[c['层']]],k,'缺少决策资料')
    report['快照']=dict(原件数=409,原卡逐字节=len(files),原文件逐字节=len(unchanged),原对象保留并尾部增加=supplements,
                       旧派生重建=updated,本轮新增主卡=sorted(new),压缩包哈希=sha256(snapshot.read_bytes()).hexdigest())
    check(len(unchanged)+len(updated)+len(supplements)==409,'分类')


def links():
    upper=defaultdict(set)
    optional=defaultdict(set)
    paths={str((LIB/c['路径']).resolve()):k for k,c in cards.items()}
    check(len(paths)==len(cards),'路径唯一')
    counts=Counter()
    edges=Counter()
    def refs(p):
        ids=[]
        for url in re.findall(r'\]\(([^)]*)\)',p.read_text()):
            if url.startswith(('https://','http://','#')):
                continue
            q=(p.parent/unquote(url.split('#')[0])).resolve()
            check(q.exists(),p,url)
            if str(q) in paths:
                ids.append(paths[str(q)])
        return ids
    for k,c in cards.items():
        check(db.source(k)==(LIB/c['路径']).read_text(),k)
        check(db.resolve(c['名'])==k and all(db.resolve(t)==k for t in [*c['别称'],*c['旧号']]),k,'原号别称')
        for dest in c.get('组件',[]):
            upper[dest].add(k)
        for shot in c.get('镜序',[]):
            counts['L3默认引用']+=len(shot)
            for dest in shot:
                upper[dest].add(k)
        if c.get('可选号'):
            optional[c['可选号']].add(k)
            counts['L3原可选']+=1
        if '案例' in c:
            case=LIB/c['案例']
            check(case.read_text()==db.source(k,True) and case.stem.startswith(k),k,'案例')
            mentioned=refs(case)
            check(k in mentioned,k,'案例反向引用')
            counts['案例']+=1
            counts['案例链接至卡']+=len(mentioned)
            card_refs=refs(LIB/c['路径'])
            if c['层']=='L2':
                check(set(c['组件'])<=set(card_refs),k,'主卡到组件')
        if c['层']=='L1':
            check(k in loads(next((LIB/'原子技巧标准/补充卡').glob(c['库']+'.json')).read_text()),k)
        relations=db.links(k)
        for attr,kind in [('搭配','compatible_with'),('替代','alternative_to'),('组件','contains')]:
            for target in c.get(attr,[]):
                check(target in cards and target!=k,k,attr,target)
                options=[v for v in relations if (v['起点'],v['关系'],v['目标'])==(k,kind,target)]
                check(options,k,attr,target,'缺失反查')
                if attr=='组件':
                    check(all(v.get('角色与移除') for v in options),k,target)
                elif cards[target]['层']=='L2':
                    check(all('分支核对' in v and '所需' not in v for v in options),k,target,'可选上浮')
                edges[('原' if k in frozen else '新增')+attr]+=1
    for k,v in byid.items():
        c=cards[k]
        check((c['名'],c['层'],'导演武器库/'+c['路径'])==(v[1],v[2],v[-1]),k,v[1:3])
        check((upper[k]&frozen)==split(v[13]) and (optional[k]&frozen)==split(v[14]),k,upper[k]^split(v[13]),optional[k]^split(v[14]))
    check([edges[k] for k in ['原搭配','原替代','原组件']]==[704,528,164],'旧引用',edges)
    check(sum('案例' in cards[k] for k in frozen)==95 and
          sum(len(s) for k in old_ids['L3'] for s in cards[k]['镜序'])==363 and
          sum('可选号' in cards[k] for k in old_ids['L3'])==39,'冻结引用数')
    check(counts['案例']==len(data['组合'])+len(data['序列']) and counts['L3原可选']==len(data['序列']),counts)
    detailed=Counter(v[1] for v in data['关系'])
    check(set(detailed)==set(REL),'八型')
    for a,r,b,*rest in data['关系']:
        check(len(rest)==5 and all(rest),a,r,b)
        check(any(e['起点']==a and e['目标']==b and e['关系']==r for e in db.links(a)),a,b)
        if b in cards:
            check(any(e['起点']==a and e['目标']==b and e['关系']==r for e in db.links(b)),b,a)
    report['原件及引用']=dict(**counts,**edges,旧卡核路径与上下层=len(frozen),具体辨析=dict(detailed))


def dictionary():
    template=blank()['directorial_intent']
    check(list(template)==list(DIMS),'模板')
    dim_rows=[r[1].replace('情绪与状态变化','情绪变化') for r in rows('十二维定义')]
    check(dim_rows==list(DIMS.values()),dim_rows)
    trial={r[0] for r in rows('二十卡试标')}
    check(trial=={k for k,r in byid.items() if r[4]=='试点'} and
          Counter(cards[k]['层'] for k in trial)=={'L1':12,'L2':5,'L3':3},'试标')
    check(all(set(data['组合'][k]['组件'])==set(cards[k]['组件']) for k in trial&old_ids['L2']),'试点组件')
    db0=old.load()
    old.validate(*db0)
    cards0=db0[0]
    all_terms=Counter()
    aliases=Counter()
    connected=0
    new_count=Counter()
    reverse=0
    seen=set()
    for row in rows('词典去向'):
        d,t=LABELS[row[1]],row[2]
        w=db.vocab[d][t]
        check((d,t) not in seen and (w['组'],w['判据'])==(row[3],row[4]),d,t,'判据')
        seen.add((d,t))
        hits=[{k for k in ids if t in cards[k]['标签'][d]} for ids in old_ids.values()]
        check([len(x) for x in hits]==[int(x) for x in row[8:11]],d,t,'引用计数',list(map(len,hits)),row[8:11])
        check(hits[1]==split(row[16]) and hits[2]==split(row[17]),d,t,'来源编号',row[16:18])
        extra={'追逐戏','追逃戏','追人'} if (d,t)==('scene','追逐') else set()
        check(set(w['别称'])==split(row[11])|extra,d,t,'同义词')
        refs={LABELS[p.split('=')[0]]+'='+p.split('=',1)[1] for p in split(row[12])}
        check(refs==set(w['关联']),d,t,'关联',refs,w['关联'])
        connected+=len(refs)
        for term in w['别称']:
            check(db.lookup.get((d,term))==t,d,t,term)
        all_terms[d]+=1
        aliases[d]+=len(split(row[11]))
    added={('scene',t) for t in ['手机通信','双人争吵','双人交谈','肢体冲突']}
    check(seen|added==set(cards0.vocab.entries) and len(seen)==397 and sum(aliases.values())==706,'词数')
    empty=[]
    for d,table in db.vocab.items():
        for t,row in table.items():
            w=db.word(d,t)
            by_usage={key for key,tags in db.effective.items() if (d,t) in tags}
            check(by_usage==set(w['按用法']) and w['直接用法'],d,t,'缺直接用法')
            if not by_usage:
                empty.append(d+'='+t)
            def query(word):
                return Request(dict(检索词=d+'='+word),db)
            req=query(t)
            check(set(req.terms)=={(d,t)},d,t)
            for alias in row['别称']:
                check(set(query(alias).terms)==set(req.terms),d,t,alias)
            matched={k for k in db.effective if db.match(req,*k.split('@',1))[0]>0}
            check(matched==by_usage,d,t,'正反向不符')
            for target in row['关联']:
                if '=' in target:
                    group,label=target.split('=',1)
                else:
                    group,label=d,target
                check(label in db.vocab[group],d,t,target)
            if d in data['坐标']:
                new_count[d]+=1
            reverse+=len(matched)
    check(not empty,'无入口',empty)
    for t in set(data['同形词'])|set(data['边界']['新增同形']):
        groups=[d for d,v in db.vocab.items() if t in v]
        check(len(groups)>=2 and all(db.word(d,t).get('跨维辨析') for d in groups),t)
        for d1 in groups:
            for d2 in groups:
                if d1>=d2:
                    continue
                req=Request(dict(检索词=[d1+'='+t,d2+'='+t],扩展=True,全匹配=True),db)
                for name,tags in db.effective.items():
                    score=db.match(req,*name.split('@'))[0]
                    check(bool(score)==({(d1,t),(d2,t)}<=tags-db.auxiliary(name,req)),name,d1,d2,t)
    report['词表']=dict(旧词分维=dict(all_terms),旧同义分维=dict(aliases),旧关联=connected,叙事分流=len(data['旧词分流']),
        原同形=len(data['同形词']),新增同形=len(data['边界']['新增同形']),新增分维=dict(new_count),
        新别称=sum(len(row['别称']) for table in data['坐标'].values() for row in table.values()),
        十二维逐用法精确反查=reverse,原词有旧卡但具体新用法没有直接命中=empty,二十卡试标=sorted(trial))


def original_deps(k):
    c=cards[k]
    if c['层']=='L3':
        members={m for shot in c['镜序'] for m in shot}
    else:
        members=c.get('组件',[])
    return set(c['依赖']).union(*(original_deps(m) for m in members))


def physical():
    counts=Counter()
    required={k:original_deps(k) for k in frozen}
    for k,needs in required.items():
        check(needs==split(byid[k][9]),k,needs,byid[k][9])
    check({row[0] for row in rows('现场与素材')}=={k for k,v in data['条件'].items() if v['来源']=='原库'},'87原条件')
    for row in rows('现场与素材'):
        name=row[0]
        actual=[{k for k in ids if name in required[k]} for ids in old_ids.values()]
        check(list(map(len,actual))==list(map(int,row[4:7])),name,'三层原条件',list(map(len,actual)),row[4:7])
        check(actual[0]==split(row[11]),name,'单项原号')
        direct={k for k in old_ids['L2'] if name in cards[k]['依赖']}
        check(direct==split(row[7]),name,'组合另需',direct,split(row[7]))
        for i,a in enumerate(actual,1):
            counts['L%d原条件引用'%i]+=len(a)
    for name in data['条件']:
        for state in ['具备','不具备','待核','冲突','无关']:
            queried=Request(dict(依据=[dict(编号='样',来源='音轨' if name=='前场原声' else '现场实测',内容='状态机测试，非实测，无真实音轨')],
                                 条件=[dict(条件=name,状态=state,依据=['样'])]),db)
            status=db.conditions(queried,[],[name])
            check(bool(status['冲突'])==(state in ('不具备','冲突')),name,state)
            check(bool(status['待核'])==(state in ('待核','无关')),name,state)
            counts['五态']+=1
        for unknown in ('未知条件','导演推断'):
            probe=Request(dict(依据=[dict(编号='样',来源=unknown,内容='保留未知')],条件=[dict(条件=name,状态='具备',依据=['样'])]),db)
            check(probe.conditions[name]['状态']=='待核',name,unknown)
            counts['未知不晋级']+=1
    report['现场']=dict(原条件=87,增补=len(data['条件'])-87,**counts)


def branches():
    counts=Counter()
    roles=Counter()
    use=Counter()
    checked=set()
    def req(ok,bad=(),bans=()):
        return SimpleNamespace(banned=set(bans),conditions={k:{'状态':'不具备' if k in bad else '具备'} for k in ok})
    for row in rows('组合组件'):
        k,_,target,name=row[:4]
        x=data['组合'][k]
        check((k,target) not in checked and cards[k]['名']==row[1] and cards[target]['名']==name,k,target)
        checked.add((k,target))
        check(split(row[6])==set(cards[target]['依赖']),k,target,'原组件条件',row[6])
        role,why=x['组件'][target]
        roles[role]+=1
        check(why and x['保住'] and x['判断'],k,target,'移除理由')
        use[x['定位']]+=1
    check(checked=={(k,t) for k,v in data['组合'].items() if k in frozen for t in v['组件']} and len(checked)==164,'原组件')
    variants=[]
    for k,c in cards.items():
        tag=c['层']
        for b in db.usages(k):
            key=b['键']
            full=k+'@'+key
            check(db.detail(full)['选定用法']['键']==key,full,'按需展开')
            check(any(d=='intention' for d,t in db.effective[full]-db.auxiliary(full)),full,'缺直接主目的')
            if tag=='L3':
                continue
            tools=set(b['手段'])
            deps=set(b['条件']).union(*(technique_deps(t,cards,data['边界']) for t in tools))
            normal=db.conditions(req(deps),tools,b['条件'])
            check(not normal['冲突'] and not normal['待核'] and set(normal['依赖'])==deps,full,normal)
            counts[tag+'用法实检']+=1
            for need in deps:
                off=db.conditions(req(deps,[need]),tools,b['条件'])
                maybe=db.conditions(req(deps-{need}),tools,b['条件'])
                check(off['冲突'] and need in maybe['待核'],full,need,'缺前提')
                counts['实需逐个否定与未知']+=1
            for m in sorted(tools):
                off=db.conditions(req(deps,bans=[m]),tools,b['条件'])
                check('禁用 '+m in off['冲突'],full,m,'禁用手段')
                counts['实用手段逐一禁用']+=1
            if tag=='L1':
                for additional in b.get('替代另需',[]):
                    extra=db.conditions(req([],bad=[]),[b['替代']],b['替代另需'])
                    check(additional in extra['待核'],full,'替代的局部前提',additional)
                    counts['替代额外前提']+=1
                check(cards[b['替代']]['层']=='L1' and b['代价'] and b['替代']!=k,full)
                continue
            mix=data['组合'][k]
            for m in mix['组件']:
                out=db.conditions(req(deps,bans=[m]),tools,b['条件'])
                check(bool(out['冲突'])==(m in tools),full,m,'原组件移除与分支实际使用不一致')
                counts['分支逐一移除原组件']+=1
            for m in b['可选']:
                check(m not in tools,full,m)
                opt=set(db.deps(m))
                for need in opt-deps:
                    denied=req(deps|opt,[need])
                    check(db.conditions(denied,tools,b['条件'])==normal and db.conditions(denied,[m],[])['冲突'],full,m,need)
                    counts['可选条件不向主支传播']+=1
            variants.append(dict(编号=full,使用=sorted(tools),未取原件=sorted(set(mix['组件'])-tools),
                                 另可选=b['可选'],实需=sorted(deps)))
    report['分支验证']=dict(组合定位=dict(Counter(v['定位'] for v in data['组合'].values())),原组件角色=dict(roles),**counts,分支=variants)


def old_catalog():
    check(len(rows('验收用例'))==20 and len(rows('命令实测'))==32 and len(rows('入口联调'))==8,'验收计数')
    check(all((HERE/'检索单'/(r[0]+'.json')).is_file() for r in rows('验收用例')),'检索单')
    for row in rows('入口联调'):
        name=row[0]
        p=HERE/'联调'/name
        check((p/'委托.md').exists() if name!='A07' else p.with_suffix('.json').exists(),name)
    report['台账']=dict(工作页=len(book),业务行={name:len(t)-3 for name,t in book.items() if name!='开工导航'},
                    说明='底表逐行核原件、词义、条件与引用。执行计划、项目场景、命令和调度的逐例证据另见复验工作簿。')


if __name__=='__main__':
    sources()
    links()
    dictionary()
    physical()
    branches()
    old_catalog()
    validate(data,cards,False)
    print(json.dumps(report,ensure_ascii=False,indent=2))
