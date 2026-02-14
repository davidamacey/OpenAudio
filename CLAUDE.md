# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

OpenAudio is an AI-powered audio processing platform for multi-file audio analysis, cross-recording speaker tracking, and intelligent audio extraction. It transforms audio files into structured, searchable content using state-of-the-art ML models.

**Stack:** Python (FastAPI) backend, TypeScript (SvelteKit 2 + Svelte 5) frontend, Celery + Redis task queue, PostgreSQL + OpenSearch databases, MinIO object storage, CUDA for GPU inference.

## Build & Run Commands

### One-Liner Install (No Clone Required)
```bash
# Install on a new machine — downloads compose files, pulls DockerHub images,
# downloads ML models via containers. No git clone, no local Python, no building.
curl -fsSL https://raw.githubusercontent.com/davidamacey/OpenAudio/main/setup-openaudio.sh | bash
```

### Quick Start (Cloned Repo)
```bash
# First-time setup (detects repo, offers build-from-source or DockerHub pull)
./setup-openaudio.sh

# Start development mode (builds from source, live reload)
./openaudio.sh start dev

# Start production mode (pulls pre-built images from DockerHub)
./openaudio.sh start prod

# Start with GPU support
./openaudio.sh start gpu

# Stop all services
./openaudio.sh stop

# View logs
./openaudio.sh logs [service]

# Health check
./openaudio.sh health
```

### Manual Development
```bash
# Backend (Terminal 1)
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Celery Worker (Terminal 2)
cd backend
celery -A workers.celery_app worker --loglevel=info -Q gpu,cpu,embedding

# Frontend (Terminal 3)
cd frontend
npm install
npm run dev
```

### Frontend Commands
```bash
cd frontend
npm run dev      # Start dev server (port 5173)
npm run build    # Build production bundle
npm run check    # Type check with svelte-check
npm run lint     # Run ESLint + Prettier
```

### Backend Commands
```bash
cd backend
pytest                           # Run tests
alembic upgrade head             # Run migrations
alembic revision --autogenerate  # Create migration
ruff check .                     # Lint
ruff format .                    # Format
mypy app                         # Type check
```

### ML Pipeline Integration Tests (Docker)
```bash
# Per-container (after docker compose up):
docker compose exec celery-torch-worker pytest tests/test_ml_pipeline.py -m torch -v -s --timeout=600
docker compose exec celery-sam-worker pytest tests/test_ml_pipeline.py -m sam -v -s --timeout=600
docker compose exec celery-enhance-worker pytest tests/test_ml_pipeline.py -m enhance -v -s --timeout=300
docker compose exec celery-cpu-worker pytest tests/test_ml_pipeline.py -m cpu -v -s --timeout=300

# Unit/auth tests (backend container):
docker compose exec backend pytest tests/ -m "not (torch or sam or enhance)" -v --timeout=120
```

### Docker Images & Deployment
```bash
# Download ML models (via Docker containers, no host Python needed)
./scripts/download-models.sh

# Build and push images to DockerHub (from cloned repo only)
./scripts/build-push.sh                    # Build + push as :latest
./scripts/build-push.sh --version=1.0      # Build + push as :1.0 and :latest
./scripts/build-push.sh --no-push          # Build only, no push
./openaudio.sh push                        # Shortcut for build-push.sh
```

**DockerHub Images** (davidamacey/openaudio-*):

| Image | Dockerfile | Used by |
|-------|------------|---------|
| `openaudio-backend` | `backend/Dockerfile` | backend, cpu-worker, beat, flower |
| `openaudio-torch` | `backend/Dockerfile.torch` | celery-torch-worker |
| `openaudio-sam` | `backend/Dockerfile.sam` | celery-sam-worker |
| `openaudio-enhance` | `backend/Dockerfile.enhance` | celery-enhance-worker |
| `openaudio-frontend` | `frontend/Dockerfile.prod` | frontend |

**Version pinning**: Set `IMAGE_TAG=1.0` in `.env` to pin a release (default: `latest`).

## Architecture

```
Frontend (SvelteKit)  -->  Backend API (FastAPI)  -->  Celery + Redis  -->  ML Models
     :5473                      :5474                     :5477              (GPU)
        │                          │                         │
        │                          v                         v
        │                    PostgreSQL              OpenSearch (vectors)
        │                       :5476                    :5480
        │                          │
        └──────────────────────────┴─────────────> MinIO (files)
                                                      :5478
```

