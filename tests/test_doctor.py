#!/usr/bin/env python3
"""tests/test_doctor.py — check_run.py 体检 + run_state.py next 的回归测试。"""
import datetime as _dt
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import check_run  # noqa: E402
import run_state  # noqa: E402

DEMO = ROOT / "examples" / "demo-run"
NOW_BEFORE_END = "2026-12-30T12:00:00+03:00"  # demo 观察窗 12-31 09:00 满
NOW_AFTER_END = "2027-01-01T00:00:00+03:00"


class DoctorTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="dtp-doctor-"))
        self.run = self.tmp / "run"
        shutil.copytree(DEMO, self.run)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _state(self):
        return json.loads((self.run / "run.json").read_text(encoding="utf-8"))

    def _write_state(self, st):
        (self.run / "run.json").write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")

    def test_demo_run_is_clean(self):
        res = check_run.inspect(self.run, now=NOW_BEFORE_END)
        self.assertEqual(res["errors"], [])
        self.assertEqual(res["warnings"], [])
        self.assertEqual(res["verdict"], "OK")

    def test_missing_stage_file(self):
        (self.run / "01-social-validation.md").unlink()
        res = check_run.inspect(self.run, now=NOW_BEFORE_END)
        self.assertTrue(any("01-social-validation.md" in e for e in res["errors"]), res["errors"])

    def test_g1_ledger_mismatch(self):
        st = self._state()
        st["gates"]["G1"] = "HOLD"
        self._write_state(st)
        res = check_run.inspect(self.run, now=NOW_BEFORE_END)
        self.assertTrue(any("G1 台账写 HOLD" in e for e in res["errors"]), res["errors"])

    def test_g7_ledger_mismatch(self):
        st = self._state()
        st["gates"]["G7"] = "FAIL"
        self._write_state(st)
        res = check_run.inspect(self.run, now=NOW_BEFORE_END)
        self.assertTrue(any("G7 台账写 FAIL" in e for e in res["errors"]), res["errors"])

    def test_skip_gate(self):
        st = self._state()
        st["gates"]["G1"] = "HOLD"  # G2..G7 还是 PASS → 跳门
        self._write_state(st)
        res = check_run.inspect(self.run, now=NOW_BEFORE_END)
        self.assertTrue(any("跳门" in e for e in res["errors"]), res["errors"])

    def test_g2_score_conflict(self):
        p = self.run / "02-pain-map.md"
        p.write_text(p.read_text(encoding="utf-8").replace("16/20", "12/20"), encoding="utf-8")
        res = check_run.inspect(self.run, now=NOW_BEFORE_END)
        self.assertTrue(any("G2 台账写 PASS" in e and "之和" in e for e in res["errors"]), res["errors"])

    def test_g5_score_conflict(self):
        p = self.run / "05-wedge.md"
        p.write_text(p.read_text(encoding="utf-8").replace("26/35", "20/35"), encoding="utf-8")
        res = check_run.inspect(self.run, now=NOW_BEFORE_END)
        self.assertTrue(any("G5 台账写 PASS" in e and "之和" in e for e in res["errors"]), res["errors"])

    def test_evidence_file_missing(self):
        p = self.run / "01-social-validation.md"
        with p.open("a", encoding="utf-8") as fh:
            fh.write("\n- 截图：`evidence/social/nope.png`\n")
        res = check_run.inspect(self.run, now=NOW_BEFORE_END)
        self.assertTrue(any("nope.png" in e for e in res["errors"]), res["errors"])

    def test_placeholder_is_warning_only(self):
        p = self.run / "03-market.md"
        with p.open("a", encoding="utf-8") as fh:
            fh.write("\nTBD 回头补\n")
        res = check_run.inspect(self.run, now=NOW_BEFORE_END)
        self.assertEqual(res["errors"], [])
        self.assertTrue(any("03-market.md" in w and "占位词" in w for w in res["warnings"]), res["warnings"])

    def test_window_full_holding_warns(self):
        # 把 01 的回复削到不够阈，G1 记 HOLD，时间推到观察窗之后
        p = self.run / "01-social-validation.md"
        lines = [ln for ln in p.read_text(encoding="utf-8").splitlines()
                 if not ln.startswith(("| R-02", "| R-03"))]
        p.write_text("\n".join(lines), encoding="utf-8")
        st = self._state()
        st["gates"]["G1"] = "HOLD"
        self._write_state(st)
        res = check_run.inspect(self.run, now=NOW_AFTER_END)
        self.assertTrue(any("观察窗已满" in w for w in res["warnings"]), res["warnings"])
        self.assertTrue(any("G1 台账写 HOLD" in e for e in res["errors"]), res["errors"])

    def test_next_check_overdue_warns(self):
        st = self._state()
        st["next_check_at"] = "2026-12-30T09:00:00+03:00"
        self._write_state(st)
        res = check_run.inspect(self.run, now=NOW_BEFORE_END)
        self.assertTrue(any("next_check 已到" in w for w in res["warnings"]), res["warnings"])

    def test_cli_json_and_exit_codes(self):
        rc = check_run.main(["--run", str(self.run), "--now", NOW_BEFORE_END, "--json"])
        self.assertEqual(rc, 0)
        (self.run / "00-brief.md").unlink()
        rc = check_run.main(["--run", str(self.run), "--now", NOW_BEFORE_END])
        self.assertEqual(rc, 1)


