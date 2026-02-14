# =============================================================================
# OpenAudio Backend Dockerfile
# Multi-stage build for Base API server + CPU Celery workers
# No ML frameworks - for ML workers see Dockerfile.torch, .sam, .enhance, .tf
# =============================================================================

# -----------------------------------------------------------------------------
# Stage 1: Build Stage - Install Python dependencies with compilation
# -----------------------------------------------------------------------------
FROM debian:trixie-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.7 /uv /bin/uv

WORKDIR /build

# Install Python 3 and build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 \
    python3-dev \
    python3-venv \
    build-essential \
    gcc \
    g++ \
    libpq-dev \
    libsndfile1-dev \
    pkg-config \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements for layer caching
COPY requirements.txt .

# Create venv and install dependencies with uv (10-100x faster than pip)
RUN uv venv --python python3 /opt/venv
ENV VIRTUAL_ENV=/opt/venv PATH=/opt/venv/bin:$PATH
RUN uv pip install --no-cache -r requirements.txt

# -----------------------------------------------------------------------------
# Stage 2: Runtime Stage - Minimal production image with non-root user
# -----------------------------------------------------------------------------
FROM debian:trixie-slim

LABEL org.opencontainers.image.title="OpenAudio Backend" \
      org.opencontainers.image.description="AI-powered audio processing backend" \
      org.opencontainers.image.vendor="OpenAudio" \
      org.opencontainers.image.licenses="AGPL-3.0"

WORKDIR /app

# Install Python 3 and runtime dependencies only
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 \
    python3-venv \
    curl \
    ffmpeg \
    libpq5 \
    libsndfile1 \
    libgomp1 \
    libopenblas0 \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

# Create non-root user
RUN groupadd -r openaudio && \
    useradd -r -g openaudio -u 1000 -m -s /bin/bash openaudio && \
    mkdir -p /app/data/uploads /app/data/outputs /app/data/temp /app/flower-db && \
    chown -R openaudio:openaudio /app && \
    mkdir -p /home/openaudio/.cache/huggingface \
             /home/openaudio/.cache/torch \
             /home/openaudio/.cache/modelscope && \
    chown -R openaudio:openaudio /home/openaudio/.cache

# Copy Python venv from builder stage
COPY --from=builder --chown=openaudio:openaudio /opt/venv /opt/venv

# Environment variables
ENV PATH=/opt/venv/bin:$PATH \
    VIRTUAL_ENV=/opt/venv \
    PYTHONPATH=/app \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HF_HOME=/home/openaudio/.cache/huggingface \
    TRANSFORMERS_CACHE=/home/openaudio/.cache/huggingface/transformers \
    TORCH_HOME=/home/openaudio/.cache/torch \
    MODELSCOPE_CACHE=/home/openaudio/.cache/modelscope

# Copy application code
COPY --chown=openaudio:openaudio . .

# Switch to non-root user
USER openaudio

# Expose port
EXPOSE 8080

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=30s --retries=3 \
    CMD curl -f http://localhost:8080/health || exit 1

# Default command
CMD ["python3", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
