FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Reuse the same requirements as the API
COPY apps/api/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

# Copy all application code (worker shares the API's models + services)
COPY apps/api/ /app/apps/api/
COPY packages/ /app/packages/
COPY apps/worker/ /app/apps/worker/

# Create shared storage directory for ChromaDB
RUN mkdir -p /app/storage/chroma

# Set PYTHONPATH so imports resolve correctly:
#   - apps/api  : models, services, repositories, config, database, etc.
#   - packages  : agent (LangGraph), retrieval (ChromaDB)
#   - apps/worker: agent_worker.py is importable by worker.py
ENV PYTHONPATH=/app/apps/api:/app/packages:/app/apps/worker

WORKDIR /app/apps/worker

CMD ["python", "worker.py"]
