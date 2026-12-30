"""本地只读复验套件。输出到空目录。严格签审有未决项时单列，不改变任何卡或签审记录。"""
from datetime import datetime,timezone
from hashlib import sha256
from pathlib import Path
import argparse
import json
import os
import re
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
INDEX='导演武器库/导演意图索引/'
QA='导演武器库建设/验证/'
OLD=INDEX+'检索.py'
CLI=INDEX+'拍法.py'
MAINT='.agents/skills/arsenal-maintain/scripts/核验.py'
ENTRY='.agents/skills/ai-director/scripts/武器库.py'
EX='导演武器库建设/实用样例/'
SOURCES=('导演武器库','.agents/skills/ai-director','.agents/skills/arsenal-maintain')


def sha(p):
    return sha256(p.read_bytes()).hexdigest()


def inventory():
    return {f.relative_to(ROOT).as_posix():sha(f) for k in SOURCES for f in sorted((ROOT/k).rglob('*'))
            if f.is_file() and '__pycache__' not in f.parts and f.name!='.DS_Store'}


def commands():
    yield '原卡.log',['shasum','-a','256','-c','导演武器库建设/基线/原卡176.sha256']
    yield '普通.log',[OLD,'--校验']
    yield '严格.log',[OLD,'--严格复核']
    yield '原子.log',['导演武器库/原子技巧标准/test_phase02.py','-v']
    yield '标签.log',[INDEX+'test_tags.py','-v']
    yield '项目.log',['导演验证/工具/回归.py','-v']
    yield '决策校验.json',[CLI,'--校验']
    yield '检索单测.log',[INDEX+'test_拍法.py','-v']
    yield '扩展单测.log',[INDEX+'test_扩展.py','-v']
    for label,script in [('旧命令','底表'),('复测行为','行为复测'),('全库核对','全库核对'),
                         ('逐镜检查','逐镜检查'),('预核复验','预核复验'),('证据逆查','证据逆查'),
                         ('旧词复核','旧词复核'),('素材盘点','素材盘点'),('接口复验','接口复验'),('取段复验','取段复验'),
                         ('使用复验','使用复验'),
                         ('增验与重放','增验与重放'),('隔离复测','隔离复测'),('维护复测','维护复测')]:
        yield label+('.log' if label=='逐镜检查' else '.json'),[QA+script+'.py']
    for script in ('同场对照','剧情逆查','三方复验'):
        yield script+'.json',[QA+script+'.py','--命令行']
    yield '联调核对.md',[QA+'联调核对.py']
    yield '前厅复验.json',[QA+'终验核对.py','--重放']
    yield '读图复验.json',[QA+'读图复验.py']
    yield '采用核对.json',[ENTRY,'--查询',EX+'递面皮.json','--核对采用',EX+'采用单.json']
    yield '预演.json',[MAINT,'--预演']
    yield '维护回归.json',[MAINT,'--回归']


def verify(filename,rc,raw):
    message=raw.decode('utf8')
    info={'退出码':rc}
    if filename=='严格.log' and rc==1 and '仍有未完成专业复核的卡片' in message:
        info['结论']='待专业签审'
        return info
    if rc:
        return dict(info,结论='失败')
    if filename.endswith('.json'):
        try:
            parsed=json.loads(message)
            if filename=='复测行为.json' and (parsed['符合']!=20 or parsed['失败']):
                return dict(info,结论='行为用例有差异')
            if filename=='旧命令.json' and (parsed['复现']!=32 or parsed['差异']):
                return dict(info,结论='旧命令有差异')
        except (ValueError,KeyError,TypeError):
            return dict(info,结论='输出格式错误')
    if filename=='原卡.log':
        info['核对数']=sum(x.endswith(': OK') for x in message.splitlines())
        if info['核对数']!=176:
            return dict(info,结论='原卡数目不符')
    if filename in ('原子.log','标签.log','项目.log','检索单测.log','扩展单测.log'):
        m=re.search(r'Ran (\d+) tests?',message)
        if not m or 'skipped=' in message or not message.rstrip().endswith('OK'):
            return dict(info,结论='测试缺项或跳过')
        info['测试数']=int(m[1])
    return dict(info,结论='通过')


def run(folder):
    before=inventory()
    env=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1')
    for key in ('AI_DIRECTOR_TRACE','AI_DIRECTOR_LIBRARY','PYTHONOPTIMIZE'):
        env.pop(key,None)
    def now():
        return datetime.now(timezone.utc).isoformat(timespec='seconds')
    results={}
    summary={'开始UTC':now(),'Python':sys.version.split()[0],'运行目录':'项目根','结果':results,
             '说明':'子进程实际执行，证据为对应同名文件。原始调度与盲读只核归档。模拟条件不代实景。'}
    for name,args in commands():
        t0=time.monotonic()
        started=now()
        command=([sys.executable,'-B'] if args[0].endswith('.py') else [])+args
        target=folder/name
        try:
            p=subprocess.run(command,cwd=ROOT,env=env,capture_output=True,timeout=600)
            body=p.stdout
            if not name.endswith(('.json','.md')):
                body+=p.stderr
            elif p.stderr:
                (folder/(name+'.stderr.log')).write_bytes(p.stderr)
            target.write_bytes(body)
            value=verify(name,p.returncode,body)
        except (OSError,subprocess.TimeoutExpired,UnicodeError) as err:
            target.write_text(str(err),encoding='utf8')
            value=dict(结论='无法运行',退出码=None)
        value.update(命令=(['python3','-B']+args if args[0].endswith('.py') else args),
                     起始UTC=started,耗时秒=round(time.monotonic()-t0,3),摘要=sha(target))
        results[name]=value
        print(name,value['结论'],value['耗时秒'],flush=True,file=sys.stderr)
    after=inventory()
    changed=sorted(k for k in before.keys()|after.keys() if before.get(k)!=after.get(k))
    failed=[k for k,v in results.items() if v['结论'] not in ('通过','待专业签审')]
    summary.update(运行时有变更=changed,失败=failed,未决=[k for k,v in results.items() if v['结论']=='待专业签审'],
                   开始文件数=len(before),结束UTC=now())
    for name,value in [('执行摘要',summary),('受测版本',before)]:
        (folder/(name+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(过程=len(results),未决=summary['未决'],失败=failed,并发变化=changed),ensure_ascii=False))
    return int(bool(failed or changed))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    ap.add_argument('--输出',required=True,type=Path,help='不存在或空的目录，不会修改以前的结果')
    folder=ap.parse_args().输出.resolve()
    if any(folder.is_relative_to(ROOT/k) for k in SOURCES):
        ap.error('请把取证目录放在被测库和技能之外')
    folder.mkdir(parents=True,exist_ok=True)
    if any(folder.iterdir()):
        ap.error('目录中已有内容，请另选空目录')
    sys.exit(run(folder))
