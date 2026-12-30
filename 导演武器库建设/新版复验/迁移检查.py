import sys, csv, json
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parents[1] / "导演武器库/创作检索"))
from 搜索 import Search

group = "留出" if "--留出" in sys.argv else "迁移"
results = {}
for name in ["轻量", "混合"]:
    s = Search(vector=name == "混合")
    if name == "混合" and not s.encoder:
        raise ValueError("模型未就绪")
    out = []
    for r in csv.DictReader((here / (group + "题.tsv")).read_text().splitlines(), delimiter="\t"):
        q = r["剧情"]
        keys = [a["编号"] for a in s.search(q, limit=3)["建议"]]
        ref = r["参考"].split()
        hit = any(k in ref or k.split("@")[0] in ref for k in keys)
        out.append(dict(剧情=q, 前三=keys, 参考命中=hit))
        if not hit and name == "混合":
            print(q, keys)
    results[name] = dict(命中=sum(v["参考命中"] for v in out), 明细=out)
    print(name, results[name]["命中"])
(here / (group + "结果.json")).write_text(json.dumps(results, ensure_ascii=False, indent=2))
