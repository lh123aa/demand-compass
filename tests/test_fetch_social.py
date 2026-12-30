#!/usr/bin/env python3
"""tests/test_fetch_social.py — fetch_social.py：链接解析 / FB 评论抽取 / 登录墙 / 采集流程 / 与 collect_social 串起来。"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import collect_social  # noqa: E402
import fetch_social  # noqa: E402
import run_state  # noqa: E402

DOC01 = """# 01 · 社媒实证 — t

## 3. 发帖记录

| ID | 平台/社区 | 类型 | 发布时间 | 状态（截至 15:45） | 赞 | 评论 | 链接 |
|---|---|---|---|---|---|---|---|
| P-01 | FB · Top Gout Remedies | 提问 | ~11:10 | 已上线 | 1 | 0 | **未记录**（当时没存） |
| P-03 | FB · Got GOUT Support Group | 提问 | ~11:20 | 已上线 | 0 | 1 | facebook.com/groups/gotgout/posts/4727090980913195/ |
| P-04 | FB | 提问 | ~11:15 | 待审 | — | — | — |

## 4. 回复证据（原文 + 中文）

| ID | 帖子 | 回复人 | 日期 | 原文（verbatim） | 中文翻译 | 代码（P/A/$/N/Q/X） | 证据等级 |
|---|---|---|---|---|---|---|---|
| R-01 | P-03 | Michael Pasteur | 2026-12-30 15:20 | I stripped my diet right back. | 我把饮食收得很紧。 | **A** | 中 |

