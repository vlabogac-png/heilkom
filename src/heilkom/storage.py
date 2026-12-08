"""Storage helpers for attachments, avatars, and branding assets."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Protocol

from heilkom.errors import ApiError

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(filename: str) -> str:
    value = (filename or "").strip()
    if not value:
        return "file"
    value = value.replace("\\", "/").split("/")[-1]
    value = _SAFE_FILENAME_RE.sub("_", value).strip("._")
    return value or "file"


def _validate_storage_key(storage_key: str) -> str:
    key = (storage_key or "").strip()
    if not key or key.startswith("/") or ".." in key:
        raise ApiError(400, "invalid_storage_key")
    return key


class StorageBackend(Protocol):
    def save_bytes(self, storage_key: str, payload: bytes, content_type: str = "application/octet-stream") -> None:
        ...

    def read_bytes(self, storage_key: str) -> bytes:
        ...

    def delete(self, storage_key: str) -> None:
        ...


class LocalStorageBackend:
    def __init__(self, root_dir: str):
        self.root = Path(root_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path_for_key(self, storage_key: str) -> Path:
        key = _validate_storage_key(storage_key)
        candidate = (self.root / key).resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError as exc:
            raise ApiError(400, "invalid_storage_key") from exc
        return candidate

    def save_bytes(self, storage_key: str, payload: bytes, content_type: str = "application/octet-stream") -> None:
        _ = content_type
        path = self._path_for_key(storage_key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_suffix(path.suffix + ".tmp")
        tmp_path.write_bytes(payload)
        os.replace(tmp_path, path)

    def read_path(self, storage_key: str) -> Path:
        path = self._path_for_key(storage_key)
        if not path.exists() or not path.is_file():
            raise ApiError(404, "attachment_not_found")
        return path

    def read_bytes(self, storage_key: str) -> bytes:
        return self.read_path(storage_key).read_bytes()

    def delete(self, storage_key: str) -> None:
        try:
            path = self._path_for_key(storage_key)
        except ApiError:
            return
        try:
            path.unlink(missing_ok=True)
        except Exception:
            return


class S3StorageBackend:
    def __init__(
        self,
        *,
        bucket: str,
        region: str | None = None,
        endpoint_url: str | None = None,
        access_key: str | None = None,
        secret_key: str | None = None,
        force_path_style: bool = False,
    ) -> None:
        bucket_name = (bucket or "").strip()
        if not bucket_name:
            raise RuntimeError("HEILKOM_S3_BUCKET is required for s3 storage backend")
        try:
            import boto3
        except ImportError as exc:  # pragma: no cover - runtime guard
            raise RuntimeError("S3 storage backend requires boto3") from exc

        session = boto3.session.Session()
        client_kwargs: dict[str, object] = {
            "service_name": "s3",
            "region_name": region or None,
        }
        if endpoint_url:
            client_kwargs["endpoint_url"] = endpoint_url
        if access_key:
            client_kwargs["aws_access_key_id"] = access_key
        if secret_key:
            client_kwargs["aws_secret_access_key"] = secret_key
        if force_path_style:
            client_kwargs["config"] = boto3.session.Config(s3={"addressing_style": "path"})

        self._client = session.client(**client_kwargs)
        self._bucket = bucket_name

    def save_bytes(self, storage_key: str, payload: bytes, content_type: str = "application/octet-stream") -> None:
        key = _validate_storage_key(storage_key)
        self._client.put_object(
            Bucket=self._bucket,
            Key=key,
            Body=payload,
            ContentType=content_type or "application/octet-stream",
        )

    def read_bytes(self, storage_key: str) -> bytes:
        key = _validate_storage_key(storage_key)
        try:
            response = self._client.get_object(Bucket=self._bucket, Key=key)
        except Exception as exc:
            raise ApiError(404, "attachment_not_found") from exc
        body = response.get("Body")
        if body is None:
            raise ApiError(404, "attachment_not_found")
        return body.read()

    def delete(self, storage_key: str) -> None:
        try:
            key = _validate_storage_key(storage_key)
        except ApiError:
            return
        try:
            self._client.delete_object(Bucket=self._bucket, Key=key)
        except Exception:
            return


# Backward compatible alias used by older code paths/tests.
LocalStorage = LocalStorageBackend


def build_storage_from_env(default_local_root: str) -> StorageBackend:
    backend = os.getenv("HEILKOM_STORAGE_BACKEND", "local").strip().lower() or "local"
    if backend == "s3":
        return S3StorageBackend(
            bucket=os.getenv("HEILKOM_S3_BUCKET", ""),
            region=os.getenv("HEILKOM_S3_REGION"),
            endpoint_url=os.getenv("HEILKOM_S3_ENDPOINT_URL"),
            access_key=os.getenv("HEILKOM_S3_ACCESS_KEY"),
            secret_key=os.getenv("HEILKOM_S3_SECRET_KEY"),
            force_path_style=os.getenv("HEILKOM_S3_FORCE_PATH_STYLE", "").strip().lower() in {"1", "true", "yes"},
        )
    return LocalStorageBackend(default_local_root)
