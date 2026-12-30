"""把导演的判断和原戏证据分开查询。任何排序信号都不能扩张候选范围。"""

import re
import 情境
from collections import defaultdict
from 搜索 import facts, NEG
from 跨拍 import actions
from 表单 import limits, normalize

# 表单路径只在对应维度找词。字段内容同时作为自然语言，未入词典仍可检索。
FIELDS = {
    "叙事.目的": "叙事目的 上位目的 剧情事件",
    "叙事.重点": "注意力引导 视觉机制",
    "叙事.观众感受": "情绪体验",
    "叙事.视角": "叙事视角",
    "叙事.关系变化": "人物关系 状态变化 互动状态",
    "叙事.节奏": "时间与节奏",
    "戏剧动作.对方意图": "心理表现 互动状态",
    "戏剧动作.转折": "状态变化 互动状态",
    "人物.意图": "心理表现 互动状态",
    "人物.动作": "人物动作 剧情事件",
    "人物.心理": "心理表现",
    "人物.表演特征": "互动状态 人物动作 时间与节奏",
    "空间.类型": "场景空间",
    "空间.特征": "场景空间 空间关系",
    "空间.位置关系": "空间关系",
    "空间.光线": "视觉机制 可利用元素",
    "可用元素": "可利用元素",
    "声音.类型": "叙事视角 时间与节奏",
    "全场分析.戏剧目的": "叙事目的 上位目的",
    "全场分析.核心情绪": "情绪体验",
    "全场分析.人物关系": "人物关系",
    "全场分析.空间关系": "空间关系",
    "全场分析.风格偏好": "视觉风格 执行偏好",
    "变化": "状态变化 人物关系",
    "关系类型": "叙事目的 上位目的",
    "共同元素": "可利用元素",
}
VISUAL = "人物.动作 人物.身体部位 人物.表演特征 可用元素 空间.类型 空间.特征 空间.位置关系 空间.光线 声音.类型 声音.关系".split()
GOAL = "叙事.目的 叙事.重点 叙事.观众感受 叙事.视角 叙事.关系变化 叙事.节奏 人物.意图 人物.障碍 人物.心理 人物.潜台词 戏剧动作.对方意图 戏剧动作.转折 信息.事项 信息.揭示时点".split()
PERFORMANCE = {"场面调度", "景别", "时间表现", "视角"}


def values(b, path):
    v = b
    for name in path.split("."):
        v = v.get(name, {})
    return v if isinstance(v, list) else [v] if v else []


def sentence(b, keys):
    return "。".join(t for k in keys for t in values(b, k))


def planes(b, data):
    story = b.get("叙事", {})
    arc = (
        "到".join(story.get(x, "") for x in ("起点", "落点"))
        if story.get("起点") and story.get("落点")
        else ""
    )
    base = {"全场分析": data.get("全场分析", {}), "剧情概述": data.get("剧情概述", "")}
    ctx = sentence(
        base,
        [
            "剧情概述",
            "全场分析.核心冲突",
            "全场分析.情绪轨迹",
            *[k for k in FIELDS if k.startswith("全场")],
        ],
    )
    return {**base, **b, "变化": b.get("变化", arc)}, ctx


def routes(b):
    lines = [("综合", None)]
    for v in b.get("创作问题", []):
        lines.append(("综合", v) if isinstance(v, str) else (v["方向"], v["问题"]))
    for d in b.get("检索方向", []):
        if not any(d == k for k, _ in lines):
            lines.append((d, None))
    return lines


def combination(s, i):
    r = s.docs[i]
    return r["分库"] == "组合技巧" or r["类型"] == "独立协同"


def direction(s, i, d):
    r = s.docs[i]
    if d == "综合":
        return True
    if d == "组合技巧":
        return combination(s, i)
    if d == "镜头序列":
        return bool(r.get("镜次"))
    if d == "视觉呼应":
        return "叙事目的=视觉呼应" in r["标签"]
    if d == "表演":
        return bool(PERFORMANCE.intersection(s.meta["分类"][t] for t in r["手段"]))
    return "技术类别=" + d in r["标签"]


def evidence(b):
    return sentence(b, ["原文", "人物.动作", "人物.身体部位", "声音.类型", "声音.关系"])


