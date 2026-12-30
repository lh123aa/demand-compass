#!/usr/bin/env python3
"""tests/test_devdoc.py — check_devdoc.py（G7 开发包机检）的回归测试。"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import check_devdoc  # noqa: E402
import run_state  # noqa: E402


def good_doc() -> str:
    acs = "\n".join(
        f"- **AC-{i:02d}** 给定 用户已登录，当 执行操作 {i}，则 系统返回 200 并写入记录。"
        for i in range(1, 11)
    )
    tasks = "\n".join(
        f"- **T-{i:02d}** 实现任务 {i} · 0.5 天 · AC-{2*i-1:02d}, AC-{2*i:02d}\n"
        f"  - 完成标准：单测通过，接口返回 200。\n  - 依赖：无"
        for i in range(1, 6)
    )
    return f"""# 07 · 开发包 — demo

## 1. 需求基线（1 页）

| 项 | 内容 |
|---|---|
| 一句话问题 | 痛风患者没地方记发作 |
| 主 ICP | 30–45 岁男性痛风患者 |
| 北极星指标 | 周活跃记录用户数 |
| 做（In Scope） | 记录发作 |
| 不做（Out of Scope） | 饮食数据库 |
| 证据与门槛 | G1 PASS（P=3, A=1, $=1）· E-001 |

## 2. 规格

### 2.1 数据模型

| 实体 | 字段 | 类型 / 约束 | 说明 |
|---|---|---|---|
| Episode | id | int PK | 主键 |
| Episode | date | date | 发作日期 |

### 2.2 状态机

| 当前状态 | 事件 | 下一状态 | 动作 / 副作用 |
|---|---|---|---|
| draft | submit | saved | 写库 |

### 2.3 接口

| ID | 名称 | 入参 | 出参 | 错误码 |
|---|---|---|---|---|
| API-1 | 新建发作 | date, level | id | 400 |

## 3. 验收标准（≥10 条）

{acs}

## 4. P0 任务（≤10 条，每条 ≤1 天）

{tasks}
"""


class CheckDevdocTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.path = self.dir / "07-PRD.md"

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, text: str):
        self.path.write_text(text, encoding="utf-8")
        return check_devdoc.validate(self.path)

    def test_good_doc_passes(self):
        res = self.write(good_doc())
        self.assertTrue(res["ok"], res["fails"])
        self.assertEqual(res["stats"]["ac_count"], 10)
        self.assertEqual(res["stats"]["task_count"], 5)
        self.assertEqual(res["stats"]["tbd_hits"], 0)

    def test_missing_file_fails(self):
        res = check_devdoc.validate(self.dir / "nope.md")
        self.assertFalse(res["ok"])

    def test_only_nine_acs_fails(self):
        doc = good_doc().replace(
            "- **AC-10** 给定 用户已登录，当 执行操作 10，则 系统返回 200 并写入记录。\n", ""
        )
        res = self.write(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("≥ 10" in f for f in res["fails"]))

    def test_tbd_word_fails(self):
        res = self.write(good_doc().replace("不做（Out of Scope） | 饮食数据库", "不做（Out of Scope） | TBD"))
        self.assertFalse(res["ok"])
        self.assertTrue(any("TBD" in f for f in res["fails"]))

    def test_daiding_fails(self):
        res = self.write(good_doc().replace("| 不做（Out of Scope） | 饮食数据库 |", "| 不做（Out of Scope） | 待定 |"))
        self.assertFalse(res["ok"])

    def test_more_than_ten_tasks_fails(self):
        extra = "\n" + "\n".join(
            f"- **T-{i:02d}** 额外任务 {i} · 0.5 天 · AC-01\n  - 完成标准：通过\n  - 依赖：无"
            for i in range(6, 12)
        )
        res = self.write(good_doc() + extra)
        self.assertFalse(res["ok"])
        self.assertTrue(any("超过上限 10" in f for f in res["fails"]))

    def test_task_over_one_day_fails(self):
        res = self.write(good_doc().replace("实现任务 1 · 0.5 天", "实现任务 1 · 2 天"))
        self.assertFalse(res["ok"])
        self.assertTrue(any("> 1 天" in f for f in res["fails"]))

    def test_task_refs_unknown_ac_fails(self):
        res = self.write(good_doc().replace("AC-01, AC-02", "AC-01, AC-99"))
        self.assertFalse(res["ok"])
        self.assertTrue(any("AC-99" in f for f in res["fails"]))

    def test_ac_not_covered_fails(self):
        # 把 T-05 的 AC 都改成 AC-01 → AC-09/AC-10 没有任务覆盖
        doc = good_doc().replace("AC-09, AC-10", "AC-01, AC-02")
        res = self.write(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("没被任何 P0 任务覆盖" in f for f in res["fails"]))

    def test_ac_sentence_format_fails(self):
        res = self.write(good_doc().replace("**AC-01** 给定 ", "**AC-01** 场景："))
        self.assertFalse(res["ok"])
        self.assertTrue(any("给定" in f for f in res["fails"]))

    def test_missing_spec_part_fails(self):
        res = self.write(good_doc().replace("### 2.2 状态机", "### 2.2 流程"))
        self.assertFalse(res["ok"])
        self.assertTrue(any("状态机" in f for f in res["fails"]))

    def test_baseline_too_long_fails(self):
        pad = "\n".join(f"| 备注 {i} | 占位说明 {i} |" for i in range(1, 70))
        doc = good_doc().replace("| 证据与门槛 | G1 PASS（P=3, A=1, $=1）· E-001 |",
                                 "| 证据与门槛 | G1 PASS（P=3, A=1, $=1）· E-001 |\n" + pad)
        res = self.write(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("60" in f for f in res["fails"]))

    def test_cli_write_sets_gate(self):
        d = self.dir / "run"
        d.mkdir()
        (d / "07-PRD.md").write_text(good_doc(), encoding="utf-8")
        run_state.save(d, run_state.new_state("demo", "2026-12-30"))
        code = check_devdoc.main(["--run", str(d), "--write"])
        self.assertEqual(code, 0)
        state = json.loads((d / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(state["gates"]["G7"], "PASS")
        self.assertEqual(state["history"][-1]["action"], "check_devdoc")


if __name__ == "__main__":
    unittest.main()
