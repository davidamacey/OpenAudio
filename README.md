# OpenAudio

AI-powered audio analysis platform with speaker diarization, sound event detection, and semantic search capabilities.

## Features

- **Speaker Diarization** - Identify and track different speakers using pyannote.audio
- **Sound Event Detection** - Detect and classify sounds using YAMNet
- **Source Separation** - Separate audio sources with Demucs
- **Semantic Audio Search** - Search audio by text descriptions using CLAP embeddings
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
- **NVIDIA GPU** with 8GB+ VRAM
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

# 2. Edit .env with your settings
nano .env

# 3. Create directories
mkdir -p models/{pyannote,yamnet,demucs,clap} data/{uploads,outputs,exports} logs backups

# 4. Start services
./openaudio.sh start

# 5. Initialize indices (if not auto-initialized)
./scripts/init-opensearch.sh
./scripts/init-minio.sh

# 6. Download models
./scripts/download-models.sh
```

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
                    +------------------------+------------------------+
                    |                        |                        |
                    v                        v                        v
           +-------+-------+        +-------+-------+        +-------+-------+
           | Celery Worker |        | Celery Worker |        | Celery Worker |
           |  (Diarization)|        | (Event Detect)|        |  (Embeddings) |
           +-------+-------+        +-------+-------+        +-------+-------+
                    |                        |                        |
                    v                        v                        v
           +-------+-------+        +-------+-------+        +-------+-------+
           |   Pyannote    |        |    YAMNet     |        |     CLAP      |
           | (Speaker ID)  |        | (Sound Events)|        | (Audio-Text)  |
           +---------------+        +---------------+        +---------------+
                                             |
                                             v
                                    +--------+---------+
                                    |   OpenSearch     |
                                    | (Vector Search)  |
                                    |     :5480        |
                                    +------------------+
```

### Services

| Service | Port | Description |
|---------|------|-------------|
| Frontend | 5473 | SvelteKit web application |
| Backend API | 5474 | FastAPI REST API |
| Flower | 5475 | Celery task monitoring |
| PostgreSQL | 5476 | Primary database |
| Redis | 5477 | Task queue broker |
| MinIO | 5478/5479 | Object storage (API/Console) |
| OpenSearch | 5480 | Vector search engine |

### ML Models

| Model | Purpose | Dimension | VRAM |
|-------|---------|-----------|------|
| pyannote/speaker-diarization-community-1 | Speaker identification (v4) | 256 | ~2 GB |
| YAMNet | Sound event classification | 521 classes | <1 GB |
| Demucs (htdemucs) | Source separation | 4 stems | ~4 GB |
| CLAP | Audio-text embeddings | 512 | ~1.5 GB |
| SAM Audio (Lite) | Text-guided separation | - | ~3.5-5 GB |
| DeepFilterNet | Audio enhancement | - | ~0.5 GB |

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
│   │   ├── core/            # Configuration, security
│   │   ├── db/models/       # Database models
│   │   ├── ml/models/       # ML model wrappers
│   │   ├── schemas/         # Pydantic schemas
│   │   ├── services/        # Business logic
│   │   └── storage/         # MinIO integration
│   ├── workers/             # Celery tasks
│   ├── alembic/             # Database migrations
│   └── tests/               # Backend tests
├── frontend/
│   ├── src/
│   │   ├── components/      # Svelte components
│   │   ├── lib/             # Utilities, stores
│   │   └── routes/          # SvelteKit routes
│   └── static/              # Static assets
├── scripts/                 # Shell scripts
├── models/                  # ML model cache
├── data/                    # Uploaded/processed files
├── docker-compose.yml       # Docker services
└── openaudio.sh            # Management CLI
```

### Running Tests

```bash
# Backend tests
./openaudio.sh shell backend
pytest

# Frontend tests
cd frontend && npm test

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
# Application
APP_ENV=development
DEBUG=true
SECRET_KEY=your-secret-key

# Database
POSTGRES_PASSWORD=secure-password
POSTGRES_DB=openaudio

# Storage
MINIO_ROOT_PASSWORD=secure-password

# Search
OPENSEARCH_INITIAL_ADMIN_PASSWORD=secure-password

# GPU
USE_GPU=true
CUDA_VISIBLE_DEVICES=0

# Models
MODEL_CACHE_DIR=./models
HF_TOKEN=your-huggingface-token
```

### GPU Configuration

For GPU acceleration:

1. Install NVIDIA Container Toolkit:
   ```bash
   # Ubuntu/Debian
   distribution=$(. /etc/os-release;echo $ID$VERSION_ID)
   curl -s -L https://nvidia.github.io/nvidia-docker/gpgkey | sudo apt-key add -
   curl -s -L https://nvidia.github.io/nvidia-docker/$distribution/nvidia-docker.list | \
     sudo tee /etc/apt/sources.list.d/nvidia-docker.list
   sudo apt-get update && sudo apt-get install -y nvidia-container-toolkit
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

### Key Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/collections` | Create collection |
| POST | `/api/v1/collections/{id}/files` | Upload files to collection |
| POST | `/api/v1/analysis/diarize` | Run speaker diarization |
| POST | `/api/v1/analysis/detect-events` | Detect sound events |
| POST | `/api/v1/analysis/separate` | Separate audio sources |
| GET | `/api/v1/collections/{id}/speakers` | Get speakers in collection |
| GET | `/api/v1/tasks/{id}` | Get task status |
| POST | `/api/v1/export/speaker` | Export speaker audio |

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
./scripts/download-models.sh
```

**OpenSearch fails to start**
```bash
# Increase vm.max_map_count
sudo sysctl -w vm.max_map_count=262144

# Make permanent
echo "vm.max_map_count=262144" | sudo tee -a /etc/sysctl.conf
```

### Logs

```bash
# All logs
./openaudio.sh logs

# Specific service
./openaudio.sh logs backend
./openaudio.sh logs celery-worker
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

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Acknowledgments

- [pyannote.audio](https://github.com/pyannote/pyannote-audio) - Speaker diarization
- [YAMNet](https://github.com/tensorflow/models/tree/master/research/audioset/yamnet) - Sound event detection
- [Demucs](https://github.com/facebookresearch/demucs) - Source separation
- [LAION-AI/CLAP](https://github.com/LAION-AI/CLAP) - Audio-text embeddings
- [SAM Audio](https://github.com/facebookresearch/sam-audio) - Text-guided audio separation by Meta AI Research
- [OpenSearch](https://opensearch.org/) - Vector search engine
- [DeepFilterNet](https://github.com/Rikorose/DeepFilterNet) - Audio enhancement

### SAM Audio Lite Mode Credits

The SAM Audio VRAM optimization ("Lite Mode") is based on the contribution by [NilanEkanayake](https://github.com/NilanEkanayake) in [facebookresearch/sam-audio Issue #24](https://github.com/facebookresearch/sam-audio/issues/24). This optimization removes unused video-related components to enable audio-only inference on consumer GPUs.
