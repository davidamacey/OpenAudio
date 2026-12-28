# OpenAudio

Clean, extract, analyse and label audio on your own machine. FastAPI + Celery backend, SvelteKit 2/3 + Svelte 5
frontend (the open_speakers design), PostgreSQL 18 with VectorChord, Redis, files on a Docker volume. Design:
`docs/design/revival_plan.md`. Related: open_speakers (UI and standards benchmark), OpenTranscribe (its
audio engine runs here), run_openwebui (chat tools call `/v1`).

## Commands

- `./setup-openaudio.sh` writes `.env`; `./openaudio.sh start|stop|status|logs|health|models|samples|db`.
  `./openaudio.sh engine-models [--choose|--list|--status]` fills the audio engine's own store (`ENGINE_MODELS_DIR`).
  Which compose files apply is `COMPOSE_FILE` in `.env` (dev overlay, prod images, Open WebUI network).
- Ports: web 5473, API 5474, Flower 5475, PostgreSQL 5476, Redis 5477. No accounts; `API_TOKEN` guards `/v1`.
- Models live in `MODEL_STORE_DIR`, mounted read-only at `/models`; containers run offline. Only
  `scripts/download-models.sh` writes there (`models/manifest.yaml`, cards in `models/cards/`).
- Frontend (`cd frontend`): `npm run check`, `lint`, `test`, `build`; browser tests against a running stack:
  `BASE_URL=http://localhost:5473 npm run test:e2e`.
- Unit tests (as CI runs them, from the root):
  `.venv/bin/pytest -m 'not (db or gpu or e2e)' backend/tests tests/scripts integrations/openwebui/tests`;
  shell tests: `for t in tests/shell/test_*.sh; do timeout 300 "$t"; done`.
- Integration tiers run in a one-off dev container beside the running stack, whatever its mode
  (`DEV="env COMPOSE_FILE=docker-compose.yml:docker-compose.override.yml docker compose run --rm --no-deps"`):
  `$DEV backend pytest -m db`, `$DEV -e OPENAUDIO_E2E_URL=http://backend:8080 backend pytest -m e2e`,
  `$DEV celery-gpu-worker pytest -m gpu` (a free GPU). Database tests use `openaudio_test` and refuse any
  other name. Every tier and its command: `scripts/guards/tiers.toml`.
- Hooks: `.venv/bin/pre-commit run --all-files` (and `--hook-stage pre-push`) before merge.
- Locks: `scripts/lock-requirements.sh`.

## Architecture facts

- `backend/app`: `api/` (thin routes) → `services/` → `repositories/` (all SQL). Jobs: `workers/`, queues `cpu`,
  `gpu` (one GPU worker, one job at a time), `engine` (waits for the audio engine: `workers/engine_job.py`) and `query` (short requests someone waits for, such as search). Model code only in `app/ml/runners/` behind
  `app/ml/runtime.py`; a different serving engine replaces that layer.
- Models: Silero VAD, pyannote community-1 (who spoke when), CED-base (sound events),
  emotion2vec+, Parakeet and Whisper turbo (words), VoxLingua107 (language per turn), CLAP2 (search by description),
  Distill-MOS (speech quality), Audiobox Aesthetics (sound quality, in the engine), Voxtral Mini (questions).
- Noise removal and separation are calls to the engine (`engine/media_calls.py`, `handlers/sound_tools.py`), at
  the first engine that says it serves them: the one at `ENGINE_SOUND_URL` (`docker-compose.engine-sound.yml`, its own
  card and secret), then `ENGINE_URL` (`engine/routing.py`). An engine that is down keeps its work; nothing falls back.
- `ENGINE_SHARED` (`docker-compose.engine-shared.yml`, `scripts/shared-engine.sh`): the engine is an OpenTranscribe
  stack's. It is started, updated and given models there; `engine/owner.py` has what a person does about it.
- Clip finding and duplicates use Olaf, built into the backend image; its index is under the media volume and
  `python -m app.cli.fingerprints rebuild` remakes it. `python -m app.cli.backfill --steps ...` fills old recordings.
- "Read" questions send analysis text to `TEXT_LLM_URL`; "listen" questions send audio to Voxtral.
- Voxtral and the engine never share memory by chance: setup decides the layout (`listen_layout` in
  `scripts/cards.sh`, `LISTEN_LAYOUT`), and `services/ask.py` gives the reason when it is off.
- Design of the above: `docs/design/understanding_plan.md`.
- Cleaned, extracted, trimmed and redacted audio are child recordings; originals are never changed.
- A re-run replaces model annotations and keeps the ones a person edited.
