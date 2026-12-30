#!/usr/bin/env python3
"""tests/test_struct_gates.py — check_gate.py 的结构类 Gate（G0 / G3 / G4 / G6）机检测试。"""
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


class StructGateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="dtp-struct-"))
        self.run = self.tmp / "run"
        shutil.copytree(DEMO, self.run)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _rewrite(self, name, pairs):
        p = self.run / name
        t = p.read_text(encoding="utf-8")
        for old, new in pairs:
            self.assertIn(old, t, f"{name} 缺少片段：{old[:40]!r}")
            t = t.replace(old, new)
        p.write_text(t, encoding="utf-8")

    # ---------------- G0 ----------------
    def test_g0_demo_pass(self):
        res = check_gate.evaluate_g0(self.run)
        self.assertEqual(res["verdict"], "PASS", res)

    def test_g0_blank_template_hold(self):
        shutil.copy(ROOT / "templates" / "00-brief.md", self.run / "00-brief.md")
        res = check_gate.evaluate_g0(self.run)
        self.assertEqual(res["verdict"], "HOLD", res)

    def test_g0_template_filled_pass(self):
        t = (ROOT / "templates" / "00-brief.md").read_text(encoding="utf-8")
        t = t.replace("）：\n", "）：For 独立设计师 who 每月有逾期发票，our X 给提醒，unlike 表格，because 容易忘。\n")
        t = t.replace("| H1 | 痛点真实存在 | |", "| H1 | 痛点真实存在 | S1 两轮 P<3 → 证伪 |")
        t = t.replace("| H2 | 有人愿意付钱 | |", "| H2 | 有人愿意付钱 | 7 天 0 人付费 → 证伪 |")
        t = t.replace("| H3 | 个人开发者 4–8 周能做出来 | |", "| H3 | 个人开发者 4–8 周能做出来 | 要牌照 → 证伪 |")
        t = t.replace("- 个人开发者 / 每周可投入时间：", "- 个人开发者 / 每周可投入时间：1 人 15h/周")
        t = t.replace("## 5. Kill 条件（出现就停）\n\n-\n-\n", "## 5. Kill 条件（出现就停）\n\n- 两轮 P<3 → Kill\n")
        (self.run / "00-brief.md").write_text(t, encoding="utf-8")
        res = check_gate.evaluate_g0(self.run)
        self.assertEqual(res["verdict"], "PASS", res)

    def test_g0_missing_kill_fails(self):
        self._rewrite("00-brief.md", [
            ("- S1 两轮 0 个 P 与 $ 信号\n", ""),
            ("- S6 7 天 0 个陌生人付款\n", ""),
        ])
        res = check_gate.evaluate_g0(self.run)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("Kill" in f for f in res["fails"]), res["fails"])

    def test_g0_missing_hypothesis_fails(self):
        self._rewrite("00-brief.md", [
            ("For 独立设计师（freelance designers）who 每月有 1–3 张逾期未付的发票，our Chasely 给 到期提醒 + 一键发送礼貌催款邮件，unlike 现在靠表格 / 备忘录手动记，because 逾期多半不是客户赖账，而是忘了催。",
             "（还没想好）"),
        ])
        res = check_gate.evaluate_g0(self.run)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("一句话假设" in f for f in res["fails"]), res["fails"])

    # ---------------- G3 ----------------
    def test_g3_demo_pass(self):
        res = check_gate.evaluate_g3(self.run)
        self.assertEqual(res["verdict"], "PASS", res)

    def test_g3_blank_template_hold(self):
        shutil.copy(ROOT / "templates" / "03-market.md", self.run / "03-market.md")
        res = check_gate.evaluate_g3(self.run)
        self.assertEqual(res["verdict"], "HOLD", res)

    def test_g3_missing_revenue_target_fails(self):
        self._rewrite("03-market.md", [("- 目标：月收入 $1,000\n", "")])
        res = check_gate.evaluate_g3(self.run)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("收入目标" in f for f in res["fails"]), res["fails"])

    def test_g3_missing_channel_numbers_fails(self):
        self._rewrite("03-market.md", [
            ("| Reddit / FB 社区 | 5,000 | 10% | 4% | 20 |\n", ""),
            ("| SEO 长尾（第 3 个月起） | 2,000 | 8% | 4% | 6 |\n", ""),
        ])
        res = check_gate.evaluate_g3(self.run)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("渠道表" in f for f in res["fails"]), res["fails"])

    # ---------------- G4 ----------------
    def test_g4_demo_pass(self):
        res = check_gate.evaluate_g4(self.run)
        self.assertEqual(res["verdict"], "PASS", res)

    def test_g4_blank_template_hold(self):
        shutil.copy(ROOT / "templates" / "04-competitors.md", self.run / "04-competitors.md")
        res = check_gate.evaluate_g4(self.run)
        self.assertEqual(res["verdict"], "HOLD", res)

    def test_g4_placeholder_gap_fails(self):
        self._rewrite("04-competitors.md", [
            ("- 愿意用轻量催款提醒、但不想换开票工具的人（R-02 就在用表格）\n- 价格带空位：$5/月 的「只做催款」工具\n",
             "- 空位一句话：「**谁** 在 **什么场景** 下，没有 **什么** 好用的东西」\n"),
        ])
        res = check_gate.evaluate_g4(self.run)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("空位" in f for f in res["fails"]), res["fails"])

    def test_g4_too_few_competitors_fails(self):
        self._rewrite("04-competitors.md", [
            ("| Wave | 直接竞品（开票） | 免费 + 支付手续费 | 有自动提醒 | 「提醒太基础，邮件要自己写」 |\n", ""),
            ("| Bonsai | 直接竞品（全能） | $25/月起 | 有 | 「太重、太贵，小活不需要」 |\n", ""),
        ])
        res = check_gate.evaluate_g4(self.run)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("对比矩阵" in f for f in res["fails"]), res["fails"])

    # ---------------- G6 ----------------
    def test_g6_demo_pass(self):
        res = check_gate.evaluate_g6(self.run)
        self.assertEqual(res["verdict"], "PASS", res)
        self.assertEqual(res["threshold"], 5)
        self.assertEqual(res["paid"], 6)

    def test_g6_blank_template_hold(self):
        shutil.copy(ROOT / "templates" / "06-offer-test.md", self.run / "06-offer-test.md")
        res = check_gate.evaluate_g6(self.run)
        self.assertEqual(res["verdict"], "HOLD", res)

    def test_g6_below_line_fails(self):
        self._rewrite("06-offer-test.md", [("| 付费（陌生人） | 6 |", "| 付费（陌生人） | 3 |")])
        res = check_gate.evaluate_g6(self.run)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("3 < 通过线 5" in f for f in res["fails"]), res["fails"])

    def test_g6_no_threshold_fails(self):
        self._rewrite("06-offer-test.md", [("预设线：7 天 ≥5 个陌生人付费；实际 6", "实际 6")])
        res = check_gate.evaluate_g6(self.run)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("通过线" in f for f in res["fails"]), res["fails"])

    def test_g6_no_paid_yet_hold(self):
        self._rewrite("06-offer-test.md", [("| 付费（陌生人） | 6 |", "| 付费（陌生人） | |")])
        res = check_gate.evaluate_g6(self.run)
        self.assertEqual(res["verdict"], "HOLD", res)

    # ---------------- CLI ----------------
    def test_cli_g0_write(self):
        rc = check_gate.main(["--run", str(self.run), "--gate", "G0", "--write"])
        self.assertEqual(rc, 0)
        st = json.loads((self.run / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(st["gates"]["G0"], "PASS")
        self.assertEqual(st["history"][-1]["action"], "check_gate")


if __name__ == "__main__":
    unittest.main()
