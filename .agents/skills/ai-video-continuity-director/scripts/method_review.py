"""按场逐关核对导演选择。记录可见成果，不推断模型的内部思考。"""

import argparse
import hashlib
import re
from pathlib import Path

try:
    from director_lint import scene_text
    from design_review import exploration_sheet, read_beats, read_choices
    from shot_review import inspect_shots, art_result
    from director_cards import TITLE, V5, read_cards
except ImportError as exc:
    raise SystemExit(f"缺项目原镜解析器 {exc}，请按方法论人工复核。")

METHOD = Path(__file__).resolve().parents[1] / "references/导演创作方法论.md"
STAGES = {
    "构思": (13, 14, 15, 17, 18),
    "勘景": (4, 5, 7, 8, 9, 10, 12),
    "分镜": tuple(range(1, 13)),
    "复看": tuple(range(13, 19)),
}
TASKS = {
    "构思": "从观众的发现、人物目的和情绪转折中确定本场意图。引场头的意图。",
    "勘景": "从实图或已知条件中找能用的空间、光声与动作。引场头的现场依据，标清假设。",
    "分镜": "核对拍法怎样改变画面、听感或注意力。引用实际原镜，不按技巧计数。",
    "复看": "连看全场后核实关键设计的实际效果。引用最终镜头，保留或修改均可。",
}
STATES = ("已采用", "已考虑，选择克制", "本场不适用")
# 重复维度在第二次出现时检查实际效果，而非照抄前期意图。
FOCUS = {
    "构思": (
        "揭示之前谁知道什么？",
        "人物想要什么，又如何掩饰？",
        "要观众在哪一拍改变感受？",
        "什么关系值得含蓄地留下？",
        "哪个瞬间只有这场戏才成立？",
    ),
    "勘景": (
        "现场哪里能遮挡或揭示？",
        "摄影机实际能放在哪儿？",
        "光从哪来，人物如何经过明暗交界？",
        "已有颜色和反差如何引导注意？",
        "哪些材质与陈设有用？",
        "人物如何走、停、靠近和接触？",
        "画外空间能先被听见吗？",
    ),
    "分镜": (
        "这个距离能看清关键表演吗？",
        "摄影机何时跟、停或等？",
        "选定的焦段或视场、机位距离和主体背景比例在原镜哪处可见？",
        "只读第一帧，画框截在哪里，观众先看什么，随后视线怎样交接？",
        "从哪个地标、什么高度和距离看？主体占比与遮挡是否成立？",
        "第一帧哪些层次一起清楚？焦点由什么触发、何时到达或为何保持？",
        "起幅的亮暗落在哪里？人转身或反打时光源还成立吗？",
        "色彩和影调怎样保护重点？",
        "什么可见细节体现质感？",
        "距离、遮挡和接触如何变化？",
        "为何切在这里，或继续停留？",
        "声源、停顿和声桥怎样影响画面？",
    ),
    "复看": (
        "只看成片顺序，因果还清楚吗？",
        "关键反应是否发生在听见或看见之后？",
        "期待和释放有足够时间吗？",
        "哪一拍最容易因物理或声画不连贯出戏？",
        "关系变化留下了什么余韵？",
        "最值得保留或优化的独特选择在哪里？",
    ),
}
GENERIC = re.compile(
    r"(?:已|全部|原样|检查|考虑|采用|选择|克制|本场|不适用|处理|确认|执行|通过|完成|无误|合格|同上|无问题|待核|待填|正常|复核|无需|修改|略|按需|设计|保持|不变|不涉及|无|暂无|很好|可以|不错|合理|符合要求|有依据|符合剧情|\d)+"
)


def dimensions():
    names = re.findall(r"^### (\d\d)\. (.+)$", METHOD.read_text(encoding="utf-8"), re.M)
    if set().union(*STAGES.values()) != set(range(1, 19)) or any(
        len(FOCUS[k]) != len(ids) for k, ids in STAGES.items()
    ):
        raise ValueError("阶段问题与 18 个维度映射不符")
    if [int(k) for k, _ in names] != list(range(1, 19)):
        raise ValueError("导演创作方法论的 01–18 标题缺失或重复")
    return {int(k): v.strip() for k, v in names}


def sheet(stage, scene, names, beats=()):
    location = "场头" if stage in ("构思", "勘景") else ""
    rows = [
        f"# 场{scene} {stage}",
        TASKS[stage],
        "格式为 编号 名称｜状态｜场头或镜号｜原文短引｜可见效果或具体依据",
        "状态可选 " + " / ".join(STATES),
        "",
    ]
    for i, n in enumerate(STAGES[stage]):
        rows.extend([FOCUS[stage][i], f"- [ ] {n:02} {names[n]}｜｜{location}｜｜", ""])
    if stage == "构思":
        rows.extend(["按转折复制下行，依次填采用剧情短引和希望观众经历的具体变化，暂不锁镜号与秒数。",
                     "戏段｜｜"])
    if stage == "勘景":
        rows.extend(exploration_sheet(beats))
    return "\n".join(rows) + "\n"


def scope(body, stage):
    # 第一个自然段为导演意图。后加勘景和镜头不使先前的意图记录失效。
    if not V5.search(body):
        raise ValueError("请先建立 v5 场头")
    intro = TITLE.split(body, 1)[0].split("### 场内资产白名单", 1)[0]
    intro = V5.split(intro, 1)[-1].strip()
    intent, *location = re.split(r"\n\s*\n", intro, maxsplit=1)
    if stage == "构思":
        if not intent:
            raise ValueError("尚无导演意图")
        return {"场头": [intent]}, intent
    if stage == "勘景":
        if not location:
            raise ValueError("导演意图后请空行写勘景与空间依据")
        return {"场头": location}, TITLE.split(body, 1)[0].strip()
    cards = list(read_cards(body))
    return {
        c["编号"]: [
            v for k, v in c.items() if k not in {"编号", "自然预估时长", "使用素材"}
        ]
        for c in cards
    }, body.strip()


