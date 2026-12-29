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
    p.add_argument("--work", type=Path, help="四关与逐镜核验所在目录，默认增补稿所在目录")
    p.add_argument("--story", type=Path, help="核对采用剧情")
    p.add_argument("--state", type=Path, help="待验人物状态表，默认使用输出目录中的本场状态表")
    a = p.parse_args()
    source = a.source.read_bytes().decode("utf-8")
    from method_review import run_stages
    problems = run_stages(source, a.scene, a.work or a.additions.parent,
                          story=a.story.read_text(encoding="utf-8") if a.story else None)
    if problems:
        p.error("不能组装，先修原镜并复验：" + "；".join(problems))
    plan = compose(source, a.scene, a.additions.read_text(encoding="utf-8"))
    from group_story import verify, scene_story
    story = a.story or scene_story(a.output, a.scene)
    if not a.story and not story.is_file():
        story = (a.work or a.additions.parent) / f"场{a.scene:02d}-采用剧情.md"
    try:
        verify(plan, story.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        p.error("不能组装，请按生成组核对最终原文：" + str(exc))
    from design_review import leaked_records
    if leaked_records(plan):
        p.error("禁止组装含内部三案或反事实记录的交付稿")
    from shot_review import group_blockers, read_cards
    failures = list(group_blockers(plan, read_cards(original_scene(source, a.scene))))
    if failures:
        p.error("退回重写，禁止组装 " + "；".join(f"{g} {msg}" for g, msg in failures))
    errors, review, counts = audit(source, plan, a.scene)
    errors.extend(check_plan(plan,a.output))
    print(counts, *review, sep="\n")
    if errors:
        p.error("\n".join(errors))
    from state_gate import validate_state
    try:
        validate_state(plan, a.state or a.output.with_name(f"场{a.scene:02d}_人物状态表.md"))
    except (ValueError, OSError, KeyError, IndexError, ArithmeticError) as exc:
        p.error("不能组装，退回人物状态表：" + str(exc))
    with a.output.open("xb") as f:
        f.write(plan.encode("utf-8"))
