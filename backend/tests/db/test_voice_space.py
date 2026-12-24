"""Voiceprints of two models are never compared, averaged or grouped, and what names a person outlives them."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis import voice_space
from app.core.config import get_settings
from app.core.errors import Conflict
from app.db.enums import JobKind, JobStatus, ModelTask, RequestedVia
from app.db.models import (
    AnalysisRun,
    Collection,
    CollectionRecording,
    Identity,
    Job,
    ModelVersion,
    Speaker,
)
from app.jobs import flow
from app.repositories import analysis as repo
from app.schemas.collections import ClusterRequest
from app.schemas.speakers import IdentityCreate, IdentityMerge, SpeakerMerge, SpeakerUpdate
from app.schemas.system import AnalysisSettings
from app.services import analysis_defaults, identities, speakers, voiceprints, work
from app.services import jobs as jobs_service
from app.workers.handlers.collections import _by_space
from tests.db import factories
from tests.db.understand_job import meanwhile, run_it

pytestmark = pytest.mark.db


def said(db: Session, voice: int, like: Speaker | None = None) -> Speaker:
    """The one speaker of a new recording, by a new model or by the one of `like`."""
    rec = factories.recording(db)
    model = db.get_one(AnalysisRun, like.run_id) if like is not None else None
    run = factories.run(db, rec, ModelTask.diarization, like=model)
    repo.make_current(db, run.id)
    return factories.speaker(db, rec, run, "SPEAKER_00", factories.unit(voice))


def person(db: Session, *who: Speaker) -> Identity:
    body = IdentityCreate(name=f"p {uuid4()}", speaker_ids=[s.public_id for s in who])
    made = identities.create_identity(db, body)
    return db.scalars(select(Identity).where(Identity.public_id == made.id)).one()


def centroid(identity: Identity) -> list[float] | None:
    return None if identity.centroid is None else [float(x) for x in identity.centroid]


def space(db: Session, speaker: Speaker) -> int | None:
    return db.get_one(AnalysisRun, speaker.run_id).model_version_id


def test_no_pair_is_compatible_yet() -> None:
    """One is added with a measurement, by the rule in `voice_space`."""
    assert list(voice_space.COMPATIBLE_VOICEPRINTS) == []


def test_mixed_voiceprint_spaces_are_refused(db: Session) -> None:
    """The mean of a person's voiceprints is of the newest model's alone, in whatever order they came."""
    old, new = said(db, 0), said(db, 1)
    both = person(db, new, old)
    assert centroid(both) == pytest.approx(factories.unit(1))
    assert both.voice_space_id == space(db, new)
    again = said(db, 2, like=new)
    speakers.update_speaker(db, again.public_id, SpeakerUpdate(identity_id=both.public_id))
    half = 0.5**0.5
    assert centroid(both) == pytest.approx([0.0, half, half, *[0.0] * 253])


def test_a_person_known_only_by_an_older_model_keeps_that_voice(db: Session) -> None:
    """It is still right for the recordings of that model, and never offered for another's."""
    old = said(db, 0)
    alice = person(db, old)
    new, same = said(db, 0), said(db, 0, like=old)
    assert speakers.matches(db, new.public_id, limit=5).identities == []
    found = speakers.matches(db, same.public_id, limit=5)
    assert [m.identity.id for m in found.identities] == [alice.public_id]


def test_a_voice_is_only_matched_with_voices_of_its_model(db: Session) -> None:
    """The same numbers in both, so a comparison across would be a perfect match."""
    old, new = said(db, 3), said(db, 3)
    near = said(db, 3, like=new)
    found = speakers.matches(db, new.public_id, limit=50)
    assert [m.speaker.id for m in found.speakers] == [near.public_id]
    assert old.public_id not in {m.speaker.id for m in found.speakers}


