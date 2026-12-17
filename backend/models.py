"""Pydantic request models."""
from __future__ import annotations

from typing import Optional, List, Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from schools import is_consumer_domain

Role = Literal["rezourcing", "rezourcer", "rezourceful"]


class SignupIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=80)
    role_mode: Role = "rezourcer"
    age_confirmed: bool = False

    @field_validator("email")
    @classmethod
    def school_email_only(cls, v):
        if is_consumer_domain(str(v)):
            raise ValueError("Use your school email (e.g. name@mail.utoronto.ca)")
        return v


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    new_password: str = Field(min_length=8, max_length=128)


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class DeleteAccountIn(BaseModel):
    password: str


class ProfileUpdateIn(BaseModel):
    display_name: Optional[str] = Field(default=None, min_length=1, max_length=80)
    role_mode: Optional[Role] = None
    institution_id: Optional[str] = None
    bio: Optional[str] = Field(default=None, max_length=300)
    offer: Optional[str] = Field(default=None, max_length=600)
    skills: Optional[List[str]] = Field(default=None, max_length=5)
    website: Optional[str] = Field(default=None, max_length=200)
    avatar_url: Optional[str] = None
    theme: Optional[Literal["light", "dark", "system"]] = None
    notify_bookings: Optional[bool] = None
    notify_messages: Optional[bool] = None
    notify_marketing: Optional[bool] = None
    notify_guides: Optional[bool] = None
    notify_receipts: Optional[bool] = None
    order_status: Optional[Literal["open", "closed", "off"]] = None


class RegisterPushIn(BaseModel):
    token: str = Field(min_length=10, max_length=300)
    platform: Literal["ios", "android"]
