from fastapi import APIRouter, Depends, Security

from ..security import require_admin, require_user, scoped_token
from ..services import items as item_service
from ..services.items import create_item

router = APIRouter(prefix="/items", dependencies=[Depends(require_user)])


@router.get("/{item_id}")
def read_item(item_id: int, token: str = Security(scoped_token, scopes=["items:read"])) -> dict | None:
    return item_service.get_item(item_id)


@router.post("/", dependencies=[Depends(require_admin)])
def add_item(name: str) -> dict:
    return create_item(name)
