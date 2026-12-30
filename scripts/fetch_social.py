#!/usr/bin/env python3
"""fetch_social.py — S1 社媒链接自动采集（浏览器层）：打开 01 §3 的帖子链接，抓评论 + 截图，产出 collect_social 能直接吃的 JSON。

只读：打开页面、滚动、展开、截图、抽 DOM；不点赞、不评论、不发帖。
真实浏览器用 cloakbrowser 持久化 profile（复用已登录的社媒账号）；cloakbrowser 不在本解释器里时，
会尝试把 ~/.cloak-py 加进 sys.path（ZB 常见布局）。一个 profile 一次只开一个窗口。

用法：
    python3 scripts/fetch_social.py --run runs/gout --profile C:/Users/<你>/.cloak-fb2-profile
    python3 scripts/fetch_social.py --run runs/gout --profile <profile> --post P-03 --show   # 只采一条 + 有头
    python3 scripts/fetch_social.py --run runs/gout --profile <profile> --no-shots --out collected.json

它做什么：
    1. 读 01-social-validation.md §3 发帖记录表的「ID / 链接」两列（「—」「未记录」跳过）
    2. 逐条打开链接：等待 → 下滚 → 点 "See more / View more comments" → 截图 → 抽评论
    3. 输出 JSON：fetched_at / posts[{id,link}] / replies[{post,author,text,shot,codes,grade,translation}] / errors[]
       replies 的 codes / grade / translation 留空 → 由 Agent 对照截图判（机器只搬砖，不下判断）
    4. 产出直接喂给 collect_social.py 回填：--input <这个文件>

平台差异：
    - Facebook：按评论卡片的 aria-label（"Comment by <名字>" / "Reply by <名字>"）抽作者与正文；浏览器用 locale="en-US"
      启动，保证 aria-label 是英文。抽取是启发式的（DOM 会变、长评论可能被折叠成 "… See more"）——结果必须对照截图复核。
    - 其他平台：不自动抽评论（只回填链接 + 截图），评论由 Agent 看截图人工抄进 JSON。
    - 遇到登录墙：记进 errors，不往里写脏数据。

退出码：0 成功（≥1 条采到）；1 参数/目录/没有可采链接；2 全部链接采集失败（看 errors）；3 缺依赖（没装 cloakbrowser/playwright）。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import collect_social  # noqa: E402
import run_state  # noqa: E402

SOCIAL01 = "01-social-validation.md"

# ---------------------------------------------------------------- 抽取脚本（浏览器里跑）
JS_EXPAND = r"""() => {
  let n = 0;
  const re = /^(see more|view more comments|view \d+ more comments|view previous comments|view \d+ repl(y|ies)|view more repl(y|ies))$/i;
  const els = Array.from(document.querySelectorAll('div[role="button"], span[role="button"]'));
  for (const el of els) {
    const t = (el.innerText || '').trim();
    if (re.test(t) && n < 20) { try { el.click(); n++; } catch (e) {} }
  }
  return n;
}"""

JS_EXTRACT = r"""() => {
  const clean = (s) => (s || '').replace(/\u00a0/g, ' ').trim();
  const dlgs = Array.from(document.querySelectorAll('div[role="dialog"]'));
  dlgs.sort((a, b) => ((b.innerText || '').length - (a.innerText || '').length));
  const root = dlgs.length ? dlgs[0] : document.body;
  const arts = Array.from(root.querySelectorAll('div[role="article"]'));
  const articles = arts.map((a) => ({
    label: a.getAttribute('aria-label') || '',
    text: clean(a.innerText || ''),
  })).filter((x) => x.label || x.text);
  const body = clean(root.innerText || '').slice(0, 20000);
  return { url: location.href, title: document.title || '', scope: dlgs.length ? 'dialog' : 'body', articles: articles, body: body };
}"""

# ---------------------------------------------------------------- 链接与目标
_DOMAIN_RE = re.compile(r"(?:https?://)?(?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}(?:/[A-Za-z0-9\-._~:/?#@!$&'*+,;=%]*)?" )
_EMPTY_LINK = {"", "—", "-", "--", "未记录", "无", "n/a", "none", "null"}
_FB_HOSTS = {"facebook.com", "m.facebook.com", "fb.com", "m.fb.com", "www.fb.com"}


def normalize_url(u: str) -> str:
    """补 https://、统一 www.facebook.com；其他原样保留。"""
    u = str(u).strip().strip("<>()[]")
    if not re.match(r"^https?://", u, re.I):
        u = "https://" + u
    m = re.match(r"^(https?://)([^/?#]+)(.*)$", u)
    if not m:
        return u
    scheme, host, rest = m.groups()
    host = host.lower()
    if host in _FB_HOSTS:
        host = "www.facebook.com"
    return scheme + host + rest


