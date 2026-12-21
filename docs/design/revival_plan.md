# Revival plan: OpenAudio works end to end, to standard

Written 2026-12-20 for branch `revive/2026-12` (never pushed). Goal: upload any audio or video, clean ("wash"),
separate, analyse and hand-label it, export labels and audio, and call it all as a tool from Open WebUI; current
packages and models, a fresh PostgreSQL + VectorChord schema, the open_speakers UI. Code the audits found wrong is
rewritten, not patched. A different serving engine is **later**; model loading only goes behind one interface (3.3).
Inputs: `.claude/work/audit/{backend,frontend,infra,models}.md` (BE, FE, IN, MO), open_speakers
`docs/design/cleanup_plan.md`, run_openwebui `docs/hearth_chat_tools.md` and `hearth/webui/tools/hearth_switchboard.py`.
Appendix A maps every audit finding to a task.

## 0. Ground rules

- Phase 0 is coordinator only (section 4). Then three lanes (`lane-waves` skill), one agent and worktree each
  (`.claude/worktrees/{a-backend,b-infra,c-ui}`, branches `lane/<name>` from `revive/2026-12`), no file with two
  owners. Lane A: Opus (schema and architecture); B and C: Sonnet.
- Lanes run light checks only: ruff, mypy, pure unit tests in the shared repo `.venv` (no DB, Redis, Docker, GPU),
  `docker compose config -q`, shellcheck, hadolint, `npm run check/build/test`; never `--all-files`. Only lane C
  installs (it changes `package-lock.json`). Conventional commits, one concern each, failing test first for every
  fix, `--no-ff` merges, no push or tag, never `--no-verify`. Nobody reads `.env`.
- Before using or upgrading a dependency or model: read its docs or model card at the pinned version, cite it in
  the commit body, and use its built-in features. Every model task names its fallback (section 3.4).
- Standards that apply and how they are checked: `api.md` (thin handlers, job queue, bounds; tests + review),
  `database.md` (integer keys, cursor paging, index + query-plan test per query; tests), `python.md`, `svelte.md`,
  `docker.md`, `shell.md`, `security.md` (hooks + Trivy), claude-setup standards 02, 03, 06, 08, 09, 11, 13, 14, 17.
- GPU: never run anything on a GPU without a `relay` grant (section 6.3). Nothing in phase 0 or the lanes uses one.
- Public repo: no LAN addresses, host paths, tokens or e-mails in committed files; host paths go behind env vars.

## 0a. Owner changes, 2026-12-20 (these override anything below)

- The old data was test data. The old Docker volumes, their backup and the `_legacy/` weights are **deleted**.
  Drop A12 (legacy import), its wave step 6 import part, the "Legacy" acceptance row and open question 4.
- Use the latest suitable model for every task, weights in the NAS audio folder, each with a model card.
  Retired models' weights (AST once CED passes, pyannote segmentation-3.0, unused CLAP) are removed after the wave.
- Done means fully built and working end to end, with tests: every feature has an automated test that runs in
  the wave, including a committed Playwright suite for the UI flows. The UI is polished and the README shows it
  with screenshots.

- Added tasks (lanes A and C, each with tests): batch clean/analyze/export; trim silence and split at pauses;
  voice clip set export (one speaker's clips plus `metadata.csv`); mute or bleep regions or words into a new
  version; record from the microphone (webm/opus upload). Later, not now: restoration/dereverb, sound search.
- UI: modern, matching open_speakers; clean, extract and label are complete guided workflows (A/B compare,
  audition stem and residual, keyboard-first editing with undo and autosave).

## 1. What is broken (short)

- **Will not build or install** (IN 1-11): installer writes junk into `.env`; dev frontend image fails; enhance image
  cannot import (MO F1); SAM resolves conflict, git deps unpinned (IN 4, 6, MO F3, F4); nothing locked (IN 7, MO F10);
  MinIO image no longer pullable (MO F2); `CUDA_VISIBLE_DEVICES` hides the GPU (IN 8).
- **Wipes data**: the documented test command drops the live database (BE C2).
- **Analysis**: default YAMNet cannot run (BE C1); re-runs duplicate rows (C3); speaker match 500s (C4); embeddings
  probably never stored (C5); most formats cannot be decoded (C6); cleaned and separated audio is a dead end (H1);
  retry, export, clustering and plugin API broken (H2-H7); blocking handlers, fan-out lists, whole-file RAM (H8-H10).
- **Missing for the job**: label editing, provenance, label sets, label export, transcription, clean-then-analyse,
  bulk review (BE "What is missing" 1-7).
- **UI and standards**: ~770 palette classes, god pages, dead buttons, no tests, broken lint, ffmpeg.wasm in git,
  Kit 2 / Tailwind 3 (FE 2, 4); one hook type, vacuous mypy, no guards, CI, locks, digests, Trivy (IN "gates").

## 2. Decisions taken (owner, 2026-12-20)

1. Full frontend rebuild in the open_speakers design (dark only).
2. MinIO removed; files on a shared volume behind a storage interface (3.3). Old volumes untouched; backups (raw
   `tgz` per volume) in `.claude/work/volume-backup-2026-12-20/`.
3. PostgreSQL 18 + pgvector types + VectorChord indexes, new volume, fresh baseline (3.2), old data imported (A12).
4. Models as in 3.4. YAMNet, BEATs and AST are dropped as features; CLAP is dropped as a feature (no audit shows a
   working feature that uses it: BE "Search", MO F7) and its weights stay only as SAM Audio support files.
5. Weights in `/mnt/nas/ai/models/audio/` (moved by the coordinator: `hub/`, `emotion2vec_plus_large/`,
   `imagebind/`, `_legacy/`, `MODEL_CARD.md`, `cards/`), mounted read-only; one downloader writes there (B7).
6. Integration: `/v1/*` tool surface, an Open WebUI tool in `integrations/openwebui/`, and the network overlay.
7. Cleaned and separated outputs are recordings; labels are created, edited, split, merged, reassigned, bulk-edited,
   imported and exported (RTTM, Audacity, CSV, JSON, SRT, VTT, TextGrid).
8. Serving engine: later; model code sits behind `app/ml/runtime.py` (3.3).

## 3. Cross-lane contract (fixed now; changes go through the coordinator)

### 3.1 Environment (B writes compose and `.env.example`; A reads in `app/core/config.py`)

| Variable | Default | Meaning |
| --- | --- | --- |
| `COMPOSE_FILE` | `docker-compose.yml:docker-compose.override.yml` | overlays; prod and `docker-compose.openwebui.yml` are added here |
| `IMAGE_TAG` | `latest` | `davidamacey/openaudio-{backend,gpu,frontend,postgres}` |
| `FRONTEND_PORT`, `BACKEND_PORT`, `FLOWER_PORT`, `POSTGRES_PORT`, `REDIS_PORT` | 5473, 5474, 5475, 5476, 5477 | 5478/5479 (MinIO) are retired |
| `API_BIND_ADDRESS` | `0.0.0.0` | host side of the API and frontend ports; Postgres, Redis, Flower always `127.0.0.1` |
| `API_TOKEN` | empty (off) | when set, `/v1/*` needs `Authorization: Bearer`; compared with `secrets.compare_digest` |
| `PUBLIC_BASE_URL` | `http://localhost:5473` | base for links returned by `/v1` (recording page) |
| `CORS_ALLOW_ORIGINS` | `http://localhost:5473,<http://localhost:5173>` | explicit list, never `*` with credentials |
| `OPENWEBUI_NETWORK` | empty | external network for the Open WebUI overlay only |
| `POSTGRES_USER/PASSWORD/DB`, `REDIS_PASSWORD` | generated by setup | refuse to start on a placeholder; URL-escaped in DSNs |
| `MODEL_STORE_DIR` | `./model_store` | host path mounted `:ro` at `/models` (owner sets the NAS path) |
| `HF_HOME` / `HF_HUB_CACHE` | `/models` / `/models/hub` | with `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1` in every runtime container |
| `EMOTION2VEC_DIR`, `IMAGEBIND_CKPT`, `DPDFNET_DIR` | `/models/emotion2vec_plus_large`, `/models/imagebind/imagebind_huge.pth`, `/models/dpdfnet` | plain checkpoints |
| `MEDIA_DIR`, `SCRATCH_DIR` | `/data/media`, `/data/scratch` | on volume `openaudio_media`, shared by API and workers |
| `GPU_DEVICE_ID` | `0` | host card for the GPU worker (`device_ids` only, no `CUDA_VISIBLE_DEVICES`) |
| `GPU_MEMORY_LIMIT_GB` | empty | per-process cap; registry budget |
| `MODEL_IDLE_TIMEOUT` | `300` | idle unload seconds |
| `CPU_WORKER_CONCURRENCY` | `4` | bounds RAM (BE H10) |
| `MAX_UPLOAD_MB`, `MAX_AUDIO_SECONDS` | `2048`, `14400` | enforced at ingest |
| `TOOL_MAX_WAIT_S` | `120` | longest `wait_s` a `/v1/jobs` call may ask for |
| `JOB_MAX_DELIVERIES` | `2` | poison-file limit (BE M7) |
| `HF_TOKEN` | empty | downloader only; never passed to runtime containers |

Removed: `MINIO_*`, `AUTH_ENABLED`, `JWT_*`, `ENCRYPTION_KEY`, `DEFAULT_ADMIN_*`, `RATE_LIMIT_*`, `COMPUTE_TYPE`,
`VITE_WS_URL`, `VITE_FLOWER_PORT`, `NODE_ENV`, `TORCH_DEVICE`, `USE_GPU`, `PYANNOTE_MODEL`, `MODEL_CACHE_DIR`,
`CUDA_VISIBLE_DEVICES` and every unread setting (IN "Stale variables"); the wave runs the `env-audit` skill.

### 3.2 Database schema (A owns models and the baseline; fresh database `openaudio`, volume `openaudio_pg18_data`)

Image `davidamacey/openaudio-postgres` (B, `docker/postgres/Dockerfile`), the method of OpenProcessor's
`docker/postgres/Dockerfile` (read only): `pgvector/pgvector:0.8.7-pg18-trixie` by digest plus the
`postgresql-18-vchord` 1.5.0 `.deb` of the maintained fork `pgsty/vchord`, sha256-checked; run with
`-c shared_preload_libraries=vchord,pg_stat_statements`; PG 18 mounts its volume at `/var/lib/postgresql`. Read and
cite first: <https://vchord.pgsty.com/docs/vchord/getting-started/installation/> (TensorChord images marked obsolete),
<https://vchord.pgsty.com/docs/vchord/usage/indexing/>, <https://github.com/tensorchord/VectorChord> (reuses pgvector
types). Baseline: `CREATE EXTENSION vchord CASCADE` (pulls `vector`), `pg_trgm`; SQLAlchemy
`pgvector.sqlalchemy.Vector(256)`, pgvector operators (`<=>` cosine), `vchordrq.probes` set per the indexing page.

