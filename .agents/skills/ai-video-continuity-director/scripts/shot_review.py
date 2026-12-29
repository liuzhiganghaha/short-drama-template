"""逐镜核实首帧、镜头运动、焦点、表演与采用剧情。只验可定位的证据。"""
import argparse
import hashlib
import re
from pathlib import Path

from design_review import read_beats, read_choices, counterfactual_errors
from director_lint import scene_text
from director_cards import read_cards, V5, spoken, sequence

# 允许定镜、留白、过程中的静止和物件主导的画面。
VIEW = re.compile(
    r"(?:机位|镜头|镜身|机身|摄影机|画框|画幅|取景|构图).{0,10}?"
    r"(?:不动|不变|固定|不跟|停|锁|守|随|跟|推|拉|摇|移|退|升|降|绕|俯|仰|让开|靠近|刹住)"
    r"|固定(?:机位|镜头|构图|拍摄)|定机|不动镜|定镜|锁住构图|守住构图|横摇|下摇|上摇|俯摇|跟拍|推近|拉远|横移|后移|移镜|变焦|摇向|跟移")
FOCUS = re.compile(r"焦点|景深|焦面|跟焦|移焦|拉焦|对焦|合焦|焦外|清晰|清楚|能读|近清远|同清|退虚|转虚|略虚|清亮|虚化|虚开|失焦|看清|读清|辨出|清焦|轮廓分明|虚实|一片黑|全黑|锐利|锐度|虚焦|轻虚|柔焦|模糊|朦胧")
PLACEHOLDER = re.compile(r"(?:同上|照旧|正常|合格|已核|通过|按原剧本|按剧本|按原稿|按原镜|沿用原稿|照演|略|见后文|无误|符合要求|已检查|待补|待核|无需|不适用|检查|完成|已|复核|确认|没问题|一致|正确|无)+")
TITLE = re.compile(r"^\*\*([^*（）]+)（画[左中右]([^）]*)）\*\*$", re.M)


def narration(card):
    return re.sub(r"(?m)^\s*>.*$", "", card["画面演变"]).strip()


def performance(fragment):
    """排除单纯的器材说明、套话和发声标签。演法是否合戏仍须对照原文判断。"""
    for part in re.split(r"[，。！？；\n]", fragment):
        part = part.strip()
        if not part or PLACEHOLDER.fullmatch(part):
            continue
        if VIEW.search(part) or FOCUS.search(part):
            continue
        if re.fullmatch(r"(?:按|照|沿用|继承|照搬)?.{0,4}(?:剧情|原稿|剧本|演法|表演|反应)(?:自然|真实|正常|照演|不变|即可|到位)?", part):
            continue
        if not re.fullmatch(r".{0,3}(?:开口|说|说话|回答|喊|问)(?:道)?", part):
            return True
    return False


def frame_fields(card):
    lines = [s.strip() for s in card["第一帧画面"].splitlines() if s.strip()]
    subjects = []
    for line in lines[1:-1]:
        heading = TITLE.fullmatch(line)
        if heading:
            subjects.append((heading[1], []))
        elif subjects and line.startswith("- **"):
            label, _, value = line[4:].partition("：**")
            subjects[-1][1].append((label, value.strip()))
    return (lines[0].partition("：**")[2].strip(), subjects, lines[-1].partition("：**")[2].strip())


def subject_errors(subjects, evidence):
    """按画内主体和实际字段一一核对，两个角色不能共用一条证据。"""
    groups = evidence.split("／")
    if len(groups) != len(subjects):
        yield "须逐个核对首帧主体 " + "、".join(name for name, _ in subjects)
        return
    for (name, fields), group in zip(subjects, groups):
        who, _, quotes = group.partition("＝")
        parts = quotes.split("＋")
        if who.strip() != name or len(parts) != len(fields):
            yield f"{name}须按画内字段顺序分别举证 " + "、".join(k for k, _ in fields)
            continue
        for (label, value), quote in zip(fields, parts):
            quote = quote.strip()
            clean = re.sub(r"[\W_]+", "", quote)
            if len(clean) < 2 or PLACEHOLDER.fullmatch(clean) or quote not in value:
                yield f"{name}的{label}缺少本字段证据"


