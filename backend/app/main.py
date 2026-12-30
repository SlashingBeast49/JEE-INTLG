from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api.v1 import admin, auth, intelligence, knowledge, mentor, practice, solutions, sync
from app.core.config import get_settings
from app.core.database import SessionLocal, engine, init_db
from app.core.security import get_password_algorithm
from app.services.seed_data import seed_database

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
logger = logging.getLogger("jee_intelligence")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    init_db()
    with SessionLocal() as db:
        counts = seed_database(db)
        if any(counts.values()):
            logger.info("Initial syllabus & bank seeded: %s", counts)
    logger.info(
        "JEE Intelligence backend ready (env=%s, password_algo=%s, email_provider=%s)",
        settings.app_env,
        get_password_algorithm(),
        settings.email_provider,
    )
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="JEE Intelligence API",
        version="1.0.0",
        description="AI-powered educational intelligence platform for JEE Main & JEE Advanced aspirants.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-CSRF-Token"],
    )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response: Response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if settings.is_production:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    @app.get("/api/v1/health", tags=["Health"])
    def health():
        return {
            "status": "ok",
            "service": "jee-intelligence-api",
            "password_algorithm": get_password_algorithm(),
            "ai_provider": settings.ai_default_provider,
            "email_provider": settings.email_provider,
        }

    @app.get("/api/v1/ready", tags=["Health"])
    def ready():
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ready", "database": "connected"}

    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(knowledge.router, prefix="/api/v1")
    app.include_router(practice.router, prefix="/api/v1")
    app.include_router(solutions.router, prefix="/api/v1")
    app.include_router(intelligence.router, prefix="/api/v1")
    app.include_router(mentor.router, prefix="/api/v1")
    app.include_router(admin.router, prefix="/api/v1")
    app.include_router(sync.router, prefix="/api/v1")

    return app


app = create_app()
