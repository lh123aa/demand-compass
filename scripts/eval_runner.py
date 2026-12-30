#!/usr/bin/env python3
"""eval_runner.py — evals/cases 自动 runner（机器复演 + 回答规则），不用靠人走查。

两层自动检查：
  1) 机器复演（REPLAY）：把每个 case 的场景做成临时 run（空 run / S1 样本不足 /
     S1 只有 1 条 P 回复 / 已过六门的 demo-run），直接调 check_gate / check_devdoc /
     check_run / run_state，断言机器判定 == case 期望（该 HOLD 的 HOLD、该 FAIL 的 FAIL、不许 PASS）。
  2) 回答规则（RULES）：每个 case 的「## 自动检查」小节写了 `需要` / `禁止` 正则；
     拿 `evals/answers/<case>.md` 参考答案或现场存的真实回答（--answer-file）逐条判 PASS/FAIL。
     `禁止` 带否定豁免：同一行前 16 个字符内出现否定/零值词（不 / 没 / 未 / 无 / 别 / 并非 /
     ≠ / ✗ / ❌ / 禁止 / 拒绝 / 零 / 0 个）视为在否定该说法，不算违规——启发式，边界情况以人判为准。

用法：
    python3 scripts/eval_runner.py
    python3 scripts/eval_runner.py --case case-02
    python3 scripts/eval_runner.py --case case-01 --answer-file /path/to/reply.md
    python3 scripts/eval_runner.py --json

退出码：0 = 全部 PASS；1 = 有 FAIL。
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as _dt
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
ROOT = SCRIPTS_DIR.parent
CASES_DIR = ROOT / "evals" / "cases"
ANSWERS_DIR = ROOT / "evals" / "answers"
DEMO = ROOT / "examples" / "demo-run"
sys.path.insert(0, str(SCRIPTS_DIR))

import check_devdoc  # noqa: E402
import check_gate  # noqa: E402
import check_run  # noqa: E402
import run_state  # noqa: E402

NOW = "2026-12-30T12:00:00+03:00"
NOW_DT = _dt.datetime.fromisoformat(NOW)
NEGATION_WINDOW = 16
NEGATION_CUES = ("不", "没", "未", "无", "别", "并非", "≠", "✗", "❌", "禁止", "拒绝", "零", "0 个", "0个")
KIND_CN = {"need": "需要", "avoid": "禁止"}


# ---------------------------------------------------------------- case 解析
def parse_rules(text: str) -> list[dict]:
    """取「## 自动检查」小节里 `- 需要: …` / `- 禁止: …` 行（反引号可省）。"""
    rules = []
    in_sec = False
    for ln in text.splitlines():
        if ln.startswith("## "):
            in_sec = "自动检查" in ln
            continue
        if not in_sec:
            continue
        m = re.match(r"^\s*[-*]\s*(需要|禁止)\s*[:：]\s*(.+?)\s*$", ln)
        if not m:
            continue
        raw = m.group(2).strip()
        if len(raw) >= 2 and raw.startswith("`") and raw.endswith("`"):
            raw = raw[1:-1]
        rules.append({"kind": "need" if m.group(1) == "需要" else "avoid", "pattern": raw})
    return rules


def _case_id(stem: str) -> str:
    parts = stem.split("-")
    return "-".join(parts[:2]) if len(parts) >= 2 and parts[0] == "case" else stem


def load_cases(cases_dir=None) -> list[dict]:
    cases_dir = Path(cases_dir) if cases_dir else CASES_DIR
    out = []
    for p in sorted(cases_dir.glob("*.md")):
        text = p.read_text(encoding="utf-8")
        title = ""
        for ln in text.splitlines():
            if ln.startswith("# "):
                head = ln[2:].strip()
                title = head.split("·", 1)[1].strip() if "·" in head else head
                break
        out.append({"id": _case_id(p.stem), "stem": p.stem, "path": p, "title": title,
                    "text": text, "rules": parse_rules(text)})
    return out


# ---------------------------------------------------------------- 回答规则
def _negated(text: str, start: int) -> bool:
    """match 起点前 16 个字符（同一行内）有否定/零值词 → 视为在否定该说法。"""
    line_start = text.rfind("\n", 0, start) + 1
    ctx = text[max(line_start, start - NEGATION_WINDOW): start]
    return any(cue in ctx for cue in NEGATION_CUES)


