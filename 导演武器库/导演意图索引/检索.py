"""按技法、意图和场景条件检索。三层共用统一标签词典，支持上位分类和同义表达。"""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from runpy import run_path
import re
import sys
from urllib.parse import unquote

try:
    import yaml
except ImportError:
    sys.exit("命令行检索需要 PyYAML，可用 python3 -m pip install PyYAML 安装。")

BASE = Path(__file__).resolve().parents[1]
INDEX = BASE / "导演意图索引"
DIMS = dict(
    emotion="情绪",
    narrative="叙事",
    psychology="心理",
    relationship="关系",
    rhythm="节奏",
    style="风格",
    scene="场景",
    emotional_arc="情绪曲线",
)
TITLES = "景别 机位 运镜 镜头光学 焦点景深 构图 视角 场面调度 光影 色彩 时间表现 剪辑 转场 声音设计 特殊摄影 视觉叙事".split()
LAYERS = {2: "L2 组合技巧库", 3: "L3 镜头序列库"}
FIELDS = {
    "": "id name english_name category subcategory definition principle intentions tags parameters conditions relations prompt".split(),
    "principle": ["visual", "psychological"],
    "tags": list(DIMS),
    "parameters": "direction speed stability start_shot end_shot focal_length duration_reference".split(),
    "conditions": ["recommended", "avoid"],
    "relations": ["compatible", "alternatives"],
    "prompt": ["zh", "en"],
}
HEADERS = "技巧定义 视听原理 导演意图 多维度检索标签 执行参数 使用条件 技巧关联 AI视频提示词".split()


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


class Vocabulary:
    """标准词只在所属维度内唯一。别名与父类不能覆盖同维已有词。"""

    def __init__(self, path):
        self.entries = {}
        self.groups = defaultdict(list)
        self.names = {}
        dim = None
        titles = {v: k for k, v in DIMS.items()}
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if line.startswith("## "):
                dim = titles.get(line[3:].strip())
            if not line.startswith("|") or line.startswith(("|---", "| 上位分类 |")):
                continue
            where = f"{path.name} 第 {n} 行"
            cells = [s.strip() for s in line.strip("|").split("|")]
            check(dim and len(cells) == 5 and all(cells), f"{where} 维度或列不正确")
            group, tag, meaning, alias, nearby = cells
            check("—" not in (group, tag, meaning), f"{where} 分类、标准词与判据不可省略")
            synonyms = [] if alias == "—" else alias.split("、")
            related = []
            for word in [] if nearby == "—" else nearby.split("、"):
                title, mark, name = word.partition("=")
                check(mark and title in titles and name, f"{where} 相关标签应写作 维度=标准词")
                related.append((titles[title], name))
            pair = (dim, tag)
            check(pair not in related and len(set(related)) == len(related), f"{where} 相关标签自指或重复")
            for value in [tag, *synonyms, group]:
                check(
                    value.strip() == value and not re.search(r"[\s=、|]", value) and value,
                    f"{where} 词名格式错误",
                )
            for value in [tag, *synonyms]:
                check((dim, value) not in self.names, f"{where} 标准词或同义表达重复 {value}")
                self.names[dim, value] = pair
            self.entries[pair] = (group, meaning, synonyms, related)
            self.groups[dim, group].append(pair)
        check({d for d, t in self.entries} == set(DIMS), "统一词典未覆盖八个维度")
        check(not set(self.groups).intersection(self.names), "上位分类与本维度的标准词或同义表达重名")
        for pair, (_, _, _, nearby) in self.entries.items():
            for target in nearby:
                check(
                    target in self.entries, f"{self.label(pair)} 关联了不存在的标准词 {self.label(target)}"
                )

    @staticmethod
    def label(pair):
        dim, word = pair
        return f"{DIMS[dim]}={word}"

    def validate(self, tags, path, allow_empty=False):
        check(isinstance(tags, dict) and list(tags) == list(DIMS), f"{path} 需要按顺序标齐八维标签")
        for dim, values in tags.items():
            check(
                isinstance(values, list)
                and (allow_empty or values)
                and all(isinstance(t, str) and t.strip() for t in values),
                f"{path} {DIMS[dim]}需要非空词列表",
            )
            check(len(values) == len(set(values)), f"{path} {DIMS[dim]}标签重复")
            for word in values:
                if (dim, word) in self.entries:
                    continue
                replacement = self.names.get((dim, word))
                if replacement:
                    raise ValueError(f"{path} {word} 为同义表达，请写 {self.label(replacement)}")
                actual = [self.label(pair) for (d, t), pair in self.names.items() if t == word]
                hint = "，词典中已有 " + "、".join(actual) if actual else "，请先核对统一标签词典"
                raise ValueError(f"{path} 未登记 {DIMS[dim]}={word}" + hint)

    def resolve(self, query, expand=False):
        """先按指定维度解析词义。主动扩展时，相关词可跨维度。"""
        label, sep, value = query.partition("=")
        if sep:
            dims = [d for d, title in DIMS.items() if label in (d, title)]
            check(dims, "未知标签维度 " + label)
        else:
            dims = list(DIMS)
            value = label
        check(value.strip(), "查询词为空")
        exact = set()
        for d in dims:
            if (d, value) in self.names:
                exact.add(self.names[d, value])
            else:
                exact.update(self.groups.get((d, value), ()))
        check(not sep or exact, f"词典中没有 {query}，可用 --查词 {value} 核对维度和用词")
        related = set()
        if expand:
            for pair in exact:
                related.update(self.entries[pair][3])
        return exact, related - exact

    def describe(self, query, cards, levels):
        pairs, _ = self.resolve(query)
        check(pairs, f"词典尚未收录 {query}")
        for pair in sorted(pairs):
            dim, tag = pair
            group, meaning, aliases, related = self.entries[pair]
            counts = Counter(levels[k] for k, x in cards.items() if tag in x["tags"][dim])
            print(f"{DIMS[dim]} › {group} › {tag}　L1 {counts[1]} · L2 {counts[2]} · L3 {counts[3]}")
            print("  " + meaning)
            if aliases:
                print("  同义表达　" + "、".join(aliases))
            if related:
                print("  相关标签　" + "、".join(map(self.label, related)))


