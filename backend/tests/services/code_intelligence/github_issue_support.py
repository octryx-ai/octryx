"""A GitHub that answers in process and records every request, so a refusal is proven to send nothing."""

from types import SimpleNamespace

import httpx

from app.services.code_intelligence import github_issue_reader

TARGET = ("acme", "api", 7)
EVIDENCE = {"title": "Stale cache", "description": "Cause: a restart.", "url": "https://github.com/acme/api/issues/7"}


def issue_payload(owner="acme", name="api", number=7, **fields):
    path = f"{owner}/{name}/issues/{number}"
    return {"number": number, "title": "Stale cache", "body": "Cause: a restart.",
            "html_url": f"https://github.com/{path}", "url": f"https://api.github.com/repos/{path}", **fields}


def issue_answer(request):
    _, _, owner, name, _, number = request.url.path.split("/")
    return httpx.Response(200, json=issue_payload(owner, name, int(number)))


def install_github(monkeypatch):
    fake = SimpleNamespace(requests=[], answer=issue_answer)

    def handle(request):
        fake.requests.append(request)
        return fake.answer(request)

    monkeypatch.setattr(github_issue_reader, "egress_transport", lambda _connection: httpx.MockTransport(handle))
    return fake
