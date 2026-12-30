#!/usr/bin/env python3
"""check_gate.py — 从 01-social-validation.md 的证据表自动数 P / A / $，给出 G1 三态判定。

用法：
    python3 scripts/check_gate.py --run runs/gout
    python3 scripts/check_gate.py --run runs/gout --now 2026-12-31T12:00:00+03:00
    python3 scripts/check_gate.py --run runs/gout --json
    python3 scripts/check_gate.py --run runs/gout --write    # 把判定写回 run.json 的 gates.G1

判定规则（G1）：
    PASS    P ≥ 3 个不同的人  且  A ≥ 1  且  $ ≥ 1
    HOLD    未达阈值，但观察窗还没满（now < window_end）
    FAIL    观察窗已满（now ≥ window_end），仍未达阈值
    UNKNOWN 没有 run.json / 没有观察窗（只报数，不下结论）

数据来源：
    · 01-social-validation.md  §4「回复证据」表 —— 机器数 P/A/$（按「回复人」去重）
    · run.json                 —— 观察窗（observation.started_at + hours）、待审帖在 01 §3
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_state  # noqa: E402

THRESHOLDS = {"P": 3, "A": 1, "$": 1}
CODES = "PA$NQX"


# ---------------------------------------------------------------- 01 表解析
def _section_lines(text: str, num: str):
    """取 '## <num>. ...' 到下一个 '## ' 之间的行。"""
    lines = text.splitlines()
    start = None
    for i, ln in enumerate(lines):
        if re.match(r"^##\s*" + re.escape(num) + r"\s*[.、．\s]", ln.strip()):
            start = i + 1
            break
    if start is None:
        return []
    out = []
    for ln in lines[start:]:
        if ln.lstrip().startswith("## "):
            break
        out.append(ln)
    return out


def _table_rows(lines):
    rows = []
    for ln in lines:
        s = ln.strip()
        if s.startswith("|") and s.endswith("|"):
            rows.append([c.strip() for c in s.strip("|").split("|")])
    if len(rows) >= 2:
        return rows[0], rows[2:]  # rows[1] 是 |---|---| 分隔行
    return (rows[0] if rows else []), []


def _col(header, *keys):
    for i, h in enumerate(header):
        if any(k in h for k in keys):
            return i
    return None


def extract_codes(cell: str) -> set:
    """从「代码」列抽 P/A/$/N/Q/X：先去掉括号说明与 markdown 强调符号。"""
    s = re.sub(r"（[^（）]*）", " ", cell)
    s = re.sub(r"\([^()]*\)", " ", s)
    s = s.replace("*", " ").replace("`", " ").replace("，", " ").replace(",", " ")
    return {ch for ch in s if ch in CODES}


def parse_01(path) -> dict:
    text = Path(path).read_text(encoding="utf-8")
    header, rows = _table_rows(_section_lines(text, "4"))
    code_i = _col(header, "代码")
    person_i = _col(header, "回复人", "回复者", "昵称", "谁")

    counts = {c: 0 for c in CODES}
    persons = {c: set() for c in CODES}
    rows_with_codes = 0
    for r in rows:
        if code_i is None or code_i >= len(r):
            continue
        codes = extract_codes(r[code_i])
        if not codes:
            continue
        rows_with_codes += 1
        if person_i is not None and person_i < len(r) and r[person_i].strip():
            who = r[person_i].strip()
        else:
            who = r[0].strip() if r else f"row-{rows_with_codes}"
        for c in codes:
            persons[c].add(who)
    for c in CODES:
        counts[c] = len(persons[c])

    # §5 信号汇总（人工写的数字）——用于交叉核对
    summary = {}
    for ln in _section_lines(text, "5"):
        m = re.match(r"^\s*[-*]\s*\**\s*([PA$])\b", ln)
        if not m:
            continue
        m2 = re.search(r"[：:]\s*\**\s*(\d+)", ln)
        if m2:
            summary[m.group(1)] = int(m2.group(1))

    # §3 发帖记录 —— 待审帖数量
    h3, rows3 = _table_rows(_section_lines(text, "3"))
    status_i = _col(h3, "状态")
    pending = 0
    total_posts = len([r for r in rows3 if any(c.strip() for c in r)])
    if status_i is not None:
        for r in rows3:
            if status_i < len(r) and "待审" in r[status_i]:
                pending += 1

    return {
        "counts": counts,
        "summary": summary,
        "has_person_column": person_i is not None,
        "rows_with_codes": rows_with_codes,
        "pending_posts": pending,
        "total_posts": total_posts,
    }


# ---------------------------------------------------------------- 判定
def _as_dt(value: str) -> _dt.datetime:
    dt = _dt.datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=_dt.datetime.now().astimezone().tzinfo)
    return dt


def evaluate(run_dir, now: str | None = None, gate: str = "G1") -> dict:
    run_dir = Path(run_dir)
    p01 = run_dir / "01-social-validation.md"
    if not p01.is_file():
        raise FileNotFoundError(f"找不到 {p01}")

    parsed = parse_01(p01)
    counts = parsed["counts"]
    now_dt = _as_dt(now) if now else _dt.datetime.now().astimezone()

    state = None
    try:
        state = run_state.load(run_dir)
    except FileNotFoundError:
        pass
    except Exception:  # noqa: BLE001
        state = None

    window = None
    if state and state.get("observation"):
        obs = state["observation"]
        if obs.get("started_at") and obs.get("hours") is not None:
            we = obs.get("window_end") or run_state.window_end(obs["started_at"], obs["hours"])
            window = {"started_at": obs["started_at"], "hours": float(obs["hours"]), "window_end": we}

    missing = [f"{k} 差 {THRESHOLDS[k] - counts[k]}" for k in ("P", "A", "$") if counts[k] < THRESHOLDS[k]]
    met = not missing

    remaining_hours = None
    if met:
        verdict, reason = "PASS", "P/A/$ 三项阈值都达到"
    elif window:
        we_dt = _as_dt(window["window_end"])
        if now_dt < we_dt:
            remaining_hours = (we_dt - now_dt).total_seconds() / 3600.0
            verdict = "HOLD"
            reason = f"观察窗未满，还剩 {remaining_hours:.1f} 小时（到 {window['window_end']}）"
        else:
            verdict = "FAIL"
            reason = "观察窗已满，仍未达到阈值 → 改打法（一次只改一个变量）或换方向"
    else:
        verdict, reason = "UNKNOWN", "没有观察窗信息（run.json 未设 observation），只报数、不下三态结论"

    mismatches = []
    for k, v in parsed["summary"].items():
        if k in counts and v != counts[k]:
            mismatches.append(f"{k} 汇总写 {v}，表里数出 {counts[k]}")

    return {
        "gate": gate,
        "run": str(run_dir),
        "counts": counts,
        "thresholds": THRESHOLDS,
        "missing": missing,
        "window": window,
        "remaining_hours": None if remaining_hours is None else round(remaining_hours, 1),
        "verdict": verdict,
        "reason": reason,
        "pending_posts": parsed["pending_posts"],
        "total_posts": parsed["total_posts"],
        "rows_with_codes": parsed["rows_with_codes"],
        "has_person_column": parsed["has_person_column"],
        "summary_mismatch": mismatches,
        "now": now_dt.replace(microsecond=0).isoformat(),
    }


def _print_human(res: dict, run_slug: str) -> None:
    c, t = res["counts"], res["thresholds"]
    print(f"== {res['gate']} 社媒实证 · {run_slug} ==")
    print(f"证据表数出：P {c['P']} 人（需 ≥{t['P']}）· A {c['A']} 人（需 ≥{t['A']}）· $ {c['$']} 个（需 ≥{t['$']}）")
    if not res["has_person_column"]:
        print("  [提示] 01 表没有「回复人」列：按每行 1 人计；模板 v1.1.0 起已带该列。")
    mm = res["summary_mismatch"]
    print("汇总栏核对：" + ("；".join(mm) if mm else "与证据表一致"))
    if res["total_posts"]:
        print(f"发帖：{res['total_posts']} 条，其中待审 {res['pending_posts']} 条")
    w = res["window"]
    if w:
        print(f"观察窗：{w['started_at']} +{w['hours']:g}h → {w['window_end']}")
    else:
        print("观察窗：未设置（run.json 缺 observation）")
    print(f"判定：{res['verdict']} — {res['reason']}")
    if res["missing"]:
        print("还差：" + " · ".join(res["missing"]))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run", required=True, help="run 目录（含 01-social-validation.md 与 run.json）")
    parser.add_argument("--gate", default="G1", choices=["G1"], help="目前只实现了 G1")
    parser.add_argument("--now", help="用指定时间做判定（测试用，ISO 时间带时区）")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    parser.add_argument("--write", action="store_true", help="把判定写回 run.json 的 gates.<gate>")
    args = parser.parse_args(argv)

    run_dir = Path(args.run).expanduser().resolve()
    try:
        res = evaluate(run_dir, now=args.now, gate=args.gate)
    except FileNotFoundError as exc:
        print(f"[x] {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        _print_human(res, run_dir.name)

    if args.write:
        try:
            state = run_state.load(run_dir)
            state.setdefault("gates", {})[res["gate"]] = res["verdict"]
            state.setdefault("history", []).append({
                "at": res["now"], "action": "check_gate",
                "detail": f"{res['gate']}={res['verdict']} P={res['counts']['P']} A={res['counts']['A']} $={res['counts']['$']}",
            })
            run_state.save(run_dir, state)
            print(f"[ok] 已写入 run.json：gates.{res['gate']}={res['verdict']}")
        except FileNotFoundError:
            print("[x] 没有 run.json，--write 未执行", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
