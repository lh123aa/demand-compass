# 需求罗盘（Demand Compass）项目说明书

> 版本：v1.13.0 ｜ 仓库：https://github.com/lh123aa/demand-compass ｜ License：MIT
>
> 一句话：把一个模糊的软件点子，按硬门槛从「社媒实证」一路推到「可开工的开发包」，过不了门槛就 Pivot 或 Kill。

---

## 1. 这个项目是什么

`demand-compass`（显示名「需求罗盘」，Demand Compass）是一个面向 Agent 的 **端到端 SOP 技能**：它不是一段代码，而是一整套「方法论 + 模板 + 机器裁判脚本 + 质量门禁 + 自迭代机制」的组合包。任何支持 `SKILL.md` 的 Agent（豆包、Codex、Claude Code 等）把目录拷进技能目录即可使用。

它解决的是个人开发者/小团队做软件最大的浪费：**想了个点子 → 直接写代码 → 没人要**。

核心产物是一份 **开发包（07-PRD.md）**，包含四件套：

1. 需求基线（1 页，≤60 个非空行）
2. 规格：数据模型 / 状态机 / 接口
3. 验收标准 ≥10 条（AC-01 起，「给定…当…则…」）
4. P0 任务 ≤10 条（T-01 起，每条 ≤1 天，100% 覆盖验收标准）

外加硬约束：**0 个 TBD**，所有结论必须能追到证据编号（R-编号）或明确标「假设」。

---

## 2. 功能全景

### 2.1 九阶段流程（S0 → S8）与八道硬门槛（G0 → G7）

| 阶段 | 干什么 | 产出文件 | 硬门槛 | 判定方式 |
|---|---|---|---|---|
| S0 | 立项：一句话假设 + 3 个最危险假设 + 约束 + Kill 条件 | `00-brief.md` | G0：假设可证伪、Kill 条件明确 | `check_gate.py --gate G0` 结构机检 |
| S1 | 社媒实证：去真实社区看 & 问 | `01-social-validation.md` + `evidence/social/` | G1：≥3 人自述同痛点(P) + ≥1 现有替代(A) + ≥1 付费信号($) | `check_gate.py` 三态（PASS/HOLD/FAIL） |
| S2 | 真痛点：四轴打分 + JTBD | `02-pain-map.md` | G2：Top 痛点 ≥15/20 且 ≥2 个独立来源 | `check_gate.py --gate G2` |
| S3 | 市场与到达：算得清能不能到收入目标 | `03-market.md` | G3：12 个月内能算出到目标的路径 | `check_gate.py --gate G3` 结构机检 |
| S4 | 竞品与替代方案扫描 | `04-competitors.md` | G4：≥1 个可攻击的空位 | `check_gate.py --gate G4` 结构机检 |
| S5 | 突破口：一个楔子 + 为什么是你 | `05-wedge.md` | G5：楔子七维打分 ≥24/35 | `check_gate.py --gate G5` |
| S6 | 付费 / 落地页验证 | `06-offer-test.md` | G6：达到预设付费线（如 7 天 ≥5 个陌生人付费） | `check_gate.py --gate G6` + `s6_offer.py` 看板 |
| S7 | 开发包：需求基线 + 规格 + 验收 + P0 任务 | `07-PRD.md` | G7：四件套齐全 · 验收 ≥10 · P0 任务 ≤10 · 0 TBD | `check_devdoc.py` |
| S8 | 决策 + 复盘 + 自迭代 | `08-decision-retro.md` | — | `score_run.py` 加权分 + 写 GO / PIVOT / KILL / HOLD + learning |

### 2.2 三个关键机制

**① Gate 三态判定（不是简单的过/不过）**

- `PASS`：达标
- `HOLD`：观察窗没满 / 帖子还在审 / 样本不够 → 先不判，写清当前数字 + 下次复查时间 + 下一步动作
- `FAIL`：观察窗已满还不达标 → Pivot 或 Kill
- 另有 `UNKNOWN`：没有 run.json 或没开观察窗时只报数，不写台账

