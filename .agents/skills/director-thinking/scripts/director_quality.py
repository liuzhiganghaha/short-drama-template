"""只报告需要复读的文字证据，不代签导演质量。"""
from collections import Counter
import re
from statistics import median

from director_cards import CAMERA

FIELDS = ["第一帧画面", "画面演变", *CAMERA, "声音", "剪辑切点"]
# 姓氏后紧跟身体部位、方位等片段，同时排除本身就是姓名的写法。
def shorthand(rows):
    names = set()
    for row in rows:
        names.update(re.findall(r"(?m)^>\s*([\u4e00-\u9fff]{2,4})(?:（画外）)?：", row["画面演变"]))
        names.update(re.findall(r"(?m)^\*\*([\u4e00-\u9fff]{2,4})（画[^，）]*(?:，面部特写)?）", row["第一帧画面"]))
    initials = "".join(sorted({n[0] for n in names if n not in {"来宾","宾客","众人","客人"}}))
    if not initials:
        return re.compile(r"(?!)")
    return re.compile(rf"(?!(?:{'|'.join(sorted(names))}))[{initials}](?:左|右|脸|肩|手|掌|指|膝|腕|背|头|侧|身|颈|眼|臂|髋|鬓|耳|腰|低眼|起身)|(?:望|看向|仰向|朝向)[{initials}](?=[。，、]|$)")


PACKED = re.compile(r"(?:白|银|黑|红|蓝|灰|粉|紫|绿|黄)(?:缎|纱)?(?:单肩|抹胸|吊带|西装|衬衫|外套)、?(?:盘发|卷发|长发|短发)")


def prose(row, key):
    value = re.sub(r"(?m)^>.*$", "", row[key])
    return re.sub(r"\*\*.*?\*\*|[\s。，、：；！？]", "", value)

def framing_family(row):
    """篇幅只在相近的首帧类型间对照。"""
    frame = row["第一帧画面"]
    if "空镜" in frame.split("\n")[0]:
        return "空镜"
    kinds = re.findall(r"(?m)^\*\*[^*\n]+（画[^，）]*(?:，([^）]+))?）\*\*", frame)
    if len(kinds) > 1 or "群演" in kinds:
        return "多人"
    return (kinds[0] if kinds else "") or "人物"


# 只查机位栏已有、独立首帧可能缺失的信息。取景裁到胸口不等于机高在胸口。
_VIEW_HEIGHT = re.compile(
    r"齐(?:眼|目|腰|肩|胸|膝|头|下巴)|(?:眼睛?|视线|肩膀?|胸口?|腰部?|膝盖?|头顶|桌面|台面)"
    r"(?:等高|齐高|同高|高度|高|平齐)|(?:与|跟|和)[^。；，]{1,12}(?:同高|齐平|等高)|"
    r"机高|高机位|低机位|平视|贴地|鸟瞰|顶视|正俯|俯拍|仰拍|从高处|从低处|低于胸口"
)


def frame_independence(row):
    frame = row["第一帧画面"]
    if "**整体画面：**" not in frame:
        return
    overview = frame.splitlines()[0]
    if re.search(r"微距|极特写|主观视角|主观镜头", overview):
        return
    setup = re.split(r"避开|避免|不要|不采用|而非", row["机位与角度"], 1)[0]
    match = _VIEW_HEIGHT.search(setup)
    if match and not _VIEW_HEIGHT.search(overview):
        yield (f"镜头{row['编号']} 第一帧整体画面未识别出观察高度，机位栏有「{match[0]}」。"
               "单看首帧核对高度与俯仰，已有等价表达可保留。")


