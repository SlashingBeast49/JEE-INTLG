from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_client_ip, get_user_agent, require_session, require_user
from app.core.audit import record_audit_event
from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import enforce_rate_limit
from app.core.security import (
    generate_secure_token,
    get_password_algorithm,
    hash_password,
    hash_token,
    validate_password_strength,
    verify_password,
)
from app.models.auth import (
    EmailVerificationToken,
    PasswordResetToken,
    StudentProfile,
    User,
    UserSession,
)
from app.schemas.auth import (
    AuthActionResponse,
    ForgotPasswordRequest,
    ResendVerificationRequest,
    ResetPasswordRequest,
    SessionOut,
    SigninRequest,
    SignupRequest,
    StudentProfileUpdate,
    UserOut,
    VerifyEmailRequest,
)
from app.services.email_service import email_service

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _set_auth_cookies(response: Response, raw_session: str, raw_csrf: str, remember_me: bool) -> None:
    settings = get_settings()
    max_age = (
        settings.remember_me_ttl_days * 86400 if remember_me else settings.session_ttl_hours * 3600
    )
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_session,
        httponly=True,
        secure=settings.effective_cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=raw_csrf,
        httponly=False,
        secure=settings.effective_cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=max_age,
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(key=settings.session_cookie_name, path="/")
    response.delete_cookie(key=settings.csrf_cookie_name, path="/")


def _issue_verification_token(db: Session, user: User) -> str:
    settings = get_settings()
    now = _utcnow()
    # Invalidate older unused verification tokens
    db.execute(
        update(EmailVerificationToken)
        .where(EmailVerificationToken.user_id == user.id, EmailVerificationToken.used_at.is_(None))
        .values(used_at=now)
    )
    raw_token = generate_secure_token(48)
    db.add(
        EmailVerificationToken(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            expires_at=now + timedelta(hours=settings.email_verification_ttl_hours),
        )
    )
    return raw_token


@router.post("/signup", response_model=AuthActionResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    ip = get_client_ip(request)
    enforce_rate_limit(
        f"signup:{ip}",
        max_requests=20,
        window_seconds=3600,
        message="Too many registration attempts. Please try again later.",
    )

    if not payload.accept_terms:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You must accept the Terms of Service and Privacy Policy to register.",
        )

    if payload.password != payload.confirm_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Passwords do not match.",
        )

    pw_check = validate_password_strength(payload.password)
    if not pw_check.valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=" ".join(pw_check.errors),
        )

    existing = db.execute(select(User.id).where(User.email == payload.email)).scalar_one_or_none()
    if existing is not None:
        record_audit_event(db, "auth.signup", ip_address=ip, user_agent=get_user_agent(request), status="duplicate")
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        )

    now = _utcnow()
    user = User(
        full_name=payload.full_name,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role="student",
        email_verified=False,
        account_status="active",
        terms_accepted_at=now,
        privacy_accepted_at=now,
    )
    db.add(user)
    db.flush()

    profile = StudentProfile(
        user_id=user.id,
        preferred_subjects=["Physics", "Chemistry", "Mathematics"],
        onboarding_completed=False,
    )
    db.add(profile)

    raw_verify_token = _issue_verification_token(db, user)
    record_audit_event(
        db,
        "auth.signup",
        user_id=user.id,
        ip_address=ip,
        user_agent=get_user_agent(request),
        status="success",
        metadata={"password_algorithm": get_password_algorithm()},
    )
    db.commit()

    email_service.send_verification_email(
        to_email=user.email,
        full_name=user.full_name,
        raw_token=raw_verify_token,
        ttl_hours=settings.email_verification_ttl_hours,
    )

    loaded_user = db.execute(
        select(User).options(selectinload(User.profile)).where(User.id == user.id)
    ).scalar_one()

    dev_notice = None
    if settings.email_provider.lower() == "console":
        dev_notice = (
            "Development email mode is active: configure SMTP or RESEND_API_KEY in .env for real email delivery."
        )

    return AuthActionResponse(
        message="Account created. Please check your email to verify your address before signing in.",
        user=UserOut.model_validate(loaded_user),
        dev_notice=dev_notice,
    )


