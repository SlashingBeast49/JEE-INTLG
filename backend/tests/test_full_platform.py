from __future__ import annotations

import io
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

# Ensure backend package is importable
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base, get_db
from app.core.rate_limit import rate_limiter
from app.core.security import get_password_algorithm, hash_password, hash_token, verify_password
from app.main import app
from app.models.auth import EmailVerificationToken, PasswordResetToken, StudentProfile, User
from app.services.email_service import email_service
from app.services.math_verifier import analyze_solution_steps, verify_expressions
from app.services.seed_data import seed_database


TEST_DB_PATH = BACKEND_DIR / "tests" / "_test_jee.db"


@pytest.fixture(scope="function")
def db_session_factory():
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()
    engine = create_engine(
        f"sqlite:///{TEST_DB_PATH.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with TestingSession() as db:
        seed_database(db)

    yield TestingSession

    engine.dispose()
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()


@pytest.fixture(scope="function")
def client(db_session_factory):
    rate_limiter.reset()
    email_service.enable_test_capture(True)

    def _override_get_db():
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    email_service.enable_test_capture(False)


def _extract_token(url: str) -> str:
    m = re.search(r"token=([^&\s]+)", url)
    assert m, f"Token not found in URL: {url}"
    return m.group(1)


STRONG_PW = "Quantum#Mechanics2026!"
NEW_STRONG_PW = "Rotational@Torque99!"


def test_argon2id_password_hashing():
    assert get_password_algorithm() == "argon2id"
    h1 = hash_password(STRONG_PW)
    h2 = hash_password(STRONG_PW)
    assert h1.startswith("$argon2id$")
    assert h1 != h2  # unique cryptographic salt per password
    ok, _ = verify_password(STRONG_PW, h1)
    assert ok is True
    bad, _ = verify_password("WrongPassword1!", h1)
    assert bad is False


def test_sympy_mathematical_verification():
    assert verify_expressions("1/2", "0.5").is_equivalent is True
    assert verify_expressions("2*pi", "2\\pi").is_equivalent is True
    assert verify_expressions("x^2 + 2x + 1", "(x+1)^2").is_equivalent is True
    assert verify_expressions("52", "50").is_equivalent is False

    report = analyze_solution_steps(
        explanation_text="u = 0\ns = 0.5 * 4 * 25\n2 * 25 = 45",
        student_answer="45",
        expected_answer="50",
    )
    assert report.first_invalid_step == 3
    assert report.final_answer_check.is_equivalent is False


def test_full_auth_security_lifecycle(client: TestClient, db_session_factory):
    # 1. Protected route requires authentication
    r = client.get("/api/v1/intelligence/dashboard")
    assert r.status_code == 401

    # 2. Signup
    signup_payload = {
        "full_name": "Aarav Verma",
        "email": "aarav@example.com",
        "password": STRONG_PW,
        "confirm_password": STRONG_PW,
        "accept_terms": True,
    }
    r = client.post("/api/v1/auth/signup", json=signup_payload)
    assert r.status_code == 201, r.text
    user_data = r.json()["user"]
    assert "password_hash" not in user_data
    assert user_data["email_verified"] is False

    # Verify hashed password in DB is Argon2id and never plaintext
    with db_session_factory() as db:
        u = db.execute(select(User).where(User.email == "aarav@example.com")).scalar_one()
        assert u.password_hash != STRONG_PW
        assert u.password_hash.startswith("$argon2id$")

    # 3. Duplicate registration prevention
    r_dup = client.post("/api/v1/auth/signup", json=signup_payload)
    assert r_dup.status_code == 409

    # 4. Email verification (single-use)
    outbox = email_service.get_test_outbox()
    verify_emails = [m for m in outbox if m["email_type"] == "email_verification"]
    assert len(verify_emails) == 1
    verify_token = _extract_token(verify_emails[0]["action_url"])

    # DB stores ONLY token hash, not raw token
    with db_session_factory() as db:
        evt = db.execute(select(EmailVerificationToken)).scalar_one()
        assert evt.token_hash != verify_token
        assert evt.token_hash == hash_token(verify_token)

    r_ver = client.post("/api/v1/auth/verify-email", json={"token": verify_token})
    assert r_ver.status_code == 200
    # Reusing verification token must fail
    r_ver_again = client.post("/api/v1/auth/verify-email", json={"token": verify_token})
    assert r_ver_again.status_code == 400

    # 5. Incorrect login rejected
    r_bad = client.post("/api/v1/auth/signin", json={"email": "aarav@example.com", "password": "Wrong#Password1"})
    assert r_bad.status_code == 401

    # 6. Successful sign in sets HTTP-only cookie
    r_in = client.post("/api/v1/auth/signin", json={"email": "aarav@example.com", "password": STRONG_PW})
    assert r_in.status_code == 200
    assert r_in.json()["user"]["email_verified"] is True
    assert client.cookies.get("jee_intel_session") is not None

    # 7. Forgot password returns generic message even for unknown email (no enumeration)
    r_fp_unknown = client.post("/api/v1/auth/forgot-password", json={"email": "nobody@example.com"})
    r_fp_real = client.post("/api/v1/auth/forgot-password", json={"email": "aarav@example.com"})
    assert r_fp_unknown.status_code == 200
    assert r_fp_real.status_code == 200
    assert r_fp_unknown.json()["message"] == r_fp_real.json()["message"]

    reset_emails = [m for m in email_service.get_test_outbox() if m["email_type"] == "password_reset"]
    assert len(reset_emails) == 1
    reset_token = _extract_token(reset_emails[0]["action_url"])

    # 8. Expired reset token is rejected
    with db_session_factory() as db:
        rt = db.execute(select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(reset_token))).scalar_one()
        rt.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        db.commit()

    r_exp = client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": NEW_STRONG_PW, "confirm_password": NEW_STRONG_PW},
    )
    assert r_exp.status_code == 400

    # Restore expiration and perform valid reset
    with db_session_factory() as db:
        rt = db.execute(select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(reset_token))).scalar_one()
        rt.expires_at = datetime.now(timezone.utc) + timedelta(minutes=20)
        db.commit()

    r_reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": NEW_STRONG_PW, "confirm_password": NEW_STRONG_PW},
    )
    assert r_reset.status_code == 200

    # 9. Reused reset token rejected
    r_reuse = client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": STRONG_PW, "confirm_password": STRONG_PW},
    )
    assert r_reuse.status_code == 400

    # 10. Existing session invalidated after reset
    assert client.get("/api/v1/auth/me").status_code == 401

    # 11. Old password rejected, new password works
    assert client.post("/api/v1/auth/signin", json={"email": "aarav@example.com", "password": STRONG_PW}).status_code == 401
    assert client.post("/api/v1/auth/signin", json={"email": "aarav@example.com", "password": NEW_STRONG_PW}).status_code == 200


