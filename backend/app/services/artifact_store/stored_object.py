"""One object another service keeps in the artifact store, addressed by the backend and location in its own row."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

from .service import (
    _delete_artifact_object,
    _read_artifact_object,
    _write_artifact_object,
    artifact_store_backend,
    artifact_store_prefix,
)


@dataclass(frozen=True, slots=True)
class StoredObject:
    # The owner saves both, so an object stays readable after the configured backend or prefix changes.
    backend: str
    location: str

    @classmethod
    def at(cls, relative_path: str, *, backend: str | None = None) -> StoredObject:
        """Where a new object goes: the configured backend unless one is given, under its bucket prefix."""
        backend = backend or artifact_store_backend()
        prefix = artifact_store_prefix()
        return cls(backend, f"{prefix}/{relative_path}" if backend != "filesystem" and prefix else relative_path)

    async def write(self, payload: bytes) -> None:
        await asyncio.to_thread(_write_artifact_object, backend=self.backend, location=self.location,
                                payload_bytes=payload)

    async def read(self) -> bytes:
        return await asyncio.to_thread(_read_artifact_object, backend=self.backend, location=self.location)

    async def delete(self) -> None:
        await asyncio.to_thread(_delete_artifact_object, backend=self.backend, location=self.location)


__all__ = ["StoredObject"]
