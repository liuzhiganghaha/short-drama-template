"""从项目根或其他目录运行，核原件、导览链接、命令行和冷启动。"""

import hashlib, json, re, shlex, subprocess, sys, time, tempfile, shutil
from pathlib import Path
from urllib.parse import unquote

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
LIB = ROOT / "导演武器库"
ENTRY = LIB / "找拍法.py"


def verify():
    original = json.loads((HERE / "原库.json").read_text())
    delta = [
        k
        for k, h in original.items()
        if not (ROOT / k).exists() or hashlib.sha256((ROOT / k).read_bytes()).hexdigest() != h
    ]
    assert delta == ["导演武器库/README.md"], delta
    links = 0
    for page in [LIB / "README.md", LIB / "创作检索/维护.md", *(LIB / "按创作问题查").glob("*.md")]:
        for link in re.findall(r"\]\(([^)]+)\)", page.read_text()):
            if link.startswith(("https://", "#")):
                continue
            assert (page.parent / unquote(link.split("#")[0])).exists(), (str(page), link)
            links += 1
    calls = []
    for line in (LIB / "按创作问题查/README.md").read_text().splitlines():
        if not line.startswith("python3 "):
            continue
        start = time.perf_counter()
        p = subprocess.run(
            [sys.executable, *shlex.split(line)[1:]],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        assert p.stdout.strip()
        calls.append(
            dict(
                命令=line,
                首项=next((s for s in p.stdout.splitlines() if s.startswith("1. ")), ""),
                毫秒=round((time.perf_counter() - start) * 1000),
            )
        )
    batch = subprocess.run(
        [sys.executable, "-B", str(ENTRY), "--批量", "-"],
        input="她听见笑声，停住脚\n她看清了两枚戒指\n",
        capture_output=True,
        text=True,
        check=True,
    )
    ids = [json.loads(v)["建议"][0]["编号"] for v in batch.stdout.splitlines()]
    assert len(ids) == 2, ids
    with tempfile.TemporaryDirectory() as d:
        dest = Path(d) / "别处 空格/导演武器库"
        shutil.copytree(LIB, dest, ignore=shutil.ignore_patterns("缓存", ".ruff_cache", "__pycache__"))
        p = subprocess.run(
            [
                sys.executable,
                "-B",
                str(dest / "找拍法.py"),
                "--轻量",
                "--结构",
                "她下意识地多拿了一双筷子",
            ],
            cwd=d,
            text=True,
            capture_output=True,
            check=True,
        )
        assert json.loads(p.stdout)["建议"][0]["编号"].startswith(("MIX_007", "USE_007"))
    return dict(
        原文件=len(original),
        变化=delta,
        本地链接=links,
        入口复验=calls,
        批量首选=ids,
        无缓存独立复制="通过",
    )


if __name__ == "__main__":
    result = verify()
    (HERE / "交付核对.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print("通过，核对", len(result["入口复验"]), "条命令")