Conventions: every table `id bigint GENERATED ALWAYS AS IDENTITY` primary key; tables reachable from the API also
`public_id uuid NOT NULL UNIQUE DEFAULT gen_random_uuid()` (only `public_id` leaves the API); `created_at`,
`updated_at timestamptz NOT NULL DEFAULT now()`; enums as Postgres enums with frozen value lists in the revision;
constraint names from a naming convention (`op.f()`); every foreign key indexed; ORM relationships `lazy="raise"`.

| Table | Key columns and constraints | Indexes |
| --- | --- | --- |
| `collections` | `name text NOT NULL`, `description` | unique `lower(name)`; `(created_at DESC, id DESC)` |
| `recordings` | `parent_id → recordings ON DELETE CASCADE NULL`; `derivation enum(original, cleaned, stem, residual, excerpt)`; `derived_by_run_id → analysis_runs NULL`; `name`, `original_filename`; `origin enum(upload, url, import, derived)`; `source_sha256 char(64)`; `original_key`, `canonical_key` (FLAC), `peaks_key`; `container`, `codec`, `duration_s double`, `sample_rate int`, `channels smallint`, `size_bytes bigint`; `status enum(ingesting, ready, failed)`, `error`; CHECK `(parent_id IS NULL) = (derivation = 'original')` | `(created_at DESC, id DESC)`; `(parent_id)`; partial unique `(source_sha256) WHERE parent_id IS NULL`; `(status)`; trigram on `name` |
| `collection_recordings` | `collection_id`, `recording_id` (both cascade), `added_at`; PK both | `(recording_id)` |
| `model_versions` | `model_key text` (HF id or package), `revision text` (commit sha or version), `task enum(vad, diarization, embedding, events, emotion, transcription, enhance, separation, features)`, `licence` | unique `(model_key, revision)` |
| `analysis_runs` | `recording_id` cascade; `job_id → jobs NULL`; `kind` (same enum as `task`); `model_version_id NOT NULL`; `params jsonb`; `status enum(running, succeeded, failed)`; `is_current bool`; `started_at`, `finished_at` | partial unique `(recording_id, kind) WHERE is_current`; `(job_id)` |
| `speakers` | per recording: `recording_id` cascade, `run_id` cascade, `local_label` (`SPEAKER_00`), `display_name NULL`, `identity_id → identities NULL ON DELETE SET NULL`, `embedding vector(256) NULL`, `speech_s`, `segment_count` | unique `(recording_id, run_id, local_label)`; `(identity_id)`; `vchordrq (embedding vector_cosine_ops)` |
| `identities` | people across recordings: `name`, `notes`, `centroid vector(256)`, `verified bool` | unique `lower(name)`; `vchordrq (centroid vector_cosine_ops)` |
| `label_classes` | user label vocabulary: `name`, `description`, `color_index smallint`, `hotkey char(1) NULL` | unique `lower(name)`; unique `hotkey` |
| `annotations` | every time region: `recording_id` cascade; `layer enum(speech, speaker, overlap, event, emotion, transcript, label)`; `run_id → analysis_runs NULL` (NULL = made by a person); `source enum(model, model_edited, human)`; `start_s`, `end_s double` CHECK `0 <= start_s < end_s`; `label text`; `label_class_id NULL`; `speaker_id → speakers NULL ON DELETE SET NULL`; `confidence real NULL` CHECK 0..1; `attrs jsonb` (validated per layer); `edited_at`, `edited_by text NULL` | `(recording_id, layer, start_s, id)`; `(run_id)`; `(speaker_id)`; `(label_class_id)`; `(layer, confidence) WHERE source = 'model'` (review queue); trigram on `label` |
| `transcript_words` | `annotation_id` cascade, `idx int`, `start_s`, `end_s`, `word`, `confidence`, `speaker_id NULL` | unique `(annotation_id, idx)` |
| `audio_features` | `recording_id` PK/FK cascade, `run_id`, `loudness_lufs` (BS.1770 via ffmpeg `ebur128`), `true_peak_dbtp`, `bpm`, `key`, `spectral jsonb` | |
| `jobs` | `kind enum(ingest, url_import, analyze, vad, diarization, events, emotion, transcription, features, enhance, separation, export, label_import, cluster, align, legacy_import)`; `status enum(queued, running, cancelling, succeeded, failed, cancelled, skipped)`; `progress real`; `recording_id NULL` cascade; `collection_id NULL`; `parent_job_id NULL`; `params jsonb` (validated by a per-kind schema); `summary text`; `error text`; `celery_id`; `deliveries smallint`; `requested_via enum(ui, tool, upload, retry)`; `started_at`, `finished_at` | `(created_at DESC, id DESC)`; `(status, created_at)`; `(recording_id, created_at DESC)`; `(parent_job_id)` |
| `job_outputs` | `job_id` cascade; `kind enum(audio, labels, archive, report)`; `format`; `storage_key`; `media_type`; `size_bytes`; `recording_id NULL` (when the output became a recording) | `(job_id)`; `(recording_id)` |
| `settings` | `key text PK`, `value jsonb` | only keys something reads (BE L5, FE "Settings") |

