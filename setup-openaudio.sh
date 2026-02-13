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
        if [ "$AUTO_CONFIRM" = true ]; then
            log_info "Auto-confirming .env overwrite (--yes)"
        else
            echo -n "Overwrite? (y/N): "
            read -r confirm
            if [[ ! "$confirm" =~ ^[Yy]$ ]]; then
                log_info "Keeping existing .env file"
                return
            fi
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
    REDIS_PASSWORD=$(< /dev/urandom tr -dc 'A-Za-z0-9' | head -c 32)
    JWT_SECRET_KEY=$(< /dev/urandom tr -dc 'a-f0-9' | head -c 64)
    ENCRYPTION_KEY=$(< /dev/urandom tr -dc 'a-f0-9' | head -c 64)

    # Update .env with generated secrets
    if [[ "$OSTYPE" == "darwin"* ]]; then
        # macOS
        sed -i '' "s/POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$POSTGRES_PASSWORD/" .env
        sed -i '' "s/MINIO_ROOT_PASSWORD=.*/MINIO_ROOT_PASSWORD=$MINIO_ROOT_PASSWORD/" .env
        sed -i '' "s/REDIS_PASSWORD=.*/REDIS_PASSWORD=$REDIS_PASSWORD/" .env
        sed -i '' "s/JWT_SECRET_KEY=.*/JWT_SECRET_KEY=$JWT_SECRET_KEY/" .env
        sed -i '' "s/ENCRYPTION_KEY=.*/ENCRYPTION_KEY=$ENCRYPTION_KEY/" .env
    else
        # Linux
        sed -i "s/POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$POSTGRES_PASSWORD/" .env
        sed -i "s/MINIO_ROOT_PASSWORD=.*/MINIO_ROOT_PASSWORD=$MINIO_ROOT_PASSWORD/" .env
        sed -i "s/REDIS_PASSWORD=.*/REDIS_PASSWORD=$REDIS_PASSWORD/" .env
        sed -i "s/JWT_SECRET_KEY=.*/JWT_SECRET_KEY=$JWT_SECRET_KEY/" .env
        sed -i "s/ENCRYPTION_KEY=.*/ENCRYPTION_KEY=$ENCRYPTION_KEY/" .env
    fi

    # Set default admin credentials (already in .env.example, but ensure they're present)
    if ! grep -q "DEFAULT_ADMIN_EMAIL" .env 2>/dev/null; then
        echo "" >> .env
        echo "DEFAULT_ADMIN_EMAIL=admin@openaudio.local" >> .env
        echo "DEFAULT_ADMIN_PASSWORD=OpenAudio@2025!" >> .env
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
    log_warn "No .env.example found - this should be in the repository."
    log_warn "Please ensure .env.example is present before running setup."
    exit 1
}

#######################
# DIRECTORY SETUP
#######################

setup_directories() {
    log_header "Creating Directory Structure"

    DIRS=(
        "models/huggingface"
        "models/torch"
        "models/beats"
        "models/modelscope"
        "data/uploads"
        "data/outputs"
        "data/exports"
        "data/temp"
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
    chmod -R 775 models data logs backups 2>/dev/null || true
    chown -R 1000:1000 models/ 2>/dev/null || log_warn "Could not set models/ ownership to UID 1000 - you may need: sudo chown -R 1000:1000 models/"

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
        "pgvector/pgvector:pg17"
        "redis:8.2.2-alpine3.22"
        "minio/minio:RELEASE.2025-09-07T16-13-09Z"
    )

    for IMAGE in "${IMAGES[@]}"; do
        log_info "Pulling $IMAGE..."
        docker pull "$IMAGE" || log_warn "Failed to pull $IMAGE"
    done

    log_success "Docker images pulled"

    # Build application images (needed for model downloads via Docker)
    log_step "Building application Docker images..."
    docker compose build || {
        log_warn "Some images failed to build - model downloads via Docker may be limited"
    }

    log_success "Docker images built"
}

#######################
# DATABASE INIT
#######################

init_database() {
    log_header "Initializing Database"

    log_step "Starting database services..."
    docker compose up -d postgres redis minio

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

    # Note: MinIO buckets are automatically created
    # by the FastAPI backend on startup (see app/main.py lifespan)
    log_info "MinIO buckets will be created when backend starts"

    log_success "Database services initialized"
}

#######################
# MODEL DOWNLOAD
#######################

download_models() {
    log_header "Downloading ML Models"

    if [ -f "./scripts/download-models.sh" ]; then
        if [ "$AUTO_CONFIRM" = true ]; then
            log_info "Auto-confirming model download (--yes)"
            ./scripts/download-models.sh --docker
        else
            echo -n "Download ML models now? This may take a while. (y/N): "
            read -r confirm
            if [[ "$confirm" =~ ^[Yy]$ ]]; then
                # Use --docker to also download models requiring container-specific
                # packages (transformers, funasr, silero-vad, tensorflow_hub)
                ./scripts/download-models.sh --docker
            else
                log_info "Skipping model download"
                log_info "Run './scripts/download-models.sh --docker' later to download models"
            fi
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
    echo -e "     Frontend:          ${CYAN}http://localhost:5473${NC}"
    echo -e "     Backend API:       ${CYAN}http://localhost:5474${NC}"
    echo -e "     API Docs:          ${CYAN}http://localhost:5474/docs${NC}"
    echo -e "     Flower Monitor:    ${CYAN}http://localhost:5475${NC}"
    echo -e "     MinIO Console:     ${CYAN}http://localhost:5479${NC}"
    echo ""
    echo "  3. View logs:"
    echo -e "     ${CYAN}./openaudio.sh logs${NC}"
    echo ""
    echo "  4. Download ML models (if skipped):"
    echo -e "     ${CYAN}./scripts/download-models.sh --docker${NC}"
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
    # Parse arguments
    AUTO_CONFIRM=false
    for arg in "$@"; do
        case "$arg" in
            --yes|-y) AUTO_CONFIRM=true ;;
        esac
    done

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
main "$@"
