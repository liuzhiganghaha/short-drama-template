"""读取冻结的测试题和原始检索记录，只向本次复验目录写入结果。"""

from pathlib import Path
import csv, json, sys, time

here = Path(__file__).resolve().parent
root = here.parents[2]
sys.path.insert(0, str(root / "导演武器库/创作检索"))
from 搜索 import Search


def load(path):
    return json.loads((here / path).read_text())


def save(path, data):
    (here / path).write_text(json.dumps(data, ensure_ascii=False, indent=2))


def rows(path):
    return csv.DictReader((here / path).read_text().splitlines(), delimiter="\t")


def hit(result, ref):
    return any(k in ref or k.split("@")[0] in ref for k in result)


def query(s, q):
    r = s.search(q, limit=3)
    return [x["编号"] for x in r["建议"]]


def old(s):
    summary = {}
    tests = []
    for name in ("剧情", "迁移", "留出"):
        group = []
        for row in rows("../" + name + "题.tsv"):
            ref = row.get("可借鉴编号", row.get("参考")).split()
            for q in list(row.values())[2 if name == "剧情" else 1 :]:
                out = query(s, q)
                group.append(dict(输入=q, 前三=out, 命中=hit(out, ref)))
                if not group[-1]["命中"]:
                    print(name, q, out)
        tests.extend(group)
        summary[name] = sum(t["命中"] for t in group)
    return summary, tests


def check(s):
    a = load("../顶层前厅实测/原文检索.json")
    ref = [
        "USE_016",
        "USE_020",
        "USE_017",
        "USE_021",
        "USE_022",
        "USE_023",
        "USE_029",
        "USE_025",
        "USE_026",
    ]
    start = time.perf_counter()
    whole = s.scene(a[0]["输入"])
    elapsed = (time.perf_counter() - start) * 1000
    assert "".join(r["输入"] for r in whole["分段参考"]) == a[0]["输入"]
    assert {x["编号"].split("@")[0] for x in whole["建议"]} == {"SEQ_044", "SEQ_045", "SEQ_046"}
    assert len(whole["逐拍线索"]) >= 12
    assert all(x["声画"] and x["失效"] and x["对应原文"] in a[0]["输入"] for x in whole["逐拍线索"])
    assert any(x["编号"].startswith("USE_026@") for x in whole["分段参考"][-1]["建议"])
    assert any(x["编号"].startswith("USE_020@") for x in whole["分段参考"][0]["建议"])
    if s.encoder:
        assert whole["语义窗口"] > 1
    assert {v["编号"].split("@")[0] for v in whole["逐拍线索"]} >= set(
        ref + ["USE_018", "USE_019", "USE_024"]
    )
    records = []
    for item, wanted in zip(a[1:], ref, strict=True):
        out = query(s, item["输入"])
        records.append(dict(剧情=item["输入"], 原首项=item["建议"][0]["编号"], 新前三=out, 目标=wanted))
        assert hit(out[:1], [wanted]) and not any(k.startswith("MIX_057") for k in out), records[-1]
    assert hit(records[1]["新前三"], ["USE_018"]) and hit(records[1]["新前三"], ["USE_019"])
    for code, shots, label in [
        ("SEQ_044", "1,3", "视觉呼应"),
        ("SEQ_045", "2,3", "表现双人接话"),
        ("SEQ_046", "2,3,4", "误读再校正"),
    ]:
        k = "叙事目的=" + label
        assert k in s.segment(code + ":" + shots)["可承接"]
        assert k not in s.segment(code + ":" + shots[-1])["可承接"]
    for expr in ["技术!=剪辑", "手段!=中近景", "条件!=前场原声", "技术=声音"]:
        neg, pool = s.filt(expr)
        r = s.scene(a[0]["输入"], [expr], ideas=True)
        for row in [r, *r["分段参考"]]:
            for field in ("建议", "跨拍关联", "逐拍线索"):
                for x in row.get(field, []):
                    assert bool(s.ids[x["编号"]] & pool) != neg, (expr, x)
    return dict(整场毫秒=round(elapsed, 2), 整场=whole, 九拍=records)


def main():
    errors = []
    for mode in ("轻量", "混合"):
        s = Search(vector=mode == "混合")
        assert mode == "轻量" or s.encoder
        result = check(s)
        save(mode + "原文.json", result)
        print(mode, result["整场毫秒"], len(result["整场"]["逐拍线索"]))
        tests = []
        for row in rows("换场对照.tsv"):
            q = row["剧情"].replace("\\n", "\n")
            out = query(s, q)
            ok = all(hit(out, [v]) for v in row["要有"].split()) and not hit(out, row["排除"].split())
            if not ok:
                errors.append((mode, q, out))
                print("对照偏差", q, out)
            tests.append(dict(**row, 前三=out, 通过=ok))
        save(mode + "对照.json", tests)
        print("对照通过", sum(t["通过"] for t in tests), "/", len(tests))
        stats, group = old(s)
        print(mode, stats)
        if stats != {
            "剧情": 200,
            "迁移": 15 if mode == "轻量" else 20,
            "留出": 16 if mode == "轻量" else 24,
        }:
            errors.append((mode, stats))
        save(mode + "既有题.json", dict(统计=stats, 明细=group))
    assert not errors, errors


if __name__ == "__main__":
    main()
