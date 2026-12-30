"""Phase 02 通过既有检索器的已解析数据库读取，不更换 YAML 主卡。"""

from collections import Counter, defaultdict
from pathlib import Path
import json
import re
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
DIMS = "emotion narrative psychology relationship rhythm style scene emotional_arc".split()
INTENT = (
    DIMS[:4] + ["intention"] + DIMS[4:] + ["information_control", "perspective", "spatial_relationship"]
)
PARAMETERS = "direction speed stability start_shot end_shot focal_length duration_reference".split()
KINDS = {
    "AtomicTechnique": "原子技巧",
    "TechniqueParameter": "参数预设",
    "TechniqueCombination": "组合技巧",
    "ExpressionStrategy": "表现策略",
    "ShotSequence": "镜头序列",
}
ROLES = {
    "AtomicTechnique": (),
    "TechniqueParameter": ("base_id", "preset"),
    "TechniqueCombination": ("components",),
    "ExpressionStrategy": ("reason",),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    result = {}
    for k, v in pairs:
        require(k not in result, f"重复键或编号 {k}")
        result[k] = v
    return result


def read_json(path):
    try:
        obj = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
        require(type(obj) is dict, "顶层应为对象")
        return obj
    except ValueError as e:
        raise ValueError(f"{path.name} {e}") from e


def build(db, root=ROOT):
    """返回按 ID 访问的统一对象。主卡关系已由检索器从名称解析为编号。"""
    cards, paths, levels, supp = db
    classes = read_json(root / "分类参数.json")
    roles = read_json(root / "粒度规则.json")
    require(
        len(classes) == 16 and len({v["prefix"] for v in classes.values()}) == 16,
        "分类或编号前缀重复、缺失",
    )
    ids = {k for k in cards if levels[k] == 1}
    require(set(roles) <= ids, f"粒度规则含未知编号 {set(roles) - ids}")
    rows = {}
    for file in sorted((root / "补充卡").glob("*.json")):
        for k, v in read_json(file).items():
            require(k not in rows, f"补充卡 ID 重复 {k}")
            require(
                k in ids and file.stem == paths[k].parts[0][:2], f"补充卡编号或所在库错误 {file.name} {k}"
            )
            require(
                isinstance(v, dict)
                and set(v)
                == {"controls", "intensity", "limit", "contrast", "auditory", "sound_zh", "review"},
                f"{k} 补充字段缺失或未知",
            )
            rows[k] = v
    require(ids == set(rows), f"缺少补充卡 {sorted(ids - set(rows))}")
    reverse = defaultdict(list)
    for key in cards:
        if levels[key] == 2:
            for child in cards[key]["components"]:
                reverse[child].append(key)
    out = {}
    for k in sorted(ids):
        x = cards[k]
        e = supp[k]
        v = rows[k]
        require(
            x["category"] in classes and paths[k].parts[0] == classes[x["category"]]["directory"],
            f"{k} 分类错误",
        )
        require({"aliases", "legacy", "image_zh", "requires", "on_set"} <= set(e), f"{k} 缺少现场资料字段")
        out[k] = dict(
            x,
            aliases=e["aliases"],
            legacy=e["legacy"],
            principle=dict(x["principle"], auditory=v["auditory"]),
            parameters=dict(x["parameters"], controls=v["controls"], intensity=v["intensity"]),
            technical_limit=v["limit"],
            distinction=v["contrast"],
            on_set=e["on_set"],
            requires=e["requires"],
            prompt=dict(x["prompt"], image_zh=e["image_zh"], sound_zh=v["sound_zh"]),
            review=v["review"],
            granularity=roles.get(k, {"type": "AtomicTechnique"}),
            combination_ids=sorted(reverse[k]),
            directorial_intent=None,
        )
    validate(out, classes, db)
    return out, classes


def text(value):
    return isinstance(value, str) and bool(value.strip())


def strings(items, minimum=0):
    return (
        isinstance(items, list)
        and len(items) >= minimum
        and all(map(text, items))
        and len(items) == len(set(items))
    )


def fields(obj, names, where):
    require(isinstance(obj, dict) and set(obj) == set(names), f"{where} 字段缺失或多余，应含 {list(names)}")


def check_parameters(k, params, role):
    """只拦截可辨认的冲突，无法从自然语言证明的情况交给复核人。"""
    values = " ".join(params[q] for q in PARAMETERS[:6])
    duration = params["duration_reference"]
    if k == "TRANS_001":
        duration = duration.replace("转场0秒", "直接切换")
    for start, end in re.findall(
        r"(\d+(?:\.\d+)?)\s*[-~～至–]\s*(\d+(?:\.\d+)?)\s*(?:毫米|mm|秒)", values + " " + duration
    ):
        require(0 < float(start) <= float(end), f"{k} 焦距或时长区间反向或非正")
    require(
        not re.search(
            r"(?<![\d.])0(?:\.0+)?\s*(?:秒|毫米|mm)|(?:^|[\s约])-\d+(?:\.\d+)?\s*(?:秒|毫米|mm)",
            duration + " " + params["focal_length"],
        ),
        f"{k} 非正时长或焦距",
    )
    locked = bool(re.search("焦距(?:保持)?不变|固定焦距|定焦|锁定焦距|焦距固定", values))
    zoom = bool(re.search("连续变焦|连续变至|同步变焦|向[长短]焦端变焦|改变焦距|逐渐变焦", values))
    require(not (locked and zoom), f"{k} 同段锁定焦距与变焦冲突")
    if k in {"SPECIAL_001", "LENS_007"}:
        require(not locked and zoom, f"{k} 应允许焦距改变")
    if k == "TRANS_001":
        require(
            not re.search(r"转场\s*[1-9]\d*(?:\.\d+)?秒|画面叠化", duration),
            f"{k} 硬切不应包含画面重叠时长",
        )
    if k == "CAM_MOV_003":
        require(
            not re.search("推近|后退|横移|前移|推进|环绕", params["direction"]), f"{k} 固定机位与位移冲突"
        )
    if k == "SPECIAL_001":
        s = params["direction"]
        require(
            not (("后退" in s and "短焦" in s) or ("前进" in s and "长焦" in s)), f"{k} 位移与变焦方向冲突"
        )
    if role["type"] != "TechniqueParameter":
        return
    base = role["base_id"]
    preset = role["preset"]
    valid = {
        "CAM_MOV_008": [{"方向": d, "速度": s} for d in ["向前", "向后"] for s in ["快速", "缓慢"]],
        "CAM_MOV_015": [{"方向": "下降"}, {"方向": "上升"}],
        "CAM_MOV_018": [{"圆心角": s} for s in ["90°", "180°", "360°"]],
        "CAM_MOV_028": [{"观察方位": s} for s in ["正面", "背面", "侧面"]]
        + [{"跟随距离": "贴身"}, {"支撑方式": "手持"}],
        "CAM_ANG_002": [{"俯视方向": "垂直向下"}],
        "TIME_010": [{"播放倍率": s} for s in ["大于零且低于原速", "高于原速"]],
    }
    require(
        isinstance(preset, dict) and preset and all(text(name) and text(v) for name, v in preset.items()),
        f"{k} 预设必须包含非空参数",
    )
    if base in valid:
        require(preset in valid[base], f"{k} 预设与基础技巧不匹配")
    if base == "CAM_MOV_015":
        require(
            not re.search(
                "上升|升高|起升" if preset["方向"] == "下降" else "下降|降低|落下", params["direction"]
            ),
            f"{k} 升降方向冲突",
        )
    if base == "CAM_ANG_002":
        require(not re.search("向上|仰拍|平视", params["direction"]), f"{k} 顶拍方向冲突")
    if base == "CAM_MOV_028" and "观察方位" in preset:
        mismatch = {"正面": "背后|侧方", "背面": "正前|正侧方|面向人物边拍边退", "侧面": "正后|正前|背后"}
        require(not re.search(mismatch[preset["观察方位"]], params["direction"]), f"{k} 跟拍方位冲突")
    if base == "CAM_MOV_008":
        direction = "向前|推进|接近" if preset["方向"] == "向前" else "向后|后退|撤离"
        speed = "快速|加速" if preset["速度"] == "快速" else "缓慢|慢速"
        require(
            re.search(direction, params["direction"])
            and re.search(speed, params["direction"] + params["speed"]),
            f"{k} 推拉方向或速度冲突",
        )
    if base == "CAM_MOV_018":
        require(
            re.search(
                {
                    "360°": "一周|整圈|360|三百六十",
                    "180°": "另一侧|半圈|180|一百八十",
                    "90°": "九十度|90|四分之一圈",
                }[preset["圆心角"]],
                values,
            ),
            f"{k} 环绕角度与落点冲突",
        )
    if base == "TIME_010":
        require(
            not re.search(
                "加速回放|两倍速|高于原速" if "低于" in preset["播放倍率"] else "慢放|半速|低于原速",
                params["speed"],
            ),
            f"{k} 播放倍率与拍法冲突",
        )


def validate(out, classes, db):
    cards, paths, levels, supp = db
    names = {}
    definitions = {}
    presets = {}
    for k, x in out.items():
        fields(
            x,
            "id name english_name category subcategory definition principle intentions tags parameters conditions relations prompt aliases legacy technical_limit distinction on_set requires review granularity combination_ids directorial_intent".split(),
            k,
        )
        for f in "id name english_name category subcategory definition technical_limit distinction".split():
            require(text(x[f]), f"{k} {f} 需要非空字符串")
        require(x["category"] in classes, f"{k} 非法分类")
        meta = classes[x["category"]]
        require(
            x["id"] == k and re.fullmatch(re.escape(meta["prefix"]) + r"\d{3,}", k),
            f"{k} 编号重复或与分类不符",
        )
        require(paths[k].parts[:2] == (meta["directory"], x["subcategory"]), f"{k} 分类与目录不符")
        for f, n in (
            ("aliases", 0),
            ("intentions", 1),
            ("on_set", 1),
            ("requires", 0),
            ("combination_ids", 0),
        ):
            require(strings(x[f], n), f"{k} {f} 类型或重复项错误")
        require(
            type(x["legacy"]) is dict and all(text(t) and text(v) for t, v in x["legacy"].items()),
            f"{k} 旧编号非法",
        )
        for name in [k, x["name"], x["english_name"], *x["aliases"], *x["legacy"], *x["legacy"].values()]:
            norm = name.strip().casefold()
            require(names.setdefault(norm, k) == k, f"{k} 名称或别名与 {names[norm]} 冲突 {name}")
        sig = re.sub(r"[\W_]+", "", x["definition"]).casefold()
        require(definitions.setdefault(sig, k) == k, f"{k} 定义重复 {definitions[sig]}")
        cards.vocab.validate(x["tags"], k, allow_empty=True)
        for section, labels in [
            ("principle", ["visual", "psychological", "auditory"]),
            ("conditions", ["recommended", "avoid"]),
            ("relations", ["compatible", "alternatives"]),
            ("prompt", ["zh", "en", "image_zh", "sound_zh"]),
        ]:
            fields(x[section], labels, k + " " + section)
            for f in labels:
                v = x[section][f]
                require(
                    text(v) if section == "prompt" or f == "auditory" else strings(v, 1),
                    f"{k} {section}.{f} 类型错误或为空",
                )
        for f in ("zh", "image_zh", "sound_zh"):
            require(re.search("[一-龥]", x["prompt"][f]), f"{k} {f} 需要中文描述")
        require(len(set(x["prompt"].values())) == 4, f"{k} 不同模态不应复制同一段描述")
        r = x["relations"]
        require(set(r["compatible"]).isdisjoint(r["alternatives"]), f"{k} 同一技巧兼为搭配和替代")
        for target in r["compatible"] + r["alternatives"]:
            require(target != k and levels.get(target) in (1, 2), f"{k} 关联自指或目标不存在 {target}")
        for other in x["combination_ids"]:
            require(levels.get(other) == 2 and k in cards[other]["components"], f"{k} 错误组合反查 {other}")
        role = x["granularity"]
        require(isinstance(role, dict) and role.get("type") in ROLES, f"{k} 粒度类型错误")
        kind = role["type"]
        fields(role, ["type", *ROLES[kind]], k + " 粒度")
        if kind == "TechniqueParameter":
            base = role["base_id"]
            require(
                base in out
                and base != k
                and out[base]["granularity"]["type"] == "AtomicTechnique"
                and out[base]["category"] == x["category"],
                f"{k} 参数基卡非法 {base}",
            )
            sig = (base, json.dumps(role["preset"], sort_keys=True))
            require(presets.setdefault(sig, k) == k, f"{k} 参数重复 {presets[sig]}")
        elif kind == "TechniqueCombination":
            require(
                strings(role["components"], 2)
                and all(
                    t != k and t in out and out[t]["granularity"]["type"] == "AtomicTechnique"
                    for t in role["components"]
                ),
                f"{k} 组合组件错误",
            )
        elif kind == "ExpressionStrategy":
            require(text(role["reason"]), f"{k} 策略缺少说明")
        params = x["parameters"]
        fields(params, PARAMETERS + ["controls", "intensity"], k + " 参数")
        require(strings(meta["controls"], 2), f"{k} 专属参数名重复或缺失")
        fields(params["controls"], meta["controls"], k + " 专属参数")
        fields(params["intensity"], ["reduce", "increase"], k + " 强度")
        require(
            all(text(params[f]) for f in PARAMETERS)
            and all(map(text, params["controls"].values()))
            and all(map(text, params["intensity"].values())),
            f"{k} 参数类型错误",
        )
        require(params["intensity"]["reduce"] != params["intensity"]["increase"], f"{k} 强弱调节相同")
        check_parameters(k, params, role)
        rev = x["review"]
        require(
            type(rev) is dict and rev.get("status") in ("待专业复核", "需修订", "已专业复核"),
            f"{k} 复核状态无效",
        )
        fields(
            rev,
            ["status", "check"] + (["reviewer", "evidence"] if rev["status"] == "已专业复核" else []),
            k + " 复核",
        )
        require(all(map(text, rev.values())), f"{k} 复核信息缺失")
        require(x["directorial_intent"] is None, f"{k} Phase 02 不写入导演意图实例")


def schema(classes):
    """导出接口的 JSON Schema。运行时仍只依赖已有 PyYAML。"""
    string = {"type": "string", "pattern": r"\S"}
    ref = {"type": "string", "pattern": r"^[A-Z_]+_\d{3,}$"}

    def array(item=string, n=0):
        return dict(type="array", items=item, uniqueItems=True, minItems=n)

    def obj(**props):
        return dict(type="object", properties=props, required=list(props), additionalProperties=False)

    def named(keys):
        return {k: string for k in keys}

    labels = {"type": "object", "additionalProperties": string}
    roles = [
        obj(type={"const": "AtomicTechnique"}),
        obj(type={"const": "TechniqueParameter"}, base_id=ref, preset=dict(labels, minProperties=1)),
        obj(type={"const": "TechniqueCombination"}, components=array(ref, 2)),
        obj(type={"const": "ExpressionStrategy"}, reason=string),
    ]
    review = [
        obj(status={"enum": ["待专业复核", "需修订"]}, check=string),
        obj(status={"const": "已专业复核"}, check=string, reviewer=string, evidence=string),
    ]
    interface = {
        "type": ["null", "object"],
        "properties": {d: {"type": "array" if d == "emotional_arc" else "object"} for d in INTENT},
        "additionalProperties": False,
    }
    base = obj(
        id=ref,
        name=string,
        english_name=string,
        category={"enum": list(classes)},
        subcategory=string,
        aliases=array(),
        legacy=labels,
        definition=string,
        principle=obj(visual=array(n=1), auditory=string, psychological=array(n=1)),
        intentions=array(n=1),
        tags=obj(**{d: array() for d in DIMS}),
        parameters=obj(**named(PARAMETERS), controls=labels, intensity=obj(reduce=string, increase=string)),
        conditions=obj(recommended=array(n=1), avoid=array(n=1)),
        technical_limit=string,
        distinction=string,
        requires=array(),
        on_set=array(n=1),
        relations=obj(compatible=array(ref, 1), alternatives=array(ref, 1)),
        prompt=obj(zh=string, en=string, image_zh=string, sound_zh=string),
        review={"oneOf": review},
        granularity={"oneOf": roles},
        combination_ids=array(ref),
        directorial_intent=interface,
    )
    rules = []
    for t, meta in classes.items():
        props = {
            "id": {"pattern": "^" + meta["prefix"] + r"\d{3,}$"},
            "parameters": {"properties": {"controls": obj(**named(meta["controls"]))}},
        }
        rules.append({"if": {"properties": {"category": {"const": t}}}, "then": {"properties": props}})
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "AtomicTechnique",
        **base,
        "allOf": rules,
    }


