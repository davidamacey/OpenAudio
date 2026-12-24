"""How speakers and their words are stored, by the engine's job and by the models here alike: what a person
named, linked or moved stays with the one it was about."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.analysis import logic
from app.db.enums import Layer, ModelTask, Source
from app.db.models import Annotation, Speaker, TranscriptWord
from app.engine.reasons import SPEAKER_NOT_HEARD, SPEAKER_SPLIT
from app.engine.speech_result import Notice
from app.ml.runtime import Diarization, Transcript
from app.repositories import analysis as repo
from app.repositories import speakers as speakers_repo
from app.services.speakers import lock_speakers, refresh_centroids

# In the params of a transcript: each word has the speaker the model named, not the one of the turn it is in.
SPEAKER_BY_WORD = "speaker_by_word"


@dataclass(frozen=True)
class SpeakersWritten:
    """`ids`: the model's label -> the speaker. `identities`: the people linked to a speaker of this
    recording, whose centroid is made again once the run is current. `notices`: what of a person's found no
    place among the new speakers."""

    recording_id: int
    run_id: int
    ids: dict[str, int]
    identities: set[int]
    notices: list[Notice]


def write_diarization(
    db: Session, recording_id: int, run_id: int, result: Diarization
) -> SpeakersWritten:
    """The speakers and their turns. Somebody who speaks at the same times as in the pass before is the same
    speaker: the row gets the new label, voiceprint and statistics, and so keeps the name, the link and every
    mark that points at it. By time and never by voice: another model's voiceprints are not comparable. A
    speaker without a voiceprint is stored, and no voice search finds him."""
    lock_speakers(db, [recording_id])
    before = speakers_repo.of_recording(db, recording_id)
    stats = logic.speaker_stats(result.turns)
    passes = logic.compare_passes(
        repo.turns_of_current(db, recording_id, Layer.speaker),
        [(t.start_s, t.end_s, t.speaker) for t in result.turns],
    )
    known = {passes.same[s.id]: s for s in before if s.id in passes.same}
    now: dict[str, Speaker] = {}
    for label, (seconds, count) in sorted(stats.items()):
        speaker = now[label] = known.get(label) or Speaker(recording_id=recording_id)
        speaker.run_id, speaker.local_label = run_id, label
        speaker.embedding = result.embeddings.get(label)
        speaker.speech_s, speaker.segment_count = seconds, count
        speaker.voice_stats = None  # measured on the turns of before
    db.add_all(now.values())
    db.flush()
    ids = {label: speaker.id for label, speaker in now.items()}
    rows = [
        {
            "recording_id": recording_id,
            "layer": Layer.speaker,
            "run_id": run_id,
            "source": Source.model,
            "start_s": t.start_s,
            "end_s": t.end_s,
            "label": t.speaker,
            "speaker_id": ids[t.speaker],
            "attrs": {},
        }
        for t in result.turns
    ]
    rows += [
        {
            "recording_id": recording_id,
            "layer": Layer.overlap,
            "run_id": run_id,
            "source": Source.model,
            "start_s": o.start_s,
            "end_s": o.end_s,
            "label": "overlap",
            "attrs": {},
        }
        for o in result.overlaps
    ]
    repo.add_annotations(db, rows)
    turns = [(t.start_s, t.end_s, ids[t.speaker]) for t in result.turns]
    _move_to_speakers(db, recording_id, turns, {s.id for s in known.values()})
    return SpeakersWritten(
        recording_id,
        run_id,
        ids,
        {s.identity_id for s in before if s.identity_id is not None},
        _without_a_place(db, before, passes),
    )


def settle_speakers(db: Session, written: SpeakersWritten) -> None:
    """Once the run is current and the turns of the one before are gone."""
    speakers_repo.count_turns_again(db, written.recording_id, except_run=written.run_id)
    refresh_centroids(db, written.identities)


def _without_a_place(
    db: Session, before: Sequence[Speaker], passes: logic.Passes[str]
) -> list[Notice]:
    """Speakers with a name or a link who are not one of the new ones, or are more than one. The first stay,
    with what they have (`repositories.analysis.make_current`)."""
    told = [s for s in before if s.display_name or s.identity_id]
    people = speakers_repo.identities_by_ids(db, [s.identity_id for s in told if s.identity_id])

    def name(speaker: Speaker) -> str:
        person = people.get(speaker.identity_id) if speaker.identity_id else None
        return speaker.display_name or (person.name if person else speaker.local_label)

    lost = [Notice(SPEAKER_NOT_HEARD, name(s)) for s in told if s.id not in passes.same]
    return lost + [Notice(SPEAKER_SPLIT, name(s)) for s in told if s.id in passes.split]


def _move_to_speakers(
    db: Session,
    recording_id: int,
    turns: Sequence[tuple[float, float, int]],
    known: set[int],
) -> None:
    """Point the transcript and emotion marks of earlier runs at the new speakers. Left alone they keep the
    old ones alive, and the list has people who say nothing. Hand-edited marks keep theirs."""
    marks = repo.of_models(db, recording_id, [Layer.transcript, Layer.emotion])
    if not marks:
        return
    words: dict[int, list[TranscriptWord]] = {m.id: [] for m in marks}
    for word in repo.words_of(db, list(words)):
        words[word.annotation_id].append(word)
    segments = [(mark, words[mark.id]) for mark in marks]
    who = logic.by_turns(segments, turns)
    run = repo.current_run(db, recording_id, ModelTask.transcription)
    if run is not None and run.params.get(SPEAKER_BY_WORD):
        who = [
            (
                _still(mark, by_turn, known),
                [_still(w, s, known) for w, s in zip(said, by_turns, strict=True)],
            )
            if mark.run_id == run.id
            else (by_turn, by_turns)
            for (mark, said), (by_turn, by_turns) in zip(segments, who, strict=True)
        ]
    who = logic.by_hand_first(segments, who, repo.turns_by_hand(db, recording_id))
    for (mark, said), (speaker, speakers) in zip(segments, who, strict=True):
        mark.speaker_id = speaker
        for word, said_by in zip(said, speakers, strict=True):
            word.speaker_id = said_by
    db.flush()


def _still(item: Annotation | TranscriptWord, by_turn: int | None, known: set[int]) -> int | None:
    """Of two people who were there before, the one the transcript names for this word. What lies in a turn
    of somebody new is his: nobody could have named him."""
    if item.speaker_id in known and (by_turn is None or by_turn in known):
        return item.speaker_id
    return by_turn


def write_transcript(
    db: Session,
    recording_id: int,
    run_id: int,
    transcript: Transcript,
    speakers: Mapping[str, int] | None = None,
) -> int:
    """The segments and their words; answers how many words. `speakers`: the speaker of each label, when the
    transcript names who said each word (its run says so: `SPEAKER_BY_WORD`). Without it the stored turns say
    who spoke, by time. A turn that a person made or edited decides either way."""
    segments = [(s, s.words) for s in transcript.segments]
    who: logic.Who
    if speakers is None:
        who = logic.by_turns(segments, repo.turns_of_current(db, recording_id, Layer.speaker))
    else:
        who = [
            (speakers.get(s.speaker or ""), [speakers.get(w.speaker or "") for w in words])
            for s, words in segments
        ]
    who = logic.by_hand_first(segments, who, repo.turns_by_hand(db, recording_id))
    rows = [
        {
            "recording_id": recording_id,
            "layer": Layer.transcript,
            "run_id": run_id,
            "source": Source.model,
            "start_s": seg.start_s,
            "end_s": seg.end_s,
            "label": seg.text,
            "speaker_id": spk,
            "attrs": {
                "language": seg.language or transcript.language,
                "model": transcript.model_key,
            },
        }
        for seg, (spk, _words) in zip(transcript.segments, who, strict=True)
    ]
    ids = repo.add_annotations(db, rows)
    words = 0
    for ann_id, seg, (_spk, word_speakers) in zip(ids, transcript.segments, who, strict=True):
        for idx, (w, spk) in enumerate(zip(seg.words, word_speakers, strict=True)):
            db.add(
                TranscriptWord(
                    annotation_id=ann_id,
                    idx=idx,
                    start_s=w.start_s,
                    end_s=w.end_s,
                    word=w.word,
                    confidence=w.confidence,
                    speaker_id=spk,
                )
            )
            words += 1
    db.flush()
    return words
