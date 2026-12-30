from __future__ import annotations

import logging
from typing import Any, Optional

from sqlalchemy.orm import Session

logger = logging.getLogger("jee_intelligence.audit")

SENSITIVE_KEYS = {
    "password",
    "password_hash",
    "token",
    "raw_token",
    "reset_token",
    "verification_token",
    "session_token",
    "api_key",
    "authorization",
    "cookie",
    "secret",
}


def sanitize_metadata(metadata: Optional[dict[str, Any]]) -> dict[str, Any]:
    if not metadata:
        return {}
    clean: dict[str, Any] = {}
    for k, v in metadata.items():
        if any(s in k.lower() for s in SENSITIVE_KEYS):
            clean[k] = "[REDACTED]"
        elif isinstance(v, dict):
            clean[k] = sanitize_metadata(v)
        else:
            clean[k] = v
    return clean


def record_audit_event(
    db: Session,
    event_type: str,
    user_id: Optional[str] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
    status: str = "success",
    metadata: Optional[dict[str, Any]] = None,
) -> None:
    """Persist a security/system audit event without ever recording secrets or credentials."""
    from app.models.auth import AuditLog

    safe_meta = sanitize_metadata(metadata)
    entry = AuditLog(
        user_id=user_id,
        event_type=event_type,
        status=status,
        ip_address=(ip_address or "")[:64] or None,
        user_agent=(user_agent or "")[:255] or None,
        event_metadata=safe_meta,
    )
    db.add(entry)
    logger.info("audit event=%s status=%s user_id=%s", event_type, status, user_id or "anonymous")