class Catalog(dict):
    def __init__(self, base):
        super().__init__()
        self.vocab = Vocabulary(base / "导演意图索引" / "统一标签词典.md")


def strategy_tags(text, p):
    rows = text.strip().splitlines()
    check(
        rows[:2] == ["| 检索维度 | 标签 |", "|---|---|"] and len(rows) == 2 + len(DIMS),
        f"{p} 八维标签表不完整",
    )
    tags = {}
    for line, (d, label) in zip(rows[2:], DIMS.items()):
        title, words = (s.strip() for s in line.strip("|").split("|"))
        check(title == label, f"{p} 标签维度应为 {label}，实际为 {title}")
        tags[d] = words.split("、")
    return tags


class CardLoader(getattr(yaml, "CSafeLoader", yaml.SafeLoader)):
    """避免解析时同名字段悄悄覆盖前面的值。"""

    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep=deep)
        check(len(result) == len(node.value), f"字段重复，检查第 {node.start_mark.line + 1} 行附近")
        return result


def atomic(p, text):
    x = yaml.load(text, Loader=CardLoader)
    for part, keys in FIELDS.items():
        fields = x[part] if part else x
        check(
            isinstance(fields, dict) and list(fields) == keys, f"{p} {part or '主卡'}字段或顺序与样卡不符"
        )
    check(
        re.findall(r"^# .*", text, re.M) == [f"# {i}. {s}" for i, s in enumerate(HEADERS, 1)],
        f"{p} 八个小节标题与样卡不符",
    )
    check(
        all(s in text for s in ["\ndefinition: >\n", "\n  zh: >\n", "\n  en: >\n"]),
        f"{p} 定义与提示词须使用样卡的多行格式",
    )
    return x


def strategy(p, text, level, targets):
    """读标准组合页和通用镜序表。应用案例与可选拍法不进入主方案依赖。"""

    def links(line):
        keys = []
        for name, path in re.findall(r"\[([^]]+)\]\(([^)]+)\)", line):
            target = unquote(path)
            check(target in targets and Path(target).stem == name, f"{p} 错误链接 {name} {path}")
            keys.append(targets[target])
        check(keys, f"{p} 缺少技巧链接")
        return keys

    title, tags, body = text.strip().split("\n\n", 2)
    code, name = title.removeprefix("# ").split("　", 1)
    x = dict(id=code, name=name, tags=strategy_tags(tags, p))
    for old, label in re.findall(r"^旧编号　(\S+)　(.+)$", body, re.M):
        x.setdefault("legacy", {})[old] = label
    body = body.split("\n\n旧编号　", 1)[0]
    sections = re.split(r"^## ([^\n]+)\n", body, flags=re.M)
    fields = {h: v.strip() for h, v in zip(sections[1::2], sections[2::2])}
    expected = (
        "导演意图 技巧组合 组合原理 执行顺序 适用条件 禁忌与替代 单帧提示词 中文视频提示词 英文视频提示词 应用案例"
        if level == 2
        else "叙事目的 剧情前提 镜头顺序 现场调整 可选拍法 应用案例"
    )
    check(sections[1::2] == expected.split() and all(fields.values()), f"{p} 小节缺失、为空或顺序错误")
    case = re.fullmatch(r"\[([^]]+)\]\(([^)]+)\)", fields["应用案例"])
    check(case and unquote(case[2]) == f"../应用案例/{code} {case[1]}.md", f"{p} 应用案例链接错误")
    x.update(case=Path(unquote(case[2])[3:]), case_name=case[1])
    if level == 2:
        steps = fields["执行顺序"].splitlines()
        check(
            len(steps) == 3
            and all(
                t.startswith(f"{i}. {s}　") and t.split("　", 1)[1].strip()
                for i, (s, t) in enumerate(zip(("起幅", "变化", "落幅"), steps), 1)
            ),
            f"{p} 执行顺序不完整",
        )
        when, _, extra = fields["适用条件"].partition("\n\n拍前核对　")
        x["requires"] = extra.split("、") if extra else []
        x.update(
            components=links(fields["技巧组合"]),
            execution=fields["导演意图"],
            principle=fields["组合原理"],
            steps=steps,
            when=when,
            alternative=fields["禁忌与替代"],
            image=fields["单帧提示词"],
            prompt=dict(zh=fields["中文视频提示词"], en=fields["英文视频提示词"]),
        )
    else:
        shots = []
        rows = fields["镜头顺序"].splitlines()
        check(
            rows[:2]
            == ["| 镜次 | 叙事任务 | 画面与声音 | 切点与衔接 | 调用技巧 |", "|---|---|---|---|---|"],
            f"{p} 镜序表头错误",
        )
        for row in rows[2:]:
            number, beat, action, cut, refs = [s.strip() for s in row.strip("|").split("|")]
            check(number == f"{len(shots) + 1:02}" and beat and cut, f"{p} 镜号、任务或切点错误")
            shots.append(dict(beat=beat, action=action, cut=cut, techniques=links(refs)))
        alt = fields["可选拍法"].split("　", 2)
        match = re.fullmatch(r"第 (\d+) 镜", alt[0])
        check(
            len(alt) == 3 and match and 1 <= int(match[1]) <= len(shots) and alt[2].strip(),
            f"{p} 替换镜次错误",
        )
        (option,) = links(alt[1])
        x.update(
            aim=fields["叙事目的"],
            when=fields["剧情前提"],
            shots=shots,
            alternative=fields["现场调整"],
            swap=int(match[1]),
            option=option,
            reason=alt[2],
        )
    return x


