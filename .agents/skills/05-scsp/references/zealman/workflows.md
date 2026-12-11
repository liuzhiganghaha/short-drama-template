# ZEALMAN-H3 镜像预置工作流与参数

请求：`POST {BASE}/api/workflow/generate`，`workflow_id` 取下表第一列，参数放进 `input_values`。

下表是 MiniMax H3 多参考（图 + 音频 → 视频），最多 9 张参考图、3 段参考音频。`API-U00-闹闹版_s` 还可以再传 1 段参考视频 `ref_video_0`。素材键 `ref_image_0..8`、`ref_audio_0..2`、`prompt` 全部通用；下表只列**各工作流自己的**尺寸 / 时长 / 二采键。插帧和去字幕见文末「只接收视频的工作流」。

| workflow_id | 素材 | 尺寸键 | 时长键 | 种子键 | 二采 |
| --- | --- | --- | --- | --- | --- |
| `API-U08` | 9 图 3 音频 | `aspect_ratio` + `megapixels` ∈ {0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 1.0}，默认 0.4 | `value` | 无 | `aspect_ratio_2`（填与 `aspect_ratio` 相同值）+ `megapixels_2` ∈ {0.6, 0.7, 0.8, 1.0, 1.2, 1.5, 2.0}，默认 1.0 |
| `API-U06V9-9图3音` | 9 图 3 音频 | `aspect_ratio` + `megapixels` ∈ {0.4, 0.5, 0.6, 0.7, 0.8, 1.0, 1.2, 1.5, 2.0}，默认 1.2 | `seconds` | 无 | 无 |
| `API-U22-9图3音` | 9 图 3 音频 | `aspect_ratio` + `megapixels` ∈ {0.4, 0.5, 0.6, 0.7, 0.8, 1.0, 1.2, 1.5, 2.0}，默认 1.5 | `seconds` | 无 | 无。`megapixels` 就是生成尺寸，图内没有再乘 1.5 |
| `API-U30` | 9 图 3 音频 | `aspect_ratio` + `megapixels` ∈ {0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 1.0}，默认 0.7 | `seconds` | 无 | 无单独键。图内固定潜空间放大 ×1.5，`megapixels` 是放大前的尺寸 |
| `API-U00-闹闹版_s` | 9 图 1 视频 3 音频 | `aspect_ratio` + `megapixels` ∈ {0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0}，默认 0.4 | `seconds` | 无 | 无单独键。模组内固定放大 ×1.5（16:9、0.4 → 1280×704）。`ref_video_0` 没有视频时可不传 |

- 时长键：`API-U08` 是 `value`，`API-U06V9-9图3音`、`API-U22-9图3音`、`API-U30` 与 `API-U00-闹闹版_s` 是 `seconds`。都是 **1–15 的任意整数秒**，按用户要的秒数原样传入，不要收成固定档。不传时长时，模板里 U08 / U22 / U30 / 闹闹版是 10 秒，U06V9 是 15 秒。
- `API-U00-闹闹版_s` 的 `workflow_id` 必须带 `_s`。参考视频只写 `ref_video_0`，没有视频就不要传这个键。放大倍率在密封模组里，调用方改不了。
- `API-U22-9图3音` 的宽高从素材节点直接进生成，不传 `megapixels` 时用 1.5。采样器上的 `lowres_scale` 是 0.6，成片不会再按 1.5 放大。
- `API-U30` 的 ×1.5 写在潜空间放大器上，没有放进 `enabledParams`，调用方改不了。
- `API-U08` 是两段采样：`aspect_ratio` / `megapixels` 是第一段的宽高比和分辨率，`aspect_ratio_2` / `megapixels_2` 是第二段的。两段宽高比必须一致，改 `aspect_ratio` 时同步改 `aspect_ratio_2`。面板示例注释写着「只改宽高比」，意思是日常只调宽高比，`megapixels` 保持 0.4、`megapixels_2` 保持 1；确实要调分辨率时再在上面的范围里选。
- 以上键名是镜像里预置工作流的 `apiNames`，可用 `GET /api/workflow/config/{id}` 核对。用户自己导入的其他工作流按 `api.md` 第 3 节的规则推导。

## `aspect_ratio` 可选值（字符串必须完全一致）

```
16:9 (Widescreen)        9:16 (Portrait Widescreen)
4:3 (Standard)           3:4 (Portrait Standard)
3:2 (Photo)              2:3 (Portrait Photo)
1:1 (Square)             21:9 (Ultrawide)
```

## 显存提示

二采 / 最终像素数 ≤ 1.0 MP 时速度与显存均衡；1.0–1.5 MP 耗时与显存上升；> 1.5 MP 极易显存不足。

## 只接收视频的工作流

插帧和去字幕。不传 `prompt`、参考图、参考音频、画幅、分辨率、种子。参考视频先 `POST {BASE}/api/comfy/upload/file`，把返回的 `name` 填进 `ref_video_0`；也可以直接填公网 URL 或 `data:*;base64`。上传和提交用同一个端点。

| workflow_id | input_values |
| --- | --- |
| `API-Z10-专业视频补帧` | `ref_video_0`；`value` 插帧倍率，数字，只能是 `2` 或 `2.5`（默认 `2`）。源片帧率 × 倍率即为目标帧率：24 帧 ×2 = 48 帧，×2.5 = 60 帧 |
| `API-M19去字幕` | `ref_video_0`；`force_rate` 输出帧率，正整数，默认 `24`，允许 `1`–`240` |

- `workflow_id` 含中文，必须与上表完全一致。只收 1 段视频，键名就是 `ref_video_0`。
- `value`、`force_rate` 传数字，不要传字符串。
- 去字幕建议源视频不超过 30 秒，超出可能失败，提交前不必拦截。
- 没有种子，相同输入结果固定。