def test_a_listed_pair_is_compared(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    old, new = said(db, 0), said(db, 1)
    names = [db.get_one(ModelVersion, space(db, s)) for s in (old, new)]
    pair = frozenset((m.model_key, m.revision) for m in names)
    monkeypatch.setattr(voice_space, "COMPATIBLE_VOICEPRINTS", (pair,))
    both = person(db, old, new)
    half = 0.5**0.5
    assert centroid(both) == pytest.approx([half, half, *[0.0] * 254])
    assert len(speakers.matches(db, old.public_id, limit=5).speakers) == 1


def test_merged_speakers_keep_the_voice_of_the_newest_model(db: Session) -> None:
    rec = factories.recording(db)
    first, second = (factories.run(db, rec, ModelTask.diarization) for _ in range(2))
    kept = factories.speaker(db, rec, first, "SPEAKER_00", factories.unit(0))
    gone = factories.speaker(db, rec, second, "SPEAKER_00", factories.unit(1))
    body = SpeakerMerge(source_ids=[gone.public_id], target_id=kept.public_id)
    speakers.merge_speakers(db, body)
    assert [float(x) for x in kept.embedding or []] == pytest.approx(factories.unit(1))
    assert kept.run_id == second.id, "and are of its space"


def test_merging_people_of_two_models_mixes_nothing(db: Session) -> None:
    old, new = said(db, 0), said(db, 1)
    one, other = person(db, old), person(db, new)
    identities.merge_identities(db, one.public_id, IdentityMerge(source_ids=[other.public_id]))
    db.refresh(one)
    assert centroid(one) == pytest.approx(factories.unit(1))
    assert identities.get_identity(db, one.public_id).appearance_count == 2


def test_the_centroid_outlives_its_recording_without_changing_its_model(db: Session) -> None:
    """Deleting a recording makes no new centroid. By its speakers this person would now be known by the
    older model, whose voices are nothing like this centroid."""
    old, new = said(db, 0), said(db, 1)
    both = person(db, old, new)
    db.delete(new)
    db.flush()
    twin = said(db, 1, like=old)
    assert speakers.matches(db, twin.public_id, limit=5).identities == []
    db.refresh(both)
    assert both.voice_space_id != space(db, old)


# --- a collection ---------------------------------------------------------------------------------


@pytest.fixture
def grouped(committed: Callable[[], Session], sent: list, media: Any) -> Any:
    db = committed()

    def cluster(*who: Speaker) -> Any:
        box = Collection(name=f"c {uuid4()}")
        db.add(box)
        db.flush()
        for speaker in who:
            db.add(CollectionRecording(collection_id=box.id, recording_id=speaker.recording_id))
        row = flow.create(
            db,
            JobKind.cluster,
            ClusterRequest(),
            via=RequestedVia.ui,
            collection_id=box.id,
        )
        db.commit()
        done = run_it(db, row)
        assert done.status == JobStatus.succeeded, done.error
        summary = done.summary or ""
        links = [db.get_one(Speaker, s.id).identity_id for s in who]
        return summary, links

    return db, cluster


def test_a_collection_is_grouped_within_each_model(grouped: Any) -> None:
    db, cluster = grouped
    old, new = said(db, 0), said(db, 0)
    old2, new2 = said(db, 0, like=old), said(db, 0, like=new)
    summary, links = cluster(old, new, old2, new2)
    assert links[0] == links[2] and links[1] == links[3] and links[0] != links[1]
    assert "of 2 models and were only compared within one" in summary


def test_a_collection_of_one_model_says_nothing_of_models(grouped: Any) -> None:
    db, cluster = grouped
    one = said(db, 0)
    summary, links = cluster(one, said(db, 0, like=one))
    assert links[0] == links[1] and "models" not in summary


# --- recordings to analyse again ------------------------------------------------------------------


@pytest.fixture
def with_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "engine_url", "http://engine:1")
    monkeypatch.setattr(get_settings(), "gpu_choice", "0")


def by_engine(db: Session, speaker: Speaker) -> Speaker:
    db.get_one(AnalysisRun, speaker.run_id).engine_version = "1"
    db.flush()
    return speaker


def test_every_recording_from_before_the_engine_is_counted(db: Session, with_engine: None) -> None:
    before = voiceprints.outdated(db).recordings_to_analyze
    old = said(db, 0)
    assert voiceprints.outdated(db).recordings_to_analyze == before + 1
    new = by_engine(db, said(db, 0))
    assert set(voiceprints.recordings_to_analyze(db)) >= {old.recording_id}
    assert new.recording_id not in voiceprints.recordings_to_analyze(db)
    newer = by_engine(db, said(db, 0))
    assert new.recording_id in voiceprints.recordings_to_analyze(db)
    assert newer.recording_id not in voiceprints.recordings_to_analyze(db)


