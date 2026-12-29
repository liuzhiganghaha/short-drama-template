#!/usr/bin/env python3
"""逐场检查可拍剧情和内部排演证据。仅在全部通过后才可发布候选稿。"""

import argparse
import json
import math
import os
import re
import sys
import tempfile
from pathlib import Path

GROUP = re.compile(r"### 第([0-9]{2,})组")
QUOTE = re.compile(r'([^：:“”"\n]+?)[：:]\s*[“"](.+)[”"]')
NUMBER = r"[0-9零〇一两二三四五六七八九十百半]+(?:\.\d+)?"
DURATION = rf"{NUMBER}\s*(?:秒钟?|分钟|[sS](?![a-zA-Z]))"
ESTIMATE = re.compile(
    rf"(?:约|预计|估时|用时|时长|共计|合计|总长|时码|耗时|时限|时轴|总计|建议时长)\s*[约为：: ]*{DURATION}"
    rf"|^\s*[（(【\[]?\s*{DURATION}\s*[）)】\]]?\s*$"
    rf"|{NUMBER}\s*(?:秒|[sS])?\s*[-—–~～至]\s*{DURATION}|\b\d{{1,2}}[:：]\d{{2}}\b"
)
LABEL = re.compile(
    r"^(?:起始画面|开始画面|起幅|起始状态|人物站位|剧情演变|剧情发展|结束画面|结束状态|落幅|组间接点|切点|开头到|后入|接续|分镜|估时|时长|镜头\s*\d+|画面描述|本组时长|校验记录)(?:[：:\s]|$)"
)
SOURCE = re.compile(r"画外|旁白|电话|内心|录音|原声|复听|回放|屏显|字幕|广播")
LIMB = re.compile(r"[左右](?:手(?!边|侧|旁)|臂|脚|腕|肩|腿)")
MOVE = re.compile(
    r"(?:又|立刻|已经|随即|快步|缓缓|慢慢|一把|跟着|便|就)*(?:走到|走向|走进|走出|追到|退到|退回|挪到|绕到|赶到|跑向|跑到|冲向|冲到|冲进|扑向|跌坐|挤进|迈了|上前|退了|走了|离开|跨过)"
)
VAGUE = re.compile(
    r"(?:还|仍|仍然)?(?:站在|坐在|跪在|蹲在|停在|靠近|靠|在)?"
    r"(?:展板|桌子?|柱子|椅子|货架|门|玻璃门|电梯|签到桌|旁边|那里|原地|那边|身后|前面|后面|身旁|原处|[他她]身边)"
    r"(?:那边|旁边?|边上?|附近|前|后|侧)?"
)
# 只匹配静态距离的常见句式。走了几步、追出几步等动作可以留在正文中。
UNCLEAR_DISTANCE = re.compile(
    r"(?:门(?:口|槛)?[内外前后]|身[前后]|[前后]方|"
    r"(?:离|距)[^，。！？、；：\n]{1,14}?(?<![走跑退追迈挪跨赶了出]))"
    r"(?:那|这)?几步(?=开外|以外|之外|远|外|处|的地方|的位置|[，。！？、；]|$)"
    r"|(?:站在|坐在|蹲在|跪在|停在|退到|走到|挪到)几步(?:开外|以外|之外|外|远)"
)
STEPS_ONLY = re.compile(
    rf"(?:往[前后左右])?(?:走|跑|退|追|迈|挪|跨|赶)?[了出]?(?:(?:那|这)?几|{NUMBER})步"
    r"(?:远|处|之外|外|开外)?(?:，?又?停(?:下|住)了?)?"
)


def vague_position(quote):
    location = quote.strip(" \t，。！？；")
    return bool(VAGUE.fullmatch(location) or STEPS_ONLY.fullmatch(location)
                or UNCLEAR_DISTANCE.search(location))


def heading(line):
    return re.sub(
        rf"\s*[｜|，,（(\[]?\s*(?:预计|时长|约|共)?[约为：: ]*{DURATION}[）)\]]?\s*$", "", line
    ).strip()