def framing_warning(row):
    """只提醒明确的构图风险，判断权留给复看者。"""
    setup = "。".join(row[k] for k in ("景别", "构图与焦点", "运镜"))
    if not re.search(r"腰上|腰部以上|胸上|胸部以上|半身", setup):
        return
    if not re.search(r"始终|全程|守住|固定|不动", setup):
        return
    if re.search(r"下摇|俯摇|下移|拉远|全身|倒影|镜中|反射|(?:脚|鞋).{0,4}抬[到至](?:腰|胸|脸)", setup + row["画面演变"]):
        return
    before_cut = re.split(r"下(?:一)?镜|切到|切向|切入|切至|转到|后镜", row["剪辑切点"], 1)[0]
    if re.search(r"画外|声响|听到|听见|脚步声|不见|看不到|不入画", before_cut):
        return
    if re.search(r"(鞋尖|脚尖|脚跟|鞋跟|右脚|左脚).{0,8}(离地|抬起|落地|跨过|可见|入画)", before_cut):
        yield f"镜头{row['编号']} 取景与切点可能冲突，核对腰上画框能否看见脚部动作，或确认仅由下一镜交代"


def review(rows):
    rows = list(rows)
    fragment = shorthand(rows)
    for row in rows:
        n = row["编号"]
        yield from frame_independence(row)
        yield from framing_warning(row)
        yield from check_shortcuts(row)
        for field in FIELDS:
            value = re.sub(r"(?m)^>.*$", "", row[field])
            match = fragment.search(value) or PACKED.search(value)
            if match:
                yield f"镜头{n} {field} 疑似速记「{match[0]}」，核对全名、动作归属及完整语句"
        thin = [k for k in [*CAMERA, "声音", "剪辑切点"] if len(prose(row,k)) <= 12]
        if len(thin) >= 5 and framing_family(row) in {"人物", "多人"}:
            yield f"镜头{n} 多栏同时简写（{'、'.join(thin)}），复排观察位置、声源和切出状态"
        # 仅提示显式省略，避免要求静镜、空镜机械填满五项。
        evolution = re.sub(r"(?m)^>.*$", "", row["画面演变"])
        if re.search(r"(?:详见|参见|见|同|参考|按)[「【]?(?:运镜|摄影与灯光|机位与角度|构图与焦点|光影|剪辑切点)(?:栏|节|部分|说明|[」】。，、]|$)|^\s*(?:同上|略|接上镜)[。\s]*$", evolution):
            yield f"镜头{n} 画面演变 疑似省略过程，仅用首帧和演变复放，核对五项变化和跨镜情绪"
        frame = row["第一帧画面"]
        if frame.count("**情绪与表情：**") >= 2 and len(prose(row,FIELDS[0])) < 150:
            yield f"镜头{n} 第一帧画面 多人描述集中压缩，逐人复原距离、接触和表情"
        if len(prose(row,"画面演变")) < 30 and row["画面演变"].count(">") >= 2:
            yield f"镜头{n} 画面演变 对话密集，核实听者反馈和说者调整"
    for key in FIELDS:
        counts = Counter(prose(r,key) for r in rows)
        for value,count in counts.items():
            if value and count >= 3:
                ns = "、".join(r["编号"] for r in rows if prose(r,key)==value)
                yield f"镜头{ns} {key} 重复相同描述，核对是否确实共用"
    yield from trend_warnings([("", row) for row in rows], "场内")


# 只匹配整行空泛替代语。正常的“延续窗光，右脸经过门框时转暗”不会命中。
_SHORTCUT = re.compile(
    r"(?:同上|同前|如前|略|略写|照旧|不变|保持一致|正常表演|自然反应|"
    r"(?:其余|均|基本)?(?:沿用|延续|接|同|承接|参见|参考|见|保持)"
    r"(?:上|前|上一|前一)(?:镜头|镜|拍|场)(?:一致|不变|即可)?)"
)
_GENERIC = {
    "光影": "自然光 柔和自然光 电影感灯光 氛围光 光影自然",
    "声音": "环境声 环境音 现场声 自然环境声",
    "剪辑切点": "动作结束 动作结束后切 切下一镜 自然切换 说完切",
    "运镜": "推近 推进 缓慢推进 缓慢推近 跟拍",
    "机位与角度": "正面 平视 俯拍 仰拍",
    "画面演变": "人物正常表演 情绪延续 人物继续对话 继续对话",
}


