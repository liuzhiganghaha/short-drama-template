"""检查显式记录的接戏事实。正文的自然语言、真实画面仍须人工对读。"""
import re
from director_cards import DIALOGUE, NOTE, spoken

TITLE = "### 连续性设计"
COLUMNS = "镜号 时空 可见主体 起幅核对 变化依据 切出保留 发声顺序".split()
ROLES = ("画内", "画外", "心声", "电话", "广播", "旁白", "录音", "电视", "传音", "系统", "齐声")
TRANSITIONS = ("起场", "连续", "省略", "跳时", "换场", "回放", "闪回", "平行", "接回", "梦境")


def values(raw):
    if raw == "无":
        return []
    return [word.strip() for word in raw.split("、")]


def states(raw):
    result = {}
    for item in values(raw):
        key, _, value = (part.strip() for part in item.partition("="))
        if (not re.fullmatch(r"[^.=、]+[.][^.=、]+", key) or not value or "=" in value
                or key in result or value in ("同上", "不变", "待定", "待核")):
            raise ValueError("接点应为不重复的“对象.属性=实值”，请核对 " + item)
        result[key] = value
    return result


def ledger(prefix):
    if prefix.splitlines().count(TITLE) != 1:
        raise ValueError("场头须有一份连续性设计")
    body = prefix.split(TITLE, 1)[1]
    lines = body.strip().splitlines()
    if len(lines) < 3 or lines[0].replace(" ", "") != "|" + "|".join(COLUMNS) + "|":
        raise ValueError("连续性设计须紧接固定七列表头")
    if not re.fullmatch(r"\|(?:[ :]*-{3,}[ :]*\|){7}", lines[1].strip()):
        raise ValueError("连续性设计须有七列分隔行")
    for line in lines[2:]:
        if not line.startswith("|"):
            break
        parts = [v.strip() for v in line.strip().strip("|").split("|")]
        if len(parts) != len(COLUMNS) or not all(parts):
            raise ValueError("连续性设计列数或空值错误 " + line[:35])
        yield parts


def names_in_whitelist(prefix):
    return {code: name.strip() for code, name in re.findall(
        r"(?m)^\|[ \t]*([CRDA]\d{2,})[ \t]*\|([^|\n]+)\|", prefix)}


def voices(row):
    for line in row["画面演变"].splitlines():
        if line.lstrip().startswith(">"):
            (name, _), = spoken(line)
            label = DIALOGUE.fullmatch(line.lstrip()[1:].strip())[1].strip()
            note = re.search(NOTE + "$", label)
            mode = note[0][1:-1] if note else "画内"
            if mode not in ROLES:
                raise ValueError("请把读法移至引文外，发声方式不识别 " + mode)
            yield name, mode


def check_assets(row, used, visible, turns, names):
    showing = values(visible)
    if len(showing) != len(set(showing)):
        raise ValueError("可见主体编号重复")
    for code in showing:
        if code not in names or not code.startswith(("C", "R", "D")) or code not in used:
            raise ValueError(f"可见主体 {code} 不在本镜使用素材或不是画面素材")
    expected = []
    for item in values(turns):
        match = re.fullmatch(r"(A\d{2,})(.+)", item)
        if not match or match[1] not in names or match[1] not in used:
            raise ValueError("发声顺序缺本镜音色或无样本编号 " + item)
        name, mode = names[match[1]], match[2]
        if mode in ("画内", "齐声") and not any(
            s.startswith("R") and names[s] == name for s in showing
        ):
            raise ValueError(name + " 画内发声须有同名可见人物编号")
        expected.append((name, mode))
    if expected != list(voices(row)):
        raise ValueError("发声顺序与原话的姓名、方式或段数不符")
    unused = sorted(code for code in used if not code.startswith("A") and code not in showing)
    if unused:
        print("复核", row["编号"], "未在画框清单列出的参考，请确认局部或空间用途", "、".join(unused))


