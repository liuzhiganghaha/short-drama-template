#!/usr/bin/env python3
"""Lightweight deterministic validator for MiniMax H3 prompt markdown files.

Checks mechanical rules that LLMs frequently miss during self-review:
1. Required H3 sections (Ref2VA 6 sections or Base 3 sections), exact order, and no duplicates.
2. Total duration is an integer between 4 and 15 seconds for normal groups, or up to 18 seconds
   when ending with a 3-second static wide staging tail shot (no decimals like 13.4s).
3. Shot headers ([Shot 1], [Shot N] At MM:SS.mmm) are sequential, [Shot 1] has no timestamp,
   and subsequent timestamps strictly increase within total duration.
4. No unconverted Chinese handoff placeholders (@图片1, @音频1, @视频1).
5. In Ref2VA, all <Subject N>, <Audio N>, <Picture N>, <Video N> tags used in body sections
   are defined/cited in subject_definitions, and no (Sx) appears in retention_analysis.
6. Speaker IDs (S1), (S2), ... start from S1 and increment sequentially; <d>[Language] ...</d>
   tags are balanced, carry language tags, and do not leak into soundscape/music sections.
7. Off-screen voiceover (`says in an off-screen voiceover`) is followed near `</d>` by
   closed-lips / silent listener phrasing.
8. Fixed dialogue blocks (`成稿固定台词块`) declared in the input spec appear verbatim in the prompt.
9. Warnings for cross-clip inheritance shorthand, abstract director commentary, abstract emotion
   adverbs (outside dialogue), POV/FPV mixed with objective shot scale, body-relative left/right
   without screen-side grounding, Base keyframe header omissions, and text-only assets.

Standard library only. Exit code 0 = PASS (warnings allowed), 1 = FAIL (errors found).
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


def extract_prompt_body(
    md_text: str, compat_legacy: bool = False
) -> Tuple[str, bool, str, str, List[str], List[str]]:
    """Extract the H3 prompt copy block with strict `05-scsp/scripts/u08.py` alignment.

    Returns:
      (body, used_fence, header_before_prompt, remarks_after_prompt, errors, warnings)
    """
    errors: List[str] = []
    warnings: List[str] = []

    # Check exact `## 提示词` headings as parsed by untouched `05-scsp/scripts/u08.py:341`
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

        # Exact u08.py fence format: ```text\n...``` or ```\n...```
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
            chosen = None
            for m in u08_fences:
                if (
                    "detailed_description" in m.group(1)
                    or "integrated_multimodal_description" in m.group(1)
                ):
                    chosen = m
                    break
            chosen = chosen or u08_fences[0]
            return chosen.group(1).strip(), True, header_before, remarks_after, errors, warnings
        if h3_fences:
            lang = h3_fences[0].group(2).strip()
            msg = f"`## 提示词` 下代码块语言标识为 `{lang}`，但下游 `05-scsp/scripts/u08.py` 只识别 ```` ```text ```` 或裸 ```` ``` ````，请改为 ```` ```text ````。"
            if compat_legacy:
                warnings.append(msg)
            else:
                errors.append(msg)
            return h3_fences[0].group(3).strip(), True, header_before, remarks_after, errors, warnings
        errors.append(
            "`## 提示词` 区块内未找到 ```` ```text ```` 代码块（下游 `05-scsp/scripts/u08.py` 无法解析）。"
        )
        return sec_body.strip(), False, header_before, remarks_after, errors, warnings

    # Fallback: no exact `## 提示词` heading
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
        msg = "检测到 H3 提示词代码块，但缺少精确二级标题 `## 提示词`（下游 `05-scsp/scripts/u08.py` 依赖 `^## 提示词$` 定位正文）。"
        if compat_legacy:
            warnings.append(msg)
        else:
            errors.append(msg)
        if len(any_h3_fences) > 1:
            errors.append(f"文档存在 {len(any_h3_fences)} 个 H3 提示词代码块，必须保持唯一。")
        return m.group(3).strip(), True, header_before, remarks_after, errors, warnings

    return md_text.strip(), False, "", "", errors, warnings


def detect_mode(body: str) -> Optional[str]:
    if "detailed_description" in body or "subject_definitions" in body:
        return "Ref2VA"
    if "integrated_multimodal_description" in body:
        return "Base"
    return None


def split_sections(
    body: str, section_names: List[str]
) -> Tuple[Dict[str, str], List[str]]:
    """Split H3 sections supporting both standalone-line headers and inline `section: content`."""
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


def check_base_keyframe_header(body: str, mode: Optional[str]) -> List[str]:
    """In Base mode, warn if Picture 1 is referenced without a Part One alignment header."""
    warnings: List[str] = []
    if mode != "Base":
        return warnings
    m = re.search(r"(?m)^(?:#+\s*|\*\*)?integrated_multimodal_description", body)
    if not m:
        return warnings
    header = body[: m.start()].strip()
    timeline = body[m.start() :]
    refs_picture = bool(re.search(r"(?:<Picture\s+1>|\bPicture\s+1\b)", timeline))
    if refs_picture:
        has_align = bool(
            re.search(
                r"(?:For the target video,\s+at\s+0\.00\s+seconds|How the reference pictures align with the target video)",
                header,
                flags=re.IGNORECASE,
            )
        )
        if not has_align:
            warnings.append(
                "Base 模式正文引用了 `Picture 1`，但 `integrated_multimodal_description` 前未检测到 I2VA/FL2VA/L2VA 标准对齐首行指令，请按 `base-en.txt §2.1` 核对。"
            )
    return warnings


def strip_dialogue_tags(text: str) -> str:
    """Remove `<d>...</d>` dialogue content so verbatim lines do not trigger prose checks."""
    return re.sub(r"<d>.*?</d>", "<d></d>", text, flags=re.DOTALL)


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
    warnings: List[str] = []

    if used_fence is None:
        used_fence = body != full_text.strip()
    # Strictly isolate header metadata BEFORE `## 提示词` so post-prompt remarks (`## 后期与交接备注`) never pollute duration checks
    if header_before is not None:
        header_scope = header_before
    else:
        header_scope = full_text.replace(body, "", 1) if used_fence else ""
    summary_scope = summary_text or body[:400]

    # Ref2VA strict check for untouched `05-scsp/scripts/u08.py:391`:
    # u08.py requires `summary:\s*\n[^\n]*?(\d+(?:\.\d+)?)\s*(?:seconds|秒)`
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

    # Only scan header metadata & summary for total video duration (never confuse remarks or timeline pause cues)
    dec_patterns = [
        r"(?:总时长|视频时长|duration)\*{0,2}\s*[：:=]?\s*\*{0,2}(\d+\.\d+)\s*(?:秒|s\b|seconds?)",
        r"(?:^|[\n\-*•｜|]\s*)时长\*{0,2}\s*[：:=]\s*\*{0,2}(\d+\.\d+)\s*(?:秒|s\b|seconds?)",
        r"(?:生成|共)\s*(\d+\.\d+)\s*秒(?:的|写实|真人|视频|片段)?",
        r"\b(\d+\.\d+)[- ]seconds?(?:\s+(?:video|clip|target|live-action|cinematic|sequence)|[,\.])",
    ]
    for scope_text in (header_scope, summary_scope):
        # Ignore I2VA/FL2VA/L2VA keyframe alignment timestamps like `at 0.00 seconds,` or `at 8.00 seconds,`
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
        errors.append("未能检测到明确的总时长声明（请在文档头部或 summary 中声明整数秒，如 `总时长：14 秒` 或 `生成 14 秒`）。")
        return None, errors, warnings

    if summary_ints and header_ints and summary_ints[0] != header_ints[0]:
        errors.append(
            f"文档头部声明时长（{header_ints[0]}s）与提示词正文 summary 声明时长（{summary_ints[0]}s）不一致，必须统一。"
        )

    duration = candidates[0]
    # Detect staging tail shot ONLY from last shot in timeline (never from negated phrases like "不挂 3 秒站位尾镜" in remarks)
    eff_timeline = timeline_text or body
    tl_shots = split_timeline_shots(eff_timeline)
    has_tail_shot = False
    if len(tl_shots) >= 2:
        _, _, ls, le = tl_shots[-1]
        has_tail_shot = bool(TAIL_KW_RE.search(eff_timeline[ls:le]))
    # A standalone shot cannot also have a separate outgoing staging shot.
    # Reference declarations outside the timeline never establish one.

    max_allowed_total = 18
    if duration < 4 or duration > max_allowed_total:
        errors.append(
            f"检测到的总时长为 {duration} 秒，超出允许范围（普通组 4–15 整数秒；带 3 秒全景站位尾镜组 7–18 整数秒）。"
        )
    elif has_tail_shot and duration < 7:
        errors.append(
            f"检测到末尾含 3 秒固定全景站位尾镜，但总时长仅 {duration} 秒（正戏不足 4 秒下限；带 3 秒站位尾镜组总时长须为 7–{max_allowed_total} 整数秒）。"
        )
    elif duration > 15 and not has_tail_shot:
        errors.append(
            f"检测到的总时长为 {duration} 秒（超过常规 15 秒上限），但末镜未见 3 秒固定全景站位尾镜声明（仅带 3 秒站位尾镜组允许最高 18 整数秒）。"
        )
    return duration, errors, warnings


def split_timeline_shots(timeline_text: str) -> List[Tuple[int, re.Match, int, int]]:
    """Return list of (shot_num, header_match, start, end) skipping inline refs and dialogue contents."""
    # Mask dialogue blocks with spaces of identical length so indices remain aligned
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
    valid: List[re.Match] = []
    for m in raw_matches:
        prefix = masked[max(0, m.start() - 20) : m.start()]
        if inline_ref_re.search(prefix) and m.group(2) is None:
            continue
        valid.append(m)
    result: List[Tuple[int, re.Match, int, int]] = []
    for idx, m in enumerate(valid):
        end = valid[idx + 1].start() if idx + 1 < len(valid) else len(timeline_text)
        result.append((int(m.group(1)), m, m.start(), end))
    return result


TAIL_KW_RE = re.compile(
    r"spatial blocking reference|站位尾镜|全景尾镜|全景站位|站位记录大全景|高位站位|高位(?:斜)?俯拍[^。；\n]{0,40}(?:站位|大全景)|硬切(?:至|到)(?:站位记录大全景|固定全景站位)|固定全景[^。；\n]{0,40}保持\s*3\s*秒|(?:定格末态|定格状态|全程静止)[^。；\n]{0,24}无(?:新|新增)?动作[^。；\n]{0,12}无台词|staging\s+tail|blocking\s+tail|wide\s+staging\s+shot|panoramic\s+staging",
    flags=re.IGNORECASE,
)


def is_staging_tail_shot(
    shot_raw: str, is_last: bool, duration: Optional[int], total_shots: int
) -> bool:
    """Shared staging-tail detection for shot validation and pacing budget checks."""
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


def check_shots(
    timeline_text: str, duration: Optional[int], workflow: str = "u00"
) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []

    shots = split_timeline_shots(timeline_text)
    if not shots:
        errors.append("时间轴正文中未找到 `[Shot 1]` 镜头标记。")
        return errors, warnings

    # Density reminder when drama_shot_count > 4 (non-blocking WARN: u08.py has no 4-shot protocol cap;
    # keep creative fast-cut designs unblocked on first pass!)
    last_raw_preview = timeline_text[shots[-1][2] : shots[-1][3]]
    last_is_tail_preview = is_staging_tail_shot(last_raw_preview, True, duration, len(shots))
    drama_shot_count = len(shots) - (1 if last_is_tail_preview else 0)
    if drama_shot_count > 4:
        warnings.append(
            f"单组正戏镜头数达 {drama_shot_count} 镜（总 `[Shot]` 数 {len(shots)}）：超过常见 2–4 镜密度；若为导演已拍板的快切节奏可首轮直出，如出片后用户反馈切点漂移再拆组。"
        )

    expected_num = 1
    prev_sec = 0.0
    for idx, (shot_num, m, start, end) in enumerate(shots):
        if shot_num != expected_num:
            errors.append(
                f"镜头编号不连续：期望 [Shot {expected_num}]，实际为 [Shot {shot_num}]。"
            )
        expected_num = shot_num + 1

        if idx == 0:
            if m.group(2) is not None:
                errors.append(
                    f"[Shot {shot_num}] 首镜不应写 `At MM:SS.mmm` 切点时码（仅 [Shot 2] 及后续镜头写时码）。"
                )
        else:
            if m.group(2) is None or m.group(3) is None:
                errors.append(
                    f"[Shot {shot_num}] 缺少 `At MM:SS.mmm` 切点时码（仅 [Shot 1] 可省略时码）。"
                )
            else:
                mins = int(m.group(2))
                secs = int(m.group(3))
                ms = m.group(4)
                if ms is None or len(ms) != 3:
                    warnings.append(
                        f"[Shot {shot_num}] 切点时码建议规范写作三位毫秒 `At MM:SS.mmm,`（当前 `{m.group(0)}`）。"
                    )
                if secs >= 60:
                    errors.append(
                        f"[Shot {shot_num}] 时码秒数非法（{m.group(2)}:{m.group(3)}），秒数应小于 60。"
                    )
                ts = mins * 60 + secs + float(f"0.{(ms or '0').ljust(3, '0')}")
                if ts <= prev_sec:
                    errors.append(
                        f"[Shot {shot_num}] 时码 {ts:.3f}s 未严格大于前一镜头时码 {prev_sec:.3f}s。"
                    )
                if duration is not None and ts >= float(duration):
                    errors.append(
                        f"[Shot {shot_num}] 时码 {ts:.3f}s 达到或超过总时长 {duration}s。"
                    )
                prev_sec = ts

        full_shot_prose = strip_dialogue_tags(timeline_text[start:end])
        opening_window = full_shot_prose[:240]
        has_pov = bool(
            re.search(
                r"\b(FPV|POV|first[- ]person|micro[- ]?FPV|macro[- ]?FPV)\b|主观视角|穿越机视角|第一人称",
                opening_window,
                flags=re.IGNORECASE,
            )
        )
        has_obj_scale = bool(
            re.search(
                r"\b(extreme close[- ]up|tight close[- ]up|choker|close[- ]up|medium close[- ]up|cowboy shot|medium shot|medium wide|wide shot|long shot|full shot)\b|(?:超特写|大特写|紧特写|特写|中近景|近景|牛仔景|中全景|中景|大全景|全景|远景)",
                opening_window,
                flags=re.IGNORECASE,
            )
        )
        if has_pov and has_obj_scale:
            preview = re.sub(r"\s+", " ", opening_window)[:90]
            warnings.append(
                f"[Shot {shot_num}] 开头同时出现主观/FPV 视点与客观景别（`{preview}...`），请核对视点与景别互斥规则。"
            )

        # Check micro/extreme close-up shots have all 3 required cues: occupancy + focus + clean background (Issue 16)
        if re.search(r"微距|超特写|大特写|\bmacro\b|\bextreme close[- ]up\b", opening_window, flags=re.IGNORECASE):
            has_occupancy = bool(
                re.search(
                    r"占满|占据|占画[面幅]|充满画[面幅]|fills?\s+the\s+frame|occup(?:y|ies)\s+the\s+frame",
                    full_shot_prose,
                    flags=re.IGNORECASE,
                )
            )
            has_focus = bool(
                re.search(
                    r"焦点|合焦|焦平面|对焦|锐利|清晰聚焦|\bfocus(?:ed|ing)?\s+on\b|\bsharp\s+focus\b",
                    full_shot_prose,
                    flags=re.IGNORECASE,
                )
            )
            has_clean = bool(
                re.search(
                    r"仅有|只有|仅见|无其他|无杂物|无多余|背景干净|桌面整洁|\bonly\b|\bno\s+other\b|\bclean\s+background\b",
                    full_shot_prose,
                    flags=re.IGNORECASE,
                )
            )
            missing_macro = []
            if not has_occupancy:
                missing_macro.append("主体占幅")
            if not has_focus:
                missing_macro.append("精准焦点")
            if not has_clean:
                missing_macro.append("净场无杂物")
            if missing_macro:
                warnings.append(
                    f"[Shot {shot_num}] 检测到微距/大特写镜头，建议补全「微距三必填」中的{'、'.join(missing_macro)}（参见常见问题 16）。"
                )

        # Remind when a non-tail drama shot slices action with >= 3 intra-shot decimal timestamps/ranges
        is_tail_here = (idx == len(shots) - 1) and last_is_tail_preview
        if not is_tail_here:
            shot_after_hdr = timeline_text[m.end() : end]
            shot_no_dlg = re.sub(r"<d>.*?</d>", "", shot_after_hdr, flags=re.DOTALL)
            shot_no_stop = re.sub(
                r"(?:(?:于|在|约)\s*)?(?:\d{1,2}:\d{2}(?:\.\d+)?|\d+(?:\.\d+)?\s*秒)\s*前[^。；\n]{0,12}(?:说完|结束|落下|收口|闭唇)",
                "",
                shot_no_dlg,
            )
            shot_no_stop = re.sub(
                r"(?:所有台词|全部台词|台词|对白)[^。；\n]{0,10}(?:已在|在|于)\s*(?:\d{1,2}:\d{2}(?:\.\d+)?|\d+(?:\.\d+)?\s*秒)\s*前(?:说完|结束|落下|收口)",
                "",
                shot_no_stop,
            )
            shot_no_stop = re.sub(
                r"(?:留出|保留|停顿|停留|持续|等待|相隔|间隔|维持|保持|缓冲|余波)\s*(?:约)?\s*\d+(?:\.\d+)?\s*(?:秒)?\s*(?:至|到|[-–—~～])\s*\d+(?:\.\d+)?\s*秒",
                "",
                shot_no_stop,
            )
            mmss_tok = r"\d{1,2}:\d{2}(?:\.\d+)?"
            mmss_range = rf"{mmss_tok}\s*(?:至|到|[-–—~～])\s*{mmss_tok}"
            sec_range = r"\d+(?:\.\d+)?\s*(?:秒)?\s*(?:至|到|[-–—~～])\s*\d+(?:\.\d+)?\s*秒"
            sec_point = r"(?:第|于|至|到)\s*\d+\.\d+\s*秒|\d+\.\d+\s*秒(?:时|处|起|前|后)"
            intra_ts_hits = re.findall(
                rf"{mmss_range}|{sec_range}|{mmss_tok}|{sec_point}",
                shot_no_stop,
            )
            if len(intra_ts_hits) >= 3:
                warnings.append(
                    f"[Shot {shot_num}] 镜内出现 {len(intra_ts_hits)} 处时码/时段分段（如 `{'`、`'.join(intra_ts_hits[:3])}`）；非精准声画齐拍建议优先用动作因果与台词关键词串联，防切碎时间轴导致表演机械僵硬。"
                )

    # Check staging tail shot constraints when duration > 15 or tail shot is declared in last shot
    last_num, last_m, last_start, last_end = shots[-1]
    last_shot_raw = timeline_text[last_start:last_end]
    if duration is not None and duration > 15 and len(shots) < 2:
        errors.append(
            f"总时长为 {duration}s（超过 15 秒常规上限），但仅检测到 1 个镜头，缺少末尾独立硬切的 3 秒固定全景站位尾镜。"
        )
    elif is_staging_tail_shot(last_shot_raw, True, duration, len(shots)):
        if duration is not None and duration > 15 and not TAIL_KW_RE.search(last_shot_raw):
            warnings.append(
                f"[Shot {last_num}] 总时长超过 15 秒，请确认末镜为 3 秒固定全景站位尾镜（定格无动作无台词）。"
            )
        if "<d>" in last_shot_raw:
            errors.append(
                f"[Shot {last_num}] 末尾 3 秒固定全景站位尾镜不应包含 `<d>` 台词（须保持定格无动作无台词）。"
            )
        if duration is not None and last_m.group(2) is not None and last_m.group(3) is not None:
            last_ts = int(last_m.group(2)) * 60 + int(last_m.group(3)) + float(f"0.{(last_m.group(4) or '0').ljust(3, '0')}")
            expected_tail_start = float(duration - 3)
            max_drama_sec = 15.0
            if last_ts < 4.0 - 1e-6:
                errors.append(
                    f"[Shot {last_num}] 尾镜切入时码为 {last_ts:.2f}s，正戏时长不足 4 秒下限（带 3 秒站位尾镜组正戏须 ≥4 秒、总时长 ≥7 秒）。"
                )
            elif last_ts > max_drama_sec + 1e-6:
                errors.append(
                    f"[Shot {last_num}] 正戏结束/尾镜切入时码为 {last_ts:.2f}s，超出当前工作流 `{workflow}` 的正戏 ≤{max_drama_sec:g} 秒上限。"
                )
            elif abs(last_ts - expected_tail_start) > 1.5:
                errors.append(
                    f"[Shot {last_num}] 站位尾镜起始时码为 {last_ts:.2f}s，与总时长 {duration}s 减去 3 秒尾镜（{expected_tail_start:.1f}s）偏差过大。"
                )
            elif abs(last_ts - expected_tail_start) > 0.5:
                warnings.append(
                    f"[Shot {last_num}] 站位尾镜起始时码为 {last_ts:.2f}s（目标约 {expected_tail_start:.1f}s，尾镜时长约 {duration - last_ts:.1f}s），请确认尾镜约为 3 秒。"
                )

            # Check declared dialogue stop timestamp in tail shot leaves >= 1.5s silent buffer before tail cut
            if "<d>" in timeline_text:
                m_stop = re.search(
                    r"(?:所有台词|全部台词|台词|对白)[^。；\n]{0,10}(?:已在|在)\s*(?:(\d{1,2}):(\d{2}(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*秒)\s*前(?:说完|结束|落下)",
                    last_shot_raw,
                )
                if m_stop:
                    if m_stop.group(1) is not None and m_stop.group(2) is not None:
                        stop_ts = int(m_stop.group(1)) * 60 + float(m_stop.group(2))
                    else:
                        stop_ts = float(m_stop.group(3))
                    gap = last_ts - stop_ts
                    if gap < -1e-6:
                        errors.append(
                            f"[Shot {last_num}] 尾镜正文声明台词停声时刻为 {stop_ts:.1f}s，晚于尾镜切点 {last_ts:.2f}s，存在逻辑冲突。"
                        )
                    elif gap < 1.5 - 1e-6:
                        warnings.append(
                            f"[Shot {last_num}] 尾镜正文声明的停声时刻（{stop_ts:.1f}s）距尾镜切点（{last_ts:.2f}s）仅剩 {gap:.1f}s（要求 ≥1.5s），实测切点常提前 1–2.2 秒，极易导致末句声音溢进尾镜，请提前停声时刻并留足静默缓冲。"
                        )

    return errors, warnings


def check_card_timing(scope: str, drama_end: float) -> List[str]:
    """仅复核卡内显式时间账，组内秒数，依赖表示前项结束后才能开始。"""
    warnings = []
    for raw in re.findall(r"(?m)^[ \t]*(?:-\s*)?时间复核[：:]([^\n]*)", scope):
        spans = {}
        for item in re.split(r"[；;]", raw.strip()):
            match = re.fullmatch(r"(\w+)\s+(\d+(?:\.\d+)?)\s*[-–]\s*(\d+(?:\.\d+)?)秒?(?:\s+接(\w+))?", item.strip())
            if not match or match[1] in spans:
                warnings.append(f"时间复核：条目格式不明或重名「{item.strip()}」。")
                continue
            name, start, end, prev = match.groups()
            spans[name] = (float(start), float(end), prev)
        occupied = right = 0.0
        for name, (start, end, prev) in sorted(spans.items(), key=lambda pair: pair[1][0]):
            if end <= start:
                warnings.append(f"时间复核：{name} 结束须晚于开始。")
                continue
            if prev and prev not in spans:
                warnings.append(f"时间复核：{name} 缺前项 {prev}。")
            elif prev and spans[prev][1] > start:
                warnings.append(f"时间复核：{name} 在 {prev} 完成前已开始。")
            occupied += max(0.0, end - max(right, start))
            right = max(right, end)
        if right > drama_end:
            warnings.append(f"时间复核：并行合并后占用 {occupied:g} 秒，最晚结束 {right:g} 秒，越过正戏结束 {drama_end:g} 秒。")
    return warnings


def dialogue_pace(context: str) -> float:
    """按本句演法选估时档。画外对白不一定是旁白。"""
    ctx = re.sub(r"\bat\s+(?:slow|fast)\s+speed\b|(?:镜头|摄影机|运镜|机位)(?:偏慢|慢速|放慢|极慢|偏快|快速)", "", context, flags=re.I)
    if re.search(r"偏慢|慢速|慢说|放慢|极慢|字字落稳|一字一顿|\b(?:slow|slowly|deliberate)\b", ctx, re.I):
        return 2.8
    if re.search(r"平速|常速|正常语速|\bnormal pace\b", ctx, re.I):
        return 3.5
    if re.search(r"爆发短句|短促抢答|急速抢答|短促快喊", ctx):
        return 5.0
    if re.search(r"偏快|语速快|急促|连珠|旁白|内心独白|(?<![a-z])(?:OS|VO)(?![a-z])|\b(?:brisk|fast|hurried|narrator|narration|inner monologue)\b", ctx, re.I):
        return 4.5
    return 3.5


def check_shot_pacing_and_action_budget(
    timeline_text: str, duration: Optional[int]
) -> List[str]:
    """Per-shot pacing & action overload warning (excludes staging tail shot, static setup, camera motion, and negations)."""
    warnings: List[str] = []
    if duration is None:
        return warnings
    shots = split_timeline_shots(timeline_text)
    if not shots:
        return warnings

    # Compute start timestamps for all shots
    starts: List[Optional[float]] = []
    for idx, (_, m, _, _) in enumerate(shots):
        starts.append(0.0 if idx == 0 else parse_shot_timestamp(m))

    static_clause_re = re.compile(
        r"画面由左至右|画面内(?:只有|始终只有|没有)|此刻空间内|背景是|前景(?:下方)?是|空着|不坐任何人|保持不变|始终留在|不在画(?:面)?内|绝不出现在|仅作[^，,。；\n]{0,8}参考|灶台保持空置"
    )
    camera_only_re = re.compile(r"^\s*(?:镜头|机位|画面|焦点|焦距|摄影机)")
    negation_re = re.compile(r"(?:还没有|尚未|没有|未曾|未再|不再|并不|绝不|切勿|不要|无动作|无新动作|不起身|没起身|没有绕过)")

    action_categories: List[Tuple[str, re.Pattern]] = [
        ("起落座/蹲跪", re.compile(r"撑桌|推开[^，,。；\n]{0,4}椅|站起身|站起|起身|坐下|落座|蹲下|屈膝|跪下|躺下|掀被")),
        ("位移走动", re.compile(r"转身(?:朝|向|往)?[^，,。；\n]{0,8}(?:走|迈|去|回)?|迈出|迈步|跨过|穿过|绕过|绕到|走到|走回|走近|走过来|跟过来|走入|走出|进门|推门进入|窜出")),
        ("厨务/盛倒开合", re.compile(r"掀开[^，,。；\n]{0,6}盖|盖回|舀起|舀一勺|倒入|浇进|倒水|倒茶|搁回|拿起[^，,。；\n]{0,6}勺")),
        ("端拿交接/抱放", re.compile(r"端起|放到|放回|递给|接过|接稳|抱进怀里|抄进怀里|松开拉杆|握稳拉杆|拉起拉杆|把碗放在|把[^，,。；\n]{0,8}放(?:回|到|在)")),
        ("饮食动作", re.compile(r"喝了?一[小大]?口|喝一口|低头喝|呷了一口|吃了一口")),
    ]

    wide_shot_re = re.compile(r"大全景|(?<!中)全景|24\s*(?:毫米|mm)|28\s*(?:毫米|mm)", flags=re.IGNORECASE)

    has_tail_shot = False
    total_dialogue_chars = 0
    wide_drama_shots: List[int] = []
    drama_shot_metrics: List[Tuple[int, float, int, float]] = []  # (shot_num, shot_sec, effective_units, dialogue_est)

    for idx, (shot_num, _, start, end) in enumerate(shots):
        shot_raw = timeline_text[start:end]
        is_last = idx == len(shots) - 1
        if is_staging_tail_shot(shot_raw, is_last, duration, len(shots)):
            has_tail_shot = True
            continue

        s_ts = starts[idx]
        e_ts = starts[idx + 1] if idx + 1 < len(shots) else float(duration)
        if s_ts is None or e_ts is None or e_ts <= s_ts:
            continue
        shot_sec = e_ts - s_ts

        # 1. Dialogue time estimate (per-<d> local pace + same-speaker split consolidation)
        d_matches = list(re.finditer(r"<d>(.*?)</d>", shot_raw, flags=re.DOTALL))
        d_blocks = [dm.group(1) for dm in d_matches]
        cjk_chars = 0
        en_words = 0
        dialogue_est = 0.0
        prev_sid: Optional[str] = None
        previous_end = 0
        speech_sec = 0.0
        for dm in d_matches:
            cleaned = re.sub(r"^\[[^\]]+\]\s*", "", dm.group(1).strip())
            b_cjk = len(re.findall(r"[\u4e00-\u9fff]", cleaned))
            b_en = len(re.findall(r"\b[A-Za-z0-9']+\b", cleaned))
            b_units = b_cjk + b_en
            cjk_chars += b_cjk
            en_words += b_en
            if b_units == 0:
                continue
            # 仅看本句引导语，隔离上一句演法和台词里的语速词。
            lead = shot_raw[previous_end:dm.start()]
            previous_end = dm.end()
            local_ctx = re.split(r"[。！？；\n]", lead.rstrip())[-1]
            b_pace = dialogue_pace(local_ctx)
            speech_sec += b_units / b_pace
            sid_hits = re.findall(r"\((S\d+(?:\s*,\s*S\d+)*)\)", local_ctx)
            cur_sid = sid_hits[-1] if sid_hits else None
            # Consecutive split <d> blocks from the same speaker pay turn overhead once + 0.25s internal breath
            overhead = 0.25 if (cur_sid is not None and cur_sid == prev_sid) else 0.7
            dialogue_est += b_units / b_pace + overhead
            prev_sid = cur_sid
        effective_units = cjk_chars + en_words
        total_dialogue_chars += effective_units
        pace = effective_units / speech_sec if speech_sec else 0.0
        # 只扣已估的换气与起收时间，不假设动作一定与对白串行。
        available = shot_sec - (dialogue_est - speech_sec)
        if effective_units and available <= 1e-9:
            warnings.append(f"[Shot {shot_num}] 扣除估算气口后无可用发声时间，请复核切点与换话。")
        elif effective_units and effective_units >= 6.5 * available - 1e-9:
            warnings.append(
                f"[Shot {shot_num}] 快读复核：扣除估算气口后约需 {effective_units / available:.1f} 字/秒，"
                f"按原档约缺 {dialogue_est - shot_sec:.1f} 秒。请核对实际读句和可用时段，勿自动提速。"
            )
        shot_prose = strip_dialogue_tags(shot_raw)
        drama_shot_metrics.append((shot_num, shot_sec, effective_units, dialogue_est))

        # 1b. Wide/panoramic shot dialogue guard (wide shots should not carry long/multi-line dialogue)
        header_segment = re.sub(r"^\[Shot\s+\d+\](?:\s*At\s+\d{2}:\d{2}(?:\.\d{1,3})?,?)?\s*", "", shot_prose)[:100]
        is_wide_drama = bool(wide_shot_re.search(header_segment)) and not bool(
            re.search(r"中景|中近景|近景|特写|过肩", header_segment[:45])
        )
        if is_wide_drama:
            wide_drama_shots.append(shot_num)
            if effective_units > 8 or len(d_blocks) >= 2:
                warnings.append(
                    f"[Shot {shot_num}] 广角/全景镜含较多台词（{effective_units} 字 / {len(d_blocks)} 句）：若本镜需要观众读清细微口型或微表情，请核对可读性；若为导演刻意设计的全景对白或声画调度可直接保留。"
                )

        # 2. High-confidence physical action step detection (filter static, camera-only, negated clauses)
        hit_cats: List[str] = []
        hit_cat_set = set()
        action_steps = 0
        # Split by sentence first, then commas; track last category to avoid double-counting synonyms in adjacent clauses
        prev_cat: Optional[str] = None
        for sent in re.split(r"[。；！？\n]+", shot_prose):
            sent = sent.strip()
            if not sent or static_clause_re.search(sent):
                prev_cat = None
                continue
            # Remove leading shot parameter header
            sent = re.sub(r"^\[Shot\s+\d+\](?:\s*At\s+\d{2}:\d{2}(?:\.\d{1,3})?,?)?\s*", "", sent)
            is_first_frame_setup = sent.startswith("首帧")
            for clause in re.split(r"[，,、]+", sent):
                clause = clause.strip()
                if not clause or camera_only_re.search(clause) or static_clause_re.search(clause):
                    continue
                if negation_re.search(clause):
                    continue
                # In 首帧 setup sentences, skip static seated/standing descriptions unless an active transfer/movement is occurring
                if is_first_frame_setup and re.search(r"坐在|站在|倚在|靠在|摆着|挂着", clause) and not re.search(r"正把|正在|刚从|松开|舀起|端起|放下", clause):
                    continue
                matched_here = []
                for cat_name, cat_re in action_categories:
                    if cat_re.search(clause):
                        matched_here.append(cat_name)
                if matched_here:
                    primary_cat = matched_here[0]
                    if primary_cat != prev_cat:
                        action_steps += 1
                        prev_cat = primary_cat
                    for cn in matched_here:
                        if cn not in hit_cat_set:
                            hit_cat_set.add(cn)
                            hit_cats.append(cn)

        # 只提示独立明示、带后继动作的停顿，避免将并行运镜或台词内容再次相加。
        pauses = re.findall(
            r"(?:^|[。；，！？,])\s*(?:停留|停顿|静默|静候)\s*(\d+(?:\.\d+)?)\s*秒后[，,、 ]*",
            shot_prose,
        )
        pause_sec = sum(map(float, pauses))
        if pause_sec and pause_sec + dialogue_est > shot_sec * 0.9:
            warnings.append(
                f"[Shot {shot_num}] 明示停顿 {pause_sec:g} 秒，台词含气口约 {dialogue_est:.1f} 秒，镜长 {shot_sec:g} 秒。"
                "核对停顿与气口是否重合，再排后续动作和对白的先后，运镜同步段只算一次。"
            )

        # Only explicitly concurrent, independent off-screen speech gets full overlap.
        action_est = action_steps * 2.0
        independent = (
            len(d_blocks) == 1
            and re.search(r"off-screen voiceover|画外音|画外报幕", shot_prose, re.I)
            and re.search(r"报幕声中|画外音响起的同时|画外音持续期间|与此同时|同时进行", shot_prose)
            and not re.search(r"听完|说完|话音落|报幕结束|等到|听到.{0,12}才", shot_prose)
        )
        overlap = (1.0 if independent else 0.3) * min(dialogue_est, action_est)
        total_est = dialogue_est + action_est - overlap

        # High-confidence overload triggers (no arbitrary <10s cutoff so 10-15s overloaded shots are caught too)
        if total_est > shot_sec * 1.05 and (len(hit_cats) >= 2 or effective_units >= 12 or action_steps >= 4):
            parts = []
            if effective_units > 0:
                parts.append(f"台词 {effective_units} 字（{len(d_blocks)} 句，综合约 {pace:.1f} 字/秒估 {dialogue_est:.1f}s）")
            if action_steps > 0:
                parts.append(f"串行物理动作约 {action_steps} 步（{' / '.join(hit_cats)}，保守估 {action_est:.1f}s）")
            warnings.append(
                f"[Shot {shot_num}] 动作/台词负荷偏高：本镜约 {shot_sec:.1f}s，含{' + '.join(parts)}，粗估并行后约需 {total_est:.1f}s，人物可能施展不开；先按卡复核真实重叠和停顿，去重复、排自然并行，再调切点、时长或拆组。"
            )
        elif effective_units > 0 and dialogue_est > shot_sec * 0.85:
            warnings.append(
                f"[Shot {shot_num}] 台词节奏偏紧：本镜约 {shot_sec:.1f}s 内含 {effective_units} 字台词（综合约 {pace:.1f} 字/秒含气口约占 {dialogue_est:.1f}s），余韵与呼吸时间可能不足，请核对语速或留白。"
            )

    # Group-level anti-panoramic-dialogue-spillover guards
    if total_dialogue_chars >= 25 and wide_drama_shots:
        shot_list = "、".join(f"[Shot {n}]" for n in wide_drama_shots)
        warnings.append(
            f"重台词组混排正戏全景镜：本组台词共 {total_dialogue_chars} 字（≥25 字）且含正戏全景 {shot_list}；台词偏多时模型易把台词抢跑放进全景里说或干脆不切近景，建议重台词组直接从中景/过肩/近景起镜，与全景建立镜解耦。"
        )
    if has_tail_shot:
        if total_dialogue_chars > 40:
            warnings.append(
                f"带 3 秒全景尾镜组台词偏满：本组正戏台词共 {total_dialogue_chars} 字（建议 ≤40 字），语速略慢极易把最后半句溢进末尾 3 秒全景尾镜里张嘴说，建议拆成两组或留足静默余量。"
            )
        if drama_shot_metrics:
            last_num, last_sec, last_units, last_dest = drama_shot_metrics[-1]
            if last_units > 0 and (last_sec - last_dest) < 1.5:
                warnings.append(
                    f"[Shot {last_num}] 紧挨 3 秒站位尾镜但尾镜前静音缓冲不足：本镜 {last_sec:.1f}s 内台词估时已占 {last_dest:.1f}s（余量 {last_sec - last_dest:.1f}s < 1.5s），实测切点常提前 1–2.2 秒，极易导致末句声音溢进尾镜；请拉长尾镜前静音反应或拆段。"
                )

    return warnings


def check_ref2va_labels(sections: Dict[str, str]) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []

    defs = sections.get("subject_definitions", "")
    defined_subjects = set(re.findall(r"<Subject\s+\d+>", defs))
    defined_audios = set(re.findall(r"<Audio\s+\d+>", defs))
    defined_pictures = set(re.findall(r"<Picture\s+\d+>", defs))
    defined_videos = set(re.findall(r"<Video\s+\d+>", defs))

    pic_nums = [int(n) for n in re.findall(r"<Picture\s+(\d+)>", defs)]
    # Also count image-backed <Subject N> lines that do not alias an existing <Picture M>/<Audio M>/<Video M>
    extra_subject_imgs = 0
    for ln in defs.splitlines():
        if re.match(r"^\s*<Subject\s+\d+>", ln):
            if not re.search(r"<(?:Picture|Audio|Video)\s+\d+>", ln) and not re.search(r"无图|文字造型|文字描述|仅文字", ln):
                extra_subject_imgs += 1
    total_ref_images = len(defined_pictures) + extra_subject_imgs
    if total_ref_images > 9 or (pic_nums and max(pic_nums) > 9):
        errors.append(
            f"Ref2VA 单组参考图数量超限（检测到 {total_ref_images} 张独立参考图，含 {len(defined_pictures)} 张 <Picture> 与 {extra_subject_imgs} 张独立 <Subject> 图，最大编号 <Picture {max(pic_nums) if pic_nums else 0}>；H3 上限为 ≤ 9 张）。"
        )
    audio_nums = [int(n) for n in re.findall(r"<Audio\s+(\d+)>", defs)]
    if len(defined_audios) > 3 or (audio_nums and max(audio_nums) > 3):
        errors.append(
            f"Ref2VA 单组参考音频数量超限（检测到 {len(defined_audios)} 段音频，最大编号 <Audio {max(audio_nums) if audio_nums else 0}>；H3 / u08.py 上限为 ≤ 3 段）。"
        )

    body_sections = [
        "summary",
        "retention_analysis",
        "detailed_description",
        "overall_soundscape",
        "non_diegetic_music",
    ]
    used_subjects = set()
    used_audios = set()
    used_pictures = set()
    used_videos = set()
    for sec in body_sections:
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
            errors.append(
                f"正文引用了未在 `subject_definitions` 中定义或声明的 {label_kind} 标签：{', '.join(undefined)}。"
            )

    detail_text_all = sections.get("detailed_description", "")
    soundscape_text = sections.get("overall_soundscape", "")
    music_text = sections.get("non_diegetic_music", "")
    detail_subjects = set(re.findall(r"<Subject\s+\d+>", detail_text_all))
    unused_subjects = sorted(defined_subjects - detail_subjects)
    if unused_subjects:
        warnings.append(
            f"`subject_definitions` 中定义了但 `detailed_description` 从未引用的标签：{', '.join(unused_subjects)}（请确认是否多余素材）。"
        )

    # Check that defined <Audio N> tags are bound in their corresponding execution section (Ref §5.3 / §6)
    detail_audios = set(re.findall(r"<Audio\s+\d+>", detail_text_all))
    exec_audios = detail_audios | set(re.findall(r"<Audio\s+\d+>", soundscape_text)) | set(re.findall(r"<Audio\s+\d+>", music_text))
    for ln in defs.splitlines():
        am = re.match(r"^\s*(<Audio\s+\d+>)\s*(.+)", ln)
        if not am:
            continue
        atag, adesc = am.group(1), am.group(2)
        if re.search(r"\(S\d+\)", adesc) and atag not in detail_audios:
            warnings.append(
                f"{atag} 在 `subject_definitions` 绑定了说话人音色，但 `detailed_description` 发声镜头中从未引用 {atag}（按 `ref-en.txt §5.3` 建议在发声当镜显式引用：画内中文写「用 {atag} 的音色」，画内露脸画外音英文整句写 `using the voice timbre referenced from {atag}`）。"
            )
        elif atag not in exec_audios:
            warnings.append(
                f"`subject_definitions` 中定义了 {atag}，但正文时间轴、`overall_soundscape` 与 `non_diegetic_music` 中均未引用。"
            )

    retention = sections.get("retention_analysis", "")
    retention_speakers = re.findall(r"\(S\d+(?:\s*,\s*S\d+)*\)", retention)
    if retention_speakers:
        errors.append(
            f"`retention_analysis` 中不应写入说话人编号：{', '.join(sorted(set(retention_speakers)))}（参见 `ref-en.txt §5.4`）。"
        )

    # Check panoramic/high-angle staging tail reference rules (weak_reference only, never first frame / composition anchor / body citation)
    pano_pics = set()
    for ln in defs.splitlines():
        pm = re.match(r"^\s*(<Picture\s+\d+>)\s*(.+)", ln)
        if pm and re.search(
            r"全景尾帧|全景站位|高位站位|站位参考|站位记录|staging\s+layout|high-angle\s+staging",
            pm.group(2),
            flags=re.IGNORECASE,
        ):
            pano_pics.add(pm.group(1))
    summary_prose = strip_dialogue_tags(sections.get("summary", ""))
    detail_prose = strip_dialogue_tags(sections.get("detailed_description", ""))
    style_opening = re.split(r"\[Shot\s+1\]", detail_prose, maxsplit=1)[0]
    for pic in sorted(pano_pics):
        ret_lines = [ln for ln in retention.splitlines() if pic in ln]
        if not ret_lines:
            errors.append(
                f"{pic} 为上段全景/高位站位参考图，但 `retention_analysis` 中缺少该标签的独立保留条目（必须显式写 `{pic}: weak_reference - 仅取站位关系，绝对不进入视频…`）。"
            )
        for ln in ret_lines:
            if re.search(r"\bfully_preserved\b", ln, flags=re.IGNORECASE):
                errors.append(
                    f"{pic} 为上段全景/高位站位参考图，在 `retention_analysis` 中严禁标为 `fully_preserved`（必须标 `weak_reference` 且绝不进入视频）。"
                )
            elif re.search(r"构图锚点|首帧|关键帧|composition\s+anchor|first\s+frame|keyframe", ln, flags=re.IGNORECASE):
                errors.append(
                    f"{pic} 为上段全景/高位站位参考图，在 `retention_analysis` 中严禁标为「构图锚点/首帧/关键帧」（会触发 H3 把站位图直接当首帧照搬；请改为纯 `{pic}: weak_reference - 仅取站位关系，绝对不进入视频…`）。"
                )
            elif not re.search(r"\bweak_reference\b", ln, flags=re.IGNORECASE):
                warnings.append(
                    f"{pic} 为上段全景/高位站位参考图，建议在 `retention_analysis` 统一标为 `weak_reference`（而非 `partially_preserved`），以防 H3 吸附站位图画面与光影。"
                )
        if pic in summary_prose or pic in detail_prose:
            warnings.append(
                f"{pic} 为上段全景/高位站位参考图，却在 `summary` 或 `detailed_description` 正文中被直接引用；建议只留在 `subject_definitions` 和 `retention_analysis` 中，正文零引用，防止开场被站位图带跑吸成首帧。"
            )
    if pano_pics:
        has_contrast = bool(re.search(r"中等反差|medium\s+contrast", style_opening, flags=re.IGNORECASE))
        has_sharp = bool(re.search(r"无过度锐化|without\s+over-?sharpening", style_opening, flags=re.IGNORECASE))
        if not (has_contrast and has_sharp):
            warnings.append(
                "本组引用了上段站位参考图，建议在 `detailed_description` 开头风格句加入「自然的中等反差，无过度锐化」（或英文 `natural medium contrast without over-sharpening`），防止跨段参考时反差和锐化逐段累积。"
            )

    return errors, warnings


def dialogue_turns(shot: str):
    """只在本镜上一个对白块之后找本句说话人，避免沿用上一位的编号。"""
    start = 0
    for block in re.finditer(r"<d>(.*?)</d>", shot, re.S):
        prefix = shot[start:block.start()]
        start = block.end()
        speaker = list(re.finditer(r"\((S\d+(?:\s*,\s*S\d+)*)\)", prefix))
        owner = speaker[-1] if speaker else None
        words = re.sub(r"^\s*\[[^\]]+\]\s*", "", block[1]).strip()
        yield prefix, owner, words


def voice_declarations(definitions):
    """从独立声明读取音色，主体和说话人编号不必相同。"""
    return re.findall(
        r"(?m)^[ \t]*<Audio (\d+)>[ \t]*是[ \t]*([^<()\n]*?)"
        r"[ \t]*(?:<Subject (\d+)>[ \t]*)?\((S\d+)\)", definitions
    )


def check_voice_files(prompt, header, sections, plan, group, previous=None):
    errors, warnings = [], []
    defs = sections.get("subject_definitions", "")
    declarations = voice_declarations(defs)
    # 英文固定音色句不插角色名，通过主体的参考图路径独立确认身份。
    roles = dict(re.findall(r"(?m)^\|[ \t]*Picture (\d+)[ \t]*\|[ \t]*`[^`\n]*/人物/([^/]+)/", header))
    for audio, subject, sid in re.findall(
            r"(?m)^<Audio (\d+)> is the voice-timbre reference for <Subject (\d+)> \((S\d+)\)\.", defs):
        image = re.search(rf"(?m)^<Subject {subject}>[^\n]*?<Picture (\d+)>", defs)
        declarations.append((audio, roles.get(image[1], "") if image else "", subject, sid))
    uploads = {n: (prompt.parent / path).resolve() for n, path in re.findall(
        r"(?m)^\|[ \t]*Audio (\d+)[ \t]*\|[ \t]*`([^`\n]+)`", header)}
    expected = {}
    scope = ""
    if plan and group and plan.is_file():
        scope = extract_group_block(plan.read_text(encoding="utf-8"), group)[0]
        assets = {}
        for line in scope.splitlines():
            row = line.strip().removeprefix("- ").strip()
            if not row.startswith("音色核对｜"):
                continue
            fields = [x.strip() for x in row.split("｜")]
            if (len(fields) != 5 or not fields[1] or not re.fullmatch(r"S\d+", fields[2])
                    or not re.fullmatch(r"A\d+", fields[3]) or not fields[4].strip("`")):
                errors.append(f"音色核对行格式错误：{line}")
                continue
            _, name, sid, asset, path = fields
            target = (plan.parent / path.strip("`")).resolve()
            if sid in expected or (asset in assets and assets[asset] != target):
                errors.append(f"音色核对中 {sid} 重复或 {asset} 文件冲突。")
            expected[sid] = (name, target)
            assets[asset] = target
    seen, owners, mapping = {}, {}, {}
    for audio, name, subject, sid in declarations:
        actual = uploads.get(audio)
        if sid in seen and seen[sid] != (audio, name, subject):
            errors.append(f"{sid} 存在冲突的音色身份声明。")
        seen[sid] = (audio, name, subject)
        if actual and actual in owners and owners[actual] != sid:
            warnings.append(f"{owners[actual]} 与 {sid} 共用 {actual.name}，请确认是否有意。")
        owners[actual] = sid
        if name:
            mapping[name] = (sid, audio)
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
                refs = re.findall(r"<Audio (\d+)>", prefix[owner.end():])
                if sid in seen and refs != [seen[sid][0]]:
                    errors.append(f"[Shot {sn}] {sid}「{words[:16]}」须就近唯一绑定 Audio {seen[sid][0]}。")
    elif declarations and plan and group:
        warnings.append("本组缺少音色核对行，未能独立验证角色与音频路径。")
    if previous:
        if not previous.is_file():
            errors.append(f"前组提示词不存在：{previous}")
        else:
            prior, _, prior_header, *_ = extract_prompt_body(previous.read_text(encoding="utf-8"))
            old_defs = split_sections(prior, REF2VA_SECTIONS)[0].get("subject_definitions", "")
            old = {n: (s, a) for a, n, _, s in voice_declarations(old_defs) if n}
            # 旧稿可能没有角色名。对同一批真实音频文件仍可检查顺序。
            prior_files = {(previous.parent / path).resolve(): n for n, path in re.findall(
                r"(?m)^\|[ \t]*Audio (\d+)[ \t]*\|[ \t]*`([^`\n]+)`", prior_header)}
            files = {path: n for n, path in uploads.items()}
            if ((old.keys() == mapping.keys() and old != mapping) or
                    (files.keys() == prior_files.keys() and files != prior_files)):
                warnings.append("相邻组发声阵容相同但 Speaker 或 Audio 编号改变，请核对上传顺序。")
    return errors, warnings


def check_turn_bindings(timeline: str, sections: Dict[str, str]) -> Tuple[List[str], List[str]]:
    """只拦截明确的编号冲突。取景、情绪和听者状态由人工复核。"""
    errors, warnings = [], []
    subjects, voices, names = {}, {}, {}
    for line in sections.get("subject_definitions", "").splitlines():
        # 仅提取明确声明，不从外貌或标签数字推断。
        for match in re.finditer(r"<(Subject|Audio) (\d+)>\s*\((S\d+)\)", line):
            target = subjects if match[1] == "Subject" else voices
            target.setdefault(match[3], set()).add(match[2])
        audio = re.match(r"\s*<Audio (\d+)>[^<>()\n]*(?:<Subject \d+>\s*)?\((S\d+)\)", line)
        if audio:
            voices.setdefault(audio[2], set()).add(audio[1])
            name = re.search(r"是\s*([\u4e00-\u9fff]{2,8})\s*<Subject \d+>", audio[0])
            if name:
                names[name[1]] = audio[2]

    copied_audio = set(re.findall(
        r"(<Audio \d+>)\s*[:：]\s*(?:fully_copy|partially_copy)", sections.get("retention_analysis", "")
    ))
    shots = [(sn, timeline[start:end]) for sn, _, start, end in split_timeline_shots(timeline)]
    for sn, shot in shots or [(1, timeline)]:
        previous = None
        for index, (prefix, owner, words) in enumerate(dialogue_turns(shot)):
            label = f"[Shot {sn}]「{words[:18]}」"
            if not owner:
                # 旧稿有同人续句、仅用音色指代和直接复用原音轨的写法。
                # 不能用上一句的编号替本句验归属。显式对白核对行会另行拦截漏标。
                has_audio = re.search(r"<Audio \d+>", prefix)
                if has_audio and has_audio[0] in copied_audio:
                    previous = None
                    continue
                if index or has_audio:
                    warnings.append(f"{label} 本句未单独标 (Sx)，请核实同人续句或补齐绑定。")
                else:
                    errors.append(f"{label} 前方缺少说话人编号 (Sx) 或直接复用音轨。")
                previous = None
                continue
            sid = owner[1]
            if "," in sid:
                previous = None  # 齐声不套用单人轮流规则
                continue
            before, after = prefix[:owner.start()], prefix[owner.end():]
            subject = re.search(r"<Subject (\d+)>\s*$", before)
            if subject:
                if subjects.get(sid) and subject[1] not in subjects[sid]:
                    errors.append(f"{label} 的 <Subject {subject[1]}> 与 ({sid}) 的主体定义冲突。")
                name = re.split(r"[，。！？：；、\s\]]", before[:subject.start()].rstrip())[-1]
                if name in names and names[name] != sid:
                    errors.append(f"{label} 的角色名 {name} 与 ({sid}) 的定义冲突。")
                if previous and previous != sid and not re.search(
                    r"闭唇|合唇|抿唇|收声|嘴唇|双唇|听着|静听|侧耳|话音|说完|答完|"
                    r"背对|后脑|过肩|移焦|画外|出画|抢话|打断|齐声|重叠|同时|closed|off-screen",
                    prefix, re.I,
                ):
                    warnings.append(f"{label} 从 ({previous}) 换到 ({sid})，请核对是否同框、前者已收声或有意重叠。")
            refs = {a or b for a, b in re.findall(
                r"<Audio (\d+)>\s*(?:的)?音色|voice timbre referenced from\s*<Audio (\d+)>", after, re.I
            )}
            if voices.get(sid):
                if refs and not refs.issubset(voices[sid]):
                    errors.append(f"{label} ({sid}) 的音色引用与主体定义冲突，应核对 Audio {sorted(voices[sid])}。")
                elif not re.search(r"<Audio \d+>", after) and subject:
                    warnings.append(f"{label} 未就近标出 ({sid}) 的音色，请核对本句归属。")
            previous = sid if subject else None
    return errors, warnings


def check_card_dialogue(scope: str, shots: Dict[int, str]) -> List[str]:
    """仅对照卡中显式声明的整镜原词，允许同人连续拆句，保留标点和语序。"""
    def merge(turns):
        result = []
        for sid, words in turns:
            if result and result[-1][0] == sid:
                result[-1] = sid, result[-1][1] + words
            else:
                result.append((sid, words))
        return result

    errors = []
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
        actual = merge((owner[1] if owner else "未标", text)
                       for _, owner, text in dialogue_turns(shots.get(sn, "")))
        if expected != actual:
            errors.append(f"[Shot {sn}] 对白核对未通过，请核对说话人、顺序及拆句合并后的原词与标点。"
                          f"卡内 {str(expected)[:140]}，成稿 {str(actual)[:140]}。")
    return errors


def check_speakers_and_dialogue(
    timeline_text: str, sections: Dict[str, str], mode: Optional[str]
) -> Tuple[List[str], List[str]]:
    """Validate speaker ID continuity (S1, S2, ...), <d>[Language] tags, and <scenetrans>."""
    errors: List[str] = []
    warnings: List[str] = []

    # 1. Check <d> and </d> strict pairing/order and [Language] tags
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
        errors.append(
            f"时间轴正文 `<d>` 与 `</d>` 嵌套/顺序或配对非法（`<d>` {open_d} 处，`</d>` {close_d} 处）。"
        )

    for m in re.finditer(r"<d>(.*?)</d>", timeline_text, flags=re.DOTALL):
        inner = m.group(1).strip()
        if not re.match(r"^\[[A-Za-z][A-Za-z0-9 _-]*\]\s*\S", inner):
            errors.append(
                f"`<d>` 台词缺少标准语种前缀 `[Language]` 或内容为空：`{inner[:40]}`。"
            )
        # Reject illegal inline pinyin annotations inside <d>...</d>, e.g. 行(háng) / 重（chóng）
        pinyin_hits = re.findall(
            r"[\u4e00-\u9fff]\s*[（(]\s*[a-zA-Zāáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜü]+\d?\s*[）)]",
            inner,
        )
        if pinyin_hits:
            errors.append(
                f"`<d>` 台词内严禁插入括号拼音注音（检测到 {', '.join(pinyin_hits[:3])}）；模型会逐字母读出拼音，多音字请直接改常见同音字或换词。"
            )
    binding_errors, binding_warnings = check_turn_bindings(timeline_text, sections)
    errors.extend(binding_errors)
    warnings.extend(binding_warnings)

    for sec in ("overall_soundscape", "non_diegetic_music"):
        if "<d>" in sections.get(sec, ""):
            errors.append(
                f"`{sec}` 中不应出现 `<d>` 对白/歌词，完整台词只写在时间轴正文中。"
            )
    soundscape_val = sections.get("overall_soundscape", "")
    if re.search(r"所有台词[^。；\n]{0,16}(?:前结束|前说完)|纯静音(?:室内|室外)?底噪", soundscape_val):
        warnings.append(
            "`overall_soundscape` 建议遵循 `base-en.txt §4.6` 只概述环境声与物理细响（停声时刻改写进时间轴尾镜，且避免「纯静音底噪」矛盾词，改写「仅留极低室内底噪」）。"
        )

    # 2. Check speaker ID order in timeline (excluding text inside <d>...</d>)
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
            errors.append(
                f"说话人编号未按首次发声顺序从 S1 连续分配（首次出现顺序：{actual_str}；期望：{expected_str}）。"
            )

    # 3. In Ref2VA, check that any (Sx) bound in subject_definitions actually speaks in detailed_description
    if mode == "Ref2VA" and sections:
        defs = sections.get("subject_definitions", "")
        def_speakers = set(int(x) for x in re.findall(r"\(S(\d+)\)", defs))
        unused_def_speakers = sorted(def_speakers - seen_set)
        if unused_def_speakers:
            labels = ", ".join(f"(S{n})" for n in unused_def_speakers)
            errors.append(
                f"`subject_definitions` 绑定了说话人编号 {labels}，但时间轴正文中该编号从未发声（全程无台词听者不分配说话人编号）。"
            )

    # 4. Check <scenetrans> pairing
    scenetrans_count = len(re.findall(r"<scenetrans>", timeline_text))
    if scenetrans_count > 0 and scenetrans_count % 2 != 0:
        warnings.append(
            f"检测到 {scenetrans_count} 处 `<scenetrans>`（奇数），跨镜台词通常需在切点前后两端成对标注，请核对。"
        )

    return errors, warnings


def check_voiceover_closed_lips(timeline_text: str, sections: Optional[Dict[str, str]] = None) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []

    if re.search(r"says in an off-screen voice-over", timeline_text, flags=re.IGNORECASE):
        warnings.append(
            "检测到连字符写法 `says in an off-screen voice-over`，按 H3 规范建议统一写作 `says in an off-screen voiceover`。"
        )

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

    # Identify which <Subject N> tags in Ref2VA are non-human scenes/props so empty-scene voiceovers aren't false-flagged.
    # Avoid single-char `穿/戴/男/女` so room details like `穿衣镜` / `阳光穿过百叶窗` / `男女洗手间` do NOT turn a room into a human!
    scene_only_subjects = set()
    scene_cue_re = re.compile(
        r"场景|庭院|门廊|房间|客厅|卧室|浴室|卫生间|厨房|走廊|街道|玄关|机位|空镜|道具|背景|洗手台|浴缸|茶几|沙发|书房|办公室|病房|车内|餐厅"
    )
    human_cue_re = re.compile(
        r"人物|角色|主角|配角|女性|男性|女子|男子|女孩|男孩|少女|少年|女士|男士|青年|中年|老人|妈妈|爸爸|母亲|父亲|哥哥|姐姐|弟弟|妹妹|身穿|穿着|身着|留着|长发|短发|盘发|马尾|刘海|戴着[^，,。；\n]{0,6}(?:眼镜|耳环|耳钉|项链|手表)|白石膏|音色|\(S\d+\)"
    )
    if sections and sections.get("subject_definitions"):
        for ln in sections["subject_definitions"].splitlines():
            sm = re.match(r"\s*(<Subject\s+\d+>)\s*(.+)", ln)
            if sm and scene_cue_re.search(sm.group(2)) and not human_cue_re.search(sm.group(2)):
                scene_only_subjects.add(sm.group(1))

    shots = split_timeline_shots(timeline_text)
    shot_slices = [(sn, timeline_text[s:e]) for sn, _, s, e in shots] if shots else [(1, timeline_text)]

        # Check narrow-scope strong Chinese negation in subject_definitions that conflicts with speaking or pollutes silence prior
    if sections and sections.get("subject_definitions"):
        defs_text = sections["subject_definitions"]
        if re.search(r"绝不开口(?:说话|发声)|本段全程为沉默听者", defs_text):
            warnings.append(
                "`subject_definitions` 中出现「绝不开口说话/发声」或「本段全程为沉默听者」等强否定声明；建议人物定义只保留身份与外貌，闭唇控制放在发声当镜的原生英文控制句中。"
            )

    for shot_num, shot_raw in shot_slices:
        shot_prose = strip_dialogue_tags(shot_raw)
        # Determine whether there is a visible on-screen person in this shot
        mentioned_subjects = set(re.findall(r"<Subject\s+\d+>", shot_prose))
        human_subjects = mentioned_subjects - scene_only_subjects
        explicit_empty_scene = bool(
            re.search(r"无人|空镜|空无一人|不在画内|留在画外|无人物|空房间|空街|empty\s+room|no\s+one\s+(?:in\s+frame|visible)", shot_prose, flags=re.IGNORECASE)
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
                and bool(re.search(r"正脸|侧脸|眉眼|脸庞|双眼|听者|坐着|站着|抬头|低头", shot_prose))
            )
        )

        # Build speaker -> bound <Audio N> mapping from subject_definitions for per-event check
        speaker_audio_map: Dict[str, str] = {}
        if sections and sections.get("subject_definitions"):
            for ln in sections["subject_definitions"].splitlines():
                am = re.match(r"^\s*(<Audio\s+\d+>)\s*(.+)", ln)
                if am:
                    for sid in re.findall(r"\((S\d+)\)", am.group(2)):
                        speaker_audio_map[sid] = am.group(1)

        for m in re.finditer(r"says in an off-screen voice-?over", shot_raw, flags=re.IGNORECASE):
            # Look back within the same shot up to the previous </d> boundary, then split on sentence endings (protecting decimals)
            prev_close_d = shot_raw.rfind("</d>", 0, m.start())
            seg_start = prev_close_d + 4 if prev_close_d != -1 else 0
            raw_before = shot_raw[seg_start : m.start()]
            before_sent = re.split(r"(?<!\d)\.(?!\d)|[。；！？!?\n]", raw_before)[-1].strip()
            # 1. Check clear Chinese-English half-sentence splice (Chinese leading subject/verb directly preceding English voiceover)
            if has_onscreen_person and re.match(r"^(?:[\u4e00-\u9fff]|<Subject\s+\d+>\s*[\u4e00-\u9fff])", before_sent):
                warnings.append(
                    f"[Shot {shot_num}] 画内露脸画外音存在中英半句硬拼（中文主语直拼 `says in an off-screen voiceover`）；建议该控制句独立写成完整 H3 原生英文句（如 `An/The off-screen ... (S1), using the voice timbre referenced from <Audio 1> ..., says in an off-screen voiceover:`）。"
                )
            # 2. Check bound <Audio N> presence / mismatch for this speaker
            sid_hits = re.findall(r"\((S\d+)\)", before_sent)
            if sid_hits:
                cur_sid = sid_hits[-1]
                expected_audio = speaker_audio_map.get(cur_sid)
                cited_audios = re.findall(r"<Audio\s+\d+>", before_sent)
                if expected_audio and expected_audio not in cited_audios:
                    if cited_audios:
                        warnings.append(
                            f"[Shot {shot_num}] 画外发声人 ({cur_sid}) 绑定了 {expected_audio}，但本句引用了 {', '.join(cited_audios)}，请核对音色归属。"
                        )
                    else:
                        warnings.append(
                            f"[Shot {shot_num}] 画外发声人 ({cur_sid}) 已绑定 {expected_audio}，但本句未显式引用 {expected_audio}（建议写 `using the voice timbre referenced from {expected_audio}`）。"
                        )

            end_d = shot_raw.find("</d>", m.end())
            if end_d == -1:
                errors.append(
                    f"[Shot {shot_num}] 发现 `says in an off-screen voiceover`，但同镜内缺少成对的 `</d>` 结束标签。"
                )
                continue
            after_window = shot_raw[end_d + 4 : end_d + 240]
            if not closed_lip_re.search(after_window):
                if has_onscreen_person:
                    errors.append(
                        f"[Shot {shot_num}] 发现 `says in an off-screen voiceover`，且本镜存在画内人物，但 `</d>` 紧随其后未见画内听者闭唇/安静状态描写（防止串口型）。"
                    )
                elif not hands_only_no_face:
                    warnings.append(
                        f"[Shot {shot_num}] 发现 `says in an off-screen voiceover`（判断为无人空镜/画外过场）；若本镜实际可见人物口部，请在 `</d>` 后补写闭唇防串口型。"
                    )
            elif has_onscreen_person:
                tight_after = shot_raw[end_d + 4 : end_d + 120]
                if not re.search(
                    r"^\s*,?\s*while\b[^。；\n]{0,60}\blips\s+(?:remain|stay|are)\s+(?:completely\s+|naturally\s+|firmly\s+)?closed\b",
                    tight_after,
                    flags=re.IGNORECASE,
                ):
                    warnings.append(
                        f"[Shot {shot_num}] 画内有人物面部时建议在 `</d>` 后不加句号紧贴官方闭唇控制短语 `while <Subject N>'s lips remain completely closed.`，可显著降低画外音串口型概率。"
                    )
                if re.search(r"绝不开口(?:说话|发声)", after_window[:160]):
                    warnings.append(
                        f"[Shot {shot_num}] 画外音闭唇控制周边检测到中文强否定词「绝不开口说话/发声」，易向编码器反向注入开口倾向；建议删除强否定词，改用原生英文 `while <Subject N>'s lips remain completely closed.` 配正向中文「保持双唇轻合、下颌放松」。"
                    )

        # In Chinese-body prompts, flag English sentence fragments mixed into ON-SCREEN speaking lines (only off-screen voiceover uses native English)
        cjk_count = len(re.findall(r"[\u4e00-\u9fff]", shot_prose))
        if cjk_count >= 30:
            has_onscreen_en_speech = False
            for dm in re.finditer(r"<d>.*?</d>", shot_raw, flags=re.DOTALL):
                prev_chunk = shot_raw[max(0, dm.start() - 180) : dm.start()]
                prev_sent = re.split(r"[。；！？\n]", prev_chunk)[-1]
                if re.search(r"off-screen\s+voice-?over", prev_sent, flags=re.IGNORECASE):
                    continue
                if re.search(
                    r"<Subject\s+\d+>\s*\(S\d+\)[^。；\n]{0,140}\b(?:says|speaks|asks|whispers|replies|adds)\b",
                    prev_sent,
                    flags=re.IGNORECASE,
                ):
                    has_onscreen_en_speech = True
                    break
                after_chunk = shot_raw[dm.end() : dm.end() + 90]
                if re.match(
                    r"\s*(?:She|He|They)\s+[^。；\n]{0,40}\b(?:closes?|keeps?|settles?)\b[^。；\n]{0,30}\blips\b",
                    after_chunk,
                    flags=re.IGNORECASE,
                ):
                    has_onscreen_en_speech = True
                    break
            if has_onscreen_en_speech:
                warnings.append(
                    f"[Shot {shot_num}] 中文正文模式下检测到画内角色开口混拼英文发声/闭唇短句（如 `says ...` / `She closes her lips...`）；建议画内开口全程改用干净中文（如 `<Subject N> (S1) 用 <Audio 1> 的音色，低声平稳说：<d>...</d> 说完自然闭唇`），仅画内露脸画外音保留完整英文闭唇整句。"
                )
    return errors, warnings


def check_reverse_shot_screen_side(timeline_text: str) -> List[str]:
    """Warn when body-relative left/right cues (EN or ZH) appear without explicit screen-side grounding inside the SAME shot."""
    warnings: List[str] = []
    body_side_re = re.compile(
        r"\b(?:to|on|beside|by|at)\s+(?:(?:his|her|their)\b|<Subject\s+\d+>['’]s)\s+(?:left|right)(?:\s+(?:side|hand|elbow|shoulder))?\b|"
        r"(?:他|她|其|<Subject\s+\d+>)(?:自身|自己)?(?:的)?(?:左手边|右手边|左侧|右侧)",
        flags=re.IGNORECASE,
    )
    screen_side_re = re.compile(
        r"\b(?:screen[- ]?(?:left|right)|(?:left|right)\s+(?:side|edge|foreground|background|half|third)\s+of\s+the\s+frame|from\s+(?:screen[- ]?)?left\s+to\s+(?:screen[- ]?)?right)\b|"
        r"画面(?:最)?(?:左|右)(?:侧|边|前景|后景|半|缘|下方|上方)?|画(?:左|右)|(?:由|从)左(?:至|到)右",
        flags=re.IGNORECASE,
    )
    shots = split_timeline_shots(timeline_text)
    shot_slices = [(sn, strip_dialogue_tags(timeline_text[s:e])) for sn, _, s, e in shots] if shots else [(1, strip_dialogue_tags(timeline_text))]
    for shot_num, clean_shot in shot_slices:
        for m in body_side_re.finditer(clean_shot):
            start = max(0, m.start() - 120)
            end = min(len(clean_shot), m.end() + 140)
            window = clean_shot[start:end]
            if not screen_side_re.search(window):
                warnings.append(
                    f"[Shot {shot_num}] 发现人物自身左右表述 `{m.group(0)}`，但同镜附近未见显式画面侧锚定（如 `画面左侧` / `screen-left`）；若为反打/正面机位请补写画面左右，防止人物或道具镜像翻转。"
                )
    return warnings


def check_cross_shot_axis_and_anatomy(timeline_text: str) -> List[str]:
    """Warn on unmotivated cross-shot screen-direction flips (180-deg axis break) or lateral-pass torso/arm/head-turn contradictions."""
    warnings: List[str] = []
    shots = split_timeline_shots(timeline_text)
    if not shots:
        return warnings

    shot_slices = [(sn, strip_dialogue_tags(timeline_text[s:e])) for sn, _, s, e in shots]

    loco_left_patterns = [
        re.compile(
            r"(?:朝|向|往)画(?:面)?(?:最)?左(?:侧|边|方|前方)?[^，。；\n]{0,16}?(?:迈步|迈进|行走|走来|走去|走向|走动|步行|前行|前进|缓行|快走|走|奔跑|快跑|跑来|跑去|跑向|奔来|奔去|奔向|冲刺|错开|穿行|移动)"
        ),
        re.compile(
            r"从画(?:面)?(?:最)?右(?:侧|边)?[^，。；\n]{0,16}?(?:走向|跑向|奔向|迈向|移向|穿向|走至|跑至|横穿向|朝|向|往)画(?:面)?(?:最)?左"
        ),
        re.compile(
            r"\b(?:walks?|walking|runs?|running|moves?|moving|steps?|stepping|strides?|striding)\b[^.,;\n]{0,30}\b(?:(?:toward|to)\s+(?:the\s+)?(?:screen[- ]?)?left|from\s+(?:screen[- ]?)?right\s+to\s+(?:screen[- ]?)?left)\b",
            flags=re.IGNORECASE,
        ),
    ]
    loco_right_patterns = [
        re.compile(
            r"(?:朝|向|往)画(?:面)?(?:最)?右(?:侧|边|方|前方)?[^，。；\n]{0,16}?(?:迈步|迈进|行走|走来|走去|走向|走动|步行|前行|前进|缓行|快走|走|奔跑|快跑|跑来|跑去|跑向|奔来|奔去|奔向|冲刺|错开|穿行|移动)"
        ),
        re.compile(
            r"从画(?:面)?(?:最)?左(?:侧|边)?[^，。；\n]{0,16}?(?:走向|跑向|奔向|迈向|移向|穿向|走至|跑至|横穿向|朝|向|往)画(?:面)?(?:最)?右"
        ),
        re.compile(
            r"\b(?:walks?|walking|runs?|running|moves?|moving|steps?|stepping|strides?|striding)\b[^.,;\n]{0,30}\b(?:(?:toward|to)\s+(?:the\s+)?(?:screen[- ]?)?right|from\s+(?:screen[- ]?)?left\s+to\s+(?:screen[- ]?)?right)\b",
            flags=re.IGNORECASE,
        ),
    ]
    exempt_axis_cue_re = re.compile(
        r"转身|折返|掉头|调头|绕过|绕行|过轴|越轴|弧线环绕|环绕|反打|左右互换|对调|转弯|拐弯|回头走|反向走|回冲|180度|"
        r"\b(?:turns?\s+around|reverses?\s+direction|crosses?\s+the\s+axis|axis\s+shift|reverse\s+shot|orbit)\b",
        flags=re.IGNORECASE,
    )
    subj_re = re.compile(r"<Subject\s+\d+>")

    last_travel: Dict[str, Tuple[int, str, int]] = {}
    shot_has_exempt = [bool(exempt_axis_cue_re.search(txt)) for _, txt in shot_slices]

    for idx, (shot_num, clean_shot) in enumerate(shot_slices):
        subj_dirs: Dict[str, set[str]] = {}
        clauses = re.split(r"[。！？\n；;]+", clean_shot)
        for clause in clauses:
            if not clause.strip():
                continue
            subjs_in_clause = list(subj_re.finditer(clause))
            if not subjs_in_clause:
                continue
            for direction, patterns in (("left", loco_left_patterns), ("right", loco_right_patterns)):
                for pat in patterns:
                    for m in pat.finditer(clause):
                        prefix = clause[max(0, m.start() - 12):m.start()]
                        if re.search(r"镜头|摄影机|画幅|机位|光束|暖光|阳光|光芒|光线|薄雾|浓雾", prefix):
                            continue
                        chosen_subj = None
                        for sm in reversed(subjs_in_clause):
                            if sm.end() <= m.start():
                                chosen_subj = sm.group(0)
                                break
                        if chosen_subj is None:
                            for sm in subjs_in_clause:
                                if sm.start() >= m.end() and (sm.start() - m.end()) <= 35:
                                    chosen_subj = sm.group(0)
                                    break
                        if chosen_subj:
                            subj_dirs.setdefault(chosen_subj, set()).add(direction)

        for subj, dirs in subj_dirs.items():
            if len(dirs) != 1:
                continue
            cur_dir = next(iter(dirs))
            if subj in last_travel:
                prev_sn, prev_dir, prev_idx = last_travel[subj]
                if prev_dir != cur_dir:
                    has_exempt = any(shot_has_exempt[j] for j in range(prev_idx, idx + 1))
                    if not has_exempt:
                        prev_cn = "画面左侧(←)" if prev_dir == "left" else "画面右侧(→)"
                        cur_cn = "画面左侧(←)" if cur_dir == "left" else "画面右侧(→)"
                        warnings.append(
                            f"[Shot {prev_sn} -> Shot {shot_num}] 检测到 {subj} 跨镜屏幕行进方向突变（[Shot {prev_sn}] 朝{prev_cn} → [Shot {shot_num}] 朝{cur_cn}），且期间未见转身/拐弯/合法过轴说明；请核对 180° 轴线、视线与受光侧是否穿轴（参见镜头语言.md 与常见问题 08）。"
                        )
            last_travel[subj] = (shot_num, cur_dir, idx)

        for clause in clauses:
            if not clause.strip():
                continue
            if re.search(r"(?:躯干|胸口)[^，。；\n]{0,16}?(?:面向|朝向)画面左前", clause):
                if re.search(r"向右下(?:方)?[^，。；\n]{0,16}?(?:伸出|垂伸|伸)[^，。；\n]{0,10}?(?:右手|右臂)", clause) or re.search(
                    r"(?:右手|右臂)[^，。；\n]{0,16}?向右下", clause
                ):
                    warnings.append(
                        f"[Shot {shot_num}] 疑似侧身擦肩解剖矛盾：躯干/胸口面向画面左前方时，靠画面中央向右下斜伸的应为「左手/左臂」，而非「右手/右臂」（请查镜头语言.md 侧身擦肩解剖映射表）。"
                    )
                if re.search(r"沿(?:着)?(?:自己)?(?:的)?左肩[^，。；\n]{0,20}?(?:转向|扭向|扭转(?:向|至)?|回望)画(?:面)?左", clause) or re.search(
                    r"沿(?:着)?(?:自己)?(?:的)?右肩[^，。；\n]{0,20}?(?:转向|扭向|扭转(?:向|至)?|回望)画(?:面)?右", clause
                ):
                    warnings.append(
                        f"[Shot {shot_num}] 疑似侧身回头方向矛盾：躯干面向画面左前方时，回头望向画右人物应为「沿左肩转向画面右侧」（请查镜头语言.md 侧身擦肩解剖映射表）。"
                    )
            if re.search(r"(?:躯干|胸口)[^，。；\n]{0,16}?(?:面向|朝向)画面右前", clause):
                if re.search(r"向左下(?:方)?[^，。；\n]{0,16}?(?:伸出|垂伸|伸)[^，。；\n]{0,10}?(?:左手|左臂)", clause) or re.search(
                    r"(?:左手|左臂)[^，。；\n]{0,16}?向左下", clause
                ):
                    warnings.append(
                        f"[Shot {shot_num}] 疑似侧身擦肩解剖矛盾：躯干/胸口面向画面右前方时，靠画面中央向左下斜伸的应为「右手/右臂」，而非「左手/左臂」（请查镜头语言.md 侧身擦肩解剖映射表）。"
                    )
                if re.search(r"沿(?:着)?(?:自己)?(?:的)?右肩[^，。；\n]{0,20}?(?:转向|扭向|扭转(?:向|至)?|回望)画(?:面)?右", clause) or re.search(
                    r"沿(?:着)?(?:自己)?(?:的)?左肩[^，。；\n]{0,20}?(?:转向|扭向|扭转(?:向|至)?|回望)画(?:面)?左", clause
                ):
                    warnings.append(
                        f"[Shot {shot_num}] 疑似侧身回头方向矛盾：躯干面向画面右前方时，回头望向画左人物应为「沿右肩转向画面左侧」（请查镜头语言.md 侧身擦肩解剖映射表）。"
                    )

    return warnings


def check_placeholders_and_shorthand(body: str) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []

    prose_body = strip_dialogue_tags(body)
    raw_placeholders = re.findall(r"@(?:图片|音频|视频)\d+", prose_body)
    if raw_placeholders:
        errors.append(
            f"正式提示词正文残留未转换的交接标签：{', '.join(sorted(set(raw_placeholders)))}。"
        )
    shorthand_patterns = [
        (r"承接上[一]?[组镜段]|继续刚才|同前[一]?[组镜]|上一组|上一镜", "疑似中文跨组继承简写"),
        (
            r"\b(?:from the previous (?:shot|clip|group|beat)|continuing from (?:the )?(?:last|previous)|same as (?:the )?previous (?:clip|group|beat))\b",
            "疑似英文跨组继承简写",
        ),
        (r"让观众感到|为了突出|为了表现|表达[她他其]内心|象征着|暗示心理|营造紧张感|充满压迫感|电影级氛围", "疑似导演意图/抽象解释语"),
        (
            r"\b(?:making the audience feel|to make the viewer feel|symbolizing|conveying (?:her|his|their) inner|cinematic masterpiece|epic atmosphere|visually stunning)\b",
            "疑似英文抽象解释语或空泛修饰词",
        ),
        (
            r"\b(?:emotionally|dramatically|angrily|sadly|happily|passionately|desperately|anxiously|nervously|furiously|bitterly|coldly|sarcastically|heartbreakingly|heartbrokenly|poignantly|melancholically|tragically|intensely|uncontrollably|overwhelmed with emotion|face contorting)\b",
            "检测到抽象情绪副词或易崩脸词（请改写为具体可见微表演行为或可听声学节奏，参见 references/导演创作方法论.md）",
        ),
        (
            r"(?:愤怒地|悲伤地|激动地|痛苦地|焦急地|深情地|崩溃地|委屈地|冷冷地|嘲讽地|紧张地|慌张地|绝望地|情绪化地|戏剧性地|心虚地|伤心地|无奈地)",
            "检测到中文抽象情绪副词（请改写为具体可见行为或声学状态）",
        ),
        (
            r"(?:表情|神情|神色|面色|一脸|满脸|面露)(?:痛苦|悲伤|伤心|委屈|绝望|复杂|茫然|愤怒|惊恐|崩溃|焦急|无奈|难过)",
            "检测到静态情绪贴图词（易导致面部僵成静态表情包，请改写为眼部聚散/眨眼、呼吸节奏与眉/颌/唇松紧变化方向动词，参见 references/导演创作方法论.md）",
        ),
        (
            r"(?:(?<![A-Za-z0-9])(?:Q(?:0[1-9]|1[0-7])|E(?:0[1-9]|1[0-5])|S(?:0[1-9]|1[0-5])|M(?:0[1-9]|[12][0-9])|C[1-5]-(?:0[1-9]|1[0-6])|CAM-[A-Z0-9-]+|L[123])(?![A-Za-z0-9])|[AB]\s*侧|[AB]\s*类雷区|白名单|黄金位[①②③123]|摄影机位于[^。；\n]{0,24}高度在|\[?(?:同时刻同场景延续|同场景隐含跳秒|同场景明确跳时|跨场景硬切转场|闪回平行|闪回梦境|平行剪辑)\]?|演员视角|观众视角|潜台词|T[123]\s*(?:过场|交锋|核心戏眼|戏眼)|第一层[·•:：]?导演动机|导演动机|知情单向锁|客观对应物|镜头语言体检条|零人声隔离带|\b(?:Clean\s+Single|Short-Siding)\b)",
            "检测到内部工程标记或案头术语泄入正文（参见常见问题 10，应仅保留可见可听白描）",
        ),
        (
            r"(?:居中对称|三分法|引导线|对角线|框架式|留白|前景遮挡|层次纵深|低机位仰拍|高机位俯拍|过肩镜头|双人平衡|单人特写|环境人像|运动跟拍|负空间极简|压迫边角|镜面分裂|窄缝窥视|遮半失衡|倒影主叙|色块对撞|影子先行|玻璃阻隔|环形包围|贴地掠行|失焦情绪|局部肢体|群像割裂|曲面扭转|逆光剪影群|顶部压顶|门轴偏置|回望断点|夹层观察|余光联结|临界跨步|光缝塑形|末端守望|斜面静置|反向通道人像|双层窗景|侧坐失衡|近远对峙|群体裂口|轮廓贴边|远近同框异步|暗场聚点|弧线包抄|断层跃迁|交叉火线|甩尾切入|坠物压境|双轴冲撞|掩体探身|旋身反制|爆点后撤|窄巷夹击|临空摆荡|回身格挡|烟幕突穿|碎面追影|错位扑袭|尾迹疾撤|消失点压缩|侧翼失重|逆向视差|双窗对位|中轴破缺|顶光孤岛|曲廊回勾|前后景失焦反转|低饱和静爆|遮挡递进|斜雨切片|冷暖断层|远端微主体|纵深回望|多点视线牵引|边缘悬停)构图|(?:门轴偏置|侧坐失衡|遮半失衡|压迫边角|镜面分裂|倒影主叙|群像割裂|顶部压顶|回望断点|夹层观察|余光联结|临界跨步|光缝塑形|末端守望|斜面静置|反向通道人像|双层窗景|近远对峙|群体裂口|轮廓贴边|远近同框异步|暗场聚点|消失点压缩|侧翼失重|逆向视差|双窗对位|中轴破缺|顶光孤岛|曲廊回勾|前后景失焦反转|低饱和静爆|遮挡递进|斜雨切片|冷暖断层|远端微主体|纵深回望|多点视线牵引|边缘悬停|弧线包抄|断层跃迁|交叉火线|甩尾切入|坠物压境|双轴冲撞|掩体探身|旋身反制|爆点后撤|窄巷夹击|临空摆荡|回身格挡|烟幕突穿|碎面追影|错位扑袭|尾迹疾撤)",
            "检测到构图名称标签泄入正文（请将构图名 100% 转译为前/中/远景、人物落位、贴靠地标、遮挡与明暗分界的可见白描，参见 references/导演创作方法论.md）",
        ),
        (
            r"(?:摄影师|摄像师|拍摄者|三脚架|稳定器|无人机|摇臂机|\b(?:cameraman|camera\s+operator|tripod|gimbal|drone|camera\s+crew)\b)",
            "检测到幕后人员或拍摄器材实体词（易被画入画面或玻璃倒影，建议改写为画幅/观察高度/取景变化，且勿用否定清单排除，参见常见问题 10）",
        ),
        (
            r"(?:(?:茶几|沙发|桌子|小桌|餐桌|门|窗|椅|床|岛台|楼梯|扶手|房间|客厅|厨房|灶台|机位|镜头)[^，,。；\n]{0,4}(?:东侧|南侧|西侧|北侧|正东|正南|正西|正北|东北角|东南角|西北角|西南角)|(?:朝|向|位于)(?:正东|正南|正西|正北|东侧|南侧|西侧|北侧))",
            "检测到抽象东南西北方位词（视频模型无法识别罗盘方向，请改写为底图肉眼可见的唯一相邻地标 + 画面区域，参见常见问题 15）",
        ),
        (
            r"\bno\s+(?:motion\s+)?blur\b",
            "检测到 `no blur`（快速运动或运镜下建议改为自然 180° 快门运动节奏 + 落幅停稳清晰，避免卡顿频闪）",
        ),
    ]
    for pat, label in shorthand_patterns:
        hits = re.findall(pat, prose_body, flags=re.IGNORECASE)
        if hits:
            warnings.append(
                f"{label}：{', '.join(sorted(set(hits)))}（请确认已改为当前画面直接可见/可听状态）。"
            )

    # Warn when all non-tail narrative cuts default to mechanical hard cuts with zero creative camera moves
    shot_chunks = re.split(r"(?m)(?=^\[Shot\s+\d+\])", prose_body)
    narrative_shots = [
        c for c in shot_chunks
        if re.match(r"^\[Shot\s+\d+\]", c.strip()) and not TAIL_KW_RE.search(c)
    ]
    # Check same-shot contradiction: declaring both pure static locked camera AND active camera movement without transition
    static_cam_re = re.compile(r"固定机位|机位完全静止|全程定机|全程固定机位|\bstatic\s+locked\s+camera\b", flags=re.IGNORECASE)
    active_cam_move_re = re.compile(
        r"(?:镜头|机位)[^。；\n]{0,14}(?:前推|缓推|急推|后拉|横移|横摇|环绕|短弧|半弧|甩镜|甩摇|上摇|下摇|仰摇|俯摇|跟拍|背跟|退跟|蟹行|斜切|缓升|缓降)",
    )
    cam_phase_re = re.compile(r"随后|停稳|定格|后固定|先固定|固定[^。；\n]{0,12}(?:后|再)|稳停后")
    for c in narrative_shots:
        sm = re.match(r"^\[Shot\s+(\d+)\]", c.strip())
        if sm and static_cam_re.search(c) and active_cam_move_re.search(c) and not cam_phase_re.search(c):
            warnings.append(
                f"[Shot {sm.group(1)}] 同镜内同时出现「固定机位/全程静止」与主动运镜描写且未标明分段过渡（如先推后稳停），易导致机位抽搐冲突。"
            )

    return errors, warnings


def extract_group_block(input_text: str, group: Optional[str]) -> Tuple[str, bool, bool]:
    """Extract the exact single-group card section for `group`.

    Fixes range-heading swallow bugs (e.g. `## 3. 生成组精简卡片（01A–01D）`) and distinguishes
    `02G` vs `02G2` vs `02G-0`. Preserves child subheadings inside the matched card.
    Returns (scope_text, found, has_duplicates).
    """
    from group_story import execution_only
    input_text = execution_only(input_text)
    if not group:
        return input_text, True, False
    lines = input_text.splitlines(keepends=True)
    in_fence = False
    heading_re = re.compile(r"^(#{1,5})\s+(.*)$")
    # Match exact group token not adjoining alphanumeric/_/- AND not part of a range (`01A–01D`, `01A~01D`, `01A至01D`, `01A-01D`)
    tok_pat = re.compile(
        r"(?<![A-Za-z0-9_\-–—~至])"
        + re.escape(group)
        + r"(?![A-Za-z0-9_–—~至]|-(?=\d{2}[A-Za-z])|-(?=\d))"
    )
    card_hint_re = re.compile(r"生成组|补拍组|过渡组|桥接组|卡片|^\s*" + re.escape(group) + r"(?:\b|[\s（(:：|｜\-])")
    range_heading_re = re.compile(r"\d{2}[A-Za-z0-9-]*\s*[–—~至]\s*\d{2}[A-Za-z0-9-]*")

    candidates: List[Tuple[int, int, int]] = []  # (priority, line_idx, heading_level)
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
        if not tok_pat.search(title):
            continue
        # Never match a parent range heading like `## 3. 生成组精简卡片（01A–01D）`
        if range_heading_re.search(title):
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
        errors.append(
            f"输入文件 `{input_path}` 中存在多个同名生成组 `{group}` 的标题区块，请合并或明确区分编号（如 `{group}2` / `{group}-0`）。"
        )

    shots_by_num = {sn: timeline_text[s:e] for sn, _, s, e in split_timeline_shots(timeline_text)}
    if group:
        errors.extend(check_card_dialogue(scope, shots_by_num))

    for m in re.finditer(r"(`{3,})[^\n]*\n(.*?)\1", scope, flags=re.DOTALL):
        raw = m.group(2)
        before_ctx = scope[max(0, m.start() - 160) : m.start()]
        lines = [ln.strip() for ln in raw.strip().splitlines() if ln.strip()]
        if not lines:
            continue
        is_fixed_block = re.search(r"(?:成稿|画外报幕)固定台词块", before_ctx + "\n" + lines[0])
        if not is_fixed_block:
            continue
        content_lines = [ln for ln in lines if not ln.startswith("#")]
        expected = " ".join(content_lines).strip()
        if not expected or "<Speaker Description>" in expected or "原台词第一句" in expected:
            continue
        if re.search(r"<(?:role/gender|On-screen Listener|sound source[^>]*)>", expected):
            errors.append(
                f"输入文档 `{input_path}` 的成稿固定台词块仍残留未填占位符，请先补全具体角色与声源后再校验。"
            )
            continue
        normalized_expected = re.sub(r"\s+", " ", expected)

        # If a specific [Shot N] was declared right before the fixed block, take the closest (last) match
        shot_matches = re.findall(r"\[Shot\s+(\d+)\]", before_ctx)
        if shot_matches:
            target_sn = int(shot_matches[-1])
            shot_text = shots_by_num.get(target_sn, "")
            if not shot_text:
                errors.append(
                    f"输入文档指定成稿固定台词块落在 `[Shot {target_sn}]`，但时间轴正文中未找到该镜头。"
                )
            elif normalized_expected not in re.sub(r"\s+", " ", shot_text):
                errors.append(
                    f"输入文档中声明的成稿固定台词块未在指定的 `[Shot {target_sn}]` 中原样出现：`{normalized_expected[:100]}...`"
                )
        else:
            if normalized_expected not in re.sub(r"\s+", " ", timeline_text):
                errors.append(
                    f"输入文档中声明的成稿固定台词块未在时间轴正文原样出现：`{normalized_expected[:100]}...`"
                )
    return errors


def discover_assets_file(prompt_md: Path, assets_path: Optional[Path]) -> Optional[Path]:
    """Resolve explicit --assets or auto-discover docs/资产信息.md (fallback docs/资产信息点.md)."""
    if assets_path is not None:
        return assets_path
    docs_dir = prompt_md.parent.parent / "docs"
    for name in ("资产信息.md", "资产信息点.md"):
        cand = docs_dir / name
        if cand.exists():
            return cand
    return None


def select_asset_description(row: str, name: str, fixed: str) -> Optional[Tuple[str, str]]:
    """按本行的持有人或原文摘录选款。空描述表示款式待核，None 表示无关。"""
    label = row.split("—", 1)[0].strip()
    bullet = re.match(r"[-*]\s*(?:无图|无参考图)\s*[：:]\s*(.+)", label)
    display = bullet.group(1).strip() if bullet else name
    parts = [p.strip() for p in re.split(r"[；;]", fixed) if p.strip()]
    # 形如「通用描述：甲为白色裸机；乙为浅米色硅胶壳手机」。
    variants = []
    for part in parts:
        match = re.fullmatch(r"(?:.*[：:])?([^，,：:；;]+?)为(.+)", part)
        if match:
            variants.append(match.groups())
    if name in label and len(variants) == len(parts) > 1:
        choices = [(owner, desc) for owner, desc in variants if owner in label]
        if not choices:
            choices = [(owner, desc) for owner, desc in variants if desc in row]
        if not choices:
            return display, ""
        return "、".join(owner + name for owner, _ in choices), "；".join(desc for _, desc in choices)

    # 合并登记的道具可在卡中分列并另起简称，只对照有原文依据的部分。
    selected = [part for part in parts if part in row]
    if selected:
        return display, "；".join(selected)
    if name in label:
        return display, fixed
    return None


def check_text_asset_descriptions(
    body: str,
    assets_path: Optional[Path],
    input_path: Optional[Path],
    group: Optional[str],
    prompt_md: Optional[Path] = None,
) -> List[str]:
    """Warn if text-only asset descriptions declared in the group's input or assets doc are missing clauses."""
    warnings: List[str] = []
    eff_assets = discover_assets_file(prompt_md, assets_path) if prompt_md else assets_path
    if not eff_assets:
        return warnings
    if not eff_assets.exists():
        warnings.append(f"指定的资产信息文件不存在：{eff_assets}")
        return warnings

    assets_text = eff_assets.read_text(encoding="utf-8")
    asset_fixed_rows = re.findall(
        r"(?m)^\|\s*([^|\n]+?)\s*\|\s*资产的固定描述\s*[：:]\s*([^|\n]+?)\s*\|$",
        assets_text,
    )

    if input_path and input_path.exists():
        scope, found, _ = extract_group_block(input_path.read_text(encoding="utf-8"), group)
        if not found:
            return warnings
        table_rows = re.findall(
            r"(?m)^\|[^\n]*(?:文字造型|文字设定|文字描述|无图|资产的固定描述)[^\n]*\|$",
            scope,
        )
        bullet_rows = re.findall(
            r"(?m)^\s*[-*]\s*`?(?:无图|无参考图)\s*[：:][^\n]+$",
            scope,
        )
        rows = table_rows + bullet_rows
        if rows:
            missing_clauses: List[str] = []
            norm_body = re.sub(r"\s+", "", body)
            for row in rows:
                matched = False
                for raw_name, fixed_desc in asset_fixed_rows:
                    short_name = re.sub(r"^(?:人物|场景|道具|音色)[^：:]*[：:]", "", raw_name)
                    short_name = re.sub(r"[（(].*?[）)]", "", short_name).strip()
                    if not short_name:
                        continue
                    selection = select_asset_description(row.replace("`", ""), short_name, fixed_desc)
                    if selection is None:
                        continue
                    matched = True
                    label, description = selection
                    if not description:
                        warnings.append(f"无图资产「{label}」有多款，请在本组素材表标明持有人或摘录对应款式。")
                        continue
                    raw_clauses = [c.strip() for c in re.split(r"[，,；;。、]+", description)]
                    clauses = []
                    for c in raw_clauses:
                        c_clean = re.sub(
                            r"^(?:(?:以及|并且|还有|同时|另配|另有)|(?:并|和|与|及)(?=[一二三四五六七八九十两几半]|\d))+",
                            "",
                            c,
                        ).strip()
                        if len(c_clean) >= 4:
                            clauses.append(c_clean)
                    absent = [c for c in clauses if re.sub(r"\s+", "", c) not in norm_body]
                    if absent:
                        # 长描述只报资产名，避免把整套服饰或箱内清单当作补写任务。
                        hint = f"（{absent[0]}）" if len(absent) == 1 and len(absent[0]) <= 20 else ""
                        missing_clauses.append(label + hint)
                if not matched:
                    warnings.append(f"本组无图条目「{row.strip()[:40]}」未匹配到 `{eff_assets.name}`，请核对可见特征与固定限制。")
            if missing_clauses:
                warnings.append(
                    f"无图资产原文未逐字命中：{'、'.join(dict.fromkeys(missing_clauses))}。"
                    "请核对本组可见特征、持有人、颜色和款式。已准确简写的内容无需展开，画外细节无需补写。"
                )
        elif asset_fixed_rows:
            # Cross-check if any fixed-description asset name from 资产信息.md appears in this group's scope
            matched_names = []
            for raw_name, _ in asset_fixed_rows:
                short_name = re.sub(r"^(?:人物|场景|道具|音色)[^：:]*[：:]", "", raw_name)
                short_name = re.sub(r"[（(].*?[）)]", "", short_name).strip()
                if short_name and len(short_name) >= 2 and short_name in scope:
                    matched_names.append(short_name)
            if matched_names:
                warnings.append(
                    f"本组输入提及无图固定描述资产（{', '.join(matched_names)}），但素材表未见 `无图：` 标注；请按 `{eff_assets.name}` 核对本组款式及画内可见特征。"
                )
    return warnings


