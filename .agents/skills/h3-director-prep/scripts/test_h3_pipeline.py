#!/usr/bin/env python3
"""Automated regression & contract test suite for:
1. `.agents/skills/director-thinking/scripts/check_director_plan.py`
2. `.agents/skills/h3-director-prep/scripts/check_h3_prompt.py`
3. Cross-compatibility with untouched `.agents/skills/05-scsp/scripts/u08.py`

Read-only with respect to `第24集/`, `05-scsp/`, and `tail-frame-capture/`.
Standard library only. Exit code 0 = ALL PASS, 1 = FAILURE.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import types
from pathlib import Path
from typing import List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[4]
CHECK_H3_PATH = REPO_ROOT / ".agents/skills/h3-director-prep/scripts/check_h3_prompt.py"
CHECK_PLAN_PATH = REPO_ROOT / ".agents/skills/director-thinking/scripts/check_director_plan.py"
U08_PATH = REPO_ROOT / ".agents/skills/05-scsp/scripts/u08.py"
DIRECTOR_REF_DIR = REPO_ROOT / ".agents/skills/director-thinking/references"
EP24_DIR = REPO_ROOT / "第24集"


def load_module(name: str, path: Path):
    parent = str(path.parent)
    if parent not in sys.path:
        sys.path.insert(0, parent)
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_cli(script: Path, args: List[str], cwd: Path = REPO_ROOT) -> Tuple[int, str]:
    proc = subprocess.run(
        [sys.executable, "-B", str(script), *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
    )
    return proc.returncode, proc.stdout + proc.stderr


def make_dummy_episode(tmp: Path) -> Tuple[Path, Path, Path, Path]:
    """Create a minimal episode directory with real dummy image/audio/tail-frame files."""
    ep = tmp / "第99集"
    (ep / "h3_提示词").mkdir(parents=True)
    (ep / "docs").mkdir(parents=True)
    (ep / "参考帧").mkdir(parents=True)
    scene_dir = ep / "资产/场景/客厅_夜景/基础视角"
    scene_day_dir = ep / "资产/场景/客厅_日间/基础视角"
    char_dir = ep / "资产/人物/林晚/服装1"
    aud_dir = ep / "资产/人物/林晚/音色"
    for d in (scene_dir, scene_day_dir, char_dir, aud_dir):
        d.mkdir(parents=True)
    scene_img = scene_dir / "客厅夜景.png"
    scene_day_img = scene_day_dir / "01.png"
    char_img = char_dir / "林晚_角色卡.png"
    aud_file = aud_dir / "林晚音色.mp3"
    story_tail = ep / "参考帧/01A_剧情尾帧.png"
    pano_tail = ep / "参考帧/01A_全景尾帧.png"
    for f in (scene_img, scene_day_img, char_img, aud_file, story_tail, pano_tail):
        f.write_bytes(b"stub")
    return ep, scene_img, char_img, aud_file


def canonical_ref2va_md(
    duration: int = 12,
    extra_uploads: str = "",
    summary_line: str | None = None,
    retention_extra: str = "",
    detail_shots: str | None = None,
    remarks: str = "",
    heading: str = "## 提示词",
    fence_lang: str = "text",
    summary_inline: bool = False,
    subject_defs_override: str | None = None,
    upload_rows_override: str | None = None,
) -> str:
    uploads = upload_rows_override or (
        "| Picture 1 | `../资产/场景/客厅_夜景/基础视角/客厅夜景.png` | 夜景客厅底图 |\n"
        "| Picture 2 | `../资产/人物/林晚/服装1/林晚_角色卡.png` | 林晚角色卡 |\n"
        f"{extra_uploads}"
        "| Audio 1 | `../资产/人物/林晚/音色/林晚音色.mp3` | 林晚音色 |"
    )
    defs = subject_defs_override or (
        "<Subject 1> 参考 <Picture 1>，低照度暖调夜景客厅场景，左侧深灰沙发与穿衣镜，右侧原木门框。\n"
        "<Subject 2> (S1) 参考 <Picture 2>，年轻女性林晚，黑色长发，身穿浅灰毛衣。\n"
        "<Audio 1> (S1) 林晚的干净中文音色。"
    )
    sum_text = summary_line or (
        f"[reference generation + audio reference] 生成 {duration} 秒真人实拍夜景客厅片段，林晚在客厅中景缓推交锋后落稳。"
    )
    sum_block = f"summary: {sum_text}" if summary_inline else f"summary:\n{sum_text}"
    shots = detail_shots or (
        "[Shot 1] 35mm 中景平视，暖调低照度夜景实拍，自然中等反差，无过度锐化。<Subject 1> 内，左侧沙发旁画面留白充分，<Subject 2> (S1) 站在画右中景，用 <Audio 1> 的音色，低声平稳说：<d>[Mandarin] 今晚把话说清楚。</d> 说完双唇自然轻合，镜头缓慢前推至近景稳停。\n"
        "[Shot 2] At 00:06.000, 50mm 过肩中近景，<Subject 2> 侧身望向画左门框，镜头轻缓横移揭示门缝暖光，停稳 2 秒。"
    )
    return (
        f"# 场01 01A 提示词\n\n"
        f"- 总时长：{duration} 秒\n\n"
        f"## 素材上传顺序\n\n"
        f"| 标签 | 路径 | 用途 |\n"
        f"|---|---|---|\n"
        f"{uploads}\n\n"
        f"{heading}\n\n"
        f"```{fence_lang}\n"
        f"subject_definitions:\n"
        f"{defs}\n\n"
        f"{sum_block}\n\n"
        f"retention_analysis:\n"
        f"<Subject 1>: fully_preserved - 保持夜景客厅空间布局、暖光色温与材质。\n"
        f"<Subject 2>: fully_preserved - 保持林晚五官发型与浅灰毛衣一致。\n"
        f"<Audio 1>: reference - 仅取音色与发声质感，不复用原台词与底噪。\n"
        f"{retention_extra}\n"
        f"detailed_description:\n"
        f"{shots}\n\n"
        f"overall_soundscape:\n"
        f"低照度夜间室内极轻环境底噪与衣物微响。\n\n"
        f"non_diegetic_music:\n"
        f"N/A\n"
        f"```\n"
        f"{remarks}\n"
    )


def run_tests() -> int:
    failures: List[str] = []

    def check(name: str, cond: bool, detail: str = ""):
        if cond:
            print(f"  [PASS] {name}")
        else:
            print(f"  [FAIL] {name} :: {detail}")
            failures.append(f"{name}: {detail}")

    chk_plan = load_module("check_director_plan", CHECK_PLAN_PATH)
    chk_h3 = load_module("check_h3_prompt", CHECK_H3_PATH)
    u08 = load_module("u08", U08_PATH)

    def pause_warning(prose):
        sample = f"[Shot 1] 中景。{prose}，语速偏慢。<d>[Chinese] 水已经放好了。</d> <d>[Chinese] 脱衣服吧。</d>"
        return any("明示停顿" in w for w in chk_h3.check_shot_pacing_and_action_budget(sample, 6))

    check("停留后才行动须复核对白余量", pause_warning("停留 1.5 秒后，关水转身"))
    check("并行、否定与原话不重复计停顿", not any(pause_warning(p) for p in (
        "同步停留 1.5 秒后", "不要停留 1.5 秒后再走", "<d>[Chinese] 好。停留 1.5 秒后再说。</d>")))
    def sketch_ok(label="仅用白描尾帧", filename="05D_贴门-U00-v1_接点f361_剧情尾帧白描.png",
                  retention="weak_reference", raw=False, mode="Ref2VA", prefix=""):
        line = "入向尾帧开关：[" + label + "]｜来源组=05D｜来源版本=U00-v1｜采用帧=361"
        need_raw, need_pano, primary = chk_h3.parse_inbound_tail_switches(line)
        originals = [("Picture 2", "05D_贴门-U00-v1_接点f361_剧情尾帧.png")] if raw else []
        return need_raw is False and need_pano == ("并存" in label) and not chk_h3.check_tail_cycle(
            primary, originals, [("Picture 3", filename)] if filename else [], mode,
            {"retention_analysis": "<Picture 3>: " + retention, "summary": prefix})

    check("首段及后续白描不需要续拍代数", sketch_ok())
    check("白描可与全景并存", sketch_ok("白描尾帧 + 全景尾帧并存"))
    check("旧卡白描继续可用", sketch_ok("仅用白描尾帧｜A链=2→0"))
    check("拒绝白描锁帧", not sketch_ok(retention="fully_preserved"))
    check("拒绝白描走 Base", not sketch_ok(mode="Base"))
    check("拒绝白描任务前缀锁帧", not sketch_ok(prefix="[keyframe completion]"))
    check("拒绝白描与原图同时上传", not sketch_ok(raw=True))
    check("拒绝缺白描", not sketch_ok(filename=""))
    for wrong in ("05E_贴门-U00-v1_接点f361", "05D_贴门-U00-v2_接点f361", "05D_贴门-U00-v1_接点f362"):
        check("拒绝错误白描来源 " + wrong, not sketch_ok(filename=wrong + "_剧情尾帧白描.png"))
    timing = chk_h3.check_card_timing
    def audio_errors(role, task):
        return chk_h3.check_audio_roles({"summary": f"[reference generation + {task}] 生成 5 秒",
                                         "retention_analysis": f"<Audio 1>: {role} - 声音"})
    check("音色参考与原声复制分别可用", not audio_errors("reference", "audio reference")
          and not audio_errors("partially_copy", "audio reuse"))
    check("拒绝图片标记用于音色", bool(audio_errors("fully_preserved", "audio reference")))
    check("拒绝参考音色缺任务声明", bool(audio_errors("reference", "reference generation")))
    shot = "[Shot 1] 画外报幕声中，母亲起身，女儿迈步。<d>[Chinese] 有请许兰老师！</d>"
    check("独立画外报幕与起身迈步同步", not chk_h3.check_shot_pacing_and_action_budget(shot, 5))
    check("听完再行动保留等待", bool(chk_h3.check_shot_pacing_and_action_budget(shot.replace("声中", "听完才"), 5)))
    _, tail_errors, _ = chk_h3.parse_duration_seconds("总时长：5 秒", "高位站位参考图\n" + shot,
        True, "[reference generation] 生成 5 秒", timeline_text=shot)
    check("单镜入向全景参考不算出向尾镜", not tail_errors, str(tail_errors))
    check("旧卡无时间复核行保持兼容", not timing("0–3秒对白", 2))
    check("交接后对白与运镜并行", not timing("时间复核：交接 0-1；对白 1-4 接交接；横移 1-3", 4))
    check("抢在托稳前松手", any("完成前" in w for w in timing("时间复核：托稳 0-2；松手 1-3 接托稳", 4)))
    over = timing("- 时间复核：对白 0-3；横移 1-4；停顿 5-6 接对白", 5)
    check("重叠取并集，间隙不抵消末尾停顿越界", len(over) == 1 and "占用 5 秒" in over[0] and "结束 6 秒" in over[0])
    check("错序、缺前项与重复命名", len(timing("时间复核：甲 2-1；乙 1-2 接丙；乙 2-3", 4)) == 3)

    check("明确的技术尾镜与正戏分算", not timing("时间复核：停顿 7–9 秒；硬切尾镜 9-12", 9, 12))
    check("尾镜不符不能放过", bool(timing("时间复核：硬切尾镜 8-12", 9, 12)))
    check("正戏越界不被尾镜吞掉", bool(timing("时间复核：动作 8-10；硬切尾镜 9-12", 9, 12)))
    check("明确唯一的前项简称", not timing("时间复核：认真端详两秒 0-2；说话 2-4 接端详", 4))
    check("有歧义的前项不能猜", bool(timing("时间复核：甲端详 0-1；乙端详 1-2；答 2-4 接端详", 4)))
    scene = "|03|门口等候（约18秒）|固定|\n|04|窗边（约10秒）|固定|"
    ledger = "| 01A | 03A | 无 | 拍03 剪入13秒 | 13s |\n| 01B | 03B | 无 | 拍03 剪入5秒 | 5s |"
    compare = chk_h3.check_director_timing
    check("拆组跨段合计不误判缩短", not compare(scene, ledger, "01B", 5))
    check("长镜漏掉等待必须提示", any("10 秒" in msg for msg in compare(
        scene, "| 01A | 04 | 无 | 拍04 剪入3秒 | 4s |", "01A", 4)))
    check("旧卡单拍对照不把技术尾镜算入", not compare(scene, "| 01A | 04 | 无 | 等候 | 13s |", "01A", 10))
    primary = "仅用剧情尾帧｜用户指定原图｜来源组=05D｜来源版本=U00-v1｜采用帧=361"
    filename = "05D_贴门-U00-v1_接点f361_剧情尾帧.png"
    def tail_errors(name):
        return chk_h3.check_tail_cycle(primary, [("Picture 3", name)], [], "Ref2VA", {})
    check("采用帧、版本和来源组匹配", not tail_errors(filename))
    for bad in ("05D", "v1", "361"):
        check("拒绝错误来源 " + bad, bool(tail_errors(filename.replace(bad, bad + "2"))))
    old = "- 入向尾帧开关：仅用全景尾帧"
    parse = chk_h3.parse_inbound_tail_switches
    check("待审核建议不覆盖旧开关", parse(old + "\n返修建议：仅用剧情尾帧")[:2] == (False, True))
    check("仅明确确认的返修开关生效", parse(old + "\n已确认返修入向尾帧开关：" + primary)[:2] == (True, False))
    sample = "走廊。[Shot 2] 下方亮屏。\n[Shot 1] 近景。\n[Shot 2] At 00:03.000, 反打。"
    check("共同光位说明里的镜号不当作切点", [r[0] for r in chk_h3.split_timeline_shots(sample)] == [1, 2])

    print("=== 1. check_director_plan.py 字典完整性与规则测试 ===")
    masters, moves, comps, scenarios, dict_err = chk_plan.load_dictionaries(DIRECTOR_REF_DIR)
    check("四库真源零缺失 (29/48/80/17)", not dict_err and len(masters) == 29 and len(moves) == 48 and len(comps) == 80 and len(scenarios) == 17,
          f"err={dict_err}, counts={len(masters)}/{len(moves)}/{len(comps)}/{len(scenarios)}")

    # Real Ep24 regression (read-only)
    rc, out = run_cli(CHECK_PLAN_PATH, [str(EP24_DIR / "docs/H3导演思考.md")])
    check("现用导演稿通过对应版本校验", rc == 0 and "RESULT: PASS" in out, out[:500])
    sample = DIRECTOR_REF_DIR / "导演样稿_再缝一针.md"
    with tempfile.TemporaryDirectory() as root:
        plan = Path(root) / "H3导演思考.md"
        source = sample.read_text(encoding="utf-8")
        for name, content, expected in [
            ("无需绑定技法", source, 0),
            ("漏掉首拍", source.replace("|01|", "|09|", 1), 1),
            ("漏掉表演栏", source.replace("|表演与台词|", "|其他|", 1), 1),
        ]:
            plan.write_text(content, encoding="utf-8")
            code, report = run_cli(CHECK_PLAN_PATH, [str(plan)])
            check("v3 " + name, code == expected and "Traceback" not in report, report[:400])

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        docs = tmp / "docs"
        draft_dir = docs / "tmp"
        draft_dir.mkdir(parents=True)

        # Synthetic valid 4-shot scene + bound draft
        valid_plan = docs / "H3导演思考.md"
        valid_plan.write_text(
            "# 测试集 H3 导演思考\n\n"
            "## 场01　客厅对峙\n\n"
            "### 本场已看图锁定资产白名单\n"
            "| 类别 | 路径 |\n|---|---|\n| 场景 | `资产/场景/客厅/01.png` |\n\n"
            "**整场节奏曲线**：慢压蓄势（拍01–02）→ 快促升级（拍03）→ 重击骤停（拍04）。\n\n"
            "#### 节拍一：入室试探 ｜ 节奏：慢压蓄势（T2）\n"
            "| 编号 | 直观画面 | 机位构图+焦段 | 运镜设计 | 音效 | 表演 |\n"
            "|---|---|---|---|---|---|\n"
            "| 01 | 门缝后主角露半张脸观察客厅。 | 基础视角 · 眼平 · `C3-01 门轴偏置`：前景左暗色门框占三分之一，中景右露出沙发与人物。<br>35mm 中景 | 遮挡横移揭示（`33`）：随门锁轻响机位从暗门框向右缓缓滑开，露出沙发侧全貌后稳停。 | 锁舌轻响。 | 眼神收紧。 |\n"
            "| 02 | 焦点从前景茶杯移向后景立于窗边的对手。 | 基础视角 · 眼平 · `C2-02 镜面分裂`：左镜面倒映侧脸，右实景立窗边形成视觉割裂。<br>50mm 中近景 | 焦点转移（`09`）：听见对方开口瞬间，焦点从前景茶杯 0.8 秒丝滑移向后景对手双眼定格。 | 低沉底噪。 | 喉结轻滚。 |\n"
            "#### 节拍二：摊牌骤停 ｜ 节奏：重击骤停（T3）\n"
            "| 编号 | 直观画面 | 机位构图+焦段 | 运镜设计 | 音效 | 表演 |\n"
            "|---|---|---|---|---|---|\n"
            "| 03 | 镜头极缓微推锁死对手冷笑。 | 基础视角 · 眼平 · `C1-13 单人特写`：人物居画中，背景落地窗虚化。<br>85mm 特写 | 极缓微推（`43`）：随对方冷笑极缓前推半寸锁死眼角肌肉微颤。 | 空气骤静。 | 嘴角轻扯。 |\n"
            "| 04 | 主角低头沉默三秒。 | 基础视角 · 眼平 · `C1-06 留白`：人物居画左，右侧大片暗灰墙面压迫。<br>50mm 近景 | 固定机位（`35 定机`）：全程纹丝不动留出 2 秒沉默余波。 | 时钟滴答。 | 双唇轻合。 |\n",
            encoding="utf-8",
        )
        (draft_dir / "场01_导演案头思考.md").write_text(
            "# 场01 案头草稿\n\n"
            "- 大师拍法落地：`M05` → 拍01/02：借门轴遮挡与前后景移焦制造视线压迫；`M13` → 拍04：留白定机放慢沉默余波。\n"
            "- 情境：`Q03 密室对峙`\n",
            encoding="utf-8",
        )
        rc, out = run_cli(CHECK_PLAN_PATH, [str(valid_plan)])
        check("合法 4 拍导演方案 + 绑定案头草稿通过", rc == 0, out)

        # Empty-shell creative move & 1-shot-stacking-3-moves must FAIL
        bad_shell = docs / "bad_shell.md"
        bad_shell.write_text(
            "## 场01　空壳测试\n\n### 本场已看图锁定资产白名单\n- ok\n**节奏曲线**：慢→快\n\n"
            "#### 节拍一 ｜ 节奏：慢压蓄势\n"
            "| 编号 | 画面 | 机位构图 | 运镜 | 音效 | 表演 |\n|---|---|---|---|---|---|\n"
            "| 01 | 画面1 | `C3-01 门轴偏置` 前景暗门框占画左三分之一，人物居右。35mm | 采用 `09` + `33` + `34`，极具电影感 | 底噪 | 表演 |\n"
            "| 02 | 画面2 | `C1-02 三分法` 人物居左，右侧留白背景。50mm | 氛围空镜（`32`）停 2 秒后切回同构图回环（`42`） | 底噪 | 表演 |\n"
            "| 03 | 画面3 | `C1-13 单人特写` 人物居正中，背景柔和虚化。85mm | 极缓微推（`43`）随呼吸微推半寸稳停 | 底噪 | 表演 |\n"
            "| 04 | 画面4 | `C1-06 留白` 人物靠画左，右大块留白。50mm | 固定机位（`35`）全程静止留白 | 底噪 | 表演 |\n",
            encoding="utf-8",
        )
        rc, out = run_cli(CHECK_PLAN_PATH, [str(bad_shell), "--no-draft"])
        check("空壳贴号与 32/42/43 不计分被拦截", rc == 1 and "空壳贴号不计分" in out and "机内动态/光学创意运镜仅 0 拍" in out, out)

        # 1 shot stacking 3 valid moves still counts as ONLY 1 shot -> FAIL (<2)
        one_shot_stack = docs / "one_shot_stack.md"
        one_shot_stack.write_text(
            "## 场01　单拍叠号测试\n\n### 本场已看图锁定资产白名单\n- ok\n**节奏曲线**：慢→快\n\n"
            "#### 节拍一 ｜ 节奏：慢压蓄势\n"
            "| 编号 | 画面 | 机位构图 | 运镜 | 音效 | 表演 |\n|---|---|---|---|---|---|\n"
            "| 01 | 画面1 | `C3-01 门轴偏置` 前景门框占左三分之一，主体在右侧。35mm | 遮挡横移揭示接短弧跟收再移焦（`33 → 34 → 09`）：随开门向右滑开绕至正面并移焦后景稳停 | 底噪 | 表演 |\n"
            "| 02 | 画面2 | `C1-02 三分法` 人物居左，右侧背景。50mm | 固定机位（`35`）全程静止 | 底噪 | 表演 |\n"
            "| 03 | 画面3 | `C1-13 单人特写` 人物居正中，背景虚化。85mm | 极缓微推（`43`）微推半寸稳停 | 底噪 | 表演 |\n"
            "| 04 | 画面4 | `C1-06 留白` 人物靠画左。50mm | 氛围空镜（`32`）与同构图回环（`42`）停稳 | 底噪 | 表演 |\n",
            encoding="utf-8",
        )
        rc, out = run_cli(CHECK_PLAN_PATH, [str(one_shot_stack), "--no-draft"])
        check("单拍叠 3 个运镜编号只计 1 拍（<2 被拦）", rc == 1 and "仅 1 拍" in out, out)

        # Out-of-range M binding in draft -> FAIL
        (draft_dir / "场01_导演案头思考.md").write_text("# 案头\n- `M05` → 拍99：超范围\n", encoding="utf-8")
        rc, out = run_cli(CHECK_PLAN_PATH, [str(valid_plan)])
        check("案头草稿 M 拍法绑定超范围拍号被拦", rc == 1 and "超出本场范围的拍号 `拍99`" in out, out)

        # Short 3-shot scene & user static exemption -> PASS
        short_plan = docs / "short_and_exempt.md"
        short_plan.write_text(
            "## 场01　三拍短场\n\n### 本场已看图锁定资产白名单\n- ok\n**节奏曲线**：轻快过场\n\n"
            "#### 节拍一 ｜ 节奏：轻快过场\n"
            "| 编号 | 画面 | 机位构图 | 运镜 | 音效 | 表演 |\n|---|---|---|---|---|---|\n"
            "| 01 | 画面1 | `C1-02 三分法` 人物居左。35mm | 固定机位（`35`） | 底噪 | 表演 |\n"
            "| 02 | 画面2 | `C1-13 单人特写` 人物居中。85mm | 固定机位（`35`） | 底噪 | 表演 |\n"
            "| 03 | 画面3 | `C1-06 留白` 人物靠右。50mm | 固定机位（`35`） | 底噪 | 表演 |\n\n"
            "## 场02　用户明示静观豁免\n\n### 本场已看图锁定资产白名单\n- ok\n**节奏曲线**：静观长留白（用户明示本场走全固定静观豁免）\n\n"
            "#### 节拍一 ｜ 节奏：回落余波\n"
            "| 编号 | 画面 | 机位构图 | 运镜 | 音效 | 表演 |\n|---|---|---|---|---|---|\n"
            "| 01 | 画面1 | `C1-02 三分法` 人物居左。35mm | 固定机位（`35`） | 底噪 | 表演 |\n"
            "| 02 | 画面2 | `C1-13 单人特写` 人物居中。85mm | 固定机位（`35`） | 底噪 | 表演 |\n"
            "| 03 | 画面3 | `C1-06 留白` 人物靠右。50mm | 固定机位（`35`） | 底噪 | 表演 |\n"
            "| 04 | 画面4 | `C1-01 居中对称` 人物居中。50mm | 固定机位（`35`） | 底噪 | 表演 |\n",
            encoding="utf-8",
        )
        rc, out = run_cli(CHECK_PLAN_PATH, [str(short_plan), "--no-draft"])
        check("3 拍短场与用户明示静观豁免正常通过", rc == 0, out)

    print("\n=== 1B. check_director_plan.py v2 核查文件与双向对账测试 ===")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        docs = tmp / "docs"
        docs.mkdir(parents=True)

        def make_v2_formal(
            extra_top: str = "",
            scene_flag: str = "<!-- director-plan: v2 -->\n<!-- episode-opening -->",
            shot2_comp: str = "`C2-02 镜面分裂`：左镜面倒映侧脸，右实景立窗边。",
            shot2_move: str = "`09 焦点转移`：听见对方开口瞬间，焦点从前景茶杯 0.8 秒丝滑移向后景对手双眼停稳。",
            shot1_move: str = "`33 遮挡横移揭示`：随门锁轻响机位从暗门框向右缓缓滑开，露出沙发侧全貌后稳停。",
            shot3_comp: str = "`C1-13 单人特写`：人物居画中，背景落地窗虚化。",
            shot3_move: str = "`07 人物环绕高光`：台词落下瞬间镜头顺时针绕主体 360° 闭合环绕回到正面窗光位停稳。",
            shot4_comp: str = "`C1-06 留白`：人物居画左，右侧大片暗灰墙面压迫。",
            shot4_move: str = "`35 定机`：全程固定纹丝不动留出 2 秒沉默余波。",
        ) -> str:
            return (
                "# 测试集 H3 导演思考\n\n"
                "## 场01　客厅对峙\n"
                f"{scene_flag}\n"
                f"{extra_top}\n"
                "### 本场已看图锁定资产白名单\n"
                "| 类别 | 路径 | 核验 | 备注 |\n|---|---|---|---|\n"
                "| 场景 | `资产/场景/客厅/01.png` | 平视暖光 | 主空间 |\n\n"
                "### 干扰数字 6 列表（绝不能被误读为正式镜头表）\n"
                "| 序号 | 道具 | 数量 | 位置 | 颜色 | 状态 |\n|---|---|---|---|---|---|\n"
                "| 01 | 茶杯 | 2 | 桌面 | 白色 | 满杯 |\n"
                "| 99 | 门牌 | 1 | 门口 | 黑色 | 固定 |\n\n"
                "```markdown\n"
                "| 编号 | 直观画面 | 机位构图 | 运镜设计 | 音效 | 表演 |\n"
                "|---|---|---|---|---|---|\n"
                "| 88 | 代码块示例 | `C9-99 假构图` | `99 假运镜` | 无 | 无 |\n"
                "```\n\n"
                "**整场节奏曲线**：轻快过场（拍01）→ 慢压蓄势（拍02）→ 重击骤停（拍03–04）。\n\n"
                "#### B01｜节拍一：入室切入 ｜ 节奏：轻快过场（T1）\n"
                "| 编号 | 直观画面 | ①机位摆位、俯仰与构图手法 + ②景别焦段 | ③运镜设计 | ④音效与声场配合 | ⑤演员表情体态与台词指导 |\n"
                "|---|---|---|---|---|---|\n"
                f"| 01 | 门缝后主角露半张脸，桌上放着水杯 \\| 钥匙。 | 基础视角 · 眼平 · `C3-01 门轴偏置`：前景左暗门框占三分之一，中景右露出沙发与人物。<br>35mm 中景 | {shot1_move} | 锁舌轻响。 | 眼神收紧。 |\n\n"
                "#### B02｜节拍二：镜面暗流 ｜ 节奏：慢压蓄势（T2）\n"
                "| 编号 | 直观画面 | ①机位摆位、俯仰与构图手法 + ②景别焦段 | ③运镜设计 | ④音效与声场配合 | ⑤演员表情体态与台词指导 |\n"
                "|---|---|---|---|---|---|\n"
                f"| 02 | 焦点从前景茶杯移向后景立于窗边的对手。 | 基础视角 · 眼平 · {shot2_comp}<br>50mm 中近景 | {shot2_move} | 低沉底噪。 | 喉结轻滚。 |\n\n"
                "#### B03｜节拍三：摊牌骤停 ｜ 节奏：重击骤停（T3）\n"
                "| 编号 | 直观画面 | ①机位摆位、俯仰与构图手法 + ②景别焦段 | ③运镜设计 | ④音效与声场配合 | ⑤演员表情体态与台词指导 |\n"
                "|---|---|---|---|---|---|\n"
                f"| 03 | 镜头完整 360° 环绕锁死对手摊牌瞬间。 | 基础视角 · 眼平 · {shot3_comp}<br>50mm 近景 | {shot3_move} | 空气骤静。 | 嘴角轻扯。 |\n"
                f"| 04 | 主角低头沉默两秒，右侧大片暗灰墙面。 | 基础视角 · 眼平 · {shot4_comp}<br>50mm 近景 | {shot4_move} | 时钟滴答。 | 双唇轻合。 |\n"
            )

        def make_v2_audit(
            hook_line: str = "- **0–3 秒开场钩子**：0.5 秒门锁咔哒轻响后门框滑开露半张紧绷侧脸，立刻建立暗中窥伺冲突",
            exempt_line: str = "- **静观豁免确认**：无",
            master_block: str = (
                "- `M05` 纵深三层同框双信息 → 拍01/02：借门轴遮挡与前景茶杯移焦后景对手制造压迫纵深\n"
                "- `M13` 倾听镜压过说话镜 → 拍04：重话落地后死守听者低头沉默两秒扛住情绪重量\n"
            ),
            b1_adopted: str = "拍01（`C3-01 门轴偏置` / `33 遮挡横移揭示`）",
            b2_adopted: str = "拍02（`C2-02 镜面分裂` / `09 焦点转移`）",
            b3_adopted: str = "拍03（`C1-13 单人特写` / `07 人物环绕高光`）；拍04（`C1-06 留白` / `35 定机`）",
            b3_rejected: str = "拍03（对比替代：`C1-11 过肩镜头` + `35 定机`常规正反打硬切；舍弃理由：会退回常规谈话感，丢失摊牌时刻空间围困与孤立张力）",
            b3_keep_cut: str = "切口 02→03（镜面移焦落稳后直切摊牌环绕）、切口 03→04（环绕停稳重话落尽后直切静默反应）",
            b2_anti_ping: str = "拍02 用 `09 焦点转移` 一镜把注意力从前景茶杯移至后景对手，替代额外硬切",
        ) -> str:
            return (
                "# 测试集 场01 导演思考与核查\n\n"
                "## 全场案头总览\n"
                "- **三源张力与知情单向锁**：旧账摊牌，主角已察觉背叛而对手尚在试探\n"
                f"{hook_line}\n"
                f"{exempt_line}\n\n"
                "### 大师拍法绑定\n"
                f"{master_block}\n"
                "## 逐节拍决策与查库核查\n\n"
                "### B01｜入室切入（T1）\n"
                "- **剧情决策**：借门框遮挡横移直接把观众带进暗中观察视角，省去门外绕行\n"
                f"- **采用**：{b1_adopted}\n"
                "- **淘汰**：无\n"
                "- **减少机械对切**：段内单镜，无段内切口（拍01）\n"
                "- **保留直切**：切口 01→02（随观察落点自然切入客厅内景）\n"
                "- **实景依据**：使用白名单底图左门框与右沙发真实格局\n\n"
                "### B02｜镜面暗流（T2）\n"
                "- **剧情决策**：同框并置镜中侧脸与窗边实景，借移焦把压迫交给窗边对手\n"
                f"- **采用**：{b2_adopted}\n"
                "- **淘汰**：无\n"
                f"- **减少机械对切**：{b2_anti_ping}\n"
                "- **保留直切**：切口 01→02（门框落定后切入室内镜面构图）\n"
                "- **实景依据**：穿衣镜与落地窗均位于白名单客厅底图实景两侧\n\n"
                "### B03｜摊牌骤停（T3）\n"
                "- **剧情决策**：摊牌瞬间脱离静态对峙改用 360° 闭合环绕放大孤立感，随即动切静落 2 秒听者留白\n"
                f"- **采用**：{b3_adopted}\n"
                f"- **淘汰**：{b3_rejected}\n"
                "- **减少机械对切**：拍03 用单镜完整 360° 环绕承载摊牌张力，避免来回正反打硬切\n"
                f"- **保留直切**：{b3_keep_cut}\n"
                "- **实景依据**：客厅四壁（落地窗、书架、房门、沙发）全部基于白名单底图实景\n"
            )

        v2_plan = docs / "H3导演思考.md"
        v2_audit = docs / "场01_导演思考与核查.md"
        v2_plan.write_text(make_v2_formal(), encoding="utf-8")
        v2_audit.write_text(make_v2_audit(), encoding="utf-8")
        rc, out = run_cli(CHECK_PLAN_PATH, [str(v2_plan)])
        check("v2 合法双文件（干扰6列表+代码块+转义\\|+360°环绕+开头钩子）零误差通过",
              rc == 0 and "ERRORS" not in out and "WARNINGS" not in out and "场01: 33,09,07" in out, out)

        # Bidirectional reconciliation: (a) audit promises `09` on 拍02, formal omits `09` -> FAIL
        v2_plan.write_text(make_v2_formal(shot2_move="`35 定机`：机位完全静止，等对手开口转头。"), encoding="utf-8")
        rc, out = run_cli(CHECK_PLAN_PATH, [str(v2_plan)])
        check("双向对账拦截：核查稿采用 09 但正式表漏落 -> ERROR", rc == 1 and "嘴上选招表里漏落" in out, out)

        # Bidirectional reconciliation: (b) formal sneaks in `C3-01` not registered in audit `采用` -> FAIL
        v2_plan.write_text(make_v2_formal(shot2_comp="`C2-02 镜面分裂` + `C3-01 门轴偏置`：双构图。"), encoding="utf-8")
        rc, out = run_cli(CHECK_PLAN_PATH, [str(v2_plan)])
        check("双向对账拦截：正式表私自新增未登记构图 C3-01 -> ERROR", rc == 1 and "未登记的构图编号 C3-01" in out, out)

        # Restore valid formal, test `淘汰` slot isolation & T3 identical-trap
        v2_plan.write_text(make_v2_formal(), encoding="utf-8")
        v2_audit.write_text(make_v2_audit(b3_rejected="拍03（对比替代：`C1-13 单人特写` + `07 人物环绕高光`；舍弃理由：换个说法）"), encoding="utf-8")
        rc, out = run_cli(CHECK_PLAN_PATH, [str(v2_plan)])
        check("T3 淘汰槽与采用槽方案雷同被拦 -> ERROR", rc == 1 and "缺少实质差异化的可行替代拍法" in out, out)

        v2_audit.write_text(make_v2_audit(b3_rejected="拍03（对比替代：`C9-99 假构图`；舍弃理由：假号）"), encoding="utf-8")
        rc, out = run_cli(CHECK_PLAN_PATH, [str(v2_plan)])
        check("淘汰槽内假构图编号仍被字典严格拦截 -> ERROR", rc == 1 and "C9-99" in out, out)

        # Per-M individual binding: range shortcut `M26–M29` and multi-M single line -> FAIL
        v2_audit.write_text(make_v2_audit(master_block="- `M05` / `M13` → 拍01：两套挤同行\n"), encoding="utf-8")
        rc, out = run_cli(CHECK_PLAN_PATH, [str(v2_plan)])
        check("多个大师拍法挤在同一行被拦 -> ERROR", rc == 1 and "不可挤在同一行" in out, out)

        v2_audit.write_text(make_v2_audit(master_block="- `M26–M29` → 拍01：区间简写\n"), encoding="utf-8")
        rc, out = run_cli(CHECK_PLAN_PATH, [str(v2_plan)])
        check("大师拍法区间简写 M26–M29 被拦 -> ERROR", rc == 1 and "禁止用区间简写" in out, out)

        # Non-adjacent cut point `切口 02→04` -> FAIL
        v2_audit.write_text(make_v2_audit(b3_keep_cut="切口 02→04（跨拍跳切）"), encoding="utf-8")
        rc, out = run_cli(CHECK_PLAN_PATH, [str(v2_plan)])
        check("非相邻切口 02→04 被拦 -> ERROR", rc == 1 and "非相邻正式拍" in out, out)

        # Bare checkbox `[x] 已核` -> FAIL
        v2_audit.write_text(make_v2_audit(b2_anti_ping="[x] 已核"), encoding="utf-8")
        rc, out = run_cli(CHECK_PLAN_PATH, [str(v2_plan)])
        check("空打钩 `[x] 已核` 敷衍核查被拦 -> ERROR", rc == 1 and "空白/空打钩/占位符" in out, out)

        # Missing opening hook on `<!-- episode-opening -->` -> FAIL
        v2_audit.write_text(make_v2_audit(hook_line="- **提示**：无开头说明"), encoding="utf-8")
        rc, out = run_cli(CHECK_PLAN_PATH, [str(v2_plan)])
        check("标明开头场但缺 0–3 秒开场钩子被拦 -> ERROR", rc == 1 and "0–3 秒开场钩子" in out, out)

        # Low creative count (<2 moves & 0 C2-C5) in v2 emits WARN (rc==0, NOT FAIL!), and conditional exemption does NOT suppress WARN
        low_formal = make_v2_formal(
            scene_flag="<!-- director-plan: v2 -->",
            shot1_move="`40 匹配运动转场`：推门推进一半顺势切入下一镜衔接。",
            shot2_comp="`C1-02 三分法`：人物居左，右侧窗景留白。",
            shot2_move="`35 定机`：固定观察窗边人物转头。",
            shot3_move="`43 极缓微推`：缓慢微推半寸锁住人物微顿。",
            shot4_move="`35 定机`：全程固定留白两秒。",
        ).replace("`C3-01 门轴偏置`", "`C1-02 三分法`")
        low_audit = make_v2_audit(
            hook_line="",
            exempt_line="- **静观豁免确认**：若用户未来批准静观全固定则跳过",
            b1_adopted="拍01（`C1-02 三分法` / `40 匹配运动转场`）",
            b2_adopted="拍02（`C1-02 三分法` / `35 定机`）",
            b3_adopted="拍03（`C1-13 单人特写` / `43 极缓微推`）；拍04（`C1-06 留白` / `35 定机`）",
            b3_rejected="拍03（对比替代：`C1-11 过肩镜头` + `09 焦点转移`；舍弃理由：本场需极简克制凝视）",
        )
        v2_plan.write_text(low_formal, encoding="utf-8")
        v2_audit.write_text(low_audit, encoding="utf-8")
        rc, out = run_cli(CHECK_PLAN_PATH, [str(v2_plan)])
        check("v2 无运镜配额警告，仅在 0 C2–C5 时给出温和 WARN（条件句不豁免）",
              rc == 0 and "机内动态/光学创意运镜仅 0 拍" not in out and "未在构图列使用任何 `C2–C5`" in out, out)

        # Structured user static exemption remains backward-compatible and suppresses zero C2-C5 WARN
        v2_audit.write_text(low_audit.replace("若用户未来批准静观全固定则跳过", "用户已批准本场静观全固定风格"), encoding="utf-8")
        rc, out = run_cli(CHECK_PLAN_PATH, [str(v2_plan)])
        check("兼容旧字段 `静观豁免确认：用户已批准...` 静默 0 C2–C5 WARN",
              rc == 0 and "未在构图列使用任何 `C2–C5`" not in out, out)

        # All-static v2 scene WITH C2-C5 composition and NO static exemption -> PASS with 0 ERRORS and 0 WARNINGS
        static_with_design = make_v2_formal(
            scene_flag="<!-- director-plan: v2 -->",
            shot1_move="`35 定机`：稳住门框纵深构图，等人物迈入光区。",
            shot2_move="`35 定机`：定住镜面双人同框，吃透视线错位。",
            shot3_move="`35 定机`：稳住特写，让观众死盯嘴角轻抿。",
            shot4_move="`35 定机`：留白两秒沉默余波，保持静止无变化。",
        )
        static_with_design_audit = make_v2_audit(
            hook_line="",
            exempt_line="- **静观豁免确认**：无",
            b1_adopted="拍01（`C3-01 门轴偏置` / `35 定机`）",
            b2_adopted="拍02（`C2-02 镜面分裂` / `35 定机`）",
            b3_adopted="拍03（`C1-13 单人特写` / `35 定机`）；拍04（`C1-06 留白` / `35 定机`）",
            b3_rejected="拍03（对比替代：`C1-11 过肩镜头` + `01 情绪缓推`；舍弃理由：静默凝视比推近更有压迫力）",
        )
        v2_plan.write_text(static_with_design, encoding="utf-8")
        v2_audit.write_text(static_with_design_audit, encoding="utf-8")
        rc, out = run_cli(CHECK_PLAN_PATH, [str(v2_plan)])
        check("v2 全固定 + C2–C5 构图（无需申请豁免）零错误零警告通过",
              rc == 0 and "ERRORS" not in out and "WARNINGS" not in out, out)

        # Semantic motion channel helper covers all 48 moves and handles compound citations accurately
        import importlib.util
        _spec = importlib.util.spec_from_file_location("check_director_plan_mod", str(CHECK_PLAN_PATH))
        _cdp = importlib.util.module_from_spec(_spec)
        _spec.loader.exec_module(_cdp)
        all_48 = _cdp.STATIC_MOVE_CODES | _cdp.OPTICAL_MOVE_CODES | _cdp.CAMERA_BODY_MOVE_CODES | _cdp.FRAMING_OR_EDIT_ATTR_CODES
        check(
            "运镜语义分类覆盖全部 48 项且复合编号归类正确",
            all_48 == {f"{i:02d}" for i in range(1, 49)}
            and _cdp.classify_shot_motion({"09", "03"}) == "body_move"
            and _cdp.classify_shot_motion({"31", "43"}) == "body_move"
            and _cdp.classify_shot_motion({"09"}) == "optical"
            and _cdp.classify_shot_motion({"35"}) == "static"
            and _cdp.classify_shot_motion({"24"}) == "attr_only",
            f"count={len(all_48)}",
        )

        # Restore low_formal/low_audit before the missing-audit-file test below
        v2_plan.write_text(low_formal, encoding="utf-8")
        v2_audit.write_text(low_audit, encoding="utf-8")

        # Missing v2 audit file (both with `--no-draft` and without `--no-draft` even if legacy `docs/tmp/` exists) -> FAIL!
        (docs / "tmp").mkdir(exist_ok=True)
        (docs / "tmp/场01_导演案头思考.md").write_text("# legacy\n- `M05` → 拍01：旧草稿\n", encoding="utf-8")
        v2_audit.unlink()
        rc_nd, out_nd = run_cli(CHECK_PLAN_PATH, [str(v2_plan), "--no-draft"])
        rc_norm, out_norm = run_cli(CHECK_PLAN_PATH, [str(v2_plan)])
        check("v2 方案缺失 `场01_导演思考与核查.md`（常规与 --no-draft 均拦截，绝不逃回旧 tmp）-> ERROR",
              rc_nd == 1 and "严禁通过 `--no-draft` 跳过" in out_nd and rc_norm == 1 and "缺少正式核查文件" in out_norm,
              f"nd={out_nd}\nnorm={out_norm}")

        # Mixed episode (Scene 01 v2 + Scene 02 legacy v1) routes per-scene independently
        v2_audit.write_text(make_v2_audit(), encoding="utf-8")
        mixed_plan = make_v2_formal() + (
            "\n## 场02　旧版兼容短场\n\n### 本场已看图锁定资产白名单\n- ok\n**节奏曲线**：轻快过场\n\n"
            "#### 节拍一 ｜ 节奏：轻快过场\n"
            "| 编号 | 画面 | 机位构图 | 运镜 | 音效 | 表演 |\n|---|---|---|---|---|---|\n"
            "| 01 | 旧版拍1 | `C1-02 三分法` 人物居左。35mm | 固定机位（`35`） | 底噪 | 表演 |\n"
            "| 02 | 旧版拍2 | `C1-13 单人特写` 人物居中。85mm | 固定机位（`35`） | 底噪 | 表演 |\n"
        )
        v2_plan.write_text(mixed_plan, encoding="utf-8")
        (docs / "tmp/场02_导演案头思考.md").write_text("# 场02旧草稿\n- `M05` → 拍01：旧版测试\n", encoding="utf-8")
        rc, out = run_cli(CHECK_PLAN_PATH, [str(v2_plan)])
        check("混合集（场01 v2 + 场02 legacy v1）按场独立路由校验通过",
              rc == 0 and "场01: 33,09,07 | 场02: 无" in out and "ERRORS" not in out, out)

    print("\n=== 2. check_h3_prompt.py 与未改动 u08.py 双端对齐测试 ===")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        ep, _, _, _ = make_dummy_episode(tmp)
        p_canon = ep / "h3_提示词/01A_标准测试.md"
        p_canon.write_text(canonical_ref2va_md(duration=12), encoding="utf-8")

        # 2a. Strict check_h3_prompt.py standalone PASS + prints UpstreamComparison: None
        rc, out = run_cli(CHECK_H3_PATH, [str(p_canon)])
        check("标准规范稿单文件脱离 --input 校验通过",
              rc == 0 and "UpstreamComparison: None" in out and "WARNINGS" not in out, out)

        # 2b. Untouched u08.py parses EXACT same file from BOTH REPO_ROOT and /tmp CWD
        for cwd_label, test_cwd in (("workspace", REPO_ROOT), ("/tmp", Path("/tmp"))):
            old_cwd = os.getcwd()
            try:
                os.chdir(test_cwd)
                u_prompt, u_imgs, u_auds = u08.parse_prompt_md(str(p_canon))
                resolved_imgs = [u08.resolve_path(x, str(p_canon)) for x in u_imgs]
                resolved_auds = [u08.resolve_path(x, str(p_canon)) for x in u_auds]
                fake_args = types.SimpleNamespace(duration=None)
                u08.check_media(u_prompt, resolved_imgs, resolved_auds, fake_args)
                ok = (
                    len(resolved_imgs) == 2
                    and len(resolved_auds) == 1
                    and all(Path(p).is_file() for p in resolved_imgs + resolved_auds)
                    and fake_args.duration == 12.0
                )
                check(f"未改动 u08.py 在 {cwd_label} 目录直连解析与时长提取完全一致", ok,
                      f"imgs={resolved_imgs}, auds={resolved_auds}, dur={fake_args.duration}")
            finally:
                os.chdir(old_cwd)

        # 2c. Remarks isolation (decimals & negated tail-shot wording in remarks must NOT false-trigger)
        p_remarks = ep / "h3_提示词/01B_备注隔离.md"
        p_remarks.write_text(
            canonical_ref2va_md(
                duration=12,
                remarks="\n## 后期与交接备注\n- 前段实际切点在 11.5 秒，共 1.5 秒停顿，本组不挂 3 秒站位尾镜。\n- 若超过 18 秒请拆组。\n",
            ),
            encoding="utf-8",
        )
        rc, out = run_cli(CHECK_H3_PATH, [str(p_remarks)])
        check("后期备注中的小数秒与否定尾镜声明不误报", rc == 0, out)

        # 2d. Inline summary: (no newline) -> FAIL (breaks u08.py:391)
        p_inline_sum = ep / "h3_提示词/01C_单行summary.md"
        p_inline_sum.write_text(canonical_ref2va_md(duration=12, summary_inline=True), encoding="utf-8")
        rc, out = run_cli(CHECK_H3_PATH, [str(p_inline_sum)])
        check("单行 summary:（未换行）被拦（保护 u08.py 自动取时长）", rc == 1 and "summary:" in out, out)

        # 2e. Wrong heading / fence -> FAIL
        p_bad_head = ep / "h3_提示词/01D_错标题.md"
        p_bad_head.write_text(canonical_ref2va_md(duration=12, heading="## 提示词正文"), encoding="utf-8")
        rc, out = run_cli(CHECK_H3_PATH, [str(p_bad_head)])
        check("非精确 `## 提示词` 标题被拦", rc == 1 and "## 提示词" in out, out)

        p_bad_fence = ep / "h3_提示词/01E_错代码块.md"
        p_bad_fence.write_text(canonical_ref2va_md(duration=12, fence_lang="markdown"), encoding="utf-8")
        rc, out = run_cli(CHECK_H3_PATH, [str(p_bad_fence)])
        check("非 ```text 代码块语言标识被拦", rc == 1 and "```text" in out, out)

        # 2f. Workflow duration caps & shot counts (4 drama + 1 tail = PASS across u00/u22, 5 drama = WARN, 2s drama + 3s tail = FAIL)
        tail_5shots = (
            "[Shot 1] 35mm 中景平视。<Subject 1> 内，<Subject 2> 站定，镜头缓慢前推。\n"
            "[Shot 2] At 00:04.000, 50mm 近景，<Subject 2> 侧头看窗。\n"
            "[Shot 3] At 00:08.000, 85mm 特写，<Subject 2> 眼睫微颤，焦点平滑前移。\n"
            "[Shot 4] At 00:12.000, 50mm 过肩中近景，<Subject 2> (S1) 用 <Audio 1> 的音色轻声说：<d>[Mandarin] 好。</d> 说完闭唇静停 2 秒。\n"
            "[Shot 5] At 00:15.000, 硬切至高位站位记录大全景固定机位保持 3 秒，所有台词已在 00:13.0 前说完，定格末态无新动作无台词。"
        )
        p_tail18 = ep / "h3_提示词/01F_18s尾镜.md"
        p_tail18.write_text(canonical_ref2va_md(duration=18, detail_shots=tail_5shots), encoding="utf-8")
        rc_u00, out_u00 = run_cli(CHECK_H3_PATH, [str(p_tail18), "--workflow", "u00"])
        rc_u22, out_u22 = run_cli(CHECK_H3_PATH, [str(p_tail18), "--workflow", "u22"])
        check("4 正戏 + 1 站位尾镜（共 5 镜、18s）在 u00 通过", rc_u00 == 0, out_u00)
        check("同一 18s 提示词在 --workflow u22 同样通过（全工作流统一正戏 ≤15s、带尾镜 ≤18s）", rc_u22 == 0, out_u22)

        check("成稿通过仍提示 U22 提交时长限制", "面板提交上限" in out_u22 and "面板提交上限" not in out_u00)
        for workflow in ("u00", "u22"):
            rc, out = run_cli(CHECK_H3_PATH, [str(p_tail18), "--workflow", workflow, "--check-submit"])
            check(f"{workflow} 带尾镜18秒提交预检", rc == 0 if workflow == "u00" else rc != 0 and "面板提交上限" in out, out)
        timing_card = ep / "docs/时间测试.md"
        timing_card.write_text("### 生成组 `01F`\n- 时间复核：停顿 14-16\n### 生成组 `01G`\n- 时间复核：错组 0-22\n", encoding="utf-8")
        rc, out = run_cli(CHECK_H3_PATH, [str(p_tail18), "--input", str(timing_card), "--group", "01F"])
        check("只核当前组且排除站位尾镜", rc == 0 and "越过正戏结束 15 秒" in out and "结束 22 秒" not in out, out)

        five_drama = (
            "[Shot 1] 35mm 中景。<Subject 1> 内 <Subject 2> 站立，缓推。\n"
            "[Shot 2] At 00:03.000, 50mm 近景，<Subject 2> 转身。\n"
            "[Shot 3] At 00:06.000, 85mm 特写，<Subject 2> 抬眼。\n"
            "[Shot 4] At 00:09.000, 50mm 近景，<Subject 2> (S1) 用 <Audio 1> 的音色说：<d>[Mandarin] 走吧。</d> 闭唇。\n"
            "[Shot 5] At 00:12.000, 35mm 中景，<Subject 2> 推门离开。"
        )
        p_5drama = ep / "h3_提示词/01G_5正戏.md"
        p_5drama.write_text(canonical_ref2va_md(duration=15, detail_shots=five_drama), encoding="utf-8")
        rc, out = run_cli(CHECK_H3_PATH, [str(p_5drama)])
        check("5 个正戏镜头首轮放行（仅密度 WARN，不伪协议硬拦）", rc == 0 and "超过常见 2–4 镜密度" in out, out)

        # First-pass 360-degree closed orbit + mixed L1/L2 passes both check_h3_prompt.py and untouched u08.py
        p_orbit = ep / "h3_提示词/01G2_首轮360环绕与L2.md"
        p_orbit.write_text(
            canonical_ref2va_md(
                duration=12,
                retention_extra="",
                detail_shots=(
                    "[Shot 1] 50mm 双人中景，顺时针 360° 闭合环形匀速环绕（continuous 360-degree clockwise circular orbit）。"
                    "<Subject 1> 客厅中央 <Subject 2> (S1) 站定，镜头以主体为圆心顺时针绕行一整圈：起幅背靠落地窗 → 90° 掠过右侧书架 → 180° 绕至背侧房门 → 270° 掠过左侧沙发 → 360° 回到正面窗光位停稳，"
                    "期间 <Subject 2> (S1) 用 <Audio 1> 的音色平静说：<d>[Mandarin] 这次我不退了。</d> 说完自然闭唇。\n"
                    "[Shot 2] At 00:08.000, 35mm 高位俯拍 35° 中景，展现桌面与地砖纵深透视，<Subject 2> 抬眼望向画左门框。"
                ),
            ).replace(
                "<Subject 1>: fully_preserved - 保持夜景客厅空间布局、暖光色温与材质。",
                "<Subject 1>: partially_preserved - [Shot 1] 沿用客厅结构材质与暖光，[Shot 2] 仅沿用材质陈设与夜景光色并切换为高位俯拍，不沿用原图平视高度构图。",
            ),
            encoding="utf-8",
        )
        rc_orb, out_orb = run_cli(CHECK_H3_PATH, [str(p_orbit)])
        u_prompt_orb, u_imgs_orb, u_auds_orb = u08.parse_prompt_md(str(p_orbit))
        check("首轮 360° 闭合环绕 + 混排 L1/L2 提示词通过校验且原生兼容 u08.py",
              rc_orb == 0 and len(u_imgs_orb) == 2 and len(u_auds_orb) == 1 and "360°" in u_prompt_orb, out_orb)

        short_tail = (
            "[Shot 1] 35mm 中景。<Subject 1> 内 <Subject 2> 用 <Audio 1> 的音色说：<d>[Mandarin] 走。</d> 缓推。\n"
            "[Shot 2] At 00:02.000, 硬切至高位站位记录大全景固定机位保持 3 秒，定格末态无新动作无台词。"
        )
        p_short_tail = ep / "h3_提示词/01H_短尾镜.md"
        p_short_tail.write_text(canonical_ref2va_md(duration=5, detail_shots=short_tail), encoding="utf-8")
        rc, out = run_cli(CHECK_H3_PATH, [str(p_short_tail)])
        check("2s 正戏 + 3s 尾镜（5s 总时长）被拦（正戏 ≥4s）", rc == 1 and "正戏不足 4 秒" in out, out)

        # 2g. 4 Audio tracks -> FAIL
        aud4_uploads = (
            "| Picture 1 | `../资产/场景/客厅_夜景/基础视角/客厅夜景.png` | 底图 |\n"
            "| Audio 1 | `../资产/人物/林晚/音色/林晚音色.mp3` | 音1 |\n"
            "| Audio 2 | `../资产/人物/林晚/音色/林晚音色.mp3` | 音2 |\n"
            "| Audio 3 | `../资产/人物/林晚/音色/林晚音色.mp3` | 音3 |\n"
            "| Audio 4 | `../资产/人物/林晚/音色/林晚音色.mp3` | 音4 |"
        )
        aud4_defs = (
            "<Subject 1> 参考 <Picture 1>，客厅。\n"
            "<Audio 1> (S1) 音1。\n<Audio 2> 音2。\n<Audio 3> 音3。\n<Audio 4> 音4。"
        )
        p_aud4 = ep / "h3_提示词/01I_四音轨.md"
        p_aud4.write_text(
            canonical_ref2va_md(duration=8, upload_rows_override=aud4_uploads, subject_defs_override=aud4_defs,
                                detail_shots="[Shot 1] 35mm 中景 <Subject 1>，(S1) 用 <Audio 1> 音色说：<d>[Mandarin] 嗯。</d> 同时环境引入 <Audio 2> <Audio 3> <Audio 4>。"),
            encoding="utf-8",
        )
        rc, out = run_cli(CHECK_H3_PATH, [str(p_aud4)])
        check("超过 3 段音频被拦（u08.py ≤3 硬上限）", rc == 1 and "音频" in out and "3" in out, out)

        # 2h. U00 <Video 1> not in upload table -> WARNING (NOT ERROR)
        p_vid = ep / "h3_提示词/01J_U00视频引用.md"
        p_vid.write_text(
            canonical_ref2va_md(
                duration=10,
                subject_defs_override=(
                    "<Subject 1> 参考 <Picture 1>，低照度暖调夜景客厅场景。\n"
                    "<Subject 2> (S1) 参考 <Picture 2>，林晚。\n"
                    "<Video 1> 上一段动作运镜参考视频。\n"
                    "<Audio 1> (S1) 林晚音色。"
                ),
                detail_shots="[Shot 1] 35mm 中景，参考 <Video 1> 缓推动势，<Subject 1> 内 <Subject 2> (S1) 用 <Audio 1> 音色说：<d>[Mandarin] 走吧。</d> 说完闭唇。",
            ),
            encoding="utf-8",
        )
        rc, out = run_cli(CHECK_H3_PATH, [str(p_vid)])
        check("U00 引用 <Video 1> 不在上传表仅提示 WARN（不误判 ERROR）", rc == 0 and "--video" in out, out)

        # 2i. <d> illegal pinyin-in-parentheses -> FAIL
        p_py = ep / "h3_提示词/01K_拼音注音.md"
        p_py.write_text(
            canonical_ref2va_md(
                duration=8,
                detail_shots="[Shot 1] 35mm 中景 <Subject 1> 内 <Subject 2> (S1) 用 <Audio 1> 音色说：<d>[Mandarin] 去银行(háng)取钱。</d> 闭唇。",
            ),
            encoding="utf-8",
        )
        rc, out = run_cli(CHECK_H3_PATH, [str(p_py)])
        check("<d> 内括号拼音注音被拦", rc == 1 and "拼音注音" in out, out)

        # 2j. Template 2B story tail frame: missing texture-isolation -> FAIL; with texture-isolation -> PASS
        p_2b_bad = ep / "h3_提示词/01L_2B缺质感隔离.md"
        p_2b_bad.write_text(
            canonical_ref2va_md(
                duration=10,
                extra_uploads="| Picture 3 | `../参考帧/01A_剧情尾帧.png` | 上组剧情尾帧首帧锚点 |\n",
                subject_defs_override=(
                    "<Subject 1> 参考 <Picture 1>，夜景客厅。\n"
                    "<Subject 2> (S1) 参考 <Picture 2>，林晚。\n"
                    "<Picture 3> 首帧起始构图锚点。\n"
                    "<Audio 1> (S1) 林晚音色。"
                ),
                summary_line="[keyframe completion + reference generation] 生成 10 秒写实夜景客厅续拍片段。",
                retention_extra="<Picture 3>: fully_preserved - 保持首帧构图和人物姿态。",
                detail_shots="[Shot 1] 从 <Picture 3> 原样起步，35mm 中景缓推，<Subject 1> 内 <Subject 2> (S1) 用 <Audio 1> 音色说：<d>[Mandarin] 接着说。</d> 闭唇。",
            ),
            encoding="utf-8",
        )
        rc, out = run_cli(CHECK_H3_PATH, [str(p_2b_bad)])
        check("模板 2B 缺少质感隔离句被拦", rc == 1 and "质感隔离句" in out, out)

        p_2b_ok = ep / "h3_提示词/01M_2B含质感隔离.md"
        p_2b_ok.write_text(
            canonical_ref2va_md(
                duration=10,
                extra_uploads="| Picture 3 | `../参考帧/01A_剧情尾帧.png` | 上组剧情尾帧首帧锚点 |\n",
                subject_defs_override=(
                    "<Subject 1> 参考 <Picture 1>，夜景客厅。\n"
                    "<Subject 2> (S1) 参考 <Picture 2>，林晚。\n"
                    "<Picture 3> 首帧起始构图锚点。\n"
                    "<Audio 1> (S1) 林晚音色。"
                ),
                summary_line="[keyframe completion + reference generation] 生成 10 秒写实夜景客厅续拍片段。",
                retention_extra="<Picture 3>: fully_preserved - 只提供构图和状态作为首帧起步，不沿用 <Picture 3> 的模糊和压缩质感，人物外貌以 <Subject 2> 为准。",
                detail_shots="[Shot 1] 从 <Picture 3> 原样起步，35mm 中景缓推，<Subject 1> 内 <Subject 2> (S1) 用 <Audio 1> 音色说：<d>[Mandarin] 接着说。</d> 闭唇。",
            ),
            encoding="utf-8",
        )
        rc, out = run_cli(CHECK_H3_PATH, [str(p_2b_ok)])
        check("模板 2B 含质感隔离句校验通过", rc == 0, out)

        # 2k. L2 >25 deg strong top-down + fully_preserved scene base -> WARNING
        p_l2 = ep / "h3_提示词/01N_L2强俯警告.md"
        p_l2.write_text(
            canonical_ref2va_md(
                duration=8,
                detail_shots="[Shot 1] 俯拍 45° 中景，35mm，<Subject 1> 内 <Subject 2> (S1) 用 <Audio 1> 音色说：<d>[Mandarin] 看这里。</d> 镜头缓慢前推。",
            ),
            encoding="utf-8",
        )
        rc, out = run_cli(CHECK_H3_PATH, [str(p_l2)])
        check("L2 强俯 45° 配纯 fully_preserved 场景底图给出警告", rc == 0 and "L2 异角度重构" in out, out)

        # 2l. Cross-day/night in scene SUBDIRECTORY (`客厅_日间/基础视角/01.png`) -> FAIL
        p_dn = ep / "h3_提示词/01O_跨日夜子目录.md"
        p_dn.write_text(
            canonical_ref2va_md(
                duration=8,
                upload_rows_override=(
                    "| Picture 1 | `../资产/场景/客厅_日间/基础视角/01.png` | 日间客厅底图 |\n"
                    "| Picture 2 | `../资产/人物/林晚/服装1/林晚_角色卡.png` | 林晚角色卡 |\n"
                    "| Audio 1 | `../资产/人物/林晚/音色/林晚音色.mp3` | 林晚音色 |"
                ),
            ),
            encoding="utf-8",
        )
        rc, out = run_cli(CHECK_H3_PATH, [str(p_dn)])
        check("跨日夜冲突识别场景子目录名（非仅文件名）并拦住", rc == 1 and "夜景戏借用了日间/白天场景图" in out, out)

        # 2m. Room <Subject 1> containing 穿衣镜 / 阳光穿过 / 男女 + off-screen voiceover -> NO false closed-lips ERROR
        p_room = ep / "h3_提示词/01P_空房穿衣镜画外音.md"
        p_room.write_text(
            canonical_ref2va_md(
                duration=8,
                upload_rows_override=(
                    "| Picture 1 | `../资产/场景/客厅_夜景/基础视角/客厅夜景.png` | 夜景客厅 |\n"
                    "| Audio 1 | `../资产/人物/林晚/音色/林晚音色.mp3` | 林晚音色 |"
                ),
                subject_defs_override=(
                    "<Subject 1> 参考 <Picture 1>，低照度夜景空客厅场景，墙边立着穿衣镜，灯光穿过百叶窗，墙角摆男女拖鞋。\n"
                    "<Audio 1> (S1) 林晚音色。"
                ),
                retention_extra="",
                detail_shots=(
                    "[Shot 1] 35mm 空镜平视，<Subject 1> 室内空无一人，镜头极缓前推。"
                    "An off-screen woman (S1), using the voice timbre referenced from <Audio 1>, says in an off-screen voiceover: <d>[Mandarin] 有人在家吗？</d> 室内只有空调轻响。"
                ),
            ).replace("<Subject 2>: fully_preserved - 保持林晚五官发型与浅灰毛衣一致。\n", ""),
            encoding="utf-8",
        )
        rc, out = run_cli(CHECK_H3_PATH, [str(p_room)])
        check("含「穿衣镜/穿过/男女」的空房不被误判为人脸触发闭唇 ERROR", rc == 0, out)

        # 2n. Internal tag leaks (`L2。`, `门轴偏置`, `Clean Single`) caught, while natural `画面留白`/`过肩中近景` clean
        p_leak = ep / "h3_提示词/01Q_术语泄露.md"
        p_leak.write_text(
            canonical_ref2va_md(
                duration=8,
                detail_shots="[Shot 1] 35mm 固定机位，门轴偏置，Clean Single，按 L2。镜头缓慢前推，<Subject 1> 内 <Subject 2> (S1) 用 <Audio 1> 音色说：<d>[Mandarin] 嗯。</d> 闭唇。",
            ),
            encoding="utf-8",
        )
        rc, out = run_cli(CHECK_H3_PATH, [str(p_leak)])
        check("裸 L2 / 门轴偏置 / Clean Single / 同镜定机又前推均被准确警告",
              rc == 0 and "L2" in out and "门轴偏置" in out and "Clean Single" in out and "固定机位/全程静止" in out, out)

        # 2o. Text-only asset 100% verbatim match -> ZERO nagging WARN
        assets_doc = ep / "docs/资产信息点.md"
        assets_doc.write_text(
            "# 资产信息\n| 资产 | 说明 |\n|---|---|\n"
            "| 道具：青瓷茶杯 | 资产的固定描述：哑光浅青色陶瓷直身茶杯，杯口有一圈极细暗金边 |\n",
            encoding="utf-8",
        )
        handoff_doc = ep / "docs/场01_H3分组与接戏卡.md"
        handoff_doc.write_text(
            "# 场01 接戏卡\n\n## 3. 生成组精简卡片（01A–01B）\n\n"
            "### 生成组 01A（测试）\n- 无图：道具 青瓷茶杯\n\n#### 内部子标题\n保留内容。\n\n"
            "### 生成组 02G（主段）\n仅属 02G。\n\n"
            "### 生成组 02G2（拆段）\n仅属 02G2。\n\n"
            "### 生成组 02G-0（过渡）\n仅属 02G-0。\n",
            encoding="utf-8",
        )
        p_txtasset = ep / "h3_提示词/01R_无图资产逐字命中.md"
        p_txtasset.write_text(
            canonical_ref2va_md(
                duration=8,
                detail_shots="[Shot 1] 35mm 中景缓推，<Subject 1> 桌上放着一只哑光浅青色陶瓷直身茶杯，杯口有一圈极细暗金边，<Subject 2> (S1) 用 <Audio 1> 音色说：<d>[Mandarin] 喝茶。</d> 闭唇。",
            ),
            encoding="utf-8",
        )
        rc, out = run_cli(CHECK_H3_PATH, [str(p_txtasset), "--input", str(handoff_doc), "--group", "01A"])
        check("无图资产 100% 逐字命中时零冗余 WARN（且自动发现 资产信息点.md）", rc == 0 and "WARNINGS" not in out, out)

        # 多款道具按本组无图条目核对，其他人的出场或交接不改变道具款式。
        styles = ep / "docs/多款资产.md"
        styles.write_text(
            "| 道具：手机（甲手机／乙手机） | 资产的固定描述：全面屏手机：甲为纯白色裸机；乙为浅米色硅胶壳手机 |\n"
            "| 道具：药箱与推床 | 资产的固定描述：白色红十字急救箱；深蓝色折叠推床 |\n"
            "| 人物：经理 | 资产的固定描述：炭黑西装配名牌 |\n",
            encoding="utf-8",
        )
        style_card = ep / "docs/分款接戏卡.md"

        def style_warnings(rows, body):
            style_card.write_text(
                "### 生成组 01A\n甲和经理在场，甲接手机。\n" + rows +
                "\n### 生成组 01B\n- 无图：甲手机\n", encoding="utf-8",
            )
            return "\n".join(chk_h3.check_text_asset_descriptions(body, styles, style_card, "01A"))

        phone = "- `无图：乙手机` — `浅米色硅胶壳手机`"
        correct = "乙把浅米色硅胶壳手机递给甲。"
        warning = style_warnings(phone, correct)
        check("交接手机仅核本组款式，忽略剧情提及的其他资产", not warning, warning)
        warning = style_warnings(phone, "乙递出纯白色裸机。")
        check("错款提示指向本组持有人的手机", "乙手机" in warning and "浅米色" in warning and "纯白" not in warning, warning)
        warning = style_warnings(phone + "\n- 无图：甲手机", correct)
        check("同组两款分列，不漏第二款", "纯白色裸机" in warning and "浅米色" not in warning, warning)
        warning = style_warnings("| 手机 | 文字设定 | 浅米色硅胶壳手机 |", correct)
        check("旧表可按摘录定位款式", not warning, warning)
        warning = style_warnings("- 无图：手机", correct)
        check("款式未定提示核对，不罗列所有款式", "多款" in warning and "纯白" not in warning and "浅米色" not in warning, warning)
        kit = "- `无图：白色药箱` — `白色红十字急救箱`"
        warning = style_warnings(kit, "身旁放白色红十字急救箱。")
        check("合并登记、单独使用的道具可按原文匹配", not warning, warning)
        warning = style_warnings(kit, "身旁放一个箱子。")
        check("合并登记的道具缺识别特征只提示选中项", "白色药箱" in warning and "推床" not in warning, warning)

        # 2p. extract_group_block precision (`02G` vs `02G2` vs `02G-0`, subheading preservation, missing group ERROR, Ep24 range heading)
        htxt = handoff_doc.read_text(encoding="utf-8")
        s_01a, f_01a, d_01a = chk_h3.extract_group_block(htxt, "01A")
        s_02g, f_02g, _ = chk_h3.extract_group_block(htxt, "02G")
        s_02g2, f_02g2, _ = chk_h3.extract_group_block(htxt, "02G2")
        s_02g0, f_02g0, _ = chk_h3.extract_group_block(htxt, "02G-0")
        check("extract_group_block 不吞范围标题、保留子标题、精确区分 02G/02G2/02G-0",
              f_01a and not d_01a and "内部子标题" in s_01a and "仅属 02G" not in s_01a
              and f_02g and "仅属 02G。" in s_02g and "02G2" not in s_02g and "02G-0" not in s_02g
              and f_02g2 and "仅属 02G2" in s_02g2
              and f_02g0 and "仅属 02G-0" in s_02g0,
              f"01A={s_01a!r}")

        rc_miss, out_miss = run_cli(CHECK_H3_PATH, [str(p_txtasset), "--input", str(handoff_doc), "--group", "99Z"])
        check("传入不存在的 --group 明确报 ERROR", rc_miss == 1 and "未找到指定生成组 `99Z`" in out_miss, out_miss)

        ep24_card = (EP24_DIR / "docs/场01_H3分组与接戏卡.md").read_text(encoding="utf-8")
        for g in ("01A", "01B", "01C", "01D"):
            sc, fd, dp = chk_h3.extract_group_block(ep24_card, g)
            # 旧卡使用四级裸组号，v3 使用三级行内代码。必须恰好提取一个目标组。
            headers = re.findall(r"(?m)^#{3,4}\s+生成组\s+`?(01[A-Z]+(?:-?\d+)?)", sc)
            check(f"场01 接戏卡精确提取 {g}（不吞父级 01A–01D 范围标题）",
                  fd and not dp and headers == [g],
                  sc[:120])

        # 2q. Base mode without summary -> PASS
        p_base = ep / "h3_提示词/01S_Base模式.md"
        p_base.write_text(
            "# Base 模式测试\n\n- 总时长：8 秒\n\n## 素材上传顺序\n\n| 标签 | 路径 | 用途 |\n|---|---|---|\n"
            "| Picture 1 | `../参考帧/01A_剧情尾帧.png` | 首帧 |\n\n"
            "## 提示词\n\n```text\n"
            "For the target video, at 0.00 seconds, the first frame is Picture 1.\n\n"
            "integrated_multimodal_description:\n"
            "[Shot 1] 8 seconds live-action medium shot. Starting from Picture 1, a woman stands in a warm living room and slowly turns toward the window while the camera gently dollies in.\n\n"
            "overall_soundscape:\nQuiet evening room ambience.\n\n"
            "non_diegetic_music:\nN/A\n```\n",
            encoding="utf-8",
        )
        rc, out = run_cli(CHECK_H3_PATH, [str(p_base)])
        check("Base 模式（无 summary 字段）正常校验通过", rc == 0, out)

        # 2r. 9a intra-shot decimal timestamp fragmentation WARN (ranges count as 1; ignore <d>, header, stop & durations)
        p_ts_frag = ep / "h3_提示词/01T_碎时码测试.md"
        p_ts_frag.write_text(
            canonical_ref2va_md(duration=8).replace(
                "35毫米中景固定机位",
                "35毫米中景固定机位。00:00.000 至 00:01.500 人物推门，00:01.500 至 00:05.000 走过桌面，00:05.000 至 00:08.000 停步",
            )
            if "35毫米中景固定机位" in canonical_ref2va_md(duration=8)
            else re.sub(
                r"(\[Shot 1\][^\n]*)",
                r"\1 00:00.000 至 00:01.500 人物抬眼，00:01.500 至 00:05.000 轻步走近，00:05.000 至 00:08.000 停稳闭唇。",
                canonical_ref2va_md(duration=8),
                count=1,
            ),
            encoding="utf-8",
        )
        rc_tf, out_tf = run_cli(CHECK_H3_PATH, [str(p_ts_frag)])
        check("9a: 单镜内出现 3 处时段分段触发温和 WARN（仍 PASS）",
              rc_tf == 0 and "镜内出现 3 处时码/时段分段" in out_tf, out_tf)

        p_ts_ok = ep / "h3_提示词/01U_正常时码测试.md"
        p_ts_ok.write_text(
            re.sub(
                r"(\[Shot 1\][^\n]*)",
                r"\1 停留约 1.5 秒，保持 0.5–1.0 秒沉默，00:01.000 至 00:04.000 轻步走近，00:04.000 至 00:06.500 停稳，于 00:06.500 前说完闭唇。<d>[Chinese] 00:07.000 00:07.500</d>",
                canonical_ref2va_md(duration=8),
                count=1,
            ),
            encoding="utf-8",
        )
        rc_to, out_to = run_cli(CHECK_H3_PATH, [str(p_ts_ok)])
        check("9a 反例: 2 个时段（各计 1 次）+ 停留时长 + 停声句 + 对白内时码不误报 WARN",
              rc_to == 0 and "时码/时段分段" not in out_to, out_to)

        # 2s. 9b no-image compound prop strips unambiguous leading conjunction without corrupting "配色"
        ep_9b = tmp / "ep_9b"
        (ep_9b / "docs").mkdir(parents=True)
        (ep_9b / "h3_提示词").mkdir(parents=True)
        (ep_9b / "docs/资产信息.md").write_text(
            "# 资产信息\n\n| 资产名称 | 必读 |\n|---|---|\n"
            "| 道具：双件套 | 资产的固定描述: 一条米白色厚实浴巾，以及一只半透明磨砂防水套，配色为复古哑光灰蓝。 |\n",
            encoding="utf-8",
        )
        card_9b = ep_9b / "docs/场01_H3分组与接戏卡.md"
        card_9b.write_text(
            "### 生成组 `01A`　测试｜8 秒\n- `入向尾帧开关`：`[不用尾帧｜可先出提示词]`\n"
            "- `无图：双件套` — 一条米白色厚实浴巾，以及一只半透明磨砂防水套，配色为复古哑光灰蓝。\n",
            encoding="utf-8",
        )
        base_9b_body = (
            "subject_definitions:\n<Subject 1> 室内。\n\nsummary:\n[reference generation] 8 秒，1 个镜头。\n\n"
            "retention_analysis:\n<Subject 1> (appears in [Shot 1]): fully_preserved - 保留。\n\n"
            "detailed_description:\n[Shot 1] 甲拿着一条米白色厚实浴巾，乙拿着一只半透明磨砂防水套，{color_phrase}。\n\n"
            "overall_soundscape:\n安静底噪。\n\nnon_diegetic_music:\nN/A\n"
        )
        p_9b_ok = ep_9b / "h3_提示词/01A_去连词通过.md"
        p_9b_ok.write_text(f"# 01A\n\n## 提示词\n\n```text\n{base_9b_body.format(color_phrase='配色为复古哑光灰蓝')}```\n", encoding="utf-8")
        _, out_9b_ok = run_cli(CHECK_H3_PATH, [str(p_9b_ok), "--input", str(card_9b), "--group", "01A"])
        check("9b: 拆持组合道具省略句首「以及」不再误报假 WARN", "未逐字命中" not in out_9b_ok, out_9b_ok)

        p_9b_color = ep_9b / "h3_提示词/01A_配色保留检查.md"
        p_9b_color.write_text(f"# 01A\n\n## 提示词\n\n```text\n{base_9b_body.format(color_phrase='色为复古哑光灰蓝')}```\n", encoding="utf-8")
        _, out_9b_color = run_cli(CHECK_H3_PATH, [str(p_9b_color), "--input", str(card_9b), "--group", "01A"])
        check("9b 反例: 不裸剥实义词「配色」首字「配」", "配色为复古哑光灰蓝" in out_9b_color, out_9b_color)

        # 2t. 9c staging tail shot missing wider non-backup scene view (whitelist + directory fallback + backup exclusion)
        ep_9c = tmp / "ep_9c"
        for rel_d in (
            "资产/场景/浴室/侧视",
            "资产/场景/浴室/基础视角",
            "资产/场景/浴室/备用全景",
            "docs",
            "h3_提示词",
        ):
            (ep_9c / rel_d).mkdir(parents=True)
        tiny_png = (ep / "资产/场景/测试场景/基础视角.png").read_bytes() if (ep / "资产/场景/测试场景/基础视角.png").exists() else b"\x89PNG\r\n\x1a\n"
        (ep_9c / "资产/场景/浴室/侧视/side.png").write_bytes(tiny_png)
        (ep_9c / "资产/场景/浴室/基础视角/base.jpg").write_bytes(tiny_png)
        (ep_9c / "资产/场景/浴室/备用全景/bak.png").write_bytes(tiny_png)

        def make_tail_md(include_wide: bool) -> str:
            extra_row = "| Picture 2 | `../资产/场景/浴室/基础视角/base.jpg` | 尾镜全景 |\n" if include_wide else ""
            subj_def = "<Subject 1> 为 <Picture 1> 与 <Picture 2> 的浴室。" if include_wide else "<Subject 1> 为 <Picture 1> 的浴室侧视。"
            return (
                "# 02C\n\n- 总时长：15 秒\n\n## 上传顺序表\n\n| 标签 | 路径 | 用途 |\n|---|---|---|\n"
                "| Picture 1 | `../资产/场景/浴室/侧视/side.png` | 正戏侧视 |\n"
                f"{extra_row}\n## 提示词\n\n```text\n"
                f"subject_definitions:\n{subj_def}\n\n"
                "summary:\n[reference generation] 15 秒，2 个镜头。\n\n"
                "retention_analysis:\n<Subject 1> (appears in [Shot 1], [Shot 2]): partially_preserved - 保留格局光色。\n\n"
                "detailed_description:\n[Shot 1] 35 毫米等效中景平视，在 <Subject 1> 浴缸侧静坐。\n"
                "[Shot 2] At 00:12.000, 干脆硬切到站位记录大全景。高位斜俯拍，约 84° 视场角，等效 24 毫米，F5.6，全员清晰，所有人物全身和地面完整入画。12.0 至 15.0 秒，画面全程静止，无新增动作，无台词。\n\n"
                "overall_soundscape:\n安静水汽底噪。\n\nnon_diegetic_music:\nN/A\n```\n"
            )

        p_9c_one = ep_9c / "h3_提示词/02C_单侧视.md"
        p_9c_one.write_text(make_tail_md(False), encoding="utf-8")
        p_9c_two = ep_9c / "h3_提示词/02C_双图.md"
        p_9c_two.write_text(make_tail_md(True), encoding="utf-8")

        # Backup-only directory must NOT warn
        (ep_9c / "docs/资产信息.md").write_text(
            "# 资产信息\n\n| 资产名称 | 必读 |\n|---|---|\n"
            "| 场景：浴室·备用全景 | `资产/场景/浴室/备用全景/` |\n",
            encoding="utf-8",
        )
        rc_9c_bak, out_9c_bak = run_cli(CHECK_H3_PATH, [str(p_9c_one)])
        check("9c 反例: 仅存在「备用」宽图目录时不误报 WARN", rc_9c_bak == 0 and "非全景底图" not in out_9c_bak, out_9c_bak)

        # Directory-only 资产信息.md fallback warns when single non-wide bound
        (ep_9c / "docs/资产信息.md").write_text(
            "# 资产信息\n\n| 资产名称 | 必读 |\n|---|---|\n"
            "| 场景：浴室·基础视角 | 请去这个目录。读取图片路径为: `资产/场景/浴室/基础视角/` |\n",
            encoding="utf-8",
        )
        rc_9c_dir, out_9c_dir = run_cli(CHECK_H3_PATH, [str(p_9c_one)])
        check("9c 目录兜底: 资产信息仅列基础视角目录时准确弹 WARN", rc_9c_dir == 0 and "资产/场景/浴室/基础视角/" in out_9c_dir, out_9c_dir)

        # Whitelist exact path in H3导演思考.md takes priority
        (ep_9c / "docs/H3导演思考.md").write_text(
            "| 场景·基础视角 | `资产/场景/浴室/基础视角/base.jpg` | 平视 | 兜底 |\n",
            encoding="utf-8",
        )
        rc_9c_wl, out_9c_wl = run_cli(CHECK_H3_PATH, [str(p_9c_one)])
        check("9c 白名单优先: 存在 H3导演思考.md 精确宽图路径时准确提示 base.jpg", rc_9c_wl == 0 and "base.jpg" in out_9c_wl, out_9c_wl)

        v3_plan = ("## 场01 早晨\n### 本场已看图锁定资产白名单\n"
                   "- 场景 · `资产/场景/浴室/基础视角/wrong.jpg`\n"
                   "## 场02 晚上\n### 本场已看图锁定资产白名单\n"
                   "- 场景 · `资产/场景/浴室/基础视角/current.jpg`\n")
        for allow in (True, False):
            text = v3_plan if allow else v3_plan.replace("current.jpg", "备用.jpg")
            (ep_9c / "docs/H3导演思考.md").write_text(text, encoding="utf-8")
            code, msg = run_cli(CHECK_H3_PATH, [str(p_9c_one)])
            check(f"本场 v3 白名单限定宽图（有可用图={allow}）", code == 0
                  and ("current.jpg" in msg) == allow and "wrong.jpg" not in msg
                  and ("非全景底图" in msg) == allow, msg)

        rc_9c_two, out_9c_two = run_cli(CHECK_H3_PATH, [str(p_9c_two)])
        check("9c 反例: 已并绑宽视角底图时不弹 WARN", rc_9c_two == 0 and "非全景底图" not in out_9c_two, out_9c_two)

        # 2u. 3a same-character multi-outfit cards split across two <Subject N> -> gentle WARN; merged -> clean
        for rel_d in ("资产/人物/夏宁/服装1", "资产/人物/夏宁/服装2"):
            (ep_9c / rel_d).mkdir(parents=True, exist_ok=True)
        (ep_9c / "资产/人物/夏宁/服装1/c1.png").write_bytes(tiny_png)
        (ep_9c / "资产/人物/夏宁/服装2/c2.png").write_bytes(tiny_png)

        def make_char_md(merged: bool) -> str:
            if merged:
                sdefs = (
                    "<Subject 1> 为 <Picture 1> 室内。\n"
                    "<Subject 2> 为同一夏宁，[Shot 1] 穿 <Picture 2> T恤，[Shot 2] 穿 <Picture 3> 内衣。\n"
                )
                ret = (
                    "<Subject 1> (appears in [Shot 1], [Shot 2]): fully_preserved - 保留。\n"
                    "<Subject 2> (appears in [Shot 1], [Shot 2]): partially_preserved - 同人换装。\n"
                )
                det = "[Shot 1] 35毫米中景，<Subject 2> 站在室内。\n[Shot 2] At 00:04.000, 50毫米近景，<Subject 2> 换好衣。\n"
            else:
                sdefs = (
                    "<Subject 1> 为 <Picture 1> 室内。\n"
                    "<Subject 2> 为 <Picture 2> 夏宁脱衣前。\n"
                    "<Subject 3> 为 <Picture 3> 夏宁脱衣后。\n"
                )
                ret = (
                    "<Subject 1> (appears in [Shot 1], [Shot 2]): fully_preserved - 保留。\n"
                    "<Subject 2> (appears in [Shot 1]): fully_preserved - 脱衣前。\n"
                    "<Subject 3> (appears in [Shot 2]): fully_preserved - 脱衣后。\n"
                )
                det = "[Shot 1] 35毫米中景，<Subject 2> 站在室内。\n[Shot 2] At 00:04.000, 50毫米近景，<Subject 3> 换好衣。\n"
            return (
                "# 02B\n\n- 总时长：8 秒\n\n## 上传顺序表\n\n| 标签 | 路径 | 用途 |\n|---|---|---|\n"
                "| Picture 1 | `../资产/场景/浴室/基础视角/base.jpg` | 场景 |\n"
                "| Picture 2 | `../资产/人物/夏宁/服装1/c1.png` | 服装1 |\n"
                "| Picture 3 | `../资产/人物/夏宁/服装2/c2.png` | 服装2 |\n\n"
                f"## 提示词\n\n```text\nsubject_definitions:\n{sdefs}\nsummary:\n[reference generation] 8 秒，2 个镜头。\n\n"
                f"retention_analysis:\n{ret}\ndetailed_description:\n{det}\noverall_soundscape:\n安静底噪。\n\nnon_diegetic_music:\nN/A\n```\n"
            )

        p_ch_split = ep_9c / "h3_提示词/02B_拆主体.md"
        p_ch_split.write_text(make_char_md(False), encoding="utf-8")
        rc_cs, out_cs = run_cli(CHECK_H3_PATH, [str(p_ch_split)])
        check("同人物多套服装拆成多个 <Subject> 触发温和 WARN（仍 PASS）",
              rc_cs == 0 and "同一人物「夏宁」" in out_cs and "<Subject 2>、<Subject 3>" in out_cs, out_cs)

        p_ch_merge = ep_9c / "h3_提示词/02B_合主体.md"
        p_ch_merge.write_text(make_char_md(True), encoding="utf-8")
        rc_cm, out_cm = run_cli(CHECK_H3_PATH, [str(p_ch_merge)])
        check("同人物多套服装合并进同一 <Subject 2> 不弹 WARN",
              rc_cm == 0 and "同一人物" not in out_cm, out_cm)

        # 2v. static emotion sticker words -> gentle WARN; directional change verbs -> clean
        def make_micro_md(det_line: str) -> str:
            return (
                "# 02C\n\n- 总时长：8 秒\n\n## 上传顺序表\n\n| 标签 | 路径 | 用途 |\n|---|---|---|\n"
                "| Picture 1 | `../资产/场景/浴室/基础视角/base.jpg` | 场景 |\n"
                "| Picture 2 | `../资产/人物/夏宁/服装1/c1.png` | 人物 |\n\n"
                "## 提示词\n\n```text\nsubject_definitions:\n"
                "<Subject 1> 为 <Picture 1> 室内。\n"
                "<Subject 2> 为 <Picture 2> 夏宁。\n\n"
                "summary:\n[reference generation] 8 秒，1 个镜头。\n\n"
                "retention_analysis:\n"
                "<Subject 1> (appears in [Shot 1]): fully_preserved - 保留室内陈设与光线。\n"
                "<Subject 2> (appears in [Shot 1]): fully_preserved - 保留夏宁面容与服装。\n\n"
                f"detailed_description:\n[Shot 1] 85毫米特写，{det_line}\n\n"
                "overall_soundscape:\n安静室内底噪，短促呼吸渐缓，中段夹一次轻抽吸余韵与结尾轻呼气。\n\n"
                "non_diegetic_music:\nN/A\n```\n"
            )

        p_static_emo = ep_9c / "h3_提示词/02C_静态贴图词.md"
        p_static_emo.write_text(
            make_micro_md("<Subject 2> 站在窗边，表情痛苦，一脸委屈，望向窗沿，不看镜头。"),
            encoding="utf-8",
        )
        rc_se, out_se = run_cli(CHECK_H3_PATH, [str(p_static_emo)])
        check("静态情绪贴图词触发温和 WARN（仍 PASS）",
              rc_se == 0 and "静态情绪贴图词" in out_se and "表情痛苦" in out_se, out_se)

        p_dyn_emo = ep_9c / "h3_提示词/02C_动态变化动词.md"
        p_dyn_emo.write_text(
            make_micro_md("<Subject 2> 眼眶泛红蓄湿，原本涣散的目光经一次缓慢眨眼后重新聚焦至前方窗沿（不看镜头），紧绷的下颌一点点松开，微蹙的眉头缓缓舒展，喉结轻吞一下，结尾轻呼一口气双唇合稳。"),
            encoding="utf-8",
        )
        rc_de, out_de = run_cli(CHECK_H3_PATH, [str(p_dyn_emo)])
        check("方向性变化动词微表情写法不误报静态贴图词 WARN",
              rc_de == 0 and "静态情绪贴图词" not in out_de, out_de)

    print("\n=== 3. 现用提示词回归（只读） ===")
    ep24_prompts = sorted((EP24_DIR / "h3_提示词").glob("*.md"))
    check("样本包含正式提示词", bool(ep24_prompts))
    compat_no_crash = True
    for pf in ep24_prompts:
        rc_s, out_s = run_cli(CHECK_H3_PATH, [str(pf)])
        check(f"{pf.name} 严格模式通过", rc_s == 0 and "RESULT: PASS" in out_s, out_s[:500])
        rc_c, out_c = run_cli(CHECK_H3_PATH, [str(pf), "--compat-legacy"])
        if rc_c != 0 or "Traceback" in out_c or "Mode: Ref2VA" not in out_c:
            compat_no_crash = False
            print(f"    {pf.name} 兼容检查失败，返回码 {rc_c}")
    check("样本提示词在 --compat-legacy 模式下零崩溃全部解析成功", compat_no_crash)

    print(f"\n=== 汇总：失败 {len(failures)} 项 ===")
    for f in failures:
        print(f"  - {f}")
    return 1 if failures else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="导演与 H3 本地回归")
    parser.add_argument("--episode-dir", type=Path, default=EP24_DIR, help="只读第24集样本目录，可指向外部归档")
    EP24_DIR = parser.parse_args().episode_dir.expanduser().resolve()
    if not (EP24_DIR / "docs/场01_H3分组与接戏卡.md").is_file():
        parser.error("未找到场01接戏卡，请用 --episode-dir 指向完整的第24集样本")
    sys.exit(run_tests())
