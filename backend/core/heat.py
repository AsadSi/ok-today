"""Heat mode: on a forecast 30 °C day, ask for an extra check-in by 18:00 local time."""

import json
import logging
import urllib.request
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import Alert, Schedule
from .service import to_account

log = logging.getLogger(__name__)

HOT = 30.0
CHECK_AT = time(6)
EXTRA_AT = time(18)
# A check-in this close to 18:00 (from noon) counts as the extra one. Earlier ones don't.
COUNTS_FROM = timedelta(hours=6)


def max_today(lat, lon) -> float:
    url = f"{settings.OPEN_METEO_URL}?latitude={lat}&longitude={lon}&daily=temperature_2m_max&timezone=auto"
    with urllib.request.urlopen(url, timeout=5) as response:
        return float(json.load(response)["daily"]["temperature_2m_max"][0])


def after_checkin(schedule: Schedule, now: datetime):
    """Call after a check-in has set next_deadline: keeps or clears today's extra deadline."""
    extra = schedule.heat_deadline
    if extra and now < extra - COUNTS_FROM:
        schedule.next_deadline = min(schedule.next_deadline, extra)
    else:
        schedule.heat_deadline = None


def run():
    now = timezone.now()
    forecasts = {}
    candidates = (
        Schedule.objects.filter(heat_mode=True, city_lat__isnull=False, city_lon__isnull=False)
        # Without push we couldn't tell them about the extra deadline, and it would be a false alarm.
        .filter(account__push_tokens__isnull=False)
        .select_related("account")
        .distinct()
    )
    for schedule in candidates:
        local = now.astimezone(ZoneInfo(schedule.account.timezone))
        today = local.date()
        if schedule.heat_checked_on == today or not CHECK_AT <= local.time() < time(15):
            continue
        city = (schedule.city_lat, schedule.city_lon)
        if city not in forecasts:
            try:
                forecasts[city] = max_today(*city)
            except Exception as e:
                log.warning("heat forecast failed (%s)", type(e).__name__)
                forecasts[city] = None
        if forecasts[city] is None:
            continue  # try again next minute
        with transaction.atomic():
            s = Schedule.objects.select_for_update(skip_locked=True).filter(pk=schedule.pk).first()
            if not s or s.heat_checked_on == today or not s.heat_mode:
                continue
            s.heat_checked_on = today
            extra = datetime.combine(today, EXTRA_AT, tzinfo=local.tzinfo).astimezone(UTC)
            paused = s.paused_until and s.paused_until > now
            busy = Alert.objects.filter(checker_id=s.account_id, state__in=Alert.OPEN).exists()
            if forecasts[city] >= HOT and not paused and not busy and now < extra < s.next_deadline:
                s.next_deadline = s.heat_deadline = extra
                to_account(schedule.account, "heat")
            s.save()