class NextActionTest(unittest.TestCase):
    def _state(self, **kw):
        st = run_state.new_state("t")
        st.update(kw)
        return st

    def _now(self, s):
        return run_state.parse_dt(s)

    def test_s0_points_to_brief(self):
        out = "\n".join(run_state.next_actions(self._state(), self._now(NOW_BEFORE_END)))
        self.assertIn("00-brief.md", out)

    def test_s1_hold_waiting_window(self):
        st = self._state(stage="S1", gates={"G1": "HOLD"}, observation={
            "started_at": "2026-12-30T11:15:00+03:00", "hours": 24,
            "window_end": "2026-12-31T11:15:00+03:00"})
        out = "\n".join(run_state.next_actions(st, self._now("2026-12-30T13:48:00+03:00")))
        self.assertIn("还剩 21.", out)
        self.assertIn("小时", out)
        self.assertIn("check_gate.py", out)

    def test_s1_hold_window_full(self):
        st = self._state(stage="S1", gates={"G1": "HOLD"}, observation={
            "started_at": "2026-12-30T11:15:00+03:00", "hours": 24,
            "window_end": "2026-12-31T11:15:00+03:00"})
        out = "\n".join(run_state.next_actions(st, self._now("2026-12-31T12:00:00+03:00")))
        self.assertIn("观察窗", out)
        self.assertIn("已满", out)

    def test_s1_pass_to_s2(self):
        st = self._state(stage="S1", gates={"G1": "PASS"})
        out = "\n".join(run_state.next_actions(st, self._now(NOW_BEFORE_END)))
        self.assertIn("--stage S2", out)

    def test_s1_fail_says_pivot(self):
        st = self._state(stage="S1", gates={"G1": "FAIL"})
        out = "\n".join(run_state.next_actions(st, self._now(NOW_BEFORE_END)))
        self.assertIn("Pivot", out)

    def test_s2_no_g2(self):
        st = self._state(stage="S2", gates={"G0": "PASS", "G1": "PASS"})
        out = "\n".join(run_state.next_actions(st, self._now(NOW_BEFORE_END)))
        self.assertIn("G2 还没判", out)
        self.assertIn("--stage S3", out)

    def test_s7_pass_to_s8(self):
        st = self._state(stage="S7", gates={f"G{i}": "PASS" for i in range(8)})
        out = "\n".join(run_state.next_actions(st, self._now(NOW_BEFORE_END)))
        self.assertIn("S8", out)

    def test_killed_run_stops(self):
        st = self._state(stage="S4", status="killed")
        out = "\n".join(run_state.next_actions(st, self._now(NOW_BEFORE_END)))
        self.assertIn("已结束", out)

    def test_cli_next(self):
        tmp = Path(tempfile.mkdtemp(prefix="dtp-next-"))
        try:
            run_state.save(tmp, self._state(stage="S1", gates={"G1": "PASS"}))
            rc = run_state.main(["next", "--run", str(tmp), "--now", NOW_BEFORE_END])
            self.assertEqual(rc, 0)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
