import base64
import binascii
import uuid
from datetime import datetime, time, timedelta
from html import escape
from typing import Literal
from zoneinfo import available_timezones

from django.conf import settings
from django.core import signing
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, connection, transaction
from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from ninja import NinjaAPI, Schema
from ninja.errors import HttpError
from ninja.security import HttpBearer
from pydantic import AwareDatetime, Field

from . import heat, service
from .models import Account, Alert, CheckIn, Contact, EncryptedNote, Outbox, PushToken, Schedule, hash_token, new_token
from .schedule import deadline_after_checkin, next_deadline

MAX_CONTACTS = 5
INVITE_TTL = timedelta(days=7)
CHECKINS_PER_HOUR = 30
INVITES_PER_DAY = 10
VERIFY_EMAILS_PER_HOUR = 5


class TokenAuth(HttpBearer):
    def authenticate(self, request, token: str):
        return Account.objects.filter(token_hash=hash_token(token)).first()


api = NinjaAPI(title="OK Today", version="1", docs_url=None, openapi_url=None, auth=TokenAuth())


def b64decode(value: str) -> bytes:
    try:
        return base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
    except (binascii.Error, ValueError):
        raise HttpError(400, "Invalid base64") from None


def b64encode(value) -> str:
    return base64.urlsafe_b64encode(bytes(value)).rstrip(b"=").decode()


def clean_email(value: str) -> str:
    value = value.strip().lower()
    try:
        validate_email(value)
    except ValidationError:
        raise HttpError(400, "Invalid email") from None
    return value


def clean_timezone(value: str) -> str:
    if value not in available_timezones():
        raise HttpError(400, "Unknown time zone")
    return value


Language = Literal["en", "da"]


class AccountIn(Schema):
    public_key: str = Field(max_length=64)
    language: Language = "en"
    timezone: str = Field(max_length=64)


class AccountCreated(Schema):
    id: uuid.UUID
    token: str


class City(Schema):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class ScheduleIn(Schema):
    rhythm: Literal["daily", "every_2_days"]
    due_time: time
    heat_mode: bool = False
    city: City | None = None
    language: Language | None = None
    timezone: str | None = Field(None, max_length=64)


class PauseIn(Schema):
    until: AwareDatetime


class CheckInIn(Schema):
    source: Literal["app", "notification", "widget"] = "app"


class PushTokenIn(Schema):
    expo_token: str = Field(max_length=255, pattern=r"^Expo(nent)?PushToken\[.+\]$")
    platform: Literal["ios", "android"]


class EmailIn(Schema):
    email: str = Field(max_length=254)


class InviteIn(Schema):
    display_name: str = Field(min_length=1, max_length=60)
    email: str | None = Field(None, max_length=254)


class AcceptIn(Schema):
    email: str | None = Field(None, max_length=254)
    proof: str = Field("", max_length=64)


class NoteIn(Schema):
    kind: Literal["name", "note"]
    ciphertext: str = Field(min_length=1, max_length=20_000)
    nonce: str = Field(max_length=64)
    sender_pubkey: str = Field(max_length=64)


@api.get("/health", auth=None)
def health(request):
    # Touches the database, so an uptime check also notices a dead Postgres.
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return {"ok": True}


@api.post("/accounts", auth=None, response={201: AccountCreated})
def register(request, data: AccountIn):
    key = b64decode(data.public_key)
    if len(key) != 32:
        raise HttpError(400, "public_key must be 32 bytes, base64url")
    token = new_token()
    try:
        with transaction.atomic():
            account = Account.objects.create(
                public_key=key, token_hash=hash_token(token), language=data.language, timezone=clean_timezone(data.timezone)
            )
    except IntegrityError:
        raise HttpError(409, "This key is already registered") from None
    return 201, {"id": account.id, "token": token}


