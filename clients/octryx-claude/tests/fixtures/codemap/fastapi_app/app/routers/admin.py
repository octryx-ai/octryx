from fastapi import APIRouter, Depends
from vendor_auth import vendor_guard

import app.services.items

from ..security import make_guard

router = APIRouter(prefix="/admin")


@router.delete("/cache", dependencies=[Depends(make_guard("ops"))])
def clear_cache() -> int:
    return app.services.items.reset()


@router.get("/audit")
def audit(user: str = Depends(vendor_guard)) -> str:
    return user
