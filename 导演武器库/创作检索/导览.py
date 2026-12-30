"""由同一份索引生成中文导览和案例对读。"""

from collections import defaultdict
from urllib.parse import quote
from 索引 import HERE, CATS, rows
from 搜索 import Search

OUT = HERE.parent / "按创作问题查"


def link(name, url):
    return "[" + name + "](../" + quote(url, safe="/") + ")"


def generate():
    s = Search(vector=False)
    OUT.mkdir(exist_ok=True)
    data = list(s.docs.values())
    names = s.meta["名称"]

    def save(name, lines):
        (OUT / (name + ".md")).write_text("\n".join(lines) + "\n", encoding="utf8")

    def ref(r):
        return link(r["编号"].split("@")[0] + " " + r.get("原名", r["名称"]), r["原文"])

    def title(r):
        return "、".join(names[k] for k in r["手段"])

    def grab(r, key):
        return [t.split("=", 1)[1] for t in r["标签"] if t.startswith(key + "=")]

    def page(name, subtitle):
        return ["# " + name, "", "[返回入口](README.md)　" + subtitle, ""]

    def grouped(rs, what):
        idx = defaultdict(list)
        for r in rs:
            idx[what(r)].append(r)
        return idx

    base = page("基础技法", "先查操作和原理。名称可用于「手段」筛选。")
    for cat in CATS:
        base += ["## " + cat, "", "| 技巧 | 一种可借用法 | 必须复核 |", "|---|---|---|"]
        for r in data:
            if r["类型"] == "单项用法" and cat in grab(r, "技术类别"):
                base += [
                    "| "
                    + ref(r)
                    + " | "
                    + r["名称"]
                    + " | "
                    + ("、".join(r["依赖"]) or "见原卡前提")
                    + " |"
                ]
        base += [""]
    for k in ["参数预设", "搭配关系"]:
        base += ["## " + k, ""]
        for r in data:
            if r["类型"] == k:
                base += ["- " + ref(r) + " · " + r["名称"] + "　" + title(r)]
    save("01 基础技法", base)
    play = page(
        "拍法",
        "按目的浏览。相同操作可以在不同条件下承担不同任务。一个用法可列入多个目的，编号始终相同。",
    )
    use = [r for r in data if r["类型"] != "完整镜序"]
    classified = set()
    for row in rows("目的层级.tsv"):
        p = row["上位目的"]
        play += ["## " + p, ""]
        for word in row["标准词"].split():
            candidates = [r for r in use if word in grab(r, "叙事目的")]
            if not candidates:
                continue
            play += ["### " + word, "", s.meta["词典"]["叙事目的"][word]["判据"], ""]
            for r in candidates:
                classified.add(r["编号"])
                play += ["- " + link(r["名称"], r["原文"]) + "　`" + r["编号"] + "`　" + title(r)]
            play += [""]
    if len(classified) < len(use):
        play += ["## 从操作出发", ""] + [
            "- " + ref(r) + "　" + r["名称"] for r in use if r["编号"] not in classified
        ]
    save("02 拍法", play)
    mix = page("组合技巧", "优先看协同原理。只有本分支实际采用的手段列入执行，替换后重新判断效果。")
    seq = page("镜头序列", "从观众获得信息的顺序倒推镜头。镜次按原片段编号，抽取之前检查前提。")
    for code, rs in grouped(data, lambda r: r["编号"].split("@")[0]).items():
        r = rs[0]
        if r["类型"] == "独立协同":
            mix += ["## " + ref(r), "", r["原理"], "", "要保住的效果　" + r["保住"], ""]
            for v in rs:
                mix += [
                    "### " + v["名称"] + "　" + v["编号"],
                    "",
                    title(v),
                    "",
                    v["执行"]["声画"],
                    "",
                    "取舍　" + v["执行"]["代价"],
                    "",
                ]
        if r["类型"] == "完整镜序":
            seq += [
                "## " + ref(r),
                "",
                r["执行"]["触发"],
                "",
                "| 镜次 | 任务 | 声画 | 观众得到什么 | 从哪里切 |",
                "|---|---|---|---|---|",
            ]
            for m in r["镜次"]:
                seq += [
                    "| "
                    + " | ".join(str(m[k]) for k in ("镜次", "任务", "声画", "信息", "切点"))
                    + " |"
                ]
            seq += ["", "**可选镜组**　同一目的的各组可任选其一。加号连接的镜次要共同保留。", ""]
            for label, positions in r["取段"].items():
                if label.startswith(("叙事目的=", "信息分配=")):
                    seq += [
                        "- "
                        + label.split("=")[1]
                        + "　"
                        + " 或 ".join("+".join(map(str, g)) for g in positions)
                    ]
            seq += ["", "**取舍**　" + r["执行"]["失效"], ""]
            for x in r["替换"]:
                seq += [
                    "- 第"
                    + str(x["镜次"])
                    + "镜可换「"
                    + x["键"]
                    + "」　"
                    + x["前提"]
                    + " "
                    + x["代价"]
                ]
            seq += [""]
    seq += ["## 可单独借用的短段", ""]
    for r in data:
        if r["类型"] == "序列片段":
            seq += ["- " + ref(r) + " · " + r["名称"] + "　" + r["执行"]["触发"]]
    save("03 组合技巧", mix)
    save("04 镜头序列", seq)
    cases = page(
        "案例参考",
        "[电影资料和出处](../电影场景库.md)　下方将短剧练习与相应的拍法并排对读。分支是可选方向，原案例未必采用该分支。",
    )
    for r in data:
        if r["类型"] == "原创迁移":
            x = r["执行"]
            cases += [
                "## " + r["编号"] + "　" + r["名称"],
                "",
                r["原案例"],
                "",
                "怎样拍　" + x["声画"],
                "",
                "看到哪一步　" + x["揭示"],
                "",
                "反例　" + x["失效"],
                "",
                "替代　" + x["替代及代价"],
                "",
            ]
    for code, rs in grouped(
        [r for r in data if r.get("案例")], lambda r: r["编号"].split("@")[0]
    ).items():
        r = rs[0]
        cases += ["## " + link(code + " " + r["原名"], r["案例"]), "", "对应原卡　" + ref(r), ""]
        if r.get("片例"):
            cases += [r["片例"], ""]
        if "镜次" in r:
            cases += [
                r["执行"]["触发"],
                "",
                "顺序　" + r["执行"]["声画"],
                "",
                "截短风险　" + r["执行"]["失效"],
                "",
            ]
        else:
            cases += [r["保住"], ""]
            for v in rs:
                x = v["执行"]
                cases += [
                    "### " + v["名称"] + "　" + v["编号"],
                    "",
                    "触发　" + x["触发"],
                    "",
                    "试拍　" + x["声画"],
                    "",
                    "核对　" + x["揭示"],
                    "",
                    "容易拍错　" + x["失效"],
                    "",
                    "代价　" + x["代价"],
                    "",
                ]
    save("05 案例参考", cases)
    mapping = page("旧号与新归属", "按具体用法索引，原卡标题仅用于回查。") + [
        "| 用法 | 原卡 | 归属 | 用途 |",
        "|---|---|---|---|",
    ]
    for r in data:
        mapping += ["| " + r["编号"] + " | " + ref(r) + " | " + r["类型"] + " | " + r["名称"] + " |"]
    save("06 旧号与新归属", mapping)
    lex = page(
        "标签指南",
        "目的和信息控制必须由这条用法直接兑现。人物动作、可用元素等补充维度按文中线索归类，只作检索提示。",
    )
    for d, table in s.vocab.items():
        lex += ["## " + d, "", " | ".join(sorted(set(table.values()))), ""]
    lex += ["## 从剧情表达找方向", "", "| 可读线索 | 联想目的 | 先比较 |", "|---|---|---|"]
    for r in rows("剧情线索.tsv"):
        lex += ["| " + r["解释"] + " | " + r["可联想目的"] + " | " + r["优先比较"] + " |"]
    lex += [
        "",
        "## 从动作、对白和声音找拍法",
        "",
        "同一动作在不同情境下可能承担不同功能。先检查右栏的前提，再决定是否取用。",
        "",
        "| 可读线索 | 拍法 | 适用前提 |",
        "|---|---|---|",
    ]
    by_id = {r["编号"].split("@")[0]: r for r in data}
    for a in rows("表演线索.tsv"):
        v = by_id[a["用法"]]
        lex.append(f"| {a['观察点']} | {v['编号']}　{v['名称']} | {v['执行']['前提']} |")
    for v in data:
        if v["原文"] == "创作检索/创作镜序.json":
            lex.append(f"| 跨拍关联 | {v['编号']}　{v['名称']} | {v['执行']['前提']} |")
    save("07 标签指南", lex)

    def references(row):
        return "、".join(
            key + " " + s.meta["名称"].get(key, s.docs[min(s.ids[key])]["名称"])
            for key in row["参考"].split()
        )

    layouts = page("空间拍法库", "按人和环境的相对位置查。先核对这一拍确实能看到什么，再选动作。")
    for row in rows("空间拍法.tsv"):
        layouts.extend(["## " + row["布局"], "", row["观察"], "", "现场核对　" + row["核对"],
                        "", "可比较　" + references(row), ""])
    save("08 空间拍法库", layouts)
    drama = page("戏剧动作与关系判断", "先读动作，再找转折。关系状态只提供复核问题，人物称谓不决定拍法。")
    drama += ["## 戏剧动作", ""]
    for row in rows("戏剧动作.tsv"):
        drama += ["### " + row["方式"], "", row["判断"], "", "可比较　" + references(row), ""]
    drama += ["## 关系判断", ""]
    for row in rows("关系判断.tsv"):
        drama += ["### " + row["状态"], "", row["观察"], "", row["反例"], ""]
    save("09 戏剧动作与关系判断", drama)


if __name__ == "__main__":
    generate()
