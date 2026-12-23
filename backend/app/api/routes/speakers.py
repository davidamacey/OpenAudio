"""Speakers of a recording and identities across recordings."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.api.deps import Db
from app.schemas.common import Count, DeleteIds, Limit, Page
from app.schemas.speakers import (
    Appearance,
    Identity,
    IdentityCreate,
    IdentityMerge,
    IdentityUpdate,
    Matches,
    Speaker,
    SpeakerMerge,
    SpeakerUpdate,
)
from app.services import identities, speakers

router = APIRouter(tags=["speakers"])


@router.get("/recordings/{recording_id}/speakers")
def list_speakers(db: Db, recording_id: UUID) -> list[Speaker]:
    return speakers.list_speakers(db, recording_id)


@router.patch("/speakers/{speaker_id}")
def update_speaker(db: Db, speaker_id: UUID, body: SpeakerUpdate) -> Speaker:
    return speakers.update_speaker(db, speaker_id, body)


@router.post("/speakers/merge")
def merge_speakers(db: Db, body: SpeakerMerge) -> Speaker:
    return speakers.merge_speakers(db, body)


@router.get("/speakers/{speaker_id}/matches")
def speaker_matches(
    db: Db, speaker_id: UUID, limit: Annotated[int, Query(ge=1, le=50)] = 5
) -> Matches:
    return speakers.matches(db, speaker_id, limit=limit)


@router.get("/identities")
def list_identities(
    db: Db,
    q: Annotated[str | None, Query(max_length=200)] = None,
    cursor: str | None = None,
    limit: Limit = 50,
) -> Page[Identity]:
    return identities.list_identities(db, q=q, cursor=cursor, limit=limit)


@router.post("/identities", status_code=status.HTTP_201_CREATED)
def create_identity(db: Db, body: IdentityCreate) -> Identity:
    return identities.create_identity(db, body)


@router.post("/identities/bulk-delete")
def delete_identities(db: Db, body: DeleteIds) -> Count:
    return Count(count=identities.delete_identities(db, body.ids))


@router.get("/identities/{identity_id}")
def get_identity(db: Db, identity_id: UUID) -> Identity:
    return identities.get_identity(db, identity_id)


@router.patch("/identities/{identity_id}")
def update_identity(db: Db, identity_id: UUID, body: IdentityUpdate) -> Identity:
    return identities.update_identity(db, identity_id, body)


@router.delete("/identities/{identity_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_identity(db: Db, identity_id: UUID) -> None:
    identities.delete_identity(db, identity_id)


@router.post("/identities/{identity_id}/merge")
def merge_identities(db: Db, identity_id: UUID, body: IdentityMerge) -> Identity:
    return identities.merge_identities(db, identity_id, body)


@router.get("/identities/{identity_id}/appearances")
def identity_appearances(
    db: Db, identity_id: UUID, cursor: str | None = None, limit: Limit = 50
) -> Page[Appearance]:
    return identities.appearances(db, identity_id, cursor=cursor, limit=limit)
