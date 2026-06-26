FROM python:3.12-slim

WORKDIR /app

# Install system dependencies (needed for playwright, asyncpg, cryptography)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies before copying source (layer cache)
COPY pyproject.toml .
RUN pip install --no-cache-dir .

# Install Playwright browsers (for IRCTC automation)
RUN playwright install chromium --with-deps

COPY src/ ./src/

EXPOSE 8080

CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8080"]
