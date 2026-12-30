"""副本验证独立包。对临时入口加调用旁录，不改变检索、技巧、输入或分镜。在库外使用临时目录。"""
from pathlib import Path
import hashlib
import json
import os
from runpy import run_path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
SKILL=ROOT/'.agents/skills/ai-director'
LIB=ROOT/'导演武器库'
PACK=ROOT/'导演验证/工具/打包.py'
PY=sys.executable
SHOT='scripts/武器库.py'
PRO='shared/scripts/technique.py'


def copy_package(dest,source=SKILL):
    for name,b in run_path(str(PACK))['graph'](source).items():
        target=dest/name
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(b)


def instrument(folder,old=None,external=True):
    """仅在命令行测试副本中记录实际执行的入口、参数、正文返回和退出码。"""
    base=folder/'ai-director'
    if old:
        shutil.copytree(old,base,ignore=shutil.ignore_patterns('shared','__pycache__'))
        shutil.copytree(SKILL/'shared',base/'shared',ignore=shutil.ignore_patterns('__pycache__'))
    else:
        copy_package(base)
        if external:
            shutil.copytree(LIB,folder/'导演武器库',ignore=shutil.ignore_patterns('__pycache__'))
    for rel in ([PRO] if old else [SHOT,PRO]):
        p=base/rel
        original=p.with_name('_实装_'+p.name)
        p.rename(original)
        p.write_text('''import datetime,json,sys,subprocess,hashlib
from pathlib import Path
p=Path(__file__)
args=sys.argv[1:]
data=sys.stdin.read() if '-' in args or not args else None
proc=subprocess.run([sys.executable,'-B',str(p.with_name('_实装_'+p.name)),*args],input=data,text=True,capture_output=True)
if data is None and '--查询' in args:
    try:data=Path(args[args.index('--查询')+1]).read_text()
    except (IndexError,OSError):pass
event=dict(时间=datetime.datetime.now(datetime.timezone.utc).isoformat(),工具=p.name,参数=args,退出=proc.returncode,返回字数=len(proc.stdout),摘要=hashlib.sha256(proc.stdout.encode()).hexdigest())
if data:
    try:event['输入']=json.loads(data)
    except ValueError:event['输入']=data
if proc.returncode:event['错误']=proc.stderr[:300]
event['程序摘要']=hashlib.sha256(p.with_name('_实装_'+p.name).read_bytes()).hexdigest()
if '--基于' in args:
    try:event['原单']=json.loads(Path(args[args.index('--基于')+1]).read_text())
    except (IndexError,OSError,ValueError):pass
try:
    result=json.loads(proc.stdout)
    if '状态' in result:event['状态']=result['状态']
    if '分层' in result:event['返回']={k:{s:[r['编号']+'@'+r['用法'] for r in a] for s,a in x.items() if isinstance(a,list)} for k,x in result['分层'].items()}
    if '原文' in result:event['正文']=[result['编号'],len(result['原文']),result['原文'][:70]]
    if '案例正文' in result:event['案例']=[result['编号'],len(result['案例正文']),result['案例正文'][:70]]
    if '受影响镜次' in result:event['受影响镜次']=result['受影响镜次']
    if '本镜' in result:event['本镜']=result['本镜']
except Exception:
    event['正文摘录']=proc.stdout[:190]
with Path('''+repr(str(folder/'进程.jsonl'))+''').open('a',encoding='utf-8') as f:f.write(json.dumps(event,ensure_ascii=False)+'\\n')
print(proc.stdout,end='')
print(proc.stderr,file=sys.stderr,end='')
sys.exit(proc.returncode)
''',encoding='utf-8')


def regression():
    report=[]
    with TemporaryDirectory() as tmp:
        pkg=Path(tmp)/'ai-director'
        copy_package(pkg)
        env={k:v for k,v in os.environ.items() if k not in ['AI_DIRECTOR_LIBRARY','AI_DIRECTOR_TRACE','PYTHONPATH']}
        def call(title,args,code,expect,no_site=False):
            command=[PY,'-B']+(['-S'] if no_site else [])+args
            r=subprocess.run(command,cwd=pkg,env=env,text=True,capture_output=True)
            raw=(r.stdout+r.stderr).replace(str(tmp),'临时目录').replace(str(ROOT),'项目根')
            assert r.returncode==code and expect in raw,(args,r.returncode,raw[:300])
            report.append(dict(验证=title,参数=[a.replace(str(ROOT),'项目根') for a in command[1:]],
                               退出码=code,摘录=raw[:280],符合=True))
        call('独立包无外库',[SHOT,'--统计'],3,'未接入')
        call('明确的坏路径不静默改用其他库',[SHOT,'--库','缺失','--统计'],3,'未接入')
        call('独立包可读表演正文',[PRO,'听者带动说者','--read'],0,'台词与倾听.md')
        call('显式指定外库',[SHOT,'--库',str(LIB),'--展开','BLOCK_007','--正文'],0,'动作停顿')
        call('无外部依赖仍能按索引查组合',[SHOT,'--库',str(LIB),'--层','L2','叙事目的=表现缺席'],0,'MIX_007',True)
        call('缺可选 YAML 依赖仍能读原件',[SHOT,'--库',str(LIB),'--展开','COMP_003','--正文'],0,'负空间',True)
        call('真实无匹配不伪造',[SHOT,'--库',str(LIB),'叙事目的=试验用未登记词'],0,'无可直接采用项')
        call('版本异常不冒充无解',[SHOT,'--库',str(LIB),'错误维度=惊讶'],2,'未知维度')
        call('拒绝由创作入口改写索引',[SHOT,'--库',str(LIB),'--重建'],2,'只读')
        (pkg/SHOT).rename(pkg/'scripts/临时停用.py')
        assert not (pkg/SHOT).exists()
        for rel,keyword in [('shared/references/索引/表演.md','台词与倾听'),
                            ('shared/references/技法/台词与倾听.md','听者带动说者')]:
            text=(pkg/rel).read_text()
            assert keyword in text
            report.append(dict(验证='无脚本离线阅读',来源=rel,正文关键词=keyword,字数=len(text),符合=True))
        for name in ('三层调用.md','决策速查.md'):
            p=LIB/'导演意图索引'/name
            keyword='MIX_007' if name=='决策速查.md' else '[空位等不到人](../L2%20组合技巧库/空位等不到人.md)'
            assert keyword in p.read_text() and (LIB/'L2 组合技巧库/空位等不到人.md').read_text().startswith('# MIX_007')
            report.append(dict(验证='静态资料',来源=name,包含=keyword,符合=True))
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':
    regression()
