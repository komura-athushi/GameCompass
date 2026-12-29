from datetime import UTC, date, datetime, timedelta, timezone
from unittest import TestCase

from collector.collection_period import calculate_collection_period

JST = timezone(timedelta(hours=9))


class TestCollectionPeriod(TestCase):
    def test_first_run_looks_back_three_days_across_year_boundary(self) -> None:
        period = calculate_collection_period(datetime(2026, 12, 31, 20, 15, tzinfo=UTC))
        self.assertEqual(period.target_start_at, datetime(2026, 12, 29, 5, 15, tzinfo=JST))
        self.assertEqual(period.target_end_at, datetime(2027, 1, 1, 5, 15, tzinfo=JST))
        self.assertEqual(period.target_end_at.date(), date(2027, 1, 1))

    def test_resume_from_jst_midnight_of_last_success_after_missed_run(self) -> None:
        period = calculate_collection_period(
            started_at=datetime(2026, 12, 16, 5, tzinfo=JST),
            last_successful_target_end_at=datetime(2026, 12, 9, 20, tzinfo=UTC),
        )
        self.assertEqual(period.target_start_at, datetime(2026, 12, 10, tzinfo=JST))

    def test_date_only_includes_both_calendar_days(self) -> None:
        period = calculate_collection_period(datetime(2026, 12, 16, 5, tzinfo=JST))
        self.assertFalse(period.contains(date(2026, 12, 12)))
        self.assertTrue(period.contains(date(2026, 12, 13)))
        self.assertTrue(period.contains(date(2026, 12, 16)))
        self.assertFalse(period.contains(date(2026, 12, 17)))

    def test_known_time_requires_exact_range(self) -> None:
        period = calculate_collection_period(datetime(2026, 12, 16, 5, tzinfo=JST))
        self.assertFalse(period.contains(datetime(2026, 12, 13, 4, 59, 59, tzinfo=JST)))
        self.assertTrue(period.contains(datetime(2026, 12, 12, 20, tzinfo=UTC)))
        self.assertTrue(period.contains(period.target_end_at))
        self.assertFalse(period.contains(datetime(2026, 12, 16, 5, 0, 1, tzinfo=JST)))

    def test_rejects_naive_datetimes(self) -> None:
        naive = datetime(2026, 12, 10, 5)
        now = datetime(2026, 12, 16, 5, tzinfo=JST)
        with self.assertRaises(ValueError):
            calculate_collection_period(naive)
        with self.assertRaises(ValueError):
            calculate_collection_period(now, naive)
        with self.assertRaises(ValueError):
            calculate_collection_period(now).contains(naive)

    def test_rejects_empty_or_reversed_period(self) -> None:
        midnight = datetime(2026, 12, 16, tzinfo=JST)
        for previous_end in (midnight, midnight + timedelta(days=1)):
            with self.assertRaises(ValueError):
                calculate_collection_period(midnight, previous_end)
