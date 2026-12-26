# ZEALMAN-H3 镜像预置工作流与参数

请求：`POST {BASE}/api/workflow/generate`，提交 `workflow_id` 和 `input_values`。续接请直接看「四段续接与原视频续接」，不要套用普通单段表。

下表是 MiniMax H3 多参考（图 + 音频 → 视频），最多 9 张参考图、3 段参考音频。`API-U00-闹闹版_s` 还可以再传 1 段参考视频 `ref_video_0`。素材键 `ref_image_0..8`、`ref_audio_0..2`、`prompt` 全部通用；下表只列**各工作流自己的**尺寸 / 时长 / 种子 / 二采键。插帧和去字幕见文末「只接收视频的工作流」。

| workflow_id | 素材 | 尺寸键 | 时长键 | 种子键 | 二采 |
| --- | --- | --- | --- | --- | --- |
| `API-U08` | 9 图 3 音频 | `aspect_ratio` + `megapixels` ∈ {0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 1.0}，默认 0.4 | `value` | 无 | `aspect_ratio_2`（填与 `aspect_ratio` 相同值）+ `megapixels_2` ∈ {0.6, 0.7, 0.8, 1.0, 1.2, 1.5, 2.0}，默认 1.0 |
| `API-U06-9图3音频-V5` | 9 图 3 音频 | `param_4`（宽）+ `param_5`（高），32 的倍数；不传时是 1344×768（16:9，约 1.0 MP） | `value` | `seed` | 无 |
| `API-U06V9-9图3音` | 9 图 3 音频 | `aspect_ratio` + `megapixels` ∈ {0.4, 0.5, 0.6, 0.7, 0.8, 1.0, 1.2, 1.5, 2.0}，默认 1.2 | `seconds` | 无 | 无 |
| `API-U22-9图3音` | 9 图 3 音频 | `aspect_ratio` + `megapixels` ∈ {0.4, 0.5, 0.6, 0.7, 0.8, 1.0, 1.2, 1.5, 2.0}，默认 1.5 | `seconds` | 无 | 无。`megapixels` 就是生成尺寸，图内没有再乘 1.5 |
| `API-U24-文武双修` | 9 图 3 音频 | `aspect_ratio` + `megapixels` ∈ {0.2, 0.25, 0.3, 0.35, 0.4}，默认 0.4，**不要超过 0.4**（会失败） | `value` | `noise_seed` | `value_2` 放大倍率 ∈ {1.0, 1.25, 1.5, 1.75, 2.0}，默认 1.5 |
| `API-U32` | **仅 9 图，无音频** | `aspect_ratio` + `megapixels` ∈ {0.5, 0.7, 1.0, 1.5, 2.0, 2.5}，默认 2.0 | `value` | 无 | 无 |
| `API-U30` | 9 图 3 音频 | `aspect_ratio` + `megapixels` ∈ {0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 1.0}，默认 0.7 | `seconds` | 无 | 无单独键。图内固定潜空间放大 ×1.5，`megapixels` 是放大前的尺寸 |
| `API-U00-闹闹版_s` | 9 图 1 视频 3 音频 | `aspect_ratio` + `megapixels` ∈ {0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0}，默认 0.4 | `seconds` | 无 | 无单独键。模组内固定放大 ×1.5（16:9、0.4 → 1280×704）。`ref_video_0` 没有视频时可不传 |

