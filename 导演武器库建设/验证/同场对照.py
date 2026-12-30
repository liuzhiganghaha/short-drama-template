"""同一个检索单分别限制为 L1 和 L1 加 L2。可另存两个只读阅读包供独立试写。"""
from pathlib import Path
import argparse
import copy
import hashlib
import json
import subprocess
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
TOOL=ROOT/'.agents/skills/ai-director/scripts/武器库.py'
sys.path.insert(0,str(ROOT/'导演武器库/导演意图索引'))
from 拍法库 import Library
from 检索单 import revise
from 编目 import loads
from test_拍法 import door,case

DB=Library()
def encode(o):
    return json.dumps(o,ensure_ascii=False,indent=2,sort_keys=True)+'\n'
def sha(o):
    return hashlib.sha256(encode(o).encode()).hexdigest()
def ranked(o,layer):
    return [r for state,rows in o['分层'][layer].items() if '可用' in state for r in rows]
def explain(r):
    return {k:r[k] for k in ('编号','用法','做法','触发','声画','揭示','依赖','失效','代价') if k in r}

BRIEF="""你是分镜导演，请仅按本目录的委托与资料给三场独立的小戏试拍。先考虑最直接的拍法，按实际需要取舍手头资料。没有场景图，室内同期，不加音乐或新台词。均为横屏，单机可换位，不能退机。不写图号、解释或心理状态进声画。

甲，案板。母女面对面包饺子。母亲从左向右递皮，女儿接稳。女儿起身从右出画。母亲照旧递第二张皮，手停了，收回来自己包。开场同框位置和近手的位置都能拍。离开后，直到手停住才可以再看清原来的空座，落在第4镜。全段共四镜。别解释为什么走。

乙，门口。她背对卧室门，正在扣好外套的扣子。门无声开了窄缝，外面有人持刀。要让观众在她毫无察觉时认出危险，不能认出来人，她继续扣。入口和她不能同框拍清，可在卧室里另拍门边，不许新增响声。两至三镜。

丙，廊道。两个人在说话，最后半句说完，并肩走了几步，一个留在柱前，另一个一直走过去。人物、柱和两端步道可见。只给一句话结束后的部分，关系渐远，不能宣布分手。不拍对切反应，最多两镜。

本目录的甲、乙、丙资料各含可用条目及相关原文。只在此目录写 交稿.json，UTF-8，格式示意 {"甲":{"声画":["第一镜只写看得见和听得见的事","第二镜"],"采用":"读过的资料如何采用、为何舍弃另一种","失效及替代":"一个现场失效信号，改法和损失"},"乙":{},"丙":{}}。三段格式一致。不要查其它资料或目录，不生成成片，不委托其他人。"""
def package(dst,name,raw,out,layers):
    dst.mkdir(exist_ok=True,parents=True)
    (dst/'委托.md').write_text(BRIEF+'\n',encoding='utf8')
    evidence={}
    for level in layers:
        for r in ranked(out,level):
            key=r['编号']+'@'+r['用法']
            evidence[key]=dict(本次可用=explain(r),原卡=DB.detail(key,body=True)['原文'])
    (dst/(name+'.json')).write_text(encode(evidence),encoding='utf8')
    return dict(条目=list(evidence),摘要=sha(evidence),底单=sha(raw))
def query(d,layers,live):
    out=DB.lookup_request(d,layers=layers)
    if live:
        cmd=[sys.executable,'-B',str(TOOL),'--查询','-']
        for x in layers:
            cmd+=['--层',x]
        v=subprocess.run(cmd,text=True,capture_output=True,input=encode(d),check=True)
        actual=json.loads(v.stdout)
        # 标准 JSON 序列化排序可能改变相同维度取词的先后，按实际 CLI 所收到的键序再比。
        assert actual==DB.lookup_request(json.loads(encode(d)),layers=layers)
        assert {t:[(r['编号'],r['用法']) for r in ranked(out,t)] for t in layers}=={
            t:[(r['编号'],r['用法']) for r in ranked(actual,t)] for t in layers}
    return out
