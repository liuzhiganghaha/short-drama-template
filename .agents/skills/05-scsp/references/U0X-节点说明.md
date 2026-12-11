# U0X 节点说明（MINIMAX-H3 群主无限版）

面板页面 `u0x-minimax-h3-unlimited`，标题「MINIMAX-H3 群主无限版 U0X」。它**不在 `/api/workflow/list` 的 53 个 API 工作流里**，是前端独立创作台：页面加载 `/API-U0X-K.json`，改好后整张 `workflow_template` POST 给 `/api/workflow/generate`（`source` 为 `quick`），再查 `/api/workflow/result`。本技能照同样方式提交。

本地存的是面板导出的 `/API-U0X-K.json`（`references/U0X-workflow.json`，13 个节点）。

## 节点

| 节点 | class_type | 作用 |
|---|---|---|
| #138 | `ZealmanH3PickReferenceMedia` | 素材 + 提示词 + 时长/宽高比/像素；算出 width/height/length |
| #141 | `MiniMaxH3ReferenceToVideo` | H3 参考生视频主体 |
| #142 | `ZealmanVideoOutput` | 输出（24fps，h264） |
| #272 | `MiniMaxH3VAEDecodeFast` | 视频解码 |
| #273 | `VAEDecodeAudio` | 音频解码 |
| #277 | `BasicScheduler` | 8 步调度（默认 simple / 8 步 / denoise 1） |
| #281 | `H3SigmaRefiner` | sigma 细化 |
| #282 | `KSamplerSelect` | 采样器选择 |
| #283 | `ConditioningZeroOut` | 负向条件清零（cfg 1） |
| #286 | `ZealmanH3ModelLoader` | 主模型 + 编码器 + VAE + LoRA |
| #287 | `SelfLiftAvatarH3Sampler` | SelfLift 采样 + 潜空间放大 |
| #288 | `ZealmanH3Dials` | 风格旋钮（本文件重点） |
| #290 | `ModelPreviewOverrideKJ` | 预览覆盖 |

## #138 的输入

| 键 | 说明 |
|---|---|
| `prompt` | 六段式 H3 提示词 |
| `seconds` | 时长（整数秒），面板默认 15 |
| `aspect_ratio` | 与其它工作流相同的字符串，如 `16:9 (Widescreen)` |
| `megapixels` | 分辨率档，面板默认 2（上限 2） |
| `multiple` | 宽高取整倍数，固定 32 |
| `fps` | 24 |
| `ref_image_0..8` | 最多 9 张参考图（上传后的 name） |
| `ref_video_0` | 1 段参考视频（可选） |
| `ref_audio_0..2` | 最多 3 段参考音频 |

没提供的 `ref_*` 键要整条删掉，不能留空值或占位文件。

## #286 默认模型

- 主模型：`minimax/minimax_h3_fl2va_pruned_int8_convrot.safetensors`
- 编码器：`qwen3vl_32b_minimax_h3_int8_convrot.safetensors`
- 视频 VAE：`minimax_h3_video_vae_int8_convrot.safetensors`
- 音频 VAE：`minimax_h3_audio_vae_fp32.safetensors`
- LoRA 1：`minimax/minimax_h3_turbo_v4_step600_ema_pruned_comfyui.safetensors`，开，强度 1
- LoRA 2：`minimax/Motion_Repair_V2.safetensors`，关

页面不开放模型选择，脚本不改这些。

## #287 采样

默认 `seed 666`、`transition_step 6`、`lowres_scale 0.5`、潜空间放大 `minimax_h3_latent_upscaler_3d_conv_v1_bf16`，开启分块（`highres_tiling`）。

## #288 旋钮（dials）

`rack` 是一个 JSON 字符串，30 个旋钮，每项 `{"on": bool, "dial": 名称, "strength": 数值}`。U0X 默认只开两个：`h3_motion 0.5`、`h3_blur_moving_edges_hook 1.5`。

脚本用 `--dial 名称=数值` 打开/调整（可重复）。没写的旋钮保持 JSON 原样（默认关闭的不动）。

### 本机现状（2026-11-18 核对）

`uu519552-79499a45da6a.westd.seetacloud.com:8443` 这台机器的 ComfyUI（`127.0.0.1:6006`）`object_info` 共 6406 个节点，**没有 `ZealmanH3Dials`**；`/root/ComfyUI/custom_nodes/ComfyUI-ZealmanSealed` 的 bundle 版本是 `202610231450`，里面也没有这个节点。直接提交会返回：

```
HTTP 422: Node 'Zealman H3 Dials' not found. The custom node may not be installed.
```

面板自己的 U0X 页面走同一个 `/api/workflow/generate`，所以在这台机器上同样跑不了旋钮版。脚本的降级：检测到这个错时删掉 #288，把 #290 的 `model` 输入接回 #286 后重提；日志写「跳过旋钮节点（dials 不生效）」，账本 `options.dials_skipped=true`。其余节点（#287 SelfLift 采样、#138 素材、8 步）照常。

