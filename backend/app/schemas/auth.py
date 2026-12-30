from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class SignupRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)
    confirm_password: str = Field(min_length=1, max_length=256)
    accept_terms: bool

    @field_validator("full_name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        cleaned = " ".join(v.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Full name must contain at least 2 characters.")
        return cleaned

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: EmailStr) -> str:
        return str(v).strip().lower()


class SigninRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)
    remember_me: bool = False

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: EmailStr) -> str:
        return str(v).strip().lower()


class ForgotPasswordRequest(BaseModel):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: EmailStr) -> str:
        return str(v).strip().lower()


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=16, max_length=512)
    new_password: str = Field(min_length=1, max_length=256)
    confirm_password: str = Field(min_length=1, max_length=256)


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=16, max_length=512)


class ResendVerificationRequest(BaseModel):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: EmailStr) -> str:
        return str(v).strip().lower()


class StudentProfileUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    target_exam: Optional[str] = Field(default=None, pattern="^(jee_main|jee_advanced|both)$")
    target_year: Optional[int] = Field(default=None, ge=2025, le=2035)
    preparation_stage: Optional[str] = Field(default=None, max_length=64)
    academic_level: Optional[str] = Field(default=None, max_length=64)
    preferred_subjects: Optional[list[str]] = None
    daily_study_minutes: Optional[int] = Field(default=None, ge=15, le=960)
    preparation_goals: Optional[str] = Field(default=None, max_length=1000)
    onboarding_completed: Optional[bool] = None
    data_training_consent: Optional[bool] = None


class StudentProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    target_exam: str
    target_year: Optional[int]
    preparation_stage: str
    academic_level: str
    preferred_subjects: list[str]
    daily_study_minutes: int
    preparation_goals: str
    onboarding_completed: bool
    data_training_consent: bool


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    full_name: str
    email: str
    role: str
    email_verified: bool
    account_status: str
    created_at: datetime
    last_login_at: Optional[datetime]
    profile: Optional[StudentProfileOut] = None


class AuthActionResponse(BaseModel):
    message: str
    user: Optional[UserOut] = None
    csrf_token: Optional[str] = None
    dev_notice: Optional[str] = None


class SessionOut(BaseModel):
    id: str
    remember_me: bool
    ip_address: Optional[str]
    user_agent: Optional[str]
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    is_current: bool