def resolve(out, word):
    key = word.strip().casefold()
    for k, x in out.items():
        if key in {
            v.strip().casefold()
            for v in [k, x["name"], x["english_name"], *x["aliases"], *x["legacy"], *x["legacy"].values()]
        }:
            return k
    raise ValueError(f"未找到 L1 编号、名称或别名 {word}")


def lookup(out, classes, db, word=None, category=None, part="完整"):
    cards, paths, levels, _ = db

    def link(k):
        kind = (
            out[k]["granularity"]["type"]
            if k in out
            else ("TechniqueCombination" if levels[k] == 2 else "ShotSequence")
        )
        return dict(id=k, name=cards[k]["name"], type=kind, path=paths[k].as_posix())

    if category is not None:
        q = category.strip().removesuffix("库")
        hits = [
            link(k)
            for k, x in out.items()
            if q
            in (
                x["category"],
                x["subcategory"],
                classes[x["category"]]["directory"],
                paths[k].parts[0][:2],
                str(int(paths[k].parts[0][:2])),
            )
        ]
        require(hits, f"分类不存在 {category}")
        return hits
    x = out[resolve(out, word)]
    if part == "关联":
        links = {f: [link(t) for t in values] for f, values in x["relations"].items()}
        links["combination_ids"] = [link(t) for t in x["combination_ids"]]
        role = x["granularity"]
        if "base_id" in role:
            links["base"] = link(role["base_id"])
        if "components" in role:
            links["components"] = [link(t) for t in role["components"]]
        links["presets"] = [link(t) for t, y in out.items() if y["granularity"].get("base_id") == x["id"]]
        return links
    return {
        "完整": x,
        "参数": dict(x["parameters"], granularity=x["granularity"], technical_limit=x["technical_limit"]),
        "描述": x["prompt"],
        "声音": x["prompt"]["sound_zh"],
    }[part]


