"""Outbound integrations: email (Resend), push (Expo), object storage (Cloudflare R2), LLM parsing (OpenAI)."""
from __future__ import annotations

import re
import json
import ipaddress
import asyncio
from html import escape
from html.parser import HTMLParser
from typing import Optional, List
from urllib.parse import urlparse

import httpx
from fastapi import HTTPException

from core import (
    db, logger, now, make_id, APP_NAME, EMAIL_FROM, RESEND_API_KEY, PUBLIC_APP_URL, OPENAI_API_KEY, OPENAI_MODEL,
    R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET, R2_PUBLIC_BASE_URL,
)

# ---------------------------------------------------------------- email guardrails (kept from v1)
_SHORTENERS = ("bit.ly", "tinyurl.com", "t.co", "is.gd", "cutt.ly", "goo.gl", "rebrand.ly")
_CRED_ASK = ("reply with your password", "reply with the code", "send your password", "cvv",
             "send us your password", "enter your password below", "confirm your card number",
             "your full card number", "seed phrase", "recovery phrase", "verify your card",
             "social security number", "confirm your bank details")
_HOSTISH = re.compile(r"\b(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,})", re.I)


def _host_ok(host: str) -> bool:
    if not host or "xn--" in host:
        return False
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        pass
    return not any(host == s or host.endswith("." + s) for s in _SHORTENERS)


def _same_site(shown: str, real: str) -> bool:
    return shown == real or real.endswith("." + shown) or shown.endswith("." + real)


class _EmailScan(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.urls, self.anchors = set(), [], []
        self._href, self._text = None, []

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag.lower())
        self.urls += [v for k, v in attrs if k.lower() in ("href", "src") and v]
        if tag.lower() == "a":
            self._href = dict((k.lower(), v) for k, v in attrs).get("href")
            self._text = []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self._href is not None:
            self.anchors.append((self._href, "".join(self._text)))
            self._href, self._text = None, []


def _assert_safe_email(subject: str, html: str) -> None:
    scan = _EmailScan()
    scan.feed(html)
    if scan.tags & {"form", "input", "textarea", "select"}:
        raise ValueError("No forms or input fields in email")
    body = f"{subject}\n{html}".lower()
    for p in _CRED_ASK:
        if p in body:
            raise ValueError(f"Email asks the recipient for credentials: {p!r}")
    for url in scan.urls:
        low = url.strip().lower()
        if low.startswith(("mailto:", "tel:", "cid:", "#")):
            continue
        if not low.startswith("https://"):
            raise ValueError(f"Email links/assets must be absolute https: {url!r}")
        host = urlparse(low).hostname or ""
        if not _host_ok(host) or urlparse(low).username is not None:
            raise ValueError(f"Shortened, numeric-host or credential-bearing URL: {url!r}")
    for href, text in scan.anchors:
        real = urlparse(href.strip().lower()).hostname or ""
        if not real:
            continue
        for m in _HOSTISH.finditer(text):
            if not _same_site(m.group(1).lower(), real):
                raise ValueError(f"Anchor text {m.group(1)!r} does not match link host {real!r}")


async def send_email(*, to: str, subject: str, html: str) -> Optional[str]:
    _assert_safe_email(subject, html)
    if not RESEND_API_KEY:
        logger.warning("RESEND_API_KEY not set - skipping email send")
        return None
    async with httpx.AsyncClient(timeout=30) as http:
        resp = await http.post("https://api.resend.com/emails", headers={"Authorization": f"Bearer {RESEND_API_KEY}"},
                               json={"from": EMAIL_FROM, "to": [to], "subject": subject, "html": html})
    if resp.status_code >= 400:
        logger.error(f"email send failed: {resp.status_code} {resp.text[:200]}")
        raise HTTPException(502, "Failed to send email")
    return resp.json().get("id")


def email_shell(inner_html: str) -> str:
    name = escape(APP_NAME)
    wordmark = (f'<span style="color:#22C55E">{name[:2]}</span>{name[2:]}' if name.startswith("uR") else name)
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f2f4f2">'
        '<tr><td style="padding:24px 12px">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="max-width:520px;margin:0 auto;background:#ffffff;border-radius:16px;overflow:hidden;font-family:Arial,sans-serif">'
        f'<tr><td style="background:#000000;padding:24px;text-align:center">'
        f'<div style="color:#F5F3EE;font-size:20px;font-weight:800;letter-spacing:0.5px">{wordmark}</div></td></tr>'
        f'<tr><td style="padding:24px;color:#111111">{inner_html}'
        f'<p style="font-size:12px;color:#888;margin-top:24px">Sent by {name}. We will never ask for your password by email.</p>'
        '</td></tr></table></td></tr></table>'
    )


def verification_code_email(display_name: str, code: str) -> tuple[str, str]:
    subject = f"Your {APP_NAME} verification code"
    html = email_shell(
        f'<p style="font-size:15px">Hi {escape(display_name)},</p>'
        '<p style="font-size:15px">Here is your verification code:</p>'
        f'<div style="font-size:34px;font-weight:800;letter-spacing:6px;padding:16px;background:#DEE8DD;'
        f'border-radius:12px;text-align:center;color:#324B30;margin:12px 0">{escape(code)}</div>'
        '<p style="font-size:13px;color:#555">This code expires in 15 minutes.</p>'
    )
    return subject, html


