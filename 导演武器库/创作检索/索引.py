"""源资料只读。建库时展开具体分支、镜次和案例，查询时不再解析整库。"""

import csv, hashlib, json, re, sqlite3, sys, tempfile
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DB = HERE / "缓存/拍法.db"
ORIGIN = ROOT / "导演意图索引"
CATS = "景别 机位 运镜 镜头光学 焦点景深 构图 视角 场面调度 光影 色彩 时间表现 剪辑 转场 声音 特殊摄影 视觉叙事".split()
GROUP = {
    "独立协同": "组合技巧",
    "情境分支": "拍法",
    "序列片段": "镜头序列",
    "参数预设": "基础技法",
    "搭配关系": "技巧关联",
    "案例": "案例参考",
}
AXIS = {
    "emotion": "情绪体验",
    "narrative": "剧情事件",
    "psychology": "心理表现",
    "relationship": "人物关系",
    "scene": "场景空间",
    "style": "视觉风格",
    "emotional_arc": "状态变化",
    "rhythm": "时间与节奏",
    "intention": "叙事目的",
    "perspective": "叙事视角",
    "spatial_relationship": "空间关系",
    "information_control": "信息分配",
}


def rows(name):
    with (HERE / name).open(encoding="utf8") as f:
        for line, r in enumerate(csv.DictReader(f, delimiter="\t"), 2):
            if None in r or None in r.values():
                raise ValueError(f"{name} 第{line}行字段数量不对")
            yield r


LEX = {}
for entry in rows("补充词典.tsv"):
    table = LEX.setdefault(entry["维度"], {})
    term = entry["标准词"]
    if term in table:
        raise ValueError("补充标准词重复 " + term)
    table[term] = [term, *entry["匹配表达"].split()]


def tokens(s):
    return " ".join(
        w[i : i + 2] for w in re.findall("[一-鿿a-z0-9]+", s.lower()) for i in range(len(w) - 1)
    )


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def signature():
    files = [
        ORIGIN / "决策索引.json",
        *sorted((ORIGIN / "决策资料").glob("*.json")),
        HERE / "场景类比.tsv",
        HERE / "补充词典.tsv",
        HERE / "目的层级.tsv",
        HERE / "迁移拍法.tsv",
        HERE / "创作镜序.json",
        Path(__file__),
    ]
    return hashlib.sha256(b"".join(f.read_bytes() for f in files)).hexdigest()


