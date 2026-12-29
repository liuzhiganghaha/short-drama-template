#!/usr/bin/env python3
"""从漫剧片段视频里截取尾帧到本集 参考帧/，供下一片段接戏。

用法：
  # 默认双帧模式（源片带 3 秒站位尾镜）：自动找尾镜硬切点，截剧情尾帧（硬切前一帧）和全景尾帧（最后一帧）
  python3 capture_tail_frames.py <视频路径> [--out 目录] [--tail 4] [--record-only]

  # 单帧模式（源片确认无 3 秒站位尾镜，仅需正戏最后一帧作同机位首帧续拍）：只截剧情尾帧
  python3 capture_tail_frames.py <视频路径> --plot-only [--out 目录] [--record-only]

项目使用 --group 07A --out "<本集>/参考帧/v2" 按组保存且不覆盖。独立使用默认存到视频上一级的 参考帧/，文件名取自视频名，如 片段4_要手续-v2_剧情尾帧.png。
每次都会往输出目录的 尾帧记录.jsonl 追加一行：截出的图各取的是第几帧、第几秒。
--record-only：只补写记录，不保存、不覆盖已有的图片。
"""
import argparse
import json
import os
import re
from datetime import datetime

import cv2
import numpy as np


def clip_name(path):
    name = os.path.splitext(os.path.basename(path))[0]
    name = re.sub(r"^comfyui-第\d+集\s*", "", name)
    return re.sub(r"_\d+x\d+$", "", name)


def match_frame(video, image_path):
    """在整段视频里找和图片最像的一帧，返回 (帧号, 平均差值)。只在双帧补记时用。"""
    target = cv2.imread(image_path)
    if target is None:
        return None, None
    small = cv2.resize(target, (160, 90)).astype(float)
    cap = cv2.VideoCapture(video)
    best, best_diff, i = None, None, 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        d = np.abs(cv2.resize(frame, (160, 90)).astype(float) - small).mean()
        if best_diff is None or d < best_diff:
            best, best_diff = i, d
        i += 1
    cap.release()
    return best, best_diff


def same_image(frame, image_path):
    img = cv2.imread(image_path)
    if img is None or img.shape != frame.shape:
        return False
    return np.abs(img.astype(float) - frame.astype(float)).mean() < 5


def read_tail_frames(cap, total, tail_frames):
    """从视频末尾读取指定数量的完整解码帧；若末尾解码不完整则直接报错。"""
    first = max(0, total - tail_frames)
    cap.set(cv2.CAP_PROP_POS_FRAMES, first)
    frames = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frames.append(frame)
    expected = total - first
    if len(frames) != expected or not frames:
        raise SystemExit(f"结尾读取不完整：应有 {expected} 帧，实得 {len(frames)} 帧（可能元数据异常或视频截断）")
    return first, frames


