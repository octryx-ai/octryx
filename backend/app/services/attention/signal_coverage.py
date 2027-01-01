"""Bounded public reasons only. Never return repository names, error details or inaccessible counts."""


def incomplete(status: dict | None, reason: str) -> None:
    if status is None:
        return
    status["partial"] = True
    reasons = status.setdefault("reasons", [])
    if reason not in reasons:
        reasons.append(reason)
