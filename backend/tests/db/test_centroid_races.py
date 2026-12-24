"""A person's centroid and the model it is of are written together, by one transaction at a time."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.db.enums import ModelTask
from app.db.models import AnalysisRun, Identity, Speaker
from app.repositories import analysis as repo
from app.schemas.speakers import IdentityCreate, IdentityMerge, SpeakerMerge, SpeakerUpdate
from app.services import identities, speakers
from tests.db import factories
from tests.db.understand_job import meanwhile

pytestmark = pytest.mark.db

Make = Callable[[], Session]
OLD, OTHER, NEW = (factories.unit(i) for i in (0, 1, 2))


class World:
    """Alice, who has four voiceprints of the old model in three recordings, and Bob, who has none."""

    def __init__(self, db: Session) -> None:
        self.alice = Identity(name=f"Alice {uuid4()}")
        self.bob = Identity(name=f"Bob {uuid4()}")
        db.add_all([self.alice, self.bob])
        db.flush()
        self.old = None
        self.speakers: list[Speaker] = []
        self.recordings = [factories.recording(db) for _ in range(3)]
        for n, rec in enumerate(self.recordings):
            run = factories.run(db, rec, ModelTask.diarization, like=self.old)
            self.old = self.old or run
            repo.make_current(db, run.id)
            for label, vector in (("A", OLD), ("B", OTHER))[: 2 if n == 1 else 1]:
                speaker = factories.speaker(db, rec, run, label, vector)
                speaker.identity_id = self.alice.id
                self.speakers.append(speaker)
        db.flush()
        speakers.refresh_centroids(db, [self.alice.id])
        db.commit()


@pytest.fixture
def world(committed: Make) -> World:
    return World(committed())


def newer_model(db: Session, world: World) -> int:
    """What an engine job does at its end: Alice has a voiceprint of another model in the last recording."""
    rec = world.recordings[2]
    repo.lock_recording(db, rec.id)
    run = factories.run(db, db.merge(rec, load=False), ModelTask.diarization)
    speaker = db.get_one(Speaker, world.speakers[-1].id)
    speaker.run_id, speaker.embedding = run.id, NEW
    db.flush()
    repo.make_current(db, run.id)
    speakers.refresh_centroids(db, [world.alice.id])
    db.flush()  # the transcript and the sounds are written after it
    assert run.model_version_id is not None
    return run.model_version_id


def unlink(db: Session, w: World) -> None:
    speakers.update_speaker(db, w.speakers[0].public_id, SpeakerUpdate(identity_id=None))


def link_to_another(db: Session, w: World) -> None:
    body = SpeakerUpdate(identity_id=w.bob.public_id)
    speakers.update_speaker(db, w.speakers[0].public_id, body)


def merge(db: Session, w: World) -> None:
    body = SpeakerMerge(source_ids=[w.speakers[2].public_id], target_id=w.speakers[1].public_id)
    speakers.merge_speakers(db, body)


def new_person(db: Session, w: World) -> None:
    body = IdentityCreate(name=f"Carol {uuid4()}", speaker_ids=[w.speakers[0].public_id])
    identities.create_identity(db, body)


def merge_people(db: Session, w: World) -> None:
    body = IdentityMerge(source_ids=[w.bob.public_id])
    identities.merge_identities(db, w.alice.public_id, body)


def group(db: Session, w: World) -> None:
    """As a collection's grouping ends."""
    speakers.refresh_centroids(db, [w.alice.id])
    db.commit()


CHANGES = [unlink, link_to_another, merge, new_person, merge_people, group]


def known_by(db: Session, world: World) -> tuple[int | None, list[float]]:
    """The model of Alice's centroid, and the centroid."""
    db.expire_all()
    alice = db.get_one(Identity, world.alice.id)
    return alice.voice_space_id, [round(float(x), 6) for x in alice.centroid or []]


@pytest.mark.parametrize("change", CHANGES)
def test_a_change_beside_an_engine_job_leaves_a_centroid_of_its_space(
    committed: Make, world: World, change: Callable[[Session, World], None]
) -> None:
    """The job has written and not committed: the change still sees the old voiceprints alone."""
    job, db = committed(), committed()
    space = newer_model(job, world)
    with meanwhile(db, lambda: change(committed(), world)):
        job.commit()
    assert known_by(db, world) == (space, NEW)


@pytest.mark.parametrize("change", CHANGES)
def test_an_engine_job_beside_a_change_leaves_a_centroid_of_its_space(
    committed: Make,
    world: World,
    change: Callable[[Session, World], None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user, db = committed(), committed()
    commit = user.commit
    monkeypatch.setattr(user, "commit", user.flush)
    change(user, world)
    spaces: list[int] = []

    def job() -> None:
        own = committed()
        spaces.append(newer_model(own, world))
        own.commit()

    with meanwhile(db, job):
        commit()
    assert known_by(db, world) == (spaces[0], NEW)


def test_two_people_are_locked_in_one_order(committed: Make, world: World) -> None:
    """A speaker goes from Alice to Bob. Somebody who holds Alice and wants Bob, as another change of both
    does, would wait for this one for ever if it had locked Bob first."""
    first, db = committed(), committed()
    assert world.alice.id < world.bob.id
    first.get_one(Identity, world.alice.id, with_for_update=True)
    with meanwhile(db, lambda: link_to_another(committed(), world)):
        first.get_one(Identity, world.bob.id, with_for_update={"nowait": True})
        first.commit()
    assert db.get_one(Speaker, world.speakers[0].id).identity_id == world.bob.id


def test_the_number_of_statements_does_not_grow_with_the_people(
    db: Session, queries: Callable[[], AbstractContextManager[list[str]]]
) -> None:
    rec = factories.recording(db)
    run = factories.run(db, rec, ModelTask.diarization)
    people = [Identity(name=f"p {uuid4()}") for _ in range(12)]
    db.add_all(people)
    db.flush()
    for n, who in enumerate(people):
        factories.speaker(db, rec, run, f"S{n}", factories.unit(n)).identity_id = who.id
    db.flush()
    counts = []
    for some in (people[:2], people):
        with queries() as seen:
            speakers.refresh_centroids(db, [p.id for p in some])
        counts.append(len(seen))
    assert counts[0] == counts[1] <= 2, seen
    for n, who in enumerate(people):
        db.refresh(who)
        assert who.voice_space_id == db.get_one(AnalysisRun, run.id).model_version_id
        assert list(map(float, who.centroid or [])) == pytest.approx(factories.unit(n))