POSITION = re.compile(r"画[左中右]|[左右][边侧前后上下半端沿缘]|前景|中景深|后景|远处|正中|居中|中间|中央|下沿|上沿|左下角|右下角|左上角|右上角")
DEPTH = re.compile(r"前景|近景处|中层|中间层|中景深|后景|背景|远处|近处|[左右][前后]|[身肩背][前后]|[前后]方|[前后]排|[前后]侧|[前后]半步|[一两几半]步|并排|同一平面|同一排|相隔|贴着|紧挨|遮|挡|相贴")
POSE = re.compile(r"朝|向|面[对朝]|背[靠对]|转|侧[身脸]|站|坐|蹲|跪|倚|靠|贴|搭|托|握|抓|攥|压|垂|抱|扶|夹|挡|望|盯|看|抬|低头|落在|伸|横|斜|停|立|趴|卧|扣|扣住|挨|抵|持|提|举|露|摆|悬|俯|仰|枕|放|挂|卡在|占|探")


def placement_errors(view, heads, opening=False):
    if "空镜" in view and not heads:
        if opening and not re.search(r"用户(?:明确)?(?:指定|要求)空镜", view):
            yield "未经明确要求不得空镜开场，首帧直接摆入本拍主体"
        return
    if not POSITION.search(view) or not POSE.search(re.sub(r"镜头|机位|朝门拍|看向展板|横看|斜看|平视|俯看|略带门端", "", view)):
        yield "缺可见站位，先写主体在画面何处、朝向或物态，不能只列摄影参数"
    if len(heads) > 1 and not DEPTH.search(view):
        yield "多个主体缺纵深、间距或遮挡关系"
    for name, kind in heads:
        if "群演" in kind:
            continue
        clauses = [part for part in re.split(r"[。！？；]", view) if name in part]
        if not any(POSITION.search(part) for part in clauses):
            yield f"缺{name}的首帧站位，须在整体画面或本段入点写出名称和方位"


def group_blockers(plan, cards):
    """首组与所有组界都应能从该段定位，不拿原镜起态冒充续段。"""
    from check_handoff import timeline
    by_number = {c["编号"]: c for c in cards}
    chunks = re.split(r"(?m)^### 生成组 (\d+[A-Z]+)\b", plan)
    for i in range(1, len(chunks), 2):
        group, block = chunks[i:i+2]
        rows = timeline(block)
        if not rows:
            yield group, "缺少组内执行镜"
            continue
        shot = rows[0][2]["源镜号"]
        tag = r"场首" if i == 1 else r"入点 [^｜\n]+"
        start = re.search(r"(?m)^- " + tag + r"｜([^\n]+)$", block)
        if not start:
            yield group, f"{shot} 缺本组首帧站位，补场首或入点"
            continue
        card = by_number[re.sub("[a-z]$", "", shot)]
        continuation = shot[-1] in "bcdefghijklmnopqrstuvwxyz"
        heads = [] if continuation else TITLE.findall(card["第一帧画面"])
        if continuation and "空镜" not in start[1] and not DEPTH.search(start[1]):
            yield group, f"{shot} 续段须重新交代断点的实际空间关系"
        for msg in placement_errors(start[1], heads, opening=True):
            yield group, f"{shot} {msg}"


def dialogue_windows(cards):
    """逐句区分开口提示与发声后的承接。允许切到下一镜才看到反应。"""
    for i, c in enumerate(cards):
        parts = re.split(r"(?m)^[ \t]*>[ \t]*([^\n]+)", c["画面演变"])
        for j in range(1, len(parts), 2):
            key = f"说听{c['编号']}.{j//2 + 1}"
            actor, words = spoken("> " + parts[j])[0]
            response = parts[j + 1]
            if j + 2 == len(parts) and i + 1 < len(cards):
                response += "\n" + cards[i + 1]["画面演变"].split(">")[0]
            yield key, actor, words, parts[j - 1], response


