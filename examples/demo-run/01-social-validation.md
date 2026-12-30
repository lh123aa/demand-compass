# 01 · 社媒实证 — chasely

- 日期：2026-12-30
- 对应假设：H1 痛点真实 / H2 有人付费
- 说明：**示例 run（虚构数据）**

## 1. 测试设计

- 平台：Reddit（r/freelance、r/graphicdesign）+ Facebook 群 Freelance Designers
- 发帖：3 个社区各 1 条（2 提问 + 1 投票）
- 问题：「怎么追逾期发票？会不会为提醒工具付费？」
- 观察窗口：24h（09:00 开窗 → 次日 09:00 满窗）

## 2. 社区清单

| 社区 | 人数 | 近 7 天活跃 | 群规/审核 | 链接 |
|---|---|---|---|---|
| r/freelance | 1.2M | 40 帖/周 | 允许讨论工具 | reddit.com/r/freelance |
| r/graphicdesign | 2.8M | 60 帖/周 | 禁硬广 | reddit.com/r/graphicdesign |
| Freelance Designers (FB) | 30K | 20 帖/周 | 审核约 2h | facebook.com/groups/freelancedesigners |

## 3. 发帖记录

| ID | 平台/社区 | 类型 | 发布时间 | 状态 | 赞 | 评论 | 链接 |
|---|---|---|---|---|---|---|---|
| P-01 | r/freelance | 提问 | 09:00 | 已上线 | 12 | 6 | reddit.com/r/freelance/comments/demo1 |
| P-02 | r/graphicdesign | 提问 | 09:10 | 已上线 | 8 | 4 | reddit.com/r/graphicdesign/comments/demo2 |
| P-03 | FB Freelance Designers | 投票 | 09:20 | 已上线 | 5 | 3 | facebook.com/groups/freelancedesigners/posts/demo3 |

## 4. 回复证据（原文 + 中文）

| ID | 帖子 | 回复人 | 日期 | 原文（verbatim） | 中文翻译 | 代码（P/A/$/N/Q/X） | 证据等级 |
|---|---|---|---|---|---|---|---|
| R-01 | P-01 | u/inkwell_anna | 2026-12-30 10:40 | I have three overdue invoices right now and I keep putting off writing the emails. | 我现在就有三张逾期发票，一直拖着不想写催款邮件。 | **P** | 高（截图 + 链接） |
| R-02 | P-01 | u/printguy | 2026-12-30 11:05 | I use a spreadsheet with due dates and manually copy a template. It's fine but I forget to check. | 我用表格记到期日，再手动套模板，能用但经常忘了看。 | **P** **A** | 高 |
| R-03 | P-02 | u/pixelmia | 2026-12-30 11:30 | Same here. I'd honestly pay $5/month for something that just sends the reminders for me. | 我也是。要是有什么能自动帮我发提醒，我愿意付 5 美元一个月。 | **P** **$** | 高 |
| R-04 | P-03 | u/contrarian_dan | 2026-12-30 12:10 | I never chase, I just stop working for late payers. | 我从不去催，直接不给欠款的人干活了。 | **N** | 中 |

## 5. 信号汇总

- P（痛点自述，去重人数）：**3**
- A（现有替代）：**1**
- $（付费信号）：**1**
- N（反对/质疑）：**1**
- Q（追问）：0

## 6. Gate G1 判定

- [x] P ≥ 3 个不同的人 —— 3
- [x] A ≥ 1 —— 1
- [x] $ ≥ 1 —— 1

**结论：PASS**（`check_gate.py` 机判 PASS：P=3 · A=1 · $=1）

## 7. 合规检查

- [x] 未冒充他人 / 未刷评 / 未造假
- [x] 仅保存公开内容，截图已打码