def check_spatial_and_clone_risks(
    timeline_text: str,
    body: str,
    input_path: Optional[Path],
    group: Optional[str],
) -> List[str]:
    """Warn on high-risk spatial/clone triggers: moving fixed ref furniture, dual-view same-subject in one shot, and vacating a seat without declaring it empty."""
    warnings: List[str] = []

    # 1. Fixed furniture relocation wording in prompt or input card (exclude movable handheld props, "两把", and "从灶台移到")
    furniture_move_re = re.compile(
        r"(?:(?<![一二两三四五六七八九十几多])把[^，,。；\n]{0,16}(?:椅|桌|沙发|床|门|窗|灶台|岛台|冰箱|橱柜)[^，,。；\n]{0,12}(?:移到|挪到|移至|搬到|改到|改为[^，,。；\n]{0,6}侧)|(?<!从)(?:椅|桌|沙发|床|门|窗|灶台|岛台|冰箱|橱柜)[^，,。；\n]{0,12}(?:被|强行)?(?:移到|挪到|移至|搬到|改到))"
    )
    prose_body = strip_dialogue_tags(body)
    body_hits = furniture_move_re.findall(prose_body)
    if body_hits:
        warnings.append(
            f"提示词疑似强改场景底图固定家具位置（`{body_hits[0][:40]}`）；Ref2VA 会优先锁死底图家具布局，请顺着底图已有座次排位或先改底图（参见常见问题 15）。"
        )
    elif input_path and input_path.exists():
        input_text = input_path.read_text(encoding="utf-8")
        # Split strictly before the group-cards section regardless of heading level (`## 3.` / `### 二、`)
        m_cards = re.search(r"(?m)^#{2,4}\s*(?:[二三23][、.\s]|生成组)", input_text)
        header_part = input_text[: m_cards.start()] if m_cards else ""
        group_scope, _, _ = extract_group_block(input_text, group)
        scope = header_part + "\n" + group_scope
        in_hits = furniture_move_re.findall(scope)
        if in_hits:
            warnings.append(
                f"接戏卡/分镜输入存在强改场景底图家具位置的描述（`{in_hits[0][:40]}`）；请核对底图真实座次，避免图文冲突导致跨组换座或复制人（参见常见问题 15）。"
            )

    # 1.5 Internal seat/spot codes (e.g. 椅1, 座位2) leaked into model-facing prompt body (avoid false-positive on "木椅一左一右")
    internal_seat_hits = re.findall(
        r"(?:椅|座位|点位|站位)[A-Za-z0-9]+|(?:椅|座位|点位|站位)[一二三四](?![左右前后排侧边旁张把个])",
        prose_body,
    )
    if internal_seat_hits:
        warnings.append(
            f"提示词正文残留内部座位/点位代号（{', '.join(sorted(set(internal_seat_hits)))}）；视频模型无法识别编号，请改写为底图可见的唯一相邻地标 + 画面区域（参见常见问题 15）。"
        )

    valid_shots = split_timeline_shots(timeline_text)

    fg_back_re = re.compile(
        r"(<Subject\s+\d+>)[^。；\n]{0,24}(?:背影|肩背|左肩|右肩)[^。；\n]{0,16}前景"
    )
    gaze_re = re.compile(r"正脸|正面脸|视线|看向|盯着|眨眼|抬眼|看着|眼神")
    mirror_re = re.compile(r"镜面|镜中|镜内|化妆镜|倒影|\breflection\b|\bmirror\b", flags=re.IGNORECASE)
    leave_seat_re = re.compile(r"起身|站起|离开[^。；\n]{0,8}椅")
    chair_re = re.compile(r"椅|座位|座次")
    empty_seat_re = re.compile(r"空椅|空着|空位|无人|没人坐|不坐任何人")

    for shot_num, _, start, end in valid_shots:
        shot_text = strip_dialogue_tags(timeline_text[start:end])

        # 2. Same <Subject N> has both foreground back/shoulder AND visible face/gaze in the same shot (except mirror reflection)
        if not mirror_re.search(shot_text):
            fg_subjects = set(fg_back_re.findall(shot_text))
            for subj in sorted(fg_subjects):
                for sent in re.split(r"[。；\n]+", shot_text):
                    if subj in sent and gaze_re.search(sent):
                        # If it's the exact same clause as fg_back_re, check whether face/gaze also explicitly appears on subj
                        if not fg_back_re.search(sent) or re.search(rf"{re.escape(subj)}[^。；\n]{{0,30}}(?:正脸|视线|眨眼|抬眼)", sent):
                            warnings.append(
                                f"[Shot {shot_num}] 同一角色 {subj} 同时出现「前景背影/肩背」与「正面视线/正脸动作」，多视图角色卡极易被拆成正背两个复制人，请统一为单一视角（参见常见问题 15；镜面反射除外）。"
                            )
                            break

        # 3. Character leaves a seat in a shot mentioning chairs without declaring the vacated seat empty
        if leave_seat_re.search(shot_text) and chair_re.search(shot_text) and not empty_seat_re.search(shot_text):
            warnings.append(
                f"[Shot {shot_num}] 检测到角色起身离座且本镜涉及椅子，但未显式写明离座后原椅子为空椅（如「空椅/空着/不坐任何人」），易在空椅处衍生复制人，请补充正向约束（参见常见问题 15；若原椅在画外可忽略）。"
            )

    return warnings


