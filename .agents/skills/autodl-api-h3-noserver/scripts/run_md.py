#!/usr/bin/env python3
"""按项目里的 h3_提示词/*.md 提交官网 autodl.art ComfyUI 工作流。

读取 Markdown 里的「上传顺序表」和 ```text 提示词块：
  Picture n → ref_image_{n-1}
  Audio n   → ref_audio_{n-1}
时长取「总时长：N 秒」，分辨率/工作流从命令行传入，轮询并立即下载。

用法：
  python3 run_md.py 第34集_婚礼/h3_提示词/01P_只有你.md
  python3 run_md.py 某.md --resolution 960p横 --workflow minimax_h3_zm_nono
  python3 run_md.py 某.md --dry-run          # 只打印映射，不提交
"""
import argparse
import base64
import io
import os
import random
import re
import sys
import time

import requests
from PIL import Image

BASE = "https://autodl.art"
SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY_FILE = os.path.join(SKILL_DIR, "api-keys.txt")

# 与 reference/workflows.md 保持一致
ENUMS = {
    "minimax_h3_zm_u24": ["480p横", "480p竖", "768p横", "768p竖", "480p(1:1)", "768p(1:1)"],
    "minimax_h3_zm_u22": ["480p竖", "768p竖", "480p横", "768p横"],
    "minimax_h3_zm_u08": ["480p横", "480p竖", "768p横", "768p竖", "480p(1:1)", "768p(1:1)"],
    "minimax_h3_zm_u30": ["480p竖", "768p竖", "960p竖", "480p横", "768p横", "960p横"],
    "minimax_h3_zm_nono": ["480p竖", "768p竖", "960p竖", "480p横", "768p横", "960p横"],
    "minimax_h3_image_audio_to_video_v2_15s": ["480p竖", "768p竖", "480p横", "768p横"],
    "minimax_h3_lightx2v_v5_15s": ["480p竖", "768p竖", "480p横", "768p横", "480p(1:1)", "768p(1:1)"],
    "minimax_h3_image_audio_to_video_v2": ["480p竖", "768p竖", "1080p竖", "480p横", "768p横", "1080p横"],
    "minimax_h3_lightx2v_v5": ["480p竖", "768p竖", "1080p竖", "480p横", "768p横", "1080p横",
                               "480p(1:1)", "768p(1:1)", "1080p(1:1)"],
    "minimax_h3_zm_titi": ["768p竖", "768p横"],
    "minimax_h3_zm_titim": ["768p竖", "768p横"],
}
NO_SEED = {"minimax_h3_zm_u22", "minimax_h3_zm_nono", "minimax_h3_zm_titi", "minimax_h3_zm_titim"}
PROMPT_LIMIT = {"minimax_h3_zm_u22": 20000, "minimax_h3_zm_u30": 20000, "minimax_h3_zm_nono": 20000}

MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp",
        ".mp3": "audio/mpeg", ".wav": "audio/wav", ".flac": "audio/flac",
        ".m4a": "audio/mp4", ".mp4": "audio/mp4"}


def parse_md(md_path):
    md_dir = os.path.dirname(os.path.abspath(md_path))
    text = open(md_path, encoding="utf-8").read()
    rows = re.findall(r"^\|\s*(Picture|Audio)\s+(\d+)\s*\|\s*`([^`]+)`", text, re.M)
    duration = re.search(r"总时长[:：]\s*(\d+)\s*秒", text)
    prompt = re.search(r"```text\n(.*?)\n```", text, re.S)
    if not rows:
        sys.exit("没找到「上传顺序表」（|Picture n|`路径`|）")
    if not prompt:
        sys.exit("没找到 ```text 提示词块")
    return md_dir, rows, int(duration.group(1)) if duration else None, prompt.group(1)


def data_url(path):
    ext = os.path.splitext(path)[1].lower()
    mime = MIME.get(ext)
    if not mime:
        sys.exit(f"官网不接受该格式：{path}")
    with open(path, "rb") as f:
        raw = f.read()
    if mime.startswith("image/"):
        im = Image.open(io.BytesIO(raw))
        if max(im.size) > 2048:
            im.thumbnail((2048, 2048))
            buf = io.BytesIO()
            if ext == ".png":
                im.save(buf, "PNG")
            else:
                im.convert("RGB").save(buf, "JPEG", quality=92)
            raw = buf.getvalue()
    return f"data:{mime};base64," + base64.b64encode(raw).decode()


