"""检查导演分镜表，生成供制作补全的场头。仅使用标准库。"""
import argparse
import hashlib
import re
from decimal import Decimal
from pathlib import Path

TITLE = "### 导演分镜表"
FIELDS = "镜号 自然秒数 取景与运动 入画主体 动作与表演 声音与对白 落幅与剪点".split()
QUOTE = re.compile(r"([^，。\s、：「」]+)「([^「」]+)」")
MARK = "<!-- 分镜依据："


def valid(value):
    return bool(value.strip() and value.strip("。 ") not in {"", "待定", "待补", "略", "同上", "同前镜", "…", "无误"})


def intro(text):
    base = text.split(TITLE, 1)[0].strip()
    if not re.match(r"^## 场\d{2,}\b", base) or len(re.findall(r"(?m)^## 场", text)) != 1:
        raise ValueError("每份表以唯一的 ## 场NN 标题开始")
    return base


def parse(text):
    head = intro(text)
    for key in ["导演意图", "场面调度"]:
        values = re.findall(r"(?m)^\*\*" + key + r"\*\*\s*([^\n]+)$", head)
        if len(values) != 1 or not valid(values[0]):
            raise ValueError("场头须写明" + key)
    if text.count(TITLE) != 1 or "### 生成组 " in text or "H3执行开始" in text:
        raise ValueError("只接受一张导演分镜表，生成组另交制作")
    lines = text.split(TITLE)[1].strip().splitlines()
    def cells(line):
        return [c.strip() for c in line.strip().strip("|").split("|")]
    if len(lines) < 3 or cells(lines[0].replace("起幅主体","入画主体")) != FIELDS or len(cells(lines[1])) != len(FIELDS) or not all(
            re.fullmatch(r":?-{3,}:?", c) for c in cells(lines[1])):
        raise ValueError("缺分镜行或表头应为 " + "|".join(FIELDS))
    rows = []
    for i, line in enumerate(lines[2:], 1):
        data = cells(line)
        if len(data) != len(FIELDS) or not all(map(valid, data)) or data[0] != f"{i:02d}":
            raise ValueError(f"镜头{i:02d} 漏镜、错序、缺栏或空泛")
        if not re.fullmatch(r"\d+(?:\.\d+)?", data[1]) or Decimal(data[1]) <= 0:
            raise ValueError(f"镜头{i:02d} 自然秒数须为正数")
        visible = [s.strip() for s in data[3].split("、")]
        if len(set(visible)) != len(visible) or not all(map(valid, visible)) or (
                "空镜" in visible and len(visible) != 1):
            raise ValueError(f"镜头{i:02d} 入画主体重复或缺失")
        if any(c in data[5] for c in "“”") or any(c in QUOTE.sub("", data[5]) for c in "「」"):
            raise ValueError(f"镜头{i:02d} 同期原话用 姓名「原话」")
        rows.append(dict(zip(FIELDS, data)))
    return rows


GROUPS = re.compile(r"(?m)^<!-- 视频分组：(.+) -->$")


def grouping(text, specs):
    rows = parse(text)
    scene = re.match(r"## 场(\d+)", intro(text))[1]
    groups = {}
    order = []
    for spec in specs:
        key, _, parts = spec.partition("=")
        if not re.fullmatch(scene + "[A-Z]+", key) or key in groups or not parts:
            raise ValueError("视频分组须含本场唯一组号及镜号，如 09A=01,02")
        groups[key] = parts.split(",")
        for i, shot in enumerate(groups[key]):
            if not re.fullmatch(r"\d{2,}[a-z]?", shot):
                raise ValueError("执行镜号格式错误 " + shot)
            base = shot.rstrip("abcdefghijklmnopqrstuvwxyz")
            if order and order[-1][0] == base:
                if i:
                    raise ValueError("同镜拆段只能跨视频")
                order[-1][1].append(shot)
            else:
                order.append((base, [shot]))
    if [n for n, _ in order] != [row["镜号"] for row in rows]:
        raise ValueError("先按分镜表顺序完整分组，不得漏镜、重排或重复")
    for n, ids in order:
        if ids != ([n] if len(ids)==1 else [n+chr(97+i) for i in range(len(ids))]):
            raise ValueError(f"镜头{n} 跨组续拍请依次用 a、b 等后缀")
    return groups


