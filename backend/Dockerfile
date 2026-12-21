# syntax=docker/dockerfile:1
# API and CPU worker. No torch: the models that run here (Silero VAD, DPDFNet) are ONNX.
# Built from the locked environment: https://docs.astral.sh/uv/guides/integration/docker/

FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv

FROM python:3.13-slim-trixie@sha256:608ead88b4be5e5f73e861b3fc7cc07076c9565a907051140a252e4d7be36534 AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PYTHON_DOWNLOADS=never
COPY requirements/api.lock /tmp/api.lock
RUN uv venv /opt/venv \
    && uv pip install --python /opt/venv/bin/python --no-deps --no-cache -r /tmp/api.lock

FROM python:3.13-slim-trixie@sha256:608ead88b4be5e5f73e861b3fc7cc07076c9565a907051140a252e4d7be36534 AS runtime
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && apt-get install -y --no-install-recommends curl ffmpeg libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 1000 --user-group openaudio \
    && mkdir -p /app /data/media /data/scratch \
    && chown -R openaudio:openaudio /app /data
COPY --from=build /opt/venv /opt/venv
# `project` is a named build context, the repository root (docker-compose.yml, scripts/build-push.sh).
# hadolint ignore=DL3022
COPY --from=project VERSION /VERSION
# NUMBA_CACHE_DIR: librosa's numba cache cannot be written next to the root-owned site-packages.
ENV PATH=/opt/venv/bin:$PATH \
    VIRTUAL_ENV=/opt/venv \
    PYTHONPATH=/app \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    NUMBA_CACHE_DIR=/tmp/numba
WORKDIR /app
COPY --chown=openaudio:openaudio . .
EXPOSE 8080
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]

# Test and lint tools, used by docker-compose.override.yml only.
FROM runtime AS dev
COPY --from=uv /uv /usr/local/bin/uv
COPY requirements/dev.lock /tmp/dev.lock
RUN uv pip install --python /opt/venv/bin/python --no-deps --no-cache -r /tmp/dev.lock
USER 1000

FROM runtime AS prod
USER 1000
