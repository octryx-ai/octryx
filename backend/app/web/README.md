# Web surface

The chat UI and admin panel routes (`/chat`, `/admin`, the panel APIs, `/m`, `/oauth/authorize`) and their request
helpers.

## Invariants

- A state-changing route whose path has an `admin` or `panel` segment refuses a caller who is not admin-capable
  before it runs; the exceptions are listed in `route_gates/admin_surface_user_routes.py`, and the admin-only mutations
  outside such a path in `route_gates/admin_surface_root_routes.py` (`route_gates/router_gates.with_request_gates`,
  put on every included router in `http_setup.py`; `tests/web/test_admin_surface_gate.py` holds both lists exact).
- The web surface authenticates only an active account; nothing is persisted before a refusal
  (`cookie_principal.load_active_principal`).
- `/oauth/authorize` renders an error page, never a redirect, for a missing, unknown or inactive client or an
  unregistered `redirect_uri` (`routers/oauth_authorize.py`).
