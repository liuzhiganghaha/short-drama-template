"""按场稿总览顺序只读筛选。就绪只是候选，实际采用状态由出词入口复核。"""
import argparse
import re
import sys
from pathlib import Path


DIRECTOR = str(Path(__file__).resolve().parents[2] / "ai-video-continuity-director/scripts")
if DIRECTOR not in sys.path:
    sys.path.insert(0, DIRECTOR)
from group_story import check_project, context, execution_only


def groups(plan, story_path=None):
    text = plan.read_text(encoding="utf-8")
    check_project(text, plan, story_path)
    text = execution_only(text)
    heads = list(re.finditer(r"(?m)^#{2,5}\s+生成组\s+(\d{2}[A-Z]+)\b", text))
    blocks = {h[1]: text[h.end():heads[i+1].start() if i+1<len(heads) else None]
              for i,h in enumerate(heads)}
    rows = {}
    header = None
    for line in text.splitlines():
        if not line.startswith("|"):
            header = None
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if "组号" in cells and "交付状态" in cells and "出词状态" in cells:
            header = cells
        elif header and not line.startswith("|-"):
            row = dict(zip(header, cells))
            key = row.get("组号","")
            if not re.fullmatch(r"\d{2}[A-Z]+", key):
                continue
            if key in rows or len(header)!=len(cells):
                raise ValueError("总览重复或列数异常，请核对 "+key)
            rows[key] = row
    if len(heads)!=len(blocks) or not rows or set(rows)!=set(blocks):
        raise ValueError("总览和组标题不匹配，请按原稿人工核对")
    return [group_status(plan,key,row,blocks[key]) for key,row in rows.items()]


PENDING = re.compile("待核|待截|未核|待确认|作废|待生成|待补|等待|未确认|未采用|待采用|未验收|缺失")
FRAME = re.compile(r"`(?:\.\./)*(参考帧/[^`\n]+\.png)`")


def dependency_issues(plan, key, row, block):
    """未写组逐项核实声明、帧版本和上传表，不能用上组已出词代替实片。"""
    for name, value in row.items():
        if name.startswith(("入向", "其他实际接戏")) and (not value or PENDING.search(value)):
            yield name + " " + (value or "未标明")
    inbound = block.split("出向", 1)[0]
    frames = set(FRAME.findall(inbound))
    switch = re.search(r"入向尾帧开关[：:]([^\n]*)", inbound)
    mode = switch[1] if switch else ""
    if PENDING.search(mode):
        yield mode
    for slot, activated, suffix in (
        ("A", re.search("剧情尾帧|白描|双帧并存", mode), "剧情尾帧白描" if "白描" in mode else "剧情尾帧"),
        ("B", re.search("全景尾帧|双帧并存", mode), "全景尾帧"),
    ):
        source = row.get("入向 " + slot + " 来源及版本")
        used = [rel for rel in frames if rel.endswith("_" + suffix + ".png")]
        if source is not None and switch and bool(activated) != (source != "无"):
            yield "入向 " + slot + " 开关与总览不符"
        if activated or (source and source != "无"):
            if len(used) != 1:
                yield "需核对" + (source or "前组") + "的" + suffix + "路径"
            elif source:
                origin = re.fullmatch(r"(\d{2}[A-Z]+)_.+", Path(used[0]).name)
                if origin and (origin[1] == key or not re.search(r"(?<![A-Z0-9])" + origin[1] + r"(?![A-Z0-9])", source)):
                    yield suffix + "来源与总览不符"
                version = re.search(r"(?i)(?<![a-z0-9])v([0-9]+)(?![0-9])", source)
                folder = re.fullmatch(r"(?i)v([0-9]+)(?:-.*)?", Path(used[0]).parent.name)
                if version and folder and int(version[1]) != int(folder[1]):
                    yield suffix + "目录版本与总览不符"
    paths = {plan.parent.parent / rel for rel in frames}
    if "#### 本组完整上传素材表" in block:
        from upload_manifest import check, read
        errors = check(block, plan)
        if errors:
            yield from errors
            return
        for label, _, rel, _, origin in read(block):
            if PENDING.search(origin):
                yield label + " " + origin
            paths.add((plan.parent / rel).resolve())
    for path in sorted(paths):
        if not path.is_file() or not path.stat().st_size:
            yield "缺少或为空 " + str(path)


def group_status(plan,key,row,block):
    """装配时复用已解析的总览与分组，出词时按最新文件重新判断。"""
    status = row["交付状态"]
    match = re.search(r"`(h3_提示词/[^\n`]+\.md)`", block)
    path = plan.parent.parent / match[1] if match else None
    exists = bool(path and path.is_file())
    done = status in ("已写待联核","已复核","已写","已定稿") and exists and path.stat().st_size > 0
    conflict = not path or (exists and not done) or (not exists and status.startswith("已"))
    state = "交付记录与路径待核" if conflict else row["出词状态"]
    if state == "就绪" and not done:
        issues = list(dict.fromkeys(dependency_issues(plan, key, row, block)))
        if issues:
            state = "等待 " + "、".join(issues)
    return key,state,status,done


def select(items, after=None, ready=False):
    if after:
        if after not in {r[0] for r in items}:
            raise ValueError("找不到当前组 "+after+"，请检查场次")
        items = items[[r[0] for r in items].index(after)+1:]
        if not ready:
            return items[:1]
    return [r for r in items if not r[3] and (not ready or r[1]=="就绪")]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan",type=Path)
    parser.add_argument("--context", type=str.upper, help="只展开该组最终原文、执行信息及对应五节原镜")
    parser.add_argument("--story", type=Path, help="指定正式采用稿，默认本集最终稿")
    parser.add_argument("--after",type=str.upper)
    parser.add_argument("--ready",action="store_true")
    parser.add_argument("--all",action="store_true")
    parser.add_argument("--status",action="store_true",help="列出整场各组的出词和交付状态，含已写组")
    args = parser.parse_args()
    if args.status and (args.after or args.ready):
        parser.error("--status 查看整场，不能同时筛选 --after 或 --ready")
    try:
        if args.context:
            if args.after or args.ready or args.all or args.status:
                parser.error("--context 单独使用，不能同时筛选")
            print(context(args.plan, args.context, args.story))
            raise SystemExit(0)
        items = groups(args.plan, args.story)
        result = items if args.status else select(items,args.after,args.ready)
    except (OSError,ValueError) as error:
        parser.error(str(error))
    for key,state,status,_ in (result if args.all or args.status else result[:1]):
        print(key,state,status)
    if not result:
        print("本场无匹配候选，核对实际依赖及场界。")
