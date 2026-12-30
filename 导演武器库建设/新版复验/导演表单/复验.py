"""只读旧题，在此目录记录两种模式和两种入口的结果。"""

from pathlib import Path
import json, sys, runpy, contextlib, io, subprocess, time, statistics, hashlib

here = Path(__file__).resolve().parent
lib = here.parents[2] / "导演武器库"
home = lib / "导演表单"
sys.path.insert(0, str(lib / "创作检索"))
from 搜索 import Search
from 导演查询 import Director
from 表单 import read, SCHEMA
from 本地向量 import HOME

sys.path.insert(0, str(HOME / "libs"))
from jsonschema import Draft202012Validator

frozen = runpy.run_path(str(here.parent / "整场优化/复验.py"))


def dump(name, obj):
    (here / (name + ".json")).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def codes(group):
    return [x["编号"].split("@")[0] for x in group["候选"]]


def picks(d, b):
    return d.query(b)["节拍"][0]["结果"]


def allgroups(resp):
    return [g for b in resp["节拍"] for g in b["结果"]] + resp["跨拍关系"]


class Wrapper:
    def __init__(self, d):
        self.d = d

    def search(self, q, limit=3):
        return {"建议": picks(self.d, {"原文": q})[0]["候选"]}


def previous(s):
    with contextlib.redirect_stdout(io.StringIO()):
        counts, items = frozen["old"](s)
    errors = []
    for t in frozen["rows"]("换场对照.tsv"):
        out = frozen["query"](s, t["剧情"].replace("\\n", "\n"))
        if not all(frozen["hit"](out, [v]) for v in t["要有"].split()) or frozen["hit"](
            out, t["排除"].split()
        ):
            errors.append([t["剧情"], out])
    return dict(统计=counts, 既有题偏差=[t for t in items if not t["命中"]], 换场对照偏差=errors)


def test(s, full, mode):
    d = Director(s)
    details = d.query(full)
    assert "".join(b["原文"] for b in details["节拍"]) == "".join(
        b["输入"] for b in frozen["load"]("../顶层前厅实测/原文检索.json")[1:]
    )
    refs = [16, 20, 17, 21, 22, 23, 29, 25, 26]
    for row, n in zip(details["节拍"], refs, strict=True):
        assert codes(row["结果"][0])[0] == f"USE_{n:03}", row["编号"]
    groups = details["节拍"][1]["结果"]
    assert [codes(g)[0] for g in groups] == ["USE_020", "MIX_002", "USE_027", "USE_020", "USE_019"]
    for g in allgroups(details):
        assert len(g["候选"]) <= 2 and "MIX_057" not in codes(g)
        for v in g["候选"]:
            assert v["匹配依据"] and v["拍法"] and v["失效"] and (lib / v["来源"]).is_file()
    for resp in [details, d.query({k: v for k, v in full.items() if k != "跨拍关系"})]:
        assert [codes(g)[0] for g in resp["跨拍关系"]] == ["SEQ_044", "SEQ_045", "SEQ_046"]
    dump(mode, details)
    q = "他站在窗边，楼下的陌生人拿着刀。"
    orders = {}
    for order in ("观众领先", "人物领先", "同步发现"):
        req = dict(原文=q, 信息=dict(分配=order), 创作问题=["怎样表现危险？"])
        g = picks(d, req)
        assert g[0]["候选"]
        orders[order] = [x["编号"] for x in g[0]["候选"]]
        for group in g:
            for x in group["候选"]:
                assert s.ids[x["编号"]] <= s.lookup("信息分配=" + order)
    assert len(set(a[0] for a in orders.values())) == 3, orders
    for expr in ("技术=剪辑", "手段=缓推", "条件=前场原声"):
        req = full | {"限制条件": {"禁止": [expr]}}
        banned = s.filt(expr)[1]
        r = d.query(req)
        for group in allgroups(r):
            for x in group["候选"]:
                assert not s.ids[x["编号"]] & banned
    request = dict(
        原文="她翻开旧信。",
        限制条件=dict(必须=["光影"], 禁止=["光影"]),
        创作问题=["怎样用光塑造气氛？"],
    )
    assert all(not g["候选"] for g in picks(d, request))
    request = dict(
        原文="他走进屋里。", 信息=dict(分配="人物领先"), 限制条件=dict(必须=["信息=观众领先"])
    )
    assert not picks(d, request)[0]["候选"]
    req = full | dict(
        检索配置=dict(允许镜头序列=False, 允许组合技巧=False, 允许跨场景类比=False, 返回参考案例=False)
    )
    for g in allgroups(d.query(req)):
        for x in g["候选"]:
            assert x["类型"] not in ("完整镜序", "独立协同", "序列片段")
            assert not set(x) & {"举例", "片例", "案例"}
            assert "类比" not in str(x["匹配依据"])
    cross = full["跨拍关系"][0] | dict(限制条件=dict(禁止=["剪辑"]))
    r = d.query(dict(节拍=full["节拍"][:3], 跨拍关系=[cross]))
    assert "SEQ_044" not in codes(r["跨拍关系"][0])
    b = full["节拍"][1]
    r = picks(d, b | dict(限制条件=dict(不可用=["前移通道"])))
    assert all("前移通道" not in v["待核条件"] for g in r for v in g["候选"])
    msg = dict(原文="他反复抠着手机壳。", 创作问题=["微信消息来了怎么拍？"])
    assert all("MIX_057" not in codes(g) for g in picks(d, msg))
    wrong = [
        {},
        {"原文": " "},
        {"原文": q, "限制条仵": {}},
        {"原文": q, "限制条件": {"禁止": ["不知名手法"]}},
        {"原文": q, "信息": {"分配": "也许"}},
        {"原文": q, "检索配置": {"每个方向返回数量": True}},
        {"原文": q, "检索配置": {"每个方向返回数量": 0}},
        dict(节拍=[b, b]),
        dict(节拍=[b], 跨拍关系=[cross]),
        dict(节拍=full["节拍"][:3], 跨拍关系=[cross | dict(涉及节拍=["B03", "B01"])]),
        dict(原文=q, 节拍=[b]),
        dict(原文=q, 限制条件=dict(不可用=["未识别条件"])),
    ]
    for x in wrong:
        try:
            d.query(x)
        except ValueError:
            continue
        raise AssertionError(x)
    try:
        read('{"原文":"一","原文":"二"}')
    except ValueError:
        pass
    else:
        raise AssertionError("重复键")
    times = []
    for _ in range(5):
        start = time.perf_counter()
        d.query(full)
        times.append(round((time.perf_counter() - start) * 1000, 2))
    print(mode, orders, times, flush=True)
    old = previous(s)
    new = previous(Wrapper(d))
    print(old["统计"], new["统计"], "对照偏差", new["换场对照偏差"], flush=True)
    return dict(
        不同知情次序=orders,
        无效输入拒绝=len(wrong) + 1,
        热查毫秒=times,
        中位毫秒=statistics.median(times),
        原入口=old,
        表单入口=new,
    )


