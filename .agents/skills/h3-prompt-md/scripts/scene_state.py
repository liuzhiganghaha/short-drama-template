"""只读展开指定组的全场起态和本组变化。可与 v5 交接稿核对组号、原镜。"""
import argparse
import re
from pathlib import Path
from typing import NamedTuple


class ShotState(NamedTuple):
    opening: dict
    changes: list
    final: dict


def shot_states(group):
    """依执行镜号推进。只接受有依据的事件顺序，不按估计秒数拆分。"""
    title, meta, opening, changes = group
    key = title.partition("｜")[0].strip()
    shots = [s.strip() for s in meta["原镜"].split("、")]
    if len(set(shots)) != len(shots) or not all(re.fullmatch(r"\d{2,}[a-z]?", s) for s in shots):
        raise ValueError(key + " 执行镜号重复或格式不符")
    buckets = {s: [] for s in shots}
    index = 0
    for time, obj, field, value, source in changes:
        match = re.fullmatch(r"(\d{2,}[a-z]?)·(.+)", time)
        if match:
            shot, event = match.groups()
        elif len(shots) == 1:
            shot, event = shots[0], time
        else:
            raise ValueError(f"{key} 多镜组变化「{time}」请标明执行镜号，如 {shots[0]}·转身后")
        if shot not in buckets or shots.index(shot) < index:
            raise ValueError(f"{key} 变化镜号不存在或倒序：{time}")
        index = shots.index(shot)
        buckets[shot].append((event, obj, field, value, source))
    result = {}
    for shot, events in buckets.items():
        final = opening.copy()
        for event, obj, field, value, source in events:
            final[obj, field] = value, f"{key}/{shot} {event}", source
        result[shot] = ShotState(opening, events, final)
        opening = final
    return result


def rows(body, header):
    table = [s.strip() for s in body.splitlines() if s.strip().startswith("|")]
    if len(table) < 2 or table[0].replace(" ", "") != "|" + header + "|":
        raise ValueError("缺少表头 " + header)
    for line in table[2:]:
        parts = [part.strip() for part in line.strip()[1:-1].split("|")]
        if not line.endswith("|") or len(parts) != len(header.split("|")) or not all(parts):
            raise ValueError("表格漏项或列数异常 " + line)
        yield parts


def read_scene(text):
    if "〈" in text:
        raise ValueError("状态表仍有未替换的占位内容")
    chunks = re.split(r"(?m)^## +", text)
    if len(chunks) < 3 or not chunks[1].startswith("初始\n"):
        raise ValueError("需要初始状态和至少一个生成组")
    objects, start = {}, {}
    for obj, field, value, source in rows(chunks[1], "对象|项目|状态|依据"):
        code, _, name = obj.partition(" ")
        if not name or objects.setdefault(code, name) != name or (obj, field) in start:
            raise ValueError("初始编号、名称或项目冲突 " + obj + " " + field)
        start[obj, field] = (value, "初始", source)
    if not start:
        raise ValueError("初始状态为空")
    ends, groups = {"初始": start}, {}
    for chunk in chunks[2:]:
        title, _, body = chunk.partition("\n")
        key = title.partition("｜")[0].strip()
        if not re.fullmatch(r"\d{2}[A-Z]+", key) or key in groups:
            raise ValueError("组号格式错误或重复 " + key)
        meta = dict(re.findall(r"(?m)^- ([^：\n]+)：[ \t]*(.+)$", body))
        for field in ("承接", "原文", "原镜", "首帧", "首个变化"):
            if not meta.get(field, "").strip():
                raise ValueError(f"{key} 缺少{field}")
        parent = meta["承接"].strip()
        if parent not in ends:
            raise ValueError(f"{key} 必须承接初始或前面已定义的组，当前为 {parent}")
        opening, changes = ends[parent].copy(), []
        for time, obj, field, value, source in rows(body, "时点|对象|项目|状态|依据"):
            if (obj, field) not in start:
                raise ValueError(f"{key} 初始表未定义 {obj} 的{field}")
            if time == "入点":
                if changes:
                    raise ValueError(key + " 入点修正须在所有组内变化之前")
                opening[obj, field] = value, key + " 入点", source
            else:
                changes.append((time, obj, field, value, source))
        final = opening.copy()
        for time, obj, field, value, source in changes:
            final[obj, field] = value, key + " " + time, source
        ends[key] = final
        groups[key] = (title, meta, opening, changes)
    return groups


