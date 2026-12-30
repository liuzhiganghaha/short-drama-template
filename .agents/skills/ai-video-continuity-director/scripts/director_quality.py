"""只报告需要复读的文字证据，不代签导演质量。"""
from collections import Counter
import re
from statistics import median

from director_cards import CAMERA

FIELDS = ["第一帧画面", "画面演变", *CAMERA, "声音", "剪辑切点"]
# 姓氏后紧跟身体部位、方位等片段，同时排除本身就是姓名的写法。
def shorthand(rows):
    names = set()
    for row in rows:
        names.update(row.get("入画主体", "").split("、") if "入画主体" in row else [])
        names.update(re.findall(r"(?m)^>\s*([\u4e00-\u9fff]{2,4})(?:（画外）)?：", row["画面演变"]))
        names.update(re.findall(r"(?m)^\*\*([\u4e00-\u9fff]{2,4})（画[^，）]*(?:，面部特写)?）", row.get("第一帧画面","")))
    initials = "".join(sorted({n[0] for n in names if n not in {"来宾","宾客","众人","客人"}}))
    if not initials:
        return re.compile(r"(?!)")
    return re.compile(rf"(?!(?:{'|'.join(sorted(names))}))[{initials}](?:左|右|脸|肩|手|掌|指|膝|腕|背|头|侧|身|颈|眼|臂|髋|鬓|耳|腰|低眼|起身)|(?:望|看向|仰向|朝向)[{initials}](?=[。，、]|$)")


PACKED = re.compile(r"(?:白|银|黑|红|蓝|灰|粉|紫|绿|黄)(?:缎|纱)?(?:单肩|抹胸|吊带|西装|衬衫|外套)、?(?:盘发|卷发|长发|短发)")


def prose(row, key):
    value = re.sub(r"(?m)^>.*$", "", row.get(key,""))
    return re.sub(r"\*\*.*?\*\*|[\s。，、：；！？]", "", value)

def review(rows):
    rows = list(rows)
    fragment = shorthand(rows)
    for row in rows:
        n = row["编号"]
        for field in FIELDS:
            value = re.sub(r"(?m)^>.*$", "", row.get(field,""))
            match = fragment.search(value) or PACKED.search(value)
            if match:
                yield f"镜头{n} {field} 疑似速记「{match[0]}」，核对全名、动作归属及完整语句"
        thin = [k for k in [*CAMERA, "声音", "剪辑切点"] if len(prose(row,k)) <= 12]
        if len(thin) >= 5:
            yield f"镜头{n} 多栏同时简写（{'、'.join(thin)}），复排观察位置、声源和切出状态"
        # 仅提示显式省略，避免要求静镜、空镜机械填满五项。
        evolution = re.sub(r"(?m)^>.*$", "", row["画面演变"])
        if re.search(r"(?:详见|参见|见|同|参考|按)[「【]?(?:运镜|摄影与灯光|机位与角度|构图与焦点|光影|剪辑切点)(?:栏|节|部分|说明|[」】。，、]|$)|^\s*(?:同上|略|接上镜)[。\s]*$", evolution):
            yield f"镜头{n} 画面演变 疑似省略过程，按动作和切点复放，核对五项变化和跨镜情绪"
        frame = row.get("第一帧画面","")
        if frame.count("**情绪与表情：**") >= 2 and len(prose(row,FIELDS[0])) < 150:
            yield f"镜头{n} 第一帧画面 多人描述集中压缩，逐人复原距离、接触和表情"
        if len(prose(row,"画面演变")) < 30 and row["画面演变"].count(">") >= 2:
            yield f"镜头{n} 画面演变 对话密集，核实听者反馈和说者调整"
    for key in FIELDS:
        counts = Counter(prose(r,key) for r in rows)
        for value,count in counts.items():
            if value and count >= 3:
                ns = "、".join(r["编号"] for r in rows if prose(r,key)==value)
                yield f"镜头{ns} {key} 重复相同描述，核对是否确实共用"
    if len(rows) >= 12:
        size = len(rows)//3
        def typical(group, field):
            return median(len(prose(r,field)) for r in group)
        dropped = [k for k in FIELDS if typical(rows[-size:],k) < .6*typical(rows[:size],k)]
        if len(dropped) >= 3:
            yield f"镜头{rows[-size]['编号']}起 后段多栏篇幅明显下降（{'、'.join(dropped)}），核对是否漏写"
