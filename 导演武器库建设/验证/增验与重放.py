"""自然委托只核已有原记录。重放使用当前程序和原请求，不改写首次交稿或进程。"""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from copy import deepcopy

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
HOME=HERE/'联调'
PLUS=HOME/'增验'
ENTRY=ROOT/'.agents/skills/ai-director/scripts/武器库.py'
sys.path.insert(0,str(ROOT/'导演武器库/导演意图索引'))
from 拍法库 import Library
from 检索单 import revise
DB=Library()
def load(p):
    return json.loads(p.read_text(encoding='utf8'))
def events(p):
    return [json.loads(x) for x in (p/'进程.jsonl').read_text(encoding='utf8').splitlines()]
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def text(p):
    return p.read_text(encoding='utf8')
def invoke(*args,raw=None):
    proc=subprocess.run([sys.executable,'-B',str(ENTRY),*args],text=True,capture_output=True,
            input=json.dumps(raw,ensure_ascii=False) if raw is not None else None,timeout=30)
    assert not proc.returncode,proc.stderr[:280]
    return json.loads(proc.stdout)
def replay(base,patch):
    with TemporaryDirectory() as d:
        p=Path(d)/'原单.json'
        p.write_text(json.dumps(base,ensure_ascii=False),encoding='utf8')
        got=invoke('--基于',str(p),'--查询','-','--调试',raw=patch)
    assert got['修订后检索单']==revise(base,patch)
    recomputed=DB.lookup_request(got['修订后检索单'],debug=True)
    assert all(got[k]==v for k,v in recomputed.items())
    return got
def evidence():
    result={}
    for name,seconds in [('白桦','17.2'),('山桃','15.5'),('凌霄','16 秒'),('栀子','23.6')]:
        loc=PLUS/name
        proof=events(loc)
        order=text(loc/'委托.md').split('\n\n',1)[-1]
        shot=text(loc/'交稿.md')
        assert not re.search('武器库|检索|查库|技法库|--查询|MIX_|SEQ_',order),name
        assert seconds in shot and not re.search(r'[A-Z_]{3,}_\d{3}|武器库\.py|technique\.py|--查询|--展开',shot)
        reads,queries,shared,pre,errs,revision=[],[],[],[],[],[]
        for i,r in enumerate(proof,1):
            args=r['参数']
            assert len(r['摘要'])==64 and len(r['程序摘要'])==64
            if r['退出']:
                errs.append([i,r['退出'],r.get('状态',r.get('错误','').split('\n')[0])])
                continue
            if r['工具']=='technique.py' and '--read' in args:
                assert r['正文摘录'] and r['返回字数']>100
                shared.append(i)
            if '--预检' in args:
                pre.append(i)
            if '--查询' in args:
                assert r.get('输入') and r['返回'] and any(s for s in r['返回'].values())
                queries.append(i)
                if '--基于' in args:
                    revision.append(i)
            if '正文' in r:
                k,size,prefix=r['正文']
                actual=DB.source(k)
                assert actual.startswith(prefix) and len(actual)==size and '--正文' in args,(name,i,k)
                reads.append([i,k,size])
        assert shared
        if name=='白桦':
            assert not reads and not queries and [x[1] for x in errs]==[3,3] and min(shared)>2
            assert all(x in shot for x in ['侧幕','铃','前轮'])
        elif name=='山桃':
            assert not reads and not queries and len(shared)==len(proof)
        else:
            assert queries and reads and min(queries)<reads[0][0]
            assert all(any(q<i for q in queries) for i,k,n in reads)
            assert any(k in str(proof[j-1]['返回']) for i,k,n in reads for j in queries if j<i)
            if name=='栀子':
                assert [e[0] for e in errs]==[2,16]
                assert '末音过去' in shot and '9.7–11.7' in shot and '11.7–12.6' in shot
                lines=re.findall(r'："([^"]+)"',order)
                assert len(lines)==7 and all(t in shot for t in lines)
                assert lines==re.findall(r'^> [^：\n]+：(.+)$',shot,re.M)
        result[name]=dict(稿面秒数=seconds,委托未提示检索=True,原日志=digest(loc/'进程.jsonl'),委托=digest(loc/'委托.md'),
                          交稿=digest(loc/'交稿.md'),事件=len(proof),成功预检行=pre,成功查询行=queries,增量行=revision,
                          原文行编号字数=reads,正文次数=len(reads),正文编号数=len({k for i,k,n in reads}),
                          专业正文命令行=shared,首次报错或缺库=errs,首末时间=[proof[0]['时间'],proof[-1]['时间']])
    assert text(PLUS/'山桃/委托.md').split('\n\n',1)[1]==text(PLUS/'凌霄/委托.md').split('\n\n',1)[1]
    viewers=load(PLUS/'四位初看.json')['初看']
    for v in viewers:
        manuscript=text(PLUS/v['版本']/'交稿.md')
        group=v['顺序']
        assert len(group)==3 and all(s['回信'] and s['放行'] in manuscript for s in group)
        where=[manuscript.index(s['放行']) for s in group]
        assert where==sorted(where)
        assert '救护车' not in group[0]['放行'] and '轿车' in group[1]['放行'] and '救护车' in group[2]['放行']
        if '救护车' in v['委托']:
            assert '救护车' in group[0]['回信']
    assert len(viewers)==4
    result['盲看']=dict(轮次=sum(len(v['顺序']) for v in viewers),初看者=[v['初看者'] for v in viewers],
        范围='逐段声画与交稿原文一致。人工比较见测试报告，文字初看不能替代成片观影。')
    return result

