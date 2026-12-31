"""The shared correction evidence read by proposal intake and proof jobs."""

from typing import Any

from ...models import CorrectionSignature

# The repository of a correction made outside any repository (a person's session): it concerns the Workspace.
WORKSPACE_WIDE = "*"


async def get_signature(db: Any, signature_id: str) -> dict[str, Any] | None:
    row = await db.get(CorrectionSignature, signature_id)
    return view(row) if row is not None else None


def view(row: CorrectionSignature) -> dict[str, Any]:
    return {"id": row.id, "workspace_id": row.project_id, "repository": row.repository, "app": row.app,
            "check_kind": row.check_kind, "kind_hint": row.kind_hint, "file_pattern": row.file_pattern,
            "message": row.message, "repeats": int(row.repeats or 0),
            "first_seen": row.first_seen.isoformat() if row.first_seen else None,
            "last_seen": row.last_seen.isoformat() if row.last_seen else None,
            "over_threshold_at": row.over_threshold_at.isoformat() if row.over_threshold_at else None,
            "occurrences": list(row.occurrences or [])}
