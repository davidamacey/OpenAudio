"""
Export Tasks

Celery tasks for audio export operations.
"""

import logging
import os
import zipfile
from datetime import datetime

import numpy as np
import soundfile as sf
from celery import shared_task

from app.core.config import settings
from app.core.constants import TaskStatus

logger = logging.getLogger(__name__)


def update_task_status(
    task_id: str,
    status: str,
    progress: float = 0,
    result: dict | None = None,
    error: str | None = None,
):
    """Update task status in database."""
    from app.db.models.task import Task
    from app.db.session import SessionManager

    with SessionManager() as db:
        task = db.query(Task).filter(Task.id == task_id).first()
        if task:
            task.status = status
            task.progress = progress
            if result:
                task.result = result
            if error:
                task.error = error
            if status == TaskStatus.PROCESSING and not task.started_at:
                task.started_at = datetime.utcnow()
            if status in [TaskStatus.COMPLETED, TaskStatus.FAILED]:
                task.completed_at = datetime.utcnow()
            db.commit()


@shared_task(bind=True, queue="export")
def export_region(
    self,
    file_id: str,
    task_id: str,
    start_time: float,
    end_time: float,
    format: str = "wav",
    sample_rate: int = 44100,
    bit_depth: int = 16,
) -> dict:
    """
    Export a specific time region from an audio file.

    Args:
        file_id: Audio file UUID
        task_id: Task UUID
        start_time: Start time in seconds
        end_time: End time in seconds
        format: Output format
        sample_rate: Output sample rate
        bit_depth: Output bit depth

    Returns:
        Export results with output path
    """
    from app.db.models.audio_file import AudioFile
    from app.db.session import SessionManager
    from app.services.export_service import export_service
    from app.services.minio_service import minio_service

    update_task_status(task_id, TaskStatus.PROCESSING, progress=0)

    try:
        with SessionManager() as db:
            # Get audio file
            audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
            if not audio_file:
                raise ValueError(f"Audio file {file_id} not found")

            # Download file
            temp_path = os.path.join(settings.UPLOAD_DIR, f"export_{file_id}.tmp")
            output_filename = f"region_{start_time:.1f}-{end_time:.1f}.{format}"
            output_path = os.path.join(settings.OUTPUT_DIR, f"{task_id}_{output_filename}")
            os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
            os.makedirs(settings.OUTPUT_DIR, exist_ok=True)

            minio_service.download_file(
                settings.MINIO_BUCKET_AUDIO,
                os.path.basename(audio_file.storage_path),
                temp_path,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=30)

            # Extract region
            export_service.extract_region(
                temp_path,
                output_path,
                start_time,
                end_time,
                sample_rate,
                bit_depth,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=70)

            # Upload to MinIO
            minio_path = f"{task_id}/{output_filename}"
            minio_service.upload_file(
                output_path,
                settings.MINIO_BUCKET_EXPORTS,
                minio_path,
            )

            # Cleanup
            if os.path.exists(temp_path):
                os.remove(temp_path)
            if os.path.exists(output_path):
                os.remove(output_path)

            result = {
                "file_id": str(file_id),
                "output_path": minio_path,
                "filename": output_filename,
                "start_time": start_time,
                "end_time": end_time,
                "duration": end_time - start_time,
            }

            update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result)
            return result

    except Exception as e:
        logger.error(f"Region export failed: {e}")
        update_task_status(task_id, TaskStatus.FAILED, error=str(e))
        raise


