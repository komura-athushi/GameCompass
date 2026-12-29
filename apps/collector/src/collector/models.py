"""GameCompass の収集データ。ドキュメントのパスに含まれる ID もモデルに保持する。"""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Self

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    Field,
    HttpUrl,
    StringConstraints,
    field_validator,
    model_validator,
)

NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


def _validate_document_id(value: str) -> str:
    """Firestore のパスを構成する単一のドキュメント ID を検証する。"""
    if not value.strip() or "/" in value or value in {".", ".."}:
        raise ValueError("ドキュメント ID が不正です")
    reserved = len(value) >= 4 and value.startswith("__") and value.endswith("__")
    if len(value.encode("utf-8")) > 1500 or reserved:
        raise ValueError("ドキュメント ID が長すぎるか、予約された形式です")
    return value


def _validate_https(url: HttpUrl) -> HttpUrl:
    if url.scheme != "https":
        raise ValueError("収集元と出典の URL は HTTPS に限ります")
    return url


DocumentId = Annotated[str, AfterValidator(_validate_document_id)]
HttpsUrl = Annotated[HttpUrl, AfterValidator(_validate_https)]


class SourceType(StrEnum):
    WEBSITE = "WEBSITE"
    X = "X"


class CollectionStatus(StrEnum):
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


class CollectionSource(BaseModel):
    """ゲームに登録する公式サイトまたは公式 X アカウント。"""

    type: SourceType
    url: HttpsUrl


class Game(BaseModel):
    """games/{game_id}"""

    game_id: DocumentId
    name: NonEmptyText
    display_name: NonEmptyText
    enabled: bool
    sources: list[CollectionSource] = Field(min_length=1)


class Notice(BaseModel):
    """notices/{notice_id}。公開日と公開時刻は JST の表示形式で保持する。"""

    notice_id: DocumentId
    game_id: DocumentId
    collection_run_id: DocumentId
    title: NonEmptyText
    published_date: str = Field(pattern=r"^[0-9]{4}/[0-9]{2}/[0-9]{2}$")
    published_time: str | None = Field(
        default=None, pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]$"
    )
    source_url: HttpsUrl
    collected_at: AwareDatetime

    @field_validator("published_date")
    @classmethod
    def validate_published_date(cls, value: str) -> str:
        datetime.strptime(value, "%Y/%m/%d")
        return value


class CollectionRun(BaseModel):
    """games/{game_id}/collection_runs/{run_id}"""

    run_id: DocumentId
    game_id: DocumentId
    target_start_at: AwareDatetime
    target_end_at: AwareDatetime
    started_at: AwareDatetime
    finished_at: AwareDatetime | None = None
    status: CollectionStatus
    error_message: NonEmptyText | None = None

    @model_validator(mode="after")
    def validate_run(self) -> Self:
        if self.target_end_at <= self.target_start_at:
            raise ValueError("収集対象期間の終了日時は開始日時より後にしてください")
        if self.finished_at is not None and self.finished_at < self.started_at:
            raise ValueError("実行終了日時は実行開始日時以降にしてください")

        if self.status == CollectionStatus.RUNNING:
            if self.finished_at is not None:
                raise ValueError("実行中は終了日時を設定できません")
        elif self.finished_at is None:
            raise ValueError("成功・失敗時は終了日時が必要です")

        if self.status == CollectionStatus.FAILED:
            if self.error_message is None:
                raise ValueError("失敗時はエラー情報が必要です")
        elif self.error_message is not None:
            raise ValueError("失敗時のみエラー情報を設定できます")
        return self
