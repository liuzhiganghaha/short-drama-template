#!/usr/bin/env python3
"""Deterministic validator for `docs/H3导演思考.md` (and `docs/tmp/场NN_导演案头思考.md`).

Enforces anti-laziness and four-library fidelity before handing a director plan to the user:
1. Loads ALL 4 real reference libraries as ground-truth dictionaries (self-checking completeness):
   - 29 Masters (M01–M29) from `references/大师导演拍法思路库.md`
   - 48 Camera Moves (01–48) from `references/导演视听武器与选型总表.md`
   - 80 Compositions (C1-01..C5-16) from `references/电影构图武器库.md`
   - 17 Scenarios (Q01–Q17) from `references/情境拍摄与视听转译库.md`
2. Rejects hallucinated or mismatched code+name citations (e.g., `C2-04 纵深三层同框` when C2-04 is 遮半失衡).
3. Enforces per-scene creative camera quota on regular scenes (>=4 drama shots, unless explicit user static exemption):
   - At least 2 distinct drama shots (3 recommended) with verified non-hard-cut creative camera moves
     (excluding `35` static, `43/44/45` micro-moves, `32` insert, `42` callback, and plain hard cuts),
     AND rejects empty-shell citations lacking real trigger/path/landing execution cues.
   - At least 1 verified `C2–C5` advanced composition (2 recommended) with concrete placement description.
4. Checks scene pacing curve & per-beat pacing tier, continuous `01..N` shot numbering, and asset whitelist presence.
5. Checks `docs/tmp/场NN_导演案头思考.md` (when present / required) cites 1–3 valid `M01–M29` master techniques
   bound to valid in-scene shot numbers with concrete visual effect.

Standard library only. Exit code 0 = PASS (warnings allowed), 1 = FAIL (errors found).
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple


# Camera move taxonomy for scoring (all 48 entries explicitly accounted for)
STATIC_MOVE_CODES = {"35"}
MICRO_MOVE_CODES = {"43", "44", "45"}
NON_CAMERA_MOVE_CODES = {"32", "42"}  # 32 atmospheric insert, 42 composition callback (not new camera motion)
# All remaining codes in 01..48 are active creative dynamic/optical/in-shot transition techniques.

# Synonyms/aliases allowed when verifying human-written short names against dictionary titles
COMPOSITION_ALIASES: Dict[str, List[str]] = {
    "C1-01": ["居中", "对称"],
    "C1-02": ["三分法", "三分"],
    "C1-03": ["引导线", "引导"],
    "C1-04": ["对角线", "斜线"],
    "C1-05": ["框架", "框中框"],
    "C1-06": ["留白"],
    "C1-07": ["前景遮挡", "遮挡"],
    "C1-08": ["层次纵深", "纵深", "三层纵深"],
    "C1-09": ["低机位", "仰拍"],
    "C1-10": ["高机位", "俯拍"],
    "C1-11": ["过肩", "OTS"],
    "C1-12": ["双人平衡", "双人"],
    "C1-13": ["单人特写", "特写"],
    "C1-14": ["环境人像", "环境"],
    "C1-15": ["运动跟拍", "跟拍"],
    "C1-16": ["负空间", "极简"],
    "C2-01": ["压迫边角", "边角", "象限"],
    "C2-02": ["镜面分裂", "镜面", "分裂"],
    "C2-03": ["窄缝窥视", "门缝", "窄缝", "窥视"],
    "C2-04": ["遮半失衡", "遮半", "半脸"],
    "C2-05": ["倒影主叙", "倒影"],
    "C2-06": ["色块对撞", "色块", "冷暖对撞"],
    "C2-07": ["影子先行", "影子", "投影"],
    "C2-08": ["玻璃阻隔", "隔玻璃", "玻璃"],
    "C2-09": ["环形包围", "包围"],
    "C2-10": ["贴地掠行", "贴地"],
    "C2-11": ["失焦情绪", "失焦", "柔焦"],
    "C2-12": ["局部肢体", "局部", "肢体"],
    "C2-13": ["群像割裂", "割裂", "立柱切开"],
    "C2-14": ["曲面扭转", "鱼眼", "猫眼", "曲面"],
    "C2-15": ["逆光剪影", "剪影"],
    "C2-16": ["顶部压顶", "压顶", "头顶大留白"],
    "C3-01": ["门轴偏置", "门轴", "门洞偏置", "幕口偏置"],
    "C3-02": ["回望断点", "回望", "回头"],
    "C3-03": ["夹层观察", "夹层", "栏杆"],
    "C3-04": ["余光联结", "余光"],
    "C3-05": ["临界跨步", "跨步", "门槛"],
    "C3-06": ["光缝塑形", "光缝", "窄光"],
    "C3-07": ["末端守望", "末端", "尽头"],
    "C3-08": ["斜面静置", "斜面", "倾斜"],
    "C3-09": ["反向通道", "逆向人流"],
    "C3-10": ["双层窗景", "双层窗"],
    "C3-11": ["侧坐失衡", "侧坐", "偏坐"],
    "C3-12": ["近远对峙", "近远"],
    "C3-13": ["群体裂口", "裂口", "人群缝隙"],
    "C3-14": ["轮廓贴边", "贴边", "画边探入"],
    "C3-15": ["远近同框", "异步"],
    "C3-16": ["暗场聚点", "聚点", "追光", "亮区"],
    "C5-01": ["消失点", "单点透视"],
    "C5-02": ["侧翼失重", "反留白", "Short-Siding"],
    "C5-03": ["逆向视差", "视差"],
    "C5-04": ["双窗对位", "双窗"],
    "C5-05": ["中轴破缺", "破中轴"],
    "C5-06": ["顶光孤岛", "顶光", "孤岛"],
    "C5-07": ["曲廊回勾", "曲廊"],
    "C5-08": ["前后景失焦反转", "失焦反转", "前景虚化后景实"],
    "C5-09": ["低饱和静爆", "静爆"],
    "C5-10": ["遮挡递进", "递进遮挡", "多层遮挡"],
    "C5-11": ["斜雨切片", "斜雨"],
    "C5-12": ["冷暖断层", "冷暖"],
    "C5-13": ["远端微主体", "微主体", "大景孤影"],
    "C5-14": ["纵深回望", "长廊回望"],
    "C5-15": ["多点视线", "视线牵引"],
    "C5-16": ["边缘悬停", "悬停"],
}

MOVE_ALIASES: Dict[str, List[str]] = {
    "01": ["情绪缓推", "缓推", "前推", "Dolly In"],
    "02": ["后拉揭示", "后拉", "缓拉", "拉远", "Pull Back"],
    "03": ["水平横摇", "横移扫景", "横摇", "横移", "扫景"],
    "04": ["平行跟拍", "平行横跟", "侧跟", "跟移", "横移随行", "随行"],
    "05": ["背面跟拍", "背跟"],
    "06": ["升/降镜", "升镜", "降镜", "缓升", "缓降", "升降"],
    "07": ["人物环绕", "环绕", "半环绕", "Orbit"],
    "08": ["希区柯克", "Dolly Zoom"],
    "09": ["焦点转移", "移焦", "切焦", "Rack Focus"],
    "10": ["高空俯冲", "俯冲", "拉升", "Aerial"],
    "11": ["人物第一人称", "主观", "POV"],
    "12": ["连续长镜头", "长镜头", "一镜到底", "Oner"],
    "13": ["纪实手持", "手持", "手摇", "呼吸手持"],
    "14": ["急变焦", "Crash Zoom"],
    "15": ["过肩缓移", "过肩", "OTS"],
    "16": ["高速同步跟拍", "高速跟拍"],
    "17": ["失控晃动主观", "晃动主观"],
    "18": ["有意越轴", "双镜越轴", "越轴"],
    "19": ["甩镜转场", "甩镜", "急甩", "Whip Pan"],
    "20": ["摇镜揭示", "横摇揭示", "摇镜"],
    "21": ["垂直仰/俯摇", "垂直仰摇", "垂直俯摇", "仰摇", "俯摇", "垂直摇", "上摇", "下摇"],
    "22": ["低角度仰拍", "低角仰拍", "微仰", "仰拍"],
    "23": ["高角度俯拍", "高位俯拍", "垂直顶拍", "俯拍"],
    "24": ["荷兰角", "倾斜"],
    "25": ["前景遮挡窥视", "遮挡窥视", "门缝窥视", "窥视", "猫眼", "鱼眼"],
    "26": ["纯变焦", "光学变焦", "变焦"],
    "27": ["长焦远距横移", "长焦横移"],
    "28": ["广角贴近急推", "广角急推", "急推"],
    "29": ["凝滞慢速环绕", "子弹时间", "慢速环绕"],
    "30": ["坠落失重主观", "坠落主观"],
    "31": ["镜面", "玻璃反射", "反射"],
    "32": ["氛围空镜", "细节留白", "空镜"],
    "33": ["遮挡横移揭示", "遮挡横移", "横移揭示", "滑开遮挡"],
    "34": ["短弧跟收", "短弧", "半弧", "收正"],
    "35": ["定机", "固定"],
    "36": ["微距", "物件穿行", "FPV"],
    "37": ["前导退跟", "退跟", "前导"],
    "38": ["起身", "落座", "垂直随动", "下蹲垂直随动", "随动"],
    "39": ["遮挡滑切", "滑切"],
    "40": ["匹配运动", "动作匹配", "动作中段匹配"],
    "41": ["视线引导摇移", "视线摇移", "视线引导"],
    "42": ["同构图回环", "同构图", "回环"],
    "43": ["极缓微推", "微推", "冰川缓推"],
    "44": ["前景微视差", "微视差"],
    "45": ["坐姿微弧", "微弧", "微摇"],
    "46": ["蟹行切入", "蟹行", "斜切"],
    "47": ["索诺里", "绑身", "SnorriCam"],
    "48": ["节拍甩镜", "乒乓甩", "甩镜对切"],
}


def load_dictionaries(ref_dir: Path) -> Tuple[Dict[str, str], Dict[str, str], Dict[str, str], Dict[str, str], List[str]]:
    """Parse all 4 ground-truth reference libraries and verify full coverage."""
    dict_errors: List[str] = []
    masters: Dict[str, str] = {}
    moves: Dict[str, str] = {}
    comps: Dict[str, str] = {}
    scenarios: Dict[str, str] = {}

    # 1. Masters M01-M29
    master_file = ref_dir / "大师导演拍法思路库.md"
    if not master_file.exists():
        dict_errors.append(f"字典错误：缺少 {master_file}")
    else:
        txt = master_file.read_text(encoding="utf-8")
        for m in re.finditer(r"(?m)^-\s*\*\*`(M\d{2})`\s*([^*\n]+?)\*\*", txt):
            code, name = m.group(1), m.group(2).strip()
            if code in masters:
                dict_errors.append(f"字典错误：大师库存在重复编号 {code}")
            masters[code] = name
        expected_m = {f"M{i:02d}" for i in range(1, 30)}
        missing_m = sorted(expected_m - set(masters))
        if missing_m:
            dict_errors.append(f"字典错误：大师库缺少编号 {', '.join(missing_m)}")

    # 2. Camera Moves 01-48
    move_file = ref_dir / "导演视听武器与选型总表.md"
    if not move_file.exists():
        dict_errors.append(f"字典错误：缺少 {move_file}")
    else:
        txt = move_file.read_text(encoding="utf-8")
        for m in re.finditer(r"(?m)^\|\s*\*\*(\d{2})\*\*\s*\|\s*([^|\n]+?)\s*\|", txt):
            code, name = m.group(1), m.group(2).strip()
            if code in moves:
                dict_errors.append(f"字典错误：运镜总表存在重复编号 {code}")
            moves[code] = name
        expected_mv = {f"{i:02d}" for i in range(1, 49)}
        missing_mv = sorted(expected_mv - set(moves))
        if missing_mv:
            dict_errors.append(f"字典错误：运镜总表缺少编号 {', '.join(missing_mv)}")

    # 3. Compositions C1-01..C5-16 (80 total)
    comp_file = ref_dir / "电影构图武器库.md"
    if not comp_file.exists():
        dict_errors.append(f"字典错误：缺少 {comp_file}")
    else:
        txt = comp_file.read_text(encoding="utf-8")
        for m in re.finditer(r"(?m)^\|\s*\*\*(C[1-5]-\d{2})\*\*\s*\|\s*([^|\n]+?)\s*\|", txt):
            code, name = m.group(1), m.group(2).strip()
            if code in comps:
                dict_errors.append(f"字典错误：构图武器库存在重复编号 {code}")
            comps[code] = name
        expected_c = {f"C{g}-{i:02d}" for g in range(1, 6) for i in range(1, 17)}
        missing_c = sorted(expected_c - set(comps))
        if missing_c:
            dict_errors.append(f"字典错误：构图武器库缺少编号 {', '.join(missing_c[:10])}")

    # 4. Scenarios Q01-Q17
    scen_file = ref_dir / "情境拍摄与视听转译库.md"
    if not scen_file.exists():
        dict_errors.append(f"字典错误：缺少 {scen_file}")
    else:
        txt = scen_file.read_text(encoding="utf-8")
        for m in re.finditer(r"(?m)^\|\s*\*\*(Q\d{2})\*\*\s*\|\s*([^|\n]+?)\s*\|", txt):
            code, name = m.group(1), m.group(2).strip()
            if code in scenarios:
                dict_errors.append(f"字典错误：情境库存在重复编号 {code}")
            scenarios[code] = name
        expected_q = {f"Q{i:02d}" for i in range(1, 18)}
        missing_q = sorted(expected_q - set(scenarios))
        if missing_q:
            dict_errors.append(f"字典错误：情境库缺少编号 {', '.join(missing_q)}")

    return masters, moves, comps, scenarios, dict_errors


def strip_parens(name: str) -> str:
    return re.sub(r"[（(][^）)]*[）)]", "", name).strip()


def name_matches_dict(code: str, cited_name: str, dict_name: str, aliases_map: Dict[str, List[str]]) -> bool:
    """Verify cited short label aligns with the true dictionary entry (no hallucinated swaps)."""
    cited_clean = strip_parens(cited_name).replace("构图", "").replace("镜头", "").strip()
    if not cited_clean or len(cited_clean) < 2:
        return True  # Bare code without name
    dict_clean = strip_parens(dict_name).replace("构图", "").replace("镜头", "").strip()

    # Exact or direct inclusion of canonical stem
    if dict_clean in cited_clean or cited_clean in dict_clean:
        return True

    # Explicit aliases for this exact code
    for alias in aliases_map.get(code, []):
        if alias.lower() in cited_name.lower():
            return True

    # Check meaningful 2-char Chinese bigram overlap (require >=2 shared chars or strong token match)
    dict_cjk = re.findall(r"[\u4e00-\u9fff]{2,}", dict_clean)
    cited_cjk = re.findall(r"[\u4e00-\u9fff]+", cited_clean)
    joined_cited = "".join(cited_cjk)
    for tok in dict_cjk:
        if len(tok) >= 2 and tok in joined_cited:
            return True
    # Check bigrams of dict_clean against cited_clean
    dict_chars = "".join(re.findall(r"[\u4e00-\u9fff]", dict_clean))
    if len(dict_chars) >= 2:
        bigrams = {dict_chars[i : i + 2] for i in range(len(dict_chars) - 1)}
        if any(bg in joined_cited for bg in bigrams):
            return True
    return False


def split_scenes(md_text: str) -> List[Tuple[str, str, str]]:
    """Split `docs/H3导演思考.md` into list of (scene_num_str, heading_line, scene_body)."""
    matches = list(re.finditer(r"(?m)^##\s+场\s*(\d{1,2})\b.*$", md_text))
    scenes: List[Tuple[str, str, str]] = []
    for idx, m in enumerate(matches):
        snum = f"{int(m.group(1)):02d}"
        start = m.start()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(md_text)
        scenes.append((snum, m.group(0).strip(), md_text[start:end]))
    return scenes


def parse_scene_shots(scene_body: str) -> List[Dict[str, str]]:
    """Parse 6-column director shot table rows inside a scene."""
    shots: List[Dict[str, str]] = []
    in_fence = False
    for line in scene_body.splitlines():
        s = line.strip()
        if s.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence or not s.startswith("|"):
            continue
        # Split markdown table row cleanly
        parts = [c.strip() for c in s.strip("|").split("|")]
        if len(parts) < 6:
            continue
        col0 = re.sub(r"[`*]", "", parts[0]).strip()
        if not re.fullmatch(r"\d{1,3}", col0):
            continue
        shots.append(
            {
                "num_raw": col0,
                "num": int(col0),
                "visual": parts[1],
                "camera_comp": parts[2],
                "movement": parts[3],
                "sound": parts[4],
                "acting": parts[5],
            }
        )
    return shots


def extract_comp_citations(cell_text: str) -> List[Tuple[str, str]]:
    """Extract (code, following_label) pairs for C[1-5]-NN from column 3."""
    results: List[Tuple[str, str]] = []
    for m in re.finditer(r"(?<![A-Za-z0-9])(C\d-\d{2})(?![A-Za-z0-9])", cell_text):
        code = m.group(1)
        tail = cell_text[m.end() : m.end() + 24]
        # Take immediate Chinese/English label before punctuation/separator
        lm = re.match(r"[\s·：:]*([A-Za-z0-9\u4e00-\u9fff/＋+ -]{1,18}?)(?=$|[`（(：:，,。；;＋+<|])", tail)
        label = lm.group(1).strip() if lm else ""
        # Trim trailing single punctuation
        label = re.sub(r"[＋+\s]+$", "", label)
        results.append((code, label))
    return results


def extract_move_citations(cell_text: str) -> List[Tuple[str, str]]:
    """Extract (code, nearby_label) pairs for 01–48 from column 4 (movement column only, never seconds/ratios)."""
    results: List[Tuple[str, str]] = []
    # Mask time/angle/focal/percentage numbers so `0.5s`, `15°`, `35mm`, `00:12` never confuse move IDs
    cleaned = re.sub(r"\d{1,2}:\d{2}(?:\.\d+)?", " ", cell_text)
    cleaned = re.sub(r"\d+(?:\.\d+)?\s*(?:秒|s\b|mm|毫米|度|°|%|厘米|cm|米|m\b|拍|次|步)", " ", cleaned, flags=re.IGNORECASE)

    seen_spans: List[Tuple[int, int]] = []
    # Pattern A: backticked or parenthesized or arrow-joined 2-digit codes e.g. `09 移焦`, (`04`), (`33 → 34`), (`44 + 09`)
    for m in re.finditer(r"(?<![A-Za-z0-9.\-])(\d{2})(?![A-Za-z0-9.\-])", cleaned):
        code = m.group(1)
        # Only consider 01..99 codes that look like move citations (either accompanied by move label, backtick, paren, arrow, or start of cell)
        before = cleaned[max(0, m.start() - 16) : m.start()]
        after = cleaned[m.end() : min(len(cleaned), m.end() + 22)]
        # Ignore patterns like "拍04", "编号 04", "01..07", "2026"
        if re.search(r"(?:拍|编号|镜|场|第)\s*$", before):
            continue
        if re.match(r"^\s*\.\.", after):
            continue
        has_marker = (
            bool(re.search(r"[`（(→+＋/、]\s*$", before))
            or bool(re.match(r"^\s*[\u4e00-\u9fffA-Za-z]", after))
            or m.start() == 0
        )
        if not has_marker:
            continue
        seen_spans.append((m.start(), m.end()))
        # Grab label from after (e.g. `09 焦点转移`) or immediately before paren (e.g. `过肩缓移贴近（15）`).
        # For multi-code parens like `前景微视差缓推＋移焦（44 + 09）`, take the full phrase before `(` so
        # `44` isn't mismatched solely against `移焦`.
        label = ""
        am = re.match(r"[\s·：:]*([\u4e00-\u9fffA-Za-z/]{2,14}?)(?=$|[`）)：:，,。；;＋+→<|])", after)
        if am:
            label = am.group(1).strip()
        else:
            # Find nearest opening paren before this match if code sits inside `（...）`
            open_paren_idx = max(before.rfind("（"), before.rfind("("))
            if open_paren_idx != -1:
                abs_open = max(0, m.start() - 16) + open_paren_idx
                pre_paren = cleaned[max(0, abs_open - 28) : abs_open]
                pm = re.search(r"([\u4e00-\u9fffA-Za-z/＋+·\-]{2,26}?)\s*$", pre_paren)
                if pm:
                    label = pm.group(1).strip()
            else:
                bm = re.search(r"([\u4e00-\u9fffA-Za-z/]{2,14}?)[`\s]*$", before)
                if bm:
                    label = bm.group(1).strip()
        results.append((code, label))
    return results


def is_empty_shell_movement(cell_text: str) -> bool:
    """Reject empty-shell citations like '采用09，极具电影感' with no real trigger/path/landing cues."""
    stripped = re.sub(r"[`（）()【】\[\]\s·：:，,。；;→+＋\-0-9A-Za-z]+", "", cell_text)
    if len(stripped) < 14:
        return True
    vague_only = re.compile(r"^(?:采用|使用|运用)?[\u4e00-\u9fff]{2,8}(?:极具|充满|增强|营造)?(?:电影感|氛围感|高级感|张力|视觉冲击)?$")
    if vague_only.match(stripped):
        return True
    concrete_cues = re.compile(
        r"随|听见|听到|说完|开口|闭唇|落|停稳|稳停|定格|切|移至|滑向|滑开|拉近|拉远|后拉|推至|推向|前推|上摇|下摇|仰摇|俯摇|横移|右移|左移|绕至|绕过|跟|聚焦|移焦|虚化|清晰|露出|揭示|进入|起身|落座|蹲|转身|抬眼|低头|眼神|视线|焦点|镜面|倒影|甩"
    )
    return not bool(concrete_cues.search(cell_text))


def validate_draft_file(
    draft_path: Path,
    scene_num: str,
    max_shot_num: int,
    masters: Dict[str, str],
    comps: Dict[str, str],
    scenarios: Dict[str, str],
) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []
    if not draft_path.exists():
        warnings.append(
            f"[场{scene_num}] 未找到对应案头草稿 `{draft_path.name}`（按规范动笔前应先落盘案头草稿并绑定 1–3 套 M01–M29 大师拍法）。"
        )
        return errors, warnings

    txt = draft_path.read_text(encoding="utf-8")

    # Verify M01-M29 citations exist, match dictionary, and bind to valid in-scene shot numbers
    cited_m: List[str] = []
    for m in re.finditer(r"(?<![A-Za-z0-9])(M\d{2})(?![A-Za-z0-9])", txt):
        code = m.group(1)
        if code not in masters:
            errors.append(f"[场{scene_num} 案头草稿] 出现不存在的大师拍法编号 `{code}`（真源字典为 M01–M29）。")
            continue
        if code not in cited_m:
            cited_m.append(code)
        # Check immediate label if written directly after code
        tail = txt[m.end() : m.end() + 22]
        lm = re.match(r"[`*\s·：:]*([\u4e00-\u9fff]{2,12}?)(?=$|[`（(：:，,。；;＋+→<|])", tail)
        if lm and not name_matches_dict(code, lm.group(1), masters[code], {}):
            # Only flag if it clearly looks like a title (not prose like '与' or '在')
            cand = lm.group(1)
            if not re.match(r"^(?:与|和|及|的|在|落|用|防|全|套|招|章法|拍法|思路)", cand):
                warnings.append(
                    f"[场{scene_num} 案头草稿] 大师编号 `{code}` 后标注「{cand}」，字典正名为「{masters[code]}」，请核对是否标错号。"
                )

    # Expand range notation like `M26–M29`
    for rm in re.finditer(r"(?<![A-Za-z0-9])M(\d{2})\s*[–—\-~至]\s*M?(\d{2})(?![A-Za-z0-9])", txt):
        a, b = int(rm.group(1)), int(rm.group(2))
        for k in range(a, b + 1):
            c = f"M{k:02d}"
            if c in masters and c not in cited_m:
                cited_m.append(c)

    if not cited_m:
        errors.append(f"[场{scene_num} 案头草稿] 未选用任何大师拍法（须从 M01–M29 选用 1–3 套并绑定至本场具体拍号）。")
    else:
        # Check that at least the declared master section binds Mxx to concrete valid shot numbers (1..max_shot_num)
        bound_m: Set[str] = set()
        for line in txt.splitlines():
            m_in_line = re.findall(r"(?<![A-Za-z0-9])(M\d{2})(?![A-Za-z0-9])", line)
            if not m_in_line:
                continue
            shot_refs = re.findall(r"(?:拍|编号|镜)\s*0?(\d{1,2})", line)
            if shot_refs:
                for sr in shot_refs:
                    sn = int(sr)
                    if max_shot_num > 0 and not (1 <= sn <= max_shot_num):
                        errors.append(
                            f"[场{scene_num} 案头草稿] 大师拍法绑定了超出本场范围的拍号 `拍{sn:02d}`（本场正式表仅 `01..{max_shot_num:02d}`）。"
                        )
                    else:
                        bound_m.update(m_in_line)
        if max_shot_num >= 4 and not bound_m:
            errors.append(
                f"[场{scene_num} 案头草稿] 选用了大师拍法 {', '.join(cited_m[:4])}，但未绑定到本场正式表具体拍号（如 `{cited_m[0]} → 拍03/04：具体画面效果`），防止只喊口号不落地。"
            )

    # Verify any C codes in draft against 80-composition dictionary
    for m in re.finditer(r"(?<![A-Za-z0-9])(C\d-\d{2})(?![A-Za-z0-9])", txt):
        code = m.group(1)
        if code not in comps:
            errors.append(f"[场{scene_num} 案头草稿] 出现不存在的构图编号 `{code}`。")
            continue
        tail = txt[m.end() : m.end() + 20]
        lm = re.match(r"[\s·：:]*([\u4e00-\u9fff]{2,12}?)(?=$|[`（(：:，,。；;＋+/→<|])", tail)
        if lm and not name_matches_dict(code, lm.group(1), comps[code], COMPOSITION_ALIASES):
            errors.append(
                f"[场{scene_num} 案头草稿] 构图编号 `{code}` 与标注名「{lm.group(1)}」不符（真源字典 `{code}` =「{comps[code]}」），疑似未翻库瞎编。"
            )

    # Verify any Q codes in draft against 17-scenario dictionary
    for m in re.finditer(r"(?<![A-Za-z0-9])(Q\d{2})(?![A-Za-z0-9])", txt):
        code = m.group(1)
        if code not in scenarios:
            errors.append(f"[场{scene_num} 案头草稿] 出现不存在的情境编号 `{code}`（真源字典为 Q01–Q17）。")
            continue
        tail = txt[m.end() : m.end() + 20]
        lm = re.match(r"[`*\s·：:]*([\u4e00-\u9fff]{2,12}?)(?=$|[`（(：:，,。；;＋+/→<|])", tail)
        if lm and not name_matches_dict(code, lm.group(1), scenarios[code], {}):
            cand = lm.group(1)
            if not re.match(r"^(?:与|和|及|的|在|落|用|按|主|辅|情|场)", cand):
                warnings.append(
                    f"[场{scene_num} 案头草稿] 情境编号 `{code}` 后标注「{cand}」，字典正名为「{scenarios[code]}」，请核对是否标错号。"
                )

    return errors, warnings


def validate_plan(
    plan_md: Path,
    ref_dir: Path,
    draft_dir: Optional[Path] = None,
    target_scene: Optional[str] = None,
    skip_draft: bool = False,
) -> Tuple[List[str], List[str], Dict[str, List[str]]]:
    errors: List[str] = []
    warnings: List[str] = []
    scene_creative_moves: Dict[str, List[str]] = {}

    masters, moves, comps, scenarios, dict_errors = load_dictionaries(ref_dir)
    if dict_errors:
        return dict_errors, warnings, scene_creative_moves

    md_text = plan_md.read_text(encoding="utf-8")
    scenes = split_scenes(md_text)
    if not scenes:
        errors.append("未检测到场次二级标题（须按 `## 场01　...`、`## 场02　...` 格式编写）。")
        return errors, warnings, scene_creative_moves

    if target_scene:
        norm_target = f"{int(re.sub(r'[^0-9]', '', target_scene)):02d}"
        scenes = [s for s in scenes if s[0] == norm_target]
        if not scenes:
            errors.append(f"未在 `{plan_md.name}` 中找到指定场次 `场{norm_target}`。")
            return errors, warnings, scene_creative_moves

    eff_draft_dir = draft_dir or (plan_md.parent / "tmp")

    for snum, heading, sbody in scenes:
        # 1. Asset whitelist presence
        if "资产白名单" not in sbody:
            errors.append(f"[场{snum}] 缺少「本场已看图锁定资产白名单」区块。")

        # 2. Pacing curve & beat pacing tier check
        has_pacing_curve = bool(re.search(r"节奏曲线|节奏弧线|节奏骨架|节奏控制|整场节奏|全场景节奏|节奏起伏", sbody))
        if not has_pacing_curve:
            errors.append(f"[场{snum}] 缺少整场「节奏曲线/节奏弧线」声明，请明确本场起承转合的快慢起伏。")

        beats = re.findall(r"(?m)^####\s+节拍[^\n]+$", sbody)
        if not beats:
            warnings.append(f"[场{snum}] 未检测到 `#### 节拍...` 分节标题，建议按戏剧节拍分段并标明节奏档位。")
        else:
            missing_beat_tier = [
                b for b in beats
                if not re.search(r"T[123]|轻快过场|慢压蓄势|快促升级|重击骤停|回落余波|节奏[：:]|配速[：:]", b)
            ]
            if missing_beat_tier:
                errors.append(
                    f"[场{snum}] 有 {len(missing_beat_tier)} 个节拍标题未标明配速/节奏档位（示例：`{missing_beat_tier[0][:50]}`）。"
                )

        # 3. Parse shots and verify 01..N continuity
        shots = parse_scene_shots(sbody)
        if not shots:
            errors.append(f"[场{snum}] 未解析到六列表镜头行（编号 `01..N`）。")
            continue

        expected_nums = list(range(1, len(shots) + 1))
        actual_nums = [sh["num"] for sh in shots]
        if actual_nums != expected_nums:
            errors.append(
                f"[场{snum}] 镜头编号未从 `01` 连续递增（实际：{actual_nums}；期望：{expected_nums}）。"
            )

        # Check explicit user static exemption (never self-granted by AI)
        has_user_static_exempt = bool(
            re.search(r"用户(?:明示|指定|确认|拍板)[^。\n]{0,20}(?:静观|全固定|豁免)", sbody)
        )

        creative_shots: List[Tuple[int, List[str]]] = []
        adv_comp_shots: List[Tuple[int, List[str]]] = []
        used_creative_codes: List[str] = []

        for sh in shots:
            sn = sh["num"]
            # Check engineering tag leak in director table
            if re.search(r"(?<![A-Za-z0-9])CAM-[A-Z0-9-]+(?![A-Za-z0-9])", sh["camera_comp"] + " " + sh["movement"]):
                warnings.append(f"[场{snum} 拍{sn:02d}] 导演思考正式表混入了下游工程机位编号 `CAM-X`，建议保持纯导演视角描述。")

            # Validate C codes in column 3 against 80-composition dictionary
            comp_cites = extract_comp_citations(sh["camera_comp"])
            valid_adv_here: List[str] = []
            for ccode, clabel in comp_cites:
                if ccode not in comps:
                    errors.append(f"[场{snum} 拍{sn:02d}] 构图编号 `{ccode}` 不存在（真源字典为 C1-01..C5-16）。")
                else:
                    if clabel and not name_matches_dict(ccode, clabel, comps[ccode], COMPOSITION_ALIASES):
                        errors.append(
                            f"[场{snum} 拍{sn:02d}] 构图编号 `{ccode}` 与所写名称「{clabel}」不符（真源字典 `{ccode}` =「{comps[ccode]}」），请实查《电影构图武器库.md》修正。"
                        )
                    elif ccode.startswith(("C2-", "C3-", "C4-", "C5-")):
                        # Must include concrete placement/framing description, not bare code
                        if len(re.sub(r"[`\sA-Za-z0-9\-·:：]+", "", sh["camera_comp"])) >= 14:
                            valid_adv_here.append(ccode)
                        else:
                            warnings.append(f"[场{snum} 拍{sn:02d}] 仅贴了构图编号 `{ccode}`，缺少具体前景/落位说明。")
            if valid_adv_here:
                adv_comp_shots.append((sn, valid_adv_here))

            # Validate 01-48 move codes in column 4 against 48-move dictionary
            move_cites = extract_move_citations(sh["movement"])
            valid_creative_here: List[str] = []
            for mcode, mlabel in move_cites:
                if mcode not in moves:
                    errors.append(f"[场{snum} 拍{sn:02d}] 运镜编号 `{mcode}` 不存在（真源字典为 01–48）。")
                    continue
                if mlabel and not name_matches_dict(mcode, mlabel, moves[mcode], MOVE_ALIASES):
                    # Avoid false-firing if preceding word is generic prose like "硬切至" or "停稳后"
                    if not re.search(r"硬切|停稳|保持|随后|触发|匹配|接|转|由|从|至|到", mlabel):
                        errors.append(
                            f"[场{snum} 拍{sn:02d}] 运镜编号 `{mcode}` 与所写名称「{mlabel}」不符（真源字典 `{mcode}` =「{moves[mcode]}」），请实查《导演视听武器与选型总表.md》修正。"
                        )
                        continue
                # Check if this move counts toward creative dynamic/in-shot quota
                if mcode not in STATIC_MOVE_CODES and mcode not in MICRO_MOVE_CODES and mcode not in NON_CAMERA_MOVE_CODES:
                    if is_empty_shell_movement(sh["movement"]):
                        errors.append(
                            f"[场{snum} 拍{sn:02d}] 运镜列仅贴了编号 `{mcode}` 但缺少具体触发、路径与落幅描写（空壳贴号不计分）。"
                        )
                    else:
                        if mcode not in valid_creative_here:
                            valid_creative_here.append(mcode)
                        if mcode not in used_creative_codes:
                            used_creative_codes.append(mcode)

            if valid_creative_here:
                creative_shots.append((sn, valid_creative_here))

            # Single-row dialogue overload guard (prevent cramming 2-turn long dialogue into 1 shot row)
            quotes = re.findall(r"[“\"「]([^”\"」]+)[”\"」]", sh["acting"])
            cjk_in_quotes = sum(len(re.findall(r"[\u4e00-\u9fff]", q)) for q in quotes)
            if cjk_in_quotes > 40:
                warnings.append(
                    f"[场{snum} 拍{sn:02d}] 单行台词达 {cjk_in_quotes} 字（建议 ≤30–40 字），下游可能单镜超载或吞动作，请评估是否拆拍。"
                )

        scene_creative_moves[snum] = used_creative_codes

        # 4. Per-scene quota checks (only for regular scenes >=4 shots without user static exemption)
        if len(shots) >= 4 and not has_user_static_exempt:
            if len(creative_shots) < 2:
                errors.append(
                    f"[场{snum}] 共 {len(shots)} 拍（常规场 ≥4 拍），但有效非硬切创意运镜/一镜切人仅 {len(creative_shots)} 拍（硬门槛 ≥2 拍、目标 3 拍；不含 `35/43/44/45/32/42` 与普通硬切，同拍多号只计 1 拍），请翻阅全量 48 运镜表补足。"
                )
            elif len(creative_shots) == 2 and len(shots) >= 7:
                warnings.append(
                    f"[场{snum}] 共 {len(shots)} 拍，当前有效非硬切创意运镜为 2 拍（已过最低门槛，建议在戏眼/转折处争取 3 拍以上拉开层次）。"
                )

            if not adv_comp_shots:
                errors.append(
                    f"[场{snum}] 共 {len(shots)} 拍，未在构图列真实落地任何 `C2–C5` 高级构图（须从《电影构图武器库.md》结合底图硬件为转折与戏眼选配，禁止全场只用基础构图敷衍）。"
                )
            elif len(adv_comp_shots) == 1 and len(shots) >= 6:
                warnings.append(
                    f"[场{snum}] 共 {len(shots)} 拍，仅 1 拍使用了 `C2–C5` 标志性构图（建议转折与戏眼处精准选用 2–4 个贴合底图的构图）。"
                )

        # 5. Draft validation (M01-M29 binding)
        if not skip_draft:
            draft_path = eff_draft_dir / f"场{snum}_导演案头思考.md"
            d_err, d_warn = validate_draft_file(draft_path, snum, len(shots), masters, comps, scenarios)
            errors.extend(d_err)
            warnings.extend(d_warn)

    # 6. Multi-scene cross-scene move diversity reminder
    if len(scene_creative_moves) >= 2:
        non_empty = [set(v) for v in scene_creative_moves.values() if v]
        if len(non_empty) >= 2:
            common = set.intersection(*non_empty)
            all_used = set.union(*non_empty)
            if len(common) >= 2 and len(all_used) <= len(common) + 1:
                warnings.append(
                    f"跨场运镜去重提醒：本集多场次高频复用同一组手法（{', '.join(sorted(common))}），如非刻意母题呼应，建议从 48 运镜全量库中换招拉开场际差异。"
                )

    return errors, warnings, scene_creative_moves


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate docs/H3导演思考.md against all 4 director-thinking reference libraries."
    )
    parser.add_argument("plan_md", type=Path, help="Path to docs/H3导演思考.md")
    parser.add_argument(
        "--draft-dir",
        type=Path,
        default=None,
        help="Directory containing 场NN_导演案头思考.md (default: <plan_md.parent>/tmp)",
    )
    parser.add_argument("--scene", type=str, default=None, help="Only validate one scene (e.g. 01 or 场01)")
    parser.add_argument("--no-draft", action="store_true", help="Skip checking docs/tmp/场NN_导演案头思考.md")
    args = parser.parse_args()

    if not args.plan_md.exists():
        print(f"[FAIL] 导演思考文件不存在：{args.plan_md}", file=sys.stderr)
        return 1

    ref_dir = Path(__file__).resolve().parent.parent / "references"
    errors, warnings, scene_moves = validate_plan(
        args.plan_md, ref_dir, args.draft_dir, args.scene, args.no_draft
    )

    print(f"File: {args.plan_md}")
    if scene_moves:
        summary = " | ".join(
            f"场{sn}: {','.join(codes) if codes else '无'}" for sn, codes in sorted(scene_moves.items())
        )
        print(f"CreativeMoves: {summary}")

    if errors:
        print(f"\nERRORS ({len(errors)}):")
        for i, e in enumerate(errors, 1):
            print(f"  {i}. {e}")
    if warnings:
        print(f"\nWARNINGS ({len(warnings)}):")
        for i, w in enumerate(warnings, 1):
            print(f"  {i}. {w}")

    if errors:
        print("\nRESULT: FAIL")
        return 1
    print("\nRESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
