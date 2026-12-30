# JEE Intelligence

> **Don't just track your marks. Understand your mind.**

A production-quality, AI-powered educational intelligence platform for **JEE Main** and **JEE Advanced** aspirants across Physics, Chemistry, and Mathematics.

## Core Architecture

- **Frontend (`frontend/`)**: Next.js (App Router), TypeScript, Tailwind CSS, Recharts, Framer Motion, Lucide Icons, KaTeX. Dark-first scientific SaaS interface.
- **Backend (`backend/`)**: Python, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic migrations, SymPy deterministic mathematical verification, NumPy/Pandas/Scikit-learn ready analytics.
- **Database**: PostgreSQL + `pgvector` + Redis (production via Docker Compose) with seamless SQLite fallback for local development and automated test execution.
- **Authentication & Security**:
  - Strictly **email and password** authentication (no Google login / OAuth).
  - **Argon2id** password hashing (`argon2-cffi`) with unique per-password salts and transparent parameter-upgrade rehashing.
  - HTTP-only secure session cookies + double-submit CSRF token validation.
  - Single-use, SHA-256-hashed, expiring email verification tokens (`/verify-email`) and password reset tokens (`/forgot-password`, `/reset-password?token=...`).
  - Anti-enumeration generic recovery responses, login & reset rate limiting, security response headers, and secret-redacted audit logging.
  - All academic submissions remain private; model training consent defaults to `false`.

## Intelligence Modules

1. **Student Intelligence Dashboard** (`/dashboard`) — Real metrics only; honest clean baseline for new students with zero fabricated charts.
2. **Solution Intelligence** (`/solution-intelligence`) — Step-by-step typed derivations and handwritten image uploads (up to 5 PNG/JPEG/WEBP images) with SymPy algebraic/numeric verification, first incorrect step isolation, and explicit distinction between mathematical correctness and conceptual understanding.
3. **Mistake DNA** (`/mistake-dna`) — Longitudinal tracking across 10 error categories, topic heatmaps, historical trends, repeated-pattern detection, and resolution tracking.
4. **Adaptive Question Engine** (`/practice`) — Verified Physics, Chemistry, and Mathematics problems ranked by mastery deficit, active mistake recurrence, and difficulty fit. Includes live timer and KaTeX rendering.
5. **Performance Intelligence** (`/performance`) — Difficulty-adjusted score, consistency index, difficulty bands, and uncertainty-bounded OLS accuracy trend estimates (never claims official JEE rank predictions).
6. **Personal AI Mentor** (`/mentor`) — Retrieval-augmented mentor grounded strictly in actual student database records.
7. **Academic Knowledge Base** (`/syllabus`) — Configurable `Subject → Chapter → Topic → Concept` hierarchy for Physics, Chemistry, and Mathematics.
8. **Admin & Evaluation Console** (`/admin`) — RBAC-protected monitoring, AI usage/cost tracking, flagged response queue, audit logs, and live reproducible evaluation runs.

## Quick Start (Local Development)

### 1. Environment Configuration
Copy `.env.example` to `.env` and set a strong `APP_SECRET_KEY`. Never commit real API keys.

### 2. Backend (FastAPI)
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
API docs are available at `http://localhost:8000/docs`. Health endpoints: `/api/v1/health` and `/api/v1/ready`.

### 3. Frontend (Next.js)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:3000`.

### 4. Automated Backend Tests
```bash
pytest backend/tests/test_full_platform.py -v
```

### 5. Deploy to Your Website (`thehsiddarth.com`)

#### Option A — 100% Web-Based App with Live Cloudflare D1 Sync (`index.html` + `app.html`)
Already live and pre-configured — **zero setup required for visitors**:
- **Cloudflare Worker API**: `https://jee-intelligence-api.thehsiddarth.workers.dev/api/v1` (source in [`cloudflare-worker/worker.js`](cloudflare-worker/worker.js))
- **Cloudflare D1 Database**: `jee-intelligence-db` (`apac` region, schema in [`cloudflare-worker/schema.sql`](cloudflare-worker/schema.sql))
- **Config**: [`cloud-config.js`](cloud-config.js) points `app.html` directly to your live Cloudflare Worker so email/password accounts, attempts, Mistake DNA, solutions, profile, and mentor history **automatically sync across all devices**.
- To publish `index.html`, `app.html`, and `cloud-config.js` on GitHub Pages, push to `main` and enable **Settings → Pages → Source: GitHub Actions** ([`.github/workflows/pages.yml`](.github/workflows/pages.yml)).
- *(Honest note: automated forgot-password email delivery on the Cloudflare Worker requires binding an email sender such as Resend or Cloudflare Email Service. Manual zero-server AES-GCM encrypted `.jeesync` export/import is also built in under Settings.)*

#### Option B — Live Backend on Render (`render.yaml`) + Full Next.js App on Vercel
1. Create a Render Blueprint from [`render.yaml`](render.yaml) to deploy the FastAPI backend + managed PostgreSQL database.
2. Set `FRONTEND_URL` and `ALLOWED_ORIGINS` on Render to your frontend URL (e.g. `https://jee.thehsiddarth.com,https://thehsiddarth.com`).
3. Deploy `frontend/` to Vercel with `NEXT_PUBLIC_API_BASE_URL=https://<your-render-api>/api/v1` (and optional `NEXT_PUBLIC_BASE_PATH` if serving under a subpath).
4. **Important security check:** upgrade `next` from `15.1.3` to a patched `15.x` release before serving public traffic (CVE-2025-66478).

### 6. Production Deployment (Docker Compose)
```bash
docker compose up --build -d
```
Runs PostgreSQL (`pgvector/pgvector:pg16`), Redis 7, FastAPI backend (with Alembic migration), and standalone Next.js frontend.

## Development Fallback Disclosure
- When `EMAIL_PROVIDER=console` (default), transactional verification/reset emails are queued without exposing raw tokens in logs. Configure `RESEND_API_KEY` or `SMTP_*` variables for live delivery.
- When `OPENAI_API_KEY` is unset, Solution Intelligence and Personal AI Mentor operate using the deterministic **SymPy + RAG fallback** engine and clearly label responses as development fallback output.
- When `pytesseract` / Vision APIs are unavailable, image uploads trigger an honest clarification prompt instead of fabricating unreadable handwriting.
- Seeded questions are tagged as **Original Curated Bank** and are never represented as official NTA/IIT JEE PYQs.
