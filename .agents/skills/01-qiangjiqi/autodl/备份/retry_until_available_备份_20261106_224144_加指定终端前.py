#!/usr/bin/env python3
"""连续抢占；遇到异常先核实结果再恢复，成功创建一台后停止。"""

import fcntl
import argparse
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import time
import urllib.request
import urllib.parse
from datetime import datetime
from create_instance import read_token, NoRedirect


ROOT = Path(__file__).resolve().parent
STATE = ROOT / "抢占状态.json"
ENDPOINTS = ROOT / "当前端点.json"
TOKEN_NAME = ""


def get_6008_url(instance_id):
    query = urllib.parse.urlencode({"instance_uuid": instance_id})
    req = urllib.request.Request(
        "https://www.autodl.art/api/v1/adl_dev/dev/instance/pro/snapshot?" + query,
        headers={"Authorization": read_token()}, method="GET",
    )
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=30) as response:
        result = json.load(response)
    if result.get("code") != "Success":
        raise RuntimeError("实例详情查询未成功")
    domain = (result.get("data") or {}).get("service_6008_domain")
    if not isinstance(domain, str) or not domain.strip():
        raise RuntimeError("6008 端口域名尚未就绪")
    domain = domain.strip()
    # 外部代理域名使用 HTTPS；port_protocol 描述的是实例内的服务协议。
    return domain if domain.startswith(("https://", "http://")) else "https://" + domain


def load_endpoints():
    if not ENDPOINTS.exists():
        return {}
    return json.loads(ENDPOINTS.read_text(encoding="utf-8"))


def save_endpoints(entries):
    """更新当前账号的端点；账号没有运行中的机器时删除它的记录。"""
    data = load_endpoints()
    if entries:
        data[TOKEN_NAME] = entries
    else:
        data.pop(TOKEN_NAME, None)
    temp = ENDPOINTS.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(ENDPOINTS)


DEFAULT_NAME = "短剧制作"
TERMINAL_NAME = re.compile(r"短剧制作-终端(\d+)")


def endpoint_entry(instance_id, url, name=""):
    return {"实例ID": instance_id, "名称": name, "6008端口访问链接": url,
            "更新时间": datetime.now().astimezone().isoformat()}


def sync_endpoints(items):
    """让端点文件和实例列表一致，返回运行中机器的记录。"""
    entries = []
    for item in items:
        if item.get("status") == "running":
            try:
                url = get_6008_url(item["uuid"])
            except Exception:
                url = ""
            entries.append(endpoint_entry(item["uuid"], url, item.get("name") or ""))
    save_endpoints(entries)
    return entries


def record_success(count, detail, instance_id=None, name=DEFAULT_NAME):
    """记录一台抢到的机器，返回实例 ID（解析不到时返回 None）。"""
    if not instance_id:
        match = re.search(r"实例 ID：\s*(pro-[A-Za-z0-9-]+)", detail)
        instance_id = match.group(1) if match else None
    # 先记录成功，查询链接失败也不能回到创建流程。
    fields = {"实例ID": instance_id, "名称": name, "6008端口访问链接": ""}
    save("已成功", count, detail, **fields)
    if instance_id:
        for attempt in range(5):
            try:
                fields["6008端口访问链接"] = get_6008_url(instance_id)
                break
            except Exception:
                if attempt < 4:
                    time.sleep(2)
    if not fields["6008端口访问链接"]:
        fields["6008端口查询说明"] = "实例已创建成功，暂未获取到访问链接；无需重新创建实例。"
    save("已成功", count, detail, **fields)
    print(detail, flush=True)
    if fields["6008端口访问链接"]:
        entries = load_endpoints().get(TOKEN_NAME, [])
        save_endpoints(entries + [endpoint_entry(instance_id, fields["6008端口访问链接"], name)])
        print("6008端口访问链接：" + fields["6008端口访问链接"], flush=True)
    return instance_id