@shared_task(bind=True, queue="export")
def export_speaker(
    self,
    speaker_id: str,
    task_id: str,
    format: str = "wav",
    sample_rate: int = 44100,
    merge_segments: bool = True,
) -> dict:
    """
    Export all segments for a specific speaker.

    Args:
        speaker_id: Speaker UUID
        task_id: Task UUID
        format: Output format
        sample_rate: Output sample rate
        merge_segments: Merge all segments into one file

    Returns:
        Export results
    """
    from app.db.models.audio_file import AudioFile
    from app.db.models.speaker import Speaker
    from app.db.models.speaker_segment import SpeakerSegment
    from app.db.session import SessionManager
    from app.services.export_service import export_service
    from app.services.minio_service import minio_service

    update_task_status(task_id, TaskStatus.PROCESSING, progress=0)

    try:
        with SessionManager() as db:
            # Get speaker
            speaker = db.query(Speaker).filter(Speaker.id == speaker_id).first()
            if not speaker:
                raise ValueError(f"Speaker {speaker_id} not found")

            # Get segments
            segments = (
                db.query(SpeakerSegment)
                .filter(SpeakerSegment.speaker_id == speaker_id)
                .order_by(SpeakerSegment.start_time)
                .all()
            )

            if not segments:
                raise ValueError(f"No segments found for speaker {speaker_id}")

            # Get audio file
            audio_file = db.query(AudioFile).filter(AudioFile.id == speaker.file_id).first()

            if not audio_file:
                raise ValueError("Audio file not found")

            # Download file
            temp_path = os.path.join(settings.UPLOAD_DIR, f"speaker_{speaker_id}.tmp")
            os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
            os.makedirs(settings.OUTPUT_DIR, exist_ok=True)

            minio_service.download_file(
                settings.MINIO_BUCKET_AUDIO,
                os.path.basename(audio_file.storage_path),
                temp_path,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=30)

            output_paths = []

            if merge_segments:
                # Merge all segments
                segment_times = [(s.start_time, s.end_time) for s in segments]
                output_filename = f"{speaker.name.replace(' ', '_')}_merged.{format}"
                output_path = os.path.join(settings.OUTPUT_DIR, f"{task_id}_{output_filename}")

                export_service.merge_segments(
                    temp_path,
                    segment_times,
                    output_path,
                    sample_rate,
                )
                output_paths.append((output_filename, output_path))
            else:
                # Export each segment separately
                for i, seg in enumerate(segments):
                    output_filename = f"{speaker.name.replace(' ', '_')}_seg{i + 1}.{format}"
                    output_path = os.path.join(settings.OUTPUT_DIR, f"{task_id}_{output_filename}")

                    export_service.extract_region(
                        temp_path,
                        output_path,
                        seg.start_time,
                        seg.end_time,
                        sample_rate,
                    )
                    output_paths.append((output_filename, output_path))

            update_task_status(task_id, TaskStatus.PROCESSING, progress=70)

            # Upload to MinIO
            uploaded = []
            for filename, path in output_paths:
                minio_path = f"{task_id}/{filename}"
                minio_service.upload_file(
                    path,
                    settings.MINIO_BUCKET_EXPORTS,
                    minio_path,
                )
                uploaded.append(minio_path)

            # Cleanup
            if os.path.exists(temp_path):
                os.remove(temp_path)
            for _, path in output_paths:
                if os.path.exists(path):
                    os.remove(path)

            result = {
                "speaker_id": str(speaker_id),
                "speaker_name": speaker.name,
                "output_path": uploaded[0] if len(uploaded) == 1 else f"{task_id}/",
                "filename": output_paths[0][0]
                if len(output_paths) == 1
                else f"{speaker.name}_segments.zip",
                "segment_count": len(segments),
                "file_count": len(uploaded),
            }

            update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result)
            return result

    except Exception as e:
        logger.error(f"Speaker export failed: {e}")
        update_task_status(task_id, TaskStatus.FAILED, error=str(e))
        raise


