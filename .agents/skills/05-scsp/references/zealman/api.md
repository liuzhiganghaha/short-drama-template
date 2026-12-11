# ZEALMAN-H3 镜像内 Zealman 面板 API

面板随 ZEALMAN-H3 镜像一起运行（不限云平台），在机器内监听 6008 端口，对外暴露一组 REST 接口和一条 WebSocket。所有路径都拼在 `BASE` 后面，`BASE` 是**这台机器 6008 端口对应的外网地址**（协议 + 主机 + 端口，由用户从云平台或面板复制，不要写死）。不要用 ComfyUI 的 6006 对应的地址，也不要改成 8188。请求 / 响应均为 JSON，不需要鉴权头。

## 1. 就绪探测

| 接口 | 返回 | 说明 |
| --- | --- | --- |
| `GET /api/health` | `{status:'ok', uptime}` | 面板是否在跑 |
| `GET /api/gpu/info` | `{hasGPU, name, gpus:[{name,...}]}` | `hasGPU=false` 表示无卡模式，不能生成 |
| `GET /api/comfy/status` | `{running, starting, state}` | `running=true` 才能提交；`state` 为 `ready` / `starting` / `process_not_found` |
| `POST /api/comfy/start` | — | 请求体 `{"useProxy":true,"proxyType":"network_turbo"}`（`network_turbo` 是 AutoDL 的学术加速；其他平台照面板 API 页给的请求体），然后每 3 s 轮询 `status` |
| `GET /api/comfy/queue-status` | `{busy, running_count, pending_count, prompt_ids}` | 远程队列负载，用于多机分配 |
| `GET /api/comfy/proxy/system_stats` | ComfyUI 原生 system_stats | 显存 / 内存占用 |

就绪判定：`health.status==='ok' && gpu.hasGPU && status.running`。

## 2. 上传素材

```
POST /api/comfy/upload/file     multipart/form-data
  file      二进制文件（兼容字段名 image / video / audio）
  overwrite true | false（建议 true）
→ { "name": "a.png", "subfolder": "", "type": "input" }
```

把返回的 `name` 填进对应的 `ref_image_i` / `ref_video_i` / `ref_audio_i`。文件只存在这台机器上，上传和提交必须打同一个端点。

也可以不上传，直接填：

- 公网 `http(s)://` 地址：`localhost`、内网和保留地址会被拒绝；
- `data:*;base64`：单次约 50 MB 以内，更大的文件必须走上传。

## 3. 工作流与键名

```
GET /api/workflow/list
→ { workflows: [ { id, name, mtime, run_count, last_prompt_id } ] }

GET /api/workflow/config/{workflow_id}
→ { success, workflow_template, api_config: { customLabels, enabledParams, formValues, mediaOrder, mediaOrderSource, apiNames } }
```

- `enabledParams`：`{"86:image": true, "120:value": true, ...}`，键是 `节点ID:字段名`。
- `apiNames`：`{"86:image": "ref_image_0", "120:value": "value", ...}`，把节点字段映射成对外键名。
- **一个工作流只有在 `apiNames` 存在时才接受 `ref_image_0` 这类键**；否则 `generate` 返回 400 `未知参数 ref_image_0`。
- 已开放的键 = `enabledParams[k]===true` 的 `apiNames[k]`。接入前先用这个接口核对目标工作流开放了哪些键。

### 修复「未知参数 ref_image_0」

原因是远程工作流 JSON 里没有 `apiNames`（面板只有在「API 生成」页打开过该工作流时才会写入）。两种修法：

1. 让用户在面板「API 生成」页打开该工作流一次，等 1 s 自动保存，再重试。
2. 程序化：读 `config`，按下面的命名规则补 `apiNames`，回写：

```
POST /api/workflow/save
{ "workflow_id": "<id>", "workflow_template": <原样>, "api_config": { ...原 api_config, "apiNames": {...} } }
→ { "success": true, "message": "Workflow saved successfully" }
```

