"""Runs douyin_user_videos.py against a local mock of the okdata API. No network, no real key, no cost."""
from __future__ import annotations

import csv
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
os.environ["NO_PROXY"] = "*"

import douyin_user_videos as tool  # noqa: E402
from mock_okdata import TEST_KEY, MockOkdata, error, ok  # noqa: E402

SEC = "MS4wLjABAAAA" + "a" * 32
OTHER = "MS4wLjABAAAA" + "b" * 32


def video(i: int, day: str) -> dict:
    return {"id": f"74000000000000000{i:02d}", "url": f"https://www.douyin.com/video/74000000000000000{i:02d}", "type": "video",
            "title": None, "text": f"+新品 {i} #咖啡", "published_at": f"{day}T02:00:00Z", "hashtags": ["咖啡", "新品"],
            "author": {"id": SEC, "name": "某品牌"}, "metrics": {"views": None, "likes": 100 + i, "comments": i, "shares": 2, "favorites": 3}}


class DouyinUserVideosTest(unittest.TestCase):
    def setUp(self) -> None:
        pages = {None: ok("v", items=[video(1, "2026-12-15"), video(2, "2026-12-10")], next_cursor="p2"),
                 "p2": ok("v", items=[video(2, "2026-12-10"), video(3, "2026-11-20")], next_cursor="p3"),
                 "p3": ok("v", items=[video(4, "2026-11-01")])}
        self.api = MockOkdata({
            "/v1/douyin/list/user_videos": lambda q: (404, error("not_found", charged=True, amount="0.0025"))
            if q["id"] == OTHER else (200, pages[q.get("cursor")]),
            "/v1/douyin/get/user": lambda q: (200, ok("u", item={"id": SEC, "name": "某品牌"})),
            "/v1/douyin/search/users": lambda q: (200, ok("s", items=[
                {"id": OTHER, "name": "某品牌粉丝团", "followers": 999999, "posts": 1},
                {"id": SEC, "name": "某品牌", "followers": 5000, "posts": 300}])),
        }, prices={"douyin.list.user_videos": "0.0025", "douyin.get.user": "0.0025", "douyin.search.users": "0.0025"})
        tool.API = self.api.url
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.api.close()
        self.tmp.cleanup()

    def run_tool(self, *argv: str, key: str = TEST_KEY) -> tuple:
        os.environ["OKDATA_API_KEY"] = key
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            code = tool.main([*argv, "--out", str(self.out)])
        return code, err.getvalue()

    def rows(self) -> list:
        with open(self.out / f"{SEC}.csv", encoding="utf-8-sig") as f:
            return list(csv.DictReader(f))

    def test_profile_link_pages_dedupe_and_columns(self) -> None:
        code, log = self.run_tool(f"https://www.douyin.com/user/{SEC}?from_tab_name=main", "--pages", "2")
        self.assertEqual(code, 0, log)
        rows = self.rows()
        self.assertEqual([r["video_id"][-2:] for r in rows], ["01", "02", "03"])  # video 2 came twice
        self.assertEqual(rows[0]["published_at_beijing"], "2026-12-15 10:00:00")
        self.assertEqual(rows[0]["text"], "'+新品 1 #咖啡")
        self.assertEqual(rows[0]["hashtags"], "咖啡 新品")
        self.assertEqual(rows[0]["likes"], "101")
        self.assertEqual(rows[0]["views"], "")
        self.assertEqual(len({r["headers"]["idempotency-key"] for r in self.api.paid()}), 2)
        self.assertEqual({r["query"]["sort"] for r in self.api.paid()}, {"latest"})

    def test_since_stops_at_older_videos(self) -> None:
        code, log = self.run_tool(SEC, "--all", "--since", "2026-12-01")
        self.assertEqual(code, 0, log)
        self.assertEqual([r["video_id"][-2:] for r in self.rows()], ["01", "02"])
        self.assertEqual(len(self.api.paid()), 2)  # page 2 held nothing new from December: no page 3

    def test_share_text_is_resolved_once(self) -> None:
        code, log = self.run_tool("长按复制此条消息，打开抖音搜索，查看TA的更多作品。 https://v.douyin.com/AbC123x/", "--pages", "1")
        self.assertEqual(code, 0, log)
        self.assertEqual(self.api.paid()[0]["path"], "/v1/douyin/get/user")
        self.assertEqual(self.api.paid()[0]["query"]["url"], "https://v.douyin.com/AbC123x/")

    def test_name_prefers_the_exact_match_and_pick_overrides(self) -> None:
        code, log = self.run_tool("--name", "某品牌", "--pages", "1")
        self.assertEqual(code, 0, log)
        self.assertEqual(self.api.paid()[1]["query"]["id"], SEC)
        code, log = self.run_tool("--name", "某品牌", "--pick", "1", "--pages", "1")
        self.assertIn("跳过：not_found", log)  # the first result is the other account, which the mock does not know

    def test_no_key_dry_run_and_budget(self) -> None:
        code, log = self.run_tool(SEC, key="")
        self.assertEqual(code, 2)
        self.assertIn("新 key 自带 $0.20 试用额度", log)
        self.assertIn("src=gh-douyin-user-videos-export", log)
        code, log = self.run_tool(SEC, "--name", "某品牌", "--pages", "4", "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("最多 $0.0225", log)  # 2 accounts x 4 pages + 1 search
        self.assertEqual(self.run_tool(SEC, "--pages", "1000")[0], 3)
        self.assertEqual(self.api.paid(), [])

    def test_dry_run_over_budget_says_so(self) -> None:
        code, log = self.run_tool(SEC, "--pages", "20", "--dry-run", "--budget", "0.01")
        self.assertEqual(code, 3, log)
        self.assertIn("超过了 --budget $0.01", log)
        code, log = self.run_tool(SEC, "--pages", "20", "--budget", "0.01", key="")
        self.assertEqual(code, 2, log)
        self.assertIn("超过了 --budget $0.01", log)
        self.assertEqual(self.api.paid(), [])

if __name__ == "__main__":
    unittest.main()
