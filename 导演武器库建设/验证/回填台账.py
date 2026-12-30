"""从原台账生成独立的复验工作簿。原值、原公式、旧状态和签审栏均保留。"""
import argparse
import copy
import hashlib
import json
import math
import os
import re
import shlex
import sys
import tempfile
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape
from zipfile import ZipFile

sys.dont_write_bytecode = True
INDEX = '导演武器库/导演意图索引/'
DATA = INDEX + '决策资料/'
BASE = '导演武器库建设/'
TEST = BASE + '验证/'
ORIG = BASE + '建设与验收台账.xlsx'
PAGES = {
    '开工导航': (6, 18, ''), '执行计划': (10, 24, 'J'), '组合组件': (13, 167, 'KLM'),
    '十二维定义': (9, 15, 'I'), '二十卡试标': (10, 23, 'J'), '验收用例': (12, 23, 'JK'),
    '命令实测': (9, 35, 'HI'), '词典去向': (18, 400, 'OP'), '现场与素材': (12, 90, 'JK'),
    '逐卡核对': (16, 274, 'LM'), '入口联调': (8, 11, 'GH')
}
DIM = dict(情绪='emotion', 叙事='narrative', 心理='psychology', 关系='relationship',
           节奏='rhythm', 风格='style', 场景='scene', 情绪曲线='emotional_arc')
DIM_NAME = dict(emotion='情绪', narrative='剧情事件', psychology='心理状态', relationship='人物关系',
                intention='叙事目的', rhythm='节奏', style='视觉风格', scene='场景类型',
                emotional_arc='情绪与状态变化', information_control='信息控制',
                perspective='叙事视角', spatial_relationship='空间关系')
SRC = '基线/原卡176.sha256'


def require(ok, why):
    if not ok:
        raise ValueError(why)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def load(path):
    def unique(pairs):
        obj = {}
        for k, v in pairs:
            require(k not in obj, f'{path} 重复键 {k}')
            obj[k] = v
        return obj
    return json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=unique)


def letter(i):
    require(1 <= i <= 26, '本脚本只处理本项目的原始工作簿')
    return chr(i + 64)


def table(raw, strings):
    out = {}
    for row in ET.fromstring(raw).find('{*}sheetData'):
        n = int(row.get('r'))
        cells = out[n] = {}
        for c in row.findall('{*}c'):
            k = c.get('r').rstrip('0123456789')
            v = c.findtext('{*}v', '')
            if c.get('t') == 's':
                v = strings[int(v)]
            elif c.get('t') == 'inlineStr':
                v = ''.join(c.find('{*}is').itertext())
            if c.find('{*}f') is not None:
                v = '=' + c.findtext('{*}f')
            cells[k] = v
    return out


def original(path):
    with ZipFile(path) as z:
        require(z.testzip() is None, '原簿压缩包校验失败')
        nodes = ET.fromstring(z.read('xl/workbook.xml')).find('{*}sheets')
        require([x.get('name') for x in nodes] == list(PAGES), '页名或原页顺序有变')
        strings = [''.join(x.itertext()) for x in ET.fromstring(z.read('xl/sharedStrings.xml'))]
        data = {}
        for i, (name, (cols, end, _)) in enumerate(PAGES.items(), 1):
            raw = z.read(f'xl/worksheets/sheet{i}.xml')
            grid = table(raw, strings)
            require(max(grid) == end and max(grid[5 if i == 1 else 3]) == letter(cols),
                    name + ' 原行列有变，请对照输入文件')
            data[name] = grid
        return data, strings


def line_width(text):
    return sum(2.15 if unicodedata.east_asian_width(c) in 'WFA' else
               1.26 if c.isupper() or c in 'mw@' else 1.02 for c in text)


def height(text, width):
    # 对一个连续编号或文件名被 Excel 整段换行的情况预留余量。
    usable = max(5, (width - 1.8) * 0.86)
    lines = sum(max(1, math.ceil(line_width(s) / usable)) for s in text.splitlines())
    return 9 + 18 * lines


def put_cell(ref, value, style):
    require(value and len(value) < 32767, '文本为空或超长 ' + ref)
    require(not re.search(r'[\x00-\x08\x0b-\x0c\x0e-\x1f]', value), '单元格内含非法字符 ' + ref)
    return f'<c r="{ref}" s="{style}" t="inlineStr"><is><t>{escape(value)}</t></is></c>'


def patch_sheet(name, xml, changes, nav):
    # 不重新序列化全页。只填原先为空的专用格，并在最右边增补两列。
    cols, end, _ = PAGES[name]
    old, s, e = map(letter, (cols, cols + 1, cols + 2))
    out = xml.decode('utf8')
    widths = {}
    for n in ET.fromstring(xml).find('{*}cols'):
        for j in range(int(n.get('min')), int(n.get('max')) + 1):
            widths[letter(j)] = float(n.get('width'))
    widths.update({s: 24 if nav else 20, e: 68 if nav else 73})
    more = ''.join(f'<col min="{n}" max="{n}" width="{widths[letter(n)]}" customWidth="1"/>'
                   for n in (cols + 1, cols + 2))
    out = out.replace('</cols>', more + '</cols>')
    out = out.replace(f'<dimension ref="A1:{old}{end}"', f'<dimension ref="A1:{e}{end}"')
    out = out.replace(f'<autoFilter ref="A3:{old}{end}"', f'<autoFilter ref="A3:{e}{end}"')
    if nav:
        links = ''
        for j, title in enumerate(list(PAGES)[1:], 6):
            target = letter(PAGES[title][0] + 1)
            links += (f'<hyperlink ref="{s}{j}" location="\'{title}\'!{target}3" '
                      f'display="{escape(changes[j][s])}"/>')
        out = out.replace('</hyperlinks>', links + '</hyperlinks>')
    seen = set()

    def row_patch(m):
        start, body = m.groups()
        n = int(re.search(r' r="(\d+)"', start)[1])
        if n not in changes:
            return m[0]
        seen.add(n)
        ht = re.search(r' ht="([^"]*)"', start)
        high = float(ht[1]) if ht else 15
        for col, text in sorted(changes[n].items()):
            ref = col + str(n)
            if col <= old:
                pattern = r'<c r="' + ref + r'" s="(\d+)"/>'
                blank = re.search(pattern, body)
                require(blank is not None, name + ' 待填单元格不为空 ' + ref)
                body = body[:blank.start()] + put_cell(ref, text, blank[1]) + body[blank.end():]
            else:
                if n == (5 if nav else 3):
                    style = 9
                elif nav and n in (1, 2, 3, 16, 17, 18):
                    style = 1 if n == 1 else 2
                elif col == s:
                    style = 5 if nav else (11 if any(x in text for x in ('待', '需修订', '未验', '差异', '部分')) else 4)
                else:
                    style = 6 if n % 2 == 0 else 8
                body += put_cell(ref, text, style)
            high = max(high, height(text, widths[col]))
        require(high <= 405, f'{name} 第 {n} 行需要 {high} 磅，请压缩长段落')
        if ht:
            start = start.replace(ht[0], f' ht="{high:g}"')
        else:
            start = start[:-1] + f' ht="{high:g}" customHeight="1">'
        start = start.replace(f'spans="1:{cols}"', f'spans="1:{cols + 2}"')
        return start + body + '</row>'

    out = re.sub(r'(<row [^>]+>)(.*?)</row>', row_patch, out, flags=re.S)
    require(seen == set(changes), name + ' 有行未写入')
    return out.encode('utf8')


