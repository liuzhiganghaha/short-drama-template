"""在独立目录核对历次安装。摘要不同才读取留存的旧文件，不替换当前项目。"""
from hashlib import sha256
from pathlib import Path
import json
from zipfile import ZipFile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
CURRENT={'导演武器库':ROOT/'导演武器库','ai-director':ROOT/'.agents/skills/ai-director'}
BEFORE=HERE/'读图演练/改动前/受影响原件.zip'
MANUAL=HERE/'联调/终验/测试时手册.txt'
ENTRY=HERE/'联调/终验/接入前六份原文.zip'


PRIOR=HERE.parent/'节拍验收/强制检索前.zip'


def digest(data):
    return sha256(data).hexdigest()


def files(top):
    result={p.relative_to(top).as_posix():p for p in sorted(top.rglob('*'))
            if p.is_file() and p.name!='.DS_Store' and '__pycache__' not in p.parts}
    if top.name=='ai-director' and (top/'shared').is_symlink():
        shared=(top/'shared').resolve()
        result.update({'shared/'+name:f for name,f in files(shared).items()})
    return result


def version(snapshot,folder=None):
    history={}
    differences=[]
    if folder:
        assert not any(folder.iterdir())
    with ZipFile(BEFORE) as z, ZipFile(ENTRY) as e, ZipFile(PRIOR) as prior:
        for group,items in snapshot.items():
            now=files(CURRENT[group])
            history[group]={}
            for rel,expected in items.items():
                full=group+'/'+rel
                assert rel in now and not Path(rel).is_absolute() and '..' not in Path(rel).parts,rel
                body=now[rel].read_bytes()
                latest=digest(body)
                if latest!=expected:
                    if group=='ai-director' and rel in e.namelist() and digest(e.read(rel))==expected:
                        body=e.read(rel)
                    elif group=='ai-director' and '.agents/skills/'+full in prior.namelist() and digest(prior.read('.agents/skills/'+full))==expected:
                        body=prior.read('.agents/skills/'+full)
                    elif rel=='导演意图索引/使用决策检索.md' and digest(MANUAL.read_bytes())==expected:
                        body=MANUAL.read_bytes()
                    else:
                        assert full in z.namelist(),'没有该次独立安装的归档原件 '+full
                        body=z.read(full)
                    differences.append(dict(路径=full,当时=expected,当前=latest))
                assert digest(body)==expected,full
                if folder:
                    path=folder/full
                    path.parent.mkdir(exist_ok=True,parents=True)
                    with path.open('xb') as f:
                        f.write(body)
                history[group][rel]=digest(body)
            for new in sorted(now.keys()-items.keys()):
                full=group+'/'+new
                assert full in ('ai-director/scripts/节拍.py','ai-director/references/全能导演/节拍签收.md','导演武器库/导演意图索引/通道复核.py','ai-director/references/全能导演/武器库调用.md',
                                'ai-director/scripts/武器库.py'),full
                differences.append(dict(路径=full,当时=None,当前=digest(now[new].read_bytes())))
    assert history==snapshot
    return differences

