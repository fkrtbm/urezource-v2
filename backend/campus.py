"""Campus lock: with CAMPUS_LOCK=on, students open and book listings from their own school; other schools' listings
show as teasers unless the viewer has Pro. With the switch off (the default) nothing is locked."""
from __future__ import annotations

import os
from typing import Optional

from fastapi import HTTPException

LOCK_ON = os.environ.get("CAMPUS_LOCK", "").strip().lower() in ("1", "true", "yes", "on")

TEASER_FIELDS = ("id", "title", "listing_type", "category_slug", "price_cents", "currency", "institution_id", "institution_name",
                 "rating_avg", "rating_count", "is_boosted", "status", "created_at")
PRO_MSG = "This listing is from another school. Get uRezource Pro to open and book it."


def _is_pro(u: dict) -> bool:
    return u.get("subscription_tier") == "pro" and u.get("subscription_status") in ("active", "trialing")


def is_locked(viewer: Optional[dict], listing: dict) -> bool:
    school = listing.get("institution_id")
    if not LOCK_ON or not school:
        return False
    if not viewer:   # signed out: never a way around the lock
        return True
    return not (viewer["id"] == listing["provider_id"] or viewer.get("institution_id") == school
                or viewer.get("role") == "admin" or viewer.get("is_reviewer") or _is_pro(viewer))


def teaser(listing: dict) -> dict:
    """What a locked listing shows: no seller, description, location or hours."""
    school = listing.get("institution_name") or "another school"
    return {**{k: listing[k] for k in TEASER_FIELDS if k in listing}, "photos": (listing.get("photos") or [])[:1],
            "provider_id": None, "provider_name": f"Student at {school}", "locked": True}


def redact(viewer: Optional[dict], rows: list[dict]) -> list[dict]:
    return [teaser(r) if is_locked(viewer, r) else r for r in rows]


def assert_unlocked(viewer: Optional[dict], listing: dict) -> None:
    if is_locked(viewer, listing):
        raise HTTPException(403, PRO_MSG)
