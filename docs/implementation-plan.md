# OpenAudio: Comprehensive Transformation Plan

---

## STARTUP PROMPT FOR NEW CHAT SESSION

Copy this entire prompt to start the implementation:

```
I need you to implement the OpenAudio project following the comprehensive plan at:
/home/superdave/.claude/plans/majestic-hugging-falcon.md

## Context
- GitHub repo: https://github.com/davidamacey/OpenAudio
- Reference codebase: /mnt/nvm/repos/transcribe-app (OpenTranscribe)
- Current audioghost source: /mnt/nvm/repos/audioghost-ai

## What OpenAudio Does
OpenAudio is an AI-powered audio processing platform with:
- Multi-file upload with Collections (grouped, aligned audio files)
- Cross-recording speaker tracking using pyannote v4 clustering
- Sound event detection with YAMNet (521 classes)
- Audio separation with SAM Audio and Demucs
- Multi-track waveform display with synchronized playback
- Region selection and export by speaker/event
- Plugin API for OpenTranscribe integration

## Execution Instructions

1. FIRST: Read the full plan file to understand the architecture

2. THEN: Clone the repo and create directory structure:
   cd /mnt/nvm/repos
   git clone https://github.com/davidamacey/OpenAudio.git
   cd OpenAudio

3. THEN: Create .claude/settings.local.json for autonomous execution (from plan)

4. THEN: Launch 4 parallel agents as defined in the plan:
   - Agent 1: Docker & Infrastructure (docker-compose, .env, database)
   - Agent 2: Backend Python (FastAPI, SQLAlchemy, Celery, ML models)
   - Agent 3: Frontend Svelte (SvelteKit, components, stores)
   - Agent 4: Scripts & DevOps (management scripts, pre-commit, README)

5. AFTER all agents complete: Verify, run pre-commit, commit and push

## Key Technical Requirements
- Match OpenTranscribe Docker patterns (container naming, ports 54XX)
- Use pyannote v4 with community-1 model for overlap detection
- Use OpenSearch with knn_vector for speaker/audio embeddings
- PostgreSQL for relational data, OpenSearch for vector search
- Svelte 5 + SvelteKit 2 frontend matching OpenTranscribe design
- No authentication required (local-first tool)

## Reference Files to Copy Patterns From
- /mnt/nvm/repos/transcribe-app/backend/app/utils/pyannote_compat.py (pyannote v4)
- /mnt/nvm/repos/transcribe-app/backend/app/services/speaker_embedding_service.py
- /mnt/nvm/repos/transcribe-app/backend/app/services/opensearch_service.py
- /mnt/nvm/repos/transcribe-app/docker-compose.yml
- /mnt/nvm/repos/transcribe-app/opentr.sh
- /mnt/nvm/repos/transcribe-app/.pre-commit-config.yaml

Execute the plan autonomously, launching parallel agents where specified. Only ask for approval on destructive commands (rm -rf, force push, etc.). Complete the full initial project structure and push to GitHub.
```

---

## Multi-Agent Parallel Execution Strategy

### Execution Flow

```
SEQUENTIAL (Must complete first):
┌─────────────────────────────────────────────────────────────────┐
│ STEP 0: Clone repo & create directory structure                │
│         (main agent - ~2 minutes)                               │
└─────────────────────────────────────────────────────────────────┘
                              ↓
PARALLEL (Launch simultaneously after Step 0):
┌─────────────┐ ┌─────────────┐ ┌─────────────┐ ┌─────────────┐
│   Agent 1   │ │   Agent 2   │ │   Agent 3   │ │   Agent 4   │
│   Docker    │ │   Backend   │ │  Frontend   │ │   Scripts   │
│   Config    │ │   Python    │ │   Svelte    │ │   DevOps    │
└─────────────┘ └─────────────┘ └─────────────┘ └─────────────┘
                              ↓
SEQUENTIAL (After all parallel agents complete):
┌─────────────────────────────────────────────────────────────────┐
│ STEP FINAL: Run pre-commit, verify, commit, push               │
│             (main agent)                                        │
└─────────────────────────────────────────────────────────────────┘
```

### Agent Definitions

---

## AGENT 1: Docker & Infrastructure Agent
**Subagent Type**: `general-purpose`
**Files to create**:
- `.env.example`
- `.gitignore`
- `docker-compose.yml`
- `docker-compose.override.yml`
- `docker-compose.prod.yml`
- `docker-compose.gpu.yml`
- `docker-compose.offline.yml`
- `database/init_db.sql`