def source_data():
    sys.path.insert(0, str(ORIGIN))
    from 拍法库 import Library
    from 检索单 import Request

    lib = Library()
    empty = Request({}, lib)
    parents = {v: r["上位目的"] for r in rows("目的层级.tsv") for v in r["标准词"].split()}
    if parents.keys() != lib.vocab["intention"].keys():
        raise ValueError("目的层级有缺词或多词 " + str(set(parents) ^ set(lib.vocab["intention"])))
    names = {k: c["名"] for k, c in lib.cards.items()}
    cats = {k: CATS[int(c["库"]) - 1] for k, c in lib.cards.items() if "库" in c}
    terms = {AXIS[d]: table for d, table in lib.vocab.items()}
    edges = defaultdict(list)
    for a, op, b, *data in lib.data["关系"]:
        edges[a].append([op, b, *data])
    info = dict(
        词典=terms,
        上位=parents,
        名称=names,
        分类=cats,
        条件=lib.data["条件"],
        关系=edges,
        别名={n: k for n, k in lib.names.items() if k in cats},
        统计=lib.index["统计"],
    )
    records = []

    def add(key, title, group, kind, tags, tools, deps, detail, context=(), **meta):
        tags = set(tags)
        deps = set(deps)
        tools = list(dict.fromkeys(tools))
        if not title or not detail.get("声画") or not detail.get("失效") or not tools:
            raise ValueError("用法缺少正文或手段 " + key)
        if any(t not in cats for t in tools) or deps - lib.data["条件"].keys():
            raise ValueError((key, tools, deps - lib.data["条件"].keys()))
        tags.update(("技术类别", cats[k]) for k in tools)
        tags.update(("上位目的", parents[t]) for d, t in list(tags) if d == "叙事目的")
        body = " ".join(str(detail.get(k, "")) for k in ["前提", "触发", "声画", "揭示"])
        visual = " ".join([title, body, *[names[t] for t in tools]])
        positive = re.sub(
            r"(?:逐项排除|排除|防止|避免|不重演|不允许|不得|别让|不会|不应|不要|没有|不借|禁止|切勿)[^。；，]*",
            " ",
            visual,
        )
        for dim, table in LEX.items():
            text = " ".join([*deps, *[names[t] for t in tools]]) if dim == "运动条件" else positive
            for tag, syn in table.items():
                if any(w in text for w in syn):
                    tags.add((dim, tag))
        label = [d + "=" + v for d, v in sorted(tags)]
        semantics = "。".join(
            [
                title,
                "、".join(v for d, v in sorted(tags) if d in ("叙事目的", "信息分配")),
                str(detail.get("前提", "")),
                str(detail.get("触发", "")),
                body,
            ]
        )
        rec = dict(
            编号=key,
            名称=title,
            分库=group,
            类型=kind,
            标签=label,
            辅助=sorted(context),
            手段=tools,
            依赖=sorted(deps),
            执行=detail,
            **meta,
        )
        records.append((rec, semantics[:260], visual))

    for code, c in lib.cards.items():
        is_seq = c["层"] == "L3"
        kind = (
            lib.data["组合"][code]["定位"]
            if c["层"] == "L2"
            else ("完整镜序" if is_seq else "单项用法")
        )
        group = GROUP.get(kind, "镜头序列" if is_seq else "基础技法")
        case = lib.source(code, True) if c.get("案例") else ""
        part = lib.parts(code)
        for pos, u in enumerate(lib.usages(code)):
            key = code + "@" + u["键"]
            aux = lib.context_only[key] | {
                tuple(t.split("=", 1)) for t in lib.data["适用边界"].get(key, {}).get("仅辅助", [])
            }
            tags = {(AXIS[d], v) for d, v in lib.effective[key] - aux}
            detail = {
                k: u[k] for k in ("前提", "触发", "声画", "揭示", "失效", "替代", "代价") if k in u
            }
            tools = u["手段"]
            deps = set(u["条件"])
            for t in tools:
                deps.update(lib.deps(t))
            meta = dict(
                原名=c["名"],
                原文=c["路径"],
                案例=c.get("案例", ""),
                片例=u.get("片例", ""),
                旧号=c["旧号"],
            )
            if kind == "单项用法":
                meta.update(
                    原理=part.get("principle", ""), 搭配=c.get("搭配", []), 替代=c.get("替代", [])
                )
                if pos:
                    group = "拍法"
            elif is_seq:
                seq = lib.data["序列"][code]
                seg = lib.data["段内用法"][code]
                steps = []
                tools = []
                for m, extra, ref in zip(
                    part["镜"], seq["步骤"], lib.scene(code, empty)["逐镜"], strict=True
                ):
                    route = next(r for r in ref["路径"] if r["键"] == "默认")
                    tools.extend(route["实际单项"])
                    deps.update(route["依赖"])
                    steps.append(
                        {
                            **m,
                            **extra,
                            "手段": route["实际单项"],
                            "条件": route["依赖"],
                            "取用": route.get("取用", {}),
                        }
                    )
                detail = dict(
                    前提=part["剧情前提"].strip(),
                    触发=seq["核心"],
                    声画=" → ".join(m["任务"] for m in steps),
                    揭示=seq["核心"],
                    失效=seq["退出"],
                    代价=" ".join(seg["局限"]),
                )
                meta.update(
                    镜次=steps,
                    取段={
                        AXIS[k.split("=")[0]] + "=" + k.split("=")[1]: v for k, v in seg["词位"].items()
                    },
                    片例=seg.get("片例", ""),
                    替换=seq["替换"],
                    替换失效=seg.get("替换失效", {}),
                )
            else:
                combo = lib.data["组合"][code]
                meta.update(
                    原理=combo["判断"],
                    保住=combo["保住"],
                    组件={t: v for t, v in combo["组件"].items() if t in tools},
                    可选=u["可选"],
                )
            if case and pos == 0:
                meta["原案例"] = case
            add(
                key,
                u["名称"],
                group,
                kind,
                tags,
                tools,
                deps,
                detail,
                [AXIS[d] + "=" + v for d, v in aux],
                **meta,
            )
    for r in rows("迁移拍法.tsv"):
        tags = {("叙事目的", v) for v in r["目的"].split()} | {
            ("信息分配", v) for v in r["信息"].split()
        }
        for d, v in tags:
            if v not in terms[d]:
                raise ValueError((d, v))
        tools = r["手段"].split()
        deps = set(r["条件"].split())
        for t in tools:
            deps.update(lib.deps(t))
        add(
            r["编号"] + "@迁移",
            r["名称"],
            "拍法",
            "原创迁移",
            tags,
            tools,
            deps,
            {k: r[k] for k in ("前提", "触发", "声画", "揭示", "失效", "替代及代价")},
            原文="创作检索/迁移拍法.tsv",
            原案例=r["迁移案例"],
        )
    for seq in json.loads((HERE / "创作镜序.json").read_text()):
        steps = []
        tools = []
        deps = set()
        for n, (task, action, knowledge, cut, methods, requires) in enumerate(seq["镜次"], 1):
            used = methods.split()
            needs = set(requires.split())
            for t in used:
                needs.update(lib.deps(t))
            if not used or not all([task, action, knowledge, cut]):
                raise ValueError("镜次缺少任务或声画")
            steps.append(
                dict(
                    镜次=f"{n:02}",
                    任务=task,
                    声画=action,
                    信息=knowledge,
                    切点=cut,
                    手段=used,
                    条件=sorted(needs),
                    取用={},
                )
            )
            tools += used
            deps.update(needs)
        tags = set()
        for label, groups in seq["取段"].items():
            d, t = label.split("=", 1)
            if (
                t not in terms[d]
                or not groups
                or any(not g or sorted(set(g)) != g or g[0] < 1 or g[-1] > len(steps) for g in groups)
            ):
                raise ValueError("镜组或词位错误 " + label)
            tags.add((d, t))
        add(
            seq["编号"] + "@镜序",
            seq["名称"],
            "镜头序列",
            "完整镜序",
            tags,
            tools,
            deps,
            dict(
                前提=seq["前提"],
                触发=seq["核心"],
                声画=" → ".join(x["任务"] for x in steps),
                揭示=seq["核心"],
                失效=seq["退出"],
                代价=seq["代价"],
            ),
            原文="创作检索/创作镜序.json",
            镜次=steps,
            取段=seq["取段"],
            替换=[],
            替换失效={},
        )
    return info, records


