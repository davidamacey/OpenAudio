#!/bin/bash

# OpenAudio Model Download Script
# Downloads all required ML models for audio analysis
#
# Default: Downloads via Docker containers (no host Python needed)
# Usage: ./scripts/download-models.sh [OPTIONS]
#
# Options:
#   (no flags)     Docker-only downloads (default)
#   --docker       Same as default (backward compat)
#   --docker-only  Same as default (backward compat)
#   --host         Also try host-Python downloads before Docker
#   --help         Show help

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

# Python executable - prefer .venv if available
if [ -f "$PROJECT_DIR/.venv/bin/python3" ]; then
    PYTHON="$PROJECT_DIR/.venv/bin/python3"
elif command -v python3 &> /dev/null; then
    PYTHON="python3"
else
    PYTHON=""
fi

#######################
# COMPOSE FILE DETECTION
#######################

# Determine which compose files to use for `docker compose run`.
# In standalone installs (no override), we need the prod file for image names.
get_compose_run_cmd() {
    if [ -f "docker-compose.prod.yml" ]; then
        echo "docker compose -f docker-compose.yml -f docker-compose.prod.yml"
    else
        echo "docker compose"
    fi
}

COMPOSE_RUN="$(get_compose_run_cmd)"

#######################
# HELPER FUNCTIONS
#######################

