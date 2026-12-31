---
name: demand-compass
display_name: "需求罗盘"
description: 把一个模糊的软件点子走完「社媒实证 → 真痛点 → 市场与到达 → 竞品 → 突破口 → 付费验证 → 开发包（需求基线 + 规格 + 验收 + P0 任务） → 决策复盘」的端到端 SOP 技能，带硬门槛（Go/Pivot/Kill）、机器判定脚本（check_gate / check_devdoc）和自迭代协议（learning 记录、重复问题强制改技能、升版本、推 GitHub）。当用户提出一个产品方向要验证需求、去社交平台发帖/找帖子看真实回复、找真正痛点、对比同类软件、找突破口、判断个人开发者值不值得做、或者要一份能直接开工的开发文档/PRD 时使用；也用于续跑已有的 run 目录。
---

# 需求罗盘

> Demand Compass · 需求验证到开发包

## 这个技能干什么

把「一个模糊的软件点子」变成「有证据、有门槛、可决策、可开工」的**开发包**：先去真实社区验证，再确认真痛点，扫竞品找突破口，过付费门槛，最后按标准模板出开发包（1 页需求基线 + 规格 + ≥10 条验收 + ≤10 条 P0 任务，0 个 TBD）。**不通过门槛就 Pivot 或 Kill，不许硬写开发包。**

## 何时使用

- 用户拿着一个软件/产品方向，说「验证一下」「去社媒问问」「看看有没有人愿意付费」
- 用户要「找真正痛点 / 看竞品 / 找突破口 / 出 PRD / 判断值不值得做」
- 续跑一个已有 run 目录（从上次停下的阶段继续）
- 用户明确说「用 demand-compass（需求罗盘）走一遍」

## 不可违背的原则

1. **证据优先**：每个判断带来源（平台、链接、日期、原话）；无证据就标「假设」，不得写成事实。
2. **先验证后开发**：G1、G2 未过，不写详细开发包的功能清单。**用户坚持要开发包（PRD）时只能给「假设版草稿」**：文件第一行写 `> ⚠️ 假设版草稿 · 未过 G1（P=__/3, A=__/1, $=__/1）——以下全部为假设，不是已验证结论`，每条结论标「假设」，文末列 G1 缺口 + 补齐动作；不给 PASS、不说「已验证」。
3. **门槛是硬门**：不达标 → Pivot 或 Kill，写明理由，不允许自我说服式加戏。
4. **不改证据**：不编数据、不刷评、不冒充用户、不删差评、不伪造原话。
5. **合规优先**：遵守平台规则与广告法；医疗/金融等受监管领域，先过合规再谈增长。
6. **一次只改一个变量**：每轮迭代只改人群 / 话术 / 渠道 / 价格中的一个，否则无法归因。
7. **自迭代不越权**：改技能本体必须过 `self_check.py` + eval，必须写 CHANGELOG 并升 VERSION。

## 流程总览（S0 → S8）

| 阶段 | 目的 | 产出文件 | 硬门槛（Gate） |
|---|---|---|---|
| S0 | 立项：写下可证伪的假设 | `00-brief.md` | G0：假设可证伪、Kill 条件明确、约束写清 |
| S1 | 社媒实证：去人堆里看 & 问 | `01-social-validation.md` + `evidence/social/` | G1：≥3 人自述同痛点 + ≥1 现有替代 + ≥1 付费信号 |
| S2 | 真痛点：给痛点打分、写 JTBD | `02-pain-map.md` | G2：Top 痛点 ≥15/20 且 ≥2 个独立来源 |
| S3 | 市场与到达：算得清能不能到 $ 目标 | `03-market.md` | G3：12 个月内能算出一条达到收入目标的路径 |
| S4 | 竞品与替代方案扫描 | `04-competitors.md` | G4：至少找到 1 个可攻击的空位 |
| S5 | 突破口：一个楔子 + 为什么是你 | `05-wedge.md` | G5：楔子打分 ≥24/35 |
| S6 | 付费 / 落地页验证 | `06-offer-test.md` | G6：达到预设付费线（如 7 天 ≥5 个陌生人付费） |
| S7 | 开发包：1 页需求基线 + 规格 + 验收 + P0 任务 | `07-PRD.md` | G7：`check_devdoc.py` PASS（4 件套齐全 · 验收 ≥10 条 · P0 任务 1–10 条且每条 ≤1 天 · 0 TBD） |
| S8 | 决策 + 复盘 + 自迭代 | `08-decision-retro.md` | 写出 GO/PIVOT/KILL（G1 没出 → HOLD）+ 本轮 learning 记录 |

