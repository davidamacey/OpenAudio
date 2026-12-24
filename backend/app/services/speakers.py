"""Speakers of a recording (A8): rename, link to an identity, merge, match by voice (BE C4, M1)."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from uuid import UUID

from sqlalchemy.orm import Session

from app.analysis.vectors import centroid
from app.core.errors import Conflict, Invalid, NotFound
from app.db.models import Identity, Speaker
from app.repositories import analysis as analysis_repo
from app.repositories import speakers as repo
from app.repositories import voiceprints as voiceprints_repo
from app.schemas.common import Ref
from app.schemas.speakers import IdentityMatch, Matches, SpeakerMatch, SpeakerMerge, SpeakerUpdate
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
            voice_stats=s.voice_stats,
        )
        for s in rows
    ]


def get_row(db: Session, speaker_id: UUID, *, for_update: bool = False) -> Speaker:
    spk = repo.by_public_id(db, speaker_id, for_update=for_update)
    if spk is None:
        raise NotFound("speaker not found")
    return spk


def refresh_centroid(db: Session, identity: Identity) -> None:
    """The mean of the person's voiceprints in the space of the newest one; those of another model stay
    out, and none are left where nobody of this person has a voiceprint."""
    space = voiceprints_repo.newest_of_identity(db, identity.id)
    mean = None
    if space is not None:
        comparable = voiceprints_repo.comparable(db, space)
        mean = centroid(repo.embeddings_of_identity(db, identity.id, spaces=comparable))
    identity.centroid = mean
    identity.voice_space_id = space if mean is not None else None


def refresh_centroids(db: Session, identity_ids: Iterable[int | None]) -> None:
    """For every identity that gained or lost speakers; `None` (no identity) is skipped."""
    ids = sorted({i for i in identity_ids if i is not None})
    for identity in repo.identities_by_ids(db, ids).values():
        refresh_centroid(db, identity)


def list_speakers(db: Session, recording_id: UUID) -> list[SpeakerOut]:
    rec = get_recording_row(db, recording_id)
    return to_wire(db, repo.of_recording(db, rec.id))


def update_speaker(db: Session, speaker_id: UUID, body: SpeakerUpdate) -> SpeakerOut:
    spk = get_row(db, speaker_id, for_update=True)
    fields = body.model_fields_set
    if "display_name" in fields:
        spk.display_name = body.display_name.strip() if body.display_name else None
    if "identity_id" in fields:
        old = spk.identity_id
        if body.identity_id is None:
            spk.identity_id = None
        else:
            ident = repo.identity_by_public_id(db, body.identity_id, for_update=True)
            if ident is None:
                raise NotFound("identity not found")
            spk.identity_id = ident.id
        db.flush()
        refresh_centroids(db, [old, spk.identity_id])
    db.commit()
    return to_wire(db, [spk])[0]


def merge_speakers(db: Session, body: SpeakerMerge) -> SpeakerOut:
    """Move every turn and word of the sources onto the target, then recompute its statistics and
    voice embedding (speech-weighted, of the sources its own model knows) and delete the sources. An analysis that is writing its marks is
    waited for, or reads the speakers that are left."""
    if body.target_id in body.source_ids:
        raise Invalid("a speaker cannot be merged into itself")
    recording_id = repo.recording_of(db, body.target_id)
    if recording_id is None:
        raise NotFound("speaker not found")
    analysis_repo.lock_recording(db, recording_id)
    target = get_row(db, body.target_id, for_update=True)
    sources = repo.by_public_ids(db, list(dict.fromkeys(body.source_ids)))
    if len(sources) != len(set(body.source_ids)):
        raise NotFound("some speakers were not found")
    if any(s.recording_id != target.recording_id for s in sources):
        raise Conflict("only speakers of the same recording can be merged")
    group = [target, *sources]
    spaces = voiceprints_repo.of_speakers(db, [s.id for s in group])
    own = spaces.get(target.id)
    comparable = voiceprints_repo.comparable(db, own) if own is not None else []
    with_vectors = [s for s in group if s.embedding is not None and spaces.get(s.id) in comparable]
    target.embedding = centroid(
        [list(map(float, s.embedding)) for s in with_vectors if s.embedding is not None],
        [s.speech_s for s in with_vectors],
    )
    identity_ids = [s.identity_id for s in group]
    repo.reassign_annotations(db, [s.id for s in sources], target.id)
    for s in sources:
        db.delete(s)
    db.flush()
    target.speech_s, target.segment_count = repo.turn_stats(db, target.id)
    refresh_centroids(db, identity_ids)
    db.commit()
    return to_wire(db, [target])[0]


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
