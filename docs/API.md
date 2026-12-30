# Mock Test & Study History Support Note
# See backend/app/api/v1/practice.py for /mock-tests and /mock-tests/{id}/submit
# See backend/app/api/v1/intelligence.py for /study-history
# This file documents REST API contracts for JEE Intelligence v1.

# JEE Intelligence REST API (`/api/v1`)

## Health
- `GET /health` — Service status, active password algorithm (`argon2id`), AI/email provider mode.
- `GET /ready` — Verifies live database connectivity (`SELECT 1`).

## Authentication (Email & Password Only — No Google OAuth)
- `POST /auth/signup` — Registers a student account with Argon2id hashing and queues email verification token.
- `POST /auth/signin` — Verifies credentials, transparently rehashes if needed, creates HTTP-only session + CSRF cookies.
- `POST /auth/signout` — Revokes active session and clears cookies.
- `GET /auth/me` — Returns current authenticated user & student profile (never exposes password hash).
- `PATCH /auth/profile` — Updates onboarding profile, goals, daily availability, and data training consent.
- `GET /auth/sessions` — Lists active authenticated sessions.
- `POST /auth/sessions/revoke-all` — Revokes all active sessions.
- `POST /auth/forgot-password` — Issues SHA-256-hashed 25-min reset token with anti-enumeration generic response.
- `POST /auth/reset-password` — Validates single-use token, hashes new password with Argon2id, revokes all sessions.
- `POST /auth/verify-email` — Consumes single-use verification token.
- `POST /auth/resend-verification` — Sends fresh verification token (generic response).
- `DELETE /auth/account` — Permanently deletes user account and private academic records.

## Knowledge Base & Adaptive Practice
- `GET /knowledge/subjects`
- `GET /knowledge/syllabus/tree`
- `GET /knowledge/questions`
- `GET /knowledge/questions/{id}`
- `GET /practice/adaptive-queue`
- `POST /practice/sessions`
- `POST /practice/attempts`
- `GET /practice/mock-tests`
- `GET /practice/mock-tests/{id}`
- `POST /practice/mock-tests/{id}/submit`

## Intelligence Modules
- `POST /solutions/analyze` (multipart form: text + up to 5 PNG/JPEG/WEBP images)
- `GET /solutions`
- `POST /solutions/{id}/flag`
- `GET /intelligence/dashboard`
- `GET /intelligence/mistake-dna`
- `PATCH /intelligence/mistakes/{id}/resolve`
- `GET /intelligence/performance`
- `POST /intelligence/recommendations/{id}/complete`
- `GET /intelligence/study-history`
- `GET /mentor/conversations`
- `POST /mentor/conversations`
- `GET /mentor/conversations/{id}`
- `POST /mentor/conversations/{id}/messages`

## Administration (RBAC: `role == "admin"`)
- `GET /admin/overview`
- `GET /admin/users`
- `GET /admin/questions`
- `POST /admin/questions`
- `PATCH /admin/questions/{id}/status`
- `GET /admin/ai-usage`
- `GET /admin/flagged`
- `GET /admin/evaluations`
- `POST /admin/evaluations/run`
- `GET /admin/audit-logs`