**Prompt**: Create all Docker Compose configurations for OpenAudio matching the OpenTranscribe pattern. Use containers named `openaudio-*`, ports 54XX, and include services: postgres, redis, minio, opensearch, backend, frontend, celery-worker (gpu), celery-download-worker, celery-cpu-worker, celery-nlp-worker, celery-embedding-worker, celery-beat, flower.

---

## AGENT 2: Backend Python Agent
**Subagent Type**: `general-purpose`
**Files to create**:
- `backend/requirements.txt`
- `backend/requirements-gpu.txt`
- `backend/Dockerfile`
- `backend/Dockerfile.gpu`
- `backend/app/__init__.py`
- `backend/app/main.py`
- `backend/app/core/__init__.py`
- `backend/app/core/config.py`
- `backend/app/core/celery.py`
- `backend/app/core/constants.py`
- `backend/app/api/__init__.py`
- `backend/app/api/v1/__init__.py`
- `backend/app/api/v1/router.py`
- `backend/app/api/v1/collections.py`
- `backend/app/api/v1/files.py`
- `backend/app/api/v1/analysis.py`
- `backend/app/api/v1/speakers.py`
- `backend/app/api/v1/export.py`
- `backend/app/api/v1/tasks.py`
- `backend/app/api/v1/plugin.py`
- `backend/app/db/__init__.py`
- `backend/app/db/session.py`
- `backend/app/db/base.py`
- `backend/app/db/models/__init__.py`
- `backend/app/db/models/collection.py`
- `backend/app/db/models/audio_file.py`
- `backend/app/db/models/speaker.py`
- `backend/app/db/models/speaker_segment.py`
- `backend/app/db/models/sound_event.py`
- `backend/app/db/models/task.py`
- `backend/app/db/models/audio_metrics.py`
- `backend/app/services/__init__.py`
- `backend/app/services/collection_service.py`
- `backend/app/services/alignment_service.py`
- `backend/app/services/speaker_clustering.py`
- `backend/app/services/opensearch_service.py`
- `backend/app/services/minio_service.py`
- `backend/app/services/export_service.py`
- `backend/app/ml/__init__.py`
- `backend/app/ml/registry.py`
- `backend/app/ml/pyannote_v4.py`
- `backend/app/ml/models/__init__.py`
- `backend/app/ml/models/sam_audio.py`
- `backend/app/ml/models/yamnet.py`
- `backend/app/ml/models/demucs.py`
- `backend/app/ml/models/clap.py`
- `backend/app/ml/models/deepfilter.py`
- `backend/app/ml/models/essentia_wrapper.py`
- `backend/app/storage/__init__.py`
- `backend/app/storage/minio_storage.py`
- `backend/app/schemas/__init__.py`
- `backend/app/schemas/collection.py`
- `backend/app/schemas/file.py`
- `backend/app/schemas/speaker.py`
- `backend/app/schemas/task.py`
- `backend/app/schemas/analysis.py`
- `backend/workers/__init__.py`
- `backend/workers/celery_app.py`
- `backend/workers/gpu_tasks.py`
- `backend/workers/cpu_tasks.py`
- `backend/workers/embedding_tasks.py`
- `backend/workers/export_tasks.py`
- `backend/alembic/env.py`

**Prompt**: Create the complete FastAPI backend for OpenAudio with SQLAlchemy models, Celery workers, and ML model wrappers. Reference the OpenTranscribe patterns from `/mnt/nvm/repos/transcribe-app/backend/`. Include pyannote v4 compatibility layer, OpenSearch service with knn_vector, and plugin API endpoints.

---

