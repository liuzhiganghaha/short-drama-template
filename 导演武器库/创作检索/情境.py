"""从可观察行为与空间找参考。人物身份不推导动机，分配信息和现场条件仍由原检索核对。"""

import re
from 索引 import rows


def table(file, key):
    out = {}
    for row in rows(file + ".tsv"):
        name = row[key]
        if name in out or not all(row.values()):
            raise ValueError(file + " 重复或缺项 " + name)
        if "原文线索" in row:
            row["匹配"] = re.compile(row["原文线索"])
        out[name] = row
    return out


SPACE = table("空间拍法", "布局")
ACTION = table("戏剧动作", "方式")
RELATION = table("关系判断", "状态")
# 仅排除需要演员实质换位的用法。原位不等于相机也不能移动。
STILL = {"MIX_058@逼近压迫", "MIX_058@爆发断电", "SEQ_032", "SEQ_017", "SEQ_049",
         "MIX_011", "MIX_017@默认", "MIX_017@侧面起身", "SEQ_043", "USE_036"}
SEATED = {"并排同向", "座位受限", "相对而坐", "前后分层"}
DIALOGUE = re.compile("对话|谈话|聊天|交谈|争执|争吵|吵架|斗嘴|拌嘴|质问|追问|问道|答道|说话|[：:]“")
NEGATED = re.compile(r"(?:没有|并未|并非|不再|不要|禁止|避免|不许|不能|不是|未能|无需|不想|没|别|不)(?:在|让|去|再|发生|出现)?$")


def check_refs(ids):
    for row in [*SPACE.values(), *ACTION.values()]:
        for key in row["参考"].split():
            if key not in ids:
                raise ValueError("情境表引用不存在 " + key)


def matched(rx, text):
    return any(not NEGATED.search(text[max(0, m.start()-6):m.start()]) for m in rx.finditer(text))


def analyze(raw, beat=None):
    beat = beat or {}
    space = beat.get("空间", {})
    drama = beat.get("戏剧动作", {})
    text = "。".join([space.get("类型", ""), space.get("位置关系", ""), *space.get("特征", []), raw])
    layouts = space.get("布局") or [k for k, v in SPACE.items() if matched(v["匹配"], text)][:2]
    if not space.get("布局") and "单人原位" in layouts and re.search("独自.{0,4}(走|跑|离开)", raw):
        layouts.remove("单人原位")
    mode = drama.get("方式") or [k for k, v in ACTION.items() if matched(v["匹配"], raw)][:3]
    state = drama.get("关系状态")
    fixed = space.get("活动范围") == "原位受限"
    if not space.get("活动范围") and "座位受限" in layouts:
        fixed = not re.search("下车|上车|离座|起身|走出|走向|车外|换座|站起|离开座位", raw)
    dialogue = matched(DIALOGUE, raw) or bool(set(mode) & {
        "试探回应", "回避回答", "争夺话权", "拒绝回应", "抓住漏洞反击"})
    return dict(布局=layouts, 方式=mode, 状态=state, 原位=fixed, 对话=dialogue,
                指定方式=bool(drama.get("方式")), 指定布局=bool(space.get("布局")))


def guide(ctx):
    lines = []
    for k in ctx["布局"]:
        row = SPACE[k]
        lines.append(k + " · " + row["观察"] + row["核对"])
    if ctx["状态"]:
        k = ctx["状态"]
        lines.append(k + " · " + RELATION[k]["观察"] + RELATION[k]["反例"])
    for k in ctx["方式"]:
        lines.append(k + " · " + ACTION[k]["判断"])
    if ctx["原位"]:
        lines.append("按原位受限筛选，若中途起身或换位，请分拍重查。")
    return lines


def incompatible(ctx):
    blocked = set()
    if ctx["原位"]:
        blocked.update(STILL)
    if "并排同向" in ctx["布局"]:
        blocked.add("MIX_058@默认")
    if "座位受限" in ctx["布局"] and ctx["原位"]:
        blocked.update(["MIX_058@冷热对撞", "MIX_058@逼近压迫"])
    return blocked


def references(ctx):
    # 同一分支只取最强的一条理由，防止堆叠相近标签压过确切的原文动作。
    for name in ctx["布局"]:
        for key in SPACE[name]["参考"].split():
            yield key, 22 if ctx["指定布局"] else 9, "空间布局 · " + name
    for name in ctx["方式"]:
        for n, key in enumerate(ACTION[name]["参考"].split()):
            yield key, (90 if ctx["指定方式"] else 48) - 9*n, "戏剧动作 · " + name
    if "单人原位" in ctx["布局"] and not ctx["方式"] and not ctx["对话"]:
        yield "USE_038", 90, "单人原位，先看原有行动"
    if ctx["对话"] and ("座位受限" in ctx["布局"] or ctx["原位"] and SEATED.intersection(ctx["布局"])):
        yield "USE_030", 64 if ctx["方式"] else 175, "座位受限，保留接话机会"
