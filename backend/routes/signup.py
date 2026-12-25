"""Signup v2: first and last name, required school, phone number.

The original /auth/signup stays in place so older app builds keep working. New builds call /auth/signup-v2.
The school email is confirmed right after signup with the existing 6-digit code flow (routes/verify.py).
"""
from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr, Field, field_validator

from core import db, pw, rate_limit
from models import Role
from routes.auth import _new_user_doc, _auth_response
from schools import is_consumer_domain

router = APIRouter(prefix="/auth", tags=["signup"])


class SignupV2In(BaseModel):
    first_name: str = Field(min_length=1, max_length=40)
    last_name: str = Field(min_length=1, max_length=40)
    email: EmailStr
    phone: str = Field(min_length=7, max_length=25)
    institution_id: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=8, max_length=128)
    role_mode: Role = "rezourcer"
    age_confirmed: bool = False

    @field_validator("email")
    @classmethod
    def school_email_only(cls, v):
        if is_consumer_domain(str(v)):
            raise ValueError("Use your school email (e.g. name@mail.utoronto.ca)")
        return v

    @field_validator("phone")
    @classmethod
    def clean_phone(cls, v: str) -> str:
        digits = re.sub(r"\D", "", v)
        if not 10 <= len(digits) <= 15:
            raise ValueError("Enter a valid phone number")
        if len(digits) == 10:
            digits = "1" + digits   # Canada / US
        return "+" + digits


@router.post("/signup-v2", dependencies=[rate_limit(30, 60)])
async def signup_v2(body: SignupV2In):
    if not body.age_confirmed:
        raise HTTPException(400, "You must confirm you are 18 or older to use uRezource")
    email = body.email.lower().strip()
    if await db.users.find_one({"email": email}):
        raise HTTPException(409, "Email already registered")
    school = await db.institutions.find_one({"id": body.institution_id, "active": True})
    if not school:
        raise HTTPException(400, "Choose your school from the list")
    first, last = body.first_name.strip(), body.last_name.strip()
    doc = _new_user_doc(email=email, display_name=f"{first} {last}"[:80], role_mode=body.role_mode,
                        hashed_password=pw.hash(body.password))
    doc.update(first_name=first, last_name=last, phone=body.phone,
               institution_id=school["id"], institution_name=school["name"])
    await db.users.insert_one(doc)
    return _auth_response(doc)