def extract_url(cell: str):
    """从 01 表的「链接」单元格里抠出 URL；占位词/没有域名 → None。"""
    s = str(cell or "").replace("**", "").strip()
    if s.strip().lower() in _EMPTY_LINK:
        return None
    m = _DOMAIN_RE.search(s)
    if not m:
        return None
    return normalize_url(m.group(0))


def read_targets(run_dir, only=None):
    """读 01 §3 发帖记录表 → [{"id","url"}]（没有链接的行跳过）。"""
    run_dir = Path(run_dir)
    p01 = run_dir / SOCIAL01
    if not p01.is_file():
        raise FileNotFoundError(f"找不到 {p01}")
    lines = p01.read_text(encoding="utf-8").splitlines()
    sec = collect_social._find_section(lines, "3")
    if not sec:
        raise ValueError("01 里找不到 '## 3. 发帖记录' 小节")
    tbl = collect_social._find_table(lines, *sec)
    if not tbl:
        raise ValueError("01 §3 里找不到发帖记录表")
    block = lines[tbl[0]:tbl[1]]
    header = collect_social._cells(block[0])
    ci = collect_social._col_index(header, "ID")
    cl = collect_social._col_index(header, "链接")
    if ci is None or cl is None:
        raise ValueError("01 §3 表头缺「ID」或「链接」列")
    targets = []
    for line in block[2:]:
        row = collect_social._cells(line)
        if len(row) <= max(ci, cl):
            continue
        pid = row[ci].strip()
        url = extract_url(row[cl])
        if pid and url:
            targets.append({"id": pid, "url": url})
    if only:
        want = {str(x).strip() for x in only}
        known = {t["id"] for t in targets}
        missing = sorted(want - known)
        if missing:
            raise ValueError("--post 指定的帖子在 §3 里没有链接：" + ", ".join(missing))
        targets = [t for t in targets if t["id"] in want]
    return targets


# ---------------------------------------------------------------- 平台判定与解析
def platform_of(url: str) -> str:
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if host.endswith("facebook.com") or host.endswith("fb.com"):
        return "facebook"
    return "generic"


_LOGIN_TITLE_HINTS = (
    "log in to facebook", "log into facebook", "facebook – log in or sign up",
    "facebook - log in or sign up", "connexion à facebook", "se connecter",
)
_LOGIN_BODY_HINTS = (
    "you must log in to continue", "log in to facebook", "you must log in",
    "请登录", "登录 facebook", "登录或注册",
)


def is_login_wall(raw: dict) -> bool:
    title = str(raw.get("title") or "").strip().lower()
    if any(h in title for h in _LOGIN_TITLE_HINTS):
        return True
    body = str(raw.get("body") or "")
    return any(h in body for h in _LOGIN_BODY_HINTS)


LABEL_RE = re.compile(r"^(Comment|Reply)\s+by\s+(.+?)(?:\s*[·•].*)?$", re.I)
_NOISE_TOKENS = {
    "like", "reply", "share", "love", "comment", "edited", "follow", "see more", "see less",
    "author", "top contributor", "top fan", "translate", "see translation", "see original",
    "send message", "hide", "report", "block", "like reply", "reply share", "like reply share",
    "·", "•",
}
_SUFFIX_TOKENS = ("Send message", "Like", "Reply", "Share", "Edited", "See more",
                  "See translation", "Follow", "Love")
_TIME_RE = re.compile(
    r"^(?:(?:\d+|a|an)\s*)?(?:s|m|h|d|w|y|mo|min|mins|minute|minutes|hr|hrs|hour|hours|day|days|"
    r"week|weeks|month|months|year|years)(?:\s+ago)?$|^just now$|^yesterday$",
    re.I,
)
_WEEKDAY = r"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)"
_MONTH = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|"
          r"Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)")