@api.delete("/accounts/me", response={204: None})
def delete_account(request):
    me = request.auth
    with transaction.atomic():
        service.lock_schedule(me.id)
        contacts = list(me.contacts.filter(status="active").select_related("contact_account", "checker"))
        for contact in contacts:
            service.to_contact(contact, "account_deleted")
        for row in me.contact_of.exclude(status="removed").select_related("checker"):
            service.remove_contact(row, tell_checker=True)
        addresses = [t.expo_token for t in me.push_tokens.all()]
        if me.recovery_email:
            addresses.append(me.recovery_email)
        Outbox.objects.filter(to__in=addresses).delete()
        me.delete()
    return 204, None


def schedule_out(s: Schedule | None):
    if not s:
        return None
    return {
        "rhythm": s.rhythm,
        "due_time": s.due_time.strftime("%H:%M"),
        "next_deadline": s.next_deadline,
        "paused_until": s.paused_until,
        "heat_mode": s.heat_mode,
        "city": {"lat": float(s.city_lat), "lon": float(s.city_lon)} if s.city_lat is not None else None,
    }


def notes_out(contact: Contact):
    return [
        {"kind": n.kind, "ciphertext": b64encode(n.ciphertext), "nonce": b64encode(n.nonce),
         "sender_pubkey": b64encode(n.sender_pubkey), "updated_at": n.updated_at}
        for n in contact.notes.all()
    ]


def me_out(account: Account):
    account.refresh_from_db()
    alert = account.alerts.filter(state__in=Alert.OPEN).first()
    last = account.checkins.order_by("-at").first()
    return {
        "id": account.id,
        "language": account.language,
        "timezone": account.timezone,
        "recovery_email": account.recovery_email,
        "recovery_email_verified": account.recovery_email_verified,
        "schedule": schedule_out(Schedule.objects.filter(account=account).first()),
        "last_checkin": last.at if last else None,
        "contacts": [
            {
                "id": c.id,
                "display_name": c.display_name_for_checker,
                "status": c.status,
                "has_app": c.contact_account is not None,
                "public_key": b64encode(c.contact_account.public_key) if c.contact_account else None,
                "key_proof": c.key_proof,
                "notes": notes_out(c),
            }
            for c in account.contacts.exclude(status="removed")
            .exclude(status="invited", invite_expires_at__lte=timezone.now())
            .select_related("contact_account")
            .order_by("created_at")
        ],
        "open_alert": {"id": alert.id, "state": alert.state, "deadline": alert.deadline} if alert else None,
    }


@api.get("/me")
def get_me(request):
    return me_out(request.auth)


@api.put("/me/schedule")
def put_schedule(request, data: ScheduleIn):
    me = request.auth
    with transaction.atomic():
        Account.objects.select_for_update().get(pk=me.pk)
        s = service.lock_schedule(me.id)
        now = timezone.now()
        changed = s is None or (s.rhythm, s.due_time) != (data.rhythm, data.due_time)
        if data.language:
            me.language = data.language
        if data.timezone:
            changed = changed or data.timezone != me.timezone
            me.timezone = clean_timezone(data.timezone)
        me.save(update_fields=["language", "timezone"])
        due = data.due_time.replace(second=0, microsecond=0, tzinfo=None)
        if s is None:
            s = Schedule(account=me, next_deadline=deadline_after_checkin(now, data.rhythm, due, me.timezone))
        elif changed:
            paused = s.paused_until and s.paused_until > now
            missed = s.next_deadline <= now and not paused
            # A deadline that has already passed stays put: editing settings is not a check-in.
            if paused:
                s.next_deadline = next_deadline(s.paused_until, data.rhythm, due, me.timezone)
            elif not missed:
                s.next_deadline = deadline_after_checkin(now, data.rhythm, due, me.timezone)
        if s.heat_deadline and not data.heat_mode:
            if s.next_deadline == s.heat_deadline and s.next_deadline > now:
                s.next_deadline = deadline_after_checkin(now, data.rhythm, due, me.timezone)
            s.heat_deadline = None
        s.rhythm, s.due_time, s.heat_mode = data.rhythm, due, data.heat_mode
        s.city_lat = round(data.city.lat, 2) if data.city else None
        s.city_lon = round(data.city.lon, 2) if data.city else None
        s.save()
    return me_out(me)


