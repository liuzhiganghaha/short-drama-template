"""场稿的组级上传表与提示词三列上传表之间的确定性核对。"""
import os
import re
from pathlib import Path

TITLE = "#### 本组完整上传素材表"
HEADER = "|上传编号|素材编号|文件（相对场稿）|用途|来源|"


def read(scope):
    if TITLE not in scope:
        return []
    if scope.count(TITLE)!=1:
        raise ValueError("完整上传表重复")
    block=scope.partition(TITLE)[2].strip().splitlines()
    if len(block)<3 or block[0].replace(" ","")!=HEADER:
        raise ValueError("完整上传表缺少固定表头或数据")
    rows=[]
    for line in block[2:]:
        if not line.strip().startswith("|"):
            break
        cells=[s.strip() for s in line.strip().strip("|").split("|")]
        if len(cells)!=5 or not all(cells) or not re.fullmatch(r"`[^`]+`", cells[2]):
            raise ValueError("上传表必须逐项填写编号、素材号、反引号路径、用途和来源")
        cells[2]=cells[2][1:-1]
        rows.append(tuple(cells))
    if not rows:
        raise ValueError("完整上传表为空")
    return rows


def project(rows,plan,prompt):
    return [(label,os.path.relpath((plan.parent/path).resolve(),prompt.parent.resolve()),usage)
            for label,_,path,usage,_ in rows]


def check(scope,plan,prompt=None,actual=None,assets=None,group=None):
    try:
        rows=read(scope)
    except ValueError as exc:
        return [str(exc)]
    if not rows:
        return []
    errors=[]
    pics=sum(label.startswith("Picture ") for label,*_ in rows)
    audios=len(rows)-pics
    labels=[f"Picture {i+1}" for i in range(pics)]+[f"Audio {i+1}" for i in range(audios)]
    if [r[0] for r in rows]!=labels or pics>9 or audios>3:
        errors.append("上传编号须先图后音，各自从 1 连续递增，最多 9 图、3 音频")
    paths=[(plan.parent/r[2]).resolve() for r in rows]
    if len(set(paths))!=len(paths):
        errors.append("同一真实文件重复占位")
    mode=re.search(r"(?m)^[- *]*(?:生成模式[：:]\s*)?(Ref2VA|I2VA|FL2VA)\b",scope)
    kind=mode[1] if mode else ""
    if kind in ("I2VA","FL2VA"):
        if pics!=(1 if kind=="I2VA" else 2) or audios or "首帧" not in rows[0][3] or (pics==2 and "尾帧" not in rows[1][3]):
            errors.append("关键帧模式上传数量或首尾用途不符")
    base=scope.split(TITLE)[0]
    primary=re.search(r"入向尾帧开关[：:]([^\n]*)",base)
    frame_order=[]
    ids=set()
    for (label,code,path,usage,origin),resolved in zip(rows,paths):
        ids.update(code.split("、"))
        if label.startswith("Audio ") and re.search(r"\.(png|jpe?g|webp)$",path,re.I):
            errors.append(label+" 音频槽误用图片")
        if label.startswith("Picture ") and re.search(r"\.(mp3|wav|m4a|aac|flac)$",path,re.I):
            errors.append(label+" 图片槽误用音频")
        if Path(path).is_absolute():
            errors.append(label+" 请填写相对路径")
        frame=re.search(r"_(剧情尾帧白描|剧情尾帧|全景尾帧)\.png$",path)
        if frame:
            role=frame[1]
            frame_order.append((label,role))
            pending = re.search("待截|待核|待确认", origin)
            if role == "全景尾帧" and not pending and (group or (plan.is_file() and "上传表版本：1" in plan.read_text(encoding="utf-8"))):
                from take_review import verify_reference
                target = re.search(r"(?:生成组\s+|h3_提示词/)(\d{2}[A-Z]+)(?:_|\b)", scope)
                try:
                    verify_reference(plan, resolved, group or (target and target[1]), usage, origin)
                except (OSError, ValueError, TypeError, KeyError) as exc:
                    errors.append(label + " 站位引用退回 " + str(exc))
            word={"剧情尾帧":"首帧","剧情尾帧白描":"白描","全景尾帧":"站位"}[role]
            if word not in usage:
                errors.append(label+" 动态帧用途须标明"+word)
        if assets is not None:
            for name in code.split("、"):
                if name in assets and assets[name]!=resolved:
                    errors.append(label+" 文件与白名单 "+name+" 不符")
    if kind=="Ref2VA" and primary:
        line=primary[1]
        roles=[]
        if "白描" in line:
            roles.append("剧情尾帧白描")
        elif "剧情尾帧" in line or "双帧并存" in line:
            roles.append("剧情尾帧")
        if "全景尾帧" in line or "双帧并存" in line:
            roles.append("全景尾帧")
        if frame_order!=list(zip(labels[pics-len(roles):pics],roles)):
            errors.append("动态帧缺失或错序，按开关排在静图之后，剧情或白描在前、站位在后")
    for rel in re.findall(r"`(?:\.\./)*(参考帧/[^`\n]+\.png)`",base):
        if (plan.parent.parent/rel).resolve() not in paths:
            errors.append("缺少声明的参考帧 "+rel)
    for code,path in re.findall(r"音色核对｜[^｜\n]+｜S\d+｜([^｜]+)｜`([^`]+)`",scope):
        if not any(code in row[1].split("、") and target==(plan.parent/path).resolve()
                   for row,target in zip(rows[pics:],paths[pics:])):
            errors.append("音色编号或路径不符 "+code)
    declared=re.search(r"静图([A-Za-z0-9、]+)，含动态帧共(\d+)图，(\d+)段音色",scope)
    if declared:
        if set(declared[1].split("、"))-ids or (pics,audios)!=(int(declared[2]),int(declared[3])):
            errors.append("静图清单、图数或音频数与完整上传表不符")
    summary=re.search(r"静图 (\d+)，动态帧 (\d+)，图片 (\d+)/9，音频 (\d+)/3",scope)
    if summary and tuple(map(int,summary.groups()))!=(pics-len(frame_order),len(frame_order),pics,audios):
        errors.append("上传表汇总数量不符")
    if actual is not None:
        if any(re.search("待截|待核|待确认",row[4]) for row in rows):
            errors.append("上传表仍有待截或待核素材，请确认实际采用版本后更新场稿。")
        expected=project(rows,plan,prompt)
        if len(actual)!=len(expected):
            errors.append(f"上传表应有 {len(expected)} 行，实际 {len(actual)} 行")
        for (label,path,usage),(key,other,role) in zip(expected,actual):
            if key!=label or (prompt.parent/path).resolve()!=(prompt.parent/other).resolve() or role!=usage:
                errors.append(label+" 与场稿的编号、文件、顺序或用途不一致")
    return errors


