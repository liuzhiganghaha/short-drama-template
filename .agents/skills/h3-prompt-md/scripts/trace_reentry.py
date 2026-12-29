"""只读定位 v5 场稿中的主体、原镜和生成组。索引是核对线索，不代表实片状态。"""
import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path

SUBJECT = re.compile(r"^\*\*([^*（）\n]+)（画[^\n]*?）\*\*[ \t]*$", re.M)
TIME_BREAK = re.compile(r"跳时|省略|闪回|转场|时间跳|回忆|平行剪辑|有意重复|重叠剪辑")


def frame_people(frame):
    """包括独立道具块。保留局部取景，排除整体画面、环境和对白提名。"""
    parts = SUBJECT.split(frame)
    return {
        name.strip(): body.split("**环境与光影：**")[0].strip()
        for name, body in zip(parts[1::2], parts[2::2])
    }


def returns(cards):
    """原镜索引按场内顺序计算。跨时间线只作提示，不能推断状态连续。"""
    last = {}
    for i, card in enumerate(cards):
        for name in frame_people(card["第一帧画面"]):
            prev = last.get(name)
            if prev is not None and i > prev + 1:
                yield name, prev, i
            last[name] = i


def trace(plan, group):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ai-video-continuity-director/scripts"))
    from check_handoff import timeline
    from copy_scene import BLOCK
    from director_cards import V5, read_cards

    original = BLOCK.sub("", plan)
    if not V5.search(original) or len(re.findall(r"(?m)^##\s+场\d+", original)) != 1:
        raise ValueError("请提供单场 v5 交接稿，其他格式按原文人工追溯")
    cards = list(read_cards(original))
    owners = defaultdict(list)
    target = {}
    for block in BLOCK.findall(plan):
        head = re.search(r"(?m)^###\s+生成组\s+(\d+[A-Z]+)\b", block)
        if not head:
            continue
        for _, _, row in timeline(block):
            shot = row["源镜号"]
            num = shot.rstrip("abcdefghijklmnopqrstuvwxyz")
            owners[num].append((head[1], shot))
            if head[1] == group:
                target[num] = shot
    if not target or list(owners) != [c["编号"] for c in cards]:
        raise ValueError("目标组缺失或时间表与原镜不匹配，请回查场稿")

    def label(i):
        return "、".join(f"{g}/{s}" for g, s in owners[cards[i]["编号"]])

    history = defaultdict(list)
    cameras = {}
    for i, card in enumerate(cards):
        num = card["编号"]
        names = frame_people(card["第一帧画面"])
        camera = card["机位与角度"]
        if num in target:
            yield f"{group}/{target[num]}　{camera}"
            if owners[num][0][0] != group:
                yield f"  同镜分段 {label(i)}，按执行区间核实入点，原镜首帧只供追溯。"
            if camera in cameras:
                yield f"  机位文字相同 {label(cameras[camera])}，核对实际取景。"
            for name in names:
                seen = history[name]
                if not seen:
                    yield f"  {name} 未找到更早的同名首帧块，另查镜内入场与前场。"
                    continue
                yield f"  {name} 历次首帧（近到远）　" + " ← ".join(map(label, reversed(seen)))
                if seen[-1] + 1 < i:
                    yield "  中间镜组　" + " → ".join(map(label, range(seen[-1] + 1, i)))
                if any(TIME_BREAK.search(c["剪辑切点"]) for c in cards[seen[-1]:i]):
                    yield "  有时间或场景切换提示，先辨认故事线。"
        for name in names:
            history[name].append(i)
        cameras[camera] = i


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--group", required=True, type=str.upper)
    args = parser.parse_args()
    try:
        for line in trace(args.plan.read_text(encoding="utf-8"), args.group):
            print(line)
    except (OSError, ImportError, ValueError, KeyError, IndexError, ArithmeticError) as exc:
        parser.error(str(exc))
