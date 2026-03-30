# Smart Doc Agent — Makefile
# Usage: make <target>

PYTHON   := ..\..\..\.venv\Scripts\python.exe
API_DIR  := apps\api
WEB_DIR  := apps\web

.PHONY: help dev-api dev-web test test-unit test-api install-api lint clean

help:
	@echo.
	@echo   Smart Doc Agent — available targets:
	@echo.
	@echo   dev-api       Start FastAPI dev server with auto-reload
	@echo   dev-web       Start Next.js dev server
	@echo   test          Run all backend tests
	@echo   test-unit     Run unit tests only
	@echo   test-api      Run API tests only
	@echo   install-api   Install backend dependencies
	@echo   lint          Run ruff linter on backend
	@echo   clean         Remove __pycache__ and .pytest_cache
	@echo.

dev-api:
	cd $(API_DIR) && $(PYTHON) -m uvicorn main:app --reload --host 0.0.0.0 --port 8000

dev-web:
	cd $(WEB_DIR) && npm run dev

test:
	cd $(API_DIR) && $(PYTHON) -m pytest tests/ -v

test-unit:
	cd $(API_DIR) && $(PYTHON) -m pytest tests/unit/ -v

test-api:
	cd $(API_DIR) && $(PYTHON) -m pytest tests/api/ -v

install-api:
	$(PYTHON) -m pip install -r $(API_DIR)\requirements.txt

lint:
	cd $(API_DIR) && $(PYTHON) -m ruff check .

clean:
	for /d /r . %%d in (__pycache__) do @if exist "%%d" rd /s /q "%%d"
	if exist "$(API_DIR)\.pytest_cache" rd /s /q "$(API_DIR)\.pytest_cache"