def check_audio_roles(sections):
    """按 H3 Ref2VA 的音频用途核对声明，不套用图像保留标记。"""
    prefix = re.match(r"\s*\[([^\]]+)\]", sections.get("summary", ""))
    tasks = {t.strip().lower() for t in prefix[1].split("+")} if prefix else set()
    defs = sections.get("subject_definitions", "")
    retention = sections.get("retention_analysis", "")
    detail = sections.get("detailed_description", "")
    errors = []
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
    """Parse explicit inbound tail-frame switches (need_story, need_pano, raw_source) from a group card.

    Priority:
      1) New canonical `尾帧开关` sub-line (exact 4 modes)
      2) Legacy `首帧判定` line (only primary clause before conditional fallback `如决定/若...则...`)
    Returns (None, None, "") if not explicitly declared.
    """
    if not group_scope:
        return None, None, ""

    # 1. Canonical `入向尾帧开关` / `尾帧开关` line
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

    # 2. Legacy `首帧判定` line (avoid scanning free-form shot body)
    m_legacy = re.search(r"(?m)^[ \t>*-]*(?:\*\*|`)?首帧判定(?:\*\*|`)?[^\n:：]*[:：]\s*(.+)$", group_scope)
    if m_legacy:
        line = m_legacy.group(1).strip()
        primary = re.split(r"[；;。]?\s*(?:如决定|若[^，；。]{0,18}(?:则|改标|同截))", line, maxsplit=1)[0]
        if re.search(r"同机位续拍|必绑[^。\n]{0,30}_剧情尾帧", primary):
            need_pano = bool(re.search(r"_全景尾帧|全景尾帧", primary))
            return True, need_pano, primary
        if re.search(r"换机位|换景别|换场|不绑剧情尾帧|不用剧情尾帧", primary):
            need_pano = bool(re.search(r"仅绑[^。\n]{0,30}_全景尾帧|必绑[^。\n]{0,30}_全景尾帧|全景尾帧（weak_reference）", primary))
            return False, need_pano, primary

    return None, None, ""


