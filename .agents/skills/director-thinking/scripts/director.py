"""导演工作流助手。按需查询拍法、专业和精修建议，只读。"""
import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROUTES = json.loads((ROOT / "data/routes.json").read_text(encoding="utf-8"))
TASKS, CHANGES, DOMAINS = (ROUTES[k] for k in ("任务", "变化", "领域"))


STAGES = json.loads((ROOT / "data/stages.json").read_text(encoding="utf-8"))


def stage(number):
    domain, question, books = STAGES[number]
    print(f"{number}  {question}")
    for name in books:
        print(f"  相关资料（按需查阅） references/{name}.md")
    if domain:
        print(f'  可选检索 search "本场具体难题" --domain {domain}')
    else:
        print('  有疑点时可用 diagnose "具体症状"')


def refine(direction):
    path = ROOT / "references" / "导演精修与分级评审.md"
    routes = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if re.match(r"^\| [^｜|]+ \| 0[1-7]", line):
            name, numbers, action, stop = map(str.strip, line.strip("|").split("|"))
            routes[name] = (numbers, action, stop)
    if not direction:
        print("可用精修方向", "、".join(routes))
        return
    if direction not in routes:
        raise ValueError("请选择 " + "、".join(routes))
    numbers, action, stop = routes[direction]
    print(f"{direction}｜{action}\n复看｜{stop}")
    print("仅处理指定范围。复核原词、关键瞬间与相邻接点。")
    modules("".join(n[-1] for n in numbers.split()) + "8", details=True)
    return "".join(n[-1] for n in numbers.split())


def diagnose(query):
    path = ROOT / "references" / "表演症状与修复方法.md"
    aliases = []
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not re.match(r"^\| [A-Z]+-\d+", line):
            continue
        code, names, numbers, remedy, check = map(str.strip, line.strip("|").split("|"))
        labels = [code.lower(), *names.split("、")]
        matched = max((len(x) for x in labels if x in query.lower()), default=0)
        if matched:
            aliases.append((matched, i,
                            code, names, numbers, remedy, check))
    if not aliases:
        print("未匹配明确症状。查表中同义说法，或按下列线索回读原文，不自动判错。")
        search(query, None, 3)
        return
    for _, i, code, names, numbers, remedy, check in sorted(aliases, key=lambda row: -row[0]):
        print(f"{code} {names}  references/{path.name}:{i}")
        print(f"试修  {remedy}\n复看  {check}")
        modules("".join(n[-1] for n in numbers.split()) + "8")


def modules(numbers, *, details=False):
    for n in sorted(set(numbers)):
        path, = (ROOT / "modules").glob(f"0{n}-*.md")
        print(path.relative_to(ROOT))
        if details:
            stage("0" + n)


def plan(args):
    tasks = set(args.tasks)
    if "分镜深化" in tasks:
        args.source = "分镜"
        tasks.remove("分镜深化")
    if "讨论" in tasks:
        print("直接回答，不进入创作，不写文件。")
        return
    if "审核" in tasks:
        print("只读审核，按问题查对应模块和 08，只报告发现。有生成片时按《导演精修与分级评审》的成片回查定位偏差。")
        modules("".join(TASKS.get(t, "") for t in tasks) + "8")
        return
    if tasks == {"角色档案"}:
        print("仅维护本剧档案，按来源与生效时点复核，不生成或修改导演稿。")
        modules("138", details=True)
        return
    full = not tasks or bool(tasks & {"新作", "重做"})
    args.scope = args.scope or ("完整" if full else "局部")
    if full and args.scope == "局部":
        raise ValueError("局部调整请指定需要改动的专业，去掉新作或重做")
    if "重做" in tasks:
        print("重做先提取剧情事实、锁定项与接点。独立构思后再核旧稿，可拆合增删，不预设镜数。")
    elif args.source == "分镜":
        print("先读 references/已有分镜表深化.md，保留原分镜依据。")
    print("读戏看图，按 references/影视片段研究与检索.md 主动联网研究，先看完整场面，再分段补查，关键镜头跨作品对照。记录研究取舍，不设片数。先连演整场，再定视听节奏和切点。")
    print("每镜首帧须独立出图，落稿用 frames 单看原文，再连看接点。按需查阅专业索引，成稿用 08 复核，删减重复强调，核对影视创作参考。")
    if "群演" in tasks:
        print("读 references/路人演出与群体调度.md，核对已有背景活动和相邻镜进度。")
    if "切镜" in tasks:
        print("读 references/切镜选择与连续性.md，先比较切与不切，再定两侧机位。")
    if args.scope == "局部":
        print("先核原稿，仅改授权范围。按实际变化调用 impact 补查依赖。")
    required = "12345678" if args.scope == "完整" else "".join(TASKS[t] for t in tasks)
    modules(required + "8", details=True)


def sections(stem):
    path = ROOT / "references" / (stem + ".md")
    lines = path.read_text(encoding="utf-8").splitlines()
    title, start, body, fence = stem, 1, [], None
    for i, line in enumerate(lines + ["# "], 1):
        if line.lstrip().startswith(("```", "~~~")):
            marker = line.lstrip()[:3]
            if fence in (None, marker):
                fence = None if fence else marker
            continue
        if fence:
            continue
        if re.match(r"^#{1,6}\s", line):
            if body:
                yield title, start, i - 1, body
            title, start, body = line.lstrip("# ").strip(), i, []
        elif line.strip() and not re.fullmatch(r"[| :\-]+", line):
            body.append((i, line.strip()))


