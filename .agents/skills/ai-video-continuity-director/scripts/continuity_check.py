"""检查原镜、执行时间表和组界。自然语言推断只能触发复核。"""

import re
from collections import defaultdict
from decimal import Decimal

from director_lint import error, warn
from director_cards import CODE, spoken
from check_handoff import table, timeline
from upload_manifest import read
from trace_reentry import TIME_BREAK, frame_people


# 只用明确点名、明确手别和同名物件的证据。画外时间允许动作发生。
GRIP = re.compile(
    r"([左右])手(?:仍|还|紧|轻|牢牢|正|一直|依然|紧紧|仍然)*"
    r"(?:握|攥|拿|抱|提|持|夹)(?:住|着|紧)?([\u4e00-\u9fff]{1,8})(?=[，。；、\n]|$)"
)
TRANSFER = re.compile(r"(?:把|将)([\u4e00-\u9fff]{1,8}?)(?:换到|交到|转到|移到)(?:自己(?:的)?)?([左右])手")
RELEASE = re.compile(r"放下|松开|递给|交给|换手|交接|接过|扔掉|脱手|收起|掉落")


def reentry_risks(cards):
    """按物件保留最近明确的手位。脸部特写和听者对白不能覆盖手位。"""
    frames = [frame_people(c["第一帧画面"]) for c in cards]
    names = set().union(*(f.keys() for f in frames))
    if not names:
        return
    actor = re.compile("|".join(map(re.escape, sorted(names, key=len, reverse=True))))
    known = defaultdict(dict)
    for i, (card, frame) in enumerate(zip(cards, frames)):
        for name, body in frame.items():
            for side, obj in GRIP.findall(body):
                old = known[name].get(obj)
                if old and old[0] < i - 1 and side != old[1]:
                    where = f"镜头{cards[old[0]]['编号']}→{card['编号']}"
                    yield warn("RETURN_HAND", where,
                               f"{name}的{obj}上次明确在{old[1]}手，重现时在{side}手，核对中间换手依据")
                known[name][obj] = i, side
        # 台词中提到某人不代表其入画或发生了动作。
        events = re.sub(r"(?m)^\s*>.*$", "", card["画面演变"]) + "\n" + card["剪辑切点"]
        for line in re.split(r"[。！？；\n]", events):
            matches = list(actor.finditer(line))
            for n, match in enumerate(matches):
                stop = matches[n + 1].start() if n + 1 < len(matches) else len(line)
                action = line[match.end():stop]
                hands = known[match[0]]
                if RELEASE.search(action):
                    for obj in list(hands):
                        if obj in action or "换手" in action:
                            del hands[obj]
                for side, obj in GRIP.findall(action):
                    hands[obj] = i, side
                for obj, side in TRANSFER.findall(action):
                    hands[obj] = i, side
        if TIME_BREAK.search(card["剪辑切点"]):
            known.clear()


def state_risks(left, right):
    where = f"镜头{left['编号']}→{right['编号']}"
    cut = left["剪辑切点"]
    if TIME_BREAK.search(cut):
        return
    end = left["画面演变"].split(">")[-1][-160:] + "。" + cut
    for name, frame in frame_people(right["第一帧画面"]).items():
        # 只比较同名角色、明确动作和当前画框，不从未露出的手推断空手。
        fragments = re.findall(re.escape(name) + r"([^。！？\n；]{0,42})", end)
        for action, state in [
            ("俯身", "直立|站直"),
            ("坐下", "站着|站立"),
            ("转身", "尚未转身"),
            ("松手", "仍握紧|仍抓住"),
            ("开口", "尚未开口"),
        ]:
            still = any(
                re.search(
                    r"(?:(?:尚未|还没|未曾|还未|没有|未)" + action + "|" + state + ")",
                    f,
                )
                for f in fragments
            )
            if still and re.search(r"(?:已(?:经)?|正|正在|上身|身体)" + action, frame):
                yield warn(
                    "PHASE",
                    where,
                    f"{name}起幅可能已提前{action}，核实落幅、动作经过与时间省略",
                )
        if any(re.search("直立|未俯身", f) for f in fragments) and re.search(
            r"(?:上身|身体)(?:已经|已)?(?:前倾|俯到|俯下)", frame
        ):
            yield warn("PHASE", where, f"{name}前镜仍直立，复核本镜是否跳过俯身")
        for side, other in (("左", "右"), ("右", "左")):
            for hand, thing in GRIP.findall(frame):
                if hand != side:
                    continue
                if any(
                    re.search(other + r"手[^，。]{0,6}" + re.escape(thing), f)
                    for f in fragments
                ):
                    yield warn(
                        "HAND",
                        where,
                        f"{name}的{thing}疑似从{other}手换到{side}手，核实交接过程",
                    )


