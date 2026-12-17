"""Every email and push text, in English and Danish."""

from datetime import datetime
from zoneinfo import ZoneInfo

NOT_EMERGENCY = {
    "en": "OK Today does not contact emergency services. In an emergency call 112 / your local emergency number.",
    "da": "OK Today kontakter ikke alarmcentralen. I en nødsituation: ring 112 / dit lokale alarmnummer.",
}
STOP = {
    "en": "Don't want these emails? Stop them here: {stop_url}",
    "da": "Vil du ikke have disse mails? Stop dem her: {stop_url}",
}

# template -> language -> (subject or push title, body). {since} is a full sentence part, see since().
TEXTS = {
    "verify_recovery": {
        "en": ("Confirm your email for OK Today", "Confirm this address so you can get your account back on a new phone:\n{url}\n\nIf this wasn't you, ignore this email."),
        "da": ("Bekræft din mail til OK Today", "Bekræft adressen, så du kan få din konto tilbage på en ny telefon:\n{url}\n\nVar det ikke dig, så se bort fra denne mail."),
    },
    "invite": {
        "en": ("You've been asked to look after someone on OK Today", "Someone would like you to be told if they miss their daily \"I'm OK\" check-in.\nIf that's fine with you, confirm here (the link works for 7 days):\n{url}\n\nIf you don't know what this is, ignore this email."),
        "da": ("Du er blevet bedt om at holde øje med en på OK Today", "En person vil gerne have, at du får besked, hvis de ikke melder \"Jeg er OK\".\nEr det i orden, så bekræft her (linket virker i 7 dage):\n{url}\n\nVed du ikke, hvad det er, så se bort fra denne mail."),
    },
    "alert": {
        "en": ("Someone you look after has not checked in", "Someone you look after on OK Today {since}.\nPlease check on them. If you think they're in danger, call 112.\nOpen the app for details."),
        "da": ("En, du holder øje med, har ikke meldt sig", "En, du holder øje med på OK Today, {since}.\nSe lige til dem. Tror du, de er i fare, så ring 112.\nÅbn appen for detaljer."),
    },
    "alert_reminder": {
        "en": ("Reminder: still no check-in", "Someone you look after on OK Today {since}, and nobody has said they're on it.\nPlease check on them. If you think they're in danger, call 112.\nThis is the last reminder."),
        "da": ("Påmindelse: stadig intet livstegn", "En, du holder øje med på OK Today, {since}, og ingen har sagt, at de tager sig af det.\nSe lige til dem. Tror du, de er i fare, så ring 112.\nDette er den sidste påmindelse."),
    },
    "on_it": {
        "en": ("Someone is on it", "Another contact is checking on the person you look after on OK Today."),
        "da": ("Nogen tager sig af det", "En anden kontakt ser til den, du holder øje med på OK Today."),
    },
    "on_it_checker": {
        "en": ("Someone is checking on you", "One of your contacts is on it. Tap \"I'm OK\" if you're fine."),
        "da": ("Nogen ser til dig", "En af dine kontakter tager sig af det. Tryk \"Jeg er OK\", hvis alt er i orden."),
    },
    "back_ok": {
        "en": ("They're OK", "Good news: the person you look after on OK Today has been in touch with the app again."),
        "da": ("De er OK", "Godt nyt: den, du holder øje med på OK Today, har meldt sig i appen igen."),
    },
    "grace": {
        "en": ("Tap I'm OK", "Your contacts will be told in 30 min."),
        "da": ("Tryk Jeg er OK", "Dine kontakter får besked om 30 min."),
    },
    "heat": {
        "en": ("It's going to be hot today", "Drink some water, and tap I'm OK once more before 18:00."),
        "da": ("Det bliver varmt i dag", "Husk at drikke vand, og tryk Jeg er OK en gang mere inden kl. 18."),
    },
    "recover": {
        "en": ("Get your OK Today account back", "Open this link on your new phone. It works once, for one hour:\n{url}\n\nIf this wasn't you, ignore this email. Nothing has changed."),
        "da": ("Få din OK Today-konto tilbage", "Åbn linket på din nye telefon. Det virker én gang, i en time:\n{url}\n\nVar det ikke dig, så se bort fra mailen. Intet er ændret."),
    },
    "new_phone": {
        "en": ("New phone", "Someone you look after moved OK Today to a new phone. You'll still be told if they miss a check-in. To see their private note again, ask them for a new invite link."),
        "da": ("Ny telefon", "En, du holder øje med, har flyttet OK Today til en ny telefon. Du får stadig besked, hvis de ikke melder sig. Bed dem om et nyt invitationslink for at se deres private note igen."),
    },
    "contact_new_phone": {
        "en": ("A contact has a new phone", "They'll still be told if you miss a check-in. To share your private note with them again, remove them and send a new invite."),
        "da": ("En kontakt har fået ny telefon", "De får stadig besked, hvis du ikke melder dig. Fjern dem, og send en ny invitation for at dele din private note med dem igen."),
    },
    "contact_left": {
        "en": ("A contact left", "One of your contacts will no longer be told if you miss a check-in. You may want to invite someone else."),
        "da": ("En kontakt er stoppet", "En af dine kontakter får ikke længere besked, hvis du ikke melder dig. Du vil måske invitere en anden."),
    },
    "account_deleted": {
        "en": ("Someone stopped using OK Today", "Someone you looked after on OK Today deleted their account. You won't get alerts about them anymore."),
        "da": ("En person bruger ikke længere OK Today", "En, du holdt øje med på OK Today, har slettet sin konto. Du får ikke flere beskeder om dem."),
    },
}

DAYS = {"en": "Mon Tue Wed Thu Fri Sat Sun".split(), "da": "man. tir. ons. tor. fre. lør. søn.".split()}
MONTHS = {
    "en": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(),
    "da": "jan. feb. mar. apr. maj jun. jul. aug. sep. okt. nov. dec.".split(),
}


def since(last: datetime | None, lang: str, tz: str) -> str:
    if last is None:
        return {"en": "has not checked in yet", "da": "har endnu ikke meldt sig"}[lang]
    t = last.astimezone(ZoneInfo(tz))
    day, month = DAYS[lang][t.weekday()], MONTHS[lang][t.month - 1]
    if lang == "da":
        return f"har ikke meldt sig siden {day} {t.day}. {month} kl. {t:%H.%M}"
    return f"hasn't checked in since {day} {t.day} {month}, {t:%H:%M}"


def render(kind: str, template: str, payload: dict) -> tuple[str, str]:
    lang = payload.get("lang", "en")
    subject, body = TEXTS[template][lang]
    body = body.format(**payload)
    if kind == "email":
        if payload.get("stop_url"):
            body += "\n\n" + STOP[lang].format(**payload)
        body += "\n\n" + NOT_EMERGENCY[lang]
    return subject, body