# Check if HuggingFace token is set
check_hf_token() {
    if [ -z "$HF_TOKEN" ]; then
        log_warn "HF_TOKEN not set in environment"
        log_info "Some models (like pyannote, SAM Audio) require a HuggingFace token"
        log_info "Get a token at: https://huggingface.co/settings/tokens"
        log_info "Accept license at: https://huggingface.co/pyannote/speaker-diarization-community-1"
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

#######################
# WGET-ONLY DOWNLOADS
# (No Python or Docker needed)
#######################

# Download YAMNet PyTorch weights (torch_audioset port - no TensorFlow needed)
download_yamnet() {
    log_header "Downloading YAMNet Model (PyTorch)"

    local YAMNET_DIR="$MODEL_DIR/torch/hub/checkpoints"
    local YAMNET_FILE="$YAMNET_DIR/yamnet.pth"

    if [ -f "$YAMNET_FILE" ]; then
        log_success "YAMNet PyTorch weights already downloaded"
        return 0
    fi

    mkdir -p "$YAMNET_DIR"
    log_step "Downloading YAMNet PyTorch weights from torch_audioset..."
    download_file \
        "https://github.com/w-hc/torch_audioset/releases/download/v0.1/yamnet.pth" \
        "$YAMNET_FILE" \
        "YAMNet PyTorch weights"

    if [ $? -ne 0 ]; then
        log_warn "Failed to download YAMNet weights"
        return 1
    fi

    log_success "YAMNet PyTorch model downloaded ($(du -h "$YAMNET_FILE" | cut -f1))"
}

# Download BEATs checkpoint
download_beats() {
    log_header "BEATs (Microsoft Audio Pre-Training)"

    local BEATS_DIR="$MODEL_DIR/beats"
    local BEATS_FINETUNED="$BEATS_DIR/BEATs_iter3_finetuned_on_AS2M_cpt1.pt"
    local BEATS_PRETRAINED="$BEATS_DIR/BEATs_iter3_plus_AS2M.pt"

    mkdir -p "$BEATS_DIR"

    if [ -f "$BEATS_FINETUNED" ]; then
        log_success "BEATs fine-tuned checkpoint already downloaded"
    elif [ -f "$BEATS_PRETRAINED" ]; then
        log_success "BEATs pre-trained checkpoint found (fine-tuned recommended)"
        log_info "For best results, download the fine-tuned checkpoint:"
        log_info "  Place BEATs_iter3_finetuned_on_AS2M_cpt1.pt in $BEATS_DIR/"
    else
        log_info "Downloading BEATs_iter3_plus_AS2M.pt (345MB) from HuggingFace..."

        download_file \
            "https://huggingface.co/datasets/Bencr/beats-checkpoints/resolve/main/BEATs_iter3_plus_AS2M.pt" \
            "$BEATS_PRETRAINED" \
            "BEATs checkpoint"

        if [ $? -ne 0 ]; then
            log_warn "HuggingFace download failed, trying OneDrive (requires manual access)..."
            log_info "OneDrive link: https://1drv.ms/u/s!AqeByhGUtINrgcpke6_lRSZEKD5j2Q?e=A3FpOf"
            log_info "Please download manually and place in: $BEATS_PRETRAINED"
            return 1
        fi

        log_success "BEATs model downloaded ($(du -h "$BEATS_PRETRAINED" | cut -f1))"
        log_info "For best classification, also place the fine-tuned checkpoint in $BEATS_DIR/"
    fi

    # Also download AudioSet class labels CSV (needed for BEATs label mapping)
    local AUDIOSET_CSV="$BEATS_DIR/audioset_class_map.csv"
    if [ ! -f "$AUDIOSET_CSV" ]; then
        download_file \
            "http://storage.googleapis.com/us_audioset/youtube_corpus/v1/csv/class_labels_indices.csv" \
            "$AUDIOSET_CSV" \
            "AudioSet class labels CSV"
    fi
}

#######################
# HOST-PYTHON DOWNLOADS
# (Only with --host flag)
#######################

download_pyannote_host() {
    log_header "Downloading Pyannote Models (Host Python)"

    if [ -z "$HF_TOKEN" ]; then
        log_warn "Skipping pyannote - HuggingFace token required"
        return 0
    fi

    if [ -z "$PYTHON" ]; then
        log_warn "No Python available - skipping host pyannote download"
        return 0
    fi

    log_step "Downloading pyannote/speaker-diarization-community-1 (with dependencies)..."
    HF_TOKEN="$HF_TOKEN" HF_HOME="$MODEL_DIR/huggingface" $PYTHON -c "
import os
hf_token = os.environ.get('HF_TOKEN', '')
try:
    from pyannote.audio import Pipeline
    print('Downloading pyannote/speaker-diarization-community-1 via Pipeline...')
    pipeline = Pipeline.from_pretrained(
        'pyannote/speaker-diarization-community-1',
        use_auth_token=hf_token,
    )
    print('Pipeline and all dependencies downloaded')
except ImportError:
    print('pyannote.audio not installed, falling back to huggingface_hub...')
    from huggingface_hub import snapshot_download
    snapshot_download(
        'pyannote/speaker-diarization-community-1',
        token=hf_token,
    )
except Exception as e:
    print(f'Warning: {e}')
    raise
" || {
        log_warn "Failed to download pyannote pipeline"
        return 1
    }

    log_step "Downloading pyannote/wespeaker-voxceleb-resnet34-LM (speaker embeddings)..."
    HF_TOKEN="$HF_TOKEN" HF_HOME="$MODEL_DIR/huggingface" $PYTHON -c "
import os
from huggingface_hub import snapshot_download
snapshot_download(
    'pyannote/wespeaker-voxceleb-resnet34-LM',
    token=os.environ.get('HF_TOKEN', ''),
)
print('WeSpeaker embedding model downloaded')
" || log_warn "Failed to download WeSpeaker model"

    log_success "Pyannote models downloaded"
}

download_sam_audio_host() {
    log_header "Downloading SAM Audio Models (Host Python)"

    if [ -z "$HF_TOKEN" ]; then
        log_warn "Skipping SAM Audio - HuggingFace token required"
        return 0
    fi

    if [ -z "$PYTHON" ]; then
        log_warn "No Python available - skipping host SAM Audio download"
        return 0
    fi

    log_step "Downloading facebook/sam-audio-base..."
    HF_TOKEN="$HF_TOKEN" HF_HOME="$MODEL_DIR/huggingface" $PYTHON -c "
import os
from huggingface_hub import snapshot_download
hf_token = os.environ.get('HF_TOKEN', '')

print('Downloading sam-audio-base...')
try:
    snapshot_download('facebook/sam-audio-base', token=hf_token)
    print('sam-audio-base downloaded')
except Exception as e:
    print(f'Warning: {e}')

print('Downloading sam-audio-small...')
try:
    snapshot_download('facebook/sam-audio-small', token=hf_token)
    print('sam-audio-small downloaded')
except Exception as e:
    print(f'Warning: {e}')
" || log_warn "Could not download SAM Audio models"

    log_success "SAM Audio models setup complete"
}

