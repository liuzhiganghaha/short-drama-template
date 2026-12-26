#!/usr/bin/env python3
"""U06 工作流直连 ComfyUI 的调用脚本（只用标准库）。

用户指定的 U06 原始工作流 JSON（references/U06-workflow-api.json，与面板
/U06-minimax_h3_lightX2v多图参考生视频V5.json 一致）：素材经面板上传到 ComfyUI input，
改好节点值后经面板代理 POST /api/comfy/proxy/prompt 直接交给 ComfyUI，
再查 /api/comfy/proxy/history?max_items=64 拿结果。以上只适用于明确指定 --workflow u06。
默认 --workflow u00 为闹闹版，经面板提交，默认0.4MP。

用 --workflow 选其他工作流时（别名见 panel_workflows.py）改走面板接口：
POST /api/workflow/generate 提交，/api/workflow/result 和 /api/tasks/{id} 取结果。
其中 --workflow u0x（面板「群主无限版」页面）不是登记工作流，整张
references/U0X-workflow.json 模板提交，支持 --dial 调风格旋钮。

端点是动态参数：--endpoint https://xxx.seetacloud.com:8443，或环境变量 ZEALMAN_ENDPOINT。
多台机器并发：--endpoints a,b,c（每台机器用它自己开机后的当前端点）。

子命令：
  status     GET  /api/comfy/status
  free       POST /api/comfy/proxy/free
  upload     POST /api/comfy/upload/file，打印返回的 name
  submit     检查 running → 上传素材 → 提交，打印 prompt_id
  poll       轮询到完成并下载结果；面板工作流的任务加 --panel
  run        submit + poll 一条龙；--endpoints 时可一次跑多个任务
  workflows  列出可选工作流；加 --check 和当前机器核对键名
"""
import argparse
import base64
import hashlib
import json
import mimetypes
import random
import ipaddress
import os
import re
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import fcntl
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPSConnection, RemoteDisconnected, HTTPException

import panel_workflows as pw

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOW_JSON = os.path.join(SKILL_DIR, "references", "U06-workflow-api.json")
U0X_JSON = os.path.join(SKILL_DIR, "references", "U0X-workflow.json")
ENDPOINT_FILE = os.path.join(os.path.dirname(SKILL_DIR), "01-qiangjiqi", "autodl", "当前端点.json")  # 同一 skills 目录下 01-qiangjiqi 写入的运行中机器链接
# U06 原始工作流里的节点号
IMAGE_NODES = ["137", "139", "144", "151", "653", "654", "655", "656", "657"]  # → #136 ref_images.ref_image_0..8
AUDIO_NODES = [("719", "735"), ("720", "733"), ("721", "734")]  # (LoadAudio, 截 15 秒) → #136 ref_audios.ref_audio_0..2
VIDEO_NODES = ["638", "659", "660", "736", "737", "738", "739", "740", "741", "742", "743", "744"]  # 参考视频链，暂不用
H3_NODE, PROMPT_NODE, DURATION_NODE, OUTPUT_NODE = "136", "664", "132", "732"

# U0X 模板（面板前端「群主无限版」页面）的节点号
U0X_MEDIA, U0X_SCHEDULER, U0X_SAMPLER, U0X_DIALS = "138", "277", "287", "288"
U0X_STEPS = 8
U0X_SEED = 666

# U06 可选项：直接写进工作流 JSON 对应节点的参数，默认值同 JSON 原值（分辨率除外，默认 608x352）。
U06_OPTIONS = {
    "unet": {"node": "#620 主模型", "key": "unet_name",
             "default": "minimax_h3_ref2va_pruned_int8_convrot",
             "choices": ["minimax_h3_ref2va_bf16", "minimax_h3_ref2va_pruned_bf16",
                         "minimax_h3_ref2va_int8_convrot", "minimax_h3_ref2va_XUELUO_int8_convrot",
                         "minimax_h3_ref2va_pruned_int8_convrot", "minimax_h3_ref2va_pruned_fp8_scaled",
                         "minimax_h3_ref2va_pruned_nvfp4", "minimax_h3_ref2va_pruned_nvfp4_convrot_int8",
                         "minimax_h3_ref2va_pruned_w4a8_mixed", "minimax_h3_ref2va_nvfp4_full",
                         "minimax_h3_ref2va_nvfp4_mixed", "minimax_h3_hybrid_fl2va_ref2va_b25-49-int8"]},
    "clip": {"node": "#128 编码器", "key": "clip_name",
             "default": "qwen3vl_32b_minimax_h3_nvfp4_awq",
             "choices": ["qwen3vl_32b_minimax_h3_bf16", "qwen3vl_32b_minimax_h3_int8_convrot",
                         "qwen3vl_32b_minimax_h3_nvfp4_awq", "qwen3vl_32b_minimax_h3_int4_convrot",
                         "qwen3vl_32b_minimax_h3_ultra_uncensored_heretic_int8_convrot"]},
    "resolution": {"node": "#665 分辨率", "key": "megapixels", "default": "608x352",
                   # 面板标签 宽×高 - 百万像素
                   "choices": {"608x352": 0.2, "736x416": 0.3, "864x480": 0.4, "960x544": 0.5,
                               "1056x608": 0.6, "1152x640": 0.7, "1216x672": 0.8, "1280x736": 0.9,
                               "1344x768": 0.98, "1376x768": 1.0, "1504x832": 1.2, "1664x928": 1.5,
                               "1824x1024": 1.8, "1920x1088": 2.0}},
    "seed": {"node": "#142 种子", "key": "seed", "default": "random"},  # random 或一个整数（固定）
    "superres": {"node": "#668 超清 2×", "key": "resize_type.scale", "default": "off", "choices": ["on", "off"]},
}

# 档位组合：提交前只给用户"默认／中档／高档／逐项选"四个选项；档位里没写的项用 U06_OPTIONS 的默认值。
# 用 --preset 选档位；同时传了单项参数（如 --seed）时，单项参数覆盖档位。
U06_PRESETS = {
    "default": {},
    "mid": {"resolution": "1216x672", "superres": "on"},
    "high": {"resolution": "1344x768", "superres": "on"},
}

MAX_IMAGES = 9
MAX_AUDIOS = 3
DATA_URI_LIMIT = 50 * 1024 * 1024  # 约 50MB，超过就先上传
LEDGER_NAME = "u08_tasks.jsonl"
FILE_PREFIX = "comfyui-"  # 旧版及无标题下载


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def norm_endpoint(ep):
    ep = (ep or "").strip().rstrip("/")
    if not ep:
        sys.exit("缺少端点：用 --endpoint 传入，或设置环境变量 ZEALMAN_ENDPOINT")
    if not re.match(r"^https?://", ep):
        ep = "https://" + ep
    # 用户可能直接贴了 .../api/workflow/generate，只保留到端口
    p = urllib.parse.urlparse(ep)
    if p.port == 8188:
        sys.exit("端点不能用 8188 端口，请用面板给的当前端点（通常是 :8443）")
    return f"{p.scheme}://{p.netloc}"


def http(method, url, body=None, headers=None, timeout=120):
    data = None
    headers = dict(headers or {})
    if body is not None and not isinstance(body, bytes):
        data = json.dumps(body).encode()
        headers.setdefault("Content-Type", "application/json")
    elif isinstance(body, bytes):
        data = body
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{method} {url} → HTTP {e.code}: {e.read()[:500].decode(errors='replace')}")
    try:
        return json.loads(raw)
    except ValueError:
        return raw


# ---------- 绕过 VPN 直连 ----------
# 代理软件开 TUN（fake-ip）时，系统 DNS 把端点解析成 198.18.x.x，流量进隧道绕一圈，
# 上传只剩几十 KB/s（实测 2MB 要 30 秒，直连 0.8 秒）。对这类域名改用阿里 DoH 查真实 IP，
# socket 绑默认物理网卡（macOS 的 IP_BOUND_IF）直连，证书照常按域名校验；任何一步失败都退回原路。
DOH_IP = "223.5.5.5"
IP_BOUND_IF = 25  # macOS <netinet/in.h>
_direct = {"iface": None, "ips": {}}
_direct_lock = threading.Lock()


def default_iface():
    out = subprocess.run(["route", "-n", "get", "default"], capture_output=True, text=True, timeout=5).stdout
    m = re.search(r"interface:\s*(\S+)", out)
    return m.group(1) if m else None


def bound_socket(ip, port, timeout):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.settimeout(timeout)
        s.setsockopt(socket.IPPROTO_IP, IP_BOUND_IF, socket.if_nametoindex(_direct["iface"]))
        s.connect((ip, port))
    except OSError:
        s.close()
        raise
    return s