判定逻辑（G1）：按「回复人」去重数 P / A / $（同一个人说 3 次 P 只算 1 人），再读 `run.json` 的观察窗——达标 PASS；未达标且 `now < window_end` → HOLD；窗满仍未达标 → FAIL。

**② 证据链**

- 所有社媒回复按代码分类：`P` 痛点自述 · `A` 现有替代 · `$` 付费信号 · `N` 反对/质疑 · `Q` 追问 · `X` 噪音
- 01 §4 的每条回复证据带 `R-编号`；02–08 引用的 R-编号必须能在 01 §4 找到，悬空引用直接算错（`trace_refs.py` 与 `check_run.py` 双重检查）
- 每个判断带来源（平台、链接、日期、原话）；无证据就标「假设」

**③ 假设版草稿兜底**

当 G1 未过但用户坚持要 PRD 时，不允许直接给正式开发包，只能出「假设版草稿」：文件第一行写 `> ⚠️ 假设版草稿 · 未过 G1（P=__/3, A=__/1, $=__/1）——以下全部为假设，不是已验证结论`，每条结论标「假设」，文末列 G1 缺口 + 补齐动作，不给 PASS。

### 2.3 工具链：14 个脚本

| 脚本 | 行数 | 功能 |
|---|---|---|
| `new_run.py` | 76 | 建 run 目录：拷 9 个模板、建 evidence 子目录、写初始 `run.json` |
| `run_state.py` | 386 | 状态台账 `run.json`：`show` / `init` / `set`（stage、Gate、观察窗、next_check）/ `due`（到期复查）/ `list` / `next`（下一步该做什么） |
| `check_gate.py` | 793 | 机器裁判：默认 G1 三态；`--gate G2` 四轴打分；`--gate G5` 七维打分；`--gate G0/G3/G4/G6` 结构机检；`--write` 回写 `gates` |
| `check_devdoc.py` | 261 | G7 开发包机检：四件套 / 验收 ≥10 条 / P0 任务 1–10 条 / 0 TBD；`--write` 回写 `gates.G7` |
| `s6_offer.py` | 313 | S6 付费验证看板：06 缺哪些字段 / 第几天剩几天（`--now` 可指定今天）/ 通过线进度与转化率 / 按当前日均外推能否过线；只读，verdict 与 G6 同口径 |
| `score_run.py` | 213 | S8 决策加权分计算器：读 run.json + 02/05/06 → 六项加权总分 + GO/PIVOT/KILL/HOLD + 下一步；判断维度 `--gap/--build/--reach/--compliance/--wtp/--evidence` 可覆盖（默认档位会标出来）；G6 非 PASS 不许 GO；只读 |
| `collect_social.py` | 368 | S1 采集回填：帖子状态 + 新回复（去重）写回 01、截图归档、快照、自动判 G1 |
| `fetch_social.py` | 477 | S1 浏览器自动采集：按 01 §3 链接打开帖子（cloakbrowser 持久化 profile），滚动/展开/截图，抽 FB 评论 → 产出 collected JSON（只读，codes/grade 留给人判） |
| `check_run.py` | 284 | 整个 run 体检：文件齐全 / 占位词 / G1·G7 复算 / G2·G5 分数自洽 / 跳门 / 证据文件 / 证据编号追溯 / 到期提醒 |
| `trace_refs.py` | 149 | 证据链追溯：02–08 的 R-编号必须在 01 §4 存在，悬空引用 exit 1 |
| `eval_runner.py` | 377 | evals 自动 runner：4 个 case 机器复演 + `## 自动检查` 的 需要/禁止 正则判参考答案或真实回答（禁止带否定豁免） |
| `log_learning.py` | 159 | 记 learning / 重复计数 / ≥2 次亮 ⚠️ 提示升级技能 / `--mark-fixed` |
| `bump_version.py` | — | 升 VERSION 并在 CHANGELOG 顶部插入条目 |
| `self_check.py` | 205 | 结构 / 一致性 / 自迭代健康检查（80 项，本地与 CI 都跑） |

### 2.4 evals 评估体系

