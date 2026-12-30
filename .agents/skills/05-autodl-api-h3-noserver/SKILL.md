---
name: 05-autodl-api-h3-noserver
disable-model-invocation: true
description: 指导任意语言的自有软件接入 autodl.art 官网 ComfyUI API，用 API Key 提交 MiniMax H3 多参考图音生视频任务（无需开云机器）：POST /api/v1/comfyui/comfyui_workflow/{workflow_id} 提交、GET result/{task_id} 轮询、base64 素材与 MIME 限制、resolution 枚举、多 Key 并发。当需要调用 minimax_h3_zm_u24 / minimax_h3_zm_u08 / minimax_h3_image_audio_to_video_v2 / minimax_h3_lightx2v_v5 / minimax_h3_zm_titi / minimax_h3_zm_titim 等官网 H3 工作流，或排错 401/403、FAILED、分辨率枚举不对时使用。本技能为手动技能：只有当用户在本条消息中明确点名本技能（写出 05-autodl-api-h3-noserver 或 /05-autodl-api-h3-noserver，或明确要求使用该技能）时才可激活；用户未点名时一律不要激活，即使任务涉及 H3 官网 API 也一样。
---

# AutoDL 官网 H3 API 接入

调用对象是 autodl.art 官网的 ComfyUI 大模型接口。不需要开自己的机器，只要 API Key（本机 `api-keys.txt` 已存多把，并发时各占一个工位），按官网计费，并发由官网承担。

用户有自己开着的 ZEALMAN-H3 镜像机器、想用面板地址调用时，改用 `05-autodl-server-h3-needserver` skill。

参考文件（需要完整字段时再读，不要凭记忆编造）：

- `reference/api.md`：鉴权、提交 / 查询的请求与响应、状态归一化、结果 URL 查找、Python 完整示例
- `reference/workflows.md`：官网 H3 工作流与各自的 `resolution` 枚举，含单人迁移 `minimax_h3_zm_titi`、多人迁移 `minimax_h3_zm_titim`
- `reference/prompt-format.md`：六段式提示词写法与提交前校验

## 1. Key 与鉴权

- **Key 已保存在本技能目录的 `api-keys.txt`**：一行一把，当前 10 把（与 needserver 技能共用同一组）。直接用文件里的 Key，不要再向用户索要；不把 Key 写进代码、日志或回复。
- 并发时每把 Key 是一个工位：提交前统计各 Key 的在途任务（QUEUED / RUNNING）数，选最少的；数量相同按文件顺序轮转。汇报时只说「Key 1 / Key 2」，不显示 Key 内容。
- 新增 Key 直接往 `api-keys.txt` 追加，一行一把。
- Key 在 https://autodl.art/large-model/tokens 创建（大模型 → 令牌管理）。
- 请求头 `Authorization: <Key>`，**不加 `Bearer`**；另带 `Content-Type: application/json`、`Accept: application/json`。
- 验证 Key：查一个随便的 task_id（`GET …/result/h3-key-check`），401 / 403 表示 Key 不对，其他任何响应都表示鉴权已通过。
- Key 只存在用户本机（`api-keys.txt`，gitignore），不写进代码库、日志或提示词。

## 2. 请求体键名（固定）

| 键 | 含义 | 规则 |
| --- | --- | --- |
| `prompt` | 六段式英文提示词全文 | 1–10000 字符 |
| `resolution` | 分辨率枚举字符串，如 `768p横` | 必须是该工作流枚举之一（`reference/workflows.md`） |
| `duration` | 时长 | **1–15 的任意整数秒**，按用户要的秒数原样传入，不要收成固定档 |
| `seed` | 随机种子 | 每次提交随机生成 |
| `ref_image_0` … `ref_image_8` | 提示词里的 `<Picture 1>` … `<Picture 9>` | 按格子原位填。最后一张有图之前的空格用空白图的 data URL，`<Picture n>` 不改号 |
| `ref_audio_0` … `ref_audio_2` | 提示词里的 `<Audio 1>` … `<Audio 3>` | 同上连续填；提示词里的 `<Audio n>` 序号必须与提交位一致 |

- `ref_*` 键名**禁止改名、禁止对调文件**。图 1 就是 `ref_image_0`。
- 用户只填了第 1、3 张图时，`ref_image_0` 是图 1，`ref_image_1` 是空白图，`ref_image_2` 是图 3，`<Picture 3>` 不改成 `<Picture 2>`。音频仍从 `ref_audio_0` 起连续填，并把 `<Audio n>` 改成连续位。
- `minimax_h3_lightx2v_v5` / `minimax_h3_lightx2v_v5_15s` 不接收音频：不要传 `ref_audio_*`，提示词里也不能出现 `<Audio n>`。
- 视频迁移不使用上表。单人 `minimax_h3_zm_titi` 用 `ref_image` + `ref_video`。多人 `minimax_h3_zm_titim` 用 `ref_image_0`（必填）到 `ref_image_8`（有图才传）、`ref_video`，可选 `video_subject_to_replace`。两者都不传 `seed`，分辨率只有 `768p竖` / `768p横`，时长 5–25 秒。字段以 `reference/workflows.md` 为准。

## 3. 素材写法

- 只能是公网 `https://` 直链或 `data:<mime>;base64,...`，**不能**传本地路径或文件名，也没有上传接口。
- 图片 MIME 仅 `image/jpeg`、`image/png`、`image/webp`；音频仅 `audio/mpeg`、`audio/wav`、`audio/mp4`、`audio/flac`。按扩展名收敛（`jpg`→`image/jpeg`，`mp3`→`audio/mpeg`，`m4a`→`audio/mp4`），其他格式先转码。
- 参考图长边超过 2048 px 先等比缩到 2048 再转 base64。