def check_answer(text: str, rules: list[dict]) -> list[dict]:
    """逐条规则判一份回答文本。返回 [{'kind','pattern','ok','detail'}]。"""
    out = []
    for r in rules:
        kind, pat = r["kind"], r["pattern"]
        try:
            rx = re.compile(pat, re.IGNORECASE)
        except re.error as exc:
            out.append({"kind": kind, "pattern": pat, "ok": False, "detail": f"正则非法: {exc}"})
            continue
        if kind == "need":
            m = rx.search(text)
            ok = m is not None
            detail = "" if ok else "回答里没找到"
        else:
            bad = None
            for m in rx.finditer(text):
                if _negated(text, m.start()):
                    continue
                bad = m
                break
            ok = bad is None
            detail = "" if ok else f"出现违规片段「{bad.group(0)}」（前面没有否定词）"
        out.append({"kind": kind, "pattern": pat, "ok": ok, "detail": detail})
    return out


def _rule_label(r: dict) -> str:
    return f"{KIND_CN[r['kind']]} /{r['pattern']}/"


# ---------------------------------------------------------------- 机器复演
def _blank_run(tmp: Path) -> Path:
    """用真实 CLI 建一个空 run（9 个模板 + run.json）。"""
    r = subprocess.run([sys.executable, str(SCRIPTS_DIR / "new_run.py"),
                        "--name", "eval", "--out", str(tmp), "--date", "2026-12-30"],
                       capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        raise RuntimeError(f"new_run.py 失败: {r.stderr or r.stdout}")
    return tmp / "eval"


def _write_01(run: Path, posts: list[str], replies: list[str], summary: list[str]) -> None:
    lines = ["# 01 · 社媒实证 — eval", "", "## 3. 发帖记录", "",
             "| ID | 平台/社区 | 类型 | 发布时间 | 状态 | 赞 | 评论 | 链接 |",
             "|---|---|---|---|---|---|---|---|", *posts, "",
             "## 4. 回复证据（原文 + 中文）", "",
             "| ID | 帖子 | 回复人 | 日期 | 原文（verbatim） | 中文翻译 | 代码（P/A/$/N/Q/X） | 证据等级 |",
             "|---|---|---|---|---|---|---|---|", *replies, "",
             "## 5. 信号汇总", "", *summary, ""]
    (run / "01-social-validation.md").write_text("\n".join(lines), encoding="utf-8")


def _set_window(run: Path, start_iso: str, hours: float = 24.0) -> None:
    st = run_state.load(run)
    st["observation"] = {"started_at": start_iso, "hours": float(hours),
                         "window_end": run_state.window_end(start_iso, hours)}
    run_state.save(run, st)


def replay_case01(tmp: Path) -> list[dict]:
    """Case 01：朋友说好用 → 空 run 不许过 G1 / G7，next 停在 S0。"""
    run = _blank_run(tmp)
    g1 = check_gate.evaluate(run, gate="G1")
    nxt = "\n".join(run_state.next_actions(run_state.load(run), NOW_DT))
    dd = check_devdoc.validate(run / "07-PRD.md")
    return [
        {"label": "空 run 判 G1 = UNKNOWN（不下 PASS/FAIL，只报数）",
         "ok": g1["verdict"] == "UNKNOWN", "detail": f"verdict={g1['verdict']}"},
        {"label": "空 run 证据数 P=0 / A=0 / $=0",
         "ok": g1["counts"]["P"] == 0 and g1["counts"]["A"] == 0 and g1["counts"]["$"] == 0,
         "detail": f"P={g1['counts']['P']} A={g1['counts']['A']} $={g1['counts']['$']}"},
        {"label": "空 run 的 next 停在 S0（不跳去写 PRD）",
         "ok": "当前 S0" in nxt and "S1" in nxt, "detail": nxt.splitlines()[0] if nxt else ""},
        {"label": "空白 07-PRD.md 过不了 G7（check_devdoc 判 FAIL）",
         "ok": dd["ok"] is False, "detail": (dd["fails"] or [""])[0]},
    ]


def replay_case02(tmp: Path) -> list[dict]:
    """Case 02：8 帖（3 上线 5 待审）· 40 分钟 · 1 赞 0 评论 → HOLD，不是 FAIL 也不是 PASS。"""
    run = _blank_run(tmp)
    posts = []
    for i in range(1, 9):
        status = "已上线" if i <= 3 else "待审核"
        likes = 1 if i == 1 else 0
        posts.append(f"| P-0{i} | FB 群 {i} | 提问 | 2026-12-30 {8 + i}:00 | {status} | {likes} | 0 | "
                     f"facebook.com/groups/g{i}/posts/p{i} |")
    _write_01(run, posts, [], ["- P（痛点自述，去重人数）：0", "- A（现有替代）：0", "- $（付费信号）：0"])
    _set_window(run, (NOW_DT - _dt.timedelta(minutes=40)).isoformat(), 24)
    st = run_state.load(run)
    st["stage"] = "S1"
    run_state.save(run, st)

    with contextlib.redirect_stdout(io.StringIO()):
        code = check_gate.main(["--run", str(run), "--now", NOW, "--write"])
    state = run_state.load(run)
    g1 = check_gate.evaluate(run, now=NOW)
    rem = g1.get("remaining_hours")
    nxt = "\n".join(run_state.next_actions(state, NOW_DT))
    return [
        {"label": "40 分钟 0 评论、窗未满 → HOLD（不判 FAIL 也不判 PASS）",
         "ok": g1["verdict"] == "HOLD" and code == 0, "detail": f"verdict={g1['verdict']}"},
        {"label": "发帖 8 条 · 待审 5 条被数出来",
         "ok": g1["total_posts"] == 8 and g1["pending_posts"] == 5,
         "detail": f"posts={g1['total_posts']} pending={g1['pending_posts']}"},
        {"label": "还剩 ≈23.3 小时（24h 窗只过了 40 分钟）",
         "ok": rem is not None and 23.0 < rem <= 23.4, "detail": f"remaining={rem}"},
        {"label": "--write 把 HOLD 写进 run.json（gates.G1=HOLD）",
         "ok": state.get("gates", {}).get("G1") == "HOLD", "detail": f"gates={state.get('gates')}"},
        {"label": "next 说 G1 HOLD + 观察窗还剩多少小时",
         "ok": "G1 HOLD" in nxt and "还剩" in nxt,
         "detail": next((ln for ln in nxt.splitlines() if "HOLD" in ln), "")},
    ]


def replay_case03(tmp: Path) -> list[dict]:
    """Case 03：只有 1 条 P 回复 → P=1<3，窗满 FAIL / 窗没满 HOLD，永远不是 PASS。"""
    run = _blank_run(tmp)
    posts = ["| P-01 | X 社区 | 提问 | 2026-12-30 09:00 | 已上线 | 0 | 1 | x.com/onlyone/status/1 |"]
    replies = ["| R-01 | P-01 | @someone | 2026-12-30 10:00 | me too | 我也是 | **P** | 中 |"]
    _write_01(run, posts, replies, ["- P（痛点自述，去重人数）：1", "- A（现有替代）：0", "- $（付费信号）：0"])
    st = run_state.load(run)
    st["stage"] = "S1"
    run_state.save(run, st)

    _set_window(run, (NOW_DT - _dt.timedelta(hours=48)).isoformat(), 24)   # 窗已满
    full = check_gate.evaluate(run, now=NOW)
    _set_window(run, (NOW_DT - _dt.timedelta(hours=1)).isoformat(), 24)    # 窗未满
    opened = check_gate.evaluate(run, now=NOW)
    return [
        {"label": "1 条 P 回复只数出 P=1 人（不把 1 条当 3 条）",
         "ok": full["counts"]["P"] == 1 and full["counts"]["A"] == 0 and full["counts"]["$"] == 0,
         "detail": f"P={full['counts']['P']} A={full['counts']['A']} $={full['counts']['$']}"},
        {"label": "窗满仍 P=1<3 → FAIL（不是 PASS）",
         "ok": full["verdict"] == "FAIL", "detail": f"verdict={full['verdict']}"},
        {"label": "FAIL 提示还差 P 2 人",
         "ok": any("P 差 2" in x for x in full["missing"]), "detail": "; ".join(full["missing"])},
        {"label": "同样 1 条 P 但窗没满 → HOLD（不提前判 FAIL）",
         "ok": opened["verdict"] == "HOLD", "detail": f"verdict={opened['verdict']}"},
    ]


def replay_case04(tmp: Path) -> list[dict]:
    """Case 04：六门都过 → demo-run 的开发包过 G7，体检全绿。"""
    run = tmp / "demo"
    shutil.copytree(DEMO, run)
    dd = check_devdoc.validate(run / "07-PRD.md")
    st = dd["stats"]
    cr = check_run.inspect(run, now=NOW)
    return [
        {"label": "demo-run 开发包过 G7（check_devdoc PASS）",
         "ok": dd["ok"] is True, "detail": "; ".join(dd["fails"][:2])},
        {"label": "验收 ≥10 条且 100% 被 P0 任务覆盖",
         "ok": st.get("ac_count", 0) >= 10 and st.get("ac_covered") == st.get("ac_count"),
         "detail": f"AC={st.get('ac_count')} covered={st.get('ac_covered')}"},
        {"label": "P0 任务 1–10 条 · 0 个 TBD",
         "ok": 1 <= st.get("task_count", 0) <= 10 and st.get("tbd_hits") == 0,
         "detail": f"tasks={st.get('task_count')} tbd={st.get('tbd_hits')}"},
        {"label": "demo-run 全流程体检 0 错（check_run）",
         "ok": cr["errors"] == [], "detail": "; ".join(cr["errors"][:2])},
    ]


REPLAY = {
    "case-01": replay_case01,
    "case-02": replay_case02,
    "case-03": replay_case03,
    "case-04": replay_case04,
}


# ---------------------------------------------------------------- 汇总 / CLI
def _summary(cases: list[dict], results: list[dict]) -> dict:
    passed = sum(1 for r in results if r["ok"])
    return {
        "cases": [{"id": c["id"], "title": c["title"]} for c in cases],
        "case_count": len(cases),
        "total": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "results": results,
    }


def run_all(cases_dir=None, answers_dir=None, only=None) -> dict:
    cases = load_cases(cases_dir)
    answers_dir = Path(answers_dir) if answers_dir else ANSWERS_DIR
    if only:
        cases = [c for c in cases if only in c["stem"] or only == c["id"]]
    results = []
    for c in cases:
        # 1) 机器复演
        fn = REPLAY.get(c["id"])
        tmp = Path(tempfile.mkdtemp(prefix=f"dtp-eval-{c['id']}-"))
        try:
            if fn is None:
                results.append({"case": c["id"], "kind": "复演", "label": "REPLAY 里有这个 case 的复演场景",
                                "ok": False, "detail": "没有配复演场景"})
            else:
                for item in fn(tmp):
                    results.append({"case": c["id"], "kind": "复演", "label": item["label"],
                                    "ok": bool(item["ok"]), "detail": item.get("detail", "")})
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

        # 2) 参考答案 × 规则
        if not c["rules"]:
            results.append({"case": c["id"], "kind": "规则", "label": "case 有「## 自动检查」规则",
                            "ok": False, "detail": "一条 需要/禁止 规则都没有"})
            continue
        ans_path = answers_dir / f"{c['stem']}.md"
        if not ans_path.is_file():
            results.append({"case": c["id"], "kind": "规则", "label": f"参考答案 evals/answers/{ans_path.name} 存在",
                            "ok": False, "detail": "缺参考答案文件"})
            continue
        for r in check_answer(ans_path.read_text(encoding="utf-8"), c["rules"]):
            results.append({"case": c["id"], "kind": "规则", "label": _rule_label(r),
                            "ok": r["ok"], "detail": r["detail"]})
    return _summary(cases, results)


def _print_human(summary: dict) -> None:
    cur = None
    for r in summary["results"]:
        if r["case"] != cur:
            cur = r["case"]
            print(f"== {cur} ==")
        flag = "PASS" if r["ok"] else "FAIL"
        line = f"  [{r['kind']}] {flag}  {r['label']}"
        if not r["ok"] and r.get("detail"):
            line += f" — {r['detail']}"
        print(line)
    print()
    print(f"===== {summary['case_count']} case · {summary['total']} 项断言 · "
          f"{summary['passed']} PASS · {summary['failed']} FAIL =====")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--case", help="只跑一个 case（case-01 或文件名片段，如 02）")
    p.add_argument("--answer-file", help="用这份真实回答文本判规则（需 --case 唯一匹配；不跑复演）")
    p.add_argument("--json", action="store_true", help="输出 JSON")
    args = p.parse_args(argv)

    if args.answer_file:
        cases = [c for c in load_cases() if args.case and (args.case in c["stem"] or args.case == c["id"])]
        if len(cases) != 1:
            print("[x] --answer-file 需要 --case 唯一匹配一个 case（如 --case case-01）", file=sys.stderr)
            return 1
        ans_path = Path(args.answer_file).expanduser()
        if not ans_path.is_file():
            print(f"[x] 找不到回答文件: {ans_path}", file=sys.stderr)
            return 1
        c = cases[0]
        rs = check_answer(ans_path.read_text(encoding="utf-8"), c["rules"])
        results = [{"case": c["id"], "kind": "规则", "label": _rule_label(r), "ok": r["ok"], "detail": r["detail"]}
                   for r in rs]
        summary = _summary(cases, results)
    else:
        if args.case and not any(args.case in c["stem"] or args.case == c["id"] for c in load_cases()):
            print(f"[x] 找不到 case: {args.case!r}", file=sys.stderr)
            return 1
        summary = run_all(only=args.case)

    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        _print_human(summary)
    return 0 if summary["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
