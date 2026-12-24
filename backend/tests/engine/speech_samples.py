"""Made-up speech of an engine: two speakers, one of whom said too little for a voiceprint. The numbers
stand here, not in the code."""

from __future__ import annotations

from typing import Any

from app.engine._gen import engine_pb2 as pb

DIAR = "avencera/speakrs-models@67f963b6a1d9+real-frame-cmn-l10m28"
PARAKEET = "parakeet-tdt-0_6b-v3@6d590f77"
WORDS = [
    # word, start, end, speaker. The second word is Bob's although Alice's turn covers its time.
    ("Hello", 0.5, 1.0, "SPEAKER_00"),
    (" there.", 1.0, 1.4, "SPEAKER_01"),
    ("Good", 6.5, 7.0, "SPEAKER_01"),
    (" day.", 7.0, 7.5, "SPEAKER_01"),
]


def voice(index: int) -> list[float]:
    """The unit vector along `index`."""
    return [1.0 if i == index else 0.0 for i in range(256)]


def provenance(**more: Any) -> pb.Provenance:
    values: dict[str, Any] = {
        "diarization_provider": "ot-engine/speakrs",
        "diarization_model": DIAR,
        "asr_provider": "ot-engine/scriptrs",
        "asr_model": PARAKEET,
        "asr_routing_reason": "auto_speed",
        "engine_version": "9.9.9",
    }
    return pb.Provenance(**{**values, **more})


def assigned() -> list[pb.AssignedSegment]:
    def words(rows: list[Any]) -> list[pb.AssignedWord]:
        return [
            pb.AssignedWord(word=w, start_s=a, end_s=b, probability=0.75, speaker=s)
            for w, a, b, s in rows
        ]

    return [
        pb.AssignedSegment(
            text=" Hello there.",
            start_s=0.5,
            end_s=1.4,
            speaker="SPEAKER_00",
            words=words(WORDS[:2]),
        ),
        pb.AssignedSegment(
            text=" Good day.",
            start_s=6.5,
            end_s=7.5,
            speaker="SPEAKER_01",
            words=words(WORDS[2:]),
        ),
    ]


def raw() -> list[pb.Segment]:
    return [
        pb.Segment(
            text=s.text,
            start_s=s.start_s,
            end_s=s.end_s,
            words=[
                pb.Word(word=w.word, start_s=w.start_s, end_s=w.end_s, probability=w.probability)
                for w in s.words
            ],
        )
        for s in assigned()
    ]


def spoken_result(**more: Any) -> pb.JobResult:
    values: dict[str, Any] = {
        "language": "en",
        "assigned_segments": assigned(),
        "diarize_records": [
            pb.DiarizeRecord(start_s=0, end_s=6, speaker="SPEAKER_00"),
            pb.DiarizeRecord(start_s=6, end_s=12, speaker="SPEAKER_01"),
        ],
        "overlap": pb.Overlap(
            count=1, duration_s=0.5, regions=[pb.TimeSpan(start_s=5.75, end_s=6.25)]
        ),
        "centroids": [
            pb.Centroid(label="SPEAKER_00", vector=voice(0), chunk_count=3, speech_seconds=6)
        ],
        "centroids_normalised": True,
        "provenance": provenance(),
    }
    return pb.JobResult(**{**values, **more})


def result_events(result: pb.JobResult) -> list[pb.JobEvent]:
    stages = (pb.PROGRESS_STAGE_TRANSCRIBE, pb.PROGRESS_STAGE_DIARIZE)
    halfway = [pb.JobEvent(progress=pb.Progress(stage=s, fraction=0.5)) for s in stages]
    return [*halfway, pb.JobEvent(result=result)]
