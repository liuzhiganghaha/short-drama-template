"""核实导演状态表、逐镜变化证据及组界承接。"""
import re
from decimal import Decimal
from pathlib import Path

from shot_review import TITLE, placement_errors
from director_cards import spoken, read_cards
from scene_state import check_plan, read_scene, shot_states
from check_handoff import timeline
from copy_scene import BLOCK


def missing(value):
    return not value or re.fullmatch(r"(?:略|同上|照旧|同前|同前镜|参照上文|照剧本|正常|通过|未知|待核|待补|待定|无误|无|不详|待填|[.。…])+",
                                     value.strip())


def paired_evidence(state, evidence):
    """起落必须来自同一对象、同一项目，有变化的镜要核实际发生过的变化。"""
    code, sep, pair = evidence.partition("＝")
    before, arrow, after = pair.partition("→")
    if not sep or not arrow or any(len(v.strip()) < 2 or missing(v) for v in (before, after)):
        return False
    changed = {(obj, field) for _, obj, field, _, _ in state.changes}
    for key, (start, _, _) in state.opening.items():
        if key[0].split(" ")[0] != code or (changed and key not in changed):
            continue
        if before.strip() in start and after.strip() in state.final[key][0]:
            return before.strip() != after.strip() or start == state.final[key][0]
    return False


def transfers(key, state, card, registry):
    """同一交接以同一时点、物件编号绑定交方、接方和物件状态。"""
    exchanges = {}
    for event, obj, field, value, _ in state.changes:
        if field not in {"双手", "接触与持物"}:
            continue
        for code in re.findall(r"\bD\d+|(?<=[\u4e00-\u9fff])D\d+", value):
            if not any(k.startswith(code + " ") for k in registry):
                yield f"{key} {obj}引用未登记物件 {code}"
        for verb, code in re.findall(r"(交出|接稳)(D\d+)", value):
            exchanges.setdefault((event, code), {}).setdefault(verb, []).append(obj)
    if re.search(r"递给|交给|递出", card["画面演变"]) and re.search(
            r"接稳|接过|接住", card["画面演变"]) and not exchanges and shot_is_whole(key):
        yield f"{key} 有物件递接却无状态交接，核对交出与接稳的物件编号"
    for (event, code), people in exchanges.items():
        outgoing, incoming = people.get("交出", []), people.get("接稳", [])
        if len(outgoing) != 1 or len(incoming) != 1 or outgoing == incoming:
            yield f"{key} {event} {code} 必须在同一拍由不同对象交出和接稳"
            continue
        old = outgoing[0].split(" ", 1)[1]
        new = incoming[0].split(" ", 1)[1]
        status = [(o, f, v) for e, o, f, v, _ in state.changes
                  if e == event and o.startswith(code + " ")]
        if not status or not any(new in v or incoming[0].split()[0] in v for _, _, v in status):
            yield f"{key} {event} {code} 物件归属未同步到{new}"
        earlier = {}
        for (o, f), value in state.opening.items():
            if o.startswith(code + " "):
                earlier[f] = value[0]
        for e, o, f, v, _ in state.changes:
            if e == event:
                break
            if o.startswith(code + " "):
                earlier[f] = v
        if not any(old in value or outgoing[0].split()[0] in value for value in earlier.values()):
            yield f"{key} {event} {code} 上一状态没有交方{old}持有的依据"


def shot_is_whole(key):
    return key[-1].isdigit()