_DATE_PREFIX_RE = re.compile(
    rf"^{_WEEKDAY},?\s+{_MONTH}\s+\d{{1,2}},?\s+\d{{4}}(?:\s+at\s+\d{{1,2}}:\d{{2}}(?:\s*[AP]M)?)?"
    rf"(?:\s*[·•]?\s*(?:\d+[smhdwy]|just now))?\s*",
    re.I,
)
_AUTHOR_TAIL_RE = re.compile(
    r"\s+(?:(?:\d+|a|an)\s*)?(?:s|m|h|d|w|y|min|mins|minute|minutes|hr|hrs|hour|hours|day|days|"
    r"week|weeks|month|months|year|years)(?:\s+ago)?$",
    re.I,
)


def clean_author(raw: str) -> str:
    """'Michael Pasteur 2 hours ago' → 'Michael Pasteur'；'X to Y's comment a week ago' → 'X'。"""
    a = str(raw or "").strip()
    a = re.split(r"\s+to\s+.+?'s\s+comment\b", a, maxsplit=1, flags=re.I)[0].strip()
    a = _AUTHOR_TAIL_RE.sub("", a)
    a = re.sub(r"\s+(?:just now|yesterday)$", "", a, flags=re.I)
    return a.strip()


def _is_meta_line(line: str) -> bool:
    """'Like · Reply · 2h · Edited' 这类纯操作/时间行。"""
    tokens = [t.strip().lower() for t in re.split(r"[·•]", line) if t.strip()]
    if not tokens:
        return True
    return all(tok in _NOISE_TOKENS or bool(_TIME_RE.match(tok)) for tok in tokens)


def _strip_ui_suffix(s: str) -> str:
    """innerText 会把行内按钮粘到正文尾巴：'… continues to work.LikeReplySend messageShareEdited' → 去掉尾巴。"""
    changed = True
    while changed and s:
        changed = False
        for tok in _SUFFIX_TOKENS:
            if s.endswith(tok):
                s = s[:-len(tok)].rstrip(" ·•\t")
                changed = True
                break
    return s.strip()


def clean_comment_text(text: str, author: str) -> str:
    """把评论卡片 innerText 里的作者名 / 日期 / 操作按钮 / 时间 / 点赞数 噪音去掉，返回正文。"""
    out = []
    low_author = author.lower()
    for raw in str(text or "").splitlines():
        ln = re.sub(r"\s+", " ", raw.replace("\u00a0", " ")).strip()
        if not ln:
            continue
        low = ln.lower()
        if low.startswith(low_author):
            ln = ln[len(author):].lstrip(" ·•").strip()
            if not ln:
                continue
            low = ln.lower()
        if low in _NOISE_TOKENS or _is_meta_line(ln):
            continue
        if low.startswith("view ") and ("repl" in low or "comment" in low):
            continue
        if low.startswith("reply to ") or low.startswith("write a comment"):
            continue
        if re.fullmatch(r"\d{1,4}", ln):  # 单独的点赞数/楼层号
            continue
        ln = _DATE_PREFIX_RE.sub("", ln).strip(" ·•")
        had_by_author = bool(re.match(r"^by author\b", ln, flags=re.I))
        ln = re.sub(r"^by author\s*", "", ln, flags=re.I).strip(" ·•")
        if had_by_author:  # 点赞数常粘在末尾：'by author  হুম 1'
            ln = re.sub(r"\s+\d{1,4}$", "", ln).strip()
        if not ln or ln.lower() in _NOISE_TOKENS or _is_meta_line(ln):
            continue
        # 折叠尾巴：'… See more' 保留省略号，' See more' 直接去掉
        ln = re.sub(r"\s*(?:…|\.\.\.)\s*see more$", "…", ln, flags=re.I)
        ln = re.sub(r"\s+see more$", "", ln, flags=re.I).strip()
        if not ln or ln.lower() in _NOISE_TOKENS:
            continue
        out.append(ln)
    body = " ".join(out).strip()
    body = _strip_ui_suffix(body)
    return body