@api.post("/me/pause")
def pause(request, data: PauseIn):
    me = request.auth
    now = timezone.now()
    if not now < data.until <= now + timedelta(days=366):
        raise HttpError(400, "until must be in the future, within a year")
    with transaction.atomic():
        s = service.lock_schedule(me.id)
        if not s:
            raise HttpError(409, "Set up a schedule first")
        s.paused_until = data.until
        s.heat_deadline = None
        s.next_deadline = next_deadline(data.until, s.rhythm, s.due_time, me.timezone)
        s.save()
        service.resolve_open_alert(me.id)
    return me_out(me)


@api.delete("/me/pause")
def unpause(request):
    me = request.auth
    with transaction.atomic():
        s = service.lock_schedule(me.id)
        now = timezone.now()
        if s and s.paused_until:
            if s.paused_until > now:
                s.next_deadline = deadline_after_checkin(now, s.rhythm, s.due_time, me.timezone)
            s.paused_until = None
            s.save()
    return me_out(me)


@api.post("/me/checkin")
def checkin(request, data: CheckInIn):
    me = request.auth
    with transaction.atomic():
        s = service.lock_schedule(me.id)
        if not s:
            raise HttpError(409, "Set up a schedule first")
        now = timezone.now()
        recent = me.checkins.filter(at__gt=now - timedelta(hours=1)).count()
        # Never rate-limit the tap that would call off an alert.
        if recent >= CHECKINS_PER_HOUR and not me.alerts.filter(state__in=Alert.OPEN).exists():
            raise HttpError(429, "Too many check-ins, try again later")
        CheckIn.objects.create(account=me, at=now, source=data.source)
        if s.paused_until and s.paused_until > now:
            s.next_deadline = next_deadline(s.paused_until, s.rhythm, s.due_time, me.timezone)
        else:
            s.next_deadline = deadline_after_checkin(now, s.rhythm, s.due_time, me.timezone)
            heat.after_checkin(s, now)
        s.save()
        service.resolve_open_alert(me.id)
    return me_out(me)


@api.post("/me/push-token", response={204: None})
def push_token(request, data: PushTokenIn):
    PushToken.objects.update_or_create(expo_token=data.expo_token, defaults={"account": request.auth, "platform": data.platform})
    return 204, None


@api.post("/me/recovery-email", response={204: None})
def recovery_email(request, data: EmailIn):
    me = request.auth
    email = clean_email(data.email)
    with transaction.atomic():
        Account.objects.select_for_update().get(pk=me.pk)
        sent = Outbox.objects.filter(
            template="verify_recovery", payload__account=str(me.id), created_at__gt=timezone.now() - timedelta(hours=1)
        ).count()
        if sent >= VERIFY_EMAILS_PER_HOUR:
            raise HttpError(429, "Too many emails, try again later")
        me.recovery_email, me.recovery_email_verified, me.recovery_email_verified_at = email, False, None
        me.save(update_fields=["recovery_email", "recovery_email_verified", "recovery_email_verified_at"])
        url = service.link("verify", "verify", {"a": str(me.id), "e": email})
        Outbox.objects.create(kind="email", to=email, template="verify_recovery", payload={"lang": me.language, "url": url, "account": str(me.id)})
    return 204, None


class RecoverIn(Schema):
    token: str = Field(max_length=512)
    public_key: str = Field(max_length=64)


