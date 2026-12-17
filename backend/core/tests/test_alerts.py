from datetime import timedelta
from unittest import mock

from django.core import mail
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from core import sender
from core.models import Alert, Outbox, PushToken

from .helpers import DEADLINE, Clock

MIN = timedelta(minutes=1)
ALERT = "Someone you look after has not checked in"


class AlertTests(Clock, TestCase):
    def setUp(self):
        super().setUp()
        self.me, self.my_push, _ = self.register()
        self.schedule(self.me)
        self.email_contact(self.me)
        self.friend, self.friend_push = self.app_contact(self.me)
        self.run_job()  # send the invite mail
        mail.outbox.clear()

    def miss(self):
        self.run_job(DEADLINE + MIN)
        self.run_job(DEADLINE + 31 * MIN)
        return Alert.objects.get()

    def on_it(self, alert):
        return self.call("post", f"/alerts/{alert.id}/on-it", {}, self.friend)

    def test_nothing_before_the_deadline(self):
        self.run_job(DEADLINE - MIN)
        self.assertFalse(Alert.objects.exists())

    def test_grace_push_goes_only_to_the_checker(self):
        self.run_job(DEADLINE + MIN)
        self.assertEqual(Alert.objects.get().state, "grace")
        self.assertEqual([p[0] for p in self.pushes], [self.my_push])
        self.assertEqual(mail.outbox, [])

    def test_contacts_not_told_before_grace_ends(self):
        self.run_job(DEADLINE + MIN)
        self.run_job(DEADLINE + 29 * MIN)
        self.assertEqual(Alert.objects.get().state, "grace")

    def test_push_and_email_after_grace(self):
        self.assertEqual(self.miss().state, "alerted")
        self.assertIn(self.friend_push, [p[0] for p in self.pushes])
        (m,) = self.emails(ALERT)
        self.assertEqual(m.to, ["mum@example.com"])
        self.assertIn("call 112", m.body)
        self.assertIn("/email/stop/", m.body)
        self.assertIn("does not contact emergency services", m.body)

    def test_unverified_and_invited_contacts_get_nothing(self):
        token = self.invite(self.me)
        self.call("post", f"/contacts/invites/{token}/accept", {"email": "typo@example.com"}, expect=200)
        self.miss()
        self.assertNotIn(["typo@example.com"], [m.to for m in self.emails(ALERT)])

    def test_running_twice_sends_once(self):
        self.miss()
        mails, pushes = len(mail.outbox), len(self.pushes)
        self.run_job()
        self.run_job()
        self.assertEqual((len(mail.outbox), len(self.pushes)), (mails, pushes))
        self.assertEqual(Alert.objects.count(), 1)

    def test_stays_one_alert_for_days(self):
        self.miss()
        for days in range(1, 6):
            self.run_job(DEADLINE + timedelta(days=days))
        self.assertEqual(Alert.objects.count(), 1)

    def test_crash_after_alerting_but_before_sending(self):
        self.run_job(DEADLINE + MIN)
        self.now = DEADLINE + 31 * MIN
        with mock.patch("core.management.commands.run_alerts.process_outbox", side_effect=SystemExit):
            with self.assertRaises(SystemExit):
                self.run_job()
        self.assertEqual(self.emails(ALERT), [])
        self.run_job()
        self.run_job()
        self.assertEqual(len(self.emails(ALERT)), 1)

    def test_crash_while_queueing_rolls_back_completely(self):
        self.run_job(DEADLINE + MIN)
        with mock.patch("core.management.commands.run_alerts.to_contact", side_effect=RuntimeError):
            with self.assertLogs(level="ERROR"), self.assertRaises(CommandError):
                self.run_job(DEADLINE + 31 * MIN)
        self.assertEqual(Alert.objects.get().state, "grace")
        self.run_job()
        self.assertEqual(len(self.emails(ALERT)), 1)

    def test_server_down_over_the_deadline_still_warns_first(self):
        self.run_job(DEADLINE + timedelta(hours=3))
        self.assertEqual(Alert.objects.get().state, "grace")
        self.run_job(DEADLINE + timedelta(hours=3, minutes=11))
        self.assertEqual(Alert.objects.get().state, "alerted")

    def test_checkin_during_grace_tells_nobody(self):
        self.run_job(DEADLINE + MIN)
        self.call("post", "/me/checkin", {}, self.me, 200)
        self.run_job(DEADLINE + 40 * MIN)
        self.assertEqual(Alert.objects.get().state, "resolved")
        self.assertEqual(mail.outbox, [])

    def test_checkin_resolves_alert_and_sends_back_ok(self):
        self.miss()
        r = self.call("post", "/me/checkin", {}, self.me, 200)
        self.assertIsNone(r.json()["open_alert"])
        self.run_job()
        self.assertEqual(len(self.emails("They're OK")), 1)
        self.assertIn(self.friend_push, [p[0] for p in self.pushes if p[1] == "They're OK"])

    def test_unsent_alert_is_dropped_if_they_check_in_first(self):
        self.run_job(DEADLINE + MIN)
        self.now = DEADLINE + 31 * MIN
        with mock.patch("core.management.commands.run_alerts.process_outbox", return_value=0):
            self.run_job()
        self.call("post", "/me/checkin", {}, self.me, 200)
        self.run_job()
        self.assertEqual(self.emails(ALERT), [])

    def test_next_day_can_alert_again(self):
        self.miss()
        self.call("post", "/me/checkin", {}, self.me, 200)
        self.run_job(DEADLINE + timedelta(days=1, minutes=1))
        self.assertEqual(Alert.objects.count(), 2)

    def test_reminder_after_24h_only_once(self):
        self.miss()
        self.run_job(DEADLINE + timedelta(hours=24))
        self.assertEqual(self.emails("Reminder"), [])
        for hours in (25, 26, 49, 73):
            self.run_job(DEADLINE + timedelta(hours=hours))
        self.assertEqual(len(self.emails("Reminder")), 1)

    def test_no_reminder_if_someone_is_on_it(self):
        self.assertEqual(self.on_it(self.miss()).json(), {"state": "handled"})
        self.run_job(DEADLINE + timedelta(hours=30))
        self.assertEqual(self.emails("Reminder"), [])

    def test_on_it_reaches_checker_and_other_contacts_once(self):
        alert = self.miss()
        self.on_it(alert)
        self.on_it(alert)
        self.run_job()
        self.assertEqual(len(self.emails("Someone is on it")), 1)
        self.assertEqual(len([p for p in self.pushes if p[1] == "Someone is checking on you"]), 1)

    def test_stranger_cannot_say_on_it(self):
        alert = self.miss()
        stranger, _, _ = self.register()
        self.call("post", f"/alerts/{alert.id}/on-it", {}, stranger, 404)

    def test_pause_stops_alerts_and_resumes_after(self):
        self.call("post", "/me/pause", {"until": "2026-01-20T12:00:00Z"}, self.me, 200)
        self.run_job(DEADLINE + timedelta(days=4))
        self.assertFalse(Alert.objects.exists())
        self.run_job(DEADLINE + timedelta(days=6, minutes=1))  # 21 Jan 10:01
        self.assertEqual(Alert.objects.count(), 1)

    def test_checkin_while_paused_keeps_the_pause(self):
        self.call("post", "/me/pause", {"until": "2026-01-20T12:00:00Z"}, self.me, 200)
        r = self.call("post", "/me/checkin", {}, self.me, 200)
        self.assertEqual(r.json()["schedule"]["next_deadline"], "2026-01-21T09:00:00Z")

    def test_pausing_closes_an_open_alert(self):
        self.miss()
        self.call("post", "/me/pause", {"until": "2026-01-20T12:00:00Z"}, self.me, 200)
        self.assertEqual(Alert.objects.get().state, "resolved")

    def test_unpause(self):
        self.call("post", "/me/pause", {"until": "2026-01-20T12:00:00Z"}, self.me, 200)
        r = self.call("delete", "/me/pause", token=self.me, expect=200)
        self.assertIsNone(r.json()["schedule"]["paused_until"])
        self.assertEqual(r.json()["schedule"]["next_deadline"], "2026-01-16T09:00:00Z")

    def test_editing_settings_does_not_dodge_a_missed_deadline(self):
        self.now = DEADLINE + timedelta(seconds=10)
        self.call("put", "/me/schedule", {"rhythm": "daily", "due_time": "23:00"}, self.me, 200)
        self.run_job(DEADLINE + MIN)
        self.assertEqual(Alert.objects.count(), 1)

    def test_failed_email_is_retried_with_backoff(self):
        self.run_job(DEADLINE + MIN)
        self.now = DEADLINE + 31 * MIN
        with mock.patch.object(sender, "send_mail", side_effect=OSError("smtp down")):
            with self.assertLogs("core.sender", "WARNING"):
                self.run_job()
        row = Outbox.objects.get(template="alert", kind="email")
        self.assertEqual((row.attempts, row.sent_at), (1, None))
        self.run_job()
        self.assertEqual(self.emails(ALERT), [])
        self.run_job(self.now + 2 * MIN)
        self.assertEqual(len(self.emails(ALERT)), 1)

    def test_gives_up_after_5_retries_and_withholds_the_heartbeat(self):
        self.run_job(DEADLINE + MIN)
        self.now = DEADLINE + 31 * MIN
        with mock.patch.object(sender, "send_mail", side_effect=OSError("smtp down")):
            with self.assertLogs("core.sender", "WARNING"):
                for _ in range(5):
                    self.run_job()
                    self.now += timedelta(hours=1)
                with self.assertRaises(CommandError):
                    self.run_job()
        self.assertEqual(Outbox.objects.get(template="alert", kind="email").attempts, 6)

    @override_settings(HEARTBEAT_URL="https://heartbeat.invalid/ping")
    def test_heartbeat(self):
        with mock.patch("urllib.request.urlopen") as ping:
            self.run_job()
        ping.assert_called_once_with("https://heartbeat.invalid/ping", timeout=10)

    def test_danish_email_in_the_checkers_time_zone(self):
        self.call("put", "/me/schedule", {"rhythm": "daily", "due_time": "10:00", "language": "da"}, self.me, 200)
        self.call("post", "/me/checkin", {}, self.me, 200)  # 14 or 15 Jan, 08:00 local
        self.run_job(DEADLINE + timedelta(days=1, minutes=1))
        self.run_job(DEADLINE + timedelta(days=1, minutes=31))
        (m,) = self.emails("ikke meldt sig")
        self.assertIn("siden tor. 15. jan. kl. 08.00", m.body)


class ExpoTests(TestCase):
    def test_device_not_registered_removes_the_token(self):
        from core.models import Account

        a = Account.objects.create(public_key=b"x" * 32, token_hash="h", timezone="UTC")
        PushToken.objects.create(account=a, expo_token="ExponentPushToken[dead]", platform="ios")
        body = b'{"data": {"status": "error", "details": {"error": "DeviceNotRegistered"}}}'
        with mock.patch("urllib.request.urlopen") as open_:
            open_.return_value.__enter__.return_value.read.return_value = body
            sender.send_push("ExponentPushToken[dead]", "t", "b", {})
        self.assertFalse(PushToken.objects.exists())

    def test_other_errors_raise_so_they_are_retried(self):
        body = b'{"data": {"status": "error", "details": {"error": "MessageRateExceeded"}}}'
        with mock.patch("urllib.request.urlopen") as open_:
            open_.return_value.__enter__.return_value.read.return_value = body
            with self.assertRaises(RuntimeError):
                sender.send_push("ExponentPushToken[x]", "t", "b", {})
