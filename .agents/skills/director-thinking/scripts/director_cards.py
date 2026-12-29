"""五节导演稿只读解析。四个公共接口供 Prep 的 check_handoff.py 直接导入。"""
import re

MARK = re.compile(r"(?m)^### 镜头[ \t　]+(\d{2,})\b[^\n]*$")
SCENE = re.compile(r"(?m)^##[ \t　]+场(\d+)[^\n]*$")
SECTIONS = ["第一帧画面", "画面演变", "摄影与灯光", "声音", "剪辑切点"]
CAMERA = "景别 机位与角度 构图与焦点 光影 运镜".split()
DIALOGUE = re.compile(r"^([^：:\n]+?)[：:](.*)$")
NOTE = r"(?:（[^（）\n]*）|\([^()\n]*\))"


def spoken(text):
    """仅解析引文行。括注只限定发声方式，不改变真实说话人。"""
    for line in text.splitlines():
        if not line.lstrip().startswith(">"):
            continue
        match = DIALOGUE.fullmatch(line.lstrip()[1:].strip())
        if match:
            name = re.sub(NOTE + r"$", "", match[1].strip()).strip()
            words = match[2].strip()
        if not match or not name or not words or name.startswith(">"):
            raise ValueError("对白须写成“> 姓名：原话”：" + line[:60])
        yield name, words


def sequence(lines):
    """允许同一发声人的原句自然分行或跨镜，逐字保留标点与先后。"""
    return [(name, char) for name, words in lines for char in words]


def spans(pattern, text):
    hits = list(pattern.finditer(text))
    for index, hit in enumerate(hits):
        end = hits[index + 1].start() if index + 1 < len(hits) else len(text)
        yield hit, text[hit.end():end]


def read_cards(text):
    """将一场原镜映射为 Prep 读取的字段，旧自然估时为空时仍保留键。"""
    for head, body in spans(MARK, text):
        key = head[1]
        try:
            yield parse_card(key, re.split(r"(?m)^#{1,3}[ \t　]+", body, 1)[0])
        except ValueError as error:
            raise ValueError(f"镜头 {key} {error}") from error


def parse_card(key, body):
    pieces = re.split(r"(?m)^####[ \t　]+([^\n]+)$", body)
    titles = [x.strip() for x in pieces[1::2]]
    required = [n + "、" + field for n, field in zip("一二三四五", SECTIONS)]
    if titles != required:
        raise ValueError("五节缺失、重复或错序，须为 " + " / ".join(required))
    row = dict(zip(SECTIONS, (value.strip() for value in pieces[2::2])))
    row["编号"] = key
    labels = re.findall(r"\*\*(自然预估时长|使用素材)[：:]?\*\*[ \t　]*[：:]?[ \t　]*(.*?)(?=\*\*(?:自然预估时长|使用素材)|$)", pieces[0], re.M)
    row["自然预估时长"] = ""
    if [name for name, _ in labels].count("使用素材") != 1:
        raise ValueError("须有一行使用素材")
    row.update((name, value.strip()) for name, value in labels)
    camera = re.split(r"(?m)^[ \t]*[-*]?[ \t]*\*\*(" + "|".join(CAMERA) + r")[：:]?\*\*[ \t　]*[：:]?", row["摄影与灯光"])
    if camera[1::2] != CAMERA:
        raise ValueError("摄影五项缺失、重复或错序，须为 " + " / ".join(CAMERA))
    row.update(zip(CAMERA, (v.strip() for v in camera[2::2])))
    for name, value in row.items():
        if name != "自然预估时长" and not value:
            raise ValueError("空栏 " + name)
        if name != "画面演变" and re.search(r"(?m)^[ \t]*>", value):
            raise ValueError("引文只能在画面演变里出现")
    list(spoken(row["画面演变"]))
    return row
