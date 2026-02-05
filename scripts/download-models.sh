#!/bin/bash

# OpenAudio Model Download Script
# Downloads all required ML models for audio analysis
# Usage: ./scripts/download-models.sh

set -e

# Get script directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

# Source common functions
# shellcheck source=common.sh
if [ -f "$SCRIPT_DIR/common.sh" ]; then
    source "$SCRIPT_DIR/common.sh"
else
    # Inline definitions if common.sh not available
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
cd "$PROJECT_DIR"

# Load environment
if [ -f ".env" ]; then
    set -a
    # shellcheck source=../.env
    source ./.env
    set +a
fi

# Model cache directory
MODEL_DIR="${MODEL_CACHE_DIR:-./models}"

#######################
# HELPER FUNCTIONS
#######################

# Check if HuggingFace token is set
check_hf_token() {
    if [ -z "$HF_TOKEN" ]; then
        log_warn "HF_TOKEN not set in environment"
        log_info "Some models (like pyannote) require a HuggingFace token"
        log_info "Get a token at: https://huggingface.co/settings/tokens"
        log_info "Accept license at: https://huggingface.co/pyannote/speaker-diarization-3.1"
        echo ""
        echo -n "Enter HuggingFace token (or press Enter to skip): "
        read -r HF_TOKEN
        export HF_TOKEN
    fi
}

# Download file with progress
download_file() {
    local URL="$1"
    local DEST="$2"
    local DESC="${3:-Downloading}"

    log_info "$DESC..."

    if command -v wget &> /dev/null; then
        wget -q --show-progress -O "$DEST" "$URL"
    elif command -v curl &> /dev/null; then
        curl -L --progress-bar -o "$DEST" "$URL"
    else
        log_error "Neither wget nor curl found"
        return 1
    fi
}

# Verify file checksum
verify_checksum() {
    local FILE="$1"
    local EXPECTED="$2"

    if [ -z "$EXPECTED" ]; then
        return 0
    fi

    log_info "Verifying checksum..."

    if command -v sha256sum &> /dev/null; then
        ACTUAL=$(sha256sum "$FILE" | cut -d' ' -f1)
    elif command -v shasum &> /dev/null; then
        ACTUAL=$(shasum -a 256 "$FILE" | cut -d' ' -f1)
    else
        log_warn "Cannot verify checksum - no sha256sum/shasum found"
        return 0
    fi

    if [ "$ACTUAL" = "$EXPECTED" ]; then
        log_success "Checksum verified"
        return 0
    else
        log_error "Checksum mismatch!"
        log_error "Expected: $EXPECTED"
        log_error "Actual: $ACTUAL"
        return 1
    fi
}

#######################
# MODEL DOWNLOADS
#######################

# Download pyannote models
download_pyannote() {
    log_header "Downloading Pyannote Models"

    local PYANNOTE_DIR="$MODEL_DIR/pyannote"
    mkdir -p "$PYANNOTE_DIR"

    if [ -z "$HF_TOKEN" ]; then
        log_warn "Skipping pyannote - HuggingFace token required"
        log_info "Set HF_TOKEN environment variable and re-run"
        return 0
    fi

    log_step "Downloading pyannote/speaker-diarization-3.1..."

    # Use huggingface-cli if available
    if command -v huggingface-cli &> /dev/null; then
        huggingface-cli download pyannote/speaker-diarization-3.1 \
            --token "$HF_TOKEN" \
            --local-dir "$PYANNOTE_DIR/speaker-diarization-3.1" \
            --local-dir-use-symlinks False || {
            log_warn "Failed to download via huggingface-cli"
            return 1
        }
    else
        log_info "Using Python to download pyannote models..."
        python3 -c "
from huggingface_hub import snapshot_download
import os
os.environ['HF_TOKEN'] = '$HF_TOKEN'
snapshot_download(
    'pyannote/speaker-diarization-3.1',
    local_dir='$PYANNOTE_DIR/speaker-diarization-3.1',
    token='$HF_TOKEN'
)
" || {
            log_warn "Failed to download pyannote models"
            log_info "Install: pip install huggingface_hub"
            return 1
        }
    fi

    log_success "Pyannote models downloaded"
}

