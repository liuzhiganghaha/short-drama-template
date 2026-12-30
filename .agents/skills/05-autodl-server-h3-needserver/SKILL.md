---
name: 05-autodl-server-h3-needserver
disable-model-invocation: true
description: 专门用于调用 ZEALMAN-H3 镜像内置的 Zealman 面板 API（面板在机器内监听 6008 端口，调用地址是 6008 对应的外网地址），不限云平台。指导任意语言的自有软件向开着该镜像的机器提交 MiniMax H3 多参考图音生视频任务：就绪探测、清显存、上传素材、/api/workflow/generate、轮询 /api/workflow/result 与任务账本 /api/tasks、WebSocket 进度、分段合成预览（zealman.h3.segment）、多机端点集群。当需要通过面板端点调用 API-U08 / U06-V5 / U06V9 / U22 / U24 / U30 / U32 / U00闹闹版（API-U00-闹闹版_s）、闹闹U10A / U24A 四段无缝续接、只跑某几段、仅合成视频（API-U10NONOA-s、API-U24A-s）、闹闹U10B / U24B 原视频续接（API-U10NONOB-s、API-U24B-s），或调用插帧 API-Z10-专业视频补帧（ref_video_0 + 倍率 value 为 2 或 2.5）、去字幕 API-M19去字幕（ref_video_0 + force_rate，默认 24）、超分 API-M20-RelayVSR视频高速超分2x（只传 ref_video_0，源视频长边低于 1536 且时长不超过 30 秒），或调用图片工作流 API-B18-Qwenimage2.1（文生图）、API-B20-Qwen-Image-2.1-Turbo高速编辑版（参考图编辑，必传 ref_image_0）、API-B13-千问角色一键多角度（只传 ref_image_0）、API-A01-文生图-Qwen2512高清放大、API-A08-洗图-Qwen二次元转真人高清放大、API-A02-H3-Image真人三视图、API-A06-MOSS-Image-文生图极速版，或调用官网视频迁移 minimax_h3_zm_titi（单人，ref_image + ref_video）与 minimax_h3_zm_titim（多人，ref_image_0 起、ref_video、可选 video_subject_to_replace），或排错「未知参数 ref_image_0」、422 文件不存在、图序错乱、重启后一直 pending、分辨率带括号被拒时使用。本技能为手动技能：只有当用户在本条消息中明确点名本技能（写出 05-autodl-server-h3-needserver 或 /05-autodl-server-h3-needserver，或明确要求使用该技能）时才可激活；用户未点名时一律不要激活，即使任务涉及 H3 API 也一样。
---

# ZEALMAN-H3 镜像机内 API 接入

本 skill **专门用于 ZEALMAN-H3 镜像内的 Zealman 面板 API**。调用对象是用 ZEALMAN-H3 镜像开出来的机器上随镜像运行的 Zealman 面板，不是普通 ComfyUI，也不是其他镜像。

- **不限平台**：AutoDL、其他 GPU 云或自建服务器都可以，只要机器跑的是 ZEALMAN-H3 镜像、面板在运行。
- **端点 = 机器 6008 端口对应的外网地址**，详见第 1 节。
- 需要机器开机；镜像面板本身不校验 Key。可以跑满自己的 GPU，有节点级进度和实时预览。
- **API Key 已保存在本技能目录的 `api-keys.txt`**（一行一把，当前 10 把，与 noserver 技能共用同一组）：只在「视频迁移」调用官网 `https://autodl.art` 时使用（请求头 `Authorization: <Key>`，不加 `Bearer`）。需要时直接读该文件，不要再向用户索要，也不要把 Key 写进代码、日志或回复。多把 Key 并发时，新任务交给「在途任务最少」的一把，汇报只写 Key 序号。

用户没有开机器、只有 autodl.art 官网 API Key 时，改用 `05-autodl-api-h3-noserver` skill。

参考文件（需要完整字段时再读，不要凭记忆编造）：

- `reference/api.md`：接口请求 / 响应、`apiNames` 修复、WebSocket、U10A / U24A 分段合成预览示例（第 6.1 节）、Python 完整示例
- `reference/workflows.md`：图音生视频、U10A / U10B / U24A / U24B 续接、`value` / `value_2` / 时长等数字含义、插帧、去字幕、超分，以及官网单人 / 多人视频迁移
- `reference/prompt-format.md`：六段式提示词写法与提交前校验

