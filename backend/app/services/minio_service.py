"""
MinIO Storage Service

MinIO client for object storage operations.
"""

import io
import logging
import os
from typing import BinaryIO

from minio import Minio
from minio.error import S3Error

from app.core.config import settings

logger = logging.getLogger(__name__)


class MinioService:
    """
    Service class for MinIO object storage operations.
    """

    def __init__(self):
        """Initialize MinIO client."""
        self.client: Minio | None = None
        self._initialize_client()

    def _initialize_client(self):
        """Initialize the MinIO client."""
        try:
            self.client = Minio(
                settings.MINIO_ENDPOINT,
                access_key=settings.MINIO_ACCESS_KEY,
                secret_key=settings.MINIO_SECRET_KEY,
                secure=settings.MINIO_SECURE,
            )
            logger.info(f"MinIO client initialized: {settings.MINIO_ENDPOINT}")

            # Ensure buckets exist
            self._ensure_buckets()

        except Exception as e:
            logger.error(f"Failed to initialize MinIO client: {e}")
            self.client = None

    def _ensure_buckets(self):
        """Ensure required buckets exist."""
        if not self.client:
            return

        buckets = [
            settings.MINIO_BUCKET_AUDIO,
            settings.MINIO_BUCKET_EXPORTS,
            settings.MINIO_BUCKET_TEMP,
        ]

        for bucket in buckets:
            try:
                if not self.client.bucket_exists(bucket):
                    self.client.make_bucket(bucket)
                    logger.info(f"Created MinIO bucket: {bucket}")
            except S3Error as e:
                logger.warning(f"Error checking/creating bucket {bucket}: {e}")

    def upload_file(
        self,
        file_path: str,
        bucket: str,
        object_name: str | None = None,
        content_type: str | None = None,
    ) -> str:
        """
        Upload a file to MinIO.

        Args:
            file_path: Local file path
            bucket: Bucket name
            object_name: Object name in bucket (default: filename)
            content_type: MIME type (auto-detected if not provided)

        Returns:
            Object path in MinIO

        Raises:
            RuntimeError: If MinIO client not initialized
            S3Error: If upload fails
        """
        if not self.client:
            raise RuntimeError("MinIO client not initialized")

        if object_name is None:
            object_name = os.path.basename(file_path)

        # Auto-detect content type
        if content_type is None:
            ext = os.path.splitext(file_path)[1].lower()
            content_types = {
                ".wav": "audio/wav",
                ".mp3": "audio/mpeg",
                ".flac": "audio/flac",
                ".ogg": "audio/ogg",
                ".m4a": "audio/mp4",
                ".mp4": "video/mp4",
                ".mkv": "video/x-matroska",
                ".zip": "application/zip",
            }
            content_type = content_types.get(ext, "application/octet-stream")

        self.client.fput_object(
            bucket,
            object_name,
            file_path,
            content_type=content_type,
        )

        logger.info(f"Uploaded {file_path} to {bucket}/{object_name}")
        return f"{bucket}/{object_name}"

    def upload_data(
        self,
        data: bytes,
        bucket: str,
        object_name: str,
        content_type: str = "application/octet-stream",
    ) -> str:
        """
        Upload data directly to MinIO.

        Args:
            data: Bytes data to upload
            bucket: Bucket name
            object_name: Object name
            content_type: MIME type

        Returns:
            Object path in MinIO
        """
        if not self.client:
            raise RuntimeError("MinIO client not initialized")

        data_stream = io.BytesIO(data)
        self.client.put_object(
            bucket,
            object_name,
            data_stream,
            length=len(data),
            content_type=content_type,
        )

        logger.info(f"Uploaded data to {bucket}/{object_name}")
        return f"{bucket}/{object_name}"

    def download_file(
        self,
        bucket: str,
        object_name: str,
        file_path: str,
    ) -> str:
        """
        Download a file from MinIO.

        Args:
            bucket: Bucket name
            object_name: Object name
            file_path: Local destination path

        Returns:
            Local file path
        """
        if not self.client:
            raise RuntimeError("MinIO client not initialized")

        self.client.fget_object(bucket, object_name, file_path)
        logger.info(f"Downloaded {bucket}/{object_name} to {file_path}")
        return file_path

    def get_file(
        self,
        bucket: str,
        object_name: str,
    ) -> BinaryIO:
        """
        Get a file as a stream.

        Args:
            bucket: Bucket name
            object_name: Object name

        Returns:
            File-like object for streaming
        """
        if not self.client:
            raise RuntimeError("MinIO client not initialized")

        response = self.client.get_object(bucket, object_name)
        return response

    def delete_file(
        self,
        bucket: str,
        object_name: str,
    ) -> bool:
        """
        Delete a file from MinIO.

        Args:
            bucket: Bucket name
            object_name: Object name

        Returns:
            True if deleted successfully
        """
        if not self.client:
            raise RuntimeError("MinIO client not initialized")

        try:
            self.client.remove_object(bucket, object_name)
            logger.info(f"Deleted {bucket}/{object_name}")
            return True
        except S3Error as e:
            logger.warning(f"Error deleting {bucket}/{object_name}: {e}")
            return False

    def file_exists(
        self,
        bucket: str,
        object_name: str,
    ) -> bool:
        """
        Check if a file exists in MinIO.

        Args:
            bucket: Bucket name
            object_name: Object name

        Returns:
            True if file exists
        """
        if not self.client:
            return False

        try:
            self.client.stat_object(bucket, object_name)
            return True
        except S3Error:
            return False

    def get_presigned_url(
        self,
        bucket: str,
        object_name: str,
        expires: int = 3600,
    ) -> str:
        """
        Get a presigned URL for downloading.

        Generates a presigned URL signed against the internal MinIO hostname,
        then returns a relative path through the frontend's /minio proxy.
        The proxy sets Host: minio:9000, so the signature matches and
        the URL works from any client (localhost, LAN, etc.).

        Args:
            bucket: Bucket name
            object_name: Object name
            expires: URL expiration in seconds

        Returns:
            Relative presigned URL like /minio/bucket/object?X-Amz-...
        """
        if not self.client:
            raise RuntimeError("MinIO client not initialized")

        from datetime import timedelta
        from urllib.parse import urlparse

        url = self.client.presigned_get_object(
            bucket,
            object_name,
            expires=timedelta(seconds=expires),
        )

        # Return relative URL through frontend /minio proxy.
        # The proxy strips /minio prefix and sets Host: minio:9000,
        # so the signature (signed against minio:9000) remains valid.
        parsed = urlparse(url)
        if parsed.query:
            return f"/minio{parsed.path}?{parsed.query}"
        return f"/minio{parsed.path}"

    def list_objects(
        self,
        bucket: str,
        prefix: str = "",
        recursive: bool = False,
    ) -> list:
        """
        List objects in a bucket.

        Args:
            bucket: Bucket name
            prefix: Filter by prefix
            recursive: Include subdirectories

        Returns:
            List of object names
        """
        if not self.client:
            return []

        objects = self.client.list_objects(
            bucket,
            prefix=prefix,
            recursive=recursive,
        )
        return [obj.object_name for obj in objects]


# Global service instance
minio_service = MinioService()
