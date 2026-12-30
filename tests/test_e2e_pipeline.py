#!/usr/bin/env python3
"""tests/test_e2e_pipeline.py — 全链路 CLI 集成测试：new_run → S0→S7 逐门判 → check_run 全绿。

和单测不同：这里每一步都走**真实的命令行入口**（subprocess 调 scripts/*.py），
验证「一个新 run 从建目录到过 G7」按 SKILL.md 的命令能一路走通。
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
DEMO = ROOT / "examples" / "demo-run"
NOW = "2026-12-30T12:00:00+03:00"
STAGE_FILES = ["00-brief.md", "01-social-validation.md", "02-pain-map.md", "03-market.md",
               "04-competitors.md", "05-wedge.md", "06-offer-test.md", "07-PRD.md"]


def run_cli(script, *args):
    """以用户真实用法调脚本（子进程 CLI）。"""
    return subprocess.run(
        [sys.executable, str(SCRIPTS / script), *[str(a) for a in args]],
        capture_output=True, text=True, encoding="utf-8",
    )


class E2EPipelineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="dtp-e2e-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _new_run(self):
        r = run_cli("new_run.py", "--name", "e2e", "--out", self.tmp)
        self.assertEqual(r.returncode, 0, r.stderr)
        run = self.tmp / "e2e"
        self.assertTrue((run / "run.json").is_file())
        return run

    def _state(self, run):
        return json.loads((run / "run.json").read_text(encoding="utf-8"))

    # ---- 主链路：S0 → S7 一路 --write ----
    def test_full_cli_walk_s0_to_s7(self):
        run = self._new_run()

        # 「已写好的答案」：复用 examples/demo-run 的 00–07（虚构样例）
        for name in STAGE_FILES:
            shutil.copyfile(DEMO / name, run / name)

        # S0 → G0
        r = run_cli("check_gate.py", "--run", run, "--gate", "G0", "--write")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self._state(run)["gates"].get("G0"), "PASS", r.stdout)

        # S1：先开观察窗 → G1
        r = run_cli("run_state.py", "set", "--run", run, "--stage", "S1",
                    "--window-start", "2026-12-30T09:00:00+03:00", "--window-hours", "24",
                    "--note", "e2e 观察窗")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = run_cli("check_gate.py", "--run", run, "--now", NOW, "--write")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self._state(run)["gates"].get("G1"), "PASS", r.stdout)

        # S2–S6：推进 stage → 门检 --write
        for i in range(2, 7):
            stage, gate = f"S{i}", f"G{i}"
            r = run_cli("run_state.py", "set", "--run", run, "--stage", stage)
            self.assertEqual(r.returncode, 0, r.stderr)
            r = run_cli("check_gate.py", "--run", run, "--gate", gate, "--write")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(self._state(run)["gates"].get(gate), "PASS", f"{gate}: {r.stdout}")

        # S7 → G7（开发包机检）
        r = run_cli("run_state.py", "set", "--run", run, "--stage", "S7")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = run_cli("check_devdoc.py", "--run", run, "--write")
        self.assertEqual(r.returncode, 0, r.stderr)
        st = self._state(run)
        self.assertEqual(st["stage"], "S7")
        self.assertEqual(st["gates"], {f"G{i}": "PASS" for i in range(8)})

        # 收尾验收：check_run 全绿 + trace_refs 通过 + next 指向 S8
        r = run_cli("check_run.py", "--run", run, "--now", NOW)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("体检通过", r.stdout)
        self.assertNotIn("[E]", r.stdout)

        r = run_cli("trace_refs.py", "--run", run)
        self.assertEqual(r.returncode, 0, r.stdout)

        r = run_cli("run_state.py", "next", "--run", run, "--now", NOW)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("S8", r.stdout)

    # ---- 反向：空模板不许过任何一道 Gate ----
    def test_blank_run_cannot_pass_any_gate(self):
        run = self._new_run()
        for gate in ("G0", "G2", "G3", "G4", "G5", "G6"):
            r = run_cli("check_gate.py", "--run", run, "--gate", gate, "--write")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(self._state(run)["gates"].get(gate), "HOLD", f"{gate}: {r.stdout}")

        # G1 没开观察窗 → UNKNOWN；UNKNOWN 不许写进台账（run.json 只允许 PASS/FAIL/HOLD）
        r = run_cli("check_gate.py", "--run", run, "--write")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("UNKNOWN", r.stdout)
        self.assertNotIn("G1", self._state(run)["gates"])

        # 台账没被污染 → 体检仍能过（只剩模板占位词提醒）
        r = run_cli("check_run.py", "--run", run, "--now", NOW)
        self.assertEqual(r.returncode, 0, r.stdout)

    # ---- 反向：stage 推前了但前置 Gate 没过 → check_run 要提醒 ----
    def test_stage_ahead_of_gates_gets_flagged(self):
        run = self._new_run()
        r = run_cli("run_state.py", "set", "--run", run, "--stage", "S2")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = run_cli("check_run.py", "--run", run, "--now", NOW)
        self.assertIn("[W]", r.stdout, r.stdout)
        self.assertIn("G0", r.stdout)


if __name__ == "__main__":
    unittest.main()
