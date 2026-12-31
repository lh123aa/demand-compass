#!/usr/bin/env python3
"""run_state.py — demand-compass 的 run 状态台账（run.json）。

每个 run 目录下放一份 run.json，记录：当前阶段、各 Gate 结论、观察窗、下次复查时间。
所有脚本（new_run / check_gate / 人工）都读写这一份台账，不再靠翻 md 猜进度。

用法：
    python3 scripts/run_state.py show --run runs/gout
    python3 scripts/run_state.py init --run runs/gout --slug gout --stage S1 \
        --window-start 2026-12-30T11:15:00+03:00 --window-hours 24 \
        --next-check 2026-12-30T23:15:00+03:00 --note "中途复查 8 条帖 + 投票"
    python3 scripts/run_state.py set --run runs/gout --gate G1=HOLD --stage S1
    python3 scripts/run_state.py due --root runs        # 列出到期的复查（next_check_at <= now，或观察窗已满但 G1 未定）
    python3 scripts/run_state.py list --root runs       # 列出所有 run 的台账
    python3 scripts/run_state.py next --run runs/gout   # 按 stage + gates 打印「下一步该做什么」

run.json 字段：
    slug / created / stage / status / gates{"G0".."G7"} /
    observation{started_at, hours, window_end} / next_check_at / next_check_note /
    updated_at / history[]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import sys
from pathlib import Path

STATE_FILE = "run.json"
GATE_KEYS = ["G0", "G1", "G2", "G3", "G4", "G5", "G6", "G7"]
GATE_VALUES = {"PASS", "FAIL", "HOLD"}
# 每个阶段的出口 Gate：S0→G0 … S7→G7（S8 无出口 Gate）
GATE_FOR_STAGE = {f"S{i}": f"G{i}" for i in range(8)}
STAGE_HINT = {
    "S0": "S0 立项：写 00-brief.md（一句话假设 / 3 个最危险假设 / 约束 / Kill 条件）",
    "S1": "S1 社媒实证：读 references/social-validation-playbook.md，选社区发帖，回复填进 01-social-validation.md",
    "S2": "S2 真痛点：读 references/pain-point-guide.md，写 02-pain-map.md（四轴打分 + JTBD）",
    "S3": "S3 市场与到达：写 03-market.md（客户数 = 收入目标 ÷ 单价；触达 × 注册率 × 付费率）",
    "S4": "S4 竞品与替代：写 04-competitors.md（对比矩阵 + 空位图）",
    "S5": "S5 突破口：写 05-wedge.md（楔子七维打分 ≥24/35）",
    "S6": "S6 付费验证：写 06-offer-test.md（报价 + 落地页 + 7 天付费线）",
    "S7": "S7 开发包：读 references/dev-doc-standard.md，写 07-PRD.md 四件套，跑 check_devdoc.py --run <run> --write",
    "S8": "S8 决策复盘：写 08-decision-retro.md（GO/PIVOT/KILL）+ 按自迭代协议记 learning / 升版",
}


def now_iso() -> str:
    return _dt.datetime.now().astimezone().replace(microsecond=0).isoformat()


def parse_dt(value: str) -> _dt.datetime:
    """解析 ISO8601 时间；必须带时区偏移（如 +03:00）。"""
    dt = _dt.datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError(f"时间必须带时区偏移（示例 2026-12-30T23:15:00+03:00）：{value!r}")
    return dt


def window_end(started_at: str, hours: float) -> str:
    end = parse_dt(started_at) + _dt.timedelta(hours=float(hours))
    return end.replace(microsecond=0).isoformat()


def new_state(slug: str, created: str | None = None) -> dict:
    return {
        "slug": slug,
        "created": created or _dt.date.today().isoformat(),
        "stage": "S0",
        "status": "active",
        "gates": {},
        "observation": None,
        "next_check_at": None,
        "next_check_note": "",
        "updated_at": now_iso(),
        "history": [],
    }


def state_path(run_dir) -> Path:
    return Path(run_dir) / STATE_FILE


def load(run_dir) -> dict:
    path = state_path(run_dir)
    if not path.is_file():
        raise FileNotFoundError(f"找不到 {path}（先跑 run_state.py init）")
    return json.loads(path.read_text(encoding="utf-8"))


def save(run_dir, state: dict) -> Path:
    path = state_path(run_dir)
    state["updated_at"] = now_iso()
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def _log(state: dict, action: str, detail: str = "") -> None:
    state.setdefault("history", []).append({"at": now_iso(), "action": action, "detail": detail})


def _apply_common(state: dict, args) -> None:
    """把 set / init 共用的命令行参数应用到 state 上。"""
    if getattr(args, "slug", None):
        state["slug"] = args.slug
    if getattr(args, "stage", None):
        state["stage"] = args.stage
    if getattr(args, "status", None):
        state["status"] = args.status
    for item in getattr(args, "gate", None) or []:
        if "=" not in item:
            raise ValueError(f"--gate 要写成 G1=PASS 形式：{item!r}")
        key, val = item.split("=", 1)
        key, val = key.strip().upper(), val.strip().upper()
        if key not in GATE_KEYS:
            raise ValueError(f"Gate 只能是 {GATE_KEYS}：{key!r}")
        if val not in GATE_VALUES:
            raise ValueError(f"Gate 结论只能是 PASS / FAIL / HOLD：{val!r}")
        state.setdefault("gates", {})[key] = val
        _log(state, "gate", f"{key}={val}")
    if getattr(args, "window_start", None):
        hours = getattr(args, "window_hours", None)
        if hours is None:
            raise ValueError("设 --window-start 时必须同时给 --window-hours")
        state["observation"] = {
            "started_at": args.window_start,
            "hours": float(hours),
            "window_end": window_end(args.window_start, hours),
        }
        _log(state, "observation", f"{args.window_start} +{hours}h → {state['observation']['window_end']}")
    if getattr(args, "next_check", None) is not None:
        state["next_check_at"] = args.next_check if args.next_check != "none" else None
    if getattr(args, "note", None) is not None:
        state["next_check_note"] = args.note


def cmd_init(args) -> int:
    run_dir = Path(args.run).expanduser().resolve()
    if not run_dir.is_dir():
        print(f"[x] run 目录不存在：{run_dir}", file=sys.stderr)
        return 1
    if state_path(run_dir).exists() and not args.force:
        print(f"[x] {state_path(run_dir)} 已存在；要重建加 --force。", file=sys.stderr)
        return 1
    state = new_state(args.slug or run_dir.name, args.date or None)
    _apply_common(state, args)
    _log(state, "init", "run_state.py init")
    save(run_dir, state)
    print(f"[ok] 已写 {state_path(run_dir)}（stage={state['stage']}，gates={state['gates'] or '{}'}）")
    return 0


def cmd_set(args) -> int:
    run_dir = Path(args.run).expanduser().resolve()
    try:
        state = load(run_dir)
    except FileNotFoundError as exc:
        print(f"[x] {exc}", file=sys.stderr)
        return 1
    before = json.dumps(state, ensure_ascii=False, sort_keys=True)
    _apply_common(state, args)
    changed = before != json.dumps(state, ensure_ascii=False, sort_keys=True) or bool(args.note or args.next_check)
    if changed:
        _log(state, "set", "run_state.py set")
        save(run_dir, state)
        print(f"[ok] 已更新 {state_path(run_dir)}")
    else:
        print("[i] 没有改动。")
    return 0


def cmd_show(args) -> int:
    run_dir = Path(args.run).expanduser().resolve()
    try:
        state = load(run_dir)
    except FileNotFoundError as exc:
        print(f"[x] {exc}", file=sys.stderr)
        return 1
    gates = " ".join(f"{k}={v}" for k, v in sorted(state.get("gates", {}).items())) or "（空）"
    print(f"run: {state.get('slug')}  ·  stage {state.get('stage')}  ·  status {state.get('status')}")
    print(f"gates: {gates}")
    obs = state.get("observation")
    if obs:
        print(f"观察窗: {obs.get('started_at')} +{obs.get('hours')}h → {obs.get('window_end')}")
    else:
        print("观察窗: （未设置）")
    print(f"下次复查: {state.get('next_check_at') or '（未设置）'}  {state.get('next_check_note') or ''}".rstrip())
    hist = state.get("history") or []
    print(f"更新于: {state.get('updated_at')}  ·  history {len(hist)} 条")
    for h in hist[-5:]:
        print(f"  - {h.get('at')} {h.get('action')} {h.get('detail', '')}".rstrip())
    return 0


def cmd_list(args) -> int:
    root = Path(args.root).expanduser().resolve()
    files = sorted(root.glob(f"*/{STATE_FILE}"))
    if not files:
        print(f"[i] {root} 下没有 run.json")
        return 0
    for f in files:
        try:
            st = json.loads(f.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            print(f"  [!] {f}: 读失败 {exc}")
            continue
        gates = " ".join(f"{k}={v}" for k, v in sorted(st.get("gates", {}).items()))
        print(f"  {st.get('slug', f.parent.name):<12} {st.get('stage'):<4} {gates:<22} next={st.get('next_check_at') or '-'}")
    return 0


def cmd_due(args) -> int:
    root = Path(args.root).expanduser().resolve()
    now = parse_dt(args.now) if args.now else _dt.datetime.now().astimezone()
    files = sorted(root.glob(f"*/{STATE_FILE}"))
    due, upcoming = [], []
    for f in files:
        try:
            st = json.loads(f.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            print(f"  [!] {f}: 读失败 {exc}")
            continue
        slug = st.get("slug", f.parent.name)
        gates = " ".join(f"{k}={v}" for k, v in sorted(st.get("gates", {}).items()))
        due_item = None
        nxt = st.get("next_check_at")
        if nxt:
            try:
                dt = parse_dt(nxt)
            except Exception as exc:  # noqa: BLE001
                print(f"  [!] {f}: next_check_at 解析失败 {exc}")
                dt = None
            if dt is not None and dt <= now:
                due_item = (dt, f"[DUE] {slug}  {st.get('stage')}  {gates}  · 已到 {dt.isoformat()}  · {st.get('next_check_note', '')}".rstrip())
        if due_item is None:
            # 到期提醒第二触发：观察窗已满，但 G1 还没定论（不是 PASS / FAIL）
            obs = st.get("observation") or {}
            we = obs.get("window_end")
            g1 = (st.get("gates") or {}).get("G1")
            if we and g1 not in ("PASS", "FAIL"):
                try:
                    we_dt = parse_dt(we)
                except Exception:  # noqa: BLE001
                    we_dt = None
                if we_dt is not None and we_dt <= now:
                    due_item = (we_dt, f"[DUE] {slug}  {st.get('stage')}  {gates}  · 观察窗已满 {we_dt.isoformat()} 仍未定 G1 → 跑 check_gate.py --run <dir> --write")
        if due_item is None:
            upcoming.append(slug)
        else:
            due.append(due_item)
    if not due:
        print(f"[i] 没有到期复查（扫描 {len(files)} 个 run，{len(upcoming)} 个未到期）")
        return 0
    for _, line in sorted(due, key=lambda x: x[0]):
        print(line)
    return 0


def next_actions(state: dict, now: _dt.datetime | None = None) -> list:
    """按 stage + gates 推出「下一步该做什么」，给 Agent/人接手时看一眼就能干。"""
    now_dt = now or _dt.datetime.now().astimezone()
    stage = state.get("stage", "S0")
    gates = state.get("gates") or {}
    status = state.get("status", "active")
    gates_text = " ".join(f"{k}={v}" for k, v in sorted(gates.items())) or "（空）"
    lines = [f"当前 {stage} · {gates_text}"]

    if status in ("closed", "killed"):
        lines.append(f"status={status}：这个 run 已结束，不再推进。")
        return lines

    lines.append("本阶段：" + STAGE_HINT.get(stage, "（未知阶段）"))
    run_ph = "--run <run>"

    if stage == "S0":
        if gates.get("G0") == "PASS":
            lines.append(f"G0 已 PASS → run_state.py set {run_ph} --stage S1，开始 S1")
        else:
            lines.append(f"收尾：写完 00-brief.md，过 G0 后 run_state.py set {run_ph} --gate G0=PASS --stage S1")
    elif stage in GATE_FOR_STAGE:
        g = GATE_FOR_STAGE[stage]
        v = gates.get(g)
        next_stage = f"S{int(stage[1:]) + 1}"
        if v == "PASS":
            if stage == "S7":
                lines.append("G7 已 PASS → 进入 S8：写 08-decision-retro.md（GO/PIVOT/KILL + 复盘 + 自迭代）")
            else:
                lines.append(f"{g} 已 PASS → run_state.py set {run_ph} --stage {next_stage}，然后做 {next_stage}")
        elif v == "FAIL":
            lines.append(f"{g} FAIL → Pivot（一次只改一个变量，见 references/scoring-rubrics.md §5）或 Kill")
        elif v == "HOLD":
            extra = ""
            if g == "G1":
                we = (state.get("observation") or {}).get("window_end")
                we_dt = None
                if we:
                    try:
                        we_dt = parse_dt(we)
                    except ValueError:
                        we_dt = None
                if we_dt is not None:
                    if now_dt < we_dt:
                        remain = (we_dt - now_dt).total_seconds() / 3600.0
                        extra = f"；观察窗 {we} 满（还剩 {remain:.1f} 小时），到点跑 check_gate.py {run_ph} --write"
                    else:
                        extra = f"；观察窗 {we} 已满 → 立刻跑 check_gate.py {run_ph} --write 定 G1"
            lines.append(f"{g} HOLD：补齐材料后再判{extra}")
        else:
            lines.append(f"{g} 还没判：本阶段做完后判 {g}；过了就 run_state.py set {run_ph} --gate {g}=PASS --stage {next_stage}")
    else:
        lines.append("收尾：写完 08-decision-retro.md，按自迭代协议 log_learning / bump_version / self_check / push")

    if state.get("next_check_at"):
        lines.append(f"下次复查：{state['next_check_at']} {state.get('next_check_note', '')}".rstrip())
    return lines


def cmd_next(args) -> int:
    run_dir = Path(args.run).expanduser().resolve()
    try:
        state = load(run_dir)
    except FileNotFoundError as exc:
        print(f"[x] {exc}", file=sys.stderr)
        return 1
    now_dt = parse_dt(args.now) if args.now else _dt.datetime.now().astimezone()
    for line in next_actions(state, now_dt):
        print(line)
    return 0


def _add_common(p: argparse.ArgumentParser, with_init: bool = False) -> None:
    if with_init:
        p.add_argument("--slug", help="run 的 slug（默认用目录名）")
        p.add_argument("--date", help="创建日期 YYYY-MM-DD（默认今天）")
        p.add_argument("--force", action="store_true", help="覆盖已有 run.json")
    p.add_argument("--stage", choices=[f"S{i}" for i in range(0, 9)])
    p.add_argument("--status", choices=["active", "hold", "paused", "closed", "killed"])
    p.add_argument("--gate", action="append", metavar="G1=PASS", help="写 Gate 结论，可重复")
    p.add_argument("--window-start", help="S1 观察窗起点 ISO 时间（带时区）")
    p.add_argument("--window-hours", type=float, help="观察窗小时数（如 24）")
    p.add_argument("--next-check", help="下次复查时间 ISO 时间（带时区），或 none 清空")
    p.add_argument("--note", help="下次复查说明")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_show = sub.add_parser("show", help="打印某个 run 的台账")
    p_show.add_argument("--run", required=True)
    p_show.set_defaults(func=cmd_show)

    p_init = sub.add_parser("init", help="为已有 run 目录补一份 run.json")
    p_init.add_argument("--run", required=True)
    _add_common(p_init, with_init=True)
    p_init.set_defaults(func=cmd_init)

    p_set = sub.add_parser("set", help="更新 run.json 的字段")
    p_set.add_argument("--run", required=True)
    _add_common(p_set)
    p_set.set_defaults(func=cmd_set)

    p_list = sub.add_parser("list", help="列出 root 下所有 run 的台账")
    p_list.add_argument("--root", required=True)
    p_list.set_defaults(func=cmd_list)

    p_due = sub.add_parser("due", help="列出到期的复查（next_check_at <= now）")
    p_due.add_argument("--root", required=True)
    p_due.add_argument("--now", help="用指定时间判断（测试用）ISO 时间")
    p_due.set_defaults(func=cmd_due)

    p_next = sub.add_parser("next", help="按 stage + gates 打印下一步该做什么")
    p_next.add_argument("--run", required=True)
    p_next.add_argument("--now", help="用指定时间判断（测试用）ISO 时间")
    p_next.set_defaults(func=cmd_next)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except ValueError as exc:
        print(f"[x] {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