def test_login_rate_limiting(client: TestClient):
    for _ in range(10):
        res = client.post("/api/v1/auth/signin", json={"email": "rate@example.com", "password": "BadPassword#1"})
        assert res.status_code == 401
    blocked = client.post("/api/v1/auth/signin", json={"email": "rate@example.com", "password": "BadPassword#1"})
    assert blocked.status_code == 429


def test_end_to_end_student_intelligence_workflow(client: TestClient, db_session_factory):
    # Register & sign in
    client.post(
        "/api/v1/auth/signup",
        json={
            "full_name": "Diya Nair",
            "email": "diya@example.com",
            "password": STRONG_PW,
            "confirm_password": STRONG_PW,
            "accept_terms": True,
        },
    )
    r_in = client.post("/api/v1/auth/signin", json={"email": "diya@example.com", "password": STRONG_PW})
    assert r_in.status_code == 200
    csrf = r_in.json()["csrf_token"]
    headers = {"X-CSRF-Token": csrf}

    # New student sees honest empty state (no fabricated stats!)
    dash0 = client.get("/api/v1/intelligence/dashboard").json()
    assert dash0["is_new_student"] is True
    assert dash0["summary"]["total_attempts"] == 0

    # Adaptive queue returns seeded verified questions
    queue = client.get("/api/v1/practice/adaptive-queue?limit=5").json()
    assert len(queue) == 5
    q0 = queue[0]

    # Submit an incorrect attempt to verify Mistake DNA + recommendation loop
    wrong_ans = "9999" if q0["question_type"] == "numerical" else "D"
    r_att = client.post(
        "/api/v1/practice/attempts",
        headers=headers,
        json={"question_id": q0["id"], "submitted_answer": wrong_ans, "time_spent_seconds": 140},
    )
    assert r_att.status_code == 200

    # Submit a handwritten/typed step-by-step solution into Solution Intelligence
    r_sol = client.post(
        "/api/v1/solutions/analyze",
        headers=headers,
        data={
            "problem_statement": "Distance with u=0, a=4, t=5",
            "expected_answer": "50",
            "student_answer": "45",
            "typed_explanation": "u = 0\ns = 0.5 * 4 * 25\n2 * 25 = 45",
        },
    )
    assert r_sol.status_code == 200
    sol_json = r_sol.json()
    assert sol_json["analysis"]["first_incorrect_step_number"] == 3
    assert sol_json["analysis"]["mathematical_correctness"] is False

    # Upload invalid file type rejected
    r_bad_file = client.post(
        "/api/v1/solutions/analyze",
        headers=headers,
        files={"files": ("bad.txt", b"not an image", "text/plain")},
    )
    assert r_bad_file.status_code == 400

    # Upload valid PNG image triggers honest OCR clarification guard when OCR/LLM isn't installed
    buf = io.BytesIO()
    Image.new("RGB", (60, 60), color=(255, 255, 255)).save(buf, format="PNG")
    buf.seek(0)
    r_img = client.post(
        "/api/v1/solutions/analyze",
        headers=headers,
        files={"files": ("step1.png", buf.read(), "image/png")},
    )
    assert r_img.status_code == 200

    # Mistake DNA reflects real logged mistakes
    dna = client.get("/api/v1/intelligence/mistake-dna").json()
    assert dna["has_data"] is True
    assert dna["total_mistakes"] >= 1

    # Personal AI Mentor responds strictly grounded in real records
    conv = client.post("/api/v1/mentor/conversations", headers=headers, json={"title": "My Progress"}).json()
    msg_res = client.post(
        f"/api/v1/mentor/conversations/{conv['id']}/messages",
        headers=headers,
        json={"content": "What are my repeated mistakes and what should I revise today?"},
    )
    assert msg_res.status_code == 200
    assert "1 recorded attempt" in msg_res.json()["assistant_message"]["content_markdown"]

    # Student cannot access admin routes
    assert client.get("/api/v1/admin/overview").status_code == 403

    # Cross-device web workspace sync round-trip
    s0 = client.get("/api/v1/sync/state")
    assert s0.status_code == 200
    assert s0.json()["exists"] is False
    s_put = client.put(
        "/api/v1/sync/state",
        headers=headers,
        json={"workspace_json": {"attempts": [{"qId": "JI-PHY-009", "isCorrect": True}], "mistakes": []}},
    )
    assert s_put.status_code == 200
    assert s_put.json()["synced"] is True
    s1 = client.get("/api/v1/sync/state")
    assert s1.status_code == 200
    assert s1.json()["exists"] is True
    assert s1.json()["workspace_json"]["attempts"][0]["qId"] == "JI-PHY-009"

    # Promote user to admin directly in DB to verify admin overview & live evaluation runner
    with db_session_factory() as db:
        u = db.execute(select(User).where(User.email == "diya@example.com")).scalar_one()
        u.role = "admin"
        db.commit()

    ov = client.get("/api/v1/admin/overview")
    assert ov.status_code == 200
    assert ov.json()["total_questions"] >= 15

    ev = client.post("/api/v1/admin/evaluations/run", headers=headers, json={"task_type": "math_answer"})
    assert ev.status_code == 200
    assert ev.json()["metrics"]["accuracy_pct"] == 100.0
    ev2 = client.post("/api/v1/admin/evaluations/run", headers=headers, json={"task_type": "error_classification"})
    assert ev2.status_code == 200
    assert ev2.json()["metrics"]["accuracy_pct"] >= 80.0
