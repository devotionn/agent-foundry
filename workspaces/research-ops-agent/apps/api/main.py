"""
Research Ops Agent — FastAPI application entry point.

This module is responsible for:
- Application factory (create_app)
- Startup / shutdown lifecycle (lifespan)
- Router registration
- Global exception handling

Business logic lives in services/. Data access lives in repositories/.
"""
import logging
from contextlib import asynccontextmanager

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from apps.api.config import get_settings
from apps.api.database import create_all_tables, init_engine
from apps.api.routers.audit import router as audit_router
from apps.api.routers.health import router as health_router
from apps.api.routers.runs import router as runs_router
from apps.api.routers.tasks import router as tasks_router

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: initialise DB engine and optionally bootstrap schema.

    Dev default (create_db_on_startup=true):
      Calls create_all_tables() — fast, SQLite-friendly, NO migration history.
      Suitable for local development and CI test runs.

    Production (create_db_on_startup=false, Postgres):
      Engine is initialised but tables are NOT touched here.
      Run ``alembic upgrade head`` (or ``python scripts/db.py upgrade``) as a
      pre-startup step (e.g. the ``migrate`` service in docker-compose.yml).
    """
    settings = get_settings()
    init_engine(settings.database_url)
    if settings.create_db_on_startup:
        if not settings.database_url.startswith("sqlite"):
            raise RuntimeError(
                "CREATE_DB_ON_STARTUP=true is not supported with a non-SQLite "
                "database URL.  Set CREATE_DB_ON_STARTUP=false and run "
                "'alembic upgrade head' (or 'python scripts/db.py upgrade') "
                "before starting the API."
            )
        await create_all_tables()
    yield
    # Shutdown: nothing to teardown currently


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="Research Ops Agent API",
        version="0.1.0",
        description="Evidence-first research and analysis workbench.",
        docs_url="/docs" if settings.debug else None,
        redoc_url="/redoc" if settings.debug else None,
        lifespan=lifespan,
    )

    # ── Middleware ─────────────────────────────────────────
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3010",
            "http://localhost:8010",
            "http://127.0.0.1:8010",
            "http://localhost:8011",
            "http://127.0.0.1:8011",
            "null",          # file:// origin when opened directly in browser
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Routers ────────────────────────────────────────────
    app.include_router(health_router)
    app.include_router(tasks_router)
    app.include_router(runs_router)
    app.include_router(audit_router)

    # ── Static files (operator console) ───────────────────
    _web_dir = Path(__file__).resolve().parent.parent.parent / "apps" / "web"
    if _web_dir.exists():
        app.mount("/console", StaticFiles(directory=str(_web_dir), html=True), name="web")

    # ── Global exception handler ───────────────────────────
    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        # Log the full traceback server-side; never expose internal details to clients.
        log.exception(
            "Unhandled exception on %s %s",
            request.method,
            request.url.path,
        )
        return JSONResponse(
            status_code=500,
            content={"error": "INTERNAL_ERROR", "message": "An unexpected error occurred"},
        )

    return app


app = create_app()

