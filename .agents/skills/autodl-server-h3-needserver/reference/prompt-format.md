# 提示词格式（MiniMax H3 多参考）

`input_values.prompt` 是一段**英文**六段式文本（对白除外）。六段名固定、顺序固定、各占一行后跟正文：

```
subject_definitions:
<Subject 1> is the young woman from <Picture 1>, serving as ..., with <外貌/服饰细节>.
<Subject 2> is the snow-forest environment from <Picture 2>, serving as the location, with <场景细节>.

summary:
[reference generation] Create a ten-second cinematic ... (一句话概括整条视频).

retention_analysis:
<Subject 1> (appears in [Shot 1], [Shot 2]): fully_preserved - <哪些特征保留>; only <哪些会变> change.
<Subject 2> (appears in [Shot 1], [Shot 2]): fully_preserved - ...

detailed_description:
<整体风格 / 色调 / 光线 / 镜头语言 一段>
[Shot 1] A wide establishing shot shows ... <Subject 1> ... The camera slowly dollies forward ...
[Shot 2] At 00:03.500, cut to a medium shot. <Subject 1> (S1) says with relief, <d>[Chinese] 师姐，我终于找到你了。</d> The voice follows the timbre of <Audio 1>.
[Shot 3] At 00:07.000, ...

overall_soundscape:
Continuous soft snowfall, light breeze, muted footsteps ... Dialogue is clear and naturally reverberates.

non_diegetic_music:
N/A
```

## 标签规则

| 标签 | 含义 | 规则 |
| --- | --- | --- |
| `<Picture n>` | 第 n 张参考图（1 基） | 对应 `ref_image_{n-1}`；只能引用实际传了的图 |
| `<Audio n>` | 第 n 段参考音频（1 基） | 对应 `ref_audio_{n-1}`；只能引用实际传了的音频 |
| `<Subject n>` | 在 `subject_definitions` 里定义的主体 | 先定义再引用；人物、动物、场景都可以是主体 |
| `(S1)` `(S2)` | 说话人编号 | 紧跟 `<Subject n>` 之后，同一主体全片编号一致；画外音写 `(S1, off-screen)` |
| `<d>[Chinese] …</d>` | 一句对白 | 对白用中文（或 `[English]` 等标注语言），其余全部英文 |
| `The voice follows the timbre of <Audio n>.` | 音色参考句 | 紧跟在对白之后；该音频栏位为空时整句删除 |
| `[Shot n]` + `At mm:ss.mmm,` | 分镜与起始时间 | 第 1 镜不写时间；后续镜头时间递增且不超过 `duration` |

## 提交前校验（建议客户端做）

1. `<Picture n>` 对第 n 格，不按已填张数重排。最后一张有图之前的空格提交空白图。直接写键时可用 `zealman-blank-image.png`；经上传接口传入时，填上传返回的文件名。
2. 音频栏位不连续时重排：有文件的从 `ref_audio_0` 起连续填，并把提示词里的序号同步改写（例如用户只填了音频 1 和 3 → `<Audio 3>` 改成 `<Audio 2>`，文件放到 `ref_audio_1`）。
3. 空音频栏位：若提示词仅在音色参考句里引用它，删掉那一句；若在别处引用，阻止提交并提示。
4. 不接收音频的工作流出现任何 `<Audio n>` → 阻止提交。
5. 长度控制在 1–10000 字符。
6. 时间戳最后一镜起点 + 合理时长 ≤ `duration`，否则提示加长时长或删镜头。

## 一个精简的可用示例（1 图 1 音频，5 秒）

```
subject_definitions:
<Subject 1> is the woman from <Picture 1>, serving as the narrator, with shoulder-length black hair, a cream knit sweater, and a calm warm expression.

summary:
[reference generation] Create a five-second intimate indoor shot of the woman greeting the viewer with one short line of Chinese dialogue.

retention_analysis:
<Subject 1> (appears in [Shot 1]): fully_preserved - hair, sweater, face and skin tone are retained; only her expression and head angle change.

detailed_description:
Soft window light, shallow depth of field, warm neutral palette, a static medium close-up with a subtle slow push-in.
[Shot 1] <Subject 1> looks slightly off-axis, then turns to the camera and smiles. <Subject 1> (S1) says warmly, <d>[Chinese] 你好，欢迎回来。</d> The voice follows the timbre of <Audio 1>.

overall_soundscape:
Quiet room tone with faint distant traffic; the dialogue is close and clear.

non_diegetic_music:
N/A
```