def source_errors(cards, story):
    """只自动解读采用稿中独立成行的姓名加中文引号式对白。"""
    lines = re.findall(r'(?m)^[ \t]*([^：:\s“”]{1,16}?)(?:（画外）)?：\s*“([^”\n]+)”[ \t]*$', story)
    if not lines:
        return
    actual = sequence([pair for c in cards for pair in spoken(c["画面演变"])])
    expected = sequence(lines)
    if expected != actual:
        index = next((i for i, (a, b) in enumerate(zip(expected, actual)) if a != b),
                     min(len(expected), len(actual)))
        yield f"采用剧情第 {index+1} 个对白字符或说话人不符，核对原话、标点、顺序及遗漏"


def blockers(cards):
    """可重复判别的硬伤。指明重写位置，不靠长度或镜头花样判定。"""
    known = {name for c in cards for name, typ in TITLE.findall(c["第一帧画面"])
             if not re.search("群演|道具", typ) and not re.search("[与和、]", name)}
    for c in cards:
        n, frame, action = c["编号"], c["第一帧画面"], narration(c)
        overview, _, _ = frame_fields(c)
        heads = TITLE.findall(frame)
        for message in placement_errors(overview, heads, opening=n == "01"):
            yield n, message
        for field in ("景别", "机位与角度", "运镜", "构图与焦点", "光影", "声音", "剪辑切点"):
            detail = c[field].strip(" 。！")
            if PLACEHOLDER.fullmatch(detail) or re.fullmatch(
                    r"(?:电影感|高级感|氛围感|自然|正常|适当|缓慢|常规|标准|合理|唯美|精美|随剧情|同前镜|见上文)+"
                    r"(?:构图|运镜|切换|过渡|推进|推近|光影|光线|声音|拍摄|切镜|剪辑)?", detail):
                yield n, f"{field}只有空泛说明，补实际可见或可听的执行内容"
        seconds = float(c["自然预估时长"].removesuffix("秒"))
        for wait in re.finditer(r"(?:等|停留|停顿|静止|保持|留足|停足|等满|等足|定格)\s*([一二两三四五六七八九十]|\d+(?:\.\d+)?)\s*秒", action):
            duration = wait[1].replace("两", "二")
            duration = "一二三四五六七八九十".index(duration)+1 if duration in "一二三四五六七八九十" else float(duration)
            if duration > seconds:
                yield n, f"明确等待 {duration} 秒超过本镜 {seconds:g} 秒，重排实际时间"
        for key, actor, words, before, _ in dialogue_windows([c]):
            if not before.strip():
                yield n, f"{key} {actor}「{words}」缺本句开口演法"
        if not FOCUS.search(frame) and "空镜" not in overview:
            yield n, "首帧未说明可辨与虚实范围"
        for heading in re.finditer(r"^\*\*([^*（）]+)（画([左中右])", frame, re.M):
            name, side = heading.groups()
            # 只核对明确陈述的本体位置，忽略“看向画右”和肢体在画框里的方向。
            placed = re.search(r"(?:^|[，。])" + re.escape(name) + r"(?:已)?(?:站|坐|跪|蹲|停|靠)?在画([左中右])", overview)
            if placed and placed[1] != side:
                yield n, f"{name}在整体画面和主体标题的站位矛盾，核对画面左右"
        for name, typ in heads:
            parts = re.split(r"[和与、]", name)
            if sum(p in known for p in parts) > 1 or ("群演" in typ and name in known):
                yield n, f"把{name}按画内可见部分分别写成主体"
        if (re.search(r"中景|中全景|全景|裁至肘|裁至腰", overview)
                and heads and all("面部特写" in t for _, t in heads)):
            yield n, "首帧全员面部特写与整体裁切冲突，核对上身和手部"
        if re.search(r"(?:截|裁|下沿|自头)(?:在|到|至|收在)(?:大腿|小腿|腰部)", overview):
            if re.search(r"(?m)^- \*\*(?:造型与站位|局部位置)：\*\*[^。]*(?:脚尖|双脚)(?:仍|还|已)?(?:指|朝|落)", frame):
                yield n, "脚在裁切外，改写画内重心，脚位留给状态表"
        if re.search(r"(?m)^- \*\*动作与持物：\*\* *(?:按原稿|同前|照旧|随剧情)[。 ]*$", frame):
            yield n, "首帧缺实际持物或接触状态"
        if not VIEW.search(action):
            yield n, "第二节缺少镜头如何运动或保持的可定位描述"
        if not FOCUS.search(action):
            yield n, "第二节缺少焦点保持或转移过程"
        if not performance(action):
            yield n, "第二节缺少可拍的表演、反应或物态，台词和摄影说明不能代替"
        if re.fullmatch(r"(?:全程|始终)?(?:固定|机位固定|固定机位|定机|镜头固定|构图不动)[。 ]*", c["运镜"]):
            if re.search(r"(?:镜头|机位|摄影机)(?![^。，“”]{0,10}[不没])[^。，]{0,10}(?:推近|横移|后移|横摇|下摇|俯摇|拉远)", action):
                yield n, "第二节移动与第三节固定冲突，重新核对起停"
        if re.search(r"(?:表演|演法|反应|镜头|运镜|焦点)(?:按|照|见|同|沿用|参见)(?:原稿|剧情|剧本|上文|第三节|下文|前镜)", action):
            yield n, "第二节引用其他章节代替演法或拍法"
        if re.search(r"横摇|下摇|上摇|摇向|俯摇", c["运镜"]) and not re.search(r"摇|俯|仰|转向|向.{0,5}转|带向|镜头.{0,10}跟", action):
            yield n, "第三节有摇镜，第二节缺运动过程"
        if re.search(r"后移|后退|跟退|横移|前移|推近|跟进", c["运镜"]) and not re.search(r"退|移|推|拉|跟|让开|靠近", action):
            yield n, "第三节有机位移动，第二节缺运动过程"
        if re.search(r"移焦|拉焦|焦点从.{1,25}(?:移到|交给|转到)", c["构图与焦点"]):
            if not re.search(r"移焦|拉焦|焦点.{0,28}(?:移|到|交|换|转|回)|变清|退虚|虚实互换|清晰处.{0,20}(?:移|转|落|回)", action):
                yield n, "第三节要求移焦，第二节需写触发与去处"
        if re.search(r"(?m)^(?:[\u4e00-\u9fff]{1,10})?(?:说|开口|回答|喊|问)(?:道)?[。！：:]?\s*\n\s*>", c["画面演变"]):
            yield n, "对白只有发声标签，补说话对象、演法和听者本拍反应"


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


