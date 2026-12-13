FROM python:3.11-slim

# Prevent Python cache files and enable immediate container logs
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# build-essential supports packages that require compilation
# libgomp1 is commonly required by faiss-cpu
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for Docker build caching
COPY requirements.txt .

# Install Python dependencies
RUN python -m pip install --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy the complete project (see .dockerignore: no .env, .git, databases or indexes)
COPY . .

# Non-root user. All state (SQLite, per-owner FAISS indexes, traces) lives in DATA_DIR, which production mounts
# from an encrypted EBS volume (see deploy/deploy.sh); without a mount it is ephemeral, as before.
ENV DATA_DIR=/app/data
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/data && chown -R appuser /app
USER appuser
VOLUME ["/app/data"]

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')" || exit 1

CMD ["streamlit", "run", "app.py",  \
     "--server.port=8501",  \
     "--server.address=0.0.0.0",  \
     "--server.headless=true",  \
     "--browser.gatherUsageStats=false"]


