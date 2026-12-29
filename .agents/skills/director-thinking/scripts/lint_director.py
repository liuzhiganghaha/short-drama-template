"""只读导演稿检查。错误返回 1，命令或输入错误返回 2。"""
import argparse
import contextlib
import io
import json
import re
import sys
from pathlib import Path

from check_director_plan import ASSET, HEADER, cells, check_scene, script_lines
from director_cards import MARK, SCENE, read_cards, sequence, spans, spoken

VERSION = "<!-- director-lint: 1 -->"
CUES = "### 声画与动作校验"
COLUMNS = ["源镜", "定稿顺序", "演变顺序", "跨栏核对"]
SCALE = r"大远景|远景|全景|中景|近景|特写|微距|半身|全身|膝上|胸上|腰上|头肩|空镜"
VIEW = r"俯|仰|平视|平拍|侧拍|侧看|背拍|正拍|望向|朝向|斜看|看向|贴地|主观|越过|从.+看|低机位|高机位|过肩"
AREA = r"画[面幅框]?[左右中上下]|左[侧上下边缘端]|右[侧上下边缘端]|前[层景]|后[层景]|近[处层端]|远[处端]|居中|中央|中间|下缘|上缘|满框|占满|正中|占据|边缘|横贯|两侧|框内"
FIELDS = {"首": "第一帧画面", "声": "声音", "运": "运镜", "切": "剪辑切点",
          "构": "构图与焦点", "机": "机位与角度", "光": "光影", "景": "景别"}


def checked_tokens(raw, text, offset=0):
    positions = []
    for word in raw.split("→"):
        word = word.strip()
        pos = text.find(word, offset)
        if not re.search(r"\w", word) or pos < 0:
            raise ValueError("缺失或错序「" + word + "」")
        offset = pos + len(word)
        positions.append((pos, offset))
    return positions


def cue_rules(prefix, cards, script, report):
    if prefix.splitlines().count(CUES) != 1:
        report("DT301", "", "缺少唯一的声画与动作校验表", "先从定稿摘录关键先后，再绑定演变原词")
        return
    rows = prefix.split(CUES, 1)[1].strip().splitlines()
    if (len(rows) < 3 or cells(rows[0]) != COLUMNS or
            not re.fullmatch(r"\|(?:[ :]*-{3,}[ :]*\|){4}", rows[1])):
        report("DT301", "", "校验表缺少四列表头或数据", "按模板恢复表头和镜号")
        return
    mapped = {r["编号"]: r for r in cards}
    last, offset, seen = 0, 0, set()
    for line in rows[2:]:
        if not line.startswith("|"):
            break
        parts = cells(line)
        key = parts[0] if parts else ""
        if (len(parts) != 4 or not all(parts) or key not in mapped or int(key) <= last):
            report("DT301", key, "行、镜号或次序错误", "按镜号递增，每镜一行，每栏非空")
            continue
        last = int(key)
        seen.add(key)
        _, original, body, others = parts
        card = mapped[key]
        if any(not re.search(r"\w", w) for w in original.split("→")):
            report("DT302", key, "定稿节点为空或只有标点", "逐字摘取动作或原话")
        if script is not None:
            try:
                offset = checked_tokens(original, script, offset)[-1][1]
            except ValueError as exc:
                report("DT302", key, "定稿节点" + str(exc), "对照原剧，保留真实先后与逐字摘词")
        try:
            action = card["画面演变"]
            # 校验落在引文内的节点，不能用旁白里的同词替代。
            spans_found = checked_tokens(body, action)
            for quote in re.finditer(r"(?m)^[ \t]*>[^：:\n]+[：:](.+)$", action):
                if not any(quote.start(1) <= i and j <= quote.end(1) for i,j in spans_found):
                    report("DT307", key, "引文未绑定演变节点「"+quote[1].strip()+"」", "从该引文摘录正文，放在动作发生的相应位置")
        except ValueError as exc:
            report("DT303", key, "演变节点" + str(exc), "按定稿调整演变正文与原话位置")
        for item in others.split("；"):
            label, _, word = item.partition("=")
            if label not in FIELDS or not re.search(r"\w", word) or word not in card[FIELDS[label]]:
                report("DT304", key, "跨栏证据不匹配「" + item + "」", "复核首帧、运镜、声音和切点所指的同一时刻")
    for key in sorted(mapped.keys() - seen):
        report("DT301", key, "镜头没有校验行", "恢复该镜的定稿、演变和跨栏证据")


