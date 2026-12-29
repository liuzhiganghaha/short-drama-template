"""只读展示单场首帧，或按原文顺序定位表演与读法。仅输出到终端。"""
import argparse
from pathlib import Path
import re
import director as d


def frames(page):
    text = d.core.read(page)
    scene = next(d.SCENE_HEAD.finditer(text), None)
    d.require(scene, "缺原场号，请指定单份逐场导演稿")
    shots = []
    for m, body in d.chunks(d.section(text, "分镜"), d.core.TITLE):
        n = int(m[1])
        d.require(n == len(shots) + 1, "镜号缺失或重复，见镜" + str(n))
        fields, data = d.parse(body)
        d.require(fields["入镜"].strip(), f"镜{n:02d} 缺首帧")
        parts = [value for _, value in d.chunks(data["五节正文"], d.HEADING)]
        shots.append((n, fields["入镜"], parts[1], parts[3], data["使用素材"]))
    d.require(shots, "没有找到分镜")
    return scene[1], shots


def actions(text):
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith(("#", ">", "<a ", "**")) or d.core.DIALOG.fullmatch(line):
            continue
        for sentence in re.split(r"(?<=[。！？])", line):
            if sentence.strip():
                yield sentence.strip()


def compare(text, shots):
    # 按顺序消费原句，防止一处重复动作替整场多处动作签收。
    chars, positions = [], []
    for n, first, visual, _, _ in shots:
        for label, part in (("首帧", first), ("演变", visual)):
            for sentence in actions(part):
                s = re.sub(r"\s+", "", sentence)
                chars.append(s)
                positions.extend([f"{n:02d}{label}"] * len(s))
    haystack = "".join(chars)
    cursor = 0
    for line in actions(text):
        key = re.sub(r"\s+", "", line)
        start = haystack.find(key, cursor)
        if start < 0:
            yield "待对读", line
            continue
        cursor = start + len(key)
        yield "、".join(dict.fromkeys(positions[start:cursor])), line


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("场稿", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--首帧", action="store_true")
    mode.add_argument("--采用稿", type=Path, help="本场最终可拍剧情文件")
    args = parser.parse_args()
    name, shots = frames(args.场稿)
    if args.首帧:
        for n, first, _, _, assets in shots:
            print(f"【{name} 镜{n:02d}】{assets}\n{first}\n")
        return
    d.require(args.采用稿.is_file(), "只传单场文件，避免误读无关场次")
    adopted = d.adopted_scenes(args.采用稿)
    d.require(set(adopted) == {d.scene_id(name)}, "采用稿和分镜场号不一致或包含多场")
    print("逐句定位只查首帧和演变。待对读项须确认是漏写、跨镜改写、画外处理或有意变更。")
    for where, sentence in compare(adopted[d.scene_id(name)], shots):
        print(f"【{where}】{sentence}")
    print("\n逐镜对照表演、对白与声音。语气、视线和反应需按发生时点复核。")
    for n, _, visual, audio, _ in shots:
        print(f"【镜{n:02d}】\n{visual}\n{audio}\n")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc))