**Data Flow:**
1. User uploads audio files to a Collection
2. Frontend sends files to `/api/v1/collections/{id}/files`
3. Backend stores in MinIO, creates database records
4. User triggers analysis (diarization, event detection, separation)
5. Celery workers process with ML models
6. Results stored in PostgreSQL, embeddings indexed in OpenSearch
7. Frontend displays waveforms, speaker timelines, event markers
8. User exports selected regions, speakers, or events

## Key Entry Points

### Backend
- `backend/app/main.py` - FastAPI app setup, CORS, lifespan events
- `backend/app/core/config.py` - Settings from environment variables
- `backend/app/core/celery.py` - Celery app with queue routing
- `backend/app/api/v1/router.py` - API route registration
- `backend/app/api/v1/collections.py` - Collection CRUD endpoints
- `backend/app/api/v1/analysis.py` - Analysis endpoints (diarize, detect, separate)
- `backend/app/ml/pyannote_v4.py` - PyAnnote v4 diarization with overlap detection
- `backend/app/services/opensearch_service.py` - Vector search for speakers
- `backend/workers/gpu_tasks.py` - GPU-accelerated ML tasks

### Frontend
- `frontend/src/routes/+layout.svelte` - App shell with Header, Toast
- `frontend/src/routes/+page.svelte` - Landing page with upload
- `frontend/src/routes/collections/[id]/+page.svelte` - Collection workspace
- `frontend/src/components/waveform/MultiTrackEditor.svelte` - Main waveform editor
- `frontend/src/lib/stores/playback.ts` - Synchronized playback state
- `frontend/src/lib/stores/collections.ts` - Collection state management
- `frontend/src/lib/api/collections.ts` - API client for collections

## Key Technical Details

### SAM Audio Lite Mode (VRAM Optimization) - CRITICAL FEATURE

**Problem**: SAM Audio normally requires ~11GB VRAM, limiting it to high-end GPUs.

**Solution**: Lite mode reduces VRAM to ~4-5GB, enabling use on 6GB GPUs (RTX 3060/4060).

**How it works** (see `backend/app/ml/models/sam_audio.py`):

```python
# 1. Remove unused vision components (not needed for audio-only)
vision_dim = model.vision_encoder.dim  # Save dimension first
del model.vision_encoder  # Saves ~4GB VRAM
model._vision_encoder_dim = vision_dim

# 2. CRITICAL: Replace _get_video_features with dummy returning zeros
# Without this, model will crash after removing vision_encoder
def _get_video_features_lite(self, video, audio_features):
    B, T, _ = audio_features.shape
    return audio_features.new_zeros(B, self._vision_encoder_dim, T)
model._get_video_features = types.MethodType(_get_video_features_lite, model)

# 3. Remove rankers (saves ~4GB)
del model.visual_ranker
del model.text_ranker

# 4. Remove span predictor (saves ~2GB)
del model.span_predictor
del model.span_predictor_transform

# 5. Use bfloat16 precision (halves remaining memory)
model = model.to(torch.bfloat16)

# 6. Chunk long audio into 25s segments (prevents OOM)
```

**Additional Runtime Optimizations**:
```python
# Use inference_mode (more efficient than no_grad)
with torch.inference_mode():
    # Use autocast for mixed precision inference
    with torch.cuda.amp.autocast(enabled=True):
        result = model.separate(
            batch,
            predict_spans=False,      # Disable span prediction
            reranking_candidates=1,   # Minimal reranking
        )

# Clean up after each chunk
del batch, result
torch.cuda.empty_cache()
```

**Celery Worker Settings** (for GPU memory):
```python
# backend/app/core/celery.py
worker_prefetch_multiplier=1,  # Process one task at a time
worker_concurrency=1,          # Single worker per GPU
```

**VRAM Usage by Model**:
| Model | Standard | Lite Mode | Savings |
|-------|----------|-----------|---------|
| SAM Audio Base | 11 GB | 5 GB | -55% |
| SAM Audio Small | 8 GB | 3.5 GB | -56% |
| PyAnnote v4 | 2 GB | - | - |
| Demucs | 4 GB | - | - |
| YAMNet | <1 GB | - | - |
| CLAP | 1.5 GB | - | - |

**VRAM Savings Breakdown** (Lite Mode removes these components):
| Component Removed | VRAM Saved | Purpose (Not needed for audio-only) |
|-------------------|------------|--------------------------------------|
| Vision Encoder | ~2 GB | Video frame encoding |
| Visual Ranker | ~2 GB | Video-based source ranking |
| Text Ranker | ~2 GB | Text-based reranking |
| Span Predictor | ~1-2 GB | Temporal span prediction |

