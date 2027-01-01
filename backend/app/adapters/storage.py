"""Persistent document storage adapter.

Supports:
- ``local`` (default): stores PDFs under ``BASE_DIR / uploads / medical_documents``
  matching the original project behavior.
- ``s3``: stores PDFs in a private S3-compatible bucket such as Backblaze B2
  (no credit card required for private buckets, 10 GB free tier).
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath
from typing import Protocol

from fastapi import HTTPException

from app.config import (
    BASE_DIR,
    S3_ACCESS_KEY_ID,
    S3_BUCKET,
    S3_ENDPOINT_URL,
    S3_REGION,
    S3_SECRET_ACCESS_KEY,
    STORAGE_BACKEND,
)

UPLOAD_RELATIVE_PREFIX = "uploads/medical_documents"


def _normalize_object_key(file_path: str) -> str:
    if not file_path or not file_path.strip():
        raise HTTPException(
            status_code=400,
            detail="Invalid document file path.",
        )

    normalized = file_path.replace("\\", "/").strip()
    pure = PurePosixPath(normalized)

    if pure.is_absolute() or ".." in pure.parts:
        raise HTTPException(
            status_code=400,
            detail="Invalid document file path.",
        )

    prefix_parts = PurePosixPath(UPLOAD_RELATIVE_PREFIX).parts
    if pure.parts[: len(prefix_parts)] != prefix_parts or len(pure.parts) <= len(prefix_parts):
        raise HTTPException(
            status_code=400,
            detail="Invalid document file path.",
        )

    return pure.as_posix()


class StorageAdapter(Protocol):
    def save_pdf_bytes(self, object_key: str, data: bytes) -> None: ...
    def read_pdf_bytes(self, object_key: str) -> bytes: ...
    def exists(self, object_key: str) -> bool: ...
    def delete(self, object_key: str) -> bool: ...


class LocalStorageAdapter:
    """Local filesystem storage matching the original backend implementation."""

    def __init__(self, base_dir: Path | None = None, upload_dir: Path | None = None):
        self._base_dir = base_dir
        self._upload_dir = upload_dir

    def _resolve(self, object_key: str) -> Path:
        base_dir = self._base_dir if self._base_dir is not None else BASE_DIR
        upload_dir = (
            self._upload_dir
            if self._upload_dir is not None
            else base_dir / "uploads" / "medical_documents"
        )
        normalized = object_key.replace("\\", "/")
        candidate = Path(normalized)
        if not candidate.is_absolute():
            candidate = base_dir / candidate

        upload_root = upload_dir.resolve()
        try:
            resolved = candidate.resolve()
        except OSError:
            raise HTTPException(
                status_code=400,
                detail="Invalid document file path.",
            )

        if not resolved.is_relative_to(upload_root) or resolved == upload_root:
            raise HTTPException(
                status_code=400,
                detail="Invalid document file path.",
            )

        return resolved

    def save_pdf_bytes(self, object_key: str, data: bytes) -> None:
        destination = self._resolve(object_key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)

    def read_pdf_bytes(self, object_key: str) -> bytes:
        path = self._resolve(object_key)
        if not path.is_file():
            raise HTTPException(
                status_code=404,
                detail="Uploaded PDF file not found on server.",
            )
        return path.read_bytes()

    def exists(self, object_key: str) -> bool:
        return self._resolve(object_key).is_file()

    def delete(self, object_key: str) -> bool:
        path = self._resolve(object_key)
        if not path.is_file():
            return False
        try:
            path.unlink()
            return True
        except OSError:
            return False


class S3StorageAdapter:
    """Private S3-compatible bucket adapter (Backblaze B2, Cloudflare R2, AWS S3)."""

    def __init__(
        self,
        endpoint_url: str,
        bucket: str,
        access_key_id: str,
        secret_access_key: str,
        region: str = "",
        client=None,
    ):
        missing = [
            name
            for name, value in (
                ("S3_ENDPOINT_URL", endpoint_url),
                ("S3_BUCKET", bucket),
                ("S3_ACCESS_KEY_ID", access_key_id),
                ("S3_SECRET_ACCESS_KEY", secret_access_key),
            )
            if not value
        ]
        if missing:
            raise RuntimeError(
                f"S3 storage configuration is incomplete. Missing: {', '.join(missing)}"
            )

        self._bucket = bucket
        self._client = client

        if self._client is None:
            import boto3
            from botocore.config import Config

            client_kwargs = {
                "endpoint_url": endpoint_url,
                "aws_access_key_id": access_key_id,
                "aws_secret_access_key": secret_access_key,
                "config": Config(signature_version="s3v4"),
            }
            if region:
                client_kwargs["region_name"] = region
            self._client = boto3.client("s3", **client_kwargs)

    def save_pdf_bytes(self, object_key: str, data: bytes) -> None:
        safe_key = _normalize_object_key(object_key)
        self._client.put_object(
            Bucket=self._bucket,
            Key=safe_key,
            Body=data,
            ContentType="application/pdf",
        )

    def read_pdf_bytes(self, object_key: str) -> bytes:
        safe_key = _normalize_object_key(object_key)
        try:
            response = self._client.get_object(
                Bucket=self._bucket,
                Key=safe_key,
            )
            return response["Body"].read()
        except Exception as error:
            code = (
                getattr(error, "response", {})
                .get("Error", {})
                .get("Code", "")
            )
            if code in {"NoSuchKey", "404", "NotFound"}:
                raise HTTPException(
                    status_code=404,
                    detail="Uploaded PDF file not found on server.",
                )
            raise

    def exists(self, object_key: str) -> bool:
        safe_key = _normalize_object_key(object_key)
        try:
            self._client.head_object(Bucket=self._bucket, Key=safe_key)
            return True
        except Exception as error:
            code = (
                getattr(error, "response", {})
                .get("Error", {})
                .get("Code", "")
            )
            if code in {"NoSuchKey", "404", "NotFound"}:
                return False
            raise

    def delete(self, object_key: str) -> bool:
        safe_key = _normalize_object_key(object_key)
        try:
            if not self.exists(safe_key):
                return False
            self._client.delete_object(Bucket=self._bucket, Key=safe_key)
            return True
        except Exception:
            return False


_cached_s3_adapter: S3StorageAdapter | None = None


def get_storage_backend_name() -> str:
    return (STORAGE_BACKEND or "local").strip().lower()


def is_s3_storage_enabled() -> bool:
    return get_storage_backend_name() == "s3"


def get_storage_adapter() -> StorageAdapter:
    global _cached_s3_adapter
    backend = get_storage_backend_name()

    if backend == "local":
        return LocalStorageAdapter()

    if backend == "s3":
        if _cached_s3_adapter is None:
            _cached_s3_adapter = S3StorageAdapter(
                endpoint_url=S3_ENDPOINT_URL,
                bucket=S3_BUCKET,
                access_key_id=S3_ACCESS_KEY_ID,
                secret_access_key=S3_SECRET_ACCESS_KEY,
                region=S3_REGION,
            )
        return _cached_s3_adapter

    raise RuntimeError(
        f"Unsupported STORAGE_BACKEND '{backend}'. Expected 'local' or 's3'."
    )