def find_url(v):
    if isinstance(v, str):
        return v if v.startswith(("http://", "https://")) else ""
    if isinstance(v, list):
        return next((u for u in map(find_url, v) if u), "")
    if isinstance(v, dict):
        for k in ("video_url", "result_url", "output_url", "file_url", "url"):
            if isinstance(v.get(k), str) and v[k].startswith(("http://", "https://")):
                return v[k]
        for k in ("results", "result", "outputs", "output", "files", "data"):
            if k in v:
                u = find_url(v[k])
                if u:
                    return u
    return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("md")
    ap.add_argument("--workflow", default="minimax_h3_zm_nono",
                    help="默认 minimax_h3_zm_nono（官网闹闹）")
    ap.add_argument("--resolution", default="480p横", help="默认 480p横（预览档）")
    ap.add_argument("--duration", type=int, help="默认取文件里的「总时长：N 秒」")
    ap.add_argument("--out", help="默认 <md目录>/../视频/<workflow>-<文件名>-<分辨率>.mp4")
    ap.add_argument("--key-index", type=int, default=1, help="用 api-keys.txt 的第几把")
    ap.add_argument("--dry-run", action="store_true", help="只打印请求映射，不提交")
    args = ap.parse_args()

    md_dir, rows, md_duration, prompt = parse_md(args.md)
    duration = args.duration or md_duration
    if duration is None:
        sys.exit("文件里没有「总时长」，请用 --duration 指定")
    if not (1 <= duration <= 15):
        sys.exit(f"duration 必须是 1–15 的整数秒，现在是 {duration}")
    if args.workflow not in ENUMS:
        sys.exit(f"未知 workflow_id：{args.workflow}")
    if args.resolution not in ENUMS[args.workflow]:
        sys.exit(f"{args.workflow} 的 resolution 只能是：{'、'.join(ENUMS[args.workflow])}")

    limit = PROMPT_LIMIT.get(args.workflow, 10000)
    if len(prompt) > limit:
        sys.exit(f"提示词 {len(prompt)} 字，超过 {args.workflow} 的 {limit} 字上限")

    body = {"prompt": prompt, "resolution": args.resolution, "duration": duration}
    if args.workflow not in NO_SEED:
        body["seed"] = random.randint(1, 2 ** 31 - 1)

    max_p = max_a = 0
    for kind, n, rel in rows:
        path = os.path.normpath(os.path.join(md_dir, rel))
        if not os.path.isfile(path):
            sys.exit(f"素材不存在：{path}")
        key = {"Picture": "image", "Audio": "audio"}[kind]
        idx = int(n) - 1
        body[f"ref_{key}_{idx}"] = data_url(path)
        size = len(body[f"ref_{key}_{idx}"])
        print(f"{kind} {n} → ref_{key}_{idx}  {os.path.basename(path)}  ({size // 1024} KB base64)")
        if kind == "Picture":
            max_p = max(max_p, int(n))
        else:
            max_a = max(max_a, int(n))

    for n in map(int, re.findall(r"<Picture (\d+)>", prompt)):
        if n > max_p:
            sys.exit(f"提示词引用了 <Picture {n}>，但只传了 {max_p} 张图")
    for n in map(int, re.findall(r"<Audio (\d+)>", prompt)):
        if n > max_a:
            sys.exit(f"提示词引用了 <Audio {n}>，但只传了 {max_a} 段音频")

    print(f"→ {args.workflow}  {args.resolution}  {duration}s  提示词 {len(prompt)} 字")
    if args.dry_run:
        print("dry-run，不提交")
        return

    keys = [k.strip() for k in open(KEY_FILE).read().splitlines() if k.strip()]
    if not (1 <= args.key_index <= len(keys)):
        sys.exit(f"key-index 超出范围（共 {len(keys)} 把）")
    headers = {"Authorization": keys[args.key_index - 1],
               "Content-Type": "application/json", "Accept": "application/json"}
    print(f"使用 Key {args.key_index}")

    t0 = time.time()
    r = requests.post(f"{BASE}/api/v1/comfyui/comfyui_workflow/{args.workflow}",
                      headers=headers, json=body, timeout=180)
    if r.status_code in (401, 403):
        sys.exit("Key 无效或无权限")
    r.raise_for_status()
    d = r.json()
    if str(d.get("code", "")).lower() != "success" or not d.get("data", {}).get("task_id"):
        sys.exit(f"提交失败：{d.get('msg') or d}")
    task = d["data"]["task_id"]
    print(f"task_id {task}")

    fails = 0
    while True:
        try:
            rr = requests.get(f"{BASE}/api/v1/comfyui/comfyui_workflow/result/{task}",
                              headers=headers, timeout=30)
            rr.raise_for_status()
            data = rr.json()["data"]
            fails = 0
        except Exception as e:
            fails += 1
            print(f"查询异常 {fails}：{e}")
            if fails >= 4:
                sys.exit("连续查询失败，task_id 已保存，可稍后手动续查")
            time.sleep(5)
            continue
        status = str(data.get("status", "")).upper()
        print(f"[{int(time.time() - t0)}s] {status}")
        if status in ("SUCCESS", "COMPLETED", "SUCCEEDED"):
            url = find_url(data)
            if not url:
                print(data)
                sys.exit("成功但没找到结果 URL")
            out = args.out
            if not out:
                stem = os.path.splitext(os.path.basename(args.md))[0]
                out = os.path.join(md_dir, "..", "视频", f"{args.workflow}-{stem}-{args.resolution}.mp4")
            out = os.path.normpath(out)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with open(out, "wb") as f:
                f.write(requests.get(url, timeout=600).content)
            print(f"已保存 {out}")
            return
        if status in ("FAILED", "ERROR", "CANCELLED", "CANCELED"):
            sys.exit(f"任务失败：{data.get('message') or data}")
        time.sleep(5)


if __name__ == "__main__":
    main()
