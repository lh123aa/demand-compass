#!/usr/bin/env python3
"""Record a learning (踩坑记录) for the demand-compass skill.

Examples:
    # 记一条
    python3 scripts/log_learning.py --stage S1 --key fb-new-post-pending \
        --symptom "新账号在 FB 群发帖被管理员审核拦截" \
        --cause "公开群对新成员开启发帖审核" \
        --fix "先在热门帖评论区提问；待审帖 48h 后复查"

    # 标记已修复
    python3 scripts/log_learning.py --mark-fixed L-20261230-001

    # 查看
    python3 scripts/log_learning.py --list
"""
import argparse
import datetime as _dt
import json
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
LEARNINGS_FILE = SKILL_DIR / "learnings" / "learnings.jsonl"


def load_records():
    if not LEARNINGS_FILE.exists():
        return []
    records = []
    with LEARNINGS_FILE.open(encoding="utf-8") as fh:
        for i, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as exc:
                print(f"[!] learnings.jsonl 第 {i} 行不是合法 JSON: {exc}", file=sys.stderr)
    return records


def save_records(records):
    LEARNINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LEARNINGS_FILE.open("w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def next_id(records, today):
    prefix = f"L-{today.strftime('%Y%m%d')}-"
    nums = []
    for r in records:
        rid = r.get("id", "")
        if rid.startswith(prefix):
            try:
                nums.append(int(rid.rsplit("-", 1)[1]))
            except ValueError:
                pass
    return f"{prefix}{(max(nums) + 1) if nums else 1:03d}"


def cmd_list(records):
    if not records:
        print("（还没有 learning 记录）")
        return 0
    print(f"{'ID':<20} {'STAGE':<4} {'REC':<4} {'STATUS':<8} KEY")
    for r in records:
        print(f"{r.get('id',''):<20} {r.get('stage',''):<4} {r.get('recurrence',1):<4} "
              f"{r.get('status',''):<8} {r.get('key','')}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--stage", help="阶段：S0..S8 或 GLOBAL")
    p.add_argument("--key", help="问题指纹 slug，如 fb-new-post-pending")
    p.add_argument("--symptom", help="现象（一句话）")
    p.add_argument("--cause", default="", help="原因")
    p.add_argument("--fix", default="", help="修法 / 下次怎么做")
    p.add_argument("--evidence", default="", help="证据链接 / run 目录路径")
    p.add_argument("--status", default="open",
                   choices=["open", "fixed", "wontfix", "known"], help="初始状态，默认 open")
    p.add_argument("--changed-files", nargs="*", default=[], help="改了哪些技能文件")
    p.add_argument("--mark-fixed", metavar="ID", help="把某条标记为 fixed")
    p.add_argument("--mark-wontfix", metavar="ID", help="把某条标记为 wontfix")
    p.add_argument("--list", action="store_true", help="列出所有记录")
    p.add_argument("--stats", action="store_true", help="统计")
    args = p.parse_args()

    records = load_records()

    if args.list:
        return cmd_list(records)

    if args.stats:
        by_status = {}
        for r in records:
            by_status[r.get("status", "?")] = by_status.get(r.get("status", "?"), 0) + 1
        print(f"总记录: {len(records)} | {by_status}")
        repeats = sorted({r.get("key") for r in records if r.get("recurrence", 1) >= 2})
        print("重复出现(≥2)的 key:", ", ".join(repeats) if repeats else "无")
        return 0

    if args.mark_fixed or args.mark_wontfix:
        target = args.mark_fixed or args.mark_wontfix
        new_status = "fixed" if args.mark_fixed else "wontfix"
        hit = False
        for r in records:
            if r.get("id") == target:
                r["status"] = new_status
                r["fixed_date"] = _dt.date.today().isoformat()
                hit = True
        if not hit:
            print(f"[x] 找不到 {target}", file=sys.stderr)
            return 1
        save_records(records)
        print(f"[ok] {target} -> {new_status}")
        return 0

    # new record
    missing = [k for k in ("stage", "key", "symptom") if not getattr(args, k)]
    if missing:
        print(f"[x] 缺少必填参数: {', '.join('--' + m for m in missing)}", file=sys.stderr)
        return 2

    today = _dt.date.today()
    same_key = [r for r in records if r.get("key") == args.key]
    recurrence = len(same_key) + 1
    rec = {
        "id": next_id(records, today),
        "date": today.isoformat(),
        "stage": args.stage,
        "key": args.key,
        "symptom": args.symptom,
        "cause": args.cause,
        "fix": args.fix,
        "status": args.status,
        "recurrence": recurrence,
        "evidence": args.evidence,
        "changed_files": args.changed_files,
    }
    records.append(rec)
    save_records(records)

    print(f"[ok] 已记录 {rec['id']}  key={rec['key']}  recurrence={recurrence}")
    if recurrence >= 2:
        print("=" * 60)
        print(f"⚠️  同一问题已出现 {recurrence} 次：按 SKILL.md「自迭代协议」必须升级技能——")
        print("    1) 改 SKILL.md / references / templates / scripts 里对应的那一处")
        print("    2) python3 scripts/bump_version.py --level patch --note \"...\"")
        print("    3) python3 scripts/self_check.py   (必须全绿)")
        print("    4) git add -A && git commit -m \"fix(skill): ...\" && git push")
        print("    5) python3 scripts/log_learning.py --mark-fixed " + rec["id"])
        print("=" * 60)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())