# 原稿先于镜头。每个转折独立核对，避免一条握手证据同时顶替脸上的反应。
# 自动列出常见明确动作。未匹配的表演由导演在同一清单补行。
BEATS = {
    "收笑": (r"笑(?:意|容)?(?:已经|渐渐|慢慢|一下子|一下)?(?:收|没了|褪|消失|僵|凝住|淡去)|收(?:起|住|了)?笑",
             r"脸|眼|嘴|唇|笑|颊", r"收|落|敛|合|抿|褪|消|僵|凝|淡|停|压|平"),
    "手劲": (r"(?:握紧|攥紧|松开|松了)(?=.{0,8}(?:手|指))", r"手|指|掌|拳", r"扣|握|攥|拢|压|紧|松|放|滑|开"),
    "愣怔": (r"怔了|愣了|一怔|一愣", r"目光|脸|眼|眉|嘴|唇|神情", r"停|凝|滞|僵|愣|怔|顿"),
    "摇头": (r"摇头", r"头|脸|眼|下颌", r"摇|摆|甩"),
    "落泪": (r"(?:眼泪|泪珠|泪水).{0,6}(?:掉|滚|落|滑|流)", r"眼|脸|泪|颊|下颌", r"落|掉|滑|滚|流"),
}


def acting_cues(story):
    for line in story.splitlines():
        if line.startswith("#") or re.match(r"^[^：:]{1,16}[：:]\s*“", line):
            continue
        for phrase in re.split(r"[，。！？；]", line):
            for kind, (pattern, _, _) in BEATS.items():
                if re.search(pattern, phrase):
                    yield kind, phrase.strip()