- 时长键多数工作流是 `value`，`API-U06V9-9图3音`、`API-U22-9图3音`、`API-U30` 与 `API-U00-闹闹版_s` 是 `seconds`。都是 **1–15 的任意整数秒**（1、2、7、9、11、13、14 都可以），按用户要的秒数原样传入，不要收成固定档。不传时长时，模板里 U06-V5 是 5 秒，U08 / U22 / U30 / U32 / 闹闹版是 10 秒，U06V9 / U24 是 15 秒。
- `API-U00-闹闹版_s` 的 `workflow_id` 必须带 `_s`。参考视频只写 `ref_video_0`，没有视频就不要传这个键。放大倍率在密封模组里，调用方改不了。
- `API-U22-9图3音` 的宽高从素材节点直接进生成，不传 `megapixels` 时用 1.5。采样器上的 `lowres_scale` 是 0.6，成片不会再按 1.5 放大。
- `API-U30` 的 ×1.5 写在潜空间放大器上，没有放进 `enabledParams`，调用方改不了。
- `API-U08` 是两段采样：`aspect_ratio` / `megapixels` 是第一段的宽高比和分辨率，`aspect_ratio_2` / `megapixels_2` 是第二段的。两段宽高比必须一致，改 `aspect_ratio` 时同步改 `aspect_ratio_2`。面板示例注释写着「只改宽高比」，意思是日常只调宽高比，`megapixels` 保持 0.4、`megapixels_2` 保持 1；确实要调分辨率时再在上面的范围里选。
- 种子每次提交随机生成一个正整数（如 `random.randint(1, 2**31-1)`），并记录下来便于复现。
- 以上键名是镜像里预置工作流的 `apiNames`，可用 `GET /api/workflow/config/{id}` 核对。用户自己导入的其他工作流按 `api.md` 第 3 节的规则推导。

## 四段续接与原视频续接

四个工作流都走镜像面板，上传、提交、查结果必须打**同一台**机器。先 `POST {BASE}/api/comfy/upload/file`，下例中的文件名均使用上传返回的 `name`，不要填本地路径。函数返回的是完整请求体；将其用 JSON 提交到 `/api/workflow/generate`，拿到 `prompt_id` 后轮询 `GET {BASE}/api/workflow/result?prompt_id=…`，成功后及时下载。上传和错误处理见 `api.md`。

| 名称 | workflow_id | 做什么 | 参数跟谁相同 |
| --- | --- | --- | --- |
| 闹闹U10A-1分钟无缝续接版 | `API-U10NONOA-s` | 四段按时间顺序无缝续接，最长约 1 分钟 | — |
| U24A-1分钟无缝续接版 | `API-U24A-s` | 同上 | 与闹闹 U10A 相同，只换 `workflow_id` |
| 闹闹U10B-视频续接15s版 | `API-U10NONOB-s` | 从一段原视频片尾再续 3–15 秒 | — |
| U24B-视频续接15s版 | `API-U24B-s` | 同上 | 与闹闹 U10B 相同，只换 `workflow_id` |

U10A 和 U24A 的云端项目缓存按工作流分开。项目名建议分别用 `U10A_`、`U24A_` 前缀，不要让两个工作流共用同一个项目名。U10B / U24B 同理，建议 `U10B_`、`U24B_`。

项目名只用中文、英文、数字、下划线。`aspect_ratio` 用下节完整字符串。`fight` 传数字 `0`（关）、`1`（清晰）或 `2`（柔化）。`seed` 用非负整数，想换结果就换种子。

### 分辨率 `megapixels`（最大 1.00）

这四个工作流的 `megapixels` 是数字，**最大 1.00**。可选：

```
0.1  0.2  0.3  0.4  0.44  0.5  0.6  0.7  0.8  0.9  1.0
```

- A 类（U10A / U24A）默认 `0.1`，B 类（U10B / U24B）默认 `0.2`。
- 不要传 `1.2`、`1.5`、`2.0`。超过 `1.00` 不要提交。
- 没有单独的二采键。模组内固定放大 ×1.5，调用方改不了。`megapixels` 是放大前的尺寸，成片按 ×1.5 预估。例如 16:9、`0.4` 的成片约 `1280×704`。
- 同一次续接里，分辨率、画幅要和已经生成的前段保持一致，否则后段无法复用前段缓存。

### 四段续接：U10A / U24A