详细 playbook 见 `references/stages.md`，打分标准见 `references/scoring-rubrics.md`。

## 逐阶段必做动作（摘要）

### S0 立项
1. 写一句话假设：For [谁] who [什么场景]，our [产品] 给 [什么价值]，unlike [现在怎么凑合]，because [洞察]。
2. 写 3 个最危险的假设（如果它们是假的，整件事就崩）。
3. 写约束：个人开发者、每周可投入时间、预算、地区、语言。
4. 写 Kill 条件（出现什么信号立刻停）。
5. 写完 00 跑 `python3 scripts/check_gate.py --run runs/<slug> --gate G0 --write`：机检 PASS（一句话假设 / 3 个危险假设带证伪方式 / 约束 / Kill 条件）才算过 G0。

### S1 社媒实证
- 先读 `references/social-validation-playbook.md`。
- 选 3–10 个目标人群聚集的社区（看群人数 / hashtag 量 / 活跃度）。
- 先监听 7 天热帖，再发帖 / 投票 / 在热帖下评论；发帖前查群规。
- **发帖必记证据**：平台、群、人数、日期、链接、状态（待审/已上线）、赞、评论；回复逐条保存原文 + 中文翻译 + 分类。
- 分类代码：`P` 痛点自述 · `A` 现有替代 · `$` 付费信号 · `N` 反对/质疑 · `Q` 追问 · `X` 噪音。
- 新账号发帖常见「等待管理员审核」→ 优先去热门帖评论区提问（不过审、曝光高），过审后补发。
- 发放时间按目标人群时区定；欧美群在国内下午/晚上发，别在对方凌晨发完就下结论。
- **Gate 判定有三种，不是两种**：`PASS`（达标）/ `FAIL`（观察窗已满还不达标 → Pivot 或 Kill）/ **`HOLD`**（观察窗没满、帖子还在审、样本不够 → 先不判，写清当前数字 + 下次复查时间 + 下一步动作）。HOLD 不算过，也不许硬判 FAIL。
- 发完帖**立刻复制帖子链接**填进 `01` 表的「链接」列（没链接的帖子等于没记）；选群时「近 7 天活跃」是必填项，没填不许发。
- 发完帖 → `run_state.py set --run runs/<slug> --stage S1 --window-start <发帖时间 ISO> --window-hours 24 --next-check <复查时间 ISO>` 开观察窗；到点跑 `check_gate.py --run runs/<slug> --write` 拿机器判定（详见「状态台账 run.json 与机器判定」）。
- 复查采集（浏览器自动）：`fetch_social.py --run runs/<slug> --profile <已登录的 cloakbrowser profile>` 打开 01 §3 的帖子链接，滚动/展开/截图，抓 FB 评论 → 产出 `evidence/social/collected-<时间>.json`（只读；FB 按 aria-label 启发式抽评论，必须对照截图复核；其他平台只截图，评论人工抄）。
- 回填：给 replies 补 `codes / grade / translation`（人判）后跑 `collect_social.py --run runs/<slug> --input collected.json --write`：回填 01（去重）+ 截图归档 + 快照 + 自动判 G1。

