# syntax=docker/dockerfile:1
# API and CPU worker. No torch: the models that run here (Silero VAD, DPDFNet) are ONNX.
# Duplicates and clip finding use Olaf (AGPL-3.0) with Chromaprint's fpcalc as the duplicates fallback.
# Built from the locked environment: https://docs.astral.sh/uv/guides/integration/docker/

FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv

FROM python:3.13-slim-trixie@sha256:608ead88b4be5e5f73e861b3fc7cc07076c9565a907051140a252e4d7be36534 AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_COMPILE_BYTECODE_TIMEOUT=600 UV_PYTHON_DOWNLOADS=never
COPY requirements/api.lock /tmp/api.lock
RUN uv venv /opt/venv \
    && uv pip install --python /opt/venv/bin/python --no-deps --no-cache -r /tmp/api.lock

# The released Olaf CLI, checked against its sha256 (https://github.com/JorenSix/Olaf/releases/tag/v4.1.2).
# It needs only glibc; its FFmpeg is linked in.
FROM python:3.13-slim-trixie@sha256:608ead88b4be5e5f73e861b3fc7cc07076c9565a907051140a252e4d7be36534 AS olaf
ADD --checksum=sha256:0c9e7d708172e5a665ff91f10e2d42cd238581182ee780114194fd96a7a551c3 \
    https://github.com/JorenSix/Olaf/releases/download/v4.1.2/olaf_cli-linux-x86_64.tar.gz /tmp/olaf.tar.gz
RUN mkdir /opt/olaf \
    && tar -xzf /tmp/olaf.tar.gz -C /opt/olaf --no-same-owner

FROM python:3.13-slim-trixie@sha256:608ead88b4be5e5f73e861b3fc7cc07076c9565a907051140a252e4d7be36534 AS runtime
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && apt-get install -y --no-install-recommends curl ffmpeg libchromaprint-tools libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip uninstall --yes --quiet pip \
    && useradd --create-home --uid 1000 --user-group openaudio \
    && mkdir -p /app /data/media /data/scratch \
    && chown -R openaudio:openaudio /app /data
COPY --from=build /opt/venv /opt/venv
COPY --from=olaf /opt/olaf/olaf /usr/local/bin/olaf
# The licences travel with the binary (Olaf, FFmpeg, LMDB).
COPY --from=olaf /opt/olaf/LICENSE /opt/olaf/COPYING.LGPLv2.1 /opt/olaf/FFmpeg.md /opt/olaf/LMDB-LICENSE \
    /opt/olaf/LMDB-COPYRIGHT /usr/local/share/doc/olaf/
# Olaf reads this file beside its binary. The index is on the media volume, where FINGERPRINT_DIR points.
RUN printf '%s\n' '{"db_folder": "/data/media/fingerprints/db/", "cache_folder": "/data/media/fingerprints/cache/"}' \
    > /usr/local/bin/olaf_config.json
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
# Only what runs. The build inputs in this context (requirements/, pyproject.toml, openapi.json) stay
# out of the image; .dockerignore cannot drop the locks, which the stages above and below copy.
COPY --chown=openaudio:openaudio alembic.ini ./
COPY --chown=openaudio:openaudio alembic ./alembic
COPY --chown=openaudio:openaudio app ./app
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
