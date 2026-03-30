#!/bin/sh
# API container entrypoint.
# 1. Run Alembic migrations (idempotent — safe to run on every startup).
# 2. Start uvicorn.
set -e

echo "[entrypoint] Running database migrations..."
python -m alembic upgrade head

echo "[entrypoint] Starting API server..."
exec uvicorn main:app \
    --host 0.0.0.0 \
    --port "${API_PORT:-8000}" \
    --workers "${UVICORN_WORKERS:-1}"
