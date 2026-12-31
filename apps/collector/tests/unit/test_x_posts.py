from datetime import UTC, datetime, timedelta
from unittest import TestCase

import httpx

from collector.usage import Usage
from collector.x_posts import fetch_posts


class TestXPosts(TestCase):
    def test_pages_keep_original_timestamp_and_long_text(self) -> None:
        row = {
            "id": "123",
            "created_at": "2026-12-30T15:00:00Z",
            "text": "短縮",
            "note_tweet": {"text": "メンテナンスのお知らせ"},
        }

        def respond(request: httpx.Request) -> httpx.Response:
            params = request.url.params
            self.assertEqual(params["query"], "from:Blue_ArchiveJP -is:retweet -is:reply")
            self.assertIn("start_time", params)
            if "next_token" not in params:
                meta = {"next_token": "next", "result_count": 1}
                return httpx.Response(200, json={"data": [row], "meta": meta})
            self.assertEqual(params["next_token"], "next")
            return httpx.Response(200, json={"data": [row], "meta": {"result_count": 1}})

        usage = Usage()
        with httpx.Client(transport=httpx.MockTransport(respond)) as client:
            start = datetime.now(UTC) - timedelta(days=3)
            posts = fetch_posts(client, "Blue_ArchiveJP", start, usage)
        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0].published.isoformat(), "2026-12-31T00:00:00+09:00")
        self.assertEqual(posts[0].text, "メンテナンスのお知らせ")
        self.assertEqual(usage.posts_read, 2)

    def test_empty_week(self) -> None:
        def respond(request: httpx.Request) -> httpx.Response:
            self.assertNotIn("start_time", request.url.params)
            return httpx.Response(200, json={"meta": {"result_count": 0}})

        with httpx.Client(transport=httpx.MockTransport(respond)) as client:
            start = datetime.now(UTC) - timedelta(days=7)
            self.assertEqual(fetch_posts(client, "trickcal_jp", start, Usage()), [])

    def test_reject_partial_results_and_repeated_cursor(self) -> None:
        for page in [
            {"errors": [{"title": "partial"}]},
            {"meta": {"result_count": 1}},
            {"meta": {"result_count": 0, "next_token": "same"}},
        ]:
            response = httpx.Response(200, json=page)
            transport = httpx.MockTransport(lambda request, result=response: result)
            with httpx.Client(transport=transport) as client, self.assertRaises(ValueError):
                fetch_posts(client, "NIKKE_japan", datetime.now(UTC) - timedelta(days=3), Usage())

    def test_standard_rates_with_cache_reads_and_writes(self) -> None:
        usage = Usage(
            posts_read=10,
            input_tokens=1000,
            cached_tokens=300,
            cache_write_tokens=200,
            output_tokens=100,
        )
        self.assertEqual(usage.costs()["estimated_usd"], 0.050128)