def scopes(s, data, beats, rel=None):
    constraints = [data.get("限制条件", {})]
    if "节拍" in data:
        constraints.extend(b.get("限制条件", {}) for b in beats)
    if rel:
        constraints.append(rel.get("限制条件", {}))
    filters, exclude, manual = limits(s, constraints)
    for b in beats:
        inf = b.get("信息", {})
        if inf.get("分配"):
            filters.append("信息=" + inf["分配"])
        for k in ["事项", "观众已知", "人物已知", "揭示时点", "保留内容"]:
            if inf.get(k):
                manual.append(f"{b['编号']} {k} · {inf[k]}")
        if b.get("声音", {}).get("听者"):
            manual.append(b["编号"] + " 听者 · " + b["声音"]["听者"])
    options = data.get("检索配置", {})
    raw = "\n".join(b["原文"] for b in beats)
    q = raw + "\n" + "\n".join(sentence(b, ["人物.动作", "声音.类型", "声音.关系"]) for b in beats)
    q = q.strip()
    f = facts(raw)
    for b in beats:
        local = facts(b["原文"])
        for k in ("禁用", "不可用", "须有", "信息", "待辨"):
            f[k] = list(dict.fromkeys(f[k] + local[k]))
    contexts = [情境.analyze(b["原文"], b) for b in beats]
    ids, hits, _ = s.candidates(q, filters, f, contexts)
    ids -= exclude
    if not options.get("允许组合技巧", True):
        ids = {i for i in ids if not combination(s, i)}
    if not options.get("允许镜头序列", True):
        ids = {i for i in ids if s.docs[i]["分库"] != "镜头序列"}
    if rel:
        ids = {i for i in ids if s.docs[i].get("镜次")}
    if f["待辨"]:
        ids.clear()
    trace = dict(
        筛选=list(dict.fromkeys(filters)),
        原文限制={k: f[k] for k in ("禁用", "不可用", "须有", "信息", "待辨") if f[k]},
        人工核对=manual,
        排除消息分支=bool(exclude),
        可选数=len(ids),
    )
    return ids, hits, trace


