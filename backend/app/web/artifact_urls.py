"""The chat URLs that serve and preview an artifact."""

from urllib.parse import urlencode


def workspace_artifact_url(path: str) -> str:
    return f"/chat/api/artifact?{urlencode({'path': path})}"


def artifact_preview_url(path: str) -> str:
    return f"/chat/api/artifact-preview?{urlencode({'path': path})}"
