"""读取一场纵向导演卡。原话仅在画面演变中按顺序登记。"""
import re

MARK = re.compile(r"<!--\s*director-plan:\s*v[456]\s*-->", re.I)
TITLE = re.compile(r"^### 镜头[ \t　]+(\d{2,})[ \t　]+(.+)$", re.M)
SECTIONS = ["第一帧画面", "画面演变", "摄影与灯光", "声音", "剪辑切点"]
CAMERA = ["景别", "机位与角度", "构图与焦点", "光影", "运镜"]
DIALOGUE = re.compile(r"^>\s*([^：:\s]+?)(?:（画外）)?[：:](.+)$")
CODE = re.compile(r"(?<![A-Za-z0-9])[A-Z]\d{2,}(?![A-Za-z0-9])")


V6 = re.compile(r"<!--\s*director-plan:\s*v6\s*-->", re.I)
STRUCTURED = re.compile(r"<!--\s*director-plan:\s*v[56]\s*-->", re.I)
PERSON = ("造型与站位", "动作与持物", "情绪与表情")
BLOCKS = {
    "人物": PERSON,
    "面部特写": PERSON,
    "局部": ("局部位置", "动作与接触"),
    "道具": ("位置与外观", "状态与接触"),
    "群演": ("位置与动势",),
}


def check_frame(frame, number):
    lines = [line.strip() for line in frame.splitlines() if line.strip()]
    prefix = f"镜头 {number} 第一帧"

    def field(line, key, subject=""):
        label = ("- " if subject else "") + f"**{key}：**"
        value = line[len(label):].strip()
        if not line.startswith(label) or value.strip("…。. ") in {
            "", "同上", "同前镜", "略", "正常", "无", "不适用", "待补", "待填", "xxx"
        }:
            raise ValueError(f"{prefix}{subject}缺少或未按格式填写{key}")
        return value

    overview = field(lines[0] if lines else "", "整体画面")
    field(lines[-1], "环境与光影")
    if len(lines) == 2 and "空镜" not in overview:
        raise ValueError(f"{prefix}缺少主体，空镜请在整体画面中注明")
    i = 1
    while i < len(lines) - 1:
        title = re.fullmatch(r"\*\*([^*（）]+)（(画[左中右][^，（）]*)(?:，([^（）]+))?）\*\*", lines[i])
        if not title or not title[1].strip():
            raise ValueError(f"{prefix}请按 **姓名（画左/画中/画右）** 标明主体和位置，检查重复字段")
        name, _, kind = title.groups()
        kind = kind or "人物"
        if kind not in BLOCKS:
            raise ValueError(f"{prefix}{name}未知主体类型 {kind}")
        i += 1
        for key in BLOCKS[kind]:
            if kind == "面部特写" and key == "动作与持物" and not lines[i].startswith("- **动作与持物"):
                continue
            field(lines[i], key, name)
            i += 1


def spoken(text):
    result = []
    for line in text.splitlines():
        if line.lstrip().startswith(">"):
            match = DIALOGUE.fullmatch(line.strip())
            if not match or not match[2].strip():
                raise ValueError("对白须写作 > 姓名：原话 或 > 姓名（画外）：原话")
            result.append((match[1], match[2].strip()))
    return result


def visible_people(card):
    """按本镜画内动作查人，剔除对白，避免把夏宁爸爸的动作算给夏宁。"""
    if "入画主体" not in card:
        from trace_reentry import frame_people
        return frame_people(card["第一帧画面"])
    names = card["入画主体"].split("、")
    if names == ["空镜"]:
        return {}
    actor = re.compile("|".join(map(re.escape, sorted(names, key=len, reverse=True))))
    evidence = dict.fromkeys(names, "")
    for line in re.sub(r"(?m)^\s*>.*$", "", card["画面演变"]).splitlines():
        for clause in re.split(r"[。！？；]", line):
            for match in actor.finditer(clause):
                if clause.strip() != match[0]:
                    evidence[match[0]] += clause + "。"
    return evidence


