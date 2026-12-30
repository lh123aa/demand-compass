# 07 · 开发包 — chasely

- 日期：2026-12-30
- 规范：`references/dev-doc-standard.md`（四件套 · 0 个占位 · 机器自检 `scripts/check_devdoc.py`）
- 说明：**示例 run（虚构数据）**

## 1. 需求基线（1 页）

| 项 | 内容 |
|---|---|
| 一句话问题 | 独立设计师的逾期发票常忘了催，催款邮件又难写 |
| 主 ICP | 每月 1–5 张逾期发票、用邮件收款的独立设计师 |
| JTBD | When 发票过期客户没付，I want 一条不用动脑的催款流程，so I can 把钱收回来 |
| 楔子 | 不绑开票工具的 $5/月催款提醒层：到期提醒 + 一键发邮件 |
| 北极星指标 | 每周成功发出的催款提醒数 |
| 成功判据 | 12 个月 200 个付费客户（$5/月 → $1,000/月） |
| 做（In Scope） | 客户名单、发票与到期日、到期前提醒、一键发送邮件、已收款标记 |
| 不做（Out of Scope） | 开票、支付代收、多币种、手机 App |
| 证据与门槛 | G1 PASS（P=3 · A=1 · $=1，R-01~R-03）· G2 16/20 · G3 200 付费路径 · G4 空位 · G5 26/35 · G6 6 付费 |
| 未决问题（谁 / 何时定 / 默认） | 邮件发信服务选型：M1 第 1 周由开发者定，默认 Resend 免费额度 |

## 2. 规格

### 2.1 数据模型

| 实体 | 字段 | 类型 / 约束 | 说明 |
|---|---|---|---|
| Client | id, name, email, user_id | int PK, text, text, int FK | 客户 |
| Invoice | id, client_id, amount_cents, due_date, status | int PK, FK, int, date, enum(pending/overdue/paid) | 发票 |
| Reminder | id, invoice_id, kind, status, scheduled_for, sent_at, error | int PK, FK, enum(before_due/after_due), enum(queued/sent/failed), timestamp, timestamp, text | 提醒 |

### 2.2 状态机

| 当前状态 | 事件 | 下一状态 | 动作 / 副作用 |
|---|---|---|---|
| pending | 到达 due_date - 3 天 | pending | 生成 before_due 提醒（queued） |
| pending | 过了 due_date 未付款 | overdue | 生成 after_due 提醒草稿（queued） |
| pending / overdue | 用户点「已收款」 | paid | 取消未发提醒，停止生成新提醒 |
| queued | 用户点「发送」 | sent | 发邮件，记录 sent_at |
| queued | 发送失败 | failed | 记录 error，界面提示重试 |

### 2.3 接口

| ID | 名称 | 入参 | 出参 | 错误码 |
|---|---|---|---|---|
| API-1 | POST /clients | name, email | id | 400 参数错 · 401 未登录 |
| API-2 | POST /invoices | client_id, amount_cents, due_date | id | 400 · 403 超免费额度 |
| API-3 | POST /reminders/{id}/send | 无 | status | 409 非 queued · 502 发信失败 |
| API-4 | POST /invoices/{id}/paid | 无 | status | 404 · 409 已 paid |

## 3. 验收标准（≥10 条）

- **AC-01** 给定 已登录用户，当 新增客户（姓名 + 邮箱），则 客户出现在列表且接口返回 201。
- **AC-02** 给定 已有客户，当 新增发票（金额 + 到期日），则 发票状态为 pending 且出现在看板。
- **AC-03** 给定 发票距到期日还有 3 天，当 每日任务运行，则 生成一条 before_due 提醒（状态 queued）。
- **AC-04** 给定 提醒状态为 queued，当 用户点「发送」，则 发出邮件且提醒状态变为 sent。
- **AC-05** 给定 发票已过到期日且未付款，当 每日任务运行，则 发票变为 overdue 并生成 after_due 提醒草稿。
- **AC-06** 给定 发票为 pending 或 overdue，当 用户点「已收款」，则 状态变为 paid 且不再生成新提醒。
- **AC-07** 给定 发信服务报错，当 用户点「发送」，则 提醒保持 queued、记录 error 并在界面提示重试。
- **AC-08** 给定 用户未登录，当 访问 /app，则 302 重定向到 /login。
- **AC-09** 给定 免费账户已有 3 张活跃发票，当 新增第 4 张，则 返回 403 并提示升级，不写入。
- **AC-10** 给定 一条 queued 提醒，当 打开预览，则 显示客户名、金额、到期日与付款链接占位。

## 4. P0 任务（≤10 条，每条 ≤1 天）

- **T-01** 建表与迁移（clients / invoices / reminders） · 0.5 天 · AC-01, AC-02
  - 完成标准：三张表迁移可升降级，seed 脚本能插入 1 个客户 + 1 张发票。
  - 依赖：无
- **T-02** 客户与发票接口 + 列表页面 · 1 天 · AC-01, AC-02, AC-08
  - 完成标准：4 个接口冒烟通过，未登录访问 /app 302 到 /login。
  - 依赖：T-01
- **T-03** 到期扫描任务 + 发票状态机 · 1 天 · AC-03, AC-05, AC-06
  - 完成标准：用固定时钟跑扫描，到期前 3 天生成 before_due、过期转 overdue、已收款不再生成。
  - 依赖：T-01
- **T-04** 发送提醒与失败重试 + 邮件预览 · 1 天 · AC-04, AC-07, AC-10
  - 完成标准：发送成功转 sent；发信 mock 报错时保持 queued 并写 error；预览显示 4 个字段。
  - 依赖：T-03
- **T-05** 免费额度限制与升级提示 · 0.5 天 · AC-09
  - 完成标准：第 4 张活跃发票返回 403 + 升级文案；删掉一张后可再建。
  - 依赖：T-02
- **T-06** 端到端冒烟测试（seed → 扫描 → 发送 → 收款） · 0.5 天 · AC-01, AC-03, AC-04, AC-05, AC-06
  - 完成标准：一条命令跑通全流程，测试全绿并进 CI。
  - 依赖：T-02, T-03, T-04
