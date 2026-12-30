# 官网 H3 工作流与分辨率枚举

请求：`POST https://autodl.art/api/v1/comfyui/comfyui_workflow/{workflow_id}`，请求体键固定为 `prompt`、`resolution`、`duration`、`seed`、`ref_image_i`、`ref_audio_i`。

| workflow_id | 名称 | 素材 | `resolution` 枚举 | 默认 |
| --- | --- | --- | --- | --- |
| `minimax_h3_zm_u24` | U24 多参画质 | 9 图 3 音频 | `480p横` `480p竖` `768p横` `768p竖` `480p(1:1)` `768p(1:1)` | `768p竖` |
| `minimax_h3_zm_u22` | U22 多参 | 9 图 3 音频（仅 MP3/WAV），不传 `seed`，`ref_image_0` 必填 | `480p竖` `768p竖` `480p横` `768p横` | `768p竖` |
| `minimax_h3_zm_u08` | U08 多参高速 | 9 图 3 音频 | `480p横` `480p竖` `768p横` `768p竖` `480p(1:1)` `768p(1:1)` | `768p竖` |
| `minimax_h3_zm_u30` | U30 多参 | 9 图 3 音频（MP3/WAV/FLAC） | `480p竖` `768p竖` `960p竖` `480p横` `768p横` `960p横` | `768p竖` |
| `minimax_h3_zm_nono` | Nono 多参 | 9 图 3 音频（仅 MP3/WAV），不传 `seed` | `480p竖` `768p竖` `960p竖` `480p横` `768p横` `960p横` | `768p竖` |
| `minimax_h3_image_audio_to_video_v2_15s` | U6v2 多参图音 15 秒 | 9 图 3 音频 | `480p竖` `768p竖` `480p横` `768p横` | `768p竖` |
| `minimax_h3_lightx2v_v5_15s` | U6v5 多参多图 15 秒 | **仅 9 图** | `480p竖` `768p竖` `480p横` `768p横` `480p(1:1)` `768p(1:1)` | `768p竖` |
| `minimax_h3_image_audio_to_video_v2` | U6v2 多参图音 | 9 图 3 音频 | `480p竖` `768p竖` `1080p竖` `480p横` `768p横` `1080p横` | `768p竖` |
| `minimax_h3_lightx2v_v5` | U6v5 多参多图 | **仅 9 图** | `480p竖` `768p竖` `1080p竖` `480p横` `768p横` `1080p横` `480p(1:1)` `768p(1:1)` `1080p(1:1)` | `768p竖` |
| `minimax_h3_zm_titi` | 视频迁移（单人） | 1 张图 `ref_image` + 1 段视频 `ref_video`（MP4/WebM）。提示词选填，最长 2048 字，不是 H3 提示词。不传 `seed` | `768p竖` `768p横` | `768p竖` |
| `minimax_h3_zm_titim` | 视频迁移（多人） | 主参考图 `ref_image_0` 必填，`ref_image_1`…`ref_image_8` 有图才传，空格不传也不补空白图。1 段视频 `ref_video`（MP4/WebM）。可选 `video_subject_to_replace`。提示词选填，最长 2048 字。不传 `seed` | `768p竖` `768p横` | `768p竖` |

- `duration` 是 **1–15 的任意整数秒**，按用户要的秒数原样传入，不要收成固定档。`minimax_h3_zm_u22`、`minimax_h3_zm_u30` 与 `minimax_h3_zm_nono` 未指定时默认 5 秒，提示词上限 20000 字；其余工作流提示词上限 10000 字。
- `minimax_h3_zm_u22` 与 `minimax_h3_zm_nono` 的请求体不要带 `seed`。`minimax_h3_zm_u30` 的 `seed` 选填，客户端每次提交仍随机生成。`minimax_h3_zm_u22` 至少要传 `ref_image_0`。
- `minimax_h3_zm_titi` 与 `minimax_h3_zm_titim` 是视频迁移，不走上面的 `ref_image_i` / `ref_audio_i` / `seed` 规则，也不要用 H3 六段式 Skill 改提示词。`duration` 是 5–25 的整数秒，未指定时接口默认 10。`resolution` 只能是 `768p竖` 或 `768p横`，默认 `768p竖`。竖版横版都不带括号，带括号会被官网拒绝。`prompt` 可以不传，最长 2048 字，只写要保留或改掉的地方。视频只收 MP4 / WebM。
- `minimax_h3_zm_titi`：`POST /api/v1/comfyui/comfyui_workflow/minimax_h3_zm_titi`。必填 `ref_image`、`ref_video`。键名不是 `ref_image_0` / `ref_video_0`。
- `minimax_h3_zm_titim`：`POST /api/v1/comfyui/comfyui_workflow/minimax_h3_zm_titim`。必填 `ref_image_0`、`ref_video`。图 2 到图 9 对应 `ref_image_1`…`ref_image_8`，哪格有图才传哪格，中间空格不补空白图，也不把后面的图往前挪。`video_subject_to_replace` 选填，不传时官网按 person；要传只能是英文，多个用英文逗号隔开，不能有中文。只替换人时不要传这个键。
- `resolution` 必须是该行枚举之一，大小写与中文字符完全一致。
- 从画幅推分辨率：宽 > 高 → `横`，宽 < 高 → `竖`，相等 → `(1:1)`；档位取 `768p`（默认）或用户指定的档位。拼出来的字符串不在枚举里就报错让用户选。
- 反过来从分辨率推画幅（给提示词或预览用）：含 `1:1` → 方形，含 `横` → 16:9，含 `竖` → 9:16。
- 这些是官网插件目录里 `author: zealman` 的多参类接口；官网目录更新后可在 https://autodl.art/large-model/comfyui 核对新 id。
