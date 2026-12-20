"""按场稿总览顺序只读筛选。就绪只是候选，实际采用状态由出词入口复核。"""
import argparse
import re
from pathlib import Path


def groups(plan):
    text = plan.read_text(encoding="utf-8")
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
    result = []
    for key,row in rows.items():
        status = row["交付状态"]
        path = re.search(r"`(h3_提示词/[^\n`]+\.md)`", blocks[key])
        exists = bool(path and (plan.parent.parent/path[1]).is_file())
        done = status in ("已写待联核","已复核","已写","已定稿") and exists
        conflict = not path or (exists and not done) or (not exists and status.startswith("已"))
        state = "交付记录与路径待核" if conflict else row["出词状态"]
        if state=="就绪" and not done:
            if any(not value or re.search("待核|待截|未核|已作废|待确认",value)
                   for name,value in row.items() if name.startswith(("入向","其他实际接戏"))):
                state="依赖待核"
            inbound=blocks[key].split("出向",1)[0]
            for rel in re.findall(r"`(?:\.\./)*(参考帧/[^/`\n]+\.png)`",inbound):
                frame=plan.parent.parent/rel
                if not frame.is_file() or not frame.stat().st_size:
                    state="缺少"+rel
                    break
        result.append((key,state,status,done))
    return result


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
    parser.add_argument("--after",type=str.upper)
    parser.add_argument("--ready",action="store_true")
    parser.add_argument("--all",action="store_true")
    args = parser.parse_args()
    try:
        items = groups(args.plan)
        result = select(items,args.after,args.ready)
    except (OSError,ValueError) as error:
        parser.error(str(error))
    for key,state,status,_ in (result if args.all else result[:1]):
        print(key,state,status)
    if not result:
        print("本场无匹配候选，核对实际依赖及场界。")