def unique_json(pairs):
    obj = {}
    for k, v in pairs:
        check(k not in obj, f"现场资料中有重复键或编号 {k}")
        obj[k] = v
    return obj


def load(base=BASE):
    cards, paths, levels, targets = Catalog(base), {}, {}, {}
    for level in (1, 2, 3):
        files = base.rglob("*.yaml") if level == 1 else (base / LAYERS[level]).glob("*.md")
        for f in sorted(files):
            p = f.relative_to(base)
            text = f.read_text(encoding="utf-8")
            try:
                x = atomic(p, text) if level == 1 else strategy(p, text, level, targets)
            except (yaml.YAMLError, ValueError, TypeError, KeyError) as exc:
                raise ValueError(f"{p} 解析失败，{exc}") from exc
            k = x["id"]
            check(
                re.fullmatch(r"[A-Z_]+_\d{3,}", k) and k not in cards, f"{p} 编号缺失、格式错误或重复 {k}"
            )
            check(x["name"] == f.stem, f"{p} 卡名和文件名不一致")
            cards[k], paths[k], levels[k] = x, p, level
            targets["../" + p.as_posix()] = k
    supplement = json.loads(
        (base / "导演意图索引" / "现场资料.json").read_text(encoding="utf-8"), object_pairs_hook=unique_json
    )
    check(set(supplement) == {k for k in cards if levels[k] == 1}, "现场资料与原子卡编号不一致")
    # 保留迁移前只能通过旧关键词找到的组合或序列，不混入八维检索。
    legacy = json.loads((base / "导演意图索引" / "旧检索词.json").read_text(encoding="utf-8"))
    aliases = defaultdict(list)
    for word, keys in legacy.items():
        check(
            word and isinstance(keys, list) and keys and len(keys) == len(set(keys)),
            f"旧检索词格式错误 {word}",
        )
        for key in keys:
            check(levels.get(key) in (2, 3), f"旧检索词 {word} 指向无效编号 {key}")
            aliases[key].append(word)
    lookup = {}
    for k, x in cards.items():
        if levels[k] != 1:
            supplement[k] = {
                "legacy": x.get("legacy", {}),
                "aliases": [x["case_name"]],
                "old_terms": aliases[k],
                "requires": x.get("requires", []),
            }
            if levels[k] == 2 and x["name"].startswith("表现"):
                supplement[k]["aliases"].append(x["name"][2:])
            case = base / x["case"]
            check(case.is_file(), f"{k} 缺少应用案例")
            back = "../" + paths[k].as_posix().replace(" ", "%20")
            check(f"]({back})" in case.read_text(encoding="utf-8"), f"{k} 案例未链回通用方法")
        ext = supplement.setdefault(k, {})
        for title in [x["name"], *ext.get("aliases", [])]:
            check(title not in lookup or lookup[title] == k, "别名重复 " + title)
            lookup[title] = k
    # 编号只用于检索。原文中的卡名与八组字段始终保持原样。
    for k, x in cards.items():
        if levels[k] == 1:
            for label, names in x["relations"].items():
                check(
                    isinstance(names, list) and all(s in lookup for s in names),
                    f"{k} {label} 中有未知技法 {names}",
                )
                x["relations"][label] = [lookup[s] for s in names]
    return cards, paths, levels, supplement


def refs(x, level):
    if level == 1:
        return x["relations"]["compatible"] + x["relations"]["alternatives"]
    if level == 2:
        return x["components"]
    return [k for shot in x["shots"] for k in shot["techniques"]]


