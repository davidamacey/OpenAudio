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

# Python executable - prefer .venv if available
if [ -f "$PROJECT_DIR/.venv/bin/python3" ]; then
    PYTHON="$PROJECT_DIR/.venv/bin/python3"
    log_info "Using venv Python: $PYTHON"
elif command -v python3 &> /dev/null; then
    PYTHON="python3"
else
    PYTHON=""
fi

#######################
# HELPER FUNCTIONS
#######################

# Check if HuggingFace token is set
check_hf_token() {
    if [ -z "$HF_TOKEN" ]; then
        log_warn "HF_TOKEN not set in environment"
        log_info "Some models (like pyannote) require a HuggingFace token"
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

# Download pyannote models (into HuggingFace cache so Pipeline.from_pretrained finds them)
download_pyannote() {
    log_header "Downloading Pyannote Models"

    if [ -z "$HF_TOKEN" ]; then
        log_warn "Skipping pyannote - HuggingFace token required"
        log_info "Set HF_TOKEN environment variable and re-run"
        return 0
    fi

    # Downloads go into $HF_HOME (set globally in main) so that container
    # volume mount ./models/huggingface matches /home/openaudio/.cache/huggingface
    log_step "Downloading pyannote/speaker-diarization-community-1 (with dependencies)..."

    if [ -n "$PYTHON" ]; then
        # Using Pipeline.from_pretrained is the preferred method — it downloads
        # the pipeline config AND all sub-models (segmentation, embedding, etc.)
        $PYTHON -c "
import os
os.environ['HF_TOKEN'] = '$HF_TOKEN'
os.environ['HF_HOME'] = '$MODEL_DIR/huggingface'

try:
    from pyannote.audio import Pipeline
    print('Downloading pyannote/speaker-diarization-community-1 via Pipeline...')
    pipeline = Pipeline.from_pretrained(
        'pyannote/speaker-diarization-community-1',
        use_auth_token='$HF_TOKEN',
    )
    print('Pipeline and all dependencies downloaded')
except ImportError:
    print('pyannote.audio not installed, falling back to huggingface_hub...')
    from huggingface_hub import snapshot_download
    snapshot_download(
        'pyannote/speaker-diarization-community-1',
        token='$HF_TOKEN',
    )
except Exception as e:
    print(f'Warning: {e}')
    raise
" || {
            log_warn "Failed to download pyannote pipeline"
            log_info "Install: pip install pyannote.audio (or huggingface_hub)"
            return 1
        }
    elif command -v huggingface-cli &> /dev/null; then
        huggingface-cli download pyannote/speaker-diarization-community-1 \
            --token "$HF_TOKEN" || {
            log_warn "Failed to download via huggingface-cli"
            return 1
        }
    else
        log_warn "No Python or huggingface-cli available - skipping pyannote download"
        log_info "Models will be downloaded on first use inside container"
        return 0
    fi

    log_step "Downloading pyannote/wespeaker-voxceleb-resnet34-LM (speaker embeddings)..."

    if [ -n "$PYTHON" ]; then
        $PYTHON -c "
from huggingface_hub import snapshot_download
import os
os.environ['HF_HOME'] = '$MODEL_DIR/huggingface'
snapshot_download(
    'pyannote/wespeaker-voxceleb-resnet34-LM',
    token='$HF_TOKEN',
)
print('WeSpeaker embedding model downloaded')
" || log_warn "Failed to download WeSpeaker model"
    elif command -v huggingface-cli &> /dev/null; then
        huggingface-cli download pyannote/wespeaker-voxceleb-resnet34-LM \
            --token "$HF_TOKEN" || {
            log_warn "Failed to download WeSpeaker model"
        }
    fi

    log_success "Pyannote models downloaded"
}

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

# Download Demucs models (into TORCH_HOME so container mount matches)
download_demucs() {
    log_header "Downloading Demucs Models"

    # Demucs uses PyTorch Hub internally, which stores models in TORCH_HOME.
    # Container maps ./models/torch → /home/openaudio/.cache/torch

    if [ -n "$PYTHON" ]; then
        log_step "Pre-downloading Demucs models..."
        $PYTHON -c "
try:
    import torch
    from demucs.pretrained import get_model
    import os
    os.environ['TORCH_HOME'] = '$MODEL_DIR/torch'

    print('Downloading htdemucs model...')
    model = get_model('htdemucs')
    print('Demucs models ready')
except ImportError:
    print('Demucs not installed - models will be downloaded on first use')
except Exception as e:
    print(f'Warning: {e}')
" || log_warn "Could not pre-download Demucs models"
    else
        log_warn "Python not found - Demucs models will be downloaded on first use"
    fi

    log_success "Demucs setup complete"
}

