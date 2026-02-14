#!/bin/bash

# Common functions for OpenAudio shell scripts
# These functions are used by openaudio.sh and other scripts
#
# Usage: source ./scripts/common.sh

#######################
# CONSTANTS
#######################

# DockerHub image names (used by build-push.sh, setup, and compose files)
# shellcheck disable=SC2034
DOCKERHUB_IMAGES=(
    "davidamacey/openaudio-backend"
    "davidamacey/openaudio-torch"
    "davidamacey/openaudio-sam"
    "davidamacey/openaudio-enhance"
    "davidamacey/openaudio-frontend"
)

# GitHub raw URL base for downloading files in standalone mode
# shellcheck disable=SC2034
GITHUB_RAW_BASE="https://raw.githubusercontent.com/davidamacey/OpenAudio/main"

#######################
# COLOR DEFINITIONS
#######################

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
MAGENTA='\033[0;35m'
BOLD='\033[1m'
NC='\033[0m' # No Color

#######################
# LOGGING FUNCTIONS
#######################

# Log info message
log_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

# Log success message
log_success() {
    echo -e "${GREEN}[OK]${NC} $1"
}

# Log warning message
log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

# Log error message
log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Log step message (for multi-step processes)
log_step() {
    echo -e "${CYAN}[STEP]${NC} $1"
}

# Log header message
log_header() {
    echo ""
    echo -e "${BOLD}${MAGENTA}=== $1 ===${NC}"
    echo ""
}

#######################
# DOCKER FUNCTIONS
#######################

# Check if Docker is running
check_docker() {
    if ! docker info > /dev/null 2>&1; then
        log_error "Docker is not running. Please start Docker and try again."
        exit 1
    fi
    return 0
}

# Check if docker-compose is available
check_docker_compose() {
    if command -v docker-compose &> /dev/null; then
        COMPOSE_CMD="docker-compose"
    elif docker compose version &> /dev/null; then
        COMPOSE_CMD="docker compose"
    else
        log_error "Neither 'docker-compose' nor 'docker compose' found."
        exit 1
    fi
    echo "$COMPOSE_CMD"
}

# Get appropriate compose files based on environment
get_compose_files() {
    local ENV="${1:-dev}"
    local GPU_ENABLED="${2:-false}"

    local FILES="-f docker-compose.yml"

    case "$ENV" in
        dev|development)
            if [ -f "docker-compose.override.yml" ]; then
                FILES="$FILES -f docker-compose.override.yml"
            fi
            ;;
        prod|production)
            if [ -f "docker-compose.prod.yml" ]; then
                FILES="$FILES -f docker-compose.prod.yml"
            fi
            ;;
    esac

    if [ "$GPU_ENABLED" = "true" ] && [ -f "docker-compose.gpu.yml" ]; then
        FILES="$FILES -f docker-compose.gpu.yml"
    fi

    echo "$FILES"
}

#######################
# GPU FUNCTIONS
#######################

# Check if NVIDIA GPU is available
check_gpu() {
    if command -v nvidia-smi &> /dev/null && nvidia-smi &> /dev/null; then
        return 0
    fi
    return 1
}

# Get GPU information
get_gpu_info() {
    if check_gpu; then
        nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader 2>/dev/null | head -1
    else
        echo "No NVIDIA GPU detected"
    fi
}

# Get CUDA version
get_cuda_version() {
    if check_gpu; then
        nvidia-smi --query-gpu=driver_version --format=csv,noheader 2>/dev/null | head -1
    else
        echo "N/A"
    fi
}

# Check NVIDIA Container Toolkit
check_nvidia_docker() {
    if docker info 2>/dev/null | grep -q nvidia; then
        return 0
    fi
    return 1
}

#######################
# UTILITY FUNCTIONS
#######################

# Check if command exists
command_exists() {
    command -v "$1" &> /dev/null
}

# Wait for service to be healthy
wait_for_service() {
    local SERVICE="$1"
    local MAX_WAIT="${2:-120}"
    local INTERVAL=5
    local ELAPSED=0

    log_info "Waiting for $SERVICE to be ready..."

    while [ $ELAPSED -lt "$MAX_WAIT" ]; do
        if docker compose ps "$SERVICE" 2>/dev/null | grep -q "(healthy)"; then
            log_success "$SERVICE is healthy"
            return 0
        fi
        sleep $INTERVAL
        ELAPSED=$((ELAPSED + INTERVAL))
        echo -n "."
    done

    echo ""
    log_warn "$SERVICE health check timed out after ${MAX_WAIT}s"
    return 1
}

# Generate random password
generate_password() {
    local LENGTH="${1:-32}"
    < /dev/urandom tr -dc 'A-Za-z0-9' | head -c "$LENGTH"
}

# Check if port is in use
check_port() {
    local PORT="$1"
    if command_exists lsof; then
        lsof -i ":$PORT" > /dev/null 2>&1
    elif command_exists netstat; then
        netstat -tuln | grep -q ":$PORT "
    elif command_exists ss; then
        ss -tuln | grep -q ":$PORT "
    else
        return 1
    fi
}

# Get project root directory
get_project_root() {
    local SCRIPT_DIR
    SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    echo "$(dirname "$SCRIPT_DIR")"
}

# Create required directories
create_required_dirs() {
    local DIRS=(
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
            log_info "Created directory: $DIR"
        fi
    done

    chown -R 1000:1000 models/ 2>/dev/null || log_warn "Could not set models/ ownership to UID 1000 - you may need: sudo chown -R 1000:1000 models/"
}

# Validate environment file
validate_env_file() {
    local ENV_FILE="${1:-.env}"

    if [ ! -f "$ENV_FILE" ]; then
        log_error "Environment file not found: $ENV_FILE"
        return 1
    fi

    local REQUIRED_VARS=(
        "POSTGRES_PASSWORD"
        "MINIO_ROOT_PASSWORD"
    )

    local MISSING=()
    for VAR in "${REQUIRED_VARS[@]}"; do
        if ! grep -q "^${VAR}=" "$ENV_FILE"; then
            MISSING+=("$VAR")
        fi
    done

    if [ ${#MISSING[@]} -gt 0 ]; then
        log_error "Missing required environment variables: ${MISSING[*]}"
        return 1
    fi

    return 0
}
