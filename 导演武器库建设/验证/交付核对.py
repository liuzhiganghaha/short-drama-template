"""核对 2026-12-28 本地交付。默认只读。仅在指定 --导出 时创建一份全新清单，绝不覆盖。"""
import argparse
import ast
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote
from zipfile import ZipFile, BadZipFile

VERIFY = Path(__file__).resolve().parent
BUILD = VERIFY.parent
ROOT = BUILD.parent
LIB = ROOT/'导演武器库'
SKILL = ROOT/'.agents/skills/ai-director'
MAINT = ROOT/'.agents/skills/arsenal-maintain'
FINAL = VERIFY/'全量复验'
CLEAN = VERIFY/'独立环境'
MANIFEST = BUILD/'节拍验收/本轮清单.json'
SNAP = BUILD/'基线/原始知识库_20261228.zip'
ORIGINAL = BUILD/'基线/原卡176.sha256'
BOOK = BUILD/'建设与验收台账.xlsx'
SKILL_ARCHIVE = VERIFY/'联调/终验/接入前六份原文.zip'
BEFORE = VERIFY/'联调/终验/青棠/安装核对.json'
INPUTS = {SNAP, ORIGINAL, BOOK, BUILD/'持续工作提示词.md', BUILD/'实施与验收计划.md',
          BUILD/'示例/01-ai-director检索单.json', BUILD/'示例/02-知识命中与拍法决定.json'}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def rel(p):
    return p.relative_to(ROOT).as_posix()


def read(p):
    return json.loads(p.read_text(encoding='utf8'))


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def files(folder):
    return [f for f in sorted(folder.rglob('*')) if f.is_file() and f.name != '.DS_Store'
            and '__pycache__' not in f.parts and f != MANIFEST and f.suffix != '.pyc']


def starting_points():
    pinned = {
        SNAP:'746d3fcccca445e1fd0af29934bf07042355a8f2a88820faa24ec3fd16cf4a76',
        ORIGINAL:'41abd85fcc50b990e197615c149dbab8f0d33cc69d06b2ed78577476fc2925f1',
        BOOK:'f27557652a3535fdbc2d08352e0e7c9f5c87111e5668f79229fe8867165a22c5',
        SKILL_ARCHIVE:'525fc0f8056fb9aeaa88d1906041ed1342b14453a1149b0d4de7d5866c9c7a27',
        BEFORE:'5ba85bc47a3c4cf1481baddec44602dc01280a22b4982a73d15b812431913fd3',
        FINAL/'受测版本.json':'3d8de61cc4218ca70f223f1ee7abf19cbab9736dfb46f605e200d5ef1e3407d5',
    }
    for p, h in pinned.items():
        require(digest(p) == h, '原始依据有变化 ' + rel(p))
    require(all(p.is_file() for p in INPUTS), '缺少建设输入')
    checks = {name:h for h, name in (x.split('  ', 1) for x in ORIGINAL.read_text(encoding='utf8').splitlines())}
    require(len(checks) == 176, '原清单不是 176 张')
    for name, h in checks.items():
        require(digest(ROOT/name) == h, '原卡不符 ' + name)
    return checks


def compare_library(rows, hashes, checks):
    source = read(FINAL/'全库核对.json')['快照']
    appended = {r['路径']:r['增加'] for r in source['原对象保留并尾部增加']}
    derived = set(source['旧派生重建'])
    with ZipFile(SNAP) as z:
        names = [a for a in z.namelist() if not a.endswith('/')]
        require(len(set(names)) == len(names) == 409, '原始知识库条数不符')
        require({k for k in names if k.endswith('.yaml')} == checks.keys(), '快照原卡与清单不对应')
        for name in names:
            require(name in hashes, '原文件未找到 ' + name)
            body = z.read(name)
            old = sha256(body).hexdigest()
            row = dict(原摘要=old, 当前摘要=hashes[name])
            if old == hashes[name]:
                row['变化'] = '原库逐字节保留'
            elif name in appended:
                previous, current = json.loads(body), read(ROOT/name)
                require(list(current)[:len(previous)] == list(previous)
                        and all(current[k] == x for k,x in previous.items()), '原对象变化 ' + name)
                added = list(current)[len(previous):]
                require(sorted(added) == sorted(appended[name]), '增加项差异 ' + name)
                row.update(变化='原对象后追加', 新号=added)
            else:
                require(name in derived, '未说明的原文件变化 ' + name)
                row['变化'] = '派生重建'
            rows[name] = row
    for p in files(LIB):
        name = rel(p)
        if name not in rows:
            kind = '新增主卡' if p.suffix == '.yaml' else '新增决策资料和程序'
            rows[name] = dict(变化=kind, 当前摘要=hashes[name])
    labels = Counter(x['变化'] for x in rows.values())
    require(labels == {'原库逐字节保留':394, '原对象后追加':7, '派生重建':8,
                       '新增主卡':6, '新增决策资料和程序':33}, '库文件分组有变化 ' + str(labels))