def test_nothing_is_offered_where_nothing_could_do_it(
    db: Session, with_engine: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    said(db, 0)
    assert voiceprints.outdated(db).recordings_to_analyze > 0
    off = AnalysisSettings(engine_steps_off=["diarization"])
    with monkeypatch.context() as patch:
        patch.setattr(analysis_defaults, "load", lambda _db: off)
        assert voiceprints.outdated(db).recordings_to_analyze == 0
    monkeypatch.setattr(get_settings(), "gpu_choice", "none")
    assert voiceprints.outdated(db).recordings_to_analyze == 0
    with pytest.raises(Conflict):
        work.analyze_voiceprints_again(db, via=RequestedVia.ui)


def test_they_are_analysed_again_only_when_asked(
    db: Session, with_engine: None, sent: list
) -> None:
    old = said(db, 0)
    person(db, old)
    voiceprints.outdated(db)
    assert sent == [], "looking queues nothing"
    batch = work.analyze_voiceprints_again(db, via=RequestedVia.ui)
    row = db.scalars(select(Job).where(Job.public_id == batch.id)).one()
    work.expand_batch(db, row.id)
    chains = work.flow.jobs_repo.children(db, row.id)
    assert old.recording_id in {c.recording_id for c in chains}
    [step] = work.flow.jobs_repo.children(db, chains[0].id)
    assert step.kind == JobKind.understand and step.params["steps"] == ["diarization"]


def test_a_second_press_queues_nothing(db: Session, with_engine: None, sent: list) -> None:
    said(db, 0)
    first = work.analyze_voiceprints_again(db, via=RequestedVia.ui)
    row = db.scalars(select(Job).where(Job.public_id == first.id)).one()
    assert work.analyze_voiceprints_again(db, via=RequestedVia.ui).id == first.id, "queued"
    work.expand_batch(db, row.id)
    assert row.status == JobStatus.running
    assert work.analyze_voiceprints_again(db, via=RequestedVia.ui).id == first.id, "running"
    row.status = JobStatus.failed
    db.flush()
    assert work.analyze_voiceprints_again(db, via=RequestedVia.ui).id != first.id, "it has ended"


def test_a_retry_beside_an_open_batch_queues_nothing(
    db: Session, with_engine: None, sent: list
) -> None:
    said(db, 0)
    first = work.analyze_voiceprints_again(db, via=RequestedVia.ui)
    db.scalars(select(Job).where(Job.public_id == first.id)).one().status = JobStatus.failed
    db.flush()
    second = work.analyze_voiceprints_again(db, via=RequestedVia.ui)
    assert jobs_service.retry_job(db, first.id).id == second.id


def test_two_presses_at_once_queue_one_batch(
    committed: Callable[[], Session],
    with_engine: None,
    sent: list,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db, one = committed(), committed()
    said(db, 0)
    db.commit()
    commit = one.commit
    monkeypatch.setattr(one, "commit", one.flush)
    first = work.analyze_voiceprints_again(one, via=RequestedVia.ui)
    second = []

    def press() -> None:
        second.append(work.analyze_voiceprints_again(committed(), via=RequestedVia.ui).id)

    with meanwhile(db, press):
        commit()
    assert second == [first.id]


def test_a_group_has_only_models_compatible_with_each_other(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The first is listed with each of the others, and these not with one another."""
    first, second, third = said(db, 0), said(db, 1), said(db, 2)
    a, b, c = (db.get_one(ModelVersion, space(db, s)) for s in (first, second, third))
    names = [(m.model_key, m.revision) for m in (a, b, c)]
    pairs = (frozenset((names[0], names[1])), frozenset((names[0], names[2])))
    monkeypatch.setattr(voice_space, "COMPATIBLE_VOICEPRINTS", pairs)
    assert _by_space(db, [first, second, third]) == [[first, second], [third]]
