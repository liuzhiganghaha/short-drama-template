"""按排演选定的接点装配分组稿，正文只从原稿切取。"""
import argparse
import json
import math
import sys
from pathlib import Path


def positive(value, label):
    if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
        raise ValueError(f"{label}须为有限正数")
    return value


def note(group, key, number):
    value = group.get(key)
    if not isinstance(value, str) or not value.strip() or len(value.splitlines()) != 1:
        raise ValueError(f"第{number}组的“{key}”须为一段非空单行文字")
    return value.strip()


def assemble(source, plan):
    if not isinstance(plan, dict):
        raise ValueError("请提供含分组的方案")
    groups = plan.get("分组")
    if not isinstance(groups, list) or not groups:
        raise ValueError("需要至少一组")
    limit = positive(plan.get("上限秒", 15), "上限秒")
    lines = source.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))

    first = plan.get("正文起行", 1)
    if type(first) is not int or not 1 <= first <= len(lines):
        raise ValueError("正文起行超出原文")
    cursor = offsets[first - 1]
    output = [source[:cursor]]
    if cursor:
        output.append("\n" if source[:cursor].endswith("\n") else "\n\n")
    for i, group in enumerate(groups, 1):
        if not isinstance(group, dict):
            raise ValueError(f"第{i}组格式有误")
        last = i == len(groups)
        n = group.get("至行", len(lines) if last else None)
        if type(n) is not int or not first <= n <= len(lines):
            raise ValueError(f"第{i}组至行无效")
        end = offsets[n]
        if "止于" in group:
            marker = note(group, "止于", i)
            line = lines[n - 1]
            pos = line.find(marker)
            if pos < 0 or line.find(marker, pos + 1) >= 0:
                raise ValueError(f"第{i}组的行内接点没有唯一匹配，请核对原文")
            end = offsets[n - 1] + pos + len(marker)
        if not source[cursor:end].strip():
            raise ValueError(f"第{i}组为空或边界倒退")
        duration = positive(group.get("预计秒"), f"第{i}组预计秒")
        title = f"### 第{i:02d}组｜预计 {duration} 秒"
        if duration > limit:
            title += f"｜超限（{note(group, '超限原因', i)}）"
        output.extend([title, "\n\n", source[cursor:end]])
        cursor = end
        if last:
            if "此刻" in group or "下组" in group:
                raise ValueError("末组不设出向接点")
            if source[cursor:].strip():
                raise ValueError("末组未覆盖到原文结尾")
            output.append(source[cursor:])
        else:
            state = note(group, "此刻", i)
            following = note(group, "下组", i)
            output.append(
                f"\n\n> **组间接点 {i:02d} → {i+1:02d}**\n>\n"
                f"> **此刻**　{state}\n>\n> **下组**　{following}\n\n"
            )
    return "".join(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, metavar="原稿")
    parser.add_argument("output", type=Path, metavar="新分组稿")
    args = parser.parse_args()
    try:
        data = args.source.read_bytes()
        result = assemble(data.decode("utf-8-sig"), json.load(sys.stdin))
        encoding = "utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8"
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("xb") as dest:
            dest.write(result.encode(encoding))
    except FileExistsError:
        parser.error("输出已存在，请另选文件名")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
