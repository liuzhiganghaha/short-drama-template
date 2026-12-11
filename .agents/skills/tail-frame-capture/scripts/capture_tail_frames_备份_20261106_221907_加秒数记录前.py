#!/usr/bin/env python3
"""从带站位尾镜的片段视频里截两张图：剧情尾帧（硬切前一帧）和全景尾帧（最后一帧）。

用法：python3 capture_tail_frames.py <视频路径> [--out 目录] [--tail 3]
默认存到视频上一级的 参考帧/，文件名取自视频名，如 片段4_要手续-v2_剧情尾帧.png。
"""
import argparse
import os
import re

import cv2
import numpy as np


def clip_name(path):
    name = os.path.splitext(os.path.basename(path))[0]
    name = re.sub(r"^comfyui-第\d+集\s*", "", name)
    return re.sub(r"_\d+x\d+$", "", name)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("video")
    p.add_argument("--out", help="输出目录，默认视频上一级的 参考帧/")
    p.add_argument("--tail", type=float, default=3.0, help="在结尾多少秒内找硬切，默认 3")
    args = p.parse_args()

    cap = cv2.VideoCapture(args.video)
    fps = cap.get(cv2.CAP_PROP_FPS)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if not total or not fps:
        raise SystemExit(f"读不到视频：{args.video}")

    # 只解码结尾部分，不读全片
    first = max(0, total - int(args.tail * fps) - 1)
    cap.set(cv2.CAP_PROP_POS_FRAMES, first)
    frames = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frames.append(frame)
    if len(frames) != total - first:
        raise SystemExit(f"结尾读取不完整：应有 {total - first} 帧，实得 {len(frames)} 帧")

    # 变化最大的一帧就是尾镜硬切进来的第一帧
    gray = [cv2.cvtColor(f, cv2.COLOR_BGR2GRAY).astype(float) for f in frames]
    diffs = [np.abs(gray[i] - gray[i - 1]).mean() for i in range(1, len(gray))]
    best = int(np.argmax(diffs))
    cut = first + best + 1
    others = sorted(diffs)[:-1]
    typical = float(np.median(others)) if others else 0.0
    if diffs[best] < max(10.0, typical * 5):
        raise SystemExit(f"结尾 {args.tail:g} 秒内没有明显硬切（最大差值 {diffs[best]:.1f}），未保存。这条视频可能没有站位尾镜")

    out = args.out or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(args.video))), "参考帧")
    os.makedirs(out, exist_ok=True)
    name = clip_name(args.video)
    plot = os.path.join(out, f"{name}_剧情尾帧.png")
    wide = os.path.join(out, f"{name}_全景尾帧.png")
    cv2.imwrite(plot, frames[best])
    cv2.imwrite(wide, frames[-1])

    print(f"总帧数 {total}，{fps:g} fps，尾镜从第 {cut} 帧（{cut / fps:.2f} 秒）切入")
    print(f"剧情尾帧：第 {cut - 1} 帧（{(cut - 1) / fps:.2f} 秒）→ {plot}")
    print(f"全景尾帧：第 {total - 1} 帧 → {wide}")


if __name__ == "__main__":
    main()