## AGENT 3: Frontend Svelte Agent
**Subagent Type**: `general-purpose`
**Files to create**:
- `frontend/package.json`
- `frontend/svelte.config.js`
- `frontend/vite.config.ts`
- `frontend/tsconfig.json`
- `frontend/tailwind.config.js`
- `frontend/postcss.config.js`
- `frontend/Dockerfile`
- `frontend/nginx.conf`
- `frontend/src/app.html`
- `frontend/src/app.css`
- `frontend/src/routes/+layout.svelte`
- `frontend/src/routes/+page.svelte`
- `frontend/src/routes/collections/+page.svelte`
- `frontend/src/routes/collections/[id]/+page.svelte`
- `frontend/src/routes/collections/[id]/+page.ts`
- `frontend/src/lib/api/client.ts`
- `frontend/src/lib/api/collections.ts`
- `frontend/src/lib/api/analysis.ts`
- `frontend/src/lib/api/export.ts`
- `frontend/src/lib/stores/collections.ts`
- `frontend/src/lib/stores/playback.ts`
- `frontend/src/lib/stores/selection.ts`
- `frontend/src/lib/stores/tasks.ts`
- `frontend/src/lib/utils/time.ts`
- `frontend/src/lib/utils/waveform.ts`
- `frontend/src/lib/types/collection.ts`
- `frontend/src/lib/types/speaker.ts`
- `frontend/src/lib/types/task.ts`
- `frontend/src/components/layout/Header.svelte`
- `frontend/src/components/upload/FileDropzone.svelte`
- `frontend/src/components/waveform/MultiTrackEditor.svelte`
- `frontend/src/components/waveform/WaveformTrack.svelte`
- `frontend/src/components/waveform/TimeRuler.svelte`
- `frontend/src/components/waveform/RegionSelector.svelte`
- `frontend/src/components/waveform/AlignmentControls.svelte`
- `frontend/src/components/speakers/SpeakerTimeline.svelte`
- `frontend/src/components/speakers/SpeakerList.svelte`
- `frontend/src/components/speakers/SpeakerBadge.svelte`
- `frontend/src/components/events/EventTimeline.svelte`
- `frontend/src/components/events/EventMarker.svelte`
- `frontend/src/components/analysis/ModelSelector.svelte`
- `frontend/src/components/analysis/AnalysisPanel.svelte`
- `frontend/src/components/export/ExportDialog.svelte`
- `frontend/src/components/common/Button.svelte`
- `frontend/src/components/common/Modal.svelte`
- `frontend/src/components/common/ProgressBar.svelte`
- `frontend/src/components/common/Toast.svelte`
- `frontend/static/favicon.ico`

**Prompt**: Create the complete SvelteKit 2 frontend for OpenAudio matching the OpenTranscribe design system. Reference `/mnt/nvm/repos/transcribe-app/frontend/` for styling patterns. Include WaveSurfer.js integration for multi-track waveform display, synchronized playback, region selection, and speaker/event timelines.

---

## AGENT 4: Scripts & DevOps Agent
**Subagent Type**: `general-purpose`
**Files to create**:
- `.pre-commit-config.yaml`
- `pyproject.toml`
- `openaudio.sh`
- `setup-openaudio.sh`
- `scripts/common.sh`
- `scripts/download-models.sh`
- `scripts/init-opensearch.sh`
- `scripts/init-minio.sh`
- `README.md`
- `.claude/settings.local.json`

**Prompt**: Create all management scripts and DevOps configuration for OpenAudio matching OpenTranscribe patterns. Reference `/mnt/nvm/repos/transcribe-app/opentr.sh` and `/mnt/nvm/repos/transcribe-app/setup-opentranscribe.sh`. Include pre-commit hooks (Ruff, mypy, prettier, gitleaks, hadolint), pyproject.toml, and comprehensive README.

---

## Autonomous Execution Settings

Create `.claude/settings.local.json` in the OpenAudio repo to allow all non-destructive commands:

```json
{
  "permissions": {
    "allow": [
      "Bash(git add *)",
      "Bash(git commit *)",
      "Bash(git push *)",
      "Bash(git status*)",
      "Bash(git log*)",
      "Bash(git diff*)",
      "Bash(git clone *)",
      "Bash(git checkout *)",
      "Bash(git branch *)",
      "Bash(npm *)",
      "Bash(npx *)",
      "Bash(node *)",
      "Bash(docker compose *)",
      "Bash(docker build *)",
      "Bash(docker ps*)",
      "Bash(docker logs*)",
      "Bash(python *)",
      "Bash(pip *)",
      "Bash(pre-commit *)",
      "Bash(alembic *)",
      "Bash(celery *)",
      "Bash(mkdir *)",
      "Bash(touch *)",
      "Bash(ls *)",
      "Bash(find *)",
      "Bash(wc *)",
      "Bash(pwd)",
      "Bash(which *)",
      "Bash(curl *)",
      "Bash(wget *)",
      "Bash(chmod +x *)",
      "Bash(cp *)",
      "Write(*)",
      "Edit(*)",
      "Read(*)"
    ],
    "deny": [
      "Bash(rm -rf *)",
      "Bash(git reset --hard*)",
      "Bash(git push --force*)",
      "Bash(docker system prune*)",
      "Bash(docker volume rm*)"
    ]
  }
}
```

