FROM python:3.11-slim

WORKDIR /app

# Install system deps for pypdf + chromadb C extensions
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Create storage dirs inside container (volume will mount over /data)
RUN mkdir -p /data/uploads /data/indexes

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