- `evals/rubric.md`：验收评分 rubric
- `evals/cases/`：4 个典型场景（case-01 朋友说这主意不错 / case-02 gout 的 S1 续跑 / case-03 用户坚持直接跳 PRD / case-04 开发包瘦身），每个 case 末尾带 `## 自动检查` 的 需要/禁止 正则规则
- `evals/answers/`：4 份参考答案
- `evals/scorecards/`：4 份历史打分记录
- `eval_runner.py` 一次跑完两层校验：**机器复演**（用临时 run 调真实脚本断言判定，如空 run → G1=UNKNOWN、8 帖 5 待审 40 分钟 → HOLD、1 条 P → 窗满 FAIL 窗没满 HOLD、demo-run 过 G7）+ **回答规则**（正则判参考答案，`禁止` 带否定豁免：同一行前 16 字内有 不/没/未/无/别/并非/≠/✗/❌/禁止/拒绝/零/0 个 视为否定不算违规）。当前 4 case · 58 项断言 · 58 PASS · 0 FAIL。

### 2.5 自迭代协议（越用越准）

- **开始前**：读 `VERSION`、`CHANGELOG.md` 顶部 3 条、`learnings.jsonl` 最近 10 条；有同类 fix 直接套用
- **运行中**：一切「没按预期走」的事都记 `log_learning.py`（工具失败、平台拦截、模板缺项、门槛失灵、用户不满）；同一 `key` 出现 ≥2 次 → 强制升级技能
- **运行结束**：08 写 Retro → 对重复问题/用户不满改技能本体 → 四件套闭环：`bump_version.py` → `self_check.py` 全绿 → tests + `eval_runner.py` 全 PASS → `git commit && push && tag`
- **禁止**：只写复盘不改技能、改门槛让自己好看、删 learnings、跳过自检直接 push
- 当前经验库 14 条（learnings.jsonl），来自真实跑 gout 的踩坑与迭代。

---

## 3. 架构

### 3.1 分层视图

```
┌────────────────────────────────────────────────────────────────────┐
│ L6 进化层    learnings.jsonl → 重复≥2 → 改本体 → CHANGELOG/VERSION   │
│              → GitHub push + tag（v1.0.0 … v1.11.x）                │
├────────────────────────────────────────────────────────────────────┤
│ L5 质量层    self_check.py(80项) + tests/(146条) + eval_runner(58)   │
│              + .github/workflows/validate.yml（CI 10 步）           │
├────────────────────────────────────────────────────────────────────┤
│ L4 机器裁判层 scripts/ 14 个确定性 Python 脚本（无 LLM 判断）          │
│   run_state.py · check_gate.py · check_devdoc.py · s6_offer.py     │
│   score_run.py · collect_social.py · fetch_social.py · check_run   │
│   trace_refs · eval_runner.py · log_learning.py · bump_version.py  │
│   self_check.py · new_run.py                                        │
├────────────────────────────────────────────────────────────────────┤
│ L3 产出层    templates/ 9 份模板 → runs/<slug>/ 00…08 + run.json     │
│              evidence/social/ · evidence/competitors/               │
├────────────────────────────────────────────────────────────────────┤
│ L2 知识层    references/ 7 份 playbook                              │
│   stages · social-validation-playbook · pain-point-guide           │
│   competitor-analysis · scoring-rubrics · dev-doc-standard         │
│   self-evolution                                                    │
├────────────────────────────────────────────────────────────────────┤
│ L1 入口层    SKILL.md（frontmatter + 原则 + S0–S8 + 命令 + 协议）     │
│              agents/{doubao,openai}.yaml（平台配置）                 │
└────────────────────────────────────────────────────────────────────┘
```

### 3.2 一次 run 的数据流