def parse_facebook(raw: dict):
    """从 FB 抽取结果里解析评论 → [{"author","text"}]（按 作者+正文 去重）。"""
    comments, seen = [], set()
    for art in raw.get("articles") or []:
        label = str(art.get("label") or "").strip()
        m = LABEL_RE.match(label)
        if not m:
            continue
        author = clean_author(m.group(2))
        if not author:
            continue
        body = clean_comment_text(art.get("text") or "", author)
        if len(body) < 2:
            continue
        key = (author.lower(), body.lower())
        if key in seen:
            continue
        seen.add(key)
        comments.append({"author": author, "text": body})
    return comments


def parse_page(url: str, raw: dict) -> dict:
    plat = platform_of(url)
    wall = is_login_wall(raw)
    comments = [] if (wall or plat != "facebook") else parse_facebook(raw)
    return {"platform": plat, "login_wall": wall, "comments": comments}


# ---------------------------------------------------------------- 浏览器后端
class CloakBackend:
    """cloakbrowser 持久化 profile 后端（同步 Playwright API）。"""

    def __init__(self, profile, headless=True, wait_ms=4000, scrolls=4):
        self.profile = str(profile)
        self.headless = headless
        self.wait_ms = wait_ms
        self.scrolls = scrolls
        self._ctx = None

    def __enter__(self):
        try:
            import cloakbrowser  # noqa: F401
        except ImportError:
            cand = Path.home() / ".cloak-py"
            if (cand / "cloakbrowser").is_dir():
                sys.path.insert(0, str(cand))
                try:
                    import cloakbrowser  # noqa: F401
                except ImportError as exc:
                    raise RuntimeError("cloakbrowser 导入失败：" + str(exc)) from exc
            else:
                raise RuntimeError(
                    "没装 cloakbrowser（pip install cloakbrowser，或把包目录 ~/.cloak-py 放好），"
                    "或换一个装了 playwright + cloakbrowser 的解释器") from None
        self._ctx = cloakbrowser.launch_persistent_context(
            self.profile, headless=self.headless, locale="en-US")
        return self

    def __exit__(self, *exc):
        if self._ctx is not None:
            try:
                self._ctx.close()
            except Exception:  # noqa: BLE001
                pass
            self._ctx = None

    def open(self, url: str):
        page = self._ctx.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(self.wait_ms)
        for _ in range(int(self.scrolls)):
            page.mouse.wheel(0, 1400)
            page.wait_for_timeout(1200)
        return page


# ---------------------------------------------------------------- 采集主流程
def collect(targets, backend, shots_dir=None, fetched_at=None) -> dict:
    """逐条打开 target.url，抽评论 + 截图。返回可直接给 collect_social 的 payload。"""
    fetched_at = fetched_at or _now_iso()
    posts, replies, errors = [], [], []
    shots_dir = Path(shots_dir) if shots_dir is not None else None
    for t in targets:
        try:
            page = backend.open(t["url"])
        except Exception as exc:  # noqa: BLE001
            errors.append({"id": t["id"], "error": f"打开失败：{exc}"})
            continue
        try:
            try:
                page.evaluate(JS_EXPAND)
                page.wait_for_timeout(600)
            except Exception:  # noqa: BLE001
                pass
            raw = page.evaluate(JS_EXTRACT)
            parsed = parse_page(t["url"], raw)
            if parsed["login_wall"]:
                errors.append({"id": t["id"], "error": "疑似未登录（登录墙），换已登录的 --profile 再试"})
                continue
            shot_path = None
            if shots_dir is not None:
                shots_dir.mkdir(parents=True, exist_ok=True)
                shot_path = shots_dir / f"{t['id']}.png"
                try:
                    page.screenshot(path=str(shot_path))
                except Exception as exc:  # noqa: BLE001
                    errors.append({"id": t["id"], "error": f"截图失败：{exc}"})
                    shot_path = None
            posts.append({"id": t["id"], "link": t["url"]})
            day = run_state.parse_dt(fetched_at).strftime("%Y-%m-%d")
            for c in parsed["comments"]:
                rep = {"post": t["id"], "author": c["author"], "date": day, "text": c["text"],
                       "codes": "", "grade": "", "translation": ""}
                if shot_path is not None:
                    rep["shot"] = str(shot_path)
                replies.append(rep)
        except Exception as exc:  # noqa: BLE001
            errors.append({"id": t["id"], "error": f"抽取失败：{exc}"})
        finally:
            try:
                page.close()
            except Exception:  # noqa: BLE001
                pass
    return {"fetched_at": fetched_at, "source": "fetch_social.py",
            "posts": posts, "replies": replies, "errors": errors}


