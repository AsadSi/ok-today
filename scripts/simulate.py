"""One full OK Today story in the console: miss a check-in, get alerted, come back.

    docker-compose run --rm --build -v ./scripts:/scripts backend python /scripts/simulate.py

Uses a throwaway test database and a fake clock. No email or push leaves the machine.
"""

import base64
import json
import os
import sys
from datetime import UTC, datetime
from unittest import mock
from zoneinfo import ZoneInfo

sys.path.insert(0, "/app")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django

django.setup()

from django.core import mail
from django.core.management import call_command
from django.db import connection
from django.test import Client
from django.test.utils import setup_test_environment

from core import sender
from core.models import Outbox

CPH = ZoneInfo("Europe/Copenhagen")
now = None
names = {}
client = Client()


def at(day, hour, minute, what):
    global now
    now = datetime(2026, 1, day, hour, minute, tzinfo=CPH).astimezone(UTC)
    print(f"\n── {now.astimezone(CPH):%a %d %b %H:%M}  {what}")


def api(method, path, body=None, token=None):
    kwargs = {"headers": {"Authorization": f"Bearer {token}"}} if token else {}
    if body is not None:
        kwargs |= {"data": json.dumps(body), "content_type": "application/json"}
    r = getattr(client, method)("/api/v1" + path, **kwargs)
    assert r.status_code < 300, f"{method.upper()} {path} -> {r.status_code} {r.content[:300]}"
    return r


def register(name):
    key = base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip("=")
    token = api("post", "/accounts", {"public_key": key, "timezone": "Europe/Copenhagen"}).json()["token"]
    push = f"ExponentPushToken[{name}]"
    names[push] = name
    api("post", "/me/push-token", {"expo_token": push, "platform": "ios"}, token)
    print(f"   {name} registered")
    return token


def show_push(to, title, body, data):
    print(f"   📱 push  → {names[to]}: {title} — {body}")


def job():
    before = len(mail.outbox)
    call_command("run_alerts")
    sent = mail.outbox[before:]
    for m in sent:
        print(f"   ✉️  email → {m.to[0]}: {m.subject}")
        for line in m.body.splitlines():
            if line:
                print(f"        {line}")


def state(token):
    alert = api("get", "/me", token=token).json()["open_alert"]
    print(f"   alert state: {alert['state'] if alert else 'none'}")


def main():
    at(14, 20, 0, "Sara installs the app and picks: every day by 10:00")
    sara = register("Sara")
    me = api("put", "/me/schedule", {"rhythm": "daily", "due_time": "10:00"}, sara).json()
    deadline = datetime.fromisoformat(me["schedule"]["next_deadline"]).astimezone(CPH)
    print(f"   first deadline: {deadline:%a %d %b %H:%M}")

    at(14, 20, 5, "Sara invites Jonas (has the app) and Mum (email only)")
    jonas = register("Jonas")
    t = api("post", "/contacts/invites", {"display_name": "Jonas"}, sara).json()["token"]
    api("post", f"/contacts/invites/{t}/accept", {}, jonas)
    print("   Jonas accepted in the app")
    api("post", "/contacts/invites", {"display_name": "Mum", "email": "mum@example.com"}, sara)
    job()
    url = Outbox.objects.get(template="invite").payload["url"]
    api("post", "/api/v1".join(url.split("/api/v1")[1:]))
    print("   Mum opened the link and confirmed")

    at(15, 8, 12, "Sara taps I'm OK")
    api("post", "/me/checkin", {}, sara)
    job()
    state(sara)

    at(16, 10, 1, "Next morning. Sara hasn't tapped")
    job()
    state(sara)

    at(16, 10, 15, "Still in the 30 minute grace")
    job()
    state(sara)

    at(16, 10, 31, "Grace is over")
    job()
    state(sara)

    at(16, 10, 32, "Cron runs again: nothing is sent twice")
    job()
    state(sara)

    at(16, 10, 40, "Jonas taps I'm on it")
    person = api("get", "/looking-after", token=jonas).json()["people"][0]
    api("post", f"/alerts/{person['alert_id']}/on-it", {}, jonas)
    job()
    state(sara)

    at(16, 11, 5, "Jonas knocks, Sara had overslept. She taps I'm OK")
    api("post", "/me/checkin", {}, sara)
    job()
    state(sara)


setup_test_environment()
old_name = connection.settings_dict["NAME"]
connection.creation.create_test_db(verbosity=0, autoclobber=True)
try:
    with mock.patch("django.utils.timezone.now", lambda: now), mock.patch.object(sender, "send_push", show_push):
        main()
finally:
    connection.creation.destroy_test_db(old_name, verbosity=0)