def save_image(path, frame):
    if not cv2.imwrite(path, frame):
        raise SystemExit(f"图片写入失败：{path}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("video")
    p.add_argument("--group", type=str.upper, help="来源组号，如 07A。按组命名并保护已有帧")
    p.add_argument("--out", help="输出目录，默认视频上一级的 参考帧/")
    p.add_argument(
        "--tail",
        type=float,
        default=4.0,
        help="在结尾多少秒内找硬切，默认4，覆盖3秒全景尾镜（仅默认双帧硬切检测模式使用）",
    )
    p.add_argument(
        "--plot-only",
        action="store_true",
        help="单帧模式：仅用于确认无站位尾镜的视频，取最后一个完整解码帧保存为 _剧情尾帧.png",
    )
    p.add_argument("--record-only", action="store_true", help="只补写 尾帧记录.jsonl，不保存、不覆盖图片")
    args = p.parse_args()

    if args.group is not None and not re.fullmatch(r"[0-9]{2}[A-Z]+", args.group):
        p.error("来源组号应为两位场号加字母，如 07A")
    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        raise SystemExit(f"打不开视频：{args.video}")
    fps = cap.get(cv2.CAP_PROP_FPS)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if not total or not fps or fps <= 0:
        cap.release()
        raise SystemExit(f"读不到视频有效帧数或帧率：{args.video}（total={total}, fps={fps}）")

    out = args.out or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(args.video))), "参考帧")
    os.makedirs(out, exist_ok=True)
    name = args.group or clip_name(args.video)
    plot = os.path.join(out, f"{name}_剧情尾帧.png")
    wide = os.path.join(out, f"{name}_全景尾帧.png")

    if args.group and not args.record_only and any(os.path.lexists(f) for f in (plot, wide)):
        cap.release()
        p.error("本组已有参考帧，请按采用版本或剪点另选 --out 目录，补记用 --record-only")

    if args.plot_only:
        # 仅取最后一个完整解码帧（单帧视频允许取第 0 帧）
        first, frames = read_tail_frames(cap, total, min(total, 16))
        cap.release()
        last_idx = first + len(frames) - 1
        last_frame = frames[-1]

        if not args.record_only:
            save_image(plot, last_frame)
            plot_entry = {
                "文件": os.path.basename(plot),
                "帧": last_idx,
                "秒": round(last_idx / fps, 2),
                "方式": "截取（plot-only）",
            }
        else:
            if not os.path.exists(plot):
                raise SystemExit(f"--plot-only --record-only 失败：目标图片不存在：{plot}")
            if not same_image(last_frame, plot):
                raise SystemExit(
                    f"--plot-only --record-only 失败：已有 {os.path.basename(plot)} 与本视频末帧（第 {last_idx} 帧）不匹配；"
                    "请确认它不是旧版双帧模式截出的硬切前一帧，或去掉 --record-only 重新截取。"
                )
            plot_entry = {
                "文件": os.path.basename(plot),
                "帧": last_idx,
                "秒": round(last_idx / fps, 2),
                "方式": "补记（plot-only）",
            }

        record = {
            "视频": os.path.basename(args.video),
            **({"来源组": args.group, "源片路径": os.path.abspath(args.video)} if args.group else {}),
            "模式": "plot-only",
            "总帧数": total,
            "fps": round(fps, 3),
            "视频时长秒": round(total / fps, 2),
            "尾镜切入秒": None,
            "剧情尾帧": plot_entry,
            "全景尾帧": None,
            "时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        with open(os.path.join(out, "尾帧记录.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

        note = "" if not args.record_only else f"（{plot_entry['方式']}，没改图片）"
        print(f"单帧模式（plot-only）：总帧数 {total}，{fps:g} fps，无站位尾镜切入点")
        print(f"剧情尾帧：第 {plot_entry['帧']} 帧（{plot_entry['秒']:.2f} 秒）→ {plot}{note}")
        return

    if total < 2:
        cap.release()
        raise SystemExit(f"双帧硬切检测需要至少 2 帧，当前视频仅有 {total} 帧；若无站位尾镜请使用 --plot-only")

    # 默认双帧模式：只解码结尾部分，不读全片
    first, frames = read_tail_frames(cap, total, int(args.tail * fps) + 1)
    cap.release()
    if len(frames) < 2:
        raise SystemExit(f"结尾有效帧数不足（{len(frames)} 帧），无法检测硬切点")

    # 变化最大的一帧就是尾镜硬切进来的第一帧
    gray = [cv2.cvtColor(f, cv2.COLOR_BGR2GRAY).astype(float) for f in frames]
    diffs = [np.abs(gray[i] - gray[i - 1]).mean() for i in range(1, len(gray))]
    best = int(np.argmax(diffs))
    cut = first + best + 1
    others = sorted(diffs)[:-1]
    typical = float(np.median(others)) if others else 0.0
    if diffs[best] < max(10.0, typical * 5):
        raise SystemExit(
            f"结尾 {args.tail:g} 秒内没有明显硬切（最大差值 {diffs[best]:.1f}），未保存。"
            "这条视频可能没有站位尾镜；若确认无尾镜且仅需正戏末帧，请改用 --plot-only"
        )

    if not args.record_only:
        save_image(plot, frames[best])
        save_image(wide, frames[-1])

    def entry(path, index, frame):
        e = {"文件": os.path.basename(path), "帧": index, "秒": round(index / fps, 2), "方式": "截取"}
        if not args.record_only:
            return e
        if not os.path.exists(path):
            return None
        if same_image(frame, path):
            e["方式"] = "补记"
            return e
        # 已有图片不是算出来的这一帧（比如当初手动截的），按图片在全片里找
        found, diff = match_frame(args.video, path)
        if found is None:
            return None
        return {
            "文件": os.path.basename(path),
            "帧": found,
            "秒": round(found / fps, 2),
            "方式": f"补记（按图片在全片里匹配，差值 {diff:.1f}）",
        }

    record = {
        "视频": os.path.basename(args.video),
        **({"来源组": args.group, "源片路径": os.path.abspath(args.video)} if args.group else {}),
        "模式": "dual",
        "总帧数": total,
        "fps": round(fps, 3),
        "视频时长秒": round(total / fps, 2),
        "尾镜切入秒": round(cut / fps, 2),
        "剧情尾帧": entry(plot, cut - 1, frames[best]),
        "全景尾帧": entry(wide, total - 1, frames[-1]),
        "时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    with open(os.path.join(out, "尾帧记录.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")

    print(f"总帧数 {total}，{fps:g} fps，尾镜从第 {cut} 帧（{cut / fps:.2f} 秒）切入")
    for label, e, path in (("剧情尾帧", record["剧情尾帧"], plot), ("全景尾帧", record["全景尾帧"], wide)):
        if e is None:
            print(f"{label}：没有图片，不记录")
        else:
            note = "" if e["方式"] == "截取" else f"（{e['方式']}，没改图片）"
            print(f"{label}：第 {e['帧']} 帧（{e['秒']:.2f} 秒）→ {path}{note}")


if __name__ == "__main__":
    main()
