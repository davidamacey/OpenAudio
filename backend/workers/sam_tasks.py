"""
SAM Audio Tasks

Celery tasks for SAM Audio source separation.
Runs in a dedicated container with SAM Audio ecosystem.

Progress tracking approach based on AudioGhost (github.com/0x0funky/audioghost-ai).
"""

import gc
import logging
import os
import time

from celery import shared_task

from app.core.config import settings
from app.core.constants import TaskStatus
from workers.utils import update_task_status

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Warm-start: pre-load SAM Audio model onto GPU when the worker is ready.
# The model is cached in the global _model_cache dict inside sam_audio.py,
# so subsequent task calls hit the cache and skip the slow load.
# ---------------------------------------------------------------------------
def _warmup_sam_model():
    """Load the default SAM Audio model into GPU memory at startup."""
    if os.environ.get("SKIP_MODEL_PRELOAD", "").lower() in ("1", "true", "yes"):
        logger.info("SKIP_MODEL_PRELOAD is set - skipping SAM Audio warm-start.")
        return

    if not settings.HF_TOKEN:
        logger.warning(
            "HF_TOKEN not set! SAM Audio requires access approval at "
            "https://huggingface.co/facebook/sam-audio-base"
        )

    try:
        from app.ml.models.sam_audio import SAMAudioWrapper

        if not SAMAudioWrapper.is_available():
            logger.warning("SAM Audio model not found - skipping warm-start")
            return

        start = time.time()
        logger.info("Warm-starting SAM Audio base (lite mode) onto GPU...")
        sam = SAMAudioWrapper(model_size="base", use_lite=True)
        sam.load()
        elapsed = time.time() - start
        logger.info(f"SAM Audio warm-start complete ({elapsed:.1f}s) - ready for requests")
    except Exception as e:
        logger.warning(f"SAM Audio warm-start failed (will load on first request): {e}")


try:
    from celery.signals import worker_ready

    @worker_ready.connect
    def _on_sam_worker_ready(sender=None, **kwargs):
        """Pre-load SAM Audio model after worker is fully initialized."""
        _warmup_sam_model()

except Exception:
    # Fallback: try to warm up at module import time
    _warmup_sam_model()


