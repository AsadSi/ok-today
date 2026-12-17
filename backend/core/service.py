"""State changes and the messages they cause.

Locking rule: anything that changes a checker's deadline or alert state first locks that
checker's Schedule row. That is what keeps a check-in and the alert job from interleaving.
"""

from django.conf import settings
from django.core import signing
from django.utils import timezone

from .models import Alert, Contact, Outbox, Schedule
from .texts import since


def link(path: str, salt: str, data: dict) -> str:
    return f"{settings.PUBLIC_URL}/api/v1/email/{path}/{signing.dumps(data, salt=salt)}"


def to_account(account, template: str, alert=None, email=False, **payload):
    payload["lang"] = account.language
    rows = [
        Outbox(kind="push", to=t.expo_token, template=template, payload=payload, alert=alert)
        for t in account.push_tokens.all()
    ]
    if email and account.recovery_email and account.recovery_email_verified:
        rows.append(Outbox(kind="email", to=account.recovery_email, template=template, payload=payload, alert=alert))
    Outbox.objects.bulk_create(rows)


def to_contact(contact, template: str, alert=None, with_since=False):
    # An email-only contact has no language or time zone of their own: use the checker's.
    person = contact.contact_account or contact.checker

    def payload():
        p = {"lang": person.language}
        if with_since:
            last = contact.checker.checkins.order_by("-at").values_list("at", flat=True).first()
            p["since"] = since(last, person.language, person.timezone)
        if alert:
            p["alert_id"] = str(alert.id)
        return p

    rows = []
    if contact.contact_account:
        rows += [
            Outbox(kind="push", to=t.expo_token, template=template, payload=payload(), alert=alert)
            for t in contact.contact_account.push_tokens.all()
        ]
    if contact.email and contact.email_verified:
        stop = link("stop", "stop", {"c": str(contact.id)})
        rows.append(Outbox(kind="email", to=contact.email, template=template, payload=payload() | {"stop_url": stop}, alert=alert))
    Outbox.objects.bulk_create(rows)


def accept_by_email(contact, email: str):
    """Uses up the invite and emails a confirm link. The contact stays inactive until they press it."""
    contact.email = email
    contact.invite_token = None
    contact.save()
    url = link("verify", "verify", {"c": str(contact.id), "e": email})
    Outbox.objects.create(kind="email", to=email, template="invite", payload={"lang": contact.checker.language, "url": url})


def lock_schedule(account_id):
    return Schedule.objects.select_for_update().filter(account_id=account_id).first()


def resolve_open_alert(account_id):
    """Call with the Schedule row locked. Closes the open alert, if any, and tells whoever was alerted."""
    alert = Alert.objects.filter(checker_id=account_id, state__in=Alert.OPEN).first()
    if not alert:
        return
    alert.state = "resolved"
    alert.resolved_at = timezone.now()
    alert.save(update_fields=["state", "resolved_at"])
    # Anything about this alert that hasn't gone out yet is now wrong.
    alert.messages.filter(sent_at=None).delete()
    for contact in alert.notified.filter(status="active").select_related("contact_account", "checker"):
        to_contact(contact, "back_ok")


def remove_contact(contact, tell_checker: bool):
    contact.status = "removed"
    contact.invite_token = None
    contact.email = None
    contact.email_verified = False
    contact.save()
    contact.notes.all().delete()
    if tell_checker:
        to_account(contact.checker, "contact_left", email=True)
