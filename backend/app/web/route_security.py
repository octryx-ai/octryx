"""What a web route requires of its caller: an active account, an admin or a permission, and artifact access."""

from pathlib import Path

from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.authorization.authority import is_global_admin

from ..http_security import API_KEY_HEADER, validate_same_origin_request
from ..models import Session as AgentSession
from ..models import User
from ..services.session_workspace.workspace import (
    ensure_session_workspace_root,
    get_session_workspace_base_dir,
)
from ..services.workspace_root_service import (
    chat_upload_root,
    office_sample_root,
    office_template_upload_root,
    path_within_root,
    resolve_app_workspace_root,
)
from .cookie_principal import require_active_api_principal, require_admin_api
from .permissions import require_permission

__all__ = [
    "chat_app_dir",
    "chat_app_index_path",
    "chat_app_missing_response",
    "enforce_same_origin_for_cookie_auth",
    "is_inline_global_artifact_blocked",
    "require_active_api_principal",
    "require_admin_api",
    "require_admin_permission_api",
    "resolve_user_artifact_context",
]


def _has_bearer_authorization(request: Request) -> bool:
    authorization = str(request.headers.get("authorization") or "").strip()
    scheme, _, token = authorization.partition(" ")
    return scheme.lower() == "bearer" and bool(token.strip())


def enforce_same_origin_for_cookie_auth(
    request: Request,
    *,
    cookie_names: tuple[str, ...] = ("access_token",),
) -> None:
    # The order of get_current_user (API key, bearer, cookie); the panel's own policy resolves the cookie first.
    if str(request.headers.get(API_KEY_HEADER) or "").strip():
        return
    if _has_bearer_authorization(request):
        return
    if any(str(request.cookies.get(cookie_name) or "").strip() for cookie_name in cookie_names):
        validate_same_origin_request(request)


def chat_app_dir() -> Path:
    return Path(__file__).resolve().parent / "static" / "chat"


def chat_app_index_path() -> Path:
    return chat_app_dir() / "index.html"


def chat_shell(index_path: Path) -> str:
    from app.tool_contracts.optional_sdks import OFFICE_AVAILABLE

    page = index_path.read_text(encoding="utf-8")
    if not OFFICE_AVAILABLE:
        return page
    from ..services.office.render import renderer_configured

    tags = '<meta name="octryx-office" content="enabled">'
    if renderer_configured():
        tags += '<meta name="octryx-office-render" content="enabled">'
    return page.replace("</head>", tags + "</head>", 1)


def _resolve_global_artifact_root(resolved: Path) -> Path | None:
    from app.tool_contracts.optional_sdks import OFFICE_AVAILABLE

    roots = [chat_upload_root()]
    if OFFICE_AVAILABLE:
        roots.extend((office_template_upload_root(), office_sample_root()))
    for root in roots:
        if path_within_root(resolved, root):
            return root
    return None


def is_inline_global_artifact_blocked(resolved: Path, context_root: Path) -> bool:
    global_root = _resolve_global_artifact_root(resolved)
    if global_root is None or context_root.resolve() != global_root.resolve():
        return False
    return resolved.suffix.lower() in {".html", ".htm"}


def chat_app_missing_response() -> HTMLResponse:
    return HTMLResponse(
        """
        <html>
            <body style="background:#0f1117;color:#e2e8f0;font-family:system-ui,sans-serif;padding:32px;">
                <h1 style="margin:0 0 12px;">Chat frontend is not built</h1>
                <p style="margin:0;color:#94a3b8;">
                    Run <code>npm install && npm run build</code> in <code>frontend/chat</code>.
                </p>
            </body>
        </html>
        """,
        status_code=503,
    )


async def resolve_user_artifact_context(
    db: AsyncSession,
    user: User,
    raw_path: str,
) -> tuple[Path, Path]:
    candidate = Path(raw_path).expanduser()
    resolved = candidate.resolve() if candidate.is_absolute() else (resolve_app_workspace_root() / candidate).resolve()
    session_workspace_base_dir = await get_session_workspace_base_dir(db)
    if path_within_root(resolved, session_workspace_base_dir):
        relative_to_base = resolved.relative_to(session_workspace_base_dir)
        if not relative_to_base.parts:
            raise HTTPException(status_code=403, detail="Artifact path must stay inside a session workspace")
        session_id = relative_to_base.parts[0]
        session = await db.get(AgentSession, session_id)
        if session is None:
            raise HTTPException(status_code=404, detail="Artifact session not found")
        if session.user_id != user.id and not await is_global_admin(db, user.id):
            raise HTTPException(status_code=403, detail="Artifact path is not accessible for this user")
        if session.user_id != user.id and session.project_id:
            from ..services.workspace_access.private_workspace import refuse_foreign_private  # noqa: PLC0415

            if await refuse_foreign_private(db, session.project_id, str(user.id)):
                raise HTTPException(status_code=403, detail="Artifact path is not accessible for this user")
        workspace_root = await ensure_session_workspace_root(db, session, create=False)
        if not path_within_root(resolved, workspace_root):
            raise HTTPException(status_code=403, detail="Artifact path must stay inside the session workspace")
        return resolved, workspace_root
    global_root = _resolve_global_artifact_root(resolved)
    if global_root is not None:
        if not await is_global_admin(db, user.id):
            raise HTTPException(status_code=403, detail="Global artifact access requires admin role")
        return resolved, global_root
    raise HTTPException(status_code=403, detail="Artifact path must stay inside an allowed workspace")


async def require_admin_permission_api(
    request: Request,
    db: AsyncSession,
    *,
    resource: str,
    action: str,
) -> User:
    user = await require_active_api_principal(request, db)
    await require_permission(db, user, resource=resource, action=action)
    return user
