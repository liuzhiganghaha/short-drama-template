"""校对每个生成组唯一的最终原文。原文供导演和出词对读，不作为执行指令。"""
import re
from pathlib import Path

from copy_scene import BLOCK

TITLE = "#### 最终原文"
EXECUTION = "#### 本组执行信息"
HEAD = re.compile(r"^### 生成组 (\d+[A-Z]+)\b")
DIALOGUE = re.compile(r'(?m)^[ \t]*([^：:\s“”]{1,16}?)(?:（画外）)?：\s*“([^”\n]+)”[ \t]*$')


def story_body(text):
    """仅移除场标题和正文外侧空白，保留段落、舞台提示和标点。"""
    return re.sub(r"^#{1,6}[ \t]+(?:第)?(?:场|[零〇一二三四五六七八九十百\d]+场)[^\n]*\n",
                  "", text.lstrip("\ufeff").strip(), count=1).strip()


def scene_story(plan, scene):
    return Path(plan).resolve().parent.parent / "可拍剧情" / "最终稿" / f"{int(scene):02d}场-最终可拍剧情.md"


def split_block(block):
    title, _, rest = block.partition("\n")
    key = HEAD.match(title)[1]
    lines = rest.splitlines()
    if (lines.count(TITLE) != 1 or lines.count(EXECUTION) != 1
            or not rest.lstrip().startswith(TITLE + "\n")):
        raise ValueError(f"{key} 组标题下必须紧接唯一的「最终原文」，随后写「本组执行信息」")
    excerpt, _, execution = rest.lstrip()[len(TITLE):].partition("\n" + EXECUTION + "\n")
    if not excerpt.strip() or not execution.strip():
        raise ValueError(f"{key} 最终原文或本组执行信息为空")
    return key, excerpt.strip(), execution, title


def execution_only(text):
    """隔离正文里的对白、时码、表格与关键词，避免被误作组内配置。"""
    def clean(match):
        block = match[1]
        if HEAD.match(block) and TITLE in block:
            _, _, execution, title = split_block(block)
            return match[0].replace(block, title + "\n" + execution, 1)
        return match[0]
    return BLOCK.sub(clean, text) if TITLE in text else text


def check_lines(key, execution, dialogue, start, end):
    # 先在完整原文定位说话人和原词，再按字符区间截取，保留跨组半句的真正归属。
    expected = [(name, c) for i, name, c in dialogue if start <= i < end]
    names = {s: n.strip() for n, s in re.findall(r"(?m)^- 音色核对｜([^｜\n]+)｜(S\d+)｜", execution)}
    entries = re.findall(r"(?m)^- 对白核对\s*\[Shot \d+\][：:](.*)$", execution)
    words = [(s, w) for line in entries for s, w in re.findall(r"\((S\d+)\)「([^」]+)」", line)]
    if not dialogue or "后期核对" in execution:
        return
    given = [(names.get(s), c) for s, text in words for c in text]
    if len(expected) != len(given) or any(
        a != b or (n and name != n) for (name, a), (n, b) in zip(expected, given)
    ):
        raise ValueError(f"{key} 最终原文的对白与本组对白核对不符，请检查切点、说话人和原词")


def verify(text, story):
    """按组顺序逐段消耗原稿。只容许切点间的空白，不能跨越正文找下一段。"""
    parts = [m[1] for m in BLOCK.finditer(text) if HEAD.match(m[1])]
    if not parts:
        raise ValueError("未找到生成组执行块，无法核对最终原文")
    if text.splitlines().count(TITLE) != len(parts):
        raise ValueError("每个生成组须有且仅有一份最终原文，不能逐镜插入")
    body = story_body(story)
    dialogue = [(m.start(2) + j, m[1], c) for m in DIALOGUE.finditer(body)
                for j, c in enumerate(m[2])]
    offset = 0
    seen = {}
    for block in parts:
        key, excerpt, execution, _ = split_block(block)
        if key in seen:
            raise ValueError(key + " 重复生成组")
        if not body.startswith(excerpt, offset):
            raise ValueError(f"{key} 最终原文与采用稿不连续或不一致，核对前组切点、缺漏、重复及改字")
        check_lines(key, execution, dialogue, offset, offset + len(excerpt))
        offset += len(excerpt)
        while offset < len(body) and body[offset].isspace():
            offset += 1
        seen[key] = block
    if offset != len(body):
        raise ValueError(f"{key} 最终原文未覆盖采用稿结尾")
    return seen


def check_project(text, plan, story_path=None):
    """旧样稿没有采用稿可按原格式阅读。正式新稿必须回查最终稿。"""
    scene = re.search(r"(?m)^##\s+场(\d+)", text)
    if not scene or "<!-- H3执行开始 -->" not in text:
        if TITLE in text:
            raise ValueError("最终原文须放在正式场稿的生成组执行块中")
        return {}
    path = story_path or scene_story(plan, scene[1])
    if TITLE not in text and not story_path and not path.is_file():
        return {}
    if not path.is_file():
        raise ValueError(f"无法比对最终原文，缺少采用稿 {path}")
    return verify(text, path.read_text(encoding="utf-8"))


def context(plan, group, story_path=None):
    """将组级原文、执行信息和所有对应五节原镜一次展开，包括前组启动的续镜。"""
    from check_handoff import timeline
    text = plan.read_text(encoding="utf-8")
    blocks = check_project(text, plan, story_path)
    if group not in blocks:
        raise ValueError(f"{group} 缺最终原文或组号不符，先核对分组交接稿")
    block = blocks[group]
    execution = split_block(block)[2]
    raw = BLOCK.sub("", text)
    parts = re.split(r"(?m)(?=^### 镜头[ \t　]+\d+\b)", raw)
    shots = {re.match(r"^### 镜头\s+(\d+)", s)[1]: s.strip() for s in parts[1:]}
    keys = list(dict.fromkeys(re.sub(r"[a-z]$", "", row["源镜号"]) for _, _, row in timeline(execution)))
    if not keys or not all(key in shots for key in keys):
        raise ValueError(f"{group} 缺执行时间表或原镜")
    return "\n\n".join([block, *(shots[key] for key in keys)])


def check_prompt_story(text, remarks, block):
    """只接受复制区后的完整组原文，不从模型台词或上传表拼凑。"""
    key, excerpt, _, _ = split_block(block)
    heading = "## 最终原文"
    if text.splitlines().count(heading) != 1 or heading not in remarks.splitlines():
        raise ValueError(f"{key} 提示词复制区后须有唯一的「最终原文」")
    tail = remarks.partition(heading + "\n")[2].strip()
    if tail != excerpt:
        raise ValueError(f"{key} 提示词末尾最终原文与导演组不一致，重新同步本组全文")
