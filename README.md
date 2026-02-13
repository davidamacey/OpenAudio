# OpenAudio

AI-powered audio analysis platform with speaker diarization, sound event detection, source separation, and semantic search capabilities.

## Features

- **Speaker Diarization** - Identify and track different speakers using pyannote.audio v4
- **Sound Event Detection** - Detect and classify sounds using YAMNet, BEATs, or AST
- **Source Separation** - Separate audio sources with SAM Audio (Lite mode for consumer GPUs)
- **Emotion Detection** - Detect emotions in speech using Emotion2Vec+
- **Audio Enhancement** - Noise reduction with DeepFilterNet
- **Voice Activity Detection** - Detect speech segments using Silero VAD
- **Cross-file Speaker Clustering** - Track speakers across multiple recordings
- **Multi-track Editor** - Visual waveform editing with speaker timelines
- **Batch Processing** - Process collections of audio files
- **Export Options** - Export analysis results in various formats

## Quick Start

```bash
# Clone the repository
git clone https://github.com/davidamacey/OpenAudio.git
cd OpenAudio

# Run first-time setup
./setup-openaudio.sh

# Start the application
./openaudio.sh start
```

Access the application:
- **Frontend**: http://localhost:5473
- **API Documentation**: http://localhost:5474/docs
- **MinIO Console**: http://localhost:5479

## Prerequisites

### Required
- **Docker** 20.10+ with Docker Compose
- **Git**
- 8GB+ RAM (16GB recommended)
- 20GB+ free disk space

### Optional (for GPU acceleration)
- **NVIDIA GPU** with 6GB+ VRAM (8GB+ recommended)
- **NVIDIA Driver** 525+
- **NVIDIA Container Toolkit**

## Installation

### Option 1: Automated Setup (Recommended)

```bash
# Run the setup script
./setup-openaudio.sh
```

This script will:
1. Check prerequisites (Docker, Git)
2. Detect GPU configuration
3. Create `.env` from template with secure passwords
4. Create required directories
5. Pull Docker images
6. Initialize databases
7. Optionally download ML models

### Option 2: Manual Setup

```bash
# 1. Copy environment template
cp .env.example .env

# 2. Edit .env - at minimum set secure passwords for:
#    POSTGRES_PASSWORD, MINIO_ROOT_PASSWORD, REDIS_PASSWORD,
#    JWT_SECRET_KEY, ENCRYPTION_KEY
nano .env

# 3. Create directories
mkdir -p models/{huggingface,torch,beats,modelscope} data/{uploads,outputs,exports} logs backups

# 4. Start services
./openaudio.sh start

# 5. Download models
./scripts/download-models.sh --docker
```

Note: MinIO buckets are automatically created by the backend on startup.

## Usage

### Management CLI

```bash
# Start services
./openaudio.sh start           # Development mode
./openaudio.sh start prod      # Production mode
./openaudio.sh start gpu       # With GPU support

# Service management
./openaudio.sh stop            # Stop all services
./openaudio.sh restart         # Restart services
./openaudio.sh status          # Show service status
./openaudio.sh logs [service]  # View logs
./openaudio.sh health          # Health check

# Database operations
./openaudio.sh db migrate      # Run migrations
./openaudio.sh db backup       # Create backup
./openaudio.sh db restore FILE # Restore from backup
./openaudio.sh db reset        # Reset database (WARNING: deletes data)

# Development
./openaudio.sh shell backend   # Open backend shell
./openaudio.sh shell db        # Open database shell
./openaudio.sh build           # Rebuild containers
./openaudio.sh rebuild SERVICE # Rebuild specific service

# Model management
./openaudio.sh download-models # Download ML models

# Maintenance
./openaudio.sh clean           # Clean up Docker resources
./openaudio.sh purge           # Remove all data (destructive)
```

### API Usage

```bash
# Create a collection
curl -X POST "http://localhost:5474/api/v1/collections" \
  -H "Content-Type: application/json" \
  -d '{"name": "My Collection"}'

# Upload audio file to collection
curl -X POST "http://localhost:5474/api/v1/collections/{collection_id}/files" \
  -F "files=@audio.wav"

# Start diarization analysis
curl -X POST "http://localhost:5474/api/v1/analysis/diarize" \
  -H "Content-Type: application/json" \
  -d '{"collection_id": "...", "cluster_speakers": true}'

# Get speakers in collection
curl "http://localhost:5474/api/v1/collections/{collection_id}/speakers"
```

## Architecture