**以面板为准**：面板「API 生成」页打开某个工作流时，会给出这台机器当前端点下的完整 JavaScript 调用代码。`workflow_id`、键名和值的类型以那段代码为准，本 skill 的表格只是整理。下文 `BASE` 一律指这台机器的面板端点。

## 1. 面板端点

- 面板在机器内监听 **6008 端口**。**端点就是这台机器 6008 端口对应的外网地址**，也就是云平台为 6008 生成的公网访问地址（各平台叫法不同：自定义服务、端口映射、公网访问等）。
- 同一个地址也显示在面板「接口地址在哪？」的红框里，以及面板 API 页代码 `fetch(...)` 的协议 + 主机 + 端口部分。由用户从自己的机器复制，**不要在代码、文档、skill 里写死任何具体地址**。
- 只保留协议 + 主机 + 端口，去掉 `/api/...` 路径、查询串和末尾 `/`。外网端口是平台映射出来的，可能不是 6008，照平台给的填。
- **不要用 ComfyUI 的 6006 对应的地址**（那是 ComfyUI 自己的网页，没有这些 API），也不要把端口改成 ComfyUI 原生的 8188。
- 每台机器重新开机后端点可能会变。开机后重新打开该机器的面板，用新端点替换旧端点，不要继续调用关机前抄下的地址。
- 端点只存在用户本机配置里，不写进代码库、日志或提示词。

## 2. 固定的输入键名（最重要）

**续接先读 `reference/workflows.md` 的「四段续接与原视频续接」**，不套用下方普通单段的编号、时长和空栏规则。U10A 与 U24A 参数相同，U10B 与 U24B 参数相同，只换 `workflow_id`。
- 四段无缝续接：闹闹U10A `API-U10NONOA-s`、U24A `API-U24A-s`。按时间顺序一次传齐四段，每段 3–15 秒。图音按格号交错提交。`prompt_5` 为项目名。`value` 是起始段号，`value_2` 是生成段数，不是结束段号。`value=3, value_2=1` 只重跑第 3 段；`value=1, value_2=0` 只合并已有片段、不重新生成。所选段会被覆盖，先提醒用户备份。
- 原视频续接：闹闹U10B `API-U10NONOB-s`、U24B `API-U24B-s`。`ref_video_0` 必填原视频，`prompt` 写后续内容，`prompt_2` 为项目名，`value` 为新增秒数。
- 这四个工作流的 `megapixels` **最大 1.00**，不要传 1.2、1.5。A 默认 0.1，B 默认 0.2。模组内固定放大 ×1.5，调用方改不了倍率。
- **可选：边生成边看**。自有软件可同时提供「实时采样」和「合成预览」。提交前先连面板 WebSocket，提交时使用相同的 `client_id`。`kj_preview_override` 只更新采样画面；支持分段预览的云机器每完成一段，会通过面板转发 `zealman.h3.segment`。按任务号和段号追加或替换片段，最终成片仍从结果接口下载。接法见 `reference/api.md` 第 6.1 节。

普通单段：

| 键 | 含义 | 规则 |
| --- | --- | --- |
| `ref_image_0` … `ref_image_8` | 提示词里的图1 … 图9，即 `<Picture 1>` … `<Picture 9>` | 有文件的从 `ref_image_0` 起按顺序填 |
| `ref_audio_0` … `ref_audio_2` | 提示词里的音频1 … 音频3，即 `<Audio 1>` … `<Audio 3>` | 同上 |
| `ref_video_0` | 闹闹版 `API-U00-闹闹版_s` 可选参考视频；U10B、U24B、插帧、去字幕、超分必须传原视频 | 上传返回的文件名 |
| `prompt` | 六段式英文提示词全文 | 面板示例里的 prompt 是截断的，换成调用方自己的完整提示词 |

禁忌：

