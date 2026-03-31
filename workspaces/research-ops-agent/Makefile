.PHONY: help api worker test up down db-upgrade db-downgrade db-current db-history db-new-migration

help:
	@echo "Targets:"
	@echo "  make api                       - run the FastAPI service on port 8010 (SQLite)"
	@echo "  make worker                    - run the background worker"
	@echo "  make test                      - run all tests (SQLite, no Postgres needed)"
	@echo "  make up                        - start Postgres + migrate + api + worker via docker compose"
	@echo "  make down                      - stop all docker compose services"
	@echo ""
	@echo "  make db-upgrade                - apply all pending Alembic migrations"
	@echo "  make db-downgrade              - roll back one migration"
	@echo "  make db-current                - show current migration revision"
	@echo "  make db-history                - show full migration history"
	@echo "  make db-new-migration name=... - generate autogenerate migration (needs live DB)"

api:
	cd apps/api && uvicorn main:app --reload --port 8010

worker:
	cd apps/worker && python worker.py

test:
	python -m pytest tests/ -q

up:
	docker compose up -d

down:
	docker compose down

# ── Database ────────────────────────────────────────────────────────────────
# All targets delegate to scripts/db.py which reads DATABASE_URL from .env.
# Override by prefixing: DATABASE_URL=postgresql+asyncpg://... make db-upgrade

db-upgrade:
	python scripts/db.py upgrade

db-downgrade:
	python scripts/db.py downgrade

db-current:
	python scripts/db.py current

db-history:
	python scripts/db.py history

db-new-migration:
	@test -n "$(name)" || (echo "Usage: make db-new-migration name=<description>" && exit 1)
	python scripts/db.py new-migration "$(name)"