download_ast_host() {
    log_header "AST (Audio Spectrogram Transformer) - Host Python"

    if [ -z "$PYTHON" ]; then
        log_warn "Python not found - AST model will be downloaded on first use"
        return 0
    fi

    log_step "Pre-downloading AST model..."
    HF_HOME="$MODEL_DIR/huggingface" $PYTHON -c "
from transformers import ASTFeatureExtractor, ASTForAudioClassification
print('Pre-downloading AST model...')
ASTFeatureExtractor.from_pretrained('MIT/ast-finetuned-audioset-10-10-0.4593')
ASTForAudioClassification.from_pretrained('MIT/ast-finetuned-audioset-10-10-0.4593')
print('AST model cached.')
" || log_warn "Could not pre-download AST model"

    log_success "AST model setup complete"
}

download_emotion2vec_host() {
    log_header "Emotion2Vec+ (FunASR / ModelScope) - Host Python"

    if [ -z "$PYTHON" ]; then
        log_warn "Python not found - Emotion2Vec+ model will be downloaded on first use"
        return 0
    fi

    log_step "Pre-downloading Emotion2Vec+ model..."
    MODELSCOPE_CACHE="$MODEL_DIR/modelscope" $PYTHON -c "
from funasr import AutoModel
print('Pre-downloading Emotion2Vec+ model (iic/emotion2vec_plus_large)...')
model = AutoModel(model='iic/emotion2vec_plus_large')
print('Emotion2Vec+ model cached in MODELSCOPE_CACHE.')
" || log_warn "Could not pre-download Emotion2Vec+ model (funasr may not be installed)"

    log_success "Emotion2Vec+ model setup complete"
}

download_silero_vad_host() {
    log_header "Silero VAD v6 (ONNX) - Host Python"

    if [ -z "$PYTHON" ]; then
        log_warn "Python not found - Silero VAD model will be downloaded on first use"
        return 0
    fi

    log_step "Pre-downloading Silero VAD ONNX model..."
    TORCH_HOME="$MODEL_DIR/torch" $PYTHON -c "
from silero_vad import load_silero_vad
print('Pre-downloading Silero VAD ONNX model...')
model = load_silero_vad(onnx=True)
print('Silero VAD model cached in TORCH_HOME.')
" || log_warn "Could not pre-download Silero VAD (silero-vad may not be installed)"

    log_success "Silero VAD model setup complete"
}

#######################
# DOCKER-BASED DOWNLOADS
#######################