def validate(cards, paths, levels, supplement):
    names, groups, codes = set(), set(), set()

    def filled(v):
        return isinstance(v, str) and bool(v.strip())

    def words(items, minimum=1):
        return (
            isinstance(items, list)
            and len(items) >= minimum
            and all(map(filled, items))
            and len(set(items)) == len(items)
        )

    for k, x in cards.items():
        p, level, ext = paths[k], levels[k], supplement[k]

        def require(ok, msg):
            check(ok, f"{p} {msg}")

        cards.vocab.validate(x["tags"], p, allow_empty=level == 1)
        require(x["name"] not in names, "名称重复")
        names.add(x["name"])
        for code in ext.get("legacy", {}):
            require(code not in codes, "旧编号重复 " + code)
            codes.add(code)
        if level == 1:
            n = TITLES.index(x["category"]) + 1
            require(
                p.parts[0].startswith(f"{n:02d} {x['category']}库 ")
                and len(p.parts) == 3
                and x["subcategory"] == p.parts[1],
                "所在子库或分支错误",
            )
            groups.add(p.parts[0])
            require(filled(x["english_name"]) and filled(x["definition"]), "基础信息缺失")
            require(all(words(v, 3) for v in x["principle"].values()), "视听原理不完整或重复")
            require(words(x["intentions"], 5), "导演意图不完整或重复")
            require(all(words(v, 0) for v in x["tags"].values()), "八维标签不完整或重复")
            require(all(map(filled, x["parameters"].values())), "执行参数缺失")
            require(all(words(v, 3) for v in x["conditions"].values()), "适用与禁忌不完整或重复")
            r = x["relations"]
            require(
                words(r["compatible"], 4)
                and words(r["alternatives"], 3)
                and set(r["compatible"]).isdisjoint(r["alternatives"]),
                "关联不全或重复",
            )
            require(
                all(map(filled, x["prompt"].values()))
                and re.search(r"[一-龥]", x["prompt"]["zh"])
                and re.search(r"[A-Za-z]", x["prompt"]["en"]),
                "缺少中英文视频提示词",
            )
            if ext:
                require(
                    filled(ext.get("image_zh"))
                    and isinstance(ext.get("requires"), list)
                    and words(ext.get("on_set")),
                    "单帧或现场资料不完整",
                )
        elif level == 2:
            require(
                words(x["components"], 2) and x["execution"] and x["when"] and x["alternative"],
                "组合不完整",
            )
            require(
                re.search("[一-龥]", x["prompt"]["zh"])
                and re.search("[A-Za-z]", x["prompt"]["en"])
                and x["image"] != x["prompt"]["zh"],
                "需独立的单帧提示词和双语视频提示词",
            )
        else:
            require(
                x["when"]
                and len(x["shots"]) >= 2
                and all(s["action"] and words(s["techniques"]) for s in x["shots"]),
                "镜头序列不完整",
            )
            require(
                levels.get(x["option"]) == 2 and x["option"] not in x["shots"][x["swap"] - 1]["techniques"],
                "可选拍法必须引用另一组 L2",
            )
        for target in refs(x, level):
            require(
                target in cards and k != target and levels[target] <= (1 if level == 2 else 2),
                f"错误引用 {target}",
            )
    check(len(groups) == len(TITLES), "16 个子库应各含技法卡")


def requirements(k, cards, levels, supplement):
    if levels[k] == 1:
        return set(supplement[k].get("requires", []))
    return set(supplement[k].get("requires", [])).union(
        *(requirements(i, cards, levels, supplement) for i in refs(cards[k], levels[k]))
    )


def cross_index(cards, paths, levels, supplement):
    """正向和反向查同一组引用。可选项单列，避免混入默认拍法。"""

    def link(k):
        return f"[{cards[k]['name']}](../{paths[k].as_posix().replace(' ', '%20')})"

    def links(ids):
        return "、".join(link(t) for t in dict.fromkeys(ids)) or "—"

    def shots(items):
        return "、".join(f"{link(k)} 第{n:02}镜" for k, n in items) or "—"

    direct, optional, combos = defaultdict(list), defaultdict(list), defaultdict(list)
    page = [
        "# 三层调用索引",
        "",
        "从一段戏找组合，或由单项技巧反查使用位置。可选拍法只在相应现场与叙事条件成立时替换指定镜头。",
        "",
        "## 从镜头序列找组合",
        "",
        "| 叙事任务 | 默认组合和镜次 | 可选替换 | 拍前核对 |",
        "|---|---|---|---|",
    ]
    for k in sorted(cards):
        x = cards[k]
        if levels[k] == 2:
            for t in x["components"]:
                combos[t].append(k)
        if levels[k] != 3:
            continue
        mixes = []
        for i, shot in enumerate(x["shots"], 1):
            for t in shot["techniques"]:
                direct[t].append((k, i))
                if levels[t] == 2:
                    mixes.append(f"{i:02} {link(t)}")
        optional[x["option"]].append((k, x["swap"]))
        needs = "、".join(sorted(requirements(k, cards, levels, supplement))) or "按剧情前提核对"
        page.append(
            f"| {link(k)} | {'、'.join(mixes) or '直接引用原子技巧'} | {x['swap']:02} {link(x['option'])} | {needs} |"
        )
    page.extend(
        [
            "",
            "## 从组合查原子技巧和使用位置",
            "",
            "| 组合 | 原子技巧 | 默认使用 | 可选使用 |",
            "|---|---|---|---|",
        ]
    )
    for k in sorted(cards):
        if levels[k] == 2:
            page.append(
                f"| {link(k)} | {links(cards[k]['components'])} | {shots(direct[k])} | {shots(optional[k])} |"
            )
    page.extend(
        [
            "",
            "## 从原子技巧找使用位置",
            "",
            "最后一列只列直接使用的镜头。经组合调用的位置可从上一张表继续查。",
            "",
            "| 原子技巧 | 参与组合 | 直接使用 |",
            "|---|---|---|",
        ]
    )
    for k in sorted(cards, key=paths.get):
        if levels[k] == 1:
            page.append(f"| {link(k)} | {links(combos[k])} | {shots(direct[k])} |")
    return "\n".join(page) + "\n"