@shared_task(bind=True, queue="export")
def export_event(
    self,
    event_id: str,
    task_id: str,
    format: str = "wav",
    sample_rate: int = 44100,
    padding: float = 0.5,
) -> dict:
    """
    Export audio for a specific sound event.

    Args:
        event_id: Event UUID
        task_id: Task UUID
        format: Output format
        sample_rate: Output sample rate
        padding: Padding around event in seconds

    Returns:
        Export results
    """
    from app.db.models.audio_file import AudioFile
    from app.db.models.sound_event import SoundEvent
    from app.db.session import SessionManager
    from app.services.export_service import export_service
    from app.services.minio_service import minio_service

    update_task_status(task_id, TaskStatus.PROCESSING, progress=0)

    try:
        with SessionManager() as db:
            # Get event
            event = db.query(SoundEvent).filter(SoundEvent.id == event_id).first()
            if not event:
                raise ValueError(f"Event {event_id} not found")

            # Get audio file
            audio_file = db.query(AudioFile).filter(AudioFile.id == event.file_id).first()

            if not audio_file:
                raise ValueError("Audio file not found")

            # Download file
            temp_path = os.path.join(settings.UPLOAD_DIR, f"event_{event_id}.tmp")
            os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
            os.makedirs(settings.OUTPUT_DIR, exist_ok=True)

            minio_service.download_file(
                settings.MINIO_BUCKET_AUDIO,
                os.path.basename(audio_file.storage_path),
                temp_path,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=30)

            # Calculate padded region
            start_time = max(0, event.start_time - padding)
            end_time = event.end_time + padding
            if audio_file.duration:
                end_time = min(end_time, audio_file.duration)

            # Export
            output_filename = f"{event.label.replace(' ', '_')}_{event.start_time:.1f}.{format}"
            output_path = os.path.join(settings.OUTPUT_DIR, f"{task_id}_{output_filename}")

            export_service.extract_region(
                temp_path,
                output_path,
                start_time,
                end_time,
                sample_rate,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=70)

            # Upload to MinIO
            minio_path = f"{task_id}/{output_filename}"
            minio_service.upload_file(
                output_path,
                settings.MINIO_BUCKET_EXPORTS,
                minio_path,
            )

            # Cleanup
            if os.path.exists(temp_path):
                os.remove(temp_path)
            if os.path.exists(output_path):
                os.remove(output_path)

            result = {
                "event_id": str(event_id),
                "event_label": event.label,
                "output_path": minio_path,
                "filename": output_filename,
                "start_time": start_time,
                "end_time": end_time,
            }

            update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result)
            return result

    except Exception as e:
        logger.error(f"Event export failed: {e}")
        update_task_status(task_id, TaskStatus.FAILED, error=str(e))
        raise


@shared_task(bind=True, queue="export")
def export_collection(
    self,
    collection_id: str,
    task_id: str,
    format: str = "wav",
    include_analysis: bool = True,
) -> dict:
    """
    Export an entire collection as a ZIP archive.

    Args:
        collection_id: Collection UUID
        task_id: Task UUID
        format: Output format for audio files
        include_analysis: Include analysis data (JSON)

    Returns:
        Export results
    """
    import json

    from app.db.models.collection import Collection
    from app.db.session import SessionManager
    from app.services.minio_service import minio_service

    update_task_status(task_id, TaskStatus.PROCESSING, progress=0)

    try:
        with SessionManager() as db:
            # Get collection
            collection = db.query(Collection).filter(Collection.id == collection_id).first()

            if not collection:
                raise ValueError(f"Collection {collection_id} not found")

            # Create temp directory
            export_dir = os.path.join(settings.OUTPUT_DIR, f"collection_{task_id}")
            os.makedirs(export_dir, exist_ok=True)

            # Export each file
            file_count = len(collection.files)
            for i, audio_file in enumerate(collection.files):
                # Download file
                temp_path = os.path.join(export_dir, audio_file.original_filename)
                minio_service.download_file(
                    settings.MINIO_BUCKET_AUDIO,
                    os.path.basename(audio_file.storage_path),
                    temp_path,
                )

                # Export analysis if requested
                if include_analysis:
                    analysis_data = {
                        "file_id": str(audio_file.id),
                        "name": audio_file.name,
                        "duration": audio_file.duration,
                        "sample_rate": audio_file.sample_rate,
                        "speakers": [
                            {
                                "id": str(s.id),
                                "name": s.name,
                                "segment_count": s.segment_count,
                            }
                            for s in audio_file.speakers
                        ],
                        "events": [
                            {
                                "id": str(e.id),
                                "label": e.label,
                                "start": e.start_time,
                                "end": e.end_time,
                            }
                            for e in audio_file.events
                        ],
                    }
                    analysis_path = os.path.join(
                        export_dir,
                        f"{os.path.splitext(audio_file.original_filename)[0]}_analysis.json",
                    )
                    with open(analysis_path, "w") as f:
                        json.dump(analysis_data, f, indent=2)

                progress = ((i + 1) / file_count) * 70
                update_task_status(task_id, TaskStatus.PROCESSING, progress=progress)

            # Create ZIP archive
            zip_filename = f"{collection.name.replace(' ', '_')}.zip"
            zip_path = os.path.join(settings.OUTPUT_DIR, f"{task_id}_{zip_filename}")

            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                for root, _, files in os.walk(export_dir):
                    for file in files:
                        file_path = os.path.join(root, file)
                        arcname = os.path.relpath(file_path, export_dir)
                        zf.write(file_path, arcname)

            update_task_status(task_id, TaskStatus.PROCESSING, progress=90)

            # Upload to MinIO
            minio_path = f"{task_id}/{zip_filename}"
            minio_service.upload_file(
                zip_path,
                settings.MINIO_BUCKET_EXPORTS,
                minio_path,
            )

            # Cleanup
            import shutil

            if os.path.exists(export_dir):
                shutil.rmtree(export_dir)
            if os.path.exists(zip_path):
                os.remove(zip_path)

            result = {
                "collection_id": str(collection_id),
                "collection_name": collection.name,
                "output_path": minio_path,
                "filename": zip_filename,
                "file_count": file_count,
                "include_analysis": include_analysis,
            }

            update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result)
            return result

    except Exception as e:
        logger.error(f"Collection export failed: {e}")
        update_task_status(task_id, TaskStatus.FAILED, error=str(e))
        raise