- **一次请求按时间顺序填齐 4 段**，每段独立填写完整提示词和 3–15 整数秒。每段开头接上一段结尾，四段都填 15 秒即 1 分钟。不传原视频。
- 每段最多 9 图、3 音频，提示词中的 `<Picture 1>`、`<Audio 1>` 每段重新编号。图保留空格，音频从第一格连续排并同步修改标签。空格用这次上传返回的空白图、静音文件名补齐，不要写 `blank.image` 这种自造名，也不要留示例素材。面板内置空白文件是 `zealman-blank-image.png`、`zealman-blank-audio.mp3`；自己上传后必须填返回的 `name`。
- 素材按格交错：四段的图 1 分别是 `ref_image_0` 到 `ref_image_3`，图 2 是 `ref_image_4` 到 `ref_image_7`。第 3 段的音频 2 是 `ref_audio_6`。各段用自己的图片和音频，不要把一段的九张图连续写进去。
- 重跑、只跑后段、仅合成，都必须用**原来那台机器**和**同一个项目名**。同名项目不要并发提交。所选段会被覆盖，先备份。

#### 各段提示词和时长的键

| 段 | 提示词键 | 时长键 | 时长含义 |
| --- | --- | --- | --- |
| 第 1 段 | `prompt` | `seconds` | 第 1 段秒数，整数 3–15 |
| 第 2 段 | `prompt_2` | `seconds_2` | 第 2 段秒数，整数 3–15 |
| 第 3 段 | `prompt_3` | `seconds_3` | 第 3 段秒数，整数 3–15 |
| 第 4 段 | `prompt_4` | `seconds_4` | 第 4 段秒数，整数 3–15 |
| 项目名 | `prompt_5` | — | 云机器上的项目名，不是第 5 段提示词 |

这里的 `prompt_2` 是第 2 段提示词。U10B / U24B 的 `prompt_2` 才是项目名，不要混用。

#### `value` 和 `value_2`：从哪一段开始、跑几段、是否只合并

| 键 | 含义 | 允许的数字 |
| --- | --- | --- |
| `value` | **起始段号**，从第几段开始处理 | `1`、`2`、`3`、`4` |
| `value_2` | **生成段数**，从起始段起连续生成几段。它不是结束段号 | `-1`、`0`、`1`、`2`、`3`、`4` |

`value_2` 每个数字的意思：

| `value_2` | 含义 |
| --- | --- |
| `-1` | 从 `value` 这一段一直生成到第 4 段，然后合并成片 |
| `0` | **仅合成视频**。不重新生成任何一段，只把同名项目里已经生成好的片段合并并输出。此时 `value` 填 `1`。项目里至少要已有片段 |
| `1` | 只生成起始段这一段。例如 `value=3, value_2=1` 只跑第 3 段 |
| `2` | 从起始段起连续生成 2 段。例如 `value=1, value_2=2` 跑第 1–2 段；`value=2, value_2=2` 跑第 2–3 段 |
| `3` | 从起始段起连续生成 3 段。例如 `value=1, value_2=3` 跑第 1–3 段 |
| `4` | 从第 1 段连续生成 4 段。只在 `value=1` 时合法 |

结束段号 = `value_2` 为 `-1` 时取 4，否则为 `value + value_2 - 1`。结束段号必须落在 1–4。所以 `value=3, value_2=3` 非法，因为会算到第 5 段。

常用组合：