def acting_errors(cards, story, report):
    pending = list(acting_cues(story))
    prior, used = (0, 0), set()
    names = {name for card in cards.values() for name, _ in TITLE.findall(card["第一帧画面"])}
    for line in report.splitlines():
        if not re.match(r"^- \[.\] 表演｜", line):
            continue
        fields = [x.strip() for x in line[6:].split("｜")[1:]]
        if len(fields) != 10 or not line.startswith("- [x] ") or any(
                not x or PLACEHOLDER.fullmatch(x) for x in fields):
            yield "表演核验缺项或未签收"
            continue
        kind, fact, actor, trigger, n, span, start, change, focus, result = fields
        key = f"{actor}「{fact}」镜{n}"
        cue = (kind, fact)
        if cue in pending:
            if cue != pending[0]:
                yield key + " 未按原剧情次序核验"
            pending.remove(cue)
            named = max((x for x in names if fact.startswith(x)), key=len, default="")
            if named and named != actor:
                yield key + " 表演主体应为" + named
        elif kind != "补录" or len(fact) < 2 or fact not in story:
            yield key + " 原剧情表演依据重复或错位"
            continue
        card = cards.get(n)
        times = re.fullmatch(r"(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)", span)
        if not card or not times:
            yield key + " 缺有效正戏镜号或镜内秒区间"
            continue
        a, b = map(float, times.groups())
        if not 0 <= a < b <= float(card["自然预估时长"].removesuffix("秒")):
            yield key + " 表演区间超出本镜"
        if kind != "补录":
            if (int(n), a) < prior:
                yield key + " 表演先后颠倒，核对触发顺序"
            prior = int(n), a
        action = narration(card)
        frame = card["第一帧画面"]
        if (n, change) in used or len(change) < 4 or change not in action or not performance(change):
            yield key + " 缺独立画面演变过程，不能借用另一项表演"
        used.add((n, change))
        before = card["画面演变"].partition(change)[0]
        if len(trigger) < 2 or trigger not in before:
            yield key + " 触发证据缺失或晚于反应"
        if len(start) < 2 or (start not in frame and start not in action.partition(change)[0]):
            yield key + " 缺变化前的起态"
        if len(focus) < 3 or (focus not in card["构图与焦点"] and
                             (focus not in action or not FOCUS.search(focus))):
            yield key + " 无法定位焦点或景深"
        if result.startswith("替代·"):
            contrast = result.split("·")[1:]
            if len(contrast) != 3 or len(set(contrast)) != 3 or not all(art_result(x, story) for x in contrast):
                yield key + " 留白须对照直接拍法、损失和替代收益"
            continue
        if len(result) < 2 or result not in action[action.find(change):] or result == start:
            yield key + " 缺可见落态"
        person = dict(frame_fields(card)[1]).get(actor, [])
        visible = "".join(v for _, v in person)
        lead = action.partition(change)[0].split("。")[-1]
        if actor not in lead + change or not (person or actor in action.partition(change)[0]):
            yield key + " 须定位本人及其动作"
        if kind in BEATS:
            _, part, motion = BEATS[kind]
            if (not re.search(part, visible + lead)
                    or not re.search(part, change) or not re.search(motion, change)
                    or re.search(r"画外|框外|看不见|已(?:经)?(?:收|没|握|松|攥)|早就|始终没", change)
                    or (kind == "收笑" and re.search(r"手部特写|只拍手", card["景别"])
                        and not re.search(r"上摇|移到脸|拉远|入画", action))
                    or (kind == "手劲" and not re.search(
                        r"松|放|开|滑" if "松" in fact else r"扣|握|攥|拢|压|紧", change))
                    or re.search(r"虚掉|退虚|焦外|失焦|模糊|遮住", focus)):
                yield key + " 身体部位不可辨或只有结果，重写镜内表演"
    for kind, fact in pending:
        yield f"缺原剧情表演「{fact}」的{kind}过程与可见性核验"


