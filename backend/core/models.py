import hashlib
import secrets
import uuid

from django.db import models
from django.db.models import Q
from django.utils import timezone as django_tz


def utcnow():
    # Not `default=django_tz.now`: resolved at call time, so tests and simulate.py can move the clock.
    return django_tz.now()


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


LANGUAGES = [("en", "English"), ("da", "Dansk")]


class Account(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    public_key = models.BinaryField(max_length=32, unique=True)
    token_hash = models.CharField(max_length=64, unique=True)
    recovery_email = models.EmailField(null=True)
    recovery_email_verified = models.BooleanField(default=False)
    recovery_email_verified_at = models.DateTimeField(null=True)
    language = models.CharField(max_length=2, choices=LANGUAGES, default="en")
    timezone = models.CharField(max_length=64)
    created_at = models.DateTimeField(default=utcnow)


class Schedule(models.Model):
    account = models.OneToOneField(Account, models.CASCADE, related_name="schedule")
    rhythm = models.CharField(max_length=12, choices=[("daily", "daily"), ("every_2_days", "every 2 days")])
    due_time = models.TimeField()
    next_deadline = models.DateTimeField(db_index=True)
    paused_until = models.DateTimeField(null=True)
    heat_mode = models.BooleanField(default=False)
    city_lat = models.DecimalField(max_digits=5, decimal_places=2, null=True)
    city_lon = models.DecimalField(max_digits=5, decimal_places=2, null=True)
    heat_deadline = models.DateTimeField(null=True)  # today's extra 18:00 deadline, if it is a hot day
    heat_checked_on = models.DateField(null=True)  # the local date the forecast was last looked at


class CheckIn(models.Model):
    account = models.ForeignKey(Account, models.CASCADE, related_name="checkins")
    at = models.DateTimeField(default=utcnow)
    source = models.CharField(max_length=12)

    class Meta:
        indexes = [models.Index(fields=["account", "at"])]


class Contact(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    checker = models.ForeignKey(Account, models.CASCADE, related_name="contacts")
    contact_account = models.ForeignKey(Account, models.SET_NULL, null=True, related_name="contact_of")
    email = models.EmailField(null=True)
    email_verified = models.BooleanField(default=False)
    display_name_for_checker = models.CharField(max_length=60)
    # Made by the contact's phone from the secret in the invite link. Only the checker's phone can check it.
    key_proof = models.CharField(max_length=64, blank=True, default="")
    # Null once used: the invite is single use.
    invite_token = models.CharField(max_length=64, null=True, unique=True)
    invite_expires_at = models.DateTimeField()
    status = models.CharField(
        max_length=8, choices=[(s, s) for s in ("invited", "active", "removed")], default="invited"
    )
    created_at = models.DateTimeField(default=utcnow)


class PushToken(models.Model):
    account = models.ForeignKey(Account, models.CASCADE, related_name="push_tokens")
    expo_token = models.CharField(max_length=255, unique=True)
    platform = models.CharField(max_length=10)
    updated_at = models.DateTimeField(auto_now=True)


class EncryptedNote(models.Model):
    checker = models.ForeignKey(Account, models.CASCADE, related_name="notes")
    contact = models.ForeignKey(Contact, models.CASCADE, related_name="notes")
    kind = models.CharField(max_length=4, choices=[("name", "name"), ("note", "note")])
    ciphertext = models.BinaryField()
    nonce = models.BinaryField()
    sender_pubkey = models.BinaryField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["contact", "kind"], name="one_note_per_contact_kind")]


class Alert(models.Model):
    OPEN = ("grace", "alerted", "handled")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    checker = models.ForeignKey(Account, models.CASCADE, related_name="alerts")
    deadline = models.DateTimeField()
    state = models.CharField(max_length=8, choices=[(s, s) for s in (*OPEN, "resolved")], default="grace")
    created_at = models.DateTimeField(default=utcnow)
    grace_push_sent_at = models.DateTimeField(null=True)
    alerted_at = models.DateTimeField(null=True)
    reminder_sent_at = models.DateTimeField(null=True)
    notified = models.ManyToManyField(Contact, related_name="+")
    handled_by = models.ForeignKey(Contact, models.SET_NULL, null=True, related_name="+")
    handled_at = models.DateTimeField(null=True)
    resolved_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["checker", "deadline"], name="one_alert_per_deadline"),
            models.UniqueConstraint(
                fields=["checker"], condition=~Q(state="resolved"), name="one_open_alert_per_checker"
            ),
        ]


class Outbox(models.Model):
    kind = models.CharField(max_length=5, choices=[("email", "email"), ("push", "push")])
    to = models.CharField(max_length=255)
    template = models.CharField(max_length=40)
    payload = models.JSONField(default=dict)
    # Set for messages that only make sense while this alert is open; they are dropped once it resolves.
    alert = models.ForeignKey(Alert, models.CASCADE, null=True, related_name="messages")
    attempts = models.PositiveSmallIntegerField(default=0)
    next_attempt_at = models.DateTimeField(default=utcnow, db_index=True)
    created_at = models.DateTimeField(default=utcnow)
    sent_at = models.DateTimeField(null=True)
    last_error = models.TextField(blank=True, default="")
