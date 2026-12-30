#!/usr/bin/env python3
"""tests/test_s6_offer.py — s6_offer.py（S6 付费验证看板）的回归测试。"""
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

import s6_offer  # noqa: E402

DEMO = ROOT / "examples" / "demo-run"
TEMPLATE = ROOT / "templates" / "06-offer-test.md"

FILLED = """# 06 · 付费 / 落地页验证 — gout

- 日期：2026-12-30

## 1. Offer 设计

- 产品名（暂定）：GoutNight
- 价格：$9/月
- 包含：夜间痛醒记录 + 饮食提醒 + 周报
- 交付方式：Web App（PWA）
- 付款方式：Stripe

## 2. 落地页 / 测试设置

- 落地页链接：https://goutnight.example.com
- 主标题（用用户原话）：「半夜被痛风疼醒的人」
- 3 个卖点：记录 3 秒 / 提醒不熬夜 / 周报给医生看
- CTA 文案：开始 7 天免费试用
- 开始日期（YYYY-MM-DD）：2026-12-30
- 测试天数（写死）：7 天
- 通过线（写死）：7 天 ≥ 5 个付费 或 ≥ 50 个邮箱

## 3. 投放 / 引流

| 渠道 | 动作 | 预算 | 日期 |
|---|---|---|---|
| FB 群 | 发帖 | $0 | 2026-12-30 |

## 4. 结果

| 指标 | 数值 |
|---|---|
| 访客 | 120 |
| 留资 / 邮箱 | 21 |
| 付费人数 | 2 |
| 收入 | $18 |
| 退款 | 0 |

## 5. Gate G6 判定

- 是否达到通过线：
- 结论：PASS / FAIL
- 若 FAIL：改价格 / 改 offer / 回 S2
"""


