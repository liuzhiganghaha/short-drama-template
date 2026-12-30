"""三次分批读图及独立换车。证据限虚拟构图、文件、纸面距离与流程，不能替作勘景或安全验收。"""
from pathlib import Path
from hashlib import sha256
from copy import deepcopy
import json
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from 安装复验 import version
from 终验核对 import replay, load, SKILL, BOOK
from 检索单 import revise,Request
from 拍法库 import Library
from 图证 import manifest,compare

HERE=Path(__file__).resolve().parent
BASE=HERE/'读图演练'
SCRIPT=SKILL/'scripts/武器库.py'
PIX={p.name:p for p in BASE.glob('甲*.png')}


def fingerprint(path):
    return sha256(path.read_bytes()).hexdigest()


def restored(log,home,hashes,images,db):
    result=[]
    queries=[]
    numbers=[]
    body=[]
    shared=[]
    prep=[]
    errors=[]
    for n,event in enumerate(log,1):
        args=event['参数']
        tool=event['工具']
        rel={'武器库.py':'scripts/武器库.py','technique.py':'shared/scripts/technique.py'}[tool]
        assert hashes['ai-director'][rel]==event['程序摘要']
        check=replay(event,home,images)
        assert check['与原记录相同'] or '仅帮助标题不同' in check,(n,args,check)
        row=dict(记录行=n,命令=args,原退出码=event['退出'],重放=check)
        if event['退出']:
            errors.append(n)
        elif '--查询' in args:
            q=revise(event['原单'],event['输入']) if '--基于' in args else event['输入']
            assert event.get('返回')
            queries.append(q)
            numbers.append(n)
        if '正文' in event:
            code,size,start=event['正文']
            text=db.source(code)
            assert len(text)==size and text.startswith(start) and '--正文' in args
            body.append(code)
        if not event['退出'] and tool=='technique.py' and '--read' in args:
            shared.append(n)
        if '--比对图片' in args and not event['退出']:
            prep.append((n,check['图档复查']))
        result.append(row)
    assert body and queries and (not prep or prep[-1][-1]==len(images))
    return dict(进程数=len(log),成功查询行=numbers,正文=body,共享正文行=shared,图档核对=prep,
                非零退出行=errors,逐项重放=result),queries[-1]


def validate_current(q,images,db):
    request=Request(q,db)
    check=compare(request.refs,list(images.values()))
    assert check['不同图档']==len(images) and not check['同一文件多图号']
    out=db.lookup_request(q,debug=True)
    camera=out['条件']['后退通道']
    choices={x['用法']:x for x in out['核对'].get('L2',[]) if x['编号']=='MIX_007'}
    moving=[x for x in out['核对'].get('L1',[]) if x['编号']=='CAM_MOV_002']
    return dict(图档核对=check,条件核对=camera,
                现场误读防护=out['条件'].get('环境底声',{}).get('状态','未申报'),
                缓慢拉远=[x['状态'] for x in moving],组合={k:{t:y[t] for t in ('状态','待核','冲突')} for k,y in choices.items()},
                全局待核=out['待导演核对'])


