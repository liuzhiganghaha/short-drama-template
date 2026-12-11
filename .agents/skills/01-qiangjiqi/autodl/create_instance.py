#!/usr/bin/env python3
"""按照 AutoDL.Art 官方应用 API 文档创建实例（仅需 Python 标准库）。"""

import argparse
import getpass
import json
import math
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path


ENDPOINT = "https://www.autodl.art/api/v1/adl_dev/dev/instance/pro/create"
GPU_SPECS = {
    "h800": "H800-80G 通用型",
    "v-48g": "4090-48G 通用型",
    "pro6000-p": "PRO6000-96G 性能型",
    "v-32g-p": "4080(S)-32G 性能型",
    "v-48g-350w": "3090-48G 通用型",
    "5090-p": "5090-32G 性能型",
}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """避免带鉴权的创建请求被重定向。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def bounded_int(low, high):
    def parse(value):
        try:
            result = int(value)
        except ValueError:
            raise argparse.ArgumentTypeError("请输入整数") from None
        if not low <= result <= high:
            raise argparse.ArgumentTypeError(f"取值范围为 {low}～{high}")
        return result
    return parse


def positive_timeout(value):
    try:
        result = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError("超时秒数必须是正数") from None
    if not math.isfinite(result) or result <= 0:
        raise argparse.ArgumentTypeError("超时秒数必须是有限正数")
    return result


def read_token():
    # 环境变量优先，其次读取脚本目录中的本地配置，最后交互输入。
    token = os.environ.get("AUTODL_TOKEN", "").strip()
    if not token:
        config = Path(__file__).resolve().with_name(".env")
        if config.is_file():
            for line in config.read_text(encoding="utf-8").splitlines():
                key, sep, value = line.partition("=")
                if sep and key.strip() == "AUTODL_TOKEN":
                    token = value.strip().strip("\"'")
                    break
    if not token and sys.stdin.isatty():
        token = getpass.getpass("请输入 AutoDL 开发者 Token（不显示输入）：").strip()
    if not token:
        raise ValueError("请设置 AUTODL_TOKEN 环境变量或在脚本目录的 .env 中配置 Token。")
    if any(c.isspace() for c in token):
        raise ValueError("Token 中存在空白字符，请检查配置。")
    return token


def main():
    parser = argparse.ArgumentParser(description="创建 AutoDL 应用实例，默认按量计费。")
    parser.add_argument("--application-uuid", default="spcwDDc6XW", help="应用 UUID，默认 spcwDDc6XW")
    parser.add_argument("--gpu-spec", default="5090-p", choices=GPU_SPECS,
                        help="GPU 规格，默认 5090-p（5090-32G）：" + "；".join(f"{k}={v}" for k, v in GPU_SPECS.items()))
    parser.add_argument("--gpu-count", type=bounded_int(1, 4), default=1, help="GPU 数量，默认 1")
    parser.add_argument("--disk-gb", type=bounded_int(0, 500), default=0,
                        help="系统盘额外扩容大小（GB），默认 0，非系统盘总大小")
    parser.add_argument("--version", default="v9.47", help="应用版本，默认 v9.47")
    parser.add_argument("--name", default="API创建的实例", help="实例备注名")
    parser.add_argument("--data-centers", nargs="+", choices=["westDC3", "beijingDC2"],
                        help="西北区 westDC3、北京区 beijingDC2；省略时由系统自动选择")
    parser.add_argument("--start-command", help="开机后执行的命令；执行失败不会自动关机")
    parser.add_argument("--timeout", type=positive_timeout, default=60, help="请求超时秒数，默认 60")
    parser.add_argument("--dry-run", action="store_true", help="仅预览请求参数，不读取 Token、不发送请求")
    args = parser.parse_args()
    if not args.application_uuid.strip() or not args.version.strip():
        parser.error("应用 UUID 和版本不能为空")

    payload = {
        "req_gpu_amount": args.gpu_count,
        "expand_system_disk_by_gb": args.disk_gb,
        "gpu_spec_uuid": args.gpu_spec,
        "application_uuid": args.application_uuid.strip(),
        "application_version": args.version.strip(),
        "instance_name": args.name,
    }
    if args.data_centers:
        payload["data_center_list"] = args.data_centers
    if args.start_command is not None:
        payload["start_command"] = args.start_command
    if args.dry_run:
        print(f"预览模式：POST {ENDPOINT}")
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    try:
        token = read_token()
        request = urllib.request.Request(
            ENDPOINT,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Authorization": token, "Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        # 创建接口未说明幂等机制，因此不自动重试，避免重复创建计费实例。
        opener = urllib.request.build_opener(NoRedirect())
        with opener.open(request, timeout=args.timeout) as response:
            result = json.loads(response.read().decode("utf-8"))
        if not isinstance(result, dict):
            raise ValueError("服务器返回的 JSON 不是对象")
        if result.get("code") != "Success":
            print("创建未成功：" + json.dumps(result, ensure_ascii=False).replace(token, "[已隐藏Token]"), file=sys.stderr)
            return 1
        instance_id = result.get("data")
        if not isinstance(instance_id, str) or not instance_id:
            raise ValueError("服务器返回成功，但缺少实例 ID，请到控制台核实")
        print(f"实例创建成功，实例 ID：{instance_id}")
        print(f"请求 ID：{result.get('request_id', '')}")
        print("实例启动可能需要时间，可在 AutoDL.Art 控制台查看状态。")
        return 0
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace").replace(token, "[已隐藏Token]")
        print(f"HTTP 错误 {exc.code}：{body[:2000]}", file=sys.stderr)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        # 不输出请求头或 Token。
        detail = str(exc).replace(locals().get("token", "") or "\0", "[已隐藏Token]")
        print(f"请求失败：{detail}", file=sys.stderr)
    print("若请求已经发出，创建结果可能尚未确定，请先在控制台核实后再重试。", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
