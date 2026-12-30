"""通用情境与旧版表单回归。只读，使用本地验证依赖。"""
import sys
from 本地向量 import HOME
from 索引 import ROOT
from 搜索 import Search
from 导演查询 import Director
from 表单 import read, SCHEMA, vocabulary
sys.path.insert(0, str(HOME / "libs"))
from jsonschema import Draft202012Validator

home = ROOT / "导演表单"
out = Draft202012Validator(read((home / "查询结果.schema.json").read_text()))
for vector in (False, True):
    s = Search(vector=vector)
    d = Director(s)
    vocab = vocabulary(s)
    defs = SCHEMA["$defs"]
    assert defs["空间"]["properties"]["布局"]["items"]["enum"] == vocab["空间布局"]
    assert defs["戏剧动作"]["properties"]["方式"]["items"]["enum"] == vocab["戏剧动作"]
    assert defs["戏剧动作"]["properties"]["关系状态"]["enum"] == vocab["关系状态"]
    for f in home.glob("*.json"):
        if f.name.endswith(".schema.json"):
            continue
        data = read(f.read_text())
        Draft202012Validator(SCHEMA).validate(data)
        answer = d.query(data)
        out.validate(answer)
        if f.stem == "协作与选择":
            assert answer["跨拍关系"][0]["候选"][0]["编号"].startswith("SEQ_047")
            assert all(b["导演参考"] for b in answer["节拍"])
    for raw, key in [
        ("夫妻在车里吵架", "USE_030"),
        ("一个人在车里", "USE_038"),
        ("他独自站着，手指悬在按钮上方", "USE_031"),
        ("两人分头行动，在巷尾会合。", "SEQ_049"),
        ("女儿问去向，父亲只说天色晚。女儿又问了一次。", "SEQ_048"),
    ]:
        found = s.search(raw)["建议"]
        assert found[0]["编号"].startswith(key), (raw, found[0]["编号"])
    assert all("SEQ_049" not in r["编号"] for r in s.search("他们约定分头行动，在桥头会合。", limit=1000)["建议"])
    result = d.query({"原文":"两人说话。","空间":{"活动范围":"原位受限"},"戏剧动作":{"方式":["施压逼近"]},"限制条件":{"禁止":["双人同框"]}})
    for row in result["节拍"][0]["结果"][0]["候选"]:
        assert "双人同框" not in row["手段"] and "行走通路" not in row["待核条件"]
    print(s.mode, "表单、情境和限制通过")