Re-run rule (BE C3, missing 2): a successful run marks the earlier run of that `(recording, kind)` not current and,
in the same transaction, deletes that run's annotations whose `source = 'model'`; `model_edited` and `human` rows
are kept. Dropped tables: `audio_files`, `tasks`, `users`, `refresh_tokens`, `sound_events`, `speaker_segments`,
`vad_segments`, `emotion_segments`, `overlap_regions`, `separation_results`, `exports`, `audio_metrics`,
`system_settings` (all replaced above). Every repository query gets an index above and a query-plan test.

### 3.3 Storage and runtime interfaces (A)

- `app/storage/base.py` `Storage` protocol: `put(key, src_path)`, `open(key)`, `local_path(key)`, `exists(key)`,
  `delete_prefix(prefix)`, `size(key)`. `LocalStorage(MEDIA_DIR)` is the only implementation. Keys:
  `recordings/<public_id>/{original.<ext>,canonical.flac,peaks.json}`, `outputs/<public_id>.<ext>`. Keys are built
  from ids only, never from user file names (BE H6). Scratch: `tempfile.TemporaryDirectory(dir=SCRATCH_DIR)` per task.
- `app/ml/runtime.py`: `ModelRunner` (`key`, `revision`, `vram_gb`, `load()`, `unload()`) and one interface per
  task returning plain dataclasses: `Diarizer`, `EventTagger`, `EmotionClassifier`, `Transcriber`, `Enhancer`,
  `Separator`, `VoiceActivity`. Workers call only these. A registry with a VRAM budget and idle unload owns loading.
  This is the seam a later serving engine replaces; nothing else imports model libraries.

### 3.4 Models (verify each card at the pinned revision; record the revision in `models/manifest.yaml`)

| Task | Model (store path) | Runs on | Fallback if the card or a smoke test fails |
| --- | --- | --- | --- |
| Denoise | `Ceva-IP/DPDFNet` 48 kHz (`dpdfnet` 0.6.0, ONNX) → `/models/dpdfnet` | cpu worker | SAM Audio "speech" isolation (A10) |
| Events | `mispeech/ced-base` (transformers, `trust_remote_code` at a pinned commit) → `hub/` | gpu | `MIT/ast-finetuned-audioset-10-10-0.4593` (already in `hub/`) |
| Diarization + embeddings | `pyannote/speaker-diarization-community-1` + WeSpeaker ResNet34-LM (in `hub/`), pyannote.audio 4.2.0 | gpu | none; fail loudly (no silent 3.1 fallback, MO F8) |
| Separation | `facebook/sam-audio-small` / `-base` + judge, pe-a-frame, CLAP, text encoders, ImageBind (in store) | gpu | split SAM into its own image (3.6) |
| Emotion | emotion2vec+ large (`/models/emotion2vec_plus_large`), funasr 1.4.30 | gpu | `emotion2vec_plus_base` |
| VAD | Silero VAD 6.3 ONNX (ships in the wheel) | cpu | Silero 5 ONNX |
| Transcription | `nvidia/parakeet-tdt-0.6b-v3` (NeMo 3.1; copy from `/mnt/nas/ai/models/opentranscribe/parakeet-tdt-0_6b-v3` when its sha256 matches HF) | gpu | `openai/whisper-large-v3-turbo` via transformers `return_timestamps="word"`; also used for languages Parakeet lacks |

### 3.5 HTTP API (A provides; C consumes through generated types; B's tool file consumes `/v1`)

UI surface `/api/v1` (trusted network, no accounts). Lists take `cursor` and `limit` (max 200) and return
`{"items": [...], "next_cursor": str|null}`. Ids are `public_id`. Errors are `{"detail": str, "code": str}`.

- Recordings: `POST /recordings` (multipart `file`, `collection_id?`) → 202 `{recording, job}`;
  `POST /recordings/import-url` `{url}` (SSRF-checked on every redirect hop); `GET /recordings?collection&status&
  derivation&q`; `GET|PATCH|DELETE /recordings/{id}` (delete removes children and files);
  `GET /recordings/{id}/audio?variant=canonical|original` (HTTP Range via Starlette `FileResponse`);
  `GET /recordings/{id}/peaks`; `GET /recordings/{id}/versions`.
- Work: `POST /recordings/{id}/analyze` `{"steps": [vad|diarization|events|emotion|transcription|features],
  "options": {...}}` → one chained job; `POST /recordings/{id}/clean` `{"strength": 0..1, "normalize_lufs":
  number|null}` → job → child `cleaned`; `POST /recordings/{id}/separate` `{"prompt", "start_s?", "end_s?",
  "size": small|base, "keep_residual": bool}` → job → child `stem` (+ `residual`).
- Labels: `GET /recordings/{id}/annotations?layer&cursor`; `POST /recordings/{id}/annotations`;
  `PATCH|DELETE /annotations/{id}`; `POST /annotations/{id}/split` `{"at_s"}`; `POST /annotations/merge` `{"ids"}`;
  `POST /annotations/bulk` `{"ids", "set": {label|label_class_id|speaker_id|layer}}` or `{"ids", "delete": true}`;
  `GET /review?layer&max_confidence&cursor` (low-confidence model rows); `POST /recordings/{id}/labels/import`
  (RTTM, Audacity, CSV, JSON); `GET|POST|PATCH|DELETE /label-classes`.
