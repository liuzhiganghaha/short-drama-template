"""将可拍剧情、逐镜状态和空间表对回同一执行区间。"""
from pathlib import Path
import re

from copy_scene import BLOCK
from group_story import GROUP_TITLE, HEAD, split_block, story_body


def normalized(text):
    return re.sub(r"\s+", "", GROUP_TITLE.sub("", story_body(text) + "\n"))


def blocks(plan):
    for block in BLOCK.findall(plan):
        if HEAD.match(block):
            key, excerpt, execution, _ = split_block(block)
            yield key, excerpt, execution


def source_checks(source, path, plan, states, cards):
    """只消费选段。相邻原文独立核对，不能把下一拍混进当前段。"""
    refs = re.findall(r"(?m)^- 对照原稿：(.+)$", source)
    if len(refs) != 1:
        raise ValueError("在人物状态表写明唯一的对照原稿路径，选段应指向完整采用版")
    original = Path(path).parent / refs[0].strip().strip("`")
    if original.suffix.lower() != ".md" or not original.is_file():
        raise ValueError("缺可拍剧情对照原稿 " + str(original))
    sections = [normalized(part) for part in GROUP_TITLE.split(story_body(original.read_text(encoding="utf-8")) + "\n")]
    full = "".join(sections)
    current = "".join(normalized(excerpt) for _, excerpt, _ in blocks(plan))
    if not current or full.count(current) != 1:
        raise ValueError("本次选段在对照原稿中缺失或不唯一，复查采用版本和范围")
    # 上游组号只限制证据的查找范围，不决定视频切点。
    start = full.find(current)
    end = start + len(current)
    borders = [0]
    for part in sections:
        borders.append(borders[-1] + len(part))
    before = full[max((b for b in borders if b < start), default=0):start]
    after = full[end:min((b for b in borders if b > end), default=len(full))]
    regions = {"前文": before, "本段": current, "后文": after}
    first, last = next(iter(states)), next(reversed(states))
    verified = set()
    for line in source.splitlines():
        if not line.startswith("- 剧情核对｜"):
            continue
        parts = [p.strip() for p in line.split("｜")]
        if len(parts) != 8:
            raise ValueError("剧情核对须写组/镜、起态或落态、对象编号、项目、出处、剧情短引和状态短引")
        _, key, phase, code, field, origin, quote, kept = parts
        if key not in states or phase not in ("起态", "落态"):
            raise ValueError(key + " 剧情核对的执行镜或时点无效")
        if ((origin == "前文" and (key, phase) != (first, "起态"))
                or (origin == "后文" and (key, phase) != (last, "落态"))):
            raise ValueError(key + " 前后文只核选段两端")
        if len(normalized(quote)) < 2 or normalized(quote) not in regions.get(origin, ""):
            raise ValueError(f"{key} {origin}缺原文「{quote}」")
        data = states[key].opening if phase == "起态" else states[key].final
        if len(kept) < 2 or not any(obj.split()[0] == code and f == field and kept in v[0]
                                    for (obj, f), v in data.items()):
            raise ValueError(f"{key} {code}的{field}与剧情不衔接，{phase}缺「{kept}」")
        verified.add((key, phase, origin))
    needed = {(first, "起态", "本段"), (last, "落态", "后文" if after else "本段")}
    if before:
        needed.add((first, "起态", "前文"))
    if needed - verified:
        raise ValueError("剧情核对缺 " + "、".join("/".join(x) for x in sorted(needed - verified)))
    reserved = re.findall(r"(?m)^- 留给后文｜([^｜\n]+)｜([^｜\n]+)$", source)
    if after:
        if len(reserved) != 1:
            raise ValueError("须指定留给后文的原动作和本段剪点")
        future, stop = reserved[0]
        if len(normalized(future)) < 3 or normalized(future) not in after:
            raise ValueError("留给后文的动作没有后文依据")
        card = cards[last.split("/")[1].rstrip("abcdefghijklmnopqrstuvwxyz")]
        if len(stop) < 3 or stop not in card["剪辑切点"]:
            raise ValueError(last + " 剪点没有保留后文要求的状态")
        if normalized(future) not in current and normalized(future) in normalized(card["画面演变"]):
            raise ValueError(last + " 提前表演了下一段的动作")
    elif reserved:
        raise ValueError("对照原稿已到结尾，无法核实留给后文的引文")