def repairs():
    a02=events(HOME/'A02')
    base,update=a02[4]['输入'],a02[25]['输入']
    assert a02[25]['退出']==2 and '后退通道'==update['条件'][0]['条件']
    present={}
    for field in ['版本','请求编号','两者','明确更正']:
        patch=deepcopy(update)
        if field=='版本':
            del patch['请求编号']
        if field=='请求编号':
            del patch['版本']
        if field=='明确更正':
            patch['条件'][0].update(更正依据=['意2'],更正理由='按同一厨房机位的新现场说明更正原退机空间')
        out=replay(base,patch)
        condition=out['条件']['后退通道']
        assert condition['状态']==('不具备' if field=='明确更正' else '冲突')
        if field=='明确更正':
            assert condition['记录'][0]['被更正']==['意4']
        choices={r['用法']:r for r in out['核对']['L2'] if r['编号']=='MIX_007'}
        assert choices['默认']['状态']=='排除' and not choices['切回']['冲突']
        assert '后退通道' in str(choices['默认']['冲突'])
        assert out['请求编号']==patch.get('请求编号',base['请求编号'])
        present[field]=dict(修改=patch,退路=condition['状态'],原用法=choices['默认']['冲突'],切回=choices['切回']['状态'],
                           切回仍待核=choices['切回']['待核'],变化数=len(out['变化']),按依赖复用=len(out['复用条件核对']))
    result={'A02':dict(首轮原单行=5,修订单行=26,首轮退出=a02[25]['退出'],重放=present)}
    a05=HOME/'A05'
    original=load(a05/'底单.json')
    patch=load(a05/'变化.json')
    manual=load(a05/'补全节奏.json')
    out=replay(original,patch)
    full=out['修订后检索单']
    assert full==replay(original,manual)['修订后检索单']
    assert full['directorial_intent']['rhythm']==manual['directorial_intent']['rhythm']
    assert '1.2秒' in full['依据'][-1]['内容'] and full['依据'][:-1]==original['依据']
    assert all(full[field]==original[field] for field in original if field not in ['依据','directorial_intent'])
    assert all(full['directorial_intent'][t]==v for t,v in original['directorial_intent'].items() if t!='rhythm')
    assert '1.2' in text(a05/'交稿.md') and not out['受影响镜次']
    result['A05']=dict(修改=patch,其余五问范围和锁定不变=True,等于原人工补全=True,
                      新节奏=full['directorial_intent']['rhythm'],锁定=full['锁定'],受影响序列步骤=out['受影响镜次'],
                      说明='1.2 秒是明确的创作约束，保存在新增依据和交稿中。时长本身没有自动写回制作稿。')
    assert invoke('--词表','--维度','导演意图')==invoke('--词表','--维度','intention')
    # 对新版自然委托的保留输入重放，包括旧版本拒收的仅换检索词。
    for who in ('凌霄','栀子'):
        path=PLUS/who
        probes=[]
        for i,r in enumerate(events(path),1):
            args=r['参数']
            if '--查询' not in args:
                continue
            query=path/Path(args[args.index('--查询')+1]).name
            raw=r['输入']
            if '--基于' in args:
                origin=load(path/Path(args[args.index('--基于')+1]).name)
                out=replay(origin,raw)
                if who=='栀子' and i==16:
                    new=out['修订后检索单']['directorial_intent']['narrative']
                    assert new['先后']==origin['directorial_intent']['narrative']['先后']
                    assert new['检索词']==raw['directorial_intent']['narrative']['检索词']
            else:
                out=invoke('--查询','-','--调试',raw=raw)
            probes.append(dict(原行=i,原退出=r['退出'],重放退出=0,本地底稿相同=query.exists() and load(query)==raw,
                  已知词=[m['标准词'] for m in out['词义']],未映射=[m['原词'] for m in out['未映射']],
                  仍待导演核对=out['待导演核对'],冲突=out['冲突'],可用项或待核={t:[u['编号']+'@'+u['用法']
                    for u in l if u['状态']!='排除'][:3] for t,l in out['核对'].items()}))
        result[who]=probes
    return result

if __name__=='__main__':
    print(json.dumps(dict(增验=evidence(),修订重放=repairs(),口径='首次委托按当时旁录计，重放为当前版本程序测试，未混用。'),
                           ensure_ascii=False,indent=2))
