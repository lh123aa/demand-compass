#!/usr/bin/env python3
"""tests/test_score_run.py — score_run.py（S8 决策加权分计算器）回归测试。"""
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

import score_run  # noqa: E402

DEMO = ROOT / "examples" / "demo-run"


class ScoreRunTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="dtp-score-"))
        self.run = self.tmp / "chasely"
        shutil.copytree(DEMO, self.run)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _patch_gates(self, **changes):
        p = self.run / "run.json"
        state = json.loads(p.read_text(encoding="utf-8"))
        for k, v in changes.items():
            if v is None:
                state["gates"].pop(k, None)
            else:
                state["gates"][k] = v
        p.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---- demo-run：G1–G7 全 PASS → GO ----
    def test_demo_run_is_go(self):
        res = score_run.inspect(DEMO)
        self.assertEqual(res["decision"], "GO")
        self.assertEqual(res["total"], 83.0)
        self.assertEqual(res["band"], "GO")
        self.assertEqual([d["key"] for d in res["dims"]],
                         ["evidence", "wtp", "gap", "build", "reach", "compliance"])
        self.assertEqual(sum(d["weight"] for d in res["dims"]), 100)
        self.assertEqual(res["dims"][0]["score"], 80)   # demo G2 16/20 → 80
        self.assertEqual(res["dims"][1]["score"], 100)  # G6 PASS → 100
        self.assertIn("S7", "\n".join(res["next"]))

    # ---- G6 未记 → HOLD（不许 GO），但总分/区间照算 ----
    def test_g6_missing_is_hold(self):
        self._patch_gates(G6=None, G7=None)
        res = score_run.inspect(self.run, now="2026-12-31")
        self.assertEqual(res["total"], 65.5)
        self.assertEqual(res["band"], "PIVOT")
        self.assertEqual(res["decision"], "HOLD")
        self.assertIn("G6 未出结果", res["reason"])
        self.assertTrue(any("复查" in n for n in res["next"]))

    # ---- G6 FAIL → 最高 PIVOT（哪怕分数 ≥70 也不许 GO） ----
    def test_g6_fail_caps_at_pivot(self):
        self._patch_gates(G6="FAIL", G7=None, G1="PASS", G4="PASS")
        res = score_run.inspect(self.run, gap="strong", build="fast", reach="clear", compliance="low")
        # 24 + 7.5 + 15 + 15 + 10 + 5 = 76.5（分数在 GO 区），G6 FAIL 必须压到 PIVOT
        self.assertEqual(res["total"], 76.5)
        self.assertEqual(res["band"], "GO")
        self.assertEqual(res["decision"], "PIVOT")
        self.assertIn("G6=FAIL", res["reason"])

    def test_g6_fail_low_score_is_kill(self):
        self._patch_gates(G6="FAIL", G7=None)
        res = score_run.inspect(self.run, gap="none", build="slow", reach="vague", compliance="high")
        # 24 + 7.5 + 0 + 6 + 4 + 0 = 41.5 < 50
        self.assertEqual(res["total"], 41.5)
        self.assertEqual(res["decision"], "KILL")

    # ---- G1 没定论 → HOLD；G1 FAIL → PIVOT ----
    def test_g1_hold_is_hold_and_evidence_halved(self):
        self._patch_gates(G1="HOLD", G6=None)
        res = score_run.inspect(self.run, now="2026-12-31")
        self.assertEqual(res["decision"], "HOLD")
        self.assertIn("G1", res["reason"])
        self.assertEqual(res["dims"][0]["score"], 40)   # 80 × 0.5
        self.assertLessEqual(res["dims"][0]["score"], 50)

    def test_g1_fail_is_pivot(self):
        self._patch_gates(G1="FAIL", G6=None)
        res = score_run.inspect(self.run)
        self.assertEqual(res["decision"], "PIVOT")
        self.assertIn("回 S1", res["reason"])

    # ---- 手动档位 & 覆盖 ----
    def test_flags_change_total(self):
        res = score_run.inspect(DEMO, gap="strong", build="fast", reach="clear", compliance="low")
        # 24 + 25 + 15 + 15 + 10 + 5 = 94
        self.assertEqual(res["total"], 94.0)
        self.assertEqual(res["defaults_used"], [])

    def test_evidence_override(self):
        res = score_run.inspect(DEMO, evidence=50)
        self.assertEqual(res["dims"][0]["score"], 50)
        self.assertEqual(res["dims"][0]["weighted"], 15.0)
        self.assertEqual(res["total"], 74.0)

    def test_gap_without_g4_is_zero(self):
        self._patch_gates(G4=None)
        res = score_run.inspect(self.run)
        self.assertEqual(res["dims"][2]["score"], 0)

    def test_defaults_are_reported(self):
        res = score_run.inspect(DEMO)
        self.assertEqual(set(res["defaults_used"]), {"gap", "build", "reach", "compliance"})

    # ---- CLI ----
    def test_cli_json(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = score_run.main(["--run", str(DEMO), "--json"])
        self.assertEqual(code, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["decision"], "GO")
        self.assertEqual(data["total"], 83.0)

    def test_cli_human_mentions_total_and_decision(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = score_run.main(["--run", str(DEMO)])
        out = buf.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("总分：83.0 / 100", out)
        self.assertIn("决策：GO", out)

    def test_cli_missing_run_exit_1(self):
        empty = self.tmp / "nope"
        empty.mkdir()
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = score_run.main(["--run", str(empty)])
        self.assertEqual(code, 1)
        self.assertIn("run.json", err.getvalue())


if __name__ == "__main__":
    unittest.main()
