"""只读复验，覆盖分支方向、条件、片段与来源。"""

from 搜索 import Search
from 索引 import ROOT
import sys, json, time
from itertools import combinations

s = Search(vector="--轻量" not in sys.argv)
if "--轻量" not in sys.argv and not s.encoder:
    raise ValueError("混合测试需要启用本地模型")


def found(q, *filters, limit=1000):
    a = s.search(q, filters, limit)
    return [s.docs[next(iter(s.ids[r["编号"]]))] for r in a["建议"]]


def first(q):
    return s.search(q, limit=1)["建议"][0]


tests = {
    "观众先看到他手里的刀，夏宁还没看见": "观众领先",
    "先给观众看刀，角色继续原来的动作": "观众领先",
    "只有观众能看见跟踪者": "观众领先",
    "观众领先，先看到身后有人": "观众领先",
    "人物先发现危险，观众慢半拍": "人物领先",
    "夏宁先看到他手里的刀，观众暂时不能看见": "人物领先",
    "不让观众先看到刀，人物先看见": "人物领先",
    "先拍他的反应再给刀": "人物领先",
    "主角和观众一同发现埋伏": "同步发现",
    "观众与女孩同时看见刀": "同步发现",
    "同步发现危险": "同步发现",
    "门外有脚步声，只闻其声不见其人": "持续未知",
    "始终不让观众看到门外的人": "持续未知",
    "用门框做前景遮挡，先听到声音但一直不让观众看见来人": "持续未知",
    "只听声音，全程不露来人": "持续未知",
    "暂时不能暴露身份": "身份保留",
    "观众不能提前知道凶手是谁": "身份保留",
    "先听声再看到声源": "先声后画",
}
for q, w in tests.items():
    group = found(q)
    assert group and all("信息分配=" + w in r["标签"] for r in group), (
        q,
        w,
        [r["编号"] for r in group],
    )
for x, y in [("甲", "乙"), ("乙", "甲"), ("男人", "女人"), ("哥哥", "妹妹"), ("妹妹", "哥哥")]:
    r = first(f"{x}看见了{y}，{y}没发现{x}")
    assert "从" + x + "肩侧带出" + y + "的背影" in r["声画"], r
assert not s.search("夏宁先看到他手里的刀，观众暂时不能看见")["解析"]["人物"]
assert not found("观众先看见刀", "信息=人物领先")
assert not found("", "技术=光影", "技术!=光影")
assert not found("", "信息=人物领先", "信息=观众领先")
assert not found("《尚不存在的试映片》")
assert "MIX_065" in first("《教父》书房关门")["编号"]
assert first("《公民凯恩》早餐蒙太奇")["编号"].split("@")[0] in {"MIX_066", "EDIT_004"}
assert first("先建立常态→危险出现→确认不知情→留下悬念")["编号"] == "SEQ_002@镜序"
assert first("先建立常态→危险出现→确认不知情→留下悬念")["相关镜次"] == [2, 3, 4, 5]
for expr in ["信息!=不存在", "不存在=观众领先", "条件!=不存在", "技术=构图|不存在", "无等号"]:
    try:
        found("", expr)
    except ValueError:
        pass
    else:
        raise AssertionError(expr)
ban = [
    (
        "不要推镜，不切特写，用光影让观众注意到桌上的戒指",
        "CAM_MOV_001 CAM_MOV_023 SHOT_SIZE_007 SHOT_SIZE_008",
        "前移通道",
    ),
    (
        "禁止推镜、特写和环绕，两人争吵",
        "CAM_MOV_001 SHOT_SIZE_007 SHOT_SIZE_008 CAM_MOV_018",
        "环行通道 弧形通道",
    ),
    (
        "一个人走了，另一个人还摆着两副碗筷，身后是墙，镜头不能后退",
        "CAM_MOV_002 CAM_MOV_024",
        "后退通道",
    ),
    (
        "机位不动的追逐戏",
        " ".join(k for k, v in s.meta["分类"].items() if v == "运镜" and k != "CAM_MOV_003"),
        "",
    ),
    ("一镜到底的追逐", " ".join(k for k, v in s.meta["分类"].items() if v in ("剪辑", "转场")), ""),
    ("表现缺席但不要移焦和特写", "FOCUS_003 SHOT_SIZE_007 SHOT_SIZE_008", ""),
]
for q, bad, deps in ban:
    for ideas in (True, False):
        group = s.search(q, limit=12, ideas=ideas)["建议"]
        assert group, q
        for r in group:
            row = s.docs[next(iter(s.ids[r["编号"]]))]
            assert not set(bad.split()).intersection(row["手段"]) and not set(
                deps.split()
            ).intersection(row["依赖"]), (q, row["编号"])
for d in s.docs.values():
    for k in ["原文", "案例"]:
        if d.get(k):
            assert (ROOT / d[k]).is_file(), d["编号"]
    assert not set(d["标签"]).intersection(d["辅助"])
    assert d["执行"]["失效"] and d["执行"]["声画"]
    assert all(k in s.post for k in d["手段"])
assert sum("原案例" in d for d in s.docs.values()) >= 115
n = 0
for r in s.docs.values():
    if not r.get("镜次"):
        continue
    for size in range(1, len(r["镜次"]) + 1):
        for shots in combinations(range(1, len(r["镜次"]) + 1), size):
            code = r["编号"].split("@")[0]
            result = s.segment(code + ":" + ",".join(map(str, shots)))
            assert [int(x["镜次"]) for x in result["取镜"]] == list(shots)
            for tag, groups in r["取段"].items():
                assert (tag in result["可承接"]) == any(all(k in shots for k in g) for g in groups)
            n += 1
for e in ["SEQ_002:3,2", "SEQ_002:0", "SEQ_002:1,1", "SEQ_002:9", "MIX_014:1"]:
    try:
        s.segment(e)
    except ValueError:
        pass
    else:
        raise AssertionError(e)
assert "信息分配=观众领先" not in s.segment("SEQ_002:4")["可承接"]
assert "信息分配=观众领先" in s.segment("SEQ_002:3,4")["可承接"]
times = []
for j in range(100):
    start = time.perf_counter()
    assert found("", "技术=光影|构图", "信息=观众领先", "手段!=缓推", limit=3)
    times.append(1000 * (time.perf_counter() - start))
print(
    json.dumps(
        dict(
            状态="通过",
            模式=s.mode,
            信息顺序题=len(tests),
            反向视线=5,
            禁项题=len(ban) * 2,
            知识条目=len(s.docs),
            镜组=n,
            结构化P95毫秒=round(sorted(times)[94], 3),
        ),
        ensure_ascii=False,
    )
)