# Download models that require packages only available inside Docker containers.
# Uses `docker compose run --no-deps --rm` so dependent services (postgres, redis)
# don't need to be running.
download_via_docker() {
    log_header "Docker-Based Model Downloads"
    log_info "Downloading models via Docker containers (no host Python needed)..."

    if ! command -v docker &> /dev/null; then
        log_warn "Docker not available - skipping container-based downloads"
        log_info "These models will be downloaded on first container startup"
        return 0
    fi

    # Resolve MODEL_DIR to absolute path for Docker volume mounts
    local ABS_MODEL_DIR
    ABS_MODEL_DIR="$(cd "$MODEL_DIR" && pwd)"

    log_info "Using existing Docker images (run 'docker compose build' or pull from DockerHub first)"
    log_info "Compose command: $COMPOSE_RUN"

    # HF_TOKEN env flag for docker compose run
    local HF_ENV=""
    if [ -n "$HF_TOKEN" ]; then
        HF_ENV="-e HF_TOKEN=$HF_TOKEN"
    fi

    # --- Torch worker: PyAnnote, WeSpeaker, YAMNet, AST, Emotion2Vec ---
    log_step "Downloading via torch worker: PyAnnote, WeSpeaker, YAMNet, AST, Emotion2Vec..."
    # shellcheck disable=SC2086
    $COMPOSE_RUN run --no-deps --rm \
        -v "$ABS_MODEL_DIR/huggingface:/home/openaudio/.cache/huggingface" \
        -v "$ABS_MODEL_DIR/torch:/home/openaudio/.cache/torch" \
        -v "$ABS_MODEL_DIR/modelscope:/home/openaudio/.cache/modelscope" \
        $HF_ENV \
        --entrypoint python3 \
        celery-torch-worker -c "
import os, sys

# PyAnnote speaker diarization pipeline (gated - needs HF_TOKEN)
hf_token = os.environ.get('HF_TOKEN', '')
if hf_token:
    try:
        from pyannote.audio import Pipeline
        print('Downloading pyannote/speaker-diarization-community-1 via Pipeline...')
        pipeline = Pipeline.from_pretrained(
            'pyannote/speaker-diarization-community-1',
            use_auth_token=hf_token,
        )
        print('[OK] PyAnnote pipeline and all dependencies downloaded')
    except Exception as e:
        print(f'[WARN] PyAnnote pipeline download failed: {e}')
        # Fallback to snapshot_download
        try:
            from huggingface_hub import snapshot_download
            snapshot_download('pyannote/speaker-diarization-community-1', token=hf_token)
            print('[OK] PyAnnote pipeline downloaded via snapshot_download')
        except Exception as e2:
            print(f'[WARN] PyAnnote snapshot download also failed: {e2}')

    # WeSpeaker embedding model
    try:
        from huggingface_hub import snapshot_download
        print('Downloading pyannote/wespeaker-voxceleb-resnet34-LM...')
        snapshot_download('pyannote/wespeaker-voxceleb-resnet34-LM', token=hf_token)
        print('[OK] WeSpeaker embedding model downloaded')
    except Exception as e:
        print(f'[WARN] WeSpeaker download failed: {e}')
else:
    print('[SKIP] PyAnnote/WeSpeaker - HF_TOKEN not set (gated models)')

# YAMNet (PyTorch port via torch_audioset)
try:
    from app.ml.models.yamnet import ensure_weights
    print('Downloading YAMNet PyTorch weights...')
    path = ensure_weights()
    print(f'[OK] YAMNet weights cached at {path}')
except Exception as e:
    print(f'[WARN] YAMNet download failed: {e}')

# AST (Audio Spectrogram Transformer)
try:
    from transformers import ASTFeatureExtractor, ASTForAudioClassification
    print('Downloading AST model...')
    ASTFeatureExtractor.from_pretrained('MIT/ast-finetuned-audioset-10-10-0.4593')
    ASTForAudioClassification.from_pretrained('MIT/ast-finetuned-audioset-10-10-0.4593')
    print('[OK] AST model cached.')
except Exception as e:
    print(f'[WARN] AST download failed: {e}')

# Emotion2Vec+ (FunASR / ModelScope)
try:
    from funasr import AutoModel
    print('Downloading Emotion2Vec+ model (iic/emotion2vec_plus_large)...')
    model = AutoModel(model='iic/emotion2vec_plus_large')
    print('[OK] Emotion2Vec+ model cached.')
except Exception as e:
    print(f'[WARN] Emotion2Vec download failed: {e}')
" || log_warn "Torch worker downloads had errors (see above)"

    # --- SAM worker: SAM Audio models ---
    log_step "Downloading via SAM worker: SAM Audio base + small..."
    # shellcheck disable=SC2086
    $COMPOSE_RUN run --no-deps --rm \
        -v "$ABS_MODEL_DIR/huggingface:/home/openaudio/.cache/huggingface" \
        -v "$ABS_MODEL_DIR/torch:/home/openaudio/.cache/torch" \
        $HF_ENV \
        --entrypoint python3 \
        celery-sam-worker -c "
import os

hf_token = os.environ.get('HF_TOKEN', '')
if hf_token:
    try:
        from huggingface_hub import snapshot_download
        print('Downloading facebook/sam-audio-base...')
        snapshot_download('facebook/sam-audio-base', token=hf_token)
        print('[OK] sam-audio-base downloaded')
    except Exception as e:
        print(f'[WARN] sam-audio-base download failed: {e}')

    try:
        from huggingface_hub import snapshot_download
        print('Downloading facebook/sam-audio-small...')
        snapshot_download('facebook/sam-audio-small', token=hf_token)
        print('[OK] sam-audio-small downloaded')
    except Exception as e:
        print(f'[WARN] sam-audio-small download failed: {e}')
else:
    print('[SKIP] SAM Audio models - HF_TOKEN not set (gated models)')
" || log_warn "SAM worker downloads had errors (see above)"

    # --- Enhance worker: DeepFilterNet ---
    log_step "Downloading via enhance worker: DeepFilterNet..."
    # shellcheck disable=SC2086
    $COMPOSE_RUN run --no-deps --rm \
        -v "$ABS_MODEL_DIR/torch:/home/openaudio/.cache/torch" \
        -v "$ABS_MODEL_DIR/huggingface:/home/openaudio/.cache/huggingface" \
        --entrypoint python3 \
        celery-enhance-worker -c "
try:
    from df import init_df
    print('Downloading DeepFilterNet model...')
    model, df_state, _ = init_df()
    print('[OK] DeepFilterNet model cached.')
    del model, df_state
except Exception as e:
    print(f'[WARN] DeepFilterNet download failed: {e}')
" || log_warn "Enhance worker downloads had errors (see above)"

    # --- CPU worker: Silero VAD ---
    log_step "Downloading via CPU worker: Silero VAD..."
    # shellcheck disable=SC2086
    $COMPOSE_RUN run --no-deps --rm \
        -v "$ABS_MODEL_DIR/torch:/home/openaudio/.cache/torch" \
        --entrypoint python3 \
        celery-cpu-worker -c "
try:
    from silero_vad import load_silero_vad
    print('Downloading Silero VAD ONNX model...')
    model = load_silero_vad(onnx=True)
    print('[OK] Silero VAD model cached.')
except Exception as e:
    print(f'[WARN] Silero VAD download failed: {e}')
" || log_warn "CPU worker downloads had errors (see above)"

    log_success "Docker-based model downloads complete"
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

    # Parse arguments
    local USE_HOST=false
    for arg in "$@"; do
        case "$arg" in
            --host) USE_HOST=true ;;
            --docker|--docker-only) ;; # backward compat, Docker is already the default
            --help|-h)
                echo "Usage: $0 [OPTIONS]"
                echo ""
                echo "Options:"
                echo "  (no flags)     Docker-only downloads (default)"
                echo "  --docker       Same as default (backward compat)"
                echo "  --docker-only  Same as default (backward compat)"
                echo "  --host         Also try host-Python downloads before Docker"
                echo "  --help         Show this help message"
                echo ""
                echo "By default, downloads ALL models inside Docker containers."
                echo "No host Python or ML packages required."
                echo ""
                echo "Use --host to additionally attempt downloads using the host"
                echo "Python environment (useful if you have pyannote.audio, etc. installed)."
                return 0
                ;;
        esac
    done

    # Set global cache env vars so all download functions use the same paths
    # that container volume mounts expect
    export HF_HOME="$MODEL_DIR/huggingface"
    export TORCH_HOME="$MODEL_DIR/torch"
    export MODELSCOPE_CACHE="$MODEL_DIR/modelscope"

    # Create model directories (matching container volume mounts)
    mkdir -p "$MODEL_DIR"
    mkdir -p "$MODEL_DIR/huggingface"
    mkdir -p "$MODEL_DIR/torch"
    mkdir -p "$MODEL_DIR/beats"
    mkdir -p "$MODEL_DIR/modelscope"
    log_info "Model directory: $MODEL_DIR"

    # Check HuggingFace token
    check_hf_token

    # Always: wget-only downloads (YAMNet, BEATs) - no Python or Docker needed
    download_yamnet
    download_beats

    # Optional: host-Python downloads
    if [ "$USE_HOST" = true ]; then
        log_header "Host-Python Downloads"
        download_pyannote_host
        download_sam_audio_host
        download_ast_host
        download_emotion2vec_host
        download_silero_vad_host
    fi

    # Always: Docker-based downloads (ALL models via containers)
    download_via_docker

    # Summary
    log_header "Download Complete"

    echo "Downloaded models:"
    echo ""
    ls -la "$MODEL_DIR"
    echo ""

    log_success "All models downloaded to $MODEL_DIR"
    echo ""
}

# Run main
main "$@"
