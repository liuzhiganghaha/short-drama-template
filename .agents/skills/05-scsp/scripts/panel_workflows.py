"""Zealman 面板预置工作流登记表：别名、键名、可选值和校验。

可选的 U06 直连不在这里，它走 u08.py 的 build_workflow。这里的工作流都走
POST /api/workflow/generate。键名和可选值来自 references/zealman/workflows.md，
可用 `u08.py workflows --check` 和当前机器核对。

u0x 不是登记的 API 工作流，而是面板前端「群主无限版 U0X」页面：整张
workflow_template 提交（kind=template），模板见 references/U0X-workflow.json。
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
    "u06v9": _gen("API-U06V9-9图3音", "MINIMAX-H3 单次采样参考生视频（Singularity v1.3 模型，8 步）", "U06V9", "seconds", _MP_04_20, 1.2),
    "z10": {"id": "API-Z10-专业视频补帧", "label": "插帧，倍率 2 或 2.5", "kind": "video", "tag": "", "video": True},
    "m19": {"id": "API-M19去字幕", "label": "去字幕，源视频建议不超过 30 秒", "kind": "video", "tag": "", "video": True},
    # 面板前端「MINIMAX-H3 群主无限版 U0X」页面：不是 API 登记工作流，整张模板提交。
    "u0x": {"id": "U0X-API", "label": "MINIMAX-H3 群主无限版 U0X：9图1视频3音频，SelfLift 采样，默认 2MP",
            "kind": "template", "tag": "-U0X", "template": "U0X-workflow.json", "duration_key": "seconds",
            "mp": [0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 1.0, 1.2, 1.5, 2.0], "mp_default": 2.0,
            "video": True, "mp2": None, "mp2_default": None, "max_duration": 30},
}

U06_ONLY_FLAGS = ("preset", "unet", "clip", "resolution", "superres", "seed")
PANEL_FLAGS = ("aspect", "megapixels", "megapixels2", "multiplier", "force_rate", "video")

# U0X 的风格预设：`--style` 取这里的键，展开成对应旋钮。
# 取值来自 references/U0X-dials-参考.md，是面板作者的推荐起点，不是实测结论。
U0X_STYLES = {
    "none": {},
    "对白": {},
    "日常": {},
    "情绪": {"h3_dramatic_light": 2},
    "打斗": {"h3_motion": 1.2, "h3_impact_frame": 4.5},
    "奇幻": {"h3_arcane_sigils": 2, "h3_aura": 2.5},
    "风暴": {"h3_storm": 2.5},
    "恐惧": {"h3_evil_dread": 1},
    "反派": {"h3_evil_cold": 1.5},
    "回忆": {"experimental/h3_x_film_artifact": 3},
    "水墨": {"h3_ink_wash": 1.5},
    "迷幻": {"h3_psychedelic": 2},
}
# 说法不一样时归到同一个预设
U0X_STYLE_ALIASES = {
    "动作": "打斗", "动作戏": "打斗", "fight": "打斗", "action": "打斗",
    "法术": "奇幻", "特效": "奇幻", "奇幻特效": "奇幻", "magic": "奇幻",
    "对话": "对白", "文戏": "对白", "dialogue": "对白",
    "惊悚": "恐惧", "恐怖": "恐惧", "horror": "恐惧",
    "旧时光": "回忆", "年代": "回忆", "memory": "回忆",
    "国风": "水墨",
    "梦境": "迷幻", "dream": "迷幻",
    "压抑": "情绪", "压迫": "情绪",
} | {k.lower(): k for k in U0X_STYLES}


def u0x_style(name):
    """把 --style 的说法归一成 U0X_STYLES 的键；不合法时报出可选值。"""
    key = (name or "").strip()
    key = U0X_STYLE_ALIASES.get(key) or U0X_STYLE_ALIASES.get(key.lower()) or key
    if key not in U0X_STYLES:
        raise SystemExit(f"--style 只能是：{'、'.join(U0X_STYLES)}（也认动作/法术/对话等说法）")
    return key


def find_workflow(name):
    """返回登记项；u06 返回 None，表示显式选择直连 ComfyUI。"""
    key = (name or "u00").strip()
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
        if getattr(args, "dial", None):
            bad.append("--dial")
        if getattr(args, "style", None):
            bad.append("--style")
        if bad:
            raise SystemExit(f"U06 直连不接受 {'、'.join(bad)}；要用这些设置，请用 --workflow 选面板工作流")
        return
    if w["kind"] == "template":
        # U0X 的模板提交：素材、时长、宽高比、像素、种子、风格预设和旋钮都能直接写进节点。
        allowed = {"aspect", "megapixels", "video", "seed", "dial", "style"}
        bad = [_flag(n) for n in U06_ONLY_FLAGS + PANEL_FLAGS if _given(args, n) and n not in allowed]
        if bad:
            raise SystemExit(f"{w['id']} 不接受 {'、'.join(bad)}")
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
    if getattr(args, "dial", None):
        bad.append("--dial")
    if getattr(args, "style", None):
        bad.append("--style")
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
    max_duration = 18 if w["id"] == PANEL_WORKFLOWS["u00"]["id"] else 15
    if float(d) != int(d) or not 1 <= d <= max_duration:
        raise SystemExit(f"{w['id']} 的时长只能是 1–{max_duration} 的整数秒，当前是 {d:g}；请用 --duration 指定")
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
        elif w["kind"] == "template":
            row.update({"参考视频": w["video"], "megapixels": w["mp"], "默认": w["mp_default"],
                        "时长上限": w["max_duration"], "模板": w["template"],
                        "风格预设": list(U0X_STYLES),
                        "旋钮": "用 --dial 名称=数值，见 references/U0X-节点说明.md"})
        rows.append(row)
    return rows
