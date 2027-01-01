"""Resolve issue evidence using only repositories visible to the caller."""

from octryx_code_intelligence.source_resolution import github_target, selected_github_target

from app.services.code_intelligence.github_evidence import github_evidence as read


def locate(ticket, remote, selected):
    target = github_target(ticket, remote_url=remote.url, provider=remote.provider)
    if not target:
        target = selected_github_target(ticket, remote_url=remote.url, provider=remote.provider, selected=selected)
    if target:
        return target[0].lower(), target[1].lower(), target[2]
    return None


def source_url(target):
    owner, name, number = target
    return f"https://github.com/{owner}/{name}/issues/{number}"


__all__ = ["locate", "read", "source_url"]
