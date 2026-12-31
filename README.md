# 需求罗盘 · Demand Compass · 需求验证到开发包

> 把一个模糊的软件点子，按硬门槛走完：**社媒实证 → 真痛点 → 市场与到达 → 竞品 → 突破口 → 付费验证 → 开发包（需求基线 + 规格 + 验收 + P0 任务） → 决策复盘**。
> 带机器判定（`check_gate` / `check_devdoc`）、状态台账（`run.json`）、到期提醒（`due`）、自动采集（`fetch_social`）、采集回填（`collect_social`）、下一步指引（`next`）、全流程体检（`check_run`）、证据链追溯（`trace_refs`）、S6 付费看板（`s6_offer`：第几天 / 还差几个 / 按当前日均能否过线）、S8 决策加权分（`score_run`：六项加权总分 + GO/PIVOT/KILL/HOLD）与 evals 自动 runner（`eval_runner`：4 个 case 机器复演 + 回答规则），以及自迭代协议（踩坑记 learning，同一问题 ≥2 次强制改技能、升版本、推 GitHub）。

当前版本：见 [`VERSION`](VERSION) · 变更记录：[`CHANGELOG.md`](CHANGELOG.md) · 完整说明书：[`docs/MANUAL.md`](docs/MANUAL.md)

---

## 它解决什么

个人开发者做软件，最大的浪费是「想了个点子 → 直接写代码 → 没人要」。

这个技能把「验证 → 定位 → 出开发包」变成有据可查的 9 个阶段、8 道硬门槛（G0–G7），
不过门槛就 **Pivot / Kill**，不允许自我说服式地硬写。

| 阶段 | 干什么 | 产物 | 门槛（机器判定） |
|---|---|---|---|
| S0 | 立项：可证伪的假设 + Kill 条件 | `00-brief.md` | G0：`check_gate.py --gate G0`（结构） |
| S1 | 社媒实证：去真实社区看 & 问 | `01-social-validation.md` + `evidence/social/` | G1：`check_gate.py` 三态（PASS / HOLD / FAIL） |
| S2 | 真痛点：四轴打分 + JTBD | `02-pain-map.md` | G2：`check_gate.py --gate G2`（Top ≥15/20 · 来源 ≥2） |
| S3 | 市场与到达：算得清能不能到目标 | `03-market.md` | G3：`check_gate.py --gate G3`（结构） |
| S4 | 竞品与替代：差评聚类 + 空位图 | `04-competitors.md` | G4：`check_gate.py --gate G4`（结构） |
| S5 | 突破口：楔子七维打分 | `05-wedge.md` | G5：`check_gate.py --gate G5`（七维 ≥24/35） |
| S6 | 付费验证：offer + 落地页（看板 `s6_offer.py`） | `06-offer-test.md` | G6：`check_gate.py --gate G6`（通过线 vs 付费数） |
| S7 | 开发包：1 页需求基线 + 规格 + 验收 + P0 任务 | `07-PRD.md` | G7：`check_devdoc.py`（四件套 · 0 TBD） |
| S8 | 决策（GO/PIVOT/KILL）+ 复盘 + 自迭代（加权分 `score_run.py`） | `08-decision-retro.md` | — |

**开发包四件套**（S7 产物，`references/dev-doc-standard.md`）：

1. 需求基线（1 页，≤60 个非空行）
2. 规格：数据模型 / 状态机 / 接口
3. 验收标准 ≥10 条（AC-01 起，「给定 …，当 …，则 …」）
4. P0 任务 ≤10 条（T-01 起，每条 ≤1 天，100% 覆盖 AC，0 个 TBD）

## 目录结构

