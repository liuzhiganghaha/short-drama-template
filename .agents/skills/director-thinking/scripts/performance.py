"""把高风险表演绑定到具体文字、连续性事实和组内时间。只验证可证的约束。"""
import re
from decimal import Decimal

MARKER = "<!-- performance-lint: 1 -->"
DIRECTOR = "复演号 依据 相位 接戏事实 手位分工 原镜证据"
PREP = "复演时段 执行镜 可见秒 动作秒 最短秒 前置"
NUM = r"[0-9]+(?:[.][0-9]+)?"


def records(text, schema):
    fields = schema.split()
    lines = text.splitlines()
    heads = [i for i, line in enumerate(lines)
             if line.replace(" ", "").startswith("|" + fields[0] + "|")]
    if not heads:
        return []
    i = heads[0] if len(heads) == 1 else -1
    if (i < 0 or i+2 >= len(lines) or lines[i].replace(" ", "") != "|"+"|".join(fields)+"|"
            or not re.fullmatch(r"\|(?:[ :]*-{3,}[ :]*\|){6}", lines[i+1])):
        raise ValueError(fields[0]+"表头或分隔行错误，须唯一")
    result = []
    for line in lines[i+2:]:
        if not line.startswith("|"):
            break
        parts = [x.strip() for x in line[1:].removesuffix("|").split("|")]
        if len(parts) != len(fields) or not all(parts):
            raise ValueError(fields[0]+"空列或列数错误 "+line[:25])
        result.append(parts)
    if not result or len({row[0] for row in result}) != len(result):
        raise ValueError(fields[0]+"缺行或编号重复")
    return result


def director(prefix, cards, script, report):
    from continuity import ledger, states
    if "performance-lint" not in prefix and "关键动作复演" not in prefix and "复演号" not in prefix:
        return
    try:
        data = records(prefix, DIRECTOR)
        if prefix.splitlines().count(MARKER) != 1 or not data:
            raise ValueError("缺复演标记或复演表")
        facts = {r[0]: (states(r[3]), states(r[5])) for r in ledger(prefix)}
    except ValueError as e:
        report("DT503", "", str(e), "恢复复演依据与连续性表")
        return
    shots = {c["编号"]: c for c in cards}
    last, offsets, occupied = (0, 0), {}, {}
    for ident, source, phase, fact, hands, proof in data:
        key = ident.partition(".")[0]
        if key not in shots or not re.fullmatch(r"[0-9]{2,}\.[1-9][0-9]*", ident) or phase not in ("首","动","落"):
            report("DT504", key, "无效复演号或相位 "+ident, "用源镜.序号，指定首、动或落")
            continue
        pos = tuple(map(int, ident.split(".")))
        if pos <= last or (key in offsets and offsets[key][0] > "首动落".index(phase)):
            report("DT504", key, ident+" 相位或编号倒序", "恢复镜内表演次序")
        last = pos
        kind, _, detail = source.partition("=")
        if (kind not in ("剧本","采用","试排") or not detail.strip() or
                (kind == "剧本" and script is not None and detail not in script)):
            report("DT503", key, ident+" 依据不可核实", "剧本逐字摘录，采用写版本，试排写依据")
        if fact == "无" and phase in ("首","落"):
            report("DT502", key, ident+" 起落未绑定事实", "绑定连续性设计中的对应实值")
        if fact != "无":
            try:
                needed = states(fact)
                if phase == "动" or not needed.items() <= facts[key][phase=="落"].items():
                    raise ValueError
            except (KeyError, ValueError):
                report("DT502", key, ident+" 缺起落事实 "+fact, "回查最近有效状态和原镜")
        if hands != "无":
            for part in hands.split("、"):
                hand, _, action = part.partition("=")
                # 同一端点的两行描述也不能把同一只手分给两个动作。
                slot = (key, phase if phase != "动" else ident, hand)
                if (not re.fullmatch(r"[^=、]+[左右]手",hand) or not action or "=" in action
                        or occupied.setdefault(slot, action) != action):
                    report("DT501", key, ident+" 手位冲突 "+part, "分开先后动作，复排接触和空手")
        field = "第一帧画面" if phase=="首" else "画面演变"
        rank = "首动落".index(phase)
        offset = offsets[key][1] if key in offsets and (offsets[key][0]==0)==(rank==0) else 0
        for token in proof.split("→"):
            start = shots[key][field].find(token, offset)
            if start < 0 or not token.strip():
                report("DT502" if phase=="首" else "DT504", key, ident+" 缺失或倒序 "+token, "回原镜核对头向、手位及前后反应")
                break
            offset = start+len(token)
        offsets[key] = (rank, offset)


def interval(raw):
    if not re.fullmatch(NUM+"–"+NUM,raw):
        raise ValueError("区间须用起秒–止秒 "+raw)
    return tuple(map(Decimal, raw.split("–")))


def windows(scope, spans):
    """返回按源镜绑定的时段。拆段的复演项由全场校验负责判重、查漏。"""
    limits = {row["源镜号"]: (i, a, b) for i,(a,b,row) in enumerate(spans,1)}
    result = {}
    for ident, key, visible, beat, minimum, prior in records(scope, PREP):
        if key not in limits or ident.split(".")[0] != key.rstrip("abcdefghijklmnopqrstuvwxyz"):
            raise ValueError(ident+" 复演时段错镜 "+key)
        index, start, end = limits[key]
        a,b = interval(visible)
        x,y = interval(beat)
        if not start <= a <= x < y <= b <= end:
            raise ValueError(f"{ident} 动作 {beat} 不在可见区间 {visible} 或执行镜 {start}–{end} 内")
        if not re.fullmatch(NUM, minimum) or not 0 < Decimal(minimum) <= y-x:
            raise ValueError(ident+" 动作时间短于最低可读时长或最短秒无效")
        if not re.fullmatch(r"[0-9]{2,}\.[1-9][0-9]*",ident):
            raise ValueError(ident+" 复演编号错误")
        if prior != "无" and (prior not in result or result[prior][2] > x):
            raise ValueError(ident+" 早于前置完成或前置不存在 "+prior)
        result[ident] = (index,x,y,Decimal(minimum),a,b)
    return result