def patch_filters(raw):
    xml = raw.decode('utf8')
    for name, (cols, end, _) in list(PAGES.items())[1:]:
        before = f'{name}!$A$3:${letter(cols)}${end}'
        after = f'{name}!$A$3:${letter(cols + 2)}${end}'
        require(xml.count(before) == 1, name + ' 原筛选区域不唯一')
        xml = xml.replace(before, after)
    return xml.encode('utf8')


def compare(source, out, strings, changes):
    counts = Counter()
    with ZipFile(source) as old, ZipFile(out) as new:
        require(new.testzip() is None and old.namelist() == new.namelist(), 'ZIP 文件清单或校验错误')
        for file in old.namelist():
            a, b = old.read(file), new.read(file)
            if file == 'xl/workbook.xml':
                require(patch_filters(a) == b, '工作簿中筛选区域以外有变化')
                continue
            match = re.fullmatch(r'xl/worksheets/sheet(\d+)\.xml', file)
            if not match:
                require(a == b, '无关部件变化 ' + file)
                counts['原样部件'] += 1
                continue
            i = int(match[1])
            title = list(PAGES)[i-1]
            left, right = ET.fromstring(a), ET.fromstring(b)
            left_grid, right_grid = table(a, strings), table(b, strings)
            require(list(left_grid) == list(right_grid), title + ' 行号有变化')
            require(all(ET.tostring(left.find('{*}' + tag)) == ET.tostring(right.find('{*}' + tag))
                        for tag in ('mergeCells', 'dataValidations', 'conditionalFormatting', 'sheetViews')
                        if left.find('{*}' + tag) is not None), title + ' 合并、验证或冻结视图有变化')
            before = {c.get('r'): ET.tostring(c) for c in left.iterfind('.//{*}c') if len(c)}
            after = {c.get('r'): ET.tostring(c) for c in right.iterfind('.//{*}c') if len(c)}
            require(all(after.get(ref) == raw for ref, raw in before.items()), title + ' 原值、公式或格式有变化')
            expected = {f'{col}{row}' for row, vals in changes[title].items() for col in vals}
            require(after.keys() - before.keys() == expected, title + ' 出现预期外新增格')
            for row, vals in changes[title].items():
                require(all(right_grid[row].get(k) == v for k, v in vals.items()), f'{title} 第{row}行写入不全')
            counts['工作表'] += 1
            counts['原非空单元格'] += len(before)
            counts['原公式'] += len(left.findall('.//{*}f'))
            counts['回填及新增单元格'] += len(expected)
            if i > 1:
                counts['业务行'] += len(left_grid) - 3
    require(counts['工作表'] == 11 and counts['原公式'] == 9, '原始页数或公式数异常')
    return dict(counts)


