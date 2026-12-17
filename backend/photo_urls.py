"""Listing photos must be files we uploaded ourselves, not arbitrary links."""
from __future__ import annotations

from fastapi import HTTPException

from core import R2_PUBLIC_BASE_URL


def check_photos(urls) -> None:
    if not urls:
        return
    prefix = R2_PUBLIC_BASE_URL.rstrip("/") + "/listings/"
    if not R2_PUBLIC_BASE_URL or any(not isinstance(u, str) or not u.startswith(prefix) for u in urls):
        raise HTTPException(400, "Photos must be uploaded through uRezource")