def prep(source, groups, errors, review):
    try:
        required = records(source, DIRECTOR)
        actual = []
        phases = {r[0]: r[2] for r in required}
        for group, scope, spans in groups:
            slots = windows(scope, spans)
            actual.extend(slots)
            drift = re.findall(r"(?m)^- 切点试偏移 ([^\n]+)$",scope)
            if slots and (len(drift)!=1 or not re.fullmatch(NUM,drift[0]) or Decimal(drift[0]) <= 0):
                raise ValueError(group+" 须注明正数切点试偏移")
            for ident,(n,x,y,need,a,b) in slots.items():
                start = spans[n-1][0]
                if phases.get(ident) == "首" and x != start:
                    raise ValueError(ident+" 起幅须从切点可见")
                if start and y-max(x,a,start+Decimal(drift[0])) < need:
                    review.append(f"HP503 {group} {ident} 延迟切入 {drift[0]} 秒后读不完，复核剪点")
            if slots:
                for picture in re.findall(r"(?m)^\|(Picture [0-9]+)\|[^\n]*不入戏",scope):
                    if "- 参考排除 "+picture+"｜" not in scope:
                        errors.append("HM502 "+group+" 未登记排除项 "+picture)
                if re.search(r"出向挂\s*3\s*秒(?:站位)?尾镜",scope) and not tail_items(scope):
                    errors.append("HM503 "+group+" 未列明尾镜复核项")
            for _,_,row in spans:
                desc = row.get("执行说明","")
                if sum(bool(re.search(p,desc)) for p in ("摇|俯仰","降机|升机|横移|推近","移焦|换焦")) >= 3:
                    review.append("HP501 "+group+" "+row["源镜号"]+" 复合运镜，复核可见时间或简化")
        if [r[0] for r in required] != actual:
            raise ValueError("复演时段须逐项承接导演复演号，检查漏项、重复和倒序")
    except ValueError as exc:
        errors.append("HP502 "+str(exc))


def tail_items(scope):
    return re.findall(r"(?m)^- 尾镜复核 ([^\n]+)$",scope)


def prompt(plan, scope, spans, shots, header, sections):
    """只在指定 Shot 内查逐字证据，摘要、保真段和其他镜不能代替。"""
    errors = []
    try:
        slots = windows(scope, spans)
        whole = {row["源镜号"] for _,_,row in spans}
        declared = {r[0]:r[2] for r in records(plan,DIRECTOR)}
        required = {k for k in declared if k.partition(".")[0] in whole}
        if not required <= slots.keys() or not slots.keys() <= declared.keys():
            raise ValueError("上游复演号与当前执行镜不匹配")
    except ValueError as e:
        return ["HP502 "+str(e)]
    if not slots:
        return []
    anchors = re.findall(r"(?m)^<!-- 复演 (\S+) (.+?) -->$",header)
    if [a for a,_ in anchors] != list(slots):
        return ["HM501 复制区外复演证据须按时段表逐项提供，不得漏项、重复或换序"]
    offsets = {}
    for ident, proof in anchors:
        n,x,y,*_ = slots[ident]
        body = shots.get(n,"")
        pos = body.find(proof,offsets.get(n,0))
        if pos < 0 or len(proof.split()) < 3:
            errors.append(f"HM501 {ident} Shot {n} 缺原句或动作倒序 {proof}")
            continue
        offsets[n] = pos+len(proof)
        stamps = [Decimal(m)*60+Decimal(s) for m,s in re.findall(r"(\d\d):(\d\d(?:\.\d+)?)",body[:pos+len(proof)])]
        if declared[ident]=="首":
            if x != spans[n-1][0] or any(t>x for t in stamps):
                errors.append(f"HM501 {ident} 起幅证据移到了新动作之后")
        elif not stamps or not x <= stamps[-1] <= y:
            errors.append(f"HM501 {ident} 核对动作所在时码 {x}–{y}")
    risk = re.findall(r"(?m)^- 参考排除 (Picture [0-9]+)｜([^｜\n]+)｜([^｜\n]+)$",scope)
    marked = set(re.findall(r"(?m)^\|(Picture [0-9]+)\|[^\n]*不入戏",scope))
    if not marked <= {r[0] for r in risk} or len(risk)!=scope.count("- 参考排除 "):
        errors.append("HM502 上传表有排除项，须核对图号、风险和当前正向状态")
    for picture,reason,expected in risk:
        line = next((r for r in sections.get("retention_analysis","").splitlines()
                     if r.startswith("<"+picture+">")),"")
        if expected not in line or "partially_preserved" not in line or reason not in header:
            errors.append("HM502 "+picture+" 核对参考排除项 "+reason+" 和保真段")
    if re.search(r"出向挂\s*3\s*秒(?:站位)?尾镜",scope):
        pairs = re.findall(r"(?m)^<!-- 尾镜 ([^｜\n]+)｜(.+?)｜(.+?) -->$",header)
        if not pairs or [k for k,_,_ in pairs] != tail_items(scope):
            errors.append("HM503 缺正戏落幅与站位尾镜的逐项对照")
        for _,final,wide in pairs:
            if final not in shots.get(len(spans),"") or wide not in shots.get(len(spans)+1,""):
                errors.append("HM503 正戏末镜或站位尾镜证据缺失 "+final+" / "+wide)
    return errors
