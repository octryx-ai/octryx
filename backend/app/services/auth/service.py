"""Authentication helpers used by API and web route dependencies."""

from __future__ import annotations

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions.api import AuthenticationError, AuthorizationError

from ...db import get_db
from ...http_security import API_KEY_HEADER
from ...models import Role, User, UserRole
from ..api_key import API_KEY_PREFIX, authenticate_api_key
from ..api_key.key_scopes import key_route_refusal
from .audit import record_auth_audit_event
from .tokens import cookie_access_token, decode_token

security = HTTPBearer(auto_error=False)


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> User:
    bearer_token = str(credentials.credentials or "").strip() if credentials else ""
    # An OpenAI client sends its key as a bearer token.
    raw_api_key = str(request.headers.get(API_KEY_HEADER) or "").strip() or (
        bearer_token if bearer_token.startswith(API_KEY_PREFIX) else "")
    if raw_api_key:
        user, api_key = await authenticate_api_key(db, raw_api_key)
        route = request.scope.get("route")
        refusal = key_route_refusal(request.method, getattr(route, "path", ""), api_key.scopes)
        if refusal is not None:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=refusal)
        request.state.api_key_id = api_key.id
        request.state.api_key_project_id = api_key.project_id
        request.state.api_key_scopes = list(api_key.scopes or [])
        return user
    token = bearer_token or cookie_access_token(request)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    try:
        user_id = decode_token(token, allow_phone=True)
    except AuthenticationError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except HTTPException as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc.detail or "Invalid token"),
        ) from exc
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        if user is not None:
            record_auth_audit_event(
                db,
                user_id=user.id,
                action="auth.access.denied",
                details={"reason": "inactive_user", "auth_method": "bearer_or_cookie"},
                request=request,
            )
            await db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")
    # A paired phone's token (Octryx Mobile): the phone itself must still be valid (revoking acts now) and it only
    # reaches the surfaces the phone app uses.
    from ..mobile.session import mobile_access_refusal  # noqa: PLC0415 - mobile builds on this module

    if await mobile_access_refusal(db, token, user_id=user.id, method=request.method, path=request.url.path):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Phone not paired")
    return user


async def require_role(*role_names: str):
    """Dependency factory: require specific roles."""

    async def role_checker(
        current_user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> User:
        result = await db.execute(
            select(Role.name).join(UserRole, UserRole.role_id == Role.id).where(UserRole.user_id == current_user.id)
        )
        user_roles = {row[0] for row in result.all()}
        if not user_roles.intersection(set(role_names)):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=str(
                    AuthorizationError(
                        f"Requires one of roles: {', '.join(role_names)}",
                        required_roles=list(role_names),
                    )
                ),
            )
        return current_user

    return role_checker
