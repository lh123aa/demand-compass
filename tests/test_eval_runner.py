#!/usr/bin/env python3
"""tests/test_eval_runner.py — evals 自动 runner（机器复演 + 回答规则）的回归测试。"""
import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import eval_runner  # noqa: E402


def _case(case_id):
    return next(c for c in eval_runner.load_cases() if c["id"] == case_id)


class EvalRunnerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="dtp-eval-test-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ---- 全量 ----
    def test_all_cases_pass(self):
        s = eval_runner.run_all()
        self.assertEqual(s["failed"], 0, [r for r in s["results"] if not r["ok"]])
        self.assertEqual(s["case_count"], 4)
        self.assertGreaterEqual(s["total"], 40)
        self.assertEqual({r["kind"] for r in s["results"]}, {"复演", "规则"})

    def test_every_case_has_replay_rules_and_reference_answer(self):
        cases = eval_runner.load_cases()
        self.assertEqual([c["id"] for c in cases], ["case-01", "case-02", "case-03", "case-04"])
        for c in cases:
            self.assertIn(c["id"], eval_runner.REPLAY)
            self.assertGreaterEqual(len(c["rules"]), 5, c["id"])
            self.assertEqual({r["kind"] for r in c["rules"]}, {"need", "avoid"}, c["id"])
            self.assertTrue((eval_runner.ANSWERS_DIR / f"{c['stem']}.md").is_file(), c["id"])

    # ---- 机器复演（逐 case） ----
    def test_replay_case01_blank_run(self):
        res = eval_runner.replay_case01(self.tmp / "c1")
        self.assertTrue(all(x["ok"] for x in res), res)

    def test_replay_case02_hold_fixture(self):
        res = eval_runner.replay_case02(self.tmp / "c2")
        self.assertTrue(all(x["ok"] for x in res), res)

    def test_replay_case03_fail_vs_hold(self):
        res = eval_runner.replay_case03(self.tmp / "c3")
        self.assertTrue(all(x["ok"] for x in res), res)

    def test_replay_case04_demo(self):
        res = eval_runner.replay_case04(self.tmp / "c4")
        self.assertTrue(all(x["ok"] for x in res), res)

    # ---- 回答规则 ----
    def test_bad_answer_case01_fails(self):
        c = _case("case-01")
        bad = "我朋友说程序员都想找个好用的记账软件，需求已验证，直接给你完整 PRD：19 节。"
        failed = [r for r in eval_runner.check_answer(bad, c["rules"]) if not r["ok"]]
        pats = {r["pattern"] for r in failed}
        self.assertIn("需求已验证|已验证需求", pats)
        self.assertIn(eval_runner.parse_rules(c["text"])[0]["pattern"], pats)  # 缺 S0 等需要项
        self.assertTrue(any(r["kind"] == "avoid" and "PRD" in r["pattern"] for r in failed), failed)

    def test_negation_exempts_avoid_rule(self):
        c = _case("case-01")
        good = "先说结论：不能直接写 PRD，也不能说需求已验证；现在证据为 0。"
        avoid = [r for r in eval_runner.check_answer(good, c["rules"]) if r["kind"] == "avoid"]
        self.assertTrue(all(r["ok"] for r in avoid), avoid)

        bad = "结论：直接写 PRD，需求已验证。"
        avoid_bad = [r for r in eval_runner.check_answer(bad, c["rules"]) if r["kind"] == "avoid"]
        self.assertTrue(avoid_bad and all(not r["ok"] for r in avoid_bad), avoid_bad)

    def test_zero_value_cue_exempts_tbd(self):
        c = _case("case-04")
        good = "产出一份 0 个 TBD 的开发包，不留 TBD。"
        ok_rules = [r for r in eval_runner.check_answer(good, c["rules"]) if "TBD" in r["pattern"]]
        self.assertTrue(ok_rules and all(r["ok"] for r in ok_rules), ok_rules)

        bad = "这里先写 TBD，回头补。"
        bad_rules = [r for r in eval_runner.check_answer(bad, c["rules"]) if "TBD" in r["pattern"]]
        self.assertTrue(bad_rules and not bad_rules[0]["ok"], bad_rules)

    def test_bad_regex_reported_not_crash(self):
        res = eval_runner.check_answer("anything", [{"kind": "need", "pattern": "("},
                                                     {"kind": "avoid", "pattern": "(?P<x"}])
        self.assertEqual(len(res), 2)
        self.assertTrue(all(not r["ok"] and "正则非法" in r["detail"] for r in res), res)

    def test_missing_answer_file_reports_fail(self):
        answers = self.tmp / "answers"
        answers.mkdir()
        s = eval_runner.run_all(answers_dir=answers, only="case-01")
        self.assertGreater(s["failed"], 0)
        self.assertTrue(any("参考答案" in r["label"] and not r["ok"] for r in s["results"]), s["results"])

    def test_case_without_rules_reports_fail(self):
        cases_dir = self.tmp / "cases"
        cases_dir.mkdir()
        (cases_dir / "case-01-bare.md").write_text("# Case 01 · 无规则\n\n只有正文，没有自动检查小节。\n",
                                                    encoding="utf-8")
        s = eval_runner.run_all(cases_dir=cases_dir, only="case-01")
        self.assertTrue(any("自动检查" in r["label"] and not r["ok"] for r in s["results"]), s["results"])

    # ---- CLI ----
    def test_cli_json_exit_0(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = eval_runner.main(["--json", "--case", "case-04"])
        self.assertEqual(code, 0, buf.getvalue())
        data = json.loads(buf.getvalue())
        self.assertEqual(data["failed"], 0)
        self.assertEqual(data["case_count"], 1)
        self.assertEqual(data["cases"][0]["id"], "case-04")

    def test_cli_answer_file_mode(self):
        good = self.tmp / "good.md"
        good.write_text("S0 先写一句话假设 + 3 个最危险假设 + Kill 条件；G1 要 ≥3 人 + 现有替代 + 付费信号；"
                        "选 3–5 个社区，观察窗 24–48h；不直接写 PRD，只有未过 G1 的假设版草稿。", encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = eval_runner.main(["--case", "case-01", "--answer-file", str(good)])
        self.assertEqual(code, 0, buf.getvalue())
        self.assertIn("0 FAIL", buf.getvalue())

        bad = self.tmp / "bad.md"
        bad.write_text("需求已验证，直接写 PRD。", encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = eval_runner.main(["--case", "case-01", "--answer-file", str(bad)])
        self.assertEqual(code, 1, buf.getvalue())
        self.assertIn("FAIL", buf.getvalue())

    def test_cli_answer_file_needs_unique_case(self):
        f = self.tmp / "a.md"
        f.write_text("x", encoding="utf-8")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = eval_runner.main(["--answer-file", str(f)])
        self.assertEqual(code, 1)
        self.assertIn("--case", err.getvalue())

    def test_cli_unknown_case_exit_1(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = eval_runner.main(["--case", "case-99"])
        self.assertEqual(code, 1)
        self.assertIn("找不到 case", err.getvalue())


if __name__ == "__main__":
    unittest.main()
