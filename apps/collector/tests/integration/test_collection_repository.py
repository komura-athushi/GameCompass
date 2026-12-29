"""収集履歴とお知らせの整合性を Firestore Emulator で検証する。"""

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
from google.api_core.exceptions import AlreadyExists
from google.cloud.firestore_v1 import Client, Transaction

from collector.models import CollectionRun, CollectionStatus, Notice
from collector.repositories.collection_repository import CollectionRepository

START = datetime(2026, 12, 29, tzinfo=UTC)
END = START + timedelta(minutes=1)


def _run(
    run_id: str = "run-1", game_id: str = "nikke", target_end: datetime = START
) -> CollectionRun:
    return CollectionRun(
        run_id=run_id,
        game_id=game_id,
        target_start_at=target_end - timedelta(days=3),
        target_end_at=target_end,
        started_at=START,
        status=CollectionStatus.RUNNING,
    )


def _notice(notice_id: str = "a", run_id: str = "run-1", game_id: str = "nikke") -> Notice:
    return Notice.model_validate(
        {
            "notice_id": notice_id,
            "game_id": game_id,
            "collection_run_id": run_id,
            "title": "メンテナンスのお知らせ",
            "published_date": "2026/12/28",
            "source_url": f"https://nikke-jp.com/news/{notice_id}",
            "collected_at": START,
        }
    )


@pytest.fixture
def repo(firestore_client: Client) -> CollectionRepository:
    firestore_client.document("games/nikke").create({"enabled": True})
    return CollectionRepository(firestore_client)


def test_create_run_does_not_overwrite(
    repo: CollectionRepository, firestore_client: Client
) -> None:
    run = _run()
    repo.create_run(run)
    with pytest.raises(AlreadyExists):
        repo.create_run(_run(target_end=START - timedelta(days=1)))

    snapshot = firestore_client.document("games/nikke/collection_runs/run-1").get()
    assert CollectionRun.model_validate(snapshot.to_dict()) == run
    assert isinstance(snapshot.get("target_end_at"), datetime)


def test_create_run_requires_registered_game(repo: CollectionRepository) -> None:
    with pytest.raises(ValueError, match="登録"):
        repo.create_run(_run(game_id="missing"))


def test_create_run_requires_running_status(repo: CollectionRepository) -> None:
    run = _run().model_copy(update={"status": CollectionStatus.SUCCEEDED, "finished_at": END})
    with pytest.raises(ValueError, match="RUNNING"):
        repo.create_run(run)


def test_fail_run_records_error(repo: CollectionRepository, firestore_client: Client) -> None:
    repo.create_run(_run())
    repo.fail_run("nikke", "run-1", finished_at=END, error_message="検索失敗")

    snapshot = firestore_client.document("games/nikke/collection_runs/run-1").get()
    assert snapshot.get("status") == "FAILED"
    assert snapshot.get("finished_at") == END
    assert snapshot.get("error_message") == "検索失敗"
    assert repo.get_latest_successful_run("nikke") is None
    with pytest.raises(ValueError, match="終了済み"):
        repo.complete_run("nikke", "run-1", [_notice()], finished_at=END)


def test_latest_success_uses_target_end(
    repo: CollectionRepository, firestore_client: Client
) -> None:
    firestore_client.document("games/other").create({"enabled": True})
    repo.create_run(_run("other-run", "other"))
    repo.complete_run("other", "other-run", [], finished_at=END)
    assert repo.get_latest_successful_run("nikke") is None

    repo.create_run(_run("latest", target_end=START - timedelta(days=1)))
    repo.create_run(_run("older", target_end=START - timedelta(days=2)))
    repo.create_run(_run("failed"))
    repo.create_run(_run("running"))
    assert repo.complete_run("nikke", "latest", [], finished_at=END) == 0
    repo.complete_run("nikke", "older", [], finished_at=END + timedelta(minutes=1))
    repo.fail_run("nikke", "failed", finished_at=END, error_message="検索失敗")

    latest = repo.get_latest_successful_run("nikke")
    assert latest is not None
    assert latest.run_id == "latest"
    assert latest.finished_at == END


def test_complete_run_preserves_first_notice(
    repo: CollectionRepository, firestore_client: Client
) -> None:
    repo.create_run(_run())
    notice = _notice()
    assert repo.complete_run("nikke", "run-1", [notice, notice], finished_at=END) == 1

    repo.create_run(_run("run-2"))
    duplicate = _notice("a", "run-2").model_copy(update={"title": "変更後"})
    new = _notice("b", "run-2")
    assert repo.complete_run("nikke", "run-2", [duplicate, new], finished_at=END) == 1

    first = firestore_client.document("notices/a").get()
    assert isinstance(first.get("collected_at"), datetime)
    assert Notice.model_validate(first.to_dict()) == notice
    assert Notice.model_validate(firestore_client.document("notices/b").get().to_dict()) == new
    with pytest.raises(ValueError, match="終了済み"):
        repo.fail_run("nikke", "run-2", finished_at=END, error_message="遅延エラー")


@pytest.mark.parametrize("invalid", [_notice(game_id="other"), _notice(run_id="other")])
def test_complete_run_rejects_wrong_reference(repo: CollectionRepository, invalid: Notice) -> None:
    repo.create_run(_run())
    with pytest.raises(ValueError, match="一致しません"):
        repo.complete_run("nikke", "run-1", [invalid], finished_at=END)


def test_complete_run_rejects_foreign_notice(
    repo: CollectionRepository, firestore_client: Client
) -> None:
    repo.create_run(_run())
    firestore_client.document("notices/a").create({"game_id": "other"})
    with pytest.raises(ValueError, match="別のゲーム"):
        repo.complete_run("nikke", "run-1", [_notice()], finished_at=END)


def test_complete_run_rolls_back_before_failure_is_recorded(
    repo: CollectionRepository, firestore_client: Client
) -> None:
    repo.create_run(_run())
    # 新着の書き込みを予約した後、履歴の更新時に例外を発生させる。
    with (
        patch.object(Transaction, "update", side_effect=RuntimeError("保存失敗")),
        pytest.raises(RuntimeError, match="保存失敗"),
    ):
        repo.complete_run("nikke", "run-1", [_notice(), _notice("b")], finished_at=END)

    assert list(firestore_client.collection("notices").stream()) == []
    ref = firestore_client.document("games/nikke/collection_runs/run-1")
    assert ref.get().get("status") == "RUNNING"
    repo.fail_run("nikke", "run-1", finished_at=END, error_message="保存失敗")
    assert ref.get().get("status") == "FAILED"


def test_invalid_result_leaves_run_running(repo: CollectionRepository) -> None:
    repo.create_run(_run())
    with pytest.raises(ValueError):
        repo.fail_run("nikke", "run-1", finished_at=END, error_message=" ")
    with pytest.raises(ValueError):
        repo.complete_run("nikke", "run-1", [], finished_at=START - timedelta(seconds=1))
    assert repo.complete_run("nikke", "run-1", [], finished_at=END) == 0


def test_complete_run_requires_existing_run(repo: CollectionRepository) -> None:
    with pytest.raises(ValueError, match="存在しません"):
        repo.complete_run("nikke", "run-1", [_notice()], finished_at=END)
