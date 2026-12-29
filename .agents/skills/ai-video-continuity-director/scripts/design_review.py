"""导演内部的三案比选与反事实对照。只检查结构和可定位证据，效果交由导演复演。"""

import re
from difflib import SequenceMatcher


def read_beats(report):
    return [[cell.strip() for cell in line.split("｜")[1:]]
            for line in report.splitlines() if line.startswith("戏段｜")]


def leaked_records(text):
    return re.search(r"(?m)^\s*(?:[-*>]\s*)?(?:\[[x ]\]\s*)?(?:比选|试拍|定案|导演选择)｜", text)


def exploration_sheet(beats):
    yield "逐段三案比选。试拍｜段号案号｜核心声画短语｜拍法｜悬念｜情绪｜信息揭示｜前后呼应"
    yield "定案填所选编号（如 01C），后两格按其余案号字母顺序分别写具体取舍。选中短语须原样落在原镜。可改选后重验。"
    for i, (fact, target) in enumerate(beats, 1):
        yield f"比选｜{i:02}｜{fact}｜{target}"
        for letter in "ABC":
            yield f"试拍｜{i:02}{letter}｜｜｜｜｜｜"
        yield f"定案｜{i:02}｜｜"


def normalize(value):
    return re.sub(r"[\W_]+", "", value).lower()


def comparable(value):
    # 排除只改案号、器材、景别、秒数和标点的副本。
    value = re.sub(r"(?:方案|拍法|试拍)?[ABC甲乙丙一二三](?=[案、.：:])|方案[ABC一二三]", "", value)
    value = re.sub(r"\d+(?:\.\d+)?\s*(?:毫米|mm|秒|帧)?|[大中近远全特]+景|特写", "", value, flags=re.I)
    return normalize(value)


def same_plan(a, b):
    a, b = comparable(a), comparable(b)
    return a == b or (min(len(a), len(b)) >= 6 and SequenceMatcher(None, a, b).ratio() >= 0.9)


EMPTY = re.compile(
    r"(?:更好|更加|更强|更弱|更多|更少|一样|无变化|没有变化|没有影响|毫无影响|没有损失|"
    r"无损失|无区别|没有区别|无差别|没有差别|没区别|无影响|毫无区别|没有任何区别|"
    r"效果相同|不受影响|待补充?|待填写?|同上|略|不适用|无|通过|合格|正常|无需修改|"
    r"悬念|情绪|信息揭示|前后呼应|一致|保持|不变|增强|加强|减弱|提升|降低|减少|"
    r"和|与|也|都|会|变得|变弱|下降|变差|变少|大幅|明显|丧失|削弱|受损|"
    r"观众|体验|表现力|吸引力|节奏感|代入感|原样|照旧|照拍|改为|按原稿|原剧情|原来|拍法|原镜|原剧本|删掉|去掉|设计|更有|缺少|损失|"
    r"失去|力度|增加|强烈|紧张|感人|突出|丰富|自然|清晰|合理|电影感|感染力|张力|效果|了|[abc\d])+"
)


def concrete(value, minimum=4):
    clean = normalize(value)
    return (len(clean) >= minimum and not EMPTY.fullmatch(clean)
            and not re.search(r"〈.*〉|待填|待补|待核|退回重写|未通过", value))


def read_choices(report, beats):
    """勘景签收和逐镜复核共用。序号和原文一起定位，允许相同台词多次出现。"""
    rows = [[v.strip() for v in line.split("｜")] for line in report.splitlines()
            if line.startswith(("比选｜", "试拍｜", "定案｜"))]
    errors, choices = [], {}
    previous_sets = set()
    if not beats or len(rows) != 5 * len(beats):
        return ["勘景 每个戏段须依次有比选、试拍 A/B/C、定案五行，缺项或多填须重做三案比选"], {}
    for i, (fact, target) in enumerate(beats, 1):
        title, *options, decision = rows[5*(i-1):5*i]
        prefix = f"勘景 戏段{i:02}「{fact}」"
        if title != ["比选", f"{i:02}", fact, target]:
            errors.append(prefix + " 比选与构思不符，按原转折重新比选")
        ids = [f"{i:02}{k}" for k in "ABC"]
        plans = {}
        for key, row in zip(ids, options):
            if len(row) != 8 or row[:2] != ["试拍", key]:
                errors.append(prefix + f" 试拍{key}缺项、重复或错序")
                continue
            core, plan, *axes = row[2:]
            if (not concrete(core, 3) or core not in plan or not concrete(plan, 6)
                    or not comparable(core) or comparable(core) == comparable(plan)):
                errors.append(prefix + f" {key}须将核心声画短语落实为具体拍法")
            for axis, value in zip(("悬念", "情绪", "信息揭示", "前后呼应"), axes):
                if not concrete(value) or normalize(value) in (normalize(plan), normalize(core)):
                    errors.append(prefix + f" {key}的{axis}缺具体效果")
            if len(set(map(normalize, axes))) != 4:
                errors.append(prefix + f" {key}四项效果重复，须分项比较")
            for other, (old_core, old_plan, old_axes) in plans.items():
                if (comparable(core) == comparable(old_core) or same_plan(plan, old_plan)
                        or list(map(normalize, axes)) == list(map(normalize, old_axes))):
                    errors.append(prefix + f" {key}与{other}缺实质差异，退回重新试拍")
            plans[key] = (core, plan, axes)
        # 同一母题可以重现，整套拍法和评价原样移植到另一个转折时须重新比选。
        current = frozenset(tuple(map(normalize, row[2:])) for row in options)
        if current in previous_sets:
            errors.append(prefix + " 照搬另一段三案，按本段转折重新比选")
        previous_sets.add(current)
        if (len(decision) != 4 or decision[0] != "定案" or decision[1] not in plans
                or not all(concrete(v, 5) for v in decision[2:])
                or same_plan(*decision[2:])):
            errors.append(prefix + " 定案须选本段有效方案并分别说明与另两案的取舍")
            continue
        key = decision[1]
        choices[key] = plans[key][0]
    return errors, choices


NO_LOSS = re.compile(
    r"(?:没有|并无|毫无|无|没)(?:任何|明显|具体|实质性?|什么)?(?:损失|变化|区别|差别|影响|改变)"
    r"|完全相同|并不影响|不影响(?:观众|观看|剧情)|可有可无|无关紧要"
)


def counterfactual_errors(core, baseline, effect, loss):
    if not concrete(baseline, 5) or same_plan(core, baseline) or normalize(baseline) == normalize(effect):
        yield "撤去选中声画后须给出保留剧情的另一种可行拍法"
    if (not concrete(loss, 5) or same_plan(loss, effect) or same_plan(loss, baseline)
            or NO_LOSS.search(normalize(loss))):
        yield "反事实检验无具体损失，退回本段重新设计"
