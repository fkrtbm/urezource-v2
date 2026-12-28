"""Add to calendar: a short-lived link to a standard calendar file (.ics) for one booking.

The app asks for a token while signed in (POST), then opens the file's URL in the phone's browser, which can't send a
sign-in header. The token works only for that booking, only for the calendar file, and expires after 10 minutes.
It has no `sub` field, so it can never be used as a sign-in token.
"""
from __future__ import annotations

from datetime import date, timedelta, timezone
from typing import Optional

import jwt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from core import db, now, as_utc, get_current_user, rate_limit, JWT_SECRET, JWT_ISSUER

router = APIRouter(tags=["calendar"])

LINK_MINUTES = 10
CALENDAR_STATUSES = ("confirmed", "paid")
DEFAULT_MINUTES = 60   # bookings made before service length was stored count as one hour


def _esc(text: str) -> str:
    return (text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n"))


def _fold(line: str) -> str:
    """Calendar lines may be at most 75 bytes; longer ones continue on the next line after a space."""
    parts, cur = [], ""
    for ch in line:
        limit = 75 if not parts else 74
        if len((cur + ch).encode()) > limit:
            parts.append(cur)
            cur = ch
        else:
            cur += ch
    parts.append(cur)
    return "\r\n ".join(parts)


def _stamp(dt) -> str:
    return as_utc(dt).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _minutes(b: dict) -> int:
    """The service length saved on the booking; older bookings without one count as one hour."""
    try:
        n = int(b.get("duration_minutes") or DEFAULT_MINUTES)
    except (TypeError, ValueError):
        return DEFAULT_MINUTES
    return n if 15 <= n <= 720 else DEFAULT_MINUTES


def build_ics(b: dict, other_name: str, location: Optional[str]) -> str:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//uRezource//Bookings//EN", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", "BEGIN:VEVENT", f"UID:{b['id']}@urezource.ca", f"DTSTAMP:{_stamp(now())}"]
    rental = b.get("listing_type") == "rental" and b.get("start_date") and b.get("end_date")
    if rental:
        last_day = date.fromisoformat(b["end_date"]) + timedelta(days=1)   # all-day events end the day after
        lines += [f"DTSTART;VALUE=DATE:{b['start_date'].replace('-', '')}", f"DTEND;VALUE=DATE:{last_day.strftime('%Y%m%d')}"]
    else:
        start = as_utc(b["start_at"])
        lines += [f"DTSTART:{_stamp(start)}", f"DTEND:{_stamp(start + timedelta(minutes=_minutes(b)))}"]
    desc = f"Booked on uRezource with {other_name}."
    if b.get("notes"):
        desc += f"\nNotes: {b['notes']}"
    desc += "\nCheck the uRezource app for the latest status."
    lines += [f"SUMMARY:{_esc(b['listing_title'] + ' (' + other_name + ')')}", f"DESCRIPTION:{_esc(desc)}"]
    if location:
        lines.append(f"LOCATION:{_esc(location)}")
    if not rental:
        lines += ["BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:Booking in 1 hour", "TRIGGER:-PT1H", "END:VALARM"]
    lines += ["END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(_fold(x) for x in lines) + "\r\n"


async def _party_booking(booking_id: str, user_id: str) -> dict:
    b = await db.bookings.find_one({"id": booking_id})
    if not b or user_id not in (b["customer_id"], b["provider_id"]):
        raise HTTPException(404, "Booking not found")
    if b["status"] not in CALENDAR_STATUSES:
        raise HTTPException(409, "Only accepted bookings can be added to a calendar")
    return b


@router.post("/bookings/{booking_id}/calendar-link", dependencies=[rate_limit(30, 3600)])
async def calendar_link(booking_id: str, user: dict = Depends(get_current_user)):
    await _party_booking(booking_id, user["id"])
    n = now()
    token = jwt.encode({"scope": "calendar", "bid": booking_id, "uid": user["id"], "iss": JWT_ISSUER, "iat": n,
                        "exp": n + timedelta(minutes=LINK_MINUTES)}, JWT_SECRET, algorithm="HS256")
    return {"token": token}


@router.get("/bookings/{booking_id}/calendar.ics")
async def calendar_file(booking_id: str, t: str):
    expired = HTTPException(401, "This calendar link has expired. Open the booking and try again.")
    try:
        p = jwt.decode(t, JWT_SECRET, algorithms=["HS256"], issuer=JWT_ISSUER)
    except jwt.PyJWTError:
        raise expired
    if p.get("scope") != "calendar" or p.get("bid") != booking_id or not p.get("uid"):
        raise expired
    b = await _party_booking(booking_id, p["uid"])
    other = b["provider_name"] if b["customer_id"] == p["uid"] else b["customer_name"]
    listing = await db.listings.find_one({"id": b.get("listing_id")}, {"_id": 0, "location": 1})
    body = build_ics(b, other, (listing or {}).get("location"))
    return Response(content=body, media_type="text/calendar; charset=utf-8",
                    headers={"Content-Disposition": 'inline; filename="urezource-booking.ics"', "Cache-Control": "no-store"})
