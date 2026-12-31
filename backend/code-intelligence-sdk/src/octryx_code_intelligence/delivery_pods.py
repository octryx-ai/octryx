"""Runtime corroboration from the selected Job's own successfully terminated pods."""

import re


def runtime_digest(document: dict, namespace: str, container: str, uid: str) -> str | None:
    if not uid or document.get("metadata", {}).get("continue"):
        return None
    digests = set()
    for pod in document.get("items", []):
        meta = pod["metadata"]
        if meta.get("namespace") != namespace or not any(
            ref.get("uid") == uid and ref.get("kind") == "Job" and ref.get("controller") is True
            for ref in meta.get("ownerReferences", [])
        ):
            continue
        status = pod.get("status", {})
        if status.get("phase") != "Succeeded":
            continue
        matches = [c for c in status.get("containerStatuses", []) if c["name"] == container]
        if len(matches) != 1 or matches[0].get("state", {}).get("terminated", {}).get("exitCode") != 0:
            return None
        image = matches[0].get("imageID", "")
        digest = image.rsplit("@", 1)[-1]
        if not re.fullmatch("sha256:[a-f0-9]{64}", digest):
            return None
        digests.add(digest)
    return digests.pop() if len(digests) == 1 else None