@router.post("/signin", response_model=AuthActionResponse)
def signin(payload: SigninRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    settings = get_settings()
    ip = get_client_ip(request)
    ua = get_user_agent(request)

    enforce_rate_limit(
        f"login:ip:{ip}",
        max_requests=settings.auth_rate_limit_login_max,
        window_seconds=settings.auth_rate_limit_login_window_seconds,
        message="Too many sign-in attempts. Please wait a few minutes before trying again.",
    )
    enforce_rate_limit(
        f"login:acct:{payload.email}",
        max_requests=settings.auth_rate_limit_login_max,
        window_seconds=settings.auth_rate_limit_login_window_seconds,
        message="Too many sign-in attempts for this account. Please wait a few minutes before trying again.",
    )

    user = db.execute(
        select(User).options(selectinload(User.profile)).where(User.email == payload.email)
    ).scalar_one_or_none()

    if user is None or user.account_status != "active":
        record_audit_event(db, "auth.signin", ip_address=ip, user_agent=ua, status="failed")
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email address or password.",
        )

    valid, needs_rehash = verify_password(payload.password, user.password_hash)
    if not valid:
        record_audit_event(db, "auth.signin", user_id=user.id, ip_address=ip, user_agent=ua, status="failed")
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email address or password.",
        )

    # Transparent password hash upgrade when Argon2id parameters evolve
    if needs_rehash:
        user.password_hash = hash_password(payload.password)

    now = _utcnow()
    user.last_login_at = now

    raw_session = generate_secure_token(48)
    raw_csrf = generate_secure_token(32)
    expires_at = now + (
        timedelta(days=settings.remember_me_ttl_days)
        if payload.remember_me
        else timedelta(hours=settings.session_ttl_hours)
    )
    session_row = UserSession(
        user_id=user.id,
        session_token_hash=hash_token(raw_session),
        csrf_token_hash=hash_token(raw_csrf),
        remember_me=payload.remember_me,
        ip_address=ip,
        user_agent=ua,
        expires_at=expires_at,
        last_seen_at=now,
    )
    db.add(session_row)
    record_audit_event(
        db,
        "auth.signin",
        user_id=user.id,
        ip_address=ip,
        user_agent=ua,
        status="success",
        metadata={"remember_me": payload.remember_me, "rehashed": needs_rehash},
    )
    db.commit()

    _set_auth_cookies(response, raw_session, raw_csrf, payload.remember_me)
    return AuthActionResponse(
        message="Signed in successfully.",
        user=UserOut.model_validate(user),
        csrf_token=raw_csrf,
    )


@router.post("/signout", response_model=AuthActionResponse)
def signout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    user_session: UserSession = Depends(require_session),
):
    user_session.revoked_at = _utcnow()
    record_audit_event(
        db,
        "auth.signout",
        user_id=user_session.user_id,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
        status="success",
    )
    db.commit()
    _clear_auth_cookies(response)
    return AuthActionResponse(message="Signed out successfully.")


@router.get("/me", response_model=UserOut)
def get_me(user: User = Depends(require_user)):
    return UserOut.model_validate(user)


