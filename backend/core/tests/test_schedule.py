from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.test import SimpleTestCase

from core.schedule import deadline_after_checkin, next_deadline

CPH = "Europe/Copenhagen"


def utc(*args):
    return datetime(*args, tzinfo=UTC)


class NextDeadlineTests(SimpleTestCase):
    def check(self, after, expected, due=time(10), tz=CPH, rhythm="daily"):
        self.assertEqual(next_deadline(after, rhythm, due, tz), expected)

    def test_later_today(self):
        self.check(utc(2026, 1, 15, 7), utc(2026, 1, 15, 9))

    def test_already_passed_today(self):
        self.check(utc(2026, 1, 15, 10), utc(2026, 1, 16, 9))

    def test_exactly_at_due_time_is_tomorrow(self):
        self.check(utc(2026, 1, 15, 9), utc(2026, 1, 16, 9))

    def test_every_2_days(self):
        self.check(utc(2026, 1, 15, 7), utc(2026, 1, 16, 9), rhythm="every_2_days")

    def test_spring_forward(self):
        self.check(utc(2026, 3, 28, 10), utc(2026, 3, 29, 8))

    def test_fall_back(self):
        self.check(utc(2026, 10, 24, 10), utc(2026, 10, 25, 9))

    def test_every_2_days_over_spring_forward(self):
        self.check(utc(2026, 3, 27, 10), utc(2026, 3, 29, 8), rhythm="every_2_days")

    def test_every_2_days_over_fall_back(self):
        self.check(utc(2026, 10, 23, 10), utc(2026, 10, 25, 9), rhythm="every_2_days")

    def test_due_time_that_does_not_exist(self):
        # 02:30 is skipped on 29 March; it becomes 03:30 summer time.
        self.check(utc(2026, 3, 28, 12), utc(2026, 3, 29, 1, 30), due=time(2, 30))

    def test_due_time_that_happens_twice_uses_the_first(self):
        self.check(utc(2026, 10, 24, 12), utc(2026, 10, 25, 0, 30), due=time(2, 30))

    def test_between_the_two_repeated_times_goes_to_tomorrow(self):
        self.check(utc(2026, 10, 25, 1, 10), utc(2026, 10, 26, 1, 30), due=time(2, 30))

    def test_los_angeles(self):
        self.check(utc(2026, 12, 16, 17), utc(2026, 12, 16, 18), tz="America/Los_Angeles")

    def test_tokyo(self):
        self.check(utc(2026, 1, 15, 2), utc(2026, 1, 16, 1), tz="Asia/Tokyo")

    def test_kolkata_half_hour_offset(self):
        self.check(utc(2026, 1, 15, 0), utc(2026, 1, 15, 4, 30), tz="Asia/Kolkata")

    def test_kiritimati_is_a_day_ahead(self):
        self.check(utc(2026, 1, 15, 19), utc(2026, 1, 15, 20), tz="Pacific/Kiritimati")

    def test_midnight(self):
        self.check(utc(2026, 1, 15, 22, 59), utc(2026, 1, 15, 23), due=time(0))

    def test_naive_is_rejected(self):
        with self.assertRaises(ValueError):
            next_deadline(datetime(2026, 1, 1), "daily", time(10), CPH)

    def test_always_in_the_future_and_on_the_due_time(self):
        start = utc(2026, 1, 1)
        for h in range(0, 365 * 24, 5):
            after = start + timedelta(hours=h, minutes=h % 60)
            result = next_deadline(after, "daily", time(10), CPH)
            self.assertGreater(result, after)
            self.assertLessEqual(result - after, timedelta(hours=25))
            self.assertEqual(result.astimezone(ZoneInfo(CPH)).time(), time(10))


class AfterCheckinTests(SimpleTestCase):
    def check(self, now, expected, rhythm="daily"):
        self.assertEqual(deadline_after_checkin(now, rhythm, time(10), CPH), expected)

    def test_tap_just_before_the_deadline(self):
        self.check(utc(2026, 1, 15, 8), utc(2026, 1, 16, 9))

    def test_tap_just_after_the_deadline(self):
        self.check(utc(2026, 1, 15, 9, 5), utc(2026, 1, 16, 9))

    def test_exactly_12_hours_is_allowed(self):
        self.check(utc(2026, 1, 15, 21), utc(2026, 1, 16, 9))

    def test_late_evening_skips_a_day(self):
        self.check(utc(2026, 1, 15, 21, 1), utc(2026, 1, 17, 9))

    def test_every_2_days(self):
        self.check(utc(2026, 1, 15, 8), utc(2026, 1, 16, 9), rhythm="every_2_days")

    def test_never_under_12_hours(self):
        for rhythm in ("daily", "every_2_days"):
            for h in range(0, 365 * 24, 7):
                now = utc(2026, 1, 1) + timedelta(hours=h)
                gap = deadline_after_checkin(now, rhythm, time(10), CPH) - now
                self.assertGreaterEqual(gap, timedelta(hours=12))
                self.assertLessEqual(gap, timedelta(hours=61))
