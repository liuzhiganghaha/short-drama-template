# AutoDL 官网 ComfyUI API（autodl.art）

不需要开自己的机器，只要一个 API Key，按官网计费。接口文档 https://autodl.art/docs/comfyui_api/ ，模型页 https://autodl.art/large-model/comfyui ，Key 在 https://autodl.art/large-model/tokens 创建（大模型 → 令牌管理）。

## 1. 鉴权与通用约定

- `BASE = https://autodl.art`
- 本机 Key 存在技能目录的 `api-keys.txt`，一行一把；按「在途任务最少」选 Key，日志和汇报只记 Key 序号。
- 头：`Authorization: <Key>`（**不加 `Bearer`**）、`Content-Type: application/json`、`Accept: application/json`
- 所有响应形如 `{ "code": "success" | "...", "msg": "...", "data": {...} }`；`code` 不是 `success` 就按 `msg` / `data.message` 报错。
- 401 / 403 = Key 无效或无权限；其余 4xx/5xx 带正文一起抛出。
- 请求超时建议：提交 120 s（带 base64 体积大），查询 30 s。

### 验证 Key

没有专门的验证接口。用一个随便的 task_id 查结果：
`GET /api/v1/comfyui/comfyui_workflow/result/h3-key-check`。返回 401/403 → Key 不对；连不上 / 超时 → 网络问题；其他任何响应（404、业务错误）→ 鉴权已通过，Key 可用。

## 2. 提交任务

```
POST /api/v1/comfyui/comfyui_workflow/{workflow_id}
{
  "prompt": "...",                 // 1–10000 字符，六段式英文提示词
  "resolution": "768p横",          // 必须是该工作流枚举之一，见 workflows.md
  "duration": 10,                  // 1–15 的任意整数秒，示例为 10
  "seed": 123456789,               // 每次随机
  "ref_image_0": "data:image/png;base64,....",   // 按格子原位；中间空格用空白图，末尾空格不写键
  "ref_image_1": "<公网图片 URL>",               // 也可公网 URL
  "ref_audio_0": "data:audio/mpeg;base64,...."
}
→ { "code": "success", "data": { "task_id": "…" } }
```

- 文件只能是公网 URL 或 `data:<mime>;base64,…`，**不能**传本地路径或文件名。
- 图片 MIME 仅 `image/jpeg`、`image/png`、`image/webp`；音频仅 `audio/mpeg`、`audio/wav`、`audio/mp4`、`audio/flac`。按扩展名收敛：`jpg/jpeg→image/jpeg`，`png→image/png`，`webp→image/webp`，`mp3→audio/mpeg`，`wav→audio/wav`，`flac→audio/flac`，`mp4/m4a→audio/mp4`。其他格式（gif、bmp、ogg、aac…）先转码再传。
- 参考图长边 > 2048 px 先等比缩到 2048，再转 base64。
- **提交不要自动重试**（会重复计费）。网络异常拿不到 task_id 时交给用户确认。
- 键名、`<Picture n>` / `<Audio n>` 对应关系、连续填充规则见 SKILL.md「请求体键名」。

## 3. 查询结果

```
GET /api/v1/comfyui/comfyui_workflow/result/{task_id}
→ { "code": "success", "data": { "status": "QUEUED" | "RUNNING" | "SUCCESS" | "FAILED", "message": "...",
                                   "results": [ { "url": "<结果视频 URL>" } ] } }
```

- 每 5 s 轮询一次，排队和生成不设总等待上限；连续 3–4 次查询异常才判错。
- `status` 归一化（大写比较）：`QUEUED/PENDING/WAITING`→排队；`RUNNING/PROCESSING`→生成中；`SUCCESS/COMPLETED/SUCCEEDED`→成功；`FAILED/ERROR/CANCELLED`→失败。
- 成功时结果 URL 可能出现在 `data.video_url` / `result_url` / `output_url` / `file_url` / `url`，或嵌在 `results` / `result` / `outputs` / `output` / `files` / `data` 数组里，按这个顺序递归找第一个 `http(s)://` 字符串。
- **结果链接有时效，拿到立刻下载**。
- 官网任务没有节点级进度，只能展示「排队中 / 生成中 + 已用时」。

## 4. 多 Key

多个 Key 各自是一个并发工位，按在途条数最少分配；本地不限制提交条数。Key 只存用户本机配置，请求时直传官网。

## 5. Python 最小示例

```python
import base64, mimetypes, time, requests

BASE = "https://autodl.art"
KEY = "..."   # 用户自己的 Key，不要写进代码库
H = {"Authorization": KEY, "Content-Type": "application/json", "Accept": "application/json"}

IMAGE = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
AUDIO = {"mp3": "audio/mpeg", "wav": "audio/wav", "flac": "audio/flac", "mp4": "audio/mp4", "m4a": "audio/mp4"}

def data_url(path, kind):
    ext = path.rsplit(".", 1)[-1].lower()
    mime = (IMAGE if kind == "image" else AUDIO).get(ext)
    if not mime:
        raise ValueError(f"{path}: 官网不接受该格式")
    with open(path, "rb") as f:
        return f"data:{mime};base64,{base64.b64encode(f.read()).decode()}"

def submit(workflow_id, body):
    r = requests.post(f"{BASE}/api/v1/comfyui/comfyui_workflow/{workflow_id}", headers=H, json=body, timeout=120)
    if r.status_code in (401, 403):
        raise PermissionError("API Key 无效或无权限")
    r.raise_for_status()
    d = r.json()
    if str(d.get("code", "")).lower() != "success" or not d.get("data", {}).get("task_id"):
        raise RuntimeError(d.get("msg") or d.get("data", {}).get("message") or "提交失败")
    return d["data"]["task_id"]

def find_url(v):
    if isinstance(v, str):
        return v if v.startswith(("http://", "https://")) else ""
    if isinstance(v, list):
        return next((u for u in map(find_url, v) if u), "")
    if isinstance(v, dict):
        for k in ("video_url", "result_url", "output_url", "file_url", "url"):
            if isinstance(v.get(k), str) and v[k].startswith(("http://", "https://")):
                return v[k]
        for k in ("results", "result", "outputs", "output", "files", "data"):
            if k in v:
                u = find_url(v[k])
                if u:
                    return u
    return ""

def wait(task_id):
    fails = 0
    while True:
        try:
            r = requests.get(f"{BASE}/api/v1/comfyui/comfyui_workflow/result/{task_id}", headers=H, timeout=30)
            r.raise_for_status()
            data = r.json()["data"]
            fails = 0
        except Exception as e:
            fails += 1
            if fails >= 4:
                raise
            time.sleep(5)
            continue
        st = str(data.get("status", "")).upper()
        if st in ("SUCCESS", "COMPLETED", "SUCCEEDED"):
            return find_url(data)
        if st in ("FAILED", "ERROR", "CANCELLED", "CANCELED"):
            raise RuntimeError(data.get("message") or "官网任务失败")
        time.sleep(5)

if __name__ == "__main__":
    task = submit("minimax_h3_zm_u24", {
        "prompt": open("prompt.txt", encoding="utf-8").read().strip(),
        "resolution": "768p横", "duration": 10, "seed": 123456789,
        "ref_image_0": data_url("hero.png", "image"),
        "ref_audio_0": data_url("voice.mp3", "audio"),
    })
    url = wait(task)
    open("result.mp4", "wb").write(requests.get(url, timeout=600).content)   # 立即下载
    print("saved result.mp4")
```