- Speakers: `GET /recordings/{id}/speakers`; `PATCH /speakers/{id}` `{display_name, identity_id}`; `POST
  /speakers/merge` `{"source_ids", "target_id"}` (same recording, source ≠ target, stats and embedding recomputed);
  `GET /speakers/{id}/matches?limit=5`; CRUD `/identities`, `POST /identities/{id}/merge`, `GET .../appearances`.
- Collections: CRUD; `POST|DELETE /collections/{id}/recordings` `{"ids"}`; `POST /collections/{id}/cluster`
  `{"threshold"}` → job; `POST /collections/{id}/align` `{"method": correlation|transient|timestamp}` → job.
- Exports: `POST /exports` `{"recording_ids", "kind": labels|audio|stems|speaker_clips|collection, "format":
  rttm|audacity|csv|json|srt|vtt|textgrid|wav|flac|mp3|zip, "layers?", "start_s?", "end_s?"}` → job;
  `GET /outputs/{id}/download`.
- Jobs: `GET /jobs?status&recording&kind`; `GET /jobs/{id}`; `POST /jobs/{id}/cancel`; `POST /jobs/{id}/retry`.
- System: `GET /health` (liveness), `GET /health/ready` (db, redis, workers, storage), `GET /models`
  (`[{key, task, revision, state: absent|idle|loading|loaded, vram_gb, licence}]`), `GET /system` (GPU, workers,
  free space), `GET|PUT /settings` (analysis defaults that upload and `/analyze` read).
- Celery queues: `cpu` (ingest, URL import, VAD, enhance, features, export, label import, cluster, align, legacy
  import), `gpu` (diarization, events, emotion, transcription, separation; one worker, solo pool, concurrency and
  prefetch 1). Task names `openaudio.<kind>`. Cancel is cooperative (`cancelling` checked between chunks).

