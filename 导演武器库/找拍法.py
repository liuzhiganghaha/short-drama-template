"""从一拍剧情、技术或组合条件出发查找可借鉴的拍法。"""

from pathlib import Path
import argparse, json, sys, sqlite3

sys.path.insert(0, str(Path(__file__).resolve().parent / "创作检索"))
from 索引 import DB, build
from 搜索 import Search, ALIASES


def print_result(r):
    f = r["解析"]
    print("\n" + (r["输入"] or "按标签选择") + "  ·  " + r["检索"])
    if r.get("跨拍关联"):
        print("\n按发生顺序借用镜序")
        for v in r["跨拍关联"]:
            print(f"  {v['编号']}  {v['依据']}")
    if r.get("逐拍线索") and (r.get("分段参考") or len(r["逐拍线索"]) > 1):
        print("\n按动作找拍法")
        for v in r["逐拍线索"]:
            excerpt = " ".join(v["对应原文"].split())
            print(f"  {v['编号']}  {v['名称']}\n      {excerpt}\n      {v['声画']}")
    elif r.get("线索"):
        print("可能的创作方向  " + "、".join(r["线索"]))
    for k, v in f.items():
        if v:
            print(k + "  " + "、".join(" ".join(i) if isinstance(i, list) else i for i in v))
    for line in r.get("导演参考", []):
        print("导演参考  " + line)
    if r.get("提示"):
        print(r["提示"])
    if r.get("分段参考") and not r.get("逐拍线索"):
        print("\n分段候选，请对照每段原文")
        for v in r["分段参考"]:
            print(
                "  "
                + " ".join(v["输入"].split())[:32]
                + "　"
                + "、".join(item["名称"] for item in v["建议"][:2])
            )
    for n, item in enumerate(r["建议"], 1):
        print(f"\n{n}. {item['名称']}  [{item['编号']}]")
        print("   " + "、".join(item["建议手段"]))
        if item["依据"]:
            print("   命中  " + "、".join(item["依据"][:4]))
        for k in ("声画", "揭示", "失效", "最少镜组", "片例"):
            if item.get(k):
                if k == "最少镜组":
                    for label, groups in item[k].items():
                        sets = ["+".join(map(str, g)) for g in groups]
                        print("   " + label.split("=")[-1] + "  第 " + " 或 ".join(sets) + " 镜")
                else:
                    print("   " + k + "  " + str(item[k]))
        if item["待核"]:
            print("   待核  " + "、".join(item["待核"]))
    print("\n" + r["范围"] + "。用 --展开 编号 查看原理、代价、案例与镜次。")


