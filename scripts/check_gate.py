#!/usr/bin/env python3
"""check_gate.py — 机判 8 道 Gate 中除 G7（check_devdoc）外的 7 道：G1 / G2 / G5 / G0 / G3 / G4 / G6。

用法：
    python3 scripts/check_gate.py --run runs/gout
    python3 scripts/check_gate.py --run runs/gout --now 2026-12-31T12:00:00+03:00
    python3 scripts/check_gate.py --run runs/gout --json
    python3 scripts/check_gate.py --run runs/gout --write    # 把判定写回 run.json 的 gates.G1
    python3 scripts/check_gate.py --run runs/gout --gate G2 --write   # 判 02 四轴打分（G2）
    python3 scripts/check_gate.py --run runs/gout --gate G5 --write   # 判 05 七维打分（G5）
    python3 scripts/check_gate.py --run runs/gout --gate G0 --write   # 判 00 立项四件（结构）
    python3 scripts/check_gate.py --run runs/gout --gate G3 --write   # 判 03 市场三件（结构）
    python3 scripts/check_gate.py --run runs/gout --gate G4 --write   # 判 04 竞品矩阵 + 空位（结构）
    python3 scripts/check_gate.py --run runs/gout --gate G6 --write   # 判 06 通过线 vs 付费数

判定规则：
    G1  PASS    P ≥ 3 个不同的人  且  A ≥ 1  且  $ ≥ 1
        HOLD    未达阈值，但观察窗还没满（now < window_end）
        FAIL    观察窗已满（now ≥ window_end），仍未达阈值
        UNKNOWN 没有 run.json / 没有观察窗（只报数，不下结论；--write 也不写台账——run.json 只允许 PASS / FAIL / HOLD）
    G2  PASS    Top 痛点四轴之和 ≥15/20，且来源 ≥2 个，且「四轴之和 == 写的总分」
        HOLD    02 §1 还没填分数（未打分）
        FAIL    算错分 / 低于 15 / 来源 <2
    G5  PASS    七维之和 ≥24/35，且「七维之和 == 写的总分」
        HOLD    05 §2 还没填满七维（未打分）
        FAIL    算错分 / 低于 24
    G0  PASS    一句话假设 + 3 个危险假设（带证伪方式）+ 约束 + Kill 条件都写了
    G3  PASS    收入目标 + 反推算式 + 渠道表数字都写了
    G4  PASS    对比矩阵 ≥3 个（竞品/替代）+ 空位已写
    G6  PASS    陌生人付费 ≥ 写的通过线（通过线 ≥N 个付费）
    （G0/G3/G4/G6 是「结构 + 关键数字」检查：HOLD=还没填，FAIL=缺项；商业对错仍按 scoring-rubrics 人工复核）

数据来源：
    · 01-social-validation.md  §4「回复证据」表 —— G1 数 P/A/$（按「回复人」去重）
    · run.json                 —— G1 观察窗（observation.started_at + hours）、待审帖在 01 §3
    · 02-pain-map.md           §1 痛点主题表 —— G2 四轴（F/S/A/W）+ 来源
    · 05-wedge.md              §2 七维打分表 —— G5 七维（pain/gap/reach/buildable/wtp/defensibility/compliance）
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


# ---------------------------------------------------------------- G2 四轴打分
G2_THRESHOLD = 15
G5_THRESHOLD = 24
G5_DIMS = ["pain", "gap", "reach", "buildable", "wtp", "defensibility", "compliance"]


def _int_cell(cell: str):
    """从单元格抓第一个整数（'16/20'→16，'4'→4，'—'→None）。"""
    m = re.search(r"(\d+)", cell or "")
    return int(m.group(1)) if m else None


def _count_sources(cell: str):
    """来源列：优先数 R-编号；没有就按分隔符数非空段。"""
    codes = re.findall(r"R-\d+", cell or "")
    if codes:
        return len(set(codes))
    parts = [p.strip() for p in re.split(r"[/、,，;；|]+", cell or "") if p.strip()]
    return len([p for p in parts if p not in ("—", "-", "无")])


def evaluate_g2(run_dir) -> dict:
    """G2：读 02-pain-map.md §1 痛点主题表，核对四轴之和、Top 总分 ≥15、来源 ≥2。"""
    run_dir = Path(run_dir)
    p02 = run_dir / "02-pain-map.md"
    if not p02.is_file():
        raise FileNotFoundError(f"找不到 {p02}")
    text = p02.read_text(encoding="utf-8")
    header, rows = _table_rows(_section_lines(text, "1"))

    i_f = _col(header, "F 频率", "频率")
    i_s = _col(header, "S 强度", "强度")
    i_a = _col(header, "A 替代", "替代")
    i_w = _col(header, "W 付费", "付费意愿")
    i_t = _col(header, "总分")
    i_src = _col(header, "来源", "证据")

    scored = []
    fails = []
    for r in rows:
        if max(i_f or 0, i_s or 0, i_a or 0, i_w or 0) >= len(r):
            continue
        vals = [_int_cell(r[i]) if i is not None and i < len(r) else None
                for i in (i_f, i_s, i_a, i_w)]
        if any(v is None for v in vals):
            continue
        f, s, a, w = vals
        total_cell = r[i_t] if i_t is not None and i_t < len(r) else ""
        stated = _int_cell(total_cell)
        label = (r[0] or f"row{len(scored) + 1}").strip("* ") if r else f"row{len(scored) + 1}"
        scored.append({"label": label, "f": f, "s": s, "a": a, "w": w,
                       "sum": f + s + a + w, "stated": stated,
                       "sources": _count_sources(r[i_src]) if i_src is not None and i_src < len(r) else None})
        bad_range = [k for k, v in zip("FSAW", vals) if v < 0 or v > 5]
        if bad_range:
            fails.append(f"「{label}」四轴分数应在 0–5：{'/'.join(bad_range)} 超范围")
        if stated is not None and stated != f + s + a + w:
            fails.append(f"「{label}」四轴之和 {f + s + a + w} ≠ 写的总分 {stated}")

    res = {"gate": "G2", "run": str(run_dir), "threshold": G2_THRESHOLD,
           "rows": len(scored), "score": None, "sources": None, "top": None,
           "fails": fails, "verdict": "HOLD", "reason": ""}

    if not scored:
        res["reason"] = "02 §1 还没填四轴打分（0 行有 F/S/A/W 分数）"
        return res

    top = max(scored, key=lambda x: x["stated"] if x["stated"] is not None else x["sum"])
    score = top["sum"]
    res.update({"score": score, "sources": top["sources"], "top": top["label"]})

    if fails:
        res["verdict"] = "FAIL"
        res["reason"] = f"打分表有 {len(fails)} 处问题（算错分/超范围）"
        return res

    if score < G2_THRESHOLD:
        fails.append(f"Top 痛点「{top['label']}」{score}/20 < {G2_THRESHOLD}")
    if top["sources"] is None:
        fails.append("02 §1 没有「来源」列（无法证明 ≥2 个独立来源）")
    elif top["sources"] < 2:
        fails.append(f"Top 痛点「{top['label']}」来源只有 {top['sources']} 个（需 ≥2）")

    if fails:
        res["verdict"] = "FAIL"
        res["reason"] = "；".join(fails)
    else:
        res["verdict"] = "PASS"
        res["reason"] = f"Top 痛点 {score}/20 ≥ {G2_THRESHOLD}，来源 {top['sources']} 个 ≥ 2"
    return res


def evaluate_g5(run_dir) -> dict:
    """G5：读 05-wedge.md §2 七维打分表（竖表/横表都认），核对之和与通过线 24。"""
    run_dir = Path(run_dir)
    p05 = run_dir / "05-wedge.md"
    if not p05.is_file():
        raise FileNotFoundError(f"找不到 {p05}")
    text = p05.read_text(encoding="utf-8")
    sec = _section_lines(text, "2")
    header, rows = _table_rows(sec)

    scores = {}
    stated = None

    # 横表：表头列名是七维 + 总分列，第一行是 0–5 的数字
    dim_cols = {}
    for d in G5_DIMS:
        for i, h in enumerate(header):
            if d in h.lower():
                dim_cols[d] = i
                break
    if len(dim_cols) >= 5 and rows:
        row = rows[0]
        for d, i in dim_cols.items():
            if i < len(row):
                m = re.search(r"^\s*\**\s*([0-5])\s*\**\s*$", row[i])
                if m:
                    scores[d] = int(m.group(1))
        for cell in row:
            m = re.search(r"(\d+)\s*/\s*35", cell)
            if m:
                stated = int(m.group(1))
    else:
        # 竖表：| 维度 | 分数 | 理由 |，第一列是维度名
        for r in rows:
            if not r:
                continue
            first = r[0].lower()
            if "合计" in r[0] or "total" in first:
                continue
            for d in G5_DIMS:
                if d in first and d not in scores and len(r) > 1:
                    m = re.search(r"([0-5])", r[1])
                    if m:
                        scores[d] = int(m.group(1))
                    break

    if stated is None:
        m = re.search(r"(\d+)\s*/\s*35", "\n".join(sec))
        if m:
            stated = int(m.group(1))

    res = {"gate": "G5", "run": str(run_dir), "threshold": G5_THRESHOLD,
           "scores": scores, "score": None, "stated": stated,
           "fails": [], "verdict": "HOLD", "reason": ""}

    if len(scores) < len(G5_DIMS):
        missing = [d for d in G5_DIMS if d not in scores]
        res["reason"] = f"05 §2 七维还没填完整（缺 {'/'.join(missing)}，已填 {len(scores)}/7）"
        return res

    total = sum(scores.values())
    res["score"] = total
    fails = res["fails"]
    if stated is not None and stated != total:
        fails.append(f"七维之和 {total} ≠ 写的总分 {stated}/35")
    if total < G5_THRESHOLD:
        fails.append(f"七维合计 {total}/35 < {G5_THRESHOLD}")
    if fails:
        res["verdict"] = "FAIL"
        res["reason"] = "；".join(fails)
    else:
        res["verdict"] = "PASS"
        res["reason"] = f"七维合计 {total}/35 ≥ {G5_THRESHOLD}"
    return res


# ---------------------------------------------------------------- 结构类 Gate：G0 / G3 / G4 / G6
def _sections(text: str):
    """按 '## ' 切二级小节，返回 [(heading, lines)]。"""
    secs, cur_h, cur = [], None, []
    for ln in text.splitlines():
        if ln.lstrip().startswith("## "):
            if cur_h is not None:
                secs.append((cur_h, cur))
            cur_h, cur = ln.strip()[3:].strip(), []
        elif cur_h is not None:
            cur.append(ln)
    if cur_h is not None:
        secs.append((cur_h, cur))
    return secs


def _find_section(text: str, *keywords):
    for h, lines in _sections(text):
        if any(k in h for k in keywords):
            return h, lines
    return "", []


def _content_lines(lines):
    out = []
    for ln in lines:
        s = ln.strip()
        if not s or s.startswith("|") or s.startswith("#"):
            continue
        s = re.sub(r"^[-*]\s*", "", s)
        s = re.sub(r"^\d+[.、]\s*", "", s).strip()
        if s and s != "-":
            out.append(s)
    return out


def _has_placeholder(s: str) -> bool:
    return ("____" in s) or ("**谁**" in s) or ("**什么" in s) or ("…" in s)


def evaluate_g0(run_dir) -> dict:
    """G0 结构检查：00-brief.md 是否写齐 一句话假设 / 3 个危险假设 / 约束 / Kill 条件。"""
    run_dir = Path(run_dir)
    p = run_dir / "00-brief.md"
    if not p.is_file():
        raise FileNotFoundError(f"找不到 {p}")
    text = p.read_text(encoding="utf-8")
    fails = []
    filled = 0

    # 1) 一句话假设（同行冒号后，或下一行非空正文）
    hyp = ""
    lines = text.splitlines()
    for i, ln in enumerate(lines):
        if "一句话假设" not in ln:
            continue
        tail = ln.split("：", 1)[1].strip() if "：" in ln else ""
        tail = re.sub(r"^[-*\s]+", "", tail)
        if tail and "…" not in tail and len(tail) >= 15:
            hyp = tail
        else:
            for nx in lines[i + 1:]:
                s = nx.strip()
                if not s:
                    continue
                if s.startswith("#") or s.startswith("|"):
                    break
                hyp = s
                break
        break
    if hyp and "…" not in hyp and len(hyp) >= 15:
        filled += 1
    else:
        fails.append("没写「一句话假设」（For…who…our…unlike…because…）")

    # 2) 3 个危险假设（每个都要写清怎么算被证伪）
    _, sec = _find_section(text, "危险假设", "危险的假设", "最危险")
    n_h = 0
    if sec:
        _, rows = _table_rows([ln for ln in sec if ln.strip().startswith("|")])
        if rows:
            n_h = sum(1 for r in rows if len(r) >= 3 and r[-1].strip().strip("*_ -"))
        else:
            n_h = len([x for x in _content_lines(sec) if len(x) >= 6 and "…" not in x])
    if n_h >= 3:
        filled += 1
    else:
        fails.append(f"危险假设写了 {n_h} 个（需 3 个，且写清「怎么算被证伪」）")

    # 3) 约束（至少 1 条填了值）
    _, sec = _find_section(text, "约束")
    ok_c = False
    for ln in sec:
        s = ln.strip()
        if not s.startswith(("-", "*")):
            continue
        body = s.lstrip("-* ").strip()
        if "：" in body:
            val = body.rsplit("：", 1)[1].strip()
            if len(val) >= 3 and "____" not in val:
                ok_c = True
                break
        elif len(body) >= 8:
            ok_c = True
            break
    if ok_c:
        filled += 1
    else:
        fails.append("约束没填（个人开发者 / 时间 / 预算 / 地区语言 / 渠道）")

    # 4) Kill 条件
    _, sec = _find_section(text, "Kill", "kill", "KILL")
    kills = [x for x in _content_lines(sec) if len(x) >= 4 and "…" not in x]
    if kills:
        filled += 1
    else:
        fails.append("没写 Kill 条件（出现什么信号立刻停）")

    res = {"gate": "G0", "run": str(run_dir), "verdict": "HOLD", "fails": [], "reason": ""}
    if filled == 0:
        res["reason"] = "00-brief.md 还没填（模板空白）"
    elif not fails:
        res["verdict"] = "PASS"
        res["reason"] = "一句话假设 / 3 个危险假设 / 约束 / Kill 条件 都写齐"
    else:
        res["verdict"] = "FAIL"
        res["fails"] = fails
        res["reason"] = "；".join(fails)
    return res


def evaluate_g3(run_dir) -> dict:
    """G3 结构检查：03-market.md 是否写出收入目标、反推算式、可达渠道数字（不判商业对错）。"""
    run_dir = Path(run_dir)
    p = run_dir / "03-market.md"
    if not p.is_file():
        raise FileNotFoundError(f"找不到 {p}")
    text = p.read_text(encoding="utf-8")
    fails = []
    filled = 0

    if re.search(r"(?:收入目标|月收入|收入\s*目标)[^\n]*?([\d][\d,]*)", text):
        filled += 1
    else:
        fails.append("没写收入目标（$ X / 月）")

    _, sec2 = _find_section(text, "反推")
    calc_ok = any(
        re.search(r"\d", x) and "____" not in x and ("=" in x or "÷" in x or "×" in x)
        for x in _content_lines(sec2)
    )
    if calc_ok:
        filled += 1
    else:
        fails.append("§2 反推算式没填（需要付费客户数 = 收入目标 ÷ 单价 = …）")

    _, sec3 = _find_section(text, "渠道")
    ok_ch = False
    if sec3:
        _, rows = _table_rows([ln for ln in sec3 if ln.strip().startswith("|")])
        ok_ch = any(sum(1 for c in r if re.search(r"\d", c)) >= 2 for r in rows if r)
    if ok_ch:
        filled += 1
    else:
        fails.append("§3 渠道表没填数字（渠道 / 可触达量 / 注册率 / 付费率 / 可得客户）")

    res = {"gate": "G3", "run": str(run_dir), "verdict": "HOLD", "fails": [], "reason": ""}
    if filled == 0:
        res["reason"] = "03-market.md 还没填（模板空白）"
    elif not fails:
        res["verdict"] = "PASS"
        res["reason"] = "收入目标 / 反推算式 / 渠道数字 都写了（商业判断仍需按 scoring-rubrics 复核）"
    else:
        res["verdict"] = "FAIL"
        res["fails"] = fails
        res["reason"] = "；".join(fails)
    return res


def evaluate_g4(run_dir) -> dict:
    """G4 结构检查：04-competitors.md 是否填了对比矩阵（≥3）与空位描述。"""
    run_dir = Path(run_dir)
    p = run_dir / "04-competitors.md"
    if not p.is_file():
        raise FileNotFoundError(f"找不到 {p}")
    text = p.read_text(encoding="utf-8")
    fails = []
    filled = 0

    _, sec1 = _find_section(text, "对比矩阵")
    n_comp = 0
    if sec1:
        header, rows = _table_rows([ln for ln in sec1 if ln.strip().startswith("|")])
        name_i = _col(header, "竞品", "方案")
        if name_i is None:
            name_i = 0
        for r in rows:
            if name_i < len(r) and r[name_i].strip() not in ("", "—", "-"):
                n_comp += 1
    if n_comp >= 3:
        filled += 1
    else:
        fails.append(f"对比矩阵只填了 {n_comp} 个竞品/替代（需 ≥3，含直接/通用/人工/不做）")

    _, sec_gap = _find_section(text, "空位")
    gap_ok = False
    for ln in sec_gap:
        s = ln.strip()
        if not s or s.startswith("|") or s.startswith("#"):
            continue
        s = re.sub(r"^[-*]\s*", "", s).strip()
        if len(s) >= 8 and not _has_placeholder(s):
            gap_ok = True
            break
    if gap_ok:
        filled += 1
    else:
        fails.append("空位没写（「谁 在 什么场景 下，没有 什么 好用的东西」）")

    res = {"gate": "G4", "run": str(run_dir), "verdict": "HOLD", "fails": [], "reason": ""}
    if filled == 0:
        res["reason"] = "04-competitors.md 还没填（模板空白）"
    elif not fails:
        res["verdict"] = "PASS"
        res["reason"] = f"对比矩阵 {n_comp} 个 + 空位已写"
    else:
        res["verdict"] = "FAIL"
        res["fails"] = fails
        res["reason"] = "；".join(fails)
    return res


def evaluate_g6(run_dir) -> dict:
    """G6 结构检查：06-offer-test.md 的通过线（写死）与陌生人付费结果。"""
    run_dir = Path(run_dir)
    p = run_dir / "06-offer-test.md"
    if not p.is_file():
        raise FileNotFoundError(f"找不到 {p}")
    text = p.read_text(encoding="utf-8")

    m = re.search(r"(?:通过线|预设线)[^\n]*?[≥>]\s*(\d+)", text)
    threshold = int(m.group(1)) if m else None

    paid = None
    for ln in text.splitlines():
        s = ln.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) >= 2 and "付费" in cells[0] and "率" not in cells[0]:
            mm = re.search(r"(\d+)", cells[1])
            if mm:
                paid = int(mm.group(1))
                break

    res = {"gate": "G6", "run": str(run_dir), "threshold": threshold, "paid": paid,
           "verdict": "HOLD", "fails": [], "reason": ""}
    fails = res["fails"]

    if threshold is None and paid is None:
        res["reason"] = "06 还没写通过线（7 天 ≥ N 个付费）和付费结果"
        return res
    if threshold is None:
        fails.append("没写通过线（写死）：7 天 ≥ N 个付费")
    if paid is None:
        if fails:
            res["verdict"] = "FAIL"
            res["reason"] = "；".join(fails)
        else:
            res["reason"] = f"06 §4 还没填付费人数（通过线 ≥{threshold} 个付费）"
        return res
    if fails:
        res["verdict"] = "FAIL"
        res["reason"] = "；".join(fails)
        return res

    if paid >= threshold:
        res["verdict"] = "PASS"
        res["reason"] = f"陌生人付费 {paid} ≥ 通过线 {threshold}"
    else:
        fails.append(f"陌生人付费 {paid} < 通过线 {threshold}")
        res["verdict"] = "FAIL"
        res["reason"] = fails[0]
    return res


def _print_struct(res: dict, run_slug: str) -> None:
    print(f"== {res['gate']} 结构检查 · {run_slug} ==")
    print(f"判定：{res['verdict']} — {res['reason']}")
    for f in res.get("fails", []):
        print(f"  - {f}")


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


def _print_g2(res: dict, run_slug: str) -> None:
    print(f"== G2 真痛点 · {run_slug} ==")
    print(f"痛点主题 {res['rows']} 个（有效打分）")
    if res["score"] is not None:
        print(f"Top 痛点：「{res['top']}」{res['score']}/20（需 ≥{res['threshold']}）· 来源 {res['sources']} 个（需 ≥2）")
    print(f"判定：{res['verdict']} — {res['reason']}")
    for f in res["fails"]:
        print(f"  - {f}")


def _print_g5(res: dict, run_slug: str) -> None:
    print(f"== G5 突破口 · {run_slug} ==")
    print("七维：" + " ".join(f"{k}={res['scores'].get(k, '-')}" for k in G5_DIMS))
    if res["score"] is not None:
        print(f"合计 {res['score']}/35（需 ≥{res['threshold']}）" + (f" · 写的总分 {res['stated']}/35" if res["stated"] is not None else ""))
    print(f"判定：{res['verdict']} — {res['reason']}")
    for f in res["fails"]:
        print(f"  - {f}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run", required=True, help="run 目录（含 01-social-validation.md 与 run.json）")
    parser.add_argument("--gate", default="G1", choices=["G0", "G1", "G2", "G3", "G4", "G5", "G6"],
                        help="判哪个 Gate：G1 证据表+观察窗 / G2 四轴 / G5 七维 / G0 G3 G4 G6 结构检查")
    parser.add_argument("--now", help="用指定时间做判定（G1 用，ISO 时间带时区）")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    parser.add_argument("--write", action="store_true", help="把判定写回 run.json 的 gates.<gate>")
    args = parser.parse_args(argv)

    run_dir = Path(args.run).expanduser().resolve()
    struct = {"G0": evaluate_g0, "G3": evaluate_g3, "G4": evaluate_g4, "G6": evaluate_g6,
              "G2": evaluate_g2, "G5": evaluate_g5}
    try:
        if args.gate == "G1":
            res = evaluate(run_dir, now=args.now, gate="G1")
        else:
            res = struct[args.gate](run_dir)
    except FileNotFoundError as exc:
        print(f"[x] {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    elif args.gate == "G2":
        _print_g2(res, run_dir.name)
    elif args.gate == "G5":
        _print_g5(res, run_dir.name)
    elif args.gate == "G1":
        _print_human(res, run_dir.name)
    else:
        _print_struct(res, run_dir.name)

    if args.write:
        if res["verdict"] == "UNKNOWN":
            print("[i] 判定是 UNKNOWN（run.json 没有观察窗信息）→ 不写台账；"
                  "先用 run_state.py set --run <run> --window-start <ISO> --window-hours 24 开观察窗")
            return 0
        try:
            state = run_state.load(run_dir)
            state.setdefault("gates", {})[res["gate"]] = res["verdict"]
            if args.gate == "G1":
                detail = f"G1={res['verdict']} P={res['counts']['P']} A={res['counts']['A']} $={res['counts']['$']}"
            elif args.gate == "G2":
                detail = f"G2={res['verdict']} score={res.get('score')} sources={res.get('sources')}"
            elif args.gate == "G5":
                detail = f"G5={res['verdict']} score={res.get('score')}"
            else:
                detail = f"{res['gate']}={res['verdict']}"
            state.setdefault("history", []).append({
                "at": res.get("now") or run_state.now_iso(), "action": "check_gate",
                "detail": detail,
            })
            run_state.save(run_dir, state)
            print(f"[ok] 已写入 run.json：gates.{res['gate']}={res['verdict']}")
        except FileNotFoundError:
            print("[x] 没有 run.json，--write 未执行", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