def documents(cards, paths, levels, supplement):
    def link(k):
        return f"[{cards[k]['name']}](../{paths[k].as_posix().replace(' ', '%20')})"

    catalog = [
        "# 电影技巧目录",
        "",
        "按专业查找主卡，按[导演意图](八维标签.md)反查拍法。[查看单帧提示词与现场参考](单帧与现场.md) · [三层调用索引](三层调用.md)。",
        "",
    ]
    groups = defaultdict(lambda: defaultdict(list))
    tags = defaultdict(lambda: defaultdict(list))
    conditions = defaultdict(list)
    for k, x in cards.items():
        p = paths[k]
        sub = x.get("subcategory", "")
        groups[p.parts[0]][sub].append(k)
        for dim, values in x["tags"].items():
            for v in values:
                tags[dim][v].append(k)
        for v in supplement[k].get("requires", []):
            conditions[v].append(k)
    for g, branches in groups.items():
        catalog.extend([f"## {g}", ""])
        for sub, keys in branches.items():
            if sub:
                catalog.append(f"- **{sub}**　" + "、".join(map(link, sorted(keys))))
            else:
                for k in sorted(keys):
                    info = (
                        "、".join(link(i) for i in refs(cards[k], 2)) if levels[k] == 2 else cards[k]["aim"]
                    )
                    catalog.append(f"- {k}　{link(k)}　{info}")
        if g.startswith("03 "):
            catalog.append("- [复合运动类](../03%20运镜库%20Camera%20Movement/复合运动类/组合索引.md)")
        catalog.append("")
    index = [
        "# 八维标签与三层检索",
        "",
        "按[统一标签词典](统一标签词典.md)的上位分类和标准词查找。每行按 L3 序列、L2 组合、L1 技巧列出直接标注的卡片。需要查看逐镜引用时见[三层调用](三层调用.md)。",
        "",
        "同义表达可用于查询，相关标签需要主动扩展。现场条件独立列于页末，引用时继承的条件见三层调用索引。",
        "",
    ]
    for dim, title in DIMS.items():
        count = sum(d == dim for d, _ in cards.vocab.entries)
        index.extend([f"## {title}（{count}）", ""])
        for (d, group), pairs in cards.vocab.groups.items():
            if d != dim:
                continue
            index.extend(
                [
                    f"### {group}",
                    "",
                    "| 标准词 | L3 镜头序列 | L2 组合技巧 | L1 原子技巧 |",
                    "|---|---|---|---|",
                ]
            )
            for _, word in pairs:
                keys = tags[dim][word]
                cols = [
                    "、".join(link(k) for k in keys if levels[k] == level) or "—" for level in (3, 2, 1)
                ]
                index.append(f"| **{word}** | " + " | ".join(cols) + " |")
            index.append("")
    index.extend(
        [
            f"## 现场与素材条件（{len(conditions)}）",
            "",
            "下列卡片直接声明了对应条件。检索时组合与序列也会检查默认引用所需的条件。",
            "",
        ]
    )
    for v, keys in sorted(conditions.items()):
        index.append(f"- **{v}**　" + "、".join(map(link, keys)))
    index.append("")
    old = [
        "# 旧编号检索",
        "",
        "旧名用于定位相关方法，复合拍法只指向一个相关主卡。优先依据新卡所写的成立条件判断。",
        "",
        "| 旧号 | 旧称 | 对应主卡 |",
        "|---|---|---|",
    ]
    for code, name, k in sorted(
        (c, n, k) for k, x in cards.items() for c, n in supplement[k].get("legacy", {}).items()
    ):
        old.append(f"| {code} | {name} | {link(k)} |")
    stills = [
        "# 单帧提示词与现场参考",
        "",
        "[技巧目录](技巧目录.md) · [按导演意图检索](八维标签.md)",
        "",
        "单帧只写一个时刻能看见的内容。涉及剪辑、声音与时间变化时，选取一张能交代视点、声源或动作位置的参考画面。完整的时间变化见对应主卡的中英文视频提示词。",
        "",
    ]
    for group, branches in groups.items():
        if group in LAYERS.values():
            continue
        stills.extend([f"## {group}", ""])
        for k in sorted(i for keys in branches.values() for i in keys):
            ext = supplement[k]
            if not ext:
                continue
            stills.extend([f"### {k}　{link(k)}", "", ext["image_zh"], ""])
            if ext["requires"]:
                stills.extend(["拍前核对　" + "、".join(ext["requires"]), ""])
            stills.extend(["- " + note for note in ext["on_set"]])
            stills.append("")
    return {
        "三层调用.md": cross_index(cards, paths, levels, supplement),
        "技巧目录.md": "\n".join(catalog),
        "八维标签.md": "\n".join(index),
        "旧编号.md": "\n".join(old) + "\n",
        "单帧与现场.md": "\n".join(stills),
    }