### S2 真痛点
- 把回复编码成痛点主题，按四轴打分（每轴 0–5）：频率 / 强度 / 现有替代烂度 / 付费意愿。
- 写 JTBD 句：When [场景]，I want [动机]，so I can [结果]。
- 对照「伪痛点红牌」逐条排查（见 `references/pain-point-guide.md`）。
- 总分 ≥15/20 且 ≥2 个独立来源 → 过 G2；写 02 §1 时「来源」列必填（多个 R-编号用 / 分隔，且必须是 01 §4 里真实存在的编号，`trace_refs.py` / `check_run.py` 会查悬空引用）。
- 写完 02 跑 `python3 scripts/check_gate.py --run runs/<slug> --gate G2 --write`：机判 PASS 才算过 G2（四轴之和要等于写的总分）。

### S3 市场与到达
- 自下而上：人群数 × 愿付费比例 × 价格 = 市场；反推 `客户数 = 月收入目标 ÷ 月单价`。
- 给每条渠道算：触达量 × 注册率 × 付费率 = 可得客户数；算不出就 Kill 或改价格。
- 写完 03 跑 `python3 scripts/check_gate.py --run runs/<slug> --gate G3 --write`：结构机检 PASS（收入目标 / 反推算式 / 渠道数字都写了）才算过 G3。

### S4 竞品与替代
- 四类都看：直接竞品 / 通用工具 / 人工替代（纸笔、表格、群友）/ 什么都不做。
- 重点挖 1–3 星差评里的抱怨，那就是机会。
- 产出对比矩阵 + 空位图（谁被忽略、哪个场景没人做好）。
- 写完 04 跑 `python3 scripts/check_gate.py --run runs/<slug> --gate G4 --write`：结构机检 PASS（对比矩阵 ≥3 个 + 空位已写）才算过 G4。

### S5 突破口
- 楔子五要素：具体的人 / 要命场景 / 10 倍好的一点 / 能触达的渠道 / 收费方式，再加你的不公平优势。
- 七维打分（0–5）：pain、gap、reach、buildable、WTP、defensibility、compliance，≥24/35 过 G5。
- 写完 05 跑 `python3 scripts/check_gate.py --run runs/<slug> --gate G5 --write`：机判 PASS 才算过 G5（七维之和要等于写的总分）。
- 写出一句「为什么是你」。

### S6 付费验证（强烈建议）
- 报价 + offer（套餐/一次性）+ 落地页 + 付款链接（不走国内平台也可用 Stripe / Lemon Squeezy / Gumroad）。
- 设 7 天通过线（例：≥5 个陌生人付费，或 ≥50 个邮箱）。
- 填 06 §2 时把「开始日期」和「测试天数（写死）」写上；测试期间每 1–2 天更新 06 §4 的访客 / 邮箱 / 付费。
- 看板：`python3 scripts/s6_offer.py --run runs/<slug>`（`--now 2027-01-02` 可指定「今天」）→ 06 还缺什么 / 第几天 / 还差几个 / 按当前日均能不能过线；verdict 与 G6 同口径（只读，不写台账）。
- 不过线 → 改价格 / 改 offer / 回 S2，不要直接硬做。
- 跑完付费测试填 06 后跑 `python3 scripts/check_gate.py --run runs/<slug> --gate G6 --write`：机检 PASS（陌生人付费 ≥ 写的通过线）才算过 G6。

### S7 开发包（需求基线 + 规格 + 验收 + P0 任务）
- 读 `references/dev-doc-standard.md`，套 `templates/07-PRD.md`。
- 四件套（缺一不可）：① 需求基线（1 页，≤60 个非空行）② 规格（数据模型 / 状态机 / 接口）③ 验收标准 ≥10 条（AC-01 起，「给定…当…则…」）④ P0 任务 ≤10 条（T-01 起，每条 ≤1 天，100% 覆盖 AC）。
- 0 个 TBD：不确定的写成「假设 + 验证方式」或「未决问题（谁 / 何时定 / 默认）」，不许留 `TBD` / `待定` / `____`。
- 需求、验收、任务都要追到证据编号（`R-编号`，来自 01 §4 的回复证据）或标「假设」；MVP 一人 4–8 周能做完。
- 写完跑 `python3 scripts/check_devdoc.py --run runs/<slug> --write`：PASS 才算过 G7，FAIL 按提示改到 PASS。
- G1 未过但用户仍要开发包 → 标记「假设版草稿」：文件第一行加 `> ⚠️ 假设版草稿 · 未过 G1（P=__/3, A=__/1, $=__/1）`，结论全部标「假设」，文末写 G1 缺口与补齐动作（写法见 `references/dev-doc-standard.md` 第 6 节）。

