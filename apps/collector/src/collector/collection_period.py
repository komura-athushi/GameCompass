from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

JST = ZoneInfo("Asia/Tokyo")


def _to_jst(value: datetime) -> datetime:
    if value.utcoffset() is None:
        raise ValueError("タイムゾーン付きの日時を指定してください")
    return value.astimezone(JST)


@dataclass(frozen=True)
class CollectionPeriod:
    target_start_at: datetime
    target_end_at: datetime

    def contains(self, published: date | datetime) -> bool:
        """公開時刻が不明な場合は、期間に含まれる日本時間の日付で判定する。"""
        if isinstance(published, datetime):
            return self.target_start_at <= _to_jst(published) <= self.target_end_at
        return self.target_start_at.date() <= published <= self.target_end_at.date()


def calculate_collection_period(
    started_at: datetime, last_successful_target_end_at: datetime | None = None
) -> CollectionPeriod:
    """ゲームの処理開始時点と直近の成功履歴から収集対象期間を決める。"""
    end = _to_jst(started_at)
    if last_successful_target_end_at is None:
        start = end - timedelta(days=3)
    else:
        previous_end = _to_jst(last_successful_target_end_at)
        start = datetime.combine(previous_end.date(), time.min, tzinfo=JST)

    if start >= end:
        raise ValueError("収集対象期間の終了日時は開始日時より後にしてください")
    return CollectionPeriod(start, end)