def compare_skill(rows, hashes):
    original = read(BEFORE)['ai-director']
    shared = (SKILL/'shared').resolve()
    baseline = {name[7:]:h for name,h in original.items() if name.startswith('shared/')}
    current = {p.relative_to(shared).as_posix():digest(p) for p in files(shared)}
    require(len(baseline) == 59 and current == baseline, '共享资料与接入前有变化')
    for name, h in current.items():
        rows[rel(shared/name)] = dict(变化='共享资料保留', 原摘要=h, 当前摘要=h)
    private = {k:v for k,v in original.items() if not k.startswith('shared/')}
    added = {p.relative_to(SKILL).as_posix() for p in files(SKILL)} - private.keys()
    require(added == {'scripts/武器库.py','references/全能导演/武器库调用.md'}, '私有新增文件有变化')
    with ZipFile(SKILL_ARCHIVE) as z:
        edited = set()
        for name,h in private.items():
            p = SKILL/name
            new = hashes[rel(p)]
            row = dict(变化='原技能私有文件保留', 原摘要=h, 当前摘要=new)
            if new != h:
                a, b = z.read(name), p.read_bytes()
                require(sha256(a).hexdigest() == h, '接入原文不符 ' + name)
                n = next((i for i,(x,y) in enumerate(zip(a,b)) if x != y),len(a))
                require(len(b) > len(a) and b[n+len(b)-len(a):] == a[n:], '原段未完整保留 ' + name)
                row.update(变化='原技能增加引导', 增加字节=len(b)-len(a))
                edited.add(name)
            rows[rel(p)] = row
        require(len(edited) == 6 and edited == set(z.namelist()), '私有文件差异范围不对')
    for name in added:
        rows[rel(SKILL/name)] = dict(变化='新增技能私有入口', 当前摘要=hashes[rel(SKILL/name)])
    for p in files(MAINT):
        rows[rel(p)] = dict(变化='新增维护技能', 当前摘要=hashes[rel(p)])
    for p, folder, status in [(SKILL/'shared',shared,'沿用共享链接'),
                               (ROOT/'.codex/skills/ai-director',SKILL,'沿用创作入口'),
                               (ROOT/'.codex/skills/arsenal-maintain',MAINT,'新增维护入口')]:
        require(p.is_symlink() and p.resolve(strict=True) == folder, '链接有误 ' + rel(p))
        rows[rel(p)] = dict(变化=status, 链接目标=p.readlink().as_posix())


def compare_tests():
    first, second = (read(p/'执行摘要.json') for p in (FINAL, CLEAN))
    compare = read(CLEAN/'对读.json')
    for record in (first, second):
        require(not record['失败'] and not record['运行时有变更'] and record['未决'] == ['严格.log'],
                '受测版本、失败项或待签审项有变化')
        require(len(record['结果']) == 32 and record['开始文件数'] == 479, '总验数量变化')
    require(digest(FINAL/'受测版本.json') == compare['版本表与正式版一致'], '两轮版本表不符')
    tests = 0
    same, different = set(), set()
    for k, row in first['结果'].items():
        other = second['结果'][k]
        initial = FINAL/k
        repeated = CLEAN/k if (CLEAN/k).exists() else initial
        require(digest(initial) == row['摘要'] and digest(repeated) == other['摘要'], '输出摘要不符 ' + k)
        require(row['退出码'] == other['退出码'] == int(k == '严格.log')
                and row['命令'] == other['命令'], '命令或退出状态有变化 ' + k)
        tests += row.get('测试数',0)
        if row['摘要'] == other['摘要']:
            same.add(k)
        else:
            different.add(k)
            if k == '素材盘点.json':
                a,b = read(initial),read(repeated)
                for item in (a,b):
                    item['检查'].pop('文件')
            else:
                def stable(p):
                    return re.sub(r'Ran (\d+) tests in [0-9.]+s',r'Ran \1 tests',p.read_text(encoding='utf8'))
                a,b = stable(initial), stable(repeated)
            require(a == b, '两轮输出业务差异 ' + k)
    require(same == set(compare['输出字节一致']) and different == set(compare['有差异']), '差异对读不符')
    require(tests == 124 and len(same) == 25, '用例或两轮相同输出计数不符')
    for k,h in compare['读表结果与正式版一致'].items():
        require(digest(FINAL/k) == h, '二次读表差异 ' + k)
    marks = read(FINAL/'独立读表.json')
    require(marks['原簿摘要'] == digest(BOOK) and
            marks['副本摘要'] == digest(BUILD/'建设与验收台账_复验.xlsx'), '台账副本或原件变化')
    require(marks['合计']['单列待图'] == 4 and marks['合计']['单列签审'] == 1, '外部证据状态变化')
    proof = read(VERIFY/'交稿复验.json')
    require(len(proof['交付命令']) == 12 and len(proof['旧技法']['对读']) == 242, '交稿入口数量变化')
    return dict(复验流程=32, 通过=31, 待专业签审=1, 自动化项数=tests,
                二次原样复现=len(same), 二次仅耗时和扫描数量变化=len(different), 原专业技法=242,
                台账业务行=marks['合计']['业务行'])