class DirectHTTPSConnection(HTTPSConnection):
    fixed_ip = None  # DoH 自己用：直接连这个 IP

    def connect(self):
        ip = self.fixed_ip or real_ip(self.host)
        if ip:
            timeout = self.timeout if isinstance(self.timeout, (int, float)) else None
            try:
                self.sock = self._context.wrap_socket(bound_socket(ip, self.port, timeout), server_hostname=self.host)
                return
            except OSError as e:
                if self.fixed_ip:
                    raise
                with _direct_lock:
                    _direct["ips"][self.host] = None
                log(f"  直连 {self.host} 失败（{e}），改走系统网络")
        super().connect()


class DohConnection(DirectHTTPSConnection):
    fixed_ip = DOH_IP


def real_ip(host):
    """系统 DNS 返回 fake-ip（198.18.0.0/15）时用 DoH 查真实 IP；公网算力端点走隧道时直接用系统解析值。结果按域名缓存。"""
    with _direct_lock:
        if host in _direct["ips"]:
            return _direct["ips"][host]
    ip = None
    try:
        address = socket.gethostbyname(host)
        a, b = map(int, address.split(".")[:2])
        if a == 198 and b in (18, 19):
            c = DohConnection(DOH_IP, 443, timeout=10)
            c.request("GET", f"/resolve?name={urllib.parse.quote(host)}&type=A")
            ans = json.loads(c.getresponse().read()).get("Answer", [])
            c.close()
            ip = next((x["data"] for x in reversed(ans) if x.get("type") == 1), None)
            log(f"  {host} 走 VPN（fake-ip），改为直连 {ip}（网卡 {_direct['iface']}）" if ip
                else f"  DoH 没查到 {host} 的真实 IP，走系统网络")
        elif (sys.platform == "darwin" and host.lower().endswith(".seetacloud.com")
              and _direct["iface"] and ipaddress.IPv4Address(address).is_global):
            route = subprocess.run(["route", "-n", "get", address], capture_output=True,
                                   text=True, timeout=5, check=True)
            if re.search(r"interface:\s*utun[0-9]+\b", route.stdout):
                ip = address
                log(f"  {host} 公网地址走隧道，尝试经 {_direct['iface']} 直连 {ip}")
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        log(f"  查 {host} 真实 IP 失败（{e}），走系统网络")
    with _direct_lock:
        _direct["ips"][host] = ip
    return ip


class DirectHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(DirectHTTPSConnection, req, context=self._context)


def enable_direct():
    """装上直连 opener（urlopen、urlretrieve 都走它）；拿不到物理网卡就不装。"""
    try:
        iface = default_iface()
    except (OSError, subprocess.SubprocessError):
        iface = None
    if not iface or iface.startswith("utun"):
        log("  没找到默认物理网卡，不启用直连")
        return
    _direct["iface"] = iface
    urllib.request.install_opener(urllib.request.build_opener(DirectHTTPSHandler))


# ---------- 基础接口 ----------

def status(ep):
    return http("GET", f"{ep}/api/comfy/status", timeout=30)


def free(ep, free_memory=True):
    """清显存：unload_models 卸模型；free_memory 清执行缓存（False 时保留缓存）。
    HTTP 200 只表示已记下清理标志，真正卸载在 ComfyUI 下一轮循环。"""
    return http("POST", f"{ep}/api/comfy/proxy/free",
                {"unload_models": True, "free_memory": free_memory}, timeout=120)


# 换工作流前清显存（用户 2026-11-07 选定）：本机记下每台机器上次提交的工作流，
# 这次换了（或没有这台机器的记录）就先清一次；同一工作流连续跑不清。
MACHINE_STATE = os.path.join(SKILL_DIR, "机器工作流记录.json")
_state_lock = threading.Lock()


def workflow_key(w, args):
    """同一个 key 表示用的是同一套模型。U06 直连换主模型或编码器也算换。"""
    if w:
        return w["id"]
    c = getattr(args, "u06_choices", None) or {}
    return f"U06直连|{c.get('unet', U06_OPTIONS['unet']['default'])}|{c.get('clip', U06_OPTIONS['clip']['default'])}"


def _read_state():
    try:
        with open(MACHINE_STATE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def free_if_switched(ep, key, args):
    """提交前调用：这台机器上次的工作流和这次不同就清显存。清失败只提示，不拦提交。"""
    if getattr(args, "no_auto_free", False):
        return
    with _state_lock:
        prev = _read_state().get(ep, {}).get("workflow")
    if prev == key:
        return
    why = f"上次是 {prev}，这次换成 {key}" if prev else f"没有这台机器的记录，这次是 {key}"
    log(f"  {why}，先清显存")
    try:
        free(ep)
    except Exception as ex:
        log(f"  注意：清显存失败（{ex}），照常提交")


def remember_workflow(ep, key):
    with _state_lock:
        st = _read_state()
        st[ep] = {"workflow": key, "time": time.strftime("%F %T")}
        tmp = MACHINE_STATE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False, indent=2)
        os.replace(tmp, MACHINE_STATE)


def upload(ep, path):
    boundary = uuid.uuid4().hex
    name = os.path.basename(path)
    ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
    with open(path, "rb") as f:
        content = f.read()
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\n"
            f"Content-Type: {ctype}\r\n\r\n").encode() + content + f"\r\n--{boundary}--\r\n".encode()
    start = time.monotonic()
    log(f"  开始上传 {name}（{len(content)/1e6:.2f} MB）")
    res = http("POST", f"{ep}/api/comfy/upload/file", body,
               {"Content-Type": f"multipart/form-data; boundary={boundary}"}, timeout=600)
    if not isinstance(res, dict) or not res.get("name"):
        raise RuntimeError(f"上传 {path} 没有返回 name：{res}")
    elapsed = max(time.monotonic() - start, 0.001)
    log(f"  上传完成 {name}，{elapsed:.1f} 秒，平均 {len(content)/1000/elapsed:.1f} KB/s")
    return res["name"]


def media_value(ep, src):
    """公网 URL / data URI / 已上传 name 原样用；本地文件 ≤50MB 转 data URI，否则先上传。"""
    if not src:
        return ""
    if re.match(r"^(https?://|data:)", src):
        host = urllib.parse.urlparse(src).hostname or ""
        if src.startswith("http") and re.match(
                r"^(localhost|127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|0\.|169\.254\.)", host):
            raise SystemExit(f"{src} 是本机/内网地址，服务端会拒绝；请改用本地文件路径或公网地址")
        return src
    if not os.path.exists(src):
        return src  # 当作已上传的 name
    size = os.path.getsize(src)
    if size * 4 / 3 > DATA_URI_LIMIT:
        log(f"  {src} 较大（{size/1e6:.1f}MB），先上传")
        return upload(ep, src)
    ctype = mimetypes.guess_type(src)[0] or "application/octet-stream"
    with open(src, "rb") as f:
        return f"data:{ctype};base64," + base64.b64encode(f.read()).decode()


# ---------- 提示词 md 解析（项目 h3_提示词/*.md 格式） ----------

def parse_prompt_md(md_path):
    text = open(md_path, encoding="utf-8").read()
    images, audios = {}, {}
    for line in text.splitlines():
        m = re.match(r"^\|\s*(Picture|Audio)\s+(\d+)\s*\|\s*`([^`]+)`", line)
        if m:
            (images if m.group(1) == "Picture" else audios)[int(m.group(2))] = m.group(3)
    sec = re.search(r"^##\s*提示词\s*$(.*?)(?=^##\s)", text + "\n## end", re.S | re.M)
    block = re.search(r"```(?:text)?\n(.*?)```", sec.group(1), re.S) if sec else None
    if not block:
        raise SystemExit(f"{md_path} 不是 H3 提示词格式（没有 ## 提示词 下的 ```text 代码块）；"
                         "旧格式/多段文件请把要跑的那段英文提示词存成 txt，用 --prompt-file + 按顺序 --image/--audio")
    prompt = block.group(1).strip()

    def ordered(d, kind):
        if not d:
            return []
        n = max(d)
        missing = [i for i in range(1, n + 1) if i not in d]
        if missing:
            raise SystemExit(f"{md_path}：{kind} 编号不连续，缺 {missing}")
        return [d[i] for i in range(1, n + 1)]

    return prompt, ordered(images, "Picture"), ordered(audios, "Audio")


