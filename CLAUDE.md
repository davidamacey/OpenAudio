# OpenAudio

AI audio processing platform: multi-file analysis, cross-recording speaker tracking, audio extraction.
FastAPI backend, SvelteKit 2 + Svelte 5 frontend, Celery + Redis, PostgreSQL + pgvector,
MinIO, CUDA. Full plan: `docs/implementation-plan.md`. Related repos: OpenTranscribe at
`/mnt/nvm/repos/transcribe-app`, original SAM wrapper at `/mnt/nvm/repos/audioghost-ai`.

## Commands

- Everything runs through `./openaudio.sh`: `start dev|prod|gpu`, `stop`, `logs [service]`, `health`,
  `push` (shortcut for `scripts/build-push.sh`). First run: `./setup-openaudio.sh` (also the no-clone
  one-liner installer from the repo's `main`).
- Models are downloaded in containers, no host Python: `./scripts/download-models.sh`.
- Images (`davidamacey/openaudio-{backend,torch,sam,enhance,frontend}`): `./scripts/build-push.sh`
  (`--version=1.0`, `--no-push`). Pin a release with `IMAGE_TAG=1.0` in `.env` (default `latest`).
- Frontend (`cd frontend`): `npm run dev` (5173), `npm run build`, `npm run check`, `npm run lint`.
- Backend (`cd backend`, inside the container): `pytest`, `alembic upgrade head`,
  `alembic revision --autogenerate`, `ruff check .`, `ruff format .`, `mypy app`.
- ML tests need the owning worker container, with markers and timeouts:
  `docker compose exec celery-torch-worker pytest tests/test_ml_pipeline.py -m torch -v -s --timeout=600`
  (same shape: `celery-sam-worker -m sam` 600, `celery-enhance-worker -m enhance` 300,
  `celery-cpu-worker -m cpu` 300). Unit and auth tests:
  `docker compose exec backend pytest tests/ -m "not (torch or sam or enhance)" -v --timeout=120`.
- Pre-commit: `/mnt/nvm/repos/OpenAudio/.venv/bin/pre-commit run --all-files` before merge.

## Architecture facts

- Ports (54XX range, overridable in `.env`): frontend 5473, backend 5474 (container 8080), Flower 5475,
  PostgreSQL 5476, Redis 5477, MinIO 5478/5479.
- Celery routing lives in `backend/app/core/celery.py` (`task_routes`); app is `app.core.celery` in
  compose. Queues: `gpu` (diarize, YAMNet/BEATs/AST events, embeddings, CLAP), `sam`, `enhance`, and
  `cpu,utility,export,download,nlp`. One GPU worker per GPU, concurrency 1.
- Diarization: `pyannote/speaker-diarization-community-1`, WeSpeaker 256-dim embeddings, overlap
  detection (`backend/app/ml/pyannote_v4.py`).
- Vector search is pgvector in PostgreSQL (`backend/app/services/speaker_search.py`, cosine on 256-dim
  speaker embeddings); it replaced OpenSearch, which has no compose service. CLAP audio embeddings are 512-dim.
  `speakers.opensearch_indexed` in `database/init_db.sql` is a leftover column name.
- SAM Audio lite mode and VRAM budgets: `.claude/rules/sam-audio-lite.md` (loads under `backend/app/ml/`).

## Common issues

- CUDA OOM: smaller batch or model, or chunk the audio.
- MinIO: check `MINIO_ROOT_USER` /
  `MINIO_ROOT_PASSWORD` in `.env`. Stuck Celery tasks: check Redis, Flower at :5475.
- WaveSurfer not loading: check the audio format and CORS headers on the API.
