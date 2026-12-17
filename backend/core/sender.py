"""Delivers Outbox rows. Each row is claimed in its own short transaction, then sent outside it."""

import json
import logging
import urllib.request
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from .models import Outbox, PushToken
from .texts import render

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 6  # the first try and 5 retries: after 1, 2, 4, 8 and 16 minutes


def send_push(to: str, title: str, body: str, data: dict):
    request = urllib.request.Request(
        settings.EXPO_PUSH_URL,
        data=json.dumps({"to": to, "title": title, "body": body, "data": data, "sound": "default", "priority": "high"}).encode(),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        ticket = json.load(response).get("data") or {}
    if isinstance(ticket, list):
        ticket = ticket[0] if ticket else {}
    if ticket.get("status") == "ok":
        return
    error = (ticket.get("details") or {}).get("error")
    if error == "DeviceNotRegistered":
        PushToken.objects.filter(expo_token=to).delete()
        return
    raise RuntimeError(f"Expo push failed: {error or 'no ticket'}")


def deliver(row: Outbox):
    subject, body = render(row.kind, row.template, row.payload)
    if row.kind == "email":
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [row.to])
    else:
        data = {"template": row.template}
        if "alert_id" in row.payload:
            data["alert_id"] = row.payload["alert_id"]
        send_push(row.to, subject, body, data)


def claim(pk: int) -> Outbox | None:
    with transaction.atomic():
        row = (
            Outbox.objects.select_for_update(skip_locked=True)
            .filter(pk=pk, sent_at=None, attempts__lt=MAX_ATTEMPTS, next_attempt_at__lte=timezone.now())
            .first()
        )
        if row:
            row.attempts += 1
            row.next_attempt_at = timezone.now() + timedelta(minutes=2 ** (row.attempts - 1))
            row.save(update_fields=["attempts", "next_attempt_at"])
        return row


def process_outbox() -> int:
    """Sends everything that is due. Returns how many messages were given up on."""
    gave_up = 0
    due = Outbox.objects.filter(sent_at=None, attempts__lt=MAX_ATTEMPTS, next_attempt_at__lte=timezone.now())
    for pk in list(due.order_by("id").values_list("pk", flat=True)):
        row = claim(pk)
        if not row:
            continue
        try:
            deliver(row)
        except Exception as e:
            Outbox.objects.filter(pk=pk).update(last_error=f"{type(e).__name__}: {e}"[:500])
            # No address or message text in the log, only the row id.
            log.warning("outbox %s attempt %s failed (%s)", pk, row.attempts, type(e).__name__)
            if row.attempts >= MAX_ATTEMPTS:
                gave_up += 1
        else:
            Outbox.objects.filter(pk=pk).update(sent_at=timezone.now(), last_error="")
    return gave_up