| 界面说法 | `value` | `value_2` | 实际做什么 | 前提 |
| --- | --- | --- | --- | --- |
| 全 4 段 | `1` | `-1` | 生成第 1、2、3、4 段并合并 | 首次生成用这一组 |
| 只跑第 1 段 | `1` | `1` | 只生成第 1 段 | 会覆盖已有第 1 段 |
| 只跑第 2 段 | `2` | `1` | 只生成第 2 段 | 第 1 段缓存必须还在，且第 1 段内容未改 |
| 只跑第 3 段 | `3` | `1` | 只生成第 3 段 | 第 1、2 段缓存必须还在，且前两段未改 |
| 只跑第 4 段 | `4` | `1` | 只生成第 4 段 | 第 1–3 段缓存必须还在，且前三段未改 |
| 跑 1–2 段 | `1` | `2` | 生成第 1、2 段 | |
| 跑 1–3 段 | `1` | `3` | 生成第 1、2、3 段 | |
| 跑 2–3 段 | `2` | `2` | 生成第 2、3 段 | 第 1 段缓存必须还在 |
| 跑 2–4 段 | `2` | `-1` | 生成第 2、3、4 段并合并 | 第 1 段缓存必须还在 |
| 跑 3–4 段 | `3` | `-1` | 生成第 3、4 段并合并 | 第 1、2 段缓存必须还在 |
| 仅合成视频 | `1` | `0` | 不重新生成，只把已有片段合并成片并拉取 | 同机同名项目里已有片段 |

容易填错的地方：

- `value_2` 不是结束段号。只跑第 3 段是 `value=3, value_2=1`，不是 `value=3, value_2=3`。
- 从第 2 段起跑时，仍要传齐四段的键。前段提示词、素材、时长、分辨率必须与生成那些段时保持一致，否则云端会报前段缓存缺失或内容已变。后面这次不跑的段可以留空提示词，空素材用空白占位。
- 只跑第 3 段不会自动重做第 4 段。若第 3 段结尾改了，要让第 4 段重新接上，应使用 `value=3, value_2=-1`，从第 3 段跑到结尾。
- 仅合成 `value_2=0` 不会调用生成。四段都还没跑过时不要提交这一组。
- 全 4 段也可以写成 `value=1, value_2=4`，与 `1, -1` 一样跑完四段。首次接入建议用 `1, -1`。

```js
function segmentA(workflowId, project, parts, blank, seed, start = 1, count = -1, megapixels = 0.1) {
  if (workflowId !== "API-U10NONOA-s" && workflowId !== "API-U24A-s")
    throw Error("workflow_id 只能是 API-U10NONOA-s 或 API-U24A-s");
  if (parts.length !== 4) throw Error("请按顺序填满四段");
  if (!(megapixels > 0) || megapixels > 1) throw Error("megapixels 最大 1.00");
  const mergeOnly = count === 0;
  if (!Number.isInteger(start) || start < 1 || start > 4 || !Number.isInteger(count) ||
      (mergeOnly ? start !== 1 : count !== -1 && (count < 1 || start + count > 5)))
    throw Error("生成范围超出四段");
  const v = { prompt_5: project, value: start, value_2: count,
    aspect_ratio: "16:9 (Widescreen)", megapixels, fight: 0, seed };
  for (const [i, p] of parts.entries()) {
    const end = count === -1 ? 4 : start + count - 1;
    const inRange = !mergeOnly && i + 1 >= start && i + 1 <= end;
    if (inRange && (!p.prompt?.trim() || !Number.isInteger(p.seconds) || p.seconds < 3 || p.seconds > 15))
      throw Error(`请检查第 ${i + 1} 段的提示词和时长`);
    const suffix = i === 0 ? "" : `_${i + 1}`;
    v[`prompt${suffix}`] = p.prompt?.trim() || ".";
    v[`seconds${suffix}`] = Number.isInteger(p.seconds) ? p.seconds : 15;
    for (let j = 0; j < 9; j++) v[`ref_image_${4*j+i}`] = p.images?.[j] || blank.image;
    for (let j = 0; j < 3; j++) v[`ref_audio_${4*j+i}`] = p.audios?.[j] || blank.audio;
  }
  return { workflow_id: workflowId, input_values: v };
}
```

`blank.image`、`blank.audio` 必须是这次上传空白文件后返回的 `name`。

### 原视频续接：U10B / U24B

