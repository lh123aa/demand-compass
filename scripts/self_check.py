#!/usr/bin/env python3
"""Self-check for the demand-compass skill (structure + consistency + health).

Exit code 0 = all green; 1 = at least one FAIL.
CI 与本地迭代都用它：python3 scripts/self_check.py
"""
import json
import re
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
REQUIRED_TEMPLATES = [
    "00-brief.md", "01-social-validation.md", "02-pain-map.md", "03-market.md",
    "04-competitors.md", "05-wedge.md", "06-offer-test.md", "07-PRD.md",
    "08-decision-retro.md",
]
REQUIRED_REFERENCES = [
    "stages.md", "social-validation-playbook.md", "pain-point-guide.md",
    "competitor-analysis.md", "scoring-rubrics.md", "dev-doc-standard.md",
    "self-evolution.md",
]
REQUIRED_SCRIPTS = ["new_run.py", "log_learning.py", "bump_version.py", "self_check.py",
                    "run_state.py", "check_gate.py", "check_devdoc.py", "collect_social.py",
                    "fetch_social.py", "check_run.py", "trace_refs.py", "eval_runner.py",
                    "s6_offer.py", "score_run.py"]
REQUIRED_TESTS = ["test_gate.py", "test_devdoc.py", "test_collect.py", "test_example_run.py",
                  "test_doctor.py", "test_score_gates.py", "test_struct_gates.py",
                  "test_fetch_social.py", "test_trace_refs.py", "test_e2e_pipeline.py",
                  "test_eval_runner.py", "test_s6_offer.py", "test_score_run.py"]
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")

results = []  # (ok: bool, label: str, detail: str)


def check(ok: bool, label: str, detail: str = ""):
    results.append((bool(ok), label, detail))


def parse_frontmatter(text: str):
    if not text.startswith("---"):
        return None
    parts = text.split("---", 2)
    if len(parts) < 3:
        return None
    fm = {}
    for line in parts[1].splitlines():
        line = line.strip()
        if ":" in line and not line.startswith("#"):
            k, v = line.split(":", 1)
            fm[k.strip()] = v.strip().strip('"').strip("'")
    body = parts[2]
    return fm, body


