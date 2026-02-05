"""
AudioMetrics Database Model

Stores computed audio metrics and features for files.
"""

from typing import TYPE_CHECKING

from sqlalchemy import Column, Float, ForeignKey, Integer
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.audio_file import AudioFile


class AudioMetrics(Base):
    """
    AudioMetrics model for storing computed audio features.

    Stores both aggregate metrics and detailed time-series features
    computed by Essentia and other analysis tools.

    Attributes:
        file_id: Associated audio file
        rms: Root mean square level
        peak: Peak amplitude
        lufs: Integrated loudness (LUFS)
        dynamic_range: Dynamic range in dB
        spectral_centroid: Average spectral centroid
        spectral_bandwidth: Average spectral bandwidth
        spectral_rolloff: Average spectral rolloff
        zero_crossing_rate: Average zero crossing rate
        tempo: Detected tempo (BPM)
        key: Detected musical key
        mfcc_mean: Mean MFCC coefficients (13-dim)
        chroma_mean: Mean chroma features (12-dim)
        features: Full feature data as JSON
    """

    __tablename__ = "audio_metrics"

    # Amplitude metrics
    rms = Column(Float, nullable=True)
    peak = Column(Float, nullable=True)
    lufs = Column(Float, nullable=True)
    dynamic_range = Column(Float, nullable=True)

    # Spectral metrics
    spectral_centroid = Column(Float, nullable=True)
    spectral_bandwidth = Column(Float, nullable=True)
    spectral_rolloff = Column(Float, nullable=True)
    zero_crossing_rate = Column(Float, nullable=True)

    # Rhythm metrics
    tempo = Column(Float, nullable=True)
    beat_count = Column(Integer, nullable=True)

    # Tonal metrics
    key = Column(JSONB, nullable=True)  # {"key": "C", "scale": "major", "confidence": 0.8}

    # Feature vectors (averaged)
    mfcc_mean = Column(ARRAY(Float), nullable=True)
    chroma_mean = Column(ARRAY(Float), nullable=True)

    # Full feature data
    features = Column(JSONB, nullable=True, default=dict)

    # Foreign keys
    file_id = Column(
        UUID(as_uuid=True),
        ForeignKey("audio_files.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )

    # Relationships
    file: Mapped["AudioFile"] = relationship(
        "AudioFile",
        back_populates="metrics",
    )

    def __repr__(self) -> str:
        return f"<AudioMetrics(id={self.id}, file_id={self.file_id}, tempo={self.tempo})>"
