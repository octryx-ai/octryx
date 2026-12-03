from fastapi import HTTPException


def require_user(token: str = "") -> str:
    if not token:
        raise HTTPException(status_code=401)
    return token


def require_admin(token: str = "") -> str:
    return require_user(token)


def audit_request() -> None:
    return None


def scoped_token(token: str = "") -> str:
    return token


def make_guard(role: str):
    def guard() -> str:
        return role

    return guard