**必须提供一段原视频** `ref_video_0`。`prompt` 描述片尾之后的新内容。`prompt_2` 是项目名，不是第 2 段提示词。`value` 是**新增秒数**（整数 3–15，默认 15），不含原片时长。不传 `seconds`、`seconds_2`、`value_2`。图音可选，按单段顺序编号：图 1 是 `ref_image_0`，音频 1 是 `ref_audio_0`。空栏处理同上。`megapixels` 默认 `0.2`，最大 `1.00`。

| 键 | 含义 | 数字 / 内容 |
| --- | --- | --- |
| `ref_video_0` | 要续接的原视频 | 上传返回的 `name`，必填 |
| `prompt` | 片尾之后的新内容 | 完整提示词 |
| `prompt_2` | 项目名 | 中文、英文、数字、下划线 |
| `value` | 新增秒数 | 整数 `3`–`15`，默认 `15`。不是起始段号 |
| `megapixels` | 分辨率 | 最大 `1.00`，默认 `0.2` |
| `fight` | 打斗增强 | `0` 关、`1` 清晰、`2` 柔化 |
| `seed` | 种子 | 非负整数 |

```js
function segmentB(workflowId, project, video, prompt, images, audios, blank, seed, seconds = 15, megapixels = 0.2) {
  if (workflowId !== "API-U10NONOB-s" && workflowId !== "API-U24B-s")
    throw Error("workflow_id 只能是 API-U10NONOB-s 或 API-U24B-s");
  if (!video || !prompt?.trim()) throw Error("请提供原视频和续接提示词");
  if (!Number.isInteger(seconds) || seconds < 3 || seconds > 15) throw Error("新增时长请用 3–15 秒");
  if (!(megapixels > 0) || megapixels > 1) throw Error("megapixels 最大 1.00");
  const v = { ref_video_0: video, prompt, prompt_2: project, value: seconds,
    aspect_ratio: "16:9 (Widescreen)", megapixels, fight: 0, seed };
  for (let j = 0; j < 9; j++) v[`ref_image_${j}`] = images?.[j] || blank.image;
  for (let j = 0; j < 3; j++) v[`ref_audio_${j}`] = audios?.[j] || blank.audio;
  return { workflow_id: workflowId, input_values: v };
}
```

## `aspect_ratio` 可选值（字符串必须完全一致）

```
16:9 (Widescreen)        9:16 (Portrait Widescreen)
4:3 (Standard)           3:4 (Portrait Standard)
3:2 (Photo)              2:3 (Portrait Photo)
1:1 (Square)             21:9 (Ultrawide)
```

## U06-V5 的宽高换算

```python
import math
ASPECT = {"16:9": (16, 9), "9:16": (9, 16), "4:3": (4, 3), "3:4": (3, 4),
          "3:2": (3, 2), "2:3": (2, 3), "1:1": (1, 1), "21:9": (21, 9)}

def size_for(aspect, megapixels=1.0, multiple=32):
    w, h = ASPECT[aspect]
    unit = math.sqrt(megapixels * 1_000_000 / (w * h))
    r = lambda v: max(multiple, round(v / multiple) * multiple)
    return r(unit * w), r(unit * h)      # → param_4, param_5
```

宽高必须是 32 的倍数，节点里的缩放倍数是 32。可选像素数 {0.4, 0.5, 0.6, 0.7, 0.8, 1.0, 1.2} MP。16:9、1.0 MP 时不要用公式结果，模板保存的是 **1344×768**（公式按 32 对齐会得到 1344×736）。

## 显存提示

二采 / 最终像素数 ≤ 1.0 MP 时速度与显存均衡；1.0–1.5 MP 耗时与显存上升；> 1.5 MP 极易显存不足。U24 一采 `megapixels` 超过 0.4 会直接失败。

## 图片工作流

同样 `POST {BASE}/api/workflow/generate`，结果在 `results[].url`。已按 `GET /api/workflow/config/{id}` 的 `apiNames` 核对，2026-12-23 在 v9.47 镜像实测 B18、B20、B13、A01、A08 可出图。