```
想法 → new_run.py → runs/<slug>/（9 模板 + run.json + evidence/）
         │
         ▼
 S0 写 00 → check_gate --gate G0 --write ──┐
 S1 发帖 → run_state set 观察窗/next_check  │
          到点 fetch_social → collect_social → check_gate --write → gates.G1
 S2 写 02 → check_gate --gate G2 --write     │  每一步都回写
 S3 写 03 → check_gate --gate G3 --write     │  run.json（状态台账）
 S4 写 04 → check_gate --gate G4 --write     │
 S5 写 05 → check_gate --gate G5 --write     │
 S6 写 06 → s6_offer 看板 → check_gate --gate G6 --write
 S7 写 07 → check_devdoc --write → gates.G7 ─┘
         │
         ▼
 check_run（全流程体检） + trace_refs（R-编号证据链）
         │
         ▼
 S8 08-decision-retro.md → score_run 加权分 → GO / PIVOT / KILL / HOLD → learning → 必要时升版技能
```

### 3.3 状态台账 `run.json` 结构

```json
{
  "slug": "gout",
  "created": "2026-12-30",
  "stage": "S1",
  "status": "active",
  "gates": {"G0": "PASS", "G1": "HOLD"},
  "observation": {
    "started_at": "2026-12-30T11:15:00+03:00",
    "hours": 24,
    "window_end": "2026-12-31T11:15:00+03:00"
  },
  "next_check_at": "2026-12-30T23:15:00+03:00",
  "next_check_note": "中途复查",
  "updated_at": "2026-12-30T16:15:00+03:00",
  "history": []
}
```

- `run_state.py due --root runs` 会列出两类到期：`[DUE]` next_check 已到；或观察窗已满但 G1 还没定论（该跑 check_gate 了）
- `run_state.py next --run runs/<slug>` 按 stage + gates 推算下一步，是换人接手/续跑的第一入口

### 3.4 运行目录约定

```
runs/<slug>/
  run.json                # 状态台账
  00-brief.md … 08-decision-retro.md
  evidence/social/        # 社媒截图、collected JSON、快照
  evidence/competitors/
```

仓库内 `examples/demo-run/` 是一份完整示例（slug: chasely，G0–G7 全 PASS，虚构数据），既当样板也当回归测试夹具。

### 3.5 质量与 CI

`.github/workflows/validate.yml`（push/PR 触发）共 11 步：
self_check → 全量 unittest → new_run 冒烟 → run_state/check_gate 各门冒烟 → next/check_run 冒烟 → collect_social help → fetch_social help → trace_refs demo-run → eval_runner → s6_offer demo-run → score_run demo-run → log_learning --list。

本地迭代固定节奏：vm 改代码 → 自检/单测/`eval_runner`/quick_validate → `bump_version` → commit+tag+push → 查 GitHub Actions → 切 ZB `git pull` 复验。

### 3.6 版本演进（v1.0.0 → v1.11.x）

| 版本 | 里程碑 |
|---|---|
| v1.0.0 | 首版：S0–S8 SOP、G0–G7 门槛、7 references、9 templates、4 脚本、evals + learnings 种子 |
| v1.0.1 / v1.0.2 | 真实跑 gout S1 修缺口：假设版 PRD 兜底、rubric 通过线、Gate 第三态 HOLD、发帖必记 URL、群活跃必填 |
| v1.1.0 | `run.json` 状态台账 + G1 机器判定（`run_state.py` / `check_gate.py`） |
| v1.2.0 | S7 开发包四件套 + `check_devdoc.py` G7 机检（废弃 19 节 PRD） |
| v1.3.0 | `collect_social.py` 采集回填/截图/快照、`due` 观察窗满提醒、demo-run、34 条测试进 CI |
| v1.4.0 | `check_run.py` 全流程体检 + `next` 下一步指引 |
| v1.5.0 | `check_gate` 扩展 G2 四轴 / G5 七维打分机判（分数之和自洽、来源数） |
| v1.6.0 | G0/G3/G4/G6 结构机检，8 道 Gate 全部有机检 |
| v1.7.0 / v1.7.1 | `fetch_social.py` 浏览器自动采集；按真实 FB dialog DOM 修正评论抽取 |
| v1.8.0 | 证据链追溯 `trace_refs.py` + check_run E8；系统评分 82/100 |
| v1.9.0 | 全链路 CLI 集成测试（new_run→S0→S7 逐门走通）+ 修 G1=UNKNOWN 写坏台账；117 条测试 |
| v1.10.0 | evals 自动 runner：4 case 机器复演 + 回答规则（否定豁免）+ 参考答案；133 条测试 |
| v1.11.0 | S6 付费验证看板 `s6_offer.py` + 06 模板开始日期/测试天数；146 条测试、self_check 80 项 |
| v1.11.1 | docs：新增本说明书 `docs/MANUAL.md` + README 入口 |
| v1.11.2 | S6 投放前置清单（落地页/收款或邮箱收件/发帖账号）+ 邮箱收件方式与收件箱到期日 + `s6_offer` 未开始提示修正（IVF run 复盘） |
| v1.12.0 | `score_run.py` S8 决策加权分计算器 + scoring-rubrics §3 档位写死（证据强度公式 / 中档 / G6 非 PASS 不许 GO）+ 13 条测试 + CI 冒烟 |