@router.patch("/profile", response_model=UserOut)
def update_profile(
    payload: StudentProfileUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    if payload.full_name is not None:
        user.full_name = " ".join(payload.full_name.strip().split())

    profile = user.profile
    if profile is None:
        profile = StudentProfile(user_id=user.id)
        db.add(profile)
        db.flush()

    update_data = payload.model_dump(exclude_unset=True, exclude={"full_name"})
    for field_name, value in update_data.items():
        setattr(profile, field_name, value)

    record_audit_event(
        db,
        "student.profile_updated",
        user_id=user.id,
        status="success",
        metadata={"fields": list(update_data.keys())},
    )
    db.commit()
    loaded = db.execute(select(User).options(selectinload(User.profile)).where(User.id == user.id)).scalar_one()
    return UserOut.model_validate(loaded)


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(
    db: Session = Depends(get_db),
    current_session: UserSession = Depends(require_session),
):
    now = _utcnow()
    rows = db.execute(
        select(UserSession)
        .where(
            UserSession.user_id == current_session.user_id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
        )
        .order_by(UserSession.last_seen_at.desc())
    ).scalars().all()
    return [
        SessionOut(
            id=r.id,
            remember_me=r.remember_me,
            ip_address=r.ip_address,
            user_agent=r.user_agent,
            created_at=r.created_at,
            last_seen_at=r.last_seen_at,
            expires_at=r.expires_at,
            is_current=r.id == current_session.id,
        )
        for r in rows
    ]


@router.post("/sessions/revoke-all", response_model=AuthActionResponse)
def revoke_all_sessions(
    response: Response,
    db: Session = Depends(get_db),
    current_session: UserSession = Depends(require_session),
):
    now = _utcnow()
    db.execute(
        update(UserSession)
        .where(UserSession.user_id == current_session.user_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    record_audit_event(db, "auth.sessions_revoked_all", user_id=current_session.user_id, status="success")
    db.commit()
    _clear_auth_cookies(response)
    return AuthActionResponse(message="All active sessions have been revoked.")


@router.post("/forgot-password", response_model=AuthActionResponse)
def forgot_password(payload: ForgotPasswordRequest, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    ip = get_client_ip(request)
    ua = get_user_agent(request)

    enforce_rate_limit(
        f"reset:ip:{ip}",
        max_requests=settings.auth_rate_limit_reset_max,
        window_seconds=settings.auth_rate_limit_reset_window_seconds,
        message="Too many password reset requests. Please try again later.",
    )
    enforce_rate_limit(
        f"reset:acct:{payload.email}",
        max_requests=settings.auth_rate_limit_reset_max,
        window_seconds=settings.auth_rate_limit_reset_window_seconds,
        message="Too many password reset requests. Please try again later.",
    )

    generic_message = (
        "If an account exists for that email address, we have sent password recovery instructions."
    )

    user = db.execute(select(User).where(User.email == payload.email)).scalar_one_or_none()
    if user is not None and user.account_status == "active":
        now = _utcnow()
        # Invalidate previous unused reset tokens for this user
        db.execute(
            update(PasswordResetToken)
            .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
            .values(used_at=now)
        )
        raw_token = generate_secure_token(48)
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_token(raw_token),
                expires_at=now + timedelta(minutes=settings.password_reset_ttl_minutes),
            )
        )
        record_audit_event(db, "auth.password_reset_requested", user_id=user.id, ip_address=ip, user_agent=ua)
        db.commit()

        email_service.send_password_reset_email(
            to_email=user.email,
            full_name=user.full_name,
            raw_token=raw_token,
            ttl_minutes=settings.password_reset_ttl_minutes,
        )
    else:
        record_audit_event(db, "auth.password_reset_requested", ip_address=ip, user_agent=ua, status="ignored")
        db.commit()

    return AuthActionResponse(message=generic_message)


@router.post("/reset-password", response_model=AuthActionResponse)
def reset_password(payload: ResetPasswordRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = get_client_ip(request)
    ua = get_user_agent(request)
    enforce_rate_limit(
        f"reset_confirm:ip:{ip}",
        max_requests=15,
        window_seconds=900,
        message="Too many password reset attempts. Please try again later.",
    )

    if payload.new_password != payload.confirm_password:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Passwords do not match.")

    pw_check = validate_password_strength(payload.new_password)
    if not pw_check.valid:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=" ".join(pw_check.errors))

    token_digest = hash_token(payload.token)
    reset_row = db.execute(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_digest)
    ).scalar_one_or_none()

    now = _utcnow()
    if (
        reset_row is None
        or reset_row.used_at is not None
        or _ensure_utc(reset_row.expires_at) <= now
    ):
        record_audit_event(db, "auth.password_reset_completed", ip_address=ip, user_agent=ua, status="invalid_token")
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This password reset link is invalid, expired, or has already been used.",
        )

    user = db.execute(select(User).where(User.id == reset_row.user_id)).scalar_one_or_none()
    if user is None or user.account_status != "active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This password reset link is invalid, expired, or has already been used.",
        )

    user.password_hash = hash_password(payload.new_password)
    # Mark this token used and invalidate all other outstanding reset tokens
    db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=now)
    )
    # Revoke all active authenticated sessions
    db.execute(
        update(UserSession)
        .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    record_audit_event(
        db,
        "auth.password_reset_completed",
        user_id=user.id,
        ip_address=ip,
        user_agent=ua,
        status="success",
        metadata={"password_algorithm": get_password_algorithm()},
    )
    db.commit()
    _clear_auth_cookies(response)
    return AuthActionResponse(
        message="Your password has been updated. All existing sessions were signed out. Please sign in with your new password."
    )


@router.post("/verify-email", response_model=AuthActionResponse)
def verify_email(payload: VerifyEmailRequest, request: Request, db: Session = Depends(get_db)):
    ip = get_client_ip(request)
    token_digest = hash_token(payload.token)
    token_row = db.execute(
        select(EmailVerificationToken).where(EmailVerificationToken.token_hash == token_digest)
    ).scalar_one_or_none()

    now = _utcnow()
    if token_row is None or token_row.used_at is not None or _ensure_utc(token_row.expires_at) <= now:
        record_audit_event(db, "auth.email_verified", ip_address=ip, status="invalid_token")
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This verification link is invalid, expired, or has already been used.",
        )

    user = db.execute(select(User).where(User.id == token_row.user_id)).scalar_one_or_none()
    if user is None or user.account_status != "active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This verification link is invalid, expired, or has already been used.",
        )

    user.email_verified = True
    user.email_verified_at = now
    db.execute(
        update(EmailVerificationToken)
        .where(EmailVerificationToken.user_id == user.id, EmailVerificationToken.used_at.is_(None))
        .values(used_at=now)
    )
    record_audit_event(db, "auth.email_verified", user_id=user.id, ip_address=ip, status="success")
    db.commit()
    return AuthActionResponse(message="Your email address has been verified successfully.")