def names_for(k, x, ext):
    return {
        s.casefold()
        for s in [k, x["name"], x.get("english_name", ""), *ext.get("aliases", []), *ext.get("legacy", {})]
        if s
    }


def check_conditions(supplement, yes, no):
    known = {s for x in supplement.values() for s in x.get("requires", [])}
    check(not (yes & no), "同一条件不能既具备又排除")
    check(
        not ((yes | no) - known),
        "未收录的条件 " + "、".join(sorted((yes | no) - known)) + "，请查八维标签末尾的现场与素材条件",
    )


def search(db, words, yes, no, layer=None, group=None, strict=False, match_all=False, expand=False):
    cards, paths, levels, supplement = db
    check_conditions(supplement, yes, no)
    queries = [(w, *cards.vocab.resolve(w, expand)) for w in words]
    results = []
    for k, x in cards.items():
        level = levels[k]
        if layer and level != layer:
            continue
        if group and group not in (x.get("category"), paths[k].parts[0][:2], x.get("subcategory")):
            continue
        needs = requirements(k, cards, levels, supplement)
        if needs & no or (strict and needs - yes):
            continue
        names = names_for(k, x, supplement[k])
        pairs = {(dim, t) for dim, values in x["tags"].items() for t in values}
        tags = {v for _, v in pairs}
        terms = tags | needs | set(x.get("intentions", [])) | set(supplement[k].get("legacy", {}).values())
        if level == 1:
            terms.update((x["category"], x["subcategory"]))
        related = set()
        if level > 1:
            for t in refs(x, level):
                related.update(names_for(t, cards[t], supplement[t]))
                if levels[t] == 2:
                    for child in cards[t]["components"]:
                        related.update(names_for(child, cards[child], supplement[child]))
        if level == 3:
            terms.update(shot["beat"] for shot in x["shots"])
        score = hits = 0
        for w, exact, nearby in queries:
            if "=" not in w and w.casefold() in names:
                value = 12
            elif pairs & exact:
                value = 8
            elif "=" not in w and w in terms:
                value = 6
            elif "=" not in w and (w.casefold() in related or w in supplement[k].get("old_terms", ())):
                value = 4
            elif pairs & nearby:
                value = 3
            elif "=" not in w and not exact:
                value = 2 if any(w.casefold() in s.casefold() for s in terms | names) else 0
            else:
                value = 0
            score += value
            hits += bool(value)
        if words and (not hits or (match_all and hits != len(words))):
            continue
        results.append((k, needs - yes, hits, score, len(yes & needs)))
    return sorted(results, key=lambda r: (-r[2], -r[3], -r[4], len(r[1]), r[0]))


def expand(k, db, yes, no, strict=False):
    """展开引用，现场不足时给出冲突镜次及调整依据。"""
    cards, _, levels, supplement = db

    def label(t):
        return f"{t} {cards[t]['name']}"

    def status(keys):
        needs = set().union(*(requirements(t, cards, levels, supplement) for t in keys))
        missing = needs - yes
        if needs & no:
            return "条件不符　" + "、".join(sorted(needs & no))
        if missing:
            return "待核　" + "、".join(sorted(missing))
        return "所列条件已核实" if needs else "依剧情与画面判断"

    def show(keys):
        for t in keys:
            if levels[t] == 2:
                print("  L2 " + label(t) + " → L1 " + " ＋ ".join(label(i) for i in cards[t]["components"]))
            else:
                print("  L1 " + label(t))

    x = cards[k]
    print(f"L{levels[k]} {label(k)}")
    if levels[k] == 1:
        print(status([k]))
        for field, caption in (("compatible", "可组合"), ("alternatives", "可替代")):
            print(caption + "　" + "、".join(label(t) for t in x["relations"][field]))
        return
    if levels[k] == 2:
        print(x["execution"])
        show(x["components"])
        print(status([k]))
        print(x["when"])
        print(*x["steps"], sep="\n")
        print("调整　" + x["alternative"])
        return
    print(x["aim"])
    print("前提　" + x["when"])
    for n, shot in enumerate(x["shots"], 1):
        keys = shot["techniques"]
        print(f"\n{n:02} {shot['beat']}　{status(keys)}")
        print(shot["action"], shot["cut"])
        show(keys)
        if n == x["swap"]:
            opt = x["option"]
            needs = requirements(opt, cards, levels, supplement)
            if needs & no or (strict and needs - yes):
                print("  可选拍法已排除　" + status([opt]))
            else:
                print("  可选替换　" + status([opt]) + "　" + x["reason"])
                show([opt])
    print("\n现场调整　" + x["alternative"])


