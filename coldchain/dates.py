"""Malaysia dates and times.

Every date in the API is a Malaysia date (YYYY-MM-DD), whatever time zone the server runs in.
Malaysia has no daylight saving time, so a Malaysia day is always exactly 24 hours long.
"""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

MALAYSIA = ZoneInfo("Asia/Kuala_Lumpur")


def malaysia_today() -> date:
    """Today's date in Malaysia."""
    return timezone.now().astimezone(MALAYSIA).date()


def malaysia_day_bounds(day: date) -> tuple[datetime, datetime]:
    """When a Malaysia day starts, and when the next one starts."""
    start = datetime.combine(day, time.min, tzinfo=MALAYSIA)
    return start, start + timedelta(days=1)


def malaysia_time(day: date, hour: int, minute: int = 0) -> datetime:
    """A moment given as a Malaysia date and clock time."""
    return datetime.combine(day, time(hour, minute), tzinfo=MALAYSIA)
