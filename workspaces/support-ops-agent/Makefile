.PHONY: dev api web worker install db-migrate db-init db-reset db-stamp lint test

# ─── 开发启动 ─────────────────────────────────────────────
dev:
	@echo "Starting API + Web + Worker in parallel..."
	@$(MAKE) -j3 api web worker

api:
	cd apps/api && uvicorn main:app --reload --port 8000

web:
	cd apps/web && npm run dev

worker:
	cd apps/worker && python worker.py

# ─── 安装依赖 ─────────────────────────────────────────────
install:
	cd apps/api && pip install -r requirements.txt
	cd apps/web && npm install

# ─── 数据库迁移 ──────────────────────────────────────────
# Normal path: run pending Alembic migrations
db-migrate:
	cd apps/api && python -m alembic upgrade head

# Alias kept for backward compatibility
db-init: db-migrate

# Hard reset (dev only): drop SQLite file, recreate from migrations
db-reset:
	cd apps/api && rm -f data/support_ops.db && python -m alembic upgrade head

# Brownfield stamp: mark all migrations as done on an existing DB that was
# created via create_all (run once when introducing Alembic to an existing DB)
db-stamp:
	cd apps/api && python -m alembic stamp head

# Generate a new migration (autogenerate from ORM models)
db-revision:
	cd apps/api && python -m alembic revision --autogenerate -m "$(MSG)"

# ─── Docker Compose ──────────────────────────────────────
up:
	docker compose up --build

down:
	docker compose down

logs:
	docker compose logs -f

# ─── 代码质量 ─────────────────────────────────────────────
lint:
	cd apps/api && ruff check . && ruff format --check .
	cd apps/web && npm run lint

format:
	cd apps/api && ruff format .

# ─── 测试 ────────────────────────────────────────────────
test:
	cd apps/api && pytest tests/ -v

test-unit:
	cd apps/api && pytest tests/unit/ -v

test-integration:
	cd apps/api && pytest tests/integration/ -v

test-api:
	cd apps/api && pytest tests/api/ -v

# ─── 环境检查 ─────────────────────────────────────────────
check-env:
	@test -f .env || (echo "Missing .env — run: cp .env.example .env" && exit 1)
	@echo ".env exists ✓"
