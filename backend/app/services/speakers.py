"""Speakers of a recording (A8): rename, link to an identity, merge, match by voice (BE C4, M1)."""

from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from uuid import UUID

from sqlalchemy.orm import Session

from app.analysis.vectors import centroid
from app.core.errors import Conflict, Invalid, NotFound
from app.db.models import Speaker
from app.repositories import analysis as analysis_repo
from app.repositories import speakers as repo
from app.repositories import voiceprints as voiceprints_repo
from app.schemas.common import Ref
from app.schemas.speakers import (
    IdentityMatch,
    Matches,
    SpeakerMatch,
    SpeakerMerge,
    SpeakerUpdate,
    VoiceStats,
)
from app.schemas.speakers import Speaker as SpeakerOut
from app.services.recordings import get_row as get_recording_row


def to_wire(db: Session, rows: Sequence[Speaker]) -> list[SpeakerOut]:
    recs = repo.recording_refs(db, [s.recording_id for s in rows])
    idents = repo.identities_by_ids(db, [s.identity_id for s in rows if s.identity_id])
    return [
        SpeakerOut(
            id=s.public_id,
            recording_id=recs[s.recording_id][0],
            local_label=s.local_label,
            display_name=s.display_name,
            identity=(
                Ref(id=idents[s.identity_id].public_id, name=idents[s.identity_id].name)
                if s.identity_id and s.identity_id in idents
                else None
            ),
            speech_s=s.speech_s,
            segment_count=s.segment_count,
            has_embedding=s.embedding is not None,
            voice_stats=VoiceStats.model_validate(s.voice_stats) if s.voice_stats else None,
        )
        for s in rows
    ]


def get_row(db: Session, speaker_id: UUID, *, for_update: bool = False) -> Speaker:
    spk = repo.by_public_id(db, speaker_id, for_update=for_update)
    if spk is None:
        raise NotFound("speaker not found")
    return spk


def lock_speakers(
    db: Session, recording_ids: Collection[int], *, and_people: Collection[int] = ()
) -> set[int]:
    """Before speakers or their links are read to be changed: the recordings, then the people linked in them
    and `and_people`, each in id order. Whoever changes a speaker, a job's write too, starts here or has the
    recording already, and merging or deleting people locks them before it moves their speakers: so two of
    these wait one after the other, and what is read next is what the other side left. Answers which
    of the people are there."""
    analysis_repo.lock_recordings(db, recording_ids)
    return repo.lock_identities(db, {*repo.people_of(db, recording_ids), *and_people})


def refresh_centroids(db: Session, identity_ids: Iterable[int | None]) -> None:
    """For every identity that gained or lost speakers; `None` (no identity) is skipped. The people are
    locked before their voiceprints are read: a centroid made from what another transaction is just
    replacing would be written under the space of the new one."""
    db.flush()
    if ids := repo.lock_identities(db, {i for i in identity_ids if i is not None}):
        voiceprints_repo.write_centroids(db, sorted(ids))


def list_speakers(db: Session, recording_id: UUID) -> list[SpeakerOut]:
    rec = get_recording_row(db, recording_id)
    return to_wire(db, repo.of_recording(db, rec.id))


def update_speaker(db: Session, speaker_id: UUID, body: SpeakerUpdate) -> SpeakerOut:
    """An analysis that is writing its speakers is waited for: it carries over the names it has read."""
    fields = body.model_fields_set
    link = None
    if "identity_id" in fields and body.identity_id is not None:
        found = repo.identity_by_public_id(db, body.identity_id)
        link = found.id if found is not None else None
        if link is None:
            raise NotFound("identity not found")
    people = lock_speakers(db, [_recording_of(db, speaker_id)], and_people=[link] if link else [])
    if link is not None and link not in people:
        raise NotFound("identity not found")
    spk = get_row(db, speaker_id, for_update=True)
    if "display_name" in fields:
        spk.display_name = body.display_name.strip() if body.display_name else None
    if "identity_id" in fields:
        old, spk.identity_id = spk.identity_id, link
        refresh_centroids(db, [old, link])
    db.commit()
    return to_wire(db, [spk])[0]


def _recording_of(db: Session, speaker_id: UUID) -> int:
    recording_id = repo.recording_of(db, speaker_id)
    if recording_id is None:
        raise NotFound("speaker not found")
    return recording_id