要用旋钮，需要管理员把 `ComfyUI-ZealmanSealed` 升到包含 `ZealmanH3Dials` 的版本，或换一台装了的机器。

**按什么选、什么场景用什么值**：见 `U0X-dials-参考.md`。下面只是旋钮清单和面板自带说明，数值是**面板作者推荐**，本项目尚未实测。

### 常规旋钮

| 名称 | 负向 → 正向 | 默认 | 说明 |
|---|---|---|---|
| `h3_motion` | 静止 → 运动 | 0.5 | 常用 ±0.5~2；+2 约 2.7 倍运动并带推镜，-2 几乎不动 |
| `h3_motion_lora` | 静止 → 运动 | 0.75 | bias LoRA 版，效果约为 `h3_motion` 的 0.6 倍，强度别超过 1.6 |
| `h3_blur_moving_edges_hook` | 运动边缘锐利 → 柔化 | 1.5 | 探索性，未标定 |
| `h3_impact_frame` | 普通 → 动漫冲击帧 | 4.5 | 推荐 +4.5，适合短脉冲，常数强度慎用 |
| `h3_dramatic_light` | 平光 → 硬光深影 | 1.5 | 常用 1.5~3 |
| `h3_aura` | 无气场 → 能量气场 | 2.5 | 推荐 +2.5，+3 开始过头，会带推镜 |
| `h3_arcane_sigils` | 普通空气 → 魔法符文阵 | 2 | 推荐 +2，+3 出大魔法阵 |
| `h3_storm` | 平静 → 风暴 | 2.5 | 推荐 +2.5，也会加大动作、改变声音 |
| `h3_colour_drain` | 全彩 → 灰色单色 | 4 | 推荐 +4，3 以下基本不起作用 |
| `h3_ink_wash` | 赛璐璐色彩 → 水墨 | 1.5 | 仅文生视频明显，1.5 已很强 |
| `h3_psychedelic` | 普通 → 迷幻彩虹 | 2 | 常用 1.5~4 |
| `h3_space_warp` | 稳定空间 → 空间扭曲 | 3 | 常用 2.5~4 |

### 邪恶包（情绪）

| 名称 | 负向 → 正向 | 默认 | 说明 |
|---|---|---|---|
| `h3_evil_cold` | 温和 → 冰冷无情 | 1 | 官方建议 +1~+2，+4 极端 |
| `h3_evil_corrupted` | 纯净 → 堕落 | 1 | 同上 |
| `h3_evil_creepy` | 友善 → 诡异（怪笑、别扭动作） | 1 | 同上 |
| `h3_evil_dread` | 安心 → 恐惧 | 1 | 同上；Pika 示例配 motion +0.5 时用 +0.5 / +1 |
| `h3_evil_impish` | 乖巧 → 顽皮捣蛋 | 1 | 同上 |
| `h3_evil_seductive` | 拘谨 → 魅惑 | 1 | 同上；语音保持清晰 |
| `h3_evil_sinister` | 友善 → 阴险 | 1 | 同上；⚠ 容易破坏语音，有对白时压低 |
| `h3_evil_unhinged` | 冷静 → 癫狂 | 1 | 同上；⚠ +2 已会尖叫、扑人，偏攻击性 |

### 实验旋钮（`experimental/` 前缀）

| 名称 | 效果 | 默认 |
|---|---|---|
| `experimental/h3_x_datamosh` | 怀旧 → 数据故障（datamosh） | 2（推荐 2.25） |
| `experimental/h3_x_film_artifact` | 干净色彩 → 褪色老胶片 | 3（推荐 3） |
| `experimental/h3_x_memory_present` | 鲜亮当下 → 褪色回忆 | 3（推荐 3） |
| `experimental/h3_x_oil_pixel` | 年代剧 → 像素画 | 2.5（推荐 2.5） |
| `experimental/h3_x_order_entropy` | 秩序 → 熵 | 3（推荐 3） |
| `experimental/h3_x_owl_octopus` | 猫头鹰 → 章鱼 | 2.5（推荐 2.5） |
| `experimental/h3_x_silentfilm_cyberpunk` | 1920s 默片 → 霓虹赛博朋克 | 1.5（推荐 1.5） |
| `experimental/h3_x_sinister_noview` | 温暖友善 → 阴森 | 1（推荐 1） |
| `experimental/h3_x_template_placebo` | 灰围巾 → 蓝围巾（安慰剂对照） | 0.5（未标定） |
| `experimental/h3_x_vhs` | 干净数字 → VHS 时代 4:3 | 1.5（推荐 1.5） |

## 时长

页面默认 15 秒。服务器配置 `u-series-defaults.json` 的 `maxDurationSeconds` 是 30；面板提示"通常 15 秒以上失败概率高"。脚本允许 1–30 整数秒，超过 15 秒会打警告，不拦提交。
