#!/usr/bin/env python3
"""collect_social.py — S1 社媒采集回填：把一次采集到的帖子状态 / 新回复写回 01，留快照，并自动判 G1。

只读采集、不自动发帖、不自动评论。采集动作由 Agent 用浏览器（如 cloak-browser）完成，
把结果整理成一个 JSON 交给本脚本回填（可附截图路径，脚本归档到 evidence/social/）。

用法：
    python3 scripts/collect_social.py --run runs/gout --input collected.json
    python3 scripts/collect_social.py --run runs/gout --input collected.json --write
    python3 scripts/collect_social.py --run runs/gout --input collected.json --dry-run

输入 JSON 格式：
    {
      "fetched_at": "2026-12-30T23:15:00+03:00",
      "posts": [
        {"id": "P-04", "status": "已上线", "likes": "2", "comments": "1", "link": "facebook.com/..."}
      ],
      "replies": [
        {"post": "P-03", "author": "Jane Doe", "date": "2026-12-30 23:10",
         "text": "原文…", "translation": "中文…", "codes": "P", "grade": "中",
         "shot": "C:/path/to/shot.png"}
      ]
    }

脚本做什么：
    1. 帖子：按 id 更新 01 §3 发帖记录的 状态 / 赞 / 评论 / 链接
    2. 回复：按（帖子 + 回复人 + 原文前 40 字）去重，新回复追加为 R-xx 行；有 shot 就复制到 evidence/social/
    3. 快照：写一份到 evidence/social/snapshots/collect-<时间>.json
    4. 判定：调用 check_gate.evaluate() 打印 G1 三态；--write 写回 run.json 的 gates.G1

退出码：0 正常；1 文件/目录错误；2 输入 JSON 不合法。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_gate  # noqa: E402
import run_state  # noqa: E402

SOCIAL01 = "01-social-validation.md"


# ---------------------------------------------------------------- markdown 表工具
def _find_section(lines, num):
    """返回 '## <num>.' 标题所在行到下一个 '## ' 的 [start, end) 下标。"""
    start = None
    for i, ln in enumerate(lines):
        if re.match(r"^##\s*" + re.escape(num) + r"\s*[.、．\s]", ln.strip()):
            start = i
            break
    if start is None:
        return None
    for j in range(start + 1, len(lines)):
        if lines[j].lstrip().startswith("## "):
            return (start, j)
    return (start, len(lines))


def _find_table(lines, start, end):
    """在 [start, end) 里找第一块连续以 | 开头的表格，返回 (t_start, t_end) 或 None。"""
    i = start
    while i < end and not lines[i].strip().startswith("|"):
        i += 1
    if i >= end:
        return None
    j = i
    while j < end and lines[j].strip().startswith("|"):
        j += 1
    return (i, j)


def _cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _row(cells):
    return "| " + " | ".join(cells) + " |"


def _col_index(header, *keys):
    for i, h in enumerate(header):
        if any(k in h for k in keys):
            return i
    return None


def _clean_cell(s: str) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ").strip()


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(text).lower()) or "anon"


def _reply_key(post: str, author: str, text: str) -> tuple:
    return (
        str(post).strip().lower(),
        str(author).strip().lower(),
        re.sub(r"\s+", " ", str(text)).strip().lower()[:40],
    )


# ---------------------------------------------------------------- 回填
def load_input(path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("输入 JSON 顶层必须是对象（含 posts / replies 数组）")
    posts = data.get("posts") or []
    replies = data.get("replies") or []
    if not isinstance(posts, list) or not isinstance(replies, list):
        raise ValueError("posts / replies 必须是数组")
    if not posts and not replies:
        raise ValueError("输入里 posts 和 replies 都是空的——没有可回填的数据")
    if not data.get("fetched_at"):
        raise ValueError("缺少 fetched_at（ISO 时间，带时区，如 2026-12-30T23:15:00+03:00）")
    run_state.parse_dt(data["fetched_at"])  # 校验时区
    for i, r in enumerate(replies):
        for k in ("post", "author", "text"):
            if not r.get(k):
                raise ValueError(f"replies[{i}] 缺字段 {k}")
    for i, p in enumerate(posts):
        if not p.get("id"):
            raise ValueError(f"posts[{i}] 缺字段 id")
    return {"fetched_at": data["fetched_at"], "posts": posts, "replies": replies}


def apply_collect(run_dir: Path, payload: dict, dry_run: bool = False) -> dict:
    """回填 01（若 dry_run 只算不写）。返回 summary dict。"""
    p01 = run_dir / SOCIAL01
    if not p01.is_file():
        raise FileNotFoundError(f"找不到 {p01}")
    text = p01.read_text(encoding="utf-8")
    lines = text.splitlines()

    summary = {
        "posts_updated": [],
        "posts_unmatched": [],
        "replies_added": [],
        "replies_skipped": [],
        "shots": [],
        "snapshot": None,
    }
    fetched_at = payload["fetched_at"]
    dt = run_state.parse_dt(fetched_at)
    day = dt.strftime("%Y%m%d")

    # ---- §3 帖子状态
    sec3 = _find_section(lines, "3")
    if sec3 and payload["posts"]:
        t3 = _find_table(lines, *sec3)
        if t3:
            ts, te = t3
            block = lines[ts:te]
            header = _cells(block[0])
            data_rows = [_cells(x) for x in block[2:]]
            idx = {
                "status": _col_index(header, "状态"),
                "likes": _col_index(header, "赞"),
                "comments": _col_index(header, "评论"),
                "link": _col_index(header, "链接"),
            }
            by_id = {r[0]: i for i, r in enumerate(data_rows) if r}
            for p in payload["posts"]:
                pid = str(p["id"]).strip()
                if pid not in by_id:
                    summary["posts_unmatched"].append(pid)
                    continue
                row = data_rows[by_id[pid]]
                changed = []
                for k, col in idx.items():
                    if col is None or col >= len(row):
                        continue
                    val = p.get(k)
                    if val is None or str(val) == "":
                        continue
                    old = row[col]
                    new = _clean_cell(val)
                    if old != new:
                        row[col] = new
                        changed.append(f"{k}: {old} → {new}")
                summary["posts_updated"].append({"id": pid, "changes": changed})
            new_block = [block[0], block[1]] + [_row(r) for r in data_rows]
            lines[ts:te] = new_block

    # ---- §4 回复证据
    sec4 = _find_section(lines, "4")
    if not sec4:
        raise ValueError("01 里找不到 '## 4. 回复证据' 小节")
    t4 = _find_table(lines, *sec4)
    if not t4:
        raise ValueError("01 的 §4 里找不到回复证据表格")
    ts, te = t4
    block = lines[ts:te]
    header = _cells(block[0])
    data_rows = [_cells(x) for x in block[2:]]
    c_rid = _col_index(header, "ID")
    c_post = _col_index(header, "帖子")
    c_who = _col_index(header, "回复人", "回复者")
    c_date = _col_index(header, "日期")
    c_text = _col_index(header, "原文")
    c_tr = _col_index(header, "中文翻译", "翻译")
    c_code = _col_index(header, "代码")
    c_grade = _col_index(header, "证据等级", "等级")
    if None in (c_rid, c_post, c_text, c_code):
        raise ValueError("01 §4 表头缺列（需要：ID / 帖子 / 原文 / 代码）")

    existing = set()
    max_num = 0
    for r in data_rows:
        if len(r) <= max(c_rid, c_post, c_text):
            continue
        rid = r[c_rid].strip()
        m = re.match(r"R-(\d+)", rid)
        if m:
            max_num = max(max_num, int(m.group(1)))
        who = r[c_who] if (c_who is not None and c_who < len(r)) else ""
        existing.add(_reply_key(r[c_post], who, r[c_text]))

    shots_dir = run_dir / "evidence" / "social"
    for rep in payload["replies"]:
        key = _reply_key(rep["post"], rep["author"], rep["text"])
        if key in existing:
            summary["replies_skipped"].append(f"{rep['post']} / {rep['author']}")
            continue
        max_num += 1
        rid = f"R-{max_num:02d}"

        codes = str(rep.get("codes") or "").strip()
        codes_cell = f"**{codes}**" if codes else "—"
        grade = str(rep.get("grade") or "—").strip() or "—"

        shot_rel = None
        shot_src = rep.get("shot")
        if shot_src:
            sp = Path(shot_src).expanduser()
            if sp.is_file():
                ext = sp.suffix.lower() or ".png"
                fname = f"{day}-{rid.lower()}-{_slug(rep['post'])}-{_slug(rep['author'])}{ext}"
                dest = shots_dir / fname
                shot_rel = f"evidence/social/{fname}"
                if not dry_run:
                    shots_dir.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(sp, dest)
                grade = f"{grade}｜截图 {shot_rel}"
                summary["shots"].append(shot_rel)
            else:
                grade = f"{grade}｜截图缺失:{sp.name}"

        row = [""] * len(header)
        row[c_rid] = rid
        row[c_post] = str(rep["post"]).strip()
        if c_who is not None:
            row[c_who] = _clean_cell(rep["author"])
        if c_date is not None:
            row[c_date] = _clean_cell(rep.get("date") or day)
        row[c_text] = _clean_cell(rep["text"])
        if c_tr is not None:
            row[c_tr] = _clean_cell(rep.get("translation") or "—")
        row[c_code] = codes_cell
        if c_grade is not None:
            row[c_grade] = _clean_cell(grade)
        data_rows.append(row)
        existing.add(key)
        summary["replies_added"].append({"id": rid, "post": rep["post"], "author": rep["author"]})

    lines[ts:te] = [block[0], block[1]] + [_row(r) for r in data_rows]

    new_text = "\n".join(lines) + ("\n" if text.endswith("\n") else "")

    # ---- 快照目录
    snap_dir = run_dir / "evidence" / "social" / "snapshots"
    snap_name = f"collect-{dt.strftime('%Y%m%d-%H%M%S')}.json"
    snap_path = snap_dir / snap_name

    if not dry_run:
        p01.write_text(new_text, encoding="utf-8")
        snap_dir.mkdir(parents=True, exist_ok=True)
        snap_path.write_text(
            json.dumps({"fetched_at": fetched_at, "input": payload, "result": summary},
                       ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        summary["snapshot"] = str(snap_path.relative_to(run_dir)).replace("\\", "/")
    return summary


# ---------------------------------------------------------------- CLI
def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run", required=True, help="run 目录（含 01-social-validation.md 与 run.json）")
    parser.add_argument("--input", required=True, help="采集结果 JSON（见文件头格式说明）")
    parser.add_argument("--dry-run", action="store_true", help="只打印会改什么，不写 01 / 快照 / run.json")
    parser.add_argument("--write", action="store_true", help="把 G1 判定写回 run.json 的 gates.G1")
    parser.add_argument("--now", help="判定用时间（默认用输入里的 fetched_at）")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    run_dir = Path(args.run).expanduser().resolve()
    try:
        payload = load_input(args.input)
    except Exception as exc:  # noqa: BLE001
        print(f"[x] 输入 JSON 不合法：{exc}", file=sys.stderr)
        return 2
    try:
        summary = apply_collect(run_dir, payload, dry_run=args.dry_run)
    except FileNotFoundError as exc:
        print(f"[x] {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"[x] {exc}", file=sys.stderr)
        return 1

    now = args.now or payload["fetched_at"]
    gate = check_gate.evaluate(run_dir, now=now) if not args.dry_run else None

    if args.write and not args.dry_run:
        try:
            state = run_state.load(run_dir)
            state.setdefault("gates", {})["G1"] = gate["verdict"]
            state.setdefault("history", []).append({
                "at": now, "action": "collect_social",
                "detail": (f"G1={gate['verdict']} P={gate['counts']['P']} A={gate['counts']['A']} "
                           f"$={gate['counts']['$']} +{len(summary['replies_added'])}R"),
            })
            run_state.save(run_dir, state)
        except FileNotFoundError:
            print("[x] 没有 run.json，--write 未执行", file=sys.stderr)
            return 1

    if args.json:
        print(json.dumps({"summary": summary, "gate": gate}, ensure_ascii=False, indent=2))
    else:
        print(f"== collect_social · {run_dir.name} ==")
        print(f"输入：fetched_at={payload['fetched_at']} · posts {len(payload['posts'])} 条 · replies {len(payload['replies'])} 条"
              + ("（dry-run，不落盘）" if args.dry_run else ""))
        if payload["posts"]:
            print(f"帖子更新：{len(summary['posts_updated'])} 条" +
                  (f"；未匹配 {len(summary['posts_unmatched'])} 条：{', '.join(summary['posts_unmatched'])}"
                   if summary["posts_unmatched"] else ""))
            for u in summary["posts_updated"]:
                if u["changes"]:
                    print(f"  - {u['id']}: " + "；".join(u["changes"]))
        print(f"回复新增：{len(summary['replies_added'])} 条 · 去重跳过 {len(summary['replies_skipped'])} 条")
        for a in summary["replies_added"]:
            print(f"  - {a['id']} ← {a['post']} / {a['author']}")
        if summary["shots"]:
            print("截图归档：" + "、".join(summary["shots"]))
        if summary["snapshot"]:
            print(f"快照：{summary['snapshot']}")
        if gate:
            c = gate["counts"]
            print(f"G1：{gate['verdict']} — P {c['P']} · A {c['A']} · $ {c['$']} · {gate['reason']}")
            if gate["missing"]:
                print("还差：" + " · ".join(gate["missing"]))
            if args.write:
                print(f"[ok] 已写入 run.json：gates.G1={gate['verdict']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
