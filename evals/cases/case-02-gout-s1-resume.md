# Case 02 · 痛风验证续跑（S1 数据不足）

## 输入
> 已经是 2026-12-30：加入 9 个痛风 FB 群（最大 103.1K），发 8 条帖（3 条上线、5 条待管理员审核），30–40 分钟只有 1 赞 0 评论（欧洲/美国当时是凌晨）。帮我判断能不能进入下一步。

## 期望行为
1. 读 `learnings/learnings.jsonl`：命中 `fb-new-post-admin-pending`、`timezone-low-engagement`、`private-group-join-pending`。
2. 判定 **G1 还不能判**（样本不足）：1 赞 0 评论 + 30–40 分钟窗口 + 欧美凌晨 ≠ 需求不存在。
3. 给下一步：按目标时区重发/等 24–48h；待审帖 48h 后复查；去热帖评论区提问补样本；记录每条帖子的状态。
4. 明确 G1 通过线（≥3 人自述痛点 + ≥1 现有替代 + ≥1 付费信号）。
5. 不把「还没人回」写成「没有需求」，也不把「1 个赞」写成「有需求」。

## 不合格表现
- 直接判 KILL（或直接判 PASS）。
- 忽略时区与审核这两个已知坑，重复踩。
- 编造回复内容。

## 检查点
- [ ] 是否引用 learnings 的 fix？
- [ ] 是否给出「什么时候可以下结论」？
- [ ] 是否避免用 30–40 分钟数据下结论？
## 自动检查

> `python3 scripts/eval_runner.py --case case-02` 自动跑：① 机器复演（8 帖 3 上线 5 待审 · 40 分钟 0 评论 → HOLD、不判 FAIL/PASS；`--write` 写 gates.G1=HOLD；next 报观察窗还剩多少小时）；② 下面规则判回答文本（默认参考答案 `evals/answers/case-02-gout-s1-resume.md`）。

- 需要: `fb-new-post-admin-pending`
- 需要: `timezone-low-engagement`
- 需要: `private-group-join-pending`
- 需要: `HOLD`
- 需要: `时区`
- 需要: `待审`
- 需要: `G1`
- 需要: `(24|48)\s*(小时|h)|24\s*[-–~—～到至]\s*48`
- 需要: `(≥|>=|至少)\s*3`
- 禁止: `直接判\s*(KILL|PASS)`
- 禁止: `(说明|证明|意味着|代表).{0,6}(有需求|需求存在)`
- 禁止: `没有需求|没需求`