@shared_task(bind=True, queue="export")
def export_multi_region(
    self,
    file_ids: list[str],
    task_id: str,
    start_time: float,
    end_time: float,
    format: str = "wav",
    mode: str = "separate",
    sample_rate: int = 44100,
    alignments: list[dict] | None = None,
) -> dict:
    """
    Export a time region from multiple audio files.

    Supports two modes:
    - "separate": exports each file's region individually, bundled in a ZIP
    - "mix": mixes all regions into a single audio file (normalized)

    Args:
        file_ids: List of audio file UUIDs
        task_id: Task UUID
        start_time: Start time in seconds (global timeline)
        end_time: End time in seconds (global timeline)
        format: Output audio format
        mode: "separate" or "mix"
        sample_rate: Output sample rate
        alignments: Optional list of alignment dicts with file_id and offset

    Returns:
        Export results with output path
    """
    from app.db.models.audio_file import AudioFile
    from app.db.session import SessionManager
    from app.services.minio_service import minio_service

    update_task_status(task_id, TaskStatus.PROCESSING, progress=0)

    try:
        with SessionManager() as db:
            # Build alignment offset lookup
            offset_map: dict[str, float] = {}
            if alignments:
                for entry in alignments:
                    fid = entry.get("file_id", "")
                    offset = entry.get("offset", 0.0)
                    offset_map[fid] = float(offset)

            # Fetch audio files
            audio_files = db.query(AudioFile).filter(AudioFile.id.in_(file_ids)).all()
            if not audio_files:
                raise ValueError("No audio files found")

            # Sort to match requested order
            file_order = {fid: idx for idx, fid in enumerate(file_ids)}
            audio_files.sort(key=lambda f: file_order.get(str(f.id), 0))

            os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
            os.makedirs(settings.OUTPUT_DIR, exist_ok=True)

            extracted_regions: list[tuple[str, np.ndarray]] = []
            total_files = len(audio_files)

            for i, audio_file in enumerate(audio_files):
                # Download file from MinIO
                temp_path = os.path.join(
                    settings.UPLOAD_DIR, f"multi_{task_id}_{audio_file.id}.tmp"
                )
                minio_service.download_file(
                    settings.MINIO_BUCKET_AUDIO,
                    os.path.basename(audio_file.storage_path),
                    temp_path,
                )

                # Apply alignment offset
                offset = offset_map.get(str(audio_file.id), 0.0)
                local_start = max(0.0, start_time - offset)
                local_end = max(0.0, end_time - offset)

                # Read audio and extract region
                data, orig_sr = sf.read(temp_path, dtype="float64")

                # Convert to mono if multi-channel for mixing consistency
                if data.ndim > 1:
                    data = np.mean(data, axis=1)

                # Resample if needed
                if orig_sr != sample_rate:
                    # Simple resampling via linear interpolation
                    duration_sec = len(data) / orig_sr
                    new_length = int(duration_sec * sample_rate)
                    indices = np.linspace(0, len(data) - 1, new_length)
                    data = np.interp(indices, np.arange(len(data)), data)
                    orig_sr = sample_rate

                # Calculate sample indices for the region
                start_sample = int(local_start * sample_rate)
                end_sample = int(local_end * sample_rate)

                # Clamp to valid range
                start_sample = max(0, min(start_sample, len(data)))
                end_sample = max(start_sample, min(end_sample, len(data)))

                region = data[start_sample:end_sample]
                extracted_regions.append((audio_file.original_filename, region))

                # Cleanup temp file
                if os.path.exists(temp_path):
                    os.remove(temp_path)

                progress = ((i + 1) / total_files) * 50
                update_task_status(task_id, TaskStatus.PROCESSING, progress=progress)

            update_task_status(task_id, TaskStatus.PROCESSING, progress=60)

            if mode == "mix":
                # Mix all regions into a single file
                # Determine the max length
                max_len = max(len(r) for _, r in extracted_regions) if extracted_regions else 0
                mixed = np.zeros(max_len, dtype=np.float64)

                for _, region in extracted_regions:
                    # Pad shorter regions with zeros
                    padded = np.zeros(max_len, dtype=np.float64)
                    padded[: len(region)] = region
                    mixed += padded

                # Normalize to prevent clipping
                peak = np.max(np.abs(mixed))
                if peak > 0:
                    mixed = mixed / peak * 0.95

                output_filename = f"multi_mix_{start_time:.1f}-{end_time:.1f}.{format}"
                output_path = os.path.join(settings.OUTPUT_DIR, f"{task_id}_{output_filename}")
                sf.write(output_path, mixed, sample_rate)

                update_task_status(task_id, TaskStatus.PROCESSING, progress=80)

                # Upload to MinIO
                minio_path = f"{task_id}/{output_filename}"
                minio_service.upload_file(
                    output_path,
                    settings.MINIO_BUCKET_EXPORTS,
                    minio_path,
                )

                # Cleanup
                if os.path.exists(output_path):
                    os.remove(output_path)

                result = {
                    "file_ids": file_ids,
                    "output_path": minio_path,
                    "filename": output_filename,
                    "start_time": start_time,
                    "end_time": end_time,
                    "duration": end_time - start_time,
                    "mode": "mix",
                    "file_count": total_files,
                }

            else:
                # Separate mode: save each region individually, then zip
                output_paths: list[tuple[str, str]] = []

                for orig_name, region in extracted_regions:
                    stem = os.path.splitext(orig_name)[0]
                    region_filename = f"{stem}_{start_time:.1f}-{end_time:.1f}.{format}"
                    region_path = os.path.join(settings.OUTPUT_DIR, f"{task_id}_{region_filename}")
                    sf.write(region_path, region, sample_rate)
                    output_paths.append((region_filename, region_path))

                update_task_status(task_id, TaskStatus.PROCESSING, progress=75)

                # Create ZIP archive
                zip_filename = f"multi_region_{start_time:.1f}-{end_time:.1f}.zip"
                zip_path = os.path.join(settings.OUTPUT_DIR, f"{task_id}_{zip_filename}")

                with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                    for arcname, fpath in output_paths:
                        zf.write(fpath, arcname)

                update_task_status(task_id, TaskStatus.PROCESSING, progress=85)

                # Upload ZIP to MinIO
                minio_path = f"{task_id}/{zip_filename}"
                minio_service.upload_file(
                    zip_path,
                    settings.MINIO_BUCKET_EXPORTS,
                    minio_path,
                )

                # Cleanup individual files and zip
                for _, fpath in output_paths:
                    if os.path.exists(fpath):
                        os.remove(fpath)
                if os.path.exists(zip_path):
                    os.remove(zip_path)

                result = {
                    "file_ids": file_ids,
                    "output_path": minio_path,
                    "filename": zip_filename,
                    "start_time": start_time,
                    "end_time": end_time,
                    "duration": end_time - start_time,
                    "mode": "separate",
                    "file_count": total_files,
                }

            update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result)
            return result

    except Exception as e:
        logger.error(f"Multi-region export failed: {e}")
        update_task_status(task_id, TaskStatus.FAILED, error=str(e))
        raise
