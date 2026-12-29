#!/usr/bin/env python3
"""按集数初始化，支持“新创建初始化”和“剧情结束初始化”两种模式；已有内容不覆盖。只使用 Python 标准库。"""
import argparse
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path


DIRECTORIES = (
    "可拍剧情", "可拍剧情/分场原稿", "可拍剧情/最终稿", "可拍剧情/分组稿",
    "资产", "资产/人物", "资产/场景", "资产/道具", "资产说明",
    "docs", "参考帧", "图片", "seedance_提示词", "h3_提示词", "视频",
    "后期增强", "后期增强/预览", "后期增强/正式",
)

# 全剧共用，位于项目根目录；只检查存在性，不创建、不修改。
KNOWLEDGE_FILE = "剧情知识.md"

# 剧情结束初始化：以下目录的内容移入归档（目录本身保留）；资产说明一并归档。
END_ARCHIVE_DIRECTORIES = (
    "docs", "h3_提示词", "参考帧", "可拍剧情", "资产说明",
    "资产/人物", "资产/场景", "资产/道具",
)
# 视频不进归档，直接清空。
END_DELETE_DIRECTORIES = ("视频",)

ARCHIVE_SUFFIX = "_归档"
CLEAR_MODES = ("移动到归档", "直接删除")
COMPRESS_MODES = ("zip", "不压缩")


def present(path):
    return path.exists() or path.is_symlink()


def remove_path(path):
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)
    else:
        raise OSError(f"无法删除：{path}")


def resolve_target(root, episode, title=None):
    """校验参数并定位集目录；归档目录不参与集目录匹配。"""
    if episode < 1:
        raise ValueError("集数必须是正整数")
    if title is not None and (not title.strip() or any(c in title for c in '/\\\n\r\x00')):
        raise ValueError("剧名不能为空，也不能包含路径分隔符或换行")
    root = Path(root).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError("项目根路径不是目录")
    candidates = []
    titles = {}
    for item in root.iterdir():
        if item.name.endswith(ARCHIVE_SUFFIX) or item.name.endswith(ARCHIVE_SUFFIX + ".zip"):
            continue
        match = re.fullmatch(r"第(\d+)集(?:_(.+))?", item.name)
        if match and int(match[1]) == episode:
            candidates.append(item)
            titles[item] = match[2]
    candidates.sort(key=lambda p: p.name)
    if len(candidates) > 1:
        selected = [p for p in candidates if title and titles[p] == title]
        if len(selected) != 1:
            raise ValueError("同集数存在多个候选目录，请明确选择：" + "、".join(p.name for p in candidates))
        target = selected[0]
    elif candidates:
        target = candidates[0]
        if title and titles[target] != title:
            raise ValueError(f"已有集目录 {target.name} 与提供的剧名不同，请明确使用哪个目录；不会另建或更名")
    else:
        target = root / (f"第{episode}集_{title}" if title else f"第{episode}集")
    return root, target


def initialize_new(root, episode, title=None, dry_run=False):
    root, target = resolve_target(root, episode, title)
    directories = [target] + [target / name for name in DIRECTORIES]
    # 先检查所有冲突，再开始创建，避免普通路径冲突导致部分写入。
    for path in directories:
        if path.is_symlink() or (present(path) and not path.is_dir()):
            raise ValueError(f"目录路径冲突，未修改：{path}")
    result = {"模式": "新创建初始化", "集目录": str(target), "预览": dry_run, "新建": [], "跳过": []}
    for path in directories:
        if present(path):
            result["跳过"].append(str(path))
        else:
            if not dry_run:
                path.mkdir(exist_ok=True)
            result["新建"].append(str(path))
    knowledge = root / KNOWLEDGE_FILE
    if knowledge.is_file():
        knowledge_status = "已存在"
    elif present(knowledge):
        knowledge_status = "路径不是文件"
    else:
        knowledge_status = "缺失"
    result["剧情知识"] = {"路径": str(knowledge), "状态": knowledge_status}
    return result


def verify_zip(zip_path, archive, root):
    expected = {p.relative_to(root).as_posix() for p in archive.rglob("*") if p.is_file()}
    with zipfile.ZipFile(zip_path) as zf:
        actual = set(zf.namelist())
    missing = expected - actual
    if missing:
        raise ValueError("压缩包缺少文件，例如：" + "、".join(sorted(missing)[:3]))