This configuration:
- **Allows**: All file creation, git operations, npm, docker, python commands
- **Denies**: Destructive commands (rm -rf, force push, prune)
- No approval prompts for routine operations

---

## Agent Launch Sequence

### Step 0: Initial Setup (Main Agent - Sequential)
```bash
cd /mnt/nvm/repos
git clone https://github.com/davidamacey/OpenAudio.git || true
cd OpenAudio

# Create all directories upfront
mkdir -p backend/app/{api/v1,core,db/models,services,ml/models,storage,schemas}
mkdir -p backend/workers
mkdir -p backend/tests
mkdir -p backend/alembic/versions
mkdir -p frontend/src/{routes/collections/[id],lib/{api,stores,utils,types}}
mkdir -p frontend/src/components/{layout,upload,waveform,speakers,events,analysis,export,common}
mkdir -p frontend/static
mkdir -p scripts
mkdir -p database
mkdir -p docs
mkdir -p .claude
```

### Step 1: Launch All 4 Agents in Parallel
Use Task tool with `run_in_background: true` for each agent.

### Step 2: Wait for Completion
Monitor agent output files until all complete.

### Step 3: Final Verification & Commit (Main Agent)
```bash
# Verify files exist
find backend -name "*.py" | wc -l  # Should be 50+
find frontend -name "*.svelte" | wc -l  # Should be 20+
find frontend -name "*.ts" | wc -l  # Should be 15+

# Run pre-commit
pre-commit run --all-files || true

# Git commit
git add -A
git commit -m "feat: Initial OpenAudio project structure"
git push origin main
```

---

## Executive Summary

Transform AudioGhost-AI into **OpenAudio** - a comprehensive AI-powered audio processing platform for multi-file audio analysis, cross-recording speaker tracking, and intelligent audio extraction.

**Core Features:**
- Multi-file upload with Collections (grouped, aligned audio files)
- Vertical multi-track waveform display with synchronized playback
- Cross-recording speaker/sound identification using pyannote clustering
- Automatic + manual audio alignment for multiple recordings
- Region-based export with ML-generated timestamps
- All major open-source audio ML models in one platform
- Clean, professional UI matching OpenTranscribe design
- **No authentication required** (local-first tool)

---

## Key Feature Specifications

### 1. Multi-File Collections

**Concept**: Group related audio files into "Collections" that maintain alignment state.

```
┌─────────────────────────────────────────────────────────────────────┐
│ Collection: "Meeting Room A - Jan 15"                               │
├─────────────────────────────────────────────────────────────────────┤
│ ┌─ Recording 1 (Mic 1) ─────────────────────────────────────────┐   │
│ │ ▂▃▅▆▇▆▅▃▂▁▂▃▄▅▆▇▆▅▄▃▂▁▂▃▄▅▆▇▆▅▄▃▂                              │   │
│ └───────────────────────────────────────────────────────────────┘   │
│ ┌─ Recording 2 (Mic 2) ─────────────────────────────────────────┐   │
│ │ ▁▂▃▄▅▆▇▆▅▄▃▂▁▂▃▄▅▆▇▆▅▄▃▂▁▂▃▄▅▆▇▆▅▄                              │   │
│ └───────────────────────────────────────────────────────────────┘   │
│ ┌─ Recording 3 (Phone) ─────────────────────────────────────────┐   │
│ │     ▂▃▄▅▆▇▆▅▄▃▂▁▂▃▄▅▆▇▆▅▄▃▂▁▂▃▄▅▆▇▆                            │   │
│ └───────────────────────────────────────────────────────────────┘   │
│                                                                     │
│ Alignment: Auto-synced ✓  │  Offset: +0.3s, +1.2s  │  [Adjust]     │
├─────────────────────────────────────────────────────────────────────┤
│ Cross-Track Analysis:                                               │
│ • Speaker A: Found in tracks 1, 2, 3 (total: 12:34)                │
│ • Speaker B: Found in tracks 1, 2 (total: 8:45)                    │
│ • Speaker C: Found in track 3 only (total: 3:21)                   │
│ [Extract All Speakers] [Export Collection]                         │
└─────────────────────────────────────────────────────────────────────┘
```

