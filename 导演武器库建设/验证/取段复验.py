"""把每套镜序的非空原镜子集逐个送入检索。验证段内直达、最小性、对照以及换镜损失。"""
from collections import Counter
from itertools import combinations
from pathlib import Path
from hashlib import sha256
import sys
import json

HERE=Path(__file__).resolve().parent
BASE=HERE/'独立复核/逐镜限定'
sys.path.insert(0,str(HERE.parents[1]/'导演武器库/导演意图索引'))
from 拍法库 import Library
from 编目 import loads
from 检索单 import Request
from 段内用法 import validate_slots
from test_扩展 import trial


def validate():
    db=Library()
    frozen={}
    initial={}
    counts=Counter()
    watch={}
    changes={}
    tests=[]
    validate_slots(db.data,db.cards)
    for group in '甲乙丙':
        folder=BASE/group
        raw,judged=[loads((folder/t).read_text(encoding='utf8')) for t in ('输入.json','整理.json')]
        assert set(raw)==set(judged) and len(raw)==13 and not (frozen.keys()&raw.keys())
        for code,item in raw.items():
            assert item['原文']==db.source(code)
            assert set(item['直达'])==set(judged[code]['词位'])
        frozen.update(raw)
        initial.update(judged)
    assert len(frozen)==39 and sum(len(x['直达']) for x in frozen.values())==1002
    slots=db.data['段内用法']
    assert initial.keys()<=slots.keys()
    for k,v in slots.items():
        terms=v['词位']
        key=k+'@镜序'
        n=len(db.cards[k]['镜序'])
        expected={'='.join(pair) for pair in db.effective[key]-db.auxiliary(key)}
        assert set(terms)==expected
        original=initial[k]['词位'] if k in initial else {}
        amendments={}
        for t in sorted(original.keys()|terms.keys()):
            if original.get(t)!=terms.get(t):
                amendments[t]=dict(初读=original.get(t),现用=terms.get(t))
        if amendments:
            changes[k]=amendments
        counts.update(镜序=1,步骤=n,镜序直达词=len(terms),最少镜组=sum(len(r) for r in terms.values()),
                      必须多镜同取=sum(all(len(g)>1 for g in r) for r in terms.values()))
        independent=[]
        for idx in range(1,n+1):
            details=db.detail(k,step=idx)['本镜']
            assert set(details['可独立承接'])=={t for t,ids in terms.items() if [idx] in ids},(k,idx)
            independent.append(len(details['可独立承接']))
        rowcounts=Counter()
        for size in range(1,n+1):
            for subset in combinations(range(1,n+1),size):
                token=list(subset)
                q=dict(取段={k:token},全匹配=True)
                here=Request(q,db)
                seen=db.labels_for(here,k,'镜序')
                extra=set()
                for rule in db.data['边界']['片段'].get(k,[]):
                    if max(subset)<=rule.get('截止',n) and not set(rule.get('须含',[]))-set(subset):
                        extra.update(rule['增加'])
                assert extra<={'='.join(x) for x in seen}
                rowcounts['取段种类']+=1
                for t,groups in terms.items():
                    # 与程序的集合包含判断相独立，逐镜列表核验所有必需事件。
                    valid=any(all(num in subset for num in opt) for opt in groups) or t in extra
                    query=Request(dict(q,检索词=[t]),db)
                    score,reason,_=db.match(query,k,'镜序')
                    assert bool(score)==valid,(k,t,subset,groups,reason)
                    rowcounts['直达' if score else '止于段外']+=1
                for d,t in db.auxiliary(key):
                    if d+'='+t not in extra:
                        q_aux=Request(dict(q,检索词=[d+'='+t]),db)
                        assert not db.match(q_aux,k,'镜序')[0],(k,t,subset)
                        rowcounts['辅助不得全匹配']+=1
        assert rowcounts['取段种类']==2**n-1
        counts.update(rowcounts)
        watch[k]=dict(直达数=len(terms),各镜可独立入口数=independent,子集判别=dict(rowcounts))
        for path,lost in v.get('替换失效',{}).items():
            step,name=path.split('@')
            options=db.data['序列'][k]['替换']
            item=next(r for r in options if r['镜次']==int(step) and r['键']==name)
            for t in lost['词']:
                # 使用同一现场，固定原镜和替换路径，比较加入硬性目标前后各路径的判据。
                alone=db.scene(k,Request(dict(取段={k:[int(step)]}),db))['逐镜'][0]
                choice=next(a for a in alone['路径'] if a['键']==name)
                needed=set(choice['依赖'])
                q=trial(needed,取段={k:[int(step)]},技巧=[k])
                def compare(d):
                    form=Request(d,db)
                    step_result=db.scene(k,form)['逐镜'][0]
                    return next(x for x in step_result['路径'] if x['键']==name)
                avail=compare(q)
                pref=compare(dict(q,偏好=[t]))
                blocked=compare(dict(q,检索词=[t]))
                assert not avail['冲突'] and not avail['待核'],(k,name,t,avail)
                assert pref['冲突']==avail['冲突']
                assert any(t in note for note in blocked['冲突']),(k,name,t,blocked)
                assert item['代价'] and blocked['改法舍去']==lost
                tests.append(dict(序列=k,替换=path,现场条件=sorted(needed),委托=t,仅偏好时='可供比较',列为要求后=blocked['冲突']))
    return dict(冻结直达建议=1002,合计=dict(counts),逐套=watch,对初读的调整=changes,换法与偏好对照=tests,
                说明='穷举的是非空原镜次子集及其直达词。顺序固定。特定替换的效果按明列条件另验，不计作自动证明表演或成片效果。')


if __name__=='__main__':
    print(json.dumps(validate(),ensure_ascii=False,indent=2))
