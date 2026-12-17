"""Run every minute by cron. Safe to run twice at once, or again after a crash."""

import logging
import urllib.request
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from core import heat
from core.models import Alert, Outbox, Schedule
from core.schedule import GRACE
from core.sender import process_outbox
from core.service import to_account, to_contact

log = logging.getLogger(__name__)

# If the server was down over a deadline, the checker still gets this long to tap.
MIN_WARNING = timedelta(minutes=10)
REMIND_AFTER = timedelta(hours=24)


def not_paused(now):
    return Q(paused_until=None) | Q(paused_until__lte=now)


def open_grace(account_id):
    now = timezone.now()
    with transaction.atomic():
        schedule = (
            Schedule.objects.select_for_update(skip_locked=True)
            .filter(not_paused(now), account_id=account_id, next_deadline__lte=now)
            .first()
        )
        if not schedule:
            return
        mine = Alert.objects.filter(checker_id=account_id)
        if mine.filter(Q(deadline=schedule.next_deadline) | Q(state__in=Alert.OPEN)).exists():
            return
        alert = Alert.objects.create(checker_id=account_id, deadline=schedule.next_deadline, grace_push_sent_at=now)
        to_account(schedule.account, "grace", alert=alert)


def escalate(account_id):
    now = timezone.now()
    with transaction.atomic():
        if not Schedule.objects.select_for_update(skip_locked=True).filter(not_paused(now), account_id=account_id).first():
            return
        alert = Alert.objects.filter(
            checker_id=account_id, state="grace", deadline__lte=now - GRACE, created_at__lte=now - MIN_WARNING
        ).first()
        if not alert:
            return
        alert.state = "alerted"
        alert.alerted_at = now
        alert.save(update_fields=["state", "alerted_at"])
        # The "tap now" push is pointless once the contacts have been told.
        alert.messages.filter(sent_at=None).delete()
        contacts = list(alert.checker.contacts.filter(status="active").select_related("contact_account", "checker"))
        alert.notified.set(contacts)
        for contact in contacts:
            to_contact(contact, "alert", alert=alert, with_since=True)


def remind(account_id):
    now = timezone.now()
    with transaction.atomic():
        if not Schedule.objects.select_for_update(skip_locked=True).filter(account_id=account_id).first():
            return
        alert = Alert.objects.filter(
            checker_id=account_id, state="alerted", alerted_at__lte=now - REMIND_AFTER, reminder_sent_at=None
        ).first()
        if not alert:
            return
        alert.reminder_sent_at = now
        alert.save(update_fields=["reminder_sent_at"])
        for contact in alert.notified.filter(status="active").select_related("contact_account", "checker"):
            to_contact(contact, "alert_reminder", alert=alert, with_since=True)


class Command(BaseCommand):
    help = "Open, escalate and remind about missed check-ins, then send queued messages."

    def handle(self, *args, **options):
        now = timezone.now()
        failures = 0

        def each(step, ids):
            nonlocal failures
            for account_id in list(ids):
                # One broken account must not stop everyone else's alerts.
                try:
                    step(account_id)
                except Exception:
                    failures += 1
                    log.exception("%s failed for account %s", step.__name__, account_id)

        due = Schedule.objects.filter(not_paused(now), next_deadline__lte=now).exclude(
            Exists(Alert.objects.filter(Q(deadline=OuterRef("next_deadline")) | Q(state__in=Alert.OPEN), checker_id=OuterRef("account_id")))
        )
        each(open_grace, due.values_list("account_id", flat=True))
        each(escalate, Alert.objects.filter(state="grace", deadline__lte=now - GRACE).values_list("checker_id", flat=True))
        each(remind, Alert.objects.filter(state="alerted", alerted_at__lte=now - REMIND_AFTER, reminder_sent_at=None).values_list("checker_id", flat=True))

        gave_up = process_outbox()
        Outbox.objects.filter(sent_at__lt=now - timedelta(days=7)).delete()

        # Last, so a slow weather service can never delay an alert.
        try:
            heat.run()
        except Exception:
            failures += 1
            log.exception("heat mode failed")

        # No heartbeat on failure: the silence is what makes the monitoring service email Asad.
        if failures or gave_up:
            raise CommandError(f"{failures} account(s) failed, {gave_up} message(s) given up on")
        if settings.HEARTBEAT_URL:
            urllib.request.urlopen(settings.HEARTBEAT_URL, timeout=10).close()
