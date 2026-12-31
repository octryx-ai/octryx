from __future__ import annotations

import re

from fastapi.routing import APIRoute, APIWebSocketRoute

from app.middleware.security.rate_limit import clear_rate_limit_buckets
from app.models import APIKey
from app.services.api_key.service import _hash_api_key, generate_api_key_value
from app.web.route_gates.route_principal import RoutePrincipal, route_principal


async def key_headers(db, user_id: str, scopes: list[str], project_id: str | None = None) -> dict[str, str]:
    raw, prefix = generate_api_key_value()
    db.add(APIKey(user_id=user_id, project_id=project_id, key_hash=_hash_api_key(raw), key_prefix=prefix,
                  name="test key", scopes=scopes))
    await db.commit()
    return {"X-API-Key": raw}


def key_routes(app) -> list[APIRoute]:
    return [route for route in app.routes if isinstance(route, APIRoute)
            and route_principal(route) is RoutePrincipal.API]


def websocket_routes(app) -> list[APIWebSocketRoute]:
    return [route for route in app.routes if isinstance(route, APIWebSocketRoute)]


def filled(path: str, values: dict[str, str] | None = None, default: str = "x") -> str:
    values = values or {}
    return re.sub(r"\{([^}:]+)(:[^}]*)?\}", lambda match: values.get(match.group(1), default), path)


async def request_unlimited(client, method: str, path: str, **kwargs):
    clear_rate_limit_buckets()
    return await client.request(method, path, **kwargs)
