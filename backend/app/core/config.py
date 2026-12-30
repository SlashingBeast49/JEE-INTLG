from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "JEE Intelligence"
    app_env: str = "development"
    debug: bool = False
    app_secret_key: str = Field(default_factory=lambda: secrets.token_urlsafe(48))
    frontend_url: str = "http://localhost:3000"
    backend_url: str = "http://localhost:8000"
    allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Database
    database_url: str = "sqlite:///./jee_intelligence.db"
    db_echo: bool = False

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Auth & Session Security
    session_cookie_name: str = "jee_intel_session"
    csrf_cookie_name: str = "jee_intel_csrf"
    session_ttl_hours: int = 24
    remember_me_ttl_days: int = 30
    password_reset_ttl_minutes: int = 25
    email_verification_ttl_hours: int = 24
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    auth_rate_limit_login_max: int = 10
    auth_rate_limit_login_window_seconds: int = 300
    auth_rate_limit_reset_max: int = 5
    auth_rate_limit_reset_window_seconds: int = 900

    # Email
    email_provider: str = "console"  # console | smtp | resend
    email_from: str = "JEE Intelligence <no-reply@jeeintelligence.example>"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True
    resend_api_key: str = ""

    # AI & OCR
    ai_default_provider: str = "fallback"  # openai | anthropic | gemini | fallback
    ai_fallback_enabled: bool = True
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_vision_model: str = "gpt-4o"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-3-5-sonnet-latest"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"
    ocr_provider: str = "auto"

    # File uploads
    upload_dir: str = "./storage/uploads"
    max_upload_size_mb: int = 8
    allowed_upload_types: str = "image/png,image/jpeg,image/webp"

    # Optional admin seed
    admin_seed_email: str = ""
    admin_seed_password: str = ""
    admin_seed_name: str = "JEE Intelligence Admin"

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def allowed_mime_types(self) -> List[str]:
        return [t.strip().lower() for t in self.allowed_upload_types.split(",") if t.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def effective_cookie_secure(self) -> bool:
        return True if self.is_production else self.cookie_secure

    @property
    def upload_path(self) -> Path:
        path = Path(self.upload_dir)
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    return Settings()
