FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for layer caching
COPY apps/api/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

# Copy application code
COPY apps/api/ /app/apps/api/
COPY packages/ /app/packages/
COPY apps/worker/ /app/apps/worker/

# Create storage directories
RUN mkdir -p /app/storage/db /app/storage/chroma

# Set PYTHONPATH so imports resolve correctly
ENV PYTHONPATH=/app/apps/api:/app/packages:/app/apps/worker

WORKDIR /app/apps/api

EXPOSE 8000

# Make entrypoint executable and use it
RUN chmod +x entrypoint.sh

ENTRYPOINT ["./entrypoint.sh"]
