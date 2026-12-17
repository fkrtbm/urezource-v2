"""Photo uploads. The app asks for a short-lived signed URL, then uploads straight to Cloudflare R2."""
from __future__ import annotations

import asyncio
from typing import Literal

import boto3
from botocore.config import Config
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from core import (
    get_current_user, make_id, rl_check, rl_hit,
    R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET, R2_PUBLIC_BASE_URL,
)

router = APIRouter(tags=["uploads"])

EXT = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
MAX_BYTES = 8 * 1024 * 1024
R2_CONFIGURED = all([R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET, R2_PUBLIC_BASE_URL])


class PhotoIn(BaseModel):
    content_type: Literal["image/jpeg", "image/png", "image/webp"]
    size_bytes: int = Field(ge=1, le=MAX_BYTES)


def _s3():
    return boto3.client(
        "s3", endpoint_url=f"https://{R2_ACCOUNT_ID}.r2.cloudflarestorage.com",
        aws_access_key_id=R2_ACCESS_KEY_ID, aws_secret_access_key=R2_SECRET_ACCESS_KEY,
        region_name="auto", config=Config(signature_version="s3v4"))


def presign_photo(user_id: str, content_type: str) -> dict:
    key = f"listings/{user_id}/{make_id()}.{EXT[content_type]}"
    url = _s3().generate_presigned_url(
        "put_object", Params={"Bucket": R2_BUCKET, "Key": key, "ContentType": content_type}, ExpiresIn=600)
    return {"upload_url": url, "public_url": f"{R2_PUBLIC_BASE_URL.rstrip('/')}/{key}", "content_type": content_type}


@router.post("/uploads/photo-url")
async def photo_url(body: PhotoIn, user: dict = Depends(get_current_user)):
    if not R2_CONFIGURED:
        raise HTTPException(503, "Photo uploads are not available yet")
    bucket = f"photo-url:{user['id']}"
    rl_check(bucket, 30, 3600)   # 30 photos an hour per user
    rl_hit(bucket)
    return await asyncio.to_thread(presign_photo, user["id"], body.content_type)
