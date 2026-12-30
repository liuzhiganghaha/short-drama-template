#!/usr/bin/env python3
"""逐场检查可拍剧情和内部排演证据。仅在全部通过后才可发布候选稿。"""

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path

GROUP_TITLE = re.compile(
    r"^(?:#{1,6}\s*)?[*_【\[]*\s*第\s*[0-9零〇一二三四五六七八九十百]+\s*组"
    r"(?:[甲乙丙丁A-Za-z])?(?:$|[\s｜|·:：、（(】\]*_—-])"
)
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


def validate(source, draft, review):
    issues = []
    expected, actual, body = [], [], []
    src = [x.strip() for x in source.splitlines() if x.strip() and not GROUP_TITLE.match(x.strip())]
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
        if GROUP_TITLE.match(line):
            issues.append(f"行{n} 去掉组号，按场连续写正文")
            continue
        item = speech(line)
        body.append((n, line, item))
        if item:
            actual.append((n, item))
            if not re.fullmatch(r'[^：:”“"]+：“.+”', line):
                issues.append(f"行{n} 对白用中文冒号、双引号，独立成行")
        else:
            clean = re.sub(r"[\s>*_#\-【】\[\]`]", "", line)
            story_times.extend(timings(line))
            story_sides.update(LIMB.findall(line))
            if (
                line.startswith(("#", "|", ">", "```", "<!--"))
                or LABEL.match(clean)
                or (line not in src and ESTIMATE.search(clean))
            ):
                issues.append(f"行{n} 去掉估时、栏目或技术标记，保留连续正文")
            if re.search(r'[：:]\s*[“"]', line):
                issues.append(f"行{n} 疑似对白未独立成行")
    if not body:
        issues.append("缺少本场正文")
        return issues
    if original_times != story_times:
        issues.append("核对原戏中的计时、等待与停顿，勿增删或显示制作估时")
    if original_sides - story_sides:
        issues.append("缺少原稿指定的身体部位：" + "、".join(sorted(original_sides - story_sides)))
    for i in range(max(len(expected), len(actual))):
        want = expected[i] if i < len(expected) else None
        n, got = actual[i] if i < len(actual) else ("末", None)
        if want != got:
            issues.append(f"行{n} 第{i + 1}句说者、原词、标点或声源不符，原稿{want}，候选{got}")
            break
    if not isinstance(review, dict):
        issues.append("每场须提供一个复核对象")
        return issues
    if "估时" in review or "接续" in review:
        issues.append("本场复核无需分组估时或组间接续，请移除旧字段")

    reject = issues.append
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

    actors = review.get("人物")
    if not isinstance(actors, dict):
        reject("人物必须逐人登记")
        return issues
    if not actors:
        evidence(review.get("空景"), "无人场景")
    contacts = review.get("手物", [])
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
    voices = review.get("画外", {})
    if not isinstance(voices, dict):
        reject("画外须逐人给出声源")
        voices = {}
    for name, quote in voices.items():
        evidence(
            quote, name + "声源", [(n, t.split("：")[0] if item else t) for n, t, item in body]
        )
    tones = review.get("语气", [])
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
    opening, rest = split_opening(body, review.get("开头到"), reject)
    later = review.get("后入", {})
    if not isinstance(later, dict):
        reject("后入须逐人摘录首次进场或显露的正文")
        later = {}
    entry = [(n, t) for n, t in rest if not speech(t)]
    for name, cue in later.items():
        if name not in actors or any(name in t for _, t in opening):
            reject(f"{name}未登记或开场已经在场，不能标作后入")
        evidence(cue, name + "后入", [(n, t) for n, t in entry if name in t])

    def ordered(quotes, label, rows):
        """按原文查找，允许同一段连续经过多个落点。"""
        offset = 0
        for quote in quotes:
            if not isinstance(quote, str) or len(quote.strip()) < 2:
                reject(f"{label}缺少正文引文")
                return
            pos = rows.find(quote, offset)
            if pos < 0:
                reject(f"{label}引文缺失或顺序不符「{quote}」")
                return
            offset = pos + len(quote)

    narration = "\n".join(t for _, t in prose)
    for field in ("转场", "再入"):
        cues = review.get(field, [])
        if not isinstance(cues, list):
            reject(f"{field}须为引文列表")
            continue
        if field == "转场":
            ordered(cues, "原稿转场", "\n".join(src))
            ordered(cues, "正文转场", narration)
        else:
            for pair in cues:
                if not isinstance(pair, list) or len(pair) != 2:
                    reject("再入须提供离场和返回的引文")
                else:
                    ordered(pair, "离场和返回", narration)

    for name, fields in actors.items():
        if (
            not name.strip()
            or not isinstance(fields, list)
            or len(fields) < 2 or len(fields) % 2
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
            reject(f"{name}须在开场写明姓名和具体站位")
        if not mentions:
            reject(f"叙述中找不到{name}，请用正文的称呼")
        if at > 0 and mentions and at > mentions[0][0] + 1:
            reject(f"{name}首次出现时就要定位")
        if vague_position(place) or place == acting or name in (place, acting):
            reject(f"{name}地标含混或表演证据与位置混用")
        if len(fields) > 2:
            # 移动和落点可位于同一句，落点也可以是移动引文的后半句。
            offset = narration.find(place) if at > 0 else 0
            for movement, end in zip(fields[2::2], fields[3::2]):
                motion = narration.find(movement, offset)
                landing = narration.find(end, max(0, motion))
                if (min(len(movement.strip()), len(end.strip())) < 2 or motion < 0
                        or landing < 0 or movement == end or vague_position(end)):
                    reject(f"{name}检查移动先后与具体落点「{movement}」「{end}」")
                    break
                offset = landing + len(end)
        elif any(MOVE.match(t.split(name, 1)[1]) for _, t in mentions):
            reject(f"{name}有走位，须核对过程和移动后的落点")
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
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        data = args.draft.read_bytes()
        issues = validate(
            args.source.read_text(encoding="utf-8-sig"),
            data.decode("utf-8-sig"),
            json.loads(args.review.read_text(encoding="utf-8-sig")),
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