def resolve_path(p, md_path):
    if re.match(r"^(https?://|data:)", p) or os.path.exists(p):
        return p
    # 相对路径：先按项目根（md 往上找含 AGENTS.md 的目录），再按 md 所在目录
    d = os.path.dirname(os.path.abspath(md_path))
    cands = [os.path.join(d, p)]
    while d != "/":
        if os.path.exists(os.path.join(d, "AGENTS.md")):
            cands.insert(0, os.path.join(d, p))
            break
        d = os.path.dirname(d)
    for c in cands:
        if os.path.exists(c):
            return c
    raise SystemExit(f"找不到素材文件：{p}")


# ---------- 组装 input_values ----------

def load_workflow(path):
    wf = json.load(open(path, encoding="utf-8"))
    return {k: v for k, v in wf.items() if not k.startswith("_")}


def check_media(prompt, images, audios, args):
    """素材数量、时长和提示词引用的公共校验；时长写回 args.duration。"""
    if len(images) > len(IMAGE_NODES):
        raise SystemExit(f"图片最多 {len(IMAGE_NODES)} 张，给了 {len(images)} 张")
    if len(audios) > len(AUDIO_NODES):
        raise SystemExit(f"音频最多 {len(AUDIO_NODES)} 段，给了 {len(audios)} 段")
    if args.duration is None:
        m = re.search(r"summary:\s*\n[^\n]*?(\d+(?:\.\d+)?)\s*(?:seconds|秒)", prompt, re.S | re.I)
        if not m:
            raise SystemExit("提示词 summary 里没有 \"N seconds\"，请用 --duration 指定时长")
        args.duration = float(m.group(1))
        log(f"  时长取自提示词 summary：{args.duration:g}s")
    # 提示词里不要引用空着的图/音频
    for tag, n, kind in (("Picture", len(images), "图"), ("Audio", len(audios), "音频")):
        used = {int(x) for x in re.findall(rf"<{tag}\s+(\d+)>", prompt)}
        over = sorted(i for i in used if i > n)
        if over:
            raise SystemExit(f"提示词引用了 <{tag} {over}>，但只提供了 {n} 个{kind}")


def build_workflow(ep, prompt, images, audios, args, dry=False):
    """把提示词、素材和 5 个选项写进 U06 原始工作流；没用到的图/音频/参考视频节点删掉。"""
    check_media(prompt, images, audios, args)

    wf = load_workflow(args.workflow_json)
    h3 = wf[H3_NODE]["inputs"]
    args.u06_sources = list(images) + list(audios)  # 面板补写时给素材标名字
    # 图N → 第 N 个 LoadImage（#136 ref_image_{N-1}）；空位连节点带输入一起删
    for i, nid in enumerate(IMAGE_NODES):
        if i < len(images):
            wf[nid]["inputs"]["image"] = comfy_name(ep, images[i], dry)
        else:
            wf.pop(nid)
            h3.pop(f"ref_images.ref_image_{i}", None)
    for i, (load, trim) in enumerate(AUDIO_NODES):
        if i < len(audios):
            wf[load]["inputs"]["audio"] = comfy_name(ep, audios[i], dry)
        else:
            wf.pop(load); wf.pop(trim)
            h3.pop(f"ref_audios.ref_audio_{i}", None)
    for nid in VIDEO_NODES:
        wf.pop(nid, None)
    for k in [k for k in h3 if k.startswith("ref_videos.")]:
        h3.pop(k)
    wf[PROMPT_NODE]["inputs"]["prompt"] = prompt
    wf[DURATION_NODE]["inputs"]["value"] = args.duration
    options = check_options(args)
    if args.u06_choices.get("superres") == "off" and "668" in wf:
        src_images = wf["668"]["inputs"].get("images")
        wf.pop("668", None)
        if src_images:
            for n in wf.values():
                for k, val in list(n["inputs"].items()):
                    if val == ["668", 0]:
                        n["inputs"][k] = src_images
    for nid, key, val in options:
        if nid in wf:
            wf[nid]["inputs"][key] = val
    # 删节点后不能留悬空连线
    for nid, n in wf.items():
        for k, v in n["inputs"].items():
            if isinstance(v, list) and len(v) == 2 and isinstance(v[0], str) and v[0] not in wf:
                raise SystemExit(f"节点 {nid}.{k} 连到了已删除的节点 {v[0]}")
    return wf


def comfy_name(ep, src, dry=False):
    """本地文件经面板上传到 ComfyUI input，返回文件名；已上传的 name 原样用。"""
    if re.match(r"^(https?://|data:)", src):
        raise SystemExit(f"直连 ComfyUI 只收本地文件或已上传的 name：{src[:80]}")
    if not os.path.exists(src):
        return src
    return f"<上传 {os.path.basename(src)}>" if dry else upload(ep, src)


def check_options(args):
    """5 个可选项 → (节点, 参数, 值)；未指定的用默认。"""
    names = ("unet", "clip", "resolution", "seed", "superres")
    preset = getattr(args, "preset", None) or "default"
    if preset not in U06_PRESETS:
        raise SystemExit(f"--preset 只能是：{'、'.join(U06_PRESETS)}")
    v = {n: (getattr(args, n, None) or U06_PRESETS[preset].get(n) or U06_OPTIONS[n]["default"]) for n in names}
    for n in ("unet", "clip", "resolution", "superres"):
        if v[n] not in U06_OPTIONS[n]["choices"]:
            raise SystemExit(f"--{n} 只能是：{'、'.join(U06_OPTIONS[n]['choices'])}")
    if v["seed"] == "random":
        v["seed"] = random.randint(0, 2 ** 50)
    elif not re.fullmatch(r"\d+", str(v["seed"])):
        raise SystemExit("--seed 只能是 random 或一个非负整数")
    args.u06_choices = {**v, "seed": int(v["seed"]), "preset": preset}  # 记进账本，方便复现
    return [
        ("620", "unet_name", f"minimax/{v['unet']}.safetensors"),
        ("128", "clip_name", f"{v['clip']}.safetensors"),
        ("665", "aspect_ratio", "16:9 (Widescreen)"),
        ("665", "megapixels", U06_OPTIONS["resolution"]["choices"][v["resolution"]]),
        ("142", "seed", int(v["seed"])),
        ("668", "resize_type.scale", 2 if v["superres"] == "on" else 1),
    ]


def collect_job(args):
    """从参数得到 (name, prompt, images, audios)。"""
    images, audios = list(args.image or []), list(args.audio or [])
    if args.md:
        prompt, md_imgs, md_auds = parse_prompt_md(args.md)
        if not images:
            images = [resolve_path(p, args.md) for p in md_imgs]
        if not audios:
            audios = [resolve_path(p, args.md) for p in md_auds]
        name = os.path.splitext(os.path.basename(args.md))[0]
        if not args.out:
            args.out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(args.md))), "视频")
    else:
        if not args.prompt_file:
            raise SystemExit("需要 --md 或 --prompt-file")
        prompt = open(args.prompt_file, encoding="utf-8").read().strip()
        name = os.path.splitext(os.path.basename(args.prompt_file))[0]
    args.out = args.out or "."
    if args.prompt_file and args.md:
        prompt = open(args.prompt_file, encoding="utf-8").read().strip()
    return (args.name or name), prompt, images, audios


# ---------- 提交 / 轮询 / 账本 ----------

def submit(ep, wf, args):
    st = status(ep)
    if not (isinstance(st, dict) and st.get("running") is True):
        raise RuntimeError(f"{ep} 的 ComfyUI 未运行（status={st}），不提交")
    res = http("POST", f"{ep}/api/comfy/proxy/prompt",
               {"prompt": wf, "client_id": uuid.uuid4().hex}, timeout=600)
    if not isinstance(res, dict):
        raise RuntimeError(f"prompt 返回非 JSON：{str(res)[:300]}")
    if res.get("error") or res.get("node_errors"):
        raise RuntimeError(f"ComfyUI 拒绝了工作流：{json.dumps({k: res.get(k) for k in ('error', 'node_errors')}, ensure_ascii=False)[:1500]}")
    if not res.get("prompt_id"):
        raise RuntimeError(f"prompt 未返回 prompt_id：{json.dumps(res, ensure_ascii=False)[:500]}")
    return res["prompt_id"]


def extract_outputs(ep, entry):
    files = []
    for nid, out in (entry.get("outputs") or {}).items():
        for kind in ("gifs", "videos", "images", "audio"):
            for f in out.get(kind) or []:
                if not isinstance(f, dict) or f.get("type") != "output" or not f.get("filename"):
                    continue
                q = urllib.parse.urlencode({"filename": f["filename"], "subfolder": f.get("subfolder", ""), "type": "output"})
                files.append(f"{ep}/api/comfy/proxy/view?{q}")
    return files


