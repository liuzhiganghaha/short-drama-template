"""读取一场纵向导演卡。原话仅在画面演变中按顺序登记。"""
import re

MARK = re.compile(r"<!--\s*director-plan:\s*v4\s*-->", re.I)
TITLE = re.compile(r"^### 镜头[ \t　]+(\d{2,})[ \t　]+(.+)$", re.M)
SECTIONS = ["第一帧画面", "画面演变", "摄影与灯光", "声音", "剪辑切点"]
CAMERA = ["景别", "机位与角度", "构图与焦点", "光影", "运镜"]
DIALOGUE = re.compile(r"^>\s*([^：:\s]+?)(?:（画外）)?[：:](.+)$")
CODE = re.compile(r"(?<![A-Za-z0-9])[A-Z]\d{2,}(?![A-Za-z0-9])")


def spoken(text):
    result = []
    for line in text.splitlines():
        if line.lstrip().startswith(">"):
            match = DIALOGUE.fullmatch(line.strip())
            if not match or not match[2].strip():
                raise ValueError("对白须写作 > 姓名：原话 或 > 姓名（画外）：原话")
            result.append((match[1], match[2].strip()))
    return result


def read_cards(scene):
    scene = re.sub(r"(?ms)^`{3}[^\n]*\n.*?^`{3}[^\n]*", "", scene)
    titles = list(TITLE.finditer(scene))
    if not titles or len(titles) != len(re.findall(r"^### 镜头", scene, re.M)):
        raise ValueError("请使用 ### 镜头 01　镜名")
    if re.search(r"^\|\s*编号\s*\|\s*自然预估时长", scene, re.M):
        raise ValueError("同场不能混用 v3 表格和 v4 卡片")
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
        if [v.strip() for v in parts[1::2]] != [a+"、"+b for a,b in zip("一二三四五", SECTIONS)]:
            raise ValueError(f"镜头 {number} 正文必须依次为五节，原话和演法写在画面演变中")
        meta = re.fullmatch(r"\s*\*\*自然预估时长\*\*\s*约?(\d+(?:\.\d+)?)\s*秒\s+\*\*使用素材\*\*\s*(.+?)\s*", parts[0])
        if not meta or float(meta[1]) <= 0:
            raise ValueError(f"镜头 {number} 缺少正数秒时长或使用素材")
        ids = set(CODE.findall(meta[2]))
        if meta[2] != "无" and (not ids or ids.difference(defined)):
            raise ValueError(f"镜头 {number} 素材编号不在白名单或格式异常 {sorted(ids.difference(defined))}")
        row = dict(zip(SECTIONS, (p.strip() for p in parts[2::2])))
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
