"""导演原镜预检、H3 交接检查与独立于场稿的复核清单。"""

import argparse
import hashlib
import re
import sys
from pathlib import Path

try:
    from design_review import leaked_records
    from shot_review import blockers, group_blockers
    from director_lint import error, lint_scene, scene_text, warn
    from continuity_check import continuity, reentry_risks, state_risks
    from trace_reentry import returns
    from scene_state import shot_states
    from state_gate import validate_state, paired_evidence
    from check_handoff import audit, timeline
    from copy_scene import BLOCK
    from director_cards import TITLE, V5, read_cards
    from upload_manifest import check_plan
    from select_group import groups
    from method_review import run_stages
except ImportError as exc:
    raise SystemExit(f"缺项目校验模块 {exc}，无法自动验收。请按规范人工核对。")


def inspect(path, *, scene=None, source=None, draft=False, preview=False, script=None, story_path=None):
    # 上传表从 docs 定位上级集目录。仅传文件名时也须保留真实的父级。
    path = path.resolve()
    text = path.read_text(encoding="utf-8")
    original = text if draft else BLOCK.sub("", text)
    if draft and ("<!-- H3执行开始 -->" in text or "### 生成组 " in text):
        raise ValueError("请传入无执行块的原镜文件，或去掉 --draft 核对场稿")
    if not scene:
        numbers = re.findall(r"(?m)^##\s+场(\d+)", original)
        if len(numbers) != 1:
            raise ValueError("多场原镜请指定 --scene 场号")
        scene = numbers[0]
    body = scene_text(original, scene)
    if not V5.search(body):
        raise ValueError("本检查针对 v5 五节式原镜，请检查场头版本")
    cards, issues = lint_scene(body, script)
    if leaked_records(body if draft else text):
        issues.append(error("REWRITE", "场" + scene, "三案和反事实记录限内部清单，请从交付稿移除"))
    for first, second in zip(cards, cards[1:]):
        issues.extend(state_risks(first, second))
    issues.extend(reentry_risks(cards))
    if not draft:
        if "上传表版本：1" not in text or "<!-- H3执行开始 -->" not in text:
            raise ValueError("缺少上传表版本或执行块")
        if not preview:
            src = source or path.with_name("H3导演思考.md")
            if src.resolve() == path.resolve():
                raise ValueError("交接场稿不能作为原镜来源")
            original = src.read_text(encoding="utf-8")
        errors, reminders, _ = audit(original, text, scene)
        errors += check_plan(text, path)
        issues += [error("H3", "场" + scene, msg) for msg in errors]
        issues += [warn("TIMING", "场" + scene, msg) for msg in reminders]
        if not errors:
            for group, state, _, _ in groups(path, story_path):
                if state == "交付记录与路径待核":
                    issues.append(warn("PATH", group, state))
            issues.extend(continuity(text, cards, path))
    return body if draft else text, cards, list(dict.fromkeys(issues))


def fingerprint(text):
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def questions(text, issues, cards=None):
    items = {
        "意图": "观众何时发现关键变化？指出起作用的镜头。",
        "空间": "地标、间距、动作线与机位侧别能否定位现场？什么空间条件、光色或声音参与叙事？区分实图与假设。",
        "取舍": "关键段落经比较后，选定哪种视点或调度，带来何种效果？",
        "摄影": "只看交接内容，能否还原视场、取景、焦点与运镜的起止和触发？",
        "表演": "说与听如何衔接？无对白则核动作、等待或环境变化。",
        "剪辑": "切口或连续停留怎样控制注意力和声音？",
        "复看": "复看后具体优化或保留了哪一拍？",
    }
    names = re.findall(r"(?m)^### 生成组 (\d+[A-Z]+)\b", text)
    for a, b in zip(names, names[1:]):
        items[f"{a}→{b}"] = "对读出入点。核续段首帧的站位、手物接触和声画进度，动作方向与视线是否匹配？换机位核轴侧，同镜按剪点续拍。"
    # 以原镜为单位，长镜跨组的续拍状态另由组界复核。
    for match in TITLE.finditer(text):
        items["首帧" + match[1]] = (
            "只读该镜第一节，能否还原景别、视场、构图、光色、焦点和前后景虚实？关键对象的左右、纵深、身体朝向、视线与接触是否可辨？"
            "引一处可见细节，说明它如何限定画面或接住前一拍。"
        )
    if cards is None:
        cards = list(read_cards(BLOCK.sub("", text)))
    for name, a, b in returns(cards):
        start, end = cards[a]["编号"], cards[b]["编号"]
        key = f"重现{start}→{end}-" + name.replace("｜", "／")
        items[key] = (
            f"{name} 从镜头{start}到{end}。引重现镜头的证据，核对中间故事时间、"
            "可感知事件和最新状态。若回原机位，分清沿用的取景和已变化的表演。"
        )
    for issue in issues:
        if issue.level == "WARNING":
            items["复核-" + fingerprint(str(issue))[:10]] = str(issue)
    return items


