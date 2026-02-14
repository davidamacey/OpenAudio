#!/bin/bash

# OpenAudio Docker Image Build & Push
# Builds all application images and pushes to DockerHub
#
# Usage: ./scripts/build-push.sh [OPTIONS]
#   --no-push          Build only, don't push to DockerHub
#   --version=X.Y.Z    Version tag (also tags as :latest)
#   --help             Show usage

set -e

# Get script directory and project root
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

# Source common functions
# shellcheck source=common.sh
if [ -f "$SCRIPT_DIR/common.sh" ]; then
    source "$SCRIPT_DIR/common.sh"
else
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

cd "$PROJECT_DIR"

#######################
# CONFIGURATION
#######################

# Parallel arrays: IMAGE_NAMES[i] uses DOCKERFILES[i] in CONTEXTS[i]
IMAGE_NAMES=(
    "davidamacey/openaudio-backend"
    "davidamacey/openaudio-torch"
    "davidamacey/openaudio-sam"
    "davidamacey/openaudio-enhance"
    "davidamacey/openaudio-frontend"
)

DOCKERFILES=(
    "backend/Dockerfile"
    "backend/Dockerfile.torch"
    "backend/Dockerfile.sam"
    "backend/Dockerfile.enhance"
    "frontend/Dockerfile.prod"
)

CONTEXTS=(
    "backend"
    "backend"
    "backend"
    "backend"
    "frontend"
)

#######################
# PARSE ARGUMENTS
#######################

NO_PUSH=false
VERSION=""

for arg in "$@"; do
    case "$arg" in
        --no-push)
            NO_PUSH=true
            ;;
        --version=*)
            VERSION="${arg#*=}"
            ;;
        --help|-h)
            echo "Usage: $0 [OPTIONS]"
            echo ""
            echo "Build and push OpenAudio Docker images to DockerHub."
            echo "Must be run from the repository root (needs Dockerfiles + source)."
            echo ""
            echo "Options:"
            echo "  --no-push          Build only, don't push to DockerHub"
            echo "  --version=X.Y.Z    Version tag (e.g., 0.1.0). Always also tags as :latest"
            echo "  --help             Show this help message"
            echo ""
            echo "Images built:"
            echo "  davidamacey/openaudio-backend    <- backend/Dockerfile"
            echo "  davidamacey/openaudio-torch      <- backend/Dockerfile.torch"
            echo "  davidamacey/openaudio-sam        <- backend/Dockerfile.sam"
            echo "  davidamacey/openaudio-enhance    <- backend/Dockerfile.enhance"
            echo "  davidamacey/openaudio-frontend   <- frontend/Dockerfile.prod"
            echo ""
            echo "Examples:"
            echo "  $0                         # Build + push as :latest"
            echo "  $0 --version=0.1.0         # Build + push as :0.1.0 and :latest"
            echo "  $0 --no-push               # Build only"
            echo "  $0 --no-push --version=0.1.0 # Build with version tag, no push"
            exit 0
            ;;
        *)
            log_error "Unknown argument: $arg"
            echo "Use --help for usage information"
            exit 1
            ;;
    esac
done

#######################
# VALIDATION
#######################

log_header "OpenAudio Docker Build & Push"

# Check we're in the repo root
if [ ! -f "docker-compose.yml" ] || [ ! -d "backend" ] || [ ! -d "frontend" ]; then
    log_error "Must be run from the OpenAudio repository root"
    log_info "Expected to find: docker-compose.yml, backend/, frontend/"
    exit 1
fi

# Verify all Dockerfiles exist
for i in "${!IMAGE_NAMES[@]}"; do
    DOCKERFILE="${DOCKERFILES[$i]}"
    if [ ! -f "$DOCKERFILE" ]; then
        log_error "Dockerfile not found: $DOCKERFILE (for ${IMAGE_NAMES[$i]})"
        exit 1
    fi
done

# Check Docker is available
if ! docker info > /dev/null 2>&1; then
    log_error "Docker is not running"
    exit 1
fi

if [ "$NO_PUSH" = false ]; then
    # Verify Docker login
    if ! docker info 2>/dev/null | grep -q "Username"; then
        log_warn "Not logged in to DockerHub"
        log_info "Run 'docker login' first, or use --no-push to build only"
        exit 1
    fi
fi

#######################
# BUILD
#######################

log_header "Building Images"

BUILT_TAGS=()

for i in "${!IMAGE_NAMES[@]}"; do
    IMAGE_NAME="${IMAGE_NAMES[$i]}"
    DOCKERFILE="${DOCKERFILES[$i]}"
    CONTEXT="${CONTEXTS[$i]}"

    log_step "Building $IMAGE_NAME..."
    log_info "  Dockerfile: $DOCKERFILE"
    log_info "  Context: $CONTEXT"

    # Build tags
    TAGS=("--tag" "$IMAGE_NAME:latest")
    BUILT_TAGS+=("$IMAGE_NAME:latest")

    if [ -n "$VERSION" ]; then
        TAGS+=("--tag" "$IMAGE_NAME:$VERSION")
        BUILT_TAGS+=("$IMAGE_NAME:$VERSION")
    fi

    docker build \
        "${TAGS[@]}" \
        --file "$DOCKERFILE" \
        "$CONTEXT"

    log_success "Built $IMAGE_NAME"
done

#######################
# PUSH
#######################

if [ "$NO_PUSH" = true ]; then
    log_header "Build Complete (push skipped)"
    echo "Built images:"
    for TAG in "${BUILT_TAGS[@]}"; do
        echo "  $TAG"
    done
    exit 0
fi

log_header "Pushing Images to DockerHub"

for TAG in "${BUILT_TAGS[@]}"; do
    log_step "Pushing $TAG..."
    docker push "$TAG"
    log_success "Pushed $TAG"
done

#######################
# SUMMARY
#######################

log_header "Build & Push Complete"

echo "Published images:"
for TAG in "${BUILT_TAGS[@]}"; do
    echo "  $TAG"
done

if [ -n "$VERSION" ]; then
    echo ""
    log_info "Version $VERSION published. Users can pin with: IMAGE_TAG=$VERSION"
fi
