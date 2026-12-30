from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import constant_time_equal, hash_token
from app.models.auth import User, UserSession


def get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return (request.client.host if request.client else "unknown")[:64]


def get_user_agent(request: Request) -> str:
    return (request.headers.get("user-agent") or "unknown")[:255]


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_current_session_optional(request: Request, db: Session = Depends(get_db)) -> Optional[UserSession]:
    settings = get_settings()
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        return None
    token_digest = hash_token(raw_token)
    stmt = (
        select(UserSession)
        .options(selectinload(UserSession.user).selectinload(User.profile))
        .where(UserSession.session_token_hash == token_digest)
    )
    user_session = db.execute(stmt).scalar_one_or_none()
    if user_session is None:
        return None
    now = datetime.now(timezone.utc)
    if user_session.revoked_at is not None or _ensure_utc(user_session.expires_at) <= now:
        return None
    if user_session.user is None or user_session.user.account_status != "active":
        return None
    # Refresh last seen gently
    user_session.last_seen_at = now
    db.commit()
    return user_session


def require_session(
    request: Request,
    user_session: Optional[UserSession] = Depends(get_current_session_optional),
) -> UserSession:
    if user_session is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")

    # Verify CSRF double-submit header for unsafe methods when the CSRF cookie is present.
    if request.method.upper() in {"POST", "PUT", "PATCH", "DELETE"}:
        settings = get_settings()
        csrf_header = request.headers.get("x-csrf-token")
        csrf_cookie = request.cookies.get(settings.csrf_cookie_name)
        if csrf_header:
            if not constant_time_equal(hash_token(csrf_header), user_session.csrf_token_hash):
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid CSRF token.")
        elif csrf_cookie and not constant_time_equal(hash_token(csrf_cookie), user_session.csrf_token_hash):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid CSRF token.")

    return user_session


def require_user(user_session: UserSession = Depends(require_session)) -> User:
    return user_session.user


def require_admin(user: User = Depends(require_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrator access required.")
    return user
