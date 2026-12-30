---
name: h3-prompt-writing
description: 将分组导演口述转为 H3 提示词，按语义识别剧情首帧、全景站位参考和另拍站位尾镜，自动套用项目固定模板。也适用于 MiniMax H3 的 T2VA、I2VA、FL2VA、L2VA、Ref2VA 提示词编写、多模态参考标签、关键帧对齐和声音设计。
compatibility: 普通改写可独立使用。项目口述自动渲染和校验需 Python 3 及同级 h3-director-prep，无需外部 API。
---

# H3 Prompt Writing

## 项目导演口述入口

只做拍摄计划或导演口述时不自动出词。用户要求出词且涉及分组口述、接戏要求、剧情尾帧或站位图时，先读[导演口述识别与转写](references/导演口述识别与转写.md)。通读本组与相邻衔接说明，按共享规则保留台词读法、肢体细节、听者反应与触发时机，分清导演指令和角色发言。主动识别意图并完成固定模板的选用、填充、渲染与校验。无需用户点名模板或重复说明。项目内与 Prep 共享固定文本。普通独立请求仍走原有模式。

## Workflow

1. Identify the input mode: T2VA, I2VA, FL2VA, L2VA, or full-reference Ref2VA.
2. For base text/keyframe modes, read `references/base-en.txt` and follow its final prompt structure.
3. For full-reference mode, read `references/ref-en.txt` and follow its six-section rewrite format.
4. Preserve the exact field names, section order, labels, and timing notation from the selected guide.

## Base Modes

- T2VA: build the full audiovisual timeline from text.
- I2VA: start from the first frame and develop forward from it.
- FL2VA: describe the continuous path between the first and last frames.
- L2VA: infer a plausible opening and converge to the supplied last frame.

Use `integrated_multimodal_description`, `overall_soundscape`, and `non_diegetic_music` in the order shown in `references/base-en.txt`.

## Full-Reference Mode

Ref2VA rewrites use `subject_definitions`, `summary`, `retention_analysis`, `detailed_description`, `overall_soundscape`, and `non_diegetic_music` in that order. Reference labels stay consistent across all sections.

Read `references/ref-en.txt` for label rules, retention analysis, and complete examples.

## Output Rules

- Write rewrite sections in English; preserve dialogue, lyrics, and visible scene text in their original language.
- Describe each shot by composition, subjects, environment, actions, camera, sound, and the exact point where referenced content appears.
- Avoid plot summaries, unresolved reference labels, and timing that does not match the requested duration.
## Tips for Better Results
- 正戏按 4–15 秒规划。仅在另拍 3 秒站位尾镜时，总时长可达 18 秒，并核对目标提交端上限。
- Keep reference labels consistent (e.g. `<Picture 1>`, `<Video 1>`, `<Audio 1>`) across every section.
- Prefer concrete visual and audio details over abstract words like "cinematic" or "beautiful".
- When using keyframes (I2VA / FL2VA / L2VA), clearly state how the first and/or last frame connects to the timeline.
