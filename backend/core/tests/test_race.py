"""Real Postgres locks, real threads: two cron runs overlapping."""

import threading
import time
from datetime import time as clock_time
from datetime import timedelta
from unittest import mock

from django.core import mail
from django.core.management import call_command
from django.db import connection
from django.test import TransactionTestCase
from django.utils import timezone

from core import sender
from core.models import Account, Alert, Contact, Schedule


class OverlappingRunsTest(TransactionTestCase):
    def test_parallel_runs_send_each_alert_once(self):
        now = timezone.now()
        for i in range(25):
            a = Account.objects.create(public_key=bytes([i]) * 32, token_hash=str(i), timezone="UTC")
            Schedule.objects.create(account=a, rhythm="daily", due_time=clock_time(10), next_deadline=now - timedelta(hours=1))
            Contact.objects.create(checker=a, email=f"c{i}@example.com", email_verified=True, status="active", invite_expires_at=now)
            Alert.objects.create(checker=a, deadline=now - timedelta(hours=1), created_at=now - timedelta(minutes=50))

        sent, lock, errors = [], threading.Lock(), []

        def slow_send(subject, body, sender_, to):
            time.sleep(0.01)
            with lock:
                sent.append(to[0])

        barrier = threading.Barrier(4)

        def run():
            try:
                barrier.wait()
                call_command("run_alerts")
            except Exception as e:
                errors.append(e)
            finally:
                connection.close()

        with mock.patch.object(sender, "send_mail", slow_send):
            threads = [threading.Thread(target=run) for _ in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            call_command("run_alerts")  # anything a run skipped because another held the lock

        self.assertEqual(errors, [])
        self.assertEqual(sorted(sent), sorted(f"c{i}@example.com" for i in range(25)))
        self.assertEqual(mail.outbox, [])
