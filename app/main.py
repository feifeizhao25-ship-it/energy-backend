"""
Energy Intelligence Platform — FastAPI Application Entry Point
Production-grade async API with health check, CORS, GZip, Sentry.
"""
from contextlib import asynccontextmanager

import sentry_sdk
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.api.v1 import (
    auth,
    users,
    projects,
    resource,
    finance,
    operations,
    ai_assistant,
    research,
    billing,
    privacy,
)


# ── Lifespan (startup / shutdown) ─────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    if settings.SENTRY_DSN:
        sentry_sdk.init(
            dsn=settings.SENTRY_DSN,
            traces_sample_rate=0.1,
            environment=settings.ENVIRONMENT,
            release=settings.VERSION,
        )
    yield
    # Shutdown — add cleanup here (close DB pool, etc.)


# ── App factory ───────────────────────────────────────────────────────────────
app = FastAPI(
    title="Energy Intelligence API",
    description="AI-powered renewable energy decision platform — international edition",
    version=settings.VERSION,
    docs_url="/docs" if settings.docs_enabled else None,
    redoc_url="/redoc" if settings.docs_enabled else None,
    openapi_url="/openapi.json" if settings.docs_enabled else None,
    lifespan=lifespan,
)

# ── Middleware ────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(GZipMiddleware, minimum_size=1000)

# ── Global exception handler ──────────────────────────────────────────────────
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    if settings.DEBUG:
        raise exc
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "code": "INTERNAL_ERROR"},
    )


# ── Routers ───────────────────────────────────────────────────────────────────
V1 = "/api/v1"

app.include_router(auth.router,         prefix=V1, tags=["auth"])
app.include_router(users.router,        prefix=V1, tags=["users"])
app.include_router(projects.router,     prefix=V1, tags=["projects"])
app.include_router(resource.router,     prefix=V1, tags=["resource"])
app.include_router(finance.router,      prefix=V1, tags=["finance"])
app.include_router(operations.router,   prefix=V1, tags=["operations"])
app.include_router(ai_assistant.router, prefix=V1, tags=["ai"])
app.include_router(research.router,     prefix=V1, tags=["research"])
app.include_router(billing.router,      prefix=V1, tags=["billing"])
app.include_router(privacy.router,      prefix=V1, tags=["privacy"])


# ── Health check ──────────────────────────────────────────────────────────────
@app.get("/health", tags=["health"])
async def health_check():
    """Liveness probe — returns 200 if application is running."""
    return {
        "status": "ok",
        "version": settings.VERSION,
        "environment": settings.ENVIRONMENT,
    }


@app.get("/ready", tags=["health"])
async def readiness_check():
    """Readiness probe — checks DB connectivity."""
    from sqlalchemy import text
    from app.core.database import AsyncSessionLocal

    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        return {"status": "ready", "database": "connected"}
    except Exception as e:
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "database": "disconnected", "detail": str(e)},
        )