def list_instances():
    items = []
    page = 1
    while True:
        req = urllib.request.Request(
            "https://www.autodl.art/api/v1/adl_dev/dev/instance/pro/list",
            data=json.dumps({"page_index": page, "page_size": 100}).encode(),
            headers={"Authorization": read_token(), "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=30) as response:
            result = json.load(response)
        if result.get("code") != "Success":
            raise RuntimeError("实例列表查询未成功")
        data = result.get("data") or {}
        items.extend(data.get("list") or [])
        if page >= (data.get("max_page") or 1):
            return items
        page += 1


def verify_result(count, baseline, name=DEFAULT_NAME, progress=""):
    """异常后核实是否已创建；创建了返回实例 ID，没创建返回 None。"""
    # 异常后连续三次查询，查询失败则持续等待，不盲目重发创建请求。
    checked = 0
    while checked < 3:
        save("抢占中", count, progress + "请求结果待核实，正在查询实例列表")
        time.sleep(10)
        try:
            items = list_instances()
        except Exception:
            checked = 0
            continue
        for item in items:
            if (item.get("uuid") not in baseline
                    and item.get("gpu_spec_uuid") == "5090-p"
                    and item.get("name") == name
                    and (item.get("cg_application_info") or {}).get("application_uuid") == "spcwDDc6XW"):
                detail = "查询确认实例创建成功，实例 ID：" + item["uuid"]
                record_success(count, detail, item["uuid"], name)
                return item["uuid"]
        checked += 1
    return None


def save(status, count, detail, **fields):
    data = {
        "Token名称": TOKEN_NAME,
        "状态": status,
        "进程号": os.getpid(),
        "请求次数": count,
        "更新时间": datetime.now().astimezone().isoformat(),
        "详情": detail,
    }
    data.update(fields)
    temp = STATE.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(STATE)


def report_existing(items):
    """账号已有运行中或状态变化中的机器时输出信息并返回 True，全部已关机时返回 False。"""
    entries = sync_endpoints(items)
    for entry in entries:
        print("已有运行中的机器，不再抢占。实例 ID：" + entry["实例ID"], flush=True)
        if entry["6008端口访问链接"]:
            print("6008端口访问链接：" + entry["6008端口访问链接"], flush=True)
        else:
            print("暂未获取到 6008 端口访问链接，请到控制台查看。", flush=True)
    if entries:
        return True
    active = [item for item in items if item.get("status") != "shutdown"]
    for item in active:
        print(f"实例 {item['uuid']} 当前状态为 {item.get('status')}，不再抢占。", flush=True)
    return bool(active)


def instance_action(action, instance_id):
    req = urllib.request.Request(
        "https://www.autodl.art/api/v1/adl_dev/dev/instance/pro/" + action,
        data=json.dumps({"instance_uuid": instance_id}).encode(),
        headers={"Authorization": read_token(), "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=30) as response:
        result = json.load(response)
    if result.get("code") != "Success":
        raise RuntimeError(f"{action} 未成功：{result.get('msg')}")


def power_off(instance_id):
    instance_action("power_off", instance_id)


def show_instances():
    items = list_instances()
    sync_endpoints(items)
    print(f"账号 {TOKEN_NAME} 共 {len(items)} 台实例。", flush=True)
    for item in items:
        print(f"{item['uuid']}  状态：{item.get('status')}  名称：{item.get('name')}", flush=True)


def wait_shutdown(instance_id, timeout=180):
    deadline = time.time() + timeout
    while time.time() < deadline:
        for item in list_instances():
            if item["uuid"] == instance_id and item.get("status") == "shutdown":
                return True
        time.sleep(5)
    return False


def release(target):
    """释放指定实例，运行中的先关机。释放不可恢复，所以必须给实例 ID。"""
    items = list_instances()
    item = next((i for i in items if i["uuid"] == target), None)
    if item is None:
        print("这个账号下没有该实例：" + target, flush=True)
        return
    rest = [i for i in items if i is not item]
    if item.get("status") == "running":
        power_off(target)
        sync_endpoints(rest)
        print("实例运行中，已发送关机请求，等待关机完成。", flush=True)
        if not wait_shutdown(target):
            print("等待关机超时，尚未释放，请稍后重试。", flush=True)
            return
    elif item.get("status") != "shutdown":
        print(f"实例当前状态为 {item.get('status')}，暂不释放，请稍后重试。", flush=True)
        return
    instance_action("release", target)
    sync_endpoints(rest)
    print("已发送释放请求，实例 ID：" + target, flush=True)


def shutdown(target):
    """关闭运行中的机器；有多台且未指定实例时不关机。成功后删除对应端点。"""
    items = list_instances()
    running = [item for item in items if item.get("status") == "running"]
    if target:
        chosen = [item for item in running if item["uuid"] == target]
    elif len(running) > 1:
        print("有多台运行中的机器，请指定实例 ID：" + "、".join(i["uuid"] for i in running), flush=True)
        sync_endpoints(items)
        return
    else:
        chosen = running
    if not chosen:
        sync_endpoints(items)
        print("没有可关机的运行中机器，已更新端点文件。", flush=True)
        return
    power_off(chosen[0]["uuid"])
    sync_endpoints([item for item in items if item is not chosen[0]])
    print("已发送关机请求，并删除端点。实例 ID：" + chosen[0]["uuid"], flush=True)


def last_succeeded():
    if not STATE.exists():
        return False
    return json.loads(STATE.read_text(encoding="utf-8")).get("状态") == "已成功"


def list_instances_until_ok(count, progress=""):
    while True:
        try:
            return list_instances()
        except Exception:
            # 查询恢复前保留上次的成功记录，之后才决定是否归档。
            if not last_succeeded():
                save("抢占中", count, progress + "正在等待实例列表查询恢复，尚未发起创建请求")
            time.sleep(10)


def grab_one(name, baseline, count, env, progress=""):
    """用指定实例名抢一台，成功后返回 (实例ID, 累计请求次数)。"""
    save("抢占中", count, progress + "正在发起请求")
    while True:
        count += 1
        try:
            result = subprocess.run(
                [sys.executable, str(ROOT / "create_instance.py"),
                 "--application-uuid", "spcwDDc6XW", "--version", "v9.47",
                 "--gpu-spec", "5090-p", "--gpu-count", "1", "--disk-gb", "0",
                 "--name", name],
                cwd=ROOT, env=env, capture_output=True, text=True,
            )
            detail = (result.stdout + result.stderr).strip()
        except Exception:
            found = verify_result(count, baseline, name, progress)
            if found:
                return found, count
            continue
        if result.returncode == 0:
            return record_success(count, detail, name=name), count
        # 必须收到明确的库存不足业务响应，才会立即发起下一次请求。
        try:
            prefix = "创建未成功："
            error = json.loads(detail.split(prefix, 1)[1]) if detail.startswith(prefix) else {}
        except (ValueError, IndexError):
            error = {}
        if error.get("code") == "InternalError" and error.get("msg") == "当前算力规格暂无库存, 请修改配置或稍等再试":
            save("抢占中", count, progress + "当前暂无库存，立即重试")
            if count == 1 or count % 100 == 0:
                print(f"{progress}第 {count} 次请求暂无库存，继续抢占。", flush=True)
            continue
        print(f"{progress}第 {count} 次请求异常，核实后自动恢复抢占。", flush=True)
        found = verify_result(count, baseline, name, progress)
        if found:
            return found, count
        save("抢占中", count, progress + "核实未发现新实例，恢复抢占")


def terminal_names(items, n):
    """取 n 个“短剧制作-终端K”，跳过未关机实例已经在用的编号。"""
    used = set()
    for item in items:
        match = TERMINAL_NAME.fullmatch(item.get("name") or "")
        if match and item.get("status") != "shutdown":
            used.add(int(match.group(1)))
    names, k = [], 1
    while len(names) < n:
        if k not in used:
            names.append(f"短剧制作-终端{k}")
        k += 1
    return names


def grab_many(n, env):
    """连续抢 n 台新机器，按终端编号起名；账号里已在运行的机器保留不动。"""
    count = 0
    items = list_instances_until_ok(count)
    for entry in sync_endpoints(items):
        print(f"已有运行中的机器（保留，不计入本次）：{entry['实例ID']}  名称：{entry['名称']}  "
              f"6008端口访问链接：{entry['6008端口访问链接'] or '暂未获取'}", flush=True)
    changing = [i for i in items if i.get("status") not in ("running", "shutdown")]
    for item in changing:
        print(f"实例 {item['uuid']} 当前状态为 {item.get('status')}，等它变成运行中或已关机后再抢。", flush=True)
    if changing:
        return
    if last_succeeded():
        STATE.replace(ROOT / f"抢占状态_历史_{datetime.now():%Y%m%d_%H%M%S_%f}.json")
    names = terminal_names(items, n)
    print(f"本次要抢 {n} 台：" + "、".join(names), flush=True)
    got = []
    for index, name in enumerate(names, 1):
        progress = f"第 {index}/{n} 台（{name}）："
        baseline = {item["uuid"] for item in items}
        instance_id, count = grab_one(name, baseline, count, env, progress)
        got.append({"名称": name, "实例ID": instance_id})
        print(f"{progress}已抢到。", flush=True)
        items = list_instances_until_ok(count, progress)
        if index < n:
            save("抢占中", count, f"已抢到 {index}/{n} 台，继续抢下一台")
    urls = {e["实例ID"]: e["6008端口访问链接"] for e in load_endpoints().get(TOKEN_NAME, [])}
    for machine in got:
        machine["6008端口访问链接"] = urls.get(machine["实例ID"], "")
    save("已成功", count, f"{n} 台全部抢到", 抢到的机器=got)
    print(f"{n} 台全部抢到：", flush=True)
    for machine in got:
        print(f"{machine['名称']}  实例 ID：{machine['实例ID']}  "
              f"6008端口访问链接：{machine['6008端口访问链接'] or '暂未获取，请到控制台查看，不要重新抢'}", flush=True)


def main():
    global TOKEN_NAME
    parser = argparse.ArgumentParser(description="使用指定账号持续抢占 5090-32G 实例")
    parser.add_argument("--token-name", required=True, choices=["孟健康", "123"], help="必须明确选择 Token 名称")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--count", type=int, metavar="台数",
                        help="连续抢这么多台新机器（1～10），按“短剧制作-终端K”起名；已在运行的机器保留不动")
    action.add_argument("--list", action="store_true", help="列出账号下的实例并同步端点文件")
    action.add_argument("--shutdown", nargs="?", const="", metavar="实例ID",
                        help="关闭运行中的机器并删除端点；有多台时要指定实例 ID")
    action.add_argument("--release", metavar="实例ID", help="释放指定实例，运行中的先关机；不可恢复")
    args = parser.parse_args()
    if args.count is not None and not 1 <= args.count <= 10:
        parser.error("--count 必须在 1～10 之间")
    TOKEN_NAME = args.token_name
    profiles = json.loads((ROOT / "tokens.json").read_text(encoding="utf-8"))
    os.environ["AUTODL_TOKEN"] = profiles[TOKEN_NAME]
    lock = (ROOT / ".抢占锁").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("已有抢占进程在运行，本进程退出。", flush=True)
        return
    if args.list or args.shutdown is not None or args.release:
        try:
            if args.list:
                show_instances()
            elif args.release:
                release(args.release)
            else:
                shutdown(args.shutdown)
        except Exception as exc:
            sys.exit(f"操作失败：{exc}")
        return
    env = dict(os.environ)
    if args.count is not None:
        grab_many(args.count, env)
        return
    # 不带 --count：保持原来的行为，账号里有机器就直接报出来，没有才抢一台。
    items = list_instances_until_ok(0)
    if report_existing(items):
        return
    if last_succeeded():
        STATE.replace(ROOT / f"抢占状态_历史_{datetime.now():%Y%m%d_%H%M%S_%f}.json")
    grab_one(DEFAULT_NAME, {item["uuid"] for item in items}, 0, env)


if __name__ == "__main__":
    main()
