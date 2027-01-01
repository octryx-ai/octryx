"""Listing every S3 object below a prefix: one response holds at most 1000 entries, so all pages are followed."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any


def iter_s3_objects(client: Any, *, bucket: str, prefix: str) -> Iterator[dict[str, Any]]:
    request = {"Bucket": bucket, "Prefix": prefix}
    seen_tokens: set[str] = set()
    while True:
        page = client.list_objects_v2(**request)
        yield from page.get("Contents") or []
        if not page.get("IsTruncated"):
            return
        token = page.get("NextContinuationToken")
        if not token or token in seen_tokens:  # a partial listing must never pass for a complete one
            raise RuntimeError("Workspace storage listing is truncated without a new continuation token")
        seen_tokens.add(token)
        request["ContinuationToken"] = token


__all__ = ["iter_s3_objects"]
