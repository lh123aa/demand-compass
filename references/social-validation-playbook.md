# 社交媒体验证 Playbook

S1 的作战手册：去哪找、怎么问、怎么记、门槛怎么判、哪里会踩雷。

## 1. 选平台：先看人在哪

| 平台 | 适合 | 怎么找 | 注意 |
|---|---|---|---|
| Reddit | 匿名说真话、细分垂类 | `site:reddit.com <关键词>`；找 subreddit 人数/日活；读版规 | 未登录常被反爬拦截；找 `r/<name>` 版面规则，禁 self-promo 的版只能问问题 |
| Facebook 群 | 病人群 / 宝妈 / 本地群体 | Facebook 搜群 → 看人数、发帖频率、Public/Private | 新号发帖常进管理员审核；先评论热帖；读群规 |
| X | 科技、从业者、新闻 | 搜关键词 / hashtag / `$` 讨论 | 账号易掉线；先搜后评 |
| TikTok / Instagram | 年轻人群；看评论 | hashtag 播放量（如 #gout）；看热评 | 数据看播放/评论，不发外链 |
| Quora | 常青问题、搜索流量 | 搜 `best <X>` 类问题 | 长尾，可回答后引流 |
| LinkedIn | B2B / 专业人群 | 话题标签、群组、投票 | 语气要专业 |
| Discord / Slack / 论坛 | 硬核垂直圈 | 官网/Reddit 找入口 | 多数禁广告，先读规则 |
| YouTube 评论区 | 看真实抱怨 | 搜评测视频，按热度 | 可评论但别引战 |

**先算 3 个数**：群成员数（触达上限）、近 7 天帖数（活跃）、平均评论数（互动质量）。日更且每条都有 5+ 评论的群优先。这 3 个数直接填进 `01` 的社区清单（「近 7 天活跃」是必填列）；**没填就发帖 = 没数就下注**。

## 2. 先监听（先看别人怎么说）

- 看 7 天热帖：标题句式、语气、常用缩写、常见回答。
- 记下 3–5 条「原话」素材（写文案用得上）。
- 看管理员是否开「成员发帖需审核」：搜群名 + “pending” 或者自己发一条试试。
- 判断该社区对「提问」的接受度：求助帖有回复吗？还是只聊疗法？

## 3. 发帖 / 评论：四种帖子模板

**A. 求经验（最安全、回复最多）**
> How do you keep track of your [X] between [events]? Do you write it down, use an app, or just remember?

**B. 投票（门槛最低）**
> How do you currently keep track of [X]?  Options: Just my memory / Notes app or paper diary / A dedicated app / I don't track it

**C. 付费意愿（直球）**
> If there was an app that did [core job], would you use it? Would you pay $[X]/month for it, or only if it's free?

**D. 痛点挑战（找最痛的部分）**
> What's the hardest part of managing [X] day to day - [选项1]? [选项2]? [选项3]? Or something else?

**发布规则**
- 一条帖子只问一个问题。
- 每条文案要改写成社区口语；不要复制粘贴同一段到所有群。
- 第一轮不要带链接、不要提品牌、不要「click here」。
- 发完截图留档（页面 + 时间），并**立刻**把帖子 URL 粘贴进 `01` 的「链接」列——空着 = 没记；没来得及拿就去通知中心 / 个人主页把链接找回来。
- 回复别人时用「你说的这个 X 我也有疑问…」，不要以专家身份给医疗建议。

**评论优先战术（新号救急）**
找 24h 内的高热帖 → 在评论里问一句跟主题相关的追问 → 有人回 → 再顺带提自己的问题。
评论区不过审、曝光高，是冷启动最快的方式。

**发帖节奏**
- 目标人群在欧美：北京时间下午到晚上发（美西上午 8 点 = 北京 24:00；美东早 8 点 = 北京 21:00）。
- 发完至少等 24h 再看结论；48–72h 没回复才算「无信号」。

## 4. 回复怎么分类（编码表）

| 代码 | 含义 | 例子（要留原文） |
|---|---|---|
| `P` | 痛点自述 | “I get flares 2-3 times a year, can't walk for days” |
| `A` | 现有替代做法 | “I use a notes app / I just avoid beer and seafood” |
| `$` | 付费信号 | “I'd pay for that”, “where can I buy”, “I already pay for X” |
| `N` | 反对/质疑 | “there are 10 free apps for this”, “this sounds like an ad” |
| `Q` | 追问/好奇 | “what would it track?” |
| `X` | 噪音/无关 | 表情、质疑帖、广告 |