| workflow_id | 作用 | input_values |
| --- | --- | --- |
| `API-B18-Qwenimage2.1` | Qwen 文生图 | `prompt`；选填 `negative_prompt`、`aspect_ratio`（默认 `16:9 (Widescreen)`）、`megapixels`（默认 `4`）、`steps`（默认 `20`） |
| `API-B20-Qwen-Image-2.1-Turbo高速编辑版` | 参考图编辑 | `prompt`；`ref_image_0` → 节点 21 LoadImage，必须先是上传返回的 `name`；选填 `negative_prompt`。不传画幅、分辨率、种子 |
| `API-B13-千问角色一键多角度_multiple_character_angles-v1.0` | 千问角色一键多角度 | 只传 `ref_image_0`。不传提示词、画幅、分辨率。实测返回 16 张图（8 个命名角度 + 8 张临时预览） |
| `API-A01-文生图-Qwen2512高清放大` | Qwen2512 文生图 + 高清放大 | `prompt`；选填 `prompt_2`（负向）、`value`（宽，默认 1280）、`value_2`（高，默认 720）、`seed`。实测 1280×720 参数下成片为 3640×2048 |
| `API-A08-洗图-Qwen二次元转真人高清放大` | Qwen 洗图 + 放大 | `ref_image_0` 必填；选填 `seed`。实测返回 3 张图 + 1 段改写后的文本提示词 |
| `API-A02-H3-Image真人三视图` | 真人三视图 | `prompt`；选填 `aspect_ratio`（默认 `9:16 (Portrait Widescreen)`） |
| `API-A06-MOSS-Image-文生图极速版` | MOSS 文生图极速版 | `prompt`；选填 `aspect_ratio`（默认 `9:16 (Portrait Widescreen)`）、`megapixels`（默认 `4`） |

- 没有 `ref_video_*` / `ref_audio_*`；B20、B13、A08 用 `ref_image_0`，其余为纯文生图。
- A02 在 v9.47 镜像会报 `Node '改写成三视图提示词' not found`（缺自定义节点），A06 会报 `节点11:1(UNETLoader): Value not in list`（缺模型文件）。这两条在当前镜像不可直接用，除非机器补齐节点或模型。
- A06 缺 `moss/moss-frame-v1.0-int8-4step.safetensors`；镜像自带 `moss/moss_image_sft_int8_convrot.safetensors`，替换 UNETLoader 并把 KSampler 调到 24 步、cfg 4，用 ComfyUI 原生 prompt 可出图，但面板 A06 工作流仍不可直接用。

## 只接收视频的工作流

插帧、去字幕和超分。不传 `prompt`、参考图、参考音频、画幅、分辨率、种子。参考视频先 `POST {BASE}/api/comfy/upload/file`，把返回的 `name` 填进 `ref_video_0`；也可以直接填公网 URL 或 `data:*;base64`。上传和提交用同一个端点。

| workflow_id | input_values |
| --- | --- |
| `API-Z10-专业视频补帧` | `ref_video_0`；`value` 插帧倍率，数字，只能是 `2` 或 `2.5`（默认 `2`）。源片帧率 × 倍率即为目标帧率：24 帧 ×2 = 48 帧，×2.5 = 60 帧 |
| `API-M19去字幕` | `ref_video_0`；`force_rate` 输出帧率，正整数，默认 `24`，允许 `1`–`240` |
| `API-M20-RelayVSR视频高速超分2x` | 只有 `ref_video_0`。固定 2 倍，不要再传倍率。源视频长边须低于 1536，时长不超过 30 秒 |

- `workflow_id` 含中文，必须与上表完全一致。只收 1 段视频，键名就是 `ref_video_0`。
- `value`、`force_rate` 传数字，不要传字符串。
- 去字幕建议源视频不超过 30 秒，超出可能失败，提交前不必拦截。
- 超分必须在提交前确认：长边低于 1536，时长不超过 30 秒。不要传 `value` 或 `force_rate`。
- 没有种子，相同输入结果固定。