- 键名**禁止改名、禁止换成节点数字**。不要写 `image_0`、`image_1`，也不要写 `104:image` 这种节点号。
- **不要对调文件**：图1的文件只能填 `ref_image_0`，不能填进 `ref_image_1`。顺序错了接口通常仍然返回成功，但画面会引用另一张图，很难察觉。
- 只填该工作流示例代码里出现的键，不要自造键，也不要把一个工作流的键拿去调用别的 `workflow_id`（尺寸 / 时长 / 种子键各不相同，见 `reference/workflows.md`）。
- 值的类型跟示例一致：数字传数字（`0.4`、`1`、`10`），比例传完整字符串（`"16:9 (Widescreen)"`）。
- `API-U32` 不接收音频：不要传 `ref_audio_*`，提示词里也不能出现 `<Audio n>`。
- `API-U08` 的 `aspect_ratio` 和 `aspect_ratio_2` 是两段采样的宽高比，必须一致；`megapixels` 是第一段分辨率，`megapixels_2` 是第二段。日常只改宽高比，两个分辨率保持面板默认（0.4 / 1）。
- 时长键多数工作流是 `value`，`API-U06V9-9图3音`、`API-U22-9图3音`、`API-U30` 与 `API-U00-闹闹版_s` 是 `seconds`。都是 **1–15 的任意整数秒**，按用户要的秒数原样传入。示例里的 `10` 只是举例。
- `API-U00-闹闹版_s` 是 9 图、最多 1 段参考视频、3 段音频。`workflow_id` 必须是 `API-U00-闹闹版_s`。没有视频不要传 `ref_video_0`。`megapixels` 默认 0.4，模组内固定放大 ×1.5，没有单独的二采键。
- 种子键（`seed` / `noise_seed`）每次提交随机生成。

### 空栏位

- 没有文件的 `ref_video_*` / `ref_audio_*` 可以不写键，或把值留成空字符串。服务端会改用 `zealman-blank-video.mp4`、`zealman-blank-audio.mp3`，不会拿工作流里自带的示例去生成。
- 图像按格子原位提交，不要把后面的图挪进前面的空格。最后一张有图之前的空格，键写 `zealman-blank-image.png`。例如格子 1、3 有图、格子 2 空着：`ref_image_0` 是图 1，`ref_image_1` 是 `zealman-blank-image.png`，`ref_image_2` 是图 3。提示词里的 `<Picture 3>` 保持不变。最后一张图后面的空格可以不写键。
- 音频仍从 `ref_audio_0` 起连续填，并把提示词里的 `<Audio n>` 改成连续位。用户只填了音频 1 和 3 时，文件放到 `ref_audio_0`、`ref_audio_1`，`<Audio 3>` 改成 `<Audio 2>`。
- 这三份空白文件若被从 `input` 删掉，取素材节点会报「找不到素材」。提交时没写到的参考槽，面板会自己补上这三个固定文件名。自己上传时，面板把文件存成「原名_12位内容哈希.扩展名」并返回这个新名字，任务里要填返回的名字。桌面端已内置这三份，每次提交前上传，中间空图像格写成返回的空白图文件名。云上没有占位图、或已有同名文件，都不影响这次上传的图被用上。普通参考图同样：云上已有 `1.png` 时再传 `1.png`，任务使用返回的新文件名。
- 面板示例代码里给每个栏位都填了占位 URL，那只是演示；不要保留占位 URL。

### 旧的节点号写法

形如 `"104:image"` 的「节点ID:字段名」键是之前的 API，当前仍支持，只留给已经在用的调用，新接入不要用。那些数字不是图片序号：传图要按代码顺序和行尾注释「参考图 N」，不要按节点数字重排。

## 插帧、去字幕与超分

这三个工作流只在镜像面板上，请求仍是 `POST {BASE}/api/workflow/generate`，就绪、清显存、上传、轮询和下载与第 4 节相同。不传 `prompt`、参考图、参考音频、画幅、分辨率和种子。

| workflow_id | 作用 | input_values |
| --- | --- | --- |
| `API-Z10-专业视频补帧` | 插帧 | `ref_video_0`；`value` 是插帧倍率，只能是数字 `2` 或 `2.5`。源片 24 帧时 ×2 = 48 帧，×2.5 = 60 帧；其他帧率按同一倍率相乘后取整 |
| `API-M19去字幕` | 去字幕 | `ref_video_0`；`force_rate` 是输出帧率，正整数，默认 `24`，允许 `1`–`240` |
| `API-M20-RelayVSR视频高速超分2x` | 2 倍超分 | 只有 `ref_video_0`。不传倍率、帧率、提示词。源视频长边须低于 1536，时长不超过 30 秒 |

