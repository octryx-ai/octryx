"""Admin panel routes for channel stats, branding and the text-to-speech and speech-to-text configuration."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.schemas.admin.admin_panel import BrandingUpdateRequest
from app.schemas.admin.admin_stt_panel import STTConfigUpdateRequest
from app.schemas.admin.admin_tts_panel import TTSMaskedConfigUpdateRequest
from app.services.admin.panel.speech_settings import get_stt_config as admin_get_stt_config
from app.services.admin.panel.speech_settings import get_tts_masked_config as admin_get_tts_masked_config
from app.services.admin.panel.speech_settings import save_stt_config as admin_save_stt_config
from app.services.admin.panel.speech_settings import save_tts_masked_config as admin_save_tts_masked_config
from app.services.admin.panel.usage_statistics import channel_stats as admin_channel_stats
from app.services.secret import get_secret_value, set_secret_value
from app.web.branding.store import load_branding_config, save_branding_config
from app.web.route_security import require_active_api_principal, require_admin_api

router = APIRouter()


@router.get("/chat/api/panel/channels/{channel_id}/stats")
async def panel_channel_stats(channel_id: int, request: Request, db: AsyncSession = Depends(get_db)):
    """Return aggregated usage stats for all sessions belonging to a channel instance."""
    await require_admin_api(request, db)
    return JSONResponse(await admin_channel_stats(db, channel_id=channel_id))


@router.get("/chat/api/panel/branding")
async def panel_get_branding(request: Request, db: AsyncSession = Depends(get_db)):
    await require_active_api_principal(request, db)
    return JSONResponse(load_branding_config())


@router.put("/chat/api/panel/branding")
async def panel_update_branding(
    payload: BrandingUpdateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    await require_admin_api(request, db)
    return JSONResponse(save_branding_config(payload.model_dump()))


@router.get("/chat/api/panel/tts/config")
async def panel_tts_get_config(request: Request, db: AsyncSession = Depends(get_db)):
    await require_admin_api(request, db)
    return JSONResponse(await admin_get_tts_masked_config(db, get_secret_value_func=get_secret_value))


@router.put("/chat/api/panel/tts/config")
async def panel_tts_save_config(
    payload: TTSMaskedConfigUpdateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    await require_admin_api(request, db)
    return JSONResponse(
        await admin_save_tts_masked_config(
            db,
            payload=payload.model_dump(exclude_none=True),
            set_secret_value_func=set_secret_value,
        )
    )



@router.get("/chat/api/panel/stt/config")
async def panel_stt_get_config(request: Request, db: AsyncSession = Depends(get_db)):
    await require_admin_api(request, db)
    return JSONResponse(await admin_get_stt_config(db, get_secret_value_func=get_secret_value))


@router.put("/chat/api/panel/stt/config")
async def panel_stt_save_config(
    payload: STTConfigUpdateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    await require_admin_api(request, db)
    return JSONResponse(
        await admin_save_stt_config(
            db,
            payload=payload.model_dump(exclude_none=True),
            set_secret_value_func=set_secret_value,
        )
    )
