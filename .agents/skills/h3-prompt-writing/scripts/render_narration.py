"""渲染导演口述转写稿。共享 Prep 英文模板，校验成功才写入新稿。"""
import argparse
from pathlib import Path
import re
import subprocess
import sys
from tempfile import NamedTemporaryFile

PREP = Path(__file__).resolve().parents[2] / "h3-director-prep" / "scripts"
sys.path.insert(0, str(PREP))
from render_fixed import render, templates


def expand(draft):
    """根据已判明的角色补齐无需导演再提供参数的模板位置。"""
    block = re.search(r"^```text\n(.*?)\n```", draft, re.M | re.S)
    if not block:
        raise ValueError("缺少 text 提示词块")
    text = block[1]
    pano = re.search(r"{{pano\s*\|\s*(<Picture \d+>)\s*\|", text)
    story = re.search(r"{{story\s*\|\s*(<Picture \d+>)\s*\|", text)
    if story and pano and story[1] == pano[1]:
        raise ValueError("剧情首帧与站位参考不能共用图号")
    if pano:
        if "{{pano_keep" not in text:
            where = text.index("detailed_description:")
            ret = text[:where].rstrip()
            if "retention_analysis:" not in ret:
                raise ValueError("缺少保留项")
            pos = re.search(r"^<Audio \d+>", ret[ret.index("retention_analysis:"):], re.M)
            offset = ret.index("retention_analysis:") + pos.start() if pos else len(ret)
            text = (ret[:offset].rstrip() + "\n{{pano_keep|" + pano[1] + "}}\n"
                    + ret[offset:].lstrip() + "\n" + text[where:])
        if "{{contrast}}" not in text and templates["contrast"] not in text:
            text = text.replace("detailed_description:\n", "detailed_description:\n{{contrast}}\n", 1)
    if story and "{{goal" not in text:
        duration = re.search(r"总时长[：:]\s*(\d+)\s*秒", draft)
        if not duration:
            raise ValueError("缺少总时长")
        timeline = text.split("detailed_description:", 1)[-1].split("overall_soundscape:", 1)[0]
        count = len(re.findall(r"^(?:\[Shot \d+\]|{{first\||{{tail\|)", timeline, re.M))
        key = "goal_audio" if "voice-timbre reference" in text else "goal"
        start = "{{%s|%s|%d shot%s|%s}} " % (key, duration[1], count, "s" if count != 1 else "", story[1])
        text = text.replace("summary:\n", "summary:\n" + start, 1)
    return draft[:block.start(1)] + render(text) + draft[block.end(1):]


def publish(source, output):
    if output.exists():
        raise FileExistsError(f"目标已存在，请另存新版本 {output}")
    draft = source.read_text(encoding="utf8")
    body = expand(draft)
    rows = re.findall(r"^\|\s*(Picture \d+|Audio \d+)\s*\|\s*`([^`]+)`", body, re.M)
    for label, link in rows:
        if not (output.parent / link).is_file():
            raise ValueError(f"{label} 素材缺失 {link}")
    # 在目标同级验证，保持每个相对路径不变。绝不覆盖既有成稿。
    with NamedTemporaryFile(dir=output.parent, suffix=".md", mode="w", encoding="utf8") as tmp:
        tmp.write(body)
        tmp.flush()
        subprocess.run([sys.executable, "-B", str(PREP / "check_h3_prompt.py"), tmp.name], check=True)
    with output.open("x", encoding="utf8") as out:
        out.write(body)
    print("已生成", output)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    try:
        publish(args.source, args.output)
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError) as exc:
        cli.error(str(exc))
