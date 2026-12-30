"""200 个开发样题。以可参考编号集合命中衡量召回，独立记录限制和分支。"""

import sys, csv, time, json, statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1] / "导演武器库"
sys.path[:0] = [str(BASE / "创作检索"), str(BASE / "导演意图索引")]


def measure(mode):
    if mode == "旧版":
        from 拍法 import Library, run

        lib = Library()

        def fetch(q):
            r = run(["--自由描述", q], lib=lib)
            return [i["用法"] for i in r["首读"]]
    else:
        from 搜索 import Search

        engine = Search(vector=mode == "混合")
        if mode == "混合" and not engine.encoder:
            raise ValueError("本地向量未启用")

        def fetch(q):
            return [i["编号"] for i in engine.search(q, limit=5)["建议"]]

    data = []
    for row in csv.DictReader((HERE / "剧情题.tsv").read_text().splitlines(), delimiter="\t"):
        targets = set(row["可借鉴编号"].split())
        for label in ["第一题", "第二题", "第三题", "第四题"]:
            q = row[label]
            start = time.perf_counter()
            keys = fetch(q)
            elapsed = round((time.perf_counter() - start) * 1000, 2)
            position = next(
                (i for i, k in enumerate(keys, 1) if k in targets or k.split("@")[0] in targets), 0
            )
            if not 1 <= position <= 3:
                print(q, keys[:3])
            data.append(dict(组别=row["组别"], 剧情=q, 结果=keys, 首个参考位=position, 毫秒=elapsed))
    times = [d["毫秒"] for d in data]
    summary = dict(
        样本=len(data),
        前三命中=sum(1 <= d["首个参考位"] <= 3 for d in data),
        第一命中=sum(d["首个参考位"] == 1 for d in data),
        首次毫秒=times[0],
        预热后中位数毫秒=statistics.median(times[1:]),
        预热后P95毫秒=sorted(times[1:])[int(0.95 * (len(times) - 1))],
    )
    if mode != "旧版":
        summary["前五命中"] = sum(d["首个参考位"] > 0 for d in data)
    print(mode, summary)
    (HERE / (mode + ".json")).write_text(
        json.dumps(dict(统计=summary, 记录=data), ensure_ascii=False, indent=2)
    )


if __name__ == "__main__":
    for m in sys.argv[1:] or ["旧版", "轻量", "混合"]:
        measure(m)