def opposite_views(first, camera):
    """只检查明示的机位方向。多方向移动或人物朝向留给复演。"""
    pattern = r"(?:朝|向|往)([东西南北]{1,2})(?:平拍|侧拍|斜看|斜拍|斜俯|平视|俯拍|仰拍|拍摄)"
    opening = re.split(r"。|画[左右中]", first, 1)[0]
    if re.search(r"脸朝|面向|走向|望向|跑向|转向", opening):
        return False
    a, b = re.findall(pattern, opening), re.findall(pattern, camera)
    return len(a) == len(b) == 1 and a[0].translate(str.maketrans("东西南北","西东北南")) == b[0]


def group_cost(rows, files):
    codes = {c for row in rows for c in ASSET.findall(row["使用素材"]) if c in files}
    return (len({files[c] for c in codes if not c.startswith("A")}),
            len({files[c] for c in codes if c.startswith("A")}))


def lint(text, root, scene=None, script=None, reserve=0, release=False, require_performance=False):
    issues, summary, actual, locations = [], [], [], []
    parts = list(spans(SCENE, text))
    number, start, marks = "", 1, {}

    def report(rule, key, detail, fix, level="error"):
        line = marks.get(key.split("–")[0], start)
        issues.append(dict(rule=rule, severity=level, scene=number, shot=key,
                           line=line, message=detail, fix=fix))

    if not parts or len({int(h[1]) for h, _ in parts}) != len(parts):
        report("DT001", "", "无场号或重复场号", "校正场标题")
    if parts and "## 导演总纲" not in text[:parts[0][0].start()]:
        report("DT001", "", "缺少总纲", "在首场前写导演总纲")
    if (release and script is None) or (script is not None and not script.strip()):
        report("DT002", "", "交付检查缺少同范围定稿", "传 --script 原文路径，或用 --script - 从标准输入读原文")
    elif not release and script is None:
        report("DT002", "", "本次未与外部定稿比较", "交付前运行 --release --script", "info")
    chosen = [(h, b) for h, b in parts if scene is None or int(h[1]) == scene]
    if not chosen and parts:
        report("DT001", "", "没有目标场", "核对 --scene")
    if script is not None and len(chosen) > 1:
        report("DT002", "", "有原文时按场校验", "用 --scene 指定一场，并传同范围定稿")
        return issues, summary
    for head, body in chosen:
        number = head[1]
        start = text.count("\n", 0, head.start()) + 1
        marks = {m[1]: start + body.count("\n", 0, m.start()) for m in MARK.finditer(body)}
        if len(number) < 2 or int(number) < 1:
            report("DT001", "", "场号格式错误", "使用至少两位正数")
        prefix = MARK.split(body, 1)[0]
        if prefix.splitlines().count(VERSION) != 1:
            report("DT003", "", "执行校验版本缺失或重复", "按新稿模板完成逐镜校验，不可仅追加标记")
        try:
            with contextlib.redirect_stdout(io.StringIO()) as log:
                cards = check_scene(body, root, True)
            for note in log.getvalue().splitlines():
                report("DT104", "", note, "复核参考的实际用途", "warning")
        except (OSError, ValueError) as exc:
            match = re.search(r"镜头\s*(\d+)", str(exc))
            report("DT101", match[1] if match else "", str(exc), "修正模板、素材、发声或接戏事实后重跑")
            try:
                cards = list(read_cards(body))
            except ValueError:
                continue
        if not cards:
            continue
        files, active = {}, False
        for line in prefix.splitlines():
            if not line.startswith("|"):
                active = False
                continue
            values = cells(line)
            if values == HEADER:
                active = True
            elif active and len(values) == 4 and ASSET.fullmatch(values[0]) and values[2].startswith(chr(96)):
                files[values[0]] = (root / values[2].strip(chr(96))).resolve()
        cue_rules(prefix, cards, script, report)
        from performance import director, MARKER
        if require_performance and MARKER not in prefix:
            report("DT503", "", "缺关键动作复演", "新排或返修须提供复演标记和证据")
        director(prefix, cards, script, report)
        for index, card in enumerate(cards):
            key, first, action = (card[k] for k in ("编号", "第一帧画面", "画面演变"))
            for pattern, meaning in [(SCALE, "景别或画框边界"), (VIEW, "观察方向或机位"), (AREA, "主体在框内的位置")]:
                if not re.search(pattern, first):
                    report("DT201", key, "首帧缺" + meaning, "补足可单独构图的静止画面")
            if re.search(r"同上|同前镜|接上镜即可|随后|接下来|然后|切入这一刻|下一秒|将要", first):
                report("DT202", key, "首帧混入流程、未来动作或引用", "保留切入瞬间已可见的相位，下一步移到演变")
            if opposite_views(first, card["机位与角度"]):
                report("DT205", key, "首帧与机位的明示朝向相反", "按地标重算视点、左右和遮挡")
            if not re.sub(r"(?m)^[ \t]*>.*$", "", action).strip():
                report("DT203", key, "只有引文，没有演变", "补本镜动作或有动机的维持状态")
            if re.search(r"同上|同前镜即可|待补|待填写|TODO", re.sub(r"(?m)^[ \t]*>.*$", "", "\n".join(card.values()))):
                report("DT204", key, "执行栏有占位", "在原镜写全，不让下游补拍法")
            if (re.search(r"(?:话一说完|说完后|尾音落下才).{0,15}(下摇|下移|向下重构图)", action)
                    and re.search(r"(?:下移时声音仍|说话时下摇|尾音前下摇)", card["声音"] + card["运镜"])):
                report("DT305", key, "下摇起点在说完前后互相冲突", "选一个发声节点并同步三栏")
            for name, words in spoken(action):
                actual.extend(sequence([(name, words)]))
                locations.extend([(number, key, marks[key])] * len(words))
            pics, audio = group_cost([card], files)
            if pics > 9 or audio > 3:
                report("DT401", key, f"单镜 {pics} 图 {audio} 音超限", "复核必要素材，按真实切口拆镜，不能静默删图")
            elif pics + reserve > 9:
                report("DT402", key, f"预留 {reserve} 帧后单镜超过 9 图", "复核实际入向依赖或重排镜头", "warning")
            if index:
                prev = cards[index-1]
                p, a = group_cost([prev, card], files)
                if p + reserve > 9 or a > 3:
                    report("DT403", prev["编号"]+"–"+key, f"若同组为 {p} 静图 + {reserve} 预留帧，{a} 音",
                           "在两镜间分组，或核对实际占位。此项无须为合并而删戏", "info")
        summary.append(dict(scene=number, shots=len(cards), dialogue=sum(len(list(spoken(r["画面演变"]))) for r in cards),
                            files=len(set(files.values())), max_pictures=max(group_cost([r],files)[0] for r in cards)))
    if script is not None:
        expected = sequence(script_lines(script))
        if expected != actual:
            i = next((i for i, (a, b) in enumerate(zip(expected, actual)) if a != b), min(len(expected), len(actual)))
            if locations:
                number, key, start = locations[min(i, len(locations)-1)]
            else:
                key = ""
            report("DT306", key, f"原话第 {i+1} 字起说话人、字句或标点不符", "只从定稿恢复对白，核对多行或内嵌引文")
    return issues, summary


