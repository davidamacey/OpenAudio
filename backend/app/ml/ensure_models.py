"""
Automatic model download on worker/server startup.

Each Celery worker (and the FastAPI backend) calls ensure_models_for_queues()
on startup.  The function maps queue names to required ML models and downloads
any that are missing.  Models are cached in mounted volumes so subsequent
starts are instant.

Set SKIP_MODEL_PRELOAD=true to bypass all downloads.
"""

from __future__ import annotations

import gc
import logging
import os
import sys
import time

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Queue-to-model mapping
# ---------------------------------------------------------------------------
QUEUE_MODELS: dict[str, list[str]] = {
    "gpu": [
        "pyannote",
        "wespeaker",
        "demucs",
        "clap",
        "beats",
        "ast",
        "emotion2vec",
        "yamnet",
    ],
    "embedding": ["clap"],
    "cpu": ["silero_vad"],
    "sam": ["sam_audio_small", "sam_audio_base"],
    "enhance": ["deepfilter"],
}

# ---------------------------------------------------------------------------
# Per-model download helpers
# ---------------------------------------------------------------------------


def _ensure_pyannote() -> None:
    """Download pyannote speaker-diarization pipeline files (requires HF_TOKEN).

    Uses snapshot_download instead of Pipeline.from_pretrained to avoid
    loading the full pipeline into memory at startup (which can hang).
    The pipeline will be loaded on-demand when the first task runs.
    """
    token = os.environ.get("HF_TOKEN", "")
    if not token:
        logger.warning(
            "HF_TOKEN not set - skipping pyannote download. "
            "Model will fail at runtime if not already cached."
        )
        return

    from huggingface_hub import snapshot_download

    # Download the main pipeline repo (config + weights)
    logger.info("Downloading pyannote/speaker-diarization-community-1 ...")
    snapshot_download(
        "pyannote/speaker-diarization-community-1",
        token=token,
    )
    logger.info("pyannote pipeline files cached.")

    # Also download the segmentation sub-model referenced by the pipeline
    try:
        logger.info("Downloading pyannote/segmentation-3.0 ...")
        snapshot_download("pyannote/segmentation-3.0", token=token)
        logger.info("pyannote segmentation model cached.")
    except Exception:
        logger.warning("Could not download segmentation-3.0 (may not exist or need different token)")


def _ensure_wespeaker() -> None:
    """Download WeSpeaker embedding model (open-weight, no token needed)."""
    from huggingface_hub import snapshot_download

    logger.info("Downloading pyannote/wespeaker-voxceleb-resnet34-LM ...")
    snapshot_download("pyannote/wespeaker-voxceleb-resnet34-LM")
    logger.info("wespeaker model cached.")


def _ensure_clap() -> None:
    """Download CLAP model files via snapshot_download (lightweight)."""
    from huggingface_hub import snapshot_download

    logger.info("Downloading laion/larger_clap_music_and_speech ...")
    snapshot_download("laion/larger_clap_music_and_speech")
    logger.info("CLAP model cached.")


def _ensure_ast() -> None:
    """Download AST (Audio Spectrogram Transformer) model files (lightweight)."""
    from huggingface_hub import snapshot_download

    model_id = "MIT/ast-finetuned-audioset-10-10-0.4593"
    logger.info(f"Downloading {model_id} ...")
    snapshot_download(model_id)
    logger.info("AST model cached.")


def _ensure_beats() -> None:
    """Download BEATs checkpoint (direct URL)."""
    import urllib.request
    from pathlib import Path

    beats_dir = Path(os.path.expanduser("~/.cache/beats"))
    beats_dir.mkdir(parents=True, exist_ok=True)

    # Prefer fine-tuned checkpoint (has 527-class classifier head)
    finetuned_path = beats_dir / "BEATs_iter3_finetuned_on_AS2M_cpt1.pt"
    pretrained_path = beats_dir / "BEATs_iter3_plus_AS2M.pt"

    if finetuned_path.exists() or pretrained_path.exists():
        which = "fine-tuned" if finetuned_path.exists() else "pre-trained"
        logger.info(f"BEATs checkpoint already cached ({which}).")
        return

    # Download pre-trained as fallback (fine-tuned requires manual placement)
    url = "https://huggingface.co/datasets/Bencr/beats-checkpoints/resolve/main/BEATs_iter3_plus_AS2M.pt"
    logger.info(f"Downloading BEATs checkpoint from {url} ...")
    urllib.request.urlretrieve(url, str(pretrained_path))  # noqa: S310
    logger.info("BEATs checkpoint cached (pre-trained). For best results, place the fine-tuned checkpoint BEATs_iter3_finetuned_on_AS2M_cpt1.pt in models/beats/.")


def _ensure_emotion2vec() -> None:
    """Download Emotion2Vec+ model via FunASR / ModelScope."""
    from funasr import AutoModel

    logger.info("Downloading iic/emotion2vec_plus_large ...")
    model = AutoModel(model="iic/emotion2vec_plus_large")
    del model
    gc.collect()
    logger.info("emotion2vec model cached.")


def _ensure_demucs() -> None:
    """Download Demucs htdemucs model via torch hub."""
    from demucs.pretrained import get_model

    logger.info("Downloading htdemucs model ...")
    model = get_model("htdemucs")
    del model
    gc.collect()
    logger.info("Demucs model cached.")