class S6OfferTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="dtp-s6-"))
        self.run = self.tmp / "gout"
        self.run.mkdir()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write(self, text: str) -> Path:
        (self.run / "06-offer-test.md").write_text(text, encoding="utf-8")
        return self.run

    # ---- 测试期中间：算进度 + 粗估 ----
    def test_filled_mid_test_board(self):
        res = s6_offer.inspect(self._write(FILLED), now="2027-01-01")  # 第 3 天
        self.assertEqual(res["threshold"]["paid"], 5)
        self.assertEqual(res["threshold"]["leads"], 50)
        self.assertEqual(res["threshold"]["days"], 7)
        self.assertEqual(res["missing"], [])
        self.assertEqual(res["results"], {"visits": 120, "leads": 21, "paid": 2, "revenue": 18, "refunds": 0})
        self.assertEqual(res["timeline"]["start"], "2026-12-30")
        self.assertEqual(res["timeline"]["day"], 3)
        self.assertEqual(res["timeline"]["days_left"], 4)
        self.assertFalse(res["timeline"]["ended"])
        self.assertEqual(res["rates"]["visit_to_paid"], 1.7)
        self.assertEqual(res["rates"]["visit_to_lead"], 17.5)
        self.assertEqual(res["projection"]["projected_paid"], 4.7)
        self.assertFalse(res["projection"]["on_track"])
        self.assertEqual(res["projection"]["paid_gap"], 3)
        self.assertEqual(res["projection"]["leads_gap"], 29)
        self.assertEqual(res["projection"]["need_per_day"], 0.75)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertIn("2 < 通过线 5", res["reason"])
        joined = "\n".join(res["next"])
        self.assertIn("第 3/7 天", joined)
        self.assertIn("达不到线", joined)

    # ---- 空模板：HOLD，缺字段列出来 ----
    def test_blank_template_is_hold(self):
        tpl = TEMPLATE.read_text(encoding="utf-8").replace("{{name}}", "gout").replace("{{date}}", "2026-12-30")
        res = s6_offer.inspect(self._write(tpl), now="2026-12-30")
        self.assertEqual(res["verdict"], "HOLD")
        self.assertIsNone(res["threshold"]["paid"])
        self.assertEqual(res["threshold"]["days"], 7)  # 测试天数（写死）：7 天
        self.assertIsNone(res["results"]["paid"])
        self.assertIsNone(res["timeline"]["day"])      # 没填开始日期
        for key in ("价格", "通过线", "开始日期", "落地页链接"):
            self.assertIn(key, res["missing"])
        self.assertNotIn("测试天数", res["missing"])
        self.assertIn("通过线", res["next"][0])

    # ---- 达标 PASS ----
    def test_pass_when_paid_meets_threshold(self):
        text = FILLED.replace("| 付费人数 | 2 |", "| 付费人数 | 6 |")
        res = s6_offer.inspect(self._write(text), now="2027-01-05")  # 第 7 天（最后一天）
        self.assertEqual(res["verdict"], "PASS")
        self.assertIn("6 ≥ 通过线 5", res["reason"])
        self.assertEqual(res["timeline"]["day"], 7)
        self.assertEqual(res["timeline"]["days_left"], 0)
        self.assertFalse(res["timeline"]["ended"])
        self.assertIn("check_gate.py", res["next"][0])
        self.assertIn("--gate G6 --write", res["next"][0])

    # ---- 窗口结束仍不达标：建议改价格 / offer / 回 S2 ----
    def test_after_window_not_met_advises_pivot(self):
        text = FILLED.replace("| 付费人数 | 2 |", "| 付费人数 | 3 |")
        res = s6_offer.inspect(self._write(text), now="2027-01-10")  # 第 12 天，窗已结束
        self.assertTrue(res["timeline"]["ended"])
        self.assertEqual(res["timeline"]["day"], 7)
        self.assertEqual(res["timeline"]["days_left"], 0)
        self.assertEqual(res["verdict"], "FAIL")
        joined = "\n".join(res["next"])
        self.assertIn("改价格", joined)
        self.assertIn("回 S2", joined)
        self.assertNotIn("还在测试期内", joined)

    # ---- 还没开始 ----
    def test_not_started_yet(self):
        text = FILLED.replace("开始日期（YYYY-MM-DD）：2026-12-30", "开始日期（YYYY-MM-DD）：2027-01-05")
        res = s6_offer.inspect(self._write(text), now="2026-12-30")
        self.assertTrue(res["timeline"]["not_started"])
        self.assertIsNone(res["timeline"]["day"])
        self.assertIsNone(res["projection"]["projected_paid"])
        self.assertEqual(res["verdict"], "FAIL")  # G6 口径只看 paid < 通过线
        joined = "\n".join(res["next"])
        self.assertIn("测试还没开始", joined)      # 不误报「补上开始日期」
        self.assertIn("投放三件套", joined)
        self.assertNotIn("补上「开始日期」", joined)

    # ---- 付费 0：0 不算「没填」 ----
    def test_zero_paid_is_counted_not_missing(self):
        text = FILLED.replace("| 付费人数 | 2 |", "| 付费人数 | 0 |")
        res = s6_offer.inspect(self._write(text), now="2027-01-01")
        self.assertEqual(res["results"]["paid"], 0)
        self.assertEqual(res["projection"]["paid_gap"], 5)
        self.assertEqual(res["projection"]["projected_paid"], 0.0)
        self.assertFalse(res["projection"]["on_track"])
        self.assertEqual(res["verdict"], "FAIL")

    # ---- 「—」/ 空白 视为没填 ----
    def test_dash_values_are_unfilled(self):
        text = FILLED.replace("开始日期（YYYY-MM-DD）：2026-12-30", "开始日期（YYYY-MM-DD）：—")
        text = text.replace("| 付费人数 | 2 |", "| 付费人数 | — |")
        res = s6_offer.inspect(self._write(text), now="2027-01-01")
        self.assertFalse(res["offer"]["开始日期"]["filled"])
        self.assertIn("开始日期", res["missing"])
        self.assertIsNone(res["results"]["paid"])
        self.assertEqual(res["verdict"], "HOLD")
        self.assertIn("还没填付费人数", res["reason"])

    # ---- 通过线只写付费、不写邮箱 ----
    def test_threshold_without_leads(self):
        text = FILLED.replace("- 通过线（写死）：7 天 ≥ 5 个付费 或 ≥ 50 个邮箱", "- 通过线（写死）：7 天 ≥ 5 个付费")
        res = s6_offer.inspect(self._write(text), now="2027-01-01")
        self.assertEqual(res["threshold"]["paid"], 5)
        self.assertIsNone(res["threshold"]["leads"])
        self.assertIsNone(res["projection"]["leads_gap"])

    # ---- 写了付费但没写通过线 → FAIL（与 check_gate G6 同口径）----
    def test_paid_without_threshold_is_fail(self):
        text = FILLED.replace("7 天 ≥ 5 个付费 或 ≥ 50 个邮箱", "____ 个付费 或 ____ 个邮箱")
        res = s6_offer.inspect(self._write(text), now="2027-01-01")
        self.assertIsNone(res["threshold"]["paid"])
        self.assertEqual(res["verdict"], "FAIL")
        self.assertIn("没写通过线", res["reason"])

    # ---- demo-run：手写简化格式也能读 ----
    def test_demo_run_minimal_format(self):
        res = s6_offer.inspect(DEMO, now="2027-01-01")
        self.assertEqual(res["threshold"]["paid"], 5)
        self.assertEqual(res["threshold"]["days"], 7)
        self.assertEqual(res["timeline"]["start"], "2026-12-30")
        self.assertEqual(res["results"]["visits"], 180)
        self.assertEqual(res["results"]["leads"], 46)
        self.assertEqual(res["results"]["paid"], 6)
        self.assertEqual(res["verdict"], "PASS")

    # ---- 缺 06 / CLI ----
    def test_missing_06_raises(self):
        with self.assertRaises(FileNotFoundError):
            s6_offer.inspect(self.tmp / "nope")

    def test_cli_json(self):
        run = self._write(FILLED)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = s6_offer.main(["--run", str(run), "--now", "2027-01-01", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["verdict"], "FAIL")
        self.assertEqual(data["threshold"]["paid"], 5)
        self.assertEqual(data["timeline"]["day"], 3)

    def test_cli_missing_run_exit_1(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = s6_offer.main(["--run", str(self.tmp / "nope")])
        self.assertEqual(code, 1)
        self.assertIn("06-offer-test.md", err.getvalue())


if __name__ == "__main__":
    unittest.main()
