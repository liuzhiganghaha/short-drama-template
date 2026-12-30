"""按随库 JSON Schema 校验查询。只使用该固定协议用到的关键字，不加载外部引用。"""

import json, re
import 情境
from 索引 import ROOT, CATS
from 搜索 import ALIASES

SCHEMA = json.loads((ROOT / "导演表单/查询单.schema.json").read_text(encoding="utf8"))


def unique(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError("JSON 重复字段 " + k)
        out[k] = v
    return out


def read(text):
    def invalid(v):
        raise ValueError("非法数字 " + v)

    return json.loads(text.lstrip("\ufeff"), object_pairs_hook=unique, parse_constant=invalid)


def check(v, rule=SCHEMA, path="$"):
    if "$ref" in rule:
        return check(v, SCHEMA["$defs"][rule["$ref"].split("/")[-1]], path)
    if "oneOf" in rule:
        # 两组分支的类型或必填字段互斥，直接报告对应分支的精确路径。
        if rule is SCHEMA:
            if isinstance(v, dict) and "原文" in v and "节拍" in v:
                raise ValueError("整场请把原文放在节拍内")
            n = int(isinstance(v, dict) and "节拍" in v)
        else:
            n = int(isinstance(v, dict))
        return check(v, rule["oneOf"][n], path)
    kind = rule["type"]
    expected, name = {
        "array": (list, "列表"),
        "object": (dict, "对象"),
        "integer": (int, "整数"),
        "string": (str, "文本"),
        "boolean": (bool, "布尔值"),
    }[kind]
    if type(v) is not expected:
        raise ValueError(path + " 应为" + name)
    if kind == "object":
        for k in rule["required"]:
            if k not in v:
                raise ValueError(path + " 缺少 " + k)
        for k, x in v.items():
            if k not in rule["properties"]:
                raise ValueError(path + " 未知字段 " + k)
            check(x, rule["properties"][k], path + "." + k)
    elif kind == "array":
        if not rule["minItems"] <= len(v) <= rule["maxItems"]:
            raise ValueError(f"{path} 需要 {rule['minItems']} 至 {rule['maxItems']} 项")
        for j, x in enumerate(v):
            if rule["uniqueItems"] and x in v[:j]:
                raise ValueError(f"{path}[{j}] 重复")
            check(x, rule["items"], f"{path}[{j}]")
    elif "enum" in rule:
        if v not in rule["enum"]:
            raise ValueError(path + " 可选 " + "、".join(rule["enum"]))
    elif kind == "string" and (not re.search(rule["pattern"], v) or len(v) > rule["maxLength"]):
        raise ValueError(f"{path} 为空、格式错误或超过 {rule['maxLength']} 字符")
    elif kind == "integer" and not rule["minimum"] <= v <= rule["maximum"]:
        raise ValueError(f"{path} 需要 {rule['minimum']} 至 {rule['maximum']} 的整数")


def normalize(data):
    check(data)
    beats = data.get("节拍") or [{"编号": "B01", **data}]
    order = {b["编号"]: i for i, b in enumerate(beats)}
    if len(order) != len(beats):
        raise ValueError("节拍编号重复")
    for j, r in enumerate(data.get("跨拍关系", [])):
        ids = r["涉及节拍"]
        if any(k not in order for k in ids):
            raise ValueError(f"跨拍关系[{j}] 引用了不存在的节拍")
        if sorted(ids, key=order.get) != ids:
            raise ValueError(f"跨拍关系[{j}] 须按原戏顺序引用节拍")
        if sum(len(beats[order[k]]["原文"]) + 1 for k in ids) > 4001:
            raise ValueError(f"跨拍关系[{j}] 请将相关原文缩至 4000 字符以内")
    return beats


def limits(s, conditions):
    exprs = []
    blocked = set()
    manual = []
    for c in conditions:
        manual.extend(c.get("人工核对", []))
        for v in c.get("不可用", []):
            if v not in s.meta["条件"]:
                raise ValueError("未识别的现场条件 " + v + "，请查 --表单词表 或列入人工核对")
            exprs.append("条件!=" + v)
        for mode in ("必须", "禁止"):
            for v in c.get(mode, []):
                if mode == "禁止" and v in ("添加手机消息", "添加阅读屏幕内容的动作", "手机消息"):
                    blocked.update(s.ids["MIX_057"] | s.ids["USE_014"])
                    continue
                if not re.fullmatch(r"[^!=~]+(?:=[^!=~]+)?", v):
                    raise ValueError("请在必须或禁止中使用正向条件，例 技术=剪辑")
                if "=" not in v:
                    if v in CATS:
                        v = "技术=" + v
                    elif v in s.meta["别名"] or v in s.meta["分类"]:
                        v = "手段=" + v
                    else:
                        raise ValueError("无法执行硬限制「" + v + "」，请查 --表单词表 或列入人工核对")
                expr = v.replace("=", "!=", 1) if mode == "禁止" else v
                s.filt(expr)
                exprs.append(expr)
    return list(dict.fromkeys(exprs)), blocked, list(dict.fromkeys(manual))


def vocabulary(s):
    return dict(
        空间布局=list(情境.SPACE),
        活动范围=SCHEMA["$defs"]["空间"]["properties"]["活动范围"]["enum"],
        戏剧动作=list(情境.ACTION),
        关系状态=list(情境.RELATION),
        方向=SCHEMA["$defs"]["方向"]["enum"],
        标准标签={k: sorted(set(v.values())) for k, v in s.vocab.items()},
        维度别名=ALIASES,
        手段=sorted(set(s.meta["名称"][k] for k in s.meta["分类"])),
        条件=sorted(s.meta["条件"]),
        分库=sorted({r["分库"] for r in s.docs.values()}),
        类型=sorted({r["类型"] for r in s.docs.values()}),
    )
