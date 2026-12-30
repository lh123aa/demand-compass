#!/usr/bin/env python3
"""S8 决策加权分计算器：读 run.json + 02/05/06 → 六项加权总分 + GO / PIVOT / KILL / HOLD。

口径见 references/scoring-rubrics.md §3（v1.12.0 写死）：
  证据强度（G1+G2）  权重 30  = G2 最高分 ÷ 20 × 100（G1 不是 PASS 时 ×0.5，封顶 50）；可用 --evidence 覆盖
  付费意愿（G6）     权重 25  = pass 100（gates.G6=PASS 自动）· strong 70（--wtp strong）· none 30
  竞品空位（G4）     权重 15  = strong 100 · weak 60（G4 PASS 时默认）· none 0（G4 未 PASS 时强制）
  单人可做           权重 15  = fast 100（默认，4–8 周）· mid 60（9–12 周）· slow 40（>12 周）
  渠道可达           权重 10  = clear 100 · mixed 70（默认：有社区但没账号/没验证）· vague 40
  合规               权重 5   = low 100 · mid 60（默认：敏感领域但非受监管，有免责声明）· high 0

决策：≥70 GO；50–69 PIVOT；<50 KILL。G6 不是 PASS 时不许 GO（G6 FAIL 最高 PIVOT）；
G1 没定论（HOLD/UNKNOWN）→ HOLD，不硬判。只读，不写台账。

用法：
  python3 scripts/score_run.py --run runs/<slug>
  python3 scripts/score_run.py --run runs/<slug> --reach mixed --compliance mid --gap weak --build fast
  python3 scripts/score_run.py --run runs/<slug> --json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_gate  # noqa: E402
import s6_offer  # noqa: E402

WEIGHTS = {"evidence": 30, "wtp": 25, "gap": 15, "build": 15, "reach": 10, "compliance": 5}

GAP = {"strong": (100, "强空位"), "weak": (60, "弱空位"), "none": (0, "没空位")}
BUILD = {"fast": (100, "4–8 周"), "mid": (60, "9–12 周"), "slow": (40, ">12 周")}
REACH = {"clear": (100, "明确"), "mixed": (70, "有社区但缺账号/未验证"), "vague": (40, "模糊")}
COMPLIANCE = {"low": (100, "低风险"), "mid": (60, "敏感领域·有免责声明"), "high": (0, "高风险")}
WTP = {"pass": (100, "G6 通过"), "strong": (70, "有强信号"), "none": (30, "无信号")}

DEFAULTS = {"gap": "weak", "build": "fast", "reach": "mixed", "compliance": "mid"}


def _load_run(run_dir: Path) -> dict:
    p = run_dir / "run.json"
    if not p.is_file():
        raise FileNotFoundError(f"找不到 {p}（先 new_run.py 建 run）")
    return json.loads(p.read_text(encoding="utf-8"))


def _g2_score(run_dir: Path):
    try:
        res = check_gate.evaluate_g2(run_dir)
    except FileNotFoundError:
        return None
    return res.get("score")


def inspect(run_dir, *, now: str | None = None, evidence: int | None = None,
            wtp: str | None = None, gap: str | None = None,
            build: str | None = None, reach: str | None = None,
            compliance: str | None = None) -> dict:
    run_dir = Path(run_dir)
    state = _load_run(run_dir)
    gates = state.get("gates") or {}
    g1, g4, g6 = gates.get("G1"), gates.get("G4"), gates.get("G6")
    used_defaults = []

    # ---- 证据强度 ----
    g2s = _g2_score(run_dir)
    if evidence is not None:
        ev_score, ev_note = max(0, min(100, int(evidence))), "手动覆盖 --evidence"
    elif g2s is None:
        ev_score, ev_note = 0, "02 还没打分（读不到 G2 最高分）→ 记 0"
    else:
        ev_score = max(0, min(100, round(g2s / 20 * 100)))
        ev_note = f"G2 最高分 {g2s}/20 × 100 = {ev_score}"
        if g1 != "PASS":
            ev_score = min(50, round(ev_score * 0.5))
            ev_note += f"；G1={g1 or '未记'} 不是 PASS → ×0.5 封顶 50 → {ev_score}"

    # ---- 付费意愿 ----
    if wtp is None:
        wtp_key = "pass" if g6 == "PASS" else "none"
        wtp_note = f"自动：gates.G6={g6 or '未记'} → {wtp_key}"
    else:
        wtp_key = wtp
        wtp_note = "手动 --wtp"
    wtp_score, wtp_label = WTP[wtp_key]

    # ---- 竞品空位 ----
    if gap is None:
        gap_key = "weak" if g4 == "PASS" else "none"
        gap_note = f"默认：gates.G4={g4 or '未记'} → {gap_key}（--gap 可改）" if g4 == "PASS" else \
                   f"gates.G4={g4 or '未记'} → 没过 G4 记 none"
    else:
        gap_key = gap
        gap_note = "手动 --gap"
    gap_score, gap_label = GAP[gap_key]
    if gap is None and gap_key == "weak":
        used_defaults.append("gap")

    # ---- 单人可做 / 渠道 / 合规 ----
    build_key = build or DEFAULTS["build"]
    reach_key = reach or DEFAULTS["reach"]
    comp_key = compliance or DEFAULTS["compliance"]
    for k, given in (("build", build), ("reach", reach), ("compliance", compliance)):
        if given is None:
            used_defaults.append(k)
    build_score, build_label = BUILD[build_key]
    reach_score, reach_label = REACH[reach_key]
    comp_score, comp_label = COMPLIANCE[comp_key]

    dims = [
        {"key": "evidence", "label": "证据强度（G1+G2）", "weight": WEIGHTS["evidence"],
         "score": ev_score, "weighted": round(ev_score * WEIGHTS["evidence"] / 100, 1), "note": ev_note},
        {"key": "wtp", "label": "付费意愿（G6）", "weight": WEIGHTS["wtp"],
         "score": wtp_score, "weighted": round(wtp_score * WEIGHTS["wtp"] / 100, 1),
         "note": f"{wtp_note}（{wtp_label}）"},
        {"key": "gap", "label": "竞品空位（G4）", "weight": WEIGHTS["gap"],
         "score": gap_score, "weighted": round(gap_score * WEIGHTS["gap"] / 100, 1),
         "note": f"{gap_note}（{gap_label}）"},
        {"key": "build", "label": "单人可做", "weight": WEIGHTS["build"],
         "score": build_score, "weighted": round(build_score * WEIGHTS["build"] / 100, 1),
         "note": f"{'默认 ' if 'build' in used_defaults else ''}{build_key}（{build_label}，--build 可改）"},
        {"key": "reach", "label": "渠道可达", "weight": WEIGHTS["reach"],
         "score": reach_score, "weighted": round(reach_score * WEIGHTS["reach"] / 100, 1),
         "note": f"{'默认 ' if 'reach' in used_defaults else ''}{reach_key}（{reach_label}，--reach 可改）"},
        {"key": "compliance", "label": "合规", "weight": WEIGHTS["compliance"],
         "score": comp_score, "weighted": round(comp_score * WEIGHTS["compliance"] / 100, 1),
         "note": f"{'默认 ' if 'compliance' in used_defaults else ''}{comp_key}（{comp_label}，--compliance 可改）"},
    ]
    total = round(sum(d["weighted"] for d in dims), 1)
    band = "GO" if total >= 70 else ("PIVOT" if total >= 50 else "KILL")

    # ---- G6 时间/进度（有 06 才算） ----
    s6 = None
    try:
        s6 = s6_offer.inspect(run_dir, now=now)
    except FileNotFoundError:
        s6 = None

    next_check = state.get("next_check_at")
    nxt = []
    if g1 in (None, "", "HOLD", "UNKNOWN"):
        decision = "HOLD"
        reason = f"G1 还没定论（gates.G1={g1 or '未记'}）：先跑 python3 scripts/check_gate.py --run <run> --write 看 G1 三态，别硬判"
        nxt.append("python3 scripts/check_gate.py --run <run> --write（G1 PASS/FAIL/HOLD 三态，按观察窗算）")
    elif g1 == "FAIL":
        decision = "PIVOT"
        reason = "G1=FAIL：社媒实证没过 → 回 S1 换社区 / 话术 / 人群（一次只改一个变量），不许往 S6/S7 走"
        nxt.append("回 S1：按 08 复盘写明改哪个变量（社区/话术/人群，一次一个）→ 重开观察窗")
    elif g6 in (None, "", "HOLD"):
        decision = "HOLD"
        if s6 and not s6.get("missing"):
            tl, th, r = s6["timeline"], s6["threshold"], s6["results"]
            if tl.get("not_started"):
                stage_txt = f"测试还没开始（开始日期 {tl['start']}）"
            elif tl.get("day"):
                stage_txt = f"第 {tl['day']}/{th['days']} 天" + ("（已结束）" if tl.get("ended") else "")
            else:
                stage_txt = "06 §2 没填开始日期"
            reason = (f"G6 未出结果（{stage_txt}；访客 {r.get('visits')} · 邮箱/留资 {r.get('leads')} · "
                      f"付费 {r.get('paid')}，通过线 ≥{th.get('paid')} 付费 或 ≥{th.get('leads')} 邮箱）→ 按流程 HOLD"
                      + (f"，复查 {next_check}" if next_check else ""))
        else:
            reason = "G6 未出结果（06 还没填完/还没到 S6）→ 按流程 HOLD" + (f"，复查 {next_check}" if next_check else "")
        nxt.append("按 run.json next_check_at 复查：更新 06 §4 → python3 scripts/check_gate.py --run <run> --gate G6 --write → 重跑 score_run.py")
        if state.get("next_check_note"):
            nxt.append(f"复查备注：{state['next_check_note']}")
    elif g6 == "PASS":
        if total >= 70:
            decision, reason = "GO", f"G6=PASS 且加权分 {total} ≥ 70 → GO，进 S7"
            nxt.append("进 S7：写 07-PRD.md（需求基线 + 规格 + ≥10 条 AC + ≤10 条 P0）→ python3 scripts/check_devdoc.py --run <run> --write")
        elif total >= 50:
            decision, reason = "PIVOT", f"G6=PASS 但加权分 {total} 落在 50–69 → PIVOT（有一项拖后腿，写明改哪个变量）"
            nxt.append("按 08 复盘写明改哪个变量 → 回对应阶段重跑")
        else:
            decision, reason = "KILL", f"G6=PASS 但加权分 {total} < 50 → KILL（记录到 08，保留证据）"
            nxt.append("把结论记进 08-decision-retro.md，保留证据不删")
    elif g6 == "FAIL":
        if total >= 50:
            decision = "PIVOT"
            reason = f"G6=FAIL（付费没过线）→ 最高只能 PIVOT；加权分 {total} → 按 50–69 档 PIVOT（写明改价格/offer/渠道哪一个）"
            nxt.append("改一个变量（价格 / offer / 渠道）→ 回 S5 或 S6 重测；不要直接进 S7")
        else:
            decision = "KILL"
            reason = f"G6=FAIL 且加权分 {total} < 50 → KILL（记录到 08，保留证据）"
            nxt.append("把结论记进 08-decision-retro.md，保留证据不删")
    else:
        decision, reason = band, f"G6={g6}（未知取值）→ 按分数档 {band}"

    return {"run": str(run_dir), "slug": state.get("slug", run_dir.name), "stage": state.get("stage"),
            "gates": gates, "dims": dims, "total": total, "band": band,
            "decision": decision, "reason": reason, "next": nxt,
            "defaults_used": used_defaults,
            "next_check_at": next_check,
            "g6_dashboard": None if s6 is None else {
                "missing": s6.get("missing"), "timeline": s6.get("timeline"),
                "results": s6.get("results"), "threshold": s6.get("threshold")}}


def _print_human(res: dict) -> None:
    print(f"== S8 决策加权分 · {res['slug']} ==")
    print(f"阶段：{res.get('stage')} · gates：" + " ".join(f"{k}={v}" for k, v in sorted(res["gates"].items())))
    for d in res["dims"]:
        print(f"  {d['label']}  ×{d['weight']}%  {d['score']:>3} → {d['weighted']:>4}  ｜ {d['note']}")
    print(f"总分：{res['total']} / 100（{res['band']} 区间）")
    print(f"决策：{res['decision']} — {res['reason']}")
    for n in res["next"]:
        print(f"下一步：{n}")
    if res["defaults_used"]:
        print(f"[提示] 用了默认判断档位：{'、'.join(res['defaults_used'])}（可用 --gap/--build/--reach/--compliance 覆盖）")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--run", required=True, help="run 目录（含 run.json）")
    p.add_argument("--now", help="「今天」（YYYY-MM-DD），默认系统日期（传给 S6 看板）")
    p.add_argument("--evidence", type=int, help="覆盖证据强度（0–100）；默认 G2 最高分 ÷ 20 × 100")
    p.add_argument("--wtp", choices=sorted(WTP), help="付费意愿档位；默认自动（G6=PASS→pass，否则 none）")
    p.add_argument("--gap", choices=sorted(GAP), help="竞品空位档位；默认 weak（G4 PASS）/ none")
    p.add_argument("--build", choices=sorted(BUILD), help="单人可做档位；默认 fast")
    p.add_argument("--reach", choices=sorted(REACH), help="渠道可达档位；默认 mixed")
    p.add_argument("--compliance", choices=sorted(COMPLIANCE), help="合规档位；默认 mid")
    p.add_argument("--json", action="store_true", help="输出 JSON")
    args = p.parse_args(argv)

    run_dir = Path(args.run).expanduser().resolve()
    try:
        res = inspect(run_dir, now=args.now, evidence=args.evidence, wtp=args.wtp, gap=args.gap,
                      build=args.build, reach=args.reach, compliance=args.compliance)
    except FileNotFoundError as exc:
        print(f"[x] {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        _print_human(res)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
