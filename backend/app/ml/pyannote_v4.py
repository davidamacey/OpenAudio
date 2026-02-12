"""
PyAnnote v4 Diarization

PyAnnote v4 compatible diarization with overlap detection.
Adapted from transcribe-app pyannote_compat.py
"""

import logging

import numpy as np
import torch

from app.core.config import settings
from app.core.constants import EMBEDDING_DIMENSION_V4, PYANNOTE_V4_MODEL, WESPEAKER_MODEL
from app.ml.utils import get_device

logger = logging.getLogger(__name__)


def load_diarization_pipeline():
    """
    Load PyAnnote v4 diarization pipeline.

    Returns:
        PyAnnote Pipeline instance
    """
    from pyannote.audio import Pipeline

    device = get_device()
    token = settings.HF_TOKEN

    if not token:
        raise RuntimeError(
            "HF_TOKEN is required for PyAnnote diarization. "
            "Set HF_TOKEN in your .env file. "
            "Get a token at: https://huggingface.co/settings/tokens"
        )

    logger.info(f"Loading PyAnnote v4 pipeline: {PYANNOTE_V4_MODEL}")

    def _load_pipeline(model_name: str):
        """Try loading with token= first, fall back to use_auth_token=."""
        try:
            return Pipeline.from_pretrained(model_name, token=token)
        except TypeError:
            # Older pyannote versions use use_auth_token instead of token
            return Pipeline.from_pretrained(model_name, use_auth_token=token)

    try:
        pipeline = _load_pipeline(PYANNOTE_V4_MODEL)

        if isinstance(pipeline, str):
            raise RuntimeError(
                f"Pipeline.from_pretrained returned a string '{pipeline}' "
                f"instead of a Pipeline object. Check HF_TOKEN has access "
                f"to the model."
            )

        pipeline = pipeline.to(device)
        logger.info(f"Loaded PyAnnote v4 pipeline on {device}")
        return pipeline

    except Exception as e:
        logger.warning(f"Failed to load v4 model: {e}, trying v3.1 fallback")

        try:
            pipeline = _load_pipeline("pyannote/speaker-diarization-3.1")

            if isinstance(pipeline, str):
                raise RuntimeError(
                    f"Pipeline.from_pretrained returned a string '{pipeline}' "
                    f"instead of a Pipeline object. Check HF_TOKEN has access "
                    f"to the model."
                )

            pipeline = pipeline.to(device)
            logger.info("Loaded PyAnnote v3.1 fallback pipeline")
            return pipeline

        except Exception as fallback_e:
            logger.error(f"Failed to load fallback model: {fallback_e}")
            raise RuntimeError(
                f"Could not load PyAnnote diarization model. "
                f"Primary error: {e}, Fallback error: {fallback_e}"
            )


def load_embedding_model():
    """
    Load WeSpeaker embedding model for PyAnnote v4.

    Returns:
        PyAnnote Inference instance for embeddings
    """
    from pyannote.audio import Inference, Model

    device = get_device()

    logger.info(f"Loading WeSpeaker embedding model: {WESPEAKER_MODEL}")

    try:
        # PyAnnote v4: Inference() expects a Model object, not a string.
        # Load the model first, then wrap in Inference.
        pretrained = Model.from_pretrained(WESPEAKER_MODEL)
        model = Inference(
            pretrained,
            device=device,
        )
        logger.info(f"Loaded WeSpeaker embedding model on {device}")
        return model

    except Exception as e:
        logger.error(f"Failed to load WeSpeaker model: {e}")
        raise


def run_diarization(
    audio_path: str,
    pipeline=None,
    min_speakers: int | None = None,
    max_speakers: int | None = None,
    num_speakers: int | None = None,
) -> dict:
    """
    Run speaker diarization on an audio file.

    Args:
        audio_path: Path to audio file
        pipeline: PyAnnote pipeline (loaded if None)
        min_speakers: Minimum number of speakers
        max_speakers: Maximum number of speakers
        num_speakers: Exact number of speakers (overrides min/max)

    Returns:
        Dictionary with diarization results:
        {
            "segments": [{"speaker": str, "start": float, "end": float, "confidence": float}],
            "speakers": [str],
            "overlaps": [{"start": float, "end": float}],
        }
    """
    from app.ml.registry import model_registry

    if pipeline is None:
        pipeline = model_registry.get("pyannote")

    # Build kwargs
    kwargs = {}
    if num_speakers is not None:
        kwargs["num_speakers"] = num_speakers
    else:
        if min_speakers is not None:
            kwargs["min_speakers"] = min_speakers
        if max_speakers is not None:
            kwargs["max_speakers"] = max_speakers

    logger.info(f"Running diarization on {audio_path} with kwargs: {kwargs}")

    # Run pipeline
    output = pipeline(audio_path, **kwargs)

    # Extract diarization
    diarization = _extract_diarization(output, prefer_exclusive=True)
    full_diarization = _extract_diarization(output, prefer_exclusive=False)

    # Extract segments
    segments = []
    speakers = set()

    for segment, _, speaker in diarization.itertracks(yield_label=True):
        segments.append(
            {
                "speaker": speaker,
                "start": segment.start,
                "end": segment.end,
                "confidence": 1.0,  # PyAnnote doesn't provide per-segment confidence
            }
        )
        speakers.add(speaker)

    # Extract overlaps
    overlaps = _extract_overlaps(full_diarization)

    logger.info(
        f"Diarization complete: {len(segments)} segments, "
        f"{len(speakers)} speakers, {len(overlaps)} overlaps"
    )

    return {
        "segments": segments,
        "speakers": list(speakers),
        "overlaps": overlaps,
        "pipeline": pipeline,
    }