def preamble(text, groups=None):
    parse(text)
    first, rest = intro(text).split("\n", 1)
    stamp = hashlib.sha256(text.strip().encode()).hexdigest()
    version = "v5"
    prefix = ""
    if groups is not None or "起幅主体" not in text:
        grouping(text, groups or [])
        prefix = "<!-- 视频分组：" + " ".join(groups) + " -->\n"
        version = "v6"
    return f"{first}\n{MARK}{stamp} -->\n{prefix}<!-- director-plan: {version} -->\n\n{rest.strip()}\n\n### 场内资产白名单\n"


def check_cards(text, original, cards):
    """导演锁定入画主体。核对实际入画者和镜内动作，提名及对白不能替代入画。"""
    rows = parse(text)
    match = GROUPS.search(original)
    if not original.strip().startswith(preamble(text, match[1].split() if match else None)):
        raise ValueError("分镜依据、导演意图或调度已变，重新核对制作依据")
    if len(rows) != len(cards):
        raise ValueError("补全前后镜头数不符，跨视频续拍只拆执行区间")
    for row, card in zip(rows, cards):
        n = row["镜号"]
        if n != card["编号"] or Decimal(row["自然秒数"]) != Decimal(card["自然预估时长"].rstrip("秒")):
            raise ValueError(f"镜头{n} 镜号或自然时长改变")
        expected = {s.strip() for s in row["入画主体"].split("、")} - {"空镜"}
        actual = ([n for n in card["入画主体"].split("、") if n != "空镜"] if match else re.findall(r"(?m)^\*\*([^*（）\n]+)（画[^）\n]+）\*\*\s*$", card["第一帧画面"]))
        if expected != set(actual) or len(actual) != len(set(actual)):
            raise ValueError(f"镜头{n} {'入画主体' if match else '起幅主体'}不符，漏写 {sorted(expected-set(actual))}，多写 {sorted(set(actual)-expected)} 或重复")
        words = re.findall(r"(?m)^>\s*([^：:\s]+?)(?:（画外）)?[：:][ \t]*(.+)$", card["画面演变"])
        def sequence(lines):
            return [(name, c) for name, line in lines for c in line if not c.isspace()]
        if sequence(QUOTE.findall(row["声音与对白"])) != sequence(words):
            raise ValueError(f"镜头{n} 说话人、原话或发声镜号改变")
        # 重要的演法和切点可锁短引，避免逐句机械复制整张表。
        for field, targets in (("取景与运动", ["第一帧画面","机位与角度","运镜","构图与焦点","光影","景别"]),
                               ("动作与表演", ["画面演变"]), ("落幅与剪点", ["剪辑切点"])):
            for phrase in re.findall("〔([^〕]+)〕", row[field]):
                if not any(phrase in card.get(k,"") for k in targets):
                    raise ValueError(f"镜头{n} {field}缺导演指定的「{phrase}」")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("board", type=Path)
    p.add_argument("--prepare", type=Path, help="新建制作原镜场头，禁止覆盖")
    p.add_argument("--groups", nargs="+", help="按分镜表分组，例如 09A=01,02 09B=03,04")
    args = p.parse_args()
    try:
        text = args.board.read_text(encoding="utf-8")
        rows = parse(text)
        if args.prepare:
            header = preamble(text, args.groups or [])
            with args.prepare.open("x", encoding="utf-8") as out:
                out.write(header)
        print(f"分镜表结构通过，共 {len(rows)} 镜，预计 {sum(Decimal(r['自然秒数']) for r in rows)} 秒")
    except (OSError, ValueError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