# Download YAMNet model
download_yamnet() {
    log_header "Downloading YAMNet Model"

    local YAMNET_DIR="$MODEL_DIR/yamnet"
    mkdir -p "$YAMNET_DIR"

    local YAMNET_URL="https://tfhub.dev/google/yamnet/1?tf-hub-format=compressed"
    local YAMNET_FILE="$YAMNET_DIR/yamnet_1.tar.gz"

    if [ -f "$YAMNET_DIR/saved_model.pb" ]; then
        log_info "YAMNet already downloaded"
        return 0
    fi

    log_step "Downloading YAMNet from TensorFlow Hub..."
    download_file "$YAMNET_URL" "$YAMNET_FILE" "Downloading YAMNet"

    log_step "Extracting YAMNet..."
    tar -xzf "$YAMNET_FILE" -C "$YAMNET_DIR"
    rm -f "$YAMNET_FILE"

    log_success "YAMNet model downloaded"
}

# Download Demucs models
download_demucs() {
    log_header "Downloading Demucs Models"

    local DEMUCS_DIR="$MODEL_DIR/demucs"
    mkdir -p "$DEMUCS_DIR"

    # Demucs models are downloaded automatically on first use
    # but we can pre-download them using the demucs package

    if command -v python3 &> /dev/null; then
        log_step "Pre-downloading Demucs models..."
        python3 -c "
try:
    import torch
    from demucs.pretrained import get_model
    import os
    os.environ['TORCH_HOME'] = '$DEMUCS_DIR'

    print('Downloading htdemucs model...')
    model = get_model('htdemucs')
    print('Demucs models ready')
except ImportError:
    print('Demucs not installed - models will be downloaded on first use')
except Exception as e:
    print(f'Warning: {e}')
" || log_warn "Could not pre-download Demucs models"
    else
        log_warn "Python3 not found - Demucs models will be downloaded on first use"
    fi

    log_success "Demucs setup complete"
}

# Download CLAP model
download_clap() {
    log_header "Downloading CLAP Model"

    local CLAP_DIR="$MODEL_DIR/clap"
    mkdir -p "$CLAP_DIR"

    # CLAP model URLs
    local CLAP_CHECKPOINT="https://huggingface.co/lukewys/laion_clap/resolve/main/music_speech_audioset_epoch_15_esc_89.98.pt"
    local CLAP_FILE="$CLAP_DIR/music_speech_audioset_epoch_15_esc_89.98.pt"

    if [ -f "$CLAP_FILE" ]; then
        log_info "CLAP model already downloaded"
        return 0
    fi

    log_step "Downloading CLAP checkpoint..."
    download_file "$CLAP_CHECKPOINT" "$CLAP_FILE" "Downloading CLAP (1.5GB)"

    # Checksum for CLAP model (optional verification)
    # verify_checksum "$CLAP_FILE" "expected_sha256_here"

    log_success "CLAP model downloaded"
}

# Download all embedding models
download_embeddings() {
    log_header "Downloading Embedding Models"

    if command -v python3 &> /dev/null; then
        log_step "Pre-downloading sentence transformers..."
        python3 -c "
try:
    from sentence_transformers import SentenceTransformer
    import os
    os.environ['SENTENCE_TRANSFORMERS_HOME'] = '$MODEL_DIR/sentence-transformers'

    print('Downloading all-MiniLM-L6-v2...')
    model = SentenceTransformer('all-MiniLM-L6-v2')
    print('Embedding models ready')
except ImportError:
    print('sentence-transformers not installed - will be downloaded on first use')
except Exception as e:
    print(f'Warning: {e}')
" || log_warn "Could not pre-download embedding models"
    else
        log_warn "Python3 not found - embedding models will be downloaded on first use"
    fi

    log_success "Embedding models setup complete"
}

#######################
# MAIN
#######################

main() {
    echo ""
    echo -e "${BOLD}========================================${NC}"
    echo -e "${BOLD}     OpenAudio Model Download          ${NC}"
    echo -e "${BOLD}========================================${NC}"
    echo ""

    # Create model directory
    mkdir -p "$MODEL_DIR"
    log_info "Model directory: $MODEL_DIR"

    # Check HuggingFace token
    check_hf_token

    # Download models
    download_pyannote
    download_yamnet
    download_demucs
    download_clap
    download_embeddings

    # Summary
    log_header "Download Complete"

    echo "Downloaded models:"
    echo ""
    ls -la "$MODEL_DIR"
    echo ""

    log_success "All models downloaded to $MODEL_DIR"
    echo ""
    echo "Note: Some models may be downloaded automatically on first use"
    echo "if they were not pre-downloaded here."
    echo ""
}

# Run main
main "$@"
