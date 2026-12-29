"""只读复核纵向或十五列导演稿、场稿与组内时间线。"""
import sys
import argparse
import re
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "director-thinking" / "scripts"))
from director_cards import MARK, read_cards, sequence, spoken

FIELDS = "使用素材 第一帧画面 画面演变 景别 机位与角度 构图与焦点 光影 运镜 声音 表演与台词 人物站位与调度 情绪与表情 剪辑切点".split()
NUMBER = r"\d+(?:\.\d+)?"

def table(text, first):
    header = None
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            header = None
            continue
        cells = [x.strip() for x in re.split(r"(?<!\\)\|", line[1:].removesuffix("|"))]
        if cells[0] == first:
            header = cells
            if first == "源镜号" or (first == "编号" and any("画面" in c or "时长" in c for c in cells)):
                time = "组内正戏时间" if first == "源镜号" else "自然预估时长"
                if cells != [first, time, *FIELDS]:
                    raise ValueError(f"{first} 表须使用标准十五列")
        elif header and not re.fullmatch("[-: ]+", cells[0]):
            if len(cells) != len(header):
                raise ValueError(f"{first} {cells[0]} 列数异常")
            if header[2:] == FIELDS:
                missing = [k for k,v in zip(header,cells) if not v]
                if missing:
                    raise ValueError(f"{first} {cells[0]} 缺少 " + "/".join(missing))
            yield dict(zip(header, cells))


def timeline(scope):
    result = []
    compact = list(table(scope, "执行镜号"))
    for row in compact or table(scope, "源镜号"):
        if compact:
            row["源镜号"] = row["执行镜号"]
            if not re.fullmatch(r"\d{2,}[a-z]?", row["源镜号"]):
                raise ValueError("执行镜号异常")
        times = re.fullmatch(fr"({NUMBER})\s*(?:–|—|-|至|~)\s*({NUMBER})\s*秒?",row["组内正戏时间"])
        if not times:
            raise ValueError(f"{row['源镜号']} 组内时间无法识别")
        start, end = map(Decimal,times.groups())
        if start != (result[-1][1] if result else 0) or end<=start:
            raise ValueError(f"{row['源镜号']} 组内时间跳空、重叠或倒序")
        result.append((start,end,row))
    return result