def read_one(args, db):
    cards, paths, levels, supplement = db
    w = args.读取.casefold()
    matches = [k for k, x in cards.items() if w in names_for(k, x, supplement[k])]
    check(matches, f"未找到 {args.读取}，可用检索词搜索后按编号读取")
    check(len(matches) == 1, "请使用唯一名称或编号。匹配结果 " + "、".join(matches))
    k = matches[0]
    x, ext, level = cards[k], supplement[k], levels[k]
    yes, no = set(args.已见), set(args.排除)
    check(args.展开 or not (yes or no or args.仅已核实), "按现场条件核对指定卡片时请加 --展开")
    if args.展开:
        check_conditions(supplement, yes, no)
        expand(k, db, yes, no, args.仅已核实)
    elif args.案例:
        check(level in (2, 3), "请指定组合或镜头序列查看案例")
        sys.stdout.write((BASE / x["case"]).read_text(encoding="utf-8"))
    elif args.图片 or args.视频 or args.现场:
        if args.图片 or args.视频:
            check(level != 3, "请用 --展开 查看镜次，再按所用的 L1 或 L2 编号提取对应提示词")
        if args.图片:
            still = ext.get("image_zh") if level == 1 else x["image"]
            check(still, "未收录单帧提示词")
            print(still)
        if args.视频:
            zh = x["prompt"]["zh"].strip()
            print(re.sub(r"(?<=[，。]) +", "", zh))
            print(x["prompt"]["en"].strip())
        if args.现场:
            needs = requirements(k, cards, levels, supplement)
            print("拍前核对　" + "、".join(sorted(needs)) if needs else "依具体现场核对")
            if level == 1:
                for note in ext.get("on_set", []):
                    print("- " + note)
            else:
                print(x["when"])
                print(x["alternative"])
    else:
        sys.stdout.write((BASE / paths[k]).read_text(encoding="utf-8"))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("词", nargs="*")
    p.add_argument("--层", choices=["L1", "L2", "L3"])
    p.add_argument("--库", help="子库编号、中文专业名或分支名")
    p.add_argument("--已见", action="append", default=[], help="明确存在的条件，可重复")
    p.add_argument("--排除", action="append", default=[], help="明确不具备的条件，可重复")
    p.add_argument("--仅已核实", action="store_true", help="不显示还有待核条件的结果")
    p.add_argument("--查词", help="查看定义、上位分类、同义词、相关标签和三层覆盖量")
    p.add_argument("--扩展", action="store_true", help="附加词典明确关联的标签，仅扩展一层")
    p.add_argument("--全匹配", action="store_true")
    p.add_argument("--数量", type=int, default=10, help="0 显示全部")
    p.add_argument("--读取", help="用唯一编号、名称或别名读整张卡")
    p.add_argument("--展开", action="store_true", help="配合 --读取，逐镜查看 L2、L1 和待核条件")
    p.add_argument("--案例", action="store_true", help="配合 --读取，单独读组合或镜序的应用案例")
    p.add_argument("--视频", action="store_true", help="配合 --读取，取 L1 或 L2 的中英文视频提示词")
    p.add_argument("--图片", action="store_true", help="配合 --读取，只取中文单帧提示词")
    p.add_argument("--现场", action="store_true", help="配合 --读取，查看现场条件及判断方法")
    source = p.add_mutually_exclusive_group()
    source.add_argument(
        "--原子", metavar="编号或名称", help="读取聚合后的完整 L1 对象，支持中文、英文、别名和旧编号"
    )
    source.add_argument("--分类", metavar="库或子类", help="以 JSON 列出匹配的 L1 对象")
    select = p.add_mutually_exclusive_group()
    for flag, hint in [
        ("参数", "专属参数、强度与限制"),
        ("关联", "关联对象及组合反查"),
        ("描述", "图片、视频、声音描述"),
        ("声音", "中文声音生成描述"),
    ]:
        select.add_argument(
            "--" + flag,
            dest="原子片段",
            action="store_const",
            const=flag,
            help="配合 --原子 或 --读取，提取" + hint,
        )
    p.add_argument("--严格复核", action="store_true", help="执行校验，尚有未完成专业复核的卡片时返回失败")
    p.add_argument("--更新索引", action="store_true")
    p.add_argument("--校验", action="store_true")
    args = p.parse_args()
    check(args.数量 >= 0, "数量不能为负")
    db = load()
    cards, paths, levels, supplement = db
    validate(*db)
    if args.严格复核:
        args.校验 = True
    atomic_query = any(value is not None for value in (args.原子, args.分类, args.原子片段))
    if atomic_query or args.校验 or args.更新索引:
        phase = run_path(str(BASE / "原子技巧标准" / "原子技巧.py"))
        data, classes = phase["build"](db)
    if atomic_query:
        check(
            not any(
                (
                    args.查词,
                    args.词,
                    args.层,
                    args.库,
                    args.展开,
                    args.图片,
                    args.视频,
                    args.现场,
                    args.案例,
                    args.已见,
                    args.排除,
                    args.全匹配,
                    args.仅已核实,
                    args.扩展,
                    args.校验,
                    args.更新索引,
                )
            ),
            "请单独使用原子对象查询",
        )
        check(
            sum(value is not None for value in (args.原子, args.读取, args.分类)) == 1,
            "请用 --原子 或 --读取 指定一个编号或名称",
        )
        check(args.分类 is None or not args.原子片段, "请先按分类获取编号，再按编号读取片段")
        result = phase["lookup"](
            data,
            classes,
            db,
            args.原子 if args.原子 is not None else args.读取,
            args.分类,
            args.原子片段 or "完整",
        )
        print(result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, indent=2))
        return
    if args.查词:
        check(not (args.校验 or args.更新索引), "查词和更新校验应分开执行")
        cards.vocab.describe(args.查词, cards, levels)
        return
    if args.更新索引 or args.校验:
        for name, text in documents(*db).items():
            path = INDEX / name
            if args.更新索引:
                path.write_text(text, encoding="utf-8")
            check(
                path.exists() and path.read_text(encoding="utf-8") == text,
                "索引过期 " + name + "，请执行 --更新索引",
            )
        for page in BASE.rglob("*.md"):
            for dest in re.findall(r"\]\(([^)]+)\)", page.read_text(encoding="utf-8")):
                if not dest.startswith(("https://", "http://", "#")):
                    check(
                        (page.parent / unquote(dest.split("#", 1)[0])).exists(),
                        f"{page.name} 链接失效 {dest}",
                    )
        phase["check_outputs"](data, classes, db, update=args.更新索引, strict=args.严格复核)
        counts = Counter(levels.values())
        vocab = cards.vocab
        used = {(d, t) for x in cards.values() for d, values in x["tags"].items() for t in values}
        print(
            f"16 个子库，L1 {counts[1]} 张，L2 {counts[2]} 组，L3 {counts[3]} 套。{len(cards)} 张卡共用八维词典，{len(vocab.groups)} 个上位分类，{len(vocab.entries)} 个标准词条，{len(vocab.names) - len(vocab.entries)} 个同义表达，{len(used)} 个标准词条已使用。字段、引用和索引校验通过。"
        )
        seq = [x for k, x in cards.items() if levels[k] == 3]
        used = [{i for i in refs(x, 3) if levels[i] == 2} for x in seq]
        main_mix = set().union(*used)
        all_mix = main_mix | {x["option"] for x in seq}
        print(
            f"{sum(map(bool, used))}/{len(seq)} 套序列调用 L2，共 {sum(len(x['shots']) for x in seq)} 个叙事步骤。默认调用 {len(main_mix)} 组不同的 L2，含可选拍法共涉及 {len(all_mix)} 组。"
        )
        return
    check(
        not (args.图片 or args.视频 or args.现场 or args.案例 or args.展开) or args.读取,
        "请用 --读取 指定要查询的名称或编号",
    )
    if args.读取:
        check(
            sum([args.案例, args.展开, any([args.视频, args.图片, args.现场])]) <= 1,
            "请分别读取案例、展开引用或提取提示词与现场参考",
        )
        read_one(args, db)
        return
    if not (args.词 or args.层 or args.库 or args.已见 or args.排除):
        p.print_help()
        return
    results = search(
        db,
        args.词,
        set(args.已见),
        set(args.排除),
        int(args.层[1]) if args.层 else None,
        args.库.removesuffix("库") if args.库 else None,
        args.仅已核实,
        args.全匹配,
        args.扩展,
    )
    print(f"找到 {len(results)} 项。现场条件只作初筛，仍需核对具体走位和可见性。")
    queries = [cards.vocab.resolve(w, args.扩展) for w in args.词]
    for k, pending, *_ in results[: args.数量 or None]:
        x = cards[k]
        note = "　待核 " + "、".join(sorted(pending)) if pending else ""
        print(f"L{levels[k]} {k} {x['name']}{note}")
        tagged = {(d, t) for d, values in x["tags"].items() for t in values}
        exact = set().union(*(direct & tagged for direct, _ in queries))
        extra = (
            set().union(*(related & tagged for direct, related in queries if not direct & tagged)) - exact
        )
        if exact:
            print("  命中标签　" + "、".join(map(cards.vocab.label, sorted(exact))))
        if extra:
            print("  关联标签　" + "、".join(map(cards.vocab.label, sorted(extra))))
        print("  " + (x.get("execution") or x.get("aim") or "、".join(x["intentions"])))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, AttributeError, OSError, yaml.YAMLError) as exc:
        sys.exit(f"检索或校验未通过，{exc}")
