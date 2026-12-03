from fastapi import Depends, FastAPI

from app.routers import api_router
from app.security import audit_request, require_user

app = FastAPI(dependencies=[Depends(audit_request)])
app.include_router(api_router, prefix="/api", dependencies=[Depends(require_user)])


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