def check_plan(text,plan):
    from check_handoff import table
    from group_story import execution_only
    text = execution_only(text)
    assets={row["编号"]:(plan.parent/row["相对路径或无图描述"].strip("`")).resolve()
            for row in table(text,"编号") if "相对路径或无图描述" in row and not row["相对路径或无图描述"].startswith("无图")}
    parts=re.split(r"(?m)^###\s+生成组\s+(\d+[A-Z]+)\b",text)
    errors=[]
    for group,scope in zip(parts[1::2],parts[2::2]):
        if TITLE not in scope:
            if TITLE in text or "上传表版本：1" in text:
                errors.append(group+" 缺少完整上传表")
            continue
        errors.extend(group+" "+msg for msg in check(scope,plan,assets=assets,group=group))
    return errors


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description="输出可复制到提示词的三列上传表，不修改文件")
    parser.add_argument("plan",type=Path)
    parser.add_argument("group")
    parser.add_argument("prompt",type=Path)
    args=parser.parse_args()
    text=args.plan.read_text()
    from check_h3_prompt import extract_group_block
    scope,found,duplicate=extract_group_block(text,args.group.upper())
    issues=check(scope,args.plan)
    issues.extend(msg for msg in check_plan(text,args.plan) if msg.startswith(args.group.upper()+" "))
    if not found or duplicate or TITLE not in scope or issues:
        parser.error("；".join(issues) or "组号或上传表缺失、重复")
    print("|标签|相对路径|用途|\n|---|---|---|")
    for key,path,usage in project(read(scope),args.plan,args.prompt):
        print(f"|{key}|`{path}`|{usage}|")