```bash
curl -s -F file=@clip.mp4 -F overwrite=true "$BASE/api/comfy/upload/file"
curl -s -X POST "$BASE/api/workflow/generate" -H 'Content-Type: application/json' -d '{
  "workflow_id": "API-Z10-专业视频补帧",
  "input_values": { "ref_video_0": "clip.mp4", "value": 2 }
}'
curl -s -X POST "$BASE/api/workflow/generate" -H 'Content-Type: application/json' -d '{
  "workflow_id": "API-M19去字幕",
  "input_values": { "ref_video_0": "clip.mp4", "force_rate": 24 }
}'
curl -s -X POST "$BASE/api/workflow/generate" -H 'Content-Type: application/json' -d '{
  "workflow_id": "API-M20-RelayVSR视频高速超分2x",
  "input_values": { "ref_video_0": "clip.mp4" }
}'
```

- `workflow_id` 含中文，必须与上表完全一致。
- 只传一段视频，键名固定 `ref_video_0`。值是上传返回的 `name`、公网 URL 或 `data:*;base64`。上传和提交打同一个端点。
- 不要传 `prompt`、`ref_image_*`、`ref_audio_*`、画幅、分辨率、种子。
- `value` 和 `force_rate` 传数字。`value` 只能是 `2` 或 `2.5`，不要传成字符串。
- 去字幕的源视频建议不超过 30 秒，更长可能失败；接口不会事先拒绝。
- 超分只收长边低于 1536、时长不超过 30 秒的视频。超出就不要提交。请求体里不要再加倍率，2 倍已经写在工作流里。
- 这三个工作流没有种子，同一段视频和同一参数的结果是固定的。

## 图片工作流（需开机）

图片工作流也走 `POST {BASE}/api/workflow/generate`，就绪、清显存、上传、轮询和下载与第 4 节相同，结果同样看 `results[].url`。一次返回多张图时逐张下载。

| workflow_id | 作用 | input_values |
| --- | --- | --- |
| `API-B18-Qwenimage2.1` | Qwen 文生图 | `prompt` 必填；`negative_prompt`、`aspect_ratio`、`megapixels`、`steps` 选填。`aspect_ratio` 默认 `16:9 (Widescreen)`，`megapixels` 默认 `4`，`steps` 默认 `20` |
| `API-B20-Qwen-Image-2.1-Turbo高速编辑版` | Qwen 参考图编辑（图生图） | `prompt` 必填；`ref_image_0` 必填，先上传参考图，把返回的 `name` 填进来；`negative_prompt` 选填。不传画幅和分辨率 |
| `API-B13-千问角色一键多角度_multiple_character_angles-v1.0` | 千问角色一键多角度 | 只要 `ref_image_0`（上传返回的 `name`）。不传提示词、画幅、分辨率。实测一次返回 16 张图：8 个命名角度（close_up、wide_shot、45_right、90_right、aerial_view、low_angle、45_left、90_left）+ 8 张临时预览 |
| `API-A01-文生图-Qwen2512高清放大` | Qwen2512 文生图 + 高清放大 | `prompt` 必填；`prompt_2` 负向提示词、`value` 宽、`value_2` 高、`seed` 选填。默认 1280×720；实测成片会再放大到 3640×2048 |
| `API-A08-洗图-Qwen二次元转真人高清放大` | Qwen 洗图（二次元转真人 + 放大） | `ref_image_0` 必填；`seed` 选填。实测返回 3 张图 + 1 段改写后的文本提示词 |
| `API-A02-H3-Image真人三视图` | H3 真人三视图 | `prompt` 必填；`aspect_ratio` 选填，默认 `9:16 (Portrait Widescreen)` |
| `API-A06-MOSS-Image-文生图极速版` | MOSS 文生图极速版 | `prompt` 必填；`aspect_ratio`、`megapixels` 选填，默认 `9:16 (Portrait Widescreen)` / `4` |

```bash
curl -s -X POST "$BASE/api/workflow/generate" -H 'Content-Type: application/json' -d '{
  "workflow_id": "API-B18-Qwenimage2.1",
  "input_values": { "prompt": "...", "aspect_ratio": "16:9 (Widescreen)", "megapixels": 1, "steps": 20 }
}'
curl -s -F file=@ref.png -F overwrite=true "$BASE/api/comfy/upload/file"
curl -s -X POST "$BASE/api/workflow/generate" -H 'Content-Type: application/json' -d '{
  "workflow_id": "API-B20-Qwen-Image-2.1-Turbo高速编辑版",
  "input_values": { "prompt": "Remove background", "ref_image_0": "上传返回的名字.png" }
}'
curl -s -X POST "$BASE/api/workflow/generate" -H 'Content-Type: application/json' -d '{
  "workflow_id": "API-B13-千问角色一键多角度_multiple_character_angles-v1.0",
  "input_values": { "ref_image_0": "上传返回的名字.png" }
}'
```

