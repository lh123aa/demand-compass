#!/usr/bin/env python3
"""tests/test_score_gates.py — check_gate.py 的 G2（四轴）/ G5（七维）打分机判测试。"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import check_gate  # noqa: E402

DEMO = ROOT / "examples" / "demo-run"


class ScoreGateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="dtp-score-"))
        self.run = self.tmp / "run"
        shutil.copytree(DEMO, self.run)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _rewrite(self, name, pairs):
        p = self.run / name
        t = p.read_text(encoding="utf-8")
        for old, new in pairs:
            self.assertIn(old, t)
            t = t.replace(old, new)
        p.write_text(t, encoding="utf-8")

    # ---------------- G2 ----------------
    def test_g2_demo_pass(self):
        res = check_gate.evaluate_g2(self.run)
        self.assertEqual(res["verdict"], "PASS", res)
        self.assertEqual(res["score"], 16)
        self.assertEqual(res["sources"], 3)

    def test_g2_sum_mismatch_fails(self):
        self._rewrite("02-pain-map.md", [("| 4 | 4 | 4 | 4 | 16/20 |", "| 4 | 4 | 4 | 3 | 16/20 |")])
        res = check_gate.evaluate_g2(self.run)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("之和 15 ≠ 写的总分 16" in f for f in res["fails"]), res["fails"])

    def test_g2_below_threshold_fails(self):
        self._rewrite("02-pain-map.md", [
            ("| 4 | 4 | 4 | 4 | 16/20 |", "| 3 | 3 | 3 | 3 | 12/20 |"),
            ("16/20", "12/20"),
        ])
        res = check_gate.evaluate_g2(self.run)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("< 15" in f for f in res["fails"]), res["fails"])

    def test_g2_single_source_fails(self):
        self._rewrite("02-pain-map.md", [("R-01 / R-02 / R-03", "R-01")])
        res = check_gate.evaluate_g2(self.run)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("来源只有 1 个" in f for f in res["fails"]), res["fails"])

    def test_g2_blank_template_is_hold(self):
        shutil.copy(ROOT / "templates" / "02-pain-map.md", self.run / "02-pain-map.md")
        res = check_gate.evaluate_g2(self.run)
        self.assertEqual(res["verdict"], "HOLD")

    # ---------------- G5 ----------------
    def test_g5_demo_pass(self):
        res = check_gate.evaluate_g5(self.run)
        self.assertEqual(res["verdict"], "PASS", res)
        self.assertEqual(res["score"], 26)
        self.assertEqual(sum(res["scores"].values()), 26)

    def test_g5_sum_mismatch_fails(self):
        self._rewrite("05-wedge.md", [("| 4 | 4 | 4 | 4 | 3 | 3 | 4 | 26/35 |",
                                       "| 4 | 4 | 4 | 4 | 3 | 3 | 4 | 30/35 |")])
        res = check_gate.evaluate_g5(self.run)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("之和 26 ≠ 写的总分 30" in f for f in res["fails"]), res["fails"])

    def test_g5_below_threshold_fails(self):
        self._rewrite("05-wedge.md", [
            ("| 4 | 4 | 4 | 4 | 3 | 3 | 4 | 26/35 |", "| 3 | 3 | 3 | 3 | 3 | 2 | 2 | 19/35 |"),
            ("26/35", "19/35"),
        ])
        res = check_gate.evaluate_g5(self.run)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("< 24" in f for f in res["fails"]), res["fails"])

    def test_g5_vertical_table_supported(self):
        (self.run / "05-wedge.md").write_text("""# 05 · 突破口 — t

## 2. 七维打分（0–5）

| 维度 | 分数 | 理由 |
|---|---|---|
| pain 痛点强度 | 4 | 真痛 |
| gap 竞品空位 | 4 | 空位明显 |
| reach 渠道可达 | 4 | 有渠道 |
| buildable 单人可做 | 4 | 4 周 |
| wtp 付费意愿 | 4 | 有人付费 |
| defensibility 壁垒 | 2 | 一般 |
| compliance 合规 | 4 | 无风险 |
| **合计 /35** | 26 | |

## 5. Gate G5 判定

- 总分：26 / 35
""", encoding="utf-8")
        res = check_gate.evaluate_g5(self.run)
        self.assertEqual(res["verdict"], "PASS", res)
        self.assertEqual(res["score"], 26)

    def test_g5_blank_template_is_hold(self):
        shutil.copy(ROOT / "templates" / "05-wedge.md", self.run / "05-wedge.md")
        res = check_gate.evaluate_g5(self.run)
        self.assertEqual(res["verdict"], "HOLD")

    # ---------------- CLI --write ----------------
    def test_cli_g2_write(self):
        rc = check_gate.main(["--run", str(self.run), "--gate", "G2", "--write"])
        self.assertEqual(rc, 0)
        st = json.loads((self.run / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(st["gates"]["G2"], "PASS")
        self.assertEqual(st["history"][-1]["action"], "check_gate")
        self.assertIn("G2=PASS", st["history"][-1]["detail"])

    def test_cli_g5_json(self):
        rc = check_gate.main(["--run", str(self.run), "--gate", "G5", "--json"])
        self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