### 2. Cross-Recording Speaker Tracking

**Workflow**:
1. Upload N audio files to a collection
2. Run pyannote diarization on each file
3. **Cluster speaker embeddings across all files** to identify same speakers
4. Display unified speaker timeline across all tracks
5. Allow user to name/label speakers
6. Extract any speaker's audio across all recordings

**Technical Approach**:
```python
# Cross-file speaker clustering
from pyannote.audio import Pipeline
from sklearn.cluster import AgglomerativeClustering

# 1. Get embeddings for each speaker segment in each file
all_embeddings = []
for file in collection.files:
    diarization = pipeline(file)
    for segment, speaker in diarization.itertracks(yield_label=True):
        embedding = get_speaker_embedding(file, segment)
        all_embeddings.append({
            'file_id': file.id,
            'segment': segment,
            'embedding': embedding,
            'local_speaker': speaker
        })

# 2. Cluster embeddings across files
embeddings_matrix = np.stack([e['embedding'] for e in all_embeddings])
clustering = AgglomerativeClustering(n_clusters=None, distance_threshold=0.5)
global_labels = clustering.fit_predict(embeddings_matrix)

# 3. Assign global speaker IDs
for i, entry in enumerate(all_embeddings):
    entry['global_speaker'] = f"SPEAKER_{global_labels[i]:02d}"
```

### 3. Audio Alignment System

**Automatic Alignment**:
- Cross-correlation to find time offset between recordings
- Use shared audio events (claps, speech onsets) as sync points
- FFT-based alignment for efficiency

**Manual Alignment**:
- Drag tracks horizontally to adjust offset
- Snap-to-grid option
- Visual markers for alignment reference
- Persist alignment state in collection

```python
# Audio alignment via cross-correlation
import numpy as np
from scipy import signal

def align_audio(reference_audio, target_audio, sr=16000):
    """Find time offset to align target to reference."""
    correlation = signal.correlate(reference_audio, target_audio, mode='full')
    lag = correlation.argmax() - len(target_audio) + 1
    offset_seconds = lag / sr
    return offset_seconds
```

### 4. Region Selection & Export

**Selection Modes**:
- **Manual**: Click and drag to select region on any track
- **ML-Based**: Click on detected event (YAMNet) or speaker segment
- **Cross-Track**: Select across multiple aligned tracks

**Export Options**:
- Export selected region from single track
- Export same time region from all tracks
- Export all segments of a specific speaker
- Export all occurrences of a specific sound event

```
┌─────────────────────────────────────────────────────────────────────┐
│ Export Selection                                                    │
├─────────────────────────────────────────────────────────────────────┤
│ Source: Collection "Meeting Room A"                                 │
│                                                                     │
│ ○ Selected Region (00:05:23 - 00:07:45)                            │
│   □ Track 1 only                                                   │
│   ☑ All tracks (3 files)                                           │
│                                                                     │
│ ○ By Speaker                                                       │
│   [ Speaker A ▼ ] from [ All Tracks ▼ ]                            │
│                                                                     │
│ ○ By Sound Event                                                   │
│   [ Dog Barking ▼ ] all occurrences                                │
│                                                                     │
│ Format: [ WAV 44.1kHz ▼ ]                                          │
│                                                                     │
│ [Cancel] [Export]                                                   │
└─────────────────────────────────────────────────────────────────────┘
```

---

## Database Schema

### Core Tables (No Auth)

