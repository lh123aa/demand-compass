#!/usr/bin/env python3
"""s6_offer.py — S6 付费验证看板：读 06-offer-test.md，算清「第几天 / 还差几个 / 按当前日均能不能过线 / 06 还缺什么」。

不做 Gate 判定（G6 以 check_gate.py --gate G6 为准，本脚本的 verdict 与它同口径，只读不写台账）：
  · Offer / 落地页 / 通过线 字段填了没（06 还缺什么）
  · 测试窗口：开始日期 + 测试天数 → 第几天 / 还剩几天（--now 可指定「今天」，默认系统日期）
  · 通过线进度：付费 x/N、邮箱 x/M、访客→付费 / 访客→留资 转化率
  · 粗估：按当前日均外推到截止日能到几个付费、够不够线；还差多少、剩下每天要几个
  · 下一步提示（对照 SKILL S6 / G6：过线 → check_gate --gate G6 --write；没过 → 改价格 / 改 offer / 回 S2，一次只改一个变量）

用法：
    python3 scripts/s6_offer.py --run runs/gout
    python3 scripts/s6_offer.py --run runs/gout --now 2027-01-02
    python3 scripts/s6_offer.py --run runs/gout --json
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import sys
from pathlib import Path

DEV_DOC = "06-offer-test.md"

# (显示名, 在 `- 键：值` 的键里匹配的关键字)
OFFER_FIELDS = [
    ("产品名", ("产品名",)),
    ("价格", ("价格",)),
    ("包含什么", ("包含",)),
    ("交付方式", ("交付",)),
    ("付款方式", ("付款", "收款")),
    ("落地页链接", ("落地页",)),
    ("主标题", ("主标题",)),
    ("3 个卖点", ("卖点",)),
    ("CTA 文案", ("CTA",)),
    ("开始日期", ("开始日期",)),
    ("测试天数", ("测试天数",)),
]


# ---------------------------------------------------------------- 解析
def _filled(value) -> bool:
    if value is None:
        return False
    s = value.strip()
    if not s or s in ("—", "-", "无"):
        return False
    return not ("____" in s or "…" in s or "待定" in s)


def _kv_fields(text: str) -> dict:
    """把 `- 键：值` 形式的行解析成 {键: 值}（键 = 冒号前整段）。"""
    fields = {}
    for ln in text.splitlines():
        s = ln.strip()
        if not (s.startswith("- ") or s.startswith("* ")):
            continue
        body = s[2:].strip()
        m = re.match(r"^([^：:]{1,40})[：:]\s*(.*)$", body)
        if not m:
            continue
        fields.setdefault(m.group(1).strip(), m.group(2).strip())
    return fields


def _field(fields: dict, *keys):
    for k, v in fields.items():
        if any(x in k for x in keys):
            return v
    return None


def _threshold_line(text: str) -> str:
    for ln in text.splitlines():
        if ("通过线" in ln or "预设线" in ln) and re.search(r"[≥>]|天", ln):
            return ln
    return ""


def _num(cell: str):
    m = re.search(r"-?[\d,]+(?:\.\d+)?", cell or "")
    if not m:
        return None
    try:
        f = float(m.group(0).replace(",", ""))
    except ValueError:
        return None
    return int(f) if f.is_integer() else f


def _parse_results(text: str) -> dict:
    res = {"visits": None, "leads": None, "paid": None, "revenue": None, "refunds": None}
    for ln in text.splitlines():
        s = ln.strip()
        if not (s.startswith("|") and s.endswith("|")):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) < 2 or set(cells[0]) <= set("-: "):
            continue
        key = cells[0]
        if "率" in key:  # 付费率 / 转化率 行不算人数
            continue
        val = _num(cells[1])
        if val is None:
            continue
        if "访客" in key and res["visits"] is None:
            res["visits"] = val
        elif ("邮箱" in key or "留资" in key) and res["leads"] is None:
            res["leads"] = val
        elif "付费" in key and res["paid"] is None:
            res["paid"] = val
        elif "收入" in key and res["revenue"] is None:
            res["revenue"] = val
        elif "退款" in key and res["refunds"] is None:
            res["refunds"] = val
    return res


def _parse_date(value: str):
    if not value:
        return None
    m = re.search(r"(\d{4}-\d{2}-\d{2})", value)
    if not m:
        return None
    try:
        return _dt.date.fromisoformat(m.group(1))
    except ValueError:
        return None


# ---------------------------------------------------------------- 看板
def inspect(run_dir, now=None) -> dict:
    run_dir = Path(run_dir)
    p06 = run_dir / DEV_DOC
    if not p06.is_file():
        raise FileNotFoundError(f"找不到 {p06}")
    text = p06.read_text(encoding="utf-8")
    fields = _kv_fields(text)

    offer = {}
    for label, keys in OFFER_FIELDS:
        v = _field(fields, *keys)
        offer[label] = {"value": (v or "").strip(), "filled": _filled(v)}

    th_line = _threshold_line(text)
    th_vals = [int(x.replace(",", "")) for x in re.findall(r"[≥>]\s*(\d[\d,]*)", th_line)]
    paid_threshold = th_vals[0] if th_vals else None
    leads_threshold = th_vals[1] if len(th_vals) > 1 else None
    offer["通过线"] = {"value": th_line.strip("- ").strip(), "filled": paid_threshold is not None}

    days = None
    v = _field(fields, "测试天数")
    if v:
        m = re.search(r"(\d+)", v)
        days = int(m.group(1)) if m else None
    if days is None and th_line:
        m = re.search(r"(\d+)\s*天", th_line)
        days = int(m.group(1)) if m else None

    start = _parse_date(_field(fields, "开始日期") or "")
    results = _parse_results(text)

    # 时间进度
    now_date = _dt.date.fromisoformat(str(now)[:10]) if now else _dt.date.today()
    timeline = {"start": start.isoformat() if start else None, "day": None, "days": days,
                "days_left": None, "ended": None, "not_started": None}
    if start is not None and days:
        elapsed = (now_date - start).days
        if elapsed < 0:
            timeline["not_started"] = True
        else:
            timeline["not_started"] = False
            timeline["day"] = min(elapsed + 1, days)
            timeline["days_left"] = max(0, days - (elapsed + 1))
            timeline["ended"] = elapsed >= days

    # 转化率
    visits, paid, leads = results["visits"], results["paid"], results["leads"]
    rates = {
        "visit_to_paid": round(paid / visits * 100, 1) if (visits and paid is not None) else None,
        "visit_to_lead": round(leads / visits * 100, 1) if (visits and leads is not None) else None,
    }

    # 粗估：按当前日均外推到截止日
    proj = {"projected_paid": None, "on_track": None, "paid_gap": None,
            "leads_gap": None, "need_per_day": None}
    if paid_threshold is not None and paid is not None:
        proj["paid_gap"] = max(0, paid_threshold - paid)
    if leads_threshold is not None and leads is not None:
        proj["leads_gap"] = max(0, leads_threshold - leads)
    if paid is not None and paid_threshold is not None and timeline["day"] and days:
        projected = round(paid / timeline["day"] * days, 1)
        proj["projected_paid"] = projected
        proj["on_track"] = projected >= paid_threshold
        if proj["paid_gap"] and timeline["days_left"]:
            proj["need_per_day"] = round(proj["paid_gap"] / timeline["days_left"], 2)

    # G6 同口径判定（check_gate.py --gate G6）
    if paid_threshold is None and paid is None:
        verdict, reason = "HOLD", "06 还没写通过线（7 天 ≥ N 个付费）和付费结果"
    elif paid_threshold is None:
        verdict, reason = "FAIL", "没写通过线（写死）：7 天 ≥ N 个付费"
    elif paid is None:
        verdict, reason = "HOLD", f"06 §4 还没填付费人数（通过线 ≥{paid_threshold} 个付费）"
    elif paid >= paid_threshold:
        verdict, reason = "PASS", f"陌生人付费 {paid} ≥ 通过线 {paid_threshold}"
    else:
        verdict, reason = "FAIL", f"陌生人付费 {paid} < 通过线 {paid_threshold}"

    # 下一步
    missing = [k for k, v in offer.items() if not v["filled"]]
    nxt = []
    if verdict == "PASS":
        nxt.append("已达通过线 → 跑 check_gate.py --run <run> --gate G6 --write 写台账；"
                   "run_state.py set --run <run> --gate G6=PASS --stage S7 进开发包")
    elif verdict == "HOLD":
        nxt.append("先把 06 §2 的通过线（写死：7 天 ≥ N 个付费）和 §4 的付费人数填上，再回来看")
    elif timeline.get("ended"):
        nxt.append("测试期已结束仍未过线 → 改价格 / 改 offer / 回 S2（一次只改一个变量），"
                   "并把失败原因写进 08 的 Killer 记录")
    elif timeline.get("day") and timeline.get("days_left") is not None and timeline["days_left"] > 0:
        nxt.append(f"还在测试期内（第 {timeline['day']}/{days} 天，剩 {timeline['days_left']} 天）："
                   "先跑满到截止日，期间每 1–2 天更新一次 06 §4 的访客 / 邮箱 / 付费")
        if proj["need_per_day"] is not None:
            nxt.append(f"要过线剩下每天需 {proj['need_per_day']:g} 个付费；按当前日均预计 {proj['projected_paid']:g} 个 → "
                       f"{'能过线' if proj['on_track'] else '达不到线，提前想好改什么（一次只改一个变量）'}")
    elif timeline.get("not_started"):
        nxt.append(f"测试还没开始（开始日期 {timeline['start']}，今天 {now_date}）：开测前先备齐投放三件套——"
                   "公开可访问的落地页 / 收款链接或邮箱收件方式 / 能发帖的社区账号；到开始日期后每天跑一次本看板")
    else:
        nxt.append("06 §2 补上「开始日期」和「测试天数」才能算第几天 / 还剩几天；今天先按 06 §4 的数字看进度")
    if missing:
        nxt.append("06 还缺字段：" + " / ".join(missing))

    return {
        "run": str(run_dir), "file": str(p06), "now": now_date.isoformat(),
        "offer": offer, "missing": missing,
        "threshold": {"paid": paid_threshold, "leads": leads_threshold, "days": days, "raw": th_line.strip()},
        "results": results, "rates": rates, "timeline": timeline, "projection": proj,
        "verdict": verdict, "reason": reason, "next": nxt,
    }


def _print_human(res: dict, slug: str) -> None:
    th, r, tl, pj, rt = res["threshold"], res["results"], res["timeline"], res["projection"], res["rates"]
    print(f"== S6 付费验证看板 · {slug} ==")
    if th["paid"] is not None:
        line = f"通过线：{th['days'] or '?'} 天 ≥ {th['paid']} 个付费"
        if th["leads"] is not None:
            line += f"（或 ≥ {th['leads']} 个邮箱）"
    else:
        line = "通过线：没填（06 §2 写死：7 天 ≥ N 个付费）"
    print(line)

    if tl.get("not_started"):
        print(f"时间：还没开始（开始日期 {tl['start']} 在今天 {res['now']} 之后）")
    elif tl.get("day"):
        tail = "测试期已结束" if tl.get("ended") else f"剩 {tl['days_left']} 天"
        print(f"时间：第 {tl['day']}/{th['days']} 天（{tail}）")
    else:
        print("时间：06 §2 没填「开始日期」→ 算不了第几天（填成 2026-12-30 这种日期）")

    parts = []
    for k, label in (("visits", "访客"), ("leads", "邮箱/留资"), ("paid", "付费"),
                     ("revenue", "收入"), ("refunds", "退款")):
        if r[k] is not None:
            parts.append(f"{label} {r[k]}")
    print("当前结果：" + (" · ".join(parts) if parts else "06 §4 还没填数字"))

    if th["paid"] is not None and r["paid"] is not None:
        s = f"进度：付费 {r['paid']}/{th['paid']}（{r['paid'] / th['paid'] * 100:.0f}%）"
        if th["leads"] is not None and r["leads"] is not None:
            s += f" · 邮箱 {r['leads']}/{th['leads']}（{r['leads'] / th['leads'] * 100:.0f}%）"
        if rt["visit_to_paid"] is not None:
            s += f" · 访客→付费 {rt['visit_to_paid']}%"
        print(s)

    if pj["projected_paid"] is not None:
        s = (f"按当前日均粗估：到第 {th['days']} 天付费 ≈ {pj['projected_paid']:g} 个 → "
             f"{'能过线' if pj['on_track'] else '达不到线'}")
        if pj["paid_gap"]:
            s += f"（还差 {pj['paid_gap']} 个"
            if pj["need_per_day"] is not None:
                s += f"，剩 {tl['days_left']} 天，每天需 {pj['need_per_day']:g} 个"
            s += "）"
        print(s)

    print(f"G6 口径：{res['verdict']} — {res['reason']}")
    for n in res["next"]:
        print(f"下一步：{n}")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--run", required=True, help="run 目录（含 06-offer-test.md）")
    p.add_argument("--now", help="「今天」的日期（YYYY-MM-DD），默认系统日期")
    p.add_argument("--json", action="store_true", help="输出 JSON")
    args = p.parse_args(argv)

    run_dir = Path(args.run).expanduser().resolve()
    try:
        res = inspect(run_dir, now=args.now)
    except FileNotFoundError as exc:
        print(f"[x] {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        _print_human(res, run_dir.name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
