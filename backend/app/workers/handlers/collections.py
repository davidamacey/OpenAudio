"""Collection jobs: speaker clustering into identities (BE H2, H3, M9) and multitrack alignment."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

from sqlalchemy.orm import Session

from app.analysis import align as alignment
from app.analysis.vectors import cluster
from app.db.models import Identity, Speaker
from app.repositories import recordings as rec_repo
from app.repositories import speakers as speakers_repo
from app.repositories import voiceprints as voiceprints_repo
from app.schemas.collections import AlignRequest, ClusterRequest
from app.services.speakers import lock_speakers, refresh_centroids
from app.sound import audio as media_audio
from app.sound import ffmpeg
from app.workers.context import JobContext, JobFailed, RecordingRef

ALIGN_SECONDS = 600.0


def run_cluster(ctx: JobContext) -> None:
    params = ClusterRequest.model_validate(ctx.params)
    if ctx.collection_id is None:
        raise JobFailed("this job has no collection")
    with ctx.session() as db:
        speakers = speakers_repo.of_collection(db, ctx.collection_id)
        if len(speakers) < 2:
            raise JobFailed(
                "the collection needs at least two speakers with voice embeddings; run diarization"
            )
        spaces = _by_space(db, speakers)
        groups: dict[tuple[int, int], list[int]] = {}
        for n, alike in enumerate(spaces):
            labels = cluster(
                [list(map(float, s.embedding)) for s in alike if s.embedding is not None],
                params.threshold,
            )
            for spk, label in zip(alike, labels, strict=True):
                groups.setdefault((n, label), []).append(spk.id)
        # Grouping takes long, and nobody waits for it. What is linked is what is there now: an analysis may
        # have replaced a speaker meanwhile, and somebody may have linked one.
        ids, recordings = [s.id for s in speakers], {s.recording_id for s in speakers}
        db.expire_all()
        lock_speakers(db, recordings)
        by_id = speakers_repo.by_ids(db, ids)
        created = linked = 0
        touched: set[int] = set()
        for found in groups.values():
            members = [m for m in found if m in by_id]
            if not members:
                continue
            existing = Counter(by_id[m].identity_id for m in members if by_id[m].identity_id)
            if existing:
                identity_id = existing.most_common(1)[0][0]
                assert identity_id is not None
            else:
                ident = Identity(name=_free_name(db), verified=False)
                db.add(ident)
                db.flush()
                identity_id = ident.id
                created += 1
            for m in members:
                if by_id[m].identity_id is None:
                    by_id[m].identity_id = identity_id
                    linked += 1
            touched.add(identity_id)
        refresh_centroids(db, touched)
    ctx.summary = (
        f"Grouped {len(ids)} speakers into {len(groups)} people; "
        f"{created} new identities proposed, {linked} speakers linked."
    )
    if len(spaces) > 1:
        ctx.summary += (
            f" Their voiceprints are of {len(spaces)} models and were only compared within one: analyze"
            " the older recordings again to compare all."
        )
    ctx.result = {"clusters": len(groups), "identities_created": created, "speakers_linked": linked}


def _by_space(db: Session, speakers: Sequence[Speaker]) -> list[list[Speaker]]:
    """The speakers whose voiceprints may be compared, together. A group has only spaces that are compatible
    with each other: that two are with a third says nothing of the two."""
    space_of = voiceprints_repo.of_speakers(db, [s.id for s in speakers])
    may_stand_with = {s: set(voiceprints_repo.comparable(db, s)) for s in set(space_of.values())}
    groups: list[tuple[set[int], list[Speaker]]] = []
    for speaker in speakers:
        space = space_of[speaker.id]
        for spaces, members in groups:
            if space in spaces:
                members.append(speaker)
                spaces.intersection_update(may_stand_with[space])
                break
        else:
            groups.append((set(may_stand_with[space]), [speaker]))
    return [members for _, members in groups]


def _free_name(db: Session) -> str:
    n = 1
    while speakers_repo.identity_name_taken(db, f"Person {n}"):
        n += 1
    return f"Person {n}"


def run_align(ctx: JobContext) -> None:
    params = AlignRequest.model_validate(ctx.params)
    if ctx.collection_id is None:
        raise JobFailed("this job has no collection")
    with ctx.session() as db:
        recs = [RecordingRef.of(r) for r in rec_repo.in_collection(db, ctx.collection_id)]
    ready = [r for r in recs if r.canonical_key]
    if len(ready) < 2:
        raise JobFailed("alignment needs at least two ready recordings")
    reference = next((r for r in ready if r.public_id == params.reference_id), ready[0])
    offsets: dict[str, float] = {str(reference.public_id): 0.0}
    confidence: dict[str, float] = {}
    if params.method == "timestamp":
        stamps = {r.public_id: _creation_time(ctx, r) for r in ready}
        for rec in ready:
            if rec is reference:
                continue
            off = alignment.timestamp_offset(stamps[reference.public_id], stamps[rec.public_id])
            if off is None:
                raise JobFailed(
                    f"{rec.name!r} has no creation time in its metadata; use correlation"
                )
            offsets[str(rec.public_id)] = off
    else:
        ref_audio = media_audio.read_mono(
            ctx.canonical_path(reference), alignment.ALIGN_SR, 0, ALIGN_SECONDS
        )
        for i, rec in enumerate(ready):
            if rec is reference:
                continue
            other = media_audio.read_mono(
                ctx.canonical_path(rec), alignment.ALIGN_SR, 0, ALIGN_SECONDS
            )
            lag, conf = alignment.lag_seconds(ref_audio, other, params.method)
            offsets[str(rec.public_id)] = round(lag, 4)
            confidence[str(rec.public_id)] = round(conf, 3)
            ctx.progress(i / len(ready))
    ctx.summary = f"Aligned {len(ready)} recordings to {reference.name!r} by {params.method}."
    ctx.result = {
        "reference_id": str(reference.public_id),
        "method": params.method,
        "offsets_s": offsets,
        "confidence": confidence,
    }


def _creation_time(ctx: JobContext, rec: RecordingRef) -> str | None:
    key = rec.original_key or rec.canonical_key
    if key is None:
        return None
    try:
        return ffmpeg.probe(ctx.store.local_path(key)).creation_time
    except ffmpeg.MediaError:
        return None