def build(target=DB, vector=True):
    from 本地向量 import Encoder

    sig = signature()
    info, records = source_data()
    target.parent.mkdir(exist_ok=True, parents=True)
    model = None
    if vector:
        try:
            model = Encoder()
        except (ImportError, OSError, ValueError) as e:
            print("使用离线词典与全文检索，未加载向量模型", e, file=sys.stderr)
    old = {}
    if model and target.exists():
        with sqlite3.connect(target.as_uri() + "?mode=ro", uri=True) as prior:
            old = dict(prior.execute("SELECT hash,vec FROM doc WHERE vec IS NOT NULL"))
            if prior.execute("SELECT 1 FROM sqlite_master WHERE name='motif'").fetchone():
                old.update(prior.execute("SELECT hash,vec FROM motif WHERE vec IS NOT NULL"))
            if prior.execute("SELECT 1 FROM sqlite_master WHERE name='facet'").fetchone():
                old.update(prior.execute("SELECT hash,vec FROM facet WHERE vec IS NOT NULL"))
    motifs = [
        (row["叙事结构"], row["关联用法"].split(), story)
        for row in rows("场景类比.tsv")
        for story in row["不同场景下的例子"].split("|")
    ]
    known = {r["编号"] for r, _, _ in records}
    known |= {k.split("@")[0] for k in known}
    for title, keys, example in motifs:
        if set(keys) - known:
            raise ValueError((title, set(keys) - known))
    info["类比"] = motifs
    texts = [s for _, s, _ in records] + [s for _, _, s in motifs]
    # 分开编码「要达到什么效果」和「现场能看到、听到什么」，不把反例、代价作为目标。
    offset = len(texts)
    facets = []
    for i, (r, _, _) in enumerate(records, 1):
        x = r["执行"]
        goals = "、".join(
            t.split("=", 1)[1]
            for t in r["标签"]
            if t.split("=", 1)[0]
            in {"叙事目的", "信息分配", "情绪体验", "心理表现", "人物关系", "状态变化", "叙事视角"}
        )
        for field, parts in [
            ("意图", [r["名称"], goals, x.get("揭示"), x.get("触发")]),
            ("声画", [x.get("声画"), "、".join(info["名称"][t] for t in r["手段"]), x.get("前提")]),
        ]:
            facets.append((i, field, len(texts)))
            texts.append("。".join(str(v) for v in parts if v))
    hashes = [hashlib.sha256(s.encode()).hexdigest() for s in texts]
    new = [i for i, h in enumerate(hashes) if h not in old]
    if model:
        for i in range(0, len(new), 16):
            block = new[i : i + 16]
            for j, v in zip(block, model.encode([texts[j] for j in block])):
                old[hashes[j]] = v.astype("<f4").tobytes()
    info.update(摘要=sig, 向量=bool(model))
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        path = Path(tmp) / "new.db"
        con = sqlite3.connect(path)
        try:
            con.executescript("""
            CREATE TABLE doc(id TEXT PRIMARY KEY,body TEXT,hash TEXT,vec BLOB);
            CREATE TABLE motif(hash TEXT,vec BLOB);
            CREATE TABLE meta(data TEXT);
            CREATE TABLE facet(i INTEGER,field TEXT,hash TEXT,vec BLOB,PRIMARY KEY(field,i)) WITHOUT ROWID;
            CREATE TABLE tag(t TEXT,i INTEGER,PRIMARY KEY(t,i)) WITHOUT ROWID;
            CREATE VIRTUAL TABLE search USING fts5(title,labels,body,story,tokenize='unicode61');
            """)
            con.execute("INSERT INTO meta VALUES (?)", (dump(info),))
            for (r, _, body), h in zip(records, hashes):
                i = con.execute(
                    "INSERT INTO doc VALUES(?,?,?,?)", (r["编号"], dump(r), h, old.get(h))
                ).lastrowid
                con.executemany("INSERT INTO tag VALUES (?,?)", [(t, i) for t in r["标签"]])
                story = r.get("原案例", "") + " " + r.get("片例", "")
                con.execute(
                    "INSERT INTO search(rowid,title,labels,body,story) VALUES(?,?,?,?,?)",
                    (
                        i,
                        tokens(r["名称"]),
                        tokens(" ".join(x.split("=")[1] for x in r["标签"])),
                        tokens(body),
                        tokens(story),
                    ),
                )
            con.executemany(
                "INSERT INTO motif VALUES (?,?)",
                [(h, old.get(h)) for h in hashes[len(records) : offset]],
            )
            con.executemany(
                "INSERT INTO facet VALUES(?,?,?,?)",
                ((i, k, hashes[j], old.get(hashes[j])) for i, k, j in facets),
            )
            con.commit()
            if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok" or signature() != sig:
                raise ValueError("资料在建库时变化或索引异常，未替换")
        finally:
            con.close()
        path.replace(target)
    return dict(
        条目=len(records),
        分库=dict(Counter(r["分库"] for r, _, _ in records)),
        向量=bool(model),
        分面条数=len(facets),
        新算向量=len(new) if model else 0,
        复用向量=len(hashes) - len(new) if model else 0,
    )


if __name__ == "__main__":
    print(build())
