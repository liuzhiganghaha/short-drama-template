"""Zealman 面板预置工作流登记表：别名、键名、可选值和校验。

默认的 U06 直连不在这里，它走 u08.py 的 build_workflow。这里的工作流都走
POST /api/workflow/generate。键名和可选值来自 references/zealman/workflows.md，
可用 `u08.py workflows --check` 和当前机器核对。
"""
ASPECTS = {
    "16:9": "16:9 (Widescreen)", "9:16": "9:16 (Portrait Widescreen)",
    "4:3": "4:3 (Standard)", "3:4": "3:4 (Portrait Standard)",
    "3:2": "3:2 (Photo)", "2:3": "2:3 (Portrait Photo)",
    "1:1": "1:1 (Square)", "21:9": "21:9 (Ultrawide)",
}
_MP_04_20 = [0.4, 0.5, 0.6, 0.7, 0.8, 1.0, 1.2, 1.5, 2.0]


def _gen(wid, label, tag, duration_key, mp, mp_default, **kw):
    return {"id": wid, "label": label, "kind": "generate", "tag": f"-{tag}", "duration_key": duration_key,
            "mp": mp, "mp_default": mp_default, "video": False, "mp2": None, "mp2_default": None, **kw}


PANEL_WORKFLOWS = {
    "u00": _gen("API-U00-闹闹版_s", "闹闹版：可传 1 段参考视频，固定放大 ×1.5", "U00", "seconds",
                [0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0], 0.4, video=True),
    "u22": _gen("API-U22-9图3音", "单段高分辨率，不再放大", "U22", "seconds", _MP_04_20, 1.5),
    "u08": _gen("API-U08", "两段采样", "U08", "value",
                [0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 1.0], 0.4,
                mp2=[0.6, 0.7, 0.8, 1.0, 1.2, 1.5, 2.0], mp2_default=1.0),
    "u30": _gen("API-U30", "固定潜空间放大 ×1.5", "U30", "seconds",
                [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 1.0], 0.7),
    "u06v9": _gen("API-U06V9-9图3音", "U06 V9 版", "U06V9", "seconds", _MP_04_20, 1.2),
    "z10": {"id": "API-Z10-专业视频补帧", "label": "插帧，倍率 2 或 2.5", "kind": "video", "tag": "", "video": True},
    "m19": {"id": "API-M19去字幕", "label": "去字幕，源视频建议不超过 30 秒", "kind": "video", "tag": "", "video": True},
}

U06_ONLY_FLAGS = ("preset", "unet", "clip", "resolution", "superres", "seed")
PANEL_FLAGS = ("aspect", "megapixels", "megapixels2", "multiplier", "force_rate", "video")


def find_workflow(name):
    """返回登记项；u06 返回 None，表示走默认的直连 ComfyUI。"""
    key = (name or "u06").strip()
    if key.lower() == "u06":
        return None
    w = PANEL_WORKFLOWS.get(key.lower())
    if w:
        return w
    for w in PANEL_WORKFLOWS.values():
        if w["id"] == key:
            return w
    raise SystemExit(f"--workflow 只能是 u06、{'、'.join(PANEL_WORKFLOWS)}，或完整 workflow_id；收到：{name}")


def _flag(name):
    return "--" + name.replace("_", "-")


def _given(args, name):
    return getattr(args, name, None) is not None


def check_flags(w, args):
    """当前工作流用不到的参数直接报错，不静默忽略。"""
    if w is None:
        bad = [_flag(n) for n in PANEL_FLAGS if _given(args, n)]
        if bad:
            raise SystemExit(f"U06 直连不接受 {'、'.join(bad)}；要用这些设置，请用 --workflow 选面板工作流")
        return
    allowed = set()
    if w["kind"] == "video":
        allowed = {"video", "multiplier" if w["id"].startswith("API-Z10") else "force_rate"}
    else:
        allowed = {"aspect", "megapixels"}
        if w["mp2"]:
            allowed.add("megapixels2")
        if w["video"]:
            allowed.add("video")
    bad = [_flag(n) for n in U06_ONLY_FLAGS + PANEL_FLAGS if _given(args, n) and n not in allowed]
    if w["kind"] == "video":
        bad += [_flag(n) for n in ("md", "prompt_file", "image", "audio", "duration") if getattr(args, n, None)]
    if bad:
        raise SystemExit(f"{w['id']} 不接受 {'、'.join(bad)}")