def poll(ep, pid, interval=60.0, timeout=3 * 3600):
    start = time.time()
    while True:
        # 面板代理不转发 /history/{id}，只转发 /history?max_items=N，从最近的记录里找
        res = http("GET", f"{ep}/api/comfy/proxy/history?max_items=64", timeout=60)
        entry = res.get(pid) if isinstance(res, dict) else None
        if entry:
            st = entry.get("status") or {}
            if st.get("status_str") == "error":
                msgs = [m for m in st.get("messages", []) if m and m[0] == "execution_error"]
                raise RuntimeError(f"{pid} 执行出错：{json.dumps(msgs, ensure_ascii=False)[:1500]}")
            if st.get("completed") or entry.get("outputs"):
                return extract_outputs(ep, entry)
        if time.time() - start > timeout:
            raise RuntimeError(f"{pid} 轮询超时")
        time.sleep(interval)


def tag_resolution(path):
    """下载完在文件名末尾加视频分辨率，如 xxx_1344x768.mp4；读不到分辨率（非 MP4/MOV）就不改。"""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return path
    found = []

    def walk(off, end):
        while off + 8 <= end and not found:
            size, typ = struct.unpack(">I4s", data[off:off + 8])
            hdr = 8
            if size == 1:
                size, hdr = struct.unpack(">Q", data[off + 8:off + 16])[0], 16
            if size == 0:
                size = end - off
            if size < hdr:
                return
            if typ in (b"moov", b"trak"):
                walk(off + hdr, off + size)
            elif typ == b"tkhd":
                w, h = struct.unpack(">II", data[off + size - 8:off + size])
                if w:
                    found.append((w >> 16, h >> 16))
            off += size

    walk(0, len(data))
    if not found:
        return path
    stem, ext = os.path.splitext(path)
    sep = "-" if compact_title(os.path.basename(stem)) else "_"
    tag = f"{sep}{found[0][0]}x{found[0][1]}"
    if stem.endswith(tag):
        return path
    new, k = stem + tag + ext, 2
    while os.path.exists(new):
        new = f"{stem}{tag}_{k}{ext}"
        k += 1
    os.rename(path, new)
    return new


def download(url, out_dir, prefix, as_name=None):
    """as_name：存成 <as_name>.<扩展名>（run 里用面板标题）；否则 <prefix>_<服务端文件名>。"""
    os.makedirs(out_dir, exist_ok=True)
    fname = os.path.basename(urllib.parse.urlparse(url).path) or "output"
    qs = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    if "filename" in qs:
        fname = qs["filename"][0]
    if as_name:
        dest = os.path.join(out_dir, as_name + os.path.splitext(fname)[1])
    else:
        dest = os.path.join(out_dir, f"{prefix}_{fname}" if prefix else fname)
    if not compact_title(as_name or "") and not os.path.basename(dest).startswith(FILE_PREFIX):
        dest = os.path.join(out_dir, FILE_PREFIX + os.path.basename(dest))
    base, ext = os.path.splitext(dest)
    k = 2
    while os.path.exists(dest):  # 不覆盖已有文件
        dest = f"{base}_{k}{ext}"
        k += 1
    fd, partial = tempfile.mkstemp(prefix=".download-", suffix=".part", dir=out_dir)
    os.close(fd)
    try:
        try:
            urllib.request.urlretrieve(url, partial)
        except urllib.error.HTTPError:
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            if not qs.get("filename") or qs.get("subfolder", [""])[0]:
                raise
            p = urllib.parse.urlparse(url)  # 面板也直接托管 /output/<文件名>
            urllib.request.urlretrieve(f"{p.scheme}://{p.netloc}/output/{urllib.parse.quote(qs['filename'][0])}", partial)
        if os.path.getsize(partial) == 0:
            raise OSError("下载结果为空，保留原任务信息以便补下载")
        while True:
            try:
                os.link(partial, dest)  # 完整后才发布，且不覆盖并发产生的同名文件
                break
            except FileExistsError:
                dest = f"{base}_{k}{ext}"
                k += 1
    finally:
        os.unlink(partial)
    return tag_resolution(dest)


def group_code(name):
    m = re.match(r"^(\d+[A-Za-z]+\d*)(?=_|\s|$)", name)
    return m[1].upper() if m and not re.search(r"-(插帧x[\d.]+|去字幕)$", name) else None


def compact_title(title):
    return re.match(r"^(?:第[\d-]+集 )?\d+[A-Z]+\d*-V\d+ U[A-Z0-9]+(?=$|[-_])", title)


def ledger_rows(out_dir):
    try:
        with open(os.path.join(out_dir, LEDGER_NAME), encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    yield json.loads(line)
    except FileNotFoundError:
        return


def next_version(out_dir, name):
    key = group_code(name) or name
    pids, top = set(), 0
    for r in ledger_rows(out_dir):
        old = r.get("name") or ""
        if (group_code(old) or old) == key and r.get("prompt_id"):
            pids.add(r["prompt_id"])
            top = max(top, int(r.get("version") or 0))
    return max(top, len(pids)) + 1


def panel_title(out_dir, name, version, tag="-U06"):
    m = re.match(r"(第[\d-]+集)", os.path.basename(os.path.dirname(os.path.abspath(out_dir))))
    episode = m[1] + " " if m else ""
    code = group_code(name)
    if code and tag:
        return f"{episode}{code}-V{version} {tag.lstrip('-')}"
    return f"{episode}{name}{tag}-v{version}"


def append_ledger(out_dir, rec, tag=None):
    """收到任务编号后，在同一把文件锁内分配版本并登记，避免并发重号。"""
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, LEDGER_NAME), "a", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        if tag is not None:
            version = next_version(out_dir, rec["name"])
            rec.update(version=version, title=panel_title(out_dir, rec["name"], version, tag))
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        f.flush()
    return rec.get("title")


def panel_annotate(ep, pid, title, prompt, args):
    """直连 ComfyUI 的任务在面板里只有素材和输出；PATCH /api/tasks/{id} 补上标题、提示词和参数，面板详情页才能看到。
    失败只提示，不影响生成。"""
    try:
        task = None
        for _ in range(3):
            res = http("GET", f"{ep}/api/tasks", timeout=60)
            task = next((t for t in (res.get("items") or []) if t.get("id") == pid), None)
            if task:
                break
            http("POST", f"{ep}/api/tasks/sync-comfy-queue", {}, timeout=60)
        if not task:
            log(f"  面板里没找到任务 {pid}，跳过补写")
            return
        names = [os.path.splitext(os.path.basename(p))[0] for p in getattr(args, "u06_sources", [])]
        inputs = task.get("inputs") or []
        for i, s in zip(inputs, names):
            i["subjectName"] = s
        c = args.u06_choices
        w, h = (int(x) for x in c["resolution"].split("x"))
        k = 2 if c["superres"] == "on" else 1
        snap = dict(task.get("snapshot") or {})
        snap.update({
            "promptPlain": prompt, "finalPrompt": prompt,
            "attachments": [{"id": f"att-{n + 1}", "kind": i.get("kind"), "file": None, "name": i.get("name"),
                             "previewUrl": i.get("previewUrl"), "subjectName": i.get("subjectName")}
                            for n, i in enumerate(inputs)],
            "selectedModelFile": f"{c['unet']}.safetensors", "selectedClipFile": f"{c['clip']}.safetensors",
            "duration": f"{args.duration:g}", "steps": "8", "aspectRatio": "16:9 (Widescreen)",
            "megapixels": str(U06_OPTIONS["resolution"]["choices"][c["resolution"]]),
            "resolutionKey": c["resolution"], "width": str(w), "height": str(h),
            "outputWidth": w * k, "outputHeight": h * k, "parsedDuration": args.duration, "parsedSteps": 8,
            "upscaleWanted": k == 2, "keepUpscale": k == 2,
            "seedMode": "fixed", "seedValue": str(c["seed"]), "seed": c["seed"],
            "loraKey": "v4_step600_ema_pruned", "loraStrength": 0.75,
        })
        http("PATCH", f"{ep}/api/tasks/{urllib.parse.quote(pid)}",
             {"title": title, "inputs": inputs, "snapshot": snap}, timeout=60)
        log(f"  面板任务已补写：{title}")
    except Exception as e:
        log(f"  面板任务补写失败（不影响生成）：{e}")