### S8 决策 + 复盘 + 自迭代
- 先把加权分算出来（只读，不写台账）：`python3 scripts/score_run.py --run runs/<slug>` → 六项加权总分 + GO / PIVOT / KILL / HOLD + 下一步。判断维度用 `--gap` `--build` `--reach` `--compliance` `--wtp` `--evidence` 覆盖，默认档位输出里会标出来；**G6 不是 PASS 不许 GO；G1 没定论 → HOLD + 复查时间**。
- 写决策：GO / PIVOT / KILL + 总分 + 下一步（把 `score_run.py` 的总分和档位抄进 08 §2）。
- 按下面「自迭代协议」记 learning、改技能（必要时）、升版。

## 运行目录约定

```
runs/<slug>/
  run.json                # 状态台账：stage / gates / observation / next_check_at
  00-brief.md
  01-social-validation.md
  02-pain-map.md
  03-market.md
  04-competitors.md
  05-wedge.md
  06-offer-test.md
  07-PRD.md
  08-decision-retro.md
  evidence/social/
  evidence/competitors/
```

一次生成整套：`python3 scripts/new_run.py --name <slug> --out <目录>`。

## 状态台账 run.json 与机器判定（v1.1.0）

进度、Gate 结论、观察窗、下次复查时间都写进 `run.json`，不再靠翻 md 猜。

```bash
# S1 发完帖：开观察窗 + 设下次复查
python3 scripts/run_state.py set --run runs/<slug> --stage S1 \
  --window-start 2026-12-30T11:15:00+03:00 --window-hours 24 \
  --next-check 2026-12-30T23:15:00+03:00 --note "中途复查 8 条帖"

# 到点：从 01 证据表自动数 P/A/$ → PASS / FAIL / HOLD（--write 回写 gates.G1）
python3 scripts/check_gate.py --run runs/<slug> --write

# S2 / S5：四轴 / 七维打分机判（--write 回写 gates.G2 / gates.G5；02 要带「来源」列）
python3 scripts/check_gate.py --run runs/<slug> --gate G2 --write
python3 scripts/check_gate.py --run runs/<slug> --gate G5 --write

# S0 / S3 / S4 / S6 结构机检（--write 回写 gates.G0 / G3 / G4 / G6）
python3 scripts/check_gate.py --run runs/<slug> --gate G0 --write
python3 scripts/check_gate.py --run runs/<slug> --gate G3 --write
python3 scripts/check_gate.py --run runs/<slug> --gate G4 --write
python3 scripts/check_gate.py --run runs/<slug> --gate G6 --write

# 到期复查列表 / 查看台账
# due 会列出两类：[DUE] next_check 已到；或观察窗已满但 G1 还没定论（该跑 check_gate 了）
python3 scripts/run_state.py due --root runs
python3 scripts/run_state.py show --run runs/<slug>

# S1 复查：先自动采（打开 §3 帖子链接 → 抓评论 + 截图 → 产出 JSON），人工补 codes/grade 后再回填
python3 scripts/fetch_social.py --run runs/<slug> --profile <cloakbrowser profile 目录>
python3 scripts/collect_social.py --run runs/<slug> --input evidence/social/collected-<时间>.json --write

# 下一步该做什么（按 stage + gates 推；续跑/换人接手先看这个）
python3 scripts/run_state.py next --run runs/<slug>

# 整个 run 体检：文件齐全 / 占位词 / G1·G7 复算 / G2·G5 分数自洽 / 跳门 / 证据文件 / 证据编号追溯 / 到期
python3 scripts/check_run.py --run runs/<slug>

# 证据链追溯：02–08 引用的 R-编号必须能在 01 §4 找到（悬空引用=错；check_run 的 E8 同款）
python3 scripts/trace_refs.py --run runs/<slug>
```

