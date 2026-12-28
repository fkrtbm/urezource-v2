"""Provider availability: weekly hours and days off, plus overlap checks, applied when a booking is requested.

No weekly hours means open any time. Days off apply to services and rentals; weekly hours apply to services only.
Times are read in the provider's own time zone. A service booking must fit entirely inside the day's hours, and it
can't overlap another accepted booking for the same seller. Services with no length set count as 60 minutes.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import HTTPException

from core import db, as_utc, logger

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
LABEL = {"mon": "Mon", "tue": "Tue", "wed": "Wed", "thu": "Thu", "fri": "Fri", "sat": "Sat", "sun": "Sun"}
DEFAULT_TZ = "America/Toronto"
ZONES = {"America/St_Johns": "Newfoundland", "America/Halifax": "Atlantic", "America/Toronto": "Eastern",
         "America/Winnipeg": "Central", "America/Regina": "Saskatchewan", "America/Edmonton": "Mountain",
         "America/Vancouver": "Pacific"}
MAX_DAYS_OFF = 90
DEFAULT_MINUTES = 60
MAX_MINUTES = 720
# Accepted bookings hold their time. Unanswered requests don't.
BLOCKING = ("confirmed", "paid", "awaiting_release", "releasing", "disputed")
_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def empty() -> dict:
    return {"tz": DEFAULT_TZ, "weekly": {}, "days_off": []}


def minutes_for(listing: dict) -> int:
    """How long a service takes. Older listings without a length count as one hour."""
    try:
        n = int(listing.get("duration_minutes") or DEFAULT_MINUTES)
    except (TypeError, ValueError):
        return DEFAULT_MINUTES
    return n if 15 <= n <= MAX_MINUTES else DEFAULT_MINUTES


def _mins(hhmm: str) -> int:
    return int(hhmm[:2]) * 60 + int(hhmm[3:])


def _fmt(hhmm: str) -> str:
    h, m = int(hhmm[:2]), hhmm[3:]
    return f"{(h % 12) or 12}:{m} {'AM' if h < 12 else 'PM'}"


def clean(raw: dict) -> dict:
    """Validates what a provider sends and returns the schedule to store."""
    tz = raw.get("tz") or DEFAULT_TZ
    if tz not in ZONES:
        raise HTTPException(400, "Choose a Canadian time zone from the list")
    weekly = {}
    for day, win in (raw.get("weekly") or {}).items():
        if day not in DAYS or not isinstance(win, dict):
            raise HTTPException(400, "Unknown day in your hours")
        start, end = str(win.get("start", "")), str(win.get("end", ""))
        if not (_HHMM.match(start) and _HHMM.match(end)):
            raise HTTPException(400, f"{LABEL[day]}: use 24-hour times like 09:00 and 17:00")
        if start >= end:
            raise HTTPException(400, f"{LABEL[day]}: the end time must be after the start time")
        weekly[day] = {"start": start, "end": end}
    off = set()
    today = date.today()
    for d in raw.get("days_off") or []:
        try:
            parsed = date.fromisoformat(str(d))
        except ValueError:
            raise HTTPException(400, "Days off must look like 2027-01-15")
        if parsed >= today:
            off.add(parsed.isoformat())
    if len(off) > MAX_DAYS_OFF:
        raise HTTPException(400, f"You can add up to {MAX_DAYS_OFF} days off")
    return {"tz": tz, "weekly": weekly, "days_off": sorted(off)}


def describe(av: dict) -> str:
    groups: list = []
    for day in DAYS:
        w = (av.get("weekly") or {}).get(day)
        if not w:
            continue
        key = (w["start"], w["end"])
        for g in groups:
            if g[0] == key:
                g[1].append(day)
                break
        else:
            groups.append((key, [day]))
    parts = [f"{', '.join(LABEL[d] for d in days)} {_fmt(s)} to {_fmt(e)}" for (s, e), days in groups]
    tz = av.get("tz") or DEFAULT_TZ
    return "; ".join(parts) + f" ({ZONES.get(tz, tz)} time)"


def assert_bookable(provider: dict, listing_type: str, start_at: datetime, start_date, end_date,
                    minutes: int = DEFAULT_MINUTES) -> None:
    """Raises 400 if the requested time or dates fall outside the provider's availability."""
    av = provider.get("availability") or {}
    weekly = av.get("weekly") or {}
    off = set(av.get("days_off") or [])
    if not weekly and not off:
        return
    if listing_type == "rental":
        if off and start_date and end_date:
            day, last, n = date.fromisoformat(start_date), date.fromisoformat(end_date), 0
            while day <= last and n < 400:
                if day.isoformat() in off:
                    raise HTTPException(400, "The seller isn't available on one of those days. Try different dates.")
                day += timedelta(days=1)
                n += 1
        return
    tz = av.get("tz") or DEFAULT_TZ
    try:
        zone = ZoneInfo(tz)
    except Exception as e:
        logger.warning(f"availability check skipped, time zone {tz} unavailable: {e}")
        return
    local = start_at.astimezone(zone)
    if local.date().isoformat() in off:
        raise HTTPException(400, "The seller isn't available on that day. Pick another day.")
    if weekly:
        window = weekly.get(DAYS[local.weekday()])
        minute = local.hour * 60 + local.minute
        hours = describe({'tz': tz, 'weekly': weekly})
        if not window or not (_mins(window["start"]) <= minute < _mins(window["end"])):
            raise HTTPException(400, f"That time is outside the seller's hours: {hours}.")
        if minute + minutes > _mins(window["end"]):
            raise HTTPException(400, f"This takes {minutes} minutes, so it would run past the seller's closing time. Pick an earlier time. Seller's hours: {hours}.")


async def assert_free(provider_id: str, start_at: datetime, minutes: int, exclude_id: Optional[str] = None) -> None:
    """Raises 409 if the time overlaps one of this seller's accepted service bookings. Back-to-back is fine."""
    start = as_utc(start_at)
    end = start + timedelta(minutes=minutes)
    query: dict = {"provider_id": provider_id, "listing_type": "service", "status": {"$in": list(BLOCKING)},
                   "start_at": {"$gt": start - timedelta(minutes=MAX_MINUTES), "$lt": end}}
    if exclude_id:
        query["id"] = {"$ne": exclude_id}
    async for other in db.bookings.find(query, {"_id": 0, "start_at": 1, "duration_minutes": 1}):
        o_start = as_utc(other["start_at"])
        o_end = o_start + timedelta(minutes=int(other.get("duration_minutes") or DEFAULT_MINUTES))
        if o_start < end and start < o_end:
            raise HTTPException(409, "There is already an accepted booking at that time. Pick another time.")