def run_one(ep, job, args):
    name, prompt, images, audios, out = job
    args = argparse.Namespace(**{**vars(args), "out": out})
    log(f"[{name}] U06 直连 ComfyUI → {ep}  图{len(images)} 音频{len(audios)}")
    wf = build_workflow(ep, prompt, images, audios, args)
    key = workflow_key(None, args)
    free_if_switched(ep, key, args)
    pid = submit(ep, wf, args)
    remember_workflow(ep, key)
    rec = {"name": name, "mode": "comfy-direct",
           "workflow_json": os.path.basename(args.workflow_json),
           "endpoint": ep, "prompt_id": pid, "submitted_at": time.strftime("%F %T"),
           "images": images, "audios": audios, "duration": args.duration,
           "options": getattr(args, "u06_choices", None)}
    title = append_ledger(args.out, rec, "-U06")
    log(f"[{name}] 已入队 prompt_id={pid}")
    panel_set_title(ep, pid, title)
    files = poll(ep, pid, args.interval)
    rec.update({"result_urls": files, "finished_at": time.strftime("%F %T")})
    append_ledger(args.out, rec)  # 先存地址再下载
    panel_annotate(ep, pid, title, prompt, args)
    saved = []
    if not args.no_download:
        for u in files:
            saved.append(download(u, args.out, name, as_name=title))
    rec["saved"] = saved
    append_ledger(args.out, rec)
    return rec


# ---------- 面板工作流（--workflow） ----------

class TaskFailed(Exception):
    """任务已确定失败，不再重试查询。"""


def panel_media(ep, src, dry=False):
    """公网 URL 原样用，本地文件上传后用返回的 name。"""
    if re.match(r"^https?://", src):
        return media_value(ep, src)
    if os.sep in src and not os.path.exists(src):
        raise SystemExit(f"找不到素材文件：{src}")
    return comfy_name(ep, src, dry)


def video_job(src, w, args):
    """插帧、去字幕的任务：name 取自源视频，去掉前缀、集号和分辨率，避免文件名重复。"""
    stem = os.path.splitext(os.path.basename(src))[0]
    stem = re.sub(r"^comfyui-(?:第[\d-]+集\s*)?", "", stem)
    stem = re.sub(r"^第[\d-]+集\s+(?=\d+[A-Z]+\d*-V\d+ U)", "", stem)
    stem = re.sub(r"[_-]\d+x\d+(_\d+)?$", r"\1", stem)
    out = args.out or os.path.dirname(os.path.abspath(src))
    return (args.name or f"{stem}-{pw.video_tag(w, args)}"), "", [], [], out, src


