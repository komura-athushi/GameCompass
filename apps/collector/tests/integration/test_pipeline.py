"""外部APIだけを差し替え、保存から次回の重複判定までを検証する。"""

import json
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

from google.cloud.firestore_v1 import Client

from collector.collection_period import JST
from collector.pipeline import collect
from collector.repositories.collection_repository import CollectionRepository
from collector.x_posts import Post


def test_save_then_repeat(firestore_client: Client) -> None:
    now = datetime.now(JST) - timedelta(hours=1)
    original = Post("101", now, "メンテナンス実施予定")
    repost = Post("102", now, "メンテナンスの再告知")
    repo = CollectionRepository(firestore_client)
    with (
        patch.dict("os.environ", {"X_BEARER_TOKEN": "dummy"}),
        patch("collector.pipeline.fetch_posts") as fetch,
        patch("collector.selection.OpenAI") as ai,
    ):
        parse = ai.return_value.__enter__.return_value.responses.parse
        parse.return_value.status = "completed"
        parse.return_value.usage = SimpleNamespace(
            input_tokens=500,
            input_tokens_details=SimpleNamespace(cached_tokens=0, cache_write_tokens=0),
            output_tokens=50,
        )
        parse.return_value.output_parsed.notices = [SimpleNamespace(number=1, title=original.text)]
        fetch.return_value = [original]
        assert collect("nikke", 4, firestore_client)
        first = repo.get_latest_successful_run("nikke")
        assert first is not None
        saved = repo.list_run_notices(first)
        assert len(saved) == 1
        assert str(saved[0].source_url) == "https://x.com/NIKKE_japan/status/101"

        # 原投稿は機械的に除外。別URLの再告知だけがAIの候補になる。
        fetch.return_value = [original, repost]
        parse.return_value.output_parsed.notices = []
        assert collect("nikke", 4, firestore_client)
        payload = json.loads(parse.call_args.kwargs["input"])
        assert [n["title"] for n in payload["previous"]] == [original.text]
        assert [p["text"] for p in payload["candidates"]] == [repost.text]

        fetch.return_value = [original]
        assert collect("nikke", None, firestore_client)
        assert parse.call_count == 2
        assert repo.list_run_notices(first) == saved
        assert len(list(firestore_client.collection("notices").stream())) == 1
        runs = list(firestore_client.collection("games/nikke/collection_runs").stream())
        assert len(runs) == 3
        assert all(run.get("status") == "SUCCEEDED" for run in runs)


def test_failure_and_disabled_game(firestore_client: Client) -> None:
    with (
        patch.dict("os.environ", {"X_BEARER_TOKEN": "dummy"}),
        patch("collector.pipeline.fetch_posts", side_effect=RuntimeError("secret")) as fetch,
    ):
        assert not collect("nikke", 4, firestore_client)
        game = firestore_client.document("games/nikke")
        (run,) = game.collection("collection_runs").stream()
        assert run.get("status") == "FAILED"
        assert run.get("error_message") == "x: RuntimeError"
        game.update({"enabled": False})
        assert collect("nikke", 4, firestore_client)
        assert fetch.call_count == 1
        assert not game.get().get("enabled")
