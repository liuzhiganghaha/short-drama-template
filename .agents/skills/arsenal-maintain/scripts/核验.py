"""维护检查。写入只限经过临时目录重建与再次校验的派生文件。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory, NamedTemporaryFile

ROOT=Path(__file__).resolve().parents[4]
LIB=ROOT/'导演武器库'
BASE=ROOT/'导演武器库建设'
LIST=BASE/'基线/原卡176.sha256'
DIGEST='41abd85fcc50b990e197615c149dbab8f0d33cc69d06b2ed78577476fc2925f1'
INDEX=Path('导演意图索引')
GENERATED={INDEX/n for n in ['三层调用.md','八维标签.md','技巧目录.md','单帧与现场.md',
                                '旧编号.md','决策索引.json','决策速查.md']}
GENERATED.update(Path('原子技巧标准')/n for n in ['专业复核清单.md','基础索引.md',
                                                        '第三阶段标签清单.tsv','第四阶段技巧ID.tsv'])


def ensure(test,why):
    if not test:
        raise ValueError(why)


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def original():
    ensure(digest(LIST)==DIGEST,'原卡保护清单已变，先核实原件和清单')
    checked=set()
    bad=[]
    for line in LIST.read_text(encoding='utf-8').splitlines():
        expected,name=line.split('  ',1)
        p=ROOT/name
        ensure(LIB in p.resolve().parents and not p.is_symlink(),'路径异常 '+name)
        checked.add(name)
        if not p.is_file() or digest(p)!=expected:
            bad.append(name)
    ensure(len(checked)==176,'原件清单计数不符')
    ensure(not bad,'原卡缺失或字节变化，已中止写入 '+str(bad))
    return len(checked)


def inventory(lib):
    result={}
    for p in lib.rglob('*'):
        if '__pycache__' in p.parts or p.name=='.DS_Store':
            continue
        ensure(not p.is_symlink(),'库内链接请先核实 '+str(p))
        if p.is_file():
            result[p.relative_to(lib)]=digest(p)
    return result


def invoke(root,script,*args,strict=False):
    p=subprocess.run([sys.executable,'-B',str(script),*args],cwd=root,text=True,
                     encoding='utf-8',capture_output=True)
    text=(p.stdout+p.stderr).strip()
    if strict and p.returncode==1 and '仍有未完成专业复核的卡片' in text:
        return dict(退出码=1,状态='尚有待签审卡',摘要=text[:300])
    ensure(p.returncode==0,str(script)+' '+str(list(args))+' 核验失败\n'+text[-1800:])
    return p.stdout.strip() if p.stdout.lstrip().startswith(('{','[')) else text


def check(lib):
    invoke(lib,INDEX/'检索.py','--校验')
    return json.loads(invoke(lib,INDEX/'拍法.py','--校验'))


def put(p,body):
    with NamedTemporaryFile(dir=p.parent,delete=False) as f:
        tmp=Path(f.name)
        f.write(body)
    try:
        if p.exists():
            shutil.copymode(p,tmp)
        os.replace(tmp,p)
    finally:
        tmp.unlink(missing_ok=True)


def stage(write):
    prior=inventory(LIB)
    with TemporaryDirectory() as temp:
        work=Path(temp)/'导演武器库'
        shutil.copytree(LIB,work,ignore=shutil.ignore_patterns('__pycache__','.DS_Store'))
        invoke(work,INDEX/'检索.py','--更新索引')
        invoke(work,INDEX/'拍法.py','--重建')
        counts=check(work)
        after=inventory(work)
        touched={p for p in prior.keys()|after.keys() if prior.get(p)!=after.get(p)}
        ensure(touched<=GENERATED and touched<=after.keys(),'副本有非派生改动 '+str(touched-GENERATED))
        if write and touched:
            ensure(inventory(LIB)==prior,'重建期间有并发变更，未写入')
            backup={}
            try:
                for f in sorted(touched):
                    target=LIB/f
                    ensure((digest(target) if target.exists() else None)==prior.get(f),'目标已变 '+str(f))
                    backup[f]=target.read_bytes() if target.exists() else None
                    put(target,(work/f).read_bytes())
                ensure(inventory(LIB)==after,'落盘后内容发生变化')
                ensure(check(LIB)==counts and original()==176,'复查有差异')
            except Exception:
                for f,body in backup.items():
                    target=LIB/f
                    if target.exists() and digest(target)==after[f]:
                        if body is None:
                            target.unlink()
                        else:
                            put(target,body)
                raise
        return dict(模式='重建' if write else '预演',派生差异=sorted(map(str,touched)),统计=counts)


def regression():
    results={}
    runs=['导演武器库/原子技巧标准/test_phase02.py','导演武器库/导演意图索引/test_tags.py',
          '导演武器库/导演意图索引/test_拍法.py','导演武器库/导演意图索引/test_扩展.py',
          '导演武器库/导演意图索引/test_探索.py','导演武器库/导演意图索引/test_筛板.py','导演验证/工具/回归.py']
    runs+=['导演武器库建设/验证/'+s+'.py' for s in
           ('行为复测','底表','逐镜检查','隔离复测','三方复验','全库核对','同场对照','证据逆查','剧情逆查','增验与重放','预核复验','旧词复核','接口复验','取段复验')]
    for script in runs:
        text=invoke(ROOT,script)
        if text.startswith(('{','[')):
            value=json.loads(text)
            if isinstance(value,list):
                info={'记录':len(value)}
            else:
                info={k:v for k,v in value.items() if k in ('复现','符合','差异','失败','请求','总数','通过数',
                    '共用底单','追加','逐卡核对','逐例状态','签审','现场','原件及引用')}
                for k in ('判据','同场','同门'):
                    if k in value:
                        info[k]=len(value[k])
                if not info:
                    info={'返回栏目':list(value)[:8]}
            results[script]=dict(退出码=0,**info)
        else:
            results[script]=text[-200:]
    return results


def main():
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    group=parser.add_mutually_exclusive_group()
    for name in ('预演','重建','回归'):
        group.add_argument('--'+name,action='store_true')
    args=parser.parse_args()
    status=dict(原卡一致=original())
    if args.预演 or args.重建:
        status.update(stage(args.重建))
        if args.预演:
            status['说明']='只检查临时副本，不写当前索引，签审按原记录另核'
            return status
    else:
        status.update(模式='回归' if args.回归 else '检查',统计=check(LIB))
    strict=invoke(LIB,INDEX/'检索.py','--严格复核',strict=True)
    status['严格复核']=strict if isinstance(strict,dict) else dict(退出码=0,摘要=strict[:300])
    if args.回归:
        status['回归']=regression()
        original()
    return status


if __name__=='__main__':
    try:
        print(json.dumps(main(),ensure_ascii=False,indent=2))
    except (OSError,ValueError) as exc:
        print(json.dumps(dict(失败=str(exc)),ensure_ascii=False),file=sys.stderr)
        sys.exit(1)
