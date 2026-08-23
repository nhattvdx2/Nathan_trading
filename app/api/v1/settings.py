"""docs/api-settings.html"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import RequestContext, get_context
from app.core.i18n import iso_utc
from app.schemas.settings import SettingsOut, SettingsPatch
from app.services import settings_service

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_model=SettingsOut)
def read_settings(ctx: RequestContext = Depends(get_context)) -> dict:
    return settings_service.to_api_shape(settings_service.get_all(ctx.db, ctx.user_id))


@router.put("", response_model=SettingsOut)
def update_settings(body: SettingsPatch, ctx: RequestContext = Depends(get_context)) -> dict:
    fields = body.model_dump(exclude_unset=True)
    updated = settings_service.update(ctx.db, ctx.user_id, fields, iso_utc(ctx.now))
    return settings_service.to_api_shape(updated)