def sheet(body, story, scene):
    cards = list(read_cards(body))
    title = f"# 场{scene} 逐镜核验 {digest(body.strip())} {digest(story.strip())}"
    lines = [title, "每镜一行。画框｜主体或空镜细节｜光影｜剧情依据｜镜头｜焦点｜表演或物态｜对照结果。各主体依次填写，字段用＋分隔，各引连续原文。"]
    for c in cards:
        subjects = frame_fields(c)[1]
        pattern = "／".join(name + "＝" + "＋".join("〈" + k + "〉" for k, _ in fields)
                           for name, fields in subjects)
        lines.append("- [ ] " + c["编号"] + "｜｜" + pattern + "｜" * 6)
    lines.append("逐句核对。引开口前具体演法和发声后的反应或有意不应，可接下一镜首拍。")
    for key, actor, words, _, _ in dialogue_windows(cards):
        lines.append(f"- [ ] {key}｜{actor}｜〈说〉｜〈听〉")
    lines.append("按原剧情逐项核表演。类别｜原句短引｜角色｜触发短引｜镜号｜镜内起止秒｜起态｜本人变化｜焦点｜落态。漏检另加补录行。")
    for kind, phrase in acting_cues(story):
        lines.append(f"- [ ] 表演｜{kind}｜{phrase}" + "｜" * 8)
    lines.extend(["按戏剧节拍增加行，按序覆盖全场。起镜-止镜｜剧情事实｜起镜设计｜止镜兑现｜观众体验｜定案编号｜镜号·定案声画原文｜撤去后改拍什么｜具体损失",
                  "- [ ] 导演选择" + "｜" * 9])
    return "\n".join(lines) + "\n"


def art_quote(card, quote, story):
    """表演调度、遮挡、声画、光色、剪点均可作为创作依据。"""
    if (len(quote) < 3 or quote in story or PLACEHOLDER.fullmatch(quote)
            or re.fullmatch(r"(?:机位固定|镜头固定|固定机位|定机|[中近远全特大]+景|\d+毫米|同原稿)", quote)):
        return False
    return quote in narration(card) or any(quote in card[k] for k in
        ("第一帧画面", "景别", "机位与角度", "构图与焦点", "光影", "运镜", "声音", "剪辑切点"))


def art_result(text, story):
    clean = re.sub(r"[\W_]+", "", text)
    return (len(clean) >= 5 and text not in story and not PLACEHOLDER.fullmatch(clean)
            and not re.fullmatch(r"(?:更有|增强|提升|增加|加强|缺少|失去|减少|没有|更|很|更加|了|电影感|代入感|感染力|氛围感|张力|情绪|节奏|紧张|生动|好看|自然|效果|沉浸感|画面感|无损失|无变化|照原稿)+", clean))