def dialogue(groups, cards):
    """逐字合回原镜，组内说话人编号独立重算。"""
    expected = {
        c["编号"]: [(name, ch) for name, line in spoken(c["画面演变"]) for ch in line]
        for c in cards
    }
    offsets = defaultdict(int)
    voices = {}
    for group, scope, rows in groups:
        speakers = {}
        sounds = {}
        for name, sid, asset, path in re.findall(
            r"音色核对｜([^｜\n]+)｜(S\d+)｜([^｜\n]+)｜`([^`\n]+)`", scope
        ):
            if sid in sounds:
                yield error("VOICE", group, f"{sid} 音色核对重复")
            sounds[sid] = name
            if name in voices and voices[name] != (asset, path):
                yield warn(
                    "VOICE", group, f"{name}音色文件或编号改变，核实版本或变声点"
                )
            voices[name] = (asset, path)
        records = {}
        for line in re.findall(r"(?m)^[ \t*-]*对白核对[^\n]*", scope):
            match = re.fullmatch(
                r".*?对白核对\s*\[Shot (\d+)\]\s*[：:]\s*((?:\(S\d+\)\s*「[^」]+」\s*)+)",
                line,
            )
            if not match or not 1 <= int(match[1]) <= len(rows):
                yield error("DIALOGUE", group, "核对行格式或组内镜号错误")
                continue
            sn = int(match[1])
            if sn in records:
                yield error("DIALOGUE", group, f"Shot {sn} 同镜多句须合并成一行")
            records[sn] = re.findall(r"\((S\d+)\)\s*「([^」]+)」", match[2])
        for sn, (_, _, row) in enumerate(rows, 1):
            key = row["源镜号"].rstrip("abcdefghijklmnopqrstuvwxyz")
            place = f"{group} Shot {sn} 原镜{key}"
            for sid, words in records.get(sn, []):
                start = offsets[key]
                part = expected[key][start : start + len(words)]
                offsets[key] += len(words)
                if "".join(ch for _, ch in part) != words:
                    yield error("WORDS", place, "核对行与原镜原字、标点或断字顺序不符")
                    continue
                actor = part[0][0]
                code = speakers.setdefault(actor, f"S{len(speakers) + 1}")
                if (
                    sid != code
                    or any(who != actor for who, _ in part)
                    or sounds.get(sid, actor) != actor
                ):
                    yield error(
                        "SPEAKER", place, f"核对 {actor} 的发声顺序、编号及音色归属"
                    )
        if sounds.keys() - set(speakers.values()):
            yield error("VOICE", group, "音色核对包含未发声编号")
    for key, chars in expected.items():
        if offsets[key] != len(chars):
            yield error("WORDS", "原镜" + key, "分段核对行未完整覆盖新对白或重复分配")


