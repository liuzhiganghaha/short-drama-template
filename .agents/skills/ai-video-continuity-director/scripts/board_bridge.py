"""新分镜表与制作稿之间的强制对照。旧版独立五节稿保留原验收。"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "10-ai-video-director/scripts"))
from storyboard import GROUPS, MARK, check_cards, grouping, parse, TITLE
from director_cards import V6, check_frame, read_cards
from copy_scene import BLOCK


def check_board(plan, path):
    original = BLOCK.sub("", plan)
    scene = re.search(r"(?m)^##\s+场(\d+)", original)
    if not scene:
        if MARK in original:
            raise ValueError("分镜依据缺场号")
        return
    board = Path(path).with_name("场" + scene[1] + "_导演分镜表.md")
    if MARK not in original and not V6.search(original) and not board.exists():
        return
    if not board.is_file():
        raise ValueError(f"缺导演分镜表 {board}")
    text = board.read_text(encoding="utf-8")
    check_cards(text, original, list(read_cards(original)))
    if V6.search(original):
        specs = GROUPS.findall(original)
        if len(specs) != 1:
            raise ValueError("制作前须按分镜表确定唯一的视频分组")
        expected = grouping(text, specs[0].split())
        if "H3执行开始" in plan:
            group_frames(plan, expected)
    if "H3执行开始" in plan:
        check_edges(plan)


def check_edges(plan):
    from check_handoff import timeline
    from group_story import HEAD, split_block
    prev = None
    for block in BLOCK.findall(plan):
        if not HEAD.match(block):
            continue
        key, _, execution, _ = split_block(block)
        rows = timeline(execution)
        if not rows:
            raise ValueError(key + " 缺执行时间表")
        first = rows[0][2]["源镜号"]
        if prev:
            last_group, last_shot, last_exec = prev
            edge = f"{last_group} → {key}"
            # 出入点共同继承一份剪点事实，视角与构图独立。
            def shared(scope, label):
                found = re.findall(r"(?m)^- " + label + " " + edge + r"｜〔([^〕\n]+)〕([^\n]+)$", scope)
                if len(found) != 1 or not found[0][1].strip():
                    raise ValueError(edge + " 缺唯一的" + label + "、共同交接事实或本侧画面")
                return found[0]
            left, _ = shared(last_exec, "正戏出点")
            right, start = shared(execution, "入点")
            if left != right:
                raise ValueError(edge + " 两侧的交接事实不一致")
            same = re.sub("[a-z]$", "", first) == re.sub("[a-z]$", "", last_shot)
            labels = ["同镜" if same else "切镜", "声音"]
            if same:
                labels.append("动势")
            for label in labels:
                if not re.search(r"(?:^|；)" + label + r"[^；\s]{2,}", left):
                    raise ValueError(edge + " 缺" + label + "或与执行镜号不符")
            if not re.search(r"首变[：:]\s*[^。\s]{2,}", start):
                raise ValueError(edge + " 入点须明确首变")
        prev = key, rows[-1][2]["源镜号"], execution


def review_board(plan, path, work, story):
    if MARK in plan:
        from method_review import run_stages
        number = re.search(r"(?m)^##\s+场(\d+)", plan)[1]
        board = Path(path).with_name(f"场{number}_导演分镜表.md")
        problems = run_stages(board.read_text(encoding="utf-8"), number, work, story=story)
        if problems:
            raise ValueError("导演分镜表复验失败：" + "；".join(problems))


def group_frames(plan, expected=None):
    """按执行时间表检查每组唯一一份首帧。续段使用实际断点。"""
    from check_handoff import timeline
    from group_story import HEAD, split_block
    from shot_review import TITLE as SUBJECT, frame_problems
    raw = BLOCK.sub("", plan)
    cards = {c["编号"]: c for c in read_cards(raw)}
    frames, actual = {}, {}
    for block in BLOCK.findall(plan):
        if not HEAD.match(block):
            continue
        key, _, execution, _ = split_block(block)
        ids = [r["源镜号"] for _, _, r in timeline(execution)]
        if key in actual or not ids:
            raise ValueError(key + " 生成组重复或缺执行时间表")
        actual[key] = ids
        first = ids[0]
        ref = key + "/" + first
        pattern = r"(?ms)^##### 第一帧画面 " + ref + r"[ \t]*\n(.+?)(?=^#### |\Z)"
        hits = re.findall(pattern, execution)
        if (len(hits) != 1 or execution.count("第一帧画面") != 1
                or execution.count("**整体画面：**") != 1
                or re.search(r"(?m)^[#* \-]*(?:场首｜|切镜构图|起幅画面|首帧[：｜ ])", execution)):
            raise ValueError(ref + " 只给本组第一执行镜写一次第一帧画面")
        frame = frames[ref] = hits[0].strip()
        check_frame(frame, ref)
        base = first.rstrip("abcdefghijklmnopqrstuvwxyz")
        if base not in cards:
            raise ValueError(ref + " 缺原镜")
        names = set(cards[base]["入画主体"].split("、")) - {"空镜"}
        visible = [name for name, _ in SUBJECT.findall(frame)]
        # 镜中才入画或续段已出画的人不应提前塞进首帧。
        excluded = re.findall(r"(?m)^- 首镜画外｜([^｜\n]+)｜[^\n]+$", execution)
        if (set(visible) != names - set(excluded) or len(visible) != len(set(visible))
                or not set(excluded) <= names):
            raise ValueError(ref + " 首帧主体与首镜入画名单不符，请核对局部、遮挡和出入画时点")
        for _, msg in frame_problems(ref, frame, {name for name, kind in SUBJECT.findall(frame) if "群演" not in kind and "道具" not in kind}, True):
            raise ValueError(ref + " " + msg)
    if not actual or (expected is not None and list(actual.items()) != list(expected.items())):
        raise ValueError("实际执行镜与分镜表预分组不符，请按新组界重核首镜和接点")
    if plan.count("**整体画面：**") != len(actual) or plan.count("第一帧画面") != len(actual):
        raise ValueError("每组限一份第一帧画面，禁止在组外补写")
    return frames
