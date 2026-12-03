from fastapi import APIRouter

from . import items
from .admin import router as admin_router

api_router = APIRouter(prefix="/v1")
api_router.include_router(items.router)
api_router.include_router(admin_router, prefix="/ops")