```sql
-- Collections (groups of related audio files)
CREATE TABLE collections (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(255) NOT NULL,
    description TEXT,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Audio Files
CREATE TABLE audio_files (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    collection_id UUID REFERENCES collections(id) ON DELETE CASCADE,
    filename VARCHAR(255) NOT NULL,
    original_filename VARCHAR(255) NOT NULL,
    mime_type VARCHAR(100),
    file_size BIGINT,
    duration_seconds FLOAT,
    sample_rate INTEGER,
    channels INTEGER,
    minio_bucket VARCHAR(100) NOT NULL,
    minio_key VARCHAR(500) NOT NULL,
    -- Alignment within collection
    alignment_offset_ms INTEGER DEFAULT 0,
    alignment_confirmed BOOLEAN DEFAULT FALSE,
    display_order INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Processing Tasks
CREATE TABLE tasks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    collection_id UUID REFERENCES collections(id) ON DELETE CASCADE,
    file_id UUID REFERENCES audio_files(id) ON DELETE SET NULL,
    task_type VARCHAR(50) NOT NULL,
    celery_task_id VARCHAR(255),
    status VARCHAR(20) DEFAULT 'pending',
    progress INTEGER DEFAULT 0,
    message TEXT,
    params JSONB,
    result JSONB,
    created_at TIMESTAMP DEFAULT NOW(),
    completed_at TIMESTAMP
);

-- Global Speakers (across collection)
-- Note: embeddings stored in OpenSearch for vector search
CREATE TABLE speakers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    collection_id UUID REFERENCES collections(id) ON DELETE CASCADE,
    global_speaker_id VARCHAR(50) NOT NULL, -- SPEAKER_00, SPEAKER_01, etc.
    label VARCHAR(100), -- User-assigned name
    color VARCHAR(7) DEFAULT '#8B5CF6',
    total_duration_seconds FLOAT,
    file_count INTEGER DEFAULT 0, -- Number of files this speaker appears in
    opensearch_indexed BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(collection_id, global_speaker_id)
);

-- Speaker Segments (per file, linked to global speaker)
CREATE TABLE speaker_segments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    file_id UUID REFERENCES audio_files(id) ON DELETE CASCADE,
    speaker_id UUID REFERENCES speakers(id) ON DELETE CASCADE,
    start_time FLOAT NOT NULL,
    end_time FLOAT NOT NULL,
    confidence FLOAT,
    is_overlap BOOLEAN DEFAULT FALSE -- pyannote v4 overlap detection
);

-- Overlapping Speech Regions (pyannote v4)
CREATE TABLE overlap_regions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    file_id UUID REFERENCES audio_files(id) ON DELETE CASCADE,
    start_time FLOAT NOT NULL,
    end_time FLOAT NOT NULL,
    speaker_ids UUID[] NOT NULL -- Array of overlapping speaker IDs
);

-- Audio File Metrics (Essentia + FFprobe)
CREATE TABLE audio_metrics (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    file_id UUID REFERENCES audio_files(id) ON DELETE CASCADE UNIQUE,
    -- Basic info
    codec VARCHAR(50),
    bit_depth INTEGER,
    bitrate INTEGER,
    -- Loudness metrics
    loudness_lufs FLOAT,
    loudness_range FLOAT,
    peak_dbfs FLOAT,
    rms_dbfs FLOAT,
    dynamic_range FLOAT,
    -- Speech metrics
    speech_percentage FLOAT,
    silence_percentage FLOAT,
    overlap_percentage FLOAT,
    total_overlap_duration FLOAT,
    -- Music metrics (if applicable)
    bpm FLOAT,
    key VARCHAR(10),
    scale VARCHAR(10),
    -- Processing timestamp
    analyzed_at TIMESTAMP DEFAULT NOW()
);

-- Sound Events (YAMNet detections)
CREATE TABLE sound_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    file_id UUID REFERENCES audio_files(id) ON DELETE CASCADE,
    label VARCHAR(255) NOT NULL,
    yamnet_class_id INTEGER,
    confidence FLOAT NOT NULL,
    start_time FLOAT NOT NULL,
    end_time FLOAT NOT NULL
);

-- Separation Results (SAM Audio, Demucs)
CREATE TABLE separation_results (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id UUID REFERENCES tasks(id) ON DELETE CASCADE,
    file_id UUID REFERENCES audio_files(id) ON DELETE CASCADE,
    model_name VARCHAR(100) NOT NULL,
    description TEXT, -- For SAM Audio prompt
    stems JSONB NOT NULL, -- {"ghost": "minio://...", "clean": "..."}
    start_time FLOAT, -- If partial extraction
    end_time FLOAT
);

-- Analysis Results (Essentia features)
CREATE TABLE analysis_results (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    file_id UUID REFERENCES audio_files(id) ON DELETE CASCADE,
    bpm FLOAT,
    key VARCHAR(10),
    scale VARCHAR(10),
    energy FLOAT,
    loudness_lufs FLOAT,
    features JSONB
);

-- Saved Exports
CREATE TABLE exports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    collection_id UUID REFERENCES collections(id) ON DELETE SET NULL,
    name VARCHAR(255),
    export_type VARCHAR(50), -- 'region', 'speaker', 'event'
    params JSONB,
    minio_key VARCHAR(500),
    created_at TIMESTAMP DEFAULT NOW()
);
```