def check_plan(groups, plan):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ai-video-continuity-director/scripts"))
    from check_handoff import timeline

    parts = re.split(r"(?m)^###\s+生成组\s+(\d+[A-Z]+)\b", plan)
    if parts[1::2] != list(groups):
        raise ValueError("状态表与场稿的组号或顺序不一致")
    for key, scope in zip(parts[1::2], parts[2::2]):
        actual = [row["源镜号"] for _, _, row in timeline(scope)]
        expected = [s.strip() for s in groups[key][1]["原镜"].split("、")]
        if actual != expected:
            raise ValueError(f"{key} 原镜与执行时间表不一致，请核对分组版本")


def render(group, shot=None, after=None):
    title, meta, opening, changes = group
    if shot:
        states = shot_states(group)
        if shot not in states:
            raise ValueError("本组没有执行镜号 " + shot)
        opening, changes, _ = states[shot]
        title += "｜执行镜 " + shot
        meta = {k: v for k, v in meta.items() if k not in ("首帧", "首个变化")}
        if shot == next(iter(states)):
            meta.update({k: group[1][k] for k in ("首帧", "首个变化")})
        else:
            meta["取景"] = "按本执行镜原文核对，不能沿用组首构图。"
    if after is not None:
        if not shot:
            raise ValueError("--after 须与 --shot 同用")
        hits = [i for i, row in enumerate(changes) if row[0] == after]
        if not hits or hits[-1] - hits[0] + 1 != len(hits):
            raise ValueError("请指定本镜唯一一处连续出现的时点：" + after)
        opening = opening.copy()
        for event, obj, field, value, source in changes[:hits[-1]+1]:
            opening[obj, field] = value, f"{shot} {event}", source
        changes = changes[hits[-1]+1:]
        meta.pop("首帧", None)
        meta.pop("首个变化", None)
        meta["核对时点"] = f"已计入「{after}」的变化，按此刻的取景核对已露出的部分"
    yield "## " + title
    for label, value in meta.items():
        yield f"- {label}：{value}"
    yield "\n### " + ("当前" if after is not None else "起始") + "状态（含画外）\n"
    yield "|对象|项目|状态|最近更新|依据|\n|---|---|---|---|---|"
    for (obj, field), (value, origin, source) in opening.items():
        yield f"|{obj}|{field}|{value}|{origin}|{source}|"
    yield "\n### " + ("镜内" if shot else "组内") + "后续变化\n"
    for time, obj, field, value, source in changes:
        yield f"- {time}｜{obj}｜{field}｜{value}｜{source}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    parser.add_argument("--group", type=str.upper)
    parser.add_argument("--shot", type=str.lower, help="展开组内指定执行镜号的起态及变化，如 02 或 05b")
    parser.add_argument("--after", help="核对本镜指定时点之后的状态，填时点中间隔号后的文字")
    parser.add_argument("--plan", type=Path)
    args = parser.parse_args()
    try:
        groups = read_scene(args.state.read_text(encoding="utf-8"))
        if args.plan:
            check_plan(groups, args.plan.read_text(encoding="utf-8"))
            for group in groups.values():
                shot_states(group)
        if args.after is not None and not args.shot:
            raise ValueError("--after 须与 --shot 同用")
        if args.shot and not args.group:
            raise ValueError("--shot 须与 --group 同用")
        if args.group:
            if args.group not in groups:
                raise ValueError("状态表中找不到 " + args.group)
            print("\n".join(render(groups[args.group], args.shot, args.after)))
        else:
            print(f"状态表格式及继承关系通过，共 {len(groups)} 组。" +
                  ("组号与原镜匹配。" if args.plan else "未核交接稿。"))
    except (ValueError, OSError, ImportError, KeyError, ArithmeticError) as exc:
        parser.error(str(exc))