## 5. 信号汇总
"""

P03_URL = "https://www.facebook.com/groups/gotgout/posts/4727090980913195/"


def fb_raw(comments, title="Got GOUT Support Group | Facebook"):
    """comments: [(author, text, 'Comment'|'Reply')] → 模拟 JS_EXTRACT 的结果。"""
    articles = [{"label": "", "text": "Our post text\n12 comments"}]
    for author, text, kind in comments:
        articles.append({"label": f"{kind} by {author}", "text": f"{author}\n{text}"})
    return {"url": P03_URL, "title": title, "articles": articles, "body": "some body text"}


class FakePage:
    def __init__(self, payload=None, fail_shot=False):
        self.payload = payload or {}
        self.fail_shot = fail_shot
        self.closed = False
        self.moves = 0

    def evaluate(self, js):
        return self.payload

    def wait_for_timeout(self, ms):
        pass

    def screenshot(self, path=None, **kw):
        if self.fail_shot:
            raise RuntimeError("shot boom")
        Path(path).write_bytes(b"\x89PNG fake")

    def close(self):
        self.closed = True


class FakeBackend:
    def __init__(self, pages):
        self.pages = pages
        self.opened = []

    def open(self, url):
        self.opened.append(url)
        item = self.pages[url]
        if isinstance(item, Exception):
            raise item
        return item


class UrlAndTargetsTest(unittest.TestCase):
    def test_normalize_url(self):
        self.assertEqual(fetch_social.normalize_url("facebook.com/groups/a/posts/1/"),
                         "https://www.facebook.com/groups/a/posts/1/")
        self.assertEqual(fetch_social.normalize_url("https://m.facebook.com/groups/a/posts/1/"),
                         "https://www.facebook.com/groups/a/posts/1/")
        self.assertEqual(fetch_social.normalize_url("https://www.reddit.com/r/gout/comments/x/"),
                         "https://www.reddit.com/r/gout/comments/x/")

    def test_extract_url(self):
        self.assertIsNone(fetch_social.extract_url("**未记录**（当时没存）"))
        self.assertIsNone(fetch_social.extract_url("—"))
        self.assertIsNone(fetch_social.extract_url(""))
        self.assertEqual(fetch_social.extract_url("facebook.com/groups/gotgout/posts/4727090980913195/"), P03_URL)
        self.assertEqual(fetch_social.extract_url("链接：https://www.reddit.com/r/x/comments/1/），见上"), "https://www.reddit.com/r/x/comments/1/")

    def test_read_targets_skips_placeholder_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "01-social-validation.md").write_text(DOC01, encoding="utf-8")
            targets = fetch_social.read_targets(d)
            self.assertEqual(targets, [{"id": "P-03", "url": P03_URL}])
            self.assertEqual(fetch_social.read_targets(d, only=["P-03"]), targets)
            with self.assertRaises(ValueError):
                fetch_social.read_targets(d, only=["P-01"])
            with self.assertRaises(ValueError):
                fetch_social.read_targets(d, only=["P-99"])


class ParseTest(unittest.TestCase):
    def test_clean_comment_text_strips_noise(self):
        raw = "Jane Doe\nI track attacks in a notes app and it's a mess\nLike\nReply\n2h"
        self.assertEqual(fetch_social.clean_comment_text(raw, "Jane Doe"),
                         "I track attacks in a notes app and it's a mess")
        raw2 = "John Smith\nSame here\nLike · Reply · 1h · Edited"
        self.assertEqual(fetch_social.clean_comment_text(raw2, "John Smith"), "Same here")
        raw3 = "Ann\nI tried everything for 3 years… See more\nLike · Reply · 3h"
        self.assertEqual(fetch_social.clean_comment_text(raw3, "Ann"), "I tried everything for 3 years…")
        raw4 = "Ann\nSee more\nLike · Reply"
        self.assertEqual(fetch_social.clean_comment_text(raw4, "Ann"), "")

    def test_parse_facebook_extracts_and_dedupes(self):
        raw = fb_raw([
            ("Jane Doe", "I track attacks in a notes app and it is a mess", "Comment"),
            ("Jane Doe", "I track attacks in a notes app and it is a mess", "Comment"),  # 重复
            ("John Smith", "Same here, following", "Reply"),
            ("Spam Bot", "See more", "Comment"),  # 只剩噪音 → 丢
        ])
        got = fetch_social.parse_facebook(raw)
        self.assertEqual([c["author"] for c in got], ["Jane Doe", "John Smith"])
        self.assertEqual(got[0]["text"], "I track attacks in a notes app and it is a mess")
        self.assertEqual(got[1]["text"], "Same here, following")

    def test_parse_page_generic_and_login_wall(self):
        raw = fb_raw([("Jane Doe", "I have gout", "Comment")])
        self.assertEqual(fetch_social.parse_page("https://www.reddit.com/r/gout/comments/1/", raw)["comments"], [])
        wall = fb_raw([("Jane Doe", "I have gout", "Comment")], title="Log in to Facebook")
        parsed = fetch_social.parse_page(P03_URL, wall)
        self.assertTrue(parsed["login_wall"])
        self.assertEqual(parsed["comments"], [])


class RealFbDomTest(unittest.TestCase):
    """真实 FB 帖子弹层（dialog）抓到的 DOM 样例：P-03 实录（2026-12-30）。"""

    def test_clean_author_strips_time_and_reply_target(self):
        self.assertEqual(fetch_social.clean_author("Michael Pasteur 2 hours ago"), "Michael Pasteur")
        self.assertEqual(fetch_social.clean_author("Md Jakir Khan to Jane Doe's comment a week ago"), "Md Jakir Khan")
        self.assertEqual(fetch_social.clean_author("Jane Doe"), "Jane Doe")
        self.assertEqual(fetch_social.clean_author("Jane Doe 2h"), "Jane Doe")

    def test_dialog_lines_real_layout(self):
        raw = ("Michael Pasteur\n \n·\nWednesday, December 30, 2026 at 12:00\u202fPM\n2h\n"
               "I stripped my diet right back. Got bloods done.\nReply\nSend message\nShare\nEdited")
        self.assertEqual(fetch_social.clean_comment_text(raw, "Michael Pasteur"),
                         "I stripped my diet right back. Got bloods done.")

    def test_glued_innertext_variant(self):
        raw = ("Michael Pasteur · Wednesday, December 30, 2026 at 1:00 AM2hI stripped my diet right back."
               "LikeReplySend messageShareEdited")
        self.assertEqual(fetch_social.clean_comment_text(raw, "Michael Pasteur"),
                         "I stripped my diet right back.")

    def test_by_author_and_like_count(self):
        raw = "Ann\nTuesday, December 22, 2026 at 7:21 AM by author হুম 1"
        self.assertEqual(fetch_social.clean_comment_text(raw, "Ann"), "হুম")

    def test_dialog_payload_parses_one_comment(self):
        raw = {
            "url": P03_URL, "title": "Jihad Hosen's Post | Facebook", "scope": "dialog",
            "body": "Jihad Hosen's Post ...",
            "articles": [{
                "label": "Comment by Michael Pasteur 2 hours ago",
                "text": "Michael Pasteur\n \n·\nWednesday, December 30, 2026 at 12:00\u202fPM\n2h\n"
                        "I stripped my diet right back. Got bloods done.\nReply\nSend message\nShare\nEdited",
            }],
        }
        got = fetch_social.parse_page(P03_URL, raw)
        self.assertEqual(got["comments"], [{"author": "Michael Pasteur",
                                            "text": "I stripped my diet right back. Got bloods done."}])


class CollectFlowTest(unittest.TestCase):
    def test_collect_extracts_comments_and_records_errors(self):
        pages = {
            P03_URL: FakePage(fb_raw([
                ("Jane Doe", "I track attacks in a notes app and it's a mess, would pay $5", "Comment"),
                ("John Smith", "Same here", "Reply"),
            ])),
            "https://www.facebook.com/groups/x/posts/2/": RuntimeError("timeout"),
        }
        backend = FakeBackend(pages)
        targets = [
            {"id": "P-03", "url": P03_URL},
            {"id": "P-04", "url": "https://www.facebook.com/groups/x/posts/2/"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            shots = Path(tmp) / "shots"
            res = fetch_social.collect(targets, backend, shots_dir=shots, fetched_at="2026-12-30T23:15:00+03:00")
            self.assertEqual(res["fetched_at"], "2026-12-30T23:15:00+03:00")
            self.assertEqual(res["posts"], [{"id": "P-03", "link": P03_URL}])
            self.assertEqual(len(res["replies"]), 2)
            r0 = res["replies"][0]
            self.assertEqual((r0["post"], r0["author"], r0["codes"], r0["grade"]), ("P-03", "Jane Doe", "", ""))
            self.assertTrue(r0["shot"].endswith("P-03.png"))
            self.assertTrue((shots / "P-03.png").is_file())
            self.assertEqual(len(res["errors"]), 1)
            self.assertEqual(res["errors"][0]["id"], "P-04")
            self.assertIn("timeout", res["errors"][0]["error"])

    def test_login_wall_skips_post(self):
        wall_page = FakePage(fb_raw([("Jane Doe", "hi there", "Comment")], title="Log in to Facebook"))
        res = fetch_social.collect([{"id": "P-03", "url": P03_URL}], FakeBackend({P03_URL: wall_page}),
                                   shots_dir=None, fetched_at="2026-12-30T23:15:00+03:00")
        self.assertEqual(res["posts"], [])
        self.assertEqual(res["replies"], [])
        self.assertIn("未登录", res["errors"][0]["error"])

    def test_chain_fetch_to_collect_backfill(self):
        """fetch 的产出 JSON 能被 collect_social 直接吃进去回填 01。"""
        pages = {P03_URL: FakePage(fb_raw([
            ("Jane Doe", "I track attacks in a notes app and it's a mess, would pay $5", "Comment"),
        ]))}
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / "t"
            d.mkdir()
            (d / "01-social-validation.md").write_text(DOC01, encoding="utf-8")
            st = run_state.new_state("t", "2026-12-30")
            st["stage"] = "S1"
            st["observation"] = {"started_at": "2026-12-30T11:15:00+03:00", "hours": 24,
                                 "window_end": "2026-12-31T11:15:00+03:00"}
            run_state.save(d, st)
            res = fetch_social.collect([{"id": "P-03", "url": P03_URL}], FakeBackend(pages),
                                       shots_dir=Path(tmp) / "shots", fetched_at="2026-12-30T23:15:00+03:00")
            out = Path(tmp) / "collected.json"
            out.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
            payload = collect_social.load_input(out)  # 校验通过
            self.assertEqual(payload["fetched_at"], "2026-12-30T23:15:00+03:00")
            summ = collect_social.apply_collect(d, payload)
            self.assertEqual([r["author"] for r in summ["replies_added"]], ["Jane Doe"])
            self.assertEqual(len(summ["shots"]), 1)
            text = (d / "01-social-validation.md").read_text(encoding="utf-8")
            self.assertIn("| R-02 | P-03 | Jane Doe | 2026-12-30 |", text)
            self.assertIn(P03_URL, text)


class MainCliTest(unittest.TestCase):
    def test_main_requires_profile_and_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / "t"
            d.mkdir()
            (d / "01-social-validation.md").write_text(DOC01, encoding="utf-8")
            buf = io.StringIO()
            with contextlib.redirect_stderr(buf):
                code = fetch_social.main(["--run", str(d)])
            self.assertEqual(code, 1)
            self.assertIn("--profile", buf.getvalue())
            with contextlib.redirect_stderr(buf):
                code = fetch_social.main(["--run", str(d), "--profile", "p", "--post", "P-01"])
            self.assertEqual(code, 1)

    def test_main_with_fake_backend_writes_out(self):
        class FakeCM(FakeBackend):
            def __init__(self, profile, headless=True, wait_ms=4000, scrolls=4):
                super().__init__({P03_URL: FakePage(fb_raw([("Jane Doe", "I have gout too", "Comment")]))})
                self.profile = profile

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                pass

        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / "t"
            d.mkdir()
            (d / "01-social-validation.md").write_text(DOC01, encoding="utf-8")
            out = Path(tmp) / "out.json"
            buf = io.StringIO()
            with mock.patch.object(fetch_social, "CloakBackend", FakeCM), contextlib.redirect_stdout(buf):
                code = fetch_social.main(["--run", str(d), "--profile", "p", "--out", str(out),
                                          "--now", "2026-12-30T23:15:00+03:00"])
            self.assertEqual(code, 0)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(len(data["replies"]), 1)
            self.assertIn("collect_social.py", buf.getvalue())
            self.assertTrue((d / "evidence" / "social").is_dir())

    def test_main_all_failed_returns_2(self):
        class FailCM(FakeBackend):
            def __init__(self, profile, headless=True, wait_ms=4000, scrolls=4):
                super().__init__({P03_URL: RuntimeError("boom")})

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                pass

        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / "t"
            d.mkdir()
            (d / "01-social-validation.md").write_text(DOC01, encoding="utf-8")
            buf = io.StringIO()
            with mock.patch.object(fetch_social, "CloakBackend", FailCM), contextlib.redirect_stdout(buf):
                code = fetch_social.main(["--run", str(d), "--profile", "p", "--now", "2026-12-30T23:15:00+03:00"])
            self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