def state_checks(text, path, items):
    """把每个执行区间而非整组首帧绑定到对应起态。"""
    source, scene = validate_state(text, path)
    checks = {}
    for group, data in scene.items():
        for shot, state in shot_states(data).items():
            key = f"接戏{group}/{shot}"
            checks[key] = state
            events = "、".join(dict.fromkeys(
                f"{time} {obj}的{field}" for time, obj, field, _, _ in state.changes
            )) or "没有登记变化，核对是否漏记"
            items[key] = (
                f"{group}/{shot} 对照本镜起态，逐次查运镜、遮挡或走位后入画的对象，"
                f"核对落幅。变化顺序：{events}。引本镜演变、拍法或切点，再引同一对象同一项目的起落。"
            )
    from space_gate import sheet
    return checks, fingerprint(source + sheet(text, path))


def review_title(text, state_version=""):
    return "# 导演复核 " + fingerprint(text) + (" 状态表 " + state_version if state_version else "")


def checklist(text, items, state_version=""):
    lines = [
        review_title(text, state_version),
        "每条填写 镜号｜镜中原文短引｜具体结果。问题修正后先重新预检。",
    ]
    if state_version:
        lines.append("接戏项填写 原镜号｜镜中原文短引｜对象编号＝起态短引→落态短引｜入画与落幅核对结果。")
    for label, question in items.items():
        suffix = "｜" if label.startswith("接戏") else ""
        lines.extend(["", question, f"- [ ] {label}｜｜｜{suffix}"])
    return "\n".join(lines) + "\n"