def _now_iso() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


# ---------------------------------------------------------------- CLI
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", required=True, help="run 目录（含 01-social-validation.md）")
    ap.add_argument("--profile", help="cloakbrowser 持久化 profile 目录（必填）")
    ap.add_argument("--out", help="输出 JSON（默认 <run>/evidence/social/collected-<时间>.json）")
    ap.add_argument("--post", action="append", help="只采指定帖子 ID（可多次，如 --post P-03）")
    ap.add_argument("--show", action="store_true", help="有头模式（默认无头）")
    ap.add_argument("--no-shots", action="store_true", help="不截图")
    ap.add_argument("--wait", type=int, default=4000, help="打开页面后等多久（毫秒，默认 4000）")
    ap.add_argument("--scrolls", type=int, default=4, help="下滚次数（默认 4）")
    ap.add_argument("--now", help="抓取时间 ISO（默认现在；带时区）")
    ap.add_argument("--json", action="store_true", help="把输出 JSON 打到 stdout")
    args = ap.parse_args(argv)

    run_dir = Path(args.run).expanduser().resolve()
    if not (run_dir / SOCIAL01).is_file():
        print(f"[x] 找不到 {run_dir / SOCIAL01}", file=sys.stderr)
        return 1
    try:
        targets = read_targets(run_dir, args.post)
    except (ValueError, FileNotFoundError) as exc:
        print(f"[x] {exc}", file=sys.stderr)
        return 1
    if not targets:
        print("[x] 01 §3 里没有可采的帖子链接（「链接」列全是 — / 未记录）：先把链接填上再采", file=sys.stderr)
        return 1
    if not args.profile:
        print("[x] 真实浏览器采集必须传 --profile <cloakbrowser profile 目录>（已登录社媒的那个）", file=sys.stderr)
        return 1
    try:
        fetched_at = args.now or _now_iso()
        dt = run_state.parse_dt(fetched_at)
    except Exception as exc:  # noqa: BLE001
        print(f"[x] --now 时间不合法（要带时区 ISO）：{exc}", file=sys.stderr)
        return 1

    ts = dt.strftime("%Y%m%d-%H%M%S")
    out_path = Path(args.out).expanduser() if args.out else run_dir / "evidence" / "social" / f"collected-{ts}.json"
    shots_dir = None if args.no_shots else run_dir / "evidence" / "social" / f"fetch-{ts}"

    try:
        backend = CloakBackend(args.profile, headless=not args.show, wait_ms=args.wait, scrolls=args.scrolls)
        with backend:
            result = collect(targets, backend, shots_dir=shots_dir, fetched_at=fetched_at)
    except RuntimeError as exc:
        print(f"[x] {exc}", file=sys.stderr)
        return 3
    except Exception as exc:  # noqa: BLE001
        print(f"[x] 浏览器启动失败：{exc}", file=sys.stderr)
        return 2

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"== fetch_social · {run_dir.name} ==")
        print(f"目标 {len(targets)} 条链接 · {'有头' if args.show else '无头'} · 采到 {len(result['posts'])} 条 · "
              f"新评论 {len(result['replies'])} 条 · 失败 {len(result['errors'])} 条")
        by_post = {}
        for r in result["replies"]:
            by_post.setdefault(r["post"], []).append(r)
        for p in result["posts"]:
            n = len(by_post.get(p["id"], []))
            has_shot = shots_dir is not None and (shots_dir / f"{p['id']}.png").is_file()
            print(f"  - {p['id']}：{n} 条评论" + ("（有截图）" if has_shot else ""))
        for e in result["errors"]:
            print(f"  [x] {e['id']}：{e['error']}")
        print(f"输出：{out_path}")
        if result["replies"]:
            print("下一步：对照截图给 replies 的 codes / grade / translation 填上（P/A/$/N/Q/X），再跑：")
        else:
            print("下一步：把输出喂给 collect_social 回填（无新评论也会回填链接）：")
        print(f"  python3 scripts/collect_social.py --run {run_dir} --input {out_path} --write")
    return 0 if result["posts"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