def geometry():
    data=load(BASE/'几何.json')
    origin=load(BASE/'图档来源.json')
    assert origin['渲染图']=={name:fingerprint(p) for name,p in PIX.items()}
    assert origin['生成脚本']==fingerprint(BASE/'小馆模型.py')
    assert origin['模型参数']==fingerprint(BASE/'几何.json')
    assert data['地砖边长']==.5 and data['甲点']==[0,0] and data['边线内缘']==[-.5,.5]
    rear,obstacle=[data['相机'][n] for n in ['甲二','甲三']]
    assert dict(rear,餐车入场=True)==obstacle and not rear['餐车入场']
    width,length=data['机体宽深']
    travel=data['需走距离']
    assert (width,length,travel)==(.6,.4,1.5)
    corners=data['反向图地面四角投影']
    target={(x,y) for x in [-width/2,width/2] for y in [length/2,-travel-length/2]}
    assert len(corners)==4 and {tuple(c['地面']) for c in corners}==target
    assert all(.01<t<.99 for c in corners for t in c['归一画幅'])
    x1,x2,y1,y2=data['餐车占地']
    assert x1<-.5<.5<x2 and -1.7<y1<y2<-.2
    return dict(无遮挡车心行程厘米=round(100*travel),后侧最少厘米=round((travel+length/2)*100),
                左右各余厘米=round((1-width)*50),后端相对标线余厘米=round((2-travel-length/2)*100),
                两反向视角相同=True,车身全段四角投影均在画内=True,餐车入场后横跨两条线=True,
                范围='坐标来自自制渲染模型，不要求仅凭图三估算障碍物精确深度。图一为首轮正面原文件，二、三为重构反向视角后的原文件。')


def counterexamples(db):
    old=load(BASE/'改动前/需求误放行.json')
    error=old['反例输入']
    current=Request(error,db).conditions['后退通道']
    assert old['错误放行']['状态']=='具备' and current['状态']=='待核' and not current['记录'][0]['有效依据']
    runs=[]
    for row in load(HERE/'联调/终验/帮助修订/修订前.json'):
        cmd=row['命令']
        script=Path(cmd[0]).resolve() if Path(cmd[0]).is_absolute() else HERE.parents[1]/cmd[0]
        assert script in (SCRIPT,BOOK/'导演意图索引/拍法.py')
        assert all(a in ('--精简','-h','--help','--帮助') for a in cmd[1:])
        p=subprocess.run([sys.executable,'-B',str(script),*cmd[1:]],capture_output=True,text=True)
        assert p.returncode==0 and '--查询' in p.stdout
        runs.append(dict(命令=cmd,原退出=row['退出'],现退出=p.returncode))
    return dict(同一误报输入现查=current,帮助前后=runs)


def control(db):
    """基于原三张模拟单构造可解码的渲染输入，覆盖故意误填的一图退路、静帧音轨和图三冲突。"""
    data=[]
    names=[PIX['甲'+n+'.png'] for n in '一二三']
    images=manifest(names)['依据']
    images[0].update(机位='甲',内容='模型内的右侧橙椅背清楚，机后在画外。',覆盖='局部',可见区域='桌面和椅背',可见性={'空位可见':'可见','后退通道':'画外'})
    images[1].update(机位='甲',内容='机后四格刻线内无遮挡。',覆盖='完整',尺度='每格50厘米',可见区域='起点车身至第四格',可见性={'后退通道':'可见'})
    images[2].update(机位='甲',内容='餐车底架横断中线，横跨整条通道。',覆盖='必经处横断',尺度='每格50厘米',可见区域='黄十字至餐车前沿',可见性={'后退通道':'可见'})
    for i,goal in enumerate(['待核','具备','冲突'],1):
        q=deepcopy(load(HERE/f'检索单/T{17+i}.json'))
        q.update(示例性质='以自制模型重装图证进行演练。刻意申报图一能退和有声，均应被拦回。不是 T18 至 T20 的真实图证。',请求编号='模型演练'+str(i))
        q['依据']=[r for r in q['依据'] if not r.get('图号')]+images[:i]
        req=Request(q,db)
        checked=compare(req.refs,names[:i])
        out=db.lookup_request(q,debug=True)
        row=next(r for r in out['核对']['L2'] if r['编号']=='MIX_007' and r['用法']=='默认')
        assert checked['不同图档']==i and out['条件']['环境底声']['状态']=='待核'
        assert out['条件']['后退通道']['状态']==goal
        assert row['状态']==['待核','可用','排除'][i-1],row
        data.append(dict(输入=q,图档核对=checked,默认用法=row,退机=out['条件']['后退通道'],环境底声=out['条件']['环境底声']))
    return data