def check_tail_cycle(primary, raw, sketches, mode, sections):
    errors = []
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
                r"keyframe\s+completion", sections.get("summary", ""), re.I):
            errors.append("白描续拍仅用一张 Ref2VA 结构图，不得同时锁原图或关键帧。")
        tag = "<" + sketches[0][0] + ">"
        rows = [line for line in sections.get("retention_analysis", "").splitlines() if tag in line]
        if len(rows) != 1 or "weak_reference" not in rows[0] or "fully_preserved" in rows[0]:
            errors.append("白描尾帧必须独立标为 weak_reference。")
        if any(tag in sections.get(k, "") for k in ("summary", "detailed_description")):
            errors.append("白描尾帧编号不可写入画面正文。")
    return errors


def check_fixed_templates(sections, duration, scope, story, pano, sketches):
    """仅校验 Ref2VA 协议文字与可确定的占位值，画面内容仍逐镜核对。"""
    errors = []
    defs = sections.get("subject_definitions", "")
    retention = sections.get("retention_analysis", "")
    detail = sections.get("detailed_description", "")
    summary = sections.get("summary", "").strip()
    shots = split_timeline_shots(detail)
    tail = detail[shots[-1][2]:].strip() if shots else ""
    declared = re.search(r"出向挂\s*3\s*秒(?:站位)?尾镜", scope)
    detected = is_staging_tail_shot(tail, True, duration, len(shots))
    prose = re.sub(r'<[^>]+>|\[.*?\]|".*?"', "", summary)
    if ((re.search(r"[a-zA-Z]{3,}", prose) and not re.search(r"[一-龥]", prose))
            or "spatial blocking reference" in tail or "supplies only composition" in defs
            or "previous high-angle blocking" in defs):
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
            lines[0].removesuffix(freeze) if lines else "")
        if not opening:
            errors.append("模板 1 固定开头不符。请按模板保留括号、标点、摄影参数并独立成行。")
        elif (int(opening[1]) != len(shots) or len(shots) < 2 or opening[3] not in defs
              or not 2.5 <= float(opening[4]) <= 4 or not (("俯角固定 60°" in lines[0] and opening[5] == "60") if photo else (20 <= float(opening[5]) <= 35))
              or duration != int(opening[2]) + 3):
            errors.append("模板 1 镜号、起始时间、底图标签、高度或俯角有误。")
        ending = re.search(
            r"所有台词已在 00:(\d{2}(?:\.\d{1,3})?) 前说完，本镜全程没有任何人声，所有人物闭嘴，嘴唇不动。"
            r"(\d+)\.0 至 (\d+)\.0 秒，画面、人物与道具全程静止，无新增动作，无台词。\Z", tail)
        if not ending:
            errors.append("模板 1 固定结尾缺失或改写，请保留闭唇、静止及无人声原句。")
        elif (int(ending[3]) != duration or int(ending[2]) + 3 != duration
              or float(ending[1]) > int(ending[2]) - (1.5 if "<d>" in detail else 0.5)):
            errors.append("模板 1 尾镜须占最后 3 秒，停声时间需留足静默。")
        rows = [line.strip() for line in lines[1:] if line.strip().startswith("<Subject ")]
        ids = [line.split(">")[0] for line in rows]
        if not photo and any("，胸口朝" in row and "，视线落在" in row for row in rows):
            errors.append("新版模板 1 缺少首帧即定格的固定声明。")
        if len(ids) != len(set(ids)):
            errors.append("模板 1 同一人物只能有一条站位行。")
        for line in rows:
            pattern = (r"<Subject [1-9]\d*>位于[^。]+，胸口朝[^。]+，面朝[^。]+，视线落在[^。]+，[^。]+，左手[^。]+，右手[^。]+。"
                       if photo else r"<Subject [1-9]\d*>位于[^。]+，面朝[^。]+，[^。]+。")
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

    def match_line(field, pattern, label):
        if len(re.findall("(?m)^" + pattern + "$", field)) != 1:
            errors.append(f"{label} 固定句不符，请核对《分镜与交接模板》及上传编号。")

    for name, _ in pano:
        tag = re.escape(f"<{name}>")
        match_line(defs, tag + r" 是上一段的高位站位参考图：.+，面朝.+。" + tag
                   + r" 仅作为站位参考，绝对不进入视频：任何镜头、任何一帧都不出现 " + tag
                   + r" 的画面、构图和机位，光影、色彩、色调和曝光都不借鉴，不沿用图中过重的反差和锐化，"
                   r"一律以本片描述和场景参考为准，(?:正戏机位和景别按各镜描述执行，不因站位图改成高位俯拍或大全景|本片正戏没有高位俯拍和大全景)，图中的.+都不出现。", "模板 2 站位声明")
        match_line(retention, tag + r": weak_reference - 仅取站位关系，绝对不进入视频，不取画面、构图、机位、距离、陈设、光影、色彩和色调。", "模板 2 保留项")
        if "自然的中等反差，无过度锐化" not in detail.partition("[Shot 1]")[0]:
            errors.append("模板 2 风格开头缺少“自然的中等反差，无过度锐化”。")
        if f"<{name}>" in summary or f"<{name}>" in detail:
            errors.append("模板 2 站位图不能进入概述或画面正文。")

    for name, _ in story:
        tag = re.escape(f"<{name}>")
        match_line(defs, tag + r" 是 \[Shot 1\] 在 00:00\.000 的首帧：.+，朝.+。.+；光从.+来。", "模板 2B 首帧声明")
        match_line(defs, tag + r" 只提供构图和状态。人物的面部、皮肤、发丝和服装质感一律以 .+ 的人物参考图为准，不沿用 "
                   + tag + r" 的模糊和压缩质感。", "模板 2B 质感隔离")
        if not re.match(r"\[keyframe completion \+ reference generation(?: \+ audio reference)?\] "
                        + f"{duration} seconds，{len(shots)} 个镜头，" + r"\[Shot 1\] 以 " + tag + r" 为首帧直接接着演。", summary):
            errors.append("模板 2B 概述开头不符，请核对秒数、镜数、首帧编号和固定原句。")
        match_line(retention, tag + r" \(\[Shot 1\] first frame\): fully_preserved - \[Shot 1\] 首帧的机位、景别、人物位置、.+、.+和光线照原样，随后按剧情继续动作与运镜。", "模板 2B 保留项")
        if not shots or not re.match(r"\[Shot 1\] 从 " + tag + r" 开始，同一个朝.+的 .+ 机位与景别，首帧匹配后按已确认的.+直接接演，开场不重切。", detail[shots[0][2]:shots[0][3]]):
            errors.append("模板 2B 第一镜固定开头不符。")
    for name, _ in sketches:
        match_line(retention, re.escape(f"<{name}>") + r": weak_reference - 仅取画幅内位置、人物占比、姿态、视线、道具接触、遮挡和机位透视。线稿绝不入画，不继承白底、线条或画风。", "白描保留项")
    return errors


