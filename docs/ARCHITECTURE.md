# JEE Intelligence — System Architecture

## High-Level Flow

```text
Next.js App Router (TypeScript + Tailwind + KaTeX + Recharts)
        │  HTTP-only session cookie + X-CSRF-Token header
        ▼
FastAPI REST API (/api/v1)
  ├── Security Middleware (CORS credentials, nosniff, DENY frame, HSTS in prod)
  ├── Auth Service (Argon2id, SHA-256 token digests, rate limiter, audit logs)
  ├── Knowledge & Adaptive Practice Engine
  ├── Solution Intelligence Orchestrator
  │     ├── Safe Image Validation & OCR Adapter (clarification guard)
  │     ├── Deterministic SymPy Equivalence & Step Verifier
  │     └── Configurable LLM Provider (OpenAI JSON / honest deterministic fallback)
  ├── Analytics Engine (Mastery, Mistake DNA, Performance Stats, OLS Forecast)
  ├── Personal AI Mentor (RAG over real student records)
  └── Admin & Reproducible Evaluation Framework
        │
        ▼
SQLAlchemy 2.0 ORM
  ├── Production: PostgreSQL 16 + pgvector + Redis 7
  └── Local dev / pytest: SQLite (foreign keys + WAL enabled)
```

## Security Controls
1. **Password Storage**: Argon2id (`time_cost=3, memory_cost=65536, parallelism=4, salt_len=16, hash_len=32`). Rehashed transparently when parameters change.
2. **Tokens**: High-entropy 48-byte URL-safe random tokens; only SHA-256 digests are persisted. Password reset tokens expire in 25 min, are single-use, and revoke all active sessions upon completion.
3. **Cookies & CSRF**: Session cookie is `HttpOnly`, `SameSite=Lax`, and forced `Secure` in production. State-changing requests validate the CSRF double-submit token.
4. **Uploads**: Restricted MIME types (`PNG`, `JPEG`, `WEBP`), max 8 MB, Pillow image decode verification, server-generated UUID filenames.
5. **Privacy**: Strict user-level query scoping (`user_id == current_user.id`), no cross-student leakage, opt-in-only model training consent (`false` by default), permanent account deletion endpoint.