def speech(line):
    match = QUOTE.fullmatch(line.strip())
    if match:
        who, words = match.groups()
        name = re.split(r"[（(]", who, 1)[0].strip()
        return name, words, tuple(SOURCE.findall(who[len(name) :]))
    return None


def split_opening(body, marker, reject):
    """用正文短引文划界。允许在同一自然段中接着演，不给正文加栏目。"""
    opening = []
    if isinstance(marker, str) and len(marker.strip()) >= 2:
        for i, (no, text, item) in enumerate(body):
            if item:
                break
            left, found, right = text.partition(marker)
            opening.append((no, left + found))
            if found:
                rest = [(n, t) for n, t, _ in body[i + 1 :]]
                if right.strip(" 。！？；，、…"):
                    rest.insert(0, (no, right))
                return opening, rest
    reject("开头到须摘录首次对白前、起始站位写完处的正文短句")
    return [], []


def validate(source, draft, review, start=1):
    issues = []
    expected, actual, groups = [], [], []
    src = [x.strip() for x in source.splitlines() if x.strip()]
    lines = [(i, x.strip()) for i, x in enumerate(draft.splitlines(), 1) if x.strip()]
    if not src:
        issues.append("原稿为空")
    if src and src[0].startswith("#"):
        title = heading(src[0])
        if lines and lines[0][1] == title:
            lines.pop(0)
        else:
            issues.append(f"场头须保留场景信息并去掉估时，应为「{title}」")
    for line in src:
        item = speech(line)
        if item:
            expected.append(item)
        elif re.match(r'^[^：:]{1,32}[：:]\s*[“"]', line):
            issues.append(f"原稿对白无法辨认，请核对原文分行「{line}」")

    # 原对白、屏显和剧情里实际经过的时间不属于生产估时。
    def timings(line):
        return re.findall(DURATION, re.sub(r"\s", "", line))

    original_times = [
        t for line in src if not line.startswith("#") and not speech(line) for t in timings(line)
    ]
    story_times = []
    original_sides = set(LIMB.findall("\n".join(x for x in src if not speech(x))))
    story_sides = set()
    for n, line in lines:
        match = GROUP.fullmatch(line)
        if match:
            key = f"第{start + len(groups):02d}组"
            if line != f"### {key}":
                issues.append(f"行{n} 组号应为{key}")
            groups.append((key, []))
            continue
        if not groups:
            issues.append(f"行{n} 正文须从纯组号标题开始，不显示估时")
            continue
        key, body = groups[-1]
        item = speech(line)
        body.append((n, line, item))
        if item:
            actual.append((key, n, item))
            if not re.fullmatch(r'[^：:”“"]+：“.+”', line):
                issues.append(f"{key} 行{n} 对白用中文冒号、双引号，独立成行")
        else:
            clean = re.sub(r"[\s>*_#\-【】\[\]`]", "", line)
            story_times.extend(timings(line))
            story_sides.update(LIMB.findall(line))
            if (
                line.startswith(("#", "|", ">", "```", "<!--"))
                or LABEL.match(clean)
                or (line not in src and ESTIMATE.search(clean))
            ):
                issues.append(f"{key} 行{n} 去掉估时、栏目或技术标记，保留连续正文")
            if re.search(r'[：:]\s*[“"]', line):
                issues.append(f"{key} 行{n} 疑似对白未独立成行")
    if not groups:
        issues.append("缺少分组正文")
    if original_times != story_times:
        issues.append("核对原戏中的计时、等待与停顿，勿增删或显示制作估时")
    if original_sides - story_sides:
        issues.append("缺少原稿指定的身体部位：" + "、".join(sorted(original_sides - story_sides)))
    for i in range(max(len(expected), len(actual))):
        want = expected[i] if i < len(expected) else None
        key, n, got = actual[i] if i < len(actual) else ("末组", "末", None)
        if want != got:
            issues.append(f"{key} 行{n} 第{i + 1}句说者、原词、标点或声源不符，原稿{want}，候选{got}")
            break
    if not isinstance(review, list) or len(review) != len(groups):
        issues.append("缺少逐组复核证据，须按顺序每组一条")
        return issues

    previous = {}
    previous_prose = []
    previous_body = []
    for (key, body), record in zip(groups, review):

        def reject(message):
            issues.append(f"{key} {message}")

        if not isinstance(record, dict) or not body:
            reject("空组或复核格式错误")
            continue
        prose = [(n, text) for n, text, item in body if not item]
        dialogue = [(n, item) for n, _, item in body if item]
        if not prose:
            reject("缺少可见位置与表演")
        for no, paragraph in prose:
            # 对白另行逐字校验，句内引用的原词也不是站位指令。
            narration = re.sub(r'“[^”]*”|"[^"]*"', " ", paragraph)
            ambiguous = UNCLEAR_DISTANCE.search(narration)
            if ambiguous:
                reject(f"行{no}「{ambiguous[0]}」用模糊步数定位，"
                       "请用固定参照写清左右和前后，保留原戏走动")

        def evidence(value, label, rows=prose):
            if isinstance(value, str) and len(value.strip()) >= 2:
                for no, text in rows:
                    if value in text:
                        return no
            reject(f"{label}缺正文原句依据「{value}」")
            return -1

        duration = record.get("估时")
        if type(duration) not in (int, float) or not math.isfinite(duration) or not 0 < duration <= 15:
            reject("内部估时缺失或超出单组容量，重选切点")
        actors = record.get("人物")
        if not isinstance(actors, dict):
            reject("人物必须逐人登记")
            continue
        if not actors:
            evidence(record.get("空景"), "无人场景")
        contacts = record.get("手物", [])
        if not isinstance(contacts, list) or not all(isinstance(q, str) for q in contacts):
            reject("手物证据须为动作引文列表")
            contacts = []
        for quote in contacts:
            evidence(quote, "手物接触")
        # 同一个部位可在定位、表演或另录的接触动作中核实，不要求重复摘录。
        cited = contacts + [
            q
            for fields in actors.values()
            if isinstance(fields, list)
            for q in fields
            if isinstance(q, str)
        ]
        sides = set(LIMB.findall("\n".join(t for _, t in prose)))
        missing = sides - set(LIMB.findall("\n".join(cited)))
        if missing:
            reject("缺手物或受力证据：" + "、".join(sorted(missing)))
        voices = record.get("画外", {})
        if not isinstance(voices, dict):
            reject("画外须逐人给出声源")
            voices = {}
        for name, quote in voices.items():
            evidence(
                quote, name + "声源", [(n, t.split("：")[0] if item else t) for n, t, item in body]
            )
        tones = record.get("语气", [])
        if not isinstance(tones, list) or len(tones) != len(dialogue):
            reject("须按发声顺序逐句提供语气或复用依据")
            tones = []
        for index, (no, (name, _, _)) in enumerate(dialogue):
            if name not in actors and name not in voices:
                reject(f"行{no} {name}缺站位和表演，画外声须核声源")
            if index < len(tones):
                before = dialogue[index - 1][0] if index else 0
                after = dialogue[index + 1][0] if index + 1 < len(dialogue) else body[-1][0] + 1
                local = [(n, t) for n, t in prose if before < n < after]
                local.append((no, next(t for n, t, _ in body if n == no).split("：")[0][len(name) :]))
                evidence(tones[index], f"行{no} {name}语气", local)
        for name in set(previous) | {s[0] for s in expected}:
            if name not in actors and name not in voices and any(name in t for _, t in prose):
                reject(f"{name}在叙述中出现但未核对，检查沉默者或画外人物")
        jump = record.get("转场")
        opening, rest = split_opening(body, record.get("开头到"), reject)
        later = record.get("后入", {})
        if not isinstance(later, dict):
            reject("后入须逐人摘录首次进场或显露的正文")
            later = {}
        exits = record.get("离场", {})
        if not isinstance(exits, dict):
            reject("离场须逐人指出依据")
            exits = {}
        entry = [(n, t) for n, t in rest if not speech(t)]
        for name, cue in later.items():
            if name not in actors or (not jump and name in previous and name not in exits):
                reject(f"{name}未登记或上组已经在场，不能标作后入")
            if not jump and name in previous and name in exits:
                evidence(exits[name], name + "再次入场前已离开或被遮挡", previous_prose)
            evidence(cue, name + "后入", [(n, t) for n, t in entry if name in t])
        if jump:
            evidence(jump, "转场", opening)
            evidence(jump, "原稿转场", list(enumerate(src, 1)))
        else:
            if previous_body:
                link = record.get("接续")
                if not isinstance(link, list) or len(link) != 3:
                    reject("缺接续证据，须摘录前组结果、本组开头承接和首个新变化")
                else:
                    result, carried, change = link
                    evidence(result, "前组结果", previous_body)
                    evidence(carried, "本组开头承接", opening)
                    evidence(change, "首个新变化", rest[:1])
                    if change in (result, carried):
                        reject("首个新变化与接续状态重复，检查是否重演")
            for name in previous.keys() - actors.keys():
                evidence(exits.get(name), name + "离开现场或被遮挡", previous_prose + prose)
        current = {}
        for name, fields in actors.items():
            if (
                not name.strip()
                or not isinstance(fields, list)
                or len(fields) not in (2, 4)
                or not all(isinstance(f, str) for f in fields)
            ):
                reject(f"{name}须提供位置、表现，移位时另给动作和落点")
                continue
            place, acting = fields[:2]
            initial = entry if name in later else opening
            at = evidence(place, name + "位置", initial)
            evidence(acting, name + "表演")
            mentions = [(n, t) for n, t in (entry if name in later else prose) if name in t]
            if name not in later and (at < 0 or not any(name in t for _, t in opening)):
                reject(f"{name}须在本组开头写明姓名和具体站位")
            if not mentions:
                reject(f"叙述中找不到{name}，请用正文的称呼")
            if at > 0 and mentions and at > mentions[0][0] + 1:
                reject(f"{name}首次出现时就要定位")
            if vague_position(place) or place == acting or name in (place, acting):
                reject(f"{name}地标含混或表演证据与位置混用")
            if not jump and name not in later and name in previous and previous[name] != place:
                reject(f"{name}上组在「{previous[name]}」，本组却从「{place}」开始，核对移位或统一地标")
            current[name] = place
            if len(fields) == 4:
                movement, end = fields[2:]
                motion = evidence(movement, name + "移动")
                evidence(
                    end,
                    name + "落点",
                    [(n, t[t.find(movement) :] if n == motion else t) for n, t in prose if n >= motion],
                )
                if at > motion or movement == end or vague_position(end):
                    reject(f"{name}检查移动先后与具体落点")
                current[name] = end
            elif any(MOVE.match(t.split(name, 1)[1]) for _, t in mentions):
                reject(f"{name}有走位，须核对过程和移动后的落点")
        previous = current
        previous_prose = prose
        previous_body = [(n, t) for n, t, _ in body]
    return issues


def publish(path, data):
    """先写同目录临时文件，再原子创建新路径，绝不替换已有文件。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.link(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("draft", type=Path)
    parser.add_argument("--review", required=True, type=Path)
    parser.add_argument("--start", type=int, default=1)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        if args.start < 1:
            raise ValueError("组号从正整数开始")
        data = args.draft.read_bytes()
        issues = validate(
            args.source.read_text(encoding="utf-8-sig"),
            data.decode("utf-8-sig"),
            json.loads(args.review.read_text(encoding="utf-8-sig")),
            args.start,
        )
        if issues:
            print("打回重写，修正后整场复验：", *issues, sep="\n", file=sys.stderr)
            return 1
        if args.output:
            publish(args.output, data)
    except (OSError, ValueError, OverflowError) as exc:
        print(f"未交付，请检查输入和目标路径：{exc}", file=sys.stderr)
        return 2
    print("可拍剧情校验通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
