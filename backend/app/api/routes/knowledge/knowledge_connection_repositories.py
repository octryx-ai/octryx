"""Repository browsing contributed by installed source adapters."""

from fastapi import APIRouter

from app.connector_registry import provider_modules, providers
from app.models.project.knowledge_source_sync import CONNECTOR_KIND_GIT_REPOSITORY

router = APIRouter()
if CONNECTOR_KIND_GIT_REPOSITORY in providers():
    for contribution in provider_modules("knowledge_router", point="knowledge.router").values():
        router.include_router(contribution.router)

__all__ = ["router"]