@shared_task(bind=True, queue="sam")
def separate_with_sam(
    self,
    file_id: str,
    task_id: str,
    text_prompt: str = "",
    model_size: str = "base",
    use_lite: bool = True,
    use_float32: bool = False,
    chunk_duration: float = 25.0,
    start_time: float | None = None,
    end_time: float | None = None,
) -> dict:
    """
    Run SAM Audio source separation on an audio file.

    Args:
        file_id: Audio file UUID
        task_id: Task UUID
        text_prompt: Text description of sound to extract
        model_size: SAM Audio model size (base or small)
        use_lite: Use lite mode for lower VRAM usage
        use_float32: Use float32 for higher quality (more VRAM)
        chunk_duration: Chunk duration in seconds (5-60)

    Returns:
        Separation results
    """
    import soundfile as sf

    from app.db.models.audio_file import AudioFile
    from app.db.session import SessionManager
    from app.ml.models.sam_audio import SAMAudioWrapper, cleanup_gpu_memory
    from app.services.minio_service import minio_service

    proc_start = time.time()
    update_task_status(
        task_id, TaskStatus.PROCESSING, progress=0, message="Task received, preparing separation..."
    )

    try:
        with SessionManager() as db:
            # Get audio file
            audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
            if not audio_file:
                raise ValueError(f"Audio file {file_id} not found")

            update_task_status(
                task_id, TaskStatus.PROCESSING, progress=5, message="Pulling audio from storage..."
            )

            # Download file
            temp_path = os.path.join(settings.UPLOAD_DIR, f"sam_{file_id}.tmp")
            output_dir = os.path.join(settings.OUTPUT_DIR, str(task_id))
            os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
            os.makedirs(output_dir, exist_ok=True)

            minio_service.download_file(
                settings.MINIO_BUCKET_AUDIO,
                os.path.basename(audio_file.storage_path),
                temp_path,
            )

            update_task_status(
                task_id,
                TaskStatus.PROCESSING,
                progress=10,
                message="Loading SAM Audio model into GPU...",
            )

            # Load audio
            audio, sr = sf.read(temp_path)
            full_duration = len(audio) / sr
            logger.info(f"Audio duration: {full_duration:.2f}s, sample rate: {sr}")

            # Extract region if start_time/end_time provided
            region_start = None
            region_end = None
            if start_time is not None and end_time is not None:
                region_start = max(0.0, start_time)
                region_end = min(full_duration, end_time)
                start_sample = int(region_start * sr)
                end_sample = int(region_end * sr)
                audio = audio[start_sample:end_sample]
                logger.info(f"Extracted region {region_start:.2f}s - {region_end:.2f}s")

            audio_duration = len(audio) / sr

            # Clean up before loading model
            cleanup_gpu_memory()

            # Initialize and load model
            sam = SAMAudioWrapper(
                model_size=model_size,
                use_lite=use_lite,
                use_float32=use_float32,
            )
            # Clamp chunk duration to 5-60s range
            sam.chunk_duration = int(max(5, min(60, chunk_duration)))
            sam.load()

            update_task_status(
                task_id,
                TaskStatus.PROCESSING,
                progress=25,
                message="Audio loaded, preparing for separation...",
            )

            update_task_status(
                task_id,
                TaskStatus.PROCESSING,
                progress=30,
                message="Feeding audio into SAM Audio model...",
            )

            # Progress callback that updates the database task
            def on_progress(progress_pct: int, message: str):
                # Reformat chunk messages for better UX
                if "chunk" in message.lower():
                    message = message.replace("Processing chunk", "Separating audio: chunk")
                update_task_status(
                    task_id, TaskStatus.PROCESSING, progress=progress_pct, message=message
                )

            # Run separation with progress tracking
            logger.info(f"Running SAM Audio ({model_size}, lite={use_lite}) on {file_id}")
            extracted, residual, output_sr = sam.separate(
                audio,
                text_prompt,
                sr,
                progress_callback=on_progress,
            )

            update_task_status(
                task_id,
                TaskStatus.PROCESSING,
                progress=80,
                message="Separation complete, generating audio files...",
            )

            # Save outputs
            extracted_path = os.path.join(output_dir, "extracted.wav")
            residual_path = os.path.join(output_dir, "residual.wav")
            sf.write(extracted_path, extracted, output_sr)
            sf.write(residual_path, residual, output_sr)

            update_task_status(
                task_id,
                TaskStatus.PROCESSING,
                progress=90,
                message="Saving separated audio to storage...",
            )

            # Upload outputs to MinIO
            uploaded_paths = {}
            for stem_name, path in [("extracted", extracted_path), ("residual", residual_path)]:
                minio_path = f"{task_id}/{stem_name}.wav"
                minio_service.upload_file(
                    path,
                    settings.MINIO_BUCKET_EXPORTS,
                    minio_path,
                )
                uploaded_paths[stem_name] = minio_path

            # Cleanup temp files
            if os.path.exists(temp_path):
                os.remove(temp_path)
            for path in [extracted_path, residual_path]:
                if os.path.exists(path):
                    os.remove(path)

            # Cleanup GPU
            gc.collect()
            cleanup_gpu_memory()

            processing_time = time.time() - proc_start
            logger.info(
                f"SAM Audio separation complete: {audio_duration:.1f}s audio in {processing_time:.1f}s"
            )

            result = {
                "file_id": str(file_id),
                "model": f"sam_audio_{model_size}",
                "stems": list(uploaded_paths.keys()),
                "output_paths": uploaded_paths,
                "audio_duration": round(audio_duration, 2),
                "processing_time": round(processing_time, 2),
                "region_start": region_start,
                "region_end": region_end,
            }

            update_task_status(
                task_id,
                TaskStatus.COMPLETED,
                progress=100,
                result=result,
                message="Done! Extracted and residual audio ready",
            )
            return result

    except Exception as e:
        logger.error(f"SAM Audio separation failed: {e}")
        gc.collect()
        cleanup_gpu_memory()
        update_task_status(task_id, TaskStatus.FAILED, error=str(e))
        raise
