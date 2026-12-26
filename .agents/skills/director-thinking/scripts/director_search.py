"""按章节检索中文原文，双字词和拉丁词用 BM25，标题、固定短语和同义词另加权。"""
import math
import re
from collections import Counter


def tokens(text):
    for w in re.findall(r"[\u4e00-\u9fff]+|[a-z0-9]+", text.lower()):
        if w.isascii():
            yield w
        else:
            yield from (w[i:i+2] for i in range(len(w)-1))


def rank(query, groups, sources, sections):
    generic = set("人物 情绪 表演 摄影 调度 叙事 画面 动作 镜头 场景".split())
    words = set(tokens(query)) - generic
    phrases = {w for w in query.lower().split() if len(w) >= 2} - generic
    if not words and not phrases:
        raise ValueError("请写具体难题，如听者如何掩饰，不能只给领域名称")
    related = {v for g in groups if any(v in query for v in g) for v in g} - phrases
    docs, df = [], Counter()
    for stem in sources:
        for title, first, last, body in sections(stem):
            text = (title + " " + " ".join(s for _, s in body)).lower()
            tf = Counter(tokens(text))
            df.update(tf.keys())
            docs.append((stem, title, first, last, body, text, tf, sum(tf.values())))
    size = len(docs)
    avg = max(1, sum(d[-1] for d in docs) / max(1, size))
    weights = {t: math.log(1+(size-df[t]+.5)/(df[t]+.5)) for t in words}
    result = []
    for stem, title, first, last, body, text, tf, length in docs:
        k = 1.4*(.25+.75*length/avg)
        matched = words.intersection(tf)
        exact = {p for p in phrases if p in text}
        synonyms = {p for p in related if p in text}
        if not exact and not synonyms and len(matched) < max(1, math.ceil(len(words)*.3)):
            continue
        points = sum(weights[t]*tf[t]*2.4/(tf[t]+k) for t in matched)
        points += 4*len(exact) + min(3, len(synonyms))
        points += sum(3 for p in exact | synonyms if p in title.lower())
        def relevance(row):
            line = row[1].lower()
            return sum(weights[t] for t in matched if t in line) + sum(4 for p in exact if p in line) + sum(1 for p in synonyms if p in line)
        line, excerpt = max(body, key=relevance)
        result.append((points, stem, title, first, last, line, excerpt))
    return sorted(result, key=lambda h: -h[0])