---

## API Endpoint Structure

### Collections & Files

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/collections` | Create new collection |
| GET | `/api/v1/collections` | List all collections |
| GET | `/api/v1/collections/{id}` | Get collection with files |
| PUT | `/api/v1/collections/{id}` | Update collection |
| DELETE | `/api/v1/collections/{id}` | Delete collection and files |
| POST | `/api/v1/collections/{id}/files` | Upload files to collection |
| PUT | `/api/v1/collections/{id}/align` | Save alignment offsets |
| POST | `/api/v1/collections/{id}/auto-align` | Auto-align files |

### Analysis & Processing

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/analysis/diarize` | Run diarization (single or collection) |
| POST | `/api/v1/analysis/detect-events` | Run YAMNet detection |
| POST | `/api/v1/analysis/separate` | Run SAM Audio / Demucs |
| POST | `/api/v1/analysis/enhance` | Run DeepFilterNet |
| POST | `/api/v1/analysis/features` | Run Essentia analysis |
| POST | `/api/v1/analysis/cluster-speakers` | Cluster speakers across collection |

### Speakers

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/collections/{id}/speakers` | Get all speakers in collection |
| PUT | `/api/v1/speakers/{id}` | Update speaker label/color |
| POST | `/api/v1/speakers/{id}/extract` | Extract speaker audio |
| GET | `/api/v1/speakers/{id}/segments` | Get all segments for speaker |

### Export

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/export/region` | Export selected time region |
| POST | `/api/v1/export/speaker` | Export all audio for speaker |
| POST | `/api/v1/export/event` | Export all occurrences of event |
| POST | `/api/v1/export/collection` | Export entire collection |

### Tasks

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/tasks/{id}` | Get task status |
| GET | `/api/v1/tasks` | List recent tasks |
| DELETE | `/api/v1/tasks/{id}` | Cancel task |

---

## Docker Services (Matching OpenTranscribe Pattern)

### Container Naming Convention
All containers use `openaudio-*` prefix (matching OpenTranscribe's `opentranscribe-*` pattern).

### Service Configuration

| Service | Container Name | Image | Port | Purpose |
|---------|---------------|-------|------|---------|
| postgres | openaudio-postgres | postgres:17.5-alpine | 5476:5432 | Relational data |
| redis | openaudio-redis | redis:8.2.2-alpine3.22 | 5477:6379 | Celery broker |
| minio | openaudio-minio | minio/minio:RELEASE.2025-09-07T16-13-09Z | 5478:9000, 5479:9001 | S3 storage |
| opensearch | openaudio-opensearch | opensearch:3.4.0 | 5480:9200, 5481:9600 | Vector + text search |
| backend | openaudio-backend | davidamacey/openaudio-backend | 5474:8080 | FastAPI API |
| frontend | openaudio-frontend | davidamacey/openaudio-frontend | 5473:3000 | SvelteKit |
| celery-worker | openaudio-celery-worker | (same as backend) | - | GPU queue (SAM, pyannote, YAMNet) |
| celery-download-worker | openaudio-celery-download-worker | (same as backend) | - | Download queue |
| celery-cpu-worker | openaudio-celery-cpu-worker | (same as backend) | - | CPU + utility queues |
| celery-nlp-worker | openaudio-celery-nlp-worker | (same as backend) | - | NLP queue (LLM calls) |
| celery-embedding-worker | openaudio-celery-embedding-worker | (same as backend) | - | Embedding queue |
| celery-beat | openaudio-celery-beat | (same as backend) | - | Scheduler |
| flower | openaudio-flower | (same as backend) | 5475:5555 | Monitoring |

### Port Allocation
Using 54XX ports to avoid conflicts with OpenTranscribe (51XX):
- Frontend: 5473
- Backend: 5474
- Flower: 5475
- PostgreSQL: 5476
- Redis: 5477
- MinIO: 5478/5479
- OpenSearch: 5480/5481

---

## ML Models & Resource Requirements

### SAM Audio Lite Mode (Critical VRAM Optimization)

**Problem**: Standard SAM Audio requires ~11GB VRAM, limiting it to high-end GPUs.

**Solution**: Lite mode removes unused components, reducing VRAM to ~4-5GB:

```python
# backend/app/ml/models/sam_audio.py

