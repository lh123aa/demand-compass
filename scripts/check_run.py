#!/usr/bin/env python3
"""check_run.py — 对一个 run 目录做全流程体检：文件 / 占位 / Gate 复算 / 门槛自洽 / 到期提醒。

用法：
    python3 scripts/check_run.py --run runs/gout
    python3 scripts/check_run.py --run runs/gout --json
    python3 scripts/check_run.py --run runs/gout --now 2026-12-31T12:00:00+03:00

检查项（[E]=错误，退出码 1；[W]=提醒，不挡）：
    E1 run.json 存在且合法（stage / gates 取值）
    E2 当前阶段及之前的阶段文件齐全（00…0N）
    E3 G1 台账与 check_gate 复算一致；01 §5 汇总与证据表一致
    E4 G7 台账与 check_devdoc 复算一致（07 是「未进入」或「假设版草稿」时跳过）
    E5 前置 Gate 没 PASS 就记了后面的 Gate PASS（跳门）
    E6 台账 G0 / G3 / G4 / G6 / G2 / G5 与 check_gate 复算一致（结构四件 / 四轴 / 七维 / 通过线）
    E7 正文里引用的 evidence/... 文件不存在
    E8 02–08 引用的 R-编号在 01 §4 回复证据表里不存在（悬空证据引用）
    W1 占位词（TBD / TODO / 待定 / 待补 / 待填 / ____ / ???）
    W2 观察窗已满但 G1 还没定论 / next_check 已到
    W3 02 / 05 还没填打分（复算 HOLD）或已复算但没记台账

退出码：0 = 无错误（可有提醒）；1 = 有错误；2 = 参数错误。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_devdoc  # noqa: E402
import check_gate  # noqa: E402
import run_state  # noqa: E402
import trace_refs  # noqa: E402

STAGES = [f"S{i}" for i in range(9)]
STAGE_FILES = [
    "00-brief.md", "01-social-validation.md", "02-pain-map.md", "03-market.md",
    "04-competitors.md", "05-wedge.md", "06-offer-test.md", "07-PRD.md", "08-decision-retro.md",
]
PLACEHOLDER_PATTERNS = [r"\bTBD\b", r"\bTODO\b", r"待定", r"待补", r"待填", r"_{4,}", r"\?{3,}"]
EVIDENCE_RE = re.compile(r"evidence/[\w./\-]+\.(?:png|jpe?g|webp|gif|pdf|json|md|csv|txt)", re.I)


def _as_dt(value: str) -> _dt.datetime:
    dt = _dt.datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=_dt.datetime.now().astimezone().tzinfo)
    return dt


def inspect(run_dir, now: str | None = None) -> dict:
    run_dir = Path(run_dir).expanduser().resolve()
    now_dt = _as_dt(now) if now else _dt.datetime.now().astimezone()
    errors: list[str] = []
    warnings: list[str] = []
    notes: list[str] = []

    # ---- E1 run.json ----
    try:
        state = run_state.load(run_dir)
    except FileNotFoundError:
        errors.append("找不到 run.json（先跑 run_state.py init）")
        state = {}
    except Exception as exc:  # noqa: BLE001
        errors.append(f"run.json 解析失败：{exc}")
        state = {}

    stage = state.get("stage")
    gates = state.get("gates") or {}
    if state:
        if stage not in STAGES:
            errors.append(f"run.json 的 stage 非法：{stage!r}")
        for k, v in gates.items():
            if k not in run_state.GATE_KEYS:
                errors.append(f"run.json 的 gate 名非法：{k!r}")
            elif v not in run_state.GATE_VALUES:
                errors.append(f"run.json 的 {k} 取值非法：{v!r}（只能是 PASS / FAIL / HOLD）")

    # ---- E2 阶段文件齐全 ----
    idx = STAGES.index(stage) if stage in STAGES else len(STAGES) - 1
    for fname in STAGE_FILES[: idx + 1]:
        if not (run_dir / fname).is_file():
            errors.append(f"缺阶段文件：{fname}（stage {stage}）")
    for d in ("evidence/social", "evidence/competitors"):
        if not (run_dir / d).is_dir():
            warnings.append(f"缺证据目录：{d}/")

    # ---- E5 跳门 ----
    order = run_state.GATE_KEYS
    for gi, g in enumerate(order):
        if gates.get(g) == "PASS":
            lacking = [order[j] for j in range(gi) if gates.get(order[j]) != "PASS"]
            if lacking:
                errors.append(f"{g}=PASS，但前置 {', '.join(lacking)} 不是 PASS（跳门）")

    # ---- 阶段 vs Gate ----
    if stage in STAGES and STAGES.index(stage) >= 2:
        lacking = [f"G{i}" for i in range(STAGES.index(stage)) if gates.get(f"G{i}") != "PASS"]
        if lacking:
            warnings.append(f"stage {stage} 但 {', '.join(lacking)} 不是 PASS（老 run 记录不全？）")

    # ---- E3 G1 复算 ----
    p01 = run_dir / "01-social-validation.md"
    if p01.is_file():
        try:
            res = check_gate.evaluate(run_dir, now=now_dt.isoformat(), gate="G1")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"G1 复算失败：{exc}")
            res = None
        if res is not None:
            v = res["verdict"]
            led = gates.get("G1")
            if led and led != v:
                errors.append(f"G1 台账写 {led}，check_gate 复算为 {v}（{res['reason']}）")
            if res.get("summary_mismatch"):
                errors.append("01 §5 汇总与证据表不一致：" + "；".join(res["summary_mismatch"]))
            if v == "UNKNOWN" and led in run_state.GATE_VALUES:
                warnings.append("G1 没有观察窗信息（run.json 缺 observation），只能报数")
            obs = state.get("observation") or {}
            we = obs.get("window_end")
            if we and led not in ("PASS", "FAIL") and v != "PASS":
                try:
                    we_dt = _as_dt(we)
                except Exception:  # noqa: BLE001
                    we_dt = None
                if we_dt is not None and we_dt <= now_dt:
                    warnings.append(
                        f"观察窗已满（{we}）但 G1 还没定论 → 跑 check_gate.py --run <run> --write"
                    )

    # ---- E4 G7 复算（只在到了 S7 或已有 G7 台账时才查，免得空模板误报）----
    p07 = run_dir / "07-PRD.md"
    if p07.is_file() and (idx >= 7 or "G7" in gates):
        head = "\n".join(p07.read_text(encoding="utf-8").splitlines()[:5])
        if "⏸" in head:
            notes.append("07-PRD.md 标了「未进入」：跳过 G7 机检")
        elif "假设版草稿" in head:
            notes.append("07-PRD.md 是「假设版草稿」：跳过 G7 机检")
        else:
            res7 = check_devdoc.validate(p07)
            v7 = "PASS" if res7["ok"] else "FAIL"
            led7 = gates.get("G7")
            if led7 and led7 != v7:
                first = res7["fails"][0] if res7["fails"] else ""
                errors.append(f"G7 台账写 {led7}，check_devdoc 复算为 {v7}（{first}）")
            elif not led7:
                warnings.append(
                    f"07-PRD.md 已写（check_devdoc {v7}），但还没记 gates.G7 → python3 scripts/check_devdoc.py --run <run> --write"
                )

    # ---- E6 结构/打分 Gate 复算：G0 G2 G3 G4 G5 G6（到了该阶段或已有台账才查）----
    gate_checks = (
        ("G0", check_gate.evaluate_g0, "00-brief.md", 1),
        ("G2", check_gate.evaluate_g2, "02-pain-map.md", 2),
        ("G3", check_gate.evaluate_g3, "03-market.md", 3),
        ("G4", check_gate.evaluate_g4, "04-competitors.md", 4),
        ("G5", check_gate.evaluate_g5, "05-wedge.md", 5),
        ("G6", check_gate.evaluate_g6, "06-offer-test.md", 6),
    )
    for gate_id, fn, rel, reached in gate_checks:
        need = idx >= reached
        if not (need or gate_id in gates):
            continue
        if not (run_dir / rel).is_file():
            continue
        try:
            r = fn(run_dir)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{gate_id} 复算失败：{exc}")
            continue
        v = r["verdict"]
        led = gates.get(gate_id)
        if v == "HOLD":
            if led in ("PASS", "FAIL"):
                errors.append(f"{gate_id} 台账写 {led}，但 {rel} 还没填完整（check_gate 复算 HOLD）")
            elif need:
                warnings.append(f"{rel} 还没填打分 → 填完跑 check_gate.py --run <run> --gate {gate_id} --write")
        elif led and led != v:
            first = r["fails"][0] if r["fails"] else r["reason"]
            errors.append(f"{gate_id} 台账写 {led}，check_gate 复算为 {v}（{first}）")
        elif not led:
            warnings.append(
                f"{gate_id} 复算 {v}，但还没记 gates.{gate_id} → python3 scripts/check_gate.py --run <run> --gate {gate_id} --write"
            )

    # ---- E7 证据文件存在 ----
    seen_refs = set()
    for md in sorted(run_dir.glob("*.md")):
        text = md.read_text(encoding="utf-8")
        for m in EVIDENCE_RE.finditer(text):
            ref = m.group(0).rstrip(".")
            if ref in seen_refs:
                continue
            seen_refs.add(ref)
            if not (run_dir / ref).is_file():
                errors.append(f"{md.name} 引用的证据文件不存在：{ref}")

    # ---- E8 证据编号可追溯：02–08 引用的 R-编号必须存在于 01 §4 ----
    if p01.is_file():
        try:
            tr = trace_refs.inspect(run_dir)
            for item in tr["dangling"]:
                errors.append(
                    f"悬空证据引用：{item['file']} 引用了 {item['id']}，但 01 §4 回复证据表里没有这个编号"
                )
        except Exception as exc:  # noqa: BLE001
            errors.append(f"证据追溯校验失败：{exc}")

    # ---- W1 占位词（只扫到当前阶段为止；07 由 check_devdoc 管）----
    for fname in STAGE_FILES[: idx + 1]:
        if fname == "07-PRD.md":
            continue
        md = run_dir / fname
        if not md.is_file():
            continue
        text = md.read_text(encoding="utf-8")
        hits = []
        for pat in PLACEHOLDER_PATTERNS:
            for m in re.finditer(pat, text, re.I):
                hits.append(text[max(0, m.start() - 8): m.end() + 8].replace("\n", " ").strip())
        if hits:
            warnings.append(f"{fname} 有 {len(hits)} 处占位词，如「{hits[0]}」")

    # ---- W2 next_check 到期 ----
    nxt = state.get("next_check_at")
    if nxt:
        try:
            nxt_dt = _as_dt(nxt)
        except Exception:  # noqa: BLE001
            warnings.append(f"next_check_at 解析失败：{nxt}")
        else:
            if nxt_dt <= now_dt:
                warnings.append(f"next_check 已到/过期：{nxt} {state.get('next_check_note', '')}".rstrip())

    return {
        "run": str(run_dir),
        "slug": state.get("slug", run_dir.name),
        "stage": stage,
        "gates": gates,
        "errors": errors,
        "warnings": warnings,
        "notes": notes,
        "verdict": "OK" if not errors else "ERRORS",
        "now": now_dt.replace(microsecond=0).isoformat(),
    }


def _print_human(res: dict) -> None:
    print(f"== run 体检 · {res['slug']} ==")
    gates = " ".join(f"{k}={v}" for k, v in sorted(res.get("gates", {}).items())) or "（空）"
    print(f"stage {res.get('stage')} · gates {gates}")
    for n in res.get("notes", []):
        print(f"[i] {n}")
    for e in res["errors"]:
        print(f"[E] {e}")
    for w in res["warnings"]:
        print(f"[W] {w}")
    if res["errors"]:
        print(f"❌ 体检未过：{len(res['errors'])} 个错误，{len(res['warnings'])} 个提醒")
    else:
        print(f"✅ 体检通过：0 个错误，{len(res['warnings'])} 个提醒")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run", required=True, help="run 目录（含 run.json 与 00–08 md）")
    parser.add_argument("--now", help="用指定时间做复算（测试用，ISO 时间带时区）")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    res = inspect(args.run, now=args.now)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        _print_human(res)
    return 0 if not res["errors"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