命名规则（与面板一致）：

- `LoadImage` / `LoadAudio` 等文件节点 → `ref_image_{n}` / `ref_audio_{n}`，`n` 按该文件在**下游输入口**的顺序（`mediaOrder`）从 0 起编号，不是按节点 ID。
- 非文件字段：字段名里非字母数字替换为 `_`，去掉开头 `_`，为空则叫 `param`；`PrimitiveString` 的 `value` 叫 `prompt`；`seed` / `随机种子` / `random_seed` 叫 `seed`；重名加 `_2`、`_3`；形如 `image_N` 的名字加前缀 `param_`。
- 其余字段（`enabledParams`、`formValues`、`customLabels`、模板）原样保留。

### 旧的节点号键

`"104:image"` 这类「节点ID:字段名」键是之前的 API，当前仍支持，只留给已经在用的调用。它会按该节点真实槽位写入，不会按调用方以为的图序改派；那些数字不是图片序号。新接入一律用 `ref_*` / `prompt` 等无节点 ID 的键。

## 4. 提交任务

```
POST /api/workflow/generate
{
  "workflow_id": "API-U22-9图3音",
  "client_id": "my-app-001",            // 可选，用于 WebSocket 进度
  "input_values": {
    "ref_image_0": "a.png",             // 上传返回的 name / 公网 URL / data:base64
    "ref_audio_0": "v.mp3",
    "prompt": "...",
    "aspect_ratio": "16:9 (Widescreen)",
    "megapixels": 1.5,
    "seconds": 10                       // 时长：1–15 的任意整数秒，示例为 10
  }
}
→ 200 { "success": true, "prompt_id": "d1e7…", "client_id": "my-app-001", "number": 3, "resolved_inputs": { "ref_image_0": "86:image → a.png", ... } }
→ 400 { "success": false, "error": "未知参数 ref_image_0。请使用该工作流已固定的 ref_image_0、ref_audio_0 这类键，不要自造序号或节点 ID" }
→ 422 { "success": false, "error": "Prompt outputs failed validation … 节点86(LoadImage): Custom validation failed" }   // 文件名不存在
```

- `generate` 只是入队，立即返回；返回成功不代表生成成功。`prompt_id` 同时是面板任务账本的 id。
- 响应可能带回整张节点图，只保留 `success`、`prompt_id`、`resolved_inputs`。`resolved_inputs` 写明每个键实际落到哪张图，用来核对图序。
- 图序填错时接口通常仍返回成功，只是画面引用了另一张图，所以要靠 `resolved_inputs` 和提交前校验发现。
- 视频、音频没有文件时可以不写键，或值留空字符串；服务端改用 `zealman-blank-video.mp4`、`zealman-blank-audio.mp3`。图像按格子原位填写：最后一张有图之前的空格写 `zealman-blank-image.png`，`<Picture n>` 不改号，后面的图不往前挪。末尾空图像格可以不写键。不要保留面板示例里的占位 URL。这三份文件若被从 `input` 删掉，没写到的参考槽由面板按这三个固定文件名补上。自己调用上传接口时，返回的 `name` 是「原名_12位内容哈希.扩展名」，填进键里的必须是这个返回值。桌面端已内置这三份，每次提交前上传，中间空图像格写成返回的空白图文件名。云上没有占位图或已有同名文件时，任务仍使用这次返回的文件。
- 连续提交重模型前先清显存：`POST /api/comfy/proxy/free` 请求体 `{"unload_models":true,"free_memory":true}`。同一台机器上还有在途任务时跳过。

### 插帧与去字幕

同一接口，`workflow_id` 换成下面两个，`input_values` 只有一段视频和一个数字。不传 `prompt`、参考图、参考音频、画幅、分辨率、种子。

```
API-Z10-专业视频补帧
  { "ref_video_0": "clip.mp4", "value": 2 }          // value 只能是数字 2 或 2.5

API-M19去字幕
  { "ref_video_0": "clip.mp4", "force_rate": 24 }    // 1–240 的整数，默认 24
```

