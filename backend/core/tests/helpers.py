import base64
import json
import os
from datetime import UTC, datetime, timedelta
from unittest import mock

from django.core import mail
from django.core.management import call_command

from core import sender
from core.models import Outbox

START = datetime(2026, 1, 15, 7, tzinfo=UTC)  # 08:00 in Copenhagen
DEADLINE = datetime(2026, 1, 15, 9, tzinfo=UTC)  # 10:00 in Copenhagen


class Clock:
    """Freezes django.utils.timezone.now() and lets a test move it. Push is mocked."""

    def setUp(self):
        super().setUp()
        self.now = START
        self.pushes = []
        for p in (
            mock.patch("django.utils.timezone.now", lambda: self.now),
            mock.patch.object(sender, "send_push", lambda to, title, body, data: self.pushes.append((to, title, body, data))),
        ):
            p.start()
            self.addCleanup(p.stop)

    def call(self, method, path, body=None, token=None, expect=None):
        kwargs = {"headers": {"Authorization": f"Bearer {token}"}} if token else {}
        if body is not None:
            kwargs |= {"data": json.dumps(body), "content_type": "application/json"}
        r = getattr(self.client, method)("/api/v1" + path, **kwargs)
        if expect is not None:
            assert r.status_code == expect, f"{method.upper()} {path}: {r.status_code} {r.content[:300]}"
        return r

    def register(self, language="en", tz="Europe/Copenhagen"):
        key = base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip("=")
        data = self.call("post", "/accounts", {"public_key": key, "language": language, "timezone": tz}, expect=201).json()
        self.call("post", "/me/push-token", {"expo_token": f"ExponentPushToken[{data['id']}]", "platform": "ios"}, data["token"], 204)
        return data["token"], f"ExponentPushToken[{data['id']}]", key

    def invite(self, token):
        return self.call("post", "/contacts/invites", {"display_name": "Mum"}, token, 201).json()["token"]

    def app_contact(self, checker):
        contact, push, _ = self.register()
        self.call("post", f"/contacts/invites/{self.invite(checker)}/accept", {}, contact, 200)
        return contact, push

    def email_contact(self, checker, email="mum@example.com"):
        self.call("post", f"/contacts/invites/{self.invite(checker)}/accept", {"email": email}, expect=200)
        url = Outbox.objects.get(template="invite", to=email).payload["url"]
        path = url.split("/api/v1", 1)[1]
        self.call("post", path, expect=200)
        return path

    def schedule(self, token):
        # Set up the evening before, so the first deadline is 15 Jan 10:00.
        saved, self.now = self.now, START - timedelta(hours=12)
        self.call("put", "/me/schedule", {"rhythm": "daily", "due_time": "10:00"}, token, 200)
        self.now = saved

    def run_job(self, at=None):
        if at is not None:
            self.now = at
        call_command("run_alerts")

    def emails(self, subject_part):
        return [m for m in mail.outbox if subject_part in m.subject]
