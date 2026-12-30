"""在临时目录复原逐拍签收版，核对旧清单，再对比同一份检索结果和证据。"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MANIFEST = Path('导演武器库建设/节拍验收/本轮清单.json')
SCRIPT = Path('.agents/skills/ai-director/scripts/节拍.py')
ENV = {k:v for k,v in os.environ.items() if k not in ('AI_DIRECTOR_TRACE','AI_DIRECTOR_LIBRARY')}


def restore(folder):
    raw = (ROOT/MANIFEST).read_bytes()
    if sha256(raw).hexdigest() != '8612bcbb9fbbe9a35f0aaa9a9bf7ba27a0f21def29c9876c10168556137f25ce':
        raise ValueError('逐拍签收版清单有变')
    rows = json.loads(raw)['路径']
    # 二次升级的文档在独立归档中。以下仍逐个核对最初逐拍签收版摘要。
    with ZipFile(HERE/'提速前.zip') as archive, ZipFile(HERE.parent/'检索升级/升级前.zip') as later, ZipFile(HERE/'v4前差异.zip') as v4:
        for name,row in rows.items():
            path = folder/name
            path.parent.mkdir(parents=True,exist_ok=True)
            if '链接目标' in row:
                path.symlink_to(row['链接目标'])
                continue
            if name in archive.namelist():
                content=archive.read(name)
            elif name in later.namelist():
                content=later.read(name)
            elif name in v4.namelist():
                content=v4.read(name)
            else:
                content=(ROOT/name).read_bytes()
            if sha256(content).hexdigest() != row['当前摘要']:
                raise ValueError('上版文件有变 '+name)
            path.write_bytes(content)
    (folder/MANIFEST).write_bytes(raw)
    subprocess.run([sys.executable,'-B','导演武器库建设/验证/交付核对.py'],cwd=folder,
                   env=ENV,check=True,stdout=subprocess.DEVNULL)


def run(root, work, verb):
    args = [sys.executable,'-B',str(root/SCRIPT),verb,str(work/'场七.json'),'--原戏',str(work/'原戏.md')]
    if verb=='核对':
        args.extend(['--稿件',str(work/'交稿.md')])
    start = time.perf_counter()
    p = subprocess.run(args,capture_output=True,env=ENV,check=True)
    elapsed = time.perf_counter()-start
    evidence = {f.name:sha256(f.read_bytes()).hexdigest() for f in (work/'.场七-实查').iterdir()}
    return elapsed, (p.stdout,p.stderr,evidence)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--压力',action='store_true',help='8 拍重复十组，使用独立编号，仅测检索')
    args = parser.parse_args()
    n = 10 if args.压力 else 1
    sample = ROOT/MANIFEST.parent/'自然委托'
    data = json.loads((sample/'工作/场七正式.json').read_bytes())
    if n>1:
        data['节拍'] = [dict(b,编号=f"{i:02d}_{b['编号']}") for i in range(n) for b in data['节拍']]
    with tempfile.TemporaryDirectory() as tmp:
        old = Path(tmp)/'逐拍签收版'
        restore(old)
        folders = [Path(tmp)/'原',Path(tmp)/'现']
        for work in folders:
            work.mkdir()
            (work/'场七.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
            (work/'原戏.md').write_bytes((sample/'原戏.md').read_bytes()*n)
            (work/'交稿.md').write_bytes((sample/'交稿.md').read_bytes())
        print('旧版交付核对通过。共',len(data['节拍']),'拍。',flush=True)
        for verb in (['检索'] if n>1 else ['检索','核对']):
            before, base = run(old,folders[0],verb)
            after, current = run(ROOT,folders[1],verb)
            if base != current:
                raise ValueError(verb+' 输出或实查证据有差异')
            print(f'{verb}一致，原版 {before:.4f} 秒，当前 {after:.4f} 秒，提速 {before/after:.1f} 倍。',flush=True)


if __name__=='__main__':
    main()
