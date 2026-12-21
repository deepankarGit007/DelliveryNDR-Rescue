"""Which delivery slots can still be offered. All times are IST."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Optional

SLOT_ORDER = ("morning", "afternoon", "evening")
# Hour after which today's slot is too close to book. An assumption, see docs/discovery.md.
LAST_HOUR = {"morning": 10, "afternoon": 14, "evening": 18}
DAYS_AHEAD = 3


def open_slots(day: date, now: datetime) -> list[str]:
    ahead = (day - now.date()).days
    if not 0 <= ahead <= DAYS_AHEAD or day.weekday() == 6:
        return []
    return [s for s in SLOT_ORDER if ahead > 0 or now.hour < LAST_HOUR[s]]


def open_days(now: datetime) -> list[date]:
    days = [now.date() + timedelta(days=i) for i in range(DAYS_AHEAD + 1)]
    return [d for d in days if open_slots(d, now)]


def nearest(day: date, slot: Optional[str], now: datetime) -> tuple[date, Optional[str]]:
    """The closest day that works, later rather than earlier, keeping the slot if possible."""
    days = [d for d in open_days(now) if not slot or slot in open_slots(d, now)]
    return min(days, key=lambda d: (abs((d - day).days), d < day)), slot
