"""FastAPI application entrypoint for Alumnx AI Labs FDE Conversational Agent."""

import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api import analytics, auth, chat, conversations
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db.session import check_db_connectivity, dispose_engine
from app.rag.retriever import get_hybrid_retriever

settings = get_settings()
setup_logging(settings.log_level)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Startup and shutdown hooks."""
    logger.info(
        "Starting %s (env=%s, model=%s)",
        settings.app_name,
        settings.app_env,
        settings.gemini_model,
    )
    # Warm up embedded ChromaDB + BM25 index idempotently on startup
    try:
        retriever = get_hybrid_retriever()
        retriever.initialize()
    except Exception as exc:
        logger.warning("Startup RAG warm-up deferred: %s", exc)
    yield
    await dispose_engine()
    logger.info("Shutdown complete.")


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description=(
            "WhatsApp-style grounded Knowledge Base Q&A, privacy-first resume analysis "
            "with allowlisted MCP job matching, telemetry, and dual sentiment analytics."
        ),
        lifespan=lifespan,
    )

    app.state.limiter = chat.limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth.router)
    app.include_router(conversations.router)
    app.include_router(chat.router)
    app.include_router(analytics.router)

    @app.get("/health", tags=["system"])
    async def health_check() -> JSONResponse:
        db_ok, db_error = await check_db_connectivity()
        payload: dict[str, Any] = {
            "status": "ok" if db_ok else "degraded",
            "service": "alumnx-fde-agent",
            "model": settings.gemini_model,
            "database": "connected" if db_ok else "disconnected",
        }
        if db_error and settings.app_env == "development":
            payload["database_error"] = db_error
        status_code = 200 if db_ok else 503
        return JSONResponse(status_code=status_code, content=payload)

    return app


app = create_app()