`ref_video_0` 同样可以是上传返回的 `name`、公网 URL 或 `data:*;base64`。去字幕建议源视频不超过 30 秒。字段说明见 `workflows.md`「只接收视频的工作流」。

## 5. 轮询结果

### 5.1 简化结果（首选）

```
GET /api/workflow/result?prompt_id={prompt_id}
→ { "success": true, "pending": true,  "prompt_id": "…", "results": [] }                 // 还在跑
→ { "success": true, "pending": false, "prompt_id": "…",
    "results": [ { "type": "video", "url": "/output/2026/zealman_00001.mp4", "filename": "zealman_00001.mp4" },
                 { "type": "image", "url": "/output/…png" }, { "type": "text", "text": "…" } ] }
→ { "success": false, "pending": false, "error": "…" }                                  // 执行出错
```

- 图片 / 视频 / 音频取 `url`，是相对路径，下载地址 = `BASE + url`；文字结果取 `text`。
- 每 1–3 s 轮询一次；`pending=false` 立即保存地址并下载，`prompt_id` 不能隔日再从这个接口查。
- 输出文件名会递增，每次都用当次结果里的地址，不要自己按规律拼文件名。
- 该接口不带进度；进度看 5.2 / 5.3 / 第 6 节。

### 5.2 任务账本（重启后也能查）

```
GET /api/tasks/{prompt_id}
→ { "success": true, "task": { "id", "status": "queued"|"running"|"done"|"failed"|…, "progress": 0-100,
     "prompt_id", "client_id", "created_at", "started_at", "finished_at", "error",
     "outputs": [ { "type", "url", "filename" } ], "snapshot": { "workflow_id", "node_total" } } }
POST /api/tasks/sync-comfy-queue      // 账本没 outputs 时先同步一次再查同一个 id
```

账本持久化在面板，ComfyUI 重启后 `workflow/result` 只会一直 pending，此时**以账本为准**：`status` 结束态且有 `outputs` 就当完成；`progress` 可直接显示为百分比；`status==='queued'` 显示「排队等待」。建议每轮轮询都顺带读账本更新进度，每 30 s 做一次 history → 队列 → 账本的三重核对，三处都查不到且超过 60 s 才判定丢失。

账本大约保留 30 天、最多约 2000 条已结束记录，成品文件在 `/output/` 下。账本只是兜底，结果仍要及时落到调用方自己的存储。

### 5.3 ComfyUI 原生接口（代理）

```
GET  /api/comfy/proxy/history?prompt_id=…   → { [prompt_id]: { status:{ completed, status_str, messages }, outputs:{ [node]: { images|gifs|videos|audio } } } }
GET  /api/comfy/proxy/queue                 → { queue_running:[[num, prompt_id, …]], queue_pending:[…] }
POST /api/comfy/proxy/interrupt             → { success: true }   // 中断当前正在执行的任务
```

- `status.status_str==='error'` 时在 `messages` 里找 `execution_error`，取 `node_type` / `exception_message`。
- `outputs` 里 `type==='output'` 的文件 → `/output/{subfolder}/{filename}`；其他类型 → `/api/comfy/view?filename=…&type=…&subfolder=…`。

## 6. WebSocket 实时进度（可选）

```
wss://<BASE 的主机:端口>/comfyui-ws?clientId=<client_id>
```

- `client_id` 要与 `generate` 里传的一致。一台机器一条连接即可，带 `data.prompt_id` 的消息按 prompt_id 分发给对应任务。
- 常见消息 `type`：`execution_start`、`executing`（`data.node`）、`progress`（`data.value/max`）、`progress_state`、`execution_cached`、`execution_success`、`execution_error`、`kj_preview_override`（实时预览帧，不带 prompt_id 时归当前正在执行的任务）。
- 连不上 WebSocket 不影响生成，退回轮询即可。

## 7. 多机分配