class Director:
    def __init__(self, s):
        self.s = s
        self.facets = {}
        self.tags = defaultdict(set)
        for i, r in s.docs.items():
            for t in r["标签"]:
                self.tags[t].add(i)
        if s.encoder:
            np = s.encoder.np
            for k in ("意图", "声画"):
                rows = s.con.execute("select vec from facet where field=? order by i", (k,))
                self.facets[k] = np.stack([np.frombuffer(v, dtype="<f4") for (v,) in rows])
                if self.facets[k].shape != s.matrix.shape:
                    raise ValueError("分面向量不完整，请重建")

    def score(self, b, ids, hits, ctx, opts, relation=False):
        s = self.s
        scores = defaultdict(dict)

        def add(pool, axis, n, why):
            for i in ids.intersection(pool):
                if n > scores[i].get(axis, (0, ""))[0]:
                    scores[i][axis] = (n, why)

        raw = b["原文"]
        parsed = facts(raw)
        if b.get("信息", {}).get("分配"):
            parsed["信息"] = list(dict.fromkeys(parsed["信息"] + [b["信息"]["分配"]]))
        rankings, reasons, *_ = s.score_original(
            raw, ids, hits, parsed, analogies=opts.get("允许跨场景类比", True),
            context={} if relation else 情境.analyze(raw, b)
        )
        for i, v in rankings.items():
            if v > 0:
                add({i}, "原文", v, "原文与动作 · " + "、".join(reasons[i]))
        for path, dims in FIELDS.items():
            for word in values(b, path):
                for dim in dims.split():
                    table = s.vocab[dim]
                    tags = (
                        [table[word]]
                        if word in table
                        else sorted(
                            {
                                term
                                for a, term in table.items()
                                if len(a) > 1 and a in word and not re.search(NEG + re.escape(a), word)
                            }
                        )
                    )
                    for term in tags:
                        tag = dim + "=" + term
                        global_tag = path.startswith("全场")
                        points = 5 if global_tag else 34 if dim in ("叙事目的", "状态变化") else 15
                        add(self.tags[tag], "全场" if global_tag else dim, points, path + " → " + tag)
        intent = sentence(b, [*GOAL, "叙事.起点", "叙事.落点", "关系类型", "变化"])
        visual = sentence(b, [*VISUAL, "共同元素"])
        for k, text, weight in [
            ("意图", intent, 24),
            ("声画", visual, 18),
            ("全场", ctx, 6),
        ]:
            if not text:
                continue
            if k == "全场":
                # 上下文相同，按单次请求复用召回。每拍仍独立过滤。
                if text not in self.context:
                    signals = []
                    self.text(
                        lambda pool, axis, n, why: signals.append((pool, axis, n, why)),
                        k,
                        text,
                        weight,
                        opts,
                    )
                    self.context[text] = signals
                for signal in self.context[text]:
                    add(*signal)
            else:
                self.text(add, k, text, weight, opts)
        if relation:
            for i in ids:
                chain = s.order(b["顺序"], s.docs[i])
                if len(chain) >= 2:
                    add({i}, "镜次", min(48, len(chain) * 14), "顺序相符 " + "→".join(map(str, chain)))
        return scores

    def text(self, add, k, text, weight, opts):
        s = self.s
        if k != "全场":
            for rx, note, keys, goals in s.rules:
                if rx.search(text):
                    for j, key in enumerate(keys):
                        add(s.ids[key], k + "线索", max(12, weight * 2 - j * 5), k + " · " + note)
                    for v in goals:
                        add(self.tags["叙事目的=" + v], k + "目的", 10, k + " · " + v)
            if k == "问题":
                for h in actions(text, s.action_tests):
                    if h.key == "USE_027":
                        add(s.ids[h.key], "取景", 92, h.name)
            for alias, t in s.meta["别名"].items():
                if len(alias) > 1 and alias in text and not re.search(NEG + re.escape(alias), text):
                    add(s.post[t], k + "手段", weight, k + " · " + alias)
                    add(s.ids[t], k + "技法", weight, k + " · " + alias)
        found = s.full(text)
        top = max(found.values(), default=1)
        for i, val in found.items():
            add({i}, k + "全文", weight * val / max(top, 1e-6), k + " · 全文")
        if not s.encoder:
            return
        vec = s.encoder.query_windows(text)
        np = s.encoder.np
        for field in ["意图", "声画"] if k == "问题" else ["意图" if k == "全场" else k]:
            sim = np.einsum("ij,kj->ki", self.facets[field], vec).max(axis=0)
            for rank, j in enumerate((-sim).argsort()[:40]):
                if sim[j] < 0.40:
                    break
                add(
                    {int(j) + 1},
                    k + "向量",
                    weight * 1.35 / (1 + rank / 9),
                    f"{k} → {field}向量 {sim[j]:.3f}",
                )
        if opts.get("允许跨场景类比", True) and k in ("意图", "问题"):
            sim = np.einsum("ij,kj->ki", s.examples, vec).max(axis=0)
            for j in (-sim).argsort()[:3]:
                if sim[j] < 0.51:
                    break
                title, keys, _ = s.meta["类比"][j]
                for key in keys:
                    add(s.ids[key], k + "类比", weight * 1.5, f"{k} · 类比 {title}")

    def select(self, b, base, ids, d, question, opts):
        s = self.s
        group = {"方向": d, "候选": []}
        extra = defaultdict(dict)
        if question:
            group["问题"] = question
            # 问题可进一步缩小范围，不能把推测的道具或动作当作已经发生的证据。
            f = facts(question)
            if f["待辨"]:
                return {**group, "提示": "问题中的知情先后有冲突"}
            # 问题没复述全段事实时沿用原戏的前提检查。
            safe, _, _ = s.candidates(evidence(b), [], f, [])
            ids = ids & safe

            def boost(pool, key, points, why):
                for i in ids.intersection(pool):
                    if extra[i].get(key, (0, ""))[0] < points:
                        extra[i][key] = (points, why)

            self.text(boost, "问题", question, 38, opts)
        ranked = []
        for i in ids:
            if not direction(s, i, d):
                continue
            signals = base.get(i, {})
            usable = {k: v for k, v in signals.items() if not k.startswith("全场")}
            if question:
                signals = {**{k: (v[0] * 0.20, v[1]) for k, v in signals.items()}, **extra.get(i, {})}
                if sum(v[0] for v in extra.get(i, {}).values()) < 15:
                    continue
            elif sum(v[0] for v in usable.values()) < 14:
                continue
            total = sum(x for x, _ in signals.values())
            ranked.append((total, i, signals))
        hits_strong = not question and any(
            v[0] >= 115 for terms in base.values() for k, v in terms.items() if k == "原文"
        )
        chosen = set()
        # 同一问题的备选优先补充不同手段。单条分数保留原值，以便解释。
        covered = set()

        def diversity(i):
            if not covered or d != "综合":
                return 0
            return 8 if any(s.meta["分类"][k] not in covered for k in s.docs[i]["手段"]) else 0

        while ranked:
            pos = max(
                range(len(ranked)),
                key=lambda j: (ranked[j][0] + diversity(ranked[j][1]), -ranked[j][1]),
            )
            total, i, signals = ranked.pop(pos)
            r = s.docs[i]
            key = r["编号"].split("@")[0]
            if key in chosen:
                continue
            if chosen and total < group["候选"][0]["排序分"] * (0.50 if hits_strong else 0.30):
                continue
            chosen.add(key)
            covered.update(s.meta["分类"][k] for k in r["手段"])
            detail = r["执行"]
            why = [note for x, note in sorted(signals.values(), key=lambda v: -v[0])]
            rec = dict(
                编号=r["编号"],
                名称=r["名称"],
                类型=r["类型"],
                排序分=round(total, 2),
                匹配依据=why,
                技术类别=sorted(set(s.meta["分类"][k] for k in r["手段"])),
                手段=[s.meta["名称"][k] for k in r["手段"]],
                前提=detail.get("前提", ""),
                拍法=detail["声画"],
                揭示=detail.get("揭示", ""),
                失效=detail["失效"],
                代价=detail.get("代价", detail.get("替代及代价", "")),
                待核条件=r["依赖"],
                来源=r["原文"],
            )
            if key == "USE_012" and (people := facts(b["原文"])["人物"]):
                x, _, y = people[0]
                for k in ("前提", "拍法", "揭示", "失效", "代价"):
                    rec[k] = re.sub("[甲乙]", lambda m: x if m[0] == "甲" else y, rec[k])
            if r.get("镜次"):
                rec["最少镜组"] = r["取段"]
                rec["镜次任务"] = [m["任务"] for m in r["镜次"]]
            if opts.get("返回参考案例", True):
                for k in ("案例", "片例"):
                    if r.get(k):
                        rec[k] = r[k]
                if r["类型"] == "原创迁移":
                    rec["举例"] = r["原案例"]
            group["候选"].append(rec)
            if len(chosen) >= opts.get("每个方向返回数量", 3):
                break
        if not chosen:
            group["提示"] = "没有同时满足限制且有足够依据的候选，未放宽条件。"
        return group

    def query(self, data):
        self.context = {}
        beats = normalize(data)
        opts = data.get("检索配置", {})
        extended = any("戏剧动作" in b or {"布局", "活动范围"}.intersection(b.get("空间", {})) for b in beats)
        out = dict(
            版本=data.get("版本", "1.1" if extended else "1.0"),
            场次=data.get("场次", ""),
            检索=self.s.mode,
            节拍=[],
            跨拍关系=[],
            范围="分数仅供同一组内排序。现场依赖、角色归属及文字留意事项需要复核。",
        )
        lookup = {b["编号"]: b for b in beats}
        for b in beats:
            ids, hits, trace = scopes(self.s, data, [b])
            item, ctx = planes(b, data)
            base = self.score(item, ids, hits, ctx, opts) if ids else {}
            actor = b.get("人物", {})
            out["节拍"].append(
                dict(
                    编号=b["编号"],
                    原文=b["原文"],
                    人物={k: actor[k] for k in ("主体", "对象") if k in actor},
                    范围=trace,
                    结果=[self.select(item, base, ids, d, q, opts) for d, q in routes(b)],
                )
            )
            if out["版本"] == "1.1":
                out["节拍"][-1]["导演参考"] = 情境.guide(情境.analyze(b["原文"], b))
        if "跨拍关系" in data:
            rels = data["跨拍关系"]
        else:
            rels = auto(self.s, beats) if opts.get("允许镜头序列", True) else []
        for rel in rels:
            parts = [lookup[k] for k in rel["涉及节拍"]]
            ids, hits, trace = scopes(self.s, data, parts, rel)
            story = [b["原文"] for b in parts]
            item, ctx = planes({**rel, "原文": "\n".join(story), "顺序": story}, data)
            base = self.score(item, ids, hits, ctx, opts, True) if ids else {}
            group = self.select(item, base, ids, "镜头序列", None, opts)
            out["跨拍关系"].append({**rel, "范围": trace, **group})
        return out


def auto(s, beats):
    if len(beats) < 2:
        return []
    text = "\n".join(b["原文"] for b in beats)
    spans = []
    pos = 0
    for b in beats:
        end = pos + len(b["原文"])
        spans.append((pos, end, b["编号"]))
        pos = end + 1
    result = []
    for hit in actions(text, s.action_tests):
        if not hit.key.startswith("SEQ_"):
            continue
        keys = [k for a, b, k in spans if a < hit.end and b > hit.start]
        if len(keys) < 2 or len(keys) > 12:
            continue
        if sum(b - a + 1 for a, b, k in spans if k in keys) > 4001:
            continue
        row = dict(关系类型=hit.name, 涉及节拍=keys, 变化=hit.name, 来源="原文自动关联")
        if row not in result:
            result.append(row)
    return result