def audit(prefix, rows, pattern):
    data = list(ledger(prefix))
    if [d[0] for d in data] != [row["编号"] for row in rows]:
        raise ValueError("连续性设计与源镜顺序、数量或镜号不符")
    names = names_in_whitelist(prefix)
    tracks = {}
    last = None
    for row, rec in zip(rows, data):
        key, route, visible, first, trigger, final, turns = rec
        try:
            used = pattern.findall(row["使用素材"])
            if len(used) != len(set(used)):
                raise ValueError("使用素材编号重复")
            check_assets(row, used, visible, turns, names)
            track, _, mode = route.partition("/")
            if not track or mode not in TRANSITIONS:
                raise ValueError("时空须写“线名/转场类型”")
            if mode == "平行" and last == track:
                raise ValueError("平行须标明另一条线，沿同一线请用连续或省略")
            if mode == "起场" and last is not None:
                raise ValueError("只有本场第一镜可用起场")
            if mode == "连续" and track != last:
                raise ValueError("连续镜不能新开时间线，首镜请用起场或注明接入方式")
            if mode == "接回" and track not in tracks and last is not None:
                raise ValueError("接回的线未在本场建立，跨场来源请写在变化依据")
            before, after = states(first), states(final)
            if not before or set(before) != set(after):
                raise ValueError("需至少一项具体事实，起幅和切出须逐项对应")
            memory = tracks.setdefault(track, {})
            if trigger in ("无", "同上", "延续", "不变", "保持", "待核", "待定"):
                raise ValueError("变化依据须写具体动作、持续事实或接回依据")
            if mode in ("连续", "接回", "平行") and memory and not (before.keys() & memory.keys()):
                raise ValueError("未复核本线既有事实，至少接一项仍有效的状态")
            for name, start in before.items():
                if name in memory and memory[name][0] != start:
                    previous, number = memory[name]
                    if mode not in ("省略", "跳时", "换场", "回放", "闪回", "梦境") or name not in trigger:
                        raise ValueError(f"{name} 从镜{number}“{previous}”跳成“{start}”，缺有据变更")
                memory[name] = (after[name], key)
            last = track
        except ValueError as error:
            raise ValueError(f"镜头 {key} {error}") from error

    check_locks(prefix, data, names)


LOCK = "### 接戏硬约束"
LOCK_COLUMNS = "镜段 核对处 必须满足 来源与解除条件".split()


def check_locks(prefix, data, names):
    """以原剧和核准接点独立约束镜段，防止前后一起改错、删键或抢露。"""
    if LOCK not in prefix:
        return
    if prefix.splitlines().count(LOCK) != 1:
        raise ValueError("接戏硬约束标题须独占一行，且每场只用一次")
    lines = prefix.split(LOCK, 1)[1].strip().splitlines()
    if (len(lines) < 3 or lines[0].replace(" ", "") != "|" + "|".join(LOCK_COLUMNS) + "|"
            or not re.fullmatch(r"\|(?:[ :]*-{3,}[ :]*\|){4}", lines[1].strip())):
        raise ValueError("接戏硬约束须紧接固定四列表头、分隔行和数据")
    lookup = {line[0]: i for i, line in enumerate(data)}
    count = 0
    for line in lines[2:]:
        if not line.startswith("|"):
            break
        cells = [x.strip() for x in line.strip().strip("|").split("|")]
        if len(cells) != 4 or not all(cells):
            raise ValueError("接戏硬约束列数或空值错误")
        span, stage, rule, reason = cells
        lo, sep, hi = span.partition("-")
        hi = hi if sep else lo
        if lo not in lookup or hi not in lookup or lookup[lo] > lookup[hi]:
            raise ValueError("约束镜段无效 " + span)
        if stage not in ("起幅", "切出", "两端", "须见", "禁见", "发声"):
            raise ValueError("不支持的约束核对处 " + stage)
        count += 1
        for num, _, visible, start, _, end, turns in data[lookup[lo]:lookup[hi]+1]:
            if stage in ("须见", "禁见"):
                codes = set(values(rule))
                if not codes or any(c not in names or c.startswith("A") for c in codes):
                    raise ValueError("可见性约束须写白名单画面编号 " + rule)
                seen = set(values(visible))
                ok = codes <= seen if stage == "须见" else not codes.intersection(seen)
            elif stage == "发声":
                ok = values(rule) == values(turns)
            else:
                required = states(rule)
                columns = {"起幅": [start], "切出": [end], "两端": [start, end]}[stage]
                ok = required and all(required.items() <= states(raw).items() for raw in columns)
            if not ok:
                raise ValueError(f"镜头 {num} 违反{stage}约束 {rule}，核对 {reason}")
    if not count:
        raise ValueError("接戏硬约束不可空表")