@router.post("/resend-verification", response_model=AuthActionResponse)
def resend_verification(payload: ResendVerificationRequest, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    ip = get_client_ip(request)
    enforce_rate_limit(
        f"verify_resend:{ip}",
        max_requests=5,
        window_seconds=900,
        message="Too many verification email requests. Please try again later.",
    )

    generic_msg = "If an unverified account exists for that email address, a new verification link has been sent."
    user = db.execute(select(User).where(User.email == payload.email)).scalar_one_or_none()
    if user is not None and user.account_status == "active" and not user.email_verified:
        raw_token = _issue_verification_token(db, user)
        record_audit_event(db, "auth.verification_resent", user_id=user.id, ip_address=ip)
        db.commit()
        email_service.send_verification_email(
            to_email=user.email,
            full_name=user.full_name,
            raw_token=raw_token,
            ttl_hours=settings.email_verification_ttl_hours,
        )
    return AuthActionResponse(message=generic_msg)


@router.delete("/account", response_model=AuthActionResponse)
def delete_account(
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    """Permanently delete the authenticated student's account and personal records."""
    record_audit_event(db, "auth.account_deleted", user_id=None, metadata={"role": user.role})
    db.delete(user)
    db.commit()
    _clear_auth_cookies(response)
    return AuthActionResponse(message="Your account and associated personal data have been permanently deleted.")