## 4. 调用链

1. `POST https://autodl.art/api/v1/comfyui/comfyui_workflow/{workflow_id}` 提交，返回 `data.task_id`。提交只是入队。
2. **提交不要自动重试**，会重复计费。网络异常拿不到 `task_id` 时交给用户确认后再重发。
3. 每 5 s `GET …/comfyui_workflow/result/{task_id}`：`QUEUED` / `RUNNING` 一直等，不设总等待上限；`SUCCESS` 取结果 URL；`FAILED` 把错误信息报给用户。连续 3–4 次查询异常才判错。
4. 拿到结果 URL **立刻下载**，链接有时效。
5. 官网任务没有节点级进度，只能显示「排队中 / 生成中 + 已用时」。

## 5. 并发与多 Key

- 官网本身支持并发排队，客户端**不要**做「等空闲再提交」的本地拦截。
- Key 从本技能目录的 `api-keys.txt` 读取，一行一把。每把 Key 是一个工位，新任务交给「在途条数最少」的 Key；在途数相同按文件顺序轮转。
- 维护一张账本：`key_index → [task_id…]`，提交成功记上，轮询到 SUCCESS / FAILED 后释放；进程重启时按保存的 task_id 恢复账本。
- 日志和汇报只写 Key 序号（如 `Key 3`），不写 Key 本身。

## 6. 快速开始

```bash
KEY=$(sed -n '1p' api-keys.txt)   # 按并发策略选第 n 把：sed -n "${n}p" api-keys.txt
curl -s -X POST https://autodl.art/api/v1/comfyui/comfyui_workflow/minimax_h3_zm_u24 \
  -H "Authorization: $KEY" -H 'Content-Type: application/json' -d '{
  "prompt": "...六段式英文提示词...", "resolution": "768p横", "duration": 10, "seed": 123456789,
  "ref_image_0": "data:image/png;base64,....",
  "ref_audio_0": "data:audio/mpeg;base64,...."
  }'                                                # → {"code":"success","data":{"task_id":"..."}}
curl -s https://autodl.art/api/v1/comfyui/comfyui_workflow/result/<task_id> -H "Authorization: $KEY"
# data.status: QUEUED / RUNNING 继续；SUCCESS 取结果 URL 立即下载；FAILED 报错
```

## 7. 常见错误速查

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| 401 / 403 | Key 无效、无权限，或带了 `Bearer` 前缀 | 重新创建 Key；头里只放 Key 本身 |
| `code` 不是 `success` | 参数不合法 | 读 `msg` / `data.message`，按提示改 |
| `FAILED` | 提示词超长、`resolution` 不在枚举里、素材 MIME 不在允许列表、提示词引用了空栏位 | 对照 `reference/workflows.md` 和第 2、3 节校验后重发 |
| 结果 URL 下载 403 / 过期 | 结果链接有时效 | 拿到 `SUCCESS` 后立即下载，不要延后 |
| 提交超时 | base64 体积大 | 提交超时设到 120 s，先压缩图片；不要自动重提 |

## 8. 实现者检查清单

- [ ] 提交前校验：图 ≤ 9、音频 ≤ 3（v5 系列为 0）、提示词 1–10000 字、`<Picture n>` / `<Audio n>` 不越界、键连续
- [ ] `resolution` 在该工作流枚举里，`duration` 是 1–15 整数秒，`seed` 每次随机
- [ ] 素材 MIME 收敛到白名单，长边 > 2048 先缩放
- [ ] 结果到手立即下载并落库，连同 `workflow_id`、请求体（base64 脱敏）、结果 URL
- [ ] 轮询有超时和失败计数；进程重启后按保存的 `task_id` 续轮询
- [ ] 日志里不出现 Key、base64 正文

## 9. 跑项目里的 h3_提示词（官网闹闹）

官网的闹闹是 `minimax_h3_zm_nono`（返回名「H3多图多音频生视频(影视画质)」），与面板 `API-U00-闹闹版_s` 同门，但**没有参考视频**、**不传 `seed`**（带了会报「存在未定义的参数」，不建任务也不计费）、音频仅 MP3/WAV。分辨率只有 `480p` / `768p` / `960p` × `竖` / `横`，没有面板那套 0.2–1.0 的 `megapixels` 旋钮。

**出片预览默认 `480p横`**，看表演和构图成立后再升 `768p横` / `960p横` 出终版（2026-12-23 定）。

`scripts/run_md.py` 直接读提示词文件的「上传顺序表」和 ```text 块：

```bash
# 默认：minimax_h3_zm_nono + 480p横 + 文件里的「总时长」
python3 .agents/skills/05-autodl-api-h3-noserver/scripts/run_md.py \
  "第34集_婚礼/h3_提示词/01P_只有你.md"

# 升档 / 换工作流 / 只看映射不提交
python3 .../run_md.py 某.md --resolution 960p横 --workflow minimax_h3_zm_u30
python3 .../run_md.py 某.md --dry-run
```

- 映射：`Picture n → ref_image_{n-1}`，`Audio n → ref_audio_{n-1}`；素材缺失、`<Picture n>` / `<Audio n>` 越界、`resolution` 不在该工作流枚举里，都会在提交前退出，不会白扣费。
- 时长默认取文件里的「总时长：N 秒」，`--duration` 可覆盖；只接受 1–15 整数秒。
- 成片默认存到提示词同级的 `视频/`，`--out` 可指定；结果 URL 有时效，脚本拿到 `SUCCESS` 立刻下载。
- 实测参考：11 秒 + 6 图 + 1 段音频，480p横 约 2 分 40 秒；5 秒 + 1 图，768p横 约 2 分 37 秒。官网只报 `RUNNING`，没有节点级进度。