def generation_mode(header, sections):
    """六段式结构可以承载三种模式。混合任务仍是 Ref2VA。"""
    stated = re.search(r"生成模式[：:]\s*(Ref2VA|FL2VA|I2VA)\b", header)
    if stated:
        return stated[1]
    if sections.get("summary", "").strip().startswith("[keyframe completion]"):
        return "FL2VA" if "<Picture 2>" in sections.get("subject_definitions", "") else "I2VA"
    return "Ref2VA"


def check_handoff(scope, kind, rows, duration, detail, group=None):
    """只比较交接中确定的值，正文自由描述不作为上传指令。"""
    errors = []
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
        starts = [0 if i==0 else parse_shot_timestamp(m) for i,(_,m,_,_) in enumerate(shots)]
        expected = [float(start) for start,_,_ in spans]
        if spans and re.search(r"出向挂\s*3\s*秒(?:站位)?尾镜", scope):
            expected.append(float(spans[-1][1]))
        if not spans or starts!=expected:
            errors.append(f"场稿镜头起点应为 {expected} 秒，提示词为 {starts} 秒。核对正戏与辅助尾镜。")
        if spans and duration is not None and float(spans[-1][1]) + 3*(len(expected)-len(spans)) != duration:
            errors.append("最后一段正戏结束时间与生成总长不匹配。")
    inbound = scope.split("出向", 1)[0]
    frames = re.findall(r"`(?:\.\./)*(参考帧/[^`\n]+_(?:剧情尾帧白描|剧情尾帧|全景尾帧)\.png)`", inbound)
    uploaded = [Path(path).as_posix() for _,path,_ in rows]
    for rel in set(frames):
        if not any(path == rel or path.endswith("/"+rel) for path in uploaded):
            errors.append(f"未使用本组指定的 {rel}，请核对来源组与版本。")
        if group and Path(rel).name.startswith(group+"_"):
            errors.append(f"{group} 不可引用自身尚未生成的尾帧。")
    if re.search(r"出向不挂(?:站位)?尾镜",scope) and TAIL_KW_RE.search(detail):
        errors.append("本组明确不挂站位尾镜。")
    if kind in ("I2VA","FL2VA"):
        if re.search(r"出向挂\s*3\s*秒(?:站位)?尾镜|(?m:^- 音色核对｜)",scope):
            errors.append("关键帧模式不能漏掉上游的独立音色或项目站位尾镜，请复核模式。")
        for label,path,usage in rows:
            if label=="Picture 2" and ("_剧情尾帧." in path or "首帧" in usage):
                errors.append("上一段剧情帧必须在 Picture 1，Picture 2 是目标落幅。")
            if label=="Picture 1" and "目标尾帧" in usage:
                errors.append("首尾帧上传用途颠倒。")
    return errors