- `check_gate.py` 按「回复人」列去重数 P / A / $（阈值 P≥3 人、A≥1、$≥1），再读 run.json 的观察窗：
  - 达标 → `PASS`；未达标且 `now < window_end` → `HOLD`；窗满仍未达标 → `FAIL`；没有 run.json / 没开观察窗 → `UNKNOWN`（只报数；`--write` 遇 UNKNOWN 不写台账）。
  - 判定以脚本输出为准，人工把结论抄进 `01` §6；`--write` 会同步 `gates.G1`。
- 01 表的「回复人」列必填（v1.1.0 模板已带）；同一个人说 3 次 P 只算 1 人。

## 自迭代协议（每次运行必须执行）

### 开始前
1. 读 `VERSION`、`CHANGELOG.md` 顶部 3 条、`learnings/learnings.jsonl` 最近 10 条。
2. 有同类问题已有 fix → 直接套用，不许再踩。

### 运行中（遇到问题就记一条）
```bash
python3 scripts/log_learning.py --stage S1 --key fb-new-post-pending \
  --symptom "新账号在 FB 群发帖被管理员审核拦截" \
  --cause "公开群对新成员开启发帖审核" \
  --fix "先在热门帖评论区提问；待审帖 48h 后复查"
```
- `--key` 是问题指纹（slug）。同 key 出现 ≥2 次，脚本会亮 ⚠️「必须升级技能」。
- 一切「工具失败、平台拦截、模板缺项、门槛失灵、用户不满」都要记，不许私下咽掉。

### 运行结束（强制 Retro）
1. 在 `08-decision-retro.md` 写：做对了什么 / 哪里错了 / 下轮改什么。
2. 对每个重复问题（出现 ≥2 次）或用户明确不满：**改技能本体**（SKILL.md / references / templates / scripts 之一，最小改动），不许只写进复盘。
3. 改完必须依次执行：
   - `python3 scripts/bump_version.py --level patch|minor|major --note "改了什么"`
   - `python3 scripts/self_check.py` → 必须全绿
   - 跑 `python3 scripts/eval_runner.py`：4 个 case 的机器复演 + 参考答案规则必须全 PASS；改了技能本体后，用对应 case 现场答一遍，`--case case-0X --answer-file <真实回答>` 也要全 PASS
   - `git add -A && git commit -m "fix(skill): ..." && git push`
4. 在 learnings 里把该条标 fixed（`log_learning.py --mark-fixed <id>`）。
5. 评估后认为不值得改 → 明确写 `wontfix` 和理由。

### 什么算「升级完成」
`self_check.py` 全绿 + `eval_runner.py` 全 PASS + CHANGELOG 有记录 + VERSION 已 bump，四样缺一不可。

## 脚本一览

