---
sidebar_position: 1
---

# Architecture

OpenAudio is a FastAPI backend with Celery workers, a SvelteKit web app, PostgreSQL 18 with VectorChord, and
Redis. Audio files live on a Docker volume.

## Services

```mermaid
flowchart LR
  B[Browser] --> F[frontend]
  C[Chat tool] --> A[backend API]
  F --> A
  A --> P[(postgres)]
  A --> R[(redis)]
  R --> W1[celery-cpu-worker]
  R --> W2[celery-gpu-worker]
  R --> W3[celery-query-worker]
  R --> W4[celery-engine-worker]
  W4 --> E[ot-engine]
  A --> E
  W1 --> E
  S[celery-beat] --> R
  W1 --> P
  W2 --> P
  A --> M[(media volume)]
  W1 --> M
  W2 --> M
  E -->|read-only| M
  W1 --> X[(model store, read-only)]
  W2 --> X
  W3 --> X
```

| Service | Role |
| --- | --- |
| `frontend` | Serves the web app and forwards `/api`, `/v1` and `/health` to the API. |
| `backend` | The API. Migrates the database at start. |
| `celery-cpu-worker` | CPU jobs. |
| `celery-gpu-worker` | GPU jobs, one at a time. |
| `celery-query-worker` | Short requests someone waits for, such as embedding a search query. |
| `celery-engine-worker` | Sends jobs to the audio engine and waits for them, up to four at a time. |
| `ot-engine` | The audio engine of OpenTranscribe, on the GPU. It reads the media volume and never writes to it. Not there when the engine is [that of an OpenTranscribe stack](../installation/gpu-cards.md#the-engine-of-opentranscribe). |
| `celery-beat` | Schedules the clean-up of stale jobs. |
| `postgres` | Data and vector search. |
| `redis` | Job queue and results. |
| `flower` | Task monitor. |

A one-off `model-downloader` container, outside the normal stack, is the only writer of the model store. A one-off
`engine-models` container is the only writer of the engine's store.

## Queues

| Queue | Worker | Work |
| --- | --- | --- |
| `cpu` | CPU worker | Ingest, speech detection, trim, split, redact, export, fingerprints, measurements, voice, "Read" questions |
| `gpu` | GPU worker, concurrency 1 | Speakers, events, emotion, transcription, language, quality, search embeddings, captions, "Listen" questions |
| `engine` | Engine worker, 4 threads | What the audio engine does: cleaning, extraction, sound events, emotion, language, voice measurements, noise, sound quality |
| `query` | Query worker | Text query embedding |

The GPU worker loads a model when first needed and unloads the least recently used ones to stay inside its memory
budget: `GPU_MEMORY_LIMIT_GB`, or 90% of the card (nearly all of a card of its own). An idle model is unloaded after `MODEL_IDLE_TIMEOUT`
seconds.

## Data flow

1. An upload or URL import is stored as it arrived.
2. An ingest job converts it to canonical FLAC, computes waveform peaks and fingerprints it.
3. Analysis jobs write marks (annotations) on layers into the database.
4. Cleaning, extraction, trimming, splitting and redaction write new child recordings. Originals are never
   changed.
5. Exports write files you download.

## Jobs

A job may have children. An analysis runs its steps in order; a batch runs its items side by side, in waves of
`BATCH_WAVE_SIZE`. Cancel stops a job and its whole tree. A task is acknowledged only after it ends, so a killed
worker's job is delivered again, up to `JOB_MAX_DELIVERIES` times.

## Storage

| Where | What |
| --- | --- |
| `<project>_pg18_data` | Database |
| `<project>_media` (mounted at `/data`) | Originals, canonical FLAC, peaks, derived audio, outputs and the fingerprint index |
| `<project>_redis8_data` | Queue |
| `<project>_engine_spool` | Audio the engine is decoding, and its compiled GPU kernels |
| `MODEL_STORE_DIR` (mounted read-only at `/models`) | Model weights |

The runtime containers run with the model hubs offline and never download.

## Code layout

| Path | What |
| --- | --- |
| `backend/app/api/` | Thin routes |
| `backend/app/services/` | Domain logic |
| `backend/app/repositories/` | All SQL |
| `backend/app/workers/` | Job handlers |
| `backend/app/ml/runners/` | All model code, behind `app/ml/runtime.py`. A different serving engine replaces this layer. |
| `frontend/` | The web app |
| `integrations/openwebui/` | The Open WebUI tool |
| `models/` | The model manifest and cards |

Design notes are in
[`docs/design/`](https://github.com/davidamacey/OpenAudio/tree/main/docs/design). They are plans; the code is the
authority.