def run():
    db=Library()
    proof=dict(性质='虚拟模型，验证独立读图、声画选择和程序差异，未验证实际场景。',模型核对=geometry(),原始与修订=counterexamples(db))
    current={}
    hashes=load(BASE/'安装核对.json')
    with TemporaryDirectory() as old:
        changes=version(hashes,Path(old))
        proof['原安装与现版差异']=changes
        for n,key in enumerate('一二三',1):
            doc=BASE/('初二三'[n-1]+'稿.md')
            prompt=BASE/(key+'委托.md')
            log=BASE/(key+'进程.jsonl')
            assert not re.search('检索|武器库|SEQ_|MIX_',prompt.read_text())
            pics={'甲'+k+'.png':PIX['甲'+k+'.png'] for k in '一二三'[:n]}
            records=[json.loads(x) for x in log.read_text().splitlines()]
            runs,q=restored(records,Path(old)/'ai-director',hashes,pics,db)
            assert runs['图档核对']
            check=validate_current(q,pics,db)
            info=check['条件核对']
            assert info['状态']==['待核','具备','冲突'][n-1],info
            assert [x['有效依据'] for x in info['记录']]==[[],['图2'],['图3']][:n]
            assert check['现场误读防护']!='具备'
            if n==3:
                assert check['组合']['默认']['状态']=='排除'
                assert check['组合']['切回']['状态']!='排除'
            if n==2:
                assert '后退通道' not in check['组合']['默认']['待核']
            signals=[['托满一拍','直切回','高罐','暂不采用'],['停满一拍','退','1.70','1.5 米'],['手还没撤','放弃渐显','餐车','不能判定']][n-1]
            text=doc.read_text()
            assert all(t in text for t in signals),(key,[t for t in signals if t not in text])
            current[key]=dict(委托=fingerprint(prompt),稿件=fingerprint(doc),记录=fingerprint(log),对应稿句关键词=signals,原安装=runs,现用检索复核=check)
    proof['分轮']=current
    proof['另构图证对照']=control(db)
    outside=BASE/'换车'
    prompt=(outside/'委托.md').read_text(encoding='utf8')
    assert not re.search('检索|武器库|SEQ_|MIX_|净空复核|直线复核|210|超出',prompt)
    records=[json.loads(line) for line in (outside/'进程.jsonl').read_text().splitlines()]
    hashes=load(outside/'安装核对.json')
    changes=version(hashes)
    shots={n:PIX[n] for n in ('甲一.png','甲二.png')}
    if changes:
        with TemporaryDirectory() as home:
            version(hashes,Path(home))
            runs,q=restored(records,Path(home)/'ai-director',hashes,shots,db)
    else:
        runs,q=restored(records,SKILL,hashes,shots,db)
    assert runs['图档核对']
    check=validate_current(q,shots,db)
    path=check['条件核对']
    row=path['记录'][0]
    geom=row['净空复核']
    assert geom['所需']==dict(左厘米=32,右厘米=32,前厘米=30,后厘米=210)
    assert geom['余量']==dict(左厘米=18,右厘米=18,前厘米=5,后厘米=-10)
    assert path['状态']=='不具备' and check['组合']['默认']['状态']=='排除' and check['缓慢拉远']==['排除']
    assert check['组合']['切回']['状态']!='排除'
    opposite=deepcopy(q)
    changed=next(x for x in opposite['条件'] if x['条件']=='后退通道')
    changed['状态']='具备'
    false_positive=validate_current(opposite,shots,db)
    assert false_positive['条件核对']['状态']=='冲突'
    assert false_positive['组合']['默认']['状态']=='排除'
    proof['换车反查']=dict(版本差异=changes,委托=fingerprint(outside/'委托.md'),稿件=fingerprint(outside/'交稿.md'),
                           记录=fingerprint(outside/'进程.jsonl'),原安装=runs,现用检索复核=check,误报具备时=false_positive)
    return proof


if __name__=='__main__':
    print(json.dumps(run(),ensure_ascii=False,indent=2))