def _extract_diarization(output, prefer_exclusive: bool = True):
    """
    Extract diarization annotation from PyAnnote output.

    In PyAnnote v4, the output structure may differ:
    - output.speaker_diarization: Regular diarization with overlaps
    - output.exclusive_speaker_diarization: No overlaps (single speaker per segment)
    """
    if prefer_exclusive and hasattr(output, "exclusive_speaker_diarization"):
        return output.exclusive_speaker_diarization
    elif hasattr(output, "speaker_diarization"):
        return output.speaker_diarization
    elif hasattr(output, "exclusive_speaker_diarization"):
        return output.exclusive_speaker_diarization
    else:
        # v3 style - output is the annotation directly
        return output


def _extract_overlaps(diarization) -> list[dict[str, float]]:
    """Extract overlapping speech regions from diarization."""
    overlaps = []

    try:
        if hasattr(diarization, "get_overlap"):
            overlap_timeline = diarization.get_overlap()
            for segment in overlap_timeline:
                overlaps.append(
                    {
                        "start": segment.start,
                        "end": segment.end,
                    }
                )
    except Exception as e:
        logger.warning(f"Could not extract overlap regions: {e}")

    return overlaps


def extract_embeddings_from_pipeline(
    pipeline,
    audio_path: str,
    segments: list[dict],
    aggregate: str = "weighted",
) -> dict[str, np.ndarray]:
    """
    Extract speaker embeddings using the pipeline's own embedding model.

    The pyannote pipeline already loads WeSpeaker internally for clustering.
    This function reuses that model instead of loading a separate instance.

    Args:
        pipeline: The pyannote Pipeline instance (already loaded)
        audio_path: Path to audio file
        segments: List of segment dicts with 'speaker', 'start', 'end'
        aggregate: Aggregation method ('mean', 'weighted')

    Returns:
        Dictionary mapping speaker name to embedding vector
    """
    from pyannote.audio import Inference
    from pyannote.core import Segment

    # Access the pipeline's embedding model
    embedding_model = getattr(pipeline, "_embedding", None)
    if embedding_model is None:
        embedding_model = getattr(pipeline, "embedding", None)
    if embedding_model is None:
        logger.warning("Could not access pipeline's embedding model")
        return {}

    # Wrap in Inference if needed
    if not isinstance(embedding_model, Inference):
        inference = Inference(embedding_model, window="whole")
    else:
        inference = embedding_model

    # Group segments by speaker
    speaker_segments: dict[str, list[dict]] = {}
    for seg in segments:
        speaker = seg["speaker"]
        if speaker not in speaker_segments:
            speaker_segments[speaker] = []
        speaker_segments[speaker].append(seg)

    speaker_embeddings: dict[str, np.ndarray] = {}

    for speaker, segs in speaker_segments.items():
        embeddings = []
        weights = []

        for seg in segs:
            duration = seg["end"] - seg["start"]
            if duration < 0.5:
                continue

            try:
                segment = Segment(seg["start"], seg["end"])
                embedding = inference.crop(audio_path, segment)
                if embedding is not None:
                    embedding = np.array(embedding).flatten()
                    embeddings.append(embedding)
                    weights.append(duration)
            except Exception as e:
                logger.warning(f"Failed to extract embedding for {speaker} segment: {e}")

        if not embeddings:
            logger.warning(f"No valid embeddings for speaker {speaker}")
            continue

        embeddings_array = np.array(embeddings)

        if aggregate == "weighted" and weights:
            weights_array = np.array(weights) / sum(weights)
            speaker_embedding = np.average(embeddings_array, axis=0, weights=weights_array)
        else:
            speaker_embedding = np.mean(embeddings_array, axis=0)

        norm = np.linalg.norm(speaker_embedding)
        if norm > 0:
            speaker_embedding = speaker_embedding / norm

        speaker_embeddings[speaker] = speaker_embedding
        logger.info(f"Extracted embedding for {speaker} from {len(embeddings)} segments")

    return speaker_embeddings
