"""只标出值得复看的证据，不用字数或技法数量决定审美。"""

import re
from dataclasses import dataclass
from pathlib import Path
import sys

SKILLS = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(Path(__file__).resolve().parent),
    str(SKILLS / "director-thinking/scripts"),
    str(SKILLS / "h3-prompt-md/scripts"),
]
from director_cards import read_cards, spoken, dialogue_errors  # noqa: E402
from director_quality import review  # noqa: E402


@dataclass(frozen=True)
class Issue:
    level: str
    code: str
    where: str
    message: str

    def __str__(self):
        return f"{self.level} {self.code} {self.where}　{self.message}"


def error(code, where, message):
    return Issue("ERROR", code, where, message)


def warn(code, where, message):
    return Issue("WARNING", code, where, message)


def suggestion(code, where, message):
    return Issue("SUGGESTION", code, where, message)


def scene_text(source, scene):
    parts = re.split(r"(?m)^##\s+场(\d+)(?!\d)", source)
    found = [
        body
        for code, body in zip(parts[1::2], parts[2::2])
        if scene is None or int(code) == int(scene)
    ]
    if len(found) != 1:
        raise ValueError("请用 --scene 指定唯一的目标场号")
    return found[0]


def focus_notes(card):
    """提示可能漏写的画面信息，避免把毫米数或特定景深当成固定要求。"""
    where = "镜头" + card["编号"]
    frame, camera = card["第一帧画面"], card["构图与焦点"]
    evolution = re.sub(r"(?m)^\s*>.*$", "", card["画面演变"])
    visible = r"清楚|清晰|清亮|看清|读清|同清|锐利|锐度|虚化|虚焦|焦外|合焦|失焦|对焦|焦点|景深|略虚|轻虚|虚开|柔焦|模糊|分明|辨出|朦胧"
    if not re.search(visible, frame) and re.search(visible, camera):
        yield warn("FOCUS_START", where, "清晰范围可能只写在摄影栏，核对第一帧能否看出焦点和前后景虚实")
    shifting = r"移焦|拉焦|跟焦|焦点从[^。！\n]{1,24}到|焦点[^。！\n]{0,18}(?:移|转|交|追|随|跟|切换|落回|回到)"
    if re.search(shifting, camera + "。" + card["运镜"]) and not re.search(
        r"焦点|移焦|跟焦|拉焦|对焦|合焦|退虚|失焦|变清|转虚|由虚|清晰起来|清晰处", evolution
    ):
        yield warn("FOCUS_CUE", where, "摄影栏有焦点变化，核对演变中能否定位触发时刻、清晰对象和落点")


def lint_scene(body, script=None):
    cards = list(read_cards(body))
    if not cards:
        raise ValueError("未读取到五节原镜")
    issues = []
    if script is not None:
        issues.extend(
            error("TEXT", "原话", msg) for msg in dialogue_errors([body], script)
        )
    for msg in review(cards):
        # 压缩本身不是错。疑点须回到对应镜号复核，不按字数强迫扩写。
        shot = re.match(r"镜头(\d+) ", msg)
        issues.append(warn("PROSE", "镜头" + shot[1] if shot else "分镜", msg))
    for card in cards:
        where = "镜头" + card["编号"]
        issues.extend(focus_notes(card))
        for key in ("运镜", "构图与焦点", "光影", "声音", "剪辑切点"):
            value = card[key].strip(" 。！")
            if re.fullmatch(
                r"(?:电影感|高级感|氛围感|自然|正常|适当|缓慢|常规|标准|合理|唯美|精美)+(?:构图|运镜|切换|过渡|推进|推近|光影|光线|声音|拍摄)?",
                value,
            ):
                issues.append(
                    warn(
                        "VAGUE",
                        where,
                        f"{key}仅写「{value}」，复看具体画面、声源或切出时机",
                    )
                )
        text = card["画面演变"]
        lines = re.split(r"(?m)^(>[^\n]+)", text)
        for i in range(1, len(lines), 2):
            actor, words = spoken(lines[i])[0]
            before = lines[i - 1].strip().split("。")
            cue = next((s.strip() for s in reversed(before) if s.strip()), "")
            # 只报裸引语或「某人说」式提示，复杂表演和画外声由语义复核处理。
            if not cue or re.fullmatch(
                r".{0,12}?(?:说道?|问道?|回答|答道?|开口|回复|接话)[：:，]?", cue
            ):
                issues.append(
                    warn(
                        "ACT",
                        where,
                        f"{actor}「{words[:18]}」前缺少明确演法，复核开口神情、读法或跨句延续",
                    )
                )
    return cards, issues
