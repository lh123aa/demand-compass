#!/usr/bin/env python3
"""tests/test_example_run.py — 示例 run（examples/demo-run）端到端回归：G1 机判 PASS + G7 开发包 PASS。"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import check_devdoc  # noqa: E402
import check_gate  # noqa: E402

DEMO = ROOT / "examples" / "demo-run"


class ExampleRunTest(unittest.TestCase):
    def test_g1_verdict_pass(self):
        res = check_gate.evaluate(DEMO, now="2026-12-31T10:00:00+03:00")
        self.assertEqual(res["verdict"], "PASS")
        self.assertEqual(res["counts"]["P"], 3)
        self.assertEqual(res["counts"]["A"], 1)
        self.assertEqual(res["counts"]["$"], 1)
        self.assertEqual(res["summary_mismatch"], [])

    def test_devdoc_pass(self):
        res = check_devdoc.validate(DEMO / "07-PRD.md")
        self.assertTrue(res["ok"], res["fails"])
        self.assertEqual(res["stats"]["ac_count"], 10)
        self.assertEqual(res["stats"]["ac_covered"], 10)

    def test_run_json_gates(self):
        st = json.loads((DEMO / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(st["gates"].get("G1"), "PASS")
        self.assertEqual(st["gates"].get("G7"), "PASS")
        self.assertEqual(st["stage"], "S7")

    def test_s0_to_s7_files_exist(self):
        for name in ["00-brief.md", "01-social-validation.md", "02-pain-map.md", "03-market.md",
                     "04-competitors.md", "05-wedge.md", "06-offer-test.md", "07-PRD.md"]:
            self.assertTrue((DEMO / name).is_file(), name)


if __name__ == "__main__":
    unittest.main()