def main() -> int:
    # ---- 1. 必需文件 ----
    for t in REQUIRED_TEMPLATES:
        p = SKILL_DIR / "templates" / t
        check(p.is_file(), f"template: templates/{t}")
        if p.is_file():
            txt = p.read_text(encoding="utf-8")
            check("{{name}}" in txt and "{{date}}" in txt, f"template 占位符: {t}",
                  "需要同时包含 {{name}} 和 {{date}}")
    for r in REQUIRED_REFERENCES:
        check((SKILL_DIR / "references" / r).is_file(), f"reference: references/{r}")
    for s in REQUIRED_SCRIPTS:
        check((SKILL_DIR / "scripts" / s).is_file(), f"script: scripts/{s}")
    for tn in REQUIRED_TESTS:
        check((SKILL_DIR / "tests" / tn).is_file(), f"tests/{tn} 存在（回归测试）")
    for extra in ["agents/doubao.yaml", "agents/openai.yaml", "VERSION",
                  "CHANGELOG.md", "evals/rubric.md", "learnings/learnings.jsonl", "README.md"]:
        check((SKILL_DIR / extra).is_file(), f"file: {extra}")

    # ---- 2. SKILL.md frontmatter ----
    skill_md = SKILL_DIR / "SKILL.md"
    skill_text = skill_md.read_text(encoding="utf-8") if skill_md.is_file() else ""
    parsed = parse_frontmatter(skill_text)
    check(parsed is not None, "SKILL.md frontmatter 可解析")
    fm = parsed[0] if parsed else {}
    body = parsed[1] if parsed else ""
    display_name = fm.get("display_name", "")
    name = fm.get("name", "")

    check(name == SKILL_DIR.name, "frontmatter.name == 目录名", f"{name!r} vs {SKILL_DIR.name!r}")
    check(bool(display_name), "frontmatter.display_name 非空", display_name)
    check(len(fm.get("description", "")) >= 50, "frontmatter.description 够长(>=50 字符)")
    h1 = next((ln[2:].strip() for ln in body.splitlines() if ln.startswith("# ")), "")
    check(h1 == display_name, "首个 H1 == display_name", f"{h1!r} vs {display_name!r}")
    check("TODO" not in skill_text, "SKILL.md 无 TODO 残留")

    # ---- 3. agents yaml 一致性 ----
    for yml_name in ("doubao.yaml", "openai.yaml"):
        yp = SKILL_DIR / "agents" / yml_name
        if yp.is_file():
            ytxt = yp.read_text(encoding="utf-8")
            m = re.search(r'display_name:\s*"?([^"\n]+)"?', ytxt)
            got = m.group(1).strip() if m else ""
            check(got == display_name, f"{yml_name} display_name 与 SKILL.md 一致", f"{got!r}")
            if yml_name == "doubao.yaml":
                check(f"${name}" in ytxt or "$" + name in ytxt,
                      "doubao.yaml default_prompt 引用 $<name>")
                check("short_description:" in ytxt, "doubao.yaml 有 short_description")

    # ---- 4. SKILL.md 里提到过的路径都真实存在 ----
    refs = set(re.findall(r"`((?:references|templates|scripts|evals|learnings)/[^`\s]+)`", skill_text))
    missing = []
    for ref in sorted(refs):
        if "…" in ref or "<" in ref or ref.endswith("/"):
            continue
        if not (SKILL_DIR / ref).exists():
            missing.append(ref)
    check(not missing, "SKILL.md 引用的文件都存在", ", ".join(missing))
    check("templates/00-brief.md" in skill_text, "SKILL.md 提及模板目录")

    # ---- 5. VERSION / CHANGELOG ----
    version = (SKILL_DIR / "VERSION").read_text(encoding="utf-8").strip() if (SKILL_DIR / "VERSION").is_file() else ""
    check(bool(SEMVER.match(version)), "VERSION 是 x.y.z 语义化版本", version)
    changelog = (SKILL_DIR / "CHANGELOG.md").read_text(encoding="utf-8") if (SKILL_DIR / "CHANGELOG.md").is_file() else ""
    if version:
        check(f"## [{version}]" in changelog, "CHANGELOG 顶部有当前 VERSION 条目", version)

    # ---- 6. evals / learnings ----
    evals_ok = (SKILL_DIR / "evals" / "rubric.md").is_file() and any((SKILL_DIR / "evals" / "cases").glob("*.md"))
    check(evals_ok, "evals/rubric.md + evals/cases/*.md 存在")
    case_files = sorted((SKILL_DIR / "evals" / "cases").glob("*.md"))
    bad_cases = []
    for cf in case_files:
        ct = cf.read_text(encoding="utf-8")
        for sec in ("## 输入", "## 期望行为", "## 不合格表现", "## 检查点"):
            if sec not in ct:
                bad_cases.append(f"{cf.name} 缺 {sec[3:]}")
    check(bool(case_files) and not bad_cases, "evals/cases 结构完整（输入/期望行为/不合格表现/检查点）",
          "; ".join(bad_cases))

    # v1.10.0：每个 case 要有「## 自动检查」的 需要/禁止 规则（正则合法）+ 参考答案（eval_runner 用）
    sys.path.insert(0, str(SKILL_DIR / "scripts"))
    import eval_runner  # noqa: E402
    bad_rules, missing_ans = [], []
    for cf in case_files:
        ct = cf.read_text(encoding="utf-8")
        rules = eval_runner.parse_rules(ct)
        if not rules:
            bad_rules.append(f"{cf.name} 缺「## 自动检查」规则")
        for r in rules:
            try:
                re.compile(r["pattern"])
            except re.error as exc:
                bad_rules.append(f"{cf.name} 正则非法 {r['pattern']!r}: {exc}")
        if not (SKILL_DIR / "evals" / "answers" / f"{cf.stem}.md").is_file():
            missing_ans.append(f"evals/answers/{cf.stem}.md")
    check(bool(case_files) and not bad_rules, "evals/cases 每个 case 有「## 自动检查」需要/禁止 规则且正则合法",
          "; ".join(bad_rules))
    check(bool(case_files) and not missing_ans, "evals/answers 参考答案齐全（每个 case 一份）",
          ", ".join(missing_ans))

    lp = SKILL_DIR / "learnings" / "learnings.jsonl"
    bad, total, warns = 0, 0, []
    if lp.is_file():
        for i, line in enumerate(lp.read_text(encoding="utf-8").splitlines(), 1):
            line = line.strip()
            if not line:
                continue
            total += 1
            try:
                rec = json.loads(line)
                for k in ("id", "date", "stage", "key", "symptom", "status", "recurrence"):
                    if k not in rec:
                        raise ValueError(f"缺字段 {k}")
                if rec.get("recurrence", 1) >= 2 and rec.get("status") == "open":
                    warns.append(rec.get("key", "?"))
            except Exception as exc:  # noqa: BLE001
                bad += 1
                print(f"  [json] learnings.jsonl 第 {i} 行有问题: {exc}")
    check(bad == 0, "learnings.jsonl 每行合法", f"{total} 条")

    # ---- 7. 脚本可编译 ----
    for py in sorted((SKILL_DIR / "scripts").glob("*.py")):
        try:
            compile(py.read_text(encoding="utf-8"), str(py), "exec")
        except SyntaxError as exc:
            check(False, f"语法检查 scripts/{py.name}", str(exc))
    else:
        check(True, "所有 scripts/*.py 语法可编译")

    # ---- 8. 清理残留（init 示例文件） ----
    for leftover in ["scripts/example.py", "references/api_reference.md", "assets/example_asset.txt"]:
        check(not (SKILL_DIR / leftover).exists(), f"init 示例文件已清理: {leftover}")

    # ---- 输出 ----
    fails = [(l, d) for ok, l, d in results if not ok]
    for ok, label, detail in results:
        if ok:
            continue
        print(f"  [FAIL] {label}" + (f" — {detail}" if detail else ""))
    if warns:
        print(f"  [WARN] 重复出现且尚未 fixed 的 key（按协议应改技能并升版）: {sorted(set(warns))}")
    if fails:
        print(f"\n❌ self_check 失败：{len(fails)} / {len(results)} 项未通过")
        return 1
    print(f"✅ self_check 通过：{len(results)} 项全绿（v{version}，learnings {total} 条）")
    return 0


if __name__ == "__main__":
    sys.exit(main())