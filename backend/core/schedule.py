"""Deadline maths. Pure functions: no database, no clock. All results are aware UTC datetimes."""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

GRACE = timedelta(minutes=30)
MIN_AFTER_CHECKIN = timedelta(hours=12)


def _at(day: date, due_time: time, zone: ZoneInfo) -> datetime:
    # fold=0: a time that happens twice (clocks go back) means the first one, and a
    # time that doesn't exist (clocks go forward) lands just after the jump.
    return datetime.combine(day, due_time.replace(fold=0), tzinfo=zone).astimezone(UTC)


def next_deadline(after: datetime, rhythm: str, due_time: time, tz: str) -> datetime:
    """The next local `due_time` strictly after `after`, plus one more day for every_2_days."""
    if after.tzinfo is None:
        raise ValueError("`after` must be timezone-aware")
    zone = ZoneInfo(tz)
    after = after.astimezone(UTC)
    day = after.astimezone(zone).date()
    while _at(day, due_time, zone) <= after:
        day += timedelta(days=1)
    if rhythm == "every_2_days":
        day += timedelta(days=1)
    return _at(day, due_time, zone)


def deadline_after_checkin(now: datetime, rhythm: str, due_time: time, tz: str) -> datetime:
    """Like next_deadline, but skips to the following due time if that one is under 12 h away."""
    deadline = next_deadline(now, rhythm, due_time, tz)
    if deadline - now < MIN_AFTER_CHECKIN:
        deadline = next_deadline(now + MIN_AFTER_CHECKIN, "daily", due_time, tz)
    return deadline
