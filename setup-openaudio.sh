#!/bin/bash

# OpenAudio First-Time Setup Script
# This script sets up the OpenAudio development environment
# Usage: ./setup-openaudio.sh

set -e

# Get script directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Source common functions
# shellcheck source=scripts/common.sh
if [ -f "$SCRIPT_DIR/scripts/common.sh" ]; then
    source "$SCRIPT_DIR/scripts/common.sh"
else
    # Inline color definitions if common.sh not available
    RED='\033[0;31m'
    GREEN='\033[0;32m'
    YELLOW='\033[1;33m'
    BLUE='\033[0;34m'
    CYAN='\033[0;36m'
    BOLD='\033[1m'
    NC='\033[0m'

    log_info() { echo -e "${BLUE}[INFO]${NC} $1"; }
    log_success() { echo -e "${GREEN}[OK]${NC} $1"; }
    log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
    log_error() { echo -e "${RED}[ERROR]${NC} $1"; }
    log_step() { echo -e "${CYAN}[STEP]${NC} $1"; }
    log_header() { echo -e "\n${BOLD}=== $1 ===${NC}\n"; }
fi

# Change to project directory
cd "$SCRIPT_DIR"

#######################
# PREREQUISITE CHECKS
#######################

check_prerequisites() {
    log_header "Checking Prerequisites"

    local MISSING=()

    # Check Docker
    log_step "Checking Docker..."
    if command -v docker &> /dev/null; then
        DOCKER_VERSION=$(docker --version | cut -d' ' -f3 | tr -d ',')
        log_success "Docker installed: $DOCKER_VERSION"

        if ! docker info > /dev/null 2>&1; then
            log_warn "Docker daemon is not running"
            MISSING+=("Docker daemon not running")
        fi
    else
        log_error "Docker not found"
        MISSING+=("Docker")
    fi

    # Check docker-compose or docker compose
    log_step "Checking Docker Compose..."
    if command -v docker-compose &> /dev/null; then
        COMPOSE_VERSION=$(docker-compose --version | cut -d' ' -f4 | tr -d ',')
        log_success "Docker Compose installed: $COMPOSE_VERSION"
    elif docker compose version &> /dev/null; then
        COMPOSE_VERSION=$(docker compose version | cut -d' ' -f4)
        log_success "Docker Compose (plugin) installed: $COMPOSE_VERSION"
    else
        log_error "Docker Compose not found"
        MISSING+=("Docker Compose")
    fi

    # Check Git
    log_step "Checking Git..."
    if command -v git &> /dev/null; then
        GIT_VERSION=$(git --version | cut -d' ' -f3)
        log_success "Git installed: $GIT_VERSION"
    else
        log_error "Git not found"
        MISSING+=("Git")
    fi

    # Check for missing prerequisites
    if [ ${#MISSING[@]} -gt 0 ]; then
        log_error "Missing prerequisites: ${MISSING[*]}"
        echo ""
        echo "Please install the missing tools and try again."
        echo ""
        echo "Installation guides:"
        echo "  Docker: https://docs.docker.com/get-docker/"
        echo "  Git: https://git-scm.com/downloads"
        exit 1
    fi

    log_success "All prerequisites satisfied"
}

#######################
# GPU DETECTION
#######################

detect_gpu() {
    log_header "Detecting GPU Configuration"

    # Check for NVIDIA GPU
    if command -v nvidia-smi &> /dev/null && nvidia-smi &> /dev/null; then
        log_success "NVIDIA GPU detected"

        # Get GPU info
        GPU_NAME=$(nvidia-smi --query-gpu=name --format=csv,noheader | head -1)
        GPU_MEMORY=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader | head -1)
        DRIVER_VERSION=$(nvidia-smi --query-gpu=driver_version --format=csv,noheader | head -1)

        log_info "GPU: $GPU_NAME"
        log_info "Memory: $GPU_MEMORY"
        log_info "Driver: $DRIVER_VERSION"

        # Check for CUDA
        if command -v nvcc &> /dev/null; then
            CUDA_VERSION=$(nvcc --version | grep release | sed 's/.*release //' | cut -d',' -f1)
            log_info "CUDA: $CUDA_VERSION"
        else
            log_info "CUDA toolkit not installed (not required for Docker)"
        fi

        # Check NVIDIA Container Toolkit
        if docker info 2>/dev/null | grep -q nvidia; then
            log_success "NVIDIA Container Toolkit available"
            export GPU_AVAILABLE="true"
        else
            log_warn "NVIDIA Container Toolkit not installed"
            log_info "Install: https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/install-guide.html"
            export GPU_AVAILABLE="false"
        fi
    else
        log_info "No NVIDIA GPU detected - will use CPU mode"
        export GPU_AVAILABLE="false"
    fi
}

#######################
# ENVIRONMENT SETUP
#######################

setup_environment() {
    log_header "Setting Up Environment"

    # Check for existing .env
    if [ -f ".env" ]; then
        log_warn ".env file already exists"
        echo -n "Overwrite? (y/N): "
        read -r confirm
        if [[ ! "$confirm" =~ ^[Yy]$ ]]; then
            log_info "Keeping existing .env file"
            return
        fi
    fi

    # Check for .env.example
    if [ ! -f ".env.example" ]; then
        log_info "Creating .env.example template..."
        create_env_example
    fi

    log_step "Creating .env from .env.example..."
    cp .env.example .env

    # Generate random passwords
    log_step "Generating secure passwords..."

    POSTGRES_PASSWORD=$(< /dev/urandom tr -dc 'A-Za-z0-9' | head -c 32)
    MINIO_ROOT_PASSWORD=$(< /dev/urandom tr -dc 'A-Za-z0-9' | head -c 32)
    OPENSEARCH_PASSWORD=$(< /dev/urandom tr -dc 'A-Za-z0-9' | head -c 32)
    SECRET_KEY=$(< /dev/urandom tr -dc 'A-Za-z0-9' | head -c 64)

    # Update .env with generated passwords
    if [[ "$OSTYPE" == "darwin"* ]]; then
        # macOS
        sed -i '' "s/POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$POSTGRES_PASSWORD/" .env
        sed -i '' "s/MINIO_ROOT_PASSWORD=.*/MINIO_ROOT_PASSWORD=$MINIO_ROOT_PASSWORD/" .env
        sed -i '' "s/OPENSEARCH_INITIAL_ADMIN_PASSWORD=.*/OPENSEARCH_INITIAL_ADMIN_PASSWORD=$OPENSEARCH_PASSWORD/" .env
        sed -i '' "s/SECRET_KEY=.*/SECRET_KEY=$SECRET_KEY/" .env
    else
        # Linux
        sed -i "s/POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$POSTGRES_PASSWORD/" .env
        sed -i "s/MINIO_ROOT_PASSWORD=.*/MINIO_ROOT_PASSWORD=$MINIO_ROOT_PASSWORD/" .env
        sed -i "s/OPENSEARCH_INITIAL_ADMIN_PASSWORD=.*/OPENSEARCH_INITIAL_ADMIN_PASSWORD=$OPENSEARCH_PASSWORD/" .env
        sed -i "s/SECRET_KEY=.*/SECRET_KEY=$SECRET_KEY/" .env
    fi

    # Set GPU configuration
    if [ "$GPU_AVAILABLE" = "true" ]; then
        if [[ "$OSTYPE" == "darwin"* ]]; then
            sed -i '' "s/USE_GPU=.*/USE_GPU=true/" .env
        else
            sed -i "s/USE_GPU=.*/USE_GPU=true/" .env
        fi
        log_info "GPU support enabled in .env"
    fi

    log_success "Environment file created"
}

create_env_example() {
    cat > .env.example << 'EOF'
# OpenAudio Environment Configuration
# Copy this file to .env and customize

# ===================
# Application Settings
# ===================
APP_NAME=OpenAudio
APP_ENV=development
DEBUG=true
SECRET_KEY=change-me-to-random-string

# ===================
# Database (PostgreSQL)
# ===================
POSTGRES_HOST=postgres
POSTGRES_PORT=5432
POSTGRES_DB=openaudio
POSTGRES_USER=postgres
POSTGRES_PASSWORD=change-me

# ===================
# Redis
# ===================
REDIS_HOST=redis
REDIS_PORT=6379

# ===================
# MinIO (Object Storage)
# ===================
MINIO_ROOT_USER=minioadmin
MINIO_ROOT_PASSWORD=change-me
MINIO_ENDPOINT=minio:9000
MINIO_BUCKET_UPLOADS=openaudio-uploads
MINIO_BUCKET_OUTPUTS=openaudio-outputs
MINIO_BUCKET_EXPORTS=openaudio-exports

# ===================
# OpenSearch
# ===================
OPENSEARCH_HOST=opensearch
OPENSEARCH_PORT=9200
OPENSEARCH_INITIAL_ADMIN_PASSWORD=change-me

# ===================
# ML/GPU Settings
# ===================
USE_GPU=false
CUDA_VISIBLE_DEVICES=0
MODEL_CACHE_DIR=./models

# ===================
# Celery
# ===================
CELERY_BROKER_URL=redis://redis:6379/0
CELERY_RESULT_BACKEND=redis://redis:6379/0

# ===================
# HuggingFace (for model downloads)
# ===================
HF_TOKEN=
HF_HOME=/app/models/huggingface
EOF
}

#######################
# DIRECTORY SETUP
#######################

setup_directories() {
    log_header "Creating Directory Structure"

    DIRS=(
        "models/pyannote"
        "models/yamnet"
        "models/demucs"
        "models/clap"
        "models/huggingface"
        "data/uploads"
        "data/outputs"
        "data/exports"
        "logs"
        "backups"
    )

    for DIR in "${DIRS[@]}"; do
        if [ ! -d "$DIR" ]; then
            mkdir -p "$DIR"
            log_info "Created: $DIR"
        else
            log_info "Exists: $DIR"
        fi
    done

    # Set permissions for model cache (for non-root container)
    log_step "Setting directory permissions..."
    chmod -R 755 models data logs backups 2>/dev/null || true

    log_success "Directory structure ready"
}

#######################
# DOCKER SETUP
#######################

setup_docker() {
    log_header "Setting Up Docker"

    # Pull base images
    log_step "Pulling Docker images..."

    IMAGES=(
        "postgres:15-alpine"
        "redis:7-alpine"
        "opensearchproject/opensearch:2.11.0"
        "minio/minio:latest"
        "minio/mc:latest"
    )

    for IMAGE in "${IMAGES[@]}"; do
        log_info "Pulling $IMAGE..."
        docker pull "$IMAGE" || log_warn "Failed to pull $IMAGE"
    done

    log_success "Docker images pulled"
}

#######################
# DATABASE INIT
#######################

init_database() {
    log_header "Initializing Database"

    log_step "Starting database services..."
    docker compose up -d postgres redis opensearch minio

    log_step "Waiting for PostgreSQL to be ready..."
    sleep 10

    # Wait for postgres
    RETRIES=30
    until docker compose exec -T postgres pg_isready -U postgres > /dev/null 2>&1 || [ $RETRIES -eq 0 ]; do
        log_info "Waiting for PostgreSQL... ($RETRIES attempts left)"
        sleep 2
        RETRIES=$((RETRIES - 1))
    done

    if [ $RETRIES -eq 0 ]; then
        log_error "PostgreSQL failed to start"
        exit 1
    fi

    log_success "PostgreSQL is ready"

    # Initialize OpenSearch indices
    if [ -f "./scripts/init-opensearch.sh" ]; then
        log_step "Initializing OpenSearch indices..."
        ./scripts/init-opensearch.sh || log_warn "OpenSearch initialization failed (may already exist)"
    fi

    # Initialize MinIO buckets
    if [ -f "./scripts/init-minio.sh" ]; then
        log_step "Initializing MinIO buckets..."
        ./scripts/init-minio.sh || log_warn "MinIO initialization failed (may already exist)"
    fi

    log_success "Database services initialized"
}

#######################
# MODEL DOWNLOAD
#######################

download_models() {
    log_header "Downloading ML Models"

    if [ -f "./scripts/download-models.sh" ]; then
        echo -n "Download ML models now? This may take a while. (y/N): "
        read -r confirm
        if [[ "$confirm" =~ ^[Yy]$ ]]; then
            ./scripts/download-models.sh
        else
            log_info "Skipping model download"
            log_info "Run './scripts/download-models.sh' later to download models"
        fi
    else
        log_warn "Model download script not found"
    fi
}

#######################
# FINAL SUMMARY
#######################

print_summary() {
    log_header "Setup Complete!"

    echo -e "${GREEN}OpenAudio has been set up successfully!${NC}"
    echo ""
    echo "Next steps:"
    echo ""
    echo "  1. Start the application:"
    echo -e "     ${CYAN}./openaudio.sh start${NC}"
    echo ""
    echo "  2. Access the services:"
    echo -e "     Frontend:          ${CYAN}http://localhost:3000${NC}"
    echo -e "     Backend API:       ${CYAN}http://localhost:8000${NC}"
    echo -e "     API Docs:          ${CYAN}http://localhost:8000/docs${NC}"
    echo -e "     MinIO Console:     ${CYAN}http://localhost:9001${NC}"
    echo ""
    echo "  3. View logs:"
    echo -e "     ${CYAN}./openaudio.sh logs${NC}"
    echo ""
    echo "  4. Download ML models (if skipped):"
    echo -e "     ${CYAN}./scripts/download-models.sh${NC}"
    echo ""

    if [ "$GPU_AVAILABLE" = "true" ]; then
        echo -e "${GREEN}GPU Support:${NC} Enabled"
        echo "  Start with GPU: ./openaudio.sh start gpu"
    else
        echo -e "${YELLOW}GPU Support:${NC} Not available (CPU mode)"
    fi

    echo ""
    echo "For help, run: ./openaudio.sh help"
    echo ""
}

#######################
# MAIN
#######################

main() {
    echo ""
    echo -e "${BOLD}========================================${NC}"
    echo -e "${BOLD}     OpenAudio First-Time Setup        ${NC}"
    echo -e "${BOLD}========================================${NC}"
    echo ""

    check_prerequisites
    detect_gpu
    setup_environment
    setup_directories
    setup_docker
    init_database
    download_models
    print_summary
}

# Run main
main
