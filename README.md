# demand-to-prd · 需求验证到 PRD

> 把一个模糊的软件点子，按硬门槛走完：**社媒实证 → 真痛点 → 市场与到达 → 竞品 → 突破口 → 付费验证 → 标准 PRD → 决策复盘**。
> 带自迭代协议：每次踩坑都记 learning，同一问题出现 ≥2 次强制改技能、升版本、推 GitHub。

当前版本：见 [`VERSION`](VERSION) · 变更记录：[`CHANGELOG.md`](CHANGELOG.md) · 状态：v1.0.0（首个可用版，之后按 learning 持续迭代）

---

## 它解决什么

个人开发者做软件，最大的浪费是「想了个点子 → 直接写代码 → 没人要」。

这个技能把「验证 → 定位 → 出 PRD」变成有据可查的 9 个阶段、7 道硬门槛（G0–G7），
不过门槛就 **Pivot / Kill**，不允许自我说服式地硬写 PRD。

| 阶段 | 干什么 | 产物 |
|---|---|---|
| S0 | 立项：可证伪的假设 + Kill 条件 | `00-brief.md` |
| S1 | 社媒实证：去真实社区看 & 问 | `01-social-validation.md` |
| S2 | 真痛点：四轴打分 + JTBD | `02-pain-map.md` |
| S3 | 市场与到达：算得清能不能到目标 | `03-market.md` |
| S4 | 竞品与替代：差评聚类 + 空位图 | `04-competitors.md` |
| S5 | 突破口：楔子七维打分 | `05-wedge.md` |
| S6 | 付费验证：offer + 落地页 | `06-offer-test.md` |
| S7 | 标准 PRD（19 节） | `07-PRD.md` |
| S8 | 决策（GO/PIVOT/KILL）+ 复盘 + 自迭代 | `08-decision-retro.md` |

## 目录结构

```
demand-to-prd/
├── SKILL.md                  # 主入口：原则、S0–S8、门槛、自迭代协议
├── VERSION / CHANGELOG.md
├── agents/                   # 平台配置（doubao.yaml / openai.yaml）
├── references/               # 7 份 playbook
│   ├── stages.md
│   ├── social-validation-playbook.md
│   ├── pain-point-guide.md
│   ├── competitor-analysis.md
│   ├── scoring-rubrics.md
│   ├── prd-standard.md
│   └── self-evolution.md
├── templates/                # 9 份产物模板（{{name}} / {{date}} 占位符）
├── scripts/
│   ├── new_run.py            # 建 run 目录并套模板
│   ├── log_learning.py       # 记经验、重复计数、标 fixed
│   ├── bump_version.py       # 升 VERSION + 写 CHANGELOG
│   └── self_check.py         # 结构 / 一致性 / 健康检查
├── evals/                    # rubric + 3 个 case
├── learnings/learnings.jsonl # 经验库（每次运行新增）
└── .github/workflows/validate.yml
```

## 快速开始

```bash
# 1. 建一个 run（会生成 9 个文件 + evidence 目录）
python3 scripts/new_run.py --name gout --out ./runs

# 2. 按 SKILL.md 从 00-brief.md 开始走 S0 → S8
# 3. 遇到问题就记一条 learning（同 key ≥2 次会提示必须升级技能）
python3 scripts/log_learning.py --stage S1 --key fb-new-post-admin-pending \
  --symptom "新号在 FB 群发帖被审核拦截" --cause "..." --fix "..."

# 4. 升级：改本体 → 升版 → 自检 → 提交
python3 scripts/bump_version.py --level patch --note "S1: 补充 FB 新号审核处理"
python3 scripts/self_check.py
git add -A && git commit -m "fix(skill): ..." && git push
```

## 自迭代怎么保证「越用越准」

1. **运行前**：读 `VERSION`、`CHANGELOG.md` 顶部、`learnings.jsonl` 最近 10 条，同类问题直接套已有 fix。
2. **运行中**：一切「没按预期走」的事都记 learning（工具失败、平台拦截、模板缺项、门槛失灵、用户不满都算）。
3. **重复即升级**：同一 `key` 出现 ≥2 次、用户指出错误、self_check 报错、eval 失败、门槛被证明错 → 必须改技能本体。
4. **升级四件套**（缺一不算）：改本体 → `bump_version.py` + CHANGELOG → `self_check.py` 全绿 + eval 过关 → `git commit && push && tag vX.Y.Z`。
5. **禁止**：只写复盘不改技能、改门槛让自己好看、删 learnings、跳过自检直接 push。

细则见 [`references/self-evolution.md`](references/self-evolution.md)。

## 安装到 Agent 技能目录

把整个目录拷进你的技能目录即可（如 `~/.doubao/agent_mode/workspace/.user_skills/` 或任意支持 `SKILL.md` 的 Agent 的 skills 目录），确保目录名是 `demand-to-prd`。

## License

MIT