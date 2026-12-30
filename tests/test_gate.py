#!/usr/bin/env python3
"""tests/test_gate.py — check_gate.py / run_state.py 的回归测试（python3 -m unittest discover -s tests）"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import check_gate  # noqa: E402
import run_state  # noqa: E402

HEADER = ("| ID | 帖子 | 回复人 | 日期 | 原文（verbatim） | 中文翻译 | 代码（P/A/$/N/Q/X） | 证据等级 |\n"
          "|---|---|---|---|---|---|---|---|")


def _md(rows, pending_posts=0):
    post_rows = "\n".join(
        f"| P-{i:02d} | fb | 提问 | 11:15 | {'待审' if i <= pending_posts else '已上线'} | — | — | — |"
        for i in range(1, 4)
    )
    return f"""# 01 · 社媒实证 — t

## 3. 发帖记录

| ID | 平台/社区 | 类型 | 发布时间 | 状态(待审/已上线/被删) | 赞 | 评论 | 链接 |
|---|---|---|---|---|---|---|---|
{post_rows}

## 4. 回复证据（原文 + 中文）

{HEADER}
{rows}

## 5. 信号汇总

- P（痛点自述，去重人数）：0
- A（现有替代）：0
- $（付费信号）：0
"""


def make_run(tmpdir, rows, window_hours=24, with_state=True):
    d = Path(tmpdir) / "t"
    d.mkdir()
    (d / "01-social-validation.md").write_text(_md(rows), encoding="utf-8")
    if with_state:
        st = run_state.new_state("t", "2026-12-30")
        st["stage"] = "S1"
        st["observation"] = {
            "started_at": "2026-12-30T11:15:00+03:00",
            "hours": window_hours,
            "window_end": run_state.window_end("2026-12-30T11:15:00+03:00", window_hours),
        }
        run_state.save(d, st)
    return d


class CheckGateTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()

    def test_pass_when_thresholds_met(self):
        rows = "\n".join([
            "| R-01 | P-01 | alice | 12-30 | pain | 痛 | **P** | 中 |",
            "| R-02 | P-01 | bob | 12-30 | pain | 痛 | P + A | 中 |",
            "| R-03 | P-02 | carol | 12-30 | pain | 痛 | P + $ | 中 |",
        ])
        d = make_run(self.tmp, rows)
        res = check_gate.evaluate(d, now="2026-12-30T13:00:00+03:00")
        self.assertEqual(res["verdict"], "PASS")
        self.assertEqual((res["counts"]["P"], res["counts"]["A"], res["counts"]["$"]), (3, 1, 1))

    def test_hold_when_window_open(self):
        rows = "| R-01 | P-01 | alice | 12-30 | pain | 痛 | **P** | 中 |"
        d = make_run(self.tmp, rows)
        res = check_gate.evaluate(d, now="2026-12-30T13:00:00+03:00")
        self.assertEqual(res["verdict"], "HOLD")
        self.assertEqual(res["counts"]["P"], 1)
        self.assertEqual(res["remaining_hours"], 22.2)

    def test_fail_when_window_closed(self):
        rows = "| R-01 | P-01 | alice | 12-30 | pain | 痛 | **P** | 中 |"
        d = make_run(self.tmp, rows)
        res = check_gate.evaluate(d, now="2026-12-31T12:00:00+03:00")
        self.assertEqual(res["verdict"], "FAIL")

    def test_gout_like_codes_with_parentheses(self):
        rows = ("| R-01 | P-03 | Michael | 12-30 | x | x | **A**（现有替代：自己试食物）**N**（质疑前提） | 中 |")
        d = make_run(self.tmp, rows)
        res = check_gate.evaluate(d, now="2026-12-30T13:00:00+03:00")
        self.assertEqual(res["counts"], {"P": 0, "A": 1, "$": 0, "N": 1, "Q": 0, "X": 0})
        self.assertEqual(res["verdict"], "HOLD")
        self.assertEqual(res["missing"], ["P 差 3", "$ 差 1"])

    def test_unknown_without_run_json(self):
        rows = "| R-01 | P-01 | alice | 12-30 | pain | 痛 | P | 中 |"
        d = make_run(self.tmp, rows, with_state=False)
        res = check_gate.evaluate(d, now="2026-12-30T13:00:00+03:00")
        self.assertEqual(res["verdict"], "UNKNOWN")

    def test_threshold_not_met_by_same_person_twice(self):
        rows = "\n".join([
            "| R-01 | P-01 | alice | 12-30 | a | a | P | 中 |",
            "| R-02 | P-02 | alice | 12-30 | b | b | P | 中 |",
            "| R-03 | P-03 | alice | 12-30 | c | c | P | 中 |",
        ])
        d = make_run(self.tmp, rows)
        res = check_gate.evaluate(d, now="2026-12-30T13:00:00+03:00")
        self.assertEqual(res["counts"]["P"], 1)  # 同一个人说 3 次只算 1 人
        self.assertEqual(res["verdict"], "HOLD")


class RunStateTest(unittest.TestCase):
    def test_window_end(self):
        self.assertEqual(
            run_state.window_end("2026-12-30T11:15:00+03:00", 24),
            "2026-12-31T11:15:00+03:00",
        )

    def test_new_state_fields(self):
        st = run_state.new_state("gout", "2026-12-30")
        self.assertEqual(st["slug"], "gout")
        self.assertEqual(st["stage"], "S0")
        self.assertEqual(st["gates"], {})
        self.assertIn("history", st)


if __name__ == "__main__":
    unittest.main()