**Model Registry** (`backend/app/ml/registry.py`):
- Tracks VRAM usage per model
- Auto-unloads low-priority models when VRAM is needed
- Caches models with dtype-aware keys

**Usage**:
```python
from app.ml.models.sam_audio import SAMAudioWrapper

# Lite mode (default) - 4-5GB VRAM
wrapper = SAMAudioWrapper(model_size="base", use_lite=True)

# High quality mode - 11GB VRAM, float32 precision
wrapper = SAMAudioWrapper(model_size="base", use_lite=False, use_float32=True)

# Via model registry (auto-manages VRAM)
from app.ml.registry import model_registry
sam = model_registry.get("sam_audio_base")  # Returns cached or loads
```

**Credits**: SAM Audio lite optimization based on [NilanEkanayake's contribution](https://github.com/facebookresearch/sam-audio/issues/24).

### Svelte 5 Runes
The frontend uses Svelte 5 with runes syntax:
```svelte
<script lang="ts">
  let count = $state(0);
  let doubled = $derived(count * 2);

  $effect(() => {
    console.log('count changed:', count);
  });
</script>
```

### PyAnnote v4 Speaker Diarization
- Model: `pyannote/speaker-diarization-community-1`
- Embeddings: WeSpeaker 256-dimensional vectors
- Features: Overlap detection, cross-file speaker clustering

### OpenSearch Vector Search
- Speaker embeddings: 256-dim knn_vector (HNSW)
- Audio embeddings: 512-dim CLAP vectors
- Hybrid search: keyword + semantic in single query

### Celery Queue Routing
| Queue | Workers | Tasks |
|-------|---------|-------|
| gpu | 1 | Diarization, separation, YAMNet, CLAP |
| cpu | 4 | Alignment, Essentia features, DeepFilter |
| embedding | 1 | Speaker embedding extraction |
| download | 2 | Model downloads |
| nlp | 2 | LLM-based tasks |

### Port Allocation (54XX range)
- Frontend: 5473
- Backend: 5474
- Flower: 5475
- PostgreSQL: 5476
- Redis: 5477
- MinIO: 5478/5479
- OpenSearch: 5480/5481

## API Endpoints

### Collections
```
POST   /api/v1/collections              # Create collection
GET    /api/v1/collections              # List collections
GET    /api/v1/collections/{id}         # Get collection with files
PUT    /api/v1/collections/{id}         # Update collection
DELETE /api/v1/collections/{id}         # Delete collection
POST   /api/v1/collections/{id}/files   # Upload files
```

### Analysis
```
POST /api/v1/analysis/diarize           # Run speaker diarization
POST /api/v1/analysis/detect-events     # Run YAMNet detection
POST /api/v1/analysis/separate          # Run SAM Audio / Demucs
POST /api/v1/analysis/enhance           # Run DeepFilterNet
POST /api/v1/analysis/cluster-speakers  # Cluster speakers across files
```

### Export
```
POST /api/v1/export/region              # Export time region
POST /api/v1/export/speaker             # Export speaker audio
POST /api/v1/export/collection          # Export entire collection
```

## Database Schema

Key tables:
- `collections` - Groups of related audio files
- `audio_files` - Individual files with alignment offsets
- `speakers` - Global speakers across collection
- `speaker_segments` - Per-file speaker timestamps
- `sound_events` - YAMNet detections
- `tasks` - Processing task status

## Common Issues

- **CUDA OOM**: Reduce batch size, use smaller models, or process in chunks
- **OpenSearch connection**: Ensure `OPENSEARCH_HOST` is set, check health with `curl localhost:5480`
- **MinIO access**: Check `MINIO_ROOT_USER` and `MINIO_ROOT_PASSWORD` in .env
- **Celery tasks stuck**: Check Redis connection, view Flower at :5475
- **WaveSurfer not loading**: Check audio file format, ensure CORS headers on API

## Pre-commit Hooks

Run before committing:
```bash
pre-commit run --all-files
```

Hooks include: Ruff (lint/format), mypy, Prettier, Hadolint, Gitleaks, Bandit, shellcheck.

## Related Projects

- **OpenTranscribe**: Transcription platform at `/mnt/nvm/repos/transcribe-app`
- **AudioGhost**: Original SAM Audio wrapper at `/mnt/nvm/repos/audioghost-ai`

## Implementation Plan

See `docs/implementation-plan.md` for the comprehensive project plan with all specifications.
