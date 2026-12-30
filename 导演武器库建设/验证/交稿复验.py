"""在项目根对读原专业正文，按交付手册的顺序重跑只读命令。只读，向标准输出给出证据。"""
import hashlib
import json
import os
import re
import runpy
import shlex
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SKILL = Path('.agents/skills/ai-director')
PRO = SKILL/'shared/scripts/technique.py'
ENTRY = SKILL/'scripts/武器库.py'
SAMPLES = Path('导演武器库建设/实用样例')
ENV = dict(os.environ, PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1')
for key in ('AI_DIRECTOR_TRACE', 'AI_DIRECTOR_LIBRARY', 'PYTHONOPTIMIZE'):
    ENV.pop(key, None)


def need(test, detail):
    if not test:
        raise ValueError(detail)


def digest(b):
    return hashlib.sha256(b).hexdigest()


def call(script, args):
    p = subprocess.run([sys.executable, '-B', str(script), *args], capture_output=True,
                       cwd=ROOT, timeout=40, env=ENV, stdin=subprocess.DEVNULL)
    need(p.returncode == 0 and p.stdout, (script, args, p.stderr[:400], p.stdout[:240]))
    return p.stdout


def originals():
    before = json.loads((HERE/'联调/终验/青棠/安装核对.json').read_text(encoding='utf8'))['ai-director']
    shared = {k: h for k, h in before.items() if k.startswith('shared/')}
    need(len(shared) == 59, '原共享目录应有 59 份档案')
    for filename, checksum in shared.items():
        need(digest((ROOT/SKILL/filename).read_bytes()) == checksum, '共享原件有变 ' + filename)
    helper = runpy.run_path(str(ROOT/PRO))
    catalog = list(helper['catalog']())
    pages = {r[2] for r in catalog}
    need(len(catalog) == len({r[3] for r in catalog}) == 242 and len(pages) == 36, '请查原技法索引与编号')
    rows = []
    for field, group, page, title, _ in catalog:
        doc = ROOT/SKILL/'shared/references/技法'/page
        parts = re.split(r'^## (.+)$', doc.read_text(encoding='utf-8'), flags=re.M)
        names = parts[1::2]
        need(names.count(title) == 1, '原文标题有缺失或重复 ' + title)
        text = parts[2::2][names.index(title)].strip()
        actual = call(PRO, ['--field', field, title, '--read'])
        expected = f'{field} / 技法/{page} / {title}\n{text}\n\n'
        need(text and actual.decode() == expected, '旧入口返回内容差异 ' + title)
        rows.append(dict(专业=field, 分组=group, 页=page, 名称=title, 字符=len(text), 返回摘要=digest(actual)))
    return dict(原共享文件=len(shared), 专业页=len(pages), 按原名实际读取=len(rows),
                分专业=Counter(x['专业'] for x in rows), 对读=rows)


def samples():
    results = []
    allowed = {'--空单', '--词表', '--维度', '--展开', '--正文', '--精简', '--数量',
               '--查询', '--预检', '--基于', '--核对采用'}
    for doc in (SAMPLES.parent/'建设结果.md', SAMPLES/'从剧本到决定.md'):
        for chunk in re.findall(r'\x60{3}sh\n(.*?)\n\x60{3}', (ROOT/doc).read_text(encoding='utf8'), re.S):
            variables = {}
            for raw in chunk.splitlines():
                if not raw.strip():
                    continue
                if raw.startswith(('K=', 'S=')):
                    name, value = raw.split('=', 1)
                    need(value == str({'K': ENTRY, 'S': SAMPLES}[name]), '文档路径不符 ' + raw)
                    variables['$'+name] = value
                    continue
                cmd = raw
                for name, value in variables.items():
                    cmd = cmd.replace(name, value)
                argv = shlex.split(cmd)
                need(argv[:3] == ['python3', '-B', str(ENTRY)], cmd)
                args = argv[3:]
                need(all(not x.startswith('-') or x in allowed for x in args), cmd)
                for n in ('--查询', '--预检', '--基于', '--核对采用'):
                    if n in args:
                        name = args[args.index(n)+1]
                        path = (ROOT/name).resolve(strict=True)
                        need(path.is_relative_to(HERE.parent) and path.suffix == '.json', name)
                out = call(ENTRY, args)
                data = json.loads(out)
                proof = dict(手册=str(doc), 参数=args, 退出码=0, 摘要=digest(out))
                if '--核对采用' in args:
                    title = Path(args[args.index('--核对采用')+1]).name
                    filename = {'采用单.json':'知识命中与采用.json','早见采用单.json':'早见核对.json',
                                '试摇采用单.json':'试摇核对.json'}[title]
                    need(data['核对结果'] == '引用和可用性相符', title)
                    need(data == json.loads((ROOT/SAMPLES/filename).read_text(encoding='utf8')), filename)
                    proof['对读'] = filename
                elif '--空单' in args:
                    need(data == json.loads((ROOT/'导演武器库/导演意图索引/检索单模板.json').read_text(encoding='utf8')),cmd)
                elif '--正文' in args:
                    need(data['原文'],cmd)
                elif '--查询' in args:
                    need(data['分层']['L2'],cmd)
                results.append(proof)
    need(len(results) == 12, '手册命令数有变化')
    return results


if __name__ == '__main__':
    tests = samples()
    print(json.dumps(dict(说明='执行本次交稿两篇说明中的命令。按原专业名及领域逐条实调共享入口，与对应章节逐字核对。',
                          交付命令=tests, 旧技法=originals()), ensure_ascii=False, indent=2))