def blind(now):
    folder=HERE/'对照'
    def read(name):
        return loads((folder/(name+'.json')).read_text(encoding='utf8'))
    original=read('阅读包摘要')
    assert hashlib.sha256((folder/'委托.md').read_bytes()).hexdigest()==original['委托摘要']==now['委托摘要']
    scripts={k:read(k) for k in ('杉','榆')}
    info=read('放行')
    comparison={}
    evidence={}
    for n,task in zip('甲乙丙',[4,7,12]):
        cards={}
        for side in scripts:
            pack=read('阅读包/'+side+'/'+n)
            index=original['写作包'][side][n]
            assert index['底单']==sha(case(task)) and index['摘要']==sha(pack)
            assert sorted(pack)==sorted(index['条目'])
            for key,item in pack.items():
                assert item['原卡']==DB.source(key.split('@')[0])
                ident=item['本次可用']
                assert ident['编号']+'@'+ident['用法']==key
            cards[side]=pack
        assert cards['杉']=={k:v for k,v in cards['榆'].items() if not k.startswith('MIX_')}
        extra=sorted(set(cards['榆'])-set(cards['杉']))
        assert bool(extra)==(n!='丙')
        comparison[n]=dict(两包共同单项=sorted(cards['杉']),仅榆增加=extra,
            本版与当时阅读包相同={x:now['写作包'][x][n]['摘要']==original['写作包'][x][n]['摘要'] for x in scripts})
    assert all(set(x)=={'杉','榆'} for x in zip(*info['来源'].values()))
    for label,order in info['来源'].items():
        exposed={}
        for n,side in zip('甲乙丙',order):
            item=info['分场匿名'][n+label]
            assert item=={k:v for k,v in scripts[side][n].items() if k!='采用'}
            for num,beat in enumerate(item['声画'],1):
                exposed[n+str(num)]=beat
        notes=[loads(line) for line in (folder/(label+'.jsonl')).read_text(encoding='utf8').splitlines()]
        assert len(notes)==len(exposed)==8 and [v['片段'] for v in notes]==list(exposed)
        for v in notes:
            assert v['依据'].strip() and v['依据'] in exposed[v['片段']]
            assert v['新看懂'].strip() and v['还不能确定'].strip()
        evidence[label]=dict(对应试写=order,逐段原文=len(notes),
                            初看={v['片段']:v['新看懂'] for v in notes})
    return dict(材料=comparison,初看核对=evidence,
                限制='冻结材料比对与逐句出处。独立取舍见对照/独立复核.md，文字初看不能证明成片更好。')

def run(target=None,live=False):
    if target is None:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            return run(Path(tmp),live)
    if target.exists() and any(target.iterdir()):
        raise ValueError('出包请用新目录，避免覆盖已有阅读包')
    report={'方式':'同一底单，命令行和函数复核' if live else '同一底单，检索函数复核',
            '同场':{},'同门':{},'写作包':{},'委托摘要':hashlib.sha256((BRIEF+'\n').encode()).hexdigest()}
    for i in range(1,21):
        d=case(i)
        a=query(d,['L1'],live)
        b=query(d,['L1','L2'],live)
        assert a['分层']['L1']==b['分层']['L1'] and 'L2' not in a['分层']
        for k in ('条件','信息事项','依据','检索依据','五问','必守','待导演核对','冲突'):
            assert a[k]==b[k]
        label=f'T{i:02}'
        report['同场'][label]=dict(底单=sha(d),单项相同=True,单项=[explain(r) for r in ranked(a,'L1')],
              新增组合=[explain(r) for r in ranked(b,'L2')],待核组合=[r['编号']+'@'+r['用法'] for r in b['分层']['L2'].get('待核',[])])
        if i in (4,7,12):
            key={4:'甲',7:'乙',12:'丙'}[i]
            for dst,out,layers in [('杉',a,['L1']),('榆',b,['L1','L2'])]:
                if target:
                    report['写作包'].setdefault(dst,{})[key]=package(target/dst,key,d,out,layers)
    # 一次改变同一事实的知情顺序。每支须实际读到原卡并可通过本场条件。
    base=door('观众领先')
    for role,branch in [('观众领先','插镜'),('人物领先','反应先行'),('同步发现','同步'),('持续未知','止于反应')]:
        d=door(role)
        assert revise(base,{'directorial_intent':{'information_control':d['directorial_intent']['information_control']}})==d
        out=query(d,['L2'],live)
        available=ranked(out,'L2')
        picked=next(r for r in available[:3] if r['用法']==branch)
        assert DB.detail(picked['编号']+'@'+branch,body=True)['原文']
        report['同门'][role]=dict(单=sha(d),采用=explain(picked),排除=[
            dict(编号=r['编号'],用法=r['用法'],原因=r['冲突']) for r in out['分层']['L2'].get('排除',[])])
    assert not report['同场']['T12']['新增组合'] and report['同场']['T12']['单项']
    report['冻结试写']=blind(report)
    return report
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--出包',type=Path)
    parser.add_argument('--命令行',action='store_true')
    opt=parser.parse_args()
    print(encode(run(opt.出包,opt.命令行)),end='')