def initialize_end(root, episode, title=None, clear_mode=None, compress="zip", dry_run=False):
    root, target = resolve_target(root, episode, title)
    if clear_mode not in CLEAR_MODES:
        raise ValueError("请选择清空方式：移动到归档 或 直接删除")
    if compress not in COMPRESS_MODES:
        raise ValueError("压缩方式只能是 zip 或 不压缩")
    archive = root / f"{target.name}{ARCHIVE_SUFFIX}"
    zip_path = root / f"{target.name}{ARCHIVE_SUFFIX}.zip" if (clear_mode == "移动到归档" and compress == "zip") else None
    if clear_mode == "移动到归档" and present(archive) and not archive.is_dir():
        raise ValueError(f"归档路径冲突，未修改：{archive}")
    if zip_path is not None and present(zip_path):
        raise ValueError(f"压缩包已存在，未做任何改动：{zip_path}")

    archive_plan = []
    delete_plan = []
    processing = []
    missing = []
    for rel in END_ARCHIVE_DIRECTORIES:
        source = target / rel
        if source.is_symlink() or (present(source) and not source.is_dir()):
            raise ValueError(f"目录路径冲突，未修改：{source}")
        if not source.is_dir():
            missing.append(rel)
            continue
        children = sorted(source.iterdir(), key=lambda p: p.name)
        processing.append({
            "目录": rel,
            "方式": "归档" if clear_mode == "移动到归档" else "删除",
            "条目数": len(children),
        })
        for child in children:
            archive_plan.append((rel, child, archive / rel / child.name))
    for rel in END_DELETE_DIRECTORIES:
        source = target / rel
        if source.is_symlink() or (present(source) and not source.is_dir()):
            raise ValueError(f"目录路径冲突，未修改：{source}")
        if not source.is_dir():
            missing.append(rel)
            continue
        children = sorted(source.iterdir(), key=lambda p: p.name)
        processing.append({"目录": rel, "方式": "清空（不归档）", "条目数": len(children)})
        for child in children:
            delete_plan.append((rel, child))

    # 先检查全部归档目标，避免部分移动后才发现重名。
    if clear_mode == "移动到归档":
        conflicts = [str(dst) for _, _, dst in archive_plan if present(dst)]
        if conflicts:
            shown = "、".join(conflicts[:5]) + ("…" if len(conflicts) > 5 else "")
            raise ValueError(f"归档目标已存在，未做任何改动：{shown}")

    result = {
        "模式": "剧情结束初始化",
        "集目录": str(target),
        "清空方式": clear_mode,
        "预览": dry_run,
        "归档目录": str(archive) if clear_mode == "移动到归档" else None,
        "压缩方式": compress if clear_mode == "移动到归档" else None,
        "压缩包": str(zip_path) if zip_path is not None else None,
        "已删除未压缩归档": False,
        "处理": processing,
        "缺失目录": missing,
    }
    if dry_run:
        return result

    if clear_mode == "移动到归档":
        archive.mkdir(parents=True, exist_ok=True)
        for rel, child, dst in archive_plan:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(child), str(dst))
        if zip_path is not None:
            try:
                created = Path(shutil.make_archive(str(archive), "zip", root_dir=str(root), base_dir=archive.name))
                verify_zip(created, archive, root)
            except (OSError, ValueError, zipfile.BadZipFile) as error:
                bad_zip = zip_path if present(zip_path) else None
                if bad_zip is not None:
                    bad_zip.unlink()
                raise ValueError(f"压缩失败，文件保留在 {archive}，未删除：{error}") from error
            shutil.rmtree(archive)
            result["归档目录"] = None
            result["已删除未压缩归档"] = True
    else:
        for _, child, _ in archive_plan:
            remove_path(child)
    # 视频不归档；放在移动/压缩成功之后清空，归档失败时仍保留视频便于重试。
    for _, child in delete_plan:
        remove_path(child)
    return result


def run(mode, root, episode, title=None, clear_mode=None, compress="zip", dry_run=False):
    if mode == "新创建初始化":
        return initialize_new(root, episode, title, dry_run)
    if mode == "剧情结束初始化":
        return initialize_end(root, episode, title, clear_mode, compress, dry_run)
    raise ValueError("未知模式：" + str(mode))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True, choices=("新创建初始化", "剧情结束初始化"),
                        help="初始化模式；用户未说明时先询问，不要默认")
    parser.add_argument("--root", required=True, help="项目根目录")
    parser.add_argument("--episode", required=True, type=int, help="正整数集数")
    parser.add_argument("--title", help="可选剧名")
    parser.add_argument("--clear", choices=CLEAR_MODES, help="剧情结束初始化必填：移动到归档 或 直接删除")
    parser.add_argument("--compress", choices=COMPRESS_MODES, default="zip",
                        help="移动到归档后的处理：zip 打包并删除未压缩目录（默认），或 不压缩")
    parser.add_argument("--dry-run", action="store_true", help="只列计划，不写文件")
    args = parser.parse_args()
    try:
        if args.mode == "剧情结束初始化" and not args.clear:
            raise ValueError("剧情结束初始化需要先询问用户清空方式，并传 --clear 移动到归档/直接删除")
        result = run(args.mode, args.root, args.episode, args.title, args.clear, args.compress, args.dry_run)
    except (OSError, ValueError) as error:
        print(json.dumps({"成功": False, "错误": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps({"成功": True, **result}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