def explain(issue):
    return (f"{issue['severity']} {issue['rule']} 行{issue['line']} 场{issue['scene']} 镜{issue['shot'] or '—'} "
            f"{issue['message']}。{issue['fix']}")


def require_ready(text, root, scene=None, script=None):
    """在严格检查与 Prep 导入时复用同一组阻断规则。"""
    issues, stats = lint(text, root, scene, script)
    errors = [explain(i) for i in issues if i["severity"] == "error"]
    if errors:
        raise ValueError("退回导演重写\n" + "\n".join(errors))
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--scene", type=int)
    parser.add_argument("--script", help="单场原文，- 表示标准输入")
    parser.add_argument("--require-performance", action="store_true", help="新排和高风险返修须提供复演依据")
    parser.add_argument("--release", action="store_true", help="交付前强制对照原文")
    parser.add_argument("--reserve-images", type=int, choices=range(10), default=0)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--warnings-as-errors", action="store_true")
    args = parser.parse_args()
    try:
        script = sys.stdin.read() if args.script == "-" else Path(args.script).read_text(encoding="utf-8-sig") if args.script else None
        issues, stats = lint(args.plan.read_text(encoding="utf-8-sig"), args.plan.parent, args.scene,
                             script, args.reserve_images, args.release, args.require_performance)
    except (OSError, UnicodeError) as exc:
        parser.error(str(exc))
    failed = any(r["severity"] == "error" or (args.warnings_as_errors and r["severity"] == "warning") for r in issues)
    if args.json:
        print(json.dumps(dict(ok=not failed, scenes=stats, issues=issues), ensure_ascii=False))
    else:
        for entry in stats:
            print("场{scene} {shots} 镜，{dialogue} 段原话，白名单 {files} 份文件，单镜最多 {max_pictures} 张静图".format(**entry))
        for issue in issues:
            print(explain(issue))
        print("退回重写" if failed else "通过")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