def terms(query):
    weights = {}
    for word in re.findall(r"[\u4e00-\u9fff]+|[a-z0-9]+", query.lower()):
        if len(word) > 1:
            weights.update({word[i:i+2]: 1 for i in range(len(word)-1)})
    for group in ROUTES["近义"]:
        if any(t in query for t in group):
            weights.update(dict.fromkeys(group, 4))
    for word in query.lower().split():
        if len(word) > 1:
            weights[word] = 8
    return weights


def search(query, domains, limit):
    weights = terms(query)

    from director_search import rank
    sources = dict.fromkeys(s for d in domains or DOMAINS for s in DOMAINS[d])
    hits = rank(query, ROUTES["近义"], sources, sections)
    # 先保证每个指定领域有机会入选，同一章只显示一次。

    chosen = []
    for d in dict.fromkeys(domains or ()):
        best = next((h for h in hits if h[1] in DOMAINS[d] and h not in chosen), None)
        if best:
            chosen.append(best)
        elif not any(h[1] in DOMAINS[d] for h in chosen):
            print(f"{d} 未命中，可换词或直接用现场依据。")
    priority = set(chosen)
    seen = {h[1] for h in chosen}
    for h in hits:
        if h[1] not in seen:
            chosen.append(h)
            seen.add(h[1])
            priority.add(h)
    chosen.extend(h for h in hits if h not in priority)
    if not chosen:
        print("无匹配。换用具体动作或叙事问题，或按 references/创意选读.md 查原文。")
    shown = chosen[:limit]
    for _, stem, title, first, last, line, excerpt in shown:
        print(f"references/{stem}.md:{first}-{last}  {title}")
        matches = [t for t in weights if t in excerpt.lower()]
        focus = max(matches, key=weights.get, default="")
        offset = max(0, excerpt.lower().find(focus) - 55)
        sample = ("…" if offset else "") + excerpt[offset:offset + 180]
        print(f"  第{line}行节选  {sample}" + ("…" if len(excerpt) > offset + 180 else ""))


def isolated_frames(text, scene=None, shot=None):
    """只返回原稿里的第一帧原文。禁止从演变或其他栏目自动填补。"""
    from director_cards import read_cards, V5
    if shot is not None and scene is None:
        raise ValueError("指定镜号时请同时指定场号")
    sections = re.split(r"(?m)^##[ \t　]+场[ \t　]*(\d+)\b[^\n]*$", text)
    frames, seen = [], set()
    for number, body in zip(sections[1::2], sections[2::2]):
        if scene is not None and int(number) != scene:
            continue
        if int(number) in seen:
            raise ValueError("场号重复：" + number)
        seen.add(int(number))
        if not V5.search(body):
            raise ValueError("场" + number + " 非 v5，请指定 v5 场号或人工隔离旧稿")
        for row in read_cards(body):
            if shot is None or int(row["编号"]) == shot:
                frames.append(f"场{number} 镜头{row['编号']}\n\n{row['第一帧画面']}")
    if not frames:
        raise ValueError("找不到指定的场或镜头，请核对原稿")
    return "\n\n---\n\n".join(frames)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="cmd", required=True)
    p = commands.add_parser("plan", help="查询正式创作或局部调整路线")
    p.add_argument("tasks", nargs="+", choices=list(TASKS) + ["审核", "讨论"])
    p.add_argument("--source", choices=["分镜","剧本","导演稿"])
    p.add_argument("--scope", choices=["局部","完整"])
    p = commands.add_parser("refine", help="按目标定向精修，省略方向查看清单")
    p.add_argument("direction", nargs="?")
    p.add_argument("--source", choices=["分镜","剧本","导演稿"])
    commands.add_parser("diagnose", help="按症状或编号返回排查方法与复验要求").add_argument("query")
    p = commands.add_parser("stage", help="查看单阶段路线")
    p.add_argument("number", choices=STAGES)
    p = commands.add_parser("impact", help="按实际变化或复核问题查询返修范围")
    p.add_argument("changes", nargs="+", choices=CHANGES)
    p = commands.add_parser("search", help="检索专业原文章节")
    p.add_argument("query")
    p.add_argument("--domain", nargs="+", choices=DOMAINS)
    p.add_argument("--limit", type=int, choices=range(1, 9), default=3)
    p = commands.add_parser("frames", help="只读抽取 v5 导演稿首帧，遮住镜名、演变及摄影等其他栏")
    p.add_argument("file", type=Path)
    p.add_argument("--scene", type=int)
    p.add_argument("--shot", type=int)
    args = parser.parse_args()
    try:
        if args.cmd == "frames":
            print(isolated_frames(args.file.read_text(encoding="utf-8"), args.scene, args.shot))
        elif args.cmd == "plan":
            args.source = args.source or ("剧本" if "新作" in args.tasks else "导演稿")
            plan(args)
        elif args.cmd == "refine":
            args.source = args.source or "导演稿"
            if args.source == "分镜":
                print("先读 references/已有分镜表深化.md")
            refine(args.direction)
        elif args.cmd == "diagnose":
            diagnose(args.query)
        elif args.cmd == "stage":
            stage(args.number)
        elif args.cmd == "impact":
            for change in args.changes:
                print(change, CHANGES[change][1])
            print("以下为复查范围，仅修实际受影响处，再核相邻接点和人物下一次出现。")
            modules("".join(CHANGES[c][0] for c in args.changes) + "8")
        elif args.cmd == "search":
            if not args.query.strip() or args.query.strip() == "本场具体难题":
                raise ValueError("请用实际剧情问题查询")
            if args.domain and len(set(args.domain)) > args.limit:
                raise ValueError("请将 --limit 调大到至少等于领域数")
            search(args.query, args.domain, args.limit)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