def continuity(plan, cards, path):
    assets = {
        row["编号"]: row["相对路径或无图描述"].strip("`")
        for row in table(plan, "编号")
        if "相对路径或无图描述" in row
    }
    declared = {c["编号"]: set(CODE.findall(c["使用素材"])) for c in cards}
    overview = {r["组号"]: r for r in table(plan, "组号") if "源镜及区间" in r}
    parts = re.split(r"(?m)^###\s+生成组\s+(\d+[A-Z]+)\b", plan)
    groups = [
        (name, scope, timeline(scope)) for name, scope in zip(parts[1::2], parts[2::2])
    ]
    yield from dialogue(groups, cards)
    ranges = {}
    tails = set()
    for i, (name, scope, rows) in enumerate(groups):
        prev = groups[i - 1][0] if i else None
        if prev:
            edge = prev + " → " + name
            for side, block in (("出点", groups[i - 1][1]), ("入点", scope)):
                if not re.search(
                    side + r"\s*" + prev + r"\s*→\s*" + name + r"｜\S", block
                ):
                    yield warn(
                        "EDGE",
                        edge,
                        f"缺少明确{side}，核对正戏末拍、起态、首个变化和声音",
                    )
        mode = re.search(r"(?m)^- 生成模式[：:]\s*(Ref2VA|I2VA|FL2VA)\b", scope)
        if not mode:
            yield error("MODE", name, "缺少有效生成模式")
        inbound = re.search(r"入向尾帧开关[：:]([^\n]+)", scope)
        if not inbound or not re.search(
            r"出向(?:不挂|挂\s*3\s*秒)(?:站位)?尾镜", scope
        ):
            yield error("SWITCH", name, "缺少入向或出向声明")
        if re.search(r"出向挂\s*3\s*秒(?:站位)?尾镜", scope):
            tails.add(name)
            if mode and mode[1] != "Ref2VA":
                yield error("TAIL", name, "关键帧模式不可追加站位尾镜")
        uploads = read(scope)
        if not uploads:
            yield error("ASSET", name, "缺少本组完整上传表")
        ids = {
            k
            for _, codes, _, _, _ in uploads
            for k in codes.split("、")
            if CODE.fullmatch(k)
        }
        if assets:
            for k in sorted(ids - assets.keys()):
                yield error("ASSET", name, "上传编号不在本场白名单 " + k)
            for _, _, item in rows:
                key = item["源镜号"]
                # 跨组子段只需要当前段的素材。勘景和纯文字参考无需上传。
                if key not in declared:
                    continue
                for k in sorted(declared[key] - ids):
                    if k in assets and not assets[k].startswith("无图"):
                        yield warn(
                            "ASSET",
                            f"镜头{key}",
                            f"{name} 未上传 {k}，核对是否仅勘景或已有关键帧覆盖",
                        )
        row = overview[name]
        if mode and mode[1] == "Ref2VA" and inbound:
            a_on = bool(re.search("剧情尾帧|白描|双帧并存", inbound[1]))
            b_on = bool(re.search("全景尾帧|双帧并存", inbound[1]))
            for slot, on in (("A", a_on), ("B", b_on)):
                value = row.get(f"入向 {slot} 来源及版本")
                if value and (value != "无") != on:
                    yield error("SWITCH", name, f"总览与入向 {slot} 开关不一致")
            if a_on and not re.search(r"A链\s*=\s*(?:0→1|1→2|2→0)", inbound[1]):
                yield warn("CHAIN", name, "核对本次接续轮次及原图或白描")
            if a_on and prev and not rows[0][2]["源镜号"][-1].islower():
                yield warn("CHAIN", name, "独立原镜使用剧情首帧，核对是否确为同镜续拍")
        declared = row.get("出向站位尾镜", "")
        if declared and (declared != "无") != (name in tails):
            yield warn("TAIL", name, "复核总览和组内的站位尾镜声明")
        ready = row.get("出词状态") == "就绪"
        for k in (
            "入向 A 来源及版本",
            "入向 B 来源及版本",
            "其他实际接戏依赖",
            "出词状态",
            "交付状态",
        ):
            if not row.get(k):
                yield error("STATUS", name, "总览缺少 " + k)
        if ready and any(
            re.search("待核|待截|未核|待确认|作废", v)
            for k, v in row.items()
            if k.startswith(("入向", "其他实际"))
        ):
            yield error("READY", name, "依赖未核却标就绪")
        for _, _, rel, _, origin in uploads:
            if ready and (
                re.search("待核|待截|未核|待确认|作废", origin)
                or not (path.parent / rel).is_file()
                or not (path.parent / rel).stat().st_size
            ):
                yield error("READY", name, "就绪组缺少已核素材 " + rel)
            frame = re.search(
                r"(?:^|/)(\d+[A-Z]+)_(剧情尾帧(?:白描)?|全景尾帧)\.png$", rel
            )
            if not frame:
                continue
            source, role = frame.groups()
            if (
                role.startswith("剧情")
                and source != prev
                and (prev or source in overview)
            ):
                yield error("FRAME", name, "剧情帧未取紧邻前组 " + source)
            if (
                role == "全景尾帧"
                and source in overview
                and (source == name or source not in tails)
            ):
                yield error("FRAME", name, "站位来源未在前组建立 " + source)
            key = "入向 B 来源及版本" if role == "全景尾帧" else "入向 A 来源及版本"
            if source not in row.get(key, ""):
                yield error("FRAME", name, "帧来源与总览不符 " + source)
        for start, end, item in rows:
            key = item["源镜号"]
            if not key[-1].islower():
                continue
            detail = item["执行说明"]
            span = re.search(
                r"原镜\s*(\d+(?:\.\d+)?)\s*[–—至~-]\s*(\d+(?:\.\d+)?)\s*秒", detail
            )
            if span:
                a, b = map(Decimal, span.groups())
                if a != ranges.get(key[:-1], 0) or b <= a:
                    yield error("SPAN", name + " " + key, "原镜覆盖跳空、重叠或倒序")
                if b - a != end - start:
                    yield warn(
                        "RETIME",
                        name + " " + key,
                        "覆盖时长与执行时长不同，核对调时依据",
                    )
                ranges[key[:-1]] = b
            else:
                yield warn(
                    "SPAN", name + " " + key, "请核对原镜覆盖区间，建议写原镜 0–12秒"
                )
            if key[-1] != "a" and start == 0 and mode and mode[1] == "Ref2VA":
                if not inbound or not re.search("剧情尾帧|白描|双帧并存", inbound[1]):
                    yield error("CHAIN", name, "同镜续段缺少剧情原图或白描")
    for card in cards:
        covered = ranges.get(card["编号"])
        if covered is not None and covered != Decimal(
            card["自然预估时长"].removesuffix("秒")
        ):
            yield warn(
                "SPAN", "原镜" + card["编号"], "核对拆段末端与原镜时长、调时或剪取范围"
            )
