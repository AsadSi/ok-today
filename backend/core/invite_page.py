"""/invite/<token>: what a contact sees when they open an invite link or scan the QR code."""

from html import escape

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from . import service
from .models import Contact
from .texts import NOT_EMERGENCY

WORDS = {
    "en": {
        "title": "Will you look after someone?",
        "intro": "Someone would like you to be told if they miss their daily \"I'm OK\" check-in.",
        "app": "Open in the OK Today app",
        "browser": "Open in the browser app (development)",
        "or": "No app? Get an email instead. You won't see their private note.",
        "email": "Your email", "send": "Send me the confirm link",
        "bad_email": "That doesn't look like an email address.",
        "sent_title": "Check your inbox", "sent": "Press the link in the email we sent you to say yes.",
        "gone_title": "This invite doesn't work", "gone": "It has expired or was already used. Ask them for a new one.",
    },
    "da": {
        "title": "Vil du holde øje med en?",
        "intro": "En person vil gerne have, at du får besked, hvis de ikke melder \"Jeg er OK\".",
        "app": "Åbn i OK Today-appen",
        "browser": "Åbn i browser-appen (udvikling)",
        "or": "Ingen app? Få en mail i stedet. Du kan ikke se deres private note.",
        "email": "Din mail", "send": "Send mig bekræftelseslinket",
        "bad_email": "Det ligner ikke en mailadresse.",
        "sent_title": "Tjek din indbakke", "sent": "Tryk på linket i mailen, vi har sendt, for at sige ja.",
        "gone_title": "Invitationen virker ikke", "gone": "Den er udløbet eller allerede brugt. Bed om en ny.",
    },
}


def render(lang: str, title: str, body: str, status=200) -> HttpResponse:
    response = HttpResponse(
        f"""<!doctype html><html lang="{lang}"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>{escape(title)}</title>
<style>body{{font:18px/1.5 system-ui;max-width:28rem;margin:10vh auto;padding:0 1rem;background:#F5F4EE;color:#2E3830}}
a.b,button{{display:block;box-sizing:border-box;width:100%;text-align:center;font:inherit;padding:.75rem;border:0;border-radius:999px;background:#56745F;color:#fff;text-decoration:none;margin:.75rem 0}}
input{{box-sizing:border-box;width:100%;font:inherit;padding:.75rem;border:1px solid #E4EAE0;border-radius:16px}}
small{{display:block;margin-top:2rem;color:#5F6B61}}</style>
<h1>{escape(title)}</h1>{body}<small>{escape(NOT_EMERGENCY[lang])}</small></html>""",
        status=status,
    )
    # The token is in the URL.
    response["Referrer-Policy"] = "no-referrer"
    response["Cache-Control"] = "no-store"
    return response


@require_http_methods(["GET", "POST"])
def invite(request, token: str):
    with transaction.atomic():
        contact = (
            Contact.objects.select_for_update(of=("self",)).select_related("checker")
            .filter(invite_token=token, status="invited", invite_expires_at__gt=timezone.now())
            .first()
        )
        if not contact:
            w = WORDS["en"]
            return render("en", w["gone_title"], f"<p>{w['gone']}</p><p>{WORDS['da']['gone']}</p>", status=404)
        lang = contact.checker.language
        w = WORDS[lang]
        error = ""
        if request.method == "POST":
            email = request.POST.get("email", "").strip().lower()
            try:
                validate_email(email)
            except ValidationError:
                error = f"<p role=alert><b>{escape(w['bad_email'])}</b></p>"
            else:
                service.accept_by_email(contact, email)
                return render(lang, w["sent_title"], f"<p>{escape(w['sent'])}</p>")
    links = f'<a class=b href="oktoday://invite/{escape(token)}">{escape(w["app"])}</a>'
    if settings.DEBUG:
        links += f'<a class=b href="http://localhost:8081/invite/{escape(token)}">{escape(w["browser"])}</a>'
    body = f"""<p>{escape(w['intro'])}</p>{links}<p>{escape(w['or'])}</p>{error}
<form method=post><label>{escape(w['email'])}<input name=email type=email required></label><button>{escape(w['send'])}</button></form>"""
    return render(lang, w["title"], body, status=400 if error else 200)