| 脚本 | 用途 |
|---|---|
| `scripts/new_run.py` | 建 run 目录、拷 9 个模板、建 evidence 子目录、写初始 run.json |
| `scripts/run_state.py` | run.json 状态台账：show / init / set（stage、Gate、观察窗、next_check）/ due（到期复查）/ list / next（下一步该做什么） |
| `scripts/check_gate.py` | 机判 Gate：默认 G1（01 证据表数 P/A/$ + 观察窗三态）；`--gate G2` 02 四轴 / `--gate G5` 05 七维；`--gate G0/G3/G4/G6` 结构机检（00/03/04/06）；`--write` 回写 gates |
| `scripts/check_devdoc.py` | S7 开发包机检（G7）：四件套 / ≥10 条验收 / ≤10 条 P0 任务 / 0 TBD；`--write` 回写 gates.G7 |
| `scripts/s6_offer.py` | S6 付费验证看板：读 06 → 06 缺哪些字段 / 第几天还剩几天（开始日期+测试天数，`--now` 可指定）/ 通过线进度与转化率 / 按当前日均粗估能不能过线；verdict 与 G6 同口径（只读不写台账） |
| `scripts/score_run.py` | S8 决策加权分计算器：读 run.json + 02/05/06（复用 `check_gate` 的 G2 分 + `s6_offer` 看板）→ 六项加权总分 / GO·PIVOT·KILL·HOLD / 下一步；分工与档位用 `--gap/--build/--reach/--compliance/--wtp/--evidence` 覆盖；只读 |
| `scripts/collect_social.py` | S1 采集回填：帖子状态 + 新回复（去重）写回 01、截图归档 `evidence/social/`、留快照、自动判 G1 |
| `scripts/fetch_social.py` | S1 自动采集（浏览器层）：按 01 §3 的链接打开帖子（cloakbrowser 持久化 profile），滚动/展开/截图，抽 FB 评论 → 产出 collect_social 可用的 JSON（只读；codes/grade 留给人判；有登录墙会报错跳过） |
| `scripts/check_run.py` | 整个 run 体检：文件齐全 / 占位词 / G1·G7 复算 / G2·G5 分数自洽 / 跳门 / 证据文件 / 证据编号追溯（E8） / 到期提醒（有错误退出码 1） |
| `scripts/trace_refs.py` | 证据链追溯：02–08 引用的 R-编号必须在 01 §4 回复证据表里存在（悬空引用=错，exit 1）；没被引用的证据只提示 |
| `scripts/eval_runner.py` | evals 自动 runner：4 个 case 机器复演（空 run G1=UNKNOWN / 8 帖 5 待审 40 分钟 → HOLD / 1 条 P → 窗满 FAIL·窗没满 HOLD / demo-run 过 G7）+ `## 自动检查` 的 需要/禁止 规则判参考答案或 `--answer-file` 真实回答（禁止带否定豁免） |
| `scripts/log_learning.py` | 记一条 learning；重复计数；≥2 次提示升级；可 mark-fixed |
| `scripts/bump_version.py` | 升 VERSION 并在 CHANGELOG 顶部插入条目 |
| `scripts/self_check.py` | 结构 / 一致性 / 自迭代健康检查（GitHub CI 也跑它） |

测试：`python3 -m unittest discover -s tests -v`（check_gate 三态 / check_devdoc 合格与不合格用例 / score_run 六项加权·HOLD·G6 FAIL 封顶·档位覆盖 / s6_offer 进度·粗估·空模板·窗满 / collect_social 回填·去重·截图·快照 / due 到期提醒 / check_run 体检 / next 下一步指引 / G2·G5 打分机判 / G0·G3·G4·G6 结构机检 / fetch_social 链接解析·FB 评论抽取·登录墙·与 collect_social 串联 / trace_refs 证据追溯·悬空引用·check_run E8 / eval_runner 4 个 case 复演·回答规则·否定豁免·坏回答被抓 / 全链路 CLI 集成（new_run→S0→S7 逐门 --write）；CI 也跑）。

## 资源索引

- `references/stages.md` — S0–S8 逐阶段 playbook 与自查问题清单
- `references/social-validation-playbook.md` — 平台打法、帖子模板、回复编码、合规红线
- `references/pain-point-guide.md` — 真痛点判定、四轴打分、JTBD、伪痛点红牌
- `references/competitor-analysis.md` — 竞品搜集、对比矩阵、差评挖掘、空位图
- `references/scoring-rubrics.md` — 各 Gate 分数表与 Go/Pivot/Kill 判定
- `references/dev-doc-standard.md` — 开发包规范：四件套合格线 / 0 TBD / check_devdoc 机检 / 假设版草稿
- `references/self-evolution.md` — 自迭代协议细则与 learning 数据结构
- `templates/00-brief.md` … `templates/08-decision-retro.md` — 每阶段产出模板
- `evals/rubric.md`、`evals/cases/` — 验收 rubric 与测试用例；`evals/answers/` — 参考答案（`eval_runner.py` 用）
- `learnings/learnings.jsonl` — 经验库（每次运行新增）

## 质量底线（生产级）

- 每次输出带来源，或明确标「假设」。
- 数字必须能复算，公式写出来。
- 不确定就写不确定，宁可标注假设，不许编。
- 每阶段产物落盘到 run 目录，文件名固定，方便下次对比。