def password_reset_email(display_name: str, reset_url: str) -> tuple[str, str]:
    subject = f"Reset your {APP_NAME} password"
    link = escape(reset_url, quote=True)
    html = email_shell(
        f'<p style="font-size:15px">Hi {escape(display_name)},</p>'
        '<p style="font-size:15px">We received a request to reset your password. Tap the button below to choose a new one.</p>'
        f'<p style="margin:20px 0"><a href="{link}" style="display:inline-block;padding:14px 24px;background:#577A55;'
        'color:#ffffff;border-radius:999px;text-decoration:none;font-weight:700">Choose a new password</a></p>'
        '<p style="font-size:13px;color:#555">This link expires in 30 minutes and can only be used once. '
        'If you did not request this, you can ignore this email.</p>'
    )
    return subject, html


# ---------------------------------------------------------------- push (Expo Push API)
EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"


async def send_push(user_ids: List[str], title: str, body: str, link: Optional[str] = None) -> None:
    if not user_ids:
        return
    rows = await db.push_tokens.find({"user_id": {"$in": user_ids[:100]}}).to_list(500)
    msgs = [{"to": r["token"], "title": title, "body": body, "data": {"link": link or "/"}, "sound": "default"} for r in rows]
    if not msgs:
        return
    try:
        async with httpx.AsyncClient(timeout=10) as http:
            resp = await http.post(EXPO_PUSH_URL, json=msgs)
        if resp.status_code >= 400:
            logger.warning(f"expo push returned {resp.status_code}: {resp.text[:200]}")
    except Exception as e:
        logger.warning(f"expo push error: {e}")


async def create_notification(*, user_id: str, kind: str, title: str, body: str,
                              link: Optional[str] = None, meta: Optional[dict] = None) -> None:
    user = await db.users.find_one({"id": user_id})
    if not user or user.get("status") == "deleted":
        return
    prefs = {"booking": ("notify_bookings", True), "message": ("notify_messages", True),
             "marketing": ("notify_marketing", False), "school_guide": ("notify_guides", True)}
    if kind in prefs and not user.get(prefs[kind][0], prefs[kind][1]):
        return
    await db.notifications.insert_one({
        "id": make_id(), "user_id": user_id, "kind": kind, "title": title, "body": body,
        "link": link, "meta": meta or {}, "read": False, "created_at": now(),
    })
    await send_push([user_id], title, body, link)


# ---------------------------------------------------------------- object storage (Cloudflare R2, S3 API)
_s3 = None


def _client():
    global _s3
    if _s3 is None:
        import boto3
        _s3 = boto3.client("s3", endpoint_url=f"https://{R2_ACCOUNT_ID}.r2.cloudflarestorage.com",
                           aws_access_key_id=R2_ACCESS_KEY_ID, aws_secret_access_key=R2_SECRET_ACCESS_KEY, region_name="auto")
    return _s3


def put_object_sync(path: str, data: bytes, content_type: str) -> dict:
    if not (R2_ACCOUNT_ID and R2_BUCKET):
        raise RuntimeError("Storage not configured")
    _client().put_object(Bucket=R2_BUCKET, Key=path, Body=data, ContentType=content_type)
    return {"path": path, "size": len(data), "url": f"{R2_PUBLIC_BASE_URL.rstrip('/')}/{path}" if R2_PUBLIC_BASE_URL else None}


def get_object_sync(path: str) -> tuple[bytes, str]:
    obj = _client().get_object(Bucket=R2_BUCKET, Key=path)
    return obj["Body"].read(), obj.get("ContentType", "application/octet-stream")


async def put_object(path: str, data: bytes, content_type: str) -> dict:
    return await asyncio.to_thread(put_object_sync, path, data, content_type)


async def get_object(path: str) -> tuple[bytes, str]:
    return await asyncio.to_thread(get_object_sync, path)


# ---------------------------------------------------------------- AI Match query parsing (OpenAI)
async def parse_query_with_llm(query: str) -> dict:
    fallback = {"listing_type": None, "category_slug": None, "keywords": query.split()[:5],
                "budget_cents": None, "timing": None, "location": None}
    if not OPENAI_API_KEY:
        return fallback
    system = (
        "You parse Canadian student marketplace queries into JSON. Return ONLY valid JSON with keys: "
        "listing_type (service|rental|guide|null), category_slug (one of: tutoring, grad-photos, moving, meal-prep, "
        "notes, fitness, beauty, rides, textbooks, storage, bikes, electronics, kitchen, guides, how-tos, or null), "
        "keywords (array of strings), budget_cents (int|null), timing (string|null), location (string|null)."
    )
    try:
        from openai import AsyncOpenAI
        ai = AsyncOpenAI(api_key=OPENAI_API_KEY)
        resp = await ai.chat.completions.create(
            model=OPENAI_MODEL, response_format={"type": "json_object"},
            messages=[{"role": "system", "content": system}, {"role": "user", "content": query[:1000]}])
        data = json.loads(resp.choices[0].message.content)
        fallback.update({k: data.get(k, fallback.get(k)) for k in fallback})
    except Exception as e:
        logger.warning(f"AI parse failed: {e}")
    return fallback