def run():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("剧情", nargs="?", default="")
    parser.add_argument(
        "--筛选",
        action="append",
        default=[],
        help="可重复，例如 信息=观众领先 技术=构图|光影 手段!=缓推",
    )
    parser.add_argument("--数量", type=int, default=3)
    parser.add_argument("--联想", action="store_true", help="增加关联技巧和不同技术方向的权重")
    parser.add_argument("--轻量", action="store_true", help="不加载向量模型")
    parser.add_argument(
        "--结构", action="store_true", help="以 JSON 输出，保留命中理由、案例路径和代价"
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--展开", metavar="编号", help="原号或 编号@用法")
    group.add_argument("--词表", nargs="?", const="", metavar="维度")
    group.add_argument(
        "--整场", metavar="文件", help="一份 UTF-8 剧本，保留段落和跨拍联系，- 从标准输入读"
    )
    group.add_argument("--查询", metavar="JSON", help="读取导演分析表，- 使用标准输入，结果为 JSON")
    group.add_argument("--表单词表", action="store_true", help="输出可筛选的维度、手段、条件与方向")
    group.add_argument("--批量", metavar="文件", help="每行一个节拍，- 从标准输入读")
    group.add_argument("--取段", metavar="序列:镜次", help="如 SEQ_002:3,4，核对截取后能保留哪些信息")
    group.add_argument("--统计", action="store_true")
    group.add_argument("--重建", action="store_true")
    a = parser.parse_args()
    if not 1 <= a.数量 <= 1000:
        parser.error("数量请设为 1 至 1000")

    def emit(obj):
        print(json.dumps(obj, ensure_ascii=False, indent=None if a.批量 else 2))

    if (a.剧情 or a.筛选) and (a.展开 or a.取段 or a.词表 is not None or a.统计 or a.重建):
        parser.error("浏览、取段和维护不能混入剧情或筛选条件")
    if (a.查询 is not None or a.表单词表) and (a.剧情 or a.筛选 or a.联想 or a.数量 != 3):
        parser.error("表单查询请将剧情、限制和数量写入 JSON")
    if a.查询 is not None:
        from 表单 import read, normalize

        data = read(sys.stdin.read() if a.查询 == "-" else Path(a.查询).read_text(encoding="utf-8-sig"))
        normalize(data)
    if a.重建:
        if a.轻量:
            parser.error("重建会自动检查本地模型，无须指定轻量模式")
        emit(build())
        from 导览 import generate

        generate()
        return
    if not DB.exists():
        build(vector=not a.轻量)
    s = Search(
        vector=not (
            a.轻量
            or a.统计
            or a.展开
            or a.词表 is not None
            or not (a.剧情 or a.批量 or a.整场 or a.查询 is not None)
        )
    )
    if a.查询 is not None:
        from 导演查询 import Director

        emit(Director(s).query(data))
    elif a.表单词表:
        from 表单 import vocabulary

        emit(vocabulary(s))
    elif a.统计:
        from collections import Counter

        emit(
            dict(
                来源=s.meta["统计"],
                用法=len(s.docs),
                主归属=dict(Counter(d["类型"] for d in s.docs.values())),
                向量已建=s.meta["向量"],
            )
        )
    elif a.词表 is not None:
        d = ALIASES.get(a.词表, a.词表)
        if d and d not in s.vocab:
            parser.error("未知维度，请先使用 --词表")
        if not d:
            emit({k: len(set(v.values())) for k, v in s.vocab.items()})
        elif d == "上位目的":
            emit(
                {
                    k: [v for v, p in s.meta["上位"].items() if p == k]
                    for k in sorted(set(s.meta["上位"].values()))
                }
            )
        else:
            emit(s.meta["词典"].get(d) or sorted(set(s.vocab[d].values())))
    elif a.整场:
        if a.剧情:
            parser.error("整场文件和位置参数不能混用")
        q = sys.stdin.read() if a.整场 == "-" else Path(a.整场).read_text(encoding="utf-8-sig")
        r = s.scene(q, a.筛选, a.数量, a.联想)
        if a.结构:
            emit(r)
        else:
            print_result(r)
    elif a.取段:
        emit(s.segment(a.取段))
    elif a.展开:
        ids = s.ids.get(a.展开) or s.ids.get(s.meta["别名"].get(a.展开))
        if not ids:
            parser.error("未找到编号或技巧名")
        for i in sorted(ids):
            r = s.docs[i].copy()
            key = r["编号"].split("@")[0]
            r["现场检查"] = {k: s.meta["条件"][k]["取证"] for k in r["依赖"]}
            r["手段释名"] = {k: s.meta["名称"][k] for k in r["手段"]}
            r["关联说明"] = {k: s.meta["关系"][k] for k in [*r["手段"], key] if k in s.meta["关系"]}
            if r.get("案例"):
                r["原案例"] = next(
                    d["原案例"]
                    for d in s.docs.values()
                    if d.get("案例") == r["案例"] and d.get("原案例")
                )
                r["案例范围"] = "旧整卡案例，仅供对照，先核本分支的揭示时点和取舍"
            emit(r)
    else:
        if a.批量 and a.剧情:
            parser.error("批量和单段输入请分开")
        lines = (
            (sys.stdin if a.批量 == "-" else Path(a.批量).read_text(encoding="utf-8-sig").splitlines())
            if a.批量
            else [a.剧情]
        )
        for line in lines:
            if a.批量 and not line.strip():
                continue
            r = s.search(line, a.筛选, a.数量, a.联想)
            if a.结构 or a.批量:
                emit(r)
            else:
                print_result(r)


if __name__ == "__main__":
    try:
        run()
    except (ValueError, sqlite3.Error, OSError) as e:
        sys.exit("检索未完成，" + str(e))
