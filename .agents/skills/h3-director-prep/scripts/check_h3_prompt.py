#!/usr/bin/env python3
"""Minimal deterministic hard-error validator for MiniMax H3 prompt markdown files.

Zero warnings — enforces only objective mechanical rules that `05-scsp/scripts/u08.py`
cannot fully guarantee on its own:
1. No background music (`non_diegetic_music` must be `N/A`, required header in `overall_soundscape`, no music cues).
2. Exact document & section structure (`## 提示词`, single ```text block, Ref2VA 6 or Base 3 sections in order, I2VA/FL2VA keyframe structure).
3. Valid integer duration, sequential shot headers & strictly increasing timestamps, panel cap on `--check-submit`, and Prep handoff alignment.
4. No residual `@图片N/@音频N/@视频N` placeholders; complete, contiguous upload manifest & label bindings; real disk files; day/night conflict guard.
5. Dialogue `<d>[Language] ...</d>` integrity (paired, full English language name, no pinyin), sequential `(S1..SN)` & voice/subject bindings, verbatim card dialogue & fixed blocks, and closed-lips guard on on-screen off-screen voiceover.
6. Tail-frame switch alignment, sketch A-chain cycle, and fixed templates (`render_fixed.py`).

Standard library only. Exit code 0 = PASS, 1 = FAIL (errors found).
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple


REF2VA_SECTIONS = [
    "subject_definitions",
    "summary",
    "retention_analysis",
    "detailed_description",
    "overall_soundscape",
    "non_diegetic_music",
]

BASE_SECTIONS = [
    "integrated_multimodal_description",
    "overall_soundscape",
    "non_diegetic_music",
]

TAIL_KW_RE = re.compile(
    r"spatial blocking reference|站位尾镜|全景尾镜|全景站位|站位记录大全景|高位站位|"
    r"高位(?:斜)?俯拍[^。；\n]{0,40}(?:站位|大全景)|硬切(?:至|到)(?:站位记录大全景|固定全景站位)|"
    r"固定全景[^。；\n]{0,40}保持\s*3\s*秒|(?:定格末态|定格状态|全程静止)[^。；\n]{0,24}无(?:新|新增)?动作[^。；\n]{0,12}无台词|"
    r"staging\s+tail|blocking\s+tail|wide\s+staging\s+shot|panoramic\s+staging",
    flags=re.IGNORECASE,
)


def extract_prompt_body(
    md_text: str, compat_legacy: bool = False
) -> Tuple[str, bool, str, str, List[str], List[str]]:
    """Extract the H3 prompt copy block aligned with `05-scsp/scripts/u08.py`."""
    errors: List[str] = []

    h2_matches = list(re.finditer(r"(?m)^##\s*提示词\s*$", md_text))
    if len(h2_matches) > 1:
        errors.append(
            f"文档存在 {len(h2_matches)} 个 `## 提示词` 标题（下游 `u08.py` 只会抓取第一个，必须保持唯一 `## 提示词`）。"
        )

    if h2_matches:
        h2 = h2_matches[0]
        header_before = md_text[: h2.start()]
        rest = md_text[h2.end() :]
        next_h2 = re.search(r"(?m)^##\s+", rest)
        sec_body = rest[: next_h2.start()] if next_h2 else rest
        remarks_after = rest[next_h2.start() :] if next_h2 else ""

        u08_fences = list(re.finditer(r"```(?:text)?\n(.*?)```", sec_body, flags=re.DOTALL))
        any_fences = list(re.finditer(r"(`{3,})([^\n]*)\n(.*?)\1", sec_body, flags=re.DOTALL))
        h3_fences = [
            m
            for m in any_fences
            if "detailed_description" in m.group(3)
            or "integrated_multimodal_description" in m.group(3)
        ]
        if len(h3_fences) > 1:
            errors.append(
                f"`## 提示词` 区块内检测到 {len(h3_fences)} 个 H3 代码块（必须保持唯一代码块，防止下游脚本抓错段）。"
            )
        if u08_fences:
            chosen = next(
                (
                    m
                    for m in u08_fences
                    if "detailed_description" in m.group(1)
                    or "integrated_multimodal_description" in m.group(1)
                ),
                u08_fences[0],
            )
            return chosen.group(1).strip(), True, header_before, remarks_after, errors, []
        if h3_fences:
            if not compat_legacy:
                lang = h3_fences[0].group(2).strip()
                errors.append(
                    f"`## 提示词` 下代码块语言标识为 `{lang}`，但下游 `05-scsp/scripts/u08.py` 只识别 ```` ```text ```` 或裸 ```` ``` ````，请改为 ```` ```text ````。"
                )
            return h3_fences[0].group(3).strip(), True, header_before, remarks_after, errors, []
        errors.append(
            "`## 提示词` 区块内未找到 ```` ```text ```` 代码块（下游 `05-scsp/scripts/u08.py` 无法解析）。"
        )
        return sec_body.strip(), False, header_before, remarks_after, errors, []

    any_h3_fences = [
        m
        for m in re.finditer(r"(`{3,})([^\n]*)\n(.*?)\1", md_text, flags=re.DOTALL)
        if "detailed_description" in m.group(3)
        or "integrated_multimodal_description" in m.group(3)
    ]
    if any_h3_fences:
        m = any_h3_fences[0]
        header_before = md_text[: m.start()]
        remarks_after = md_text[m.end() :]
        if not compat_legacy:
            errors.append(
                "检测到 H3 提示词代码块，但缺少精确二级标题 `## 提示词`（下游 `05-scsp/scripts/u08.py` 依赖 `^## 提示词$` 定位正文）。"
            )
        if len(any_h3_fences) > 1:
            errors.append(f"文档存在 {len(any_h3_fences)} 个 H3 提示词代码块，必须保持唯一。")
        return m.group(3).strip(), True, header_before, remarks_after, errors, []

    return md_text.strip(), False, "", "", errors, []


def detect_mode(body: str) -> Optional[str]:
    if "detailed_description" in body or "subject_definitions" in body:
        return "Ref2VA"
    if "integrated_multimodal_description" in body:
        return "Base"
    return None


def split_sections(
    body: str, section_names: List[str]
) -> Tuple[Dict[str, str], List[str]]:
    pattern = re.compile(
        r"(?m)^(?:#+\s*|\*\*)?("
        + "|".join(re.escape(s) for s in section_names)
        + r")(?:\*\*)?(?:\s*:\s*|\s*$)"
    )
    matches = list(pattern.finditer(body))
    sections: Dict[str, str] = {}
    found_order: List[str] = []
    for idx, m in enumerate(matches):
        name = m.group(1)
        found_order.append(name)
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(body)
        if name not in sections:
            sections[name] = body[start:end].strip()
    return sections, found_order


def check_section_structure(
    mode: str, required: List[str], sections: Dict[str, str], found_order: List[str]
) -> List[str]:
    errors: List[str] = []
    missing = [s for s in required if s not in sections]
    if missing:
        errors.append(f"{mode} 模式缺少必备字段：{', '.join(missing)}。")

    seen = set()
    dups = []
    for name in found_order:
        if name in seen and name not in dups:
            dups.append(name)
        seen.add(name)
    if dups:
        errors.append(f"{mode} 模式存在重复字段：{', '.join(dups)}。")

    expected_positions = [required.index(s) for s in found_order if s in required]
    if expected_positions != sorted(expected_positions):
        errors.append(
            f"{mode} 模式字段顺序错误（当前：{' → '.join(found_order)}；要求：{' → '.join(required)}）。"
        )
    return errors


def strip_dialogue_tags(text: str) -> str:
    return re.sub(r"<d>.*?</d>", "<d></d>", text, flags=re.DOTALL)


def split_timeline_shots(timeline_text: str) -> List[Tuple[int, re.Match, int, int]]:
    masked = re.sub(
        r"<d>.*?</d>",
        lambda m: " " * len(m.group(0)),
        timeline_text,
        flags=re.DOTALL,
    )
    raw_matches = list(
        re.finditer(
            r"\[Shot\s+(\d+)\](?:\s*At\s+(\d{2}):(\d{2})(?:\.(\d{1,3}))?)?",
            masked,
        )
    )
    inline_ref_re = re.compile(
        r"(?:\b(?:from|in|of|to|as|by|between|and|see|than)\s+|\(\s*)$",
        flags=re.IGNORECASE,
    )
    valid = [
        m
        for m in raw_matches
        if not (inline_ref_re.search(masked[max(0, m.start() - 20) : m.start()]) and m.group(2) is None)
    ]
    result: List[Tuple[int, re.Match, int, int]] = []
    for idx, m in enumerate(valid):
        end = valid[idx + 1].start() if idx + 1 < len(valid) else len(timeline_text)
        result.append((int(m.group(1)), m, m.start(), end))
    return result


def is_staging_tail_shot(
    shot_raw: str, is_last: bool, duration: Optional[int], total_shots: int
) -> bool:
    if not is_last or total_shots < 2:
        return False
    return bool(TAIL_KW_RE.search(shot_raw)) or (duration is not None and duration > 15)


def parse_shot_timestamp(m: re.Match) -> Optional[float]:
    if m.group(2) is None or m.group(3) is None:
        return None
    mins = int(m.group(2))
    secs = int(m.group(3))
    ms = m.group(4)
    return mins * 60 + secs + float(f"0.{(ms or '0').ljust(3, '0')}")


def parse_duration_seconds(
    full_text: str,
    body: str,
    used_fence: Optional[bool] = None,
    summary_text: str = "",
    header_before: Optional[str] = None,
    mode: Optional[str] = None,
    workflow: str = "u00",
    timeline_text: str = "",
) -> Tuple[Optional[int], List[str], List[str]]:
    errors: List[str] = []

    if used_fence is None:
        used_fence = body != full_text.strip()
    header_scope = header_before if header_before is not None else (full_text.replace(body, "", 1) if used_fence else "")
    summary_scope = summary_text or body[:400]

    if mode == "Ref2VA":
        if not re.search(r"summary:\s*\n[^\n]*?(?:\d+(?:\.\d+)?)\s*(?:seconds|秒)", body, flags=re.IGNORECASE):
            if re.search(r"(?m)^summary:\s+\S", body):
                errors.append(
                    "`summary:` 后未换行（当前为单行 `summary: ...`），未改动的 `05-scsp/scripts/u08.py` 要求 `summary:` 独立成行后换行，且下一行首行必须包含 `N 秒` 或 `N seconds`。"
                )
            else:
                errors.append(
                    "`summary:` 换行后的首行未检测到 `N 秒` 或 `N seconds`（未改动的 `05-scsp/scripts/u08.py` 依赖 `summary:\\n` 首行自动提取时长）。"
                )

    dec_patterns = [
        r"(?:总时长|视频时长|duration)\*{0,2}\s*[：:=]?\s*\*{0,2}(\d+\.\d+)\s*(?:秒|s\b|seconds?)",
        r"(?:^|[\n\-*•｜|]\s*)时长\*{0,2}\s*[：:=]\s*\*{0,2}(\d+\.\d+)\s*(?:秒|s\b|seconds?)",
        r"(?:生成|共)\s*(\d+\.\d+)\s*秒(?:的|写实|真人|视频|片段)?",
        r"\b(\d+\.\d+)[- ]seconds?(?:\s+(?:video|clip|target|live-action|cinematic|sequence)|[,\.])",
    ]
    for scope_text in (header_scope, summary_scope):
        clean_scope = re.sub(r"\bat\s+\d+\.\d+\s+seconds?\b", " ", scope_text, flags=re.IGNORECASE)
        for pat in dec_patterns:
            for m in re.finditer(pat, clean_scope, flags=re.IGNORECASE):
                errors.append(
                    f"总时长不能含小数（发现 {m.group(1)} 秒），必须向上取整为 4–15（带 3 秒全景站位尾镜时最高 18）的整数秒。"
                )

    int_patterns = [
        r"(?:总时长|视频时长|duration)\*{0,2}\s*[：:=]?\s*\*{0,2}(?<![\d.])(\d+)(?!\.\d)\s*(?:秒|s\b|seconds?)",
        r"(?:^|[\n\-*•｜|]\s*)时长\*{0,2}\s*[：:=]\s*\*{0,2}(?<![\d.])(\d+)(?!\.\d)\s*(?:秒|s\b|seconds?)",
        r"[|｜]\s*(?<![\d.])(\d+)(?!\.\d)\s*秒(?![\d.])",
        r"(?:生成|共)\s*(?<![\d.])(\d+)(?!\.\d)\s*秒(?:的|写实|真人|视频|片段|镜头)?",
        r"(?<![\d.])(\d+)(?!\.\d)[- ]seconds?(?:\s+(?:video|clip|target|live-action|cinematic|sequence)|[,\.])",
    ]

    def find_ints(text: str) -> List[int]:
        vals: List[int] = []
        for pat in int_patterns:
            for m in re.finditer(pat, text, flags=re.IGNORECASE):
                vals.append(int(m.group(1)))
        return vals

    summary_ints = find_ints(summary_scope)
    header_ints = find_ints(header_scope) if used_fence else []
    candidates = summary_ints or header_ints

    if not candidates:
        errors.append("未能检测到明确的总时长声明（请在文档头部或 summary 中声明整数秒，如 `总时长：14 秒` 或 `14 seconds`）。")
        return None, errors, []

    if summary_ints and header_ints and summary_ints[0] != header_ints[0]:
        errors.append(
            f"文档头部声明时长（{header_ints[0]}s）与提示词正文 summary 声明时长（{summary_ints[0]}s）不一致，必须统一。"
        )

    duration = candidates[0]
    eff_timeline = timeline_text or body
    tl_shots = split_timeline_shots(eff_timeline)
    has_tail_shot = len(tl_shots) >= 2 and bool(TAIL_KW_RE.search(eff_timeline[tl_shots[-1][2] : tl_shots[-1][3]]))

    if duration < 4 or duration > 18:
        errors.append(
            f"检测到的总时长为 {duration} 秒，超出允许范围（普通组 4–15 整数秒；带 3 秒全景站位尾镜组 7–18 整数秒）。"
        )
    elif has_tail_shot and duration < 7:
        errors.append(
            f"检测到末尾含 3 秒固定全景站位尾镜，但总时长仅 {duration} 秒（正戏不足 4 秒下限；带 3 秒站位尾镜组总时长须为 7–18 整数秒）。"
        )
    elif duration > 15 and not has_tail_shot:
        errors.append(
            f"检测到的总时长为 {duration} 秒（超过常规 15 秒上限），但末镜未见 3 秒固定全景站位尾镜声明（仅带 3 秒站位尾镜组允许最高 18 整数秒）。"
        )
    return duration, errors, []


def check_shots(
    timeline_text: str, duration: Optional[int], workflow: str = "u00"
) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    shots = split_timeline_shots(timeline_text)
    if not shots:
        errors.append("时间轴正文中未找到 `[Shot 1]` 镜头标记。")
        return errors, []

    expected_num = 1
    prev_sec = 0.0
    for idx, (shot_num, m, _start, _end) in enumerate(shots):
        if shot_num != expected_num:
            errors.append(f"镜头编号不连续：期望 [Shot {expected_num}]，实际为 [Shot {shot_num}]。")
        expected_num = shot_num + 1

        if idx == 0:
            if m.group(2) is not None:
                errors.append(f"[Shot {shot_num}] 首镜不应写 `At MM:SS.mmm` 切点时码（仅 [Shot 2] 及后续镜头写时码）。")
        else:
            if m.group(2) is None or m.group(3) is None:
                errors.append(f"[Shot {shot_num}] 缺少 `At MM:SS.mmm` 切点时码（仅 [Shot 1] 可省略时码）。")
            else:
                mins = int(m.group(2))
                secs = int(m.group(3))
                ms = m.group(4)
                if secs >= 60:
                    errors.append(f"[Shot {shot_num}] 时码秒数非法（{m.group(2)}:{m.group(3)}），秒数应小于 60。")
                ts = mins * 60 + secs + float(f"0.{(ms or '0').ljust(3, '0')}")
                if ts <= prev_sec:
                    errors.append(f"[Shot {shot_num}] 时码 {ts:.3f}s 未严格大于前一镜头时码 {prev_sec:.3f}s。")
                if duration is not None and ts >= float(duration):
                    errors.append(f"[Shot {shot_num}] 时码 {ts:.3f}s 达到或超过总时长 {duration}s。")
                prev_sec = ts

    last_num, last_m, last_start, last_end = shots[-1]
    last_shot_raw = timeline_text[last_start:last_end]
    if duration is not None and duration > 15 and len(shots) < 2:
        errors.append(f"总时长为 {duration}s（超过 15 秒常规上限），但仅检测到 1 个镜头，缺少末尾独立硬切的 3 秒固定全景站位尾镜。")
    elif is_staging_tail_shot(last_shot_raw, True, duration, len(shots)):
        if "<d>" in last_shot_raw:
            errors.append(f"[Shot {last_num}] 末尾 3 秒固定全景站位尾镜不应包含 `<d>` 台词（须保持定格无动作无台词）。")
        if duration is not None and last_m.group(2) is not None and last_m.group(3) is not None:
            last_ts = parse_shot_timestamp(last_m) or 0.0
            expected_tail_start = float(duration - 3)
            if last_ts < 4.0 - 1e-6:
                errors.append(f"[Shot {last_num}] 尾镜切入时码为 {last_ts:.2f}s，正戏时长不足 4 秒下限（带 3 秒站位尾镜组正戏须 ≥4 秒、总时长 ≥7 秒）。")
            elif last_ts > 15.0 + 1e-6:
                errors.append(f"[Shot {last_num}] 正戏结束/尾镜切入时码为 {last_ts:.2f}s，超出当前工作流 `{workflow}` 的正戏 ≤15 秒上限。")
            elif abs(last_ts - expected_tail_start) > 1.5:
                errors.append(f"[Shot {last_num}] 站位尾镜起始时码为 {last_ts:.2f}s，与总时长 {duration}s 减去 3 秒尾镜（{expected_tail_start:.1f}s）偏差过大。")

            if "<d>" in timeline_text:
                m_stop = re.search(
                    r"(?:所有台词|全部台词|台词|对白)[^。；\n]{0,10}(?:已在|在)\s*(?:(\d{1,2}):(\d{2}(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*秒)\s*前(?:说完|结束|落下)",
                    last_shot_raw,
                )
                if m_stop:
                    stop_ts = (
                        int(m_stop.group(1)) * 60 + float(m_stop.group(2))
                        if m_stop.group(1) is not None
                        else float(m_stop.group(3))
                    )
                    if last_ts - stop_ts < -1e-6:
                        errors.append(f"[Shot {last_num}] 尾镜正文声明台词停声时刻为 {stop_ts:.1f}s，晚于尾镜切点 {last_ts:.2f}s，存在逻辑冲突。")

    return errors, []


def voice_only_sources(defs: str) -> Tuple[Dict[str, str], List[str]]:
    """无图独立声源按固定声明识别，和人物心声别名分开。"""
    rows = re.findall(r"(?m)^[ \t]*<Subject (\d+)>[ \t]+([^\n]+)", defs)
    names: Dict[str, str] = {}
    errors: List[str] = []
    for tag, description in rows:
        if not description.startswith("is a voice-only source"):
            continue
        match = re.fullmatch(r'is a voice-only source named "([^"<>]+)"[.] No visible body[.]', description.strip())
        if not match or not match[1].strip() or sum(n == tag for n, _ in rows) != 1:
            errors.append(f"<Subject {tag}> 纯声音主体须用唯一编号和固定声明，不可绑定画面。")
        elif match[1] in names.values():
            errors.append(f"纯声源 {match[1]} 重复定义，请复用原主体。")
        else:
            names[tag] = match[1]
    return names, errors


def inner_voice_owners(defs: str) -> Tuple[Dict[str, str], List[str]]:
    """只认独立的心声明示行，禁止用别名绕过真实主体绑定。"""
    owners: Dict[str, str] = {}
    errors: List[str] = []
    rows = re.findall(r"(?m)^[ \t]*<Subject (\d+)>[ \t]+([^\n]+)", defs)
    for alias, text in rows:
        if not text.startswith("is the voice-only inner monologue of"):
            continue
        match = re.fullmatch(
            r"is the voice-only inner monologue of <Subject (\d+)>[.]"
            r"(?: It has no visible body and never appears on screen[.])?[ \t]*",
            text,
        )
        if (
            not match
            or sum(n == alias for n, _ in rows) != 1
            or not any(n == match[1] and "voice-only" not in line for n, line in rows)
            or match[1] in owners.values()
        ):
            errors.append(f"<Subject {alias}> 心声明示行须唯一且指向已定义的实体人物。")
            continue
        owners[alias] = match[1]
    return owners, errors


def check_ref2va_labels(sections: Dict[str, str]) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    defs = sections.get("subject_definitions", "")
    defined_subjects = set(re.findall(r"<Subject\s+\d+>", defs))
    defined_audios = set(re.findall(r"<Audio\s+\d+>", defs))
    defined_pictures = set(re.findall(r"<Picture\s+\d+>", defs))
    defined_videos = set(re.findall(r"<Video\s+\d+>", defs))

    inner, inner_errs = inner_voice_owners(defs)
    sources, src_errs = voice_only_sources(defs)
    errors.extend(inner_errs)
    errors.extend(src_errs)

    pic_nums = [int(n) for n in re.findall(r"<Picture\s+(\d+)>", defs)]
    extra_subject_imgs = 0
    for ln in defs.splitlines():
        tag = re.match(r"^\s*<Subject\s+(\d+)>", ln)
        if tag and tag[1] not in inner and tag[1] not in sources:
            if not re.search(r"<(?:Picture|Audio|Video)\s+\d+>", ln) and not re.search(r"无图|文字造型|文字描述|仅文字", ln):
                extra_subject_imgs += 1
    total_ref_images = len(defined_pictures) + extra_subject_imgs
    if total_ref_images > 9 or (pic_nums and max(pic_nums) > 9):
        errors.append(
            f"Ref2VA 单组参考图数量超限（检测到 {total_ref_images} 张独立参考图，最大编号 <Picture {max(pic_nums) if pic_nums else 0}>；H3 上限为 ≤ 9 张）。"
        )
    audio_nums = [int(n) for n in re.findall(r"<Audio\s+(\d+)>", defs)]
    if len(defined_audios) > 3 or (audio_nums and max(audio_nums) > 3):
        errors.append(
            f"Ref2VA 单组参考音频数量超限（检测到 {len(defined_audios)} 段音频，最大编号 <Audio {max(audio_nums) if audio_nums else 0}>；H3 / u08.py 上限为 ≤ 3 段）。"
        )

    used_subjects, used_audios, used_pictures, used_videos = set(), set(), set(), set()
    for sec in ("summary", "retention_analysis", "detailed_description", "overall_soundscape", "non_diegetic_music"):
        sec_text = sections.get(sec, "")
        used_subjects.update(re.findall(r"<Subject\s+\d+>", sec_text))
        used_audios.update(re.findall(r"<Audio\s+\d+>", sec_text))
        used_pictures.update(re.findall(r"<Picture\s+\d+>", sec_text))
        used_videos.update(re.findall(r"<Video\s+\d+>", sec_text))

    for label_kind, used, defined in (
        ("Subject", used_subjects, defined_subjects),
        ("Audio", used_audios, defined_audios),
        ("Picture", used_pictures, defined_pictures),
        ("Video", used_videos, defined_videos),
    ):
        undefined = sorted(used - defined)
        if undefined:
            errors.append(f"正文引用了未在 `subject_definitions` 中定义或声明的 {label_kind} 标签：{', '.join(undefined)}。")

    retention = sections.get("retention_analysis", "")
    retention_speakers = re.findall(r"\(S\d+(?:\s*,\s*S\d+)*\)", retention)
    if retention_speakers:
        errors.append(f"`retention_analysis` 中不应写入说话人编号：{', '.join(sorted(set(retention_speakers)))}。")

    pano_pics = set()
    for ln in defs.splitlines():
        pm = re.match(r"^\s*(<Picture\s+\d+>)\s*(.+)", ln)
        if pm and re.search(
            r"全景尾帧|全景站位|高位站位|站位参考|站位记录|staging\s+layout|high-angle\s+staging",
            pm.group(2),
            flags=re.IGNORECASE,
        ):
            pano_pics.add(pm.group(1))
    for pic in sorted(pano_pics):
        ret_lines = [ln for ln in retention.splitlines() if pic in ln]
        if not ret_lines:
            errors.append(f"{pic} 为上段全景/高位站位参考图，但 `retention_analysis` 中缺少该标签的独立保留条目（须标 `weak_reference`）。")
        for ln in ret_lines:
            if re.search(r"\bfully_preserved\b", ln, flags=re.IGNORECASE):
                errors.append(f"{pic} 为上段全景/高位站位参考图，在 `retention_analysis` 中严禁标为 `fully_preserved`（必须标 `weak_reference`）。")
            elif re.search(r"构图锚点|首帧|关键帧|composition\s+anchor|first\s+frame|keyframe", ln, flags=re.IGNORECASE):
                errors.append(f"{pic} 为上段全景/高位站位参考图，在 `retention_analysis` 中严禁标为「构图锚点/首帧/关键帧」。")

    return errors, []


def dialogue_turns(shot: str):
    start = 0
    for block in re.finditer(r"<d>(.*?)</d>", shot, re.S):
        prefix = shot[start : block.start()]
        start = block.end()
        speaker = list(re.finditer(r"\((S\d+(?:\s*,\s*S\d+)*)\)", prefix))
        owner = speaker[-1] if speaker else None
        words = re.sub(r"^\s*\[[^\]]+\]\s*", "", block[1]).strip()
        yield prefix, owner, words


def voice_declarations(definitions: str):
    return re.findall(
        r"(?m)^[ \t]*<Audio (\d+)>[ \t]*是[ \t]*([^<()\n]*?)"
        r"[ \t]*(?:<Subject (\d+)>[ \t]*)?\((S\d+)\)",
        definitions,
    )


def check_voice_files(prompt: Path, header: str, sections: Dict[str, str], plan: Optional[Path], group: Optional[str], previous: Optional[Path] = None) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    defs = sections.get("subject_definitions", "")
    declarations = list(voice_declarations(defs))
    sources, _ = voice_only_sources(defs)
    roles = dict(re.findall(r"(?m)^\|[ \t]*Picture (\d+)[ \t]*\|[ \t]*`[^`\n]*/人物/([^/]+)/", header))
    for audio, subject, sid in re.findall(
        r"(?m)^<Audio (\d+)> is the voice-timbre reference for <Subject (\d+)> \((S\d+)\)\.", defs
    ):
        image = re.search(rf"(?m)^<Subject {subject}>[^\n]*?<Picture (\d+)>", defs)
        declarations.append((audio, roles.get(image[1], "") if image else sources.get(subject, ""), subject, sid))
    uploads = {
        n: (prompt.parent / path).resolve()
        for n, path in re.findall(r"(?m)^\|[ \t]*Audio (\d+)[ \t]*\|[ \t]*`([^`\n]+)`", header)
    }
    expected: Dict[str, Tuple[str, Path]] = {}
    if plan and group and plan.is_file():
        scope = extract_group_block(plan.read_text(encoding="utf-8"), group)[0]
        assets: Dict[str, Path] = {}
        for line in scope.splitlines():
            row = line.strip().removeprefix("- ").strip()
            if not row.startswith("音色核对｜"):
                continue
            fields = [x.strip() for x in row.split("｜")]
            if (
                len(fields) != 5
                or not fields[1]
                or not re.fullmatch(r"S\d+", fields[2])
                or not re.fullmatch(r"A\d+", fields[3])
                or not fields[4].strip("`")
            ):
                errors.append(f"音色核对行格式错误：{line}")
                continue
            _, name, sid, asset, path = fields
            target = (plan.parent / path.strip("`")).resolve()
            if sid in expected or (asset in assets and assets[asset] != target):
                errors.append(f"音色核对中 {sid} 重复或 {asset} 文件冲突。")
            expected[sid] = (name, target)
            assets[asset] = target

    seen: Dict[str, Tuple[str, str, str]] = {}
    for audio, name, subject, sid in declarations:
        actual = uploads.get(audio)
        if sid in seen and seen[sid] != (audio, name, subject):
            errors.append(f"{sid} 存在冲突的音色身份声明。")
        seen[sid] = (audio, name, subject)
        if sid in expected:
            role, target = expected[sid]
            if name != role or actual != target:
                errors.append(f"{sid} 应为{role}，音色文件应为 {target}，当前声明「{name}」对应 Audio {audio}（{actual}）。")
        elif expected:
            errors.append(f"{sid} 的 Audio {audio} 未列入本组音色核对。")
    for sid in expected.keys() - seen.keys():
        errors.append(f"{sid} 缺少带角色名的独立音色声明。")
    if expected:
        for sn, _, start, end in split_timeline_shots(sections.get("detailed_description", "")):
            shot = sections["detailed_description"][start:end]
            for prefix, owner, words in dialogue_turns(shot):
                if not owner and re.search(r"<Audio \d+>\s*(?:的)?音色|voice timbre referenced from", prefix, re.I):
                    errors.append(f"[Shot {sn}]「{words[:16]}」借音色却未注明说话人。")
                if not owner or owner[1] not in expected:
                    continue
                sid = owner[1]
                refs = re.findall(r"<Audio (\d+)>", prefix[owner.end() :])
                if sid in seen and refs != [seen[sid][0]]:
                    errors.append(f"[Shot {sn}] {sid}「{words[:16]}」须就近唯一绑定 Audio {seen[sid][0]}。")
    if previous and not previous.is_file():
        errors.append(f"前组提示词不存在：{previous}")
    return errors, []


def check_turn_bindings(timeline: str, sections: Dict[str, str]) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    inner, _ = inner_voice_owners(sections.get("subject_definitions", ""))
    subjects: Dict[str, set] = {}
    voices: Dict[str, set] = {}
    names: Dict[str, str] = {}
    for line in sections.get("subject_definitions", "").splitlines():
        for match in re.finditer(r"<(Subject|Audio) (\d+)>\s*\((S\d+)\)", line):
            target = subjects if match[1] == "Subject" else voices
            target.setdefault(match[3], set()).add(match[2])
        audio = re.match(r"\s*<Audio (\d+)>[^<>()\n]*(?:<Subject \d+>\s*)?\((S\d+)\)", line)
        if audio:
            voices.setdefault(audio[2], set()).add(audio[1])
            name = re.search(r"是\s*([\u4e00-\u9fff]{2,8})\s*<Subject \d+>", audio[0])
            if name:
                names[name[1]] = audio[2]

    copied_audio = set(
        re.findall(r"(<Audio \d+>)\s*[:：]\s*(?:fully_copy|partially_copy)", sections.get("retention_analysis", ""))
    )
    shots = [(sn, timeline[start:end]) for sn, _, start, end in split_timeline_shots(timeline)]
    for sn, shot in shots or [(1, timeline)]:
        for index, (prefix, owner, words) in enumerate(dialogue_turns(shot)):
            label = f"[Shot {sn}]「{words[:18]}」"
            if not owner:
                has_audio = re.search(r"<Audio \d+>", prefix)
                if has_audio and has_audio[0] in copied_audio:
                    continue
                if not index and not has_audio:
                    errors.append(f"{label} 前方缺少说话人编号 (Sx) 或直接复用音轨。")
                continue
            sid = owner[1]
            if "," in sid:
                continue
            before, after = prefix[: owner.start()], prefix[owner.end() :]
            subject = re.search(r"<Subject (\d+)>\s*$", before)
            if subject:
                if subjects.get(sid) and inner.get(subject[1], subject[1]) not in subjects[sid]:
                    errors.append(f"{label} 的 <Subject {subject[1]}> 与 ({sid}) 的主体定义冲突。")
                name = re.split(r"[，。！？：；、\s\]]", before[: subject.start()].rstrip())[-1]
                if name in names and names[name] != sid:
                    errors.append(f"{label} 的角色名 {name} 与 ({sid}) 的定义冲突。")
            refs = {
                a or b
                for a, b in re.findall(
                    r"<Audio (\d+)>\s*(?:的)?音色|voice timbre referenced from\s*<Audio (\d+)>", after, re.I
                )
            }
            if voices.get(sid) and refs and not refs.issubset(voices[sid]):
                errors.append(f"{label} ({sid}) 的音色引用与主体定义冲突，应核对 Audio {sorted(voices[sid])}。")
    return errors, []


def check_card_dialogue(scope: str, shots: Dict[int, str]) -> List[str]:
    def merge(turns):
        result = []
        for sid, words in turns:
            if result and result[-1][0] == sid:
                result[-1] = sid, result[-1][1] + words
            else:
                result.append((sid, words))
        return result

    errors: List[str] = []
    seen = set()
    row = r"(?m)^[ \t]*(?:-[ \t]*)?对白核对[ \t]*\[Shot (\d+)\][ \t]*[：:](.*)$"
    item = r"\((S\d+)\)\s*「([^」]+)」"
    for record in re.finditer(row, scope):
        sn, raw = int(record[1]), record[2].strip()
        if sn in seen:
            errors.append(f"[Shot {sn}] 存在重复的对白核对行，应按镜头合为一行。")
            continue
        seen.add(sn)
        if not re.fullmatch(r"(?:" + item + r"\s*)+", raw):
            errors.append(f"[Shot {sn}] 卡内对白核对格式不完整，应按发声顺序写 (S1)「原词」。")
            continue
        expected = merge(re.findall(item, raw))
        actual = merge(
            (owner[1] if owner else "未标", text)
            for _, owner, text in dialogue_turns(shots.get(sn, ""))
        )
        if expected != actual:
            errors.append(
                f"[Shot {sn}] 对白核对未通过，请核对说话人、顺序及拆句合并后的原词与标点。"
                f"卡内 {str(expected)[:140]}，成稿 {str(actual)[:140]}。"
            )
    return errors


def check_dialogue_structure(timeline: str, sections: Dict[str, str], _warnings: Optional[List[str]] = None) -> List[str]:
    errors: List[str] = []
    shots = split_timeline_shots(timeline)
    if shots and "<d>" in timeline[: shots[0][1].start()]:
        errors.append("对白必须写在分镜中，不能写在首镜前。")
    inner, problems = inner_voice_owners(sections.get("subject_definitions", ""))
    errors.extend(problems)
    sources, problems = voice_only_sources(sections.get("subject_definitions", ""))
    errors.extend(problems)
    by_subject: Dict[str, str] = {}
    by_id: Dict[str, str] = {}

    def bind(subject: str, sid: str, label: str):
        if by_subject.setdefault(subject, sid) != sid or by_id.setdefault(sid, subject) != subject:
            errors.append(f"{label} <Subject {subject}> 与 ({sid}) 的绑定和前文冲突。")

    for subject, sid in re.findall(r"<Subject (\d+)>\s*\((S\d+)\)", sections.get("subject_definitions", "")):
        bind(subject, sid, "主体定义")
    for sn, shot in [(n, timeline[a:b]) for n, _, a, b in shots] or [(1, timeline)]:
        for prefix, owner, words in dialogue_turns(shot):
            label = f"[Shot {sn}]「{words[:18]}」"
            if not owner:
                if re.search(r"<Subject \d+>\s*(?:says?\b|说出|说道)", prefix, re.I):
                    errors.append(f"{label} 开口主体缺少说话人编号。")
                continue
            before, after = prefix[: owner.start()], prefix[owner.end() :]
            ids = re.findall(r"S\d+", owner[1])
            group = len(ids) > 1
            if re.search(r"\(S\d+\)\s*(?:(?:and|和|与|、|,)\s*)?(?:<Subject \d+>\s*)?$", before):
                errors.append(f"{label} 齐声请合写为 (S1,S2)，不要并排标注编号。")
            if owner[1] != ",".join(ids) or len(ids) != len(set(ids)):
                errors.append(f"{label} 齐声编号不得重复或含空格，请用 (S1,S2)。")
            subjects = re.search(
                r"<Subject \d+>(?:\s*(?:,\s*(?:and\s+)?|and\s+|和|与|、)\s*<Subject \d+>)*\s*$",
                before,
                re.I,
            )
            tags = re.findall(r"<Subject (\d+)>", subjects[0]) if subjects else []
            cue = re.split(r"[。！？;；\n]", before)[-1] + after
            special = re.search(r"off[- ]screen|out of frame|voice[- ]?over|narrator|旁白|画外|内心独白|<scenetrans>", cue, re.I)
            if tags and len(tags) == len(ids):
                for tag, sid in zip(tags, ids):
                    if tag in sources and not re.search(r"\boff[- ]screen\b", after, re.I):
                        errors.append(f"{label} 纯声音主体 <Subject {tag}> 须标明画外发声。")
                    if tag in inner and (group or "says in an off-screen voiceover" not in after.lower()):
                        errors.append(f"{label} 心声主体只能用于独立的内心画外发声。")
                    bind(inner.get(tag, tag), sid, label)
            elif not tags and not group and not special and before.strip() and re.search(r"[一-鿿]", after):
                pass
            elif tags or not special:
                errors.append(f"{label} 开口主体与说话人数量不符，请核对 <Subject N> 和 ({owner[1]})。")
            verb = re.search(r"\b(says?)\b", after, re.I)
            if verb and verb[1].lower() != ("say" if group else "says"):
                errors.append(f"{label} 单人用 says，齐声用 say。")
            delivery = re.sub(r"<Audio \d+>|<scenetrans>", "", after).strip(" ,:，：")
            if not special and (
                not delivery
                or re.fullmatch(r"(?:using (?:the )?voice timbre referenced from|用\s*的音色)", delivery, re.I)
            ):
                errors.append(f"{label} 缺少发声句式。")
    return errors


def check_speakers_and_dialogue(
    timeline_text: str, sections: Dict[str, str], mode: Optional[str]
) -> Tuple[List[str], List[str]]:
    errors: List[str] = []

    depth = 0
    order_broken = False
    for tm in re.finditer(r"</?d>", timeline_text):
        if tm.group(0) == "<d>":
            if depth > 0:
                order_broken = True
                break
            depth += 1
        else:
            if depth == 0:
                order_broken = True
                break
            depth -= 1
    if order_broken or depth != 0:
        open_d = len(re.findall(r"<d>", timeline_text))
        close_d = len(re.findall(r"</d>", timeline_text))
        errors.append(f"时间轴正文 `<d>` 与 `</d>` 嵌套/顺序或配对非法（`<d>` {open_d} 处，`</d>` {close_d} 处）。")

    for m in re.finditer(r"<d>(.*?)</d>", timeline_text, flags=re.DOTALL):
        inner = m.group(1).strip()
        if not re.match(r"^\[[A-Za-z][A-Za-z0-9 _-]*\]\s*\S", inner):
            errors.append(f"`<d>` 台词缺少标准语种前缀 `[Language]` 或内容为空：`{inner[:40]}`。")
        if re.match(r"^\[[A-Za-z]{2,3}(?:[-_][A-Za-z]+)*\]", inner):
            errors.append(f"对白语种须用英文全称，如 [Chinese]，不能使用缩写：{inner[:24]}")
        pinyin_hits = re.findall(
            r"[\u4e00-\u9fff]\s*[（(]\s*[a-zA-Zāáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜü]+\d?\s*[）)]",
            inner,
        )
        if pinyin_hits:
            errors.append(
                f"`<d>` 台词内严禁插入括号拼音注音（检测到 {', '.join(pinyin_hits[:3])}）；多音字请直接改常见同音字或换词。"
            )

    binding_errors, _ = check_turn_bindings(timeline_text, sections)
    errors.extend(binding_errors)
    errors.extend(check_dialogue_structure(timeline_text, sections))

    for sec, content in sections.items():
        if sec not in ("detailed_description", "integrated_multimodal_description") and "<d>" in content:
            errors.append(f"`{sec}` 中不应出现 `<d>` 对白/歌词，完整台词只写在时间轴正文中。")

    clean_timeline = strip_dialogue_tags(timeline_text)
    seen_speakers: List[int] = []
    seen_set = set()
    for m in re.finditer(r"\((S\d+(?:\s*,\s*S\d+)*)\)", clean_timeline):
        for sid in re.findall(r"S(\d+)", m.group(1)):
            num = int(sid)
            if num not in seen_set:
                seen_set.add(num)
                seen_speakers.append(num)

    if seen_speakers:
        expected = list(range(1, len(seen_speakers) + 1))
        if seen_speakers != expected:
            actual_str = ", ".join(f"S{n}" for n in seen_speakers)
            expected_str = ", ".join(f"S{n}" for n in expected)
            errors.append(f"说话人编号未按首次发声顺序从 S1 连续分配（首次出现顺序：{actual_str}；期望：{expected_str}）。")

    if mode == "Ref2VA" and sections:
        defs = sections.get("subject_definitions", "")
        def_speakers = {int(x) for x in re.findall(r"\(S(\d+)\)", defs)}
        unused_def_speakers = sorted(def_speakers - seen_set)
        if unused_def_speakers:
            labels = ", ".join(f"(S{n})" for n in unused_def_speakers)
            errors.append(f"`subject_definitions` 绑定了说话人编号 {labels}，但时间轴正文中该编号从未发声（全程无台词听者不分配说话人编号）。")

    return errors, []


def check_voiceover_closed_lips(timeline_text: str, sections: Optional[Dict[str, str]] = None) -> Tuple[List[str], List[str]]:
    errors: List[str] = []

    closed_lip_re = re.compile(
        r"\b(?:lips?|mouth)\s+(?:(?:remain|remains|stay|stays|kept|keep|keeps|are|is)\s+)?"
        r"(?:(?:completely|naturally|firmly|softly|gently|lightly|tightly|quietly|still)\s+){0,2}"
        r"(?:closed|shut)\b|"
        r"\bclosed\s+lips\b|"
        r"\bkeeps?\s+(?:(?:his|her|their)\s+)?lips\s+"
        r"(?:(?:completely|naturally|firmly|softly|gently|lightly|tightly)\s+)?closed\b|"
        r"\bwithout\s+speaking\b|"
        r"\bsilent(?:ly)?\s+(?:listens?|watches?)\b|"
        r"闭唇|(?:嘴唇|双唇)[^。；\n]{0,6}(?:闭合|紧闭|抿合|合拢)",
        flags=re.IGNORECASE,
    )

    defs = (sections or {}).get("subject_definitions", "")
    sources, _ = voice_only_sources(defs)
    inner, _ = inner_voice_owners(defs)
    scene_only_subjects = {f"<Subject {n}>" for n in (*sources, *inner)}
    scene_cue_re = re.compile(
        r"场景|庭院|门廊|房间|客厅|卧室|浴室|卫生间|厨房|走廊|街道|玄关|机位|空镜|道具|背景|洗手台|浴缸|茶几|沙发|书房|办公室|病房|车内|餐厅|"
        r"\b(?:environment|scene|room|interior|exterior|hallway|corridor|street|courtyard|lobby|kitchen|bedroom|bathroom|"
        r"living\s+room|office|shop|cafe|coffee[- ]shop|restaurant|car\s+interior|alley|rooftop|garden|prop|object|table|chair|phone|document|letter|background|setting|venue|hall|banquet)\b",
        flags=re.IGNORECASE,
    )
    human_cue_re = re.compile(
        r"人物|角色|主角|配角|女性|男性|女子|男子|女孩|男孩|少女|少年|女士|男士|青年|中年|老人|妈妈|爸爸|母亲|父亲|哥哥|姐姐|弟弟|妹妹|身穿|穿着|身着|留着|长发|短发|盘发|马尾|刘海|戴着[^，,。；\n]{0,6}(?:眼镜|耳环|耳钉|项链|手表)|白石膏|音色|\(S\d+\)|"
        r"\b(?:woman|man|girl|boy|lady|gentleman|person|character|bride|groom|mother|father|sister|brother|elderly|child|teen|waiter|waitress|doctor|nurse|driver|wearing|dressed\s+in|hair|complexion|voice[- ]timbre)\b",
        flags=re.IGNORECASE,
    )
    if defs:
        for ln in defs.splitlines():
            sm = re.match(r"\s*(<Subject\s+\d+>)\s*(.+)", ln)
            if sm and scene_cue_re.search(sm.group(2)) and not human_cue_re.search(sm.group(2)):
                scene_only_subjects.add(sm.group(1))

    shots = split_timeline_shots(timeline_text)
    shot_slices = [(sn, timeline_text[s:e]) for sn, _, s, e in shots] if shots else [(1, timeline_text)]

    for shot_num, shot_raw in shot_slices:
        shot_prose = strip_dialogue_tags(shot_raw)
        mentioned_subjects = set(re.findall(r"<Subject\s+\d+>", shot_prose))
        human_subjects = mentioned_subjects - scene_only_subjects
        explicit_empty_scene = bool(
            re.search(
                r"无人|空镜|空无一人|不在画内|留在画外|无人物|空房间|空街|empty\s+(?:room|hall|street|corridor|scene)|no\s+one\s+(?:in\s+frame|visible)|unoccupied",
                shot_prose,
                flags=re.IGNORECASE,
            )
        )
        hands_only_no_face = bool(
            re.search(
                r"无人物面部|不入画人脸|绝不入画人脸|不出现人脸|不露脸|无人物口部|hands[- ]?only|no\s+face\s+(?:in\s+frame|visible)",
                shot_prose,
                flags=re.IGNORECASE,
            )
        )
        has_onscreen_person = (not hands_only_no_face) and (
            bool(human_subjects)
            or (
                not explicit_empty_scene
                and bool(re.search(r"正脸|侧脸|眉眼|脸庞|双眼|听者|坐着|站着|抬头|低头|\b(?:face|eyes|listener)\b", shot_prose, flags=re.IGNORECASE))
            )
        )

        for m in re.finditer(r"says in an off-screen voice-?over", shot_raw, flags=re.IGNORECASE):
            end_d = shot_raw.find("</d>", m.end())
            if end_d == -1:
                errors.append(f"[Shot {shot_num}] 发现 `says in an off-screen voiceover`，但同镜内缺少成对的 `</d>` 结束标签。")
                continue
            after_window = shot_raw[end_d + 4 : end_d + 240]
            if has_onscreen_person and not closed_lip_re.search(after_window):
                errors.append(
                    f"[Shot {shot_num}] 发现 `says in an off-screen voiceover`，且本镜存在画内人物，但 `</d>` 紧随其后未见画内听者闭唇/安静状态描写（防止串口型）。"
                )
    return errors, []


def check_placeholders_and_shorthand(body: str) -> Tuple[List[str], List[str]]:
    prose_body = strip_dialogue_tags(body)
    raw_placeholders = re.findall(r"@(?:图片|音频|视频)\d+", prose_body)
    if raw_placeholders:
        return [f"正式提示词正文残留未转换的交接标签：{', '.join(sorted(set(raw_placeholders)))}。"], []
    return [], []


def extract_group_block(input_text: str, group: Optional[str]) -> Tuple[str, bool, bool]:
    if not group:
        return input_text, True, False
    lines = input_text.splitlines(keepends=True)
    in_fence = False
    heading_re = re.compile(r"^(#{1,5})\s+(.*)$")
    tok_pat = re.compile(
        r"(?<![A-Za-z0-9_\-–—~至])"
        + re.escape(group)
        + r"(?![A-Za-z0-9_–—~至]|-(?=\d{2}[A-Za-z])|-(?=\d))"
    )
    card_hint_re = re.compile(r"生成组|补拍组|过渡组|桥接组|卡片|^\s*" + re.escape(group) + r"(?:\b|[\s（(:：|｜\-])")
    range_heading_re = re.compile(r"\d{2}[A-Za-z0-9-]*\s*[–—~至]\s*\d{2}[A-Za-z0-9-]*")

    candidates: List[Tuple[int, int, int]] = []
    for i, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        hm = heading_re.match(line)
        if not hm:
            continue
        level = len(hm.group(1))
        title = hm.group(2).strip()
        if not tok_pat.search(title) or range_heading_re.search(title):
            continue
        prio = 1 if card_hint_re.search(title) else 2
        candidates.append((prio, i, level))

    if not candidates:
        return "", False, False

    best_prio = min(c[0] for c in candidates)
    best = [c for c in candidates if c[0] == best_prio]
    has_dups = len(best) > 1
    _, start_idx, start_level = best[0]

    end_idx = len(lines)
    in_fence = False
    for j in range(start_idx + 1, len(lines)):
        if lines[j].lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        hm = heading_re.match(lines[j])
        if hm and len(hm.group(1)) <= start_level:
            end_idx = j
            break

    return "".join(lines[start_idx:end_idx]), True, has_dups


def check_fixed_dialogue_blocks(
    timeline_text: str, input_path: Path, group: Optional[str]
) -> List[str]:
    errors: List[str] = []
    if not input_path.exists():
        return [f"指定的输入文件不存在：{input_path}"]
    input_text = input_path.read_text(encoding="utf-8")
    scope, found, has_dups = extract_group_block(input_text, group)
    if group and not found:
        return [f"在输入文件 `{input_path}` 中未找到指定生成组 `{group}` 的独立卡片标题区块，请核对 `--group` 参数。"]
    if group and has_dups:
        errors.append(f"输入文件 `{input_path}` 中存在多个同名生成组 `{group}` 的标题区块，请合并或明确区分编号。")

    shots_by_num = {sn: timeline_text[s:e] for sn, _, s, e in split_timeline_shots(timeline_text)}
    if group:
        errors.extend(check_card_dialogue(scope, shots_by_num))

    for m in re.finditer(r"(`{3,})[^\n]*\n(.*?)\1", scope, flags=re.DOTALL):
        raw = m.group(2)
        before_ctx = scope[max(0, m.start() - 160) : m.start()]
        lines = [ln.strip() for ln in raw.strip().splitlines() if ln.strip()]
        if not lines:
            continue
        if not re.search(r"(?:成稿|画外报幕)固定台词块", before_ctx + "\n" + lines[0]):
            continue
        content_lines = [ln for ln in lines if not ln.startswith("#")]
        expected = " ".join(content_lines).strip()
        if not expected or "<Speaker Description>" in expected or "原台词第一句" in expected:
            continue
        if re.search(r"<(?:role/gender|On-screen Listener|sound source[^>]*)>", expected):
            errors.append(f"输入文档 `{input_path}` 的成稿固定台词块仍残留未填占位符，请先补全具体角色与声源后再校验。")
            continue
        normalized_expected = re.sub(r"\s+", " ", expected)
        shot_matches = re.findall(r"\[Shot\s+(\d+)\]", before_ctx)
        if shot_matches:
            target_sn = int(shot_matches[-1])
            shot_text = shots_by_num.get(target_sn, "")
            if not shot_text:
                errors.append(f"输入文档指定成稿固定台词块落在 `[Shot {target_sn}]`，但时间轴正文中未找到该镜头。")
            elif normalized_expected not in re.sub(r"\s+", " ", shot_text):
                errors.append(f"输入文档中声明的成稿固定台词块未在指定的 `[Shot {target_sn}]` 中原样出现：`{normalized_expected[:100]}...`")
        elif normalized_expected not in re.sub(r"\s+", " ", timeline_text):
            errors.append(f"输入文档中声明的成稿固定台词块未在时间轴正文原样出现：`{normalized_expected[:100]}...`")
    return errors


def check_audio_roles(sections: Dict[str, str]) -> List[str]:
    prefix = re.match(r"\s*\[([^\]]+)\]", sections.get("summary", ""))
    tasks = {t.strip().lower() for t in prefix[1].split("+")} if prefix else set()
    defs = sections.get("subject_definitions", "")
    retention = sections.get("retention_analysis", "")
    detail = sections.get("detailed_description", "")
    errors: List[str] = []
    for tag in sorted(set(re.findall(r"<Audio \d+>", defs + retention + detail))):
        key = re.escape(tag)
        rows = re.findall(r"(?m)^[ \t]*" + key + r"(?:[ \t]*\([^)\n]*\))?[ \t]*[:：][ \t]*(\w+)", retention)
        if len(rows) != 1 or rows[0] not in {"fully_copy", "partially_copy", "reference", "weak_reference"}:
            errors.append(f"{tag} 须独立声明合法音频关系，单纯借音色写 reference，不能用图片保留标记。")
            continue
        role = rows[0]
        task = "audio reuse" if role in {"fully_copy", "partially_copy"} else "audio reference"
        if task not in tasks:
            errors.append(f"{tag} 的 {role} 需要在 summary 任务前缀中加入 {task}。")
        if role != "reference" and re.search(
            key + r"\s*(?:的)?音色|voice timbre referenced from\s*" + key, detail, re.I
        ):
            errors.append(f"{tag} 用作说话音色时应标 reference。")
    return errors


def parse_inbound_tail_switches(group_scope: str) -> Tuple[Optional[bool], Optional[bool], str]:
    if not group_scope:
        return None, None, ""

    m_sw = re.search(r"(?m)^[ \t>*-]*(?:\*\*|`)?(?:入向)?尾帧开关(?:\*\*|`)?[^\n:：]*[:：]\s*(.+)$", group_scope)
    if m_sw:
        line = m_sw.group(1).strip()
        primary = re.split(r"[；;。]?\s*(?:如决定|若[^，；。]{0,18}(?:则|改标|同截))", line, maxsplit=1)[0]
        if "白描尾帧" in primary:
            return False, "全景尾帧并存" in primary, primary
        if re.search(r"剧情尾帧\s*\+\s*全景尾帧并存|双帧并存", primary):
            return True, True, primary
        if re.search(r"仅用剧情尾帧", primary):
            return True, False, primary
        if re.search(r"仅用全景尾帧", primary):
            return False, True, primary
        if re.search(r"不用尾帧", primary):
            return False, False, primary

    m_legacy = re.search(r"(?m)^[ \t>*-]*(?:\*\*|`)?首帧判定(?:\*\*|`)?[^\n:：]*[:：]\s*(.+)$", group_scope)
    if m_legacy:
        line = m_legacy.group(1).strip()
        primary = re.split(r"[；;。]?\s*(?:如决定|若[^，；。]{0,18}(?:则|改标|同截))", line, maxsplit=1)[0]
        if re.search(r"同机位续拍|必绑[^。\n]{0,30}_剧情尾帧", primary):
            return True, bool(re.search(r"_全景尾帧|全景尾帧", primary)), primary
        if re.search(r"换机位|换景别|换场|不绑剧情尾帧|不用剧情尾帧", primary):
            return False, bool(re.search(r"仅绑[^。\n]{0,30}_全景尾帧|必绑[^。\n]{0,30}_全景尾帧|全景尾帧（weak_reference）", primary)), primary

    return None, None, ""


def check_tail_cycle(primary: str, raw, sketches, mode: Optional[str], sections: Dict[str, str]) -> List[str]:
    errors: List[str] = []
    sketch = "白描尾帧" in primary
    if primary and sketch != bool(sketches):
        errors.append("白描尾帧开关与上传表不一致，应使用 _剧情尾帧白描.png。")
    if "A链" in primary:
        step = re.search(r"A链\s*=\s*(\d+)→(\d+)", primary)
        valid = {("2", "0")} if sketch else {("0", "1"), ("1", "2")}
        if not step or step.groups() not in valid or not (sketch or raw):
            errors.append("A链应依次按原图 0→1、1→2、白描 2→0 续拍。")
    elif sketch:
        errors.append("白描续拍须标明 A链=2→0。")
    if sketches:
        if len(sketches) != 1 or raw or mode != "Ref2VA" or re.search(
            r"keyframe\s+completion", sections.get("summary", ""), re.I
        ):
            errors.append("白描续拍仅用一张 Ref2VA 结构图，不得同时锁原图或关键帧。")
        tag = "<" + sketches[0][0] + ">"
        rows = [line for line in sections.get("retention_analysis", "").splitlines() if tag in line]
        if len(rows) != 1 or "weak_reference" not in rows[0] or "fully_preserved" in rows[0]:
            errors.append("白描尾帧必须独立标为 weak_reference。")
        if any(tag in sections.get(k, "") for k in ("summary", "detailed_description")):
            errors.append("白描尾帧编号不可写入画面正文。")
    return errors


def check_fixed_templates(sections: Dict[str, str], duration: Optional[int], scope: str, story, pano, sketches) -> List[str]:
    errors: List[str] = []
    defs = sections.get("subject_definitions", "")
    retention = sections.get("retention_analysis", "")
    detail = sections.get("detailed_description", "")
    summary = sections.get("summary", "").strip()
    shots = split_timeline_shots(detail)
    tail = detail[shots[-1][2] :].strip() if shots else ""
    declared = re.search(r"出向挂\s*3\s*秒(?:站位)?尾镜", scope)
    detected = is_staging_tail_shot(tail, True, duration, len(shots))
    prose = re.sub(r'<[^>]+>|\[.*?\]|".*?"', "", summary)
    if (
        (re.search(r"[a-zA-Z]{3,}", prose) and not re.search(r"[一-龥]", prose))
        or "spatial blocking reference" in tail
        or "supplies only composition" in defs
        or "previous high-angle blocking" in defs
    ):
        from render_fixed import check_fixed
        return check_fixed(sections, duration, shots, declared or detected, story, pano, sketches)

    if declared or detected or (len(shots) > 1 and "全员全身与地面清晰入画" in tail):
        lines = tail.splitlines()
        freeze = "正戏最后一帧的同一瞬间，只换观察机位。第一帧即为静态照片，整段重复这一帧。人物与地标的相对位置、朝向、接触点不变，无镜像、转身、眨眼、呼吸起伏、衣摆或镜头运动。"
        photo = bool(lines and lines[0].endswith(freeze))
        opening = re.fullmatch(
            r"\[Shot (\d+)\] At 00:(\d{2})\.000, 干脆硬切到站位记录大全景（严格沿用 "
            r"(<(?:Picture|Subject) [1-9]\d*>) 的空间格局与陈设）。自[^。，\n]+高约 "
            r"(\d+(?:\.\d+)?) 米朝[^。，\n]+固定高位斜俯拍，俯角(?:固定|约) (\d+(?:\.\d+)?)°，"
            r"24 毫米，约 84° 视场角，F5\.6，全员全身与地面清晰入画。",
            lines[0].removesuffix(freeze) if lines else "",
        )
        if not opening:
            errors.append("模板 1 固定开头不符。请按模板保留括号、标点、摄影参数并独立成行。")
        elif (
            int(opening[1]) != len(shots)
            or len(shots) < 2
            or opening[3] not in defs
            or not 2.5 <= float(opening[4]) <= 4
            or not (("俯角固定 60°" in lines[0] and opening[5] == "60") if photo else (20 <= float(opening[5]) <= 35))
            or duration != int(opening[2]) + 3
        ):
            errors.append("模板 1 镜号、起始时间、底图标签、高度或俯角有误。")
        ending = re.search(
            r"所有台词已在 00:(\d{2}(?:\.\d{1,3})?) 前说完，本镜全程没有任何人声，所有人物闭嘴，嘴唇不动。"
            r"(\d+)\.0 至 (\d+)\.0 秒，画面、人物与道具全程静止，无新增动作，无台词。\Z",
            tail,
        )
        if not ending:
            errors.append("模板 1 固定结尾缺失或改写，请保留闭唇、静止及无人声原句。")
        elif (
            int(ending[3]) != duration
            or int(ending[2]) + 3 != duration
            or float(ending[1]) > int(ending[2]) - (1.5 if "<d>" in detail else 0.5)
        ):
            errors.append("模板 1 尾镜须占最后 3 秒，停声时间需留足静默。")
        rows = [line.strip() for line in lines[1:] if line.strip().startswith("<Subject ")]
        ids = [line.split(">")[0] for line in rows]
        if not photo and any("，胸口朝" in row and "，视线落在" in row for row in rows):
            errors.append("新版模板 1 缺少首帧即定格的固定声明。")
        if len(ids) != len(set(ids)):
            errors.append("模板 1 同一人物只能有一条站位行。")
        for line in rows:
            pattern = (
                r"<Subject [1-9]\d*>位于[^。]+，胸口朝[^。]+，面朝[^。]+，视线落在[^。]+，[^。]+，左手[^。]+，右手[^。]+。"
                if photo
                else r"<Subject [1-9]\d*>位于[^。]+，面朝[^。]+，[^。]+。"
            )
            if not re.fullmatch(pattern, line) or (photo and re.search(r"画面[左右]|慢慢|随后|继续|逐渐|正在", line)):
                errors.append("模板 1 每人独立一行，按地标落点、胸口、面朝、视线、定格姿态、本人左右手填写。")
                break
        if not rows and re.search(r"<Subject \d+>", "\n".join(lines[1:])):
            errors.append("模板 1 缺少独立人物行。")
        for label, appearances in re.findall(r"(?m)^(<Subject \d+>)\s*\(appears in ([^)]+)\)", retention):
            if f"[Shot {len(shots)}]" not in appearances:
                continue
            definition = next((x for x in defs.splitlines() if x.startswith(label)), "")
            if re.search(r"女性|男性|\d+岁|女孩|男孩", definition) and not any(x.startswith(label) for x in rows):
                errors.append(f"模板 1 缺少 {label} 的站位行。")

    def match_line(field: str, pattern: str, label: str):
        if len(re.findall("(?m)^" + pattern + "$", field)) != 1:
            errors.append(f"{label} 固定句不符，请核对《分镜与交接模板》及上传编号。")

    for name, _ in pano:
        tag = re.escape(f"<{name}>")
        match_line(
            defs,
            tag
            + r" 是上一段的高位站位参考图：.+，面朝.+。"
            + tag
            + r" 仅作为站位参考，绝对不进入视频：任何镜头、任何一帧都不出现 "
            + tag
            + r" 的画面、构图和机位，光影、色彩、色调和曝光都不借鉴，不沿用图中过重的反差和锐化，"
            r"一律以本片描述和场景参考为准，(?:正戏机位和景别按各镜描述执行，不因站位图改成高位俯拍或大全景|本片正戏没有高位俯拍和大全景)，图中的.+都不出现。",
            "模板 2 站位声明",
        )
        match_line(
            retention,
            tag + r": weak_reference - 仅取站位关系，绝对不进入视频，不取画面、构图、机位、距离、陈设、光影、色彩和色调。",
            "模板 2 保留项",
        )
        if "自然的中等反差，无过度锐化" not in detail.partition("[Shot 1]")[0]:
            errors.append("模板 2 风格开头缺少“自然的中等反差，无过度锐化”。")
        if f"<{name}>" in summary or f"<{name}>" in detail:
            errors.append("模板 2 站位图不能进入概述或画面正文。")

    for name, _ in story:
        tag = re.escape(f"<{name}>")
        match_line(defs, tag + r" 是 \[Shot 1\] 在 00:00\.000 的首帧：.+，朝.+。.+；光从.+来。", "模板 2B 首帧声明")
        match_line(
            defs,
            tag + r" 只提供构图和状态。人物的面部、皮肤、发丝和服装质感一律以 .+ 的人物参考图为准，不沿用 " + tag + r" 的模糊和压缩质感。",
            "模板 2B 质感隔离",
        )
        if not re.match(
            r"\[keyframe completion \+ reference generation(?: \+ audio reference)?\] "
            + f"{duration} seconds，{len(shots)} 个镜头，"
            + r"\[Shot 1\] 以 "
            + tag
            + r" 为首帧直接接着演。",
            summary,
        ):
            errors.append("模板 2B 概述开头不符，请核对秒数、镜数、首帧编号和固定原句。")
        match_line(
            retention,
            tag + r" \(\[Shot 1\] first frame\): fully_preserved - \[Shot 1\] 首帧的机位、景别、人物位置、.+、.+和光线照原样，随后按剧情继续动作与运镜。",
            "模板 2B 保留项",
        )
        if not shots or not re.match(
            r"\[Shot 1\] 从 " + tag + r" 开始，同一个朝.+的 .+ 机位与景别，首帧匹配后按已确认的.+直接接演，开场不重切。",
            detail[shots[0][2] : shots[0][3]],
        ):
            errors.append("模板 2B 第一镜固定开头不符。")
    for name, _ in sketches:
        match_line(
            retention,
            re.escape(f"<{name}>") + r": weak_reference - 仅取画幅内位置、人物占比、姿态、视线、道具接触、遮挡和机位透视。线稿绝不入画，不继承白底、线条或画风。",
            "白描保留项",
        )
    return errors


def generation_mode(header: str, sections: Dict[str, str]) -> str:
    stated = re.search(r"生成模式[：:]\s*(Ref2VA|FL2VA|I2VA)\b", header)
    if stated:
        return stated[1]
    if sections.get("summary", "").strip().startswith("[keyframe completion]"):
        return "FL2VA" if "<Picture 2>" in sections.get("subject_definitions", "") else "I2VA"
    return "Ref2VA"


def check_handoff(scope: str, kind: str, rows, duration: Optional[int], detail: str, group: Optional[str] = None) -> List[str]:
    errors: List[str] = []
    declared = re.findall(r"(?m)^[- *]*(?:生成模式[：:]\s*)?(Ref2VA|FL2VA|I2VA|L2VA|T2VA)\b", scope)
    if any(m != kind for m in declared):
        errors.append(f"上游模式 {declared} 与本组 {kind} 不一致。")
    total = re.search(r"(?m)^#{2,5} .*?生成总秒数\s*(\d+)\s*秒", scope)
    if total and int(total[1]) != duration:
        errors.append(f"总时长与场稿 {total[1]} 秒不符。")
    if re.search(r"\|\s*(?:执行镜号|源镜号)\s*\|", scope) and "组内正戏时间" in scope:
        from check_handoff import timeline
        try:
            spans = timeline(scope)
        except (KeyError, ValueError) as exc:
            return errors + [f"场稿时间线错误：{exc}"]
        shots = split_timeline_shots(detail)
        starts = [0 if i == 0 else parse_shot_timestamp(m) for i, (_, m, _, _) in enumerate(shots)]
        expected = [float(start) for start, _, _ in spans]
        if spans and re.search(r"出向挂\s*3\s*秒(?:站位)?尾镜", scope):
            expected.append(float(spans[-1][1]))
        if not spans or starts != expected:
            errors.append(f"场稿镜头起点应为 {expected} 秒，提示词为 {starts} 秒。核对正戏与辅助尾镜。")
        if spans and duration is not None and float(spans[-1][1]) + 3 * (len(expected) - len(spans)) != duration:
            errors.append("最后一段正戏结束时间与生成总长不匹配。")
    inbound = scope.split("出向", 1)[0]
    frames = re.findall(r"`(?:\.\./)*参考帧/([^`/\n]+_(?:剧情尾帧白描|剧情尾帧|全景尾帧)\.png)`", inbound)
    uploaded = [Path(path).name for _, path, _ in rows]
    for filename in set(frames):
        if filename not in uploaded:
            errors.append(f"未使用本组指定的 {filename}，请核对来源组与版本。")
        if group and filename.startswith(group + "_"):
            errors.append(f"{group} 不可引用自身尚未生成的尾帧。")
    if re.search(r"出向不挂(?:站位)?尾镜", scope) and TAIL_KW_RE.search(detail):
        errors.append("本组明确不挂站位尾镜。")
    if kind in ("I2VA", "FL2VA"):
        if re.search(r"出向挂\s*3\s*秒(?:站位)?尾镜|(?m:^- 音色核对｜)", scope):
            errors.append("关键帧模式不能漏掉上游的独立音色或项目站位尾镜，请复核模式。")
        for label, path, usage in rows:
            if label == "Picture 2" and ("_剧情尾帧." in path or "首帧" in usage):
                errors.append("上一段剧情帧必须在 Picture 1，Picture 2 是目标落幅。")
            if label == "Picture 1" and "目标尾帧" in usage:
                errors.append("首尾帧上传用途颠倒。")
    return errors


def check_keyframes(kind: str, sections: Dict[str, str], rows) -> List[str]:
    errors: List[str] = []
    two = kind == "FL2VA"
    expected = ["Picture 1", "Picture 2"] if two else ["Picture 1"]
    if [label for label, _, _ in rows] != expected:
        errors.append(f"{kind} 上传表应按顺序仅含 {expected}。")
    if any("_全景尾帧." in path or "_剧情尾帧白描." in path for _, path, _ in rows):
        errors.append("站位图和白描只能用于弱参考。")
    summary = sections.get("summary", "").strip()
    defs = sections.get("subject_definitions", "")
    ret = sections.get("retention_analysis", "")
    detail = sections.get("detailed_description", "")
    shots = split_timeline_shots(detail)
    if not summary.startswith("[keyframe completion]"):
        errors.append(f"{kind} 摘要必须以 [keyframe completion] 开头。")
    if set(re.findall(r"<((?:Picture|Video|Audio) \d+)>", "\n".join(sections.values()))) != set(expected):
        errors.append(f"{kind} 包含缺失或越界的素材标签。")
    for i, label in enumerate(expected):
        frame = "last" if i else "first"
        role = "(final frame)" if i else "([Shot 1] first frame)"
        tag = f"<{label}>"
        if tag not in summary or not re.search(rf"^{tag} is the {frame} frame of the target video, showing \S", defs, re.M | re.I):
            errors.append(f"{label} 缺少摘要引用或独立帧画面定义。")
        entries = [x for x in ret.splitlines() if x.startswith(tag)]
        if len(entries) != 1 or not entries[0].startswith(f"{tag} {role}: fully_preserved - "):
            errors.append(f"{label} 缺少唯一的 {role} 完整保留项。")
        anchor = "the shot ends on" if i else "the shot begins from"
        if not shots or (anchor + " " + tag).lower() not in detail[slice(*shots[-1 if i else 0][2:])].lower():
            errors.append(f"{kind} 对应镜头缺少 {anchor} {tag}。")
    if two and TAIL_KW_RE.search(detail):
        errors.append("FL2VA 目标尾帧不能被站位记录尾镜替代。")
    return errors


def check_upload_assets_and_multiview(
    prompt_md: Path,
    full_text: str,
    body: str,
    used_fence: bool,
    sections: Dict[str, str],
    assets_path: Optional[Path] = None,
    input_path: Optional[Path] = None,
    group: Optional[str] = None,
    mode: Optional[str] = None,
    header_before: Optional[str] = None,
    compat_legacy: bool = False,
    duration: Optional[int] = None,
) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    outside_text = header_before if header_before is not None else (full_text.replace(body, "", 1) if used_fence else "")

    upload_rows: List[Tuple[str, str, str]] = []
    malformed_labels: List[str] = []
    if outside_text:
        for m in re.finditer(r"(?m)^\|\s*([^|\n]+?)\s*\|\s*`([^`]+)`\s*\|(?:[ \t]*([^|\n]*)\|)?", outside_text):
            raw_lbl = m.group(1).strip()
            rel_path = m.group(2).strip()
            usage = (m.group(3) or "").strip()
            if rel_path.startswith("<") or "..." in rel_path:
                continue
            m_canon = re.fullmatch(r"(Picture|Audio|Video)\s+(\d+)", raw_lbl)
            if m_canon:
                upload_rows.append((f"{m_canon.group(1)} {int(m_canon.group(2))}", rel_path, usage))
                continue
            m_dirty = re.fullmatch(r"[*`<\s]*(Picture|Audio|Video)\s+(\d+)[*`>\s]*", raw_lbl)
            if m_dirty:
                malformed_labels.append(raw_lbl)
                upload_rows.append((f"{m_dirty.group(1)} {int(m_dirty.group(2))}", rel_path, usage))

    if malformed_labels and not compat_legacy:
        sample = "、".join(malformed_labels[:4])
        errors.append(
            f"上传顺序表第一列标签格式不符合 `05-scsp/scripts/u08.py` 规范（发现 `{sample}`）；必须写裸标签 `Picture 1` / `Audio 1`。"
        )

    pano_uploads = [(lbl, rel) for lbl, rel, _ in upload_rows if "_全景尾帧." in rel]
    story_uploads = [(lbl, rel) for lbl, rel, _ in upload_rows if "_剧情尾帧." in rel]
    sketches = [(lbl, rel) for lbl, rel, _ in upload_rows if "_剧情尾帧白描." in rel]

    group_scope = ""
    if input_path and group and input_path.exists():
        group_scope, found_group, _ = extract_group_block(input_path.read_text(encoding="utf-8"), group)
        if not found_group:
            group_scope = ""
    if group_scope and input_path and "执行镜号" in group_scope:
        from check_handoff import timeline
        from performance import prompt
        detail = sections.get("detailed_description", "")
        shots = {n:detail[a:b] for n,_,a,b in split_timeline_shots(detail)}
        try:
            errors.extend(prompt(input_path.read_text(encoding="utf-8"), group_scope,
                                 timeline(group_scope), shots, outside_text, sections))
        except (ValueError,KeyError) as exc:
            errors.append("HP502 执行时间表错误 "+str(exc))
    need_story, need_pano, primary = parse_inbound_tail_switches(group_scope)
    errors.extend(check_tail_cycle(primary, story_uploads, sketches, mode, sections))

    if mode == "Ref2VA":
        kind = generation_mode(outside_text, sections)
        if group and group_scope and input_path is not None:
            from upload_manifest import TITLE, check
            if TITLE not in group_scope and "上传表版本：1" in input_path.read_text(encoding="utf-8"):
                errors.append("本组缺少 Prep 完整上传表。")
            errors.extend(check(group_scope, input_path, prompt_md, upload_rows))
            errors.extend(check_handoff(group_scope, kind, upload_rows, duration, sections.get("detailed_description", ""), group))
        if kind in ("I2VA", "FL2VA"):
            errors.extend(check_keyframes(kind, sections, upload_rows))
            mode = kind
        elif sections.get("summary", "").strip().startswith("[keyframe completion]"):
            errors.append("Ref2VA 不能只声明单独的关键帧任务。")

    if mode == "Ref2VA":
        ordered = [lbl for lbl, _, _ in upload_rows if lbl.startswith("Picture ")]
        if ordered != [f"Picture {i + 1}" for i in range(len(ordered))]:
            errors.append("图片上传表请按 Picture 编号递增，避免表格顺序与提交顺序不同。")
        expected_tail = [lbl for lbl, _ in story_uploads + sketches + pano_uploads]
        if story_uploads and len(upload_rows) == 1:
            errors.append("剧情帧是唯一输入，按 I2VA 单图首帧规范出词，或补齐实际独立参考。")
        if expected_tail and (ordered[-len(expected_tail) :] != expected_tail or len(story_uploads + sketches) > 1 or len(pano_uploads) > 1):
            errors.append("尾帧顺序应为资产图、剧情尾帧或白描、全景尾帧，按需各一张。")
        errors.extend(check_fixed_templates(sections, duration, group_scope, story_uploads, pano_uploads, sketches))

    if need_story is True and not story_uploads:
        errors.append("接戏卡入向尾帧开关要求绑定剧情尾帧（同机位续拍），但上传顺序表未绑定 `_剧情尾帧.png` 作 `[Shot 1]` 首帧。")
    elif need_story is False and story_uploads:
        errors.append(f"接戏卡入向尾帧开关已关闭剧情尾帧，但上传顺序表仍误绑了 `{story_uploads[0][1]}`。")

    if need_pano is True and not pano_uploads:
        errors.append("接戏卡入向尾帧开关要求绑定全景尾帧（引导站位），但上传顺序表未绑定 `_全景尾帧.png`。")
    elif need_pano is False and pano_uploads:
        errors.append(f"接戏卡入向尾帧开关已关闭全景尾帧，但上传顺序表仍绑定了 `{pano_uploads[0][1]}`。")

    retention = sections.get("retention_analysis", "")
    summary_text = sections.get("summary", "")
    defs = sections.get("subject_definitions", "")

    for lbl, rel in story_uploads:
        pic_tag = f"<{lbl}>"
        if mode == "Ref2VA":
            m_prefix = re.match(r"^\s*\[([^\]]+)\]", summary_text)
            if not (m_prefix and re.search(r"keyframe\s+completion", m_prefix.group(1), flags=re.IGNORECASE)):
                errors.append(f"上传顺序表绑定了剧情尾帧 `{pic_tag}`（`{Path(rel).name}`），但 Ref2VA `summary` 开头缺少 `keyframe completion`。")
            ret_lines = [ln for ln in retention.splitlines() if pic_tag in ln]
            if not ret_lines:
                errors.append(f"上传顺序表绑定了剧情尾帧 `{pic_tag}`（`{Path(rel).name}`），但 `retention_analysis` 缺少该标签的独立条目（必须标 `fully_preserved`）。")
            else:
                if any(re.search(r"\bweak_reference\b", ln, flags=re.IGNORECASE) for ln in ret_lines):
                    errors.append(f"剧情尾帧 `{pic_tag}` 在 `retention_analysis` 中被误标为 `weak_reference`（必须标 `fully_preserved`）。")
                elif not any(re.search(r"\bfully_preserved\b", ln, flags=re.IGNORECASE) for ln in ret_lines):
                    errors.append(f"剧情尾帧 `{pic_tag}` 作 `[Shot 1]` 首帧时，`retention_analysis` 中必须明确标为 `fully_preserved`。")
                ret_joined = "\n".join(ret_lines + [ln for ln in defs.splitlines() if pic_tag in ln])
                if not re.search(
                    r"不沿用[^。\n]{0,24}(?:模糊|压缩|质感|噪点|画质)|不继承[^。\n]{0,24}(?:模糊|压缩|质感|噪点|画质)|(?:仅|只)提供构图|(?:do\s+not|not)\s+inherit[^.\n]{0,30}(?:blur|compression|texture|artifacts)|supplies\s+only\s+composition",
                    ret_joined,
                    flags=re.IGNORECASE,
                ):
                    errors.append(f"Ref2VA 绑定剧情尾帧 `{pic_tag}`（模板 2B）必须在定义或保留项中写明质感隔离句，防止跨段画质劣化。")
        elif mode == "Base":
            first_line = body.lstrip().splitlines()[0] if body.strip() else ""
            if not re.search(r"0\.00\s*second.*Picture\s+1|Picture\s+1.*0\.00\s*second", first_line, flags=re.IGNORECASE):
                errors.append(f"Base 模式绑定了剧情尾帧 `{pic_tag}`，但提示词首行缺少 `0.00 seconds` 与 `<Picture 1>` 的 I2VA 关键帧对齐指令。")

    if mode == "Ref2VA" and not story_uploads:
        m_prefix_rev = re.match(r"^\s*\[([^\]]+)\]", summary_text)
        if m_prefix_rev and re.search(r"keyframe\s+completion", m_prefix_rev.group(1), flags=re.IGNORECASE):
            has_explicit_kf_anchor = any(
                not re.search(r"\bweak_reference\b|严禁作首帧|不作首帧", ln, flags=re.IGNORECASE)
                and re.search(r"<Picture\s+\d+>", ln)
                and re.search(r"\bfirst\s+frame\b|\blast\s+frame\b|\bkeyframe\b|首帧|关键帧", ln, flags=re.IGNORECASE)
                for ln in (defs + "\n" + retention).splitlines()
            )
            if not has_explicit_kf_anchor:
                errors.append("Ref2VA `summary` 声明了 `keyframe completion`，但未绑定剧情尾帧或独立关键帧 `<Picture N>` 锚点。")

    for lbl, rel in pano_uploads:
        pic_tag = f"<{lbl}>"
        if mode == "Ref2VA":
            ret_lines = [ln for ln in retention.splitlines() if pic_tag in ln]
            if not ret_lines:
                errors.append(f"上传顺序表绑定了全景尾帧 `{pic_tag}`（`{Path(rel).name}`），但 `retention_analysis` 缺少独立 `weak_reference` 条目。")
            elif not any(re.search(r"\bweak_reference\b", ln, flags=re.IGNORECASE) for ln in ret_lines):
                errors.append(f"上传顺序表绑定了全景尾帧 `{pic_tag}`，但 `retention_analysis` 未标为 `weak_reference`。")

    if not upload_rows:
        cited_pic = re.findall(r"(?:<Picture\s+\d+>|\bPicture\s+\d+\b)", body) if mode == "Base" else re.findall(r"<Picture\s+\d+>", body)
        cited_aud = re.findall(r"<Audio\s+\d+>", body)
        if used_fence and (cited_pic or cited_aud):
            errors.append("未解析到任何有效素材上传顺序表行（须按 `| Picture 1 | `../资产/...` | 用途 |` 格式编写），但正文引用了参考素材。")
        return errors, []

    pic_count = sum(1 for lbl, _, _ in upload_rows if lbl.startswith("Picture "))
    aud_count = sum(1 for lbl, _, _ in upload_rows if lbl.startswith("Audio "))
    if pic_count > 9:
        errors.append(f"上传顺序表图片数达 {pic_count} 张，超出 H3 / `u08.py` 上限（≤ 9 张）。")
    if aud_count > 3:
        errors.append(f"上传顺序表音频数达 {aud_count} 段，超出 H3 / `u08.py` 上限（≤ 3 段）。")

    for kind, cn_kind in (("Picture", "图片"), ("Audio", "音频"), ("Video", "视频")):
        raw_nums = [int(lbl.split()[1]) for lbl, _, _ in upload_rows if lbl.startswith(f"{kind} ")]
        seen_n = set()
        if raw_nums:
            dup_n = sorted({n for n in raw_nums if n in seen_n or seen_n.add(n)})
            if dup_n:
                errors.append(f"上传顺序表存在重复的 `{kind}` 编号：{', '.join(f'{kind} {n}' for n in dup_n)}。")
            missing_n = [i for i in range(1, max(raw_nums) + 1) if i not in seen_n]
            if missing_n:
                errors.append(f"上传顺序表 `{kind}` 编号不连续（缺 {', '.join(f'{kind} {n}' for n in missing_n)}）。")
        if kind != "Video":
            if mode == "Base" and kind == "Picture":
                cited_nums = {int(x) for pair in re.findall(r"(?:<Picture\s+(\d+)>|\bPicture\s+(\d+)\b)", body) for x in pair if x}
            else:
                cited_nums = {int(x) for x in re.findall(rf"<{kind}\s+(\d+)>", body)}
            over_nums = sorted(cited_nums - seen_n)
            if over_nums:
                errors.append(
                    f"提示词正文引用了上传顺序表未提供的{cn_kind}标签：{', '.join(f'<{kind} {n}>' for n in over_nums)}。"
                )

    for label, rel_path, _ in upload_rows:
        if re.match(r"^(?:https?://|data:)", rel_path):
            continue
        resolved = (prompt_md.parent / rel_path).resolve()
        if not resolved.is_file():
            alt = (prompt_md.parent.parent / rel_path).resolve()
            if alt.is_file():
                if not compat_legacy:
                    errors.append(
                        f"上传顺序表中 `{label}` 写了集根目录相对路径 `{rel_path}`，请改为相对提示词目录的 `../{rel_path.lstrip('./')}`。"
                    )
            else:
                errors.append(f"上传顺序表中 `{label}` 的路径不存在：`{rel_path}`（解析为 `{resolved}`）。")

    # Cross-day/night scene reference mistakenly marked fully_preserved (supports both Chinese and English prompts)
    pic_to_subjects: Dict[str, List[str]] = {}
    for ln in defs.splitlines():
        sm = re.match(r"^\s*(<Subject\s+\d+>)", ln)
        if sm:
            for pm in re.findall(r"<Picture\s+\d+>", ln):
                pic_to_subjects.setdefault(pm, [])
                if sm.group(1) not in pic_to_subjects[pm]:
                    pic_to_subjects[pm].append(sm.group(1))

    detail = sections.get("detailed_description", "") or sections.get("integrated_multimodal_description", "")
    scene_opening = summary_text + "\n" + detail[:260]
    night_re = re.compile(r"夜景|夜晚|深夜|夜间|\b(?:night|nighttime|midnight|late\s+at\s+night)\b", flags=re.IGNORECASE)
    day_re = re.compile(r"日景|白天|日间|清晨|午后|\b(?:daytime|broad\s+daylight|bright\s+daylight|morning\s+sunlight|afternoon\s+sunlight)\b", flags=re.IGNORECASE)
    is_night_scene = bool(night_re.search(scene_opening)) and not bool(day_re.search(scene_opening[:120]))
    is_day_scene = bool(day_re.search(scene_opening)) and not bool(night_re.search(scene_opening[:120]))
    for label, rel_path, _ in upload_rows:
        norm_rel = rel_path.replace("\\", "/")
        if not label.startswith("Picture") or "资产/场景/" not in norm_rel:
            continue
        scene_subpath = norm_rel.split("资产/场景/", 1)[1]
        pic_tag = f"<{label}>"
        conflict_kind = None
        if is_night_scene and re.search(r"日间|白天|日景", scene_subpath):
            conflict_kind = "夜景戏借用了日间/白天场景图"
        elif is_day_scene and re.search(r"夜间|夜景|夜晚", scene_subpath):
            conflict_kind = "日景戏借用了夜间/夜景场景图"
        if conflict_kind:
            pic_partial = bool(re.search(rf"{re.escape(pic_tag)}[^\n]{{0,120}}\bpartially_preserved\b", retention, flags=re.IGNORECASE))
            pic_full = bool(re.search(rf"{re.escape(pic_tag)}[^\n]{{0,120}}\bfully_preserved\b", retention, flags=re.IGNORECASE))
            subj_full = any(
                re.search(rf"{re.escape(s)}[^\n]{{0,120}}\bfully_preserved\b", retention, flags=re.IGNORECASE)
                for s in pic_to_subjects.get(pic_tag, [])
            )
            if pic_full or (subj_full and not pic_partial):
                errors.append(
                    f"`{pic_tag}`（`{Path(rel_path).name}`）属于{conflict_kind}，但在 `retention_analysis` 中被标为 `fully_preserved`；请改标 `partially_preserved` 或更换同日夜底图。"
                )

    return errors, []


def check_no_music(sections: Dict[str, str]) -> List[str]:
    errors: List[str] = []
    if sections.get("non_diegetic_music", "").strip() != "N/A":
        errors.append("禁止背景音乐，non_diegetic_music 必须只填 N/A。")
    markers = ("全程禁止任何背景音乐。", "No background music throughout.")
    sound = sections.get("overall_soundscape", "").strip()
    if not sound.startswith(markers):
        errors.append("overall_soundscape 缺少固定开头「全程禁止任何背景音乐。」或英文等效模板。")
    for name, value in sections.items():
        if name == "non_diegetic_music":
            continue
        if name == "overall_soundscape" and sound.startswith(markers):
            value = sound.split(markers[0] if sound.startswith(markers[0]) else markers[1], 1)[1]
        value = re.sub(r"<d>.*?</d>", "", value, flags=re.S)
        value = re.sub(r"(?:无|禁止|不加|不含|没有)(?:任何)?(?:背景音乐|配乐|音乐|BGM)|\bno (?:background )?music\b", "", value, flags=re.I)
        if re.search(
            r"背景音[乐樂]|配乐|音[乐樂](?!厅|家|老师|教室|学院)|钢琴声|琴声|弦乐|伴奏|乐曲|旋律|歌曲响起|婚礼进行曲|"
            r"\b(?:bgm|music|soundtrack|musical score|piano notes|orchestral score)\b",
            value,
            re.I,
        ):
            errors.append(f"{name} 含疑似音乐指令，禁止背景音乐，请核对声源并移除配乐描述。")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Minimal hard-error validator for MiniMax H3 prompt Markdown files.")
    parser.add_argument("prompt_md", type=Path, help="Path to the generated H3 prompt Markdown file.")
    parser.add_argument("--input", type=Path, default=None, help="场NN_H3最终导演思考.md 路径，单文件校验可省略。")
    parser.add_argument("--group", type=str, default=None, help="Target group id inside the input file (e.g. 02A).")
    parser.add_argument("--previous", type=Path, default=None, help="保留参数兼容（已取消邻组 warning）。")
    parser.add_argument("--assets", type=Path, default=None, help="保留参数兼容（已取消资产文本 warning）。")
    parser.add_argument("--check-submit", action="store_true", help="提交预检：检查面板时长上限与音频关系声明。")
    parser.add_argument(
        "--workflow",
        type=str,
        default="u00",
        choices=["u00", "u0x", "u22", "u08", "u30", "u06v9", "u06"],
        help="目标工作流，默认 u00。",
    )
    parser.add_argument("--compat-legacy", action="store_true", help="兼容审计旧版集提示词格式。")
    args = parser.parse_args()

    if not args.prompt_md.exists():
        print(f"[FAIL] 提示词文件不存在：{args.prompt_md}", file=sys.stderr)
        return 1

    full_text = args.prompt_md.read_text(encoding="utf-8")
    body, used_fence, header_before, _remarks_after, struct_errors, _ = extract_prompt_body(
        full_text, compat_legacy=args.compat_legacy
    )
    errors: List[str] = list(struct_errors)

    mode = detect_mode(body)
    if mode is None:
        errors.append("未能识别 H3 提示词结构（缺少 `detailed_description` 或 `integrated_multimodal_description`）。")
        sections: Dict[str, str] = {}
        timeline = body
    else:
        required = REF2VA_SECTIONS if mode == "Ref2VA" else BASE_SECTIONS
        sections, found_order = split_sections(body, required)
        errors.extend(
            check_section_structure(
                generation_mode(header_before, sections) if mode == "Ref2VA" else mode,
                required,
                sections,
                found_order,
            )
        )
        timeline = sections.get(
            "detailed_description" if mode == "Ref2VA" else "integrated_multimodal_description",
            body,
        )

    errors.extend(check_no_music(sections))

    summary_for_dur = sections.get("summary", "") if mode == "Ref2VA" else body[:400]
    duration, dur_errors, _ = parse_duration_seconds(
        full_text,
        body,
        used_fence,
        summary_for_dur,
        header_before=header_before,
        mode=mode,
        workflow=args.workflow,
        timeline_text=timeline,
    )
    errors.extend(dur_errors)
    if args.check_submit and duration and duration > 15 and args.workflow in {"u22", "u08", "u30", "u06v9"}:
        errors.append(f"{args.workflow} 面板提交上限为 15 秒，当前 {duration} 秒。提交前须处理时长冲突，禁止静默截短。")

    shot_errors, _ = check_shots(timeline, duration, workflow=args.workflow)
    errors.extend(shot_errors)

    if mode == "Ref2VA" and sections:
        ref_errors, _ = check_ref2va_labels(sections)
        errors.extend(ref_errors)
        if args.check_submit:
            errors.extend(check_audio_roles(sections))

    spk_errors, _ = check_speakers_and_dialogue(timeline, sections, mode)
    errors.extend(spk_errors)

    vo_errors, _ = check_voiceover_closed_lips(timeline, sections)
    errors.extend(vo_errors)

    ph_errors, _ = check_placeholders_and_shorthand(body)
    errors.extend(ph_errors)

    if args.input:
        errors.extend(check_fixed_dialogue_blocks(timeline, args.input, args.group))

    up_errors, _ = check_upload_assets_and_multiview(
        args.prompt_md,
        full_text,
        body,
        used_fence,
        sections,
        args.assets,
        args.input,
        args.group,
        mode,
        header_before=header_before,
        compat_legacy=args.compat_legacy,
        duration=duration,
    )
    errors.extend(up_errors)

    if mode == "Ref2VA":
        voice_errors, _ = check_voice_files(args.prompt_md, header_before, sections, args.input, args.group, args.previous)
        errors.extend(voice_errors)

    dur_str = f"{duration}s" if duration is not None else "NotDetected"
    upstream_str = f"{args.input} (group={args.group or 'ALL'})" if args.input else "None (单文件校验)"
    print(f"File: {args.prompt_md}")
    if mode == "Ref2VA":
        mode = generation_mode(header_before, sections)
    print(f"Mode: {mode or 'Unknown'} | Workflow: {args.workflow} | CopyBlock: {'Yes' if used_fence else 'FullText'} | Duration: {dur_str}")
    print(f"UpstreamComparison: {upstream_str}")
    if errors:
        print(f"\nERRORS ({len(errors)}):")
        for i, err in enumerate(errors, 1):
            print(f"  {i}. {err}")
        print("\nRESULT: FAIL")
        return 1

    print("\nRESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
