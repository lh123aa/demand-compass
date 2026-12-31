#!/usr/bin/env python3
"""Create a new demand-compass run directory from templates.

Usage:
    python3 scripts/new_run.py --name gout --out ./runs
"""
import argparse
import datetime as _dt
import re
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = SKILL_DIR / "templates"


def slugify(text: str) -> str:
    text = text.strip().lower()
    text = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", text)
    text = re.sub(r"-{2,}", "-", text).strip("-")
    return text or "run"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True, help="项目代号 / slug，如 gout")
    parser.add_argument("--out", default=".", help="输出目录（默认当前目录）")
    parser.add_argument("--date", default=_dt.date.today().isoformat(),
                        help="日期，默认今天 YYYY-MM-DD")
    parser.add_argument("--force", action="store_true", help="覆盖已有 run 目录")
    args = parser.parse_args()

    slug = slugify(args.name)
    run_dir = Path(args.out).expanduser().resolve() / slug

    if run_dir.exists() and not args.force:
        print(f"[x] {run_dir} 已存在。换一个名字，或加 --force 覆盖。", file=sys.stderr)
        return 1

    if not TEMPLATES_DIR.is_dir():
        print(f"[x] 找不到模板目录: {TEMPLATES_DIR}", file=sys.stderr)
        return 1

    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "evidence" / "social").mkdir(parents=True, exist_ok=True)
    (run_dir / "evidence" / "competitors").mkdir(parents=True, exist_ok=True)

    replaced = {"{{name}}": args.name, "{{date}}": args.date}
    created = []
    for tpl in sorted(TEMPLATES_DIR.glob("*.md")):
        text = tpl.read_text(encoding="utf-8")
        for k, v in replaced.items():
            text = text.replace(k, v)
        dest = run_dir / tpl.name
        dest.write_text(text, encoding="utf-8")
        created.append(dest.name)

    print(f"[ok] 已创建 run 目录: {run_dir}")
    for name in created:
        print(f"     - {name}")
    print("     - evidence/social/")
    print("     - evidence/competitors/")

    # v1.1.0：同时写一份 run.json 台账（阶段 / Gate / 观察窗 / 下次复查）
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import run_state  # noqa: E402

    run_state.save(run_dir, run_state.new_state(slug, args.date))
    print("     - run.json（状态台账）")
    print("下一步：从 00-brief.md 开始，按 SKILL.md 的 S0→S8 走；")
    print("        S1 发帖后：run_state.py set --run <dir> --stage S1 --window-start <ISO> --window-hours 24 --next-check <ISO>");
    print("        Gate 判定：check_gate.py --run <dir>；遇到问题随时运行 scripts/log_learning.py 记一条 learning。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())