@api.post("/recovery/start", auth=None, response={204: None})
def recovery_start(request, data: EmailIn):
    email = clean_email(data.email)
    account = (
        Account.objects.filter(recovery_email=email, recovery_email_verified=True).order_by("-recovery_email_verified_at").first()
    )
    # Always the same answer, so this can't be used to find out who has an account.
    if account:
        with transaction.atomic():
            Account.objects.select_for_update().filter(pk=account.pk).first()
            recent = Outbox.objects.filter(template="recover", to=email, created_at__gt=timezone.now() - timedelta(hours=1))
            if recent.count() < 3:
                token = signing.dumps({"a": str(account.id), "h": account.token_hash[:16]}, salt="recover")
                Outbox.objects.create(kind="email", to=email, template="recover", payload={"lang": account.language, "url": f"{settings.PUBLIC_URL}/recover/{token}"})
    return 204, None


@api.post("/recovery/finish", auth=None)
def recovery_finish(request, data: RecoverIn):
    key = b64decode(data.public_key)
    if len(key) != 32:
        raise HttpError(400, "public_key must be 32 bytes, base64url")
    gone = HttpError(404, "This link has expired or was already used")
    try:
        claim = signing.loads(data.token, salt="recover", max_age=timedelta(hours=1))
    except signing.BadSignature:
        raise gone from None
    with transaction.atomic():
        service.lock_schedule(claim["a"])
        account = Account.objects.select_for_update().filter(id=claim["a"]).first()
        # The old token's hash is part of the link, so a link works once.
        if not account or account.token_hash[:16] != claim["h"]:
            raise gone
        token = new_token()
        account.public_key, account.token_hash = key, hash_token(token)
        try:
            with transaction.atomic():
                account.save(update_fields=["public_key", "token_hash"])
        except IntegrityError:
            raise HttpError(409, "This key is already registered") from None
        account.push_tokens.all().delete()
        # Notes to and from the old key can't be read anymore, and the old proofs mean nothing.
        mine = account.contacts.filter(status="active", contact_account__isnull=False)
        theirs = account.contact_of.filter(status="active")
        EncryptedNote.objects.filter(Q(contact__in=mine) | Q(contact__in=theirs)).delete()
        for contact in mine.select_related("contact_account", "checker"):
            service.to_contact(contact, "new_phone")
        for contact in theirs.select_related("checker"):
            service.to_account(contact.checker, "contact_new_phone", email=True)
        mine.update(key_proof="")
        theirs.update(key_proof="")
    return {"token": token}


@api.post("/contacts/invites", response={201: dict})
def create_invite(request, data: InviteIn):
    me = request.auth
    email = clean_email(data.email) if data.email else None
    now = timezone.now()
    with transaction.atomic():
        Account.objects.select_for_update().get(pk=me.pk)
        if me.contacts.filter(created_at__gt=now - timedelta(days=1)).count() >= INVITES_PER_DAY:
            raise HttpError(429, "Too many invites today, try again tomorrow")
        if me.contacts.filter(Q(status="active") | Q(status="invited", invite_expires_at__gt=now)).count() >= MAX_CONTACTS:
            raise HttpError(409, f"You can have {MAX_CONTACTS} contacts at most")
        token = new_token()
        contact = Contact.objects.create(
            checker=me, display_name_for_checker=data.display_name, email=email,
            invite_token=token, invite_expires_at=now + INVITE_TTL,
        )
        if email:
            url = service.link("verify", "verify", {"c": str(contact.id), "e": email})
            Outbox.objects.create(kind="email", to=email, template="invite", payload={"lang": me.language, "url": url})
    return 201, {"invite_url": f"{settings.PUBLIC_URL}/invite/{token}", "token": token, "contact_id": contact.id}


@api.get("/contacts/invites/{token}")
def peek_invite(request, token: str):
    contact = (
        Contact.objects.select_related("checker")
        .filter(invite_token=token, status="invited", invite_expires_at__gt=timezone.now())
        .first()
    )
    if not contact:
        raise HttpError(404, "This invite has expired or was already used")
    return {"public_key": b64encode(contact.checker.public_key)}


