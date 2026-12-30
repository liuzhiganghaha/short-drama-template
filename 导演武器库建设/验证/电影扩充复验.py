"""验证这一批电影用法的出处、正文、现场条件和取段。不使用真实现场的证明。"""
from collections import Counter
from pathlib import Path
from urllib.parse import unquote
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
LIB = ROOT / '导演武器库'
sys.path.insert(0, str(LIB / '导演意图索引'))
from test_扩展 import Library, trial, Request


def verify():
    db = Library()
    guide = LIB / '电影场景库.md'
    text = guide.read_text()
    films = re.findall(r'^### (F\d\d) 《(.+?)》', text, re.M)
    assert len(films) == 19 and len({title for _, title in films}) == 17
    sources = dict(re.findall(r'^### (F\d\d) .+\n\n[^\n]*\]\((https://[^)]+)\)', text, re.M))
    assert set(sources) == dict(films).keys()
    basic = set(re.findall(r'^`([A-Z_]+_\d+@[^`]+)`　', text, re.M))
    assert len(basic) == 25 and len({db.cards[v.split('@')[0]]['库'] for v in basic}) == 16
    mixes = [f'MIX_{i:03}' for i in range(62, 68)]
    sequences = [f'SEQ_{i:03}' for i in range(40, 44)]
    files = [guide]
    for code in mixes + sequences:
        files.extend(LIB / db.cards[code][k] for k in ('路径', '案例'))
        assert re.search(r'F\d\d 《', db.source(code, True)), code
    for p in files:
        for url in re.findall(r'\]\(([^)]+)\)', p.read_text()):
            if not url.startswith('https://'):
                assert (p.parent / unquote(url)).exists(), (p, url)

    def query(key, word, **facts):
        request = trial(检索词=['intention=' + word], 全匹配=True, **facts)
        results = db.lookup_request(request, limit=0, debug=True)['核对']
        return next(v for group in results.values() for v in group if v['编号']+'@'+v['用法'] == key)

    counts = Counter()
    refs = basic | {code+'@'+b['键'] for code in mixes for b in db.usages(code)}
    assert len(refs) == 37
    seen = set()
    for key in sorted(refs):
        branch = db.detail(key, body=True)['选定用法']
        ident = branch['片例'][:3]
        assert sources[ident] == branch['出处']
        seen.add(ident)
        assert all(branch[k] for k in ('触发', '声画', '揭示', '失效', '代价'))
        goals = [t for d, t in db.effective[key] if d == 'intention']
        assert goals, key
        word = goals[0]
        initial = query(key, word)
        needs = set(initial['依赖'])
        assert initial['状态'] == '待核' and needs, (key, initial)
        ready = query(key, word, on=needs)
        assert ready['状态'] in ('可用', '替代可用'), (key, ready)
        counts['按目的查得并展开'] += 1
        for cond in sorted(needs):
            off = query(key, word, on=needs-{cond}, off={cond})
            missing = query(key, word, on=needs-{cond})
            assert off['状态'] == '排除' and cond in str(off['冲突']), (key, cond, off)
            assert missing['状态'] == '待核' and cond in missing['待核'], (key, cond, missing)
            counts['条件缺失及否定对照'] += 1
        for code in set(branch['手段']):
            assert query(key, word, on=needs, 禁用=[code])['状态'] == '排除'
            counts['手段禁用'] += 1
    assert seen == sources.keys()
    for code in sequences:
        key = code+'@镜序'
        word = next(t for d, t in db.effective[key] if d == 'intention')
        assert query(key, word)['状态'] == '待核'
        slots = db.data['段内用法'][code]['词位']
        size = len(db.cards[code]['镜序'])
        for mask in range(1, 2**size):
            shots = [i+1 for i in range(size) if mask & (1 << i)]
            req = Request(dict(取段={code: shots}), db)
            got = {d+'='+t for d,t in db.labels_for(req,code,'镜序')}
            assert got == {t for t,groups in slots.items() if any(set(g)<=set(shots) for g in groups)}
            counts['新序列取段'] += 1

    # 反例。只有事后证据时，不得把违约剪成与发言同时发生。
    key = 'MIX_067@默认'
    assert query(key, '异地行动反证承诺', off=['同时事件'])['状态'] == '排除'
    later = 'MIX_067@事后对照空位'
    assert ('intention', '异地行动反证承诺') not in db.effective[later]
    return dict(影片=17, 段落=len(seen), 基础库=16, 组合=len(mixes), 镜序=len(sequences), **counts)


if __name__ == '__main__':
    print(json.dumps(verify(), ensure_ascii=False, indent=2))