def _ensure_yamnet() -> None:
    """Download YAMNet PyTorch weights (torch_audioset)."""
    from app.ml.models.yamnet import ensure_weights

    weights_path = ensure_weights()
    logger.info("YAMNet PyTorch weights cached at %s", weights_path)


def _ensure_silero_vad() -> None:
    """Download Silero VAD ONNX model."""
    from silero_vad import load_silero_vad

    logger.info("Downloading Silero VAD (ONNX) ...")
    model = load_silero_vad(onnx=True)
    del model
    gc.collect()
    logger.info("Silero VAD model cached.")


def _ensure_deepfilter() -> None:
    """Download DeepFilterNet model."""
    from df import init_df

    logger.info("Downloading DeepFilterNet model ...")
    model, df_state, _ = init_df()
    del model, df_state
    gc.collect()
    logger.info("DeepFilterNet model cached.")


def _ensure_sam_audio(model_size: str) -> None:
    """Download SAM Audio model (requires HF_TOKEN for gated repo)."""
    token = os.environ.get("HF_TOKEN", "")
    if not token:
        logger.warning(
            "HF_TOKEN not set - skipping SAM Audio download. "
            "Model will fail at runtime if not already cached."
        )
        return

    from huggingface_hub import snapshot_download

    repo_id = f"facebook/sam-audio-{model_size}"
    logger.info(f"Downloading {repo_id} ...")
    snapshot_download(repo_id, token=token)
    logger.info(f"SAM Audio {model_size} cached.")


def _ensure_sentence_transformers() -> None:
    """Download sentence-transformers all-MiniLM-L6-v2."""
    from sentence_transformers import SentenceTransformer

    logger.info("Downloading all-MiniLM-L6-v2 ...")
    model = SentenceTransformer("all-MiniLM-L6-v2")
    del model
    gc.collect()
    logger.info("sentence-transformers model cached.")


# ---------------------------------------------------------------------------
# Model name -> download function
# ---------------------------------------------------------------------------
_DOWNLOADERS: dict[str, callable] = {
    "pyannote": _ensure_pyannote,
    "wespeaker": _ensure_wespeaker,
    "clap": _ensure_clap,
    "ast": _ensure_ast,
    "beats": _ensure_beats,
    "emotion2vec": _ensure_emotion2vec,
    "demucs": _ensure_demucs,
    "yamnet": _ensure_yamnet,
    "silero_vad": _ensure_silero_vad,
    "deepfilter": _ensure_deepfilter,
    "sam_audio_small": lambda: _ensure_sam_audio("small"),
    "sam_audio_base": lambda: _ensure_sam_audio("base"),
    "sentence_transformers": _ensure_sentence_transformers,
}

# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def ensure_models_for_queues(queue_names: list[str]) -> None:
    """
    Download all models required by the given Celery queues.

    Idempotent: already-cached models are detected by the underlying
    libraries and skipped quickly.  Each model download is wrapped in
    try/except so a single failure never crashes the worker.

    Set ``SKIP_MODEL_PRELOAD=true`` to skip all downloads.
    """
    if os.environ.get("SKIP_MODEL_PRELOAD", "").lower() in ("1", "true", "yes"):
        logger.info("SKIP_MODEL_PRELOAD is set - skipping model pre-download.")
        return

    # Deduplicate while preserving order
    seen: set[str] = set()
    models: list[str] = []
    for queue in queue_names:
        for model in QUEUE_MODELS.get(queue, []):
            if model not in seen:
                seen.add(model)
                models.append(model)

    if not models:
        logger.info("No models to pre-download for queues: %s", queue_names)
        return

    banner = (
        "\n"
        "╔══════════════════════════════════════════════════════╗\n"
        "║          OpenAudio Model Pre-Download               ║\n"
        "╠══════════════════════════════════════════════════════╣\n"
        f"║  Queues : {', '.join(queue_names):<42} ║\n"
        f"║  Models : {', '.join(models):<42} ║\n"
        "╚══════════════════════════════════════════════════════╝"
    )
    logger.info(banner)

    total_start = time.time()
    ok_count = 0
    fail_count = 0

    for model_name in models:
        downloader = _DOWNLOADERS.get(model_name)
        if downloader is None:
            logger.warning("No downloader registered for model: %s", model_name)
            continue

        start = time.time()
        try:
            downloader()
            elapsed = time.time() - start
            logger.info("  [OK]   %-25s (%.1fs)", model_name, elapsed)
            ok_count += 1
        except Exception:
            elapsed = time.time() - start
            logger.exception(
                "  [FAIL] %-25s (%.1fs) - will retry at first use",
                model_name,
                elapsed,
            )
            fail_count += 1

    total_elapsed = time.time() - total_start
    logger.info(
        "Model pre-download complete: %d ok, %d failed (%.1fs total)",
        ok_count,
        fail_count,
        total_elapsed,
    )


def _parse_queues_from_argv() -> list[str]:
    """Extract queue names from Celery's ``-Q queue1,queue2`` CLI argument."""
    argv = sys.argv
    for i, arg in enumerate(argv):
        if arg == "-Q" and i + 1 < len(argv):
            return [q.strip() for q in argv[i + 1].split(",") if q.strip()]
        if arg.startswith("-Q="):
            return [q.strip() for q in arg[3:].split(",") if q.strip()]
        if arg.startswith("--queues="):
            return [q.strip() for q in arg[9:].split(",") if q.strip()]
        if arg == "--queues" and i + 1 < len(argv):
            return [q.strip() for q in argv[i + 1].split(",") if q.strip()]
    return []