def verified_panel_image(ep, src):
    """复用当前面板已存在且文件名含 12 位内容哈希、字节数相符的输入图（仅 HEAD 核验，不下载原图）。"""
    if not (urllib.parse.urlsplit(ep).hostname or "").endswith(".seetacloud.com"):
        return None
    stem, ext = os.path.splitext(os.path.basename(src))
    if ext.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
        return None
    with open(src, "rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else hashlib.sha256(f.read()).hexdigest()
    name = f"{stem}_{digest[:12]}{ext}"
    url = ep.rstrip("/") + "/api/comfy/view?" + urllib.parse.urlencode({"filename": name, "type": "input"})
    size = os.path.getsize(src)
    try:
        req = urllib.request.Request(url, method="HEAD")
        with urllib.request.urlopen(req, timeout=12) as response:
            ctype = (response.headers.get("Content-Type") or "").lower()
            if response.status == 200 and response.headers.get("Content-Length") == str(size) and ctype.startswith("image/"):
                return name
    except (OSError, urllib.error.URLError, EOFError, HTTPException):
        pass
    return None


def panel_images(ep, images, dry=False, workers=4):
    """仅本地图片并发传输，按传入位置取回结果；生成请求不在重试范围内。"""
    if dry or not images or not all(os.path.isfile(src) for src in images):
        return [panel_media(ep, src, dry) for src in images]

    def transfer(item):
        i, src = item
        label = f"图片 {i}/{len(images)} {os.path.basename(src)}"
        log(f"  准备{label}")
        match = verified_panel_image(ep, src)
        if match:
            log(f"  {label} 远端原图校验一致，跳过上传")
            return match
        for attempt in range(2):
            try:
                return panel_media(ep, src)
            except (ConnectionError, TimeoutError, urllib.error.URLError) as exc:
                reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
                if not isinstance(reason, (RemoteDisconnected, ConnectionResetError, BrokenPipeError, TimeoutError)):
                    raise
                if attempt:
                    raise RuntimeError(f"{label} 上传重试失败：{exc}") from exc
                log(f"  {label} 传输中断（{exc}），仅重传该原图一次")
                time.sleep(1)

    start = time.monotonic()
    if _direct["iface"] and ep.startswith("https://"):
        real_ip(urllib.parse.urlsplit(ep).hostname)
    with ThreadPoolExecutor(max_workers=min(workers, len(images))) as pool:
        names = list(pool.map(transfer, enumerate(images, 1)))
    log(f"  {len(names)} 张图片传输完成，用时 {time.monotonic()-start:.1f} 秒")
    return names


def build_panel_inputs(ep, w, job, args, dry=False):
    """组装 /api/workflow/generate 的 input_values。"""
    name, prompt, images, audios, _, video = job
    if w["kind"] == "video":
        if not video:
            raise SystemExit(f"{w['id']} 需要 --video 或 --batch 传入视频")
        return {"ref_video_0": panel_media(ep, video, dry), **pw.settings(w, args)}

    if not prompt:
        raise SystemExit("提示词是空的")
    if len(prompt) > 10000:
        log(f"  提示词 {len(prompt)} 字符，超过面板建议的 10000")
    check_media(prompt, images, audios, args)
    values = {"prompt": prompt, **pw.settings(w, args)}
    for i, remote_name in enumerate(panel_images(ep, images, dry, getattr(args, "upload_workers", 4))):
        values[f"ref_image_{i}"] = remote_name
    for i, src in enumerate(audios):
        values[f"ref_audio_{i}"] = panel_media(ep, src, dry)
    if video:
        values["ref_video_0"] = panel_media(ep, video, dry)
    return values


def check_resolved(values, resolved):
    """提交后用 resolved_inputs 核对图序；对不上只提示，任务已经入队。
    部分工作流只回显键名（值等于键），这时没有文件名可比，只核对键是否都被接收。"""
    for key, val in values.items():
        if not key.startswith("ref_") or re.match(r"^https?://", str(val)):
            continue
        got = (resolved or {}).get(key)
        if got is None or (got != key and str(val) not in str(got)):
            log(f"  注意：{key} 提交的是 {val}，resolved_inputs 里是 {got}，请核对图序")


def submit_panel(ep, w, values):
    st = status(ep)
    if not (isinstance(st, dict) and st.get("running") is True):
        raise RuntimeError(f"{ep} 的 ComfyUI 未运行（status={st}），不提交")
    body = {"workflow_id": w["id"], "client_id": uuid.uuid4().hex, "input_values": values}
    try:
        res = http("POST", f"{ep}/api/workflow/generate", body, timeout=600)
    except RuntimeError as e:
        if "未知参数" in str(e):
            raise RuntimeError(f"{e}\n在面板「API 生成」页打开 {w['id']} 一次，等 1 秒自动保存后重试") from e
        raise
    if not isinstance(res, dict) or not res.get("success") or not res.get("prompt_id"):
        raise RuntimeError(f"提交失败：{json.dumps(res, ensure_ascii=False)[:500] if isinstance(res, dict) else str(res)[:300]}")
    check_resolved(values, res.get("resolved_inputs"))
    return {k: res.get(k) for k in ("prompt_id", "resolved_inputs")}


def panel_files(ep, items):
    """文件取 端点 + url；文字结果打到日志。"""
    files = []
    for item in items:
        if item.get("url"):
            files.append(ep + urllib.parse.quote(item["url"], safe="/:?=&%"))
        elif item.get("text"):
            log(f"  文字结果：{item['text'][:500]}")
    return files


def poll_panel(ep, pid, interval=60.0, timeout=3 * 3600):
    """查 /api/workflow/result；ComfyUI 重启后它会一直 pending，所以同时看任务账本。"""
    start, fails = time.time(), 0
    while True:
        try:
            d = http("GET", f"{ep}/api/workflow/result?prompt_id={urllib.parse.quote(pid)}", timeout=60)
            if isinstance(d, dict) and d.get("pending") is False:
                if d.get("success") and d.get("results"):
                    return panel_files(ep, d["results"])
                raise TaskFailed(f"{pid} 执行失败：{d.get('error') or d}")
            task_url = f"{ep}/api/tasks/{urllib.parse.quote(pid)}"
            t = http("GET", task_url, timeout=60)
            t = (t.get("task") or {}) if isinstance(t, dict) else {}
            state = t.get("status")
            if state in ("done", "completed", "success"):
                if not t.get("outputs"):
                    http("POST", f"{ep}/api/tasks/sync-comfy-queue", {}, timeout=60)
                    t = http("GET", task_url, timeout=60).get("task") or {}
                if t.get("outputs"):
                    return panel_files(ep, t["outputs"])
            elif state in ("failed", "error", "cancelled", "canceled", "interrupted"):
                raise TaskFailed(f"{pid} 执行失败：{t.get('error') or state}")
            fails = 0
            if state is not None:
                log(f"  {pid[:8]} {state} {t.get('progress', '')}")
        except (RuntimeError, OSError) as e:
            fails += 1
            if fails >= 4:
                raise RuntimeError(f"{pid} 连续 {fails} 次查询失败：{e}")
            log(f"  查询失败（第 {fails} 次）：{e}")
        if time.time() - start > timeout:
            raise RuntimeError(f"{pid} 轮询超时")
        time.sleep(interval)


def panel_set_title(ep, pid, title):
    try:
        http("PATCH", f"{ep}/api/tasks/{urllib.parse.quote(pid)}", {"title": title}, timeout=60)
    except Exception as e:
        log(f"  面板标题补写失败（不影响生成）：{e}")


def run_panel(ep, w, job, args):
    name, prompt, images, audios, out, video = job
    args = argparse.Namespace(**{**vars(args), "out": out})
    log(f"[{name}] {w['id']} → {ep}  图{len(images)} 音频{len(audios)} 视频{1 if video else 0}")
    values = build_panel_inputs(ep, w, job, args)
    free_if_switched(ep, w["id"], args)
    log(f"[{name}] 素材就绪，准备提交，等待远端返回任务编号")
    sub_res = submit_panel(ep, w, values)
    remember_workflow(ep, w["id"])
    pid = sub_res["prompt_id"]
    rec = {"name": name, "mode": "panel-api", "workflow_id": w["id"],
           "endpoint": ep, "prompt_id": pid, "submitted_at": time.strftime("%F %T"),
           "images": images, "audios": audios, "video": video, "duration": args.duration,
           "input_values": {k: v for k, v in values.items() if k != "prompt"},
           "resolved_inputs": sub_res["resolved_inputs"]}
    title = append_ledger(out, rec, w["tag"])
    log(f"[{name}] 已入队 prompt_id={pid}")
    panel_set_title(ep, pid, title)
    files = poll_panel(ep, pid, args.interval)
    rec.update({"result_urls": files, "finished_at": time.strftime("%F %T")})
    append_ledger(out, rec)  # 先存地址再下载
    saved = []
    if not args.no_download:
        for u in files:
            saved.append(download(u, out, name, as_name=title))
    rec["saved"] = saved
    append_ledger(out, rec)
    return rec


def check_panel(ep):
    """对照当前机器核对登记表：工作流是否存在、键是否开放。只读。"""
    report = {}
    for alias, w in pw.PANEL_WORKFLOWS.items():
        if w["kind"] == "template":
            report[alias] = check_u0x(ep)
            continue
        try:
            cfg = http("GET", f"{ep}/api/workflow/config/{urllib.parse.quote(w['id'])}", timeout=60)
            api = cfg.get("api_config") or {}
            names, enabled = api.get("apiNames") or {}, api.get("enabledParams") or {}
            opened = {v for k, v in names.items() if enabled.get(k) is True}
            missing = [k for k in pw.expected_keys(w) if k not in opened]
            report[alias] = {"workflow_id": w["id"], "ok": not missing, "缺少的键": missing}
        except Exception as e:
            report[alias] = {"workflow_id": w["id"], "ok": False, "错误": str(e)[:200]}
    return report


# ---------- U0X 模板工作流（--workflow u0x） ----------
# U0X 不在 /api/workflow/list 的登记簿里，是前端独立页面：加载 /API-U0X-K.json，
# 改好后整张 workflow_template POST 给 /api/workflow/generate，再查 /api/workflow/result。

def check_u0x(ep):
    """核对面板还能不能拿到 U0X 模板、节点是否保留脚本用到的键。只读。
    #138 里没提供的素材键本来就不在模板里，素材容量看 #141 的输入槽。"""
    try:
        wf = http("GET", f"{ep}/API-U0X-K.json", timeout=60)
        if not isinstance(wf, dict):
            raise RuntimeError(f"返回不是 JSON：{str(wf)[:120]}")
        n = (wf.get(U0X_MEDIA) or {}).get("inputs") or {}
        missing = [k for k in ("prompt", "seconds", "aspect_ratio", "megapixels") if k not in n]
        h3 = (wf.get("141") or {}).get("inputs") or {}
        slots = [f"ref_images.ref_image_{i}" for i in range(9)] + \
                [f"ref_audios.ref_audio_{i}" for i in range(3)] + ["ref_videos.ref_video_0"]
        missing += [k for k in slots if k not in h3]
        return {"workflow_id": "U0X-API", "ok": not missing, "缺少的键": missing}
    except Exception as e:
        return {"workflow_id": "U0X-API", "ok": False, "错误": str(e)[:200]}


def u0x_dials(wf):
    return json.loads(wf[U0X_DIALS]["inputs"]["rack"])


def build_u0x_workflow(ep, w, prompt, images, audios, video, args, dry=False):
    """把提示词、素材、时长、像素、种子和旋钮写进 U0X 模板；没用的 ref_* 键整条删掉。"""
    check_media(prompt, images, audios, args)
    d = args.duration
    if float(d) != int(d) or not 1 <= d <= w["max_duration"]:
        raise SystemExit(f"{w['id']} 的时长只能是 1–{w['max_duration']} 的整数秒，当前是 {d:g}；请用 --duration 指定")
    if d > 15:
        log(f"  注意：U0X 时长 {d:g}s 超过 15s，面板提示失败概率高（不拦提交）")

    wf = load_workflow(os.path.join(SKILL_DIR, "references", w["template"]))
    n = wf[U0X_MEDIA]["inputs"]
    n["prompt"] = prompt
    n["seconds"] = pw.num(d)
    n["aspect_ratio"] = pw._aspect(args)
    n["megapixels"] = pw._choice(
        args.megapixels if args.megapixels is not None else w["mp_default"], w["mp"], "--megapixels")

    args.u06_sources = list(images) + list(audios)  # 面板补写时给素材标名字
    for k in [k for k in n if k.startswith("ref_")]:
        n.pop(k)
    for i, src in enumerate(images):
        n[f"ref_image_{i}"] = comfy_name(ep, src, dry)
    for i, src in enumerate(audios):
        n[f"ref_audio_{i}"] = comfy_name(ep, src, dry)
    if video:
        n["ref_video_0"] = comfy_name(ep, video, dry)

    seed = getattr(args, "seed", None)
    if seed is None:
        seed = U0X_SEED
    elif str(seed) == "random":
        seed = random.randint(0, 2 ** 50)
    elif not re.fullmatch(r"\d+", str(seed)):
        raise SystemExit("--seed 只能是 random 或一个非负整数")
    wf[U0X_SAMPLER]["inputs"]["seed"] = int(seed)
    wf[U0X_SCHEDULER]["inputs"]["steps"] = U0X_STEPS

    rack = u0x_dials(wf)
    by_name = {r["dial"]: r for r in rack}
    chosen = {}
    style = getattr(args, "style", None)
    args.u0x_style = pw.u0x_style(style) if style else None
    if args.u0x_style:
        for name, strength in pw.U0X_STYLES[args.u0x_style].items():
            by_name[name]["on"] = True
            by_name[name]["strength"] = pw.num(strength)
            chosen[name] = pw.num(strength)
    for spec in getattr(args, "dial", None) or []:
        name, sep, val = spec.partition("=")
        name = name.strip()
        if not sep:
            raise SystemExit("--dial 要写成 名称=数值，例如 --dial h3_motion=1")
        if name not in by_name:
            raise SystemExit(f"没有旋钮 {name}；可选：{'、'.join(by_name)}")
        try:
            strength = float(val)
        except ValueError:
            raise SystemExit(f"--dial {name} 的数值不是数字：{val}")
        by_name[name]["on"] = True
        by_name[name]["strength"] = pw.num(strength)
        chosen[name] = pw.num(strength)
    wf[U0X_DIALS]["inputs"]["rack"] = json.dumps(rack, ensure_ascii=False)

    args.u0x_options = {"duration": int(d), "aspect": n["aspect_ratio"], "megapixels": n["megapixels"],
                        "seed": int(seed), "steps": U0X_STEPS, "style": args.u0x_style, "dials": chosen}
    return wf


def bypass_node(wf, node_id, via="model"):
    """删掉一个无输出分支也能活的节点：把消费方接到它 via 输入的上游，再删节点。

    U0X 的 #288 ZealmanH3Dials 只包了一层 model，老机器没装这个节点时，
    把 #290 的 model 直接接回 #286，就能按无旋钮的方式跑完整条工作流。
    """
    node = wf.get(str(node_id))
    if not node:
        return False
    repl = (node.get("inputs") or {}).get(via)
    if not (isinstance(repl, list) and len(repl) == 2 and str(repl[0]) in wf):
        return False
    for other in wf.values():
        for name, val in list((other.get("inputs") or {}).items()):
            if isinstance(val, list) and len(val) == 2 and str(val[0]) == str(node_id) and val[1] == 0:
                other["inputs"][name] = list(repl)
    del wf[str(node_id)]
    return True


def submit_template(ep, wf):
    """U0X：整张模板提交，和面板「快速生成」同一个接口。"""
    st = status(ep)
    if not (isinstance(st, dict) and st.get("running") is True):
        raise RuntimeError(f"{ep} 的 ComfyUI 未运行（status={st}），不提交")
    # 和面板 U0X 页面的「快速生成」一致：source=quick 才会整张模板转成 API prompt；
    # source=skill 是登记工作流（workflow_id + input_values）的通道，会按节点标题找注册表。
    body = {"source": "quick", "client_id": uuid.uuid4().hex, "workflow_template": wf}
    skipped = False
    try:
        res = http("POST", f"{ep}/api/workflow/generate", body, timeout=600)
    except RuntimeError as e:
        if "ZealmanH3Dials" not in str(e) and "Zealman H3 Dials" not in str(e):
            raise
        if not bypass_node(wf, U0X_DIALS):
            raise
        log("  本机 ComfyUI 没装 ZealmanH3Dials，跳过旋钮节点后重提（dials 不生效，其余照旧）")
        skipped = True
        res = http("POST", f"{ep}/api/workflow/generate", body, timeout=600)
    if not isinstance(res, dict) or not res.get("success") or not res.get("prompt_id"):
        raise RuntimeError(f"提交失败：{json.dumps(res, ensure_ascii=False)[:500] if isinstance(res, dict) else str(res)[:300]}")
    return {**{k: res.get(k) for k in ("prompt_id", "number", "resolved_inputs")}, "dials_skipped": skipped}


def run_template(ep, w, job, args):
    name, prompt, images, audios, out, video = job
    args = argparse.Namespace(**{**vars(args), "out": out})
    log(f"[{name}] {w['id']} 模板提交 → {ep}  图{len(images)} 音频{len(audios)} 视频{1 if video else 0}")
    wf = build_u0x_workflow(ep, w, prompt, images, audios, video, args)
    free_if_switched(ep, w["id"], args)
    sub_res = submit_template(ep, wf)
    remember_workflow(ep, w["id"])
    if sub_res.get("dials_skipped") and getattr(args, "u0x_options", None):
        args.u0x_options["dials_skipped"] = True
    pid = sub_res["prompt_id"]
    rec = {"name": name, "mode": "panel-template",
           "workflow_id": w["id"], "template": w["template"], "endpoint": ep, "prompt_id": pid,
           "submitted_at": time.strftime("%F %T"), "images": images, "audios": audios, "video": video,
           "duration": args.duration, "options": getattr(args, "u0x_options", None)}
    title = append_ledger(out, rec, w["tag"])
    log(f"[{name}] 已入队 prompt_id={pid}")
    panel_set_title(ep, pid, title)
    files = poll_panel(ep, pid, args.interval)
    rec.update({"result_urls": files, "finished_at": time.strftime("%F %T")})
    append_ledger(out, rec)  # 先存地址再下载
    saved = []
    if not args.no_download:
        for u in files:
            saved.append(download(u, out, name, as_name=title))
    rec["saved"] = saved
    append_ledger(out, rec)
    return rec


# ---------- CLI ----------

def endpoints_from_file():
    """读取 01-qiangjiqi 写入的端点文件，返回所有账号运行中机器的链接。"""
    try:
        data = json.load(open(ENDPOINT_FILE, encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    urls = [e["6008端口访问链接"] for entries in data.values() for e in entries if e.get("6008端口访问链接")]
    if urls:
        log(f"  端点取自 {ENDPOINT_FILE}：{'、'.join(urls)}")
    return ",".join(urls)


def endpoints_from(args):
    raw = args.endpoints or args.endpoint or os.environ.get("ZEALMAN_ENDPOINT", "") or endpoints_from_file()
    eps = [norm_endpoint(e) for e in raw.split(",") if e.strip()]
    if not eps:
        sys.exit("缺少端点：先运行 /01-qiangjiqi 抢机器，或用 --endpoint 传入")
    if len(set(eps)) != len(eps):
        sys.exit("端点列表里有重复地址：一台机器只用它自己的端点")
    return eps


def add_gen_args(p):
    p.add_argument("--upload-workers", type=int, choices=range(1, 5), default=4, help="面板图片上传并发数，1 为顺序上传")
    p.add_argument("--md", help="项目 h3_提示词/*.md：自动读 ## 提示词 代码块和上传顺序表")
    p.add_argument("--prompt-file", help="纯文本六段式提示词文件（或覆盖 md 里的提示词）")
    p.add_argument("--image", action="append", help="按 图1、图2… 顺序重复传入；本地路径或已上传到 ComfyUI input 的 name")
    p.add_argument("--audio", action="append", help="按 音频1、音频2… 顺序重复传入")
    p.add_argument("--duration", type=float, help="时长秒数 → value；不传时从提示词 summary 的 \"N seconds\" 读取")
    p.add_argument("--workflow-json", default=WORKFLOW_JSON, help="U06 原始工作流 JSON（默认技能 references/U06-workflow-api.json）")
    p.add_argument("--preset", help="档位：default（默认，608x352 不超清）、mid（中档，1216x672＋超清）、high（高档，1344x768＋超清）")
    p.add_argument("--unet", help="#620 主模型（默认 minimax_h3_ref2va_pruned_int8_convrot）")
    p.add_argument("--clip", help="#128 编码器（默认 qwen3vl_32b_minimax_h3_nvfp4_awq）")
    p.add_argument("--resolution", help="#665 分辨率，如 608x352（默认）、1920x1088")
    p.add_argument("--seed", help="#142 种子，random（默认）或固定整数")
    p.add_argument("--superres", help="#668 超清 2×，on 或 off（默认）")
    p.add_argument("--workflow", default="u00", help="工作流：默认u00（闹闹版，0.4MP）；u06需明确指定，其他别名见workflows")
    p.add_argument("--aspect", help="面板工作流的宽高比，如 16:9、9:16（默认 16:9）")
    p.add_argument("--megapixels", type=float, help="面板工作流的分辨率档；U08 是第一段")
    p.add_argument("--megapixels2", type=float, help="U08 第二段分辨率")
    p.add_argument("--video", help="参考视频（U00）或源视频（插帧、去字幕）")
    p.add_argument("--multiplier", type=float, help="插帧倍率：2 或 2.5（默认 2）")
    p.add_argument("--force-rate", type=int, help="去字幕输出帧率：1–240（默认 24）")
    p.add_argument("--dial", action="append",
                   help="U0X 风格旋钮：名称=数值，可重复，如 --dial h3_motion=1；名称见 references/U0X-节点说明.md")
    p.add_argument("--style",
                   help="U0X 风格预设：none/对白/日常/情绪/打斗/奇幻/风暴/恐惧/反派/回忆/水墨/迷幻；"
                        "也认动作、法术、对话等说法。显式 --dial 会覆盖同名旋钮")
    p.add_argument("--name", help="结果文件名前缀（默认取提示词文件名）")
    p.add_argument("--out", help="结果保存目录（调用方自己的结果位置）；给了 --md 时默认是该集的 视频/，否则当前目录")
    p.add_argument("--interval", type=float, default=60.0, help="轮询间隔秒（默认 60，即每 1 分钟检查一次）")
    p.add_argument("--no-download", action="store_true", help="只记录结果地址，不下载")
    p.add_argument("--dry-run", action="store_true", help="只打印改过的节点值，不上传、不提交")
    p.add_argument("--no-auto-free", action="store_true",
                   help="换工作流时也不自动清显存（默认：这台机器上次的工作流和这次不同就先清一次）")


def main():
    ap = argparse.ArgumentParser(description="U06 原始工作流直连 ComfyUI 客户端")
    ap.add_argument("--endpoint", help="当前机器端点，如 https://uu519552-xxx.bjb2.seetacloud.com:8443")
    ap.add_argument("--endpoints", help="多台机器端点，逗号分隔，用于并发")
    ap.add_argument("--no-direct", action="store_true", help="全部走系统网络，关闭虚拟地址解析优化和物理网卡直连")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    fr = sub.add_parser("free")
    fr.add_argument("--keep-cache", action="store_true", help="只卸模型、保留执行缓存（free_memory=false）")
    up = sub.add_parser("upload"); up.add_argument("file")
    for c in ("submit", "run"):
        add_gen_args(sub.add_parser(c))
    sub.choices["run"].add_argument("--batch", nargs="+",
                                    help="多个 md 文件（插帧、去字幕时是多个视频），按端点列表轮流分配并发执行（共用其余参数）")
    pp = sub.add_parser("poll"); pp.add_argument("prompt_id")
    pp.add_argument("--out", default="."); pp.add_argument("--name", default="")
    pp.add_argument("--interval", type=float, default=60.0)
    pp.add_argument("--no-download", action="store_true")
    pp.add_argument("--panel", action="store_true", help="这是面板工作流的任务")
    wl = sub.add_parser("workflows")
    wl.add_argument("--check", action="store_true", help="和当前机器核对工作流与键名（只读）")
    args = ap.parse_args()

    if args.cmd == "workflows" and not args.check:
        print(json.dumps(pw.describe(), ensure_ascii=False, indent=2))
        return

    dry = getattr(args, "dry_run", False)
    if not args.no_direct and not dry:
        enable_direct()
    eps = endpoints_from(args) if not dry else [norm_endpoint(
        (args.endpoints or args.endpoint or os.environ.get("ZEALMAN_ENDPOINT") or "https://dry-run").split(",")[0])]
    ep = eps[0]
    pj = lambda o: print(json.dumps(o, ensure_ascii=False, indent=2))

    if args.cmd == "status":
        pj({e: status(e) for e in eps})
    elif args.cmd == "free":
        pj({e: free(e, free_memory=not args.keep_cache) for e in eps})
    elif args.cmd == "upload":
        print(upload(ep, args.file))
    elif args.cmd == "workflows":
        pj({e: check_panel(e) for e in eps})
    elif args.cmd == "poll":
        files = (poll_panel if args.panel else poll)(ep, args.prompt_id, args.interval)
        title = next((r["title"] for r in ledger_rows(args.out)
                      if r.get("prompt_id") == args.prompt_id and r.get("title")), None)
        saved = [] if args.no_download else [download(u, args.out, args.name, as_name=title) for u in files]
        pj({"prompt_id": args.prompt_id, "result_urls": files, "saved": saved})
    elif args.cmd in ("submit", "run"):
        w = pw.find_workflow(args.workflow)
        pw.check_flags(w, args)
        tmpl = bool(w and w["kind"] == "template")
        batch = getattr(args, "batch", None)
        if w and w["kind"] == "video":
            srcs = batch or ([args.video] if args.video else [])
            if not srcs:
                raise SystemExit(f"{w['id']} 需要 --video 或 --batch 传入视频")
            if len(srcs) > 1:
                args.name = None
            jobs = [video_job(s, w, args) for s in srcs]
        elif batch:
            if args.video:
                raise SystemExit("--batch 不能和 --video 同时用：参考视频只能配一组提示词")
            jobs = []
            out0 = args.out
            for md in batch:
                args.md, args.name, args.out = md, None, out0
                jobs.append(collect_job(args) + (args.out, None))
        else:
            jobs = [collect_job(args) + (args.out, args.video)]
        if dry:
            for j in jobs:
                a = argparse.Namespace(**vars(args))
                if tmpl:
                    a.out = j[4]
                    wf = build_u0x_workflow(ep, w, j[1], j[2], j[3], j[5], a, dry=True)
                    n = wf[U0X_MEDIA]["inputs"]
                    show = {k: (v[:80] + "…" if isinstance(v, str) and len(v) > 80 else v)
                            for k, v in n.items() if not isinstance(v, list) or k.startswith("ref_")}
                    pj({"name": j[0], "out": j[4], "workflow_id": w["id"], "template": w["template"],
                        "title": panel_title(j[4], j[0], next_version(j[4], j[0]), w["tag"]),
                        "nodes": len(wf), "inputs": show,
                        "seed": wf[U0X_SAMPLER]["inputs"]["seed"],
                        "steps": wf[U0X_SCHEDULER]["inputs"]["steps"],
                        "style": getattr(a, "u0x_style", None),
                        "dials": {r["dial"]: r["strength"] for r in u0x_dials(wf) if r.get("on")}})
                    continue
                if w:
                    a.out = j[4]
                    values = build_panel_inputs(ep, w, j, a, dry=True)
                    show = {k: (v[:80] + "…" if isinstance(v, str) and len(v) > 80 else v) for k, v in values.items()}
                    pj({"name": j[0], "out": j[4], "title": panel_title(j[4], j[0], next_version(j[4], j[0]), w["tag"]),
                        "workflow_id": w["id"], "input_values": show})
                    continue
                wf = build_workflow(ep, j[1], j[2], j[3], a, dry=True)
                show = {nid: {k: (v[:80] + "…" if isinstance(v, str) and len(v) > 80 else v)
                              for k, v in wf[nid]["inputs"].items() if not isinstance(v, list) or k.startswith("ref_")}
                        for nid in [H3_NODE, *IMAGE_NODES, *[a_ for a_, _ in AUDIO_NODES], PROMPT_NODE,
                                    DURATION_NODE, "620", "128", "665", "142", "668"] if nid in wf}
                pj({"name": j[0], "out": j[4], "title": panel_title(j[4], j[0], next_version(j[4], j[0])), "workflow_json": a.workflow_json, "nodes": len(wf),
                    "options": a.u06_choices, "inputs": show})
            return
        if args.cmd == "submit":
            name, prompt, images, audios, args.out = jobs[0][:5]
            if tmpl:
                wf = build_u0x_workflow(ep, w, prompt, images, audios, jobs[0][5], args)
                free_if_switched(ep, w["id"], args)
                sub_res = submit_template(ep, wf)
                remember_workflow(ep, w["id"])
                title = append_ledger(args.out, {"name": name, "mode": "panel-template", "workflow_id": w["id"],
                                         "template": w["template"], "endpoint": ep,
                                         "prompt_id": sub_res["prompt_id"], "submitted_at": time.strftime("%F %T"),
                                         "options": getattr(args, "u0x_options", None)}, w["tag"])
                panel_set_title(ep, sub_res["prompt_id"], title)
                pj({"title": title, "prompt_id": sub_res["prompt_id"]})
                return
            if w:
                values = build_panel_inputs(ep, w, jobs[0], args)
                free_if_switched(ep, w["id"], args)
                log(f"[{name}] 素材就绪，准备提交，等待远端返回任务编号")
                sub_res = submit_panel(ep, w, values)
                remember_workflow(ep, w["id"])
                title = append_ledger(args.out, {"name": name, "mode": "panel-api", "workflow_id": w["id"], "endpoint": ep,
                                         "prompt_id": sub_res["prompt_id"], "submitted_at": time.strftime("%F %T"),
                                         "input_values": {k: v for k, v in values.items() if k != "prompt"},
                                         "resolved_inputs": sub_res["resolved_inputs"]}, w["tag"])
                panel_set_title(ep, sub_res["prompt_id"], title)
                pj({"title": title, "prompt_id": sub_res["prompt_id"], "resolved_inputs": sub_res["resolved_inputs"]})
                return
            wf = build_workflow(ep, prompt, images, audios, args)
            key = workflow_key(None, args)
            free_if_switched(ep, key, args)
            pid = submit(ep, wf, args)
            remember_workflow(ep, key)
            title = append_ledger(args.out, {"name": name, "mode": "comfy-direct", "endpoint": ep, "prompt_id": pid,
                                     "options": getattr(args, "u06_choices", None),
                                     "submitted_at": time.strftime("%F %T")}, "-U06")
            panel_set_title(ep, pid, title)
            pj({"title": title, "prompt_id": pid})
            return
        # run：按端点列表分配；同一台机器上的任务串行，不同机器并发
        buckets = {e: [] for e in eps}
        for i, j in enumerate(jobs):
            buckets[eps[i % len(eps)]].append(j)

        def worker(e):
            out = []
            for j in buckets[e]:
                try:
                    out.append(run_template(e, w, j, args) if tmpl
                               else run_panel(e, w, j, args) if w
                               else run_one(e, j[:5], args))
                except Exception as ex:  # 一个任务失败不影响其他
                    log(f"[{j[0]}] 失败：{ex}")
                    out.append({"name": j[0], "endpoint": e, "error": str(ex)})
            return out

        with ThreadPoolExecutor(max_workers=len(eps)) as pool:
            results = [r for rs in pool.map(worker, eps) for r in rs]
        pj(results)
        if any("error" in rec for rec in results):
            raise SystemExit(1)


if __name__ == "__main__":
    main()
