"""按场复制导演原稿，只插入生成组执行信息。"""
import argparse
import re
from pathlib import Path

GROUP = r"(?m)(?=^### 生成组 \d+[A-Z]+\b)"
BEGIN = "<!-- H3执行开始 -->"
END = "<!-- H3执行结束 -->"
BLOCK = re.compile(r"(?s)" + BEGIN + r"\n(.*?)\n" + END + r"\n\n")


def original_scene(source, scene):
    heads = list(re.finditer(r"(?m)^##\s+场(\d+)", source))
    selected = [source[:heads[0].start()] + source[h.start():heads[i+1].start()
                if i+1 < len(heads) else None] for i,h in enumerate(heads) if int(h[1]) == int(scene)]
    if len(selected) != 1:
        raise ValueError("目标场缺失或重复")
    return selected[0]


def compose(source, scene, additions):
    from check_handoff import timeline
    raw = original_scene(source, scene)
    if BEGIN in additions or END in additions or re.search(r"(?m)^### 镜头", additions):
        raise ValueError("增补稿只写执行信息，不复制镜头")
    intro, *groups = re.split(GROUP, additions.strip())
    if not groups or "上传表版本：1" not in intro:
        raise ValueError("缺生成组或上传表版本声明")
    shots = list(re.finditer(r"(?m)^### 镜头[ \t　]+(\d+)\b", raw))
    if not shots:
        raise ValueError("未找到纵向镜头")
    offsets = {m[1]: m.start() for m in shots}
    inserts = [(shots[0].start(), intro)]
    for group in groups:
        rows = timeline(group)
        if not rows or "执行镜号" not in group:
            raise ValueError("缺执行时间表")
        key = rows[0][2]["源镜号"]
        base = key.rstrip("abcdefghijklmnopqrstuvwxyz")
        if base not in offsets:
            raise ValueError("未知镜号 "+key)
        # 续段在原镜之后、下一镜之前插入，原镜只复制一次。
        pos = offsets[base]
        if key not in (base, base+"a"):
            pos = next((m.start() for m in shots if m.start()>pos),len(raw))
        inserts.append((pos, group))
    out, cursor = [], 0
    for pos, block in inserts:
        if pos < cursor:
            raise ValueError("生成组顺序错误")
        out.extend([raw[cursor:pos], BEGIN+"\n"+block.strip()+"\n"+END+"\n\n"])
        cursor = pos
    return "".join(out)+raw[cursor:]


if __name__ == "__main__":
    from check_handoff import audit
    from upload_manifest import check_plan
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("scene", type=int)
    p.add_argument("additions", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    source = a.source.read_bytes().decode("utf-8")
    plan = compose(source, a.scene, a.additions.read_text(encoding="utf-8"))
    errors, review, counts = audit(source, plan, a.scene)
    errors.extend(check_plan(plan,a.output))
    print(counts, *review, sep="\n")
    if errors:
        p.error("\n".join(errors))
    with a.output.open("xb") as f:
        f.write(plan.encode("utf-8"))