def artifacts(out, classes, db):
    from io import StringIO
    import csv

    cards, paths, levels, _ = db

    def tsv(rows):
        f = StringIO()
        csv.writer(f, delimiter="\t", lineterminator="\n").writerows(rows)
        return f.getvalue()

    intro = [
        "# L1 原子技巧基础索引",
        "",
        "[结构与调用](使用说明.md) · [专业复核](专业复核清单.md) · [三层调用](../导演意图索引/三层调用.md)",
        "",
        "按库和编号排列。点中文名看主卡，点每库的补充卡查看参数、原理、声音示例和复核点。空白别名与未被组合引用均不影响使用。",
        "",
    ]
    review = [
        "# 专业内容复核清单",
        "",
        "状态来自补充卡。结构校验通过不会自动变更专业状态。复核意见和凭证由实际复核者填写。",
        "",
    ]
    tags = defaultdict(list)
    ids = [
        [
            "技巧ID",
            "中文名",
            "分类",
            "子分类",
            "对象类型",
            "独立原子ID",
            "预设或组件",
            "已引用组合ID",
            "复核状态",
            "主卡路径",
        ]
    ]
    for category, m in classes.items():
        n = m["directory"][:2]
        keys = sorted(k for k, x in out.items() if x["category"] == category)
        header = f"## {m['directory']}（{len(keys)}）"
        intro.extend(
            [
                header,
                "",
                f"[补充卡](补充卡/{n}.json)　专属参数为{'、'.join(m['controls'])}。",
                "",
                "| 编号 | 主卡 | 子分类 | 别名 | 对象 | 基础编号或组件 |",
                "|---|---|---|---|---|---|",
            ]
        )
        review.extend([header, "", "| 编号 | 技巧 | 状态 | 复核重点 |", "|---|---|---|---|"])
        for k in keys:
            x = out[k]
            g = x["granularity"]
            t = g["type"]
            rev = x["review"]
            path = paths[k].as_posix()
            base = k if t == "AtomicTechnique" else g.get("base_id", "")
            refs = g.get("components", [])
            note = (
                "、".join(refs)
                or "、".join(f"{a}={v}" for a, v in g.get("preset", {}).items())
                or g.get("reason", "")
            )
            item = f"[{x['name']}](../{quote(path, safe='/')})"
            intro.append(
                f"| {k} | {item} | {x['subcategory']} | {'、'.join(x['aliases']) or '—'} | {KINDS[t]} | {g.get('base_id') or '、'.join(refs) or '—'} |"
            )
            review.append(f"| {k} | {item} | {rev['status']} | {rev['check']} |")
            ids.append(
                [
                    k,
                    x["name"],
                    category,
                    x["subcategory"],
                    t,
                    base,
                    note,
                    "、".join(x["combination_ids"]),
                    rev["status"],
                    path,
                ]
            )
            for dim, values in x["tags"].items():
                for tag in values:
                    tags[dim, tag].append(k)
        intro.append("")
        review.append("")
    label_rows = [["维度字段", "标准词", "上位分类", "L1使用数", "引用ID"]]
    for d in DIMS:
        for dim, tag in sorted(tags):
            if d == dim:
                ks = tags[dim, tag]
                label_rows.append([dim, tag, cards.vocab.entries[dim, tag][0], len(ks), "、".join(ks)])
    return {
        "基础索引.md": "\n".join(intro),
        "专业复核清单.md": "\n".join(review),
        "第三阶段标签清单.tsv": tsv(label_rows),
        "第四阶段技巧ID.tsv": tsv(ids),
        "AtomicTechnique.schema.json": json.dumps(schema(classes), ensure_ascii=False, indent=2) + "\n",
    }


def check_outputs(out, classes, db, update=False, strict=False, root=ROOT):
    for file, body in artifacts(out, classes, db).items():
        path = root / file
        if update:
            path.write_text(body, encoding="utf-8")
        require(
            path.exists() and path.read_text(encoding="utf-8") == body, f"{file} 过期，请执行 --更新索引"
        )
    kinds = Counter(x["granularity"]["type"] for x in out.values())
    print("L1 结构校验通过。" + "，".join(f"{KINDS[t]} {kinds[t]}" for t in ROLES) + "。")
    status = Counter(x["review"]["status"] for x in out.values())
    print(
        "专业内容复核结果。"
        + "，".join(f"{s} {status[s]}" for s in ("已专业复核", "待专业复核", "需修订"))
        + "。详见原子技巧标准/专业复核清单.md。"
    )
    require(not strict or status["已专业复核"] == len(out), "仍有未完成专业复核的卡片")