def check_keyframes(kind, sections, rows):
    errors = []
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
        if tag not in summary or not re.search(rf"^{tag} is the {frame} frame of the target video, showing \S", defs, re.M|re.I):
            errors.append(f"{label} 缺少摘要引用或独立帧画面定义。")
        entries = [x for x in ret.splitlines() if x.startswith(tag)]
        if len(entries)!=1 or not entries[0].startswith(f"{tag} {role}: fully_preserved - "):
            errors.append(f"{label} 缺少唯一的 {role} 完整保留项。")
        anchor = "the shot ends on" if i else "the shot begins from"
        if not shots or (anchor+" "+tag).lower() not in detail[slice(*shots[-1 if i else 0][2:])].lower():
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
    assets_path: Optional[Path],
    input_path: Optional[Path] = None,
    group: Optional[str] = None,
    mode: Optional[str] = None,
    header_before: Optional[str] = None,
    compat_legacy: bool = False,
    duration: Optional[int] = None,
) -> Tuple[List[str], List[str]]:
    """Verify upload table compatibility with untouched `05-scsp/scripts/u08.py`, disk paths, tail-frame switches,
    Template 2B texture isolation, L2 perspective decoupling, cross-day/night conflicts, backup folder misuse, and same-scene split subjects."""
    errors: List[str] = []
    warnings: List[str] = []

    outside_text = header_before if header_before is not None else (full_text.replace(body, "", 1) if used_fence else "")

    # Parse Markdown upload table rows — BOTH canonical bare labels (`| Picture 1 |`) AND legacy/malformed labels (`| <Picture 1> |`, ``| `Picture 1` |``)
    # so malformed labels NEVER silently bypass downstream checks!
    upload_rows: List[Tuple[str, str, str]] = []
    malformed_labels: List[str] = []
    if outside_text:
        for m in re.finditer(
            r"(?m)^\|\s*([^|\n]+?)\s*\|\s*`([^`]+)`\s*\|(?:[ \t]*([^|\n]*)\|)?",
            outside_text,
        ):
            raw_lbl = m.group(1).strip()
            rel_path = m.group(2).strip()
            usage = (m.group(3) or "").strip()
            if rel_path.startswith("<") or "..." in rel_path:
                continue
            # Canonical exact u08.py row: bare `Picture N` / `Audio N` / `Video N`
            m_canon = re.fullmatch(r"(Picture|Audio|Video)\s+(\d+)", raw_lbl)
            if m_canon:
                upload_rows.append((f"{m_canon.group(1)} {int(m_canon.group(2))}", rel_path, usage))
                continue
            # Malformed / legacy label (e.g., `<Picture 1>`, `` `Picture 1` ``, `**Picture 1**`, `` **`<Picture 1>`** ``)
            m_dirty = re.fullmatch(r"[*`<\s]*(Picture|Audio|Video)\s+(\d+)[*`>\s]*", raw_lbl)
            if m_dirty:
                norm_lbl = f"{m_dirty.group(1)} {int(m_dirty.group(2))}"
                malformed_labels.append(raw_lbl)
                upload_rows.append((norm_lbl, rel_path, usage))

    if malformed_labels:
        sample = "、".join(malformed_labels[:4])
        msg = (
            f"上传顺序表第一列标签格式不符合 `05-scsp/scripts/u08.py` 规范（发现 `{sample}`）；"
            "必须写裸标签 `Picture 1` / `Audio 1`（不要加 `<...>`、反引号或加粗），否则下游提交脚本会解析出 0 素材。"
        )
        if compat_legacy:
            warnings.append(msg)
        else:
            errors.append(msg)

    # 0. Inbound tail-frame switch check (run BEFORE empty upload_rows early return so empty table cannot bypass explicit switches)
    pano_uploads = [(lbl, rel) for lbl, rel, _ in upload_rows if "_全景尾帧." in rel]
    story_uploads = [(lbl, rel) for lbl, rel, _ in upload_rows if "_剧情尾帧." in rel]
    group_scope = ""
    if input_path and group and input_path.exists():
        group_scope, found_group, _ = extract_group_block(input_path.read_text(encoding="utf-8"), group)
        if group and not found_group:
            group_scope = ""
    need_story, need_pano, primary = parse_inbound_tail_switches(group_scope)
    sketches = [(lbl, rel) for lbl, rel, _ in upload_rows if "_剧情尾帧白描." in rel]
    errors.extend(check_tail_cycle(primary, story_uploads, sketches, mode, sections))
    if mode == "Ref2VA":
        kind = generation_mode(outside_text, sections)
        if group and group_scope:
            from upload_manifest import TITLE, check
            if TITLE not in group_scope and "上传表版本：1" in input_path.read_text(encoding="utf-8"):
                errors.append("本组场稿缺少完整上传表。")
            errors.extend(check(group_scope,input_path,prompt_md,upload_rows))
            errors.extend(check_handoff(group_scope, kind, upload_rows, duration,
                                        sections.get("detailed_description", ""), group))
        if kind in ("I2VA", "FL2VA"):
            errors.extend(check_keyframes(kind, sections, upload_rows))
            mode = kind
        elif sections.get("summary", "").strip().startswith("[keyframe completion]"):
            errors.append("Ref2VA 不能只声明单独的关键帧任务。")
    if mode == "Ref2VA":
        ordered = [lbl for lbl, _, _ in upload_rows if lbl.startswith("Picture ")]
        if ordered != [f"Picture {i+1}" for i in range(len(ordered))]:
            errors.append("图片上传表请按 Picture 编号递增，避免表格顺序与提交顺序不同。")
        expected = [lbl for lbl, _ in story_uploads + sketches + pano_uploads]
        if story_uploads and len(upload_rows)==1:
            errors.append("剧情帧是唯一输入，按 I2VA 单图首帧规范出词，或补齐实际独立参考。")
        if expected and (ordered[-len(expected):] != expected or len(story_uploads + sketches)>1 or len(pano_uploads)>1):
            errors.append("尾帧顺序应为资产图、剧情尾帧或白描、全景尾帧，按需各一张。")
        errors.extend(check_fixed_templates(sections, duration, group_scope, story_uploads, pano_uploads, sketches))

    if need_story is True and not story_uploads:
        expected_story = "<前组>_剧情尾帧.png"
        errors.append(
            f"接戏卡入向尾帧开关要求绑定剧情尾帧（同机位续拍），但上传顺序表未绑定 `{expected_story}` 作 `[Shot 1]` 首帧（`fully_preserved` + `keyframe completion`；与 `_全景尾帧.png` 互不冲突，可单独或并存绑定）。"
        )
    elif need_story is False and story_uploads:
        errors.append(
            f"接戏卡入向尾帧开关已关闭剧情尾帧（非同机位续拍），但上传顺序表仍误绑了 `{story_uploads[0][1]}`；换机位/换景别/不用尾帧时严禁绑旧角度剧情尾帧作首帧。"
        )

    if need_pano is True and not pano_uploads:
        expected_pano = "<站位来源组>_全景尾帧.png"
        errors.append(
            f"接戏卡入向尾帧开关要求绑定全景尾帧（引导站位），但上传顺序表未绑定 `{expected_pano}`（`weak_reference`，绝不入画；与 `_剧情尾帧.png` 互不冲突）。"
        )
    elif need_pano is False and pano_uploads:
        errors.append(
            f"接戏卡入向尾帧开关已关闭全景尾帧，但上传顺序表仍绑定了 `{pano_uploads[0][1]}`；请按接戏卡核对是否确需站位引导并同步两处口径。"
        )

    # Validate uploaded _剧情尾帧. and _全景尾帧. role integrity against prompt sections
    retention = sections.get("retention_analysis", "")
    summary_text = sections.get("summary", "")
    detail_text = sections.get("detailed_description", "")
    shot1_text = ""
    if detail_text:
        m_s1 = re.search(r"\[Shot\s+1\](.*?)(?=\[Shot\s+2\]|\Z)", detail_text, flags=re.DOTALL)
        shot1_text = m_s1.group(1) if m_s1 else detail_text

    pic_labels = [lbl for lbl, _, _ in upload_rows if lbl.startswith("Picture")]
    last_pic_label = pic_labels[-1] if pic_labels else None

    for lbl, rel in story_uploads:
        pic_tag = f"<{lbl}>"
        if mode == "Ref2VA":
            # summary task-type prefix must contain keyframe completion
            m_prefix = re.match(r"^\s*\[([^\]]+)\]", summary_text)
            if not (m_prefix and re.search(r"keyframe\s+completion", m_prefix.group(1), flags=re.IGNORECASE)):
                errors.append(
                    f"上传顺序表绑定了剧情尾帧 `{pic_tag}`（`{Path(rel).name}`），但 Ref2VA `summary` 开头的任务类型前缀缺少 `keyframe completion`（应含 `[keyframe completion + ...]`）。"
                )
            ret_lines = [ln for ln in retention.splitlines() if pic_tag in ln]
            if not ret_lines:
                errors.append(
                    f"上传顺序表绑定了剧情尾帧 `{pic_tag}`（`{Path(rel).name}`），但 `retention_analysis` 中缺少该标签的独立条目（必须标 `fully_preserved`）。"
                )
            else:
                if any(re.search(r"\bweak_reference\b", ln, flags=re.IGNORECASE) for ln in ret_lines):
                    errors.append(
                        f"剧情尾帧 `{pic_tag}`（`{Path(rel).name}`）在 `retention_analysis` 中被误标为 `weak_reference`（`weak_reference` 仅用于 `_全景尾帧.png`，剧情尾帧作 `[Shot 1]` 首帧必须标 `fully_preserved`）。"
                    )
                elif not any(re.search(r"\bfully_preserved\b", ln, flags=re.IGNORECASE) for ln in ret_lines):
                    errors.append(
                        f"剧情尾帧 `{pic_tag}`（`{Path(rel).name}`）作 `[Shot 1]` 首帧时，`retention_analysis` 中必须明确标为 `fully_preserved`。"
                    )
                # Template 2B texture-isolation check (prevent cross-clip blur/compression degradation)
                ret_joined = "\n".join(ret_lines + [ln for ln in sections.get("subject_definitions","").splitlines() if pic_tag in ln])
                has_tex_iso = bool(
                    re.search(
                        r"不沿用[^。\n]{0,24}(?:模糊|压缩|质感|噪点|画质)|不继承[^。\n]{0,24}(?:模糊|压缩|质感|噪点|画质)|(?:仅|只)提供构图|(?:do\s+not|not)\s+inherit[^.\n]{0,30}(?:blur|compression|texture|artifacts)",
                        ret_joined,
                        flags=re.IGNORECASE,
                    )
                )
                if not has_tex_iso:
                    errors.append(
                        f"Ref2VA 绑定剧情尾帧 `{pic_tag}`（模板 2B）必须在定义或保留项中显式写明质感隔离句（如「只提供构图和状态……不沿用 {pic_tag} 的模糊和压缩质感」），防止跨段画质劣化。"
                    )
            if pic_tag not in shot1_text:
                warnings.append(
                    f"上传顺序表绑定了剧情尾帧 `{pic_tag}`（`{Path(rel).name}`），但 `[Shot 1]` 正文未显式引用 `{pic_tag}` 锚定首帧，建议在 `[Shot 1]` 开头明确从 `{pic_tag}` 原样起步。"
                )
        elif mode == "Base":
            first_line = body.lstrip().splitlines()[0] if body.strip() else ""
            if not re.search(r"0\.00\s*second.*Picture\s+1|Picture\s+1.*0\.00\s*second", first_line, flags=re.IGNORECASE):
                errors.append(
                    f"Base 模式绑定了剧情尾帧 `{pic_tag}`（`{Path(rel).name}`），但提示词首行缺少 `0.00 seconds` 与 `<Picture 1>` 的 I2VA 关键帧对齐指令。"
                )

    # Reverse check: Ref2VA summary declares `keyframe completion`, yet no story tail frame nor explicit standalone keyframe anchor is bound
    if mode == "Ref2VA" and not story_uploads:
        m_prefix_rev = re.match(r"^\s*\[([^\]]+)\]", summary_text)
        if m_prefix_rev and re.search(r"keyframe\s+completion", m_prefix_rev.group(1), flags=re.IGNORECASE):
            defs_for_kf = sections.get("subject_definitions", "")
            has_explicit_kf_anchor = False
            for ln in (defs_for_kf + "\n" + retention).splitlines():
                if re.search(r"\bweak_reference\b|严禁作首帧|不作首帧", ln, flags=re.IGNORECASE):
                    continue
                if re.search(r"<Picture\s+\d+>", ln) and re.search(
                    r"\bfirst\s+frame\b|\blast\s+frame\b|\bkeyframe\b|首帧|关键帧",
                    ln,
                    flags=re.IGNORECASE,
                ):
                    has_explicit_kf_anchor = True
                    break
            if not has_explicit_kf_anchor:
                errors.append(
                    "Ref2VA `summary` 任务类型前缀声明了 `keyframe completion`，但上传顺序表未绑定剧情尾帧且未声明独立关键帧 `<Picture N>` 锚点（疑似去尾帧改稿后残留，请去掉 `keyframe completion` 改为 `[reference generation ...]`）。"
                )

    for lbl, rel in pano_uploads:
        pic_tag = f"<{lbl}>"
        if mode == "Ref2VA":
            if last_pic_label and lbl != last_pic_label:
                warnings.append(
                    f"上传顺序表绑定了全景尾帧 `{pic_tag}`（`{Path(rel).name}`），但未放在图片列表最后一张（当前最后一张为 `{last_pic_label}`）；按模板 2 规范建议置末防串号。"
                )
            ret_lines = [ln for ln in retention.splitlines() if pic_tag in ln]
            if not ret_lines:
                errors.append(
                    f"上传顺序表绑定了全景尾帧 `{pic_tag}`（`{Path(rel).name}`），但 `retention_analysis` 中缺少该标签的独立 `weak_reference` 条目。"
                )
            elif not any(re.search(r"\bweak_reference\b", ln, flags=re.IGNORECASE) for ln in ret_lines):
                errors.append(
                    f"上传顺序表绑定了全景尾帧 `{pic_tag}`（`{Path(rel).name}`），但 `retention_analysis` 中未将该标签标为 `weak_reference`（严禁标为 `fully_preserved` 或 `构图锚点`）。"
                )

    # Check if upload table is completely missing while prompt body references Picture/Audio assets
    if not upload_rows:
        cited_pic = re.findall(r"(?:<Picture\s+\d+>|\bPicture\s+\d+\b)", body) if mode == "Base" else re.findall(r"<Picture\s+\d+>", body)
        cited_aud = re.findall(r"<Audio\s+\d+>", body)
        if used_fence and (cited_pic or cited_aud):
            errors.append(
                "未解析到任何有效素材上传顺序表行（须按 `| Picture 1 | `../资产/...` | 用途 |` 格式编写），但提示词正文引用了参考图/参考音频。"
            )
        return errors, warnings

    # 0.5 Upload table count caps (Picture <= 9, Audio <= 3), numbering continuity (1..N), and 1:1 alignment with prompt copy block
    pic_count = sum(1 for lbl, _, _ in upload_rows if lbl.startswith("Picture "))
    aud_count = sum(1 for lbl, _, _ in upload_rows if lbl.startswith("Audio "))
    if pic_count > 9:
        errors.append(f"上传顺序表图片数达 {pic_count} 张，超出 H3 / `u08.py` 上限（≤ 9 张）。")
    if aud_count > 3:
        errors.append(f"上传顺序表音频数达 {aud_count} 段，超出 H3 / `u08.py` 上限（≤ 3 段）。")

    for kind, cn_kind in (("Picture", "图片"), ("Audio", "音频"), ("Video", "视频")):
        raw_nums = [int(lbl.split()[1]) for lbl, _, _ in upload_rows if lbl.startswith(f"{kind} ")]
        if raw_nums:
            seen_n = set()
            dup_n = sorted({n for n in raw_nums if n in seen_n or seen_n.add(n)})
            if dup_n:
                errors.append(
                    f"上传顺序表存在重复的 `{kind}` 编号：{', '.join(f'{kind} {n}' for n in dup_n)}。"
                )
            max_n = max(raw_nums)
            missing_n = [i for i in range(1, max_n + 1) if i not in seen_n]
            if missing_n:
                errors.append(
                    f"上传顺序表 `{kind}` 编号不连续（缺 {', '.join(f'{kind} {n}' for n in missing_n)}），下游提交脚本要求从 1 起连续编号。"
                )
        else:
            seen_n = set()

        # Compare tags cited in prompt copy block against upload table
        if mode == "Base" and kind == "Picture":
            cited_nums = {int(x) for pair in re.findall(r"(?:<Picture\s+(\d+)>|\bPicture\s+(\d+)\b)", body) for x in pair if x}
        else:
            cited_nums = {int(x) for x in re.findall(rf"<{kind}\s+(\d+)>", body)}
        over_nums = sorted(cited_nums - seen_n)
        if over_nums:
            if kind == "Video":
                # In U00/U0X workflows, <Video N> may be passed via CLI `--video` instead of markdown table (u08.py only parses Picture/Audio)
                warnings.append(
                    f"提示词正文引用了 {', '.join(f'<Video {n}>' for n in over_nums)}，但上传顺序表未列出（`u08.py` 默认仅解析 Picture/Audio 表，若走 U00/U0X 请在提交命令中通过 `--video` 显式传入参考视频）。"
                )
            else:
                errors.append(
                    f"提示词正文引用了上传顺序表未提供的{cn_kind}标签：{', '.join(f'<{kind} {n}>' for n in over_nums)}（下游提交会直接报错，请补齐上传表或核对编号）。"
                )
        unused_up = sorted(seen_n - cited_nums)
        if unused_up:
            warnings.append(
                f"上传顺序表列出了 {', '.join(f'{kind} {n}' for n in unused_up)}，但提示词复制块中从未引用对应标签（请确认是否多余上传或漏绑定）。"
            )

    # 1. File existence check on disk (strictly relative to prompt_md.parent so untouched `05-scsp/scripts/u08.py` resolves from ANY CWD)
    for label, rel_path, _ in upload_rows:
        if re.match(r"^(?:https?://|data:)", rel_path):
            continue
        resolved = (prompt_md.parent / rel_path).resolve()
        if not resolved.is_file():
            alt = (prompt_md.parent.parent / rel_path).resolve()
            if alt.is_file():
                msg = (
                    f"上传顺序表中 `{label}` 写了集根目录相对路径 `{rel_path}`，但未改动的 `05-scsp/scripts/u08.py` 按提示词所在目录解析，"
                    f"请改为 `../{rel_path.lstrip('./')}`。"
                )
                if compat_legacy:
                    warnings.append(msg)
                else:
                    errors.append(msg)
            else:
                errors.append(
                    f"上传顺序表中 `{label}` 的路径不存在：`{rel_path}`（按提示词所在目录解析为 `{resolved}`），请核实文件名与目录（参见常见问题 18）。"
                )

    # 2. Auto-discover docs/资产信息.md (fallback docs/资产信息点.md) to flag "备用" folder misuse
    eff_assets = discover_assets_file(prompt_md, assets_path)
    if eff_assets and eff_assets.exists():
        assets_text = eff_assets.read_text(encoding="utf-8")
        backup_dirs: List[Tuple[str, str]] = []
        for line in assets_text.splitlines():
            if "备用" in line:
                pm = re.search(r"`([^`]+/)`", line)
                if pm:
                    backup_dirs.append((pm.group(1), line.split("|")[1].strip() if "|" in line else pm.group(1)))
        for label, rel_path, _ in upload_rows:
            norm_rel = rel_path.replace("\\", "/")
            for bdir, bname in backup_dirs:
                if bdir in norm_rel:
                    warnings.append(
                        f"上传顺序表中 `{label}`（`{rel_path}`）命中了 `{eff_assets.name}` 标为「备用」的目录（`{bname}`），请确认未误选备用服装/场景（参见常见问题 18）。"
                    )

    defs = sections.get("subject_definitions", "")
    retention = sections.get("retention_analysis", "")
    detail = sections.get("detailed_description", "") or sections.get("integrated_multimodal_description", "")

    # Map <Picture N> -> list of <Subject M> that reference it in subject_definitions
    pic_to_subjects: Dict[str, List[str]] = {}
    for ln in defs.splitlines():
        sm = re.match(r"^\s*(<Subject\s+\d+>)", ln)
        if sm:
            subj = sm.group(1)
            for pm in re.findall(r"<Picture\s+\d+>", ln):
                pic_to_subjects.setdefault(pm, [])
                if subj not in pic_to_subjects[pm]:
                    pic_to_subjects[pm].append(subj)

    # 3. Same-scene multi-view images split across different <Subject N>
    scene_groups: Dict[str, List[Tuple[str, str]]] = {}
    for label, rel_path, _ in upload_rows:
        if not label.startswith("Picture"):
            continue
        sm = re.search(r"资产/场景/([^/]+)/", rel_path.replace("\\", "/"))
        if sm:
            scene_name = sm.group(1)
            pic_tag = f"<{label}>"
            scene_groups.setdefault(scene_name, []).append((pic_tag, rel_path))
    for scene_name, items in scene_groups.items():
        if len(items) >= 2:
            subjs_involved = set()
            for pic_tag, _ in items:
                subjs_involved.update(pic_to_subjects.get(pic_tag, []))
            if len(subjs_involved) >= 2:
                pic_list = "、".join(p for p, _ in items)
                subj_list = "、".join(sorted(subjs_involved))
                warnings.append(
                    f"同一场景「{scene_name}」的多张视角图（{pic_list}）被拆成了多个主体（{subj_list}）；按规范应合并定义为同一个 `<Subject 1>` 并注明同一空间各视角用途（参见常见问题 18）。"
                )

    # 3a. Same-character multi-outfit/state images split across different <Subject N>
    char_groups: Dict[str, List[Tuple[str, str]]] = {}
    for label, rel_path, _ in upload_rows:
        if not label.startswith("Picture"):
            continue
        cm = re.search(r"资产/人物/([^/]+)/", rel_path.replace("\\", "/"))
        if cm:
            char_groups.setdefault(cm.group(1), []).append((f"<{label}>", rel_path))
    for char_name, items in char_groups.items():
        if len(items) >= 2:
            subjs_involved = set()
            for pic_tag, _ in items:
                subjs_involved.update(pic_to_subjects.get(pic_tag, []))
            if len(subjs_involved) >= 2:
                pic_list = "、".join(p for p, _ in items)
                subj_list = "、".join(sorted(subjs_involved, key=lambda s: int(re.search(r"\d+", s).group())))
                warnings.append(
                    f"同一人物「{char_name}」的多张服装/状态卡（{pic_list}）被拆成了多个主体（{subj_list}）；建议两张图照常上传但合并定义为同一个 `<Subject N>`（标 `partially_preserved` 并注明各 `[Shot]` 对应哪张图），以更好锁定人脸与音色绑定（双胞胎/分身同屏戏份可忽略）。"
                )

    # 3b. Staging tail shot binds only a single non-wide scene view when a wider non-backup view is available
    detail_shots = split_timeline_shots(detail)
    has_tail_shot = bool(detail_shots) and is_staging_tail_shot(
        detail[detail_shots[-1][2] : detail_shots[-1][3]], True, duration, len(detail_shots)
    )
    if group and group_scope and duration is not None:
        drama_end = float(duration)
        if has_tail_shot:
            cut = parse_shot_timestamp(detail_shots[-1][1])
            drama_end = cut if cut is not None else duration - 3
        warnings.extend(check_card_timing(group_scope, drama_end))
    total_pic_count = sum(1 for lbl, _, _ in upload_rows if lbl.startswith("Picture"))
    if has_tail_shot and total_pic_count < 9 and scene_groups:
        wide_scene_re = re.compile(r"基础视角|全景|母图|广角|总览")
        plan_path = (input_path.parent / "H3导演思考.md") if input_path else (prompt_md.parent.parent / "docs/H3导演思考.md")
        plan_text = plan_path.read_text(encoding="utf-8") if plan_path.is_file() else ""
        eff_assets_text = eff_assets.read_text(encoding="utf-8") if (eff_assets and eff_assets.is_file()) else ""
        for scene_name, items in scene_groups.items():
            if len(items) != 1 or wide_scene_re.search(items[0][1].replace("\\", "/")):
                continue
            scene_prefix = f"资产/场景/{scene_name}/"
            wide_candidates: List[str] = []
            if plan_text:
                for pln in plan_text.splitlines():
                    if scene_prefix not in pln or not pln.lstrip().startswith("|"):
                        continue
                    cols = [col.strip() for col in pln.strip().strip("|").split("|")]
                    if len(cols) < 2 or "备用" in cols[0]:
                        continue
                    for pm in re.findall(r"`([^`]+)`", cols[1]):
                        np = pm.replace("\\", "/")
                        if scene_prefix in np and "备用" not in np and wide_scene_re.search(np):
                            if re.search(r"\.(?:png|jpe?g|webp)$", np, flags=re.IGNORECASE):
                                wide_candidates.append(np)
            if not wide_candidates and eff_assets_text:
                for aln in eff_assets_text.splitlines():
                    if scene_prefix not in aln or "备用" in aln:
                        continue
                    for am in re.findall(r"`([^`]+)`", aln):
                        np = am.replace("\\", "/")
                        if scene_prefix in np and "备用" not in np and wide_scene_re.search(np):
                            wide_candidates.append(np)
            if wide_candidates:
                warnings.append(
                    f"本组末尾含 3 秒高位站位尾镜，但场景「{scene_name}」仅绑定了 1 张非全景底图（`{items[0][1]}`），可用清单中存在更宽视角（`{wide_candidates[0]}`）且当前参考图共 {total_pic_count} 张（< 9）；若尾镜拉宽俯拍，建议一并绑定并合并入 `<Subject 1>` 供尾镜兜底。"
                )

    # 4. Cross-day/night scene reference mistakenly marked fully_preserved (inspect FULL subpath after `资产/场景/`, not just filename)
    scene_opening = (sections.get("summary", "") + "\n" + detail[:260])
    is_night_scene = bool(re.search(r"夜景|夜晚|深夜|夜间", scene_opening)) and not bool(re.search(r"日景|白天|日间|清晨|午后", scene_opening[:120]))
    is_day_scene = bool(re.search(r"日景|白天|日间|清晨|午后", scene_opening)) and not bool(re.search(r"夜景|夜晚|深夜|夜间", scene_opening[:120]))
    for label, rel_path, _ in upload_rows:
        norm_rel = rel_path.replace("\\", "/")
        if not label.startswith("Picture") or "资产/场景/" not in norm_rel:
            continue
        scene_subpath = norm_rel.split("资产/场景/", 1)[1]
        fname = Path(rel_path).name
        pic_tag = f"<{label}>"
        conflict_kind = None
        if is_night_scene and re.search(r"日间|白天|日景", scene_subpath):
            conflict_kind = "夜景戏借用了日间/白天场景图"
        elif is_day_scene and re.search(r"夜间|夜景|夜晚", scene_subpath):
            conflict_kind = "日景戏借用了夜间/夜景场景图"
        if conflict_kind:
            pic_partial = bool(re.search(rf"{re.escape(pic_tag)}[^\n]{{0,120}}\bpartially_preserved\b", retention, flags=re.IGNORECASE))
            pic_full = bool(re.search(rf"{re.escape(pic_tag)}[^\n]{{0,120}}\bfully_preserved\b", retention, flags=re.IGNORECASE))
            bound_subjs = pic_to_subjects.get(pic_tag, [])
            subj_full = any(
                re.search(rf"{re.escape(s)}[^\n]{{0,120}}\bfully_preserved\b", retention, flags=re.IGNORECASE)
                for s in bound_subjs
            )
            if pic_full or (subj_full and not pic_partial):
                errors.append(
                    f"`{pic_tag}`（`{fname}`）属于{conflict_kind}，但在 `retention_analysis` 中被标为 `fully_preserved`（光色与本场冲突）；请将该图单独标为 `partially_preserved`（仅沿用布局与机位关系、绝不借原图光色）或更换同日夜底图（参见常见问题 18）。"
                )

    # 5. L2 (>25 deg strong top-down / extreme low-angle) vs `fully_preserved` flat scene base warning
    if mode == "Ref2VA" and detail and retention:
        strong_angle_re = re.compile(
            r"俯拍\s*(?:[3-9]\d|\d{3})\s*°|(?:[3-9]\d|\d{3})\s*°\s*(?:强)?俯|强俯拍|垂直顶拍|垂直俯拍|仰拍\s*(?:[3-9]\d|\d{3})\s*°|(?:[3-9]\d|\d{3})\s*°\s*(?:强)?仰|贴地强仰|高空俯冲|\bbird['’]?s[- ]?eye\b|\btop[- ]?down\s+90\b",
            flags=re.IGNORECASE,
        )
        # Only inspect non-tail drama shots
        drama_shots_txt = []
        for _, _, ss, se in split_timeline_shots(detail):
            stxt = strip_dialogue_tags(detail[ss:se])
            if not TAIL_KW_RE.search(stxt):
                drama_shots_txt.append(stxt)
        if strong_angle_re.search("\n".join(drama_shots_txt)):
            scene_subjs = set()
            for items in scene_groups.values():
                for pic_tag, _ in items:
                    scene_subjs.update(pic_to_subjects.get(pic_tag, []))
            if not scene_subjs:
                scene_subjs = {"<Subject 1>"}
            scene_ret_lines = [
                ln for ln in retention.splitlines()
                if any(s in ln for s in scene_subjs)
            ]
            has_decouple = any(
                re.search(r"\bpartially_preserved\b|不继承[^。\n]{0,12}透视|仅保留[^。\n]{0,12}材质|只保留[^。\n]{0,12}材质", ln, flags=re.IGNORECASE)
                for ln in scene_ret_lines
            )
            only_full = any(re.search(r"\bfully_preserved\b", ln, flags=re.IGNORECASE) for ln in scene_ret_lines) and not has_decouple
            if only_full:
                warnings.append(
                    "正戏检测到 >25° 强俯/强仰（L2 异角度重构）镜头，但场景底图在 `retention_analysis` 中仅标为 `fully_preserved`，极易被平视底图拉回平视导致地板扭曲或穿模；建议改标 `partially_preserved` 并显式声明「仅保留空间材质与同日夜光色，不继承平视固定构图」。"
                )

    return errors, warnings