def verify_review(text, cards, items, report, checks=None, state_version=""):
    if report.splitlines()[:1] != [review_title(text, state_version)]:
        yield "稿件版本不符，复查场稿、状态表及相邻接点后更新清单"
    by_id = {c["编号"]: c for c in cards}
    parts = re.split(r"(?m)^### 生成组 (\d+[A-Z]+)\b", text)
    times = {k: timeline(v) for k, v in zip(parts[1::2], parts[2::2])}
    edges = {
        a + "→" + b: {
            re.match(r"\d+", r[2]["源镜号"])[0] for r in (times[a][-1], times[b][0])
        }
        for a, b in zip(parts[1::2], parts[3::2])
    }
    rows = {}
    for line in report.splitlines():
        if not line.startswith("- [x] "):
            continue
        cells = line[6:].split("｜", 3)
        if len(cells) != 4:
            yield "复核行缺少镜号、原文或结果"
            continue
        key, num, quote, result = map(str.strip, cells)
        if key not in items or key in rows:
            yield "复核项重复或无效 " + key
        rows[key] = result
        card = by_id.get(num)
        if checks and key in checks:
            state = checks[key]
            expected = key.split("/")[1].rstrip("abcdefghijklmnopqrstuvwxyz")
            if not card or num != expected or not any(
                quote in card.get(field, "")
                for field in ("画面演变", "机位与角度", "构图与焦点", "运镜", "剪辑切点")
            ):
                yield key + " 请引用对应原镜的画面演变、拍法或切点"
            evidence, _, result = map(str.strip, result.partition("｜"))
            if not paired_evidence(state, evidence):
                yield key + " 退回，引用本执行镜发生变化的同一对象、同一项目的真实起态和落态"
        if key in edges and num not in edges[key]:
            yield key + " 请引用交界两侧的原镜"
        if key.startswith("重现") and not key.partition("→")[2].startswith(num + "-"):
            yield key + " 请引用重现镜头"
        if key.startswith("首帧"):
            if key != "首帧" + num or not card:
                yield key + " 请引用本镜第一帧"
            elif not any(
                quote in line.partition("：**")[2]
                for line in card["第一帧画面"].splitlines()
            ):
                yield key + " 请直接引用第一帧画面中的描述，不能用字段名或后文代替"
        if key.startswith("复核-"):
            location = re.match(
                r"WARNING \w+ 镜头(\d+)(?:→(\d+))?　", items.get(key, "")
            )
            if location and num not in location.groups():
                yield key + " 请引用警告所指镜头"
        if (
            not card
            or len(quote) < 2
            or not any(
                quote in v
                for field, v in card.items()
                if field not in {"使用素材", "编号", "自然预估时长"}
            )
        ):
            yield key + " 未在指定镜头中找到证据"
        if len(result) < 4 or re.fullmatch(
            r"(?:已|全部|检查|确认|执行|通过|完成|无误|合格|同上|无问题|待核|待填|正常|复核|[。…._ -])+",
            result,
        ):
            yield key + " 需填写具体处置或创作效果"
    for key in items.keys() - rows.keys():
        yield "尚未复核 " + key


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path, help="H3 交接场稿，或配合 --draft 检查原镜")
    parser.add_argument("--scene", help="原镜场号")
    parser.add_argument("--state", type=Path, help="全场状态表，默认在交接场稿同目录按场号查找")
    parser.add_argument("--story", type=Path, help="对照实际采用剧情版本，默认查本集最终稿")
    parser.add_argument("--script", type=Path, help="仅该场的姓名冒号式对白原文")
    stage = parser.add_mutually_exclusive_group()
    stage.add_argument(
        "--source", type=Path, help="正式原镜来源，默认同目录 H3导演思考.md"
    )
    stage.add_argument("--draft", action="store_true", help="只检查原镜")
    stage.add_argument(
        "--preview", action="store_true", help="仅样稿预检，不核独立来源"
    )
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--checklist", type=Path, help="在新路径创建内部复核清单")
    action.add_argument("--review", type=Path, help="校验已完成的内部复核清单")
    args = parser.parse_args()
    try:
        script = args.script.read_text(encoding="utf-8") if args.script else None
        text, cards, issues = inspect(
            args.plan,
            scene=args.scene,
            source=args.source,
            draft=args.draft,
            preview=args.preview,
            script=script,
            story_path=args.story,
        )
        # 预览和草稿也不得把客观缺项报成通过。
        for n, msg in blockers(cards):
            issues.append(error("REWRITE", "镜头" + n, "退回重写：" + msg))
        if not args.draft and not any(i.level == "ERROR" for i in issues):
            for group, msg in group_blockers(text, cards):
                issues.append(error("REWRITE", group, "退回重写：" + msg))
        for issue in issues:
            print(issue)
        if any(i.level == "ERROR" for i in issues):
            return 1
        items = questions(text, issues, cards)
        checks, version = {}, ""
        if args.draft and args.state:
            raise ValueError("请在分组后的场稿上核状态表，原镜预检没有执行区间")
        if not args.draft:
            number = re.search(r"(?m)^##\s+场(\d+)", text)[1]
            state_path = args.state or args.plan.with_name(f"场{number}_人物状态表.md")
            if not args.preview or args.state or state_path.exists():
                checks, version = state_checks(text, state_path, items)
        if args.checklist:
            with args.checklist.open("x", encoding="utf-8") as f:
                f.write(checklist(text, items, version))
        if args.review:
            errors = list(
                verify_review(
                    text, cards, items, args.review.read_text(encoding="utf-8"), checks, version
                )
            )
            if not args.draft and not args.preview:
                # audit 已验证嵌入的原镜与独立来源完全相符。只查本场，
                # 不让其他场次或组内交付状态的变化使原镜验收失效。
                original = BLOCK.sub("", text)
                scene = re.search(r"(?m)^##\s+场(\d+)", original)
                story = args.story or args.plan.resolve().parent.parent / "可拍剧情" / "最终稿" / f"{scene[1]}场-最终可拍剧情.md"
                live = story.read_text(encoding="utf-8") if args.story or story.is_file() else None
                errors.extend(run_stages(original, scene[1], args.review.parent, story=live))
            if errors:
                for msg in errors:
                    print("REVIEW", msg)
                return 2
        mode = (
            "原镜"
            if args.draft
            else "样稿（未核独立来源）"
            if args.preview
            else "交接稿"
        )
        result = "已核复核记录" if args.review else "仅预检，未核复核记录"
        if args.review and not args.preview and not args.draft:
            result += "，四阶段 18 个维度与逐镜首帧、表演覆盖、逐句说听、逐段三案比选、反事实检验、逐镜起落均有可定位记录"
        elif args.review:
            result += "，未验四阶段记录"
        if not args.draft:
            result += f"，状态表覆盖 {len(checks)} 个执行区间" if checks else "，无状态表，未逐段对表"
        print(f"{mode} {len(cards)} 镜，{result}。审美、实际素材及连播效果需另核。")
        return 0
    except (OSError, ValueError, KeyError, IndexError, ArithmeticError) as exc:
        print("ERROR INPUT", exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
