"""
SAM Audio Tasks

Celery tasks for SAM Audio source separation.
Runs in a dedicated container with SAM Audio + CLAP fork ecosystem.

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


# Worker startup check
def check_sam_availability():
    """Log SAM Audio model availability on startup."""
    if not settings.HF_TOKEN:
        logger.warning(
            "HF_TOKEN not set! SAM Audio requires access approval at "
            "https://huggingface.co/facebook/sam-audio-base"
        )
    try:
        from app.ml.models.sam_audio import SAMAudioWrapper

        if SAMAudioWrapper.is_available():
            logger.info("SAM Audio model is available")
        else:
            logger.warning("SAM Audio model not found - separation tasks will fail")
    except Exception as e:
        logger.warning(f"Could not check SAM Audio availability: {e}")


check_sam_availability()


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

    start_time = time.time()
    update_task_status(task_id, TaskStatus.PROCESSING, progress=0, message="Initializing...")

    try:
        with SessionManager() as db:
            # Get audio file
            audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
            if not audio_file:
                raise ValueError(f"Audio file {file_id} not found")

            update_task_status(task_id, TaskStatus.PROCESSING, progress=5, message="Downloading audio...")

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
                task_id, TaskStatus.PROCESSING, progress=10,
                message=f"Loading SAM Audio {model_size} (lite mode)...",
            )

            # Load audio
            audio, sr = sf.read(temp_path)
            audio_duration = len(audio) / sr
            logger.info(f"Audio duration: {audio_duration:.2f}s, sample rate: {sr}")

            # Clean up before loading model
            cleanup_gpu_memory()

            # Initialize and load model
            sam = SAMAudioWrapper(
                model_size=model_size,
                use_lite=use_lite,
                use_float32=use_float32,
            )
            # Clamp chunk duration to 5-60s range
            sam.chunk_duration = max(5.0, min(60.0, chunk_duration))
            sam.load()

            update_task_status(
                task_id, TaskStatus.PROCESSING, progress=30,
                message="Running separation...",
            )

            # Progress callback that updates the database task
            def on_progress(progress_pct: int, message: str):
                update_task_status(task_id, TaskStatus.PROCESSING, progress=progress_pct, message=message)

            # Run separation with progress tracking
            logger.info(f"Running SAM Audio ({model_size}, lite={use_lite}) on {file_id}")
            extracted, residual = sam.separate(
                audio, text_prompt, sr,
                progress_callback=on_progress,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=80, message="Saving results...")

            # Save outputs
            extracted_path = os.path.join(output_dir, "extracted.wav")
            residual_path = os.path.join(output_dir, "residual.wav")
            sf.write(extracted_path, extracted, sr)
            sf.write(residual_path, residual, sr)

            sam.unload()

            update_task_status(task_id, TaskStatus.PROCESSING, progress=90, message="Uploading results...")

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

            processing_time = time.time() - start_time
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
            }

            update_task_status(
                task_id, TaskStatus.COMPLETED, progress=100,
                result=result, message="Complete!",
            )
            return result

    except Exception as e:
        logger.error(f"SAM Audio separation failed: {e}")
        gc.collect()
        cleanup_gpu_memory()
        update_task_status(task_id, TaskStatus.FAILED, error=str(e))
        raise
