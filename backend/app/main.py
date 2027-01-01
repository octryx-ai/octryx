"""FastAPI application entrypoint."""

import logging
from contextlib import AsyncExitStack, asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.responses import RedirectResponse

from .api.routes.platform.runtime_endpoints import router as runtime_endpoints_router
from .chat_frontend_build import STATIC_DIR
from .config import get_settings
from .db import async_session_factory
from .graph_setup import configure_graph_services
from .http_setup import configure_http
from .runtime_bootstrap import bootstrap_platform_runtime
from .runtime_lifecycle import set_runtime_session_factory
from .runtime_toggles import (
    API_WORKERS_ENV,
    DISABLE_BACKGROUND_WORKERS_ENV,
    api_worker_count,
    background_workers_enabled,
)
from .services.model_warmups import start_model_warmups
from .services.observability.logging import configure_json_logging
from .services.observability.metrics_listener import METRICS_PORT_ENV, metrics_port, start_metrics_listener
from .trusted_proxy_policy import uvicorn_forwarded_header_options

configure_json_logging()
configure_graph_services()
settings = get_settings()
platform_runtime = bootstrap_platform_runtime(async_session_factory)
task_scheduler = platform_runtime.task_scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with AsyncExitStack() as stack:
        knowledge_mcp_protocol_app = getattr(app.state, "knowledge_mcp_protocol_app", None)
        if knowledge_mcp_protocol_app is not None:
            await stack.enter_async_context(
                knowledge_mcp_protocol_app.router.lifespan_context(knowledge_mcp_protocol_app)
            )
        await platform_runtime.startup()
        start_model_warmups()
        await _start_internal_metrics(stack)
        yield
        await platform_runtime.shutdown()


async def _start_internal_metrics(stack: AsyncExitStack) -> None:
    if metrics_port() is None:
        return
    if api_worker_count() != 1:
        logging.getLogger(__name__).warning(
            "metrics_listener_skipped", extra={"reason": "several api processes", "env": METRICS_PORT_ENV})
        return
    listener = await start_metrics_listener(platform_runtime.metrics_payload, role="api")
    if listener is not None:
        stack.push_async_callback(listener.stop)


# The API reference is served to signed-in callers only (api/routes/integrations/api_reference.py).
app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan, docs_url=None,
              redoc_url=None, openapi_url=None)
app.state.async_session_factory = async_session_factory
app.state.task_scheduler = task_scheduler
set_runtime_session_factory(app.state.async_session_factory)
configure_http(app, static_dir=STATIC_DIR)
app.include_router(runtime_endpoints_router)


@app.get("/", include_in_schema=False)
async def root_redirect():
    return RedirectResponse(url="/chat", status_code=307)


def uvicorn_process_options() -> dict[str, object]:
    workers = api_worker_count()
    if workers == 1:
        return {"reload": settings.debug}
    if background_workers_enabled():
        raise SystemExit(
            f"{API_WORKERS_ENV}={workers} requires {DISABLE_BACKGROUND_WORKERS_ENV}=1 and the background workers "
            "in their own process (python -m app.worker_main); otherwise every API process runs them."
        )
    return {"reload": False, "workers": workers}


def main():
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        **uvicorn_process_options(),
        # Forwarded headers are evaluated by the application's validated
        # trusted-proxy boundary, never trusted at the transport layer.
        **uvicorn_forwarded_header_options(),
    )


if __name__ == "__main__":
    main()
