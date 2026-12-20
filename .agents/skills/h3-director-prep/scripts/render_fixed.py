"""填入临时稿中的固定模板槽位，不覆盖源文件。"""
import re
import sys
from pathlib import Path
from string import Formatter

source = Path(__file__).resolve().parent.parent / "references/分镜与交接模板.md"
block = source.read_text(encoding="utf8").split("```h3-fixed\n")[1].split("```")[0]
templates = dict(line.split("=", 1) for line in block.splitlines())


def render(text):
    def fill(m):
        key, *values = (part.strip() for part in m[1].split("|"))
        template = templates[key]
        fields = list(dict.fromkeys(k for _, k, _, _ in Formatter().parse(template) if k))
        if len(fields) != len(values) or not all(values):
            raise ValueError(f"{key} 需填写 {fields}")
        return template.format(**dict(zip(fields, values)))
    result = re.sub(r"\{\{([^{}\n]+)\}\}", fill, text)
    if "{{" in result or "}}" in result:
        raise ValueError("存在未填槽位")
    return result


def check_fixed(sections, duration, shots, tail_required, story, pano, sketches):
    errors = []
    defs = sections.get("subject_definitions", "")
    ret = sections.get("retention_analysis", "")
    detail = sections.get("detailed_description", "")
    summary = sections.get("summary", "").strip()
    style = detail.partition("[Shot 1]")[0]
    rules = dict(subject=r"<Subject [1-9]\d*>", scene=r"<(?:Picture|Subject) [1-9]\d*>",
                 height=r"\d+(?:\.\d+)?", angle=r"\d+(?:\.\d+)?", stop=r"\d{2}(?:\.\d{1,3})?")
    def match(key, text, prefix=False, **fixed):
        pattern = ""
        for literal, name, _, _ in Formatter().parse(templates[key]):
            pattern += re.escape(literal)
            if name in fixed:
                pattern += re.escape(str(fixed[name]))
            elif name:
                pattern += f"(?P<{name}>" + rules.get(name, r"\S[^\n]*?") + ")"
        matches = list(re.finditer("^" + pattern + (r"(?= |$)" if prefix else "$"), text, re.M))
        if len(matches) != 1:
            errors.append(f"英文固定模板 {key} 缺失、重复或被改写。")
            return {}
        return matches[0].groupdict()

    if tail_required:
        if not duration or len(shots)<2:
            return ["缺少站位尾镜或时长。"]
        lines = detail[shots[-1][2]:].strip().splitlines()
        header, _, visibility = lines[0].partition("f/5.6. ")
        start = duration - 3
        photo = lines[-1].startswith("Only the viewpoint changes")
        if not photo:
            header = re.sub(r"at an angle of (?:2[0-9]|3[0-5]) degrees", "at an angle of 60 degrees", header)
        data = match("tail", header+"f/5.6.", n=len(shots), start=f"{start:02d}")
        match("blocked" if visibility.startswith("Keep ") else "full", visibility)
        if data and (data["scene"] not in defs or not 2.5 <= float(data["height"]) <= 4):
            errors.append("站位底图、高度或俯角错误。")
        ending = lines[-1]
        if not photo:
            ending = templates["end"].split("All dialogue")[0] + ending
        end = match("end", ending, begin=start, finish=duration)
        if end and float(end["stop"]) > start - (1.5 if "<d>" in detail else .5):
            errors.append("尾镜前静默不足。")
        rows = lines[1:-1]
        if rows and rows[-1].startswith("Background "):
            match("extras", rows.pop())
        if photo:
            people = [match("person", row).get("subject") for row in rows]
            if any(re.search(r"screen[- ](?:left|right)|slowly|continues to|gradually", row, re.I) for row in rows):
                errors.append("尾镜人物行须以地标定位，只填静态姿势。")
        else:
            people = []
            for row in rows:
                old = re.fullmatch(r"(<Subject [1-9]\d*>) is at .+, facing .+, .+\.", row)
                if old:
                    people.append(old[1])
                else:
                    errors.append("旧版尾镜人物行格式错误。")
        if not people or len(set(people)) != len(people) or "<d>" in "\n".join(lines):
            errors.append("尾镜人物行缺失、重复或出现对白。")
    for name, _ in story:
        pic = f"<{name}>"
        state = match("story", defs, pic=pic)
        match("texture", defs, pic=pic)
        key = "goal_audio" if "<Audio " in defs and "voice-timbre reference" in defs else "goal"
        match(key, summary, True, pic=pic, duration=duration,
              count="1 shot" if len(shots)==1 else f"{len(shots)} shots")
        match("story_keep", ret, pic=pic)
        match("first", detail, True, pic=pic, **{k:state[k] for k in ("lens","direction") if k in state})
        if detail.count(pic)!=1 or not shots or pic not in detail[shots[0][2]:shots[0][3]] or ret.count(pic)!=1:
            errors.append("剧情尾帧只能锚定第一镜，保留项唯一。")
    for name, _ in pano:
        pic = f"<{name}>"
        # 兼容旧稿，生成时只使用现行模板。
        match("pano", defs.replace(
            "No high-angle or extreme wide shots in the dramatic footage.",
            "Follow each shot’s camera angle and shot size. Do not switch to a high angle or extreme wide shot because of the reference."
        ), pic=pic)
        match("pano_keep", ret, pic=pic)
        if templates["contrast"] not in style or pic in detail+summary or ret.count(pic)!=1:
            errors.append("全景尾帧只能参考站位，检查风格句和引用范围。")
    for name, _ in sketches:
        match("sketch", ret, pic=f"<{name}>")
    return errors


if __name__ == "__main__":
    src, dest = map(Path, sys.argv[1:])
    result = render(src.read_text(encoding="utf8"))
    with dest.open("x", encoding="utf8") as out:
        out.write(result)
