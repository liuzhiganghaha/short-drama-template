"""只在临时目录按交付范围模拟移机、外置库和无库运行，不使用开发时的 PYTHONPATH。"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import 交付核对 as audit


def check(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def run():
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONUTF8='1')
    for var in ('AI_DIRECTOR_TRACE','AI_DIRECTOR_LIBRARY','PYTHONPATH','PYTHONOPTIMIZE'):
        env.pop(var, None)
    docs = audit.calculate()
    if audit.MANIFEST.exists():
        check(docs == audit.read(audit.MANIFEST), '交付内容已变，先核变更范围')
    steps = []
    with tempfile.TemporaryDirectory(prefix='独立部署 ') as tmp:
        root = Path(tmp).resolve()/'短剧 测试'
        for key, row in docs['路径'].items():
            name = Path(key)
            check(not name.is_absolute() and '..' not in name.parts, key)
            p = root/name
            p.parent.mkdir(exist_ok=True,parents=True)
            if '链接目标' in row:
                check(not Path(row['链接目标']).is_absolute(), key)
                p.symlink_to(row['链接目标'])
            else:
                shutil.copyfile(audit.ROOT/name,p)
        for name in docs['路径']:
            check((root/name).resolve(strict=True).is_relative_to(root), '移机后链接未落入临时目录 ' + name)
        dest = root/audit.rel(audit.MANIFEST)
        dest.write_text(json.dumps(docs,ensure_ascii=False,indent=2)+'\n',encoding='utf8')

        def execute(name, *args, code=0, text=False):
            cmd = [str(p) for p in args]
            p = subprocess.run([sys.executable,'-B',*cmd],stdin=subprocess.DEVNULL,capture_output=True,
                               cwd=root.parent,env=env,timeout=150)
            check(p.returncode == code, (name, p.returncode, p.stderr.decode()[:500]))
            out = p.stdout.decode()
            stable = out.replace(str(root.parent), '独立部署目录')
            steps.append(dict(核验=name, 退出码=code, 参数=[s.replace(str(root.parent),'独立部署目录') for s in cmd],
                              摘要=hashlib.sha256(stable.encode()).hexdigest()))
            return out if text else json.loads(out)

        entry = root/'.codex/skills/ai-director/scripts/武器库.py'
        verify = root/'导演武器库建设/验证'
        sample = verify.parent/'实用样例'
        check(execute('移机后核交付',verify/'交付核对.py')['动作']=='只读核对通过','交付核对')
        q = execute('共享技法与手册重放',verify/'交稿复验.py')
        check(q == audit.read(verify/'交稿复验.json'), '原有技法或命令输出改变')
        check(execute('原簿和复验副本',verify/'读表复核.py') == audit.read(verify/'全量复验/独立读表.json'), '表格')
        p = execute('维护预演',root/'.codex/skills/arsenal-maintain/scripts/核验.py','--预演')
        check(p['原卡一致']==176 and not p['派生差异'], '维护与重建')
        local = root/'导演武器库'
        copy = root.parent/'单独存放 技巧库'
        argv = ['--查询',sample/'递面皮.json','--核对采用',sample/'采用单.json']
        original = execute('异地从软链接默认找库',entry,*argv)
        check(original == audit.read(sample/'知识命中与采用.json'), '默认目录')
        images = verify/'读图演练/换车'
        read = execute('通过相对链接读两图',entry,'--预检',images/'检索.json','--比对图片',images/'甲一.png',images/'甲二.png')
        check('甲一.png' in str(read) and '甲二.png' in str(read), '图片比对未列原图')
        local.rename(copy)
        fallback = execute('独立技能无外库',entry,'--统计',code=3)
        check(fallback['状态']=='未接入' and Path(fallback['专业索引']).is_file(), '缺库回退')
        body = execute('无库按名称读原专业技法',entry,'--专业','听者带动说者','--read',text=True)
        check('听者带动说者' in body and len(body)>120, '共享正文未返回')
        check(original == execute('带空格外置路径',entry,'--库',copy,*argv), '指定库结果不同')
        env['AI_DIRECTOR_LIBRARY'] = str(copy)
        check(original == execute('从环境指定库',entry,*argv), '环境指定结果不同')
        copy.rename(local)
        del env['AI_DIRECTOR_LIBRARY']
        changed = root/'导演武器库/导演意图索引/检索单模板.json'
        initial = changed.read_bytes()
        changed.write_bytes(initial + b'\n')
        r = subprocess.run([sys.executable,'-B',str(verify/'交付核对.py')],cwd=root.parent,
                           env=env,capture_output=True,timeout=60)
        check(r.returncode and '检索单模板.json' in r.stderr.decode() and changed.read_bytes() == initial+b'\n',
              '未拦截或覆盖了副本差异')
        steps.append(dict(核验='在临时模板末尾多加一个换行，检查拒绝且不覆盖',退出码=r.returncode,
                          提示=r.stderr.decode().strip()))
        changed.write_bytes(initial)
        check(execute('恢复临时模板后再核',verify/'交付核对.py')['动作']=='只读核对通过','恢复复核')
    return dict(说明='按交付清单复制到带空格的独立临时目录。命令从其父目录运行。只移动和改变临时副本。参数中的临时父路径被统一替换。正式交付清单另含本次复验记录。',核验=steps)


if __name__=='__main__':
    print(json.dumps(run(),ensure_ascii=False,indent=2))

