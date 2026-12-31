"""ゲーム単位の収集実行履歴と新着お知らせを保存する。"""

from collections.abc import Iterable
from datetime import datetime
from itertools import batched

from google.cloud.firestore_v1 import (
    Client,
    CollectionReference,
    DocumentSnapshot,
    FieldFilter,
    Query,
    Transaction,
    transactional,
)
from pydantic import TypeAdapter

from collector.models import CollectionRun, CollectionStatus, DocumentId, Notice

_document_id = TypeAdapter(DocumentId)


def _to_run(snapshot: DocumentSnapshot, game_id: str) -> CollectionRun:
    data = snapshot.to_dict()
    if data is None:
        raise ValueError("収集実行履歴が存在しません")
    run = CollectionRun.model_validate(data)
    if run.game_id != game_id or run.run_id != snapshot.id:
        raise ValueError("収集実行履歴の ID が保存先と一致しません")
    return run


class CollectionRepository:
    def __init__(self, client: Client) -> None:
        self._client = client
        self._notices = client.collection("notices")

    def _runs(self, game_id: str) -> CollectionReference:
        validated_id = _document_id.validate_python(game_id)
        return self._client.collection("games", validated_id, "collection_runs")

    def create_run(self, run: CollectionRun) -> None:
        """登録済みのゲームに実行中の履歴を新規作成する。"""
        if run.status != CollectionStatus.RUNNING:
            raise ValueError("新規の収集実行履歴は RUNNING に限ります")
        game = self._client.collection("games").document(run.game_id)
        ref = self._runs(run.game_id).document(run.run_id)

        @transactional
        def create(transaction: Transaction) -> None:
            if not game.get(transaction=transaction).exists:
                raise ValueError("ゲームが登録されていません")
            transaction.create(ref, {**run.model_dump(), "status": run.status.value})

        create(self._client.transaction())

    def get_latest_successful_run(self, game_id: str) -> CollectionRun | None:
        """次回収集の基準となる対象期間終了日時が最大の成功履歴を返す。"""
        # 単一フィールドのインデックスで、失敗・実行中を飛ばして直近の成功を探す。
        query = self._runs(game_id).order_by("target_end_at", direction=Query.DESCENDING)
        while True:
            snapshots = query.limit(5).get()
            for snapshot in snapshots:
                if snapshot.get("status") == CollectionStatus.SUCCEEDED.value:
                    return _to_run(snapshot, game_id)
            if len(snapshots) < 5:
                return None
            query = query.start_after(snapshots[-1])

    def list_run_notices(self, run: CollectionRun) -> list[Notice]:
        """指定したゲームの成功回で新規登録されたお知らせだけを取得する。"""
        query = self._notices.where(filter=FieldFilter("collection_run_id", "==", run.run_id))
        return [
            Notice.model_validate(doc.to_dict())
            for doc in query.stream()
            if doc.get("game_id") == run.game_id
        ]

    def find_by_urls(self, game_id: str, urls: Iterable[str]) -> dict[str, Notice]:
        """過去の全実行を対象に、今回の候補と一致する出典URLを照合する。"""
        saved: dict[str, Notice] = {}
        for group in batched(urls, 30, strict=False):
            query = self._notices.where(filter=FieldFilter("source_url", "in", list(group)))
            for doc in query.stream():
                if doc.get("game_id") == game_id:
                    saved[doc.get("source_url")] = Notice.model_validate(doc.to_dict())
        return saved

    def complete_run(
        self, game_id: str, run_id: str, notices: Iterable[Notice], *, finished_at: datetime
    ) -> int:
        """新着追加と成功更新を同時に確定し、追加件数を返す。"""
        unique: dict[str, Notice] = {}
        for notice in notices:
            if notice.game_id != game_id or notice.collection_run_id != run_id:
                raise ValueError("お知らせのゲーム ID または収集実行 ID が一致しません")
            unique.setdefault(notice.notice_id, notice)

        return self._finish_run(
            game_id, run_id, CollectionStatus.SUCCEEDED, finished_at, unique, None
        )

    def fail_run(
        self, game_id: str, run_id: str, *, finished_at: datetime, error_message: str
    ) -> None:
        """実行中の履歴に失敗とエラー情報を記録する。"""
        self._finish_run(game_id, run_id, CollectionStatus.FAILED, finished_at, {}, error_message)

    def _finish_run(
        self,
        game_id: str,
        run_id: str,
        status: CollectionStatus,
        finished_at: datetime,
        notices: dict[str, Notice],
        error_message: str | None,
    ) -> int:
        ref = self._runs(game_id).document(_document_id.validate_python(run_id))
        refs = [self._notices.document(key) for key in notices]

        @transactional
        def finish(transaction: Transaction) -> int:
            run = _to_run(ref.get(transaction=transaction), game_id)
            if run.status != CollectionStatus.RUNNING:
                raise ValueError("終了済みの収集実行履歴は更新できません")
            result = CollectionRun.model_validate(
                {
                    **run.model_dump(),
                    "status": status,
                    "finished_at": finished_at,
                    "error_message": error_message,
                }
            )

            # 再試行時も全件の読み取りを終えてから書き込む。
            snapshots = transaction.get_all(refs) if refs else ()
            existing = set()
            for snapshot in snapshots:
                if snapshot.exists:
                    if snapshot.get("game_id") != game_id:
                        raise ValueError("同じお知らせ ID が別のゲームで使用されています")
                    existing.add(snapshot.id)

            for notice_ref in refs:
                if notice_ref.id in existing:
                    continue
                notice = notices[notice_ref.id]
                data = notice.model_dump()
                data["source_url"] = str(notice.source_url)
                transaction.create(notice_ref, data)
            transaction.update(
                ref,
                {
                    "status": result.status.value,
                    "finished_at": result.finished_at,
                    "error_message": result.error_message,
                },
            )
            return len(refs) - len(existing)

        return int(finish(self._client.transaction()))