Tool surface `/v1` (bearer when `API_TOKEN` is set; shape copied from the hearth switchboard's needs):

- `GET /v1/operations` → `{"operations": [{"id", "summary", "params", "ready", "reason"}]}`; ids `clean`,
  `separate`, `diarize`, `transcribe`, `tag`, `emotion`, `label` (VAD + diarize + transcribe + tag), `export`.
- `POST /v1/jobs`: multipart `file` or JSON `source_url` or `recording_id`, plus `operation`, `params` (JSON) and
  `wait_s` (0..`TOOL_MAX_WAIT_S`, awaited without blocking the loop) → 202 `{"job_id", "status", "poll"}`, or 200
  with the finished body below. Unknown operation 404, bad params 400, too long or big 413.
- `GET /v1/jobs/{id}` → `{"job_id", "operation", "status": queued|running|succeeded|failed|cancelled, "progress",
  "summary": "plain sentences", "recording": {"id", "name", "url": "<PUBLIC_BASE_URL>/r/<id>"}, "outputs":
  [{"id", "name", "kind": audio|labels, "format", "media_type", "bytes", "url": "/v1/outputs/<id>"}],
  "error": null}`; `GET /v1/outputs/{id}` streams the file.

### 3.6 Images and pins (versions from MO section 1, read 2026-12-20; let the resolver reject, never force)

- `openaudio-backend` (API + cpu worker, no torch): `python:3.13-slim-trixie` and `uv` 0.14.0 by digest, Debian
  ffmpeg. fastapi 0.168.3, uvicorn 0.58.0, python-multipart 0.0.37, sqlalchemy 2.1.10, psycopg[binary] 3.3.10,
  alembic 1.20.1, pgvector 0.5.1, celery 5.7.0, flower 2.2.0, redis 8.2.1 (kombu's bound), pydantic 2.14.4,
  pydantic-settings 2.16.4, httpx 0.29.0, structlog 26.1.0, numpy 2.5.x, scipy 1.18.1, librosa 1.1.0 (read its
  change notes), soundfile 0.14.0, soxr, onnxruntime 1.32.0, silero-vad 6.3 (ONNX; if it pulls torch, load its ONNX
  file directly), dpdfnet 0.6.0, mutagen 1.48.1. Dropped: minio, passlib, python-jose, bcrypt, email-validator,
  imohash (streamed sha256), pydub, sentence-transformers, slowapi, aiofiles. Dev: pytest 9.2.0, pytest-cov 7.1.0,
  pytest-timeout, ruff 0.17.8, mypy 2.5.0, pre-commit 4.7.0.
- `openaudio-gpu`: Python 3.13 (3.12 only if a needed wheel lacks cp313), `torch` 2.14.1, `torchaudio` 2.11.1,
  `torchvision` 0.29.x from the cu130 index, `torchcodec` 1.0.0, `transformers` 5.27.1, `huggingface-hub` 2.8.0,
  `pyannote.audio` 4.2.0, `funasr` 1.4.30 + `modelscope` 1.40.3, `nemo-toolkit[asr]` 3.1.0, `sam-audio` at
  `bb4c6999` with ImageBind `53680b02`, dacvae `414c2078`, CLAP fork `b85cb7ec`, perception_models `e72b6810`
  (installed `--no-deps` from one lock). No xformers. If sam-audio does not run on transformers 5: a second image
  `openaudio-sam` on the same base and torch with transformers 4.x and queue `sam` (MO 3.2). If NeMo does not
  resolve: Whisper only, Parakeet recorded as a follow-up.
- Locks: `backend/requirements/{api,dev,gpu}.in` → `.lock` with `uv pip compile --exclude-newer 2026-12-21`,
  as open_speakers `scripts/lock-worker-requirements.sh`.
- Services: `redis:8.12.2-alpine` by digest (open_speakers pin), `openaudio-postgres` (3.2), frontend on Node 26 by
  digest, `nginxinc/nginx-unprivileged` by digest on 8080 with a 600 s proxy read timeout.
- Frontend: exactly the open_speakers pins in FE section 1 (Kit 3.5.3, Svelte 5.63.0, Vite 8.4.4, Tailwind 4.3.5,
  TS ~6.0, wavesurfer 8.1.2, @lucide/svelte 1.94.0, vitest 5.1.2) plus eslint 10.17.0, eslint-plugin-svelte 3.24.1,
  typescript-eslint 8.76.0, prettier 3.10.3 + plugin 4.2.0, `@hey-api/openapi-ts` 0.99.0 (types only).

## 4. Phase 0: coordinator only, before any lane

1. `git switch -c revive/2026-12` from `main`. Test safety (BE C2): `backend/tests/conftest.py` forces
   `POSTGRES_DB=openaudio_test` and aborts unless the name ends in `_test`; a test proves the abort.
2. Standards bootstrap with the `repo-bootstrap` skill from `/mnt/nvm/repos/claude-setup` (`templates/pre-commit`,
   `templates/guards`, `templates/ci`, `templates/alembic`): all four hook types installed (pre-commit, commit-msg,
   pre-push, pre-merge-commit); meta hooks, detect-private-key, gitleaks with a history scan, conventional commit
   message, ruff 0.17.8 (own commit), mypy as a local hook on the repo `.venv` (std 13), shellcheck, shfmt,
   hadolint, actionlint, markdownlint, prettier; `npm run check/lint/test` at pre-push, not every commit;
   `scripts/guards/` ratchets with baselines (file size, broad except, `noqa` without reason, dead code,
   duplicates) and test-integrity guards (assertion, skip count, tier matrix, parity ledger); `.github/workflows`
   for hooks and unit tests; pytest config moved into `backend/pyproject.toml` with markers and `--strict-markers`;
   root `pyproject.toml` licence AGPL-3.0; version 0.2.0 from `VERSION` only; `CHANGELOG.md`, `SECURITY.md`;
   `.gitignore` covers `.claude/{worktrees,tmp,work}`; `git rm --cached -r frontend/static/ffmpeg`.
3. Locks: `backend/requirements/{api,dev}.in` from 3.6, compiled and installed into `.venv` so lanes can run ruff,
   mypy and unit tests (`gpu.*` is lane B's). Then `relay send` open_speakers and OpenTranscribe a heads-up about a
   later GPU wave, commit, and create the three worktrees from this commit.

## 5. Lanes

### Lane A: backend (Opus)

Owns `backend/app/**`, `backend/workers/**` (moved to `backend/app/workers/`),
`backend/alembic/**`, `backend/alembic.ini`, `backend/tests/**`, `backend/pyproject.toml`, `backend/openapi.json`,
`database/` (deleted). Milestone M1 = A1-A3, committed first; the coordinator merges it early for lane C's types.

1. A1 Settings: one `Settings` with only the 3.1 variables, URL-escaped DSN, placeholder refusal; delete the rest.
2. A2 Schema: SQLAlchemy models for 3.2; new baseline `0001_baseline` (old 001-006 removed; old databases go
   through A12, never through `upgrade`); naming convention; tests: fresh upgrade, downgrade-upgrade round trip,
   `alembic check`, single head (`migration-safety` skill, `templates/alembic`).
3. A3 Pydantic schemas and routers for 3.5 with stub services; `backend/app/cli/export_openapi.py` writes
   `backend/openapi.json`; a test fails when it is stale. Then in order (failing test first, SQL only in the
   repository layer, handlers plain `def` or truly async):
4. A4 Storage (3.3) and ingest: streamed upload with size bound and sha256; dedupe on hash links the existing
   recording to the requested collection (M13); ffprobe for true duration and sample rate; ffmpeg transcode to
   canonical FLAC (C6, IN "video"); peaks computed once and stored (FE "waveform peaks"); `MAX_AUDIO_SECONDS`
   enforced (H10); delete removes children and their files (M8, BE "delete leaves objects").
5. A5 Jobs: one dispatch table `kind → task + kwargs schema` used by upload, `/analyze`, `/v1` and retry (H4);
   a test binds every dispatched call with `inspect.signature(task.run).bind` (BE "Tests"); chains with
   `link_error` that marks later jobs `skipped`, plus a beat job reaping stale `queued` jobs (M2); upload
   auto-analysis is the same chain and reads `settings` (M3, BE "Auto-processing", L5); delivery count and
   `JOB_MAX_DELIVERIES` (M7); cooperative cancel; DB session closed during inference (M6); temp dirs per task
   (M5); one `update_job` helper (L4).
6. A6 Analysis workers on the runtime interfaces: VAD; diarization taking embeddings from pyannote 4's
   `output.speaker_embeddings` with errors raised, overlap regions stored as `overlap` annotations (C5, BE
   "Diarization"); CED events with real AudioSet names and a loud failure when the label map is missing (M4);
   emotion skipping segments under the model's minimum instead of writing "neutral 0" (M4); features with
   BS.1770 loudness from ffmpeg `ebur128` and honest names (BE "Feature extraction"); transcription (A11).
   All follow the re-run rule (C3). Audio read in chunks via soundfile/torchcodec, resampled with soxr (H10).
7. A7 Clean and separate: DPDFNet output and SAM stems become child recordings with `derived_by_run_id` (H1);
   optional loudness normalisation step (BE missing 6); SAM model warm-up only in the GPU worker (L7).
8. A8 Speakers and identities: match returns the top N by cosine through the `vchordrq` index (C4); merge rejects
   source = target and recomputes stats and embedding (M1); clustering writes identities without in-place JSONB
   (H2, H3); collection membership comes from `collection_recordings` (M9).
9. A9 `app/ml/runtime.py` interfaces and registry with VRAM budget and idle unload; remove the silent 3.1
   fallback (F8); delete YAMNet, BEATs, AST, DeepFilterNet, essentia wrapper, `wespeaker` registry entry,
   `analyze_audio_metrics`, `workers/celery_app.py`, `minio_service.py`, `storage/minio_storage.py`, auth,
   users, plugin routes (L1-L3, H7, H12, F5-F7, F9).
10. A10 Labels: annotations CRUD, split, merge, bulk, review queue, label classes, `source`/`edited_at` handling
    (BE missing 1-3, 7); importers and exporters for RTTM, Audacity, CSV, JSON, SRT, VTT, TextGrid with
    round-trip tests (missing 4); audio exports cut the region before resampling with soxr (BE "Export"), per-
    speaker zips (H5), collection zips named by `public_id` with all layers in the JSON (H6).
11. A11 Transcription: Parakeet with word timestamps, Whisper turbo fallback by language or load failure; words
    assigned to speakers by overlap with diarization turns; transcript and words stored as in 3.2 (missing 5).
12. A12 `app/cli/import_legacy.py`: reads a `pg_dump` of the old schema and a directory of old MinIO objects,
    maps `audio_files → recordings` (re-ingested to canonical FLAC), `speakers`, segments, events, VAD and
    emotions → `annotations` with `source = model` and a `legacy` model version; idempotent by sha256; prints
    counts per table. Tested on a small synthetic dump.
13. A13 `/v1` tool surface (3.5) over the same services; bearer check; `summary` text built from run results.
14. A14 Search: trigram label and name search with escaped input (M12); the "semantic" search is removed.
15. A15 Health: `/health` cheap; `/health/ready` with bounded checks off the event loop (H8, IN 21-22).

Checks: `ruff check`, `ruff format --check`, `mypy app` (strict on new modules), `pytest -m "not (db or gpu)"`
in `.venv`. DB and GPU tests are written now and run in the wave (markers `db`, `gpu`, `e2e`; 30 s synthetic
fixtures generated in tests, no committed audio).

### Lane B: infra, models, integration (Sonnet)

Owns `docker-compose*.yml`, `docker/postgres/**`,
`backend/Dockerfile*`, `backend/.dockerignore`, `backend/requirements/gpu.*`, `scripts/**` except
`scripts/guards/**`, `openaudio.sh`, `setup-openaudio.sh`, `.env.example`, `frontend/Dockerfile.*`,
`frontend/nginx.conf`, `frontend/.dockerignore`, `models/**`, `integrations/openwebui/**`, `tests/shell/**`,
`.github/**` (after phase 0).

1. B1 Images: `backend/Dockerfile` (API + cpu worker, no torch, IN 18), `backend/Dockerfile.gpu` (one GPU image,
   3.6), delete `Dockerfile.torch`, `.sam`, `.enhance`; multi-stage, slim, non-root, every FROM and `uv` by digest,
   `uv pip install --no-deps -r <lock>` (IN 4-7, 17, 31); `.dockerignore` excludes `.env*`, tests, caches.
2. B2 `docker/postgres/Dockerfile` (3.2) and `scripts/build-push.sh` building all four images; Trivy gate from
   `templates/trivy_gate.sh` with a reasoned allowlist (IN 31).
3. B3 `gpu.in` → `gpu.lock` (3.6) with the SAM split as the documented fallback; `scripts/lock-requirements.sh`.
4. B4 Compose after open_speakers: `x-env`/`x-service`/`x-gpu` anchors, `image:` in the base file, `COMPOSE_FILE`
   in `.env.example` (IN 11), `!reset` in prod, per-service environment instead of `env_file` (IN 28), infra on
   loopback and `API_BIND_ADDRESS` (IN 25), healthchecks with `condition: service_healthy` and a real beat check
   (IN 22), `device_ids` only (IN 8), `MODEL_STORE_DIR:/models:ro` everywhere with the 3.1 offline env (IN 12-14),
   volumes `openaudio_pg18_data` and `openaudio_media` (old volumes never named), `no-new-privileges`, Redis
   password from env not the command line, Flower on loopback. `docker-compose.offline.yml` merged or removed.
5. B5 `docker-compose.openwebui.yml`: `backend` joins `default` and external `${OPENWEBUI_NETWORK:?}` with alias
   `openaudio-api` (open_speakers file as the model).
6. B6 Scripts: one `scripts/common.sh` (log, colours, GPU detect, password generation; IN "Duplicated"); fix the
   prompt to `>&2` and skip prompts when not a TTY (IN 1, 10); `openaudio.sh` uses compose health, scopes `clean`
   to the project label and removes named volumes explicitly (IN 21, 24); `download-models.sh` follows
   `COMPOSE_FILE` (IN 15); token passed as `-e HF_TOKEN` (IN 30); `scripts/download-samples.py` runs in the
   backend container. Shell tests in `tests/shell/` for the prompt and the `.env` writer.
7. B7 Downloader, the only writer to the store: `models/manifest.yaml` (id, repo, pinned revision, allow
   patterns, target `hub` or folder, sha256 for plain files, licence, gated, task, status) and `models/cards/`
   (start from the 16 cards now in `/mnt/nas/ai/models/audio/cards/`, add DPDFNet, CED, Parakeet, Whisper turbo);
   `download-models.sh` downloads to `.part`, verifies sha256, renames (IN 16), fetches SAM's full sub-model set
   (IN 13), writes `cards/<id>.md` and regenerates `MODEL_CARD.md`; `--verify` works offline; `--list-extra`
   reports files not in the manifest and deletes nothing. Each model's card is read at the pinned revision first.
8. B8 `integrations/openwebui/openaudio_tools.py` + `openaudio_tools.valves.json` + `README.md`, modelled on
   `hearth_switchboard.py`: Valves `base_url` (`http://openaudio-api:8080`), `api_key`, `timeout_s`,
   `max_wait_s`; methods `list_audio_operations`, `clean_audio(file_id, strength)`, `separate_audio(file_id,
   prompt)`, `transcribe_audio(file_id, language)`, `label_audio(file_id)`, `audio_job_status(job_id)`. Reads only
   files the user uploaded in that chat (owner check as in `_read_chat_file`), posts to `/v1/jobs`, reports
   progress through `__event_emitter__`, stores audio results through Open WebUI's file upload with
   `kind: audio` metadata, returns an inline player plus the summary and the OpenAudio link; one-sentence errors.
   Unit tests with a fake server.
9. B9 Frontend images: Node 26 by digest, `npm ci`, `.dockerignore`, nginx-unprivileged, proxy `/api`, `/v1`,
   `/health` with 600 s read timeout; dev image on 5173 with scripts copied before install (IN 2, 3; FE 4).
10. B10 CI: image build and Trivy job, `docker compose config -q` for each overlay combination.

Checks: `docker compose config -q` per overlay (openwebui with a dummy network), shellcheck, shfmt, hadolint,
`tests/shell/*.sh`, the tool's unit tests; `rg -in minio` finds nothing in owned files.

### Lane C: UI (Sonnet)

Owns `frontend/src/**`, `frontend/static/**`, `frontend/package*.json`,
`frontend/*.config.*`, `frontend/tsconfig.json`, `frontend/scripts/**`.

Reference, read only: `/mnt/nvm/repos/open_speakers/frontend` (OS) and the Cropwright kit it came from
(`/mnt/nvm/repos/OpenProcessor/.claude/worktrees/int-v080/frontend/src`). Copy the files in FE section 1, rename to
OpenAudio, add no UI library. Read <https://svelte.dev/docs/kit/migrating-to-sveltekit-3>, the Vite 8 and Tailwind 4
upgrade guides and the wavesurfer 8 changelog first.

1. C1 Upgrades, one commit each: Kit 3 + Vite 8 + TS 6 (options into `sveltekit({...})`, delete
   `svelte.config.js`); Tailwind 4 (delete tailwind/postcss configs, autoprefixer); `@lucide/svelte`; eslint
   config so `npm run lint` works; vitest; delete `@ffmpeg/*`, `audioExtraction.ts`, `copy-ffmpeg.js`,
   `static/ffmpeg`. Adapter output `build/`, matching B9.
2. C2 Tokens and kit: OS `app.css` plus audio tokens (speaker palette as `--speaker-1..8`, layer colours for
   speech, event, emotion, transcript, label); `PageShell`, `PageHeader`, `EmptyState`, `ErrorState`, `Skeleton`,
   `Icon`, `Modal`, `ConfirmDialog`, `Toasts`, `Announcer`, `BulkBar`, `AudioPlayer`, `CopyBlock`; from Cropwright
   only when used: `Tabs`, `Segmented`, `Menu`, `Kbd`, `Disclosure`, `FilePicker`, `DataTable` with their tests;
   `designRules.scan.test.ts`.
3. C3 Shell: OS layout, `AppSidebar` with `navEntries` (Audio: Library, Collections, Speakers; Work: Jobs, Review,
   Exports; System: Models, Settings), top-bar chips from `/health/ready` and `/system`; `/` redirects to `/library`.
4. C4 API layer (after A's M1 merge): `npm run gen:api` generates `src/lib/api/types.ts` from
   `backend/openapi.json`; one axios client with `errorMessage`; one module per resource; no snake/camel guessing;
   job polling in one store with backoff that stops when idle (FE "ProcessingStatus").
5. C5 Library: card grid with filters (collection, status, derivation, server search), cursor "Load more",
   selection, bulk bar (Analyze, Add to collection, Export, Delete with `ConfirmDialog` and one bulk request),
   upload dialog with `FilePicker` (any audio or video, server transcodes).
6. C6 Workbench `/r/[id]`, split into components under `lib/components/workbench/`: `Waveform` (wavesurfer 8 with
   server peaks and the official Timeline, Regions, Zoom, Minimap, Hover plugins); `LabelLanes` (speaker, speech,
   event, emotion, transcript, label; click seeks, drag edits bounds); inspector tabs Labels (list, add from
   region, edit, split at playhead, merge, reassign speaker, bulk relabel, label classes with hotkeys, keyboard
   L / [ / ] / S / Delete with a shortcut overlay), Transcript (words follow playback, click seeks), Speakers
   (rename, merge, link to identity, matches), Clean (strength, normalise, separate by prompt and range; result
   versions listed with A/B and "open"), Jobs (real progress, cancel, retry); primary "Analyze" with a step menu;
   Export dialog (labels in all formats, region audio, stems, per-speaker clips) with job progress and download.
7. C7 Other pages: Collections (cards; detail = multitrack with align), Speakers (identities gallery, appearances
   drawer, merge, rename), Jobs, Review (low-confidence queue, accept / fix / delete with keyboard), Exports,
   Models (store state, VRAM, licence), Settings (analysis defaults only, `/v1` and Open WebUI setup snippet,
   About and licence line). Delete landing, AboutModal, SettingsModal, old auth pages and every dead component
   and wrapper in FE section 2.
8. C8 Every list has skeleton, empty and error states; every error reaches a toast (no `console.error` only);
   icon buttons labelled; 430 px layout works.

Checks: `npm run check`, `npm run lint`, `npm test` (scan test included), `npm run build`, `npm audit`.

## 6. Integration wave (coordinator only)

1. Merge `--no-ff`: A's M1 (early), then B, A, C; `npm run gen:api`, drift goes to the owning lane. Run
   `.venv/bin/pre-commit run --all-files`; `npm ci && npm run check && npm run lint && npm test && npm run build`.
2. Check free space; build images one at a time (`scripts/build-push.sh --no-push`), Trivy gate on each.
3. GPU booking: `relay who`, `relay inbox`, then `relay send` to open_speakers (holds GPU 0 by loan) and
   OpenTranscribe (owns GPUs 1 and 2) asking for one card for about two hours; wait for a grant. No grant: stop
   and report "pending: GPU grant". Set `GPU_DEVICE_ID` to the granted card; `nvidia-smi` before and after.
4. Models: `download-models.sh --verify`, then download only the missing ones (DPDFNet, CED, Parakeet copy or
   download, Whisper turbo); cards and index regenerated; the store stays `:ro` for every runtime container.
5. Owner or coordinator sets `MODEL_STORE_DIR=/mnt/nas/ai/models/audio`, `GPU_DEVICE_ID` and fresh passwords in
   `.env` through `setup-openaudio.sh` (the coordinator never reads `.env`). `docker compose up -d`; all healthy.
6. Database: in the container, `pytest -m db` (fresh upgrade, round trip, `alembic check`, single head, query-plan
   tests including the `vchordrq` index with `enable_seqscan = off`). Legacy import: restore
   `openaudio_postgres_data.tgz` into a scratch volume under a `pgvector/pgvector:pg17` container, `pg_dump`;
   restore `openaudio_minio_data.tgz` into a scratch volume and read it with the archived MinIO release (local or
   `quay.io` image; else built from the archived source tag with a pinned Go per `templates/Dockerfile.go-tool.example`)
   to copy the objects out; run `import_legacy`; counts match the dump; remove scratch containers and volumes.
7. End to end per feature, with `HF_HUB_OFFLINE=1` and no download lines in any log. Inputs: `samples/` (from
   `scripts/download-samples.py`, licences in its manifest) and the `e2e` fixtures. `pytest -m "gpu or e2e"` in the
   GPU worker container with `--timeout=900` plus the manual checks below.

| Feature | Acceptance |
| --- | --- |
| Ingest | wav, flac, mp3, ogg, m4a, aac, mp4, mkv, webm each reach `ready`; canonical FLAC; duration within 0.05 s of ffprobe; peaks served; browser seek uses 206 Range |
| VAD | speech regions cover at least 90 % of the known speech in a fixture; a second run leaves the row count unchanged |
| Diarization | `samples/diarization` two-speaker clip → 2 speakers, each with a 256-dim embedding; overlaps stored; re-run keeps a hand-edited segment and replaces the rest |
| Speaker match | the same voice in a second recording ranks its identity first; EXPLAIN shows the `vchordrq` index |
| Events (CED) | `samples/yamnet/cat_meow.wav` top label in the meow window is a cat class, confidence ≥ 0.3; no `class_N` labels |
| Emotion | each segment ≥ the model minimum gets one of the model's classes; shorter ones get no row |
| Transcription | English sample: WER ≤ 15 % against its reference; word times increase and sit inside turns; each word has a speaker; German or Spanish sample through Parakeet; one language Parakeet lacks goes to Whisper |
| Clean | `samples/diarization/english_speech.wav` mixed with `samples/sam_audio/coffee_shop_ambience.wav` at 5 dB SNR → child `cleaned` recording, same duration ±10 ms, noise floor in a non-speech window down ≥ 10 dB; the child can be analysed |
| Separate | `samples/sam_audio/car_horn.wav` prompt "car horn" → `stem` and `residual` children, both playable; peak VRAM recorded for small and base |
| Features | LUFS within 0.5 LU of `ffmpeg -af ebur128` |
| Labels | in the browser: create, move bounds, split, merge, reassign, bulk relabel, delete; survives reload; edited rows show `model_edited` |
| Export / import | RTTM, Audacity, CSV, JSON, SRT, VTT, TextGrid each round-trip to identical annotations; region, per-speaker zip and stem audio play; collection zip has only `<public_id>` names |
| Jobs | cancel queued and running; retry a failed job with the same params succeeds; a failed chain marks later steps `skipped`; a file that kills the worker fails after 2 deliveries |
| Collections | cluster proposes identities; align recovers a known 1.5 s offset within 10 ms |
| URL import, delete | a private address and a redirect to one are refused; a deleted recording and its children are gone from DB and disk |
| Tool API | `/v1` with token off and on (401 without); one call through the published port from another container, one by alias on an external test network; if an Open WebUI instance runs, install the tool and run `label_audio` and `clean_audio` on an uploaded clip |
| Legacy | imported recordings open in the workbench with their old labels |

After the table:

1. Browser: Playwright on `DISPLAY=:11` at 1440 and 430 px, every page, one full path (upload video → clean →
   analyse → edit labels → export SRT and RTTM); side by side with open_speakers screens.
2. Reds go back to the owning lane, then re-run the failed rows. The coordinator writes README, CLAUDE.md (CED, no
   CLAP, VectorChord, storage, `/v1`), CHANGELOG and tool docs from measured VRAM, load time and real-time factor.
   Release the GPU over relay. Cleanup: worktrees, lane branches, `.claude/tmp`, scratch volumes; one-line report.

## 7. Open questions for the owner (default taken if no answer)

1. User accounts: the old login has no ownership checks (BE H12). Default: remove accounts; single-user LAN app
   like open_speakers; `API_TOKEN` protects `/v1`, `API_BIND_ADDRESS` limits exposure.
2. Deleting a recording also deletes its cleaned and separated versions. Default: yes, the confirm dialog lists them.
3. The old OpenTranscribe plugin routes (`/plugin/*`, never worked) are replaced by `/v1/jobs`. Default: remove and
   tell OpenTranscribe over relay.
4. `_legacy/` weights (BEATs, YAMNet, old caches) and the old Docker volumes. Default: keep until you say delete.
5. SAM Audio and ImageBind licences (SAM License, CC-BY-NC-SA). Default: home, non-commercial use; keep enabled.
6. Which GPU OpenAudio may use after the wave. Default: none reserved; every GPU run asks over relay.

## Appendix A: every audit finding → task

BE = backend.md, FE = frontend.md, IN = infra.md, MO = models.md. "Removed" means the code is deleted by the task.

| Finding | Task |
| --- | --- |
| BE C1 YAMNet on cpu queue; MO F6 | A9 removed, CED in A6 |
| BE C2 tests wipe DB | Phase 0.1 |
| BE C3 duplicates on re-run; "Full analysis" duplicates | 3.2 re-run rule, A6 |
| BE C4 match 500 / one result | A8 |
| BE C5 embeddings never stored; re-embed route | A6, A8 |
| BE C6 formats; FE ffmpeg.wasm only video path | A4, C1 |
| BE H1 dead-end outputs; `SeparationResult` unused | A7, 3.2 |
| BE H2 collection clustering args; H3 JSONB in place | A8, A5 signature test |
| BE H4 retry; task retry `model=` kwarg; `auto_triggered` | A5 |
| BE H5 unmerged export; H6 path traversal, collection JSON gaps, `format` ignored | A10, 3.3 keys |
| BE H7 / plugin API stub, NOT NULL, SSRF redirects, per-chunk writes | A9 removed, A4 URL import, A13 |
| BE H8 blocking handlers (upload, waveform, export, health) | A3-A4, A15 |
| BE H9 selectin fan-out, OFFSET | 3.2 `lazy="raise"`, cursor paging, A3 |
| BE H10 whole-file RAM, FFT resample, linear resample, duration limit | A4, A6, A10 |
| BE H11 floating deps, passlib/bcrypt; MO F9, F10; IN 7, 19 | 3.6, phase 0.3, B3, A9 (auth removed) |
| BE H12 no ownership, open registration, settings for all; IN 26-27 | A9 + question 1, A1 placeholder refusal, B4 CORS |
| BE M1 merge self; M9 speakers outside collections | A8; 3.2 `collection_recordings` |
| BE M2 pending forever; M3 emotion before diarization; M5 temp files; M6 sessions in inference; M7 poison retries | A5 (M5 also 3.3) |
| BE M4 fake labels (emotion, YAMNet, BEATs) | A6, A9 |
| BE M8 collection delete, orphan objects; M13 global dedupe | A4, 3.2 cascades |
| BE M10 MinIO client; IN 23 presigned URLs | A9 removed, 3.5 audio route |
| BE M11 / IN 8 `CUDA_VISIBLE_DEVICES` | B4 |
| BE M12 unescaped search; BE "Search" stub; FE search label | A14, C6 |
| BE L1 second Celery app (IN 20); L3 dead code; L7 warm-up in every worker | A9 (L7 also A7) |
| BE L2 `init_db.sql` (IN "Dead"); L4 four `update_task_status` | A deletes `database/`; A5 |
| BE L5 unused tables and settings, `language` param; L9 no alembic check, DSN escape | 3.2, A5, C7; A2, A1 |
| BE L6 / FE dead wrappers, `/api/ws` proxy; L8 CLAUDE.md claims; L10 tests mock `.delay` | C4, C7, B9; wave 6.9; A5 |
| BE rows: VAD duplicates; feature naming and LUFS; alignment "clap" naming; cancel on solo pool | A6, A6, A8 (method `transient`), A5 |
| BE missing 1-7 (editing, provenance, label set, export formats, transcription, clean pipeline, review) | A10, 3.2, A10, A10, A11, A7, A10 + C6-C7 |
| FE 1 design system | C2, C3 |
| FE 2 `$app/stores`, `$derived` misuse, palette classes, no tests, broken lint | C1, C2, C8 |
| FE 2 snake/camel, duplicated mapping, swallowed errors; routes with no UI; dead settings tabs; no user labels; offset paging | C4, C8; C6, C7; C7; C6; C5 |
| FE per file: landing, library (bulk delete no confirm), view god file (`Promise.all`, no polling, `hasTranscript`, wrong export id), About, Settings, ProcessingStatus, AuthGuard, FileDropzone, AnalysisPanel, MultiTrack and hand-rolled ruler/regions, Separation/EnhanceTrack silent errors, unused TrackAnalysisPanel and timeline/event/separation components, SpeakerList dead merge, ExportDialog `speakerIds[0]`, playback event bus, speaker-labels store, configs | C3-C8 (each rewritten or deleted as FE marks it) |
| FE 4 upgrade risks (Kit 3, Tailwind 4, Vite 8, wavesurfer 8, lucide, ffmpeg in git, Dockerfile.dev port, host npm in pre-commit, auth port) | C1, phase 0.2, B9, question 1 |
| IN 1, 10 installer prompts; 15 downloader overlay; 30 token in `ps` | B6 |
| IN 2, 3 dev image, `.dockerignore` | B9 |
| IN 4-6, 17, 18 resolves, enhance, git pins, setuptools, torch in API image; MO F1, F3, F4 | B1, B3 |
| IN 9 YAMNet routing; IN 29 / MO F5 BEATs `weights_only=False` | A9 removed |
| IN 11, 25, 28 images in base, binds, `env_file` | B4 |
| IN 12 HF_TOKEN required when cached | A9 (offline load), 3.1 |
| IN 13, 14, 16 SAM sub-models, ImageBind/DFN caches, `.part` downloads | B7, B4 |
| IN 21, 22, 24 health, beat check, host-wide prune | B4, B6, A15 |
| IN 31 dockerignore, digests, no-new-privileges, Trivy, Redis password | B1, B2, B4 |
| IN stale variables, version and licence drift, duplicated scripts | 3.1, phase 0.2, B6 |
| IN missing gates (hooks, mypy mirror, guards, CI, CHANGELOG, migration test, pytest config) | Phase 0.2, A2, B10 |
| IN root-owned bind dirs (`backend/data`, `flower-db`, `samples`) | B4 (named volumes only), wave cleanup lists them for the owner |
| IN "Not verified" items (builds, passlib, modelscope path, NAS completeness) | Wave 2, 4, 7 |
| MO F2 MinIO archived; F7 CLAP and Essentia claims; F8 silent 3.1 fallback | Decision 2, B4; decision 4, A6, wave 6.9; A9 |
| MO 1-3 versions, two-image layout, pgvector/Redis images | 3.6, B1-B3 |