def _apply_lite_optimizations(self):
    """Reduces VRAM from ~11GB to ~4-5GB."""

    # 1. Save vision encoder dimension, then delete it
    vision_dim = self.model.vision_encoder.dim
    del self.model.vision_encoder
    self.model._vision_encoder_dim = vision_dim

    # 2. Replace _get_video_features with dummy (critical!)
    def _get_video_features_lite(self, video, audio_features):
        B, T, _ = audio_features.shape
        return audio_features.new_zeros(B, self._vision_encoder_dim, T)
    self.model._get_video_features = types.MethodType(_get_video_features_lite, self.model)

    # 3. Remove rankers (not needed without reranking)
    del self.model.visual_ranker
    del self.model.text_ranker

    # 4. Remove span predictor (not needed for basic separation)
    del self.model.span_predictor
    del self.model.span_predictor_transform

    # 5. Use bfloat16 precision (half the memory of float32)
    self.model = self.model.to(torch.bfloat16)

    # 6. Chunk long audio into 25s segments
    # (processed sequentially to avoid OOM)
```

**Why this works**: SAM Audio's vision components are only needed for video input. For audio-only separation, we can safely remove them and replace the video feature function with a zero-returning dummy.

| Model | Version | Purpose | VRAM | Queue |
|-------|---------|---------|------|-------|
| SAM Audio | Base/Small (Lite) | Text-guided separation | 3.5-5 GB | gpu |
| Demucs | v4 (htdemucs) | Stem separation (vocals/drums/bass/other) | 4 GB | gpu |
| YAMNet | TF Hub | Sound event detection (521 classes) | <1 GB | gpu |
| pyannote | **v4 community-1** | Speaker diarization + **overlap detection** | 2 GB | gpu |
| WeSpeaker | ResNet34-LM | Speaker embeddings (256-dim) | 1 GB | gpu |
| CLAP | LAION | Zero-shot audio classification | 1.5 GB | gpu |
| DeepFilterNet | v3 | Noise reduction (48kHz) | CPU | cpu |
| Essentia | 2.1-beta6 | Music features (BPM, key, loudness) | CPU | cpu |

**Key Model Details**:

```python
# PyAnnote v4 (from OpenTranscribe)
PYANNOTE_V4_MODEL = "pyannote/speaker-diarization-community-1"
WESPEAKER_MODEL = "pyannote/wespeaker-voxceleb-resnet34-LM"
EMBEDDING_DIMENSION_V4 = 256  # WeSpeaker embeddings

# YAMNet classes (521 total)
TOP_YAMNET_CLASSES = [
    "Speech", "Music", "Dog", "Cat", "Alarm", "Siren",
    "Gunshot", "Explosion", "Baby cry", "Laughter", ...
]
```

---

## Verification Plan

### Backend
```bash
# Start services
./openaudio.sh start dev

# Check health
curl http://localhost:8000/health

# Create collection
curl -X POST http://localhost:8000/api/v1/collections \
  -H "Content-Type: application/json" \
  -d '{"name": "Test Collection"}'

# Upload files
curl -X POST http://localhost:8000/api/v1/collections/{id}/files \
  -F "files=@recording1.wav" \
  -F "files=@recording2.wav"

# Run diarization on collection
curl -X POST http://localhost:8000/api/v1/analysis/diarize \
  -H "Content-Type: application/json" \
  -d '{"collection_id": "...", "cluster_speakers": true}'

# Get speakers
curl http://localhost:8000/api/v1/collections/{id}/speakers
```

### Frontend
```bash
cd frontend
npm run build    # Build check
npm run check    # Type check
npm run lint     # ESLint
```

### Full Stack
```bash
./openaudio.sh health          # All services healthy
./openaudio.sh logs celery-gpu # Check GPU worker
docker compose --profile gpu up -d  # GPU support
```

---

## GitHub Repository

Target: https://github.com/davidamacey/OpenAudio

Initial commit:
```
feat: Initial OpenAudio project structure

- Docker Compose with 12 services (matching OpenTranscribe pattern)
- FastAPI backend skeleton
- SvelteKit frontend skeleton
- Pre-commit hooks configuration
- Management scripts (openaudio.sh, setup)
- Database schema for collections, speakers, events
- OpenSearch indices for vector search
- Plugin API for OpenTranscribe integration
```