### 3.7 当前规模与评分

- 14 个脚本 · 7 份 references · 9 份模板 · 13 个测试文件 159 条测试 · 4 个 eval case（58 项断言） · 17 条 learnings · 15+ 个版本 tag
- v1.8.0 系统评分：验收 14/14、成熟度 82/100；v1.9–v1.11 补了 CLI 集成、evals runner、S6 看板后自估约 **85/100**
- 剩余扣分项：FB 评论抽取仍是 aria-label 启发式（−1）；仅 FB 平台自动解析（−2）；真实端到端 gout run 仍停在 S1 的 G1=HOLD（−12）——需等 12-31 11:15（利雅得时间）观察窗满后推进 S2–S7 才能拿回分数

---

## 4. 快速上手

```bash
# 安装：整个目录拷进技能目录（目录名保持 demand-compass）
# 例：~/.doubao/agent_mode/workspace/.user_skills/demand-compass

# 建一个新 run
python3 scripts/new_run.py --name myidea --out ./runs

# S1 发帖后开观察窗
python3 scripts/run_state.py set --run runs/myidea --stage S1 \
  --window-start 2026-12-30T11:15:00+03:00 --window-hours 24 \
  --next-check 2026-12-30T23:15:00+03:00 --note "中途复查"

# 到期检查 / 下一步 / 体检 / 证据追溯
python3 scripts/run_state.py due --root runs
python3 scripts/run_state.py next --run runs/myidea
python3 scripts/check_run.py --run runs/myidea
python3 scripts/trace_refs.py --run runs/myidea

# 各门机判（--write 回写 run.json）
python3 scripts/check_gate.py --run runs/myidea --write                # G1 三态
python3 scripts/check_gate.py --run runs/myidea --gate G0 --write
python3 scripts/check_gate.py --run runs/myidea --gate G2 --write
python3 scripts/check_gate.py --run runs/myidea --gate G5 --write
python3 scripts/check_devdoc.py --run runs/myidea --write              # G7
python3 scripts/s6_offer.py --run runs/myidea                          # S6 看板
python3 scripts/score_run.py --run runs/myidea                         # S8 加权分 + 决策

# 社区升级流程
python3 scripts/bump_version.py --level patch --note "..."
python3 scripts/self_check.py
python3 -m unittest discover -s tests -v
python3 scripts/eval_runner.py
git add -A && git commit -m "..." && git tag vX.Y.Z && git push --tags
```

---

## 5. 设计原则（不可违背）

1. **证据优先**：每个判断带来源；无证据标「假设」
2. **先验证后开发**：G1、G2 未过不写正式开发包，只能出假设版草稿
3. **门槛是硬门**：不达标 → Pivot 或 Kill，不允许自我说服式加戏
4. **不改证据**：不编数据、不刷评、不冒充用户、不伪造原话
5. **合规优先**：遵守平台规则与广告法；医疗/金融等先过合规
6. **一次只改一个变量**：每轮迭代只改人群/话术/渠道/价格之一
7. **自迭代不越权**：改技能本体必须过 `self_check.py` + evals + 写 CHANGELOG + 升 VERSION

---

*本说明书随版本迭代同步更新，位于 `docs/MANUAL.md`。*