```
                                    +------------------+
                                    |    Frontend      |
                                    |   (SvelteKit)    |
                                    |     :5473        |
                                    +--------+---------+
                                             |
                                             v
+------------------+              +----------+---------+              +------------------+
|    MinIO         |<------------>|    Backend API     |<------------>|   PostgreSQL     |
| (Object Storage) |              |     (FastAPI)      |              |   (Database)     |
|     :5478        |              |      :5474         |              |     :5476        |
+------------------+              +----------+---------+              +------------------+
                                             |
                    +------------+-----------+-----------+------------+
                    |            |                       |            |
                    v            v                       v            v
           +-------+------+ +---+--------+      +------+------+ +---+--------+
           | Torch Worker | | SAM Worker |      | Enhance Wkr | | CPU Worker |
           |  (GPU queue) | | (SAM queue)|      |(enhance q)  | | (cpu queue)|
           +-------+------+ +---+--------+      +------+------+ +---+--------+
                    |            |                       |            |
                    v            v                       v            v
           +-------+------+ +---+--------+      +------+------+ +---+--------+
           | PyAnnote     | | SAM Audio  |      | DeepFilter  | | Silero VAD |
           | BEATs/YAMNet | | (Separate) |      | (Enhance)   | | Emotion2Vec|
           | AST/Emotion  | |            |      |             | |            |
           +-------+------+ +------------+      +-------------+ +------------+
```

### Services

| Service | Port | Description |
|---------|------|-------------|
| Frontend | 5473 | SvelteKit web application |
| Backend API | 5474 | FastAPI REST API |
| Flower | 5475 | Celery task monitoring |
| PostgreSQL | 5476 | Primary database (pgvector) |
| Redis | 5477 | Task queue broker |
| MinIO | 5478/5479 | Object storage (API/Console) |

### ML Models

| Model | Purpose | VRAM |
|-------|---------|------|
| pyannote/speaker-diarization-community-1 | Speaker diarization (v4) | ~2 GB |
| YAMNet (PyTorch) | Sound event classification (521 classes) | <1 GB |
| BEATs (Microsoft) | Audio event classification | <1 GB |
| AST | Audio spectrogram classification | <1 GB |
| Emotion2Vec+ | Speech emotion detection | ~1 GB |
| SAM Audio (Lite) | Text-guided source separation | ~3.5-5 GB |
| DeepFilterNet | Audio enhancement / noise reduction | ~0.5 GB |
| Silero VAD | Voice activity detection (ONNX) | <0.1 GB |

### SAM Audio VRAM Optimization

OpenAudio uses a "Lite Mode" for Meta's SAM Audio model that dramatically reduces VRAM requirements:

| Component Removed | VRAM Saved |
|-------------------|------------|
| Vision Encoder | ~2 GB |
| Visual Ranker | ~2 GB |
| Text Ranker | ~2 GB |
| Span Predictor | ~1-2 GB |

**Total Reduction**: 11 GB → 4-5 GB (~55% savings)

This enables SAM Audio to run on consumer GPUs (RTX 3060/4060 with 6GB VRAM).

## Development

### Project Structure

```
OpenAudio/
├── backend/
│   ├── app/
│   │   ├── api/v1/          # API endpoints
│   │   ├── core/            # Configuration, security, Celery
│   │   ├── db/models/       # Database models
│   │   ├── ml/models/       # ML model wrappers
│   │   ├── schemas/         # Pydantic schemas
│   │   └── services/        # Business logic
│   ├── workers/             # Celery task definitions
│   ├── alembic/             # Database migrations
│   └── tests/               # Backend tests
├── frontend/
│   ├── src/
│   │   ├── components/      # Svelte 5 components
│   │   ├── lib/             # Stores, API clients, utilities
│   │   └── routes/          # SvelteKit routes
│   └── static/              # Static assets
├── scripts/                 # Shell scripts (setup, model download)
├── models/                  # ML model cache (host-mounted)
├── data/                    # Uploaded/processed files
├── docker-compose.yml       # Base Docker services
├── docker-compose.override.yml  # Development overrides
├── docker-compose.prod.yml  # Production overrides
├── docker-compose.gpu.yml   # GPU runtime overlay
├── openaudio.sh             # Management CLI
└── setup-openaudio.sh       # First-time setup
```

### Running Tests

```bash
# Backend tests (inside Docker)
docker compose exec backend pytest tests/ -v

# ML pipeline integration tests (per worker)
docker compose exec celery-torch-worker pytest tests/test_ml_pipeline.py -m torch -v -s --timeout=600
docker compose exec celery-sam-worker pytest tests/test_ml_pipeline.py -m sam -v -s --timeout=600

# Frontend type check
cd frontend && npm run check

# Lint all code
pre-commit run --all-files
```

### Code Quality

This project uses pre-commit hooks for code quality:

```bash
# Install pre-commit
pip install pre-commit

# Install hooks
pre-commit install

# Run manually
pre-commit run --all-files
```

Configured tools:
- **Ruff** - Python linting and formatting
- **MyPy** - Python type checking
- **Prettier** - Frontend formatting
- **Hadolint** - Dockerfile linting
- **Shellcheck** - Shell script linting
- **Gitleaks** - Secret detection
- **Bandit** - Python security analysis

## Configuration

### Environment Variables

Key configuration options in `.env`:

```bash
# Database
POSTGRES_PASSWORD=secure-password    # Auto-generated by setup

# Storage
MINIO_ROOT_PASSWORD=secure-password  # Auto-generated by setup

# Redis
REDIS_PASSWORD=secure-password       # Auto-generated by setup

# Security
JWT_SECRET_KEY=hex-string            # Auto-generated by setup
ENCRYPTION_KEY=hex-string            # Auto-generated by setup
AUTH_ENABLED=false                   # Set true to require login

# GPU
USE_GPU=auto                         # auto, true, false
TORCH_DEVICE=auto                    # auto, cuda, mps, cpu

# Models
MODEL_CACHE_DIR=./models
HF_TOKEN=your-huggingface-token      # Required for gated models

# Ports (all in 547X range)
FRONTEND_PORT=5473
BACKEND_PORT=5474
```

See `.env.example` for the complete list of configuration options.

### GPU Configuration

For GPU acceleration:

1. Install NVIDIA Container Toolkit:
   ```bash
   # Ubuntu/Debian
   distribution=$(. /etc/os-release;echo $ID$VERSION_ID)
   curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | \
     sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
   curl -s -L https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list | \
     sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | \
     sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
   sudo apt-get update && sudo apt-get install -y nvidia-container-toolkit
   sudo nvidia-ctk runtime configure --runtime=docker
   sudo systemctl restart docker
   ```

2. Start with GPU support:
   ```bash
   ./openaudio.sh start gpu
   ```

## API Documentation

Interactive API documentation is available at:
- **Swagger UI**: http://localhost:5474/docs
- **ReDoc**: http://localhost:5474/redoc

(Disabled in production mode when `ENVIRONMENT=production`)

### Key Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/collections` | Create collection |
| POST | `/api/v1/collections/{id}/files` | Upload files to collection |
| POST | `/api/v1/analysis/diarize` | Run speaker diarization |
| POST | `/api/v1/analysis/detect-events` | Detect sound events |
| POST | `/api/v1/analysis/separate` | Separate audio sources |
| POST | `/api/v1/analysis/enhance` | Enhance audio (noise reduction) |
| POST | `/api/v1/analysis/cluster-speakers` | Cluster speakers across files |
| GET | `/api/v1/tasks/{id}` | Get task status |
| POST | `/api/v1/export/speaker` | Export speaker audio |
| POST | `/api/v1/export/collection` | Export entire collection |

## Troubleshooting

### Common Issues

**Docker out of memory**
```bash
# Increase Docker memory limit in Docker Desktop settings
# Or reduce concurrent workers in .env
```

**GPU not detected**
```bash
# Check NVIDIA driver
nvidia-smi

# Check container toolkit
docker run --rm --gpus all nvidia/cuda:12.0-base nvidia-smi
```

**Model download fails**
```bash
# Set HuggingFace token
export HF_TOKEN=your-token

# Re-run download
./scripts/download-models.sh --docker
```

### Logs

```bash
# All logs
./openaudio.sh logs

# Specific service
./openaudio.sh logs backend
./openaudio.sh logs celery-torch-worker
```

## Contributing

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/amazing-feature`
3. Install pre-commit hooks: `pre-commit install`
4. Make your changes
5. Run tests: `pytest`
6. Commit: `git commit -m 'feat(scope): add amazing feature'`
7. Push: `git push origin feature/amazing-feature`
8. Open a Pull Request

### Commit Convention

This project uses [Conventional Commits](https://www.conventionalcommits.org/):

```
feat(api): add semantic search endpoint
fix(worker): handle empty audio files
docs(readme): update installation guide
```

## License

This project is licensed under the AGPL-3.0 License - see the [LICENSE](LICENSE) file for details.

## Acknowledgments

- [pyannote.audio](https://github.com/pyannote/pyannote-audio) - Speaker diarization
- [YAMNet](https://github.com/tensorflow/models/tree/master/research/audioset/yamnet) / [torch_audioset](https://github.com/w-hc/torch_audioset) - Sound event detection (PyTorch port)
- [BEATs](https://github.com/microsoft/unilm/tree/master/beats) - Audio pre-training by Microsoft
- [AST](https://github.com/YuanGongND/ast) - Audio Spectrogram Transformer
- [SAM Audio](https://github.com/facebookresearch/sam-audio) - Text-guided audio separation by Meta AI Research
- [Emotion2Vec](https://github.com/ddlBoJack/emotion2vec) - Speech emotion recognition
- [DeepFilterNet](https://github.com/Rikorose/DeepFilterNet) - Audio enhancement
- [Silero VAD](https://github.com/snakers4/silero-vad) - Voice activity detection

### SAM Audio Lite Mode Credits

The SAM Audio VRAM optimization ("Lite Mode") is based on the contribution by [NilanEkanayake](https://github.com/NilanEkanayake) in [facebookresearch/sam-audio Issue #24](https://github.com/facebookresearch/sam-audio/issues/24). This optimization removes unused video-related components to enable audio-only inference on consumer GPUs.
