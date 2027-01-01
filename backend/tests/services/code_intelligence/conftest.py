"""Give each code intelligence test ownership of its language servers."""

from collections.abc import AsyncIterator

import pytest
import pytest_asyncio

from app.services import lsp


@pytest_asyncio.fixture(autouse=True)
async def isolated_language_servers(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[None]:
    # These tests call services directly, outside the application's lifespan.
    manager = lsp.LspClientManager()
    monkeypatch.setattr(lsp, "lsp_manager", manager)
    try:
        yield
    finally:
        await manager.stop_all()