def verify_links():
    total = Counter()
    for folder in (BUILD, LIB, SKILL, MAINT):
        for doc in files(folder):
            if doc.suffix != '.md':
                continue
            for raw in re.findall(r'\]\(([^)\n]+)\)', doc.read_text(encoding='utf8')):
                link = unquote(raw.split('#')[0]).strip('<>')
                if not link or '://' in link:
                    continue
                path = doc.parent/link
                require(path == MANIFEST or path.exists(), '说明链接目标不存在 ' + rel(doc) + ' → ' + raw)
                total[rel(folder)] += 1
    return dict(total)


def calculate():
    import runpy
    checker = runpy.run_path(str(MANIFEST.parent/'版本核对.py'))
    return checker['calculate'](sys.modules[__name__])


def calculate_legacy():
    checks = starting_points()
    current = {rel(p):digest(p) for folder in (LIB,SKILL,MAINT) for p in files(folder)}
    frozen = read(FINAL/'受测版本.json')
    changed = sorted(name for name in current.keys() | frozen.keys() if current.get(name) != frozen.get(name))
    require(not changed, '与正式版不同，请单独复验，勿覆盖旧版 ' + str(changed[:16]))
    tests = compare_tests()
    rows = {}
    compare_library(rows, current, checks)
    compare_skill(rows, current)
    for p in files(BUILD):
        kind = ('既有建设输入' if p in INPUTS else
                '新增验证和证据' if VERIFY in p.parents else
                '新增实用样例' if p.parent.name == '实用样例' else '新增说明和台账副本')
        row = dict(变化=kind, 当前摘要=digest(p))
        if p.is_symlink():
            row['链接目标'] = p.readlink().as_posix()
        if p.suffix in ('.zip', '.xlsx'):
            with ZipFile(p) as z:
                require(z.testzip() is None, '归档校验失败 ' + rel(p))
        rows[rel(p)] = row
    for name in ('可拍剧情/剧情_第34集_你还没回答我.md', '导演验证/用例/晚饭.md', '导演验证/用例/关店.md',
                 '导演验证/整集风格/照相馆.md', '导演验证/运镜与切镜/门把.md'):
        rows[name] = dict(变化='引用的项目原戏', 当前摘要=digest(ROOT/name))
    syntax = Counter()
    for folder in (LIB, BUILD, SKILL, MAINT):
        for path in files(folder):
            if path.suffix not in {'.json', '.jsonl', '.py'}:
                continue
            s = path.read_text(encoding='utf-8-sig')
            if path.suffix == '.py':
                ast.parse(s, filename=rel(path))
            elif path.suffix == '.json':
                json.loads(s)
            else:
                for line in s.splitlines():
                    if line.strip():
                        json.loads(line)
            syntax[path.suffix] += 1
    return dict(版本='2026-12-28', 口径='基于原库压缩快照、接入前原件与原建设输入清单。以项目根为基准，摘要算法 SHA-256。共享资料按真实路径只计一份。链接单列，图片链接同时列出内容摘要。排除修改清单.json 自身、系统缓存和无关工作区文件。此表核对本轮交付，后续合法改动也会报告差异。',
                测试=tests, 受测文件=len(current), 相对链接目标检查=verify_links(), 语法已读=dict(syntax), 合计=len(rows),
                分类=dict(sorted(Counter(x['变化'] for x in rows.values()).items())),
                路径=dict(sorted(rows.items())))


def main():
    parser = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument('--导出', type=Path, help='生成新清单，目标不能已存在。默认只校验交付目录。')
    args = parser.parse_args()
    data = calculate()
    if args.导出:
        with args.导出.open('x', encoding='utf8') as stream:
            stream.write(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    else:
        base = read(MANIFEST)
        if data != base:
            a,b = base['路径'],data['路径']
            diff = sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))
            raise ValueError('本轮交付清单有差异 ' + str(diff[:16] or '说明或统计有变'))
    show = {k:v for k,v in data.items() if k not in ('路径','口径')}
    print(json.dumps(dict(动作='生成' if args.导出 else '只读核对通过', **show), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (OSError, KeyError, ValueError, BadZipFile, SyntaxError) as e:
        sys.exit('交付核对中止。' + str(e))

