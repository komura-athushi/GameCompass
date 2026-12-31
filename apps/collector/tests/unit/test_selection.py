from datetime import datetime
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from collector.collection_period import JST
from collector.selection import select_posts
from collector.usage import Usage
from collector.x_posts import Post


class TestSelection(TestCase):
    def test_empty_input_skips_openai(self) -> None:
        with patch("collector.selection.OpenAI") as client:
            self.assertEqual(select_posts([], Usage()), [])
            client.assert_not_called()

    def test_validate_representatives_and_record_usage(self) -> None:
        posts = [
            Post("123", datetime(2026, 12, 30, tzinfo=JST), "メンテナンス延長"),
            Post("122", datetime(2026, 12, 29, tzinfo=JST), "メンテナンス予告"),
        ]
        usage = Usage()
        with patch("collector.selection.OpenAI") as client:
            parse = client.return_value.__enter__.return_value.responses.parse
            parse.return_value.status = "completed"
            parse.return_value.usage = SimpleNamespace(
                input_tokens=800,
                input_tokens_details=SimpleNamespace(cached_tokens=10, cache_write_tokens=20),
                output_tokens=50,
            )
            item = SimpleNamespace(number=1, title="メンテナンス延長")
            parse.return_value.output_parsed.notices = [
                item,
                item,
                SimpleNamespace(number=2, title=item.title),
            ]
            self.assertEqual(select_posts(posts, usage), [(posts[0], item.title)])
            self.assertEqual(usage, Usage(0, 800, 10, 20, 50))
            self.assertNotIn("reasoning", parse.call_args.kwargs)
            self.assertNotIn("temperature", parse.call_args.kwargs)
            parse.return_value.output_parsed.notices = [SimpleNamespace(number=0)]
            with self.assertRaises(ValueError):
                select_posts(posts, usage)
            parse.return_value.output_parsed = None
            with self.assertRaises(ValueError):
                select_posts(posts, usage)