def merge_speakers(db: Session, body: SpeakerMerge) -> SpeakerOut:
    """Move every turn and word of the sources onto the target, then recompute its statistics and delete the
    sources. An analysis that is writing its marks is waited for, or reads the speakers that are left.

    The target keeps its name and link, or gets those of the first source that has any. Of the voices the
    newest analysis has the word: the target becomes a speaker of that one, with the speech-weighted mean of
    the voiceprints that may stand beside it."""
    if body.target_id in body.source_ids:
        raise Invalid("a speaker cannot be merged into itself")
    lock_speakers(db, [_recording_of(db, body.target_id)])
    target = get_row(db, body.target_id, for_update=True)
    asked = list(dict.fromkeys(body.source_ids))
    sources = sorted(repo.by_public_ids(db, asked), key=lambda s: asked.index(s.public_id))
    if len(sources) != len(asked):
        raise NotFound("some speakers were not found")
    if any(s.recording_id != target.recording_id for s in sources):
        raise Conflict("only speakers of the same recording can be merged")
    group = [target, *sources]
    identity_ids = [s.identity_id for s in group]
    giver = next((s for s in group if s.display_name or s.identity_id), target)
    target.display_name, target.identity_id = giver.display_name, giver.identity_id
    # The target first among equals.
    newest = max(group, key=lambda s: (s.embedding is not None, s.run_id, s is target))
    voice = _mean_voice(db, newest, group)
    made_by = (newest.run_id, newest.local_label, newest.voice_stats)
    repo.reassign_annotations(db, [s.id for s in sources], target.id)
    for s in sources:
        db.delete(s)
    db.flush()  # the label is free in that analysis once its speaker is gone
    target.run_id, target.local_label, target.voice_stats = made_by
    target.embedding = voice
    target.speech_s, target.segment_count = repo.turn_stats(db, target.id)
    refresh_centroids(db, identity_ids)
    db.commit()
    return to_wire(db, [target])[0]


def _mean_voice(db: Session, newest: Speaker, group: Sequence[Speaker]) -> list[float] | None:
    """Speech-weighted, of those in the space of `newest` or one listed as compatible."""
    spaces = voiceprints_repo.of_speakers(db, [s.id for s in group])
    own = spaces.get(newest.id)
    comparable = voiceprints_repo.comparable(db, own) if own is not None else []
    alike = [
        (list(map(float, s.embedding)), s.speech_s)
        for s in group
        if s.embedding is not None and spaces.get(s.id) in comparable
    ]
    return centroid([v for v, _ in alike], [w for _, w in alike])


def delete_speaker(db: Session, speaker_id: UUID) -> None:
    """One the newest analysis did not hear, who was kept for the name or the link. Somebody with a turn, a
    word or another mark is merged instead, so nothing is left without a speaker."""
    lock_speakers(db, [_recording_of(db, speaker_id)])
    spk = get_row(db, speaker_id, for_update=True)
    if repo.is_marked(db, spk.id):
        raise Conflict(
            "this speaker still has turns, words or other marks: merge them into another speaker",
            code="speaker_in_use",
        )
    db.delete(spk)
    refresh_centroids(db, [spk.identity_id])
    db.commit()


def matches(db: Session, speaker_id: UUID, *, limit: int) -> Matches:
    """Top N identities and other recordings' speakers by cosine similarity (vchordrq), among those
    whose voiceprint may be compared with this one."""
    spk = get_row(db, speaker_id)
    space = voiceprints_repo.of_speakers(db, [spk.id]).get(spk.id)
    if spk.embedding is None or space is None:
        raise Conflict(
            "this speaker has no voiceprint: too little speech to make one", code="no_embedding"
        )
    vector = [float(x) for x in spk.embedding]
    spaces = voiceprints_repo.comparable(db, space)
    idents = repo.nearest_identities(db, vector, spaces=spaces, limit=limit)
    others = repo.nearest_speakers(
        db, vector, spaces=spaces, exclude_recording=spk.recording_id, limit=limit
    )
    wired = to_wire(db, [s for s, _ in others])
    recs = repo.recording_refs(db, [s.recording_id for s, _ in others])
    return Matches(
        identities=[
            IdentityMatch(identity=Ref(id=i.public_id, name=i.name), similarity=round(sim, 4))
            for i, sim in idents
        ],
        speakers=[
            SpeakerMatch(
                speaker=w,
                recording=Ref(id=recs[s.recording_id][0], name=recs[s.recording_id][1]),
                similarity=round(sim, 4),
            )
            for (s, sim), w in zip(others, wired, strict=True)
        ],
    )
