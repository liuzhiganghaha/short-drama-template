"""读取当前工作阶段的专业参考正文。只读文件，不访问项目素材、视频或网络。"""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "references"
DOCS = {
    "分组": "剧情分组与时长规划.md",
    "衔接": "跨组衔接与尾帧规划.md",
    "表演": "演员表演与情绪调度.md",
    "摄影": "镜头语言与连续调度.md",
    "运镜": "长镜头与多场景运镜.md",
    "估时": "时长核算与超限处理.md",
    "示例": "口述示例.md",
}
STAGES = {"规划": ("分组", "衔接"), **{k: (k,) for k in DOCS}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stages", nargs="+", choices=STAGES, help="按本次需要选择，可合并同阶段资料")
    args = parser.parse_args()
    if "估时" in args.stages and set(args.stages) != {"估时"}:
        parser.error("拍法确定后单独读取估时规则。")
    if "规划" in args.stages and set(args.stages) - {"规划", "分组", "衔接"}:
        parser.error("拍摄规划只读分组与衔接，进入口述阶段后单独读取其他资料。")
    for key in dict.fromkeys(k for stage in args.stages for k in STAGES[stage]):
        path = ROOT / DOCS[key]
        try:
            body = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            parser.error(f"无法读取 {path}，{exc}")
        if not body.strip():
            parser.error(f"参考文档为空，{path}")
        print(f"【参考开始 · {path.name}】\n{body.rstrip()}\n【参考结束 · {path.name}】")


if __name__ == "__main__":
    main()
