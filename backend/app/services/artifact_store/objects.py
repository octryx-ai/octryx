"""Object operations for S3 and GCS. Callers own their filesystem layout."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from . import service

ClientFactory = Callable[[], Any]
_ABSENT = frozenset({"404", "NoSuchKey", "NotFound"})


def _object_location() -> tuple[str, str]:
    backend = service.artifact_store_backend()
    if backend not in {"s3", "gcs"}:
        raise RuntimeError(f"Unsupported object storage backend: {backend}")
    bucket = service.artifact_store_bucket()
    if not bucket:
        raise RuntimeError(f"artifact_store_bucket is required when artifact_store_backend={backend}")
    return backend, bucket


def write_object(
    object_key: str,
    payload: bytes,
    *,
    content_type: str,
    s3_client_factory: ClientFactory | None = None,
    gcs_client_factory: ClientFactory | None = None,
) -> None:
    backend, bucket = _object_location()
    if backend == "s3":
        client = (s3_client_factory or service._build_s3_client)()
        client.put_object(Bucket=bucket, Key=object_key, Body=payload, ContentType=content_type)
        return
    client = (gcs_client_factory or service._build_gcs_client)()
    client.bucket(bucket).blob(object_key).upload_from_string(payload, content_type=content_type)


def read_object(
    object_key: str,
    *,
    s3_client_factory: ClientFactory | None = None,
    gcs_client_factory: ClientFactory | None = None,
) -> bytes:
    backend, bucket = _object_location()
    if backend == "s3":
        client = (s3_client_factory or service._build_s3_client)()
        return client.get_object(Bucket=bucket, Key=object_key)["Body"].read()
    client = (gcs_client_factory or service._build_gcs_client)()
    return client.bucket(bucket).blob(object_key).download_as_bytes()


def object_exists(
    object_key: str,
    *,
    s3_client_factory: ClientFactory | None = None,
    gcs_client_factory: ClientFactory | None = None,
) -> bool:
    backend, bucket = _object_location()
    if backend == "gcs":
        client = (gcs_client_factory or service._build_gcs_client)()
        return bool(client.bucket(bucket).blob(object_key).exists())
    from botocore.exceptions import ClientError

    client = (s3_client_factory or service._build_s3_client)()
    try:
        client.head_object(Bucket=bucket, Key=object_key)
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") in _ABSENT:
            return False
        raise
    return True


__all__ = ["object_exists", "read_object", "write_object"]
