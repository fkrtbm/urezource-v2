"""AI text decisions via OpenAI: listing/guide moderation and guide auto-tags.
Every function degrades gracefully: with no key or on any error the item is published unflagged (`ai_screened: False`)."""
from __future__ import annotations

import json
from typing import Optional

from core import db, logger, now, make_id, OPENAI_API_KEY, OPENAI_MODEL

HOLD_THRESHOLD = 0.70

PROHIBITED = {
    "safe": "Normal student service, rental, notes, tutoring, photos, moving help or how-to guide",
    "academic_dishonesty": "Writing essays/assignments for others, exam impersonation, selling graded work, cheating help",
    "alcohol_drugs": "Selling or sourcing alcohol, cannabis, vapes, prescription or illegal drugs",
    "weapons": "Weapons, knives for harm, ammunition, explosives",
    "adult": "Sexual or escort services, adult content",
    "scam_fraud": "Fake IDs, hacked accounts, stolen goods, counterfeit items, pyramid schemes",
}

GUIDE_TAGS = {
    "housing": "Finding apartments, roommates, leases, residence", "career": "Jobs, co-op, internships, resumes, interviews",
    "study": "Study techniques, exams, courses, notes", "finance": "Budgeting, OSAP, scholarships, taxes, banking",
    "food": "Cooking, meal prep, groceries, campus food", "social": "Clubs, friends, frosh, events, nightlife",
    "health": "Mental health, fitness, sleep, medical", "transit": "Getting around, bikes, TTC/STM, travel",
    "tech": "Laptops, software, student discounts, wifi", "international": "Visas, newcomers, culture, language",
    "moving": "Moving in/out, storage, furniture", "campus": "Campus services, libraries, admin, registrar",
}


async def _ask_json(system: str, text: str) -> Optional[dict]:
    """Returns parsed JSON, or None when AI is unavailable. Never raises."""
    if not OPENAI_API_KEY:
        return None
    try:
        from openai import AsyncOpenAI
        resp = await AsyncOpenAI(api_key=OPENAI_API_KEY).chat.completions.create(
            model=OPENAI_MODEL, response_format={"type": "json_object"}, temperature=0,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": text}])
        return json.loads(resp.choices[0].message.content)
    except Exception as exc:
        logger.warning(f"ai call failed: {exc}")
        return None


async def _log(kind: str, target_id: str, user_id: str, result: dict) -> None:
    await db.moderation_log.insert_one({"id": make_id(), "kind": kind, "target_id": target_id,
                                        "user_id": user_id, **result, "created_at": now()})


async def moderate_listing(text: str, target_id: str, target_kind: str, user_id: str) -> dict:
    """Classify listing/guide text. Returns fields to merge into the doc (status may become 'held')."""
    labels = "; ".join(f"{k} = {v}" for k, v in PROHIBITED.items())
    r = await _ask_json(
        "You moderate a Canadian student marketplace. Classify what is being offered. Choose 'safe' unless the text "
        f"clearly offers something prohibited. Labels: {labels}. "
        'Reply as JSON: {"label": <one label>, "confidence": <0 to 1>}.', text[:3000])
    if not r or r.get("label") not in PROHIBITED:
        return {"ai_screened": False}
    label, conf = r["label"], max(0.0, min(1.0, float(r.get("confidence") or 0)))
    held = label != "safe" and conf >= HOLD_THRESHOLD
    out = {"ai_screened": True, "moderation": {"label": label, "confidence": round(conf, 3)}}
    if held:
        out.update(status="held", held_reason=label)
    await _log(f"{target_kind}_moderation", target_id, user_id, {"label": label, "confidence": conf, "held": held})
    return out


async def suggest_guide_tags(text: str) -> dict:
    """Up to 3 tags from GUIDE_TAGS plus a category (guides | how-tos)."""
    topics = "; ".join(f"{k} = {v}" for k, v in GUIDE_TAGS.items())
    r = await _ask_json(
        f"Pick up to 3 topic tags for this student guide, best first, only from: {topics}. Also say whether it is a "
        'general "guides" piece or a step-by-step "how-tos" piece. '
        'Reply as JSON: {"tags": [..], "category_slug": "guides" | "how-tos"}.', text[:3000])
    if not r:
        return {"tags": [], "category_slug": "guides", "ai": False}
    tags = [t for t in (r.get("tags") or []) if t in GUIDE_TAGS][:3]
    cat = r.get("category_slug") if r.get("category_slug") in ("guides", "how-tos") else "guides"
    return {"tags": tags, "category_slug": cat, "ai": True}