# Download CLAP model (HuggingFace transformers version used by the app)
download_clap() {
    log_header "Downloading CLAP Model"

    # The app uses HuggingFace transformers ClapModel/ClapProcessor, not the
    # legacy .pt checkpoint.  Pre-download into HF_HOME so the container finds
    # it without internet access.
    if [ -n "$PYTHON" ]; then
        log_step "Pre-downloading CLAP model (laion/larger_clap_music_and_speech)..."
        $PYTHON -c "
import os
os.environ['HF_HOME'] = '$MODEL_DIR/huggingface'
try:
    from transformers import ClapModel, ClapProcessor
    print('Downloading ClapProcessor...')
    ClapProcessor.from_pretrained('laion/larger_clap_music_and_speech')
    print('Downloading ClapModel...')
    ClapModel.from_pretrained('laion/larger_clap_music_and_speech')
    print('CLAP HuggingFace model cached.')
except ImportError:
    print('transformers not installed, falling back to huggingface_hub...')
    from huggingface_hub import snapshot_download
    snapshot_download('laion/larger_clap_music_and_speech')
except Exception as e:
    print(f'Warning: {e}')
" || log_warn "Could not pre-download CLAP HuggingFace model"
    else
        log_warn "Python not found - CLAP model will be downloaded on first use"
    fi

    # Also download legacy .pt checkpoint (referenced by CLAP_CHECKPOINT_PATH)
    local CLAP_DIR="$MODEL_DIR/clap"
    mkdir -p "$CLAP_DIR"
    local CLAP_FILE="$CLAP_DIR/music_speech_audioset_epoch_15_esc_89.98.pt"

    if [ ! -f "$CLAP_FILE" ]; then
        log_step "Downloading CLAP legacy checkpoint..."
        download_file \
            "https://huggingface.co/lukewys/laion_clap/resolve/main/music_speech_audioset_epoch_15_esc_89.98.pt" \
            "$CLAP_FILE" \
            "Downloading CLAP checkpoint (1.5GB)"
    fi

    log_success "CLAP model downloaded"
}

# Download SAM Audio models
download_sam_audio() {
    log_header "Downloading SAM Audio Models"

    local SAM_DIR="$MODEL_DIR/huggingface"
    mkdir -p "$SAM_DIR"

    if [ -z "$HF_TOKEN" ]; then
        log_warn "Skipping SAM Audio - HuggingFace token required"
        log_info "SAM Audio models are gated and require Meta approval"
        log_info "Request access at: https://huggingface.co/facebook/sam-audio-base"
        return 0
    fi

    log_step "Downloading facebook/sam-audio-base..."

    if command -v huggingface-cli &> /dev/null; then
        huggingface-cli download facebook/sam-audio-base \
            --token "$HF_TOKEN" || {
            log_warn "Failed to download sam-audio-base (may need Meta approval)"
        }

        log_step "Downloading facebook/sam-audio-small..."
        huggingface-cli download facebook/sam-audio-small \
            --token "$HF_TOKEN" || {
            log_warn "Failed to download sam-audio-small (may need Meta approval)"
        }
    elif [ -n "$PYTHON" ]; then
        log_info "Using Python to download SAM Audio models..."
        $PYTHON -c "
from huggingface_hub import snapshot_download
import os
os.environ['HF_TOKEN'] = '$HF_TOKEN'

print('Downloading sam-audio-base...')
try:
    snapshot_download('facebook/sam-audio-base', token='$HF_TOKEN')
    print('sam-audio-base downloaded')
except Exception as e:
    print(f'Warning: {e}')

print('Downloading sam-audio-small...')
try:
    snapshot_download('facebook/sam-audio-small', token='$HF_TOKEN')
    print('sam-audio-small downloaded')
except Exception as e:
    print(f'Warning: {e}')
" || log_warn "Could not download SAM Audio models"
    else
        log_warn "No download tool available - SAM Audio models will be downloaded on first use"
        return 0
    fi

    log_success "SAM Audio models setup complete"
}