```
demand-compass/
├── SKILL.md                  # 主入口：原则、S0–S8、门槛、自迭代协议
├── VERSION / CHANGELOG.md
├── agents/                   # 平台配置（doubao.yaml / openai.yaml）
├── references/               # 7 份 playbook
│   ├── stages.md
│   ├── social-validation-playbook.md
│   ├── pain-point-guide.md
│   ├── competitor-analysis.md
│   ├── scoring-rubrics.md
│   ├── dev-doc-standard.md   # 开发包四件套 / 0 TBD / check_devdoc
│   └── self-evolution.md
├── templates/                # 9 份产物模板（{{name}} / {{date}} 占位符）
├── scripts/
│   ├── new_run.py            # 建 run 目录 + 模板 + run.json
│   ├── run_state.py          # run.json 状态台账（show / init / set / list / due / next）
│   ├── check_gate.py         # 机判 Gate：G1 三态 / G2 四轴 / G5 七维 / G0·G3·G4·G6 结构检查
│   ├── check_devdoc.py       # G7 开发包机检（四件套 / 验收 / 任务 / 0 TBD）
│   ├── s6_offer.py           # S6 付费验证看板（06 缺字段 / 第几天 / 还差几个 / 按当前日均能否过线）
│   ├── score_run.py          # S8 决策加权分计算器（六项加权 / GO·PIVOT·KILL·HOLD / 档位覆盖）
│   ├── collect_social.py     # S1 采集回填（01 + 截图 + 快照 + G1）
│   ├── fetch_social.py       # S1 自动采集（cloakbrowser 打开 §3 链接 → 评论 + 截图 → collected JSON）
│   ├── check_run.py          # 整个 run 体检（文件 / 占位 / Gate 复算 / 分数自洽 / 跳门 / 证据 / 证据编号追溯 / 到期）
│   ├── trace_refs.py         # 证据链追溯（02–08 引用的 R-编号必须在 01 §4 里存在，悬空引用=错）
│   ├── eval_runner.py        # evals 自动 runner：4 个 case 机器复演（空 run/样本不足/1 条 P/六门都过）+ `## 自动检查` 需要/禁止 规则判参考答案或真实回答
│   ├── log_learning.py       # 记经验、重复计数、标 fixed
│   ├── bump_version.py       # 升 VERSION + 写 CHANGELOG
│   └── self_check.py         # 结构 / 一致性 / 健康检查
├── tests/                    # unittest + 全链路 CLI 集成（check_gate / check_devdoc / s6_offer / score_run / collect_social / fetch_social / trace_refs / eval_runner / due / check_run / next / e2e new_run→S7）
├── evals/                    # rubric + 4 个 case（含「## 自动检查」规则）+ answers 参考答案 + scorecards
├── examples/demo-run/        # 示例 run（虚构数据）：S0→S7 完整产出一份合格开发包
├── learnings/learnings.jsonl # 经验库（每次运行新增）
└── .github/workflows/validate.yml
```

## 快速开始

```bash
# 1. 建一个 run（9 个模板 + evidence/ + run.json）
python3 scripts/new_run.py --name gout --out ./runs

# 2. 按 SKILL.md 从 00-brief.md 开始走 S0 → S8
#    S1 发帖后开观察窗：
python3 scripts/run_state.py set --run runs/gout --stage S1 \
  --window-start 2026-12-30T11:15:00+03:00 --window-hours 24 \
  --next-check 2026-12-30T23:15:00+03:00 --note "中途复查"
#    到点判 G1：
python3 scripts/check_gate.py --run runs/gout --write
#    自动采集（打开 §3 链接抓评论 + 截图 → JSON；--profile 用已登录的 cloakbrowser profile）：
python3 scripts/fetch_social.py --run runs/gout --profile ~/.cloak-fb2-profile
#    人工补 codes/grade/translation 后回填（帖子状态 + 新回复 + 截图 + 判 G1）：
python3 scripts/collect_social.py --run runs/gout --input runs/gout/evidence/social/collected-<时间>.json --write
#    到期检查 / 下一步指引 / 整个 run 体检：
python3 scripts/run_state.py due --root runs
python3 scripts/run_state.py next --run runs/gout
python3 scripts/check_run.py --run runs/gout
python3 scripts/trace_refs.py --run runs/gout   # 证据编号追溯（悬空引用=错）