@api.post("/contacts/invites/{token}/accept", auth=None)
def accept_invite(request, token: str, data: AcceptIn):
    email = clean_email(data.email) if data.email else None
    account = None
    if not email:
        header = request.headers.get("Authorization", "")
        account = TokenAuth().authenticate(request, header.removeprefix("Bearer ")) if header.startswith("Bearer ") else None
        if not account:
            raise HttpError(401, "Sign the request or give an email")
    with transaction.atomic():
        contact = (
            Contact.objects.select_for_update()
            .filter(invite_token=token, status="invited", invite_expires_at__gt=timezone.now())
            .first()
        )
        if not contact:
            raise HttpError(404, "This invite has expired or was already used")
        if account:
            if account.id == contact.checker_id:
                raise HttpError(400, "You can't be your own contact")
            if Contact.objects.filter(checker_id=contact.checker_id, contact_account=account, status="active").exists():
                raise HttpError(409, "You already look after this person")
            contact.contact_account, contact.status = account, "active"
            contact.email, contact.email_verified = None, False
            contact.key_proof = data.proof
            contact.invite_token = None
            contact.save()
        else:
            service.accept_by_email(contact, email)
    return {"status": contact.status, "contact_id": contact.id}


@api.delete("/contacts/{contact_id}", response={204: None})
def delete_contact(request, contact_id: uuid.UUID):
    me = request.auth
    with transaction.atomic():
        contact = (
            Contact.objects.select_for_update()
            .filter(Q(checker=me) | Q(contact_account=me), id=contact_id)
            .exclude(status="removed")
            .first()
        )
        if not contact:
            raise HttpError(404, "Contact not found")
        service.remove_contact(contact, tell_checker=contact.checker_id != me.id)
    return 204, None


@api.put("/contacts/{contact_id}/notes", response={204: None})
def put_note(request, contact_id: uuid.UUID, data: NoteIn):
    me = request.auth
    ciphertext, nonce, sender = b64decode(data.ciphertext), b64decode(data.nonce), b64decode(data.sender_pubkey)
    if len(nonce) != 24:
        raise HttpError(400, "nonce must be 24 bytes")
    if sender != bytes(me.public_key):
        raise HttpError(400, "sender_pubkey must be your own key")
    contact = Contact.objects.filter(id=contact_id, checker=me, status="active", contact_account__isnull=False).first()
    if not contact:
        raise HttpError(404, "Contact not found, or they don't use the app")
    EncryptedNote.objects.update_or_create(
        contact=contact, kind=data.kind, defaults={"checker": me, "ciphertext": ciphertext, "nonce": nonce, "sender_pubkey": sender}
    )
    return 204, None


@api.get("/looking-after")
def looking_after(request):
    now = timezone.now()
    out = []
    rows = request.auth.contact_of.filter(status="active").select_related("checker").order_by("created_at")
    for c in rows:
        s = Schedule.objects.filter(account_id=c.checker_id).first()
        alert = Alert.objects.filter(checker_id=c.checker_id, state__in=Alert.OPEN).first()
        last = CheckIn.objects.filter(account_id=c.checker_id).order_by("-at").first()
        if alert and alert.state == "alerted":
            status = "missed"
        elif alert and alert.state == "handled":
            status = "on_it"
        elif s and s.paused_until and s.paused_until > now:
            status = "paused"
        elif alert or (s and s.next_deadline - now <= timedelta(hours=3)):
            status = "due_soon"
        else:
            status = "ok"
        out.append({
            "contact_id": c.id,
            "public_key": b64encode(c.checker.public_key),
            "status": status,
            "last_checkin": last.at if last else None,
            "alert_id": alert.id if alert and alert.state != "grace" else None,
            "notes": notes_out(c),
        })
    return {"people": out}