def check_shortcuts(row):
    for key in FIELDS:
        lines = re.sub(r"(?m)^\s*>.*$", "", row[key]).splitlines()
        for raw in lines:
            line = re.sub(r"^\s*(?:-\s*)?\*\*[^*]+[：:]\*\*", "", raw)
            line = line.strip(" \t。…,.，！")
            if _SHORTCUT.fullmatch(line):
                yield f"镜头{row['编号']} {key} 「{raw.strip()[:48]}」疑似用引用代替本镜内容，核对能否独立执行"
                break
        if prose(row, key) in _GENERIC.get(key, "").split():
            yield f"镜头{row['编号']} {key} 只有「{prose(row, key)}」，核对本镜具体依据，简洁但成立可保留"


def trend_warnings(positions, scope):
    """按播放顺序比较首尾两段。位置为（场号，已通过结构解析的镜头卡）。"""
    groups = {}
    for position in positions:
        groups.setdefault(framing_family(position[1]), []).append(position)
    for family, items in groups.items():
        if scope == "跨场" and len({scene for scene, _ in items}) < 2:
            continue
        yield from _family_trend(items, scope + family)


def _family_trend(positions, scope):
    if len(positions) < 6:
        return
    width = len(positions) // 3
    early, late = positions[:width], positions[-width:]

    def label(item):
        scene, row = item
        return (f"场{scene}" if scene else "") + "镜头" + row["编号"]

    def typical(items, key):
        return median(len(prose(row, key)) for _, row in items)

    changes = []
    for key in FIELDS:
        start, end = typical(early, key), typical(late, key)
        # 小幅绝对变化不报。单镜短句不作为趋势证据。
        if end < .6 * start and start - end >= 8:
            changes.append(f"{key} {start:g}→{end:g}")
    if changes:
        yield (f"{scope}后段篇幅下降，{label(early[0])}至{label(early[-1])} 对照 "
               f"{label(late[0])}至{label(late[-1])}，正文字符中位数（{'、'.join(changes)}）。"
               "按同类镜头复读，核对是否漏写，勿按字数补齐。")


def review_episode(scenes):
    """只比较本次选中的 v5 场，场号相同的镜号不能跨场混用。"""
    positions = [(scene, row) for scene, rows in scenes for row in rows]
    if len({scene for scene, _ in positions}) < 2:
        return
    yield from trend_warnings(positions, "跨场")
    for key in FIELDS:
        groups = {}
        for scene, row in positions:
            value = prose(row, key)
            if len(value) >= 12:
                groups.setdefault(value, []).append((scene, row["编号"]))
        for value, hits in groups.items():
            if len(hits) >= 3 and len({scene for scene, _ in hits}) >= 2:
                sample = "、".join(f"场{s}镜头{n}" for s, n in hits[:4])
                yield f"跨场 {key} 相同描述共{len(hits)}处（{sample}）「{value[:30]}」，核对现场或表演是否确实相同"


def review_references(body):
    """只检查记录完整性，出处真伪需另行核对。"""
    header = re.split(r"(?m)^###\s*镜头?\s*\d", body, maxsplit=1)[0]
    rows = re.findall(r"(?m)^- 研究片段｜(.*)$", header)
    if '影视创作参考' not in header or not rows:
        return ['缺影视创作参考或研究记录，全部舍弃也要列出查阅依据']
    issues = []
    intro = header.split('影视创作参考', 1)[1].split('- 研究片段｜', 1)[0]
    decision = intro.partition('**研究取舍**')[2].strip()
    if not decision:
        issues.append('缺研究取舍，请说明跨作品比较对本场设计的实际影响')
    elif '待核' in decision:
        issues.append('研究取舍有待核内容，请人工确认研究缺口')
    for index, row in enumerate(rows, 1):
        parts = [x.strip() for x in row.split('｜')]
        patterns = [r'镜号\s*\d+', r'《.+?》.*(?:导演|创作者)\s*\S+', r'场面\s*\S+',
                    r'(?:看原片|看分镜|读访谈|读分析).*\[[^\]]+\]\((?:https?://|/|\.\.?/)\S+',
                    r'拍法\s*\S+', r'(?:采用|改造|舍弃)\s*\S+']
        if len(parts) != len(patterns) or '待核' in row or not all(
                re.match(pattern, part) for pattern, part in zip(patterns, parts)):
            issues.append(f'影视创作参考第{index}条待核，请按模板检查镜号、作品导演、场面、查阅依据、拍法及取舍')
    return issues
