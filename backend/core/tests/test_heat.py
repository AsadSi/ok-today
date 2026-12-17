from datetime import UTC, datetime
from unittest import mock

from django.test import TestCase

from core import heat
from core.models import Alert, PushToken, Schedule

from .helpers import Clock


def july(hour, minute=0, day=15):
    return datetime(2026, 7, day, hour - 2, minute, tzinfo=UTC)  # Copenhagen summer time


class HeatTests(Clock, TestCase):
    def setUp(self):
        super().setUp()
        self.now = july(20, day=14)
        self.me, _, _ = self.register()
        self.call("put", "/me/schedule", {"rhythm": "daily", "due_time": "10:00", "heat_mode": True, "city": {"lat": 55.73, "lon": 12.51}}, self.me, 200)
        self.now = july(8)
        self.call("post", "/me/checkin", {}, self.me, 200)  # normal next deadline: 16 July 10:00
        p = mock.patch.object(heat, "max_today", return_value=31.5)
        self.forecast = p.start()
        self.addCleanup(p.stop)

    def deadline(self):
        return Schedule.objects.get().next_deadline

    def test_hot_day_adds_18_00(self):
        self.run_job(july(9))
        self.assertEqual(self.deadline(), july(18))
        self.run_job(july(9, 1))
        self.assertIn("It's going to be hot today", [p[1] for p in self.pushes])

    def test_cool_day_changes_nothing(self):
        self.forecast.return_value = 29.9
        self.run_job(july(9))
        self.assertEqual(self.deadline(), july(10, day=16))

    def test_not_before_06_00(self):
        self.run_job(july(5, 30, day=16))
        self.forecast.assert_not_called()

    def test_once_a_day(self):
        self.run_job(july(9))
        self.run_job(july(9, 1))
        self.assertEqual(self.forecast.call_count, 1)

    def test_no_push_no_extra_deadline(self):
        PushToken.objects.all().delete()
        self.run_job(july(9))
        self.assertEqual(self.deadline(), july(10, day=16))

    def test_morning_tap_does_not_count(self):
        self.run_job(july(9))
        self.now = july(11)
        self.call("post", "/me/checkin", {}, self.me, 200)
        self.assertEqual(self.deadline(), july(18))

    def test_afternoon_tap_counts(self):
        self.run_job(july(9))
        self.now = july(15)
        self.call("post", "/me/checkin", {}, self.me, 200)
        self.assertEqual(self.deadline(), july(10, day=16))

    def test_missing_it_opens_an_alert(self):
        self.run_job(july(9))
        self.run_job(july(18, 1))
        self.assertEqual(Alert.objects.get().deadline, july(18))

    def test_turning_it_off_removes_the_extra_deadline(self):
        self.run_job(july(9))
        self.call("put", "/me/schedule", {"rhythm": "daily", "due_time": "10:00"}, self.me, 200)
        self.assertEqual(self.deadline(), july(10, day=16))

    def test_weather_service_down_is_harmless(self):
        self.forecast.side_effect = OSError
        with self.assertLogs("core.heat", "WARNING"):
            self.run_job(july(9))
        self.assertEqual(self.deadline(), july(10, day=16))
