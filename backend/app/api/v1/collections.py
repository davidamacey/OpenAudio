"""
Collections API Endpoints

CRUD operations for audio file collections.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.collection import (
    CollectionCreate,
    CollectionResponse,
    CollectionUpdate,
    CollectionWithFiles,
)
from app.services.collection_service import CollectionService

router = APIRouter()


@router.post("/", response_model=CollectionResponse, status_code=status.HTTP_201_CREATED)
async def create_collection(
    collection_data: CollectionCreate,
    db: Session = Depends(get_db),
) -> CollectionResponse:
    """
    Create a new collection.

    Collections are used to organize audio files and enable cross-file
    speaker clustering and analysis.
    """
    service = CollectionService(db)
    collection = service.create_collection(
        name=collection_data.name,
        description=collection_data.description,
        metadata=collection_data.metadata,
    )
    return CollectionResponse.model_validate(collection)


@router.get("/", response_model=list[CollectionResponse])
async def list_collections(
    skip: int = Query(0, ge=0, description="Number of items to skip"),
    limit: int = Query(100, ge=1, le=1000, description="Maximum items to return"),
    search: str | None = Query(None, description="Search term for name/description"),
    db: Session = Depends(get_db),
) -> list[CollectionResponse]:
    """
    List all collections.

    Supports pagination and optional search filtering.
    """
    service = CollectionService(db)
    collections = service.list_collections(skip=skip, limit=limit, search=search)
    return [CollectionResponse.model_validate(c) for c in collections]


@router.get("/{collection_id}", response_model=CollectionWithFiles)
async def get_collection(
    collection_id: UUID,
    include_files: bool = Query(True, description="Include file list in response"),
    db: Session = Depends(get_db),
) -> CollectionWithFiles:
    """
    Get a collection by ID.

    Optionally includes the list of files in the collection.
    """
    service = CollectionService(db)
    collection = service.get_collection(collection_id)
    if not collection:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Collection {collection_id} not found",
        )

    response = CollectionWithFiles.model_validate(collection)
    if not include_files:
        response.files = []
    return response


@router.put("/{collection_id}", response_model=CollectionResponse)
async def update_collection(
    collection_id: UUID,
    collection_data: CollectionUpdate,
    db: Session = Depends(get_db),
) -> CollectionResponse:
    """
    Update a collection.

    Only provided fields will be updated.
    """
    service = CollectionService(db)
    collection = service.update_collection(
        collection_id=collection_id,
        name=collection_data.name,
        description=collection_data.description,
        metadata=collection_data.metadata,
    )
    if not collection:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Collection {collection_id} not found",
        )
    return CollectionResponse.model_validate(collection)


@router.delete("/{collection_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_collection(
    collection_id: UUID,
    delete_files: bool = Query(False, description="Also delete associated files"),
    db: Session = Depends(get_db),
) -> None:
    """
    Delete a collection.

    Optionally deletes all files in the collection.
    """
    service = CollectionService(db)
    success = service.delete_collection(collection_id, delete_files=delete_files)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Collection {collection_id} not found",
        )


@router.post("/{collection_id}/files/{file_id}", response_model=CollectionResponse)
async def add_file_to_collection(
    collection_id: UUID,
    file_id: UUID,
    db: Session = Depends(get_db),
) -> CollectionResponse:
    """
    Add a file to a collection.
    """
    service = CollectionService(db)
    collection = service.add_file_to_collection(collection_id, file_id)
    if not collection:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Collection or file not found",
        )
    return CollectionResponse.model_validate(collection)


@router.delete("/{collection_id}/files/{file_id}", response_model=CollectionResponse)
async def remove_file_from_collection(
    collection_id: UUID,
    file_id: UUID,
    db: Session = Depends(get_db),
) -> CollectionResponse:
    """
    Remove a file from a collection.
    """
    service = CollectionService(db)
    collection = service.remove_file_from_collection(collection_id, file_id)
    if not collection:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Collection or file not found",
        )
    return CollectionResponse.model_validate(collection)


@router.post("/{collection_id}/cluster-speakers", status_code=status.HTTP_202_ACCEPTED)
async def cluster_collection_speakers(
    collection_id: UUID,
    threshold: float = Query(0.7, ge=0.0, le=1.0, description="Clustering threshold"),
    db: Session = Depends(get_db),
) -> dict:
    """
    Trigger cross-file speaker clustering for a collection.

    This creates a background task to analyze all speaker embeddings
    in the collection and cluster them by similarity.
    """
    from workers.cpu_tasks import cluster_speakers

    service = CollectionService(db)
    collection = service.get_collection(collection_id)
    if not collection:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Collection {collection_id} not found",
        )

    # Submit clustering task
    task = cluster_speakers.delay(str(collection_id), threshold)

    return {
        "task_id": task.id,
        "collection_id": str(collection_id),
        "status": "submitted",
        "message": "Speaker clustering task submitted",
    }