def check_no_music(sections):
    errors = []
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
        if re.search(r"背景音[乐樂]|配乐|音[乐樂](?!厅|家|老师|教室|学院)|钢琴声|琴声|弦乐|伴奏|乐曲|旋律|歌曲响起|婚礼进行曲|\b(?:bgm|music|soundtrack|musical score|piano notes|orchestral score)\b", value, re.I):
            errors.append(f"{name} 含疑似音乐指令，禁止背景音乐，请核对声源并移除配乐描述。")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate a MiniMax H3 prompt Markdown file.")
    parser.add_argument("prompt_md", type=Path, help="Path to the generated H3 prompt Markdown file.")
    parser.add_argument(
        "--input",
        type=Path,
        default=None,
        help="场NN_H3最终导演思考.md 路径，兼容旧接戏卡和分镜输入。单文件校验可省略。",
    )
    parser.add_argument(
        "--group",
        type=str,
        default=None,
        help="Target group id inside the input file (e.g. 02A, 02C-0, 02G2).",
    )
    parser.add_argument("--story", type=Path, help="指定采用剧情，默认核对本集最终稿")
    parser.add_argument("--previous", type=Path, help="紧邻前组的正式提示词，用于核对音色编号。")
    parser.add_argument("--assets", type=Path, default=None, help="Path to docs/资产信息.md (auto-discovered if omitted).")
    parser.add_argument("--check-submit", action="store_true", help="已知面板超时按错误处理")
    parser.add_argument(
        "--workflow",
        type=str,
        default="u00",
        choices=["u00", "u0x", "u22", "u08", "u30", "u06v9", "u06"],
        help="目标工作流，默认 u00。成稿与实际提交上限分别核对。",
    )
    parser.add_argument(
        "--compat-legacy",
        action="store_true",
        help="Downgrade legacy `<Picture 1>` table labels & episode-root `资产/...` paths to WARNING for read-only auditing of older episodes.",
    )
    args = parser.parse_args()

    if not args.prompt_md.exists():
        print(f"[FAIL] 提示词文件不存在：{args.prompt_md}", file=sys.stderr)
        return 1

    full_text = args.prompt_md.read_text(encoding="utf-8")
    body, used_fence, header_before, _remarks_after, struct_errors, struct_warnings = extract_prompt_body(
        full_text, compat_legacy=args.compat_legacy
    )
    errors: List[str] = list(struct_errors)
    warnings: List[str] = list(struct_warnings)

    mode = detect_mode(body)
    if mode is None:
        errors.append(
            "未能识别 H3 提示词结构（缺少 `detailed_description` 或 `integrated_multimodal_description`）。"
        )
        sections: Dict[str, str] = {}
        timeline = body
    else:
        required = REF2VA_SECTIONS if mode == "Ref2VA" else BASE_SECTIONS
        sections, found_order = split_sections(body, required)
        errors.extend(check_section_structure(generation_mode(header_before, sections) if mode == "Ref2VA" else mode, required, sections, found_order))
        timeline = sections.get(
            "detailed_description" if mode == "Ref2VA" else "integrated_multimodal_description",
            body,
        )

    errors.extend(check_no_music(sections))
    warnings.extend(check_base_keyframe_header(body, mode))

    summary_for_dur = sections.get("summary", "") if mode == "Ref2VA" else body[:400]
    duration, dur_errors, dur_warnings = parse_duration_seconds(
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
    warnings.extend(dur_warnings)
    if duration and duration > 15 and args.workflow in {"u22", "u08", "u30", "u06v9"}:
        (errors if args.check_submit else warnings).append(f"{args.workflow} 面板提交上限为 15 秒，当前 {duration} 秒。提交前须处理时长冲突，禁止静默截短。")

    shot_errors, shot_warnings = check_shots(timeline, duration, workflow=args.workflow)
    errors.extend(shot_errors)
    warnings.extend(shot_warnings)
    warnings.extend(check_shot_pacing_and_action_budget(timeline, duration))

    if mode == "Ref2VA" and sections:
        ref_errors, ref_warnings = check_ref2va_labels(sections)
        (errors if args.check_submit else warnings).extend(check_audio_roles(sections))
        errors.extend(ref_errors)
        warnings.extend(ref_warnings)

    spk_errors, spk_warnings = check_speakers_and_dialogue(timeline, sections, mode)
    errors.extend(spk_errors)
    warnings.extend(spk_warnings)

    vo_errors, vo_warnings = check_voiceover_closed_lips(timeline, sections)
    errors.extend(vo_errors)
    warnings.extend(vo_warnings)

    warnings.extend(check_reverse_shot_screen_side(timeline))
    warnings.extend(check_cross_shot_axis_and_anatomy(timeline))

    ph_errors, ph_warnings = check_placeholders_and_shorthand(body)
    errors.extend(ph_errors)
    warnings.extend(ph_warnings)

    if args.input and args.input.is_file():
        from group_story import check_project, check_prompt_story
        try:
            checked = check_project(args.input.read_text(encoding="utf-8"), args.input, args.story)
            if checked and args.group not in checked:
                raise ValueError("请用 --group 指定有最终原文的生成组")
            if checked:
                check_prompt_story(full_text, _remarks_after, checked[args.group])
        except (ValueError, OSError) as exc:
            print("ERROR 最终原文核对失败，退回分组：" + str(exc))
            return 1
    if args.input:
        errors.extend(check_fixed_dialogue_blocks(timeline, args.input, args.group))

    warnings.extend(check_text_asset_descriptions(body, args.assets, args.input, args.group, prompt_md=args.prompt_md))
    warnings.extend(check_spatial_and_clone_risks(timeline, body, args.input, args.group))
    up_errors, up_warnings = check_upload_assets_and_multiview(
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
    if mode == "Ref2VA":
        voice_errors, voice_warnings = check_voice_files(
            args.prompt_md, header_before, sections, args.input, args.group, args.previous)
        errors.extend(voice_errors)
        warnings.extend(voice_warnings)
    errors.extend(up_errors)
    warnings.extend(up_warnings)

    dur_str = f"{duration}s" if duration is not None else "NotDetected"
    upstream_str = (
        f"{args.input} (group={args.group or 'ALL'})"
        if args.input
        else "None (未传 --input，仅校验当前提示词文件)"
    )
    print(f"File: {args.prompt_md}")
    if mode == "Ref2VA":
        mode = generation_mode(header_before, sections)
    print(
        f"Mode: {mode or 'Unknown'} | Workflow: {args.workflow} | CopyBlock: {'Yes' if used_fence else 'FullText'} | Duration: {dur_str}"
    )
    print(f"UpstreamComparison: {upstream_str}")
    if errors:
        print(f"\nERRORS ({len(errors)}):")
        for i, err in enumerate(errors, 1):
            print(f"  {i}. {err}")
    if warnings:
        print(f"\nWARNINGS ({len(warnings)}):")
        for i, warn in enumerate(warnings, 1):
            print(f"  {i}. {warn}")

    if errors:
        print("\nRESULT: FAIL")
        return 1
    print("\nRESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