def verify(body, story, scene, report, choices=None):
    cards = list(read_cards(body))
    for n, msg in blockers(cards):
        yield f"分镜 {n} 退回重写：{msg}"
    for msg in source_errors(cards, story):
        yield "分镜 退回重写：" + msg
    if not story.strip() or V5.search(story):
        yield "分镜 请提供采用剧情或原始片段，不能拿导演稿替代"
    if report.splitlines()[:1] != sheet(body, story, scene).splitlines()[:1]:
        yield "分镜 逐镜记录与原镜或剧情版本不符，重新提取并复查"
        return
    todo = {c["编号"]: c for c in cards}
    speeches = {key: (actor, before, response) for key, actor, _, before, response in dialogue_windows(cards)}
    all_shots = todo.copy()
    for problem in acting_errors(all_shots, story, report):
        yield "分镜 表演退回重写：" + problem
    results = set()
    next_shot, decisions = 1, set()
    beat = 0
    for line in report.splitlines():
        if not line.startswith("- ["):
            continue
        n, *fields = (v.strip() for v in line[6:].split("｜"))
        if n == "表演":
            continue
        if n.startswith("说听"):
            ref = speeches.pop(n, None)
            if (not ref or not line.startswith("- [x] ") or len(fields) != 3
                    or fields[0] != ref[0] or fields[1] == fields[2]):
                yield f"分镜 {n} 说听记录重复、缺项或说话人错误"
                continue
            for role, phrase, window in zip(("开口演法", "听者或承接"), fields[1:], ref[1:]):
                if len(phrase) < 2 or phrase not in window or not performance(phrase):
                    yield f"分镜 {n} {role}错位或缺失，退回本句重写"
            continue
        if n == "导演选择":
            beat += 1
            if not line.startswith("- [x] ") or len(fields) != 9:
                yield "分镜 导演选择缺项，退回对应戏段重新创作"
                continue
            span, fact, setup, payoff, effect, key, evidence, baseline, loss = fields
            start, _, end = span.partition("-")
            end = end or start
            if (start not in all_shots or end not in all_shots
                    or int(start) != next_shot or int(end) < int(start)):
                yield f"分镜 导演选择 {span} 断档或重叠，应从 {next_shot:02d} 开始"
                continue
            next_shot = int(end) + 1
            at, _, quote = evidence.partition("·")
            if (not re.fullmatch(f"{beat:02}[ABC]", key)
                    or (choices is not None and key not in choices)):
                yield f"分镜 {span} 未采用本段已签收方案，改选须重做勘景比选"
            core = choices.get(key, quote) if choices else quote
            if (at not in all_shots or not int(start) <= int(at) <= int(end)
                    or core not in quote or not art_quote(all_shots[at], quote, story)):
                yield f"分镜 {span} 定案{key}缺段内原镜声画证据，退回落实拍法"
            for problem in counterfactual_errors(core, baseline, effect, loss):
                yield f"分镜 {span} {problem}"
            if (len(fact) < 2 or fact not in story
                    or not art_quote(all_shots[start], setup, story)
                    or not art_quote(all_shots[end], payoff, story)
                    or setup in payoff or payoff in setup
                    or any(not art_result(t, story) or t in body or t in decisions for t in (effect, loss))
                    or effect == loss):
                yield f"分镜 导演选择 {span} 缺独立拍法、兑现或具体作用，退回该段重新设计"
            decisions.update((effect, loss))
            continue
        c = todo.pop(n, None)
        if not c or len(fields) != 8 or not line.startswith("- [x] "):
            yield f"分镜 {n} 逐镜未通过、重复或缺项，退回核对正文"
            continue
        shot, person, light, original, camera, focus, acting, result = fields
        view, subjects, env = frame_fields(c)
        if subjects:
            for problem in subject_errors(subjects, person):
                yield f"分镜 {n} {problem}，退回逐项核对"
        action = narration(c)
        checks = [
            ("画框", shot, shot in view),
            ("主体", person, bool(subjects) or person in view or person in env),
            ("光影", light, light in env),
            ("采用剧情", original, original in story),
            ("演变镜头", camera, len(camera) >= 3 and camera in action and VIEW.search(camera)),
            ("演变焦点", focus, focus in action and FOCUS.search(focus) and not FOCUS.fullmatch(focus)),
            ("演变表演或物态", acting, acting in action and performance(acting) and not (
                acting in camera or acting in focus or VIEW.fullmatch(acting) or FOCUS.fullmatch(acting))),
        ]
        for key, phrase, ok in checks:
            cleaned = re.sub(r"[\W_]+", "", phrase)
            if not ok or len(cleaned) < 2 or PLACEHOLDER.fullmatch(cleaned):
                yield f"分镜 {n} {key}证据缺失或错位，须在对应正文落实并重新核验"
        clean = re.sub(r"[\W_]+", "", result)
        if (len(clean) < 4 or PLACEHOLDER.fullmatch(clean) or clean in results
                or re.search("退回|不合格|待重写|未通过|需返修", result)):
            yield f"分镜 {n} 未说明本镜具体效果、重复签字或尚待返修"
        results.add(clean)
    if next_shot <= len(cards):
        yield f"分镜 {next_shot:02d} 起缺导演二次创作，退回重排"
    for n in todo:
        yield f"分镜 {n} 缺少逐镜核验"
    for key in speeches:
        yield f"分镜 {key} 缺逐句说听核验"