一条回复可多标。汇总：`P 数 / A 数 / $ 数 / N 数 / Q 数`。

## 5. 证据记录字段（`evidence/social/`）

每帖一行（可存 JSON 或直接填表）：

```
id, date, platform, community, community_size, url, kind(post/poll/comment),
status(live/pending/removed), likes, comments, shares,
question, notes
```
每条回复一行：

```
id, post_id, date, verbatim, translation_zh, codes[P,A,$,N,Q,X], source_confidence(high/med/low)
```

- 原文必须逐字，不改语法、不润色；翻译用中文，保留术语。
- 截图存 `evidence/social/<post_id>.png`。
- 不确定的标 `low`。

### 自动采集（省手工，v1.7.0）

- 打开链接抓评论 + 截图：`python3 scripts/fetch_social.py --run runs/<slug> --profile <cloakbrowser profile 目录> [--post P-03]`
  → 产出 `evidence/social/collected-<时间>.json`：`posts` 回填链接、`replies` 每条评论（作者 + 原文，`codes / grade / translation` 留空）+ 每帖截图 `evidence/social/fetch-<时间>/P-xx.png`。
- **机器只搬砖，判断留给人**：FB 评论按 `aria-label`（`Comment by …` / `Reply by …`）抽取，长评论折叠（`… See more`）、翻译、DOM 改版都会漏 → **必须对照截图复核**；其他平台只回填链接 + 截图，评论人工抄。
- 遇到登录墙会记进 `errors` 并跳过（不会写脏数据）：换一个已登录该账号的 profile 再跑。
- 人工补完 `codes`（P/A/$/N/Q/X）+ `grade` + `translation` 后：`python3 scripts/collect_social.py --run runs/<slug> --input evidence/social/collected-<时间>.json --write`。

## 6. Gate G1 判定

同时满足才 PASS：
- `P` 不同人 ≥ 3
- `A` ≥ 1
- `$` ≥ 1

没过的下一步（一次只改一样）：
| 改什么 | 怎么改 |
|---|---|
| 人群 | 换一个更细的群体（如从「痛风」→「35 岁以下第一次发作的痛风」） |
| 话术 | 从「求经验」改成「投票」或「付费意愿」 |
| 渠道 | 换平台或换更大的群 |
| 时间 | 按对方时区重发 |

连续两轮（两个渠道 / 两种话术）都没有 1 条 `P` → 记为「需求证据不足」，走 Pivot 或 Kill。

## 7. 合规红线（必须看）

- **不冒充**患者、医生、专家；不使用假身份/多马甲刷评。
- **医疗/健康类**：不发诊断、治疗方案、药物建议；只问「你怎么记录/怎么管理」，不能写「治愈」；平台对医疗科普有资质要求（小红书/抖音 2025 年起要求医疗资质；海外群各自有群规）。
- **先看群规**：大多数群禁广告、禁外链；第一轮不带链接就是最简单的合规。
- **保护隐私**：截图打码用户名/头像；引用原话不放真实姓名；不保存私人电话/邮箱。
- **不要刷数据**：不买赞、不批量小号、不复制粘贴（会被平台判 spam 并封号）。
- **禁止造假**：不编回复、不 P 图、不把 1 条说成 10 条。
- **广告法**：以后投放时，不能用绝对化用语；医疗类广告需要资质（不碰为妙）。

## 8. 本轮战场经验（来自 2026-12-30 痛风验证实测）

- 加了 9 个大群（103K / 40.7K / 38.2K / 35.8K / 19.5K / 18.1K / 15.8K / 11.4K / 10.1K），发了 8 条。
- **新号发帖 5 条进了管理员审核**（页面提示 “Your post is awaiting admin approval”），只有 3 条直接上线；过审前外面看不到。
- 发出去 30–40 分钟：1 个赞，0 评论（当时欧美是凌晨）。
- 结论：**别在发完半小时下结论**；**新号先走评论区**；每个群都记录待审状态，48h 后复查。
- 若干私密群（18K / 8.8K / 5.1K）点加入后是「待通过」——别指望当天能用。