def check_rows(stage, report, names, anchors):
    expected = {f"{n:02} {names[n]}" for n in STAGES[stage]}
    seen, results, states = set(), set(), []
    for line in report.splitlines():
        if not line.startswith("- ["):
            continue
        cells = [s.strip() for s in line[6:].split("｜")]
        if not line.startswith("- [x] ") or len(cells) != 5:
            if cells[0] in expected:
                seen.add(cells[0])
            yield f"{stage} 未完成或格式异常 {line[:22]}"
            continue
        name, state, place, quote, result = cells
        if name not in expected or name in seen:
            yield f"{stage} 维度重复或超出范围 {name}"
        seen.add(name)
        if state not in STATES:
            yield f"{stage} {name} 状态无效"
        states.append(state)
        if len(quote) < 2 or not any(quote in v for v in anchors.get(place, [])):
            yield f"{stage} {name} 未在{place}找到对应的原文短引"
        normalized = re.sub(r"[\W_]+", "", result)
        if (
            len(normalized) < 4
            or GENERIC.fullmatch(normalized)
            or normalized == re.sub(r"[\W_]+", "", quote)
        ):
            yield f"{stage} {name} 需要实际效果、保留原因或不涉及的具体条件"
        elif normalized in results:
            yield f"{stage} {name} 重复同一结论，请核对该维度的实际依据"
        results.add(normalized)
    for name in sorted(expected - seen):
        yield f"{stage} 缺少 {name}"
    if states and all(s == "本场不适用" for s in states):
        yield f"{stage} 全部标为不适用，请复核本场真正使用的观察与表达方式"


def run_stages(source, scene, work, through="复看", init=False, seal=False, story=None):
    """只在显式初始化或本关验收时写临时文件。交付检查只读。"""
    scene = f"{int(scene):02d}"
    body = scene_text(source, scene)
    names = dimensions()
    previous = f"场{scene}"
    beats = []
    for stage in STAGES:
        path = work / f"场{scene}-{stage}.md"
        if stage == through and init:
            with path.open("x", encoding="utf-8") as f:
                f.write(sheet(stage, scene, names, beats))
            return []
        if not path.is_file():
            return [f"{stage} 缺少阶段清单 {path}"]
        anchors, content = scope(body, stage)
        report = path.read_text(encoding="utf-8")
        if stage == "构思":
            beats = read_beats(report)
            if not beats or any(len(row) != 2 or len(row[0].strip()) < 2 or not art_result(row[1], story or "")
                                for row in beats):
                return ["构思 缺戏段的剧情依据或具体观众体验，先重新构思"]
            if len({target for _, target in beats}) != len(beats):
                return ["构思 不同戏段重复同一效果，须区分转折"]
            if story is not None and any(fact not in story for fact, _ in beats):
                return ["构思 采用剧情已经更改或戏段引文不符，重核原稿"]
        if report.splitlines()[:1] != [f"# 场{scene} {stage}"]:
            return [f"{stage} 清单场号或阶段不匹配"]
        errors = list(check_rows(stage, report, names, anchors))
        if errors:
            return errors
        if stage == "勘景":
            errors, choices = read_choices(report, beats)
            if errors:
                return errors
        if stage == "分镜":
            errors, signature = inspect_shots(body, scene, work, story, beats=beats, choices=choices)
            if errors:
                return errors
            content += "\0" + signature
        # 先前结果变动后，后续签收须重新核对。仅调整生成组不重签原镜。
        payload = "\0".join((previous, stage, content, report))
        previous = hashlib.sha256(payload.encode()).hexdigest()
        receipt = path.with_suffix(".ok")
        if stage == through and seal:
            receipt.write_text(previous + "\n", encoding="utf-8")
        if (
            not receipt.is_file()
            or receipt.read_text(encoding="utf-8").strip() != previous
        ):
            return [f"{stage} 尚未验收或依据已变化，请复看后重新运行本关"]
        if stage == through:
            return []
    raise ValueError("未知阶段")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path, help="本集原镜稿，构思和勘景时只需本场场头")
    p.add_argument("--scene", required=True, help="目标场号")
    p.add_argument("--work", type=Path, required=True, help="本次复核临时目录")
    p.add_argument("--story", type=Path, help="复验所用采用剧情原文")
    p.add_argument("--stage", choices=STAGES, required=True)
    p.add_argument("--init", action="store_true", help="只新建本关清单，不覆盖已有记录")
    args = p.parse_args()
    try:
        source = args.source.read_text(encoding="utf-8")
        if "<!-- H3执行开始 -->" in source:
            raise ValueError("阶段检查请使用原镜稿，勿传含分组的交接稿")
        errors = run_stages(
            source, args.scene, args.work, args.stage, args.init, not args.init,
            story=args.story.read_text(encoding="utf-8") if args.story else None,
        )
    except (OSError, ValueError, IndexError) as exc:
        p.error(str(exc))
    if errors:
        print(*errors, sep="\n")
        return 2
    print(
        args.stage,
        "已创建待填清单" if args.init else "记录验收通过",
        len(STAGES[args.stage]),
        "项",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