- B18、B20、B13、A01、A08 已在 2026-12-23 的 v9.47 镜像上实测出图。
- B20 有一项可选用途（开关默认关）：把 `tail-frame-capture` 截出的**剧情尾帧**转成黑白线稿，供下一组 Ref2VA 作「仅构图、姿态与接触结构」弱参考。每次先问用户要不要转，用户同意才跑；不转就直接用原始尾帧。全景尾帧不转，原图直接作站位弱参考。
- A02 在 v9.47 镜像上提交会报 `Node '改写成三视图提示词' not found`（缺自定义节点）；A06 会报 `节点11:1(UNETLoader): Value not in list`（缺模型文件）。这两条不要直接承诺可用，先让用户在面板里手动跑通一次，或确认机器已装对应节点和模型。
- A06 缺的是 `moss/moss-frame-v1.0-int8-4step.safetensors`。v9.47 镜像自带 `moss/moss_image_sft_int8_convrot.safetensors`，实测把它填进 UNETLoader、KSampler 调到 24 步、cfg 4，用 ComfyUI 原生 prompt 可以出图；但面板里的 A06 工作流本身仍不可直接用。
- 图片工作流不收参考音频和 `ref_video_*`；B20、B13、A08 用 `ref_image_0`，其余是纯文生图。

## 视频迁移

单人替换和多人替换不走镜像面板，也不要开机。请求打到官网 `https://autodl.art`，头是 `Authorization: <Key>`（不要加 `Bearer`；Key 读取本技能目录的 `api-keys.txt`，例如 `KEY=$(sed -n '1p' api-keys.txt)`，多把 Key 选在途任务最少的一把）。轮询是 `GET /api/v1/comfyui/comfyui_workflow/result/{task_id}`。提示词选填，最长 2048 字，只写要保留或改掉的地方，不要拿 H3 六段式 Skill 去改。不传 `seed`，不传参考音频。图片 JPG/PNG/WebP，视频 MP4/WebM。`resolution` 只能是 `768p竖` 或 `768p横`，默认 `768p竖`；`768p(竖)`、`768p(横)` 会被拒绝，旧配置里的带括号值按横竖收成这两档再提交。`duration` 是 5–25 的整数秒；没写时接口默认 10，客户端默认按参考视频秒数，短于 5 按 5，长于 25 按 25。

| workflow_id | 作用 | 请求体 |
| --- | --- | --- |
| `minimax_h3_zm_titi` | 单人替换 | `ref_image` 必填，`ref_video` 必填。键名不是 `ref_image_0` / `ref_video_0`。`prompt`、`duration`、`resolution` 选填 |
| `minimax_h3_zm_titim` | 多人替换 | `ref_image_0` 必填，`ref_image_1` … `ref_image_8` 有图才传，空格不传、也不要补空白图。`ref_video` 必填。`video_subject_to_replace` 选填：视频里要替换的目标类型，英文，多个用英文逗号隔开；不传时官网按 `person`。只选「人」时不传这个键 |

```bash
curl -s -X POST https://autodl.art/api/v1/comfyui/comfyui_workflow/minimax_h3_zm_titi \
  -H "Authorization: $KEY" -H 'Content-Type: application/json' -d '{
  "ref_image": "data:image/jpeg;base64,...",
  "ref_video": "data:video/mp4;base64,...",
  "resolution": "768p竖",
  "duration": 10
}'
curl -s -X POST https://autodl.art/api/v1/comfyui/comfyui_workflow/minimax_h3_zm_titim \
  -H "Authorization: $KEY" -H 'Content-Type: application/json' -d '{
  "ref_image_0": "data:image/jpeg;base64,...",
  "ref_image_1": "data:image/jpeg;base64,...",
  "ref_video": "data:video/mp4;base64,...",
  "resolution": "768p横",
  "duration": 10,
  "video_subject_to_replace": "person,cat"
}'
```

