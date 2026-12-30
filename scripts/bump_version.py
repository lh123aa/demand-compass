#!/usr/bin/env python3
"""Bump the skill version (VERSION + CHANGELOG.md) in one step.

Usage:
    python3 scripts/bump_version.py --level patch --note "FB 新号待审 → 加进 playbook"
"""
import argparse
import datetime as _dt
import re
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
VERSION_FILE = SKILL_DIR / "VERSION"
CHANGELOG_FILE = SKILL_DIR / "CHANGELOG.md"
SEMVER = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


def bump(version: str, level: str) -> str:
    m = SEMVER.match(version.strip())
    if not m:
        raise ValueError(f"VERSION 不是 x.y.z 格式: {version!r}")
    major, minor, patch = (int(x) for x in m.groups())
    if level == "major":
        return f"{major + 1}.0.0"
    if level == "minor":
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--level", default="patch", choices=["major", "minor", "patch"])
    p.add_argument("--note", required=True, help="这一版改了什么（一句话）")
    p.add_argument("--date", default=_dt.date.today().isoformat())
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()

    if not VERSION_FILE.exists():
        print(f"[x] 找不到 {VERSION_FILE}", file=sys.stderr)
        return 1

    old = VERSION_FILE.read_text(encoding="utf-8").strip()
    try:
        new = bump(old, args.level)
    except ValueError as exc:
        print(f"[x] {exc}", file=sys.stderr)
        return 1

    changelog = CHANGELOG_FILE.read_text(encoding="utf-8") if CHANGELOG_FILE.exists() else "# Changelog\n"
    entry = f"## [{new}] - {args.date}\n- {args.note}\n"

    lines = changelog.splitlines(keepends=True)
    insert_at = None
    for i, line in enumerate(lines):
        if line.startswith("## ["):
            insert_at = i
            break
    if insert_at is None:
        text = changelog.rstrip("\n") + "\n\n" + entry
    else:
        # blank line before entry for readability
        prefix = "".join(lines[:insert_at])
        if not prefix.endswith("\n\n"):
            prefix = prefix.rstrip("\n") + "\n\n"
        text = prefix + entry + "\n" + "".join(lines[insert_at:])

    if args.dry_run:
        print(f"[dry-run] {old} -> {new}")
        print(entry)
        return 0

    VERSION_FILE.write_text(new + "\n", encoding="utf-8")
    CHANGELOG_FILE.write_text(text, encoding="utf-8")
    print(f"[ok] VERSION {old} -> {new}")
    print(f"[ok] CHANGELOG.md 顶部追加: ## [{new}] - {args.date}")
    print("提示：接着跑 python3 scripts/self_check.py 确认全绿，再 commit & push。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())