- 需要并发时再开多台机器。每台开机后拿到它当时自己的端点，放进端点列表（每台一行：端点 + 开关），每台独立探测就绪。
- 一台机器只用它自己的端点，不要把多台写成同一个地址。
- 新任务提交到「本地在途条数最少」的就绪机器；不要等空闲，远程会排队。上传、结果查询、任务账本、清显存都打回提交时那台机器的端点。
- 机器重新开机后端点可能会变：重新打开该机器的面板，用新端点替换旧端点，不要继续调用关机前抄下的地址。连接失败时先让用户核对这一点。

## 8. Python 最小示例

```python
import os, sys, time, requests

# 端点由用户从自己的面板复制后传入，不要写死在代码里
BASE = (sys.argv[1] if len(sys.argv) > 1 else os.environ["ZEALMAN_BASE"]).rstrip("/")

def ready():
    return requests.get(f"{BASE}/api/comfy/status", timeout=15).json().get("running") is True

def upload(path):
    with open(path, "rb") as f:
        r = requests.post(f"{BASE}/api/comfy/upload/file", files={"file": f}, data={"overwrite": "true"}, timeout=300)
    r.raise_for_status()
    return r.json()["name"]

def generate(workflow_id, input_values, client_id="my-app"):
    r = requests.post(f"{BASE}/api/workflow/generate", json={
        "workflow_id": workflow_id, "input_values": input_values, "client_id": client_id}, timeout=120)
    data = r.json()
    if not data.get("success"):
        raise RuntimeError(f"HTTP {r.status_code}: {data.get('error')}")
    # 响应可能带整张节点图，只留这三项
    return {k: data.get(k) for k in ("success", "prompt_id", "resolved_inputs")}

def collect(items):
    """文件取 BASE + url，文字取 text"""
    return [BASE + x["url"] if x.get("url") else x.get("text", "") for x in items]

def wait(prompt_id):
    while True:
        d = requests.get(f"{BASE}/api/workflow/result", params={"prompt_id": prompt_id}, timeout=30).json()
        if d.get("pending") is False:
            if d.get("success") and d.get("results"):
                return collect(d["results"])
            raise RuntimeError(d.get("error") or "执行失败")
        # ComfyUI 重启后上面会一直 pending，以任务账本为准
        t = requests.get(f"{BASE}/api/tasks/{prompt_id}", timeout=30).json().get("task") or {}
        if t.get("status") in ("done", "completed", "success"):
            if not t.get("outputs"):
                requests.post(f"{BASE}/api/tasks/sync-comfy-queue", timeout=30)
                t = requests.get(f"{BASE}/api/tasks/{prompt_id}", timeout=30).json().get("task") or {}
            if t.get("outputs"):
                return collect(t["outputs"])
        if t.get("status") in ("failed", "error"):
            raise RuntimeError(t.get("error") or "执行失败")
        time.sleep(2)

if __name__ == "__main__":
    assert ready(), "ComfyUI 未就绪"
    requests.post(f"{BASE}/api/comfy/proxy/free", json={"unload_models": True, "free_memory": True}, timeout=60)
    sub = generate("API-U22-9图3音", {
        "ref_image_0": upload("hero.png"),        # 图1 → <Picture 1>
        "ref_audio_0": upload("voice.mp3"),       # 音频1 → <Audio 1>；其余空栏位不写键
        "prompt": open("prompt.txt", encoding="utf-8").read(),
        "aspect_ratio": "16:9 (Widescreen)", "megapixels": 1.5, "seconds": 10,
    })
    print("resolved_inputs:", sub["resolved_inputs"])                    # 核对图序
    for item in wait(sub["prompt_id"]):
        if not item.startswith("http"):
            print("text:", item)
            continue
        name = item.rsplit("/", 1)[-1]                                    # 文件名会递增，用当次地址
        open(name, "wb").write(requests.get(item, timeout=600).content)  # 立即下载
        print("saved", name)
```
