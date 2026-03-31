"""
Centralised configuration — all settings come from here.
No os.getenv() calls elsewhere in the codebase.
"""
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Look for .env at workspace root (../../.env from apps/api/) then local .env
_API_DIR = Path(__file__).resolve().parent
_WORKSPACE_ROOT = _API_DIR.parent.parent
_ENV_FILES = tuple(
    str(p) for p in [_WORKSPACE_ROOT / ".env", _API_DIR / ".env"]
    if p.exists()
) or (".env",)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_ENV_FILES,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── App ───────────────────────────────────────────────
    app_name: str = "research-ops-agent"
    environment: str = "development"
    debug: bool = False

    # ── Database ──────────────────────────────────────────
    # Local dev default: SQLite file at ./data/app.db.
    # Production: set DATABASE_URL=postgresql+asyncpg://user:pass@host:5432/db
    database_url: str = "sqlite+aiosqlite:///./data/app.db"
    # DEV / TEST ONLY.  When True, calls create_all_tables() at startup which
    # bypasses Alembic version tracking.  Safe for local SQLite development.
    # Set CREATE_DB_ON_STARTUP=false in any managed (Postgres) environment and
    # run `alembic upgrade head` as a pre-startup step instead.
    create_db_on_startup: bool = True

    # ── API ───────────────────────────────────────────────
    api_host: str = "0.0.0.0"
    api_port: int = 8010

    # ── Worker ────────────────────────────────────────────
    worker_poll_interval: int = 5
    worker_lease_seconds: int = 120
    worker_heartbeat_interval: int = 30

    # ── Prompt / model governance ─────────────────────────
    # Set store_full_prompts=true only in isolated research environments.
    # When true, prompt_text and completion_text are stored after scrubbing.
    store_full_prompts: bool = False
    # Comma-separated field names whose values are redacted before storage.
    prompt_scrub_fields: str = "api_key,password,token,secret,ssn,credit_card,authorization"
    default_model_name: str = "mock"
    default_temperature: float = 0.0
    default_max_tokens: int = 4096    # Single source of truth for prompt/planner versioning.
    # Applied to run.planner_version, run.prompt_version, and each LlmCall.prompt_version.
    # Bump when prompts change so eval and audit can correlate regressions.
    default_prompt_version: str = "v1"

    # ── LLM API credentials ───────────────────────────
    # Picked up from environment / .env file automatically.
    dashscope_api_key: str = ""
    openai_api_key: str = ""
    # Leave empty to use the OpenAI default base URL.
    dashscope_base_url: str = ""
    # ── Eval ──────────────────────────────────────────────
    eval_baseline_path: str = "tests/fixtures/eval_baseline.json"
    # Maximum fractional degradation before CI gate fails (0.1 = 10%)
    eval_regression_threshold: float = 0.1

    # ── Auth (API key roles) ──────────────────────────────
    # Comma-separated API keys per role.
    # Leave ALL empty to disable auth (default for local dev + tests).
    api_key_header: str = "X-API-Key"
    admin_api_keys: str = ""
    analyst_api_keys: str = ""
    reviewer_api_keys: str = ""

    # ── Connector safety ──────────────────────────────────
    connector_timeout_seconds: float = 10.0
    connector_max_retries: int = 2

    # ── Connector providers ───────────────────────────────
    # Each connector has an explicit provider setting so the runtime mode
    # is unambiguous and auditable.
    #
    # Current status:
    #   web_search_provider  "mock"  -- only supported value; "serper" / "brave"
    #                                   are planned but not yet implemented.
    #   file_search_provider "mock"  -- only supported value; "qdrant" / "local"
    #                                   are planned but not yet implemented.
    #
    # Any value other than "mock" raises ValueError at connector construction
    # time so misconfiguration is visible immediately at startup.
    web_search_provider: str = "mock"
    web_search_api_key: str = ""   # required when web_search_provider != "mock"
    file_search_provider: str = "mock"
    qdrant_url: str = ""           # Qdrant server URL (file_search_provider="qdrant")
    qdrant_api_key: str = ""       # Qdrant API key (optional, for Qdrant Cloud)
    qdrant_collection: str = "research"

    # ── Bool coercion ─────────────────────────────────────
    # Accept common non-standard truthy/falsy strings that some CI/CD systems
    # inject (e.g. DEBUG=release, DEBUG=yes, DEBUG=no, STORE_FULL_PROMPTS=1).
    @field_validator("debug", "store_full_prompts", "create_db_on_startup", mode="before")
    @classmethod
    def _coerce_bool(cls, v: Any) -> bool:
        if isinstance(v, bool):
            return v
        if isinstance(v, int):
            return bool(v)
        if isinstance(v, str):
            return v.lower() in {"1", "true", "yes", "on"}
        return bool(v)

    @model_validator(mode="after")
    def _guard_create_db_on_startup(self) -> "Settings":
        """Refuse to allow create_db_on_startup=true against a non-SQLite DB.

        create_all_tables() bypasses Alembic version tracking.  Against
        Postgres this permanently corrupts the migration history, making future
        migrations unreliable.  Fail loudly at settings construction time so
        the misconfiguration is caught before the engine is even initialised.
        """
        if self.create_db_on_startup and not self.database_url.startswith("sqlite"):
            raise ValueError(
                "CREATE_DB_ON_STARTUP=true is not allowed with a non-SQLite "
                "DATABASE_URL.  Set CREATE_DB_ON_STARTUP=false and run "
                "'alembic upgrade head' (or 'python scripts/db.py upgrade') "
                "before starting the API or worker."
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