def num(x):
    """整数值按整数传，和面板示例一致（1 而不是 1.0）。"""
    x = float(x)
    return int(x) if x.is_integer() else x


def _choice(value, choices, flag):
    if float(value) not in [float(c) for c in choices]:
        raise SystemExit(f"{flag} 只能是：{'、'.join(str(num(c)) for c in choices)}")
    return num(value)


def _aspect(args):
    raw = getattr(args, "aspect", None) or "16:9"
    if raw in ASPECTS:
        return ASPECTS[raw]
    if raw in ASPECTS.values():
        return raw
    raise SystemExit(f"--aspect 只能是：{'、'.join(ASPECTS)}")


def video_tag(w, args):
    """后处理成片的文件名标记。"""
    if w["id"].startswith("API-Z10"):
        return f"插帧x{num(args.multiplier if args.multiplier is not None else 2)}"
    return "去字幕"


def settings(w, args):
    """非素材的 input_values。素材和提示词由 u08.py 填。"""
    if w["kind"] == "video":
        if w["id"].startswith("API-Z10"):
            return {"value": _choice(args.multiplier if args.multiplier is not None else 2, [2, 2.5], "--multiplier")}
        rate = args.force_rate if args.force_rate is not None else 24
        if not 1 <= rate <= 240:
            raise SystemExit("--force-rate 只能是 1–240 的整数")
        return {"force_rate": rate}

    d = args.duration
    if float(d) != int(d) or not 1 <= d <= 15:
        raise SystemExit(f"{w['id']} 的时长只能是 1–15 的整数秒，当前是 {d:g}；请用 --duration 指定")
    values = {w["duration_key"]: int(d)}

    mp = _choice(args.megapixels if args.megapixels is not None else w["mp_default"], w["mp"], "--megapixels")
    values.update({"aspect_ratio": _aspect(args), "megapixels": mp})
    if w["mp2"]:
        values["aspect_ratio_2"] = values["aspect_ratio"]
        values["megapixels_2"] = _choice(
            args.megapixels2 if args.megapixels2 is not None else w["mp2_default"], w["mp2"], "--megapixels2")
    return values


def expected_keys(w):
    """这条工作流应当开放的键，用于和面板核对。"""
    if w["kind"] == "video":
        return ["ref_video_0", "value" if w["id"].startswith("API-Z10") else "force_rate"]
    keys = [f"ref_image_{i}" for i in range(9)] + [f"ref_audio_{i}" for i in range(3)]
    keys += ["prompt", w["duration_key"], "aspect_ratio", "megapixels"]
    if w["video"]:
        keys.append("ref_video_0")
    if w["mp2"]:
        keys += ["aspect_ratio_2", "megapixels_2"]
    return keys


def describe():
    """给 `workflows` 子命令输出。"""
    rows = [{"别名": "u06", "workflow_id": "U06 直连 ComfyUI（默认）",
             "说明": "可换模型、超清 2×、三档预设，只出 16:9"}]
    for alias, w in PANEL_WORKFLOWS.items():
        row = {"别名": alias, "workflow_id": w["id"], "说明": w["label"]}
        if w["kind"] == "generate":
            row.update({"参考视频": w["video"], "megapixels": w["mp"], "默认": w["mp_default"]})
            if w["mp2"]:
                row.update({"megapixels2": w["mp2"], "megapixels2默认": w["mp2_default"]})
        rows.append(row)
    return rows
