"""
Support Ops Agent — FastAPI Application Entry Point
"""
import logging
import traceback
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from config import get_settings
from database import init_db
from audit.middleware import TraceIDMiddleware
from routers.health import router as health_router
from routers.tickets import router as tickets_router
from routers.reviews import router as reviews_router
from routers.agent_runs import router as agent_runs_router
from routers.messages import router as messages_router
from routers.knowledge import router as knowledge_router
from routers.traces import router as traces_router
from routers.eval_ import router as eval_router
from routers.admin import router as admin_router
from routers.audit import router as audit_router

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown lifecycle."""
    settings = get_settings()

    # Startup
    if settings.create_db_on_startup:
        await init_db()

    yield

    # Shutdown (cleanup if needed)


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="Support Ops Agent API",
        version="0.1.0",
        description="Internal support operations workbench — ticket-centric, HITL-first.",
        docs_url="/docs" if settings.debug else None,
        redoc_url="/redoc" if settings.debug else None,
        lifespan=lifespan,
    )

    # ── Middleware ─────────────────────────────────────────
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(TraceIDMiddleware)

    # ── Routers ───────────────────────────────────────────
    prefix = settings.api_prefix
    app.include_router(health_router, tags=["health"])
    app.include_router(tickets_router, prefix=prefix, tags=["tickets"])
    app.include_router(reviews_router, prefix=prefix, tags=["reviews"])
    app.include_router(agent_runs_router, prefix=prefix, tags=["agent"])
    app.include_router(messages_router, prefix=prefix, tags=["messages"])
    app.include_router(knowledge_router, prefix=prefix, tags=["knowledge"])
    app.include_router(traces_router, prefix=prefix, tags=["traces"])
    app.include_router(eval_router, prefix=prefix, tags=["eval"])
    app.include_router(admin_router, prefix=prefix, tags=["admin"])
    app.include_router(audit_router, prefix=prefix, tags=["audit"])

    # ── Global exception handler (no stack traces to clients) ─────
    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        log.error(
            "Unhandled exception path=%s error=%s\n%s",
            request.url.path,
            str(exc),
            traceback.format_exc(),
        )
        return JSONResponse(
            status_code=500,
            content={
                "detail": {
                    "error": "INTERNAL_ERROR",
                    "message": "An unexpected error occurred. Please try again or contact support.",
                }
            },
        )

    return app


app = create_app()