- 素材可以是公网 URL 或 `data:*;base64`。不要填面板上传返回的文件名，官网机器读不到那台镜像的 `input` 目录。
- 横竖和参考视频不一致时仍可提交，调用方应先提示用户。

## 3. 素材写法

`ref_*` 的值可以是以下三种之一：

1. 公网 `http://` / `https://` 地址。**`localhost`、内网和保留地址会被拒绝。**
2. `data:<mime>;base64,...`，单次大约 50 MB 以内。
3. 先 `POST /api/comfy/upload/file`（multipart，字段 `file`、`overwrite=true`）上传到这台机器，把返回的 `name` 填进对应的键。本地文件、超过 50 MB 的文件、内网文件都走这条。

参考图长边超过 2048 px 先等比缩到 2048 再传，可以减小体积、避免显存不足。

## 4. 调用链

1. `GET {BASE}/api/comfy/status`，`running === true` 再提交；否则 `POST /api/comfy/start`，每 3 s 轮询直到就绪。
2. 连续任务每次提交前 `POST {BASE}/api/comfy/proxy/free`，正文 `{"unload_models":true,"free_memory":true}`。不清显存时，常见第一次成功、第二次显存不足。这个接口返回成功只表示已记下清理请求。同一台机器上还有在途任务时跳过，别把正在跑的模型卸了。
3. `POST {BASE}/api/workflow/generate` 只把任务放进队列，马上返回 `prompt_id`，不等画完。这个 `prompt_id` 就是面板任务账本的 id。返回成功只表示已入队。
4. 提交响应可能带回整张节点图，**只保留 `success`、`prompt_id`、`resolved_inputs`**。`resolved_inputs` 写明 `ref_image_0` 等键实际落到哪一张图，用它核对图序。
5. 每 1–3 s `GET {BASE}/api/workflow/result?prompt_id=…`，直到 `pending === false`。同时可读 `GET {BASE}/api/tasks/{prompt_id}` 拿 `progress`（0–100）显示进度。排队和生成不设总等待上限。
6. 结束后取结果：图片、视频、音频用 `results[].url`（相对路径，前面拼上 `BASE`）；文字用 `results[].text`。**立刻保存这些地址并下载。** 输出文件名会递增，每次都用当次结果里的地址，不要按规律拼文件名。
7. 过后再查用同一个 `prompt_id` 调 `GET {BASE}/api/tasks/{prompt_id}`。任务列表对过账之后，`outputs` 里带有成品 `url` 和文件名。ComfyUI 重启后 `/api/workflow/result` 会变成 `pending=true` 且 `results` 为空，这时改查账本；账本里还没有 `outputs` 时，先 `POST {BASE}/api/tasks/sync-comfy-queue`，再查同一个 id。
8. 成品文件在 `/output/` 下。账本大约保留 30 天、最多约 2000 条已结束记录，超过的会被清掉，所以结果仍要及时落到调用方自己的存储。

## 5. 并发与集群

- 面板本身就是队列：同一台机器可一次塞多条任务，客户端**不要**做「等空闲再提交」的本地拦截。
- 需要更高并发时再开多台机器。每台开机后拿到它当时自己的端点，放进一个**端点列表**，按列表把任务分到不同机器上同时调用，组成集群。
- 一台机器只用它自己的端点，不要把多台写成同一个地址，也不要在地址已经变了之后还打旧端点。
- 每台独立探测就绪，新任务交给「在途条数最少」的就绪机器；结果、任务账本、清显存都要打回提交时那台机器的端点。

## 6. 快速开始

```bash
BASE="<从面板复制的端点>"
curl -s "$BASE/api/comfy/status"                                        # {"running":true} 才继续
curl -s -X POST "$BASE/api/comfy/proxy/free" -H 'Content-Type: application/json' \
  -d '{"unload_models":true,"free_memory":true}'
curl -s -F file=@a.png -F overwrite=true "$BASE/api/comfy/upload/file"  # → {"name":"a.png",...}
curl -s -X POST "$BASE/api/workflow/generate" -H 'Content-Type: application/json' -d '{
  "workflow_id": "API-U08",
  "input_values": {
    "ref_image_0": "a.png",
    "prompt": "...调用方自己的完整六段式提示词...",
    "aspect_ratio": "16:9 (Widescreen)", "megapixels": 0.4, "value": 10,
    "aspect_ratio_2": "16:9 (Widescreen)", "megapixels_2": 1
  }}'                                                                   # → {"success":true,"prompt_id":"..."}
curl -s "$BASE/api/workflow/result?prompt_id=<prompt_id>"               # pending=false 时 results[].url 拼上 $BASE 下载
```