@api.post("/alerts/{alert_id}/on-it")
def on_it(request, alert_id: uuid.UUID):
    me = request.auth
    with transaction.atomic():
        alert = Alert.objects.filter(id=alert_id).first()
        contact = alert and alert.notified.filter(contact_account=me, status="active").first()
        if not contact:
            raise HttpError(404, "Alert not found")
        service.lock_schedule(alert.checker_id)
        alert.refresh_from_db()
        if alert.state == "alerted":
            alert.state, alert.handled_by, alert.handled_at = "handled", contact, timezone.now()
            alert.save(update_fields=["state", "handled_by", "handled_at"])
            alert.messages.filter(sent_at=None, template="alert_reminder").delete()
            for other in alert.notified.filter(status="active").exclude(id=contact.id).select_related("contact_account", "checker"):
                service.to_contact(other, "on_it", alert=alert)
            service.to_account(alert.checker, "on_it_checker", alert=alert)
    return {"state": alert.state}


# Links in emails. GET only shows a button: mail scanners open links on their own,
# and must not be able to confirm an address or unsubscribe a contact.


def page(title: str, text: str, button: str | None = None, status=200) -> HttpResponse:
    form = f'<form method="post"><button>{escape(button)}</button></form>' if button else ""
    return HttpResponse(
        f"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<meta name="referrer" content="no-referrer"><title>{escape(title)}</title>
<style>body{{font:18px/1.5 system-ui;max-width:28rem;margin:15vh auto;padding:0 1rem}}
button{{font:inherit;padding:.75rem 1.5rem;border:0;border-radius:999px;background:#56745F;color:#fff}}</style>
<h1>{escape(title)}</h1><p>{escape(text)}</p>{form}""",
        status=status,
    )


def bad_link():
    return page("This link doesn't work", "It may have expired or already been used. / Linket er udløbet eller allerede brugt.", status=404)


def read_verify(token: str):
    try:
        data = signing.loads(token, salt="verify", max_age=INVITE_TTL)
    except signing.BadSignature:
        return None, None
    if "a" in data:
        account = Account.objects.filter(id=data["a"], recovery_email=data["e"], recovery_email_verified=False).first()
        return ("account", account) if account else (None, None)
    contact = Contact.objects.filter(
        id=data["c"], email=data["e"], status="invited", contact_account=None, invite_expires_at__gt=timezone.now()
    ).first()
    return ("contact", contact) if contact else (None, None)


@api.get("/email/verify/{token}", auth=None)
def verify_page(request, token: str):
    kind, _ = read_verify(token)
    if not kind:
        return bad_link()
    if kind == "account":
        return page("Confirm your email", "Bekræft din mail til OK Today.", "Confirm / Bekræft")
    return page("Look after someone on OK Today", "You'll get an email if they miss a check-in. / Du får en mail, hvis de ikke melder sig.", "Yes, that's fine / Ja, det er fint")


@api.post("/email/verify/{token}", auth=None)
def verify_confirm(request, token: str):
    kind, obj = read_verify(token)
    if not kind:
        return bad_link()
    if kind == "account":
        obj.recovery_email_verified, obj.recovery_email_verified_at = True, timezone.now()
        obj.save(update_fields=["recovery_email_verified", "recovery_email_verified_at"])
    else:
        obj.status, obj.email_verified, obj.invite_token = "active", True, None
        obj.save(update_fields=["status", "email_verified", "invite_token"])
    return page("Thank you / Tak", "You can close this page. / Du kan lukke siden.")


def read_stop(token: str):
    try:
        data = signing.loads(token, salt="stop")
    except signing.BadSignature:
        return None
    return Contact.objects.filter(id=data["c"]).select_related("checker").first()


@api.get("/email/stop/{token}", auth=None)
def stop_page(request, token: str):
    if not read_stop(token):
        return bad_link()
    return page("Stop these emails?", "You won't be told if this person misses a check-in. / Du får ikke besked, hvis personen ikke melder sig.", "Stop")


@api.post("/email/stop/{token}", auth=None)
def stop_confirm(request, token: str):
    with transaction.atomic():
        contact = read_stop(token)
        if not contact:
            return bad_link()
        if contact.status != "removed":
            service.remove_contact(contact, tell_checker=True)
    return page("Done / Færdig", "You won't get more emails about this person. / Du får ikke flere mails om personen.")
