# Changelog

本技能的所有改动都记在这里。格式：`## [x.y.z] - YYYY-MM-DD`。升版用 `python3 scripts/bump_version.py --level patch|minor|major --note "..."`。

## [1.13.0] - 2026-12-31
- 系统更名为「需求罗盘（Demand Compass）」：技能名 demand-to-prd → demand-compass，显示名改为「需求罗盘」，文档/元数据同步改名

## [1.12.0] - 2026-12-31
- S8 决策加权分计算器 score_run.py + scoring-rubrics §3 档位写死（证据强度公式 / 中档 / G6 非 PASS 不许 GO）+ 13 条测试 + CI 冒烟

## [1.11.2] - 2026-12-31
- S6 投放前置清单（落地页/收款或邮箱收件/发帖账号）+ 邮箱收件方式与收件箱到期日字段 + s6_offer.py 未到开始日期提示修正（IVF run 复盘）

## [1.11.1] - 2026-12-30
- docs: 新增项目说明书 docs/MANUAL.md（功能地图 → 分层架构 → 质量体系 → 版本史）+ README 入口

## [1.11.0] - 2026-12-30
- v1.11.0：S6 付费验证看板 s6_offer.py（06 缺字段 / 第几天剩几天 / 通过线与转化率进度 / 按当前日均外推能否过线；verdict 与 G6 同口径只读）+ 06 模板加「开始日期」「测试天数（写死）」+ tests/test_s6_offer.py 13 条 + self_check 80 项 + CI demo-run 冒烟

## [1.10.0] - 2026-12-30
- v1.10.0：evals 自动 runner —— 新增 eval_runner.py（4 个 case 机器复演：空 run / 8 帖 5 待审 40 分钟 → HOLD / 1 条 P → 窗满 FAIL 窗没满 HOLD / demo-run 过 G7 + 回答规则 需要·禁止 正则带否定豁免）；evals/cases 加「## 自动检查」规则 + evals/answers 4 份参考答案；tests/test_eval_runner.py 16 条；self_check 78 项；CI 接入

## [1.9.0] - 2026-12-30
- v1.9.0：全链路 CLI 集成测试（new_run→S0→S7 逐门 --write→check_run 全绿 / 空模板不许过门 / stage 超前提醒）+ 修 check_gate --write 遇 G1=UNKNOWN 写坏台账 + self_check 加 evals/cases 结构检查（74 项）；117 条测试

## [1.8.0] - 2026-12-30
- v1.8.0：证据链追溯——新增 trace_refs.py（02–08 引用的 R-编号必须在 01 §4 存在，悬空引用=错，未被引用只提示）；check_run 加 E8 同款体检；文档统一去掉未定义的「E-编号」提法改为 01 §4 的 R-编号；11 条新测试；self_check 72 项 / CI 接入

## [1.7.1] - 2026-12-30
- v1.7.1：按 ZB 真实 FB 帖子弹层（dialog）回落修抽取——只扫最大 dialog 内的 article（整页扫会把群 feed 里别人帖子的评论一起抓进来）；作者名去时间后缀（'Michael Pasteur 2 hours ago'）与 'X to Y's comment'；清洗日期行（Wednesday, December 30, 2026 at 12:00 PM）、'Send message' 按钮、粘连尾巴（LikeReplySend messageShareEdited）、点赞数；真实 DOM 样例 5 条测试

## [1.7.0] - 2026-12-30
- v1.7.0：新增 fetch_social.py（浏览器自动采集：打开 01 §3 帖子链接→滚动/展开/截图→抽 FB 评论→产出 collect_social 可直接吃的 JSON；登录墙报错跳过；codes/grade 留给人判）；tests/test_fetch_social.py 12 条；self_check/CI/文档接入

## [1.6.0] - 2026-12-30
- v1.6.0：check_gate.py 补齐结构类 Gate 机检（G0 立项四件 / G3 市场三件 / G4 竞品矩阵+空位 / G6 通过线 vs 付费数），check_run 复算覆盖 G0·G2·G3·G4·G5·G6，19 条新测试；8 道 Gate 全部有机检

## [1.5.0] - 2026-12-30
- v1.5.0：check_gate.py 扩展 --gate G2/G5 打分机判（02 四轴 + 来源 / 05 七维，核对之和与通过线）、02/05 模板补来源列与机判命令、check_run 改用真复算、12 条新测试

## [1.4.0] - 2026-12-30
- v1.4.0：新增 check_run.py 全流程体检（文件/占位/G1·G7复算/G2·G5分数自洽/跳门/证据文件/到期）+ run_state.py next 下一步指引 + 21 条测试进 CI

## [1.3.0] - 2026-12-30
- P3 自动采集 + 到期：scripts/collect_social.py（回填 01 + 截图归档 + 快照 + 判 G1）、run_state.py due 增加「观察窗已满但 G1 未定」提醒、tests/test_collect.py + tests/test_example_run.py、examples/demo-run 端到端样例、README 重写；CI 跑全部 34 条测试

## [1.2.0] - 2026-12-30
- S7 开发包（四件套：1 页需求基线 + 规格 + 验收 ≥10 条 + P0 任务 ≤10 条，0 TBD）；新增 references/dev-doc-standard.md、templates/07-PRD.md 重写、scripts/check_devdoc.py（G7 机检）、tests/test_devdoc.py；废弃 19 节 PRD

## [1.1.0] - 2026-12-30
- 状态台账 run.json + 机器判定：run_state.py / check_gate.py / new_run 改写 / 01 模板加「回复人」列 / tests 进 CI；G1 三态由脚本算（v1.1.0）

## [1.0.2] - 2026-12-30
- 真实跑 gout S1 发现 3 个缺口：① Gate 判定加第三态 HOLD（观察窗未满/待审/样本不足）并写入 SKILL/scoring-rubrics/01与08模板/rubric；② 发帖后立刻记 URL 升为硬规则；③ 社区清单「近 7 天活跃」标必填（L-20261230-006/007/008）

## [1.0.1] - 2026-12-30
- 验收打分发现 2 处缺陷：① 补「用户坚持要 PRD → 假设版草稿」规则（SKILL.md 原则2/S7 + prd-standard 新增一节）；② 修 rubric 通过线（14 分满分却要求≥14 → 改 ≥12/14 且 R2/R3/R5≥1，R3=0 入一票否决），08 模板加第 6 节验收打分表（L-20261230-004/005）

## [1.0.0] - 2026-12-30
- 首个正式版：S0–S8 九阶段 SOP（立项 → 社媒实证 → 真痛点 → 市场与到达 → 竞品 → 突破口 → 付费验证 → 标准 PRD → 决策复盘），G0–G7 硬门槛（Go / Pivot / Kill）。
- 7 份 references：stages、social-validation-playbook、pain-point-guide、competitor-analysis、scoring-rubrics、prd-standard、self-evolution。
- 9 份 templates：00-brief … 08-decision-retro（`{{name}}` / `{{date}}` 占位符）。
- 4 个脚本：new_run.py（建 run 目录）、log_learning.py（记经验 / 重复计数 / 标 fixed）、bump_version.py（升 VERSION + 写 CHANGELOG）、self_check.py（结构 + 一致性 + 健康检查）。
- evals/rubric.md + 3 个 eval case；learnings 种子 3 条（来自 2026-12-30 痛风 FB 群实测）。