def check_groups(plan, scene):
    from scene_state import shot_states
    states = {}
    for key, _, execution in blocks(plan):
        for field in ("现场站位", "表演承接"):
            lines = re.findall(r"(?m)^- " + field + r"｜(.+)$", execution)
            if len(lines) != 1 or len(lines[0].strip(" 。")) < 5:
                raise ValueError(key + " 缺唯一的" + field + "，须按本组真实入点推演")
        states.update({key + "/" + n: state for n, state in shot_states(scene[key]).items()})
    return states


def load_context(plan, path, key):
    """出词时单组读取，直接使用两张现有表，不把后文动作送入模型。"""
    from state_gate import validate_state
    from scene_state import shot_states
    from space_gate import sheet, table
    scene_num = re.search(r"(?m)^##\s+场(\d+)", plan)[1]
    state_path = Path(path).with_name(f"场{scene_num}_人物状态表.md")
    _, scene = validate_state(plan, state_path)
    space = sheet(plan, state_path)
    landmarks = {code: name for code, name, _ in table(space, "实景地标", "编号|地标|固定关系")}
    rows = table(space, "逐镜投影", "镜号|机位短引|视向|场景图|可见地标|纵深|机后|适配|执行边界")
    by_shot = {row[0]: row for row in rows}
    from director_cards import read_cards
    cards = {c["编号"]: c for c in read_cards(BLOCK.sub("", plan))}
    appearing = set()
    for n in shot_states(scene[key]):
        appearing.update(cards[n.rstrip("abcdefghijklmnopqrstuvwxyz")]["入画主体"].split("、"))
    lines = ["### 接戏依据（仅供核对，按画框取用）"]
    # 只展开一次本组涉及人物的实际起态，含入点修正和从前组继承的状态。
    for (obj, field), (value, _, _) in scene[key][2].items():
        if obj.partition(" ")[2] in appearing and field in ("在场与位置", "位置", "姿态", "视线与表演", "视听", "双手", "接触与持物"):
            lines.append(f"- 组初 {obj} {field}　{value}")
    for shot, state in shot_states(scene[key]).items():
        _, _, view, _, visible, _, rear, _, limit = by_shot[shot]
        seen = "、".join(landmarks.get(i, "无") for i in visible.split("、"))
        viewable = "地标均在画外" if visible == "无" else f"可见{seen}"
        behind = f"。{landmarks[rear]}在机后" if rear != "无" else ""
        lines.append(f"- {key}/{shot} {view}。{viewable}{behind}。{limit}")
        for event, obj, field, value, _ in state.changes:
            if field in ("视线与表演", "视听", "在场与位置", "姿态", "双手", "接触与持物", "环境"):
                lines.append(f"  - {event} {obj} {field} → {value}")
    return "\n".join(lines)


def prompt_proofs(header, shots, scene_text, key):
    """每段用两条正文短引验收空间与表演，证据不进入模型。"""
    from check_handoff import timeline
    execution = next(body for group, _, body in blocks(scene_text) if group == key)
    expected = [row["源镜号"] for _, _, row in timeline(execution)]
    proofs = re.findall(r"(?m)^- 接戏核对 ([0-9]+[a-z]?)｜([^｜\n]+)｜([^｜\n]+)$", header)
    if [n for n, _, _ in proofs] != expected:
        raise ValueError(key + " 须按执行镜顺序在复制区外核对背景与表演")
    for index, (shot, space, acting) in enumerate(proofs, 1):
        body = re.sub(r"<d>.*?</d>", "", shots.get(index, ""), flags=re.S)
        if space == acting or any(len(q.strip()) < 4 or q not in body for q in (space, acting)):
            raise ValueError(f"{key}/{shot} 缺对应 Shot 的背景或表演短引，核对站位和情绪是否漏译")