# 3. S7 写开发包后自检：
python3 scripts/check_gate.py --run runs/gout --gate G2 --write   # S2 四轴打分
python3 scripts/check_gate.py --run runs/gout --gate G5 --write   # S5 七维打分
python3 scripts/check_devdoc.py --run runs/gout --write
# S6 看板（06 填了开始日期 / 通过线 / 结果后）：第几天、还差几个、按当前日均能否过线
python3 scripts/s6_offer.py --run runs/gout
# S8 决策加权分：六项加权总分 + GO/PIVOT/KILL/HOLD（判断维度用 --gap/--build/--reach/--compliance/--wtp/--evidence 覆盖）
python3 scripts/score_run.py --run runs/gout

# 4. 升级：改本体 → 升版 → 自检 → evals 自动验收 → 提交
python3 scripts/bump_version.py --level patch --note "S1: 补充 FB 新号审核处理"
python3 scripts/self_check.py
python3 -m unittest discover -s tests -v
python3 scripts/eval_runner.py          # evals 自动 runner：4 个 case 机器复演 + 参考答案规则，全 PASS 才算过
git add -A && git commit -m "fix(skill): ..." && git push
```

## evals 怎么自动跑

`evals/cases/` 4 个 case 各有两样机器可跑的东西，`scripts/eval_runner.py` 一次跑完（CI 也跑）：

1. **机器复演**：把 case 的场景做成临时 run，调真实脚本断言机器判定——
   空 run 判 G1=UNKNOWN、空白 07 过不了 G7（case-01）；8 帖 5 待审 · 40 分钟 → HOLD（case-02）；
   1 条 P 回复 → P=1 · 窗满 FAIL / 窗没满 HOLD（case-03）；demo-run 开发包过 G7 · 体检 0 错（case-04）。
2. **回答规则**：每个 case 末尾的 `## 自动检查` 写了 `需要` / `禁止` 正则，拿 `evals/answers/<case>.md` 参考答案逐条判 PASS/FAIL；
   `禁止` 带否定豁免（同一行前 16 字内有 不/没/未/无/别/≠/禁止/0 个 … 视为在否定它，不算违规）。

```bash
python3 scripts/eval_runner.py                        # 全部 case：复演 + 参考答案
python3 scripts/eval_runner.py --case case-02         # 只跑一个 case
python3 scripts/eval_runner.py --case case-01 --answer-file reply.md   # 拿真实回答判规则
python3 scripts/eval_runner.py --json
```

## 自迭代怎么保证「越用越准」

1. **运行前**：读 `VERSION`、`CHANGELOG.md` 顶部、`learnings.jsonl` 最近 10 条，同类问题直接套已有 fix。
2. **运行中**：一切「没按预期走」的事都记 learning（工具失败、平台拦截、模板缺项、门槛失灵、用户不满都算）。
3. **重复即升级**：同一 `key` 出现 ≥2 次、用户指出错误、self_check 报错、eval 失败、门槛被证明错 → 必须改技能本体。
4. **升级四件套**（缺一不算）：改本体 → `bump_version.py` + CHANGELOG → `self_check.py` 全绿 + tests / `eval_runner.py` 全 PASS → `git commit && push && tag vX.Y.Z`。
5. **禁止**：只写复盘不改技能、改门槛让自己好看、删 learnings、跳过自检直接 push。

细则见 [`references/self-evolution.md`](references/self-evolution.md)。

## 安装到 Agent 技能目录

把整个目录拷进你的技能目录即可（如 `~/.doubao/agent_mode/workspace/.user_skills/` 或任意支持 `SKILL.md` 的 Agent 的 skills 目录），确保目录名是 `demand-compass`。

## License

MIT
