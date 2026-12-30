#!/usr/bin/env python3
"""trace_refs.py — 证据链追溯校验：02–08 引用的 R-编号必须能在 01 §4 的回复证据表里找到。

用法：
    python3 scripts/trace_refs.py --run runs/gout
    python3 scripts/trace_refs.py --run runs/gout --json

读什么：
    · 01 §4「回复证据」表的「ID」列 → 合法的 R-编号集合（R-01 和 R-1 视为同一个）
    · run 目录下已存在的 02–08 md → 正文里的 `R-<数字>` 引用

判定：
    悬空引用 = 02–08 引用了 01 §4 里没有的 R-编号 → 违规（exit 1）
    未被引用 = 01 §4 有、但 02–08 从没引用的 R-编号 → 只提示，不算错

为什么：原则 1「证据优先」——结论必须能追到原话；追不到的编号说明证据是编的。
check_run.py 的 E8 也会调用这里（悬空引用记为错误）。

退出码：0 无悬空引用；1 有悬空引用 / 找不到 01；2 参数错误。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_gate  # noqa: E402

SOCIAL01 = "01-social-validation.md"
SCAN_FILES = [
    "02-pain-map.md", "03-market.md", "04-competitors.md", "05-wedge.md",
    "06-offer-test.md", "07-PRD.md", "08-decision-retro.md",
]
REF_RE = re.compile(r"R-(\d+)")


def fmt(num: int) -> str:
    return f"R-{num:02d}"


def defined_ids(run_dir) -> set:
    """读 01 §4 回复证据表的「ID」列 → {int}。"""
    p01 = Path(run_dir) / SOCIAL01
    if not p01.is_file():
        raise FileNotFoundError(f"找不到 {p01}")
    text = p01.read_text(encoding="utf-8")
    header, rows = check_gate._table_rows(check_gate._section_lines(text, "4"))
    id_i = check_gate._col(header, "ID")
    if id_i is None:
        return set()
    ids = set()
    for r in rows:
        if id_i < len(r):
            m = REF_RE.search(r[id_i])
            if m:
                ids.add(int(m.group(1)))
    return ids


def referenced(run_dir) -> dict:
    """扫 02–08 里的 R-编号引用 → {文件名: {int: 次数}}（没引用的文件不出现）。"""
    run_dir = Path(run_dir)
    by_file = {}
    for name in SCAN_FILES:
        p = run_dir / name
        if not p.is_file():
            continue
        hits = {}
        for m in REF_RE.finditer(p.read_text(encoding="utf-8")):
            n = int(m.group(1))
            hits[n] = hits.get(n, 0) + 1
        if hits:
            by_file[name] = hits
    return by_file


def inspect(run_dir) -> dict:
    """核对 02–08 的 R-编号引用与 01 §4 定义的编号是否对得上。"""
    run_dir = Path(run_dir)
    defined = defined_ids(run_dir)
    by_file = referenced(run_dir)

    counts, dangling, referenced_ids = {}, [], set()
    for name, hits in by_file.items():
        for n in sorted(hits):
            referenced_ids.add(n)
            counts[n] = counts.get(n, 0) + hits[n]
            if n not in defined:
                dangling.append({"file": name, "id": fmt(n)})

    return {
        "run": str(run_dir),
        "defined": [fmt(n) for n in sorted(defined)],
        "defined_count": len(defined),
        "referenced": {fmt(n): c for n, c in sorted(counts.items())},
        "by_file": {name: {fmt(n): c for n, c in sorted(hits.items())} for name, hits in by_file.items()},
        "dangling": dangling,
        "unused": [fmt(n) for n in sorted(defined - referenced_ids)],
        "verdict": "OK" if not dangling else "DANGLING",
    }


def _print_human(res: dict, name: str) -> None:
    print(f"== 证据追溯 · {name} ==")
    d = res["defined"]
    print(f"01 §4 定义 R-编号 {res['defined_count']} 个" + (f"（{d[0]} ~ {d[-1]}）" if d else ""))
    if res["referenced"]:
        print("02–08 引用：" + " · ".join(f"{k}×{v}" for k, v in res["referenced"].items()))
    else:
        print("02–08 还没有引用任何 R-编号")
    if res["dangling"]:
        print(f"悬空引用 {len(res['dangling'])} 处：")
        for item in res["dangling"]:
            print(f"  - {item['file']}：{item['id']} 不在 01 §4 里")
    else:
        print("悬空引用：0")
    if res["unused"]:
        print("未被引用（有证据没被用到，只提示）：" + "、".join(res["unused"]))
    if res["verdict"] == "OK":
        print("✅ 证据链追溯通过")
    else:
        print("❌ 有悬空引用：改成 01 §4 里存在的 R-编号，或先把证据记进 01 §4")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run", required=True, help="run 目录（含 01-social-validation.md）")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    run_dir = Path(args.run).expanduser().resolve()
    try:
        res = inspect(run_dir)
    except FileNotFoundError as exc:
        print(f"[x] {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        _print_human(res, run_dir.name)
    return 0 if res["verdict"] == "OK" else 1


if __name__ == "__main__":
    raise SystemExit(main())
