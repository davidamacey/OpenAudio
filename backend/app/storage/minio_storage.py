"""
MinIO Storage Module

Re-export of MinIO service for storage operations.
"""

from app.services.minio_service import MinioService, minio_service

__all__ = ["MinioService", "minio_service"]