class Review:
    def __init__(self, root, pages, config):
        self.root, self.pages, self.config = root, pages, config
        require(set(config) <= {'命令', '行为', '严格', '用例', '计划'}, '核验文件中有未知字段')
        self.detail = {name: {} for name in pages}
        self.counts = {}
        self.rows = Counter()
        self.evidence = set()
        self.consumed = set()
        self.memo = {}
        self.selectors = {}
        sys.path.insert(0, str(root / INDEX))
        from 拍法库 import Library
        self.lib = Library()
        self.cards, self.data = self.lib.cards, self.lib.data
        self.new = set(self.cards) - {r['A'] for i, r in pages['逐卡核对'].items() if i >= 4}
        self.current = self.lib.index['统计']
        self.original = {k: v for k, v in self.cards.items() if k not in self.new}
        self.presets = defaultdict(list)
        for dim, records in self.data['坐标'].items():
            for term, meta in records.items():
                for ref in meta['指向']:
                    self.presets[ref.partition('@')[0]].append((ref, dim, term))
        self.check_sources()

    def path(self, value):
        name = value.partition('#')[0]
        require(bool(name), '空证据路径')
        candidate = self.root / name
        if not candidate.exists():
            candidate = self.root / BASE / name
        candidate = candidate.resolve()
        require(self.root in candidate.parents and candidate.is_file(), '未找到证据文件 ' + value)
        return candidate

    def text(self, ref):
        p = self.path(ref)
        if p not in self.memo:
            self.memo[p] = p.read_text(encoding='utf-8-sig')
        return self.memo[p]

    def ref(self, value):
        p = self.path(value)
        require(p.stat().st_size, '证据文件为空 ' + value)
        fragment = value.partition('#')[2]
        if fragment:
            if p.suffix == '.json':
                if p not in self.selectors:
                    self.selectors[p] = load(p)
                cursor = self.selectors[p]
                for part in fragment.split('/'):
                    if isinstance(cursor, dict):
                        require(part in cursor, '证据缺 JSON 键 ' + value)
                        cursor = cursor[part]
                    elif isinstance(cursor, list):
                        found = [o for o in cursor if (isinstance(o, dict)
                            and any(str(o.get(key)) == part for key in ('编号', '键', '镜次', '验证')))
                            or (isinstance(o, list) and o and o[0] == part)]
                        require(len(found) == 1, '证据未定位到唯一记录 ' + value)
                        cursor = found[0]
                    else:
                        raise ValueError('证据层级过深 ' + value)
            elif m := re.fullmatch(r'第(\d+)行', fragment):
                require(0 < int(m[1]) <= len(self.text(value).splitlines()), '证据行号越界 ' + value)
            else:
                require(fragment in self.text(value), '证据未找到指定词 ' + value)
        loc = p.relative_to(self.root).as_posix()
        self.evidence.add(loc)
        return loc + ('#' + fragment if fragment else '')

    def check_sources(self):
        manifest = {}
        for s in self.text(SRC).splitlines():
            h, name = s.split('  ', 1)
            require(name not in manifest and digest(self.path(name).read_bytes()) == h, '原卡变动 ' + name)
            manifest[name] = h
        require(len(manifest) == 176, '原卡清单应为 176 项')
        snapshot = next((self.root / BASE / '基线').glob('原始知识库_*.zip'))
        self.snapshot = str(snapshot.relative_to(self.root))
        with ZipFile(snapshot) as z:
            names = {p for p in z.namelist() if not p.endswith('/')}
            require(len(names) == 409 and z.testzip() is None, '原库快照文件数或完整性异常')
            for p, h in manifest.items():
                require(digest(z.read(p)) == h, '快照和原卡清单不一致 ' + p)
            for k, row in self.original.items():
                for item, sig in [('路径', '摘要'), ('案例', '案例摘要')]:
                    if item in row:
                        p = '导演武器库/' + row[item]
                        require(digest(self.path(p).read_bytes()) == row[sig] == digest(z.read(p)),
                                '原件或案例与快照不一致 ' + k)
        require(len(self.original) == 271, '原卡数量必须为 176＋56＋39')
        self.baseline = {field: sum(len(card.get(field, [])) for card in self.original.values())
                         for field in ('搭配', '替代', '组件', '镜序')}
        require(self.baseline == dict(搭配=704, 替代=528, 组件=164, 镜序=196), '原引用计数不符')
        for k in self.new:
            require(self.cards[k]['层'] == 'L1' and k in self.data['单项'], '新增项缺少单项用法 ' + k)
            self.lib.source(k)
        def report_path(key, *choices):
            if key in self.config:
                return self.config[key]
            for name in choices:
                p = self.root / TEST / name
                if p.is_file() and p.stat().st_size:
                    return TEST + name
            raise ValueError('未找到证据报告 ' + key)
        self.tfile = report_path('行为', '全量复验/复测行为.json', '扩库/复测行为.json', '全量初验/复测行为.json')
        self.qfile = report_path('命令', '全量复验/旧命令.json', '扩库/合并副本旧命令.json', '起点/旧命令.json')
        self.strictfile = report_path('严格', '全量复验/严格.log', '扩库/入库回归/严格.log', '全量初验/严格.log')
        self.t = load(self.path(self.tfile))
        self.q = load(self.path(self.qfile))
        self.trials = self.t['分层前三']
        self.failed = {r[0] for r in self.t['失败']}
        require(set(self.trials) | self.failed == {f'T{i:02}' for i in range(1,21)},
                '需要 T01 至 T20 的完整复验明细')
        self.outputs = {r['编号']: r for r in self.q['命令']}
        require(not self.failed.intersection(self.trials) and len(self.trials) == self.t['符合'], 'T 统计与明细冲突')
        require(len(self.outputs) == len(self.q['命令']) == 32, '需要 32 条旧命令明细')
        self.checked = sum(r['符合'] is True for r in self.outputs.values())
        require(self.checked == self.q['复现'], '旧命令统计不一致')
        self.dims = load(self.path(INDEX + '检索单模板.json'))['directorial_intent']
        require(list(self.dims) == list(DIM_NAME), '检索单维度或顺序发生变化')
        self.oldterms = self.lib.index['旧词']
        self.typed = Counter()
        self.ids = defaultdict(list)
        for k, c in self.original.items():
            for dim, words in c['标签'].items():
                for word in words:
                    self.ids[dim, word, c['层']].append(k)
        def inherited(k):
            card = self.original[k]
            refs = card.get('组件', []) + [a for shot in card.get('镜序', []) for a in shot]
            return set(card['依赖']).union(*(inherited(a) for a in refs))
        self.defaults = {k: inherited(k) for k in self.original}
        self.extra = defaultdict(list)
        for k in self.new:
            for dim, words in self.cards[k]['标签'].items():
                for word in words:
                    self.extra[dim, word].append(k)

    def result(self, page, i, values, status, evidence):
        cols, _, fields = PAGES[page]
        row = self.pages[page][i]
        key = row['A']
        group = '计划' if page == '执行计划' else '用例' if page in ('入口联调', '验收用例', '命令实测') else None
        comments = []
        if group is not None and key in self.config.get(group, {}):
            entry = self.config[group][key]
            require(set(entry) == {'状态', '实测', '证据'} and isinstance(entry['证据'], list)
                    and entry['证据'] and all(isinstance(entry[k], str) and entry[k].strip() for k in ('状态', '实测')),
                    '核验明细应含状态、实测、证据列表 ' + key)
            status = entry['状态']
            require(len(status) <= 14, '状态过长 ' + key)
            values = dict(values)
            field = {'计划': 'J', '用例': {'A': 'H', 'T': 'K', 'Q': 'I'}.get(key[:1])}[group]
            values[field] = entry['实测']
            evidence = list(dict.fromkeys([*entry['证据'], *evidence]))
            self.consumed.add((group, key))
        if key in {'T18', 'T19', 'T20', '07.5', '复核.1'}:
            status = '待专业复核' if key == '复核.1' else '待实图'
            if (group, key) in self.consumed:
                raise ValueError('实图与人工签审需另行核实，禁止以外部简表覆盖 ' + key)
        require(set(values) == set(fields), f'{page} 第 {i} 行缺少应填字段')
        added = {}
        for col, text in values.items():
            require(isinstance(text, str) and text.strip(), f'{page} {col}{i} 空值')
            if row.get(col):
                comments.append('本轮' + self.pages[page][3][col] + '　' + text)
            else:
                added[col] = text
        refs = list(dict.fromkeys(self.ref(v) for v in evidence))
        require(refs and status, f'{page} {i} 行缺少证据或状态')
        added[letter(cols+1)] = status
        added[letter(cols+2)] = '\n'.join([*refs, *comments])
        self.detail[page][i] = added
        self.counts.setdefault(page, Counter())[status] += 1

    def combinations(self, r):
        k, atom = r['A'], r['C']
        c = self.data['组合'][k]
        role, why = c['组件'][atom]
        require(atom in self.cards[k]['组件'] and r['D'] == self.cards[atom]['名'], k + ' 组件不一致')
        self.rows[role] += 1
        notes = []
        for b in c['用法']:
            if atom in b['手段']:
                take = '采用'
            elif atom in b['可选']:
                take = '可选'
            else:
                notes.append(b['键'] + ' · 不用此项')
                continue
            needs = sorted(set(b['条件']) | set(self.lib.deps(atom)))
            notes.append(b['键'] + ' · ' + take + ('，核' + '、'.join(needs) if needs else '，按本项前提'))
        return dict(K=role, L='\n'.join(notes), M=why), '角色已核', [DATA + f'组合.json#{k}/组件/{atom}']

    def dimensions(self, r):
        name, d = r['B'], list(DIM_NAME)[int(r['A'])-1]
        require(name == DIM_NAME[d], name + ' 维度错位')
        template = self.dims[d]
        shape = '、'.join(k for k in template if k != '依据') if isinstance(template, dict) else '按次序保留每次触发与前后状态'
        count = len(self.lib.vocab[d])
        source = '决策索引.json#旧词/' + d if d in self.oldterms else '决策资料/坐标.json#' + d
        return {'I': f'{d}，{count} 个标准词。\n{shape}。'}, '字段已核', [
            INDEX + '检索单模板.json#directorial_intent/' + d, INDEX + source]

    def cards_row(self, r, trial):
        k = r['A']
        c = self.cards[k]
        level = c['层']
        require(c['名'] == r['B'], '旧卡主名变化 ' + k)
        if not trial:
            require(r['P'] == '导演武器库/' + c['路径'] and level == r['C'], '旧卡路径或层级变化 ' + k)
        datafile = {'L1': '单项', 'L2': '组合', 'L3': '序列'}[level]
        rec = self.data[datafile][k]
        ev = [DATA + datafile + '.json#' + k]
        if level == 'L1':
            extra = self.data['附加用法'].get(k, [])
            note = f'原卡一致，{1 + len(extra)} 种用法。\n替代 {rec["替代"]}'
            issue, goal = rec['失效'], rec['目标']
            if extra:
                ev.append(DATA + '附加用法.json#' + k)
        elif level == 'L2':
            note = f'{rec["定位"]}，{len(rec["组件"])} 项组件，{len(rec["用法"])} 个分支。'
            issue, goal = rec['判断'], rec['保住']
        else:
            steps, variants = rec['步骤'], rec['替换']
            require(len(steps) == len(c['镜序']), k + ' 步骤不一致')
            note = f'{len(steps)} 镜，{len(variants)} 项替换。\n原可选在第 {c["可选镜"]} 镜。'
            markers=self.data['段内用法'][k]['词位']
            joint=sum(all(len(g)>1 for g in groups) for groups in markers.values())
            note+=f'\n{len(markers)} 个直达词位，{joint} 个须多镜合看。'
            ev.append(DATA+'段内用法.json#'+k)
            issue, goal = rec['退出'], rec['核心']
        if level != 'L1':
            ev.append('导演武器库/' + c['案例'])
        if trial:
            links = list(dict.fromkeys(t for _, d, t in self.presets[k] if d == 'intention'))
            require(links, '缺少目的指向 ' + k)
            ev.append(DATA + '坐标.json#intention/' + links[0])
            return {'J': note + '\n' + goal}, '已核用法', ev
        return {'L': note, 'M': issue}, '已核原件' if level == 'L1' else '已核案例', ev

    def word(self, r):
        dim, term = DIM[r['B']], r['C']
        meta = self.oldterms[dim][term]
        require((meta['组'], meta['判据'], '、'.join(meta['别称'])) == (r['D'], r['E'], r['L']),
                '原词义、分类或同义表达有差异 ' + term)
        for alias in [term, *meta['别称']]:
            require(self.lib.lookup[dim, alias] == term, '词典映射失效 ' + alias)
        counts = [len(self.ids[dim, term, level]) for level in ('L1', 'L2', 'L3')]
        require(counts == [int(r[col]) for col in 'IJK'], '旧卡标注量不同 ' + term)
        for col, level in [('Q', 'L2'), ('R', 'L3')]:
            require(set(re.findall(r'[A-Z_]+_\d+', r[col])) == set(self.ids[dim, term, level]),
                    '分层引用不符 ' + term)
        ev = [INDEX + f'决策索引.json#旧词/{dim}/{term}']
        notes = []
        if dim == 'narrative':
            target, use, caution = self.data['旧词分流'][term]
            notes.extend((use, '反例　' + caution))
            ev.append(DATA + '旧词分流.json#' + term)
        else:
            target = DIM_NAME[dim]
        if term in self.data['同形词']:
            notes.append(self.data['同形词'][term])
            ev.append(DATA + '同形词.json#' + term)
        if term in self.data['边界'].get('新增同形', {}):
            notes.append(self.data['边界']['新增同形'][term])
            ev.append(DATA + '边界.json#新增同形/' + term)
        current=self.lib.word(dim,term)
        direct=current['直接用法']
        low=current['仅辅助']
        needs=current['有条件直达']
        require(len(direct)+len(low)==len(current['按用法']) and direct, '该词没有独立入口 '+term)
        notes.append(f'原来 {sum(counts)} 张。现有 {len(direct)} 个直达用法，{len(low)} 个辅助。例 {direct[0]}。')
        if needs:
            notes.append('辅助中待证可转直达　'+'、'.join(k+' 需 '+'、'.join(c) for k,c in needs.items()))
            ev.extend(DATA+'适用边界.json#'+key for key in needs)
        ev.append(DATA+'用法校正.json#'+direct[0])
        if current['最少镜组']:
            first=next(iter(current['最少镜组']))
            ev.append(DATA+'段内用法.json#'+first+'/词位/'+dim+'='+term)
        if (dim, term) in self.extra:
            notes.append('新增卡另计　' + '、'.join(sorted(self.extra[dim, term])))
        self.typed['同义'] += len(meta['别称'])
        self.typed['叙事'] += int(dim == 'narrative')
        return dict(O=target, P='\n'.join(notes)), '已核词义' if dim == 'narrative' else '已核索引', ev

    def condition(self, r):
        name = r['A']
        c = self.data['条件'][name]
        require(c['来源'] == '原库', '旧条件缺失 ' + name)
        by_level = defaultdict(list)
        for k, card in self.original.items():
            if name in self.defaults[k]:
                by_level[card['层']].append(k)
        require([len(by_level[level]) for level in ('L1','L2','L3')] == [int(r[col]) for col in 'EFG'],
                '原条件默认继承数量不符 ' + name)
        require(set(re.findall(r'[A-Z_]+_\d+', r['L'])) == set(by_level['L1']), '原条件来源不符 ' + name)
        refs = [DATA + '条件.json#' + name]
        hint = self.data['边界']['提示'].get(name)
        if hint:
            refs.append(DATA + '边界.json#提示/' + name)
        if not hint:
            for k in by_level['L2']:
                options = self.data['组合'][k]['用法']
                def needed(b):
                    return name in b['条件'] or any(name in self.lib.deps(a) for a in b['手段'])
                other = next((b for b in options[1:] if not needed(b)), None)
                if needed(options[0]) and other:
                    hint = f'{k} 默认受限时，另核“{other["键"]}”。' + other['代价']
                    refs.append(DATA + f'组合.json#{k}/用法/{other["键"]}')
                    break
        if not hint:
            for k in by_level['L1']:
                usage = self.data['单项'][k]
                alt = usage['替代']
                if name not in self.lib.deps(alt):
                    hint = f'{k} 受限时，可另核 {alt}。' + usage['代价']
                    refs.append(DATA + f'单项.json#{k}')
                    break
        if not hint:
            hint = f'未证实“{name}”就保留待核。' + r['D']
        return {'J': c['分组'] + '　' + c['取证'], 'K': hint}, '已核判据', refs

    def compare_query(self, args, key):
        # 把原有“已见／排除”作为本题指定的假设。只构造内存检索单，不执行表内命令。
        q = {'检索词': [], '条件': [], '依据': []}
        layers = []
        transforms = []
        i = 0
        while i < len(args):
            a = args[i]
            if a in ('--层', '--数量', '--已见', '--排除', '--读取'):
                i += 1
                value = args[i]
                if a == '--层':
                    layers.append(value)
                elif a == '--读取':
                    q['技巧'] = [value]
                elif a in ('--已见', '--排除'):
                    ref = key + '-' + str(i)
                    st = '具备' if a == '--已见' else '不具备'
                    q['依据'].append(dict(编号=ref, 来源='用户要求', 内容='命令指定的对照假设　' + value + st))
                    q['条件'].append(dict(条件=value, 状态=st, 依据=[ref]))
            elif a in ('--全匹配', '--仅已核实', '--扩展'):
                q[a[2:]] = True
            elif a == '--展开':
                pass
            elif a.startswith('--'):
                raise ValueError(key + ' 选项未经映射 ' + a)
            else:
                if '=' not in a:
                    dims = [d for d,t in self.lib.lookup if t == a]
                    require(len(dims) == 1, key + ' 裸词需要人工消歧 ' + a)
                    dim = dims[0]
                    label = '情绪变化' if dim == 'emotional_arc' else DIM_NAME[dim]
                    a = label + '=' + a
                    transforms.append('限定为' + a)
                q['检索词'].append(a)
            i += 1
        raw = self.lib.lookup_request(q, limit=1, layers=layers)
        shown = transforms.copy()
        for level, table in raw['分层'].items():
            preferred = next((table[s][0] for s in ('可用', '替代可用', '待核', '排除') if table.get(s)), None)
            if preferred:
                suffix = '@' + preferred['用法'] if preferred['用法'] not in ('单项','镜序') else ''
                shown.append(f'{level} {preferred["编号"]}{suffix} · {preferred["状态"]}')
            elif table.get('未核数'):
                shown.append(f'{level} 另有 {table["未核数"]} 条待核')
        if raw['未映射']:
            shown.append('含未映射词，不能按命中认定。')
        return '\n'.join(shown) if shown else '当前条件无候选。未放宽原查询。'

    def command(self, r):
        key = r['A']
        x = self.outputs[key]
        require(x['参数'] == shlex.split(r['G'])[3:] and x['问题'] == r['B'], '命令和记录不一致 ' + key)
        require(digest(x['原始输出'].encode()) == x['输出摘要'], '命令原始输出摘要无效 ' + key)
        current = self.compare_query(x['参数'], key)
        result = '旧入口退出 ' + str(x['退出']) + '。'
        if m := re.search(r'^找到 (\d+) 项', x['原始输出']):
            result += f'返回 {m[1]} 项。'
        elif x['退出']:
            result += '原入口不识别这个维度。'
        else:
            result += '已按编号展开。'
        if not x['符合']:
            result += '与基线有差异，查原始输出。'
        return dict(H=current, I=result), '基线相符' if x['符合'] else '基线差异', [
            self.qfile + '#命令/' + key, INDEX + '拍法库.py#lookup_request']

    def behavior(self, r):
        k = r['A']
        n = int(k[1:])
        refs = [self.tfile + ('#分层前三/' if k in self.trials else '#失败/') + k, TEST + f'检索单/{k}.json']
        if k not in self.trials:
            return dict(J='未取得合格的分层记录', K='请按失败明细定位，不使用预期候选代填。'), '需修订', refs
        rows = self.trials[k]
        show = []
        for level in ('L3','L2','L1'):
            terms = []
            for item in rows[level][:3]:
                only = item['用法'] in ('单项','镜序')
                name = item['编号'] + ('' if only else '@' + item['用法'])
                terms.append(name + '·' + item['判断'])
            show.extend([level + '　' + x for x in terms] or [level + '　无候选'])
        outcome = '程序符合'
        if n <= 12:
            evidence = TEST + '导演取舍.md'
            line = next(s for s in self.text(evidence).splitlines() if s.startswith('| ' + k + ' |'))
            explanation = line.split('|')[2].strip().replace('；','。')
            refs.append(evidence + '#' + k)
        elif n <= 17:
            tag = '甲乙丙丁戊'[n - 13]
            notes = {
                13: '甲第 3 段，碗放回原处。仍不清楚缺席者身份及母亲立场。',
                14: '乙第 1 段，门把半压时听到“你先”。复看确认同一句话接续、把手只回平一次，门始终未开。',
                15: '丙第 2 段，读到“房租已结清”，再看到翻扣。付款人及阿庄是否看清仍未知。',
                16: '丁第 3 段初读曾误认暧昧。调整年龄差和按键交接后，复看能分辨看脸和看镜头，亲属关系仍是推测。',
                17: '戊第 3 段让缝才见白裙与血迹。修正口形后复看能认出说话人。末段未确认死亡或闹铃去向。'
            }
            explanation = notes[n]
            outcome = '已核文字初看'
            evidence = TEST + '初看记录.md'
            require('| ' + tag + ' 1 |' in self.text(evidence) and k in self.text(TEST + '导演取舍.md'),
                    '未找到文字初看证据 ' + k)
            refs.extend([TEST + '导演取舍.md#' + k, evidence + '#' + tag])
            if n in (14,16,17):
                refs.append(TEST + '复看声画.json#' + {14:'乙', 16:'甲', 17:'丙'}[n])
        else:
            explanation = {
                18: '模拟单图下退机和底声仍待核。未提供真实照片。',
                19: '模拟补图及尺度记录只支持更新退机条件，底声仍待核。缺真实反向图。',
                20: '模拟证据把退机标为冲突，默认方案排除，保留留空分支。缺同场真实冲突图。'
            }[n]
            outcome = '待实图'
        return dict(J='\n'.join(show), K=explanation), outcome, refs

    def acceptance(self, r):
        k = r['A']
        path = TEST + '联调/' + k + '/'
        if k == 'A07':
            p = TEST + '联调/A07.json'
            rows = load(self.path(p))
            ok = sum(x['符合'] is True for x in rows)
            return {'G': f'独立包、失效路径、共享资料和静态索引，{ok}/{len(rows)} 项符合。',
                    'H': '缺库退出 3，明确未查。共享专业正文仍可读。此处只验包和回退。'}, (
                    '回退已核' if ok == len(rows) else '需修订'), [p]
        refs = [path + '委托.md']
        if k == 'A04':
            p = path + '交稿后正控.jsonl'
            controls = [json.loads(line) for line in self.text(p).splitlines()]
            require('平移' in self.text(path + '交稿.md') and all(x['退出'] == 0 for x in controls),
                    'A04 交稿或对照已变')
            return {'G': f'交稿后另做 {len(controls)} 次对照，均正常返回。没有交稿前进程文件。',
                    'H': '只续写移纸、放平和松手。稿面未重复前情。交稿后的调用不算创作时查库。'}, (
                    '稿面已核'), refs + [path + '交稿.md', p]
        if k == 'A08':
            read = self.text(path + '分段初看.md')
            require(all(t in read for t in ('持平','左腕','色差')), 'A08 初看结论有变化')
            for name in ('接入前', '接入后'):
                refs += [path + name + '/进程.jsonl', path + name + '/交稿.md']
            return {'G': '同一车内片段隔离交稿。两位观察者各看一版，逐段记录首次理解时点。',
                    'H': '都先猜色差，听到“细”才改判。左腕递回才读懂第二次邀亲。文字理解时点持平，车内距离仍待实排。'}, (
                    '已核对照'), [*refs, path + '分段初看.md']
        logs = [json.loads(x) for x in self.text(path + '进程.jsonl').splitlines()]
        body = [(i, x['正文'][0]) for i, x in enumerate(logs, 1) if not x.get('退出') and x.get('正文')]
        shared = [i for i,x in enumerate(logs, 1)
                  if x.get('正文摘录') and x['退出'] == 0 and '--read' in x['参数']]
        require(body, k + ' 缺少实际正文返回')
        files = ['交稿一.md','交稿二.md'] if k == 'A02' else ['交稿.md']
        draft = '\n'.join(self.text(path + p) for p in files)
        check = {
            'A01': ('MIX_014', ['4.8', '刀尖', '穿针'], '镜03约到全段第 4.8 秒可辨刀形。镜04仍在穿针，刀主身份未示。'),
            'A02': ('MIX_007', ['退机空间', '紧贴墙', '抬眼', '切回'], '机后由可退改为贴墙。抬眼后切回，宽景不提前露座。首份修订被拒，后续有成功返回。'),
            'A03': ('BLOCK_013', ['他改坐明早那班了。', '那我拿着。', '拇指', '松手'], '原话保留。“明早”时拇指一停，妹妹握稳票后姐姐才松手。交付剧本。'),
            'A05': ('SEQ_011', ['镜02｜1.2秒', '目光', '手'], '镜02改到 1.2 秒，目光落稳后才接空座。只提交本镜及接点，原片余量仍待核。'),
            'A06': ('MIX_009', ['收音机', '手停', '抬头'], '听清“收音机”手停，句末“了”收净才抬头。已读共享专业正文及组合，按同一处表演判断。')
        }[k]
        card, words, msg = check
        line = next((n for n,x in body if x == card), None)
        require(line and all(word in draft for word in words), k + ' 关键证据有变')
        if k == 'A02':
            attempts = [x for x in logs if '--基于' in x['参数']]
            require(attempts[0]['退出'] and not attempts[-1]['退出'], 'A02 修订过程变化')
        if k == 'A05':
            require(any('--基于' in x['参数'] and x['退出'] == 0 for x in logs), 'A05 缺少修订查询')
            refs.append(path + '变化.json')
        if k == 'A06':
            require(shared, 'A06 缺共享技法正文')
        refs += [path + '进程.jsonl#第' + str(line) + '行', *[path + p for p in files]]
        summary = f'进程第 {line} 行读到 {card} 正文。武器库正文返回 {len(body)} 次，共享技法读取 {len(shared)} 次。'
        return dict(G=summary, H=msg), '已核记录', refs

    def plans(self):
        stats = self.current
        dims = len(self.data['坐标'])
        rel = len({r[1] for r in self.data['关系']})
        require(rel == 8, '关系类别缺失')
        trial_keys = {r['A'] for n,r in self.pages['二十卡试标'].items() if n >= 4}
        components = sum(len(self.data['组合'].get(k,{}).get('组件',{})) for k in trial_keys)
        probe = load(self.path(TEST + '试点/复测.json'))
        fixture = {f'T{i:02}' for i in range(1,13)}
        pilot_ok = fixture.issubset(self.trials) and fixture == set(probe['分层前三'])
        start = TEST + '起点/'
        initial = TEST + '全量初验/'
        trial = TEST + '试点/'
        tests = []
        for n in ('原子','标签'):
            m = re.search(r'Ran (\d+) tests.*?\n\s*OK\s*$', self.text(start + n + '.log'), re.S)
            require(m, '起点测试缺结果 ' + n)
            tests.append(int(m[1]))
        books = [load(p) for p in sorted((self.root / '导演武器库/原子技巧标准/补充卡').glob('*.json'))]
        status = Counter(entry['review']['status'] for book in books for entry in book.values())
        require(sum(status.values()) == stats['L1'], '核对卡和索引数量不同')
        self.reviews = status
        names = '、'.join(self.cards[k]['名'] for k in sorted(self.new))
        new_refs = [INDEX + '决策索引.json#统计', DATA + '单项.json']
        additions = TEST + '扩库/合入.log'
        if self.new and (self.root / additions).is_file() and all(k in self.text(additions) for k in self.new):
            new_refs.append(additions)
        new_msg = f'新增 {len(self.new)} 张。{names}。已对照正文与单项用法，效果另核。' if names else '当前索引尚未增加 L1。补缺工作另记。'
        def checked(ids, yes):
            return yes if all(f'T{i:02}' in self.trials for i in ids) else '需修订'
        return {
            '00.1': ('起点已核', f'起点回归 {sum(tests)} 项。旧命令本次取证 {self.checked}/32 符合。严格专业复核单列。',
                     [start+'原子.log',start+'标签.log',self.qfile,start+'严格.log']),
            '00.2': ('原件一致', '快照 409 个文件完整。原卡 176 张逐一核对清单、快照和当前原件。', [SRC,self.snapshot]),
            '04.1': ('结构已核', f'原卡搭配 704 次、替代 528 次，组合组件 164 次。关系资料覆盖 {rel} 类。逐例专业判断仍需核实。',
                     [DATA+'关系.json',INDEX+'编目.py#REL']),
            '04.2': ('角色已核', f'试点 5 组共 {components} 项组件有角色及移除理由。原组建议与具体分支条件分列。',
                     [DATA+'组合.json#MIX_007',initial+'组合检查.log']),
            '03.1': ('映射已核', '信息分配 8 词均保留原词和分流。知情差要明确事实与时点，方向未知时保留待核。',
                     [DATA+'旧词分流.json#知情差',INDEX+'检索单.py']),
            '03.2': (checked([7,8,9,10], '程序已核'), f'原八维及新增 {dims} 维按原键核对。门后的知情顺序见 T07 至 T10。',
                     [INDEX+'检索单模板.json',self.tfile+'#分层前三/T07',TEST+'检索单/同门四问.json']),
            '04.3': (checked([2,3,4], '程序已核'), 'T02 至 T04 对照退机、固定留空和抬眼后切回。固定方案提前暴露空座时排除。',
                     [self.tfile+'#分层前三/T04',TEST+'行为复测.py#validate']),
            '04.4': (checked([5,18,19,20], '仅模拟核验'), 'T05 保留画外未知。T18 至 T20 模拟图证只检条件处理，未核真实场地。',
                     [self.tfile+'#分层前三/T18',TEST+'检索单/T20.json']),
            '05.1': ('试标已核', '12 张单项、5 组组合、3 套序列均有目的指向，逐卡可查。原卡摘要一致。',
                     [DATA+'坐标.json#intention',SRC]),
            '06.1': (checked([4,7,8,9], '程序已核'), '切回只替换第 4 镜，第 5 镜原可选保留。另核门后先见、同步和未知。',
                     [DATA+'序列.json#SEQ_011/替换',initial+'逐镜检查.log',self.tfile+'#分层前三/T04']),
            '07.1': ('接口已核', '当前入口对照 32 个旧问题。旧入口未知维度的退出值与有效零命中分别记录。',
                     [self.qfile, INDEX+'拍法库.py#lookup_request',initial+'复测检索.log']),
            '07.2': ('程序符合' if pilot_ok else '需修订', f'试点复测 {probe["符合"]}/12。当前报告中前 12 项有 {len(fixture.intersection(self.trials))} 份分层记录。',
                     [trial+'复测.json',self.tfile,trial+'新增检索.log']),
            '04.5': ('结构已核', f'56 组原组件逐一核对，当前 {stats["组合分支"]} 个分支。87 项原条件按原调用方式核算。',
                     [DATA+'组合.json',DATA+'条件.json',initial+'组合检查.log']),
            '05.2': ('索引已核', f'397 个原标准词、{self.typed["同义"]} 个同义表达逐项核对。{len(self.data["同形词"])} 个旧同形词保留辨析。',
                     [INDEX+'决策索引.json#旧词',DATA+'同形词.json',DATA+'旧词分流.json']),
            '06.2': ('原件一致', f'原 271 张卡及 95 篇案例摘要一致。序列 196 步，当前 {stats["序列替换"]} 项替换。逐镜日志保留初验口径。',
                     [INDEX+'决策索引.json#卡',DATA+'序列.json',initial+'逐镜检查.log']),
            '07.3': ('已查新增卡' if self.new else '待补缺', new_msg, new_refs),
            '07.4': (checked(range(13,18),'已核文字初看'), '五段项目戏保留初看误读与修订。车内片段另做接入前后对照。未播放成片。',
                     [TEST+'初看记录.md',TEST+'复看声画.json',TEST+'联调/A08/分段初看.md']),
            '07.5': ('待实图', 'T18 至 T20 使用模拟条件。虚拟场地图只供演练，真实单图、反向补图、冲突图均未验。',
                     [self.tfile, TEST+'检索单/T20.json'] + [TEST+fn for fn in ('读图演练/读图记录.md','全量复验/读图复验.json')
                                                              if (self.root / TEST / fn).is_file()]),
            '07.6': ('已核联调记录', '入口联调逐项列出实际调用、稿面、回退和盲读。普通段未见交稿前进程记录。实图调用待素材。',
                     [TEST+'联调/A01/进程.jsonl',TEST+'联调/A04/交稿后正控.jsonl',TEST+'联调/A07.json']),
            '后续': ('保留交接', '08 至 10 仅保留交接。未核成片或下游生产效果。', [BASE+'持续工作提示词.md']),
            '复核.1': ('待专业复核', f'当前 {stats["L1"]} 张中，待专业复核 {status["待专业复核"]} 张，已签审 {status["已专业复核"]} 张。技术校验另计。',
                       ['导演武器库/原子技巧标准/专业复核清单.md', self.strictfile])}

    def build(self):
        methods = {'组合组件': self.combinations, '十二维定义': self.dimensions,
                   '二十卡试标': lambda r: self.cards_row(r, True),
                   '验收用例': self.behavior, '命令实测': self.command, '词典去向': self.word,
                   '现场与素材': self.condition, '逐卡核对': lambda r: self.cards_row(r, False),
                   '入口联调': self.acceptance}
        for name, method in methods.items():
            for i, row in self.pages[name].items():
                if i > 3:
                    self.result(name, i, *method(row))
        require(self.typed['同义'] == 706 and self.typed['叙事'] == 75, '未覆盖全部旧词')
        require(sum(self.rows.values()) == 164, '组件覆盖不足')
        plan = self.plans()
        for i, r in self.pages['执行计划'].items():
            if i > 3:
                status, detail, evidence = plan[r['A']]
                self.result('执行计划', i, {'J':detail}, status, evidence)
        expected = {(section,key) for section in ('计划','用例') for key in self.config.get(section,{})}
        require(self.consumed == expected, '核验编号无法定位 ' + str(expected-self.consumed))
        notes = {
            '执行计划':'保留原状态。按任务看本轮证据，图片和专业复核单列。',
            '组合组件':'按实际分支逐项读。采用指该分支使用的组件，另核其他组件条件。',
            '十二维定义':'按检索单模板和词典核键名。留空的维度不推断剧情事实。',
            '二十卡试标':'按当前单项、分支和序列重新核实，原先建议只供对读。',
            '验收用例':'每层至多三项。程序断言、文字初看和真实图证分别记录。',
            '命令实测':'新版对照每层列首个可用、替代或待核项。旧入口退出值单列。',
            '词典去向':'保留原卡统计。单项、分支及序列分别计算，新增卡另列。',
            '现场与素材':'核对如何取证。实际场地是否具备，须按镜次另查。',
            '逐卡核对':'只统计原 271 张。新增单项另见导航。专业签审保留原记录。',
            '入口联调':'核对实际委托、过程和交稿。文字观察与实拍分开。'}
        for name, (cols, end, _) in list(PAGES.items())[1:]:
            s, e = letter(cols + 1), letter(cols + 2)
            self.detail[name][2] = {s:'复验口径', e:notes[name]}
            self.detail[name][3] = {s:'本次复验', e:'证据位置'}
            require(set(self.detail[name]) == set(range(2,end+1)), '复验记录不完整 ' + name)
        nav = self.detail['开工导航']
        nav[1] = {'G':'本次复验', 'H':'按原件和实际记录核对'}
        nav[2] = {'G':'保留基线', 'H':'左侧已完成列仍按建设前状态统计，原公式保持不变。'}
        nav[3] = {'G':'查看明细', 'H':'点下方蓝字到各页最右两列。证据路径从项目根目录起算。'}
        nav[5] = {'G':'本轮记录 · 点击查看', 'H':'实测范围与未决事项'}
        c = self.current
        heads = [
            '按任务列出依据及边界。原有状态栏保留，待实图与专业复核分开。',
            f'必选 {self.rows["必选"]}，推荐 {self.rows["推荐"]}，可选 {self.rows["可选"]}。现有 {c["组合分支"]} 种分支。',
            f'原八维加四个新维度。当前新增标准词 {c["新增词"]} 个。',
            '12 张单项、5 组组合、3 套序列均能按原编号找到目的及用法。',
            f'程序报告 {len(self.trials)}/20 符合。5 段文字初看另列。最后 3 项仅模拟，待实图。',
            f'旧入口 {self.checked}/32 相符。新版按相同问题取分层首项，候选需复核。',
            f'旧词 397 个，同义表达 706 个。叙事词分流 75 个，旧同形词 {len(self.data["同形词"])} 个。',
            f'原条件 87 项，新增 {c["条件"]-87} 项另计。条件判据不能证明现场可行。',
            f'原卡 176＋56＋39 张。当前基础卡 {c["L1"]} 张，含新增 {len(self.new)} 张。95 篇原案例保持一致。',
            '联调含自然委托、局部改镜、旧资料、缺库回退及接入前后初看。']
        for j, title in enumerate(list(PAGES)[1:], 6):
            count = sum(self.counts[title].values())
            require(self.pages['开工导航'][j]['B']==title and int(self.pages['开工导航'][j]['C']) == count,
                    '首页统计行数不符 ' + title)
            nav[j] = {'G': f'查看 {count} 条', 'H': heads[j-6]}
        nav[16] = {'G':'新增基础卡', 'H': '、'.join(sorted(self.new)) or '本次读取的索引尚未增加基础卡。'}
        nav[17] = {'G':'专业签审', 'H':f'待复核 {self.reviews["待专业复核"]} 张。程序检查和文字分析均不计作专业签审。'}
        nav[18] = {'G':'使用范围', 'H':'检索条件按文字和已有记录复验。实图、试拍和成片效果仍待核。'}
        return self.detail


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--根目录', type=Path, default=Path(__file__).resolve().parents[2],
                        help='项目根目录，脚本放在导演武器库建设/验证内时可省略')
    parser.add_argument('--核验', type=Path, help='指定正式报告和逐项复核证据的 JSON 文件')
    parser.add_argument('--输出', type=Path, help='写入独立 xlsx，原始建设台账不可覆盖')
    parser.add_argument('--仅校验', action='store_true', help='只读检查已有输出与当前证据是否一致')
    args = parser.parse_args()
    root = args.根目录.resolve()
    source = root / ORIG
    source_hash = digest(source.read_bytes())
    output = (args.输出 or (root / BASE / '建设与验收台账_复验.xlsx')).resolve()
    require(output.suffix.lower()=='.xlsx' and output != source.resolve()
            and not (output.exists() and output.samefile(source)), '不得覆盖原簿，输出请用独立的 .xlsx 路径')
    config = load(args.核验) if args.核验 else {}
    pages, strings = original(source)
    review = Review(root, pages, config)
    changes = review.build()
    if args.仅校验:
        result = compare(source, output, strings, changes)
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=output.parent, suffix='.xlsx', delete=False) as temp:
            tmp = Path(temp.name)
        try:
            with ZipFile(source) as old, ZipFile(tmp, 'w') as new:
                new.comment = old.comment
                for info in old.infolist():
                    raw = old.read(info.filename)
                    m = re.fullmatch(r'xl/worksheets/sheet(\d+)\.xml', info.filename)
                    if m:
                        title = list(PAGES)[int(m[1])-1]
                        raw = patch_sheet(title, raw, changes[title], title=='开工导航')
                    elif info.filename == 'xl/workbook.xml':
                        raw = patch_filters(raw)
                    new.writestr(copy.copy(info), raw)
            result = compare(source, tmp, strings, changes)
            require(digest(source.read_bytes()) == source_hash, '原簿在处理期间发生变化')
            os.chmod(tmp, source.stat().st_mode & 0o666)
            os.replace(tmp, output)
        finally:
            if tmp.exists():
                tmp.unlink()
    print(json.dumps(dict(输出=output.name, 原簿摘要=source_hash, 报告来源=[review.ref(x) for x in (review.tfile,review.qfile,review.strictfile)], 结构核对=result, 取证文件=len(review.evidence),
                          原库引用=review.baseline, 新增卡=sorted(review.new), 本次复验=review.counts,
                          声明='签审与实图不计入程序检查。'), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (OSError, KeyError, ValueError, TypeError, ImportError, ET.ParseError) as exc:
        sys.exit('台账回填中止，保留原簿。' + str(exc))
