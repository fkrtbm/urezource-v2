"""Trust & safety helpers: off-app payment detection, blocks, new-account limits, auto-flagging, content guard."""
from __future__ import annotations

import re
from datetime import timedelta

from fastapi import HTTPException

from core import db, now, as_utc

_OFFAPP_STRONG = re.compile(
    r"\b(e-?\s?transfer|interac|venmo|paypal|cash\s?app|zelle|bitcoin|btc|crypto|usdt|ethereum|"
    r"gift\s?cards?|whats\s?app|telegram|wechat\s?pay)\b", re.I)
_PHONE = re.compile(r"(?<!\d)(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,120}\.[A-Za-z]{2,10}")
OFFAPP_WARNING = "Payments made outside uRezource aren't protected."


def offapp_signals(text: str) -> list[str]:
    t = text[:4000]
    out = []
    if _OFFAPP_STRONG.search(t):
        out.append("payment_app")
    if _PHONE.search(t):
        out.append("phone")
    if _EMAIL.search(t):
        out.append("email")
    return out


def listing_asks_offapp(text: str) -> bool:
    return bool(_OFFAPP_STRONG.search(text[:6000]))


async def blocked_ids(user_id: str) -> set[str]:
    """Users hidden from `user_id`: anyone they blocked or who blocked them."""
    rows = await db.blocks.find({"$or": [{"blocker_id": user_id}, {"blocked_id": user_id}]},
                                {"_id": 0, "blocker_id": 1, "blocked_id": 1}).to_list(2000)
    return {r["blocked_id"] if r["blocker_id"] == user_id else r["blocker_id"] for r in rows}


async def is_blocked_between(a: str, b: str) -> bool:
    return bool(await db.blocks.find_one({"$or": [{"blocker_id": a, "blocked_id": b}, {"blocker_id": b, "blocked_id": a}]}))


NEW_ACCOUNT_DAYS = 7
NEW_MAX_LISTINGS = 3
NEW_MAX_BOOKING_CENTS = 15000


def is_limited(user: dict) -> bool:
    created = as_utc(user.get("created_at")) if user.get("created_at") else now()
    return (not user.get("verified_school")) or (now() - created < timedelta(days=NEW_ACCOUNT_DAYS))


AUTO_FLAG_REPORTERS = 3
AUTO_FLAG_DAYS = 7


async def maybe_auto_flag(user_id: str) -> bool:
    since = now() - timedelta(days=AUTO_FLAG_DAYS)
    reporters = await db.reports.distinct("reporter_id", {"subject_user_id": user_id, "created_at": {"$gte": since}})
    if len(reporters) >= AUTO_FLAG_REPORTERS:
        res = await db.users.update_one({"id": user_id, "flagged": {"$ne": True}},
                                        {"$set": {"flagged": True, "flagged_at": now(), "flag_reason": "multiple_reports"}})
        return res.modified_count > 0
    return False


_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s", "!": "i"})
_SLURS = re.compile(
    r"\b(n[i1!]gg(a|er|ah?)s?|f[a@]gg?(ot|it)s?|f[a@]g|k[i1]ke|sp[i1]c|ch[i1]nk|wetback|tr[a@]nny|retard(ed)?|"
    r"coon|gook|raghead|towelhead|beaner|dyke|cunt|whore|slut|kill\s+yourself|kys|heil\s+hitler|white\s+power)\b", re.I)
_BLOCKED_DOMAINS = ("pornhub.", "xvideos.", "xnxx.", "onlyfans.", "bit.ly", "tinyurl.", "grabify.", "iplogger.", "2no.co")
OFFENSIVE_MSG = "Please remove offensive language to save."


def is_offensive(text: str) -> bool:
    t = (text or "")[:6000]
    return bool(_SLURS.search(t) or _SLURS.search(t.translate(_LEET)))


async def _strike(user_id: str, field: str) -> None:
    await db.content_strikes.insert_one({"user_id": user_id, "field": field, "created_at": now()})
    since = now() - timedelta(days=30)
    if await db.content_strikes.count_documents({"user_id": user_id, "created_at": {"$gte": since}}) >= 3:
        await db.users.update_one({"id": user_id, "flagged": {"$ne": True}},
                                  {"$set": {"flagged": True, "flagged_at": now(), "flag_reason": "offensive_content"}})


async def guard_text(user_id: str, field: str, *texts: str | None) -> None:
    """Reject clearly offensive content (400) and count a strike toward auto-flagging."""
    if any(is_offensive(t or "") for t in texts):
        await _strike(user_id, field)
        raise HTTPException(400, OFFENSIVE_MSG)


def clean_website(url: str) -> str:
    u = (url or "").strip()
    if not u:
        return ""
    if not re.match(r"^https://[A-Za-z0-9.-]+\.[A-Za-z]{2,}(/[^\s]*)?$", u) or len(u) > 200:
        raise HTTPException(400, "Website must be a valid https:// link")
    host = u.split("/")[2].lower()
    if any(b in host for b in _BLOCKED_DOMAINS):
        raise HTTPException(400, "That website can't be added to uRezource profiles")
    return u
