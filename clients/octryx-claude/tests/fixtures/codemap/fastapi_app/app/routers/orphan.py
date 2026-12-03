from fastapi import APIRouter

router = APIRouter(prefix="/orphan")


@router.get("/ping")
def ping() -> str:
    return "pong"
