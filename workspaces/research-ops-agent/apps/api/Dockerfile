FROM python:3.11-slim

WORKDIR /app

# Install Python dependencies
COPY apps/api/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

# Copy the full workspace (API, worker, packages, scripts, migrations)
COPY . .

# Add workspace root to PYTHONPATH so `from apps.api...` imports work
ENV PYTHONPATH=/app

# Default: run the API.  Override `command:` in docker-compose.yml for worker.
CMD ["uvicorn", "apps.api.main:app", "--host", "0.0.0.0", "--port", "8010"]
