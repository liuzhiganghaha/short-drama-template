"""逐行核旧八维复核材料并按实际检索记录后续裁决。只读当前库和冻结数据。"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import argparse
import json
import sys

HERE=Path(__file__).resolve().parent
PRO=HERE/'独立复核/旧八维'
sys.path.insert(0,str(HERE.parents[1]/'导演武器库/导演意图索引'))
from 拍法库 import Library
from 编目 import loads
from 检索单 import Request
DIMS=dict(事件='narrative',关系='relationship',变化='emotional_arc',心理='psychology',
          情绪='emotion',场景='scene',节奏='rhythm',风格='style')


def get(p):
    return loads(p.read_text(encoding='utf8'))


def frozen():
    with ZipFile(PRO/'复核前标引.zip') as z:
        blob=z.read('决策索引.json')
        assert sha256(blob).hexdigest()=='24a5a1d3242583ad7ca3465d369851aee385eec8ad978b52fdf3582644692dc9'
        index=json.loads(blob)
        for name in z.namelist():
            if name.startswith('决策资料/'):
                assert index['资料'][Path(name).stem]==sha256(z.read(name)).hexdigest()
        rule=json.loads(z.read('决策资料/用法校正.json'))
        additions=json.loads(z.read('决策资料/附加用法.json'))
        mixes=json.loads(z.read('决策资料/组合.json'))
        result={}
        for code,c in index['卡'].items():
            if c['层']=='L1':
                names=['单项']+[b['键'] for b in additions.get(code,[])]
            elif c['层']=='L2':
                names=[b['键'] for b in mixes[code]['用法']]
            else:
                names=['镜序']
            for name in names:
                key=code+'@'+name
                old={d+'='+t for d,ls in c['标签'].items() for t in ls}
                changes=rule.get(key,{})
                result[key]=old-set(changes.get('撤',[]))|set(changes.get('补',[]))
        assert len(result)==384
        return result


def verify_additions(before,db):
    """从词进入真实筛选，不用指定卡号为结果加分。逐条抽掉依赖、改为否定或推断。"""
    counts=Counter()
    rows={}
    for key in sorted(db.effective.keys()-before.keys()):
        code,name=key.split('@',1)
        original=next(r for r in db.usages(code) if r['键']==name)
        needs=set(original['条件']).union(*(db.deps(t) for t in original['手段']))
        terms=db.effective[key]-db.auxiliary(key)
        goals=sorted(t for d,t in terms if d=='intention')
        others=sorted(d+'='+t for d,t in terms if d in DIMS.values())
        assert goals and others,key
        if db.cards[code]['层']=='L3':
            # 镜序按镜内实际分支求依赖。各支未知、反证和替换另由逐镜检查覆盖。
            plan=db.scene(code,Request({},db))
            needs={c for step in plan['逐镜'] for c in step['路径'][0]['依赖']}
            assert needs and all(s['路径'] for s in plan['逐镜'])
        elif not needs:
            # 没有额外物理依赖的用法仍须有可核对的剧情前提和撤用边界。
            assert original['前提'] and original['失效'] and original['手段'],key
            counts['无额外物理依赖']+=1
        def check(tokens,drop=None,no=None,hyp=None,ban=()):
            req=dict(检索词=tokens,全匹配=True,禁用=list(ban),
                     依据=[dict(编号='文',来源='现场实测',内容='单元试件。在值域边界临时假定这些条件，不代表实际现场。'),
                         dict(编号='猜',来源='导演推断',内容='想当然的可能性，不是事实。')],
                     条件=[dict(条件=n,状态='不具备' if n==no else '具备',
                              依据=['猜' if n==hyp else '文']) for n in sorted(needs-{drop})])
            layer=db.cards[code]['层']
            if layer=='L3':
                req['已核前提']=[key]
            out=db.lookup_request(req,layers=[layer],debug=True,limit=0)
            hits=out['核对'][layer]
            got=next((v for v in hits if v['编号']==code and v['用法']==name),None)
            assert got,(key,tokens,'全匹配未检出')
            return got
        goodset=('可用','替代可用')
        for tag in others:
            tokens=['intention='+goals[0],tag]
            value=check(tokens)
            assert value['状态'] in goodset and set(value['依赖'])==needs,(key,tokens,value)
            assert {m['维度']+'='+m['词'] for m in value['命中']}==set(tokens)
            counts['主目的与旧词逐对全匹配']+=1
        probes={}
        for cond in sorted(needs):
            if db.cards[code]['层']=='L3':
                # 单个条件失效也可由已证实的替换接管，不得继续使用原路径。
                for test in (check(tokens,no=cond),check(tokens,drop=cond),check(tokens,hyp=cond)):
                    used=[s for s in test['逐镜'] if cond in s['路径'][0]['依赖']]
                    assert used and all(s['路径'][0]['冲突'] or cond in s['路径'][0]['待核'] for s in used)
                counts['原镜实需各验三态']+=1
                continue
            off,unknown,h=check(tokens,no=cond),check(tokens,drop=cond),check(tokens,hyp=cond)
            assert off['状态']=='排除' and cond in str(off['冲突']),(key,cond,off)
            assert unknown['状态']==h['状态']=='待核' and cond in unknown['待核'] and cond in h['待核'],(key,cond,h)
            probes[cond]=dict(否定=off['冲突'],缺失=unknown['待核'],仅推断=h['待核'])
            counts['实需各验三态']+=1
        for banned in [code,*sorted(set(original['手段'])-{code})]:
            got=check(tokens,ban=[banned])
            assert got['状态']=='排除' and banned in str(got['冲突']),(key,banned,got)
            counts['逐项禁用']+=1
        rows[key]=dict(主目的=goals[0],原维直达=others,逐项反证=probes,禁止调用后='排除')
    return dict(新增用法=len(rows),统计=dict(counts),命中及反证=rows)


def verify(dimensions):
    before=frozen()
    db=Library()
    assert before.keys()<=db.effective.keys()
    totals=Counter()
    result={}
    for title in dimensions:
        d=DIMS[title]
        src=PRO/title
        given,answers=get(src/'输入.json'),get(src/'判读.json')
        assert len(given)==len(answers)==len(before)
        words=db.vocab[d]
        expected={name:{k.split('=',1)[1] for k in fields if k.startswith(d+'=')} for name,fields in before.items()}
        assert {r['用法']:set(r['词']) for r in given}==expected
        assert {v['用法'] for v in answers}==before.keys()
        count=Counter()
        start=Counter()
        accepted=Counter()
        diff={}
        for item in answers:
            key=item['用法']
            assert item['判断'].strip()
            raw=expected[key]
            used=item['直达']+item['仅辅助']+item['撤']
            assert set(used)==raw and len(used)==len(raw)
            assert not set(item['补'])&raw and (set(item['补'])|raw)<=words.keys()
            assert len(item['补'])==len(set(item['补']))
            count.update(原标=len(raw),直达=len(item['直达']),辅助=len(item['仅辅助']),撤=len(item['撤']),补=len(item['补']))
            start.update(item['直达']+item['补'])
            related={t for dim,t in db.effective[key] if dim==d}
            aux={t for dim,t in db.auxiliary(key) if dim==d}
            assert aux<=related,key
            decision=db.data['用法校正'][key]['分维判断'][d]
            assert decision.strip()
            direct=related-aux
            accepted.update(direct)
            if direct!=set(item['直达']+item['补']) or aux!=set(item['仅辅助']):
                diff[key]=dict(建议直达=item['直达']+item['补'],现直达=sorted(direct),
                               建议辅助=item['仅辅助'],现辅助=sorted(aux),原判断=item['判断'],现判断=decision)
        check={}
        for word in words:
            entry=db.word(d,word)
            strong=set(entry['直接用法'])
            weak=set(entry['仅辅助'])
            assert strong and strong.isdisjoint(weak)
            query=Request(dict(检索词=d+'='+word,全匹配=True),db)
            matches={key for key in db.effective if db.match(query,*key.split('@',1))[0]}
            assert strong==matches,(d,word,sorted(matches^strong))
            check[word]=dict(冻结直达建议数=start[word],现直达=len(strong),仅辅助=len(weak),
                            后补直达=sorted(strong-before.keys()),独立建议未覆盖时的去向=sorted(strong) if not start[word] else [])
        totals.update(count)
        result[title]=dict(词数=len(words),复核统计=dict(count),补证前缺口=sorted(words.keys()-start.keys()),
                           逐用法调整=diff,全匹配逐词反查=check)
    return dict(覆盖维度=list(dimensions),冻结用法=len(before),现用法=len(db.effective),合计=dict(totals),逐维=result,补充用法再查=verify_additions(before,db),
                范围='直达指独立提供该词的表现办法，仍须按剧情与条件筛选。补证前按独立初读加建议补词计算。')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--维度',choices=DIMS,action='append')
    print(json.dumps(verify(ap.parse_args().维度 or DIMS),ensure_ascii=False,indent=2))