def read_cards(scene):
    scene = re.sub(r"(?ms)^`{3}[^\n]*\n.*?^`{3}[^\n]*", "", scene)
    grouped = bool(V6.search(scene))
    structured = bool(STRUCTURED.search(scene))
    sections = SECTIONS[1:] if grouped else SECTIONS
    if grouped and re.search(r"(?m)^[ \t#*\-]*(?:[一二三四五]、)?(?:第一帧画面|首帧|起幅画面|整体画面|切镜构图|场首｜|环境与光影|造型与站位)", scene):
        raise ValueError("制作原镜禁止逐镜首帧，第一帧画面只写在生成组内")
    titles = list(TITLE.finditer(scene))
    if not titles or len(titles) != len(re.findall(r"^### 镜头", scene, re.M)):
        raise ValueError("请使用 ### 镜头 01　镜名")
    if re.search(r"^\|\s*编号\s*\|\s*自然预估时长", scene, re.M):
        raise ValueError("同场不能混用 v3 表格和纵向卡片")
    intro = scene[:titles[0].start()]
    whitelist = re.search(r"(?ms)^### [^\n]*资产白名单[^\n]*\n(.*?)(?=^#|\Z)", intro)
    if not whitelist:
        raise ValueError("缺少场内资产白名单")
    defined = re.findall(r"(?m)^\s*(?:-\s*|\|\s*)?\**([A-Z]\d{2,})\b", whitelist[1])
    if len(set(defined)) != len(defined):
        raise ValueError("资产白名单编号重复")
    for index, title in enumerate(titles):
        number = title[1]
        if number != f"{index+1:02d}" or not title[2].strip():
            raise ValueError(f"镜头 {number} 镜号应从 01 连续递增，镜名不能为空")
        end = titles[index+1].start() if index+1 < len(titles) else len(scene)
        body = re.sub(r'(?m)^(?:---|<a id="shot\d+"></a>)\s*$', '', scene[title.end():end])
        parts = re.split(r"(?m)^####[ \t]+([^\n]+)", body)
        if [v.strip() for v in parts[1::2]] != [a+"、"+b for a,b in zip("一二三四五", sections)]:
            raise ValueError(f"镜头 {number} 正文必须依次为{len(sections)}节，原话和演法写在画面演变中")
        roster = None
        if grouped:
            parts[0], sep, roster = parts[0].partition("**入画主体**")
            if not sep or not re.fullmatch(r"[^\s*，。｜、]+(?:、[^\s*，。｜、]+)*", roster.strip()):
                raise ValueError(f"镜头 {number} 入画主体只列名称，以、分隔")
        meta = re.fullmatch(r"\s*\*\*自然预估时长\*\*\s*约?(\d+(?:\.\d+)?)\s*秒\s+\*\*使用素材\*\*\s*(.+?)\s*", parts[0])
        if not meta or float(meta[1]) <= 0:
            raise ValueError(f"镜头 {number} 缺少正数秒时长或使用素材")
        ids = set(CODE.findall(meta[2]))
        if meta[2] != "无" and (not ids or ids.difference(defined)):
            raise ValueError(f"镜头 {number} 素材编号不在白名单或格式异常 {sorted(ids.difference(defined))}")
        row = dict(zip(sections, (p.strip() for p in parts[2::2])))
        if grouped:
            row["入画主体"] = roster.strip()
            for actor, action in visible_people(row).items():
                if not action:
                    raise ValueError(f"镜头 {number} 缺{actor}的画内动作或可见延续")
        elif structured:
            check_frame(row["第一帧画面"], number)
        camera = re.split(r"(?m)^- \*\*([^*\n]+)\*\*", row.pop("摄影与灯光"))
        if camera[0].strip() or camera[1::2] != CAMERA:
            raise ValueError(f"镜头 {number} 摄影与灯光必须依次包含 {'、'.join(CAMERA)}")
        row.update(zip(CAMERA,(p.strip() for p in camera[2::2])))
        for key, value in row.items():
            if not value or value in {"同上","同前镜","待补","略","…"}:
                raise ValueError(f"镜头 {number} 缺少{key}")
            if key != "画面演变" and re.search(r"(?m)^\s*>", value):
                raise ValueError(f"镜头 {number} 原话只能写入画面演变")
        try:
            spoken(row["画面演变"])
        except ValueError as exc:
            raise ValueError(f"镜头 {number} {exc}") from exc
        if not re.sub(r"(?m)^\s*>.*$", "", row["画面演变"]).strip():
            raise ValueError(f"镜头 {number} 画面演变不能只有对白")
        row.update(编号=number, 自然预估时长=meta[1]+"秒", 使用素材=meta[2])
        yield row


def sequence(items):
    return [(actor, c) for actor, line in items for c in line if not c.isspace()]


def dialogue_errors(scene_texts, script):
    """仅核姓名冒号式的原稿，允许跨镜拆句，按每个字的发声者和顺序对照。"""
    expected = []
    for line in script.splitlines():
        match = re.fullmatch(r"([^\s：:【】△#]{1,16}?)(?:（[^）]*）)?[：:]\s*(?:（[^）]*）)?(.+)", line.strip())
        if match and match[1] not in {"人物","场景","地点","时间","道具","出场人物","字幕","场次"}:
            expected.append((match[1],match[2]))
    actual = [item for scene in scene_texts for row in read_cards(scene) for item in spoken(row["画面演变"])]
    left, right = sequence(expected), sequence(actual)
    if not left and not right:
        return ["未提取到可核对白，请确认剧本格式或对无对白场景省去 --script"]
    if left != right:
        at = next((i for i,(a,b) in enumerate(zip(left,right)) if a!=b),min(len(left),len(right)))
        return [f"第 {at+1} 个对白字符不符，原稿 {left[at:at+1]}，导演稿 {right[at:at+1]}"]
    return []
