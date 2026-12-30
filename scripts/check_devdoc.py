#!/usr/bin/env python3
"""check_devdoc.py — S7 开发包机检（Gate G7）。

用法：
    python3 scripts/check_devdoc.py --run runs/gout
    python3 scripts/check_devdoc.py --run runs/gout --json
    python3 scripts/check_devdoc.py --run runs/gout --write   # 把 PASS/FAIL 写回 run.json 的 gates.G7

检查对象：run 目录下的 07-PRD.md（四件套：需求基线 / 规格 / 验收标准 / P0 任务）。
规则见 references/dev-doc-standard.md：
    1. 4 个二级标题齐全：## 1. 需求基线 / ## 2. 规格 / ## 3. 验收标准 / ## 4. P0 任务
    2. §1 需求基线 ≤ 60 个非空行（1 页）
    3. §2 规格的三块（数据模型 / 状态机 / 接口）都有内容
    4. §3 不重复的 AC 编号 ≥ 10，且每条 AC 所在行都含「给定」和「则」
    5. §4 任务 1–10 条，每条有工时且 ≤ 1 天、有「完成标准」、引用存在的 AC
    6. 每个 AC 至少被 1 条任务覆盖
    7. 全文 0 个 TBD / TODO / 待定 / 待补 / 待填 / ____ / ???

退出码：0 = PASS；1 = 文件缺失或检查未过；2 = 参数错误。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_state  # noqa: E402

DEV_DOC = "07-PRD.md"
SECTIONS = [("1", "需求基线"), ("2", "规格"), ("3", "验收标准"), ("4", "P0 任务")]
SPEC_PARTS = ["数据模型", "状态机", "接口"]
TBD_PATTERNS = [r"\bTBD\b", r"\bTODO\b", r"待定", r"待补", r"待填", r"_{4,}", r"\?{3,}"]
AC_RE = re.compile(r"AC-\d{2,3}")
TASK_RE = re.compile(r"^\s*[-*]\s+\*\*T-(\d{1,2})\*\*(.*)$")
DURATION_RE = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*天")


def get_section(text: str, num: str):
    """取 '## <num>. ...' 到下一个 '## ' 之间的行；找不到标题返回 None。"""
    lines = text.splitlines()
    start = None
    for i, ln in enumerate(lines):
        if re.match(r"^##\s*" + re.escape(num) + r"\s*[.、．\s]", ln.strip()):
            start = i + 1
            break
    if start is None:
        return None
    out = []
    for ln in lines[start:]:
        if ln.lstrip().startswith("## "):
            break
        out.append(ln)
    return out


def _has_table_data(lines) -> bool:
    """在小节里找「有字的数据行」：表格至少要有一行非表头、非分隔线、单元格非空。"""
    seen_header = False
    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        if s.startswith("|"):
            if re.match(r"^\|[\s\-:|]+\|$", s):
                continue
            cells = [c.strip() for c in s.strip("|").split("|")]
            if not seen_header:
                seen_header = True
                continue
            if any(cells):
                return True
        else:
            return True
    return False


def validate(path) -> dict:
    path = Path(path)
    res = {
        "file": str(path),
        "ok": False,
        "fails": [],
        "stats": {},
    }
    if not path.is_file():
        res["fails"].append(f"找不到开发包文件：{path.name}（S7 产物固定为 07-PRD.md）")
        return res

    text = path.read_text(encoding="utf-8")
    fails = res["fails"]

    # 1. 四个二级标题
    secs = {}
    for num, label in SECTIONS:
        sec = get_section(text, num)
        secs[num] = sec
        if sec is None:
            fails.append(f"缺二级标题：## {num}. {label}")

    # 2. §1 基线 ≤ 60 个非空行
    baseline_lines = 0
    if secs["1"] is not None:
        baseline_lines = sum(1 for ln in secs["1"] if ln.strip())
        if baseline_lines < 3:
            fails.append("§1 需求基线 内容为空或过短")
        if baseline_lines > 60:
            fails.append(f"§1 需求基线 {baseline_lines} 个非空行，超过 1 页上限 60")

    # 3. §2 规格三块
    spec_parts = {}
    if secs["2"] is not None:
        s2 = "\n".join(secs["2"])
        for part in SPEC_PARTS:
            m = re.search(r"^###[^\n]*" + re.escape(part), s2, re.M)
            if not m:
                spec_parts[part] = "缺小节"
                fails.append(f"§2 规格缺小节：{part}")
                continue
            tail = s2[m.end():]
            nxt = tail.find("\n###")
            if nxt >= 0:
                tail = tail[:nxt]
            ok = _has_table_data(tail.splitlines())
            spec_parts[part] = "有" if ok else "空"
            if not ok:
                fails.append(f"§2 {part} 没有内容（表格没有填数据行）")

    # 4. §3 验收标准
    ac_ids = []
    if secs["3"] is not None:
        for ln in secs["3"]:
            found = AC_RE.findall(ln)
            if not found:
                continue
            if "给定" not in ln or "则" not in ln:
                fails.append(f"验收 {found[0]} 不是「给定 …，当 …，则 …」句式")
            for ac in found:
                if ac not in ac_ids:
                    ac_ids.append(ac)
        if len(ac_ids) < 10:
            fails.append(f"§3 验收标准只有 {len(ac_ids)} 条，需 ≥ 10 条")

    # 5. §4 P0 任务
    tasks = []
    if secs["4"] is not None:
        cur = None
        for ln in secs["4"]:
            m = TASK_RE.match(ln)
            if m:
                cur = {"id": f"T-{int(m.group(1)):02d}", "head": m.group(2), "lines": [m.group(2)]}
                tasks.append(cur)
            elif cur is not None:
                cur["lines"].append(ln)

    task_ac_refs = {}
    for t in tasks:
        body = "\n".join(t["lines"])
        d = DURATION_RE.search(t["head"])
        if not d:
            fails.append(f"{t['id']} 没写工时（格式：· 0.5 天）")
        elif float(d.group(1)) > 1.0:
            fails.append(f"{t['id']} 工时 {d.group(1)} 天 > 1 天")
        if "完成标准" not in body:
            fails.append(f"{t['id']} 缺「完成标准」")
        refs = sorted(set(AC_RE.findall(body)))
        if not refs:
            fails.append(f"{t['id']} 没有引用验收标准（AC-xx）")
        for r in refs:
            if ac_ids and r not in ac_ids:
                fails.append(f"{t['id']} 引用了不存在的 {r}")
        task_ac_refs[t["id"]] = refs

    if secs["4"] is not None:
        if len(tasks) == 0:
            fails.append("§4 没有解析到任务（格式：- **T-01** 任务名 · 0.5 天 · AC-01, AC-02）")
        elif len(tasks) > 10:
            fails.append(f"§4 P0 任务 {len(tasks)} 条，超过上限 10 条")

    covered = set()
    for refs in task_ac_refs.values():
        covered.update(refs)
    uncovered = [a for a in ac_ids if a not in covered]
    if uncovered:
        fails.append("AC 没被任何 P0 任务覆盖：" + ", ".join(uncovered))

    # 6. 0 TBD
    tbd_hits = []
    for pat in TBD_PATTERNS:
        for m in re.finditer(pat, text, re.I):
            s = text[max(0, m.start() - 12): m.end() + 12].replace("\n", " ")
            tbd_hits.append(s.strip())
    if tbd_hits:
        fails.append(f"出现占位词（需 0 TBD）：{len(tbd_hits)} 处，如「{tbd_hits[0]}」")

    res["stats"] = {
        "baseline_lines": baseline_lines,
        "spec_parts": spec_parts,
        "ac_count": len(ac_ids),
        "ac_covered": len([a for a in ac_ids if a in covered]),
        "task_count": len(tasks),
        "tbd_hits": len(tbd_hits),
    }
    res["ok"] = not fails
    return res


def _print_human(res: dict, slug: str) -> None:
    st = res.get("stats", {})
    print(f"== G7 开发包自检 · {slug} ==")
    print(f"需求基线：{st.get('baseline_lines', 0)} 个非空行（上限 60）")
    parts = st.get("spec_parts", {})
    print("规格：" + " · ".join(f"{k} {v}" for k, v in parts.items()) if parts else "规格：未解析")
    print(f"验收标准：{st.get('ac_count', 0)} 条（需 ≥10）· 被任务覆盖 {st.get('ac_covered', 0)} 条")
    print(f"P0 任务：{st.get('task_count', 0)} 条（1–10 条，每条 ≤1 天）")
    print(f"TBD 命中：{st.get('tbd_hits', 0)} 处（需 0）")
    if res["ok"]:
        print("判定：PASS — 四件套齐全，0 TBD，验收可测，任务可开工")
    else:
        print(f"判定：FAIL — {len(res['fails'])} 项未过")
        for f in res["fails"]:
            print(f"  - {f}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run", required=True, help="run 目录（含 07-PRD.md 与 run.json）")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    parser.add_argument("--write", action="store_true", help="把判定写回 run.json 的 gates.G7")
    args = parser.parse_args(argv)

    run_dir = Path(args.run).expanduser().resolve()
    res = validate(run_dir / DEV_DOC)
    res["verdict"] = "PASS" if res["ok"] else "FAIL"

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        _print_human(res, run_dir.name)

    if args.write:
        try:
            state = run_state.load(run_dir)
            state.setdefault("gates", {})["G7"] = res["verdict"]
            state.setdefault("history", []).append({
                "at": run_state.now_iso(), "action": "check_devdoc",
                "detail": f"G7={res['verdict']} AC={res['stats'].get('ac_count', 0)} T={res['stats'].get('task_count', 0)}",
            })
            run_state.save(run_dir, state)
            print(f"[ok] 已写入 run.json：gates.G7={res['verdict']}")
        except FileNotFoundError:
            print("[x] 没有 run.json，--write 未执行", file=sys.stderr)
            return 1

    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
