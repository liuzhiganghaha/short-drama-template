"""所有损坏、重建和并发写入都发生在独立临时库。"""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from importlib.util import spec_from_file_location, module_from_spec

ROOT=Path(__file__).resolve().parents[2]
ENTRY=Path('.agents/skills/arsenal-maintain/scripts/核验.py')
LIST=Path('导演武器库建设/基线/原卡176.sha256')
results=[]


def proof(title,**detail):
    results.append(dict(核验=title,**detail))


def run(*args,code=0):
    r=subprocess.run([sys.executable,'-B',str(temp/ENTRY),*args],cwd=outside,text=True,capture_output=True)
    assert r.returncode==code,r.stderr[:250]
    entry=json.loads(r.stderr if code else r.stdout)
    return entry


def snap():
    return {str(f.relative_to(lib)):hashlib.sha256(f.read_bytes()).hexdigest()
            for f in lib.rglob('*') if f.is_file()}


def inject(change):
    def shim(path):
        value=checker.check_before(path)
        if path!=lib:
            change()
        return value
    checker.check=shim
    try:
        checker.stage(True)
    except ValueError as e:
        assert '并发' in str(e),e
    else:
        raise AssertionError('并发变化未拦截')
    finally:
        checker.check=checker.check_before


with tempfile.TemporaryDirectory() as d:
    outside=Path(d).resolve()
    temp=outside/'试验 空间'
    lib=temp/'导演武器库'
    shutil.copytree(ROOT/'导演武器库',lib)
    shutil.copytree(ROOT/ENTRY.parents[1],temp/ENTRY.parents[1])
    (temp/LIST).parent.mkdir(parents=True)
    shutil.copyfile(ROOT/LIST,temp/LIST)
    first=snap()
    take=run()
    assert take['原卡一致']==176 and first==snap()
    proof('从其他工作目录启动，原件与索引只读，严格复核独立陈列',严格=take['严格复核']['退出码'])
    manifest=temp/LIST
    old=manifest.read_bytes()
    manifest.write_bytes(old+b'\n')
    assert '保护清单已变' in run('--重建',code=1)['失败']
    manifest.write_bytes(old)
    proof('改动清单不能通过')
    orig=temp/manifest.read_text().splitlines()[0].split('  ',1)[1]
    original=orig.read_bytes()
    orig.write_bytes(original+b'\n')
    broken=snap()
    assert '原卡缺失或字节变化' in run('--重建',code=1)['失败'] and broken==snap()
    orig.write_bytes(original)
    proof('原卡仅多一个换行即拦截，未自动还原')
    at=lib/'导演意图索引'
    data=at/'决策资料/单项.json'
    prev=data.read_text()
    a=json.loads(prev)
    a['CAM_MOV_003']['替代']='不存在'
    data.write_text(json.dumps(a,ensure_ascii=False))
    broken=snap()
    invalid=run('--重建',code=1)
    assert '失败' in invalid and broken==snap()
    data.write_text(prev)
    proof('无效替代引用不写回',错误=invalid['失败'][-140:])
    doc=at/'决策速查.md'
    cache=at/'决策索引.json'
    doc.write_text('过期的索引，供验证使用')
    cache.write_text('{}')
    broken=snap()
    assert '失败' in run(code=1) and broken==snap()
    stage=run('--预演')
    assert stage['派生差异']==['导演意图索引/决策索引.json','导演意图索引/决策速查.md'] and broken==snap()
    proof('检查识别过期，预演准确列出两个差异且未落盘',预演=stage['派生差异'])
    spec=spec_from_file_location('维护核验',temp/ENTRY)
    checker=module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_before=checker.check
    inject(lambda:data.write_text(prev+' '))
    assert snap()==dict(broken,**{'导演意图索引/决策资料/单项.json':hashlib.sha256((prev+' ').encode()).hexdigest()})
    data.write_text(prev)
    proof('副本校验结束后模拟并发修改，未覆盖并发内容，也未落盘')
    previous=checker.put
    def fail(target,contents):
        if target==doc:
            raise OSError('模拟第二份派生文件写入失败')
        previous(target,contents)
    checker.put=fail
    try:
        checker.stage(True)
    except OSError as e:
        assert '模拟' in str(e)
    else:
        raise AssertionError('未触发中途故障')
    assert snap()==broken
    proof('中途写入失败后第一份已写索引回到故障前')
    done=run('--重建')
    assert done['派生差异']==stage['派生差异'] and first==snap()
    proof('成功重建后全库内容与初始散列一致',文件数=len(first))
print(json.dumps(results,ensure_ascii=False,indent=2))
