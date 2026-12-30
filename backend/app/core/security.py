from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from typing import Optional, Tuple

try:
    from argon2 import PasswordHasher, Type
    from argon2.exceptions import InvalidHashError, VerifyMismatchError

    _ARGON2_AVAILABLE = True
    _hasher = PasswordHasher(
        time_cost=3,
        memory_cost=65536,
        parallelism=4,
        hash_len=32,
        salt_len=16,
        type=Type.ID,
    )
except ImportError:  # pragma: no cover - fallback only if argon2-cffi missing
    _ARGON2_AVAILABLE = False
    _hasher = None  # type: ignore[assignment]


MIN_PASSWORD_LENGTH = 10


@dataclass(frozen=True)
class PasswordCheckResult:
    valid: bool
    score: int  # 0-4
    errors: Tuple[str, ...]


def validate_password_strength(password: str) -> PasswordCheckResult:
    errors = []
    score = 0

    if len(password) < MIN_PASSWORD_LENGTH:
        errors.append(f"Password must be at least {MIN_PASSWORD_LENGTH} characters long.")
    else:
        score += 1

    if len(password) >= 14:
        score += 1

    has_upper = bool(re.search(r"[A-Z]", password))
    has_lower = bool(re.search(r"[a-z]", password))
    has_digit = bool(re.search(r"\d", password))
    has_special = bool(re.search(r"[^A-Za-z0-9\s]", password))

    if not has_upper:
        errors.append("Password must include at least one uppercase letter.")
    if not has_lower:
        errors.append("Password must include at least one lowercase letter.")
    if not has_digit:
        errors.append("Password must include at least one number.")
    if not has_special:
        errors.append("Password must include at least one special character.")

    if has_upper and has_lower:
        score += 1
    if has_digit and has_special:
        score += 1

    common_patterns = ("password", "123456", "qwerty", "letmein", "admin123", "jee2026")
    if any(p in password.lower() for p in common_patterns):
        errors.append("Password contains an overly common or predictable pattern.")
        score = max(0, score - 1)

    return PasswordCheckResult(valid=len(errors) == 0, score=min(score, 4), errors=tuple(errors))


def hash_password(password: str) -> str:
    """Hash a password using Argon2id (with unique cryptographic salt per password)."""
    if _ARGON2_AVAILABLE and _hasher is not None:
        return _hasher.hash(password)
    # Fallback strictly if argon2-cffi is not installed: scrypt with unique 16-byte salt
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt$16384$8$1${salt.hex()}${derived.hex()}"


def verify_password(password: str, password_hash: str) -> Tuple[bool, bool]:
    """Verify a password against its stored hash.

    Returns (is_valid, needs_rehash).
    Never raises on malformed hashes.
    """
    if not password or not password_hash:
        return False, False

    if password_hash.startswith("$argon2"):
        if not _ARGON2_AVAILABLE or _hasher is None:
            return False, False
        try:
            _hasher.verify(password_hash, password)
            return True, _hasher.check_needs_rehash(password_hash)
        except (VerifyMismatchError, InvalidHashError, ValueError):
            return False, False

    if password_hash.startswith("scrypt$"):
        parts = password_hash.split("$")
        if len(parts) != 6:
            return False, False
        _, n_s, r_s, p_s, salt_hex, expected_hex = parts
        try:
            derived = hashlib.scrypt(
                password.encode("utf-8"),
                salt=bytes.fromhex(salt_hex),
                n=int(n_s),
                r=int(r_s),
                p=int(p_s),
                dklen=len(bytes.fromhex(expected_hex)),
            )
            valid = hmac.compare_digest(derived.hex(), expected_hex)
            # Upgrade scrypt hashes to Argon2id when Argon2id is available
            return valid, bool(valid and _ARGON2_AVAILABLE)
        except ValueError:
            return False, False

    return False, False


def generate_secure_token(nbytes: int = 48) -> str:
    """Generate a cryptographically secure URL-safe random token."""
    return secrets.token_urlsafe(nbytes)


def hash_token(raw_token: str) -> str:
    """Compute SHA-256 hex digest of a high-entropy token for database storage."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def constant_time_equal(a: Optional[str], b: Optional[str]) -> bool:
    if a is None or b is None:
        return False
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def get_password_algorithm() -> str:
    return "argon2id" if _ARGON2_AVAILABLE else "scrypt"
