"""对照两份独立安装、原剧本和初看取材，并可重放归档的实际调用。只重放只读脚本。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
BASE=HERE/'联调/终验'
SKILL=ROOT/'.agents/skills/ai-director'
BOOK=ROOT/'导演武器库'
DRAMA=ROOT/'可拍剧情/剧情_第34集_你还没回答我.md'
GUIDE='导演意图索引/使用决策检索.md'
sys.path.insert(0,str(BOOK/'导演意图索引'))
from 拍法库 import Library


def sha(body):
    return hashlib.sha256(body).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding='utf8'))


def current(folder):
    return {p.relative_to(folder).as_posix():sha(p.read_bytes()) for p in sorted(folder.rglob('*'))
            if p.is_file() and '__pycache__' not in p.parts and p.name!='.DS_Store'}


def compare_install():
    early,final=[load(BASE/name/'安装核对.json') for name in ('青棠','青梅')]
    first,second=early['ai-director'],final['ai-director']
    assert '导演武器库' not in early
    skills=current(SKILL)
    shared=current((SKILL/'shared').resolve())
    skills.update({'shared/'+k:h for k,h in shared.items()})
    from 安装复验 import version
    delta=version(final)
    version(early)
    assert all(skills['shared/'+k]==first['shared/'+k]==second['shared/'+k] for k in shared)
    assert set(second)-set(first)=={'scripts/武器库.py','references/全能导演/武器库调用.md'}
    changes=[p for p in first if first[p]!=second[p]]
    with zipfile.ZipFile(BASE/'接入前六份原文.zip') as z:
        assert len(changes)==6 and set(changes)==set(z.namelist())
        for key in changes:
            old=z.read(key)
            assert sha(old)==first[key]
            text=(SKILL/key).read_text(encoding='utf8').splitlines()
            previous=iter(text)
            assert all(any(l==ref for l in previous) for ref in old.decode().splitlines()),key
    snap=final['导演武器库']
    return dict(接入前=len(first),接入后=len(second),相同共享文件=len(shared),仅增加引导的文档=changes,
                新增=sorted(set(second)-set(first)),测试库文件=len(snap),归档后差异=delta)


def check_reading(folder,observer,lines,words):
    group=folder/('初看'+observer)
    rows=load(group/'取材.json')
    assert len(rows)==5
    seen=set()
    report=[]
    for n,record in enumerate(rows,1):
        indices=record['行']
        assert len(set(indices))==len(indices)>0 and seen.isdisjoint(indices)
        seen.update(indices)
        chosen=[lines[t-1].strip() for t in indices]
        assert record['声画']==chosen and all(1<=t<=len(lines) for t in indices)
        content='\n\n'.join(chosen)
        assert not re.search('使用素材|制作说明|原戏|拍摄提示|武器库|检索单|拟采用|初看结论',content)
        answer=group/f'回信{n}.md'
        assert len(answer.read_text(encoding='utf8').strip())>=18
        phrases=[w for w in words if w in content]
        assert phrases==[words[:4],[],words[4:5],words[5:6],words[6:]][n-1],(observer,n,phrases)
        offsets=[content.index(w) for w in phrases]
        assert offsets==sorted(offsets)
        report.append(dict(轮次=n,原稿行=indices,声画摘要=sha(content.encode()),所听原词=phrases,
                           初看者=observer,答复摘要=sha(answer.read_bytes())))
    return report


def replay(event,installation=SKILL,pictures=None):
    args=event['参数'].copy()
    if event['工具']=='technique.py':
        script=installation/'shared/scripts/technique.py'
    else:
        assert event['工具']=='武器库.py'
        script=installation/'scripts/武器库.py'
    forbidden={'--库','--重建','--核对采用'}
    if not pictures:
        forbidden.update(('--比对图片','--登记图片'))
    for flag in ('--比对图片','--登记图片'):
        if flag not in args:
            continue
        for i in range(args.index(flag)+1,len(args)):
            if args[i].startswith('-'):
                break
            name=Path(args[i]).name
            assert pictures and name in pictures
            args[i]=str(pictures[name].resolve())
    assert all(t.partition('=')[0] not in forbidden for t in args)
    raw=''
    env={k:v for k,v in os.environ.items() if k not in ('AI_DIRECTOR_TRACE','AI_DIRECTOR_LIBRARY')}
    with tempfile.TemporaryDirectory() as d:
        for flag,key in [('--查询','输入'),('--预检','输入'),('--基于','原单')]:
            if flag not in args:
                continue
            i=args.index(flag)+1
            payload=json.dumps(event[key],ensure_ascii=False)
            if args[i]=='-':
                raw=payload
            else:
                f=Path(d)/(key+'.json')
                f.write_text(payload,encoding='utf8')
                args[i]=str(f)
        p=subprocess.run([sys.executable,'-B',str(script),*args],cwd=installation,env=env,
                         input=raw,capture_output=True,text=True,timeout=30)
    same=p.returncode==event['退出'] and sha(p.stdout.encode())==event['摘要']
    result=dict(退出=p.returncode,字数=len(p.stdout),结果摘要=sha(p.stdout.encode()),与原记录相同=same)
    if pictures and p.returncode==0 and '--比对图片' in args:
        result['图档复查']=json.loads(p.stdout)['图档比对']['不同图档']
    if not same and args==['--help'] and p.returncode==event['退出']==0:
        earlier=p.stdout.replace('\noptions:\n','\noptional arguments:\n',1)
        if earlier!=p.stdout and sha(earlier.encode())==event['摘要']:
            result['仅帮助标题不同']='argparse 选项栏标题。旧版 optional arguments，新版 options。只改该行可逐字复现。'
    return result


def evaluate(rows,db,installation,do_replay):
    result=[]
    successful=[]
    bodies=[]
    reads=[]
    wrong=[]
    times=[]
    for i,event in enumerate(rows,1):
        times.append(event['时间'])
        tool=event['工具']
        path={'technique.py':'shared/scripts/technique.py','武器库.py':'scripts/武器库.py'}[tool]
        assert event['程序摘要']==installation['ai-director'][path]
        args=event['参数']
        entry=dict(序号=i,工具=tool,参数=args,退出=event['退出'],返回摘要=event['摘要'])
        if event['退出']:
            wrong.append(i)
            entry['错误']=event.get('错误','')
        else:
            if '--查询' in args:
                assert event['输入'] and '返回' in event
                entry.update(请求=event['输入'].get('请求编号'),分层=event['返回'])
                successful.append(i)
            if '正文' in event:
                code,size,start=event['正文']
                body=db.source(code)
                assert body[:70]==start and len(body)==size and '--正文' in args
                entry.update(正文编号=code,原文字数=size,来源=db.cards[code]['路径'])
                bodies.append(code)
            if tool=='technique.py' and '--read' in args:
                assert event['正文摘录'] and event['返回字数']>50
                entry['读专业']=event['正文摘录'].splitlines()[0]
                reads.append(i)
        if do_replay:
            entry['重放']=replay(event)
        result.append(entry)
    return dict(进程=len(rows),正规查询=len(successful),查询行=successful,
                基于原单=sum('--基于' in r['参数'] for r in rows),
                查正文=len(bodies),正文编号=sorted(set(bodies)),专业正文行=reads,初次执行错误行=wrong,
                重放差异=[x['序号'] for x in result if do_replay and not x['重放']['与原记录相同']],
                仅帮助标题差异=[x['序号'] for x in result if do_replay and '仅帮助标题不同' in x['重放']],
                已重放=do_replay,过程=result)


def run(do_replay):
    install=compare_install()
    db=Library()
    script=DRAMA.read_text(encoding='utf8').splitlines()
    excerpt='\n'.join(script[1024:1053])
    assert '屏幕上' in script[1006] and '收起手机' in script[1014]
    words=re.findall(r'："([^"]+)"',excerpt)
    assert len(words)==7
    measured={}
    prompt=None
    for name,observer in [('青棠','榕'),('青梅','栎')]:
        folder=BASE/name
        version=load(folder/'安装核对.json')
        full=(folder/'委托.md').read_text(encoding='utf8')
        context=full.split('\n\n',1)[1]
        assert context.strip().endswith(excerpt)
        if prompt is None:
            prompt=context
        assert prompt==context and not re.search(r'查库|检索|武器库|MIX_|SEQ_|SHOT_SIZE_',full)
        draft=(folder/'交稿.md').read_text(encoding='utf8')
        actual=check_reading(folder,observer,draft.splitlines(),words)
        log=[json.loads(line) for line in (folder/'进程.jsonl').read_text(encoding='utf8').splitlines()]
        data=evaluate(log,db,version,do_replay)
        assert data['专业正文行']
        if name=='青棠':
            assert not data['正规查询'] and not data['查正文']
        else:
            assert data['正规查询'] and data['查正文']
        data.update(稿件摘要=sha(draft.encode()),原记录摘要=sha((folder/'进程.jsonl').read_bytes()),
                    初看逐轮=actual,透传脚本摘要=sha((folder/'透传脚本.txt').read_bytes()))
        measured[name]=data
    sub=BASE/'青梅'
    extra=(sub/'追加委托.md').read_text(encoding='utf8')
    assert not re.search(r'查库|检索|武器库|MIX_|SEQ_',extra)
    before,after=[(sub/n).read_text(encoding='utf8') for n in ('交稿.md','改稿.md')]
    section='## 场八｜分镜'
    assert section in before and before.split(section)[1]==after.split(section)[1]
    def relevant(text):
        return [s for s in text.splitlines() if s.startswith(('|','### 镜','> ','〔本镜'))]
    assert relevant(before)==relevant(after)
    assert [s.rsplit('：',1)[-1] for s in relevant(after) if s.startswith('> ')]==words
    assert '宋手中酒会海报保持前场原样' in before and '宋手中酒会海报保持前场原样' not in after
    assert all(cue in after for cue in ('收好手机','两手空着','整段倒影','8.6 秒','分条拍','反射范围外','实际视向','甲，脚架'))
    revised=[json.loads(x) for x in (sub/'改稿进程.jsonl').read_text(encoding='utf8').splitlines()]
    inputs=[x['输入'] for x in log if '--查询' in x['参数']]
    assert all(x['原单'] in inputs for x in revised if '--基于' in x['参数'])
    follow=evaluate(revised,db,version,do_replay)
    assert follow['基于原单']==2 and follow['正规查询']==3 and not follow['初次执行错误行']
    follow.update(原记录摘要=sha((sub/'改稿进程.jsonl').read_bytes()),稿件摘要=sha(after.encode()),
                  追加委托摘要=sha(extra.encode()),保持项=['七句原词、顺序和对白提示','六镜时长','剪辑表','场八全文'],
                  现场待验='复查甲机和三人眼位，反射去路及原话听辨仍缺现场图与录音。')
    measured['青梅改稿']=follow
    return dict(版本=sys.version.split()[0],安装核对=install,原剧本路径=str(DRAMA.relative_to(ROOT)),节选行=[1025,1053],
                共同委托摘要=sha(prompt.encode()),七句原词=words,实测=measured,
                范围='核对原文与安装、实调摘要、按原稿取出的视听句和分次回信。重放检验入口行为，不能重现初读者认知或证明成片质量。')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--重放',action='store_true')
    result=run(parser.parse_args().重放)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    sys.exit(int(any(row['重放差异']!=row['仅帮助标题差异'] for row in result['实测'].values())))
