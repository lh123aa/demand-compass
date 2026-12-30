# 自迭代协议细则

这个技能自带一套「踩坑 → 记录 → 重复即升级 → 验证 → 发版」的机制。目标是：越用越准，而不是越用越旧。

## 1. 数据文件

| 文件 | 作用 |
|---|---|
| `VERSION` | 当前版本号（semver，如 `1.0.0`） |
| `CHANGELOG.md` | 每次升级写一条（日期 + 版本 + 改了什么 + 为什么） |
| `learnings/learnings.jsonl` | 经验库，一行一条 JSON |
| `evals/rubric.md` | 验收标准（升级后要拿它复检） |
| `evals/cases/` | 测试用例（升级要跑） |

## 2. 一条 learning 的字段

```json
{
  "id": "L-20261230-001",
  "date": "2026-12-30",
  "stage": "S1",
  "key": "fb-new-post-admin-pending",
  "symptom": "新账号在 FB 群发帖后显示 awaiting admin approval，群 feed 不显示",
  "cause": "公开群对新成员开启发帖审核",
  "fix": "优先在热门帖评论区提问；待审帖 48h 后复查",
  "status": "fixed",
  "recurrence": 1,
  "evidence": "https://... 或 run 目录路径",
  "changed_files": ["references/social-validation-playbook.md"]
}
```

- `key`：问题指纹，小写英文 slug。相同 key 会累计 `recurrence`。
- `status`：`open`（新记录）/ `fixed`（已改技能）/ `wontfix`（评估后不改，写明理由）/ `known`（已知外部事实，不需要改）。
- `recurrence`：同一 key 出现的次数。

## 3. 什么时候记

**每个**「没按预期走」的事都记：

- 工具失败、平台拦截、账号被封、搜索结果为空
- 模板缺项、门槛失灵、算不出来
- 用户说「不对 / 不要这样 / 太麻烦」
- 数据相互矛盾

不要只记「坏的」，好的也要记：**什么话术在哪个群拿到了最多回复**（key 记 `what-worked-*`，status `known`）。

## 4. 升级触发条件（满足任一就必须改）

1. 同一 `key` 出现 **≥2 次**（`log_learning.py` 会亮 ⚠️）
2. 用户明确表达不满或指出错误
3. `self_check.py` 报错
4. eval 用例失败
5. 某个 Gate 的标准被证明是错的（例如门槛挡住了真机会）

## 5. 升级步骤（四件套，缺一不算完成）

1. **改本体**：在 `SKILL.md` / `references/` / `templates/` / `scripts/` 中改最小的一处。
2. **升版 + 写 CHANGELOG**：
   ```bash
   python3 scripts/bump_version.py --level patch --note "S1: 补 FB 新号发帖审核的处理"
   ```
   - patch：修文案、修脚本 bug、补一个小经验
   - minor：新增阶段/新模板/新脚本
   - major：改流程或改门槛（不兼容的改动）
3. **验证**：
   ```bash
   python3 scripts/self_check.py
   # 再用 evals/rubric.md 或 evals/cases 过关
   ```
4. **发版**：
   ```bash
   git add -A && git commit -m "fix(skill): ...（L-20261230-001）" && git push
   git tag v$(cat VERSION) && git push --tags
   ```

最后在 learnings 里把该条 `status` 标成 `fixed`（`log_learning.py --mark-fixed <id>`）。

## 6. 不许做的事

- 只写复盘、不改技能（下次还踩）
- 改门槛让自己好看（必须写理由+公开在 CHANGELOG）
- 删 learnings 或改旧记录
- 跳过 self_check / eval 直接 push
- 一次改多个无关的东西（无法归因）

## 7. 如何「验收升级」

- `python3 scripts/self_check.py` 全绿
- `evals/rubric.md` 的对应条目通过
- `CHANGELOG.md` 顶部新增条目与 `VERSION` 一致
- 该项 learning `status == fixed`

## 8. 版本策略

- 当前从 `1.0.0` 开始
- 每次 `bump_version.py` 会：改 `VERSION` → 在 `CHANGELOG.md` 顶部插入 `## [x.y.z] - YYYY-MM-DD` 条目 → 保留旧条目。
- 每次 push 带 tag `vX.Y.Z`。

## 9. 举例：一次真实的升级

1. 2026-12-30 痛风验证：8 条 FB 帖子有 5 条被审核，1 条 30 分钟 0 评论。
2. 记 `L-001 key=fb-new-post-admin-pending`、`L-002 key=timezone-low-engagement`。
3. 同 key 再出现 → `recurrence=2` → ⚠️
4. 改 `references/social-validation-playbook.md`：加「先评论热帖」「按对方时区等 24–72h」。
5. `bump_version.py --level patch` → 1.0.1；CHANGELOG 记一条；self_check 全绿；git push。
6. `--mark-fixed L-001`。