# Download all embedding models
download_embeddings() {
    log_header "Downloading Embedding Models"

    if [ -n "$PYTHON" ]; then
        log_step "Pre-downloading sentence transformers..."
        $PYTHON -c "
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
# BEATS
#######################

download_beats() {
    log_header "BEATs (Microsoft Audio Pre-Training)"

    local BEATS_DIR="$MODEL_DIR/beats"
    local BEATS_FINETUNED="$BEATS_DIR/BEATs_iter3_finetuned_on_AS2M_cpt1.pt"
    local BEATS_PRETRAINED="$BEATS_DIR/BEATs_iter3_plus_AS2M.pt"

    if [ -f "$BEATS_FINETUNED" ]; then
        log_success "BEATs fine-tuned checkpoint already downloaded"
        return 0
    fi

    if [ -f "$BEATS_PRETRAINED" ]; then
        log_success "BEATs pre-trained checkpoint found (fine-tuned recommended)"
        log_info "For best results, download the fine-tuned checkpoint:"
        log_info "  Place BEATs_iter3_finetuned_on_AS2M_cpt1.pt in $BEATS_DIR/"
        return 0
    fi

    log_info "Downloading BEATs_iter3_plus_AS2M.pt (345MB) from HuggingFace..."
    mkdir -p "$BEATS_DIR"

    # Primary: HuggingFace dataset (fastest, most reliable)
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
}

#######################
# AST
#######################

download_ast() {
    log_header "AST (Audio Spectrogram Transformer)"

    if [ -n "$PYTHON" ]; then
        log_step "Pre-downloading AST model..."
        $PYTHON -c "
import os
os.environ['HF_HOME'] = '$MODEL_DIR/huggingface'
from transformers import ASTFeatureExtractor, ASTForAudioClassification
print('Pre-downloading AST model...')
ASTFeatureExtractor.from_pretrained('MIT/ast-finetuned-audioset-10-10-0.4593')
ASTForAudioClassification.from_pretrained('MIT/ast-finetuned-audioset-10-10-0.4593')
print('AST model cached.')
" || log_warn "Could not pre-download AST model"
    else
        log_warn "Python not found - AST model will be downloaded on first use"
    fi

    log_success "AST model setup complete"
}

#######################
# EMOTION2VEC
#######################

download_emotion2vec() {
    log_header "Emotion2Vec+ (FunASR / ModelScope)"

    if [ -n "$PYTHON" ]; then
        log_step "Pre-downloading Emotion2Vec+ model..."
        $PYTHON -c "
import os
os.environ['MODELSCOPE_CACHE'] = '$MODEL_DIR/modelscope'
from funasr import AutoModel
print('Pre-downloading Emotion2Vec+ model (iic/emotion2vec_plus_large)...')
model = AutoModel(model='iic/emotion2vec_plus_large')
print('Emotion2Vec+ model cached in MODELSCOPE_CACHE.')
" || log_warn "Could not pre-download Emotion2Vec+ model (funasr may not be installed)"
    else
        log_warn "Python not found - Emotion2Vec+ model will be downloaded on first use"
    fi

    log_success "Emotion2Vec+ model setup complete"
}

#######################
# SILERO VAD
#######################

download_silero_vad() {
    log_header "Silero VAD v6 (ONNX)"

    if [ -n "$PYTHON" ]; then
        log_step "Pre-downloading Silero VAD ONNX model..."
        $PYTHON -c "
import os
os.environ['TORCH_HOME'] = '$MODEL_DIR/torch'
from silero_vad import load_silero_vad
print('Pre-downloading Silero VAD ONNX model...')
model = load_silero_vad(onnx=True)
print('Silero VAD model cached in TORCH_HOME.')
" || log_warn "Could not pre-download Silero VAD (silero-vad may not be installed)"
    else
        log_warn "Python not found - Silero VAD model will be downloaded on first use"
    fi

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
    log_info "Downloading models that require container-specific packages..."

    if ! command -v docker &> /dev/null; then
        log_warn "Docker not available - skipping container-based downloads"
        log_info "These models will be downloaded on first container startup"
        return 0
    fi

    # Resolve MODEL_DIR to absolute path for Docker volume mounts
    local ABS_MODEL_DIR
    ABS_MODEL_DIR="$(cd "$MODEL_DIR" && pwd)"

    # Images must already be built. If not, the docker compose run commands
    # below will fail and print a helpful message.
    log_info "Using existing Docker images (run 'docker compose build' first if needed)"

    # --- Torch worker: YAMNet, AST, Emotion2Vec, Demucs, Sentence-Transformers ---
    log_step "Downloading via torch worker: YAMNet, AST, Emotion2Vec, Demucs, Sentence-Transformers..."
    docker compose run --no-deps --rm \
        -v "$ABS_MODEL_DIR/huggingface:/home/openaudio/.cache/huggingface" \
        -v "$ABS_MODEL_DIR/torch:/home/openaudio/.cache/torch" \
        -v "$ABS_MODEL_DIR/modelscope:/home/openaudio/.cache/modelscope" \
        -v "$ABS_MODEL_DIR/sentence-transformers:/home/openaudio/.cache/sentence-transformers" \
        --entrypoint python3 \
        celery-torch-worker -c "
import os, sys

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

# Demucs (source separation)
try:
    from demucs.pretrained import get_model
    print('Downloading Demucs htdemucs model...')
    model = get_model('htdemucs')
    print('[OK] Demucs model cached.')
except Exception as e:
    print(f'[WARN] Demucs download failed: {e}')

# Sentence-Transformers (speaker embeddings)
try:
    from sentence_transformers import SentenceTransformer
    print('Downloading all-MiniLM-L6-v2...')
    model = SentenceTransformer('all-MiniLM-L6-v2')
    print('[OK] Sentence-Transformers model cached.')
except Exception as e:
    print(f'[WARN] Sentence-Transformers download failed: {e}')
" || log_warn "Torch worker downloads had errors (see above)"

    # --- CPU worker: Silero VAD ---
    log_step "Downloading via CPU worker: Silero VAD..."
    docker compose run --no-deps --rm \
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
    local USE_DOCKER=false
    local SKIP_HOST=false
    for arg in "$@"; do
        case "$arg" in
            --docker) USE_DOCKER=true ;;
            --docker-only) USE_DOCKER=true; SKIP_HOST=true ;;
            --help|-h)
                echo "Usage: $0 [OPTIONS]"
                echo ""
                echo "Options:"
                echo "  --docker       After host downloads, also download remaining models"
                echo "                 inside Docker containers (requires built images)"
                echo "  --docker-only  Skip host downloads, only download via Docker containers"
                echo "  --help         Show this help message"
                echo ""
                echo "Without flags, downloads what it can using the host Python environment."
                echo "Models requiring ML packages (transformers, funasr, demucs, etc.)"
                echo "that aren't installed on the host will be skipped."
                echo ""
                echo "Use --docker to download ALL models by running downloads inside the"
                echo "Docker containers that have the required packages pre-installed."
                return 0
                ;;
        esac
    done

    # Set global cache env vars so all download functions use the same paths
    # that container volume mounts expect
    export HF_HOME="$MODEL_DIR/huggingface"
    export TORCH_HOME="$MODEL_DIR/torch"
    export SENTENCE_TRANSFORMERS_HOME="$MODEL_DIR/sentence-transformers"
    export MODELSCOPE_CACHE="$MODEL_DIR/modelscope"

    # Create model directories (matching container volume mounts)
    mkdir -p "$MODEL_DIR"
    mkdir -p "$MODEL_DIR/huggingface"
    mkdir -p "$MODEL_DIR/torch"
    mkdir -p "$MODEL_DIR/clap"
    mkdir -p "$MODEL_DIR/sentence-transformers"
    mkdir -p "$MODEL_DIR/beats"
    mkdir -p "$MODEL_DIR/modelscope"
    log_info "Model directory: $MODEL_DIR"

    # Check HuggingFace token
    check_hf_token

    if [ "$SKIP_HOST" = false ]; then
        # Download models using host Python (works for models with simple deps)
        download_pyannote
        download_yamnet
        download_demucs
        download_clap
        download_sam_audio
        download_embeddings
        download_beats
        download_ast
        download_emotion2vec
        download_silero_vad
    fi

    if [ "$USE_DOCKER" = true ]; then
        # Download remaining models using Docker containers
        download_via_docker
    fi

    # Summary
    log_header "Download Complete"

    echo "Downloaded models:"
    echo ""
    ls -la "$MODEL_DIR"
    echo ""

    log_success "All models downloaded to $MODEL_DIR"

    if [ "$USE_DOCKER" = false ]; then
        echo ""
        echo "Tip: If some models could not be downloaded (missing packages),"
        echo "run with --docker to download them inside Docker containers:"
        echo "  ./scripts/download-models.sh --docker"
        echo ""
        echo "Or download ONLY via Docker (skip host downloads):"
        echo "  ./scripts/download-models.sh --docker-only"
    fi
    echo ""
}

# Run main
main "$@"
