"""导演交接验收。按现场地标推算画面方向，按实际事件重放持续状态。"""
from itertools import groupby
from pathlib import Path
import re


def sheet(plan, state_path):
    num = re.search(r"(?m)^##\s+场(\d+)", plan)[1]
    path = Path(state_path).with_name(f"场{num}_场景空间表.md")
    if not path.exists() and "#### 最终原文" not in plan:
        return ""  # 旧版没有分组最终原文的样稿
    if not path.is_file():
        raise ValueError("缺场景空间表 " + str(path))
    text = path.read_text(encoding="utf-8")
    if not text.startswith("# 场" + num + "｜") or "〈" in text:
        raise ValueError("场景空间表场号不符或仍有模板占位")
    return text


def table(text, title, header, allow_empty=False):
    from scene_state import rows
    parts = re.split(r"(?m)^## +", text)
    blocks = [x.partition("\n")[2] for x in parts if x.partition("\n")[0].strip() == title]
    if len(blocks) != 1:
        raise ValueError("场景空间表缺少或重复 " + title)
    data = list(rows(blocks[0], header))
    if (not data and not allow_empty) or len(set(r[0] for r in data)) != len(data):
        raise ValueError(title + " 为空或编号重复")
    return data


def snapshots(scene):
    from scene_state import shot_states
    for group, data in scene.items():
        for shot, state in shot_states(data).items():
            live = {(o.split()[0], f): v[0] for (o, f), v in state.opening.items()}
            yield group + "/" + shot + "起幅", live.copy(), set()
            for event, edits in groupby(state.changes, lambda item: item[0]):
                changed = {(o.split()[0], f): v for _, o, f, v, _ in edits}
                live.update(changed)
                yield shot + "·" + event, live.copy(), set(changed)


def continuity(scene, rules):
    frames = list(snapshots(scene))
    index = {name: i for i, (name, _, _) in enumerate(frames)}
    if len(index) != len(frames):
        raise ValueError("持续状态时点重名，须用唯一执行镜号和事件")
    index.update({"初始": 0, "场末": len(frames)})
    for name, first, last, code, field, required, release in rules:
        if first not in index or last not in index or index[first] >= index[last]:
            yield f"{name} 起止事件缺失或倒序 {first}→{last}"
            continue
        key = code, field
        start, end = index[first], index[last]
        if first != "初始" and key not in frames[start][2]:
            yield f"{name} {first} 未登记建立关系的动作"
        for event, values, _ in frames[start:end]:
            if any(len(q.strip()) < 2 or q.strip() not in values.get(key, "")
                   for q in required.split("＋")):
                yield f"{name} {event} {code} {field} 未保持「{required}」，核查至{last}"
                break
        if last == "场末":
            if release != "延续":
                yield name + " 场末没有解除动作，须明确延续"
        elif (key not in frames[end][2] or len(release) < 2
              or release not in frames[end][1][key]
              or frames[end][1][key] == frames[end-1][1][key]):
            yield f"{name} {last} 缺同一对象同一项目的解除或转态记录"
    seen = set()
    for event, values, _ in frames:
        for (code, field), value in values.items():
            if field not in ("姿态", "在场与位置"):
                continue
            hands = values.get((code, "双手"), "")
            for hand in ("左手", "右手"):
                if (re.search(hand + r"(?:仍|还|一直)?(?:牵|攥|握着|抓着)", value)
                        and re.search(r"双手空|" + hand + r"(?:已)?(?:落空|脱离|松开|空着)", hands)
                        and (code, value) not in seen):
                    seen.add((code, value))
                    yield f"{event} {code} {field}与双手矛盾，检查{hand}接触"


def validate(text, plan, cards, scene):
    if not text:
        return
    from group_story import execution_only
    plan = execution_only(plan)
    locations = table(text, "实景地标", "编号|地标|固定关系")
    ids = {row[0] for row in locations}
    if any(not re.fullmatch(r"L\d+", k) or len(rel) < 4 for k, _, rel in locations):
        raise ValueError("实景地标缺编号或固定关系")
    views = {}
    for key, pos, left, back, right, rear in table(text, "视向", "视向|机位|画左|纵深|画右|机后"):
        fields = [left, back, right, rear]
        known = [f for f in fields if f != "无"]
        if pos not in ids or set(known) - ids or len(set(known)) != len(known):
            yield key + " 视向地标未知或同一地标重复占位"
        views[key] = fields
    for key, (left, back, right, rear) in views.items():
        for other, opposite in views.items():
            if back != "无" and rear != "无" and opposite[1] == rear and opposite[3] == back:
                if opposite[::2] != [right, left]:
                    yield key + " 与 " + other + " 反打左右不一致"
    refs = dict(table(text, "场景图", "素材|视向", allow_empty=True))
    if set(refs) != set(re.findall(r"(?m)^\|(C\d+)\|", plan)) or set(refs.values()) - views.keys():
        yield "场景图与场内白名单不一致或视向缺失"
    expected = {}
    for group, data in scene.items():
        for shot in data[1]["原镜"].split("、"):
            card = cards[shot.rstrip("abcdefghijklmnopqrstuvwxyz")]
            expected[shot] = (card["机位与角度"], card["使用素材"])
    parts = re.split(r"(?m)^### 生成组 (\d+[A-Z]+)\b", plan)
    for group, scope in zip(parts[1::2], parts[2::2]):
        for tail in re.findall(r"(?m)^- 出向挂 .*站位尾镜.*$", scope):
            expected[group + "站位"] = (tail, tail)
    shots = table(text, "逐镜投影", "镜号|机位短引|视向|场景图|可见地标|纵深|机后|适配|执行边界")
    if set(s[0] for s in shots) != expected.keys():
        yield "逐镜投影漏镜或多镜 " + "、".join(sorted(set(s[0] for s in shots) ^ expected.keys()))
    for num, quote, view, pics, visible, depth, rear, fit, limit in shots:
        if num not in expected:
            continue
        camera, materials = expected[num]
        if len(quote) < 4 or quote not in camera:
            yield num + " 机位短引与原镜或站位指令不符"
        assets = re.findall(r"C\d+", materials)
        if pics != ("、".join(assets) or "无") or set(assets) - refs.keys():
            yield num + " 场景图与用图不符"
        if view not in views:
            yield num + " 视向不存在"
            continue
        projected = views[view][:3]
        if [depth, rear] != views[view][1::2]:
            yield num + " 纵深或机后与实景视向不符"
        if visible != "无" and not set(visible.split("、")) <= set(projected) - {"无"}:
            yield num + " 可见范围含机后或非本视向地标"
        if fit == "同向":
            if not assets or any(refs.get(c) != view for c in assets):
                yield num + " 异向图不能当同向底图"
        elif fit == "限用":
            if not assets or not re.search("只取|仅取|仅借|只借", limit) or not re.search("裁|遮|不入|不作|不沿用|不见|不带", limit):
                yield num + " 限用须明确只借什么及排除什么"
        elif fit != "无图" or assets:
            yield num + " 机位无支撑，退回补图、改机位或拆镜"
        if len(limit) < 8:
            yield num + " 缺实拍范围或遮挡依据"
    rules = table(text, "持续状态", "约束|生效|终止|对象|项目|持续短引|终止短引")
    yield from continuity(scene, rules)
