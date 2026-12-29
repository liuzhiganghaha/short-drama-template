"""只读核对导演稿、素材编号与可拍剧情对白。"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from continuity import audit as audit_continuity, TITLE as CONTINUITY_TITLE
from director_cards import CAMERA, DIALOGUE, MARK, NOTE, SCENE, read_cards, sequence, spans, spoken

OLD_FIELDS = ["编号", "自然预估时长", "使用素材", "第一帧画面", "画面演变", *CAMERA,
              "声音", "表演与台词", "人物站位与调度", "情绪与表情", "剪辑切点"]
KEYS = "number duration materials visual evolution shot_size camera_angle composition_focus lighting movement sound acting blocking emotion cut".split()
ASSET = re.compile(r"(?<![A-Za-z0-9])[CRDA]\d{2,}(?!\d)")
HEADER = ["编号", "对象", "相对路径或无图描述", "用途与适用范围"]


def cells(line):
    return [x.strip() for x in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def parse_scene_beats_and_shots(text, scene, *args):
    """兼容历史十五列表的只读核查接口。"""
    rows, errors = [], []
    active = False
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            active = False
            continue
        fields = cells(line)
        if fields[0] == "编号":
            active = "自然预估时长" in fields
            if active and fields != OLD_FIELDS:
                errors.append(f"场{scene} 旧表须有标准十五列")
            continue
        if not active or re.fullmatch(r"[-: ]+", fields[0]):
            continue
        if len(fields) != len(KEYS) or not all(fields):
            errors.append(f"场{scene} 镜{fields[0]} 缺列或空栏")
            continue
        row = dict(zip(KEYS, fields))
        value = re.fullmatch(r"约?\s*(\d+(?:\.\d+)?)\s*秒", row["duration"])
        if not value or float(value[1]) <= 0:
            errors.append(f"场{scene} 镜{fields[0]} 自然估时不正确")
            continue
        row["duration_seconds"] = float(value[1])
        rows.append(row)
    if not rows:
        errors.append(f"场{scene} 未找到纵向卡片或十五列表")
    return [], rows, errors


def script_lines(text):
    for line in text.splitlines():
        match = DIALOGUE.fullmatch(line.strip())
        if not match:
            continue
        name = re.sub(NOTE + r"$", "", match[1].strip()).strip()
        if name in {"人物", "角色", "时间", "地点", "场景", "字幕", "画面文字", "出场人物", "音效", "动作", "音乐"}:
            continue
        if not re.fullmatch(r"[\w·、 .\-]+", name):
            continue
        words = re.sub("^" + NOTE, "", match[2].strip()).strip()
        if words:
            yield name, words


def compare(lines, script):
    expected, got = sequence(script_lines(script)), sequence(lines)
    if expected != got:
        pos = next((i for i, pair in enumerate(zip(expected, got)) if pair[0] != pair[1]),
                   min(len(expected), len(got)))
        def context(items):
            return " / ".join(name + "“" + char + "”" for name, char in items[pos:pos+4]) or "已结束"
        if not expected:
            raise ValueError("对照原文未识别出逐行对白。请核对范围与换行，内嵌对白须对照原文独立摘录，勿从导演稿回填")
        raise ValueError(f"对白第{pos+1}字起不符。原文 {context(expected)}，导演稿 {context(got)}")
    print(f"已核对可识别对白 {len(got)} 字（含标点），另核原文的特殊排版和发声方式")


def assets(prefix, root, strict):
    found = {}
    if "相对路径或无图描述" not in prefix and not strict:
        codes = re.findall(r"(?m)^\s*-\s*(?:\*\*)?([CRDA]\d{2,})\b", prefix)
        return dict.fromkeys(codes, "旧版清单")
    header = False
    bound = set()
    for line in prefix.splitlines():
        if not line.strip().startswith("|"):
            header = False
            continue
        parts = cells(line)
        if parts == HEADER:
            header = True
            continue
        if not header or re.fullmatch(r"[: -]+", parts[0]):
            continue
        if len(parts) != 4 or not all(parts):
            raise ValueError("白名单须使用模板四列，且无空栏")
        code, _, raw, purpose = parts
        if not ASSET.fullmatch(code) or code in found:
            raise ValueError("素材编号无效或重复 " + code)
        found[code] = purpose
        if raw.startswith("无图"):
            if raw[2:].strip(" ，。") in ("", "同上", "待定", "待核", "无"):
                raise ValueError(code + " 缺无图描述")
            continue
        if "仅勘景" not in purpose:
            bound.add(code)
        if not re.fullmatch(r"`[^`]+`", raw) or Path(raw[1:-1]).is_absolute():
            raise ValueError(code + " 请用反引号包住相对本稿的真实路径")
        file = (root / raw[1:-1]).resolve()
        if "/.备份/原生图/" in file.as_posix():
            raise ValueError(code + " 不得选用备份原生图")
        if strict and (not file.is_file() or not file.stat().st_size):
            raise ValueError(f"{code} 文件缺失或为空 {file}")
    if not found:
        raise ValueError("白名单缺失或表头不合模板")
    if not bound:
        print("提示：本场只有文字或勘景依据。可交导演稿，尚无可上传的正式素材，勿标记 H3 出词就绪。")
    return found


def check_scene(body, root, strict):
    start = MARK.search(body)
    if not start:
        raise ValueError("未找到“### 镜头 01　镜名”")
    prefix = body[:start.start()]
    if strict:
        needed = ["<!-- director-plan: v5 -->", "### 本场导演与分角色排戏", "**节拍与镜头**", "### 勘景基线",
                  "### 摄影与灯光", "**视觉基调**", "**光色变化**", "**摄影语言**",
                  "**运动与景别节奏**", "### 声音与剪辑", "### 本场已看图锁定资产白名单"]
        for label in needed:
            if label not in prefix:
                raise ValueError("场头缺 " + label)
        for label in needed[1:]:
            rest = prefix.split(label, 1)[1].strip()
            if not rest or rest.startswith(("### ", "**视觉基调**", "**光色变化**", "**摄影语言**", "**运动与景别节奏**")) and label != "### 摄影与灯光":
                raise ValueError("场头空栏 " + label)
        pointers = list(re.finditer(r"(?m)^### 拆组切口指引[ \t　]*$", body))
        if (len(pointers) != 1 or pointers[0].start() < list(MARK.finditer(body))[-1].end()
                or not body[pointers[0].end():].strip()):
            raise ValueError("末镜后须有一份非空的拆组切口指引")
        if "全程禁止任何背景音乐" not in prefix:
            raise ValueError("场头缺全程禁止任何背景音乐声明")
    if re.search(r"(?m)^### 生成组|^<!-- H3执行|^上传表版本", body):
        raise ValueError("导演原稿混入 Prep 执行信息")
    known = assets(prefix, root, strict)
    rows = list(read_cards(body))
    if len(rows) != len(re.findall(r"(?m)^###\s*镜头", body)):
        raise ValueError("存在无法识别的镜号，请用两位以上数字并在镜名之前留空格")
    for i, row in enumerate(rows, 1):
        key, material = row["编号"], row["使用素材"]
        if key != f"{i:02d}":
            raise ValueError(f"镜号应为 {i:02d}，实际为 {key}")
        codes = ASSET.findall(material)
        if strict and re.search(r"(?:^|[、，,\s])(?:[a-zA-Z]\d+|[CRDA]\d+[a-zA-Z])", ASSET.sub("", material)):
            raise ValueError("镜头 " + key + " 含无法识别的素材编号，请用 C/R/D/A 和至少两位数字")
        if strict and not codes and not material.startswith("无"):
            raise ValueError("镜头 " + key + " 缺有效素材号")
        for code in codes:
            if code not in known:
                raise ValueError(f"镜头 {key} 素材 {code} 未登记")
            if "仅勘景" in known[code]:
                raise ValueError(f"镜头 {key} 不得绑定仅勘景的 {code}")
    if strict or CONTINUITY_TITLE in prefix:
        audit_continuity(prefix, rows, ASSET)
    return rows


def run(plan, scene=None, strict=False, script=None):
    text = plan.read_text(encoding="utf-8-sig")
    parts = list(spans(SCENE, text))
    if not parts or len({int(h[1]) for h, _ in parts}) != len(parts):
        raise ValueError("缺少场号或存在重复场号")
    if strict and "## 导演总纲" not in text[:parts[0][0].start()]:
        raise ValueError("公共前言缺导演总纲")
    chosen = [(h[1], body) for h, body in parts if scene is None or int(h[1]) == scene]
    if not chosen:
        raise ValueError("指定场次不存在")
    if strict:
        from lint_director import VERSION, CUES, require_ready
        for number, body in chosen:
            if VERSION in body or CUES in body:
                ref = script.read_text(encoding="utf-8-sig") if script and len(chosen)==1 else None
                require_ready(text, plan.parent, int(number), ref)
    lines = []
    for number, body in chosen:
        if not strict and not MARK.search(body):
            _, rows, errors = parse_scene_beats_and_shots(body, number)
            if errors or script:
                raise ValueError("，".join(errors) or "旧表请人工核对原话")
            print(f"场{number} 旧表 {len(rows)} 镜，需人工核对原话和素材")
            continue
        try:
            if strict and (len(number) < 2 or int(number) < 1):
                raise ValueError("场号须从 01 起，至少两位")
            rows = check_scene(body, plan.parent, strict)
        except ValueError as error:
            raise ValueError(f"场{number} {error}") from error
        voices = [item for row in rows for item in spoken(row["画面演变"])]
        lines.extend(voices)
        print(f"场{number} {len(rows)} 镜，{len(voices)} 段引文")
    if script:
        compare(lines, script.read_text(encoding="utf-8-sig"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--scene", type=int, help="只核目标场")
    parser.add_argument("--strict", action="store_true", help="新稿核模板和文件")
    parser.add_argument("--script", type=Path, help="同范围可拍剧情")
    args = parser.parse_args()
    try:
        run(**vars(args))
    except (ValueError, OSError) as error:
        parser.error(str(error))
