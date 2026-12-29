"""按源片验收正戏和站位。只读视频和截帧记录，供导演交接使用。"""
import argparse
import hashlib
import json
from pathlib import Path
import re

FIELDS = ("机位与地标", "人物与接触", "道具与归属")
THRESHOLD = 5.0  # 8 位 BGR 各通道相对于首个站位帧的平均绝对差，用于拦截明显运动


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def inspect(video, cut, group, picture=None):
    try:
        import cv2
    except ImportError as exc:
        raise ValueError("缺 OpenCV，无法核对实片") from exc
    if not re.fullmatch(r"\d{2}[A-Z]+", group) or not re.search(
            r"(?<![A-Za-z0-9])" + group + r"(?![A-Za-z0-9])", video.stem):
        raise ValueError("来源组与视频名不符")
    if type(cut) is not int or cut < 0:
        raise ValueError("切点必须是从零开始的帧号，无站位填 0")
    cap = cv2.VideoCapture(str(video))
    n, worst, last = 0, 0., None
    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if n == cut:
                start = frame
            if cut and n > cut:
                diff = sum(cv2.mean(cv2.absdiff(frame, start))[:3]) / 3
                worst = max(worst, diff)
            n += 1
            last = frame
    finally:
        cap.release()
    if not fps or n < 3 or (cut and (cut < 3 or n-cut < 3)):
        raise ValueError("视频不可读或正戏、站位切点越界")
    if picture:
        image = cv2.imread(str(picture))
        if image is None or image.shape != last.shape or cv2.norm(image, last, cv2.NORM_INF):
            raise ValueError("全景图像与源片末帧不一致")
    return {"来源组": group, "源片": video.name, "源片摘要": digest(video), "总帧数": n,
            "帧率": round(fps, 4), "站位起帧": cut, "站位最大平均差": round(worst, 3)}


def samples(info):
    cut, n = info["站位起帧"], info["总帧数"]
    end = (cut or n)-1
    result = {"正戏": [0, end//2, end]}
    if cut:
        result["站位"] = [cut, (cut+n-1)//2, n-1]
    return result


def template(info):
    return {"片源": info, **{section: {"结论": "待核", "帧证": {
        str(i): {field: "" for field in FIELDS} for i in indices}}
        for section, indices in samples(info).items()}}


def problems(info, report):
    if not isinstance(report, dict) or report.get("片源") != info:
        return ["片源、帧号或检测结果与验收记录不一致"]
    errors = []
    for section, indices in samples(info).items():
        part = report.get(section)
        if not isinstance(part, dict) or not isinstance(part.get("帧证"), dict):
            errors.append(section + "缺验收记录")
            continue
        if part.get("结论") != "通过":
            errors.append(section + "未通过 " + str(part.get("原因", "")))
        seen = set()
        for i in indices:
            evidence = part["帧证"].get(str(i))
            if not isinstance(evidence, dict) or any(
                    not isinstance(evidence.get(k), str) or len(evidence[k].strip()) < 6
                    or re.fullmatch(r"(?:已核|同上|通过|无误|正常|合格|待核|待填|无变化|[。… _-])+", evidence[k])
                    for k in FIELDS):
                errors.append(f"{section}第{i}帧缺具体画面证据")
                continue
            key = tuple(evidence[k].strip() for k in FIELDS)
            if key in seen:
                errors.append(f"{section}第{i}帧需独立核对并写明比较依据")
            seen.add(key)
    if info["站位起帧"]:
        seconds = (info["总帧数"] - info["站位起帧"]) / info["帧率"]
        if abs(seconds - 3) > .2:
            errors.append("站位长度与三秒不符，复核切点")
        if info["站位最大平均差"] > THRESHOLD:
            errors.append("站位画面明显变化，退回检查门扇、人物及机位")
    return errors


def record_path(video):
    return video.parent.parent / "docs" / "成片验收" / (video.name + ".json")


def load_report(video):
    path = record_path(video)
    if not path.is_file():
        raise ValueError("没有成片验收记录 " + video.name)
    return json.loads(path.read_text(encoding="utf-8"))


def verify_reference(plan, picture, group, usage, origin):
    """只在实际引用全景站位时调用，待截路径不算已批准。"""
    root = plan.resolve().parent.parent
    if not picture.is_relative_to((root / "参考帧").resolve()) or not picture.is_file():
        raise ValueError("缺本集全景站位图 " + picture.name)
    source = picture.name.split("_")[0]
    if not group or group == source or not re.search(r"(?<![A-Z0-9])"+re.escape(source)+r"(?![A-Z0-9])", origin):
        raise ValueError("全景站位来源组或使用组不符")
    log = picture.parent / "尾帧记录.jsonl"
    if not log.is_file():
        raise ValueError("缺尾帧记录，不能定位源片")
    entries = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]
    row = next((r for r in reversed(entries) if isinstance(r, dict)
                and isinstance(r.get("全景尾帧"), dict) and r["全景尾帧"].get("文件") == picture.name), None)
    if not row or row.get("来源组") != source:
        raise ValueError("全景站位图没有对应的截取记录")
    video = Path(row["源片路径"]).resolve()
    if video.parent != (root / "视频").resolve() or video.name != row["视频"]:
        raise ValueError("截取来源须为本集记录的同一视频")
    cut = round(row["尾镜切入秒"] * row["fps"])
    if not cut:
        raise ValueError("全景站位图没有独立切点")
    info = inspect(video, cut, source, picture)
    if (row["总帧数"] != info["总帧数"] or row["全景尾帧"]["帧"] != info["总帧数"]-1
            or abs(row["fps"] - info["帧率"]) > .01):
        raise ValueError("截取帧号、帧率或总帧数不符")
    report = load_report(video)
    # 旧稿已明确批准的单图限用记录与新片通过记录分开，不得扩大用途。
    if isinstance(report, dict) and report.get("旧稿限用"):
        grant = report["旧稿限用"]
        if (set(report) == {"片源", "旧稿限用"} and report["片源"] == info
                and grant["图摘要"] == digest(picture)
                and grant["来源"].endswith("已核三人相对位置")
                and isinstance(grant["使用组"], list)
                and group in grant["使用组"] and usage == grant["用途"]
                and origin == grant["来源"] and grant["范围"] == "仅三人相对位置"):
            return
        raise ValueError("超出原稿已核站位范围，重新验收")
    errors = problems(info, report)
    if errors:
        raise ValueError("；".join(errors))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("group")
    parser.add_argument("--cut", type=int, required=True, help="站位首帧，从零起。纯正戏填 0")
    parser.add_argument("--init", action="store_true", help="仅生成待核清单，禁止覆盖")
    args = parser.parse_args()
    video = args.video.resolve()
    if video.parent.name != "视频":
        parser.error("请传本集视频目录中的源片")
    info = inspect(video, args.cut, args.group)
    path = record_path(video)
    if args.init:
        path.parent.mkdir(exist_ok=True, parents=True)
        with path.open("x", encoding="utf-8") as f:
            json.dump(template(info), f, ensure_ascii=False, indent=2)
            f.write("\n")
        print("已生成待核记录，尚未验收", path)
        return
    errors = problems(info, load_report(video))
    if errors:
        parser.error("退回 " + "；".join(errors))
    print("成片验收记录、源片和帧差符合要求", path)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        raise SystemExit("退回 " + str(exc))
