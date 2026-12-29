#!/usr/bin/env python3
"""Deterministic validator for `docs/H3导演思考.md` and `docs/场NN_导演思考与核查.md` (v2) / `docs/tmp/场NN_导演案头思考.md` (v1 legacy).

按场次识别版本。v3 表格与 v5、v4 纵向卡片校验正式稿结构，无需知识库及核查稿。
- **v2 scenes** (marked with `<!-- director-plan: v2 -->` or paired with `docs/场NN_导演思考与核查.md`):
  1. Loads ALL 4 ground-truth reference libraries (`29 M / 48 Moves / 80 Compositions / 17 Q`) with duplicate/missing/extra checks.
  2. Parses ONLY exact 6- to 9-column director shot tables (header + separator verified, escaped `\|` supported) and stable beat IDs (`B01`, `B02`, ...).
  3. Enforces cross-file **bidirectional set reconciliation** between `docs/场NN_导演思考与核查.md` (`采用` slot) and `docs/H3导演思考.md` (exact scene, beat, shot, and column) — catching both unimplemented promises and secret swaps/additions!
  4. Validates `淘汰` (rejected alternatives) strictly against dictionaries without mixing into adopted counts; requires a substantially different viable alternative on `T3` beats.
  5. Enforces per-`M` individual shot binding + visible effect (even on 1–3 shot scenes), adjacent cut-point pairs (`02→03` valid, `02→04` ERROR), structured static-exemption approval (immune to conditional sentences), episode-opening 0–3s hook (when marked), and non-empty concrete evidence (rejects bare checkboxes / placeholders).
  6. Leaves camera motion / static ratios entirely to director intent in v2 (no minimum dynamic-shot count and no push-shot count warning); emits only a gentle WARN when a ≥4-shot v2 scene uses zero `C2–C5` compositions (legacy v1 baseline checks preserved).
- **v1 legacy scenes** (e.g. read-only `第24集` without v2 marker or v2 audit file):
  Preserves legacy validation against `docs/tmp/场NN_导演案头思考.md` so historical regression baselines remain reproducible.

Standard library only. Exit code 0 = PASS (warnings allowed), 1 = FAIL (errors found).
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple


sys.path.insert(0, str(Path(__file__).resolve().parent))
from director_cards import MARK, TITLE, read_cards, dialogue_errors

# Camera move taxonomy (all 48 entries explicitly accounted for)
STATIC_MOVE_CODES = {"35"}
MICRO_MOVE_CODES = {"43", "44", "45"}
NON_CAMERA_MOVE_CODES = {"32", "42"}  # 32 insert, 42 callback
EDITING_TRANSITION_CODES = {"40"}  # 40 match-on-action editing transition (not in-camera movement)
# Semantic motion buckets (for accurate per-shot classification with compound citations like `09+03` or `31+43`)
OPTICAL_MOVE_CODES = {"08", "09", "14", "26"}  # 08 Dolly Zoom involves both body move and zoom
CAMERA_BODY_MOVE_CODES = {
    "01", "02", "03", "04", "05", "06", "07", "08", "10", "12",
    "13", "15", "16", "17", "19", "20", "21", "22", "27", "28",
    "29", "30", "33", "34", "36", "37", "38", "39", "41", "43",
    "44", "45", "46", "47", "48",
}
FRAMING_OR_EDIT_ATTR_CODES = {"11", "18", "23", "24", "25", "31", "32", "40", "42"}


def classify_shot_motion(move_codes: Set[str]) -> str:
    """Classify a single shot's motion channel from its cited move codes.

    Compound citations prioritize physical camera-body movement (`09+03`, `31+43` -> `body_move`),
    then optical change (`09`, `14`, `26` -> `optical`), then explicit static hold (`35` -> `static`),
    and keep pure POV/angle/framing/editing attributes separate (`attr_only`) instead of calling them motion.
    """
    if move_codes & CAMERA_BODY_MOVE_CODES:
        return "body_move"
    if move_codes & OPTICAL_MOVE_CODES:
        return "optical"
    if move_codes & STATIC_MOVE_CODES:
        return "static"
    if move_codes & FRAMING_OR_EDIT_ATTR_CODES:
        return "attr_only"
    return "unspecified"

# Explicit aliases for all 80 compositions (no fuzzy 2-char bigram guessing)
COMPOSITION_ALIASES: Dict[str, List[str]] = {
    "C1-01": ["居中对称", "居中", "对称"],
    "C1-02": ["三分法", "三分", "井字"],
    "C1-03": ["引导线", "视觉引导"],
    "C1-04": ["对角线", "斜线构图"],
    "C1-05": ["框架式", "框架", "框中框"],
    "C1-06": ["留白", "正向留白"],
    "C1-07": ["前景遮挡", "遮挡构图"],
    "C1-08": ["层次纵深", "纵深", "三层纵深"],
    "C1-09": ["低机位仰拍", "低机位", "仰拍"],
    "C1-10": ["高机位俯拍", "高机位", "俯拍"],
    "C1-11": ["过肩镜头", "过肩", "OTS"],
    "C1-12": ["双人平衡", "紧双人平衡", "双人"],
    "C1-13": ["单人特写", "特写", "干净单人", "Clean Single"],
    "C1-14": ["环境人像"],
    "C1-15": ["运动跟拍", "跟拍构图"],
    "C1-16": ["负空间极简", "负空间", "极简"],
    "C2-01": ["压迫边角", "边角", "象限构图"],
    "C2-02": ["镜面分裂", "镜面", "镜像分裂"],
    "C2-03": ["窄缝窥视", "门缝窥视", "窄缝", "窥视"],
    "C2-04": ["遮半失衡", "遮半", "半脸"],
    "C2-05": ["倒影主叙", "倒影"],
    "C2-06": ["色块对撞", "色块", "冷暖对撞"],
    "C2-07": ["影子先行", "影子", "投影"],
    "C2-08": ["玻璃阻隔", "隔玻璃", "玻璃"],
    "C2-09": ["环形包围", "包围"],
    "C2-10": ["贴地掠行", "贴地"],
    "C2-11": ["失焦情绪", "失焦", "柔焦"],
    "C2-12": ["局部肢体", "局部", "肢体"],
    "C2-13": ["群像割裂", "立柱切开", "割裂"],
    "C2-14": ["曲面扭转", "鱼眼", "猫眼", "曲面"],
    "C2-15": ["逆光剪影群", "逆光剪影", "剪影"],
    "C2-16": ["顶部压顶", "压顶", "头顶大留白"],
    "C3-01": ["门轴偏置", "门洞偏置", "幕口偏置", "门轴", "隔断与门洞偏置框景"],
    "C3-02": ["回望断点", "回望"],
    "C3-03": ["夹层观察", "夹层", "栏杆夹层"],
    "C3-04": ["余光联结", "余光"],
    "C3-05": ["临界跨步", "跨步", "门槛跨步"],
    "C3-06": ["光缝塑形", "光缝", "窄光"],
    "C3-07": ["末端守望", "末端", "尽头守望"],
    "C3-08": ["斜面静置", "斜面", "倾斜静置"],
    "C3-09": ["反向通道人像", "反向通道", "逆向人流"],
    "C3-10": ["双层窗景", "双层窗"],
    "C3-11": ["侧坐失衡", "侧坐", "偏坐"],
    "C3-12": ["近远对峙", "近远"],
    "C3-13": ["群体裂口", "裂口", "人群缝隙"],
    "C3-14": ["轮廓贴边", "贴边", "画边探入"],
    "C3-15": ["远近同框异步", "远近同框", "异步同框"],
    "C3-16": ["暗场聚点", "聚点", "追光聚点"],
    "C4-01": ["弧线包抄", "包抄"],
    "C4-02": ["断层跃迁", "跃迁"],
    "C4-03": ["交叉火线", "火线"],
    "C4-04": ["甩尾切入", "甩尾"],
    "C4-05": ["坠物压境", "坠物"],
    "C4-06": ["双轴冲撞", "冲撞"],
    "C4-07": ["掩体探身", "探身"],
    "C4-08": ["旋身反制", "旋身"],
    "C4-09": ["爆点后撤", "后撤"],
    "C4-10": ["窄巷夹击", "夹击"],
    "C4-11": ["临空摆荡", "摆荡"],
    "C4-12": ["回身格挡", "格挡"],
    "C4-13": ["烟幕突穿", "突穿"],
    "C4-14": ["碎面追影", "碎面"],
    "C4-15": ["错位扑袭", "扑袭"],
    "C4-16": ["尾迹疾撤", "疾撤"],
    "C5-01": ["消失点压缩", "消失点", "单点透视"],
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
    "C5-12": ["冷暖断层", "冷暖对比"],
    "C5-13": ["远端微主体", "微主体", "大景孤影"],
    "C5-14": ["纵深回望", "长廊回望"],
    "C5-15": ["多点视线牵引", "多点视线", "视线牵引"],
    "C5-16": ["边缘悬停", "悬停"],
}

MOVE_ALIASES: Dict[str, List[str]] = {
    "01": ["情绪缓推", "缓推", "前推", "Dolly In"],
    "02": ["后拉揭示", "后拉", "缓拉", "拉远", "Pull Back"],
    "03": ["水平横摇", "横移扫景", "横摇", "扫景", "Pan", "Truck"],
    "04": ["平行跟拍", "平行横跟", "侧跟", "跟移", "横移随行", "随行", "Side Tracking"],
    "05": ["背面跟拍", "背跟", "Follow Behind"],
    "06": ["升/降镜展开", "升/降镜", "升镜", "降镜", "缓升", "缓降", "升降", "Crane", "Boom"],
    "07": ["人物环绕高光", "人物环绕", "环绕", "半环绕", "360°环绕", "Orbit"],
    "08": ["希区柯克变焦", "希区柯克", "Dolly Zoom"],
    "09": ["焦点转移", "移焦", "切焦", "Rack Focus"],
    "10": ["高空俯冲拉升", "高空俯冲", "俯冲", "拉升", "Aerial"],
    "11": ["人物第一人称主观", "第一人称", "主观", "POV"],
    "12": ["连续长镜头", "长镜头", "一镜到底", "Oner", "One-Take"],
    "13": ["纪实手持跟拍", "纪实手持", "手持", "手摇", "呼吸手持", "Handheld"],
    "14": ["急变焦冲击", "急变焦", "Crash Zoom"],
    "15": ["过肩缓移对峙", "过肩缓移", "过肩", "OTS"],
    "16": ["高速同步跟拍", "高速跟拍", "High-Speed Track"],
    "17": ["失控晃动主观", "晃动主观", "Disoriented POV"],
    "18": ["有意双镜越轴", "有意越轴", "双镜越轴", "越轴", "Axis Shift"],
    "19": ["甩镜转场", "甩镜", "急甩", "Whip Pan"],
    "20": ["摇镜揭示", "横摇揭示", "摇镜", "Pan Reveal"],
    "21": ["垂直仰/俯摇", "垂直仰摇", "垂直俯摇", "仰摇", "俯摇", "垂直摇", "上摇", "下摇", "Tilt Reveal"],
    "22": ["低角度仰拍缓推", "低角度仰拍", "低角仰拍", "微仰", "仰拍", "Low Angle"],
    "23": ["高角度俯拍下压", "高角度俯拍", "高位俯拍", "垂直顶拍", "俯拍", "High Angle"],
    "24": ["荷兰角倾斜", "荷兰角", "倾斜", "Dutch Angle"],
    "25": ["前景遮挡窥视", "遮挡窥视", "门缝窥视", "窥视", "猫眼", "鱼眼", "Voyeur"],
    "26": ["纯变焦推/拉", "纯变焦", "光学变焦", "变焦", "Optical Zoom"],
    "27": ["长焦远距横移", "长焦横移", "Telephoto Truck"],
    "28": ["广角贴近急推", "广角急推", "急推", "Wide Push"],
    "29": ["凝滞慢速环绕", "子弹时间", "慢速环绕", "Bullet Time"],
    "30": ["坠落失重主观", "坠落主观", "Falling POV"],
    "31": ["镜面/玻璃反射", "镜面反射", "玻璃反射", "镜面", "Reflection"],
    "32": ["氛围空镜与细节留白", "氛围空镜", "细节留白", "空镜", "Atmospheric Insert"],
    "33": ["遮挡横移揭示", "遮挡横移", "横移揭示", "滑开遮挡", "Parallax Reveal"],
    "34": ["短弧跟收正面", "短弧跟收", "短弧", "半弧", "收正", "Short Arc"],
    "35": ["定机等入画/留白", "定机", "固定机位", "固定", "Static Hold"],
    "36": ["微距/物件穿行", "微距穿行", "物件穿行", "FPV", "Macro FPV"],
    "37": ["前导退跟", "退跟", "前导", "Leading Tracking"],
    "38": ["起身/落座垂直随动", "垂直随动", "起身随动", "落座随动", "下蹲垂直随动", "Pedestal Sync"],
    "39": ["遮挡滑切转场", "遮挡滑切", "滑切", "Occlusion Wipe"],
    "40": ["匹配运动转场", "匹配运动", "动作匹配", "动作中段匹配", "Match-on-Action"],
    "41": ["视线引导摇移", "视线摇移", "视线引导", "Eyeline"],
    "42": ["同构图回环", "同构图", "回环", "Composition Callback"],
    "43": ["极缓微推", "微推", "冰川缓推", "Slow Creep-In"],
    "44": ["前景微视差缓移", "前景微视差", "微视差", "Subtle Parallax"],
    "45": ["坐姿微弧缓移", "坐姿微弧", "微弧", "微摇", "Micro-Arc"],
    "46": ["蟹行切入", "蟹行", "斜切", "Crab Shot"],
    "47": ["索诺里绑身镜头", "索诺里", "绑身", "SnorriCam"],
    "48": ["节拍甩镜对切", "节拍甩镜", "乒乓甩", "甩镜对切", "Whip Pan Ping-Pong"],
}


def load_dictionaries(ref_dir: Path) -> Tuple[Dict[str, str], Dict[str, str], Dict[str, str], Dict[str, str], List[str]]:
    """Parse all 4 ground-truth reference libraries and check completeness (no duplicates, missing, or extra codes)."""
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
        extra_m = sorted(set(masters) - expected_m)
        if missing_m:
            dict_errors.append(f"字典错误：大师库缺少编号 {', '.join(missing_m)}")
        if extra_m:
            dict_errors.append(f"字典错误：大师库出现多余编号 {', '.join(extra_m)}")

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
        extra_mv = sorted(set(moves) - expected_mv)
        if missing_mv:
            dict_errors.append(f"字典错误：运镜总表缺少编号 {', '.join(missing_mv)}")
        if extra_mv:
            dict_errors.append(f"字典错误：运镜总表出现多余编号 {', '.join(extra_mv)}")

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
        extra_c = sorted(set(comps) - expected_c)
        if missing_c:
            dict_errors.append(f"字典错误：构图武器库缺少编号 {', '.join(missing_c[:10])}")
        if extra_c:
            dict_errors.append(f"字典错误：构图武器库出现多余编号 {', '.join(extra_c[:10])}")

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
        extra_q = sorted(set(scenarios) - expected_q)
        if missing_q:
            dict_errors.append(f"字典错误：情境库缺少编号 {', '.join(missing_q)}")
        if extra_q:
            dict_errors.append(f"字典错误：情境库出现多余编号 {', '.join(extra_q)}")

    return masters, moves, comps, scenarios, dict_errors


def strip_parens(name: str) -> str:
    return re.sub(r"[（(][^）)]*[）)]", "", name).strip()


def name_matches_dict(code: str, cited_name: str, dict_name: str, aliases_map: Dict[str, List[str]]) -> bool:
    """Strict canonical-stem or explicit-alias verification (no fuzzy arbitrary 2-char bigram loopholes)."""
    cited_clean = strip_parens(cited_name).replace("构图", "").replace("镜头", "").strip()
    if not cited_clean or len(cited_clean) < 2:
        return True
    dict_clean = strip_parens(dict_name).replace("构图", "").replace("镜头", "").strip()

    # 1. Direct canonical stem match (exact or full stem inclusion)
    if dict_clean == cited_clean or (len(dict_clean) >= 2 and dict_clean in cited_clean):
        return True
    if len(cited_clean) >= 3 and cited_clean in dict_clean:
        return True

    # 2. Explicit curated alias list for this exact code
    for alias in aliases_map.get(code, []):
        if alias.lower() in cited_name.lower():
            return True

    # 3. For slash-separated dictionary titles (e.g. `升/降镜` or `悬疑/惊悚` or Master names with `：` / `·`)
    sub_parts = [p.strip() for p in re.split(r"[/／·：:—\-、\s]+", dict_clean) if len(p.strip()) >= 2]
    for sp in sub_parts:
        if sp in cited_clean:
            return True
    return False


def split_md_row(line: str) -> List[str]:
    """Split a Markdown table row honoring escaped pipes `\\|`."""
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith(r"\|"):
        s = s[:-1]
    parts = re.split(r"(?<!\\)\|", s)
    return [p.replace(r"\|", "|").strip() for p in parts]


SHOT_COLUMNS = "编号|自然预估时长|使用素材|第一帧画面|画面演变|景别|机位与角度|构图与焦点|光影|运镜|声音|表演与台词|人物站位与调度|情绪与表情|剪辑切点".split("|")


def is_shot_table_header(cols: List[str]) -> bool:
    return [c.strip("*` ") for c in cols] == SHOT_COLUMNS


def is_md_separator_row(cols: List[str], expected_cols: int = 6) -> bool:
    if len(cols) != expected_cols:
        return False
    return all(bool(re.fullmatch(r":?-{2,}:?", c.replace(" ", ""))) for c in cols)


def split_scenes(md_text: str) -> Tuple[List[Tuple[str, str, str]], List[str]]:
    """Split `docs/H3导演思考.md` into scenes, flagging duplicate scene numbers."""
    errors: List[str] = []
    # Mask fenced code blocks before finding headings
    lines = md_text.splitlines(keepends=True)
    in_fence = False
    offsets: List[Tuple[int, str, str]] = []
    pos = 0
    for ln in lines:
        if ln.lstrip().startswith("```"):
            in_fence = not in_fence
        elif not in_fence:
            m = re.match(r"^##\s+场\s*(\d{1,2})\b.*$", ln)
            if m:
                snum = f"{int(m.group(1)):02d}"
                offsets.append((pos, snum, ln.strip()))
        pos += len(ln)

    scenes: List[Tuple[str, str, str]] = []
    seen_scenes: Set[str] = set()
    for idx, (start, snum, heading) in enumerate(offsets):
        end = offsets[idx + 1][0] if idx + 1 < len(offsets) else len(md_text)
        if snum in seen_scenes:
            errors.append(f"文档存在重复场次标题 `场{snum}`（`{heading}`）。")
        seen_scenes.add(snum)
        scenes.append((snum, heading, md_text[start:end]))
    return scenes, errors


def parse_scene_beats_and_shots(
    scene_body: str, snum: str, is_v2: bool
) -> Tuple[List[Dict], List[Dict], List[str]]:
    """Parse beats and ONLY canonical 6- to 9-column shot tables (ignoring code blocks and non-shot tables)."""
    beats: List[Dict] = []
    shots: List[Dict] = []
    errors: List[str] = []

    if MARK.search(scene_body):
        try:
            for row in read_cards(scene_body):
                num = row["编号"]
                shots.append(dict(
                    num_raw=num, num=int(num), beat_id="",
                    duration_seconds=float(row["自然预估时长"][:-1]), materials=row["使用素材"],
                    visual=row["第一帧画面"], evolution=row["画面演变"],
                    shot_size=row["景别"], camera_angle=row["机位与角度"],
                    composition_focus=row["构图与焦点"], lighting=row["光影"],
                    camera_comp="。".join(row[k] for k in SHOT_COLUMNS[5:9]),
                    movement=row["运镜"], sound=row["声音"], cut=row["剪辑切点"],
                ))
        except ValueError as exc:
            errors.append(f"[场{snum}] {exc}")
        return beats, shots, errors

    lines = scene_body.splitlines()
    in_fence = False
    cur_beat: Optional[Dict] = None
    in_shot_table = False
    seen_beat_ids: Set[str] = set()
    i = 0
    while i < len(lines):
        raw = lines[i]
        s = raw.strip()
        if s.startswith("```"):
            in_fence = not in_fence
            in_shot_table = False
            i += 1
            continue
        if in_fence:
            i += 1
            continue

        # Beat heading (`#### B01｜节拍一...` or legacy `#### 节拍一...`)
        bm = re.match(r"^####\s+(.+)$", s)
        if bm:
            in_shot_table = False
            title = bm.group(1).strip()
            bid_m = re.match(r"^(B\d{2})\b", title)
            bid = bid_m.group(1) if bid_m else ""
            if bid:
                if bid in seen_beat_ids:
                    errors.append(f"[场{snum}] 正式稿存在重复节拍编号 `{bid}`。")
                seen_beat_ids.add(bid)
            elif is_v2 and "节拍" in title:
                errors.append(f"[场{snum}] v2 节拍标题缺少稳定节拍号（须如 `#### B01｜节拍一：...`）：`{title[:50]}`。")
            tier_m = re.search(r"\b(T[123])\b", title)
            cur_beat = {
                "id": bid or f"LEGACY_{len(beats) + 1:02d}",
                "has_explicit_id": bool(bid),
                "title": title,
                "tier": tier_m.group(1) if tier_m else "",
                "shots": [],
            }
            beats.append(cur_beat)
            i += 1
            continue

        # Any other heading terminates an active table
        if re.match(r"^#{1,6}\s+", s):
            in_shot_table = False
            i += 1
            continue

        if s.startswith("|"):
            cols = split_md_row(s)
            if not in_shot_table:
                if cols and cols[0] in {"编号","拍号","镜号"} and any("画面" in c for c in cols) and not is_shot_table_header(cols):
                    errors.append(f"[场{snum}] 第 {i+1} 行请使用正式十五列表头 " + "|".join(SHOT_COLUMNS))
                if is_shot_table_header(cols) and i + 1 < len(lines):
                    sep_cols = split_md_row(lines[i + 1].strip())
                    if lines[i + 1].strip().startswith("|") and is_md_separator_row(sep_cols, len(cols)):
                        width = len(cols)
                        in_shot_table = True
                        i += 2
                        continue
                i += 1
                continue
            else:
                # Inside verified 6- to 9-column formal shot table
                if is_md_separator_row(cols, width):
                    i += 1
                    continue
                if len(cols) != width:
                    errors.append(
                        f"[场{snum}] 正式镜头表第 {i + 1} 行列数异常（实际 {len(cols)} 列，应为 {width} 列；单元格内竖线请写作 `\\|`）：`{s[:60]}`。"
                    )
                    i += 1
                    continue
                col0 = re.sub(r"[`*]", "", cols[0]).strip()
                if not re.fullmatch(r"\d{1,3}", col0):
                    errors.append(f"[场{snum}] 正式镜头表第 {i + 1} 行编号非法（须纯数字如 `01`）：`{col0}`。")
                    i += 1
                    continue
                for name, value in zip(SHOT_COLUMNS, cols):
                    if not value.strip():
                        errors.append(f"[场{snum}] 拍{col0} 缺少{name}。")
                match = re.fullmatch(r"约?\s*([0-9]+(?:\.[0-9]+)?)\s*秒", cols[1])
                duration = float(match[1]) if match else None
                if not duration or duration <= 0:
                    errors.append(f"[场{snum}] 拍{col0} 自然预估时长须为正数秒。")
                sh = {
                    "num_raw": col0, "num": int(col0),
                    "beat_id": cur_beat["id"] if cur_beat else "",
                    "duration_seconds": duration, "materials": cols[2],
                    "visual": cols[3], "evolution": cols[4],
                    "shot_size": cols[5], "camera_angle": cols[6],
                    "composition_focus": cols[7], "lighting": cols[8],
                    "camera_comp": "。".join(cols[5:9]),
                    "movement": cols[9], "sound": cols[10], "acting": cols[11],
                    "blocking": cols[12], "emotion": cols[13], "cut": cols[14],
                    "line": i + 1,
                }
                shots.append(sh)
                if cur_beat is not None:
                    cur_beat["shots"].append(sh)
                i += 1
                continue
        else:
            if s != "":
                in_shot_table = False
            i += 1

    return beats, shots, errors


def extract_comp_citations(cell_text: str) -> List[Tuple[str, str]]:
    """Extract (code, following_label) pairs for C[1-5]-NN."""
    results: List[Tuple[str, str]] = []
    for m in re.finditer(r"(?<![A-Za-z0-9])(C\d-\d{2})(?![A-Za-z0-9])", cell_text):
        code = m.group(1)
        tail = cell_text[m.end() : m.end() + 24]
        lm = re.match(r"[\s·：:]*([A-Za-z0-9\u4e00-\u9fff/＋+ -]{1,18}?)(?=$|[`（()）：:，,。；;＋+<|])", tail)
        label = lm.group(1).strip() if lm else ""
        label = re.sub(r"[＋+\s]+$", "", label)
        results.append((code, label))
    return results


def extract_move_citations(cell_text: str) -> List[Tuple[str, str]]:
    """Extract (code, nearby_label) pairs for 01–48 strictly from movement fields (ignoring seconds, angles, focal lengths, shot refs, cut points)."""
    results: List[Tuple[str, str]] = []
    # Mask timestamps, explicit shot/cut refs (`拍02`, `切口 02→03`), angles, focal lengths, durations
    # NEVER strip move combos like `（33 → 34）` or `（21 → 09）`!
    cleaned = re.sub(r"\d{1,2}:\d{2}(?:\.\d+)?", " ", cell_text)
    cleaned = re.sub(r"(?:切口|衔接|直切|硬切)\s*0?\d{1,2}\s*[→\-–—>]\s*0?\d{1,2}", " ", cleaned)
    cleaned = re.sub(r"(?:拍|镜|场|编号)\s*\d{1,3}(?:\s*[→\-–—>/、]\s*(?:拍|镜)?\d{1,3})*", " ", cleaned)
    cleaned = re.sub(r"\d+(?:\.\d+)?\s*(?:秒|s\b|mm|毫米|度|°|%|厘米|cm|米|m\b|次|步)", " ", cleaned, flags=re.IGNORECASE)

    for m in re.finditer(r"(?<![A-Za-z0-9.\-])(\d{2})(?![A-Za-z0-9.\-])", cleaned):
        code = m.group(1)
        before = cleaned[max(0, m.start() - 16) : m.start()]
        after = cleaned[m.end() : min(len(cleaned), m.end() + 22)]
        if re.search(r"(?:拍|编号|镜|场|第|B)\s*$", before):
            continue
        if re.match(r"^\s*\.\.", after):
            continue
        has_marker = (
            bool(re.search(r"[`（(→+＋/、：:]\s*$", before))
            or bool(re.match(r"^\s*[\u4e00-\u9fffA-Za-z]", after))
            or m.start() == 0
        )
        if not has_marker:
            continue
        label = ""
        am = re.match(r"[\s·：:]*([\u4e00-\u9fffA-Za-z/]{2,14}?)(?=$|[`）()：:，,。；;＋+→<|])", after)
        if am:
            label = am.group(1).strip()
        else:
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


def shot_size_only_stop(movement: str, composition: str) -> bool:
    """仅提示明显用景别代替移动终点的写法，实际遮挡由导演复核。"""
    if not re.search(r"跟拍|跟随|随.+前行|跟进|推近|推进|拉远|横移|绕行|环绕|移到", movement):
        return False
    if not re.search(r"(?:停在|停于|收至|落在|收成|跟到|推到|拉到)(?:[单双两三四五多\d]人)?(?:大特写|特写|近景|中近景|中景|中全景|大全景|全景|远景)[。！ ]*$", movement):
        return False
    return not re.search(r"终点|落位|切出时|停机处|移至|移到|跟至|停在.{1,20}[，。]|[左右前后]侧|肩线", composition + " " + movement.rstrip("。！ "))


def is_empty_shell_movement(cell_text: str) -> bool:
    """Reject empty-shell citations lacking real trigger/path/landing execution cues."""
    stripped = re.sub(r"[`（）()【】\[\]\s·：:，,。；;→+＋\-0-9A-Za-z]+", "", cell_text)
    if len(stripped) < 12:
        return True
    vague_only = re.compile(r"^(?:采用|使用|运用)?[\u4e00-\u9fff]{2,8}(?:极具|充满|增强|营造)?(?:电影感|氛围感|高级感|张力|视觉冲击)?$")
    if vague_only.match(stripped):
        return True
    concrete_cues = re.compile(
        r"随|听见|听到|说完|开口|闭唇|落|停稳|稳停|定格|移至|滑向|滑开|拉近|拉远|后拉|推至|推向|前推|上摇|下摇|仰摇|俯摇|横移|右移|左移|绕至|绕过|绕肩|绕行|半弧|短弧|跟|聚焦|移焦|虚化|清晰|露出|揭示|进入|起身|落座|蹲|转身|抬眼|低头|眼神|视线|焦点|镜面|倒影|甩|环绕|闭合|变焦|贴地|俯冲|拉升|摇向|压近|滑过|悬停"
    )
    return not bool(concrete_cues.search(cell_text))


def is_placeholder_or_blank(text: str) -> bool:
    """Detect blank, bare checkbox, placeholder brackets, or single-word rubber-stamp replies."""
    s = text.strip()
    s = re.sub(r"^\[[ xX✓✔]\]\s*", "", s).strip()
    if not s:
        return True
    if re.search(r"【[^】]*】|<[^>\n]+>|\.\.\.|……待填|待补充|待定", s):
        return True
    if re.fullmatch(r"(?:已核|已查|通过|合规|无问题|OK|ok|是|否|有|无|✓|✔|x|X)[。.]?", s):
        return True
    cjk_or_alnum = re.findall(r"[\u4e00-\u9fffA-Za-z0-9]", s)
    return len(cjk_or_alnum) < 4


def has_structured_static_exemption(text: str, is_v2: bool) -> bool:
    """Only honor explicit structured user static-exemption approval (never conditional sentences or examples)."""
    for m in re.finditer(r"(?m)^[ \t>*-]*(?:\*\*|`)?静观豁免确认(?:\*\*|`)?\s*[：:]\s*(.+)$", text):
        val = m.group(1).strip()
        if re.search(r"^(?:无|否|未启用|不启用|默认关闭)|若|如果|如用户|未获|示例|【", val):
            continue
        if re.search(r"用户(?:已)?(?:明示|指定|确认|批准|拍板)", val):
            return True
    if not is_v2:
        # Legacy compatibility: still block conditional/negative phrasing (`若/如果/如用户/未`)
        for ln in text.splitlines():
            if re.search(r"若|如果|如用户|未(?:获|经)|示例|模板|【", ln):
                continue
            if re.search(r"用户(?:已)?(?:明示|指定|确认|批准|拍板)[^。\n]{0,20}(?:静观|全固定|豁免)", ln):
                return True
    return False


def validate_v1_draft_file(
    draft_path: Path,
    scene_num: str,
    max_shot_num: int,
    masters: Dict[str, str],
    comps: Dict[str, str],
    scenarios: Dict[str, str],
) -> Tuple[List[str], List[str]]:
    """Legacy v1 draft validation (`docs/tmp/场NN_导演案头思考.md`)."""
    errors: List[str] = []
    warnings: List[str] = []
    if not draft_path.exists():
        warnings.append(
            f"[场{scene_num}] 未找到对应案头草稿 `{draft_path.name}`（按规范动笔前应先落盘案头草稿并绑定 1–3 套 M01–M29 大师拍法）。"
        )
        return errors, warnings

    txt = draft_path.read_text(encoding="utf-8")
    cited_m: List[str] = []
    for m in re.finditer(r"(?<![A-Za-z0-9])(M\d{2})(?![A-Za-z0-9])", txt):
        code = m.group(1)
        if code not in masters:
            errors.append(f"[场{scene_num} 案头草稿] 出现不存在的大师拍法编号 `{code}`（真源字典为 M01–M29）。")
            continue
        if code not in cited_m:
            cited_m.append(code)
        tail = txt[m.end() : m.end() + 22]
        lm = re.match(r"[`*\s·：:]*([\u4e00-\u9fff]{2,12}?)(?=$|[`（(：:，,。；;＋+→<|])", tail)
        if lm and not name_matches_dict(code, lm.group(1), masters[code], {}):
            cand = lm.group(1)
            if not re.match(r"^(?:与|和|及|的|在|落|用|防|全|套|招|章法|拍法|思路)", cand):
                warnings.append(
                    f"[场{scene_num} 案头草稿] 大师编号 `{code}` 后标注「{cand}」，字典正名为「{masters[code]}」，请核对是否标错号。"
                )

    for rm in re.finditer(r"(?<![A-Za-z0-9])M(\d{2})\s*[–—\-~至]\s*M?(\d{2})(?![A-Za-z0-9])", txt):
        a, b = int(rm.group(1)), int(rm.group(2))
        for k in range(a, b + 1):
            c = f"M{k:02d}"
            if c in masters and c not in cited_m:
                cited_m.append(c)

    if not cited_m:
        errors.append(f"[场{scene_num} 案头草稿] 未选用任何大师拍法（须从 M01–M29 选用 1–3 套并绑定至本场具体拍号）。")
    else:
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

    for m in re.finditer(r"(?<![A-Za-z0-9])(Q\d{2})(?![A-Za-z0-9])", txt):
        code = m.group(1)
        if code not in scenarios:
            errors.append(f"[场{scene_num} 案头草稿] 出现不存在的情境编号 `{code}`（真源字典为 Q01–Q17）。")
        else:
            tail = txt[m.end() : m.end() + 20]
            lm = re.match(r"[`*\s·：:]*([\u4e00-\u9fff]{2,12}?)(?=$|[`（(：:，,。；;＋+/→<|])", tail)
            if lm and not name_matches_dict(code, lm.group(1), scenarios[code], {}):
                cand = lm.group(1)
                if not re.match(r"^(?:与|和|及|的|在|落|用|按|主|辅|情|场)", cand):
                    warnings.append(
                        f"[场{scene_num} 案头草稿] 情境编号 `{code}` 后标注「{cand}」，字典正名为「{scenarios[code]}」，请核对是否标错号。"
                    )

    return errors, warnings


def parse_slot_shot_bindings(
    slot_text: str,
    comps: Dict[str, str],
    moves: Dict[str, str],
    ctx_prefix: str,
    errors: List[str],
) -> Dict[int, Tuple[Set[str], Set[str]]]:
    """Parse structured per-shot citations from an audit `采用` or `淘汰` slot.

    Accepted format examples:
      `拍01（C3-01 门轴偏置 / 33 遮挡横移揭示）；拍02（C1-08 层次纵深 / 09 焦点转移）`
      `拍03：C1-13 单人特写 + 01 情绪缓推`
    Returns {shot_num: (set_of_comp_codes, set_of_move_codes)}.
    """
    bindings: Dict[int, Tuple[Set[str], Set[str]]] = {}
    # Split on `拍NN` anchors while keeping shot numbers
    parts = list(re.finditer(r"拍\s*0?(\d{1,3})", slot_text))
    for idx, m in enumerate(parts):
        sn = int(m.group(1))
        seg_start = m.end()
        seg_end = parts[idx + 1].start() if idx + 1 < len(parts) else len(slot_text)
        seg = slot_text[seg_start:seg_end]
        # Strip explicit `舍弃理由：...` / `理由：...` tail from code extraction so prose numbers don't pollute
        code_seg = re.split(r"(?:舍弃理由|淘汰理由|理由|效果|原因)\s*[：:]", seg, maxsplit=1)[0]
        c_set, mv_set = bindings.setdefault(sn, (set(), set()))

        for ccode, clabel in extract_comp_citations(code_seg):
            if ccode not in comps:
                errors.append(f"{ctx_prefix} 出现不存在的构图编号 `{ccode}`（真源为 C1-01..C5-16）。")
            else:
                if clabel and not name_matches_dict(ccode, clabel, comps[ccode], COMPOSITION_ALIASES):
                    errors.append(
                        f"{ctx_prefix} 构图编号 `{ccode}` 与标注名「{clabel}」不符（真源 `{ccode}` =「{comps[ccode]}」）。"
                    )
                c_set.add(ccode)

        # Remove C-codes before extracting 2-digit move codes so `01` inside `C3-01` is never parsed as a move
        no_c = re.sub(r"C\d-\d{2}", " ", code_seg)
        for mcode, mlabel in extract_move_citations(no_c):
            if mcode not in moves:
                errors.append(f"{ctx_prefix} 出现不存在的运镜编号 `{mcode}`（真源为 01–48）。")
            else:
                if mlabel and not name_matches_dict(mcode, mlabel, moves[mcode], MOVE_ALIASES):
                    if not re.search(r"对比|替代|采用|淘汰|配|加|接|转|或|与|和|及|无|改为|换成|保留", mlabel):
                        errors.append(
                            f"{ctx_prefix} 运镜编号 `{mcode}` 与标注名「{mlabel}」不符（真源 `{mcode}` =「{moves[mcode]}」）。"
                        )
                mv_set.add(mcode)
    return bindings


def validate_v2_audit_file(
    audit_path: Path,
    snum: str,
    formal_beats: List[Dict],
    formal_shots: List[Dict],
    formal_shot_codes: Dict[int, Tuple[Set[str], Set[str]]],
    require_opening_hook: bool,
    masters: Dict[str, str],
    moves: Dict[str, str],
    comps: Dict[str, str],
    scenarios: Dict[str, str],
) -> Tuple[List[str], List[str], bool]:
    """Validate v2 `docs/场NN_导演思考与核查.md` and perform bidirectional reconciliation with formal shot table."""
    errors: List[str] = []
    warnings: List[str] = []
    if not audit_path.exists():
        errors.append(
            f"[场{snum}] 声明为新版导演方案（v2），但缺少正式核查文件 `{audit_path.name}`（严禁删掉核查文件逃回旧模式）。"
        )
        return errors, warnings, False

    txt = audit_path.read_text(encoding="utf-8")
    # Strip fenced code blocks from audit text so illustrative code snippets never spoof checks
    txt_no_fence = re.sub(r"```.*?```", "", txt, flags=re.DOTALL)
    max_shot = len(formal_shots)
    valid_shot_nums = {sh["num"] for sh in formal_shots}
    audit_static_exempt = has_structured_static_exemption(txt_no_fence, is_v2=True)

    # 1. Episode-opening 0-3s hook check (ONLY when explicitly flagged as episode/standalone opening)
    if require_opening_hook:
        m_hook = re.search(r"(?m)^[ \t>*-]*(?:\*\*|`)?(?:0[–\-~]3\s*秒)?开场钩子(?:\*\*|`)?\s*[：:]\s*(.+)$", txt_no_fence)
        if not m_hook or is_placeholder_or_blank(m_hook.group(1)):
            errors.append(
                f"[场{snum} 核查稿] 本场标明为整集/独立发布开头，但缺少具体的 `0–3 秒开场钩子`（须写清 0–3 秒内具体可见动作、反应或声响及冲突）。"
            )

    # 2. Master M01-M29 individual binding verification (strictly under 大师拍法绑定 section, never counting ranges or rejected lines)
    m_sec = re.search(r"(?m)^#{2,3}\s+.*大师拍法.*$", txt_no_fence)
    if not m_sec:
        errors.append(f"[场{snum} 核查稿] 缺少 `##/### 大师拍法绑定` 区块（须从 M01–M29 选用并逐套绑定本场具体拍号与可见效果）。")
    else:
        rest = txt_no_fence[m_sec.end() :]
        next_h = re.search(r"(?m)^#{2,3}\s+", rest)
        m_block = rest[: next_h.start()] if next_h else rest
        adopted_m_lines = [
            ln.strip() for ln in m_block.splitlines()
            if ln.strip() and not re.match(r"^(?:[-*]\s*)?(?:\*\*)?(?:淘汰|候选|未采用|示例)", ln.strip())
        ]
        adopted_m_found: Dict[str, List[str]] = {}
        for ln in adopted_m_lines:
            # Reject range shortcuts like `M26–M29` inside adopted master binding
            if re.search(r"(?<![A-Za-z0-9])M\d{2}\s*[–—\-~至]\s*M?\d{2}(?![A-Za-z0-9])", ln):
                errors.append(
                    f"[场{snum} 核查稿] 大师拍法绑定禁止用区间简写（`{ln[:50]}`），必须逐套单独列出 `MXX → 拍NN：具体可见效果`。"
                )
                continue
            ms_here = re.findall(r"(?<![A-Za-z0-9])(M\d{2})(?![A-Za-z0-9])", ln)
            if not ms_here:
                continue
            if len(set(ms_here)) > 1:
                errors.append(
                    f"[场{snum} 核查稿] 多个大师拍法（{', '.join(ms_here)}）不可挤在同一行共用一个绑定，请每套单独占一行并各自绑定具体拍号与效果。"
                )
            for code in ms_here:
                if code not in masters:
                    errors.append(f"[场{snum} 核查稿] 出现不存在的大师拍法编号 `{code}`（真源为 M01–M29）。")
                    continue
                adopted_m_found.setdefault(code, []).append(ln)
                # Verify label if immediately provided after code
                cm = re.search(rf"(?<![A-Za-z0-9]){code}(?![A-Za-z0-9])", ln)
                if cm:
                    tail = ln[cm.end() : cm.end() + 20]
                    lm = re.match(r"[`*\s·：:]*([\u4e00-\u9fff]{2,10}?)(?=$|[`（()→：:，,。；;＋+<|])", tail)
                    if lm and not name_matches_dict(code, lm.group(1), masters[code], {}):
                        cand = lm.group(1)
                        if not re.match(r"^(?:拍|落|用|在|的|与|和|及|思路|章法|拍法)", cand):
                            warnings.append(
                                f"[场{snum} 核查稿] 大师编号 `{code}` 后标注「{cand}」，字典正名为「{masters[code]}」，请核对。"
                            )

        if not adopted_m_found:
            errors.append(f"[场{snum} 核查稿] `大师拍法绑定` 区块未选用任何有效 `M01–M29` 大师拍法。")
        else:
            for code, mlines in adopted_m_found.items():
                has_valid_binding = False
                for ln in mlines:
                    shot_refs = [int(x) for x in re.findall(r"拍\s*0?(\d{1,3})", ln)]
                    if not shot_refs:
                        continue
                    bad_refs = [sn for sn in shot_refs if sn not in valid_shot_nums]
                    if bad_refs:
                        errors.append(
                            f"[场{snum} 核查稿] 大师 `{code}` 绑定了不存在的拍号 {', '.join(f'拍{x:02d}' for x in bad_refs)}（本场正式表仅 `01..{max_shot:02d}`）。"
                        )
                        continue
                    # Extract effect text after shot refs / colon
                    eff = re.split(r"[：:]", ln, maxsplit=1)[-1] if ("：" in ln or ":" in ln) else ""
                    eff_clean = re.sub(r"M\d{2}|拍\s*\d{1,3}|[→/、\s`*_]+", "", eff)
                    if is_placeholder_or_blank(eff_clean):
                        errors.append(
                            f"[场{snum} 核查稿] 大师 `{code}` 缺少具体的可见/可听落地效果说明（禁止空填或套话）。"
                        )
                    else:
                        has_valid_binding = True
                if not has_valid_binding:
                    errors.append(
                        f"[场{snum} 核查稿] 大师 `{code}` 未独立绑定到本场真实拍号及具体可见效果（须写作 `- `{code}` → 拍03：具体可见效果`）。"
                    )

    # 3. Validate any Q01-Q17 citations across audit doc
    for qm in re.finditer(r"(?<![A-Za-z0-9])(Q\d{2})(?![A-Za-z0-9])", txt_no_fence):
        qcode = qm.group(1)
        if qcode not in scenarios:
            errors.append(f"[场{snum} 核查稿] 出现不存在的情境编号 `{qcode}`（真源为 Q01–Q17）。")

    # 4. Parse per-beat audit cards (`### B01｜...（T1/T2/T3）`)
    beat_matches = list(re.finditer(r"(?m)^###\s+(B\d{2})\b([^\n]*)$", txt_no_fence))
    if not beat_matches:
        errors.append(f"[场{snum} 核查稿] 未找到任何节拍核查区块（须按 `### B01｜节拍名（T1/T2/T3）` 编写）。")
        return errors, warnings, audit_static_exempt

    audit_beats: Dict[str, Tuple[str, str]] = {}
    for idx, bm in enumerate(beat_matches):
        bid = bm.group(1)
        btitle = bm.group(2).strip()
        bstart = bm.end()
        bend = beat_matches[idx + 1].start() if idx + 1 < len(beat_matches) else len(txt_no_fence)
        # Stop before any higher-level `## ` section
        sub = txt_no_fence[bstart:bend]
        nh2 = re.search(r"(?m)^##\s+", sub)
        if nh2:
            sub = sub[: nh2.start()]
        if bid in audit_beats:
            errors.append(f"[场{snum} 核查稿] 存在重复节拍核查编号 `{bid}`。")
        audit_beats[bid] = (btitle, sub)

    formal_beat_map = {b["id"]: b for b in formal_beats if b["has_explicit_id"]}
    missing_in_audit = sorted(set(formal_beat_map) - set(audit_beats))
    extra_in_audit = sorted(set(audit_beats) - set(formal_beat_map))
    if missing_in_audit:
        errors.append(f"[场{snum} 核查稿] 缺少正式稿以下节拍的核查记录：{', '.join(missing_in_audit)}。")
    if extra_in_audit:
        errors.append(f"[场{snum} 核查稿] 出现正式稿不存在的节拍核查编号：{', '.join(extra_in_audit)}。")

    repeated_reasons: Dict[str, List[str]] = {}

    def get_field(block: str, names_regex: str) -> Optional[str]:
        m = re.search(
            rf"(?m)^[ \t>*-]*(?:\*\*|`)?(?:{names_regex})(?:\*\*|`)?\s*[：:]\s*(.+)$",
            block,
        )
        return m.group(1).strip() if m else None

    for bid, fbeat in formal_beat_map.items():
        if bid not in audit_beats:
            continue
        ab_title, ab_body = audit_beats[bid]
        bshots = {sh["num"] for sh in fbeat["shots"]}
        if not bshots:
            errors.append(f"[场{snum} {bid}] 正式稿该节拍为空（无任何镜头行）。")
            continue

        # Tier detection (`T1` / `T2` / `T3`)
        tm_a = re.search(r"\b(T[123])\b", ab_title)
        tier = (tm_a.group(1) if tm_a else "") or fbeat["tier"]
        if not tier:
            errors.append(f"[场{snum} {bid} 核查稿] 节拍标题未标明配速档位（`T1` / `T2` / `T3`）。")
            tier = "T2"

        ctx = f"[场{snum} {bid} 核查稿]"

        # Core decision line
        decision = get_field(ab_body, r"剧情决策|导演决策|本段决策|剧情触发与拍法")
        if not decision or is_placeholder_or_blank(decision):
            errors.append(f"{ctx} 缺少具体 `剧情决策`（须写清触发点、观众注意点与可见可听拍法）。")
        else:
            norm_d = re.sub(r"\s+", "", decision)
            repeated_reasons.setdefault(norm_d, []).append(bid)

        # Cut-point pairs validation (`02→03`) anywhere in the beat block
        for cut_m in re.finditer(r"(?<![A-Za-z0-9])0?(\d{1,2})\s*→\s*0?(\d{1,2})(?![A-Za-z0-9])", ab_body):
            # Skip if this looks like camera move combo (`33 → 34`) inside parentheses/backticks where neither is preceded by 切口/拍
            pre_cut = ab_body[max(0, cut_m.start() - 12) : cut_m.start()]
            post_cut = ab_body[cut_m.end() : cut_m.end() + 8]
            if re.search(r"切口|衔接|直切|硬切|跨镜|匹配切", pre_cut) or re.match(r"^\s*(?:切口|硬切|直切|动作|视线|声桥|采用|保留)", post_cut):
                a_sn, b_sn = int(cut_m.group(1)), int(cut_m.group(2))
                if a_sn not in valid_shot_nums or b_sn not in valid_shot_nums:
                    errors.append(f"{ctx} 切口 `{a_sn:02d}→{b_sn:02d}` 引用了不存在的拍号（本场仅 `01..{max_shot:02d}`）。")
                elif b_sn != a_sn + 1:
                    errors.append(f"{ctx} 切口 `{a_sn:02d}→{b_sn:02d}` 非相邻正式拍（相邻切口应满足后拍 = 前拍 + 1）。")

        # Adopted slot (`采用`) & bidirectional reconciliation with formal shots in this beat
        adopted_raw = get_field(ab_body, r"采用|查库采用|采用招式")
        if adopted_raw is None or is_placeholder_or_blank(adopted_raw):
            errors.append(f"{ctx} 缺少 `采用` 槽位（须按拍号写出本段实际采用的构图与运镜，如 `拍01（C1-02 三分法 / 35 定机）`）。")
            adopted_map: Dict[int, Tuple[Set[str], Set[str]]] = {}
        else:
            adopted_map = parse_slot_shot_bindings(adopted_raw, comps, moves, f"{ctx} 采用槽", errors)
            # Check every referenced shot in `采用` belongs to THIS beat
            for sn in sorted(adopted_map):
                if sn not in bshots:
                    errors.append(
                        f"{ctx} `采用` 槽引用了不属于本节拍的 `拍{sn:02d}`（本节拍正式拍为 {', '.join(f'拍{x:02d}' for x in sorted(bshots))}）。"
                    )
            if tier in ("T2", "T3"):
                total_adopted_codes = sum(len(cs) + len(mvs) for cs, mvs in adopted_map.values())
                if total_adopted_codes == 0:
                    errors.append(f"{ctx} 为 `{tier}` 节拍，但 `采用` 槽未绑定任何具体库内构图或运镜编号（普通 `C1`/`35` 有依据同样合法）。")

        # Bidirectional reconciliation for EVERY shot in this formal beat
        for sn in sorted(bshots):
            f_comps, f_moves = formal_shot_codes.get(sn, (set(), set()))
            a_comps, a_moves = adopted_map.get(sn, (set(), set()))
            # Forward: audit adopted -> must exist in formal shot column
            missing_c_in_formal = sorted(a_comps - f_comps)
            missing_m_in_formal = sorted(a_moves - f_moves)
            if missing_c_in_formal:
                errors.append(
                    f"{ctx} `采用` 槽声明 `拍{sn:02d}` 采用构图 {', '.join(missing_c_in_formal)}，但正式镜头表 `拍{sn:02d}` 机位构图列未落实（嘴上选招表里漏落）。"
                )
            if missing_m_in_formal:
                errors.append(
                    f"{ctx} `采用` 槽声明 `拍{sn:02d}` 采用运镜 {', '.join(missing_m_in_formal)}，但正式镜头表 `拍{sn:02d}` 运镜列未落实（嘴上选招表里漏落）。"
                )
            # Reverse: formal shot explicit code -> must be accounted for in audit `采用` slot
            sneaked_c = sorted(f_comps - a_comps)
            sneaked_m = sorted(f_moves - a_moves)
            if sneaked_c:
                errors.append(
                    f"{ctx} 正式镜头表 `拍{sn:02d}` 出现了核查稿 `采用` 槽未登记的构图编号 {', '.join(sneaked_c)}（防正式稿私自换招/增招脱账）。"
                )
            if sneaked_m:
                errors.append(
                    f"{ctx} 正式镜头表 `拍{sn:02d}` 出现了核查稿 `采用` 槽未登记的运镜编号 {', '.join(sneaked_m)}（防正式稿私自换招/增招脱账）。"
                )

        # Rejected / alternative slot (`淘汰`) — validate dictionary ONLY, NEVER count as adopted!
        rejected_raw = get_field(ab_body, r"淘汰|替代对比|淘汰候选|对照替代")
        if rejected_raw is not None and not re.match(r"^(?:无|不适用|略)[。.]?$", rejected_raw.strip()):
            if is_placeholder_or_blank(rejected_raw):
                errors.append(f"{ctx} `淘汰` 槽为空白或占位符，无需对照请直接写 `无`（T3 必须填实质替代方案）。")
            else:
                rej_map = parse_slot_shot_bindings(rejected_raw, comps, moves, f"{ctx} 淘汰槽", errors)
                # Also validate bare codes written without `拍NN` in `淘汰`
                if not rej_map:
                    for ccode, clabel in extract_comp_citations(rejected_raw):
                        if ccode not in comps:
                            errors.append(f"{ctx} 淘汰槽出现不存在的构图编号 `{ccode}`。")
                        elif clabel and not name_matches_dict(ccode, clabel, comps[ccode], COMPOSITION_ALIASES):
                            errors.append(
                                f"{ctx} 淘汰槽构图编号 `{ccode}` 与标注名「{clabel}」不符（真源 `{ccode}` =「{comps[ccode]}」）。"
                            )
                    no_c_rej = re.sub(r"C\d-\d{2}", " ", re.split(r"(?:舍弃理由|淘汰理由|理由)\s*[：:]", rejected_raw, maxsplit=1)[0])
                    for mcode, mlabel in extract_move_citations(no_c_rej):
                        if mcode not in moves:
                            errors.append(f"{ctx} 淘汰槽出现不存在的运镜编号 `{mcode}`。")
                        elif mlabel and not name_matches_dict(mcode, mlabel, moves[mcode], MOVE_ALIASES):
                            if not re.search(r"对比|替代|采用|淘汰|配|加|接|转|或|与|和|及|改为|换成|保留", mlabel):
                                errors.append(
                                    f"{ctx} 淘汰槽运镜编号 `{mcode}` 与标注名「{mlabel}」不符（真源 `{mcode}` =「{moves[mcode]}」）。"
                                )
                # Check T3 identical-adoption-vs-rejection trap
                if tier == "T3":
                    has_diff = False
                    if rej_map:
                        for sn, (rc, rm) in rej_map.items():
                            ac, am = adopted_map.get(sn, (set(), set()))
                            if (rc and rc != ac) or (rm and rm != am):
                                has_diff = True
                                break
                    else:
                        # Compare bare codes in rejected_raw against all adopted codes in beat
                        all_ac = set().union(*(c for c, _ in adopted_map.values())) if adopted_map else set()
                        all_am = set().union(*(m for _, m in adopted_map.values())) if adopted_map else set()
                        rc_bare = {c for c, _ in extract_comp_citations(rejected_raw) if c in comps}
                        no_c_rej2 = re.sub(r"C\d-\d{2}", " ", re.split(r"(?:舍弃理由|淘汰理由|理由)\s*[：:]", rejected_raw, maxsplit=1)[0])
                        rm_bare = {m for m, _ in extract_move_citations(no_c_rej2) if m in moves}
                        if (rc_bare and rc_bare != all_ac) or (rm_bare and rm_bare != all_am):
                            has_diff = True
                        elif not rc_bare and not rm_bare and len(re.findall(r"[\u4e00-\u9fff]", rejected_raw)) >= 12:
                            has_diff = True
                    if not has_diff:
                        errors.append(
                            f"{ctx} 为 `T3` 核心戏眼，但 `淘汰` 槽与 `采用` 槽方案相同或缺少实质差异化的可行替代拍法，请给出真正不同的替代方案并写清舍弃理由。"
                        )
                    if not re.search(r"理由|舍弃|不如|会丢失|会导致|太|破坏|削弱|改为|因此|故", rejected_raw):
                        errors.append(f"{ctx} 为 `T3` 核心戏眼，`淘汰` 槽须写清舍弃该替代拍法的具体理由。")
        elif tier == "T3":
            errors.append(
                f"{ctx} 为 `T3` 核心戏眼，必须填写 `淘汰` 槽（提供一个实质不同且可行的替代拍法与舍弃理由，严禁留空或写无）。"
            )

        # Compact evidence slots (`减少机械对切` / `保留直切` / `实景依据`)
        anti_ping = get_field(ab_body, r"减少机械对切|反乒乓球硬切")
        keep_cut = get_field(ab_body, r"保留直切|保留直切理由|普通硬切说明")
        real_set = get_field(ab_body, r"实景依据|底图实景核验|实景依赖")

        if tier == "T1":
            # T1 allows concise evidence or constrained `不适用` / `段内单镜，无段内切口`
            for fname, fval in (("减少机械对切", anti_ping), ("保留直切", keep_cut), ("实景依据", real_set)):
                if fval is not None and is_placeholder_or_blank(fval):
                    errors.append(f"{ctx} `{fname}` 存在空白/空打钩/占位符，请填写实据或明确状态（如 `段内单镜，无段内切口（拍01）`）。")
        else:
            for fname, fval in (("减少机械对切", anti_ping), ("保留直切", keep_cut), ("实景依据", real_set)):
                if fval is None or is_placeholder_or_blank(fval):
                    errors.append(
                        f"{ctx} `{fname}` 缺失或为空白/空打钩/占位符（单镜可写 `段内单镜，无段内切口（拍NN）`，不可留空或仅打钩）。"
                    )
                else:
                    norm_v = re.sub(r"\s+", "", fval)
                    if len(norm_v) >= 10:
                        repeated_reasons.setdefault(norm_v, []).append(f"{bid}:{fname}")

    for txt_key, locs in repeated_reasons.items():
        if len(locs) >= 3 and "段内单镜" not in txt_key:
            warnings.append(
                f"[场{snum} 核查稿] 检测到多处核查理由逐字雷同（{', '.join(locs[:4])}），请确认非模板套话复制粘贴。"
            )

    return errors, warnings, audit_static_exempt


def validate_plan(
    plan_md: Path,
    ref_dir: Path,
    draft_dir: Optional[Path] = None,
    audit_dir: Optional[Path] = None,
    target_scene: Optional[str] = None,
    skip_draft: bool = False,
) -> Tuple[List[str], List[str], Dict[str, List[str]]]:
    errors: List[str] = []
    warnings: List[str] = []
    scene_creative_moves: Dict[str, List[str]] = {}

    dictionaries = None

    md_text = plan_md.read_text(encoding="utf-8")
    scenes, scene_split_errors = split_scenes(md_text)
    errors.extend(scene_split_errors)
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
    eff_audit_dir = audit_dir or plan_md.parent

    for snum, heading, sbody in scenes:
        explicit_v2 = bool(re.search(r"<!--\s*director-plan:\s*v2\s*-->", sbody, flags=re.IGNORECASE))
        v2_audit_path = eff_audit_dir / f"场{snum}_导演思考与核查.md"
        is_v2 = explicit_v2 or v2_audit_path.exists()

        # 1. Asset whitelist presence
        if "资产白名单" not in sbody:
            errors.append(f"[场{snum}] 缺少「本场已看图锁定资产白名单」区块。")

        versions = re.findall(r"<!--\s*director-plan:\s*(v\d+)\s*-->", sbody, re.I)
        is_vertical = bool(MARK.search(sbody))
        is_v3 = is_vertical or "v3" in {v.lower() for v in versions}
        if is_v3:
            if len(versions) != 1:
                errors.append(f"[场{snum}] 同一场只能指定一个版本。")
            whitelist = re.search(r"(?m)^### [^\n]*资产白名单[^\n]*\n([\s\S]*?)(?=^#|^\||\Z)", sbody)
            if not whitelist or not whitelist[1].strip():
                errors.append(f"[场{snum}] 资产白名单缺少内容。")
        elif dictionaries is None:
            dictionaries = load_dictionaries(ref_dir)
            masters, moves, comps, scenarios, dict_errors = dictionaries
            if dict_errors:
                return dict_errors, warnings, scene_creative_moves

        # 2. Scene pacing curve & beat tier check
        has_pacing_curve = bool(re.search(r"节奏曲线|节奏弧线|节奏骨架|节奏控制|整场节奏|全场景节奏|节奏起伏", sbody))
        if not is_v3 and not has_pacing_curve:
            errors.append(f"[场{snum}] 缺少整场「节奏曲线/节奏弧线」声明，请明确本场起承转合的快慢起伏。")

        # 3. Parse formal beats & canonical 6- to 9-column shot tables
        beats, shots, table_errors = parse_scene_beats_and_shots(sbody, snum, is_v2 and not is_v3)
        errors.extend(table_errors)
        for sh in shots:
            if shot_size_only_stop(sh["movement"], sh["camera_comp"]):
                warnings.append(f"[场{snum} 拍{sh['num']:02d}] 运镜终点疑似只写景别。请核对终点相对地标或人物的位置、朝向及关键动作可见性。")

        if is_v3:
            previous_frames = {}
            for shot in shots:
                if is_vertical:
                    frame = shot["visual"]
                    ident = f"[场{snum} 拍{shot['num_raw']}]"
                    if frame in previous_frames:
                        warnings.append(f"{ident} 与拍{previous_frames[frame]}首帧相同，请核实重复与情绪连续性")
                    previous_frames[frame] = shot["num_raw"]
                    if not re.search("画左|画右|画中|画面|画上|画下|前景|后景|中央", frame):
                        warnings.append(f"{ident} 请复核画内定位与接触点")
                    if len(shot["evolution"]) < 15:
                        warnings.append(f"{ident} 演变很短，请复核动作、演法与收势")
                # 只拦截明确的跨帧叙述和引用省略。内容完整性仍需逐镜审看。
                frame = shot["visual"].strip()
                if shot["evolution"] is not None and re.search(
                    r"^(?:同上|同前镜|沿用上镜|接上镜|接前镜)|"
                    r"(?:随后|紧接着|接着又|镜头逐渐|镜头缓缓)|"
                    r"(?:走到|跑到|来到)[^，。；]{1,12}(?:面前|身边|跟前)(?:[，。；]|$)",
                    re.sub(r"「[^」]*」|“[^”]*”", "", frame),
                ):
                    errors.append(f"[场{snum}] 拍{shot['num_raw']} 第一帧画面含跨帧过程或引用省略，请写成可独立出图的切入瞬间，后续动作移至画面演变。")

                if shot["num_raw"] != f"{shot['num']:02d}":
                    errors.append(f"[场{snum}] 拍号请使用 01、02 … 格式。")
                for field, label in zip(("visual", "camera_comp", "movement", "sound", "acting"),
                                        ("画面", "机位", "运镜", "声音", "表演")):
                    if is_vertical and field == "acting":
                        continue
                    if not shot[field].strip():
                        errors.append(f"[场{snum}] 拍{shot['num_raw']} 缺少{label}。")
        elif not beats:
            msg = f"[场{snum}] 未检测到 `#### B01｜节拍...` 分节标题。"
            if is_v2:
                errors.append(msg)
            else:
                warnings.append(msg)
        else:
            missing_beat_tier = [
                b["title"] for b in beats
                if not re.search(r"T[123]|轻快过场|慢压蓄势|快促升级|重击骤停|回落余波|节奏[：:]|配速[：:]", b["title"])
            ]
            if missing_beat_tier:
                errors.append(
                    f"[场{snum}] 有 {len(missing_beat_tier)} 个节拍标题未标明配速/节奏档位（示例：`{missing_beat_tier[0][:50]}`）。"
                )

        if not shots:
            errors.append(f"[场{snum}] 未解析到标准镜头表行（编号 `01..N`）。")
            continue

        # Duplicate & continuous shot numbering check
        actual_nums = [sh["num"] for sh in shots]
        seen_sn: Set[int] = set()
        dup_sn = sorted({n for n in actual_nums if n in seen_sn or seen_sn.add(n)})
        if dup_sn:
            errors.append(f"[场{snum}] 镜头编号存在重复：{', '.join(f'{n:02d}' for n in dup_sn)}。")
        expected_nums = list(range(1, len(shots) + 1))
        if actual_nums != expected_nums:
            errors.append(
                f"[场{snum}] 镜头编号未从 `01` 连续递增（实际：{actual_nums}；期望：{expected_nums}）。"
            )

        if is_v3:
            continue

        has_user_static_exempt = has_structured_static_exemption(sbody, is_v2=is_v2)

        creative_shots: List[Tuple[int, List[str]]] = []
        adv_comp_shots: List[Tuple[int, List[str]]] = []
        used_creative_codes: List[str] = []
        formal_shot_codes: Dict[int, Tuple[Set[str], Set[str]]] = {}

        for sh in shots:
            sn = sh["num"]
            shot_c_set: Set[str] = set()
            shot_m_set: Set[str] = set()

            if re.search(r"(?<![A-Za-z0-9])CAM-[A-Z0-9-]+(?![A-Za-z0-9])", sh["camera_comp"] + " " + sh["movement"]):
                warnings.append(f"[场{snum} 拍{sn:02d}] 导演思考正式表混入了下游工程机位编号 `CAM-X`，建议保持纯导演视角描述。")

            # Validate C codes in column 3
            comp_cites = extract_comp_citations(sh["camera_comp"])
            valid_adv_here: List[str] = []
            for ccode, clabel in comp_cites:
                if ccode not in comps:
                    errors.append(f"[场{snum} 拍{sn:02d}] 构图编号 `{ccode}` 不存在（真源字典为 C1-01..C5-16）。")
                else:
                    shot_c_set.add(ccode)
                    if clabel and not name_matches_dict(ccode, clabel, comps[ccode], COMPOSITION_ALIASES):
                        errors.append(
                            f"[场{snum} 拍{sn:02d}] 构图编号 `{ccode}` 与所写名称「{clabel}」不符（真源字典 `{ccode}` =「{comps[ccode]}」），请实查《电影构图武器库.md》修正。"
                        )
                    elif ccode.startswith(("C2-", "C3-", "C4-", "C5-")):
                        if len(re.sub(r"[`\sA-Za-z0-9\-·:：]+", "", sh["camera_comp"])) >= 14:
                            valid_adv_here.append(ccode)
                        else:
                            warnings.append(f"[场{snum} 拍{sn:02d}] 仅贴了构图编号 `{ccode}`，缺少具体前景/落位说明。")
            if valid_adv_here:
                adv_comp_shots.append((sn, valid_adv_here))

            # Validate 01-48 move codes in column 4
            move_cites = extract_move_citations(sh["movement"])
            valid_creative_here: List[str] = []
            excluded_moves = STATIC_MOVE_CODES | MICRO_MOVE_CODES | NON_CAMERA_MOVE_CODES | (
                EDITING_TRANSITION_CODES if is_v2 else set()
            )
            for mcode, mlabel in move_cites:
                if mcode not in moves:
                    errors.append(f"[场{snum} 拍{sn:02d}] 运镜编号 `{mcode}` 不存在（真源字典为 01–48）。")
                    continue
                shot_m_set.add(mcode)
                if mlabel and not name_matches_dict(mcode, mlabel, moves[mcode], MOVE_ALIASES):
                    if not re.search(r"硬切|停稳|保持|随后|触发|匹配|接|转|由|从|至|到", mlabel):
                        errors.append(
                            f"[场{snum} 拍{sn:02d}] 运镜编号 `{mcode}` 与所写名称「{mlabel}」不符（真源字典 `{mcode}` =「{moves[mcode]}」），请实查《导演视听武器与选型总表.md》修正。"
                        )
                        continue
                if mcode not in excluded_moves:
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

            formal_shot_codes[sn] = (shot_c_set, shot_m_set)

            quotes = re.findall(r"[“\"「]([^”\"」]+)[”\"」]", sh["acting"])
            cjk_in_quotes = sum(len(re.findall(r"[\u4e00-\u9fff]", q)) for q in quotes)
            if cjk_in_quotes > 40:
                warnings.append(
                    f"[场{snum} 拍{sn:02d}] 单行台词达 {cjk_in_quotes} 字（建议预判是否需下游拆组；若刻意单镜长台词可保留）。"
                )

        scene_creative_moves[snum] = used_creative_codes

        # 4. Audit / draft validation
        if is_v2:
            if skip_draft and explicit_v2:
                errors.append(
                    f"[场{snum}] 声明为新版导演方案（v2），严禁通过 `--no-draft` 跳过 `场{snum}_导演思考与核查.md` 跨文件对账。"
                )
            else:
                require_hook = bool(
                    re.search(r"<!--\s*episode-opening\s*-->|整集开场|独立发布开头", heading + "\n" + sbody[:300], flags=re.IGNORECASE)
                )
                a_err, a_warn, audit_exempt = validate_v2_audit_file(
                    v2_audit_path,
                    snum,
                    beats,
                    shots,
                    formal_shot_codes,
                    require_hook,
                    masters,
                    moves,
                    comps,
                    scenarios,
                )
                errors.extend(a_err)
                warnings.extend(a_warn)
                if audit_exempt:
                    has_user_static_exempt = True
        else:
            if not skip_draft:
                draft_path = eff_draft_dir / f"场{snum}_导演案头思考.md"
                d_err, d_warn = validate_v1_draft_file(draft_path, snum, len(shots), masters, comps, scenarios)
                errors.extend(d_err)
                warnings.extend(d_warn)

        # 5. Per-scene design reminder:
        #    - v2: no dynamic/static or push-shot count quota; gentle WARN only when ≥4 shots use zero C2–C5 compositions
        #    - v1 legacy: preserves original baseline ERROR/WARN behavior
        if len(shots) >= 4 and not has_user_static_exempt:
            if not is_v2:
                if len(creative_shots) < 2:
                    errors.append(
                        f"[场{snum}] 共 {len(shots)} 拍（常规场 ≥4 拍），机内动态/光学创意运镜仅 {len(creative_shots)} 拍"
                        f"（不含 `35/43/44/45/32/42` 与普通硬切）；请翻阅全量 48 运镜表补足。"
                    )
                elif len(creative_shots) == 2 and len(shots) >= 7:
                    warnings.append(
                        f"[场{snum}] 共 {len(shots)} 拍，当前有效机内创意运镜为 2 拍（可按需在戏眼/转折处评估是否拉大视听层次）。"
                    )

            if not adv_comp_shots:
                msg = (
                    f"[场{snum}] 共 {len(shots)} 拍，未在构图列使用任何 `C2–C5` 高级构图；"
                    + ("如基础构图已足够表达本场戏剧张力可直接保留。" if is_v2 else "须从《电影构图武器库.md》结合底图硬件为转折与戏眼选配，禁止全场只用基础构图敷衍。")
                )
                if is_v2:
                    warnings.append(msg)
                else:
                    errors.append(msg)
            elif not is_v2 and len(adv_comp_shots) == 1 and len(shots) >= 6:
                warnings.append(
                    f"[场{snum}] 共 {len(shots)} 拍，仅 1 拍使用了 `C2–C5` 标志性构图（可按剧情需要评估是否增加转折构图层次）。"
                )

    # 6. Multi-scene cross-scene move diversity observation (optional, non-prescriptive)
    if len(scene_creative_moves) >= 2:
        non_empty = [set(v) for v in scene_creative_moves.values() if v]
        if len(non_empty) >= 2:
            common = set.intersection(*non_empty)
            all_used = set.union(*non_empty)
            if len(common) >= 2 and len(all_used) <= len(common) + 1:
                warnings.append(
                    f"跨场手法可选观察：本集多场次共同使用了 {', '.join(sorted(common))}；如属刻意统一风格或母题呼应可直接保留，想拉开场际反差时再按需替换。"
                )

    return errors, warnings, scene_creative_moves


def check_execution(text: str, ref_dir: Path, scene=None, check_story=False):
    """验证本次交付记录及其引用，旧稿默认不启用。"""
    issues = []
    header = re.search(r"\A\s*# [^\n]+\s+## 本次导演执行记录\s*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not header:
        return ["一级标题后缺少本次导演执行记录"]
    report = header[1].strip()
    rows = [line.strip() for line in report.splitlines() if line.strip()]
    complete = "模式：完整创作" in rows
    if sum(r in {"模式：完整创作", "模式：局部调整"} for r in rows) != 1:
        issues.append("需标明唯一创作模式")
    scopes = set(re.findall(r"场(\d+)", next((r for r in rows if r.startswith("范围：")), "")))
    scenes = {n: body for n, _, body in split_scenes(text)[0]}
    if not scopes or scopes - scenes.keys():
        issues.append("范围未对应正式场次")
    if scene and f"{int(re.sub('[^0-9]', '', scene)):02d}" not in scopes:
        issues.append("记录未覆盖指定场次")
    active = set()
    by_scene = "记录：按场" in rows
    if by_scene:
        if any(re.match(r"0[1-8] ", row) for row in rows):
            issues.append("按场记录不能混用八项记录")
    else:
        # 旧稿仍按原有八项签署结果检查。
        for i in range(1, 9):
            found = [r.split("｜", 2) for r in rows if r.startswith(f"{i:02} ")]
            if len(found) != 1 or len(found[0]) != 3 or not found[0][2].strip():
                issues.append(f"模块{i:02} 缺项、重复或缺少结果")
                continue
            state = found[0][1]
            if state == "已执行":
                active.add(i)
            elif complete or i == 8 or state != "未涉及":
                issues.append(f"模块{i:02} 未完成")
        if not active - {8} and not complete:
            issues.append("局部调整缺少实际参与的专业模块")
    # 引用可以省略，写出的每条仍须可追溯。
    for row in rows:
        if row.startswith(("手法参考｜", "导演取舍｜", "剧情补充｜")):
            location = re.fullmatch(r"场(\d+)拍\d+", row.split("｜")[1])
            if not location or location[1] not in scopes:
                issues.append(f"记录位置无效或超出范围：{row}")
    for n in scopes & scenes.keys():
        shots = {int(x) for x in re.findall(r"^\s*\|\s*(\d+)\s*\|", scenes[n], re.M)}
        if MARK.search(scenes[n]):
            shots = {int(match[1]) for match in TITLE.finditer(scenes[n])}
        has_story = any(row.startswith(f"剧情补充｜场{n}拍") for row in rows)
        if by_scene:
            required = ["导演取舍"]
            review_story = complete or has_story
        else:
            required = ["二度创作", "增镜取舍"] if 4 in active else []
            review_story = 4 in active
        if check_story and review_story:
            required.append("剧情补充")
            states = set()
            for row in rows:
                if not row.startswith(f"剧情补充｜场{n}拍"):
                    continue
                fields = row.split("｜", 3)
                if len(fields) != 4 or fields[2] not in {"新增", "沿用", "未新增"} or not fields[3].strip():
                    issues.append(f"场{n} 剧情补充缺少有效类别或具体说明")
                else:
                    states.add(fields[2])
            if len(states & {"新增", "未新增"}) != 1:
                issues.append(f"场{n} 需明确本次新增内容或未新增的理由，两者不可同时出现")
        if any(row.startswith(f"手法参考｜场{n}拍") for row in rows):
            required.append("手法参考")
        for name in required:
            entries = [r.split("｜") for r in rows if r.startswith(name + "｜场" + n)
                       and re.match(r"场" + n + r"(?:拍\d+)?$", r.split("｜")[1])]
            if not entries:
                issues.append(f"场{n} 缺少{name}")
            for entry in entries:
                if len(entry) < (4 if name == "手法参考" else 3) or not entry[-1].strip():
                    issues.append(f"场{n} {name}缺少说明")
                    continue
                if name != "增镜取舍":
                    shot = re.search(r"拍(\d+)$", entry[1])
                    if not shot or int(shot[1]) not in shots:
                        issues.append(f"场{n} {name}未对应正式拍号")
                if name == "手法参考" and entry[2] not in {f.name for f in ref_dir.glob("*.md")}:
                    issues.append(f"场{n} 未找到手法参考文件")
    if not any(re.fullmatch(r"主控二次验收｜通过｜\S.*", row) for row in rows):
        issues.append("缺少主控二次验收结论")
    if re.search(r"<[^>]+>", report):
        issues.append("执行记录仍有模板占位符")
    return issues


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate docs/H3导演思考.md and docs/场NN_导演思考与核查.md against all 4 reference libraries."
    )
    parser.add_argument("plan_md", type=Path, help="Path to docs/H3导演思考.md")
    parser.add_argument(
        "--audit-dir",
        type=Path,
        default=None,
        help="Directory containing v2 场NN_导演思考与核查.md (default: <plan_md.parent>)",
    )
    parser.add_argument(
        "--draft-dir",
        type=Path,
        default=None,
        help="Directory containing legacy v1 场NN_导演案头思考.md (default: <plan_md.parent>/tmp)",
    )
    parser.add_argument("--scene", type=str, default=None, help="Only validate one scene (e.g. 01 or 场01)")
    parser.add_argument(
        "--no-draft",
        action="store_true",
        help="Skip legacy v1 docs/tmp/ draft check (blocked on explicit v2 scenes)",
    )
    parser.add_argument("--check-execution", action="store_true", help="核对导演执行记录与正式拍号")
    parser.add_argument("--check-story", action="store_true", help="同时核对逐场剧情补充、取舍与拍号")
    parser.add_argument("--script", type=Path, help="用同范围姓名冒号式原剧本核对 v5、v4 对白原字、发声者与顺序")
    parser.add_argument("--check-quality", action="store_true", help="检查 v5 内容压缩风险，命中时返回 2 待复核")
    args = parser.parse_args()

    if not args.plan_md.exists():
        print(f"[FAIL] 导演思考文件不存在：{args.plan_md}", file=sys.stderr)
        return 1

    ref_dir = Path(__file__).resolve().parent.parent / "references"
    errors, warnings, scene_moves = validate_plan(
        args.plan_md,
        ref_dir,
        draft_dir=args.draft_dir,
        audit_dir=args.audit_dir,
        target_scene=args.scene,
        skip_draft=args.no_draft,
    )

    if args.script and not errors:
        scenes, _ = split_scenes(args.plan_md.read_text(encoding="utf-8"))
        selected = [body for n,_,body in scenes if not args.scene or int(n)==int(args.scene.removeprefix("场"))]
        try:
            errors.extend(dialogue_errors(selected, args.script.read_text(encoding="utf-8")))
        except (ValueError, OSError) as exc:
            errors.append(f"对白核对失败 {exc}")
    if args.check_execution or args.check_story:
        errors.extend(check_execution(args.plan_md.read_text(encoding="utf-8"), ref_dir, args.scene, check_story=args.check_story))
    quality = []
    if args.check_quality and not errors:
        from director_cards import V5
        from director_quality import review
        scenes, _ = split_scenes(args.plan_md.read_text(encoding="utf-8"))
        for n, _, body in scenes:
            if args.scene and int(n) != int(args.scene.removeprefix("场")):
                continue
            if V5.search(body):
                quality.extend(f"场{n} {msg}" for msg in review(read_cards(body)))
            else:
                quality.append(f"场{n} 非 v5 稿，需人工复核")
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
    if quality:
        print(f"内容预警 {len(quality)} 条，需逐条核实")
        print("\n".join(quality))
        print("RESULT: REVIEW")
        return 2
    if args.check_quality:
        print("未命中压缩规则，仍需逐栏人工复核")
    print("\nRESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