插帧、去字幕、超分和图片工作流的请求体见上文对应小节。

## 7. 常见错误速查

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| 400 `未知参数 ref_image_0…` | 该工作流在远程还没登记 `apiNames`（面板「API 生成」页从未打开过它） | 让用户在面板「API 生成」页打开该工作流一次（约 1 s 后自动保存），或按 `reference/api.md` 第 3 节用 `POST /api/workflow/save` 补齐。这不是客户端键名写错 |
| 422 `Prompt outputs failed validation … LoadImage` | `ref_*` 填的文件名在这台机器的 `input` 目录不存在（常见于上传到 A 机、提交到 B 机） | 上传和提交打同一个端点；或改用公网 URL / base64 |
| 素材地址被拒绝 | 用了 `localhost`、内网或保留地址 | 改成公网地址、base64，或先上传再填 `name` |
| 生成成功但人物 / 场景对不上 | 文件填错了栏位，或空位挪到了前面 | 对照 `resolved_inputs` 和提示词里的 `<Picture n>` 修正顺序 |
| `/api/workflow/result` 长时间 `pending=true` 且 `results=[]` | ComfyUI 重启，内存里的 history 已清空 | 改查 `GET /api/tasks/{prompt_id}`；没有 `outputs` 先 `POST /api/tasks/sync-comfy-queue` 再查 |
| 连接失败 / 超时 / 404 | 端点开机后已变、机器未开机，或填成了 ComfyUI 的 6006 / 8188 而不是面板的 6008 | 到云平台重新复制 6008 端口对应的外网地址 |
| `/api/comfy/status` 返回 `running=false` | ComfyUI 未启动 | `POST /api/comfy/start` 后每 3 s 轮询直到 `running=true` |
| 第二条任务显存不足 | 两次提交之间没有清显存 | 见第 4 节第 2 步 |
| 下载到的是上一次的成品 | 按递增规律自己拼了文件名 | 每次只用当次结果里的 `url` |
| U24 失败 | 一采 `megapixels` 超过 0.4 | 改回 ≤ 0.4 |
| U10A / U10B / U24A / U24B 失败或显存不足 | `megapixels` 超过 1.00 | 改回 ≤ 1.00 |
| 只跑后段报缓存缺失 | 前段没在同一台机器、同一项目名下生成过，或前段提示词、素材、时长、分辨率已改 | 保持前段不变，或从改动的那一段重新跑到需要的范围 |

## 8. 实现者检查清单

- [ ] 端点由用户配置，可配多个；规范化为 `http(s)://主机[:端口]`，代码里不写死任何地址
- [ ] 图音生视频：提交前校验图 ≤ 9、音频 ≤ 3（U32 为 0）、提示词非空、`<Picture n>` / `<Audio n>` 不引用空位、有文件的键从 0 起连续
- [ ] 插帧只提交 `ref_video_0` + `value`（`2` 或 `2.5`）；去字幕只提交 `ref_video_0` + `force_rate`（1–240 的整数，默认 24）；超分 `API-M20-RelayVSR视频高速超分2x` 只提交 `ref_video_0`，并先确认长边低于 1536、时长不超过 30 秒。三者都不传提示词、画幅和种子
- [ ] 键名、类型、时长和种子按 `reference/workflows.md`；U10A / U24A 核对四段顺序、机器、项目名、`value`/`value_2` 和覆盖范围，`megapixels` ≤ 1.00；U10B / U24B 核对原片和新增时长，`megapixels` ≤ 1.00
- [ ] 素材地址不是 `localhost` / 内网；超过 50 MB 先上传，上传与提交用同一端点
- [ ] 提交响应只保留 `success`、`prompt_id`、`resolved_inputs`
- [ ] 结果到手立即下载并落库，连同端点、`workflow_id`、`input_values`（base64 脱敏）、`resolved_inputs`、结果 URL
- [ ] 轮询有超时和失败计数（连续 3–4 次查询失败再判错）；进程重启后按保存的端点 + `prompt_id` 查任务账本续上
- [ ] 日志里不出现 base64 正文