def main():
    Draft202012Validator.check_schema(SCHEMA)
    output = read((home / "查询结果.schema.json").read_text())
    Draft202012Validator.check_schema(output)
    verify = Draft202012Validator(output)
    for f in home.glob("*.json"):
        if "schema" not in f.name:
            Draft202012Validator(SCHEMA).validate(read(f.read_text()))
    full = read((home / "顶层前厅.json").read_text())
    for mode in ["轻量", "混合"]:
        s = Search(vector=mode == "混合")
        assert bool(s.encoder) == (mode == "混合")
        for f in home.glob("*.json"):
            if "schema" not in f.name:
                verify.validate(Director(s).query(read(f.read_text())))
        import re

        for block in re.findall(r"```json\n(.*?)```", (home / "README.md").read_text(), re.S):
            req = read(block)
            Draft202012Validator(SCHEMA).validate(req)
            result = Director(s).query(req)
            verify.validate(result)
            assert result["节拍"][0]["结果"][0]["候选"]
        res = test(s, full, mode)
        dump(mode + "验证", res)
        for key in ["原入口", "表单入口"]:
            assert not res[key]["换场对照偏差"]
            assert res[key]["统计"] == {
                "剧情": 200,
                "迁移": 15 if mode == "轻量" else 20,
                "留出": 16 if mode == "轻量" else 24,
            }
        cli = [sys.executable, "-B", str(lib / "找拍法.py"), "--查询", "-"] + (
            ["--轻量"] if mode == "轻量" else []
        )
        got = subprocess.check_output(cli, text=True, input=json.dumps(full), cwd=here)
        verify.validate(json.loads(got))
        assert json.loads(got) == read((here / (mode + ".json")).read_text())
    before = read((here / "改前摘要.json").read_text())
    changes = [
        f
        for f, h in before.items()
        if not f.endswith(".DS_Store") and hashlib.sha256((lib / f).read_bytes()).hexdigest() != h
    ]
    print("基线变化", changes)


if __name__ == "__main__":
    main()
