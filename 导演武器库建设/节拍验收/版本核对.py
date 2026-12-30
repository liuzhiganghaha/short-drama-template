"""重建旧版只在临时目录进行。新版本独立锁定当前脚本、技能、库及证据。"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import ast
import json
import shutil
import subprocess
import sys
import tempfile

def calculate(a):
    root=a.ROOT
    here=a.BUILD/'节拍验收'
    base=a.BUILD/'修改清单.json'
    require=a.require
    digest=a.digest
    rel=a.rel
    require(digest(base)=='3ecbefd4b0a9c3fdc0837e3f8a7ef796fe09b1dc187a8c516d49a29f20268783','历史清单有变')
    before=a.read(base)['路径']
    checked=a.starting_points()
    rows={}
    with ZipFile(here/'强制检索前.zip') as z, tempfile.TemporaryDirectory() as folder:
        temp=Path(folder)
        require(z.testzip() is None and set(z.namelist())<=before.keys(),'历史原件异常')
        for name,item in before.items():
            src=root/name
            dst=temp/name
            dst.parent.mkdir(parents=True,exist_ok=True)
            row=item.copy()
            if '链接目标' in item:
                require(src.is_symlink() and src.readlink().as_posix()==item['链接目标'],'链接不同 '+name)
                dst.symlink_to(item['链接目标'])
                if '当前摘要' in item:
                    require(digest(src)==item['当前摘要'],'图片有变 '+name)
            elif name in z.namelist():
                old=z.read(name)
                require(sha256(old).hexdigest()==item['当前摘要'],'存档不同 '+name)
                dst.write_bytes(old)
                row.update(上版摘要=item['当前摘要'],当前摘要=digest(src),变化='本轮增补')
            else:
                require(not src.is_symlink() and digest(src)==item['当前摘要'],'未声明的差异 '+name)
                shutil.copyfile(src,dst)
            rows[name]=row
        shutil.copyfile(base,temp/rel(base))
        p=subprocess.run([sys.executable,'-B',str(temp/rel(a.VERIFY/'交付核对.py'))],cwd=temp,
                         text=True,capture_output=True,timeout=60)
        require(p.returncode==0 and json.loads(p.stdout)['合计']==965,'上版复验未通过 '+p.stderr[:400])
    scope=(a.LIB,a.SKILL,a.MAINT)
    frozen=a.read(here/'实测/整批/受测版本.json')
    live={rel(p):digest(p) for d in scope for p in a.files(d)}
    require(live==frozen,'整批受测版本不符 '+str([k for k in live.keys()|frozen.keys() if live.get(k)!=frozen.get(k)][:15]))
    summary=a.read(here/'实测/整批/执行摘要.json')
    require(not summary['失败'] and not summary['运行时有变更'] and summary['未决']==['严格.log']
            and len(summary['结果'])==32,'整批复验未完成')
    for name,info in summary['结果'].items():
        require(digest(here/'实测/整批'/name)==info['摘要'],'复验记录有变 '+name)
    tests=a.read(here/'实测/节拍回归.json')
    require(len(tests)>=42 and all(r['符合预期'] for r in tests),'节拍回归未通过')
    for d in (*scope,a.BUILD):
        for f in a.files(d):
            name=rel(f)
            if name not in rows:
                require(f==base or here in f.parents or name in (
                    '.agents/skills/ai-director/scripts/节拍.py',
                    '.agents/skills/ai-director/references/全能导演/节拍签收.md'),'未纳入交付 '+name)
                rows[name]=dict(变化='旧版清单' if f==base else '本轮新增',当前摘要=digest(f))
            if f.suffix in ('.json','.jsonl','.py'):
                txt=f.read_text(encoding='utf-8-sig')
                if f.suffix=='.py':
                    ast.parse(txt,filename=name)
                elif f.suffix=='.json':
                    json.loads(txt)
                else:
                    for line in txt.splitlines():
                        if line.strip():
                            json.loads(line)
    return dict(版本='2026-12-28 逐拍签收',上版复原=len(before),原卡=len(checked),受测文件=len(live),
                整批通过=31,待专业签审=1,节拍用例=len(tests),相对链接目标检查=a.verify_links(),
                分类=dict(sorted(Counter(r['变化'] for r in rows.values()).items())),
                合计=len(rows),路径=dict(sorted(rows.items())))