def audit(source, plan, scene):
    errors, review = [], []
    parts = re.split(r"(?m)^##\s+场(\d+)(?!\d)",source)
    matches = [text for n,text in zip(parts[1::2],parts[2::2]) if int(n)==int(scene)]
    if len(matches)!=1:
        raise ValueError("导演稿目标场缺失或重复")
    vertical = bool(MARK.search(matches[0]))
    original = (list(read_cards(matches[0])) if vertical else
                [row for row in table(matches[0],"编号") if "自然预估时长" in row])
    # 站位、情绪、台词融在演变中，不捏造三个独立的源字段。
    compare = [k for k in FIELDS if not vertical or k not in {"表演与台词","人物站位与调度","情绪与表情"}]
    overview = [row for row in table(plan,"组号") if "源镜及区间" in row]
    if not original or not overview or not set(compare)<=original[0].keys():
        raise ValueError("缺少导演卡片或十五列导演表或生成组总览，请核对原稿版本")
    from copy_scene import BEGIN, BLOCK, compose
    copied = BEGIN in plan or "执行镜号" in plan or bool(MARK.search(plan) and "### 镜头" in plan)
    if copied:
        additions = "\n\n".join(BLOCK.findall(plan))
        if not vertical or compose(source, scene, additions) != plan:
            errors.append("导演原文、格式或执行块位置改变，请恢复原稿，必要修订写入执行块")
    source_map = {r["编号"]:r for r in original}
    if len(source_map)!=len(original):
        errors.append("导演稿镜号重复")
    parts = re.split(r"(?m)^###\s+生成组\s+(\d+[A-Z]+)\b",plan)
    if [r["组号"] for r in overview]!=parts[1::2] or len(set(parts[1::2]))!=len(overview):
        errors.append("总览与生成组标题顺序、数量或唯一性不符")
    from lint_director import VERSION
    from check_director_plan import ASSET
    from upload_manifest import read
    guarded = VERSION in matches[0]
    if guarded and not copied:
        errors.append("新版导演稿必须按原文复制并插入执行块")
    bound = {r["编号"] for r in table(matches[0], "编号")
             if r.get("相对路径或无图描述","").startswith("`") and "仅勘景" not in r.get("用途与适用范围","")}
    seen, seconds = [], {}
    checks = []
    speeches = {key: [] for key in source_map}
    for entry,scope in zip(overview, parts[2::2]):
        group=entry["组号"]
        rows=timeline(scope)
        checks.append((group, scope, rows))
        if copied and "执行镜号" not in scope:
            errors.append(group+" 缺执行时间表")
        if not rows:
            errors.append(group+" 缺逐镜表")
            continue
        total=Decimal(entry["生成秒数"])
        extra=3 if re.search(r"出向挂\s*3\s*秒(?:站位)?尾镜",scope) else 0
        if rows[-1][1]!=Decimal(entry["正戏秒数"]) or rows[-1][1]+extra!=total:
            errors.append(group+" 正戏、尾镜与总览时长不符")
        title=re.search(r"生成总秒数\s*(\d+)秒",scope.splitlines()[0])
        if title and int(title[1])!=total:
            errors.append(group+" 标题与总览时长不符")
        if not re.search(r"(?m)^[- *]*(?:生成模式[：:]\s*)?(?:Ref2VA|I2VA|FL2VA)\b",scope):
            review.append(group+" 需确认出词模式")
        ids=[row["源镜号"] for _,_,row in rows]
        if guarded and re.search(r"(?m)^[- *]*(?:生成模式[：:]\s*)?Ref2VA\b",scope):
            uploaded = {code for _, codes, *_ in read(scope) for code in codes.split("、")}
            need = {code for key in ids if key in source_map
                    for code in ASSET.findall(source_map[key]["使用素材"]) if code in bound}
            if need - uploaded:
                errors.append(group+" 完整源镜漏挂素材 "+"、".join(sorted(need-uploaded)))
        elif guarded and not re.search(r"(?m)^[- *]*(?:生成模式[：:]\s*)?(?:I2VA|FL2VA)\b",scope):
            errors.append(group+" 未声明有效模式")
        listed=re.findall(r"(?<![\d.])\d{2,}[a-z]?",re.sub(r"[（(].*?[）)]","",entry["源镜及区间"]))
        if ids!=listed:
            review.append(group+" 核对总览源镜区间与逐镜表 "+str(ids))
        for start,end,row in rows:
            key=row["源镜号"]
            base=key.rstrip("abcdefghijklmnopqrstuvwxyz")
            seen.append(key)
            if base not in source_map:
                errors.append(group+" 未知源镜 "+key)
                continue
            if copied:
                seconds[base]=seconds.get(base,0)+end-start
                if key!=base:
                    if not row.get("执行说明","").strip(" 无—-"):
                        errors.append(group+" "+key+" 缺拆镜区间及接点")
                    review.append(group+" "+key+" 核对分段对白、覆盖区间和动作接点")
                continue
            if vertical:
                evolution = re.sub(r"<br\s*/?>", "\n", row["画面演变"], flags=re.I)
                speeches[base].extend(spoken(evolution.replace(r"\|", "|")))
                if re.search(r"(^|<br\s*/?>)\s*>", row["表演与台词"], re.I):
                    errors.append(group+" "+key+" 原话只能登记在画面演变")
            seconds[base]=seconds.get(base,0)+end-start
            empty=[k for k in FIELDS if not row.get(k)]
            if empty:
                errors.append(group+" "+key+" 空栏 "+"/".join(empty))
            changed=[k for k in compare if re.sub(r"\s+|<br\s*/?>", "", row[k]) != re.sub(r"\s+|<br\s*/?>", "", source_map[base][k])]
            if changed:
                review.append(group+" "+key+(" 拆镜" if base!=key else " 改动")+"待对照 "+"/".join(changed))
    from performance import prep
    prep(matches[0], checks, errors, review)
    expected=[]
    for key,row in source_map.items():
        count=sum(bool(re.fullmatch(re.escape(key)+"[a-z]?",x)) for x in seen)
        if not count:
            errors.append("漏源镜 "+key)
            continue
        if vertical and not copied and sequence(speeches[key]) != sequence(spoken(row["画面演变"])):
            errors.append("源镜 "+key+" 拆分后对白原字、顺序或发声者不符")
        expected.extend([key] if count==1 else [key+chr(97+i) for i in range(count)])
        value=re.search(NUMBER,row["自然预估时长"])
        if value and Decimal(value[0])!=seconds[key]:
            review.append(f"{key} 自然估时 {value[0]} → 正戏 {seconds[key]} 秒，核对动作和气口")
    if seen!=expected:
        errors.append("源镜顺序、重复或拆镜后缀异常，请核对 "+"/".join(seen))
    return errors,review,f"源镜 {len(original)}，正戏分段 {len(seen)}，生成组 {len(overview)}，正戏 {sum(seconds.values())} 秒"


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan",type=Path)
    parser.add_argument("--source",type=Path)
    parser.add_argument("--script",type=Path)
    args=parser.parse_args()
    try:
        scene=re.search(r"场(\d+)",args.plan.name)
        if not scene:
            raise ValueError("请使用场NN_H3最终导演思考.md 文件名")
        source=args.source or args.plan.with_name("H3导演思考.md")
        from upload_manifest import check_plan
        text=args.plan.read_bytes().decode("utf-8")
        from copy_scene import prepare_source
        script=args.script.read_text(encoding="utf-8-sig") if args.script else None
        source_text=prepare_source(source,scene[1],args.plan,script)
        errors,review,counts=audit(source_text,text,scene[1])
        errors.extend(check_plan(text,args.plan))
    except (KeyError,ValueError,OSError,ArithmeticError) as err:
        parser.error(str(err))
    print(counts)
    for message in review:
        print("复核",message)
    for message in errors:
        print("错误",message)
    raise SystemExit(int(bool(errors)))
