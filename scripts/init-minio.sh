#!/bin/bash

# OpenAudio MinIO Initialization Script
# Creates buckets and sets policies for object storage
# Usage: ./scripts/init-minio.sh

set -e

# Get script directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

# Source common functions
# shellcheck source=common.sh
if [ -f "$SCRIPT_DIR/common.sh" ]; then
    source "$SCRIPT_DIR/common.sh"
else
    # Inline definitions
    RED='\033[0;31m'
    GREEN='\033[0;32m'
    YELLOW='\033[1;33m'
    BLUE='\033[0;34m'
    NC='\033[0m'

    log_info() { echo -e "${BLUE}[INFO]${NC} $1"; }
    log_success() { echo -e "${GREEN}[OK]${NC} $1"; }
    log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
    log_error() { echo -e "${RED}[ERROR]${NC} $1"; }
fi

# Change to project directory
cd "$PROJECT_DIR"

# Load environment
if [ -f ".env" ]; then
    set -a
    # shellcheck source=../.env
    source ./.env
    set +a
fi

# MinIO configuration
MINIO_HOST="${MINIO_HOST:-localhost}"
MINIO_PORT="${MINIO_PORT:-9000}"
MINIO_ENDPOINT="http://${MINIO_HOST}:${MINIO_PORT}"
MINIO_ROOT_USER="${MINIO_ROOT_USER:-minioadmin}"
MINIO_ROOT_PASSWORD="${MINIO_ROOT_PASSWORD:-minioadmin}"

# Bucket names
BUCKET_UPLOADS="${MINIO_BUCKET_UPLOADS:-openaudio-uploads}"
BUCKET_OUTPUTS="${MINIO_BUCKET_OUTPUTS:-openaudio-outputs}"
BUCKET_EXPORTS="${MINIO_BUCKET_EXPORTS:-openaudio-exports}"

# MinIO alias for mc commands
MINIO_ALIAS="openaudio"

#######################
# HELPER FUNCTIONS
#######################

# Wait for MinIO to be healthy
wait_for_minio() {
    log_info "Waiting for MinIO to be ready..."

    local MAX_WAIT=120
    local INTERVAL=5
    local ELAPSED=0

    while [ $ELAPSED -lt $MAX_WAIT ]; do
        if curl -sf "${MINIO_ENDPOINT}/minio/health/live" > /dev/null 2>&1; then
            log_success "MinIO is ready"
            return 0
        fi

        sleep $INTERVAL
        ELAPSED=$((ELAPSED + INTERVAL))
        echo -n "."
    done

    echo ""
    log_error "MinIO failed to start within ${MAX_WAIT}s"
    return 1
}

# Check if mc (MinIO Client) is available
check_mc() {
    if command -v mc &> /dev/null; then
        return 0
    fi

    # Try Docker-based mc
    if docker ps --filter "name=minio" --format "{{.Names}}" | grep -q minio; then
        MC_CMD="docker compose exec -T minio mc"
        return 0
    fi

    log_error "MinIO Client (mc) not found"
    log_info "Install: https://min.io/docs/minio/linux/reference/minio-mc.html"
    return 1
}

# Configure mc alias
configure_mc() {
    log_info "Configuring MinIO client..."

    if command -v mc &> /dev/null; then
        MC_CMD="mc"
    else
        MC_CMD="docker compose exec -T minio mc"
    fi

    # Set alias
    $MC_CMD alias set "$MINIO_ALIAS" "$MINIO_ENDPOINT" "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" \
        > /dev/null 2>&1 || {
        log_error "Failed to configure MinIO client"
        return 1
    }

    log_success "MinIO client configured"
}

# Create bucket if it doesn't exist
create_bucket() {
    local BUCKET="$1"

    log_info "Creating bucket: $BUCKET"

    # Check if bucket exists
    if $MC_CMD ls "${MINIO_ALIAS}/${BUCKET}" > /dev/null 2>&1; then
        log_warn "Bucket $BUCKET already exists"
        return 0
    fi

    # Create bucket
    $MC_CMD mb "${MINIO_ALIAS}/${BUCKET}" > /dev/null 2>&1 || {
        log_error "Failed to create bucket $BUCKET"
        return 1
    }

    log_success "Created bucket: $BUCKET"
}

# Set bucket policy
set_bucket_policy() {
    local BUCKET="$1"
    local POLICY="$2"

    log_info "Setting policy for $BUCKET: $POLICY"

    $MC_CMD anonymous set "$POLICY" "${MINIO_ALIAS}/${BUCKET}" > /dev/null 2>&1 || {
        log_warn "Could not set policy for $BUCKET (may require authentication)"
        return 0
    }

    log_success "Policy set for $BUCKET"
}

# Create lifecycle policy for temporary files
create_lifecycle_policy() {
    local BUCKET="$1"
    local EXPIRY_DAYS="${2:-7}"

    log_info "Creating lifecycle policy for $BUCKET (expire after ${EXPIRY_DAYS} days)"

    # Create lifecycle configuration JSON
    local LIFECYCLE_CONFIG
    LIFECYCLE_CONFIG=$(cat <<EOF
{
    "Rules": [
        {
            "ID": "expire-temp-files",
            "Status": "Enabled",
            "Filter": {
                "Prefix": "temp/"
            },
            "Expiration": {
                "Days": ${EXPIRY_DAYS}
            }
        }
    ]
}
EOF
)

    # Apply lifecycle configuration
    echo "$LIFECYCLE_CONFIG" | $MC_CMD ilm import "${MINIO_ALIAS}/${BUCKET}" > /dev/null 2>&1 || {
        log_warn "Could not set lifecycle policy for $BUCKET"
        return 0
    }

    log_success "Lifecycle policy created for $BUCKET"
}

#######################
# MAIN
#######################

main() {
    echo ""
    echo "=========================================="
    echo "     OpenAudio MinIO Initialization      "
    echo "=========================================="
    echo ""

    log_info "MinIO endpoint: $MINIO_ENDPOINT"

    # Wait for MinIO
    wait_for_minio || exit 1

    # Check and configure mc
    check_mc || exit 1
    configure_mc || exit 1

    # Create buckets
    create_bucket "$BUCKET_UPLOADS"
    create_bucket "$BUCKET_OUTPUTS"
    create_bucket "$BUCKET_EXPORTS"

    # Set bucket policies
    # uploads: private (requires auth)
    # outputs: private (requires auth)
    # exports: download (public read for sharing)
    set_bucket_policy "$BUCKET_UPLOADS" "private"
    set_bucket_policy "$BUCKET_OUTPUTS" "private"
    set_bucket_policy "$BUCKET_EXPORTS" "download"

    # Create lifecycle policies for temporary files
    create_lifecycle_policy "$BUCKET_UPLOADS" 7
    create_lifecycle_policy "$BUCKET_OUTPUTS" 30

    # List buckets
    echo ""
    log_info "Listing buckets..."
    $MC_CMD ls "$MINIO_ALIAS" 2>/dev/null || echo "Could not list buckets"

    echo ""
    log_success "MinIO initialization complete"
    echo ""
    echo "Buckets created:"
    echo "  - $BUCKET_UPLOADS (private, 7-day temp expiry)"
    echo "  - $BUCKET_OUTPUTS (private, 30-day temp expiry)"
    echo "  - $BUCKET_EXPORTS (public download)"
    echo ""
    echo "MinIO Console: http://${MINIO_HOST}:9001"
    echo ""
}

# Run main
main "$@"