def files(work, scene):
    return tuple(work / f"场{scene}-{s}.md" for s in ("采用剧情", "逐镜核验", "只看首帧", "首帧与演变"))


def inspect_shots(body, scene, work, live_story=None, *, beats=None, choices=None):
    source, review, *_ = files(work, scene)
    if not source.is_file() or not review.is_file():
        return ["分镜 缺逐镜核验与剧情依据，请先运行 shot_review.py --init"], ""
    story = source.read_text(encoding="utf-8")
    if live_story is not None and live_story.strip() != story.strip():
        return ["分镜 采用剧情已经更改，请重核受影响镜头"], ""
    report = review.read_text(encoding="utf-8")
    if beats is None or choices is None:
        concept = work / f"场{scene}-构思.md"
        location = work / f"场{scene}-勘景.md"
        if not concept.is_file() or not location.is_file():
            return ["分镜 缺构思或勘景三案比选，请先完成前两关"], ""
        beats = read_beats(concept.read_text(encoding="utf-8"))
        if not beats or any(len(row) != 2 for row in beats):
            return ["分镜 缺有效构思戏段"], ""
        errors, choices = read_choices(location.read_text(encoding="utf-8"), beats)
        if errors:
            return errors, ""
    errors = list(verify(body, story, scene, report, choices))
    completed = [s.split("｜")[2].strip() for s in report.splitlines()
                 if s.startswith("- [x] 导演选择｜") and len(s.split("｜")) == 10]
    if completed != [fact for fact, _ in beats]:
        errors.append("分镜 未按构思逐段兑现导演设计，核对每个戏段的剧情短引与顺序，退回重排")
    return errors, digest(report)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("--scene", type=int, required=True)
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--story", type=Path, required=True)
    p.add_argument("--init", action="store_true")
    args = p.parse_args()
    try:
        scene = f"{args.scene:02d}"
        body = scene_text(args.source.read_text(encoding="utf-8"), scene)
        if not V5.search(body) or "<!-- H3执行开始 -->" in body:
            raise ValueError("请使用未插入执行块的 v5 原镜稿")
        cards = list(read_cards(body))
        story = args.story.read_text(encoding="utf-8")
        if not story.strip() or V5.search(story):
            raise ValueError("请使用采用剧情或原始片段")
        if args.init:
            args.work.mkdir(parents=True, exist_ok=True)
            paths = files(args.work, scene)
            if any(path.exists() for path in paths):
                raise ValueError("已有逐镜记录，返修请将原四份临时文件另存后再初始化")
            frames = [f"## 镜头 {c['编号']}\n\n{c['第一帧画面']}" for c in cards]
            both = [f"{a}\n\n{c['画面演变']}" for a, c in zip(frames, cards)]
            for path, data in zip(paths, [story, sheet(body, story, scene), "\n\n".join(frames), "\n\n".join(both)]):
                with path.open("x", encoding="utf-8") as f:
                    f.write(data)
            errors = [f"镜头 {n} 退回重写：{msg}" for n, msg in blockers(cards)]
            errors.extend(source_errors(cards, story))
        else:
            errors, _ = inspect_shots(body, scene, args.work, story)
        if errors:
            print(*errors, sep="\n")
            return 2
        print(f"{len(cards)} 镜", "已提取，尚未核验" if args.init else "逐镜证据通过")
        return 0
    except (ValueError, OSError, IndexError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
