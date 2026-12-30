#!/usr/bin/env python3
"""tests/test_trace_refs.py — trace_refs.py 证据追溯 + check_run E8 悬空引用的回归测试。"""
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

import check_run  # noqa: E402
import trace_refs  # noqa: E402

DEMO = ROOT / "examples" / "demo-run"
NOW = "2026-12-30T12:00:00+03:00"


class TraceRefsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="dtp-trace-"))
        self.run = self.tmp / "run"
        shutil.copytree(DEMO, self.run)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ---- helpers ----
    def _append(self, name, text):
        p = self.run / name
        p.write_text(p.read_text(encoding="utf-8") + "\n" + text + "\n", encoding="utf-8")

    def _insert_01_row(self, row):
        """在 01 §5 之前插一行（仍属于 §4 回复证据表）。"""
        p = self.run / "01-social-validation.md"
        lines = p.read_text(encoding="utf-8").splitlines()
        i = next(k for k, ln in enumerate(lines) if ln.startswith("## 5."))
        lines.insert(i, row)
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # ---- demo-run ----
    def test_demo_run_clean(self):
        res = trace_refs.inspect(DEMO)
        self.assertEqual(res["verdict"], "OK")
        self.assertEqual(res["dangling"], [])
        self.assertEqual(res["defined"], ["R-01", "R-02", "R-03", "R-04"])
        self.assertEqual(res["defined_count"], 4)
        self.assertIn("R-01", res["referenced"])
        self.assertIn("R-02", res["referenced"])
        self.assertIn("R-03", res["referenced"])
        self.assertEqual(res["unused"], ["R-04"])  # N 类回复没被后面阶段引用，只提示
        self.assertIn("02-pain-map.md", res["by_file"])

    # ---- 悬空引用 ----
    def test_dangling_detected(self):
        self._append("02-pain-map.md", "- 补充依据：R-99 也说过同样的话")
        res = trace_refs.inspect(self.run)
        self.assertEqual(res["verdict"], "DANGLING")
        self.assertEqual(res["dangling"], [{"file": "02-pain-map.md", "id": "R-99"}])
        self.assertEqual(res["unused"], ["R-04"])

    def test_dangling_in_07_detected(self):
        self._append("07-PRD.md", "- 需求来源：R-07")
        res = trace_refs.inspect(self.run)
        self.assertIn({"file": "07-PRD.md", "id": "R-07"}, res["dangling"])

    def test_unpadded_reference_is_ok(self):
        self._append("03-market.md", "- 依据 R-1（不补零也认）")
        res = trace_refs.inspect(self.run)
        self.assertEqual(res["verdict"], "OK", res["dangling"])

    def test_unused_evidence_tip(self):
        self._insert_01_row("| R-05 | P-03 | u/newguy | 2026-12-30 12:30 | one more quote | 又一条原话 | **P** | 中 |")
        res = trace_refs.inspect(self.run)
        self.assertEqual(res["verdict"], "OK")
        self.assertEqual(res["unused"], ["R-04", "R-05"])

    def test_empty_stage_files_no_dangling(self):
        # 02–08 是空模板（没有 R-数字）→ 不误报
        (self.run / "02-pain-map.md").write_text("# 02 · 真痛点\n\n来源（R-xx，多个用 / 分隔）\n", encoding="utf-8")
        res = trace_refs.inspect(self.run)
        self.assertEqual(res["verdict"], "OK")
        res7 = trace_refs.inspect(self.run)
        self.assertNotIn("02-pain-map.md", res7["by_file"])

    # ---- check_run E8 ----
    def test_check_run_clean_on_demo(self):
        res = check_run.inspect(self.run, now=NOW)
        self.assertEqual(res["errors"], [])
        self.assertEqual(res["verdict"], "OK")

    def test_check_run_catches_dangling(self):
        self._append("04-competitors.md", "- 空位依据：R-42 的抱怨")
        res = check_run.inspect(self.run, now=NOW)
        self.assertEqual(res["verdict"], "ERRORS")
        self.assertTrue(any("悬空证据引用" in e and "R-42" in e for e in res["errors"]), res["errors"])

    # ---- CLI ----
    def test_main_ok_exit_0(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = trace_refs.main(["--run", str(self.run)])
        self.assertEqual(code, 0)
        self.assertIn("证据链追溯通过", buf.getvalue())
        self.assertIn("R-04", buf.getvalue())  # 未被引用提示

    def test_main_dangling_exit_1(self):
        self._append("05-wedge.md", "- 楔子依据 R-88")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = trace_refs.main(["--run", str(self.run), "--json"])
        self.assertEqual(code, 1)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["verdict"], "DANGLING")
        self.assertEqual(data["dangling"], [{"file": "05-wedge.md", "id": "R-88"}])

    def test_main_missing_01_exit_1(self):
        (self.run / "01-social-validation.md").unlink()
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = trace_refs.main(["--run", str(self.run)])
        self.assertEqual(code, 1)
        self.assertIn("01-social-validation.md", err.getvalue())


if __name__ == "__main__":
    unittest.main()
