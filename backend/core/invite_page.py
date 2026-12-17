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
    links = f'<a class=b data-sep="?" href="oktoday://invite/{escape(token)}">{escape(w["app"])}</a>'
    if settings.DEBUG:
        links += f'<a class=b data-sep="#" href="http://localhost:8081/invite/{escape(token)}">{escape(w["browser"])}</a>'
    # The part after # never reaches this server. It goes straight on to the app.
    links += '<script>if(location.hash)for(const a of document.querySelectorAll("a[data-sep]"))a.href+=a.dataset.sep+location.hash.slice(1)</script>'
    body = f"""<p>{escape(w['intro'])}</p>{links}<p>{escape(w['or'])}</p>{error}
<form method=post><label>{escape(w['email'])}<input name=email type=email required></label><button>{escape(w['send'])}</button></form>"""
    return render(lang, w["title"], body, status=400 if error else 200)


def recover(request, token: str):
    """/recover/<token>: hands the link from the email over to the app. Changes nothing by itself."""
    body = f'''<p>Open this on the phone you want to use. / Åbn på den telefon, du vil bruge.</p>
<a class=b href="oktoday://recover/{escape(token)}">Open in the OK Today app / Åbn i appen</a>'''
    if settings.DEBUG:
        body += f'<a class=b href="http://localhost:8081/recover/{escape(token)}">Open in the browser app (development)</a>'
    return render("en", "Get your account back", body)


def privacy(request):
    body = """
<p>OK Today tells the people you choose if you don't check in.</p>
<h2>What the server stores</h2>
<ul>
<li>A random account id, your language, time zone and check-in times.</li>
<li>Your contacts: the label you gave them, and their email address or app account.</li>
<li>Push tokens, so it can send notifications.</li>
<li>Your recovery email, if you add one.</li>
<li>Your city's coordinates rounded to about 1 km, if you turn on heat mode.</li>
</ul>
<h2>What it can't read</h2>
<p>Your private note and your name as your contacts see it. They are encrypted on your phone for each contact.</p>
<h2>Who else is involved</h2>
<p>Push notifications go through Expo and Apple or Google. Emails go through our email provider. Heat mode asks Open-Meteo for the weather in your city. There are no ads and no analytics.</p>
<h2>Deleting</h2>
<p>Settings &rarr; Delete my account removes your data from the server. Database backups are kept for up to 14 days.</p>
<hr>
<h1 lang="da">Privatliv</h1>
<div lang="da">
<p>OK Today giver dem, du vælger, besked, hvis du ikke melder dig.</p>
<h2>Det gemmer serveren</h2>
<ul>
<li>Et tilfældigt konto-id, dit sprog, din tidszone og hvornår du har meldt dig.</li>
<li>Dine kontakter: navnet, du har givet dem, og deres mail eller app-konto.</li>
<li>Push-nøgler, så den kan sende notifikationer.</li>
<li>Din mail til gendannelse, hvis du tilføjer en.</li>
<li>Din bys koordinater afrundet til ca. 1 km, hvis du slår varme dage til.</li>
</ul>
<h2>Det kan den ikke læse</h2>
<p>Din private note og dit navn, som dine kontakter ser det. De er krypteret på din telefon til hver kontakt.</p>
<h2>Hvem er ellers med</h2>
<p>Notifikationer går gennem Expo og Apple eller Google. Mails går gennem vores mailudbyder. Varme dage spørger Open-Meteo om vejret i din by. Der er ingen reklamer og ingen statistik om dig.</p>
<h2>Sletning</h2>
<p>Indstillinger &rarr; Slet min konto fjerner dine data fra serveren. Backup af databasen gemmes i op til 14 dage.</p>
</div>"""
    return render("en", "Privacy", body)
