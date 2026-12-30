#!/usr/bin/env python3
"""tests/test_collect.py — collect_social.py（回填 / 去重 / 截图 / 快照 / G1 写回）+ due 到期提醒。"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import check_gate  # noqa: E402
import collect_social  # noqa: E402
import run_state  # noqa: E402

DOC01 = """# 01 · 社媒实证 — t

## 3. 发帖记录

| ID | 平台/社区 | 类型 | 发布时间 | 状态（截至 15:45） | 赞 | 评论 | 链接 |
|---|---|---|---|---|---|---|---|
| P-01 | FB | 提问 | ~11:15 | 待审 | — | — | — |
| P-03 | FB | 提问 | ~11:15 | 已上线 | 0 | 0 | facebook.com/groups/gotgout/posts/1/ |

## 4. 回复证据（原文 + 中文）

| ID | 帖子 | 回复人 | 日期 | 原文（verbatim） | 中文翻译 | 代码（P/A/$/N/Q/X） | 证据等级 |
|---|---|---|---|---|---|---|---|
| R-01 | P-03 | Michael Pasteur | 2026-12-30 15:20 | I stripped my diet right back. | 我把饮食收得很紧。 | **A**（现有替代）**N**（质疑前提） | 中 |

## 5. 信号汇总

- P（痛点自述，去重人数）：**0**
- A（现有替代）：**1**
- $（付费信号）：**0**
"""


def make_run(tmp, with_window=True):
    d = Path(tmp) / "t"
    d.mkdir()
    (d / "01-social-validation.md").write_text(DOC01, encoding="utf-8")
    if with_window:
        st = run_state.new_state("t", "2026-12-30")
        st["stage"] = "S1"
        st["observation"] = {
            "started_at": "2026-12-30T11:15:00+03:00",
            "hours": 24,
            "window_end": "2026-12-31T11:15:00+03:00",
        }
        run_state.save(d, st)
    return d


def payload(shot=None):
    rep = {
        "post": "P-03", "author": "Jane Doe", "date": "2026-12-30 23:10",
        "text": "I track attacks in a notes app and it's a mess, I would pay $5 for something simple",
        "translation": "我在备忘录里记发作，一团糟，要是简单点我愿意付 5 美元。",
        "codes": "P", "grade": "中",
    }
    if shot:
        rep["shot"] = shot
    return {
        "fetched_at": "2026-12-30T23:15:00+03:00",
        "posts": [
            {"id": "P-01", "status": "已上线", "likes": "2", "comments": "1"},
            {"id": "P-99", "status": "已上线"},
        ],
        "replies": [rep],
    }


class CollectSocialTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = self._tmp.name
        self.run = make_run(self.tmp)

    def tearDown(self):
        self._tmp.cleanup()

    def test_apply_appends_reply_and_updates_post(self):
        summ = collect_social.apply_collect(self.run, payload())
        text = (self.run / "01-social-validation.md").read_text(encoding="utf-8")
        self.assertIn("| R-02 | P-03 | Jane Doe | 2026-12-30 23:10 |", text)
        self.assertIn("**P**", text)
        self.assertIn("| P-01 | FB | 提问 | ~11:15 | 已上线 | 2 | 1 | — |", text)
        self.assertEqual([u["id"] for u in summ["posts_updated"]], ["P-01"])
        self.assertEqual(summ["posts_unmatched"], ["P-99"])
        self.assertTrue((self.run / summ["snapshot"]).is_file())

    def test_counts_after_collect(self):
        collect_social.apply_collect(self.run, payload())
        res = check_gate.evaluate(self.run, now="2026-12-30T23:20:00+03:00")
        self.assertEqual(res["counts"]["P"], 1)
        self.assertEqual(res["counts"]["A"], 1)
        self.assertEqual(res["verdict"], "HOLD")

    def test_second_run_dedupes(self):
        collect_social.apply_collect(self.run, payload())
        summ2 = collect_social.apply_collect(self.run, payload())
        self.assertEqual(summ2["replies_added"], [])
        self.assertEqual(len(summ2["replies_skipped"]), 1)
        text = (self.run / "01-social-validation.md").read_text(encoding="utf-8")
        self.assertEqual(text.count("R-02"), 1)

    def test_shot_copied_and_referenced(self):
        shot = Path(self.tmp) / "raw shot.png"
        shot.write_bytes(b"fakepng")
        summ = collect_social.apply_collect(self.run, payload(str(shot)))
        rel = summ["shots"][0]
        self.assertTrue(rel.startswith("evidence/social/"))
        self.assertTrue((self.run / rel).is_file())
        text = (self.run / "01-social-validation.md").read_text(encoding="utf-8")
        self.assertIn(f"截图 {rel}", text)

    def test_dry_run_does_not_modify(self):
        before = (self.run / "01-social-validation.md").read_text(encoding="utf-8")
        summ = collect_social.apply_collect(self.run, payload(), dry_run=True)
        self.assertEqual(len(summ["replies_added"]), 1)
        self.assertEqual((self.run / "01-social-validation.md").read_text(encoding="utf-8"), before)
        self.assertEqual(summ["snapshot"], None)

    def test_cli_write_sets_gate_hold(self):
        inp = Path(self.tmp) / "in.json"
        inp.write_text(json.dumps(payload(), ensure_ascii=False), encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = collect_social.main(["--run", str(self.run), "--input", str(inp), "--write"])
        self.assertEqual(code, 0)
        state = json.loads((self.run / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(state["gates"]["G1"], "HOLD")
        self.assertEqual(state["history"][-1]["action"], "collect_social")
        self.assertIn("G1：HOLD", buf.getvalue())

    def test_bad_input_returns_2(self):
        bad = Path(self.tmp) / "bad.json"
        bad.write_text(json.dumps({"fetched_at": "2026-12-30T23:15:00+03:00", "posts": [], "replies": []}), encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            code = collect_social.main(["--run", str(self.run), "--input", str(bad)])
        self.assertEqual(code, 2)

    def test_missing_timezone_rejected(self):
        bad = Path(self.tmp) / "bad2.json"
        bad.write_text(json.dumps({"fetched_at": "2026-12-30 23:15", "replies": [{"post": "P-03", "author": "a", "text": "b"}]}), encoding="utf-8")
        with self.assertRaises(ValueError):
            collect_social.load_input(bad)


class DueTest(unittest.TestCase):
    def test_due_lists_next_check_and_full_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # run A：next_check 已到
            a = root / "a"
            a.mkdir()
            st = run_state.new_state("a", "2026-12-30")
            st["next_check_at"] = "2026-12-30T20:00:00+03:00"
            st["next_check_note"] = "中途复查"
            run_state.save(a, st)
            # run B：观察窗已满但 G1 未定
            b = root / "b"
            b.mkdir()
            st = run_state.new_state("b", "2026-12-30")
            st["stage"] = "S1"
            st["observation"] = {"started_at": "2026-12-29T11:15:00+03:00", "hours": 24,
                                 "window_end": "2026-12-30T11:15:00+03:00"}
            run_state.save(b, st)
            # run C：未到期
            c = root / "c"
            c.mkdir()
            st = run_state.new_state("c", "2026-12-30")
            st["next_check_at"] = "2026-12-31T23:00:00+03:00"
            run_state.save(c, st)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                run_state.main(["due", "--root", str(root), "--now", "2026-12-30T21:00:00+03:00"])
            out = buf.getvalue()
            self.assertIn("[DUE] a", out)
            self.assertIn("[DUE] b", out)
            self.assertIn("观察窗已满", out)
            self.assertNotIn("[DUE] c", out)


if __name__ == "__main__":
    unittest.main()
