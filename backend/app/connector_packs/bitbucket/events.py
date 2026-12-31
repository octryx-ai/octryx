"""Keep the existing namespaced payload for repository watcher rules."""

from app.services.connector_watcher_bitbucket import normalize_bitbucket_event


def normalize(payload, *, watcher_scope):
    event = normalize_bitbucket_event(payload, watcher_scope=watcher_scope)
    if event.get("normalized"):
        event = {**event, "normalized": {"bitbucket": event["normalized"]}}
    return event
