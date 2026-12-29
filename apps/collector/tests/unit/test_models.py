"""Firestore や外部 API に接続せずに収集データの整合性を検証する。"""

import pytest
from pydantic import ValidationError

from collector.models import (
    CollectionRun,
    CollectionSource,
    CollectionStatus,
    Game,
    Notice,
    SourceType,
)

WEBSITE = {"type": "WEBSITE", "url": "https://nikke-jp.com/"}
GAME = {
    "game_id": "nikke",
    "name": "勝利の女神：NIKKE",
    "display_name": "NIKKE",
    "enabled": True,
    "sources": [WEBSITE, {"type": "X", "url": "https://x.com/NIKKE_japan"}],
}
START = "2026-12-29T05:00:00+09:00"
END = "2026-12-29T05:01:00+09:00"
NOTICE = {
    "notice_id": "notice-1",
    "game_id": "nikke",
    "collection_run_id": "run-1",
    "title": "メンテナンスのお知らせ",
    "published_date": "2026/12/28",
    "source_url": "https://nikke-jp.com/news/1",
    "collected_at": END,
}
RUN = {
    "run_id": "run-1",
    "game_id": "nikke",
    "target_start_at": "2026-12-26T00:00:00+09:00",
    "target_end_at": START,
    "started_at": START,
    "status": "RUNNING",
}


def test_game_keeps_display_name_and_multiple_sources() -> None:
    game = Game.model_validate(GAME)

    assert game.name == "勝利の女神：NIKKE"
    assert game.display_name == "NIKKE"
    assert [source.type for source in game.sources] == [SourceType.WEBSITE, SourceType.X]


@pytest.mark.parametrize("field, value", [("type", "BLOG"), ("url", "http://example.com/")])
def test_invalid_source(field: str, value: str) -> None:
    with pytest.raises(ValidationError) as exc:
        CollectionSource.model_validate({**WEBSITE, field: value})
    assert exc.value.errors()[0]["loc"] == (field,)


@pytest.mark.parametrize("field, value", [("name", ""), ("display_name", "  "), ("sources", [])])
def test_invalid_game(field: str, value: object) -> None:
    with pytest.raises(ValidationError) as exc:
        Game.model_validate({**GAME, field: value})
    assert exc.value.errors()[0]["loc"] == (field,)


@pytest.mark.parametrize("game_id", ["", " ", ".", "..", "a/b", "__id__", "あ" * 501])
def test_invalid_document_id(game_id: str) -> None:
    with pytest.raises(ValidationError) as exc:
        Game.model_validate({**GAME, "game_id": game_id})
    assert exc.value.errors()[0]["loc"] == ("game_id",)


def test_document_id_accepts_exactly_1500_utf8_bytes() -> None:
    game_id = "あ" * 500
    assert Game.model_validate({**GAME, "game_id": game_id}).game_id == game_id


def test_unknown_publication_time_stays_unknown() -> None:
    notice = Notice.model_validate(NOTICE)
    assert notice.published_time is None


@pytest.mark.parametrize("published_time", ["00:00:00", "23:59:59"])
def test_notice_preserves_leap_day_and_time(published_time: str) -> None:
    notice = Notice.model_validate(
        {**NOTICE, "published_date": "2024/02/29", "published_time": published_time}
    )
    assert notice.published_date == "2024/02/29"
    assert notice.published_time == published_time


@pytest.mark.parametrize(
    "field, value",
    [
        ("title", "  "),
        ("collection_run_id", ""),
        ("source_url", "http://example.com/news"),
        ("published_date", "2026/02/29"),
        ("published_date", "2026/11/2"),
        ("published_date", "2026-11-02"),
        ("published_time", "24:00:00"),
        ("published_time", "23:60:00"),
        ("published_time", "23:59:60"),
        ("published_time", "9:30:00"),
        ("collected_at", "2026-12-29T05:01:00"),
    ],
)
def test_invalid_notice(field: str, value: str) -> None:
    with pytest.raises(ValidationError) as exc:
        Notice.model_validate({**NOTICE, field: value})
    assert exc.value.errors()[0]["loc"] == (field,)


def test_running_has_no_result() -> None:
    run = CollectionRun.model_validate(RUN)
    assert run.status is CollectionStatus.RUNNING
    assert run.finished_at is None
    assert run.error_message is None


def test_success_can_finish_at_start_time() -> None:
    run = CollectionRun.model_validate({**RUN, "status": "SUCCEEDED", "finished_at": START})
    assert run.status is CollectionStatus.SUCCEEDED
    assert run.finished_at == run.started_at


def test_failure_records_error() -> None:
    run = CollectionRun.model_validate(
        {**RUN, "status": "FAILED", "finished_at": END, "error_message": "本文取得失敗"}
    )
    assert run.status is CollectionStatus.FAILED
    assert run.error_message == "本文取得失敗"


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({"target_start_at": START}, id="empty-period"),
        pytest.param({"target_start_at": END}, id="reversed-period"),
        pytest.param({"started_at": "2026-12-29T05:00:00"}, id="missing-timezone"),
        pytest.param({"status": "UNKNOWN"}, id="unknown-status"),
        pytest.param({"finished_at": END}, id="running-with-end"),
        pytest.param({"error_message": "error"}, id="running-with-error"),
        pytest.param({"status": "SUCCEEDED"}, id="success-without-end"),
        pytest.param(
            {"status": "SUCCEEDED", "finished_at": "2026-12-28T19:59:59Z"},
            id="finished-before-start",
        ),
        pytest.param(
            {"status": "SUCCEEDED", "finished_at": END, "error_message": "error"},
            id="success-with-error",
        ),
        pytest.param({"status": "FAILED", "error_message": "error"}, id="failure-without-end"),
        pytest.param({"status": "FAILED", "finished_at": END}, id="failure-without-error"),
        pytest.param(
            {"status": "FAILED", "finished_at": END, "error_message": "   "},
            id="failure-with-blank-error",
        ),
    ],
)
def test_invalid_run(changes: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        CollectionRun.model_validate({**RUN, **changes})