def state_errors(source, scene, plan):
    match = re.search(r"(?m)^##\s+场(\d+)", plan)
    if not match or not re.match(r"^# 场" + match[1] + r"｜", source):
        yield "表头场号与导演稿不一致"
    for label in ("采用剧情", "分镜依据", "时间与空间"):
        values = re.findall(r"(?m)^- " + label + r"：[ \t]*(.*)$", source)
        if len(values) != 1 or missing(values[0]):
            yield "缺唯一有效的" + label
    cards = {c["编号"]: c for c in read_cards(BLOCK.sub("", plan))}
    raw = re.split(r"(?m)^## +", source)
    sections = {t.partition("｜")[0]: t for t in raw[2:]}
    registry = {}
    for row in raw[1].splitlines():
        if not row.startswith("|") or row.startswith(("|对象|", "|---")) or re.fullmatch(r"[\s|:-]+", row):
            continue
        obj, field, value, origin = [x.strip() for x in row.strip("|").split("|")]
        code, _, name = obj.partition(" ")
        if not re.fullmatch(r"[A-Z]+[0-9]+", code) or missing(value) or missing(origin):
            yield f"初始 {obj} 的{field}缺具体取值、稳定编号或来源"
        registry.setdefault(obj, set()).add(field)
    names = {obj.split(" ", 1)[1]: obj for obj in registry}
    if len(names) != len(registry):
        yield "同名对象有多个编号，同款物件须分别命名"
    people = set()
    for c in cards.values():
        for name, kind in TITLE.findall(c["第一帧画面"]):
            if "群演" in kind:
                continue
            if "道具" in kind:
                if not any(name in k for k in names):
                    yield f"镜头{c['编号']} 缺道具 {name} 的初始登记"
            else:
                people.add(name)
        people.update(actor for actor, _ in spoken(c["画面演变"]))
    for name in sorted(people):
        if name not in names:
            yield f"初始漏掉画内人物或说话人 {name}"
            continue
        obj = names[name]
        fields = registry[obj]
        if obj.startswith(("D", "C")):
            continue
        for label, aliases in (("位置", {"在场与位置", "姿态", "位置"}), ("视线与表演", {"视线与表演", "视听"}),
                               ("双手", {"双手", "接触与持物"}), ("造型与知情", {"造型与知情"})):
            if not fields.intersection(aliases):
                yield f"初始 {obj} 缺{label}"
    block = re.split(r"(?m)^### 生成组 (\d+[A-Z]+)\b", plan)
    scopes = dict(zip(block[1::2], block[2::2]))
    prev, elapsed = "初始", Decimal(0)
    for group, data in scene.items():
        title, meta, _, changes = data
        part = sections[group]
        if meta["承接"] != prev and missing(meta.get("改承接依据")):
            yield f"{group} 跳过 {prev} 且无换线、跳时依据"
        prev = group
        times = re.search(r"(\d+(?:\.\d+)?)\s*[–—至~-]\s*(\d+(?:\.\d+)?)\s*秒", title)
        end = elapsed + timeline(scopes[group])[-1][1]
        if not times or (Decimal(times[1]), Decimal(times[2])) != (elapsed, end):
            yield f"{group} 正戏时段应为 {elapsed}–{end} 秒，不含站位尾镜"
        elapsed = end
        for label in ("承接", "原文", "原镜", "首帧", "首个变化"):
            if len(re.findall(r"(?m)^- " + label + "：", part)) != 1 or missing(meta[label]):
                yield f"{group} {label}空泛或重复"
        first = meta["原镜"].split("、")[0]
        heads = TITLE.findall(cards[first.rstrip("abcdefghijklmnopqrstuvwxyz")]["第一帧画面"])
        if first[-1] in "bcdefghijklmnopqrstuvwxyz":
            heads = []
        for error in placement_errors(meta["首帧"], heads, opening=True):
            yield f"{group} 表内首帧 {error}"
        registered = set()
        for line in part.splitlines():
            if not line.startswith("|入点|"):
                continue
            _, obj, field, value, origin = [v.strip() for v in line.strip("|").split("|")]
            if (obj, field) in registered or missing(value) or missing(origin):
                yield f"{group} 入点修正重复或无依据 {obj} {field}"
            registered.add((obj, field))
        for shot, state in shot_states(data).items():
            key = f"{group}/{shot}"
            card = cards[shot.rstrip("abcdefghijklmnopqrstuvwxyz")]
            yield from transfers(key, state, card, registry)
            if not state.changes:
                keep = meta.get("保持" + shot, "")
                if missing(keep) or not any(q in card["画面演变"] for q in re.findall("「([^」]{2,})」", keep)):
                    yield f"{key} 未记变化，若确实不变须写保持{shot}及本镜依据"
            last, seen, edits = None, set(), set()
            for event, obj, field, value, origin in state.changes:
                if event != last and event in seen:
                    yield f"{key} 同一时点 {event} 被拆开，按实际先后重排"
                if (event, obj, field) in edits:
                    yield f"{key} {event} 重复覆盖 {obj} 的{field}"
                edits.add((event, obj, field))
                last = event
                seen.add(event)
                if missing(event) or missing(value) or missing(origin):
                    yield f"{key} {obj} {field} 缺可继承的完整状态、时点或来源"
                if not any(q in card[k] for q in re.findall("「([^」]{2,})」", origin)
                           for k in ("画面演变", "声音", "剪辑切点", "第一帧画面", "运镜")):
                    yield f"{key} {event} {obj}的{field} 缺对应原镜短引"


def validate_state(plan, path):
    if not Path(path).is_file():
        raise ValueError("退回重写：缺人物状态表 " + str(path))
    source = Path(path).read_text(encoding="utf-8")
    scene = read_scene(source)
    check_plan(scene, plan)
    problems = list(state_errors(source, scene, plan))
    import space_gate
    cards = {c["编号"]: c for c in read_cards(BLOCK.sub("", plan))}
    problems.extend(space_gate.validate(space_gate.sheet(plan, path), plan, cards, scene))
    if problems:
        raise ValueError("人物状态表退回重写\n" + "\n".join(problems))
    return source, scene
